"""Blender 5.x animated 3D Subscribe Outro (1080x1920, 30 fps, default 106 frames = 3.53s).

Supports an optional square PNG `--logo` for the top medallion, or builds a clean
procedural 3D chrome/gold mechanical gear + glowing YouTube badge emblem when no
logo file is provided.
"""

import argparse
import math
import os
import sys
import bmesh
import bpy


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_smooth(obj):
    if obj.type == "MESH":
        for poly in obj.data.polygons:
            poly.use_smooth = True


def add_bevel(obj, width=0.012, segments=2):
    bev = obj.modifiers.new(name="Bevel", type="BEVEL")
    bev.width = width
    bev.segments = segments
    bev.limit_method = "ANGLE"


def make_principled(
    name,
    color=(0.5, 0.5, 0.5, 1.0),
    metallic=0.0,
    roughness=0.4,
    emission=(0.0, 0.0, 0.0, 1.0),
    emission_strength=0.0,
    coat=0.0,
):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Emission Color"].default_value = emission
    bsdf.inputs["Emission Strength"].default_value = emission_strength
    bsdf.inputs["Coat Weight"].default_value = coat
    return mat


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


def make_logo_material(name="LogoEmblemMat", img_path=""):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.24
    bsdf.inputs["Coat Weight"].default_value = 0.45
    bsdf.inputs["Emission Strength"].default_value = 0.10

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(os.path.abspath(img_path))
    tex.extension = "EXTEND"

    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    return mat


def add_pill_ring_mesh(name, width=1.56, height=0.33, corner_r=0.155, thickness=0.011, mat=None):
    """Build an open pill-shaped ring loop matching the button silhouette for clean shockwave pulses."""
    hw = max(0.02, width * 0.5 - corner_r)
    hh = max(0.01, height * 0.5 - corner_r)
    r = min(corner_r, height * 0.49)

    loop = []
    arc_n = 12
    corners = [
        (hw, hh, 0.0, math.pi * 0.5),
        (-hw, hh, math.pi * 0.5, math.pi),
        (-hw, -hh, math.pi, math.pi * 1.5),
        (hw, -hh, math.pi * 1.5, math.pi * 2.0),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(arc_n + 1):
            a = a0 + (a1 - a0) * (i / float(arc_n))
            loop.append((cx + r * math.cos(a), cy + r * math.sin(a)))

    curve = bpy.data.curves.new(name + "_curve", type="CURVE")
    curve.dimensions = "3D"
    curve.fill_mode = "FULL"
    curve.bevel_depth = thickness
    curve.bevel_resolution = 4

    spline = curve.splines.new("POLY")
    spline.use_cyclic_u = True
    spline.points.add(len(loop) - 1)
    for i, (px, pz) in enumerate(loop):
        spline.points[i].co = (px, 0.0, pz, 1.0)

    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    if mat:
        obj.data.materials.append(mat)
    return obj


def add_pill_mesh(name, width=1.44, height=0.30, depth=0.10, corner_r=0.14, mat=None, bevel=0.012):
    """Build a stadium/rounded-rect 3D pill centered at origin, flat face facing -Y."""
    hw = max(0.02, width * 0.5 - corner_r)
    hh = max(0.01, height * 0.5 - corner_r)
    r = min(corner_r, height * 0.49)

    loop = []
    arc_n = 12
    corners = [
        (hw, hh, 0.0, math.pi * 0.5),
        (-hw, hh, math.pi * 0.5, math.pi),
        (-hw, -hh, math.pi, math.pi * 1.5),
        (hw, -hh, math.pi * 1.5, math.pi * 2.0),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(arc_n + 1):
            a = a0 + (a1 - a0) * (i / float(arc_n))
            loop.append((cx + r * math.cos(a), cy + r * math.sin(a)))

    curve = bpy.data.curves.new(name + "_curve", type="CURVE")
    curve.dimensions = "2D"
    curve.fill_mode = "BOTH"
    curve.extrude = max(0.004, depth * 0.5 - bevel)
    curve.bevel_depth = bevel
    curve.bevel_resolution = 3

    spline = curve.splines.new("POLY")
    spline.use_cyclic_u = True
    spline.points.add(len(loop) - 1)
    for i, (px, py) in enumerate(loop):
        spline.points[i].co = (px, py, 0.0, 1.0)

    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.rotation_euler = (math.radians(90), 0.0, 0.0)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target="MESH")
    obj = bpy.context.active_object
    obj.select_set(False)
    set_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    return obj


def add_triangle_mesh(name, size=0.055, depth=0.024, mat=None):
    """Build a right-pointing rounded YouTube play triangle facing -Y."""
    pts = [
        (-size * 0.68, size * 0.85),
        (size * 0.92, 0.0),
        (-size * 0.68, -size * 0.85),
    ]
    curve = bpy.data.curves.new(name + "_curve", type="CURVE")
    curve.dimensions = "2D"
    curve.fill_mode = "BOTH"
    curve.extrude = depth * 0.5
    curve.bevel_depth = 0.004
    curve.bevel_resolution = 2
    spline = curve.splines.new("POLY")
    spline.use_cyclic_u = True
    spline.points.add(len(pts) - 1)
    for i, (px, py) in enumerate(pts):
        spline.points[i].co = (px, py, 0.0, 1.0)

    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.rotation_euler = (math.radians(90), 0.0, 0.0)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target="MESH")
    obj = bpy.context.active_object
    obj.select_set(False)
    set_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    return obj


