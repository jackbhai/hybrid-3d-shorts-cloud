#!/usr/bin/env python3
"""
scene.py — Blender 5.x cutaway scene for the "click pen" explainer Short.

Renders the MAIN frames (Beat 1 hook + Beats 2-4 mechanism) of a
hybrid-3d-explainer-shorts project, following references/blender_templates.md:

  * Beat 1 : real_hook.png on an unlit Emission plane, slow Ken Burns push-in,
             cyan X-Ray scanner bar sweeping down in the last ~20 frames.
  * Beats 2-4 : procedural BlueprintGrid stage (ShaderNodeTexBrick, no
             external textures) + a procedural click-pen cutaway model whose
             animation is locked to the EXACT beat cuts from edge_beats.json.

Run (as the GitHub Actions workflow does):

    blender --background --python-exit-code 1 --python scene.py -- \
        --config  shorts/sample_click_pen/config.json \
        --beats   build/sample_click_pen/audio/edge_beats.json \
        --meta    build/sample_click_pen/audio/sample_click_pen_beats.json \
        --hook    shorts/sample_click_pen/real_hook.png \
        --out     build/sample_click_pen/frames_main \
        --samples 12 [--preview-only]

Frame/cut logic:
  * Total main frames come from the synthesize_voice.py meta file
    (<name>_beats.json -> main_frames) when provided, else from the exact
    Edge-TTS total duration in edge_beats.json.
  * Beat cut frames come from edge_beats.json "cuts_frames" (exact, measured
    from real audio) when available, else from the meta file's "cuts".

The pen model lives in build_model() so a new project can copy this file and
swap only that function (plus config.json + real_hook.png).
"""

import argparse
import json
import math
import os
import sys

import bpy

# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Render main frames for a hybrid 3D explainer Short.")
    p.add_argument("--config", required=True, help="Project config.json")
    p.add_argument("--beats", default="", help="edge_beats.json from generate_edge_tts.py (exact cuts)")
    p.add_argument("--meta", default="", help="<name>_beats.json from synthesize_voice.py (main_frames)")
    p.add_argument("--hook", required=True, help="real_hook.png (1080x1920)")
    p.add_argument("--out", required=True, help="Output directory for frame_%04d.png")
    p.add_argument("--samples", type=int, default=12, help="EEVEE TAA render samples (8/12/16)")
    p.add_argument("--preview-only", action="store_true", help="Render only the 5 diagnostic previews")
    return p.parse_args(argv)


def load_json(path):
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def key_vis(obj, frame, hide):
    """Key hide_render/hide_viewport on obj AND all children (template gotcha:
    keyframing a parent Empty alone does NOT hide its children)."""
    targets = [obj] + list(obj.children_recursive)
    for o in targets:
        o.hide_render = hide
        o.hide_viewport = hide
        o.keyframe_insert("hide_render", frame=frame)
        o.keyframe_insert("hide_viewport", frame=frame)


def key_loc(obj, frame, z=None, y=None):
    if z is not None:
        obj.location.z = z
    if y is not None:
        obj.location.y = y
    obj.keyframe_insert("location", frame=frame)


