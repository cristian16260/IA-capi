"""
Generates a seamless, stylized organic 3D Capybara salesperson (.blend + .glb)
using Blender 5.3 Python API (bpy):
1. Watertight organic body built from overlapping sculpt meshes + Voxel Remesh + Smooth
2. Vertex-painted smooth belly, rosy cheeks, snout gradient, nose, nostrils & smile crease
3. Clean parametric tailored navy vest, crisp white collar & beveled tie
4. Real 3D mouth pocket + Shape Keys (mouthOpen, mouthO, mouthSmile)
5. Glossy eyes + articulated blinking eyelids (vertex-group skinned, zero bone-tail shift)
6. Armature rig + 4 animation actions (Idle, Listening, Talking, Happy)
"""

import math
from pathlib import Path
import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT_DIR = Path(r"c:\Proyectos\Avatar-IA")
OUT_GLB = ROOT_DIR / "frontend" / "public" / "models" / "capybara.glb"
OUT_BLEND = ROOT_DIR / "assets" / "capybara.blend"
SCRATCH_DIR = Path(
    r"C:\Users\User\.gemini\antigravity\brain\cd69a48a-6157-44e5-8075-e5e750748306\scratch"
)
OUT_PREVIEW_IDLE = SCRATCH_DIR / "blender_preview_idle.png"
OUT_PREVIEW_TALK = SCRATCH_DIR / "blender_preview_talk.png"

