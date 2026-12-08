"""CA's own models in Blender, to build armour on: import a .rigid_model_v2 onto the game rig, and copy a CA body's bone
weights onto your own meshes.

Added by a separate AI (Claude) in v0.5.5, not the add-on's original author.

The import undoes what rmv2_export writes: game position (x, y, z) is armature space (-x, -z, y) (rmv2_export.to_game is
game = (-x, z, -y)), triangles are wound (a, c, b), v runs the other way, normals are bytes, and bone indices name bones
of the skeleton in the file's header (pharaoh_bone_tables.json). Skinned parts (2 or 4 weights) are fitted to; props on be_prop
bones (CA's weapons and shields) come in as reference only (v0.5.9), in the prop's own coordinates, for the far-away
stand-in, and are never fitted to.

Imported objects carry the custom property tw_ca_reference, so Export Pharaoh Unit never writes them, and tw_ca_slot,
the definition slot they came from (Body, Helm, Armor...), from the parts.json the unit editor's "Copy parts for Blender"
writes next to them.

weights_from_reference() gives each vertex of your mesh the bone weights of the reference surface straight under it
(along the vertex normal, up to 12 cm; else the nearest point), interpolated across that triangle, keeps the 4 heaviest and normalises them: armour then bends exactly like the skin
under it, which is how CA weights its own armour.

tidy_cloth() (v0.5.6) is for a skirt or kilt made as one closed piece. CA's kilts are wrapped: two side flaps on their
own bones (skirt_front_left/right_0 and _1) swing outward in attacks. A closed kilt that copies those bones folds into
a wedge and tears at the front, so their weight goes to the nearest parent bone that is kept, and the weights are
averaged with each vertex's neighbours a few times so no edge changes bone abruptly.
"""
import json
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import rmv2
from .rmv2_export import bone_tables
from .pharaoh_textures import TW_NODES

REF = "tw_ca_reference"
SLOT = "tw_ca_slot"
COLLECTION = "CA reference parts"
START_COLLECTION = "Your parts (from CA)"   # v0.5.7: CA parts imported as a starting mesh
# v0.5.7: the person slots of a variantmeshdefinition a part of your own can fill (CA's names; weapons and shields are
# props on be_prop bones and stay CA's)
PART_SLOTS = ("Body", "Helm", "Armor", "Boots", "Bracelet", "Amulet", "Beard")
BODY_SLOTS = ("body", "torso", "legs", "horse")   # "horse": CA's cavalry horse looks name the body slot so (round 7, realdata)
SLOT_ALIASES = {"horse": "Body"}   # round 7 (separate AI, realdata): a horse look's body slot as a part slot
RAY_REACH = 0.12   # how far inside an armour vertex the skin under it is looked for (m)
SIDE_FLAPS = ("skirt_front_left_0", "skirt_front_left_1", "skirt_front_right_0", "skirt_front_right_1")
SKIRT_PREFIX = "skirt_"
CLOTH_SMOOTH = 5   # rounds of averaging with the neighbours (each round half the vertex, half its neighbours)


def from_game(a: np.ndarray) -> np.ndarray:
    return np.stack([-a[:, 0], -a[:, 2], a[:, 1]], axis=1)


def _image(path, any_size=False):
    """any_size: keep an image Blender cannot decode (CA's two-channel normal maps): it is still copied on export."""
    if not path or not Path(path).is_file():
        return None
    try:
        img = bpy.data.images.load(str(path), check_existing=True)
        return img if (img.size[0] or any_size) else None
    except RuntimeError:
        return None


def _material(name, textures: dict):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    img = _image(textures.get("diffuse"))
    if img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nimg = _image(textures.get("normal"))
    if nimg is not None:   # CA's normal maps are BC5/DXT5 two-channel; shown as is, for looks only
        nimg.colorspace_settings.name = "Non-Color"
    return m


def _collection(context, name=COLLECTION):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        context.scene.collection.children.link(col)
    return col


def part_slot(slot) -> str:
    """CA's slot name in the add-on's spelling (Body, Helm...), or '' for a slot a part of your own cannot fill."""
    return next((s for s in PART_SLOTS if s.lower() == str(slot or "").lower()), "") or SLOT_ALIASES.get(str(slot or "").lower(), "")


