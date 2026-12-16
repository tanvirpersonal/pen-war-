"""Generate a custom, copyright-free 3D Tabletop Arena GLB and preview PNG in Blender.

Contract with PenGameEngine.ts:
- Tabletop footprint: 5.80m (X) x 3.55m (Y in Blender -> Z in Three.js)
- Floor at Z = 0.0, flat playing surface strictly at Z = 1.116 (Y = 1.116 in Three.js)
- No vertices above Z = 1.116; chamfered edge/apron/legs strictly below Z = 1.06
  so measureDeck() captures the exact rectangular playing bounds.
- Procedural wood-grain texture generated & packed directly inside the GLB.
"""

from __future__ import annotations

import math
import os
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

REPO_ROOT = "/home/tanvir/.gemini/antigravity/scratch/pen-war-"
OUT_GLB = os.path.join(REPO_ROOT, "public", "assets", "table", "models", "arena_table.glb")
OUT_PREVIEW = os.path.join(REPO_ROOT, "public", "assets", "table", "previews", "arena_table.png")


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def generate_wood_texture(size: int = 1024) -> bpy.types.Image:
    """Create a 1024x1024 procedural hardwood plank texture with subtle arena border inlay."""
    xs = np.linspace(0.0, 1.0, size, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, size, dtype=np.float32)[:, None]

    # Deterministic multi-frequency wood grain along X
    plank_idx = np.floor(ys * 7.0)
    plank_phase = np.sin(plank_idx * 12.9898) * 43.5
    warp = (
        0.035 * np.sin(xs * 9.0 + plank_phase)
        + 0.015 * np.sin(xs * 23.0 + ys * 14.0 + plank_phase)
        + 0.008 * np.cos(xs * 47.0 - ys * 19.0)
    )
    rings = np.sin((ys * 42.0 + warp * 22.0 + plank_phase) * math.pi)
    fine = np.sin((ys * 190.0 + warp * 55.0) * math.pi) * 0.25
    grain = np.clip(0.5 + 0.34 * rings + 0.16 * fine, 0.0, 1.0)

    # Subtle per-plank tone variation (warm honey-walnut hardwood)
    plank_tone = 0.90 + 0.14 * np.sin(plank_idx * 4.7 + 0.6)
    base_r = (0.36 + 0.18 * grain) * plank_tone
    base_g = (0.20 + 0.12 * grain) * plank_tone
    base_b = (0.10 + 0.06 * grain) * plank_tone

    # Subtle dark plank seam lines
    plank_frac = (ys * 7.0) % 1.0
    seam = ((plank_frac < 0.014) | (plank_frac > 0.986)).astype(np.float32)
    base_r *= 1.0 - 0.35 * seam
    base_g *= 1.0 - 0.38 * seam
    base_b *= 1.0 - 0.40 * seam

    # Subtle inlaid arena border & center duel line (low-contrast wood marquetry)
    border_x = np.minimum(xs, 1.0 - xs)
    border_y = np.minimum(ys, 1.0 - ys)
    border_dist = np.minimum(border_x, border_y)
    inlay = ((border_dist > 0.032) & (border_dist < 0.039)).astype(np.float32)
    center_line = (np.abs(xs - 0.5) < 0.003).astype(np.float32) * ((ys > 0.04) & (ys < 0.96)).astype(np.float32)
    mark = np.clip(inlay + 0.65 * center_line, 0.0, 1.0)

    base_r = base_r * (1.0 - 0.25 * mark) + 0.52 * mark
    base_g = base_g * (1.0 - 0.25 * mark) + 0.38 * mark
    base_b = base_b * (1.0 - 0.25 * mark) + 0.22 * mark

    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[..., 0] = np.clip(base_r, 0.0, 1.0)
    rgba[..., 1] = np.clip(base_g, 0.0, 1.0)
    rgba[..., 2] = np.clip(base_b, 0.0, 1.0)

    img = bpy.data.images.new("Custom_Hardwood_Albedo", width=size, height=size, alpha=False)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img


