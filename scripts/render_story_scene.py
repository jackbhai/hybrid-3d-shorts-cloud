#!/usr/bin/env python3
"""
render_story_scene.py — Heavy Multi-Scene 3D Storybook Renderer (Blender 5.x).

Builds rich, multi-part 3D environments for every story scene synced to
edge_beats.json cuts:
  - cosmos      : ringed Saturn-like planet, moon, starfield, 6 rune monoliths, portal ring
  - temple_gold : stepped temple floor, 8 bevelled pillars, glowing braziers, golden halo
  - cyber_city  : 14 glowing neon skyscrapers, elevated light-rail arc, wet grid street
  - forge_fire  : volcanic pillars, glowing magma fissures, ember crystals, forge reactor
  - blueprint   : precision BlueprintGrid stage with bevelled interlocking gears & gyroscope
Or maps custom AI artwork (`scene_XX.png`) onto an upright Emission plane with
3D floating particles, sweeping light beam cones, 3D chapter plaque, and camera motion.
"""

import argparse
import json
import math
import os
import sys

import bpy

PRESETS = {
    "cosmos": {
        "bg": (0.008, 0.012, 0.042),
        "primary": (0.18, 0.80, 1.0),
        "secondary": (0.80, 0.32, 1.0),
        "metal": (0.14, 0.17, 0.28),
    },
    "blueprint": {
        "bg": (0.022, 0.060, 0.135),
        "primary": (0.28, 0.90, 1.0),
        "secondary": (1.0, 0.78, 0.22),
        "metal": (0.36, 0.46, 0.66),
    },
    "forge_fire": {
        "bg": (0.035, 0.008, 0.005),
        "primary": (1.0, 0.34, 0.04),
        "secondary": (1.0, 0.80, 0.14),
        "metal": (0.20, 0.14, 0.12),
    },
    "cyber_city": {
        "bg": (0.010, 0.006, 0.030),
        "primary": (0.04, 0.92, 1.0),
        "secondary": (1.0, 0.12, 0.64),
        "metal": (0.12, 0.14, 0.22),
    },
    "temple_gold": {
        "bg": (0.024, 0.015, 0.006),
        "primary": (1.0, 0.74, 0.16),
        "secondary": (1.0, 0.40, 0.08),
        "metal": (0.38, 0.28, 0.14),
    },
}


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Render heavy multi-scene 3D story frames.")
    p.add_argument("--config", required=True)
    p.add_argument("--beats", required=True)
    p.add_argument("--meta", default="")
    p.add_argument("--director", default="", help="Optional director_plan.json")
    p.add_argument("--project-dir", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--samples", type=int, default=12)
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


def add_empty(name, parent=None, location=(0.0, 0.0, 0.0)):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    if parent is not None:
        obj.parent = parent
    return obj


def add_mesh(name, parent=None, material=None, smooth=False):
    from mathutils import Matrix

    obj = bpy.context.active_object
    obj.name = name
    if smooth:
        set_smooth(obj)
    if material is not None:
        obj.data.materials.append(material)
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
    return obj


def key_vis(obj, frame, hide):
    for o in [obj] + list(obj.children_recursive):
        o.hide_render = hide
        o.hide_viewport = hide
        o.keyframe_insert("hide_render", frame=frame)
        o.keyframe_insert("hide_viewport", frame=frame)


def make_mat(name, color, metallic=0.45, roughness=0.30, emission=None, strength=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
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


def make_unlit_image_mat(name, img_path):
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


def build_bloom_compositor(scene):
    def _pop(nt):
        nodes, links = nt.nodes, nt.links
        rl = nodes.new("CompositorNodeRLayers")
        glare = nodes.new("CompositorNodeGlare")
        for k, v in (("glare_type", "FOG_GLOW"), ("quality", "MEDIUM"), ("threshold", 0.85), ("mix", -0.35), ("size", 7)):
            try:
                setattr(glare, k, v)
            except Exception:
                pass
        comp = nodes.new("CompositorNodeComposite")
        links.new(rl.outputs["Image"], glare.inputs["Image"])
        links.new(glare.outputs["Image"], comp.inputs["Image"])

    try:
        grp = bpy.data.node_groups.new("StoryBloom", "CompositorNodeTree")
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


def build_heavy_diorama(root, preset_name, idx, s0, s1):
    st = PRESETS.get(preset_name, PRESETS["cosmos"])
    m_pri = make_mat(f"Pri_{idx}", st["primary"], 0.3, 0.2, st["primary"], 2.8)
    m_sec = make_mat(f"Sec_{idx}", st["secondary"], 0.4, 0.22, st["secondary"], 2.4)
    m_met = make_mat(f"Met_{idx}", st["metal"], 0.85, 0.24)
    m_beam = make_mat(f"Beam_{idx}", st["primary"], 0.0, 0.5, st["primary"], 1.3, alpha=0.10)

    # Reflective base floor
    bpy.ops.mesh.primitive_plane_add(size=28.0, location=(0.0, 0.0, -1.75))
    add_mesh(f"Floor_{idx}", root, m_met)

    # Stepped center podium
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1.45, depth=0.22, location=(0.0, 0.45, -1.64))
    p = add_mesh(f"Podium_{idx}", root, m_met, smooth=True)
    add_bevel(p, 0.02, 2)

    # Light beam cone
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=1.35, radius2=0.15, depth=5.5, location=(0.0, 0.6, 0.8))
    add_mesh(f"LightShaft_{idx}", root, m_beam, smooth=True)

    if preset_name == "cosmos":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.62, location=(0.0, 0.55, 0.25))
        planet = add_mesh(f"Planet_{idx}", root, m_pri, smooth=True)
        bpy.ops.mesh.primitive_torus_add(major_radius=1.18, minor_radius=0.05, major_segments=48, minor_segments=12, location=(0.0, 0.55, 0.25))
        pring = add_mesh(f"PlanetRing_{idx}", root, m_sec, smooth=True)
        pring.rotation_euler = (math.radians(72), math.radians(18), 0.0)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.16, location=(1.1, 0.2, 0.7))
        moon = add_mesh(f"Moon_{idx}", root, m_met, smooth=True)
        for k in range(8):
            ang = (k / 8.0) * 2.0 * math.pi + idx * 0.3
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(2.1 * math.cos(ang), 1.4 + 1.5 * math.sin(ang), -0.9))
            pil = add_mesh(f"Monolith_{idx}_{k}", root, m_met if k % 2 == 0 else m_pri)
            pil.scale = (0.22, 0.22, 1.5 + 0.5 * (k % 3))
            add_bevel(pil, 0.015, 2)
        for obj, r1 in ((planet, 45), (pring, 90), (moon, 120)):
            obj.keyframe_insert("rotation_euler", frame=s0)
            obj.rotation_euler.z += math.radians(r1)
            obj.keyframe_insert("rotation_euler", frame=s1)

    elif preset_name == "temple_gold":
        # 8 Temple pillars + golden glowing halo + glowing altar core
        for k in range(8):
            ang = (k / 8.0) * 2.0 * math.pi + 0.2
            px, py = 1.65 * math.cos(ang), 0.8 + 1.35 * math.sin(ang)
            bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.14, depth=2.6, location=(px, py, -0.45))
            add_mesh(f"TemplePillar_{idx}_{k}", root, m_met, smooth=True)
            bpy.ops.mesh.primitive_cube_add(size=0.36, location=(px, py, 0.90))
            cap = add_mesh(f"TempleCap_{idx}_{k}", root, m_pri)
            cap.scale.z = 0.35
        bpy.ops.mesh.primitive_torus_add(major_radius=0.95, minor_radius=0.055, major_segments=48, minor_segments=14, location=(0.0, 0.65, 0.25))
        halo = add_mesh(f"GoldenHalo_{idx}", root, m_pri, smooth=True)
        halo.rotation_euler = (math.radians(90), 0.0, 0.0)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.35, location=(0.0, 0.45, -0.15))
        altar = add_mesh(f"AltarFlame_{idx}", root, m_sec)
        halo.keyframe_insert("rotation_euler", frame=s0)
        halo.rotation_euler.z += math.radians(90)
        halo.keyframe_insert("rotation_euler", frame=s1)
        altar.keyframe_insert("rotation_euler", frame=s0)
        altar.rotation_euler = (math.radians(120), math.radians(180), 0.0)
        altar.keyframe_insert("rotation_euler", frame=s1)

    elif preset_name == "cyber_city":
        for k in range(14):
            ang = (k / 14.0) * math.pi * 1.4 - 0.7 * math.pi
            rad = 1.6 + (k % 3) * 0.75
            h = 1.4 + (k % 5) * 0.55
            bx, by = rad * math.sin(ang), 1.4 + rad * math.cos(ang) * 0.65
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, by, -1.75 + h * 0.5))
            bldg = add_mesh(f"Tower_{idx}_{k}", root, m_met)
            bldg.scale = (0.34, 0.34, h)
            add_bevel(bldg, 0.01, 1)
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(bx, by, -1.75 + h + 0.04))
            trim = add_mesh(f"TowerTrim_{idx}_{k}", root, m_pri if k % 2 == 0 else m_sec)
            trim.scale = (0.36, 0.36, 0.06)
        bpy.ops.mesh.primitive_torus_add(major_radius=1.05, minor_radius=0.04, major_segments=48, minor_segments=12, location=(0.0, 0.45, 0.15))
        ring = add_mesh(f"HoloRing_{idx}", root, m_pri, smooth=True)
        ring.rotation_euler = (math.radians(90), 0.0, 0.0)
        ring.keyframe_insert("rotation_euler", frame=s0)
        ring.rotation_euler.y += math.radians(140)
        ring.keyframe_insert("rotation_euler", frame=s1)

    else:
        # forge_fire / blueprint dramatic centerpiece
        bpy.ops.mesh.primitive_torus_add(major_radius=1.18, minor_radius=0.07, major_segments=48, minor_segments=16, location=(0.0, 0.45, 0.15))
        ring = add_mesh(f"ForgeRing_{idx}", root, m_pri, smooth=True)
        ring.rotation_euler = (math.radians(80), 0.0, 0.0)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.45, location=(0.0, 0.45, 0.15))
        core = add_mesh(f"ForgeCore_{idx}", root, m_sec)
        for k in range(8):
            ang = (k / 8.0) * 2.0 * math.pi
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.85 * math.cos(ang), 0.8 + 1.45 * math.sin(ang), -0.95))
            col = add_mesh(f"Pillar_{idx}_{k}", root, m_met if k % 2 == 0 else m_sec)
            col.scale = (0.24, 0.24, 1.55 + 0.3 * (k % 2))
            add_bevel(col, 0.015, 2)
        ring.keyframe_insert("rotation_euler", frame=s0)
        ring.rotation_euler = (math.radians(80), math.radians(150), math.radians(40))
        ring.keyframe_insert("rotation_euler", frame=s1)
        core.keyframe_insert("rotation_euler", frame=s0)
        core.rotation_euler = (math.radians(160), math.radians(220), 0.0)
        core.keyframe_insert("rotation_euler", frame=s1)


