"""The far-away stand-in built from the parts: a few simple shapes per body segment, with the unit's weapon and
shield, painted with a small texture baked from the real model.

Added by a separate AI (Claude) in v0.5.9, not the add-on's original author.

What CA does (checked on troy_imposter_tunic_small_shield.rigid_model_v2, one of the 14 stand-ins Pharaoh's soldiers
share): one part, one material with its own small textures, LOD levels 4 and 5 (500 m and 10,000 m), 178 / 88
triangles; every vertex follows exactly one bone (head, spine_2, root, the arm and leg bones, a few finger bones);
the weapon and the shield are in it, on be_prop_1 and be_prop_2, in the props' own coordinates (the be_prop bones sit
at the origin in the bind pose, checked in humanoid01's skeleton). So past 500 m the soldier is that one model,
weapon and shield included.

What this does: each vertex of the unit's meshes goes to a segment by the bone it follows most (head, torso, hips
with the kilt, upper and lower arm, upper and lower leg, each side); a convex hull of each segment's points, cut down
to a few triangles, follows that segment's bone. The CA weapons and shield imported as reference (Import CA Model)
are added, cut down, on their be_prop bones. A 256 x 256 texture is baked from the real meshes (Cycles, selected to
active): colour, metal and faction mask; specular follows the exporter's convention; the normal map is flat.
"""
from __future__ import annotations

import math
import re

import bpy
import bmesh
import numpy as np

from . import dds_bc3 as dds
from . import pharaoh_textures as pt
from . import rmv2

LODS = ((4, 500.0, 1.0), (5, 10000.0, 0.5))          # level, distance, share of the triangles
SEGMENTS = {   # segment -> (the bone it follows, triangles at 500 m)
    "head": ("head", 28), "torso": ("spine_2", 36), "hips": ("root", 34),
    "upperarm_left": ("upperarm_left", 12), "upperarm_right": ("upperarm_right", 12),
    "lowerarm_left": ("lowerarm_left", 14), "lowerarm_right": ("lowerarm_right", 14),
    "upperleg_left": ("upperleg_left", 12), "upperleg_right": ("upperleg_right", 12),
    "lowerleg_left": ("lowerleg_left", 16), "lowerleg_right": ("lowerleg_right", 16),
}
PROP_TRIANGLES = {"shield": 36}          # anything else on a be_prop bone (a weapon): 20
ATTACH = "tw_ca_attach"                   # custom property of a reference prop: its be_prop bone
TEX_SIZE = 256


def segment_of(bone: str) -> str:
    b = bone.lower()
    side = "left" if "left" in b else "right" if "right" in b else ""
    if b.startswith(("head", "neck", "jaw", "eye", "brow", "lip", "tongue", "cheek", "nose", "ear")):
        return "head"
    if side and b.startswith("upperarm"):
        return f"upperarm_{side}"
    if side and b.startswith(("lowerarm", "hand", "finger", "thumb", "wrist")):
        return f"lowerarm_{side}"
    if side and b.startswith("upperleg"):
        return f"upperleg_{side}"
    if side and b.startswith(("lowerleg", "foot", "toe", "ankle", "knee")):
        return f"lowerleg_{side}"
    if b in ("root", "pelvis") or b.startswith(("skirt", "pelvis", "hip")):
        return "hips"
    return "torso"


def _new_object(context, name, verts, faces, matrix):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.validate()
    me.update()
    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = matrix.copy()
    context.scene.collection.objects.link(ob)
    return ob


def _hull(points, max_points=6000, seed=0):
    if len(points) > max_points:
        points = points[np.random.default_rng(seed).choice(len(points), max_points, replace=False)]
    bm = bmesh.new()
    for p in points:
        bm.verts.new(tuple(p))
    res = bmesh.ops.convex_hull(bm, input=bm.verts[:], use_existing_faces=False)
    drop = [v for v in bm.verts if not v.link_faces]           # the points inside the hull
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    verts = [tuple(v.co) for v in bm.verts]
    idx = {v: i for i, v in enumerate(bm.verts)}
    faces = [tuple(idx[v] for v in f.verts) for f in bm.faces]
    bm.free()
    return verts, faces