def make_materials(wood_img: bpy.types.Image) -> dict[str, bpy.types.Material]:
    # 1. Varnished hardwood top with packed procedural wood grain
    mat_top = bpy.data.materials.new("Table_Hardwood_Top")
    mat_top.use_nodes = True
    nt = mat_top.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = wood_img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.52
    bsdf.inputs["Coat Weight"].default_value = 0.25
    bsdf.inputs["Coat Roughness"].default_value = 0.22

    # 2. Dark espresso hardwood for apron, bevel trim & legs
    mat_frame = bpy.data.materials.new("Table_Dark_Wood")
    mat_frame.use_nodes = True
    b2 = mat_frame.node_tree.nodes.get("Principled BSDF")
    b2.inputs["Base Color"].default_value = (0.09, 0.055, 0.035, 1.0)
    b2.inputs["Roughness"].default_value = 0.62

    # 3. Brushed brass corner brackets & leveling feet
    mat_brass = bpy.data.materials.new("Table_Brass_Hardware")
    mat_brass.use_nodes = True
    b3 = mat_brass.node_tree.nodes.get("Principled BSDF")
    b3.inputs["Base Color"].default_value = (0.78, 0.58, 0.22, 1.0)
    b3.inputs["Metallic"].default_value = 0.90
    b3.inputs["Roughness"].default_value = 0.26

    return {"top": mat_top, "frame": mat_frame, "brass": mat_brass}