def _start_material(name, textures: dict, skin: bool):
    """v0.5.7: CA's textures as Pharaoh texture nodes (exported as they are), the diffuse shown in the viewport."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.6
    y = 300
    for suffix, node_name in TW_NODES.items():
        img = _image(textures.get(suffix), any_size=True)
        if img is None:
            continue
        if suffix != "diffuse":
            img.colorspace_settings.name = "sRGB" if suffix == "specular" else "Non-Color"
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.name = tex.label = node_name.title()
        tex.location = (-700, y)
        y -= 280
        if suffix == "diffuse":
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if skin:
        m["tw_skin"] = True
    return m


# v0.5.9: a static prop's vertex (32 bytes; layout as the unit editor's card renderer reads CA's weapons and shields)
STATIC = np.dtype([("pos", "<f2", 4), ("uv", "<f2", 2), ("uv2", "<f2", 2), ("normal", "u1", 4),
                   ("bitangent", "u1", 4), ("tangent", "u1", 4), ("color", "u1", 4)])
ATTACH = "tw_ca_attach"


def _import_prop(context, col, arm, part, attach, slot, name, pi, tex):
    """v0.5.9: a CA weapon or shield, as reference, in its be_prop bone's own coordinates. The be_prop bones sit at the
    origin in the bind pose (humanoid01's skeleton), so in the rest pose it lies at the rig's origin; the far-away
    stand-in takes it from there."""
    v = np.frombuffer(part.raw_vertices, STATIC)
    pos = from_game(v["pos"][:, :3].astype(np.float64))
    uv = v["uv"].astype(np.float64)
    uv[:, 1] = 1.0 - uv[:, 1]
    tri = part.indices.reshape(-1, 3)[:, [0, 2, 1]].astype(np.int64)
    nm = f"{name}_part{pi + 1}" if pi else name
    me = bpy.data.meshes.new(nm)
    me.from_pydata(pos.tolist(), [], tri.tolist())
    lay = me.uv_layers.new(name="UVMap")
    lay.data.foreach_set("uv", uv[tri.ravel()].astype(np.float32).ravel())
    me.validate(clean_customdata=False)
    me.update()
    ob = bpy.data.objects.new(nm, me)
    col.objects.link(ob)
    ob.matrix_world = arm.matrix_world.copy()
    ob.data.materials.append(_material(nm, tex))
    ob[REF] = True
    ob[SLOT] = slot or ""
    ob[ATTACH] = attach
    return ob


def import_model(context, path, arm, textures=None, slot="", name=None, editable=False, attach=None) -> tuple[list, list[str]]:
    """One .rigid_model_v2, LOD 0, skinned to `arm`. textures: one {"diffuse": path, ...} per part. (objects, notes).
    editable (v0.5.7): a starting mesh of your own, not a reference: exported like your meshes, in its CA slot, with
    CA's textures as Pharaoh texture nodes."""
    path = Path(path)
    model = rmv2.read(path.read_bytes())
    tables = bone_tables()
    skel = model.skeleton or "humanoid01s"
    if skel not in tables and not skel.startswith("humanoid"):   # D10 P3 (separate AI, builder "horse")
        raise ValueError(f"{path.name} is bound to the {skel} skeleton: add its rig first ("
                         + ({"horse01": "Add Pharaoh Horse Rig, or ", "oxen01": "Add Pharaoh Ox Rig, or ",   # round 7 (realdata),
                             "camel01": "Add Pharaoh Camel Rig, or "}.get(skel, ""))                      # round 8 (beasts)
                         + f"Add Rig from Skeleton File with {skel}.anim), so its bones are known")
    table = tables.get(skel) or tables["humanoid01s"]
    have = set(arm.data.bones.keys())
    col = _collection(context, START_COLLECTION if editable else COLLECTION)
    objects, notes = [], []
    for pi, part in enumerate(model.lods[0].parts):
        if part.vertices is None:
            if attach and not editable and len(part.raw_vertices) == STATIC.itemsize * part.vertex_count:
                objects.append(_import_prop(context, col, arm, part, attach, slot, (name or path.stem), pi,
                                            (textures or [{}])[pi] if pi < len(textures or []) else {}))
                continue
            notes.append(f"{path.name} part {pi}: not a skinned part (a prop or another layout), left out")
            continue
        v = part.vertices
        pos = from_game(v["pos"][:, :3].astype(np.float64))
        nrm = from_game(rmv2.unpack_unit(v["normal"]).astype(np.float64))
        uv = v["uv"].astype(np.float64)
        uv[:, 1] = 1.0 - uv[:, 1]
        tri = part.indices.reshape(-1, 3)[:, [0, 2, 1]].astype(np.int64)
        nm = (name or path.stem) + (f"_part{pi + 1}" if len(model.lods[0].parts) > 1 else "")
        me = bpy.data.meshes.new(nm)
        me.from_pydata(pos.tolist(), [], tri.tolist())
        lay = me.uv_layers.new(name="UVMap")
        lay.data.foreach_set("uv", uv[tri.ravel()].astype(np.float32).ravel())
        me.validate(clean_customdata=False)
        me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), dtype=bool))
        if len(me.vertices) == len(nrm):
            me.normals_split_custom_set_from_vertices([tuple(n) for n in nrm])
        me.update()
        ob = bpy.data.objects.new(nm, me)
        col.objects.link(ob)
        ob.matrix_world = arm.matrix_world.copy()
        ob.parent = arm
        ob.matrix_parent_inverse = arm.matrix_world.inverted()
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        bones = v["bone"].astype(int)
        w = rmv2.weights(v)   # round 7 (separate AI, realdata): weighted2 = first byte and 255 minus it, as the game
        missing = set()
        groups = {}
        for k in range(bones.shape[1]):
            for vi in np.nonzero(w[:, k] > 0)[0]:
                bi = int(bones[vi, k])
                bname = table[bi] if bi < len(table) else None
                if bname is None or bname not in have:
                    missing.add(bname or str(bi))
                    continue
                g = groups.get(bname) or groups.setdefault(bname, ob.vertex_groups.new(name=bname))
                g.add([int(vi)], float(w[vi, k]), "ADD")
        if missing:
            notes.append(f"{nm}: weights on bones the rig does not have were dropped: {', '.join(sorted(missing))[:120]}")
        tex = (textures or [{}] * (pi + 1))
        t = tex[pi] if pi < len(tex) else {}
        ob[SLOT] = slot or ""
        if editable:
            # CA's bodies wear its skin material and have no faction mask (checked on the khopesh guards' parts)
            skin = part_slot(slot) == "Body" and not t.get("mask")
            ob.data.materials.append(_start_material(nm, t, skin))
            if hasattr(ob, "tw_part"):
                ob.tw_part.slot = part_slot(slot) or "NONE"
                ob.tw_part.version = "1"
        else:
            ob.data.materials.append(_material(nm, t))
            ob[REF] = True
        objects.append(ob)
    return objects, notes