def add_logo_disc(name, radius=0.40, y_offset=-0.048, mat=None):
    """Build a circular UV-mapped face facing -Y so a square logo PNG maps cleanly upright."""
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    segs = 64
    center_v = bm.verts.new((0.0, y_offset, 0.0))
    ring_vs = []
    for i in range(segs):
        ang = (2.0 * math.pi * i) / segs
        x = radius * math.cos(ang)
        z = radius * math.sin(ang)
        ring_vs.append(bm.verts.new((x, y_offset, z)))

    for i in range(segs):
        v1 = ring_vs[i]
        v2 = ring_vs[(i + 1) % segs]
        face = bm.faces.new((center_v, v2, v1))
        for loop in face.loops:
            co = loop.vert.co
            u = 0.5 + co.x / (2.0 * radius)
            v = 0.5 + co.z / (2.0 * radius)
            loop[uv_layer].uv = (u, v)

    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    set_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    return obj


def add_procedural_emblem(
    parent,
    mat_dark_plate,
    mat_chrome,
    mat_gold,
    mat_cyan_trim,
    mat_red_btn,
    mat_white_text,
):
    """Build a crisp procedural 3D chrome/gold engineering gear + play badge emblem inside the medallion."""
    backing = add_cylinder(
        "EmblemBacking",
        radius=0.39,
        depth=0.056,
        location=(0.0, -0.016, 0.0),
        rotation=(math.radians(90), 0.0, 0.0),
        mat=mat_dark_plate,
        bevel=0.008,
    )
    backing.parent = parent

    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.315,
        minor_radius=0.012,
        location=(0.0, -0.046, 0.0),
        rotation=(math.radians(90), 0.0, 0.0),
    )
    cyan_ring = bpy.context.active_object
    cyan_ring.name = "EmblemCyanRing"
    set_smooth(cyan_ring)
    cyan_ring.data.materials.append(mat_cyan_trim)
    cyan_ring.parent = parent

    gear_root = bpy.data.objects.new("EmblemGearGroup", None)
    bpy.context.collection.objects.link(gear_root)
    gear_root.parent = parent

    gear_ring = add_cylinder(
        "EmblemGearBody",
        radius=0.225,
        depth=0.022,
        location=(0.0, -0.048, 0.0),
        rotation=(math.radians(90), 0.0, 0.0),
        mat=mat_gold,
        bevel=0.004,
    )
    gear_ring.parent = gear_root

    gear_hub = add_cylinder(
        "EmblemGearChromeHub",
        radius=0.175,
        depth=0.026,
        location=(0.0, -0.052, 0.0),
        rotation=(math.radians(90), 0.0, 0.0),
        mat=mat_chrome,
        bevel=0.004,
    )
    gear_hub.parent = gear_root

    teeth_count = 10
    for idx in range(teeth_count):
        ang = (2.0 * math.pi * idx) / teeth_count
        tx = 0.252 * math.cos(ang)
        tz = 0.252 * math.sin(ang)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(tx, -0.048, tz))
        tooth = bpy.context.active_object
        tooth.name = f"EmblemGearTooth_{idx:02d}"
        tooth.scale = (0.068, 0.020, 0.046)
        tooth.rotation_euler = (0.0, -ang, 0.0)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        add_bevel(tooth, width=0.004, segments=2)
        set_smooth(tooth)
        tooth.data.materials.append(mat_gold)
        tooth.parent = gear_root

    play_badge = add_pill_mesh(
        "EmblemPlayBadge",
        width=0.23,
        height=0.155,
        depth=0.028,
        corner_r=0.045,
        mat=mat_red_btn,
        bevel=0.007,
    )
    play_badge.location = (0.0, -0.064, 0.0)
    play_badge.parent = parent

    play_tri = add_triangle_mesh(
        "EmblemPlayTri",
        size=0.054,
        depth=0.018,
        mat=mat_white_text,
    )
    play_tri.location = (0.008, -0.079, 0.0)
    play_tri.parent = parent
    return gear_root