OUT_GLB.parent.mkdir(parents=True, exist_ok=True)
OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
SCRATCH_DIR.mkdir(parents=True, exist_ok=True)


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def srgb_to_linear(hex_str: str) -> tuple[float, float, float, float]:
    hex_str = hex_str.lstrip("#")
    r, g, b = (int(hex_str[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def to_lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (to_lin(r), to_lin(g), to_lin(b), 1.0)


def lerp_col(a: tuple[float, ...], b: tuple[float, ...], t: float) -> tuple[float, float, float, float]:
    t = max(0.0, min(1.0, t))
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
        1.0,
    )


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def make_pbr_material(
    name: str,
    hex_color: str,
    roughness: float = 0.82,
    sheen: float = 0.35,
    use_vcol: bool = False,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.08
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = sheen
        bsdf.inputs["Sheen Roughness"].default_value = 0.72

    if use_vcol:
        vcol = nt.nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Col"
        nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = srgb_to_linear(hex_color)
    return mat


def add_ellipsoid_part(
    bm: bmesh.types.BMesh,
    loc: tuple[float, float, float],
    scale: tuple[float, float, float],
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> None:
    ret = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    mat = (
        Matrix.Translation(loc)
        @ Euler(rot, "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
    )
    bmesh.ops.transform(bm, matrix=mat, verts=ret["verts"])


def add_capsule_part(
    bm: bmesh.types.BMesh,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    r0: float,
    r1: float,
    steps: int = 24,
) -> None:
    v0, v1 = Vector(p0), Vector(p1)
    for i in range(steps + 1):
        t = i / steps
        p = v0.lerp(v1, t)
        r = r0 + (r1 - r0) * t
        add_ellipsoid_part(bm, (p.x, p.y, p.z), (r, r, r))


def create_remeshed_capybara_body() -> bpy.types.Object:
    """
    Combines plump torso, head, cheeks, snout, chin, ears, legs, and feet into ONE
    seamless watertight surface via Voxel Remesh + Smooth.
    (Arms are separate smooth capsules tucked cleanly into vest armholes so they wave freely
    without creating bumps through the vest.)
    """
    bm = bmesh.new()

    # 1. Chubby pear torso (Z: 0.16 .. 1.15)
    add_ellipsoid_part(bm, (0.0, -0.02, 0.52), (0.48, 0.42, 0.42))
    add_ellipsoid_part(bm, (0.0, -0.01, 0.78), (0.43, 0.38, 0.35))
    add_ellipsoid_part(bm, (0.0, 0.0, 1.02), (0.34, 0.30, 0.25))

    # 2. Plump Capybara head + cheeks + smooth muzzle (Z: 1.15 .. 1.82)
    add_ellipsoid_part(bm, (0.0, -0.02, 1.46), (0.39, 0.36, 0.34))
    add_ellipsoid_part(bm, (-0.17, -0.07, 1.37), (0.24, 0.23, 0.20))
    add_ellipsoid_part(bm, (0.17, -0.07, 1.37), (0.24, 0.23, 0.20))
    # Smooth unified muzzle & nose bridge (no narrow chin protrusion)
    add_ellipsoid_part(bm, (0.0, -0.21, 1.39), (0.23, 0.22, 0.19))
    add_ellipsoid_part(bm, (0.0, -0.17, 1.50), (0.15, 0.17, 0.12))

    # 3. Rounded ears firmly seated on top-sides of head
    for side in (-1, 1):
        add_ellipsoid_part(
            bm,
            (side * 0.28, 0.02, 1.72),
            (0.085, 0.052, 0.10),
            rot=(0.18, side * 0.35, side * -0.15),
        )

    # 4. Stubby legs & rounded feet resting firmly on Z=0
    for side in (-1, 1):
        add_capsule_part(bm, (side * 0.19, 0.0, 0.34), (side * 0.19, -0.02, 0.10), 0.135, 0.105, steps=16)
        add_ellipsoid_part(bm, (side * 0.19, -0.08, 0.065), (0.11, 0.165, 0.068))

    mesh = bpy.data.meshes.new("CapybaraRawMesh")
    bm.to_mesh(mesh)
    bm.free()

    body = bpy.data.objects.new("CapybaraBody", mesh)
    bpy.context.collection.objects.link(body)
    bpy.context.view_layer.objects.active = body
    body.select_set(True)

    body.data.remesh_voxel_size = 0.013
    body.data.use_remesh_preserve_volume = True
    bpy.ops.object.voxel_remesh()

    bm = bmesh.new()
    bm.from_mesh(body.data)
    for _ in range(4):
        bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)

    for v in bm.verts:
        co = v.co
        if co.z < 0.0:
            v.co.z = 0.0
        if co.y < -0.34 and abs(co.x) < 0.014 and 1.325 < co.z < 1.40:
            co.y += 0.005 * (1.0 - abs(co.x) / 0.014)

    bm.to_mesh(body.data)
    bm.free()

    for poly in body.data.polygons:
        poly.use_smooth = True

    return body


def smile_curve_z(x: float) -> float:
    ax = abs(x)
    return 1.318 - 0.009 * math.sin((ax / 0.08) * math.pi) + 0.016 * (ax / 0.11) ** 2


def paint_capybara_vertex_colors(body: bpy.types.Object) -> None:
    mesh = body.data
    if "Col" not in mesh.color_attributes:
        mesh.color_attributes.new(name="Col", type="BYTE_COLOR", domain="CORNER")
    col_layer = mesh.color_attributes["Col"].data

    c_fur = srgb_to_linear("#c48855")
    c_fur_dark = srgb_to_linear("#895833")
    c_belly = srgb_to_linear("#ebd0b0")
    c_snout = srgb_to_linear("#d9b186")
    c_nose = srgb_to_linear("#7a533d")
    c_nostril = srgb_to_linear("#26160f")
    c_blush = srgb_to_linear("#ea8c84")
    c_crease = srgb_to_linear("#4a251a")

    verts = mesh.vertices
    for poly in mesh.polygons:
        for loop_idx in poly.loop_indices:
            v = verts[mesh.loops[loop_idx].vertex_index].co
            col = c_fur

            # 1. Cream belly oval on front torso
            if v.y < -0.05 and 0.16 < v.z < 1.08:
                belly_d = math.sqrt((v.x / 0.30) ** 2 + ((v.z - 0.56) / 0.41) ** 2)
                w = 1.0 - smoothstep(0.70, 1.05, belly_d)
                front_w = smoothstep(-0.08, -0.22, v.y)
                col = lerp_col(col, c_belly, w * front_w)

            # 2. Snout & lower chin warm cream-tan
            if v.y < -0.22 and 1.18 < v.z < 1.54:
                snout_d = math.sqrt((v.x / 0.21) ** 2 + ((v.z - 1.35) / 0.16) ** 2)
                w = 1.0 - smoothstep(0.55, 1.05, snout_d)
                col = lerp_col(col, c_snout, w * 0.8)

            # 3. Rosy cheek blushes
            for side in (-1, 1):
                cd = math.sqrt(((v.x - side * 0.27) / 0.095) ** 2 + ((v.y + 0.22) / 0.11) ** 2 + ((v.z - 1.38) / 0.08) ** 2)
                if cd < 1.1:
                    col = lerp_col(col, c_blush, (1.0 - smoothstep(0.28, 1.1, cd)) * 0.56)

            # 4. Capybara nose pad & nostrils
            if v.y < -0.34 and 1.38 < v.z < 1.54:
                nd = math.sqrt((v.x / 0.108) ** 2 + ((v.z - 1.46) / 0.064) ** 2)
                if nd < 1.15:
                    col = lerp_col(col, c_nose, 1.0 - smoothstep(0.58, 1.08, nd))
                for side in (-1, 1):
                    nod = math.sqrt(((v.x - side * 0.044) / 0.023) ** 2 + ((v.z - 1.445) / 0.017) ** 2)
                    if nod < 1.0 and v.y < -0.40:
                        col = lerp_col(col, c_nostril, (1.0 - smoothstep(0.25, 1.0, nod)) * 0.92)

            # 5. Dark paw tips & feet
            if v.z < 0.12 or (v.z < 0.62 and abs(v.x) > 0.43):
                tip_w = max(
                    1.0 - smoothstep(0.04, 0.12, v.z),
                    (1.0 - smoothstep(0.52, 0.62, v.z)) * smoothstep(0.42, 0.48, abs(v.x)),
                )
                col = lerp_col(col, c_fur_dark, tip_w * 0.85)

            # 6. Inner ear shade
            if v.z > 1.65 and v.y < 0.05 and abs(v.x) > 0.22:
                ed = math.sqrt(((abs(v.x) - 0.275) / 0.055) ** 2 + ((v.z - 1.72) / 0.062) ** 2)
                if ed < 1.0:
                    col = lerp_col(col, c_fur_dark, (1.0 - smoothstep(0.35, 1.0, ed)) * 0.85)

            # 7. Subtle philtrum darkening only (crisp 3D SmileLine mesh draws the smile cleanly!)
            if v.y < -0.34 and abs(v.x) < 0.012 and 1.325 < v.z < 1.40:
                col = lerp_col(col, c_crease, (1.0 - abs(v.x) / 0.012) * 0.48)

            col_layer[loop_idx].color = col

    # 1. Idle & Talking base shading
    body.data.materials.append(
        make_pbr_material("CapybaraFurMat", "#c48855", roughness=0.88, sheen=0.4, use_vcol=True)
    )


def create_smooth_arms() -> tuple[bpy.types.Object, bpy.types.Object]:
    """Builds two smooth rounded arms with painted dark-caramel paw tips tucked cleanly beside the vest."""
    c_fur = srgb_to_linear("#c48855")
    c_paw = srgb_to_linear("#895833")
    mat_arm = make_pbr_material("ArmFurMat", "#c48855", roughness=0.88, sheen=0.4, use_vcol=True)

    arms: list[bpy.types.Object] = []
    for side, tag in ((-1, "L"), (1, "R")):
        bm = bmesh.new()
        add_capsule_part(bm, (side * 0.32, -0.01, 0.96), (side * 0.50, -0.04, 0.60), 0.115, 0.088, steps=18)
        mesh = bpy.data.meshes.new(f"ArmMesh{tag}")
        bm.to_mesh(mesh)
        bm.free()

        arm = bpy.data.objects.new(f"CapybaraArm{tag}", mesh)
        bpy.context.collection.objects.link(arm)
        bpy.context.view_layer.objects.active = arm
        arm.select_set(True)
        arm.data.remesh_voxel_size = 0.014
        bpy.ops.object.voxel_remesh()
        arm.select_set(False)

        bm = bmesh.new()
        bm.from_mesh(arm.data)
        for _ in range(3):
            bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm.to_mesh(arm.data)
        bm.free()

        for p in arm.data.polygons:
            p.use_smooth = True

        arm.data.color_attributes.new(name="Col", type="BYTE_COLOR", domain="CORNER")
        col_layer = arm.data.color_attributes["Col"].data
        verts = arm.data.vertices
        for poly in arm.data.polygons:
            for li in poly.loop_indices:
                vz = verts[arm.data.loops[li].vertex_index].co.z
                w_paw = 1.0 - smoothstep(0.54, 0.64, vz)
                col_layer[li].color = lerp_col(c_fur, c_paw, w_paw * 0.85)

        arm.data.materials.append(mat_arm)
        arms.append(arm)
    return arms[0], arms[1]


def create_tailored_vest_mesh(torso_target: bpy.types.Object) -> bpy.types.Object:
    """
    Creates ONE continuous waistcoat wrapping the waist, lower sides, and back seamlessly,
    with clean elliptical armhole cutouts ONLY at shoulder height (Z ~ 0.80..1.07).
    """
    bm = bmesh.new()
    z_steps = 24
    t_steps = 48
    z_min, z_max = 0.49, 1.08

    grid: list[list[bmesh.types.BMVert]] = []
    angles: list[list[float]] = []
    zs: list[float] = []

    for iz in range(z_steps + 1):
        s = iz / z_steps
        z = z_min + s * (z_max - z_min)
        zs.append(z)
        gap = 0.46 + (s ** 1.25) * 0.28
        start_a = gap
        end_a = math.pi * 2.0 - gap
        row: list[bmesh.types.BMVert] = []
        row_a: list[float] = []
        for it in range(t_steps + 1):
            u = it / t_steps
            ang = start_a + u * (end_a - start_a)
            direction = Vector((math.sin(ang), -math.cos(ang), 0.0)).normalized()
            # Raycast outward from torso centerline so vest NEVER folds or dips inside!
            hit, loc, _norm, _idx = torso_target.ray_cast(Vector((0.0, 0.0, z)), direction)
            if hit:
                pt = loc + direction * 0.022
            else:
                rx = 0.50 - 0.15 * s
                ry = 0.44 - 0.12 * s
                pt = Vector((direction.x * rx, direction.y * ry, z))
            row.append(bm.verts.new((pt.x, pt.y, z)))
            row_a.append(ang)
        grid.append(row)
        angles.append(row_a)

    for iz in range(z_steps):
        z_mid = (zs[iz] + zs[iz + 1]) * 0.5
        for it in range(t_steps):
            a_mid = (angles[iz][it] + angles[iz][it + 1]) * 0.5
            side_dist = min(abs(a_mid - math.pi * 0.5), abs(a_mid - math.pi * 1.5))
            armhole = ((z_mid - 0.94) / 0.16) ** 2 + (side_dist / 0.36) ** 2
            if armhole < 1.0:
                continue
            bm.faces.new([grid[iz][it], grid[iz][it + 1], grid[iz + 1][it + 1], grid[iz + 1][it]])

    unused = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=unused, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new("VestMesh")
    bm.to_mesh(mesh)
    bm.free()

    vest = bpy.data.objects.new("CapybaraVest", mesh)
    bpy.context.collection.objects.link(vest)
    bpy.context.view_layer.objects.active = vest

    for poly in vest.data.polygons:
        c = poly.center
        radial = Vector((c.x, c.y, 0.0))
        if poly.normal.dot(radial) < 0:
            poly.flip()

    smooth_m = vest.modifiers.new("Smooth", "SMOOTH")
    smooth_m.factor = 0.45
    smooth_m.iterations = 3

    solid = vest.modifiers.new("Solidify", "SOLIDIFY")
    solid.thickness = 0.024
    solid.offset = 1.0

    sub = vest.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1

    for mod_name in ("Smooth", "Solidify", "Subsurf"):
        bpy.ops.object.modifier_apply(modifier=mod_name)

    for p in vest.data.polygons:
        p.use_smooth = True
    vest.data.materials.append(make_pbr_material("VestNavyMat", "#283f62", roughness=0.88, sheen=0.3))
    return vest


def add_collar_and_tie() -> tuple[bpy.types.Object, bpy.types.Object]:
    # White Shirt Collar ring snugly hugging outside neck (zero overhang in back)
    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.275,
        minor_radius=0.04,
        major_segments=44,
        minor_segments=16,
        location=(0.0, -0.025, 1.115),
    )
    collar = bpy.context.active_object
    collar.name = "ShirtCollar"
    collar.scale = (1.04, 0.96, 0.85)
    collar.rotation_euler = (0.14, 0.0, 0.0)
    bpy.ops.object.transform_apply(scale=True, rotation=True)

    bm = bmesh.new()
    bm.from_mesh(collar.data)
    for side in (-1, 1):
        ret = bmesh.ops.create_cube(bm, size=1.0)
        mat_scale = Matrix.Diagonal((0.13, 0.024, 0.075, 1.0))
        mat_rot = Euler((0.40, side * -0.35, side * 0.25), "XYZ").to_matrix().to_4x4()
        mat_loc = Matrix.Translation((side * 0.105, -0.29, 1.07))
        bmesh.ops.transform(bm, matrix=mat_loc @ mat_rot @ mat_scale, verts=ret["verts"])
    bm.to_mesh(collar.data)
    bm.free()

    sub_c = collar.modifiers.new("Subsurf", "SUBSURF")
    sub_c.levels = 1
    bpy.ops.object.modifier_apply(modifier="Subsurf")
    for p in collar.data.polygons:
        p.use_smooth = True
    collar.data.materials.append(make_pbr_material("ShirtWhiteMat", "#f5f7fa", roughness=0.72, sheen=0.2))

    # Neat Navy Tie resting flush against the curving front chest
    bm = bmesh.new()
    bmesh.ops.create_icosphere(
        bm,
        subdivisions=2,
        radius=0.048,
        matrix=Matrix.Translation((0.0, -0.315, 1.065)) @ Matrix.Diagonal((1.05, 0.72, 0.9, 1.0)),
    )
    blade_pts = [
        Vector((-0.032, -0.315, 1.045)),
        Vector((0.032, -0.315, 1.045)),
        Vector((0.058, -0.405, 0.83)),
        Vector((0.0, -0.425, 0.75)),
        Vector((-0.058, -0.405, 0.83)),
    ]
    front_vs = [bm.verts.new(p) for p in blade_pts]
    back_vs = [bm.verts.new(p + Vector((0.0, 0.026, 0.0))) for p in blade_pts]
    bm.faces.new(front_vs)
    bm.faces.new(list(reversed(back_vs)))
    for i in range(len(blade_pts)):
        j = (i + 1) % len(blade_pts)
        bm.faces.new([front_vs[i], front_vs[j], back_vs[j], back_vs[i]])

    tie_mesh = bpy.data.meshes.new("TieMesh")
    bm.to_mesh(tie_mesh)
    bm.free()
    tie = bpy.data.objects.new("SalesTie", tie_mesh)
    bpy.context.collection.objects.link(tie)
    bpy.context.view_layer.objects.active = tie
    sub_t = tie.modifiers.new("Subsurf", "SUBSURF")
    sub_t.levels = 2
    bpy.ops.object.modifier_apply(modifier="Subsurf")
    for p in tie.data.polygons:
        p.use_smooth = True
    tie.data.materials.append(make_pbr_material("TieNavyMat", "#233859", roughness=0.8, sheen=0.3))
    return collar, tie


def add_facial_parts() -> tuple[list[bpy.types.Object], dict[str, bpy.types.Object]]:
    head_props: list[bpy.types.Object] = []
    eyelids: dict[str, bpy.types.Object] = {}

    mat_white = make_pbr_material("EyeWhiteMat", "#ffffff", roughness=0.22, sheen=0.0)
    mat_black = make_pbr_material("EyeBlackMat", "#19110d", roughness=0.08, sheen=0.0)
    mat_brow = make_pbr_material("BrowMat", "#895833", roughness=0.82, sheen=0.2)
    mat_lid = make_pbr_material("EyelidFurMat", "#c48855", roughness=0.82, sheen=0.4)
    mat_mouth = make_pbr_material("MouthInnerMat", "#4f1d1b", roughness=0.85, sheen=0.0)
    mat_tongue = make_pbr_material("TongueMat", "#d96c70", roughness=0.55, sheen=0.1)

    for side, tag in ((-1, "L"), (1, "R")):
        # Nested deeply & tilted with forehead slope so side profile has zero bulging eyeballs
        ex, ey, ez = side * 0.165, -0.308, 1.558

        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.075, location=(ex, ey, ez))
        sclera = bpy.context.active_object
        sclera.name = f"EyeSclera{tag}"
        sclera.scale = (0.95, 0.72, 1.05)
        sclera.rotation_euler = (-0.22, 0.0, side * -0.14)
        bpy.ops.object.transform_apply(scale=True, rotation=True)
        for p in sclera.data.polygons:
            p.use_smooth = True
        sclera.data.materials.append(mat_white)
        head_props.append(sclera)

        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.059, location=(ex - side * 0.005, ey - 0.016, ez - 0.002))
        pupil = bpy.context.active_object
        pupil.name = f"EyePupil{tag}"
        pupil.scale = (0.90, 0.70, 0.96)
        pupil.rotation_euler = (-0.22, 0.0, 0.0)
        bpy.ops.object.transform_apply(scale=True, rotation=True)
        for p in pupil.data.polygons:
            p.use_smooth = True
        pupil.data.materials.append(mat_black)
        head_props.append(pupil)

        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.015, location=(ex + side * 0.014, ey - 0.050, ez + 0.016))
        hl = bpy.context.active_object
        hl.name = f"EyeHighlight{tag}"
        for p in hl.data.polygons:
            p.use_smooth = True
        hl.data.materials.append(mat_white)
        head_props.append(hl)

        # Eyelid shell matching embedded, tilted eye position
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.079, location=(ex, ey, ez))
        lid = bpy.context.active_object
        lid.name = f"Eyelid{tag}"
        lid.scale = (1.00, 0.76, 1.08)
        lid.rotation_euler = (-0.22, 0.0, 0.0)
        bpy.ops.object.transform_apply(location=True, scale=True, rotation=True)
        bm = bmesh.new()
        bm.from_mesh(lid.data)
        del_v = [v for v in bm.verts if v.co.z < ez - 0.012 or v.co.y > ey + 0.015]
        bmesh.ops.delete(bm, geom=del_v, context="VERTS")
        orig_coords = [v.co.copy() for v in bm.verts]
        center = Vector((ex, ey, ez))
        for v in bm.verts:
            rel = v.co - center
            v.co = center + Vector((rel.x * 0.12, rel.y * 0.12 + 0.05, rel.z * 0.12))
        bm.to_mesh(lid.data)
        bm.free()
        for p in lid.data.polygons:
            p.use_smooth = True
        lid.data.materials.append(mat_lid)

        lid.shape_key_add(name="Basis", from_mix=False)
        sk_blink = lid.shape_key_add(name="eyeBlink", from_mix=False)
        for i, orig in enumerate(orig_coords):
            sk_blink.data[i].co = orig
        sk_blink.value = 0.0
        lid.active_shape_key_index = 0

        eyelids[tag] = lid

        # Friendly arched eyebrow resting flush on forehead skin
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.042, location=(ex, ey + 0.025, ez + 0.095))
        brow = bpy.context.active_object
        brow.name = f"Eyebrow{tag}"
        brow.scale = (1.35, 0.45, 0.34)
        brow.rotation_euler = (0.0, side * 0.16, side * -0.10)
        bpy.ops.object.transform_apply(scale=True, rotation=True)
        for p in brow.data.polygons:
            p.use_smooth = True
        brow.data.materials.append(mat_brow)
        head_props.append(brow)

    # Crisp 3D friendly "W" smile curve resting on the front muzzle lip (hides cleanly when mouth opens!)
    curve_data = bpy.data.curves.new("SmileCurveData", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = 0.0065
    curve_data.bevel_resolution = 4
    spline = curve_data.splines.new("BEZIER")
    smile_pts = [
        (-0.102, -0.375, 1.334),
        (-0.048, -0.415, 1.304),
        (0.0, -0.423, 1.320),
        (0.048, -0.415, 1.304),
        (0.102, -0.375, 1.334),
    ]
    spline.bezier_points.add(len(smile_pts) - 1)
    for i, pt in enumerate(smile_pts):
        bp = spline.bezier_points[i]
        bp.co = Vector(pt)
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    smile_curve_obj = bpy.data.objects.new("SmileLineCurve", curve_data)
    bpy.context.collection.objects.link(smile_curve_obj)
    bpy.context.view_layer.objects.active = smile_curve_obj
    smile_curve_obj.select_set(True)
    bpy.ops.object.convert(target="MESH")
    smile_obj = bpy.context.active_object
    smile_obj.name = "SmileLine"
    smile_obj.data.materials.append(make_pbr_material("SmileMat", "#4a251a", roughness=0.82, sheen=0.1))
    # Shrink smile line cleanly into muzzle on mouthOpen? Handled in frontend or via Basis/mouthOpen!
    head_props.append(smile_obj)

    # Inner dark mouth cavity + pink tongue tucked DEEP inside head in Basis (revealed only when mouthOpen > 0)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.068, location=(0.0, -0.275, 1.298))
    mouth_in = bpy.context.active_object
    mouth_in.name = "MouthInterior"
    mouth_in.scale = (1.15, 0.50, 0.65)
    bpy.ops.object.transform_apply(scale=True)
    for p in mouth_in.data.polygons:
        p.use_smooth = True
    mouth_in.data.materials.append(mat_mouth)
    head_props.append(mouth_in)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.040, location=(0.0, -0.292, 1.276))
    tongue = bpy.context.active_object
    tongue.name = "Tongue"
    tongue.scale = (1.05, 0.45, 0.35)
    bpy.ops.object.transform_apply(scale=True)
    for p in tongue.data.polygons:
        p.use_smooth = True
    tongue.data.materials.append(mat_tongue)
    head_props.append(tongue)

    return head_props, eyelids