def import_folder(context, folder, arm, files=None, editable=False, manifest_name="parts.json") -> tuple[list, list[str]]:
    """The parts the unit editor copied (its parts.json), or the given .rigid_model_v2 files with textures found next
    to them by name (<stem>_diffuse.dds, <stem>_normal.dds)."""
    folder = Path(folder)
    manifest = folder / manifest_name
    objects, notes = [], []
    if manifest.is_file() and not files:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for m in data.get("models", []):
            if m.get("attach") and editable:
                notes.append(f"{m.get('slot')}: a prop on {m['attach']}, left out (it stays CA's)")
                continue
            if not (folder / m["file"]).is_file():
                notes.append(f"{m.get('slot')}: {m['file']} is not in the folder, left out")
                continue
            tex = [{k: str(folder / v) for k, v in (t or {}).items() if v} for t in m.get("textures", [])]
            if editable and not part_slot(m.get("slot")):
                notes.append(f"{m.get('slot')}: not a slot a part of your own can fill, left out")
                continue
            obs, n = import_model(context, folder / m["file"], arm, tex, m.get("slot", ""), Path(m["file"]).stem,
                                  editable=editable, attach=m.get("attach"))
            objects += obs
            notes += n
        return objects, notes
    for f in files or sorted(folder.glob("*.rigid_model_v2")):
        f = Path(f)
        guess = {k: f.with_name(f"{f.stem}_{k}.dds") for k in ("diffuse", "normal", "specular", "mask")}
        obs, n = import_model(context, f, arm, [{k: str(p) for k, p in guess.items() if p.is_file()}] * 16,
                              editable=editable)
        objects += obs
        notes += n
    return objects, notes


