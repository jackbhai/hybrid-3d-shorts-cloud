#!/usr/bin/env python3
"""
render_song_3d_bg.py — Heavy Cinema 3D Blender 5.x Stage for Song Mode.

Builds an ultra-detailed multi-layer 3D stage:
  - 3-ring nested chrome/neon gyroscope reactor with 12 bevelled turbine fins
  - Spinning diamond energy cage + glowing icosphere plasma core
  - 36 bevelled 3D equalizer monoliths in amphitheater arc
  - Reflective metallic grid floor + rear horizon portal wall
  - Atmospheric volumetric-look light beams + 28 orbiting 3D energy crystals
  - AgX color management + FOG_GLOW bloom (fast CPU EEVEE, zero OIDN stall)
"""

import argparse
import json
import math
import os
import sys

import bpy

THEMES = {
    "neon_cyber": {
        "world_high": (0.040, 0.018, 0.115),
        "grid_c1": (0.025, 0.045, 0.115),
        "grid_c2": (0.020, 0.035, 0.095),
        "grid_line": (0.05, 0.72, 1.0),
        "primary": (0.04, 0.90, 1.0),
        "secondary": (1.0, 0.10, 0.65),
        "metal": (0.16, 0.20, 0.30),
    },
    "gold_cinema": {
        "world_high": (0.075, 0.045, 0.014),
        "grid_c1": (0.040, 0.028, 0.015),
        "grid_c2": (0.032, 0.022, 0.012),
        "grid_line": (0.95, 0.68, 0.16),
        "primary": (1.0, 0.74, 0.14),
        "secondary": (1.0, 0.36, 0.06),
        "metal": (0.34, 0.26, 0.14),
    },
    "blueprint_3d": {
        "world_high": (0.055, 0.120, 0.260),
        "grid_c1": (0.11, 0.24, 0.48),
        "grid_c2": (0.10, 0.22, 0.45),
        "grid_line": (0.55, 0.80, 1.0),
        "primary": (0.30, 0.92, 1.0),
        "secondary": (1.0, 0.80, 0.25),
        "metal": (0.32, 0.44, 0.64),
    },
    "fire_pulse": {
        "world_high": (0.130, 0.024, 0.008),
        "grid_c1": (0.055, 0.014, 0.010),
        "grid_c2": (0.045, 0.010, 0.008),
        "grid_line": (1.0, 0.28, 0.05),
        "primary": (1.0, 0.28, 0.04),
        "secondary": (1.0, 0.78, 0.12),
        "metal": (0.20, 0.12, 0.12),
    },
}


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Render heavy 3D Blender stage for Song mode.")
    p.add_argument("--out", required=True)
    p.add_argument("--theme", default="neon_cyber", choices=list(THEMES.keys()))
    p.add_argument("--aspect", default="9:16", choices=["9:16", "16:9"])
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--samples", type=int, default=8)
    p.add_argument("--loop-frames", type=int, default=0)
    p.add_argument("--envelope", default="")
    p.add_argument("--frame-start", type=int, default=None)
    p.add_argument("--frame-end", type=int, default=None)
    p.add_argument("--export-blend", default="")
    p.add_argument("--preview-only", action="store_true")
    return p.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_smooth(obj):
    if obj.type == "MESH":
        for p in obj.data.polygons:
            p.use_smooth = True


def add_bevel(obj, width=0.015, segments=2):
    b = obj.modifiers.new(name="Bevel", type="BEVEL")
    b.width = width
    b.segments = segments
    b.limit_method = "ANGLE"


