"""Shared helpers for the ION LRT prop/vehicle GLB builders (Blender 4.3+, headless).

All sizes and positions are given in game (Three.js) metres: x right-of-origin,
y up, z forward. ``to_b`` is a proper rotation (not a mirror) into Blender's
Z-up frame, chosen so the glTF exporter (+Y up) writes the game frame back
unchanged: Blender (x, -z, y) -> glTF (x, y, z). No flip is needed in code.

Original meshes only. No third-party models, no official logos or marks.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from collections import defaultdict

import bmesh
import bpy
from mathutils import Matrix, Vector


def to_b(x: float, y: float, z: float) -> tuple[float, float, float]:
    return (x, -z, y)


def parse_out(default: str) -> str:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=default)
    return os.path.abspath(p.parse_args(argv).out)


def reset_scene() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for block in list(coll):
            try:
                coll.remove(block)
            except Exception:
                pass
    bpy.context.scene.unit_settings.system = "METRIC"


def srgb_to_linear(c: float) -> float:
    c = max(0.0, min(1.0, c))
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgb(h: int) -> tuple[float, float, float]:
    return (((h >> 16) & 255) / 255.0, ((h >> 8) & 255) / 255.0, (h & 255) / 255.0)


def make_mat(name: str, color, metallic: float = 0.3, roughness: float = 0.5,
             alpha: float = 1.0, emissive=None) -> bpy.types.Material:
    """color: sRGB tuple 0..1 or 0xRRGGBB. Converted to scene-linear for glTF."""
    if isinstance(color, int):
        color = hex_rgb(color)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    lin = tuple(srgb_to_linear(c) for c in color)
    bsdf.inputs["Base Color"].default_value = (*lin, 1.0)
    mat.diffuse_color = (*lin, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emissive is not None:
        e = hex_rgb(emissive) if isinstance(emissive, int) else emissive
        bsdf.inputs["Emission Color"].default_value = (*[srgb_to_linear(c) for c in e], 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.0
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND"
        try:
            mat.use_backface_culling = False
        except Exception:
            pass
    return mat


def new_empty(name: str, loc=(0, 0, 0), parent=None) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    obj.location = to_b(*loc)
    if parent is not None:
        obj.parent = parent
    bpy.context.collection.objects.link(obj)
    return obj


def _finish(name: str, bm: bmesh.types.BMesh, mat, parent, smooth: bool = False):
    try:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    except Exception:
        pass
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        mesh.shade_smooth()
    else:
        mesh.shade_flat()
    obj = bpy.data.objects.new(name, mesh)
    if mat is not None:
        mesh.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    bpy.context.collection.objects.link(obj)
    return obj


def box(name, w, h, d, x, y, z, mat, parent=None, bevel=0.0, rot_y=0.0, rot_x=0.0, rot_z=0.0):
    """Axis-aligned box w (x) × h (y) × d (z) centred at (x, y, z), optional edge bevel."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * w, v.co.y * d, v.co.z * h))
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, 0.45 * min(w, h, d)),
                        segments=2, affect="EDGES", profile=0.5)
    _rot_bm(bm, rot_x, rot_y, rot_z)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(to_b(x, y, z)))
    return _finish(name, bm, mat, parent, smooth=bevel > 0)


def _rot_bm(bm, rx=0.0, ry=0.0, rz=0.0):
    # Game-frame rotations: about game x (= Blender x), game y (= Blender z), game z (= Blender -y)
    if rx:
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(rx, 3, "X"))
    if rz:
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(-rz, 3, "Y"))
    if ry:
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(ry, 3, "Z"))