# ---------------------------------------------------------------- weights from the reference

def reference_objects(context, body_only=True) -> list:
    refs = [o for o in context.scene.objects if o.type == "MESH" and o.get(REF) and not o.get(ATTACH)]
    if body_only:
        body = [o for o in refs if str(o.get(SLOT, "")).lower() in BODY_SLOTS]
        return body or refs
    return refs


def weights_from_reference(targets, sources, arm, max_bones=4) -> dict:
    """Copy bone weights from the nearest point of `sources` onto every vertex of `targets`. Returns stats."""
    bone_names = [b.name for b in arm.data.bones]
    col = {n: i for i, n in enumerate(bone_names)}
    verts, tris, W = [], [], []
    base = 0
    for s in sources:
        me = s.data
        me.calc_loop_triangles()
        mw = s.matrix_world
        co = [mw @ v.co for v in me.vertices]
        w = np.zeros((len(co), len(bone_names)))
        gname = {g.index: g.name for g in s.vertex_groups}
        for v in me.vertices:
            for g in v.groups:
                n = gname.get(g.group)
                if n in col:
                    w[v.index, col[n]] += g.weight
        verts += co
        tris += [tuple(base + i for i in t.vertices) for t in me.loop_triangles]
        W.append(w)
        base += len(co)
    if not tris:
        raise ValueError("no CA reference surface to take weights from: Import CA Model first")
    W = np.concatenate(W)
    bvh = BVHTree.FromPolygons(verts, tris)
    stats = {"vertices": 0, "far": 0, "max_distance": 0.0}
    for t in targets:
        if t.type != "MESH" or t.get(REF):
            continue
        for g in list(t.vertex_groups):
            if g.name in col:
                t.vertex_groups.remove(g)
        groups = {}
        mw = t.matrix_world
        nmat = mw.to_3x3().inverted().transposed()
        for v in t.data.vertices:
            p = mw @ v.co
            loc, _n, fi, dist = bvh.find_nearest(p)
            if loc is None:
                continue
            # the skin straight under the vertex (inward along its normal) when there is some facing the same way:
            # the plain nearest point can be another limb (a sleeve near the torso, a skirt between the legs)
            n = (nmat @ v.normal).normalized()
            hit, hn, hfi, hd = bvh.ray_cast(p + n * 0.002, -n, RAY_REACH)
            if hit is not None and hn.dot(n) > 0.3:
                loc, fi, dist = hit, hfi, hd
            a, b, c = (Vector(verts[i]) for i in tris[fi])
            ia, ib, ic = tris[fi]
            # barycentric coordinates of the nearest point
            v0, v1, v2 = b - a, c - a, loc - a
            d00, d01, d11, d20, d21 = v0.dot(v0), v0.dot(v1), v1.dot(v1), v2.dot(v0), v2.dot(v1)
            den = d00 * d11 - d01 * d01
            if abs(den) < 1e-18:
                l1 = l2 = 0.0
            else:
                l1 = (d11 * d20 - d01 * d21) / den
                l2 = (d00 * d21 - d01 * d20) / den
            l0 = 1.0 - l1 - l2
            w = l0 * W[ia] + l1 * W[ib] + l2 * W[ic]
            top = np.argsort(-w)[:max_bones]
            top = top[w[top] > 1e-4]
            total = float(w[top].sum())
            if total <= 0:
                continue
            for bi in top:
                n = bone_names[bi]
                g = groups.get(n) or groups.setdefault(n, t.vertex_groups.get(n) or t.vertex_groups.new(name=n))
                g.add([v.index], float(w[bi] / total), "REPLACE")
            stats["vertices"] += 1
            stats["max_distance"] = max(stats["max_distance"], dist)
            if dist > 0.15:
                stats["far"] += 1
        if t.parent is not arm:
            mw = t.matrix_world.copy()
            t.parent = arm
            t.matrix_parent_inverse = arm.matrix_world.inverted()
            t.matrix_world = mw
        if not any(m.type == "ARMATURE" and m.object is arm for m in t.modifiers):
            mod = t.modifiers.new("Armature", "ARMATURE")
            mod.object = arm
    return stats