def make_mat(name, base_color, metallic=0.6, roughness=0.25, emission=None, strength=0.0, alpha=1.0, coat=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if coat > 0.0:
        try:
            bsdf.inputs["Coat Weight"].default_value = coat
        except Exception:
            pass
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    if alpha < 0.99:
        bsdf.inputs["Alpha"].default_value = alpha
        try:
            mat.surface_render_method = "BLENDED"
        except Exception:
            pass
    return mat


def make_grid_mat(theme):
    mat = bpy.data.materials.new(name="StageGrid")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.28
    bsdf.inputs["Metallic"].default_value = 0.65

    tc = nt.nodes.new("ShaderNodeTexCoord")
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 5.0
    brick.inputs["Mortar Size"].default_value = 0.025
    brick.inputs["Mortar Smooth"].default_value = 0.15
    brick.inputs["Brick Width"].default_value = 1.0
    brick.inputs["Row Height"].default_value = 1.0
    brick.inputs["Color1"].default_value = (*theme["grid_c1"], 1.0)
    brick.inputs["Color2"].default_value = (*theme["grid_c2"], 1.0)
    brick.inputs["Mortar"].default_value = (*theme["grid_line"], 1.0)

    nt.links.new(tc.outputs["Object"], brick.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(brick.outputs["Fac"], bsdf.inputs["Emission Strength"])
    bsdf.inputs["Emission Color"].default_value = (*theme["grid_line"], 1.0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def build_bloom_compositor(scene):
    """Fast Fog Glow bloom without CPU OIDN overhead."""
    def _pop(nt):
        nodes, links = nt.nodes, nt.links
        rl = nodes.new("CompositorNodeRLayers")
        glare = nodes.new("CompositorNodeGlare")
        for k, v in (("glare_type", "FOG_GLOW"), ("quality", "MEDIUM"), ("threshold", 0.75), ("mix", -0.25), ("size", 7)):
            try:
                setattr(glare, k, v)
            except Exception:
                pass
        comp = nodes.new("CompositorNodeComposite")
        links.new(rl.outputs["Image"], glare.inputs["Image"])
        links.new(glare.outputs["Image"], comp.inputs["Image"])

    try:
        grp = bpy.data.node_groups.new("SongBloom", "CompositorNodeTree")
        scene.compositing_node_group = grp
        _pop(grp)
    except Exception:
        try:
            scene.use_nodes = True
            nt = scene.node_tree
            nt.nodes.clear()
            _pop(nt)
        except Exception:
            pass


def build_stage(theme_name, aspect, total_frames, fps, samples, envelope=None):
    clear_scene()
    theme = THEMES[theme_name]
    scene = bpy.context.scene

    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = eng
            break
        except Exception:
            continue
    try:
        scene.eevee.use_raytracing = False
    except Exception:
        pass
    scene.eevee.taa_render_samples = samples
    for attr, val in (("shadow_cube_size", "1024"), ("shadow_cascade_size", "1024"),
                      ("shadow_ray_count", 1), ("shadow_step_count", 6),
                      ("use_shadow_jitter", False)):
        try:
            setattr(scene.eevee, attr, val)
        except Exception:
            pass
    try:
        scene.render.use_motion_blur = False
        scene.eevee.use_motion_blur = False
    except Exception:
        pass

    scene.render.resolution_x, scene.render.resolution_y = (1920, 1080) if aspect == "16:9" else (1080, 1920)
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.image_settings.file_format = "PNG"

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "Medium High Contrast"
        scene.view_settings.exposure = 0.15
    except Exception:
        pass

    world = bpy.data.worlds.new("MusicWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (*theme["world_high"], 1.0)
        bg.inputs["Strength"].default_value = 0.90

    m_grid = make_grid_mat(theme)
    m_metal = make_mat("ReactorMetal", theme["metal"], metallic=0.92, roughness=0.20, coat=0.7)
    m_pri = make_mat("NeonPri", theme["primary"], metallic=0.35, roughness=0.16, emission=theme["primary"], strength=3.0)
    m_sec = make_mat("NeonSec", theme["secondary"], metallic=0.35, roughness=0.16, emission=theme["secondary"], strength=2.8)
    m_core = make_mat("CorePlasma", theme["primary"], metallic=0.8, roughness=0.08, emission=theme["primary"], strength=3.8)
    m_beam = make_mat("LightBeam", theme["primary"], metallic=0.0, roughness=0.5, emission=theme["primary"], strength=1.4, alpha=0.11)

    # Reflective floor + rear grid backdrop
    bpy.ops.mesh.primitive_plane_add(size=42.0, location=(0.0, 0.0, -2.1))
    bpy.context.active_object.data.materials.append(m_grid)

    bpy.ops.mesh.primitive_plane_add(size=42.0, location=(0.0, 7.2, 2.5))
    wall = bpy.context.active_object
    wall.rotation_euler = (math.radians(90), 0.0, 0.0)
    wall.data.materials.append(m_grid)

    # Tiered metallic pedestal
    for rad, z_pos, depth in ((2.15, -1.96, 0.24), (1.55, -1.78, 0.18)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=rad, depth=depth, location=(0.0, 0.0, z_pos))
        p = bpy.context.active_object
        set_smooth(p)
        add_bevel(p, 0.02, 2)
        p.data.materials.append(m_metal)

    # Glow rim ring on pedestal
    bpy.ops.mesh.primitive_torus_add(major_radius=1.60, minor_radius=0.035, major_segments=48, minor_segments=12, location=(0.0, 0.0, -1.69))
    ped_ring = bpy.context.active_object
    set_smooth(ped_ring)
    ped_ring.data.materials.append(m_sec)

    # Central energy core + outer wireframe-look cage
    core_root = bpy.data.objects.new("ReactorCore", None)
    bpy.context.collection.objects.link(core_root)
    core_root.location = (0.0, 0.0, 0.35)

    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.52, location=(0.0, 0.0, 0.0))
    core = bpy.context.active_object
    core.parent = core_root
    core.data.materials.append(m_core)

    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.76, location=(0.0, 0.0, 0.0))
    cage = bpy.context.active_object
    cage.parent = core_root
    wf = cage.modifiers.new(name="Wireframe", type="WIREFRAME")
    wf.thickness = 0.045
    cage.data.materials.append(m_sec)

    # 3-Ring nested gyroscope reactor (outer chrome ring + 12 fins, mid cyan, inner magenta)
    ring_outer = bpy.data.objects.new("GyroOuter", None)
    bpy.context.collection.objects.link(ring_outer)
    ring_outer.location = (0.0, 0.0, 0.35)
    bpy.ops.mesh.primitive_torus_add(major_radius=1.68, minor_radius=0.075, major_segments=48, minor_segments=16, location=(0.0, 0.0, 0.0))
    ro_mesh = bpy.context.active_object
    set_smooth(ro_mesh)
    ro_mesh.parent = ring_outer
    ro_mesh.data.materials.append(m_metal)
    for fi in range(12):
        ang = fi * (2.0 * math.pi / 12.0)
        bpy.ops.mesh.primitive_cube_add(size=0.16, location=(1.68 * math.cos(ang), 1.68 * math.sin(ang), 0.0))
        fin = bpy.context.active_object
        fin.rotation_euler.z = ang
        fin.scale = (1.5, 0.6, 0.9)
        add_bevel(fin, 0.015, 2)
        fin.parent = ring_outer
        fin.data.materials.append(m_pri if fi % 2 == 0 else m_metal)

    bpy.ops.mesh.primitive_torus_add(major_radius=1.32, minor_radius=0.05, major_segments=48, minor_segments=14, location=(0.0, 0.0, 0.35))
    ring_mid = bpy.context.active_object
    set_smooth(ring_mid)
    ring_mid.data.materials.append(m_pri)

    bpy.ops.mesh.primitive_torus_add(major_radius=1.02, minor_radius=0.04, major_segments=48, minor_segments=14, location=(0.0, 0.0, 0.35))
    ring_in = bpy.context.active_object
    set_smooth(ring_in)
    ring_in.data.materials.append(m_sec)

    # 36 Bevelled Equalizer Monoliths
    n_bars = 36
    bars = []
    for i in range(n_bars):
        ang = i * (2.0 * math.pi / n_bars)
        r = 2.95
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(r * math.cos(ang), r * math.sin(ang), -1.2))
        bar = bpy.context.active_object
        bar.rotation_euler.z = ang
        bar.scale = (0.12, 0.20, 1.0)
        add_bevel(bar, 0.012, 1)
        bar.data.materials.append(m_pri if i % 2 == 0 else m_sec)
        bars.append((bar, i))

    # Volumetric-look sweeping stage light cones
    for sx, rz in ((-2.2, 22), (2.2, -22)):
        bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=1.2, radius2=0.12, depth=7.5, location=(sx, 2.8, 1.4))
        beam = bpy.context.active_object
        set_smooth(beam)
        beam.rotation_euler = (math.radians(15), math.radians(rz), 0.0)
        beam.data.materials.append(m_beam)

    # 28 Floating 3D Energy Crystals
    crystals = []
    for ci in range(28):
        ang = ci * (2.0 * math.pi / 28.0) * 3.0
        rad = 1.9 + (ci % 5) * 0.48
        z0 = -1.2 + (ci % 7) * 0.55
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.055 + (ci % 3) * 0.025,
                                              location=(rad * math.cos(ang), rad * math.sin(ang), z0))
        cr = bpy.context.active_object
        cr.scale = (0.7, 0.7, 1.6)
        cr.data.materials.append(m_pri if ci % 2 == 0 else m_sec)
        crystals.append((cr, ang, rad, z0, ci))

    # Studio 3-point dramatic lights
    for name, loc, energy, col in (
        ("KeyLight", (2.8, -3.8, 4.8), 1150.0, (1.0, 0.98, 0.96)),
        ("RimPri", (-3.2, 3.6, 4.0), 1600.0, theme["primary"]),
        ("RimSec", (3.2, 2.8, 1.8), 1100.0, theme["secondary"]),
    ):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.size = 3.8
        ld.color = col
        lo = bpy.data.objects.new(name, ld)
        bpy.context.collection.objects.link(lo)
        lo.location = loc

    cam_target = bpy.data.objects.new("CamTarget", None)
    bpy.context.collection.objects.link(cam_target)
    cam_target.location = (0.0, 0.0, 0.20)
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 35.0 if aspect == "9:16" else 31.0
    cam = bpy.data.objects.new("Camera", cam_data)
    bpy.context.collection.objects.link(cam)
    tr = cam.constraints.new(type="TRACK_TO")
    tr.target = cam_target
    tr.track_axis = "TRACK_NEGATIVE_Z"
    tr.up_axis = "UP_Y"
    scene.camera = cam

    bass_c = (envelope or {}).get("bass") or []
    mid_c = (envelope or {}).get("mid") or []
    hit_c = (envelope or {}).get("beat_hit") or []

    step = 1 if total_frames <= 240 else 2
    f_keys = list(range(1, total_frames + 1, step))
    if f_keys[-1] != total_frames:
        f_keys.append(total_frames)

    for f in f_keys:
        t = (f - 1) / float(max(1, total_frames - 1)) if envelope is None else (f - 1) / float(fps)
        if envelope is not None and bass_c:
            idx = min(len(bass_c) - 1, f - 1)
            bv, mv, hv = float(bass_c[idx]), float(mid_c[idx]), float(hit_c[idx])
        else:
            bv = 0.5 + 0.5 * math.sin(2.0 * math.pi * t * 3.0)
            mv = 0.5 + 0.5 * math.cos(2.0 * math.pi * t * 2.0)
            hv = max(0.0, math.sin(2.0 * math.pi * t * 4.0)) ** 3

        orb = (2.0 * math.pi * t) if envelope is None else (t * 0.42)
        dist = (5.6 if aspect == "9:16" else 4.9) - 0.60 * bv - 0.35 * hv
        cam.location = (math.sin(orb) * 1.25, -dist, 0.50 + 0.42 * math.sin(orb * 2.0 if envelope is None else t * 0.8))
        cam.keyframe_insert("location", frame=f)

        ph = (2.0 * math.pi * t) if envelope is None else (t * 1.35)
        ring_outer.rotation_euler = (math.radians(28) + ph, ph, math.radians(15))
        ring_mid.rotation_euler = (-math.radians(42) - ph * 2.0, ph * 2.0, 0.0)
        ring_in.rotation_euler = (math.radians(65) + ph * 2.0, -ph * 3.0, ph)
        for robj, mult in ((ring_outer, 0.12), (ring_mid, 0.18), (ring_in, 0.22)):
            sc = 1.0 + mult * bv + 0.12 * hv
            robj.scale = (sc, sc, sc)
            robj.keyframe_insert("rotation_euler", frame=f)
            robj.keyframe_insert("scale", frame=f)

        cs = 1.0 + 0.26 * bv + 0.22 * hv
        core_root.scale = (cs, cs, cs)
        core_root.rotation_euler = (ph * 2.0, ph * 3.0, ph)
        core_root.keyframe_insert("scale", frame=f)
        core_root.keyframe_insert("rotation_euler", frame=f)

        for bar, bi in bars:
            wave = 0.5 + 0.5 * math.sin(ph * 2.0 + bi * (2.0 * math.pi / n_bars) * 3.0)
            bh = 0.40 + 2.05 * (0.55 * bv + 0.45 * wave) + 0.70 * hv * (bi % 2)
            bar.scale.z = bh
            bar.location.z = -1.98 + bh * 0.5
            bar.keyframe_insert("scale", frame=f)
            bar.keyframe_insert("location", frame=f)

        for cr, ang0, rad0, z0, ci in crystals:
            ang_now = ang0 + ph * (1.0 if ci % 2 == 0 else -1.0)
            cr.location = (
                rad0 * math.cos(ang_now),
                rad0 * math.sin(ang_now),
                z0 + 0.32 * math.sin(ph * 2.0 + ci),
            )
            cr.rotation_euler = (ph * 2.0 + ci, ph * 3.0, 0.0)
            cr.keyframe_insert("location", frame=f)
            cr.keyframe_insert("rotation_euler", frame=f)

    build_bloom_compositor(scene)
    return scene