def add_mouth_shape_keys(body: bpy.types.Object) -> None:
    body.shape_key_add(name="Basis", from_mix=False)
    sk_open = body.shape_key_add(name="mouthOpen", from_mix=False)
    sk_o = body.shape_key_add(name="mouthO", from_mix=False)
    sk_smile = body.shape_key_add(name="mouthSmile", from_mix=False)
    sk_open.value = 0.0
    sk_o.value = 0.0
    sk_smile.value = 0.0

    basis_verts = body.data.shape_keys.key_blocks["Basis"].data
    for idx, bv in enumerate(basis_verts):
        co = bv.co
        if co.y < -0.22 and abs(co.x) < 0.21 and 1.16 < co.z < 1.38:
            sz = smile_curve_z(co.x)
            x_mask = 1.0 - smoothstep(0.05, 0.17, abs(co.x))
            y_mask = smoothstep(-0.22, -0.32, co.y)

            # mouthOpen: drops chin AND pushes inner mouth wall +0.105 back so MouthInterior & Tongue appear cleanly!
            new_co = co.copy()
            if co.z < sz + 0.008:
                below_w = smoothstep(sz + 0.008, sz - 0.032, co.z) * (1.0 - smoothstep(1.25, 1.16, co.z))
                new_co.z += -0.072 * below_w * x_mask * y_mask
                new_co.y += 0.045 * below_w * x_mask * y_mask
            if sz - 0.052 < co.z < sz + 0.008 and abs(co.x) < 0.105:
                pocket_w = (1.0 - smoothstep(0.045, 0.105, abs(co.x))) * smoothstep(sz + 0.008, sz - 0.015, co.z)
                new_co.y += 0.165 * pocket_w * y_mask
            sk_open.data[idx].co = new_co

            # mouthO: purses mouth corners inward + drops lower lip + opens pocket
            o_co = co.copy()
            if co.z < sz + 0.025:
                o_co.x += -co.x * 0.28 * smoothstep(0.02, 0.12, abs(co.x)) * y_mask * (1.0 - smoothstep(1.27, 1.18, co.z))
                o_co.z += -0.052 * smoothstep(sz + 0.015, sz - 0.045, co.z) * x_mask * y_mask
                o_co.y += 0.08 * (1.0 - smoothstep(0.03, 0.075, abs(co.x))) * smoothstep(sz + 0.005, sz - 0.025, co.z) * y_mask
            sk_o.data[idx].co = o_co

            # mouthSmile: lifts corners joyfully
            if abs(co.x) > 0.045 and abs(co.z - sz) < 0.045:
                corner_w = smoothstep(0.045, 0.115, abs(co.x)) * (1.0 - smoothstep(0.115, 0.17, abs(co.x)))
                z_w = 1.0 - abs(co.z - sz) / 0.045
                sk_smile.data[idx].co = Vector((co.x * 1.04, co.y + 0.01 * corner_w * z_w, co.z + 0.028 * corner_w * z_w))