def bone_weights(ob, bone_names) -> np.ndarray:
    """Vertices x bones matrix of the object's weights on the rig's bones (other vertex groups ignored)."""
    col = {n: i for i, n in enumerate(bone_names)}
    gcol = {g.index: col[g.name] for g in ob.vertex_groups if g.name in col}
    W = np.zeros((len(ob.data.vertices), len(bone_names)))
    for v in ob.data.vertices:
        for g in v.groups:
            c = gcol.get(g.group)
            if c is not None:
                W[v.index, c] += g.weight
    return W


def _set_bone_weights(ob, W, bone_names, max_bones=4):
    top = np.argsort(-W, 1)[:, :max_bones]
    rows = np.arange(len(W))[:, None]
    out = np.zeros_like(W)
    out[rows, top] = W[rows, top]
    out[out < 1e-4] = 0
    out /= np.maximum(out.sum(1, keepdims=True), 1e-9)
    every = list(range(len(W)))
    for bi, n in enumerate(bone_names):
        g = ob.vertex_groups.get(n)
        idx = np.nonzero(out[:, bi])[0]
        if g is None and not len(idx):
            continue
        g = g or ob.vertex_groups.new(name=n)
        g.remove(every)
        if not len(idx):
            ob.vertex_groups.remove(g)
            continue
        for vi in idx:
            g.add([int(vi)], float(out[vi, bi]), "REPLACE")


def tidy_cloth(ob, arm, drop=SIDE_FLAPS, iterations=CLOTH_SMOOTH, max_bones=4) -> dict:
    """For a skirt or kilt in one closed piece: no weight on CA's side-flap bones (it goes to their nearest kept
    parent), then smoothed. Returns {"flap_vertices", "skirt_vertices"}."""
    bones = arm.data.bones
    names = [b.name for b in bones]
    col = {n: i for i, n in enumerate(names)}
    W = bone_weights(ob, names)
    flap = np.zeros(len(W), bool)
    for n in drop:
        if n not in col:
            continue
        i = col[n]
        flap |= W[:, i] > 1e-4
        b = bones[n].parent
        while b is not None and b.name in drop:
            b = b.parent
        if b is not None:
            W[:, col[b.name]] += W[:, i]
        W[:, i] = 0
    me = ob.data
    edges = np.array([tuple(e.vertices) for e in me.edges], dtype=np.int64).reshape(-1, 2)
    if len(edges):
        for _ in range(iterations):
            acc = np.zeros_like(W)
            cnt = np.zeros(len(W))
            np.add.at(acc, edges[:, 0], W[edges[:, 1]])
            np.add.at(acc, edges[:, 1], W[edges[:, 0]])
            np.add.at(cnt, edges[:, 0], 1)
            np.add.at(cnt, edges[:, 1], 1)
            has = cnt > 0
            W[has] = 0.5 * W[has] + 0.5 * acc[has] / cnt[has, None]
    _set_bone_weights(ob, W, names, max_bones)
    skirt = [i for n, i in col.items() if n.startswith(SKIRT_PREFIX)]
    return {"flap_vertices": int(flap.sum()),
            "skirt_vertices": int((W[:, skirt].sum(1) > 0.05).sum()) if skirt else 0,
            "vertices": len(W)}


def flap_vertices(ob, arm, drop=SIDE_FLAPS) -> int:
    """How many vertices carry weight on CA's side-flap bones (a hint that the mesh is a skirt)."""
    names = [b.name for b in arm.data.bones]
    W = bone_weights(ob, names)
    cols = [i for i, n in enumerate(names) if n in drop]
    return int((W[:, cols].sum(1) > 0.05).sum()) if cols else 0