def _decimate_to(context, ob, triangles):
    ob.data.calc_loop_triangles()
    n = len(ob.data.loop_triangles)
    if n <= triangles:
        return
    mod = ob.modifiers.new("TW far", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = max(0.01, triangles / n)
    mod.use_collapse_triangulate = True
    with context.temp_override(object=ob, active_object=ob, selected_objects=[ob]):
        bpy.ops.object.modifier_apply(modifier=mod.name)


def _rigid(ob, bone):
    ob.vertex_groups.clear()
    g = ob.vertex_groups.new(name=bone)
    g.add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")


def reference_props(context):
    return [o for o in context.scene.objects if o.type == "MESH" and o.get(ATTACH) and o.data.polygons]


def build_shapes(context, meshes, arm, props=(), baked_copy=None):
    """The body segments' hulls and the props, each following one bone, in armature space (objects at the rig's
    transform). Returns (objects, notes)."""
    notes = []
    pts = {s: [] for s in SEGMENTS}
    temps = []
    try:
        for o in meshes:
            b = baked_copy(context, o, f"__tw_far_src_{o.name}") if baked_copy else o
            if b is not o:
                temps.append(b)
            names = {g.index: g.name for g in o.vertex_groups}
            to_arm = arm.matrix_world.inverted() @ b.matrix_world
            for v in b.data.vertices:
                best = max(v.groups, key=lambda g: g.weight, default=None)
                if best is None or best.weight <= 0:
                    continue
                pts[segment_of(names.get(best.group, ""))].append(tuple(to_arm @ v.co))
    finally:
        for t in temps:
            me = t.data
            bpy.data.objects.remove(t, do_unlink=True)
            if me.users == 0:
                bpy.data.meshes.remove(me)
    have = set(arm.data.bones.keys())
    objs = []
    for seg, (bone, tris) in SEGMENTS.items():
        p = np.array(pts[seg], np.float64)
        if len(p) < 8:
            continue
        if bone not in have:
            notes.append(f"{seg}: the rig has no bone {bone}, left out")
            continue
        verts, faces = _hull(p)
        ob = _new_object(context, f"__tw_far_{seg}", verts, faces, arm.matrix_world)
        _decimate_to(context, ob, tris)
        _rigid(ob, bone)
        ob["tw_far_kind"] = "body"
        objs.append(ob)
    for pr in props:
        bone = pr[ATTACH]
        if bone not in have:
            notes.append(f"{pr.name}: the rig has no bone {bone}, left out")
            continue
        me = pr.data.copy()
        ob = bpy.data.objects.new(f"__tw_far_prop_{pr.name}", me)
        ob.matrix_world = arm.matrix_world.copy()     # the prop's mesh is in the bone's own (bind = origin) frame
        context.scene.collection.objects.link(ob)
        ob.data.materials.clear()
        slot = str(pr.get("tw_ca_slot", "")).lower()
        _decimate_to(context, ob, PROP_TRIANGLES.get(slot, 20))
        _rigid(ob, bone)
        ob["tw_far_kind"] = "prop"
        ob["tw_far_source"] = pr.name
        objs.append(ob)
    return objs, notes


# ---------------------------------------------------------------- baking

def _source_socket(mat, what):
    """(socket or None, default value) feeding the colour / metal / mask the stand-in bakes from a material."""
    bsdf = pt.principled_node(mat)
    if what == "mask":
        node = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"
                     and pt.TW_NODES["mask"] in (n.name.strip().lower(), n.label.strip().lower())), None)
        return (node.outputs["Color"] if node else None), (0.0, 0.0, 0.0, 1.0)
    if bsdf is None:
        return None, (0.5, 0.5, 0.5, 1.0) if what == "base" else (0.0, 0.0, 0.0, 1.0)
    inp = bsdf.inputs["Base Color" if what == "base" else "Metallic"]
    if inp.is_linked:
        src = inp.links[0].from_socket
        node = src.node
        if node.type == "GROUP" and node.node_tree and node.node_tree.name.startswith("TW Faction Preview"):
            b = node.inputs["Base"]          # never bake the viewport's faction preview
            return (b.links[0].from_socket if b.is_linked else None), tuple(b.default_value)
        return src, None
    v = inp.default_value
    return None, (tuple(v) if hasattr(v, "__len__") else (v, v, v, 1.0))