def principled_mat(name, color, roughness=0.5, metallic=0.0,
                   emission=None, emission_strength=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 0.99:
        bsdf.inputs["Alpha"].default_value = alpha
        # Blender 5.x EEVEE: transparent materials need BLENDED, else opaque.
        try:
            mat.surface_render_method = "BLENDED"
        except Exception:
            pass
    return mat


def emission_mat(name, color, strength, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*color, 1.0)
    emit.inputs["Strength"].default_value = strength
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    if alpha < 0.99:
        try:
            mat.surface_render_method = "BLENDED"
        except Exception:
            pass
        # Emission alone has no alpha output; blend via transparent mix.
        trans = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.inputs[0].default_value = 1.0 - alpha
        nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
        nt.links.new(emit.outputs["Emission"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


# --------------------------------------------------------------------------
# Materials / stage pieces copied in spirit from references/blender_templates.md
# --------------------------------------------------------------------------

def make_blueprint_grid_material(name="BlueprintGrid"):
    """Procedural blueprint grid: two ShaderNodeTexBrick layers, no textures."""
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.72
    try:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25
    except Exception:
        pass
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


def make_unlit_photo_material(img_path):
    """Hook photo through ShaderNodeEmission only — never lit Principled,
    which causes studio glare and color shift (template section 2)."""
    mat = bpy.data.materials.new(name="RealPhotoHookMat")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = 1.0
    if img_path and os.path.exists(img_path):
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(os.path.abspath(img_path))
        tex.extension = "EXTEND"
        nt.links.new(tex.outputs["Color"], emit.inputs["Color"])
    else:
        print(f"WARNING: hook image not found ({img_path}); using flat color.")
        emit.inputs["Color"].default_value = (0.10, 0.25, 0.45, 1.0)
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


def add_empty(name, parent, location=(0.0, 0.0, 0.0)):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    if parent is not None:
        obj.parent = parent
    return obj


def add_mesh(name, parent, material=None):
    """Parent the just-created (active) mesh object deterministically.

    IMPORTANT: every `location=` passed to the primitive operators in this
    file is authored as LOCAL coordinates relative to the parent. Setting
    matrix_parent_inverse to identity makes Blender treat the authored
    location as purely local — no dependence on depsgraph evaluation timing
    in --background mode (parent.matrix_world may still be stale there).
    """
    from mathutils import Matrix
    obj = bpy.context.active_object
    obj.name = name
    if material is not None:
        obj.data.materials.append(material)
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
    return obj


def cut_front_half(obj):
    """Delete the camera-facing (-Y) half of a mesh so internals are visible —
    a true geometric section cut for the pen barrel."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    doomed = [v for v in bm.verts if v.co.y < -0.01]
    bmesh.ops.delete(bm, geom=doomed, context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()


# --------------------------------------------------------------------------
# The click-pen cutaway model.  Swap this function for other projects.
# Pen axis = Z (tip down). Model root sits at z=+0.20 above the stage floor.
# --------------------------------------------------------------------------

def build_model(stage_root):
    model = add_empty("PenModel", stage_root, location=(0.0, 0.0, 0.20))

    mats = {
        "barrel": principled_mat("BarrelShell", (0.55, 0.65, 0.80), roughness=0.32, metallic=0.15),
        "grip": principled_mat("GripMetal", (0.35, 0.38, 0.42), roughness=0.28, metallic=0.85),
        "refill": principled_mat("RefillTube", (0.92, 0.93, 0.95), roughness=0.35),
        "ink": principled_mat("Ink", (0.05, 0.10, 0.55), roughness=0.4),
        "steel": principled_mat("SpringSteel", (0.75, 0.78, 0.82), roughness=0.25, metallic=0.9),
        "plunger": principled_mat("Plunger", (0.90, 0.35, 0.10), roughness=0.4),
        "cam": principled_mat("CamRotor", (0.95, 0.70, 0.15), roughness=0.35,
                               emission=(1.0, 0.45, 0.05), emission_strength=0.0),
    }

    # --- Outer barrel: cylinder with the front half cut away ---------------
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.34, depth=2.2,
                                        location=(0.0, 0.0, 0.25))
    barrel = add_mesh("Barrel", model, mats["barrel"])
    cut_front_half(barrel)

    # --- Grip / nose cone (solid) ------------------------------------------
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.30, radius2=0.115,
                                    depth=0.5, location=(0.0, 0.0, -1.05))
    add_mesh("GripCone", model, mats["grip"])

    # --- Refill group (slides down in Beat 4) -------------------------------
    refill = add_empty("RefillGroup", model)
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.09, depth=1.7,
                                        location=(0.0, 0.0, -0.15))
    add_mesh("RefillTube", refill, mats["refill"])
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.055, depth=1.15,
                                        location=(0.0, 0.0, -0.28))
    add_mesh("InkColumn", refill, mats["ink"])
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.09, radius2=0.012,
                                    depth=0.30, location=(0.0, 0.0, -1.12))
    add_mesh("RefillTip", refill, mats["grip"])

    # --- Helical spring (bevelled 3D curve), anchored at its base -----------
    spring_anchor = add_empty("SpringAnchor", model, location=(0.0, 0.0, -0.95))
    coils, pts_per_coil, height, radius = 6, 16, 0.60, 0.17
    n = coils * pts_per_coil + 1
    curve = bpy.data.curves.new("SpringCurve", type="CURVE")
    curve.dimensions = "3D"
    curve.fill_mode = "FULL"  # never "NONE" for 3D curves (template gotcha)
    curve.bevel_depth = 0.018
    curve.bevel_resolution = 2
    spline = curve.splines.new("POLY")
    spline.points.add(n - 1)
    for i in range(n):
        t = i / (n - 1)
        a = t * coils * 2.0 * math.pi
        spline.points[i].co = (radius * math.cos(a), radius * math.sin(a),
                               t * height, 1.0)
    spring = bpy.data.objects.new("Spring", curve)
    bpy.context.collection.objects.link(spring)
    spring.data.materials.append(mats["steel"])
    # Curve points are authored relative to the anchor (z 0..height), and the
    # spring object itself sits at the anchor origin, so scaling its Z
    # compresses the coils against the fixed base. Identity parent-inverse
    # keeps this deterministic (see add_mesh note).
    from mathutils import Matrix
    spring.parent = spring_anchor
    spring.matrix_parent_inverse = Matrix.Identity(4)

    # --- Plunger / click button group (presses down in Beat 2) --------------
    plunger = add_empty("PlungerGroup", model)
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.20, depth=0.35,
                                        location=(0.0, 0.0, 1.52))
    add_mesh("ClickButton", plunger, mats["plunger"])
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.11, depth=0.80,
                                        location=(0.0, 0.0, 1.02))
    add_mesh("PlungerShaft", plunger, mats["plunger"])

    # --- Cam rotor with radial teeth (rotates + locks in Beat 3) ------------
    # Group origin sits at the rotor centre; children use local coordinates,
    # so rotating the group's Z spins body + teeth around the pen axis.
    cam = add_empty("CamRotor", model, location=(0.0, 0.0, 0.55))
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.24, depth=0.40,
                                        location=(0.0, 0.0, 0.0))
    add_mesh("CamBody", cam, mats["cam"])
    for i in range(6):
        a = i * (2.0 * math.pi / 6.0)
        bpy.ops.mesh.primitive_cube_add(
            size=0.11,
            location=(0.27 * math.cos(a), 0.27 * math.sin(a), 0.0))
        tooth = add_mesh(f"CamTooth_{i + 1}", cam, mats["cam"])
        tooth.rotation_euler.z = a

    return {
        "model": model,
        "plunger": plunger,
        "spring_anchor": spring_anchor,
        "spring": spring,
        "cam": cam,
        "cam_mat": mats["cam"],
        "refill": refill,
    }


# --------------------------------------------------------------------------
# Scene assembly + animation
# --------------------------------------------------------------------------

def build_scene(cfg, cuts, total_frames, hook_path, samples):
    # Clean slate.
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.curves, bpy.data.cameras, bpy.data.lights):
        pass  # orphaned data is harmless in a one-shot background render

    scene = bpy.context.scene
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"  # Blender 5.x name
    except Exception:
        scene.render.engine = "BLENDER_EEVEE"        # older fallback
    try:
        scene.eevee.use_raytracing = False           # fast CPU cloud renders
    except Exception:
        pass  # property absent on some versions — not fatal
    scene.eevee.taa_render_samples = samples
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100
    scene.render.fps = 30
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.image_settings.file_format = "PNG"

    world = bpy.data.worlds["World"] if bpy.data.worlds else bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.015, 0.03, 0.07, 1.0)
    world.node_tree.nodes["Background"].inputs[1].default_value = 1.0

    c2, c3, c4 = cuts[1], cuts[2], cuts[3]
    last = total_frames

    # --- Camera rig (template section 1) ------------------------------------
    cam_target = bpy.data.objects.new("CamTarget", None)
    bpy.context.collection.objects.link(cam_target)
    cam_target.location = (0.0, 0.0, 0.10)

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 44.0
    cam = bpy.data.objects.new("Camera", cam_data)
    bpy.context.collection.objects.link(cam)
    cam.location = (0.0, -4.60, 0.10)
    track = cam.constraints.new(type="TRACK_TO")
    track.target = cam_target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    scene.camera = cam

    # --- Lights for the lit stage (hook plane is unlit emission) ------------
    sun_data = bpy.data.lights.new("KeyArea", type="AREA")
    sun_data.energy = 900.0
    sun_data.shape = "DISK"
    sun_data.size = 3.0
    sun = bpy.data.objects.new("KeyArea", sun_data)
    bpy.context.collection.objects.link(sun)
    sun.location = (1.5, -2.5, 3.5)
    sun.rotation_euler = (math.radians(55), 0.0, math.radians(25))

    fill_data = bpy.data.lights.new("FillPoint", type="POINT")
    fill_data.energy = 60.0
    fill = bpy.data.objects.new("FillPoint", fill_data)
    bpy.context.collection.objects.link(fill)
    fill.location = (-2.0, -2.0, 0.5)

    # === Beat 1: hook plane + scanner bar ===================================
    hook_root = add_empty("HookRoot", None)
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 0.0, 0.0))
    hook_plane = add_mesh("HookPlane", hook_root, make_unlit_photo_material(hook_path))
    hook_plane.scale = (2.14, 3.80, 1.0)  # fills 1080x1920 at cam y=-4.60, lens 44

    # Ken Burns push-in: scale 1.00 -> 1.08 across Beat 1.
    hook_plane.keyframe_insert("scale", frame=1)
    hook_plane.scale = (2.14 * 1.08, 3.80 * 1.08, 1.0)
    hook_plane.keyframe_insert("scale", frame=max(2, c2 - 1))

    # Cyan X-Ray scanner bar (emission 3.2, alpha 0.72, BLENDED).
    scanner_mat = emission_mat("XRayScanner", (0.12, 0.90, 1.0), 3.2, alpha=0.72)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -0.03, 1.95))
    scanner = add_mesh("XRayScannerBar", hook_root, scanner_mat)
    scanner.scale = (1.15, 0.02, 0.035)
    sweep_start = max(1, c2 - 21)
    scanner.hide_render = True
    scanner.hide_viewport = True
    scanner.keyframe_insert("hide_render", frame=1)
    scanner.keyframe_insert("hide_viewport", frame=1)
    if sweep_start > 1:
        scanner.keyframe_insert("hide_render", frame=sweep_start - 1)
        scanner.keyframe_insert("hide_viewport", frame=sweep_start - 1)
    scanner.hide_render = False
    scanner.hide_viewport = False
    scanner.keyframe_insert("hide_render", frame=sweep_start)
    scanner.keyframe_insert("hide_viewport", frame=sweep_start)
    key_loc(scanner, sweep_start, z=1.95)
    key_loc(scanner, max(sweep_start + 1, c2 - 1), z=-1.95)

    # === Beats 2-4: blueprint stage + pen model =============================
    stage_root = add_empty("StageRoot", None)
    grid_mat = make_blueprint_grid_material()
    bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0.0, 0.0, -1.52))
    floor = add_mesh("BlueprintFloor", stage_root, grid_mat)
    floor.rotation_euler.x = math.radians(90)
    bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0.0, 4.0, 2.0))
    wall = add_mesh("BlueprintWall", stage_root, grid_mat)
    wall.rotation_euler.x = math.radians(90)

    parts = build_model(stage_root)

    # Brand nameplate (diegetic 3D text, stencil emission 0.32).
    brand = (cfg.get("brand") or {}).get("name") or "PRANSHU FILMS"
    text_data = bpy.data.curves.new("Nameplate", type="FONT")
    text_data.body = brand
    text_data.align_x = "CENTER"
    text_data.align_y = "CENTER"
    text_data.size = 0.24
    text_data.extrude = 0.02
    nameplate = bpy.data.objects.new("BrandNameplate", text_data)
    bpy.context.collection.objects.link(nameplate)
    nameplate.location = (0.0, 0.90, -1.18)
    nameplate.rotation_euler.x = math.radians(90)  # face the camera (-Y)
    nameplate.data.materials.append(
        principled_mat("NameplateMat", (0.85, 0.90, 1.0), roughness=0.4,
                       emission=(0.55, 0.70, 1.0), emission_strength=0.32))
    nameplate.parent = stage_root

    # --- Visibility choreography --------------------------------------------
    # Hook visible for Beat 1 only; stage visible from c2 onward.
    key_vis(hook_root, 1, False)
    key_vis(hook_root, max(2, c2 - 1), False)
    key_vis(hook_root, c2, True)
    key_vis(stage_root, 1, True)
    key_vis(stage_root, max(2, c2 - 1), True)
    key_vis(stage_root, c2, False)
    # Scanner keys were inserted before key_vis ran on hook_root; re-assert
    # the sweep visibility at the end so the bar only shows during the sweep.
    scanner.hide_render = True
    scanner.keyframe_insert("hide_render", frame=c2)
    scanner.hide_render = False
    scanner.keyframe_insert("hide_render", frame=max(sweep_start, c2 - 1))

    # --- Mechanism animation, locked to cuts --------------------------------
    plunger = parts["plunger"]
    spring = parts["spring"]
    cam_rotor = parts["cam"]
    refill = parts["refill"]
    press_end = c2 + max(2, int((c3 - c2) * 0.6))

    # Beat 2: plunger presses down, spring compresses (anchored at base).
    key_loc(plunger, c2, z=0.0)
    key_loc(plunger, press_end, z=-0.28)
    key_loc(plunger, c3, z=-0.28)
    spring.scale = (1.0, 1.0, 1.0)
    spring.keyframe_insert("scale", frame=c2)
    spring.scale = (1.0, 1.0, 0.55)
    spring.keyframe_insert("scale", frame=press_end)
    spring.keyframe_insert("scale", frame=c3)

    # Beat 3: cam rotates 45 degrees and locks; teeth glow pulses.
    lock_end = c3 + max(2, int((c4 - c3) * 0.6))
    cam_rotor.rotation_euler.z = 0.0
    cam_rotor.keyframe_insert("rotation_euler", frame=c3)
    cam_rotor.rotation_euler.z = math.radians(45)
    cam_rotor.keyframe_insert("rotation_euler", frame=lock_end)
    cam_rotor.keyframe_insert("rotation_euler", frame=c4)
    bsdf = parts["cam_mat"].node_tree.nodes["Principled BSDF"]
    glow = bsdf.inputs["Emission Strength"]
    glow.default_value = 0.0
    glow.keyframe_insert("default_value", frame=c3)
    glow.default_value = 3.2  # within the 2.0-4.5 AgX-safe clamp
    glow.keyframe_insert("default_value", frame=lock_end)
    glow.default_value = 1.2
    glow.keyframe_insert("default_value", frame=c4)

    # Beat 4: refill tip extends; second click -> cam turns another 45 deg,
    # plunger settles up; gentle camera push-in for the payoff.
    extend_end = c4 + max(2, int((last - c4) * 0.5))
    key_loc(refill, c4, z=0.0)
    key_loc(refill, extend_end, z=-0.22)
    key_loc(refill, last, z=-0.22)
    cam_rotor.rotation_euler.z = math.radians(45)
    cam_rotor.keyframe_insert("rotation_euler", frame=c4)
    cam_rotor.rotation_euler.z = math.radians(90)
    cam_rotor.keyframe_insert("rotation_euler", frame=extend_end)
    cam_rotor.keyframe_insert("rotation_euler", frame=last)
    key_loc(plunger, c4, z=-0.28)
    key_loc(plunger, extend_end, z=-0.36)
    key_loc(plunger, last, z=-0.12)
    key_loc(cam, 1, y=-4.60)
    key_loc(cam, c4, y=-4.60)
    key_loc(cam, last, y=-4.15)

    return scene


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def resolve_timing(args):
    cfg = load_json(args.config)
    edge = load_json(args.beats)
    meta = load_json(args.meta)

    cuts = None
    if edge.get("cuts_frames"):
        cuts = [int(c) for c in edge["cuts_frames"]]
    elif meta.get("cuts"):
        cuts = [int(c) for c in meta["cuts"]]

    total = None
    if meta.get("main_frames"):
        total = int(meta["main_frames"])
    elif edge.get("total_duration_s"):
        total = int(round(float(edge["total_duration_s"]) * 30))

    if not cuts or len(cuts) < 4:
        raise RuntimeError("Need 4 beat cuts: pass --beats edge_beats.json or --meta <name>_beats.json.")
    if not total:
        raise RuntimeError("Cannot determine total main frames (no meta main_frames / edge duration).")

    # Sanitize: strictly increasing cuts with a sane minimum gap, inside range.
    cuts = sorted(cuts[:4])
    cuts[0] = 1
    for i in range(1, 4):
        cuts[i] = max(cuts[i], cuts[i - 1] + 2)
    total = max(total, cuts[3] + 15)
    return cfg, cuts, total


def main():
    args = parse_args()
    cfg, cuts, total_frames = resolve_timing(args)
    print(f"Cuts: {cuts} | total main frames: {total_frames} | samples: {args.samples}")

    scene = build_scene(cfg, cuts, total_frames, args.hook, args.samples)
    os.makedirs(args.out, exist_ok=True)

    if args.preview_only:
        c2, c3, c4 = cuts[1], cuts[2], cuts[3]
        previews = [
            ("preview_hook.png", max(1, c2 // 2)),
            ("preview_scanner.png", max(1, c2 - 2)),
            ("preview_shot2.png", (c2 + c3) // 2),
            ("preview_shot3.png", (c3 + c4) // 2),
            ("preview_shot4.png", min(total_frames, c4 + max(2, (total_frames - c4) // 2))),
        ]
        prev_dir = os.path.join(args.out, "previews")
        os.makedirs(prev_dir, exist_ok=True)
        for filename, frame in previews:
            scene.frame_set(frame)
            scene.render.filepath = os.path.join(prev_dir, filename)
            bpy.ops.render.render(write_still=True)
            print(f"Preview rendered: {filename} @ frame {frame}")
        return

    scene.render.filepath = os.path.join(args.out, "frame_")
    bpy.ops.render.render(animation=True)
    print(f"Rendered {total_frames} main frames into: {args.out}")


if __name__ == "__main__":
    main()