def main():
    args = parse_args()
    envelope = None
    if args.envelope and os.path.exists(args.envelope):
        with open(args.envelope, "r", encoding="utf-8") as fh:
            envelope = json.load(fh)

    if args.loop_frames and args.loop_frames > 0:
        total_frames, env_anim = args.loop_frames, None
    elif envelope:
        total_frames, env_anim = int(envelope["total_frames"]), envelope
    else:
        total_frames, env_anim = 180, None

    scene = build_stage(args.theme, args.aspect, total_frames, args.fps, args.samples, envelope=env_anim)
    os.makedirs(args.out, exist_ok=True)

    if args.export_blend:
        blend_path = os.path.abspath(args.export_blend)
        os.makedirs(os.path.dirname(blend_path), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        print(f"Exported song 3D stage: {blend_path}")
        return

    if args.preview_only:
        prev_dir = os.path.join(args.out, "previews")
        os.makedirs(prev_dir, exist_ok=True)
        for label, fno in (("stage_1", 1), ("stage_mid", max(1, total_frames // 2))):
            scene.frame_set(fno)
            scene.render.filepath = os.path.join(prev_dir, f"preview_{label}.png")
            bpy.ops.render.render(write_still=True)
        return

    if args.frame_start is not None:
        scene.frame_start = max(1, args.frame_start)
    if args.frame_end is not None:
        scene.frame_end = min(total_frames, args.frame_end)

    scene.render.filepath = os.path.join(args.out, "frame_")
    bpy.ops.render.render(animation=True)
    print(f"Rendered 3D song stage frames {scene.frame_start}..{scene.frame_end} -> {args.out}")


if __name__ == "__main__":
    main()