def _bake_emit(context, low, highs, image, what):
    """Bake one quantity of the high meshes' materials onto `low`'s UVs through a temporary Emission shader."""
    undo = []
    for h in highs:
        for slot in h.material_slots:
            mat = slot.material
            if mat is None or not mat.use_nodes or any(u[0] is mat for u in undo):
                continue
            nt = mat.node_tree
            out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output),
                       next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None))
            if out is None:
                continue
            old = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].is_linked else None
            em = nt.nodes.new("ShaderNodeEmission")
            src, default = _source_socket(mat, what)
            if src is not None:
                nt.links.new(src, em.inputs["Color"])
            else:
                em.inputs["Color"].default_value = default if len(default) == 4 else (*default[:3], 1.0)
            nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
            undo.append((mat, em, out, old))
    node = low.active_material.node_tree.nodes.active
    node.image = image
    try:
        bpy.ops.object.select_all(action="DESELECT")
        for h in highs:
            h.select_set(True)
        low.select_set(True)
        context.view_layer.objects.active = low
        bpy.ops.object.bake(type="EMIT")
    finally:
        for mat, em, out, old in undo:
            nt = mat.node_tree
            nt.nodes.remove(em)
            if old is not None:
                nt.links.new(old, out.inputs["Surface"])


def bake_textures(context, shapes, highs_body, highs_props, size=TEX_SIZE, reach=0.08):
    """UV-pack the shapes into one atlas and bake colour, metal and mask from the real meshes. Returns
    ({'base', 'metal', 'mask'}: (size, size, 3) linear float arrays, top row first), notes."""
    scene = context.scene
    old = (scene.render.engine, getattr(scene.cycles, "samples", None))
    joined = _join_copy(context, shapes, "__tw_far_uv")
    for o in context.view_layer.objects:
        o.select_set(o is joined)
    context.view_layer.objects.active = joined
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.02)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    _copy_uvs(joined, shapes)
    _remove([joined])
    mat = bpy.data.materials.new("__tw_far_bake")
    mat.use_nodes = True
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    mat.node_tree.nodes.active = tex
    for s in shapes:
        s.data.materials.clear()
        s.data.materials.append(mat)
    out, notes = {}, []
    try:
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 1
        b = scene.render.bake
        b.use_selected_to_active, b.cage_extrusion, b.max_ray_distance = True, reach, reach * 3
        b.margin = 4
        groups = [([s for s in shapes if s.get("tw_far_kind") == "body"], highs_body),
                  ([s for s in shapes if s.get("tw_far_kind") == "prop"], highs_props)]
        for what in ("base", "metal", "mask"):
            img = bpy.data.images.new(f"__tw_far_{what}", size, size, alpha=False, float_buffer=True)
            img.colorspace_settings.name = "Non-Color"
            img.generated_color = (0.5, 0.5, 0.5, 1) if what == "base" else (0, 0, 0, 1)
            b.use_clear = True
            for k, (lows, highs) in enumerate(groups):
                if not lows or not highs:
                    continue
                low = _join_copy(context, lows, "__tw_far_bake_low")
                try:
                    _bake_emit(context, low, highs, img, what)
                finally:
                    _remove([low])
                b.use_clear = False          # the props go into the same image, around the body's islands
            px = np.empty(size * size * 4, np.float32)
            img.pixels.foreach_get(px)
            out[what] = px.reshape(size, size, 4)[::-1, :, :3].copy()
            bpy.data.images.remove(img)
    finally:
        scene.render.engine = old[0]
        if old[1] is not None:
            scene.cycles.samples = old[1]
        for s in shapes:
            s.data.materials.clear()
        bpy.data.materials.remove(mat)
    return out, notes


def _join_copy(context, objs, name):
    copies = []
    for o in objs:
        c = o.copy()
        c.data = o.data.copy()
        context.scene.collection.objects.link(c)
        copies.append(c)
    with context.temp_override(object=copies[0], active_object=copies[0], selected_objects=copies,
                               selected_editable_objects=copies):
        bpy.ops.object.join()
    copies[0].name = name
    return copies[0]


def _copy_uvs(joined, shapes):
    """The joined copy's UVs back onto the shapes (joining keeps each object's loops in order, one after another)."""
    src = joined.data.uv_layers.active.data
    k = 0
    for s in shapes:
        me = s.data
        lay = me.uv_layers.new(name="UVMap") if not me.uv_layers else me.uv_layers[0]
        n = len(me.loops)
        uv = np.empty(len(src) * 2, np.float32)
        src.foreach_get("uv", uv)
        lay.data.foreach_set("uv", uv[k * 2:(k + n) * 2])
        k += n


def _remove(objs):
    for o in objs:
        me = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)


