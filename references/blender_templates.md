# Blender 5.x Production Templates & Pitfall Fixes

Reference patterns verified for Blender `5.x` (`BLENDER_EEVEE`, `1080×1920`, `30 fps`) under the `AgX` view transform.

## 1. Scene Setup & Cut Synchronization

- Always invoke Blender with `--background --python-exit-code 1` so Python errors return non-zero exit codes.
- Load `cuts = [1, c2, c3, c4]` and `main_frames` from `<name>_beats.json` produced by `synthesize_voice.py` before animating:
  ```python
  scene.render.engine = "BLENDER_EEVEE"
  scene.eevee.taa_render_samples = args.samples  # 16 for fast clean previews/renders; 24 for heavy glass
  scene.eevee.use_raytracing = False            # Fast clean renders when using BLENDED alpha cutaways
  scene.render.resolution_x = 1080
  scene.render.resolution_y = 1920
  scene.render.resolution_percentage = 100
  scene.render.fps = 30
  scene.frame_start = 1
  scene.frame_end = main_frames
  ```
- **Camera Rig:** Set `cam.data.lens = 44.0` and constrain with `TRACK_TO` (`track_axis="TRACK_NEGATIVE_Z"`, `up_axis="UP_Y"`) pointing at an animated `CamTarget` Empty (`-Y` looking toward `+Y`).
  - At `cam.location = (0.0, -4.60, 0.0)`, an upright `9:16` plane at `Y = 0` fills `1080×1920` cleanly at scale `(2.14, 3.80, 1.0)`.

## 2. Beat 1: Unlit Real Photo Hook + Cyan X-Ray Scanner

Map `real_hook.png` through `ShaderNodeEmission` (never through lit Principled BSDF, which causes studio light glare and color shift):

```python
def make_unlit_photo_material(name="RealPhotoHookMat", img_path=""):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(os.path.abspath(img_path))
    tex.extension = "EXTEND"
    nt.links.new(tex.outputs["Color"], emit.inputs["Color"])
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat
```

Sweep `XRayScannerBar` (`Emission Strength = 3.2`, cyan `(0.12, 0.90, 1.0, 1.0)`, `alpha = 0.72` with `BLENDED` alpha) downward across `Z` during the last `~20–24 frames` before `c2`, while hiding `hook_root` (and all its children) at frame `c2` as `stage_root` turns visible.

## 3. Procedural Blueprint Grid Studio Stage

Reuses pure `ShaderNodeTexBrick` nodes with zero external grid textures:

```python
def make_blueprint_grid_material(name="BlueprintGrid"):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.72
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    brick_minor = nt.nodes.new("ShaderNodeTexBrick")
    brick_minor.offset = 0.0
    brick_minor.inputs["Scale"].default_value = 18.0
    brick_minor.inputs["Mortar Size"].default_value = 0.022
    brick_minor.inputs["Mortar Smooth"].default_value = 0.1
    brick_minor.inputs["Brick Width"].default_value = 1.0
    brick_minor.inputs["Row Height"].default_value = 1.0
    brick_minor.inputs["Color1"].default_value = (0.145, 0.285, 0.545, 1.0)
    brick_minor.inputs["Color2"].default_value = (0.140, 0.275, 0.530, 1.0)
    brick_minor.inputs["Mortar"].default_value = (0.280, 0.460, 0.760, 1.0)

    brick_major = nt.nodes.new("ShaderNodeTexBrick")
    brick_major.offset = 0.0
    brick_major.inputs["Scale"].default_value = 3.6
    brick_major.inputs["Mortar Size"].default_value = 0.015
    brick_major.inputs["Mortar Smooth"].default_value = 0.15
    brick_major.inputs["Brick Width"].default_value = 1.0
    brick_major.inputs["Row Height"].default_value = 1.0
    brick_major.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1.0)
    brick_major.inputs["Color2"].default_value = (0.0, 0.0, 0.0, 1.0)
    brick_major.inputs["Mortar"].default_value = (1.0, 1.0, 1.0, 1.0)

    mix_major = nt.nodes.new("ShaderNodeMix")
    mix_major.data_type = "RGBA"
    mix_major.inputs["B"].default_value = (0.50, 0.70, 0.96, 1.0)

    nt.links.new(tex_coord.outputs["Object"], brick_minor.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], brick_major.inputs["Vector"])
    nt.links.new(brick_major.outputs["Color"], mix_major.inputs["Factor"])
    nt.links.new(brick_minor.outputs["Color"], mix_major.inputs["A"])
    nt.links.new(mix_major.outputs["Result"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat
```

