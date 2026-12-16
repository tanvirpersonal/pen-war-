"""Generate 4 custom, copyright-free 3D pen GLB models and preview PNGs in Blender.

Each pen is oriented along the X axis (-0.36 to +0.36, total length 0.72m)
and centered at (0, 0, 0) so Three.js & Cannon-es load it cleanly.
"""

from __future__ import annotations

import math
import os
import bmesh
import bpy
from mathutils import Matrix, Vector

REPO_ROOT = "/home/tanvir/.gemini/antigravity/scratch/pen-war-"
MODELS_DIR = os.path.join(REPO_ROOT, "public", "assets", "pens", "models")
PREVIEWS_DIR = os.path.join(REPO_ROOT, "public", "assets", "pens", "previews")


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_mat(
    name: str,
    color: tuple[float, float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.4,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
    return mat


def create_material_library() -> dict[str, bpy.types.Material]:
    return {
        # Neutral bright base so Three.js tinting (`material.color.set(hex)`) stays vibrant
        "body_primary": make_mat("Pen_Body_Primary", (0.94, 0.94, 0.95, 1.0), metallic=0.18, roughness=0.32),
        "grip_dark": make_mat("Pen_Grip_Dark", (0.09, 0.095, 0.11, 1.0), metallic=0.04, roughness=0.72),
        "metal_chrome": make_mat("Pen_Metal_Chrome", (0.86, 0.88, 0.90, 1.0), metallic=0.92, roughness=0.16),
        "metal_dark": make_mat("Pen_Metal_Dark", (0.24, 0.26, 0.30, 1.0), metallic=0.82, roughness=0.36),
        "brass": make_mat("Pen_Brass", (0.86, 0.65, 0.24, 1.0), metallic=0.92, roughness=0.22),
    }


def finalize_bmesh(
    name: str,
    bm: bmesh.types.BMesh,
    mat: bpy.types.Material,
    parent: bpy.types.Object,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.materials.append(mat)
    obj.parent = parent
    es = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
    es.split_angle = math.radians(38.0)
    return obj


def add_lathe_x(
    bm: bmesh.types.BMesh,
    profile: list[tuple[float, float]],
    segments: int = 24,
    cap_start: bool = True,
    cap_end: bool = True,
    shape_fn=None,
) -> None:
    """Revolve a list of (x, radius) pairs around the X axis."""
    rings = []
    for x, r in profile:
        ring = []
        for j in range(segments):
            ang = (j / segments) * 2.0 * math.pi
            rr = r * (shape_fn(ang) if shape_fn else 1.0)
            ring.append(bm.verts.new(Vector((x, rr * math.cos(ang), rr * math.sin(ang)))))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(segments):
            jn = (j + 1) % segments
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))

    if cap_start and profile[0][1] > 1e-5:
        bm.faces.new(list(reversed(rings[0])))
    if cap_end and profile[-1][1] > 1e-5:
        bm.faces.new(rings[-1])


def add_box(
    bm: bmesh.types.BMesh,
    center: tuple[float, float, float],
    size: tuple[float, float, float],
    rot_y: float = 0.0,
) -> None:
    mat = Matrix.Translation(center) @ Matrix.Rotation(rot_y, 4, "Y") @ Matrix.Diagonal((*size, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def add_pocket_clip(
    bm: bmesh.types.BMesh,
    x_start: float,
    x_end: float,
    z_base: float,
    width: float = 0.012,
    thickness: float = 0.005,
) -> None:
    """Create a sleek curved spring pocket clip along +Z side of pen."""
    length = abs(x_end - x_start)
    cx = (x_start + x_end) * 0.5
    # Mounting collar tab
    add_box(bm, (x_start + 0.008, 0.0, z_base + 0.006), (0.018, width * 1.15, 0.014))
    # Main clip arm
    add_box(bm, (cx + 0.006, 0.0, z_base + 0.013), (length, width, thickness), rot_y=0.03)
    # Rounded clip contact bead at end
    add_box(bm, (x_end, 0.0, z_base + 0.008), (0.018, width * 0.9, 0.008), rot_y=0.25)


# ---------------------------------------------------------------------------
# 1. Grip Classic (replaces faber-castell_pen.glb, 100% original ergonomic pen)
# ---------------------------------------------------------------------------


def build_grip_classic(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    root = bpy.data.objects.new("Grip_Classic_Pen", None)
    bpy.context.scene.collection.objects.link(root)

    # Rounded triangular ergonomic cross-section factor
    def tri_shape(ang: float) -> float:
        return 1.0 + 0.065 * math.cos(3.0 * ang)

    # Main ergonomic barrel (-0.28 -> +0.23)
    bm_body = bmesh.new()
    add_lathe_x(
        bm_body,
        [
            (-0.28, 0.024),
            (-0.26, 0.027),
            (-0.10, 0.029),
            (0.18, 0.0285),
            (0.23, 0.0265),
        ],
        segments=24,
        shape_fn=tri_shape,
    )
    finalize_bmesh("GripClassic_Barrel", bm_body, mats["body_primary"], root)

    # Raised signature ergonomic grip dots along grip zone (0.04 -> 0.21)
    bm_dots = bmesh.new()
    for row_idx in range(7):
        x = 0.055 + row_idx * 0.024
        for col_idx in range(9):
            ang = (col_idx / 9.0) * 2.0 * math.pi + (row_idx % 2) * (math.pi / 9.0)
            rr = 0.0285 * tri_shape(ang)
            pos = Vector((x, rr * math.cos(ang), rr * math.sin(ang)))
            bmesh.ops.create_icosphere(
                bm_dots,
                subdivisions=1,
                radius=0.0036,
                matrix=Matrix.Translation(pos),
            )
    finalize_bmesh("GripClassic_Dots", bm_dots, mats["grip_dark"], root)

    # Chrome nose cone, clip, and clicker collar
    bm_chrome = bmesh.new()
    add_lathe_x(
        bm_chrome,
        [
            (0.23, 0.0265),
            (0.24, 0.026),
            (0.325, 0.009),
            (0.34, 0.006),
        ],
        segments=24,
    )
    # Rear collar & clicker sleeve
    add_lathe_x(
        bm_chrome,
        [
            (-0.33, 0.020),
            (-0.32, 0.023),
            (-0.28, 0.0245),
        ],
        segments=24,
    )
    add_pocket_clip(bm_chrome, -0.26, -0.06, 0.027, width=0.011)
    finalize_bmesh("GripClassic_Chrome", bm_chrome, mats["metal_chrome"], root)

    # Push button & ballpoint nib tip
    bm_nib = bmesh.new()
    add_lathe_x(bm_nib, [(0.34, 0.0055), (0.36, 0.0022)], segments=16)
    add_lathe_x(bm_nib, [(-0.36, 0.016), (-0.355, 0.0185), (-0.33, 0.0195)], segments=20)
    finalize_bmesh("GripClassic_Accents", bm_nib, mats["metal_dark"], root)

    return root


# ---------------------------------------------------------------------------
# 2. Precision Fineliner (Technical Drafting Pen)
# ---------------------------------------------------------------------------


def build_precision_fineliner(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    root = bpy.data.objects.new("Precision_Fineliner_Pen", None)
    bpy.context.scene.collection.objects.link(root)

    # Slender cylindrical technical barrel (-0.28 -> +0.10)
    bm_body = bmesh.new()
    add_lathe_x(
        bm_body,
        [
            (-0.28, 0.022),
            (-0.26, 0.024),
            (0.08, 0.024),
            (0.10, 0.023),
        ],
        segments=24,
    )
    finalize_bmesh("Fineliner_Barrel", bm_body, mats["body_primary"], root)

    # Machined knurled grip collar with grooves (0.10 -> 0.25)
    bm_grip = bmesh.new()
    grip_prof = [(0.10, 0.024)]
    for k in range(8):
        gx = 0.105 + k * 0.017
        grip_prof.extend([(gx, 0.0265), (gx + 0.009, 0.0265), (gx + 0.012, 0.0242)])
    grip_prof.append((0.25, 0.024))
    add_lathe_x(bm_grip, grip_prof, segments=24)
    finalize_bmesh("Fineliner_KnurlGrip", bm_grip, mats["metal_dark"], root)

    # Stepped drafting needle tip + hexagonal anti-roll collar + clip
    bm_chrome = bmesh.new()
    add_lathe_x(
        bm_chrome,
        [
            (0.25, 0.024),
            (0.315, 0.010),
            (0.32, 0.006),
            (0.355, 0.005),
            (0.36, 0.002),
        ],
        segments=20,
    )
    # End cap
    add_lathe_x(
        bm_chrome,
        [
            (-0.36, 0.018),
            (-0.35, 0.022),
            (-0.28, 0.023),
        ],
        segments=24,
    )
    # Hexagonal anti-roll band
    add_lathe_x(bm_chrome, [(-0.24, 0.0255), (-0.21, 0.0255)], segments=6)
    add_pocket_clip(bm_chrome, -0.25, -0.05, 0.024, width=0.009)
    finalize_bmesh("Fineliner_Chrome", bm_chrome, mats["metal_chrome"], root)

    return root


# ---------------------------------------------------------------------------
# 3. Heavy Tactical Pen (Machined Octagonal Metal)
# ---------------------------------------------------------------------------


def build_heavy_tactical(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    root = bpy.data.objects.new("Heavy_Tactical_Pen", None)
    bpy.context.scene.collection.objects.link(root)

    # Heavy 8-sided machined barrel (-0.27 -> +0.24)
    bm_body = bmesh.new()
    add_lathe_x(
        bm_body,
        [
            (-0.27, 0.030),
            (-0.25, 0.032),
            (0.05, 0.032),
            (0.22, 0.0315),
            (0.24, 0.0295),
        ],
        segments=8,
    )
    finalize_bmesh("Tactical_Barrel", bm_body, mats["body_primary"], root)

    # Deep tactical grip grooves + rugged dark tip cone (radius >= 0.0325 so no z-fighting)
    bm_dark = bmesh.new()
    tac_prof = [(0.06, 0.031)]
    for k in range(5):
        gx = 0.07 + k * 0.028
        tac_prof.extend([(gx, 0.0355), (gx + 0.014, 0.0355), (gx + 0.018, 0.0325)])
    tac_prof.append((0.232, 0.0305))
    add_lathe_x(bm_dark, tac_prof, segments=24)

    # Heavy faceted tungsten tip
    add_lathe_x(
        bm_dark,
        [
            (0.24, 0.0295),
            (0.325, 0.012),
            (0.36, 0.003),
        ],
        segments=8,
    )
    finalize_bmesh("Tactical_DarkMetal", bm_dark, mats["metal_dark"], root)

    # Brass compression rings & glass-breaker pommel crown
    bm_brass = bmesh.new()
    for rx in (-0.15, -0.02, 0.055):
        add_lathe_x(
            bm_brass,
            [(rx - 0.008, 0.031), (rx - 0.005, 0.0355), (rx + 0.005, 0.0355), (rx + 0.008, 0.031)],
            segments=24,
        )
    # Pommel cap & glass-breaker spike
    add_lathe_x(
        bm_brass,
        [
            (-0.36, 0.004),
            (-0.335, 0.018),
            (-0.32, 0.032),
            (-0.27, 0.032),
        ],
        segments=16,
    )
    finalize_bmesh("Tactical_Brass", bm_brass, mats["brass"], root)

    # Bolt-action stud & heavy clip
    bm_chrome = bmesh.new()
    add_pocket_clip(bm_chrome, -0.26, -0.04, 0.033, width=0.014, thickness=0.006)
    add_box(bm_chrome, (-0.18, 0.038, 0.0), (0.016, 0.018, 0.016))
    finalize_bmesh("Tactical_Clip", bm_chrome, mats["metal_chrome"], root)

    return root


# ---------------------------------------------------------------------------
# 4. Gel Rollerball (Sleek Ergonomic Street Pen)
# ---------------------------------------------------------------------------


def build_gel_rollerball(mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    root = bpy.data.objects.new("Gel_Rollerball_Pen", None)
    bpy.context.scene.collection.objects.link(root)

    # Smooth contoured main barrel + streamlined tail cap
    bm_body = bmesh.new()
    add_lathe_x(
        bm_body,
        [
            (-0.36, 0.012),
            (-0.34, 0.023),
            (-0.26, 0.0295),
            (-0.08, 0.031),
            (0.08, 0.030),
        ],
        segments=28,
    )
    finalize_bmesh("Rollerball_Barrel", bm_body, mats["body_primary"], root)

    # Contoured soft rubber finger grip (0.08 -> 0.25)
    bm_grip = bmesh.new()
    grip_prof = []
    for i in range(13):
        t = i / 12.0
        x = 0.08 + t * 0.17
        # Subtle ergonomic hourglass dip
        r = 0.0305 - 0.0025 * math.sin(t * math.pi)
        grip_prof.append((x, r))
    add_lathe_x(bm_grip, grip_prof, segments=28)
    finalize_bmesh("Rollerball_RubberGrip", bm_grip, mats["grip_dark"], root)

    # Polished chrome center ring, flared tip cone & sleek wire clip
    bm_chrome = bmesh.new()
    add_lathe_x(
        bm_chrome,
        [
            (-0.095, 0.029),
            (-0.085, 0.032),
            (-0.070, 0.032),
            (-0.060, 0.029),
        ],
        segments=28,
    )
    add_lathe_x(
        bm_chrome,
        [
            (0.25, 0.0295),
            (0.325, 0.011),
            (0.355, 0.005),
            (0.36, 0.002),
        ],
        segments=24,
    )
    add_pocket_clip(bm_chrome, -0.29, -0.09, 0.029, width=0.010)
    finalize_bmesh("Rollerball_Chrome", bm_chrome, mats["metal_chrome"], root)

    return root


# ---------------------------------------------------------------------------
# Export & Preview Rendering
# ---------------------------------------------------------------------------


def export_glb(root: bpy.types.Object, filepath: str) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    root.select_set(True)
    for child in root.children_recursive:
        child.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=filepath,
        use_selection=True,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
    )


def render_preview(root: bpy.types.Object, tint_rgba: tuple[float, float, float, float], out_path: str, mats: dict[str, bpy.types.Material]) -> None:
    """Render a crisp studio preview thumbnail of the pen with a signature tint."""
    bsdf = mats["body_primary"].node_tree.nodes.get("Principled BSDF")
    orig_col = tuple(bsdf.inputs["Base Color"].default_value)
    bsdf.inputs["Base Color"].default_value = tint_rgba

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 512
    scene.render.resolution_y = 256
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"

    world = bpy.data.worlds.new("PreviewWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.16, 0.18, 0.22, 1.0)
        bg.inputs["Strength"].default_value = 0.45

    def add_light(name: str, loc: tuple[float, float, float], energy: float, size: float) -> bpy.types.Object:
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        return lo

    l1 = add_light("Key", (0.45, -1.0, 0.9), 26.0, 0.9)
    l2 = add_light("Fill", (-0.6, 0.8, 0.5), 11.0, 1.1)
    l3 = add_light("Rim", (0.0, 0.5, -0.8), 16.0, 0.9)

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 48.0
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam_loc = Vector((0.0, -1.10, 0.34))
    cam.location = cam_loc
    cam.rotation_euler = (Vector((0.0, 0.0, 0.0)) - cam_loc).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam

    # Angle pen slightly for dynamic 3/4 thumbnail with full tip-to-cap framing
    root.rotation_euler = (0.18, -0.14, 0.16)
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)

    bsdf.inputs["Base Color"].default_value = orig_col
    root.rotation_euler = (0.0, 0.0, 0.0)
    for o in (l1, l2, l3, cam):
        bpy.data.objects.remove(o, do_unlink=True)


def main() -> None:
    os.makedirs(MODELS_DIR, exist_ok=True)
    os.makedirs(PREVIEWS_DIR, exist_ok=True)

    specs = [
        ("grip_classic", build_grip_classic, (0.95, 0.24, 0.32, 1.0)),
        ("precision_fineliner", build_precision_fineliner, (0.22, 0.76, 0.94, 1.0)),
        ("heavy_tactical", build_heavy_tactical, (0.16, 0.72, 0.48, 1.0)),
        ("gel_rollerball", build_gel_rollerball, (0.94, 0.58, 0.14, 1.0)),
    ]

    for slug, builder, preview_tint in specs:
        reset_scene()
        mats = create_material_library()
        pen_root = builder(mats)
        glb_path = os.path.join(MODELS_DIR, f"{slug}.glb")
        png_path = os.path.join(PREVIEWS_DIR, f"{slug}.png")
        export_glb(pen_root, glb_path)
        render_preview(pen_root, preview_tint, png_path, mats)
        print(f"Generated {slug}: glb={os.path.getsize(glb_path)}B png={os.path.getsize(png_path)}B")


if __name__ == "__main__":
    main()