def textures(maps):
    """The four Pharaoh textures of the stand-in from the baked maps, as the exporter writes any material:
    diffuse = colour x (1 - 0.7 metal), specular = mix(4% grey, colour, metal), gloss 0.25, flat normal."""
    base = np.clip(maps["base"], 0, 1)
    m = np.clip(maps["metal"][..., 0], 0, 1)
    n = base.shape[0]
    diffuse = np.ones((n, n, 4), np.float32)
    diffuse[..., :3] = dds.linear_to_srgb(base * (1 - 0.7 * m)[..., None])
    spec = np.empty((n, n, 4), np.float32)
    spec[..., :3] = dds.linear_to_srgb(pt.F0_DIELECTRIC * (1 - m)[..., None] + base * m[..., None])
    spec[..., 3] = 0.25
    normal = np.zeros((n, n, 4), np.float32)
    normal[..., 0] = 1.0
    normal[..., 1] = normal[..., 3] = 0.5
    mask = np.zeros((n, n, 4), np.float32)
    mask[..., :3] = np.clip(maps["mask"], 0, 1)
    return {"diffuse": diffuse, "specular": spec, "normal": normal, "mask": mask}


# ---------------------------------------------------------------- the whole job

def export(context, meshes, arm, out_dir, stem, skeleton, table, tables, baked_copy, parts_of, props=None):
    """Build, bake and write <stem>_standin.rigid_model_v2 and its four <stem>_standin_*.dds. Returns a result dict."""
    from pathlib import Path
    out_dir = Path(out_dir)
    props = list(reference_props(context) if props is None else props)
    pose_was = arm.data.pose_position
    arm.data.pose_position = "REST"          # the real meshes are baked from in the bind pose, as the shapes are
    context.view_layer.update()
    try:
        return _export(context, meshes, arm, out_dir, stem, skeleton, table, tables, baked_copy, parts_of, props)
    finally:
        arm.data.pose_position = pose_was


def _export(context, meshes, arm, out_dir, stem, skeleton, table, tables, baked_copy, parts_of, props):
    from pathlib import Path
    out_dir = Path(out_dir)
    shapes, notes = build_shapes(context, meshes, arm, props, baked_copy)
    if not shapes:
        raise ValueError("no body segment had enough points to build a stand-in from")
    try:
        prop_sources = [bpy.data.objects[s["tw_far_source"]] for s in shapes if s.get("tw_far_kind") == "prop"]
        maps, n2 = bake_textures(context, shapes, list(meshes), prop_sources)
        notes += n2
        set_name = f"{stem}_standin"
        for suffix, px in textures(maps).items():
            dds.write_dds_bc3(str(out_dir / f"{set_name}_{suffix}.dds"), px, srgb=suffix in ("diffuse", "specular"))
        far = _join_copy(context, shapes, "__tw_far_lod4")
        model = rmv2.Model(version=7, skeleton=skeleton)
        tris = []
        temps = [far]
        try:
            base_tris = len(far.data.polygons)
            for level, distance, share in LODS:
                src = far
                if share < 1.0:
                    src = _join_copy(context, [far], f"__tw_far_lod{level}")
                    temps.append(src)
                    _decimate_to(context, src, max(40, int(base_tris * share)))
                lod = rmv2.Lod(distance=distance, level=level, quality=0, pad=b"\0\0\0")
                parts = [p for p in parts_of(src, arm, table, [set_name], [0]) if p is not None]
                n = 0
                for p in parts:
                    m = p.material
                    m.attachments = [(nm, b"".join(np.array(r, "<f4").tobytes() for r in ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0))),
                                      table.index(nm)) for nm in tables["ca_standin_attachments"] if nm in table]
                    m.texture_dir = ""
                    m.textures = [(rmv2.TEX_DIFFUSE, f"{set_name}_diffuse.dds"), (rmv2.TEX_NORMAL, f"{set_name}_normal.dds"),
                                  (rmv2.TEX_SPECULAR, f"{set_name}_specular.dds"), (rmv2.TEX_MASK, f"{set_name}_mask.dds"),
                                  (rmv2.TEX_GLOSS, f"{set_name}_specular.dds")]
                    m.ints = [(0, 0)]
                    lod.parts.append(p)
                    n += len(p.indices) // 3
                model.lods.append(lod)
                tris.append(n)
            data = rmv2.write(model)
            rmv2.read(data)
            path = out_dir / f"{stem}_standin.rigid_model_v2"
            path.write_bytes(data)
        finally:
            _remove(temps)
    finally:
        _remove(shapes)
    return {"standin": str(path), "standin_lods": tris, "standin_set": set_name, "props": [p.name for p in props],
            "notes": notes}