def add_3d_particles(root, preset_name, idx, s0, s1):
    st = PRESETS.get(preset_name, PRESETS["cosmos"])
    m_dust = make_mat(f"Dust_{idx}", st["primary"], 0.1, 0.3, st["primary"], 2.8)
    for p_i in range(18):
        px = -1.2 + (p_i % 9) * 0.30 + (idx % 3) * 0.05
        py = -0.35 - (p_i % 4) * 0.22
        pz0 = -1.3 + (p_i % 6) * 0.45
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.02 + (p_i % 3) * 0.008, location=(px, py, pz0))
        dot = add_mesh(f"Dust_{idx}_{p_i}", root, m_dust)
        dot.keyframe_insert("location", frame=s0)
        dot.location = (px + 0.14 * math.sin(p_i), py, pz0 + 0.65)
        dot.keyframe_insert("location", frame=s1)


def build_story(cfg, cuts, total_frames, project_dir, samples, director=None):
    clear_scene()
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

    aspect = cfg.get("aspect", "9:16")
    if aspect == "16:9":
        scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
        plane_scale = (3.80, 2.14, 1.0)
    else:
        scene.render.resolution_x, scene.render.resolution_y = 1080, 1920
        plane_scale = (2.14, 3.80, 1.0)

    scene.render.resolution_percentage = 100
    scene.render.fps = 30
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.image_settings.file_format = "PNG"

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "Medium High Contrast"
    except Exception:
        pass

    default_preset = cfg.get("theme", "cosmos")
    st0 = PRESETS.get(default_preset, PRESETS["cosmos"])
    world = bpy.data.worlds.new("StoryWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (*st0["bg"], 1.0)
        bg.inputs["Strength"].default_value = 0.9

    for lname, loc, energy, col in (
        ("StoryKey", (2.2, -3.5, 4.2), 1050.0, (1.0, 0.97, 0.92)),
        ("StoryRim", (-2.4, 3.2, 3.4), 1400.0, st0["primary"]),
        ("StoryFill", (2.6, 2.4, 1.5), 700.0, st0["secondary"]),
    ):
        ld = bpy.data.lights.new(lname, type="AREA")
        ld.energy = energy
        ld.size = 3.6
        ld.color = col
        lo = bpy.data.objects.new(lname, ld)
        bpy.context.collection.objects.link(lo)
        lo.location = loc

    from mathutils import Euler, Vector

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 44.0
    cam = bpy.data.objects.new("Camera", cam_data)
    bpy.context.collection.objects.link(cam)
    cam.location = (0.0, -4.60, 0.0)
    scene.camera = cam

    def key_cam(frame, loc, target=(0.0, 0.0, 0.0), roll_deg=0.0, lens=44.0):
        cam.location = loc
        direction = Vector(target) - Vector(loc)
        rot_q = direction.to_track_quat("-Z", "Y")
        roll_q = Euler((0.0, 0.0, math.radians(roll_deg)), "XYZ").to_quaternion()
        cam.rotation_mode = "QUATERNION"
        cam.rotation_quaternion = rot_q @ roll_q
        cam.keyframe_insert("location", frame=frame)
        cam.keyframe_insert("rotation_quaternion", frame=frame)
        cam_data.lens = lens
        cam_data.keyframe_insert("lens", frame=frame)

    scenes_cfg = cfg.get("scenes") or [{"narration": b, "preset": default_preset} for b in (cfg.get("beats") or [])]
    shots_map = {int(s["scene"]): s for s in ((director or {}).get("shots") or [])}

    for idx, sc in enumerate(scenes_cfg):
        s0 = cuts[idx]
        s1 = (cuts[idx + 1] - 1) if (idx + 1) < len(cuts) else total_frames
        s1 = max(s0 + 1, s1)
        shot = shots_map.get(idx + 1, {})
        preset = sc.get("preset") or default_preset
        s_root = add_empty(f"StoryScene_{idx + 1}", None)

        img_rel = str(sc.get("image") or "").strip()
        img_abs = os.path.join(project_dir, img_rel) if img_rel else ""
        if img_abs and os.path.exists(img_abs):
            bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 0.0, 0.0))
            pl = add_mesh(f"SceneBackdrop_{idx + 1}", s_root, make_unlit_image_mat(f"ImgMat_{idx + 1}", img_abs))
            pl.rotation_euler = (math.radians(90), 0.0, 0.0)
            pl.scale = plane_scale
            pl.keyframe_insert("scale", frame=s0)
            motion = shot.get("shot_type") or sc.get("camera_motion") or ("push_in" if idx % 2 == 0 else "pan_right")
            if motion == "pull_out":
                pl.scale = (plane_scale[0] * 1.12, plane_scale[1] * 1.12, 1.0)
                pl.keyframe_insert("scale", frame=s0)
                pl.scale = plane_scale
                pl.keyframe_insert("scale", frame=s1)
            else:
                pl.scale = (plane_scale[0] * 1.10, plane_scale[1] * 1.10, 1.0)
                pl.keyframe_insert("scale", frame=s1)
            add_3d_particles(s_root, preset, idx, s0, s1)
        else:
            build_heavy_diorama(s_root, preset, idx, s0, s1)
            add_3d_particles(s_root, preset, idx, s0, s1)

        title_txt = str(sc.get("title") or "").strip()
        if title_txt:
            td = bpy.data.curves.new(f"TitleCurve_{idx + 1}", type="FONT")
            td.body = title_txt.upper()
            td.align_x = "CENTER"
            td.align_y = "CENTER"
            td.size = 0.14
            td.extrude = 0.015
            tobj = bpy.data.objects.new(f"SceneTitle_{idx + 1}", td)
            bpy.context.collection.objects.link(tobj)
            tobj.location = (0.0, -0.15, 1.48 if aspect == "9:16" else 0.85)
            tobj.rotation_euler = (math.radians(90), 0.0, 0.0)
            st_p = PRESETS.get(preset, PRESETS["cosmos"])
            tobj.data.materials.append(make_mat(f"TitleMat_{idx + 1}", (0.95, 0.97, 1.0), 0.2, 0.3, st_p["primary"], 1.5))
            tobj.parent = s_root

        if s0 > 1:
            key_vis(s_root, 1, True)
            key_vis(s_root, s0 - 1, True)
        key_vis(s_root, s0, False)
        key_vis(s_root, s1, False)
        if s1 < total_frames:
            key_vis(s_root, s1 + 1, True)

        # Heavy Director Camera Choreography
        motion = shot.get("shot_type") or sc.get("camera_motion") or "dutch_angle_push"
        r0 = float(shot.get("dutch_start_deg", 0.0))
        r1 = float(shot.get("dutch_end_deg", 0.0))
        mid_f = s0 + max(1, (s1 - s0) // 4)

        if motion == "dutch_angle_push":
            key_cam(s0, (0.0, -4.60, -0.08), (0.0, 0.3, 0.05), roll_deg=r0 or -4.0, lens=42.0)
            key_cam(s1, (0.0, -3.95, 0.10), (0.0, 0.3, 0.10), roll_deg=r1 or 1.5, lens=48.0)
        elif motion == "epic_crane_rise":
            key_cam(s0, (0.15, -4.55, -0.75), (0.0, 0.4, 0.15), roll_deg=0.0, lens=40.0)
            key_cam(s1, (-0.10, -4.10, 0.48), (0.0, 0.4, 0.10), roll_deg=0.0, lens=46.0)
        elif motion == "dramatic_orbit":
            side = 0.62 if idx % 2 == 0 else -0.62
            key_cam(s0, (-side, -4.55, 0.12), (0.0, 0.4, 0.05), roll_deg=0.0, lens=43.0)
            key_cam(s1, (side, -4.20, 0.25), (0.0, 0.4, 0.05), roll_deg=0.0, lens=45.0)
        elif motion == "whip_pan_cut":
            key_cam(s0, (-0.55 if idx % 2 == 0 else 0.55, -4.65, 0.0), (0.0, 0.3, 0.0), roll_deg=r0 or 3.5, lens=38.0)
            key_cam(mid_f, (0.0, -4.35, 0.04), (0.0, 0.3, 0.0), roll_deg=0.0, lens=44.0)
            key_cam(s1, (0.12 if idx % 2 == 0 else -0.12, -4.15, 0.08), (0.0, 0.3, 0.0), roll_deg=r1, lens=46.0)
        elif motion == "crash_zoom_drop":
            key_cam(s0, (0.0, -4.75, 0.0), (0.0, 0.3, 0.05), roll_deg=0.0, lens=36.0)
            key_cam(min(s1, s0 + 8), (0.0, -4.05, 0.05), (0.0, 0.3, 0.05), roll_deg=-2.0, lens=52.0)
            key_cam(s1, (0.0, -4.25, 0.08), (0.0, 0.3, 0.05), roll_deg=0.5, lens=48.0)
        elif motion == "pan_left":
            key_cam(s0, (0.28, -4.45, 0.05), (0.0, 0.3, 0.05))
            key_cam(s1, (-0.28, -4.30, 0.08), (0.0, 0.3, 0.05))
        elif motion == "pan_right":
            key_cam(s0, (-0.28, -4.45, 0.05), (0.0, 0.3, 0.05))
            key_cam(s1, (0.28, -4.30, 0.08), (0.0, 0.3, 0.05))
        else:
            key_cam(s0, (0.0, -4.60, 0.0), (0.0, 0.3, 0.05), lens=44.0)
            key_cam(s1, (0.0, -4.22, 0.08), (0.0, 0.3, 0.05), lens=47.0)

    build_bloom_compositor(scene)
    return scene


def main():
    args = parse_args()
    with open(args.config, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    with open(args.beats, "r", encoding="utf-8") as fh:
        edge = json.load(fh)
    meta = {}
    if args.meta and os.path.exists(args.meta):
        with open(args.meta, "r", encoding="utf-8") as fh:
            meta = json.load(fh)

    cuts = [int(c) for c in (edge.get("cuts_frames") or meta.get("cuts") or [1])]
    total_frames = int(meta.get("main_frames") or round(float(edge["total_duration_s"]) * 30))
    total_frames = max(total_frames, cuts[-1] + 15)

    director = None
    if args.director and os.path.exists(args.director):
        with open(args.director, "r", encoding="utf-8") as fh:
            director = json.load(fh)

    scene = build_story(cfg, cuts, total_frames, args.project_dir, args.samples, director=director)
    os.makedirs(args.out, exist_ok=True)

    if args.export_blend:
        try:
            bpy.ops.file.pack_all()
        except Exception:
            pass
        blend_path = os.path.abspath(args.export_blend)
        os.makedirs(os.path.dirname(blend_path), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        print(f"Exported story scene: {blend_path}")
        return

    if args.preview_only:
        prev_dir = os.path.join(args.out, "previews")
        os.makedirs(prev_dir, exist_ok=True)
        for i, c in enumerate(cuts[:5]):
            c_end = cuts[i + 1] - 1 if (i + 1) < len(cuts) else total_frames
            fno = min(total_frames, max(1, (c + c_end) // 2))
            scene.frame_set(fno)
            scene.render.filepath = os.path.join(prev_dir, f"preview_scene_{i + 1}.png")
            bpy.ops.render.render(write_still=True)
        return

    if args.frame_start is not None:
        scene.frame_start = max(1, args.frame_start)
    if args.frame_end is not None:
        scene.frame_end = min(total_frames, args.frame_end)

    scene.render.filepath = os.path.join(args.out, "frame_")
    bpy.ops.render.render(animation=True)
    print(f"Rendered story frames {scene.frame_start}..{scene.frame_end} -> {args.out}")


if __name__ == "__main__":
    main()