def create_box_with_uv(
    name: str,
    size: tuple[float, float, float],
    center: tuple[float, float, float],
    mat: bpy.types.Material,
    bevel_width: float = 0.0,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    hx, hy = size[0] * 0.5, size[1] * 0.5
    for face in bm.faces:
        for loop in face.loops:
            co = loop.vert.co
            u = (co.x + hx) / max(size[0], 1e-4)
            v = (co.y + hy) / max(size[1], 1e-4)
            loop[uv_layer].uv = (u, v)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = center
    mesh.materials.append(mat)
    if bevel_width > 0.0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel_width
        mod.segments = 2
        mod.limit_method = "ANGLE"
    return obj


def build_table() -> list[bpy.types.Object]:
    wood_img = generate_wood_texture(1024)
    mats = make_materials(wood_img)
    objs: list[bpy.types.Object] = []

    half_x = 2.90
    half_y = 1.775
    top_z = 1.116

    # Top playing slab (flat top strictly at Z = 1.116, thickness 0.056 -> Z=1.060..1.116)
    objs.append(
        create_box_with_uv(
            "Table_Playing_Deck",
            size=(half_x * 2.0, half_y * 2.0, 0.056),
            center=(0.0, 0.0, top_z - 0.028),
            mat=mats["top"],
            bevel_width=0.0,  # Keep top edge crisp for measureDeck() exact rect
        )
    )

    # Lower chamfered hardwood sub-apron lip (Z = 0.99..1.060, inset slightly)
    objs.append(
        create_box_with_uv(
            "Table_Under_Slab",
            size=(half_x * 2.0 - 0.06, half_y * 2.0 - 0.06, 0.072),
            center=(0.0, 0.0, 1.025),
            mat=mats["frame"],
            bevel_width=0.012,
        )
    )

    # Recessed structural apron rails (Z = 0.85..0.99)
    apron_hx = half_x - 0.24
    apron_hy = half_y - 0.20
    objs.append(create_box_with_uv("Apron_Front", (apron_hx * 2.0, 0.08, 0.14), (0.0, -apron_hy, 0.92), mats["frame"], 0.008))
    objs.append(create_box_with_uv("Apron_Back", (apron_hx * 2.0, 0.08, 0.14), (0.0, apron_hy, 0.92), mats["frame"], 0.008))
    objs.append(create_box_with_uv("Apron_Left", (0.08, apron_hy * 2.0, 0.14), (-apron_hx, 0.0, 0.92), mats["frame"], 0.008))
    objs.append(create_box_with_uv("Apron_Right", (0.08, apron_hy * 2.0, 0.14), (apron_hx, 0.0, 0.92), mats["frame"], 0.008))

    # 4 sturdy tapered legs + brass leveling feet + lower stretchers
    leg_x = apron_hx - 0.02
    leg_y = apron_hy - 0.02
    for idx, (lx, ly) in enumerate(((-leg_x, -leg_y), (leg_x, -leg_y), (-leg_x, leg_y), (leg_x, leg_y))):
        bm_leg = bmesh.new()
        rings = [
            [Vector((-0.055, -0.055, 0.04)), Vector((0.055, -0.055, 0.04)), Vector((0.055, 0.055, 0.04)), Vector((-0.055, 0.055, 0.04))],
            [Vector((-0.082, -0.082, 0.99)), Vector((0.082, -0.082, 0.99)), Vector((0.082, 0.082, 0.99)), Vector((-0.082, 0.082, 0.99))],
        ]
        v0 = [bm_leg.verts.new(p) for p in rings[0]]
        v1 = [bm_leg.verts.new(p) for p in rings[1]]
        for j in range(4):
            jn = (j + 1) % 4
            bm_leg.faces.new((v0[j], v0[jn], v1[jn], v1[j]))
        bm_leg.faces.new(list(reversed(v0)))
        bm_leg.faces.new(v1)
        bmesh.ops.recalc_face_normals(bm_leg, faces=bm_leg.faces)
        mesh = bpy.data.meshes.new(f"Table_Leg_{idx}")
        bm_leg.to_mesh(mesh)
        bm_leg.free()
        leg_obj = bpy.data.objects.new(f"Table_Leg_{idx}", mesh)
        bpy.context.scene.collection.objects.link(leg_obj)
        leg_obj.location = (lx, ly, 0.0)
        mesh.materials.append(mats["frame"])
        mod = leg_obj.modifiers.new("Bevel", "BEVEL")
        mod.width = 0.01
        mod.segments = 2
        objs.append(leg_obj)

        # Brass foot ferrule (Z = 0.0..0.045)
        objs.append(
            create_box_with_uv(
                f"Table_Foot_Brass_{idx}",
                size=(0.125, 0.125, 0.045),
                center=(lx, ly, 0.0225),
                mat=mats["brass"],
                bevel_width=0.006,
            )
        )
        # Brass apron corner bracket
        objs.append(
            create_box_with_uv(
                f"Table_Corner_Bracket_{idx}",
                size=(0.175, 0.175, 0.06),
                center=(lx, ly, 0.96),
                mat=mats["brass"],
                bevel_width=0.004,
            )
        )

    # Lower H-stretcher rails for visual solidity
    objs.append(create_box_with_uv("Stretcher_L", (0.065, leg_y * 2.0, 0.065), (-leg_x, 0.0, 0.24), mats["frame"], 0.006))
    objs.append(create_box_with_uv("Stretcher_R", (0.065, leg_y * 2.0, 0.065), (leg_x, 0.0, 0.24), mats["frame"], 0.006))
    objs.append(create_box_with_uv("Stretcher_Center", (leg_x * 2.0, 0.065, 0.065), (0.0, 0.0, 0.24), mats["frame"], 0.006))

    return objs


def export_glb(objs: list[bpy.types.Object], filepath: str) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=filepath,
        use_selection=True,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_image_format="JPEG",
        export_jpeg_quality=88,
    )


def render_preview(out_path: str) -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 500
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"

    world = bpy.data.worlds.new("TablePreviewWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.18, 0.20, 0.25, 1.0)
        bg.inputs["Strength"].default_value = 0.65

    def add_light(name: str, loc: tuple[float, float, float], energy: float, size: float) -> None:
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (Vector((0, 0, 0.7)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

    add_light("Key", (4.5, -5.0, 4.5), 1400.0, 4.0)
    add_light("Fill", (-5.0, 4.0, 3.0), 650.0, 5.0)

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 38.0
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam_loc = Vector((4.8, -5.2, 3.1))
    cam.location = cam_loc
    cam.rotation_euler = (Vector((0.0, 0.0, 0.68)) - cam_loc).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam

    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)


def main() -> None:
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    os.makedirs(os.path.dirname(OUT_PREVIEW), exist_ok=True)
    reset_scene()
    objs = build_table()
    export_glb(objs, OUT_GLB)
    render_preview(OUT_PREVIEW)
    print(f"Generated table: glb={os.path.getsize(OUT_GLB)}B png={os.path.getsize(OUT_PREVIEW)}B")


if __name__ == "__main__":
    main()