def cyl(name, r, length, x, y, z, axis, mat, parent=None, segs=16, r2=None, smooth=True,
        rx=0.0, ry=0.0, rz=0.0):
    """Cylinder (or cone if r2) along game axis 'x' | 'y' | 'z', centred at (x, y, z)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
                          radius1=r, radius2=r if r2 is None else r2, depth=length)
    if axis == "x":
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"))
    elif axis == "z":
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(-math.pi / 2, 3, "X"))
    _rot_bm(bm, rx, ry, rz)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(to_b(x, y, z)))
    obj = _finish(name, bm, mat, parent, smooth=smooth)
    if smooth:
        _auto_smooth(obj)
    return obj


def _auto_smooth(obj, angle=math.radians(40)):
    """Smooth sides, sharp caps: split edges sharper than ``angle`` (portable across 4.x)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    sharp = [e for e in bm.edges if e.is_manifold and e.calc_face_angle(0) > angle]
    if sharp:
        bmesh.ops.split_edges(bm, edges=sharp)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.shade_smooth()


def extrude_profile(name, prof, z0, z1, mat, parent=None, x0=0.0, smooth_angle=35.0):
    """Extrude a closed 2D (x, y) profile (CCW seen from +z) along game z from z0 to z1."""
    bm = bmesh.new()
    back = [bm.verts.new(to_b(x0 + px, py, z0)) for px, py in prof]
    front = [bm.verts.new(to_b(x0 + px, py, z1)) for px, py in prof]
    n = len(prof)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((back[i], back[j], front[j], front[i]))
    bm.faces.new(front)
    bm.faces.new(list(reversed(back)))
    obj = _finish(name, bm, mat, parent, smooth=True)
    _auto_smooth(obj, math.radians(smooth_angle))
    return obj


def rounded_rect_profile(half_w, y0, y1, r_top, r_bot=0.0, n=6, tumble=0.0):
    """CCW closed profile of a body section with rounded top (and optional bottom) corners."""
    pts = []
    xb = half_w
    xt = half_w - tumble

    def arc(cx, cy, r, a0, a1):
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))

    if r_bot > 0:
        arc(-xb + r_bot, y0 + r_bot, r_bot, math.pi, 1.5 * math.pi)
        arc(xb - r_bot, y0 + r_bot, r_bot, 1.5 * math.pi, 2 * math.pi)
    else:
        pts += [(-xb, y0), (xb, y0)]
    arc(xt - r_top, y1 - r_top, r_top, 0.0, 0.5 * math.pi)
    arc(-xt + r_top, y1 - r_top, r_top, 0.5 * math.pi, math.pi)
    return pts


def join_by_material(parent, keep=lambda o: False) -> None:
    """Join same-material mesh children of ``parent`` into ``<parent>-<material>``."""
    groups: dict[str, list] = defaultdict(list)
    for obj in list(parent.children):
        if obj.type != "MESH" or keep(obj):
            continue
        mat = obj.data.materials[0].name if obj.data.materials else "_none"
        groups[mat].append(obj)
    for mat, objs in groups.items():
        if len(objs) < 2:
            objs[0].name = f"{parent.name}-{mat}"
            continue
        with bpy.context.temp_override(object=objs[0], active_object=objs[0],
                                       selected_objects=objs, selected_editable_objects=objs):
            bpy.ops.object.join()
        objs[0].name = f"{parent.name}-{mat}"


def export_glb(path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    kw = dict(filepath=path, export_format="GLB", export_yup=True, export_apply=True,
              export_extras=True, export_cameras=False, export_lights=False,
              export_animations=False, export_skins=False, export_morph=False,
              export_texcoords=True, export_normals=True)
    try:
        valid = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
        kw = {k: v for k, v in kw.items() if k in valid or k == "filepath"}
    except Exception:
        pass
    print("export_scene.gltf ->", bpy.ops.export_scene.gltf(**kw))


def stats(path: str) -> None:
    tris = 0
    meshes = 0
    for o in bpy.data.objects:
        if o.type == "MESH":
            meshes += 1
            tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    print(f"STATS meshes={meshes} tris={tris} bytes={size} ({size / 1048576:.2f} MB) -> {path}")


def run(main) -> None:
    try:
        main()
        print("DONE")
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