Place `BlueprintFloor` (`size=24.0`, `z=-1.52`) and `BlueprintWall` (`size=24.0`, `y=4.0, z=2.0`, `rotation X=90°`) beneath the 3D assembly.

## 4. AgX Color & EEVEE Alpha Traps (Critical)

1. **EEVEE Translucent Materials:** Whenever `Alpha < 0.99` on housings, acrylic cutaways, liquid tanks, or beams, set:
   ```python
   if alpha < 0.99:
       mat.surface_render_method = "BLENDED"
   ```
   Without `"BLENDED"`, transparent walls render opaque in Blender 5.x EEVEE.
2. **AgX Emission Desaturation Guard:** Under `AgX`, excessive `Emission Strength` turns rich reds pastel pink and oranges pure white. Use proven strengths:
   - Saturated crimson (`Subscribe` / danger LED): `base=(0.72, 0.004, 0.008), emission=(0.76, 0.0, 0.005), emission_strength=0.70`
   - Warm orange flame outer halo: `emission=(1.0, 0.22, 0.01), emission_strength=2.6, alpha=0.78`
   - Bright core/spark (`800V` / plasma): `emission=(0.08, 0.78, 1.0), emission_strength=3.8–4.2`
   - Diegetic stencil callouts: `emission_strength=0.32`
3. **Parent Empty Visibility Gotcha:** Keyframing `hide_render` / `hide_viewport` on a parent `Empty` does **not** hide its child meshes! Always apply `key_vis` recursively:
   ```python
   def key_vis(obj, frame, hide):
       obj.hide_render = hide
       obj.hide_viewport = hide
       obj.keyframe_insert("hide_render", frame=frame)
       obj.keyframe_insert("hide_viewport", frame=frame)

   # Usage for any Empty group root:
   key_vis(group_root, f, hide)
   for ch in group_root.children_recursive:
       key_vis(ch, f, hide)
   ```
4. **3D Curve `fill_mode` Gotcha:** For 3D procedural curves (`dimensions = "3D"`), always use `curve.fill_mode = "FULL"` (or `"HALF"`), never `"NONE"` (which raises `TypeError` in Blender 5.x). For flat extruded 2D curves (`dimensions = "2D"`), use `curve.fill_mode = "BOTH"`.
5. **Helical Springs & Curved Flows:** Update dynamic compressed spring `scale.z` cleanly anchored at its fixed base (`origin` or parent Empty at bottom/top contact) so coils compress mechanically without leaving gaps, and route gas/current/fluid beads using piecewise-linear `eval_path(pts, s)` along exact housing coordinates.
6. **Clean Stencil Callouts:** Place concise 3D stencil text (`<= 3 words`, e.g. `SPRING LOADING`, `800V ARC`, `SHEAR LINE`) slightly offset in `-Y` so they never Z-fight with cutaway housings.

## 5. Mandatory 5-Preview Inspection Gate

Support `--preview-only` in every scene script to render 5 key diagnostic PNGs at `--samples 16` into `<previews_dir>`:
1. `preview_1_hook.png` (`Beat 1` portrait framing + clear object grip)
2. `preview_2_scanner.png` (`Beat 1 -> 2` cyan `XRayScannerBar` sweep across object)
3. `preview_3_shot2.png` (`Beat 2` trigger press + transparent cutaway interior)
4. `preview_4_shot3.png` (`Beat 3` macro core physics close-up)
5. `preview_5_shot4.png` (`Beat 4` dramatic payoff + callout text clarity)

Inspect every preview via `read_file` before running the full frame sequence.