def build_armature_and_animations(
    body: bpy.types.Object,
    arm_l: bpy.types.Object,
    arm_r: bpy.types.Object,
    vest: bpy.types.Object,
    collar: bpy.types.Object,
    tie: bpy.types.Object,
    head_props: list[bpy.types.Object],
    eyelids: dict[str, bpy.types.Object],
) -> bpy.types.Object:
    bpy.ops.object.armature_add(enter_editmode=True, location=(0.0, 0.0, 0.0))
    arm_obj = bpy.context.active_object
    arm_obj.name = "CapybaraRig"
    arm = arm_obj.data
    arm.name = "CapybaraArmature"

    for b in list(arm.edit_bones):
        arm.edit_bones.remove(b)

    def add_bone(name: str, head: tuple[float, float, float], tail: tuple[float, float, float], parent=None):
        b = arm.edit_bones.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        if parent:
            b.parent = parent
        return b

    b_root = add_bone("Root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.25))
    b_torso = add_bone("Torso", (0.0, 0.0, 0.25), (0.0, 0.0, 1.12), b_root)
    add_bone("Head", (0.0, 0.0, 1.12), (0.0, 0.0, 1.78), b_torso)
    add_bone("ArmL", (-0.31, -0.01, 0.96), (-0.49, -0.04, 0.58), b_torso)
    add_bone("ArmR", (0.31, -0.01, 0.96), (0.49, -0.04, 0.58), b_torso)

    bpy.ops.object.mode_set(mode="OBJECT")

    def bind_object_weights(obj: bpy.types.Object, mode: str) -> None:
        for bname in ("Root", "Torso", "Head", "ArmL", "ArmR"):
            if bname not in obj.vertex_groups:
                obj.vertex_groups.new(name=bname)

        if mode in ("torso", "head", "arm_l", "arm_r"):
            bmap = {"torso": "Torso", "head": "Head", "arm_l": "ArmL", "arm_r": "ArmR"}
            vg = obj.vertex_groups[bmap[mode]]
            vg.add([v.index for v in obj.data.vertices], 1.0, "REPLACE")
        else:
            vg_root = obj.vertex_groups["Root"]
            vg_torso = obj.vertex_groups["Torso"]
            vg_head = obj.vertex_groups["Head"]

            for v in obj.data.vertices:
                co = v.co
                if co.z < 0.20:
                    w_root = 1.0 - smoothstep(0.08, 0.22, co.z)
                    vg_root.add([v.index], w_root, "REPLACE")
                    if w_root < 1.0:
                        vg_torso.add([v.index], 1.0 - w_root, "REPLACE")
                    continue

                w_head = smoothstep(1.06, 1.24, co.z)
                w_torso = max(0.0, 1.0 - w_head)
                if w_head > 0.001:
                    vg_head.add([v.index], w_head, "REPLACE")
                if w_torso > 0.001:
                    vg_torso.add([v.index], w_torso, "REPLACE")

        obj.parent = arm_obj
        mod = obj.modifiers.new("Armature", "ARMATURE")
        mod.object = arm_obj

    bind_object_weights(body, "body")
    bind_object_weights(arm_l, "arm_l")
    bind_object_weights(arm_r, "arm_r")
    bind_object_weights(vest, "torso")
    bind_object_weights(collar, "torso")
    bind_object_weights(tie, "torso")
    for hp in head_props:
        bind_object_weights(hp, "head")
    for lid in eyelids.values():
        bind_object_weights(lid, "head")

    # Build 4 clean NLA Animation Actions using world-space rotation helper (exact upward jump & outward arm wave!)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    p_root = arm_obj.pose.bones["Root"]
    p_torso = arm_obj.pose.bones["Torso"]
    p_head = arm_obj.pose.bones["Head"]
    p_arm_l = arm_obj.pose.bones["ArmL"]
    p_arm_r = arm_obj.pose.bones["ArmR"]

    bone_inv_mats = {
        pb.name: arm_obj.data.bones[pb.name].matrix_local.to_3x3().inverted()
        for pb in (p_root, p_torso, p_head, p_arm_l, p_arm_r)
    }
    bone_mats = {
        pb.name: arm_obj.data.bones[pb.name].matrix_local.to_3x3()
        for pb in (p_root, p_torso, p_head, p_arm_l, p_arm_r)
    }

    for pb in (p_root, p_torso, p_head, p_arm_l, p_arm_r):
        pb.rotation_mode = "XYZ"

    def set_world_rot(pb, rx: float, ry: float, rz: float):
        w_mat = Euler((rx, ry, rz), "XYZ").to_matrix()
        l_mat = bone_inv_mats[pb.name] @ w_mat @ bone_mats[pb.name]
        pb.rotation_euler = l_mat.to_euler("XYZ")

    def set_world_loc(pb, dx: float, dy: float, dz: float):
        pb.location = bone_inv_mats[pb.name] @ Vector((dx, dy, dz))

    def reset_pose():
        for pb in (p_root, p_torso, p_head, p_arm_l, p_arm_r):
            pb.location = (0.0, 0.0, 0.0)
            pb.rotation_euler = (0.0, 0.0, 0.0)
            pb.scale = (1.0, 1.0, 1.0)

    def build_action(name: str, frames: int, key_fn):
        action = bpy.data.actions.new(name=name)
        arm_obj.animation_data_create()
        arm_obj.animation_data.action = action
        for f in range(1, frames + 1):
            t = (f - 1) / (frames - 1) if frames > 1 else 0.0
            key_fn(t)
            for pb in (p_root, p_torso, p_head, p_arm_l, p_arm_r):
                pb.keyframe_insert(data_path="location", frame=f)
                pb.keyframe_insert(data_path="rotation_euler", frame=f)
                pb.keyframe_insert(data_path="scale", frame=f)
        track = arm_obj.animation_data.nla_tracks.new()
        track.name = name
        strip = track.strips.new(name, 1, action)
        strip.name = name
        arm_obj.animation_data.action = None

    def anim_idle(t: float):
        reset_pose()
        ang = t * math.pi * 2.0
        b = math.sin(ang)
        p_torso.scale = (1.0 + b * 0.018, 1.0 - b * 0.01, 1.0 + b * 0.018)
        set_world_rot(p_head, b * 0.03, 0.0, math.sin(ang * 0.5) * 0.035)
        set_world_rot(p_arm_l, 0.0, 0.06 + b * 0.03, 0.0)
        set_world_rot(p_arm_r, 0.0, -0.06 - b * 0.03, 0.0)

    def anim_listening(t: float):
        reset_pose()
        ang = t * math.pi * 2.0
        set_world_rot(p_head, -0.08 + math.sin(ang) * 0.025, 0.16, 0.06)
        set_world_rot(p_torso, -0.03, 0.05, 0.0)
        set_world_rot(p_arm_l, -0.12, 0.08, 0.0)
        set_world_rot(p_arm_r, -0.12, -0.08, 0.0)

    def anim_talking(t: float):
        reset_pose()
        ang = t * math.pi * 2.0
        p_torso.scale = (1.0 + math.sin(ang) * 0.015, 1.0, 1.0 + math.sin(ang) * 0.015)
        set_world_rot(p_head, math.sin(ang * 2.0) * 0.07, math.cos(ang) * 0.05, math.sin(ang) * 0.06)
        # Arms swing forward & outward expressively
        set_world_rot(p_arm_l, -0.35 + math.sin(ang) * 0.18, 0.25 + math.cos(ang) * 0.14, 0.0)
        set_world_rot(p_arm_r, -0.35 + math.cos(ang) * 0.18, -0.25 - math.sin(ang) * 0.14, 0.0)

    def anim_happy(t: float):
        reset_pose()
        ang = t * math.pi * 2.0
        bounce = abs(math.sin(ang))
        # Whole character hops upward in world +Z!
        set_world_loc(p_root, 0.0, 0.0, bounce * 0.14)
        set_world_rot(p_torso, 0.0, math.sin(ang) * 0.08, math.sin(ang) * 0.06)
        set_world_rot(p_head, -0.06 + bounce * 0.06, math.sin(ang) * 0.10, math.sin(ang * 2.0) * 0.08)
        # Raise both arms HIGH outward (+Y on ArmL, -Y on ArmR in world space) and wave!
        wave = math.sin(ang * 2.0) * 0.28
        set_world_rot(p_arm_l, -0.22, 1.05 + wave, 0.0)
        set_world_rot(p_arm_r, -0.22, -1.05 - wave, 0.0)

    build_action("Idle", 60, anim_idle)
    build_action("Listening", 48, anim_listening)
    build_action("Talking", 48, anim_talking)
    build_action("Happy", 36, anim_happy)

    reset_pose()
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def render_previews(body: bpy.types.Object) -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 900
    scene.render.film_transparent = False
    scene.world = bpy.data.worlds.new("PreviewWorld")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.91, 0.93, 0.96, 1.0)
    bg.inputs["Strength"].default_value = 0.72

    bpy.ops.object.light_add(type="SUN", location=(2.5, -3.5, 4.5))
    sun = bpy.context.active_object
    sun.data.energy = 2.6
    bpy.ops.object.light_add(type="AREA", location=(-2.5, -2.5, 2.2))
    fill = bpy.context.active_object
    fill.data.energy = 70.0

    bpy.ops.object.camera_add(location=(0.0, -3.35, 1.02), rotation=(math.radians(87), 0.0, 0.0))
    cam = bpy.context.active_object
    cam.data.lens = 45
    scene.camera = cam

    # 1. Idle closed smile front render
    body.data.shape_keys.key_blocks["mouthOpen"].value = 0.0
    scene.render.filepath = str(OUT_PREVIEW_IDLE)
    bpy.ops.render.render(write_still=True)

    # 2. Side profile render to verify embedded eyes & continuous vest
    cam.location = (-3.25, 0.0, 1.02)
    cam.rotation_euler = (math.radians(87), 0.0, math.radians(-90))
    scene.render.filepath = str(OUT_PREVIEW_TALK)
    bpy.ops.render.render(write_still=True)

    for obj in (sun, fill, cam):
        bpy.data.objects.remove(obj, do_unlink=True)


def main() -> None:
    clear_scene()
    body = create_remeshed_capybara_body()
    paint_capybara_vertex_colors(body)
    arm_l, arm_r = create_smooth_arms()
    vest = create_tailored_vest_mesh(body)
    collar, tie = add_collar_and_tie()
    head_props, eyelids = add_facial_parts()
    add_mouth_shape_keys(body)
    build_armature_and_animations(body, arm_l, arm_r, vest, collar, tie, head_props, eyelids)

    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND))
    render_previews(body)

    bpy.ops.export_scene.gltf(
        filepath=str(OUT_GLB),
        export_format="GLB",
        export_animations=True,
        export_nla_strips=True,
        export_skins=True,
        export_morph=True,
        export_morph_normal=True,
        export_vertex_color="ACTIVE",
        export_yup=True,
    )
    print(f"Exported Blender GLB: {OUT_GLB}")


if __name__ == "__main__":
    main()