def add_text_3d(name, body, location=(0, 0, 0), rotation=(0, 0, 0), size=0.12, extrude=0.012, bevel=0.002, mat=None):
    curve = bpy.data.curves.new(name=name + "_curve", type="FONT")
    curve.body = body
    curve.size = size
    curve.extrude = extrude
    curve.bevel_depth = bevel
    curve.bevel_resolution = 2
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = rotation
    if mat:
        obj.data.materials.append(mat)
    return obj


def add_cylinder(name, radius=0.1, depth=0.1, location=(0, 0, 0), rotation=(0, 0, 0), mat=None, vertices=64, bevel=0.012):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    set_smooth(obj)
    if bevel > 0:
        add_bevel(obj, width=bevel, segments=3)
    if mat:
        obj.data.materials.append(mat)
    return obj


def add_notification_bell(name, mat_gold, mat_clapper):
    """Build a sculpted 3D golden notification bell whose origin sits at its top pivot loop."""
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)

    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.022, minor_radius=0.007, location=(0.0, 0.0, 0.0), rotation=(math.radians(90), 0.0, 0.0)
    )
    ring = bpy.context.active_object
    ring.name = name + "_Ring"
    set_smooth(ring)
    ring.data.materials.append(mat_gold)
    ring.parent = root

    mesh = bpy.data.meshes.new(name + "_BodyMesh")
    bm = bmesh.new()
    profile = [
        (0.001, -0.018),
        (0.032, -0.022),
        (0.056, -0.045),
        (0.064, -0.095),
        (0.088, -0.132),
        (0.096, -0.145),
        (0.078, -0.148),
        (0.054, -0.125),
    ]
    verts = [bm.verts.new((r, 0.0, z)) for r, z in profile]
    edges = [bm.edges.new((verts[i], verts[i + 1])) for i in range(len(verts) - 1)]
    bmesh.ops.spin(
        bm,
        geom=verts + edges,
        cent=(0.0, 0.0, 0.0),
        axis=(0.0, 0.0, 1.0),
        angle=math.radians(360.0),
        steps=40,
    )
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.to_mesh(mesh)
    bm.free()
    body = bpy.data.objects.new(name + "_Body", mesh)
    bpy.context.collection.objects.link(body)
    set_smooth(body)
    body.data.materials.append(mat_gold)
    body.parent = root

    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.024, location=(0.0, 0.0, -0.152))
    clapper = bpy.context.active_object
    clapper.name = name + "_Clapper"
    set_smooth(clapper)
    clapper.data.materials.append(mat_clapper)
    clapper.parent = root
    return root


def add_pointer_cursor(name, mat_white, mat_edge):
    """Build a sharp 3D mouse pointer arrow whose tip sits near (0, 0, 0) facing -Y camera."""
    pts = [
        (0.0, 0.0),
        (0.0, -0.22),
        (0.055, -0.175),
        (0.105, -0.265),
        (0.145, -0.245),
        (0.095, -0.155),
        (0.165, -0.145),
    ]

    def _make_arrow_layer(layer_name, extrude_val, bevel_val, z_shift, mat):
        curve = bpy.data.curves.new(layer_name + "_curve", type="CURVE")
        curve.dimensions = "2D"
        curve.fill_mode = "BOTH"
        curve.extrude = extrude_val
        curve.bevel_depth = bevel_val
        curve.bevel_resolution = 2
        spline = curve.splines.new("POLY")
        spline.use_cyclic_u = True
        spline.points.add(len(pts) - 1)
        for i, (px, py) in enumerate(pts):
            spline.points[i].co = (px, py, z_shift, 1.0)
        layer_obj = bpy.data.objects.new(layer_name, curve)
        bpy.context.collection.objects.link(layer_obj)
        layer_obj.rotation_euler = (math.radians(90), math.radians(16), 0.0)
        bpy.context.view_layer.objects.active = layer_obj
        layer_obj.select_set(True)
        bpy.ops.object.convert(target="MESH")
        layer_obj = bpy.context.active_object
        layer_obj.select_set(False)
        set_smooth(layer_obj)
        layer_obj.data.materials.append(mat)
        return layer_obj

    front = _make_arrow_layer(name, 0.012, 0.003, 0.0, mat_white)
    back = _make_arrow_layer(name + "_Border", 0.010, 0.0085, -0.006, mat_edge)
    root = bpy.data.objects.new(name + "_Root", None)
    bpy.context.collection.objects.link(root)
    front.parent = root
    back.parent = root
    return root


def elastic_out(t: float) -> float:
    """Smooth playful overshoot curve for 0<=t<=1."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return 1.0 - math.pow(2.0, -9.0 * t) * math.cos(t * 2.6 * math.pi)


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def build_outro_scene(
    brand="EXPLAINER LAB",
    tagline="3D MECHANICS",
    cta="SUBSCRIBE NOW",
    done_label="SUBSCRIBED",
    logo_path="",
    total_frames=106,
    fps=30,
):
    clear_scene()
    scene = bpy.context.scene
    # Cloud compat (Blender 5.0): engine id renamed to BLENDER_EEVEE_NEXT in 4.2+
    try:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    except Exception:
        scene.render.engine = "BLENDER_EEVEE"
    # NOTE: this 16 is only a build-time default — main() overwrites it with
    # scene.eevee.taa_render_samples = args.samples (--samples; the workflow
    # passes its SAMPLES input, default 12 since v7) right after
    # build_outro_scene returns.
    scene.eevee.taa_render_samples = 16
    # v7: raytracing OFF on CI / software GL (llvmpipe) — the 106-frame outro
    # must finish in minutes inside the finish/outro job, and raytracing
    # under software GL is what blew the timeout. A local GPU machine keeps
    # the prettier raytraced look.
    try:
        scene.eevee.use_raytracing = not (
            os.environ.get("CI") or os.environ.get("LIBGL_ALWAYS_SOFTWARE"))
    except Exception:
        pass
    if os.environ.get("CI") or os.environ.get("LIBGL_ALWAYS_SOFTWARE"):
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
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = total_frames

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.12, 0.24, 0.44, 1.0)
    bg.inputs["Strength"].default_value = 0.92

    # Materials
    mat_grid = make_blueprint_grid_material("BlueprintGrid")
    mat_chrome = make_principled("ChromeCoin", (0.86, 0.89, 0.94, 1.0), metallic=0.98, roughness=0.14)
    mat_gold = make_principled(
        "GlowingGold",
        (0.96, 0.62, 0.08, 1.0),
        metallic=0.92,
        roughness=0.18,
        emission=(1.0, 0.64, 0.10, 1.0),
        emission_strength=0.45,
    )
    mat_dark_plate = make_principled("DarkPlate", (0.06, 0.08, 0.12, 1.0), metallic=0.65, roughness=0.28, coat=0.3)
    mat_cyan_trim = make_principled(
        "CyanTrim",
        (0.20, 0.68, 1.0, 1.0),
        roughness=0.2,
        emission=(0.28, 0.76, 1.0, 1.0),
        emission_strength=1.8,
    )
    mat_emerald_trim = make_principled(
        "EmeraldTrim",
        (0.08, 0.90, 0.36, 1.0),
        roughness=0.2,
        emission=(0.10, 0.95, 0.40, 1.0),
        emission_strength=1.6,
    )
    mat_red_btn = make_principled(
        "YTSubscribeRed",
        (0.72, 0.004, 0.008, 1.0),
        metallic=0.08,
        roughness=0.22,
        emission=(0.76, 0.0, 0.005, 1.0),
        emission_strength=0.70,
        coat=0.65,
    )
    mat_subscribed_btn = make_principled(
        "SubscribedSlate",
        (0.08, 0.11, 0.16, 1.0),
        metallic=0.40,
        roughness=0.25,
        emission=(0.04, 0.08, 0.12, 1.0),
        emission_strength=0.20,
        coat=0.4,
    )
    mat_white_text = make_principled(
        "PureWhiteText",
        (0.98, 0.99, 1.0, 1.0),
        roughness=0.22,
        emission=(0.98, 0.99, 1.0, 1.0),
        emission_strength=0.85,
    )
    mat_yt_icon_red = make_principled(
        "YTIconRed",
        (0.72, 0.004, 0.008, 1.0),
        roughness=0.22,
        emission=(0.76, 0.0, 0.005, 1.0),
        emission_strength=0.65,
    )
    mat_shockwave = make_principled(
        "ClickShockwave",
        (1.0, 0.86, 0.25, 1.0),
        roughness=0.1,
        emission=(1.0, 0.85, 0.24, 1.0),
        emission_strength=3.6,
    )
    mat_cursor_white = make_principled(
        "CursorWhite",
        (1.0, 1.0, 1.0, 1.0),
        roughness=0.15,
        emission=(1.0, 1.0, 1.0, 1.0),
        emission_strength=0.9,
        coat=0.8,
    )
    mat_cursor_dark = make_principled("CursorBorder", (0.04, 0.05, 0.08, 1.0), roughness=0.4)

    # Blueprint Grid Stage
    bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0, 0, -1.30))
    floor = bpy.context.active_object
    floor.name = "BlueprintFloor"
    floor.data.materials.append(mat_grid)

    bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0, 3.8, 2.2), rotation=(math.radians(90), 0, 0))
    wall = bpy.context.active_object
    wall.name = "BlueprintWall"
    wall.data.materials.append(mat_grid)

    # 1. MEDALLION EMBLEM (Top-Center z=+0.74)
    medallion_pivot = bpy.data.objects.new("MedallionPivot", None)
    bpy.context.collection.objects.link(medallion_pivot)
    medallion_pivot.location = (0.0, 0.0, 0.74)

    coin_rim = add_cylinder(
        "MedallionRim",
        radius=0.43,
        depth=0.078,
        location=(0.0, 0.0, 0.0),
        rotation=(math.radians(90), 0, 0),
        mat=mat_chrome,
        bevel=0.014,
    )
    coin_rim.parent = medallion_pivot

    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.455,
        minor_radius=0.022,
        location=(0.0, 0.0, 0.0),
        rotation=(math.radians(90), 0.0, 0.0),
    )
    halo = bpy.context.active_object
    halo.name = "MedallionGoldHalo"
    set_smooth(halo)
    halo.data.materials.append(mat_gold)
    halo.parent = medallion_pivot

    gear_root = None
    has_logo = bool(logo_path and os.path.isfile(logo_path))
    if has_logo:
        mat_logo = make_logo_material("LogoEmblemMat", img_path=logo_path)
        logo_disc = add_logo_disc("MedallionLogoFace", radius=0.395, y_offset=-0.046, mat=mat_logo)
        logo_disc.parent = medallion_pivot
    else:
        gear_root = add_procedural_emblem(
            medallion_pivot,
            mat_dark_plate=mat_dark_plate,
            mat_chrome=mat_chrome,
            mat_gold=mat_gold,
            mat_cyan_trim=mat_cyan_trim,
            mat_red_btn=mat_red_btn,
            mat_white_text=mat_white_text,
        )

    # 2. NAMEPLATE + BRAND TITLE (Mid-Upper z=+0.08)
    name_pivot = bpy.data.objects.new("NamePivot", None)
    bpy.context.collection.objects.link(name_pivot)
    name_pivot.location = (0.0, 0.0, 0.08)

    name_trim = add_pill_mesh("NameTrim", width=1.58, height=0.34, depth=0.045, corner_r=0.15, mat=mat_cyan_trim, bevel=0.012)
    name_trim.location = (0.0, 0.022, 0.0)
    name_trim.parent = name_pivot

    name_plate = add_pill_mesh("NamePlate", width=1.52, height=0.285, depth=0.085, corner_r=0.13, mat=mat_dark_plate, bevel=0.014)
    name_plate.parent = name_pivot

    brand_str = brand.strip() or "EXPLAINER LAB"
    brand_size = min(0.138, 0.138 * 13.0 / max(13, len(brand_str)))
    name_text = add_text_3d(
        "ChannelTitle",
        brand_str,
        location=(0.0, -0.056, 0.005),
        rotation=(math.radians(90), 0.0, 0.0),
        size=brand_size,
        extrude=0.014,
        bevel=0.0025,
        mat=mat_white_text,
    )
    name_text.parent = name_pivot

    tag_str = tagline.strip() or "3D MECHANICS"
    tag_size = min(0.058, 0.058 * 20.0 / max(20, len(tag_str)))
    sub_text = add_text_3d(
        "ChannelTagline",
        tag_str,
        location=(0.0, -0.032, -0.225),
        rotation=(math.radians(90), 0.0, 0.0),
        size=tag_size,
        extrude=0.006,
        bevel=0.001,
        mat=mat_cyan_trim,
    )
    sub_text.parent = name_pivot

    # 3. HERO CTA -> DONE BUTTON (Lower-Mid z=-0.48)
    btn_pivot = bpy.data.objects.new("BtnPivot", None)
    bpy.context.collection.objects.link(btn_pivot)
    btn_pivot.location = (0.0, 0.0, -0.48)

    state_a = bpy.data.objects.new("SubStateBefore", None)
    bpy.context.collection.objects.link(state_a)
    state_a.parent = btn_pivot

    red_pill = add_pill_mesh("SubRedPill", width=1.56, height=0.33, depth=0.11, corner_r=0.155, mat=mat_red_btn, bevel=0.016)
    red_pill.parent = state_a

    yt_badge = add_pill_mesh("YTPlayBadge", width=0.21, height=0.145, depth=0.025, corner_r=0.042, mat=mat_white_text, bevel=0.006)
    yt_badge.location = (-0.56, -0.060, 0.0)
    yt_badge.parent = state_a

    yt_tri = add_triangle_mesh("YTPlayTri", size=0.046, depth=0.020, mat=mat_yt_icon_red)
    yt_tri.location = (-0.555, -0.073, 0.0)
    yt_tri.parent = state_a

    cta_str = cta.strip() or "SUBSCRIBE NOW"
    cta_size = min(0.116, 0.116 * 13.0 / max(13, len(cta_str)))
    sub_now_text = add_text_3d(
        "SubscribeNowText",
        cta_str,
        location=(0.09, -0.068, 0.003),
        rotation=(math.radians(90), 0.0, 0.0),
        size=cta_size,
        extrude=0.012,
        bevel=0.002,
        mat=mat_white_text,
    )
    sub_now_text.parent = state_a

    state_b = bpy.data.objects.new("SubStateAfter", None)
    bpy.context.collection.objects.link(state_b)
    state_b.parent = btn_pivot

    slate_trim = add_pill_mesh("SubSlateTrim", width=1.61, height=0.37, depth=0.045, corner_r=0.175, mat=mat_emerald_trim, bevel=0.012)
    slate_trim.location = (0.0, 0.024, 0.0)
    slate_trim.parent = state_b

    slate_pill = add_pill_mesh("SubSlatePill", width=1.56, height=0.33, depth=0.11, corner_r=0.155, mat=mat_subscribed_btn, bevel=0.016)
    slate_pill.parent = state_b

    done_str = done_label.strip() or "SUBSCRIBED"
    done_size = min(0.124, 0.124 * 10.0 / max(10, len(done_str)))
    subscribed_text = add_text_3d(
        "SubscribedText",
        done_str,
        location=(-0.09, -0.068, 0.003),
        rotation=(math.radians(90), 0.0, 0.0),
        size=done_size,
        extrude=0.012,
        bevel=0.002,
        mat=mat_white_text,
    )
    subscribed_text.parent = state_b

    bell_pivot = add_notification_bell("GoldBell", mat_gold=mat_gold, mat_clapper=mat_white_text)
    bell_pivot.location = (0.52, -0.090, 0.075)
    bell_pivot.parent = state_b

    ring_wave = add_pill_ring_mesh(
        "ClickShockwave",
        width=1.58,
        height=0.34,
        corner_r=0.16,
        thickness=0.011,
        mat=mat_shockwave,
    )
    ring_wave.location = (0.0, -0.075, -0.48)

    # 4. GLOSSY 3D ARROW CURSOR
    cursor = add_pointer_cursor("PointerCursor", mat_white=mat_cursor_white, mat_edge=mat_cursor_dark)

    # STUDIO LIGHTING
    bpy.ops.object.light_add(type="AREA", location=(-1.8, -3.6, 4.0))
    key_light = bpy.context.active_object
    key_light.data.energy = 380.0
    key_light.data.size = 4.2
    key_light.rotation_euler = (math.radians(52), 0, math.radians(-24))

    bpy.ops.object.light_add(type="AREA", location=(2.4, -2.2, 2.2))
    rim_light = bpy.context.active_object
    rim_light.data.energy = 190.0
    rim_light.data.size = 3.2
    rim_light.data.color = (0.78, 0.90, 1.0)
    rim_light.rotation_euler = (math.radians(65), 0, math.radians(48))

    bpy.ops.object.light_add(type="POINT", location=(-1.2, -1.1, 0.25))
    sweep_light = bpy.context.active_object
    sweep_light.data.energy = 65.0
    sweep_light.data.color = (1.0, 0.96, 0.86)

    # CAMERA
    cam_target = bpy.data.objects.new("CamTarget", None)
    bpy.context.collection.objects.link(cam_target)
    cam_target.location = (0.0, 0.0, 0.14)

    bpy.ops.object.camera_add(location=(0.0, -4.65, 0.14))
    cam = bpy.context.active_object
    cam.data.lens = 44.0
    scene.camera = cam
    track = cam.constraints.new(type="TRACK_TO")
    track.target = cam_target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    def key_vis(obj, frame, hide):
        obj.hide_render = hide
        obj.hide_viewport = hide
        obj.keyframe_insert("hide_render", frame=frame)
        obj.keyframe_insert("hide_viewport", frame=frame)

    click_swap = max(20, min(total_frames - 10, round(total_frames * (52.0 / 106.0))))
    for f, show_a in [(1, True), (click_swap - 1, True), (click_swap, False), (total_frames, False)]:
        key_vis(state_a, f, not show_a)
        for ch in state_a.children_recursive:
            key_vis(ch, f, not show_a)
        key_vis(state_b, f, show_a)
        for ch in state_b.children_recursive:
            key_vis(ch, f, show_a)

    # Map current frame onto canonical 1..106 timing so custom total_frames scale proportionally
    scale_to_106 = 105.0 / max(1, total_frames - 1)
    for f in range(1, total_frames + 1):
        fn = 1.0 + (f - 1) * scale_to_106

        cam_y = -4.92 + 0.34 * ease_in_out((fn - 1.0) / 22.0) - 0.08 * ((fn - 1.0) / 106.0)
        cam.location = (0.0, cam_y, 0.14)
        cam.keyframe_insert("location", frame=f)

        sweep_x = -1.6 + 3.2 * ((fn % 68.0) / 68.0)
        sweep_light.location = (sweep_x, -1.1, 0.28)
        sweep_light.keyframe_insert("location", frame=f)

        # 1. Medallion: elastic pop-in + floating spin tilt (plus smooth gear rotation when procedural)
        m_t = min(1.0, (fn - 1.0) / 17.0)
        m_s = max(0.001, elastic_out(m_t))
        m_z = 0.74 + (0.018 * math.sin(fn * 0.10) if fn > 18.0 else 0.0)
        m_rz = math.radians(32.0 * (1.0 - m_s)) + math.radians(6.5 * math.sin(fn * 0.09))
        medallion_pivot.location = (0.0, 0.0, m_z)
        medallion_pivot.scale = (m_s, m_s, m_s)
        medallion_pivot.rotation_euler = (0.0, 0.0, m_rz)
        medallion_pivot.keyframe_insert("location", frame=f)
        medallion_pivot.keyframe_insert("scale", frame=f)
        medallion_pivot.keyframe_insert("rotation_euler", frame=f)

        if gear_root is not None:
            gear_root.rotation_euler = (0.0, math.radians((fn - 1.0) * 1.4), 0.0)
            gear_root.keyframe_insert("rotation_euler", frame=f)

        # 2. Brand Nameplate
        n_t = max(0.0, min(1.0, (fn - 5.0) / 18.0))
        n_s = max(0.001, elastic_out(n_t))
        n_y = -0.35 * (1.0 - ease_in_out(n_t))
        name_pivot.location = (0.0, n_y, 0.08)
        name_pivot.scale = (n_s, n_s, n_s)
        name_pivot.keyframe_insert("location", frame=f)
        name_pivot.keyframe_insert("scale", frame=f)

        # 3. CTA -> Done Button
        b_t = max(0.0, min(1.0, (fn - 10.0) / 18.0))
        b_s = max(0.001, elastic_out(b_t))
        b_y = 0.0
        if 28.0 <= fn < 47.0:
            b_s *= 1.0 + 0.045 * abs(math.sin((fn - 28.0) * 0.25))
        elif 47.0 <= fn <= 52.0:
            press = ease_in_out((fn - 47.0) / 4.0)
            b_s *= 1.0 - 0.11 * press
            b_y = 0.065 * press
        elif 52.0 < fn <= 66.0:
            rebound = elastic_out((fn - 52.0) / 14.0)
            b_s *= 0.90 + 0.10 * rebound
            b_y = 0.055 * (1.0 - rebound)

        btn_pivot.location = (0.0, b_y, -0.48)
        btn_pivot.scale = (b_s, b_s, b_s)
        btn_pivot.keyframe_insert("location", frame=f)
        btn_pivot.keyframe_insert("scale", frame=f)

        if f >= click_swap:
            dt = (f - click_swap) / float(max(1, fps))
            bell_ang = math.radians(28.0) * math.exp(-dt * 4.2) * math.sin(dt * 30.0)
            bell_pivot.rotation_euler = (0.0, bell_ang, 0.0)
        else:
            bell_pivot.rotation_euler = (0.0, 0.0, 0.0)
        bell_pivot.keyframe_insert("rotation_euler", frame=f)

        if 49.0 <= fn <= 66.0:
            wt = (fn - 49.0) / 17.0
            ring_wave.hide_render = False
            ring_wave.hide_viewport = False
            s_ring = 1.0 + 0.24 * wt
            ring_wave.scale = (s_ring, 1.0, s_ring * 1.15)
            ring_wave.keyframe_insert("scale", frame=f)
        else:
            ring_wave.hide_render = True
            ring_wave.hide_viewport = True
        ring_wave.keyframe_insert("hide_render", frame=f)
        ring_wave.keyframe_insert("hide_viewport", frame=f)

        # 4. Cursor Glide -> Click -> Exit
        hide_cur = fn < 22.0 or fn > 86.0
        key_vis(cursor, f, hide_cur)
        for ch in cursor.children_recursive:
            key_vis(ch, f, hide_cur)

        if not hide_cur:
            if fn <= 44.0:
                ct = ease_in_out((fn - 22.0) / 22.0)
                cx = 0.85 + (0.34 - 0.85) * ct
                cz = -1.15 + (-0.56 - (-1.15)) * ct + 0.08 * math.sin(ct * math.pi)
                cy = -0.22 + (-0.16 - (-0.22)) * ct
                cs = 1.0
            elif fn <= 52.0:
                ct = math.sin(((fn - 44.0) / 8.0) * math.pi)
                cx = 0.34
                cz = -0.56 + 0.02 * ct
                cy = -0.16 + 0.06 * ct
                cs = 1.0 - 0.14 * ct
            elif fn <= 62.0:
                cx, cy, cz, cs = 0.34, -0.16, -0.56, 1.0
            else:
                ct = ease_in_out((fn - 62.0) / 24.0)
                cx = 0.34 + (0.95 - 0.34) * ct
                cz = -0.56 + (-1.20 - (-0.56)) * ct
                cy = -0.16 - 0.10 * ct
                cs = max(0.01, 1.0 - 0.85 * ct)

            cursor.location = (cx, cy, cz)
            cursor.scale = (cs, cs, cs)
            cursor.keyframe_insert("location", frame=f)
            cursor.keyframe_insert("scale", frame=f)


def main():
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--brand", default="EXPLAINER LAB")
    parser.add_argument("--tagline", default="3D MECHANICS")
    parser.add_argument("--cta", default="SUBSCRIBE NOW")
    parser.add_argument("--done-label", default="SUBSCRIBED")
    parser.add_argument("--logo", default="")
    parser.add_argument("--total-frames", type=int, default=106)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--samples", type=int, default=16)
    parser.add_argument("--frame-start", type=int, default=None)
    parser.add_argument("--frame-end", type=int, default=None)
    parser.add_argument("--preview-only", action="store_true")
    args = parser.parse_args(argv)

    os.makedirs(args.out_dir, exist_ok=True)
    build_outro_scene(
        brand=args.brand,
        tagline=args.tagline,
        cta=args.cta,
        done_label=args.done_label,
        logo_path=args.logo,
        total_frames=args.total_frames,
        fps=args.fps,
    )
    scene = bpy.context.scene
    scene.eevee.taa_render_samples = args.samples
    scene.render.image_settings.file_format = "PNG"

    if args.preview_only:
        preview_frames = [
            ("outro_1_enter", min(args.total_frames, max(1, round(args.total_frames * 18 / 106)))),
            ("outro_2_hover", min(args.total_frames, max(1, round(args.total_frames * 44 / 106)))),
            ("outro_3_click_ring", min(args.total_frames, max(1, round(args.total_frames * 56 / 106)))),
            ("outro_4_subscribed", min(args.total_frames, max(1, round(args.total_frames * 90 / 106)))),
        ]
        for label, fno in preview_frames:
            scene.frame_set(fno)
            scene.render.filepath = os.path.join(args.out_dir, f"preview_{label}.png")
            bpy.ops.render.render(write_still=True)
            print(f"Rendered preview {label} at frame {fno}")
    else:
        frames_dir = os.path.join(args.out_dir, "frames")
        os.makedirs(frames_dir, exist_ok=True)
        if args.frame_start is not None:
            scene.frame_start = max(1, args.frame_start)
        if args.frame_end is not None:
            scene.frame_end = min(args.total_frames, args.frame_end)
        scene.render.filepath = os.path.join(frames_dir, "frame_")
        bpy.ops.render.render(animation=True)
        print(f"Rendered outro sequence into: {frames_dir}")


if __name__ == "__main__":
    main()
