"""Blender meshes on a game rig -> a Pharaoh .rigid_model_v2 with 4 LODs, plus a far-away stand-in model.

Added by a separate AI (v0.5.4), not the add-on's original author. This replaces the AssetEditor step for models.

Conventions (from AssetEditor's glTF importer, checked against the model it wrote from the same scene):
- game position = (-x, z, -y) of the rig's armature space; triangle corners are written (a, c, b);
- uv = (u, 1 - v); normal, tangent and bitangent are bytes round((v + 1) / 2 * 255) with w = 0; the bitangent
  points along the flipped v, and is made at right angles to the normal and tangent;
- up to 4 bones per vertex, by game-skeleton position, weights summing to exactly 255.
Layout as CA's own Pharaoh soldiers: material type 65, 4 bone weights, CA's 11 attachment points, LOD distances
10 / 20 / 30 / 500 m keeping about 100 / 55 / 27 / 12 % of the triangles, the first LOD at quality 2.
D11 (added by a separate AI): helmets and hair, shields and weapons switch earlier, at CA's own distances for those
parts (PART_LOD_DISTANCES); in a whole-soldier model they are cut down further at its 10 / 20 / 30 m instead.
The stand-in (variants.low_poly_filename) is what CA draws past 500 m: LOD levels 4 and 5, its texture paths inside.
"""

from __future__ import annotations

import json
from pathlib import Path

import bpy
import numpy as np

from . import rmv2

CA_LODS = ((1.0, 10.0), (0.55, 20.0), (0.27, 30.0), (0.12, 500.0))   # share of the first LOD's triangles, distance

# ---- D11 (added by a separate AI): CA's switch distances per kind of part --------------------------------------
# Measured on the Royal Khopesh Guards' own files: body, armour, legs and bracelet 10/20/30/500 m, hair 3/6/14/200,
# shield 4/10/15/500, khopesh 3/5/10/300 (the distance is the farthest each LOD is used). The shares stay the
# add-on's 100/55/27/12 %: on the khopesh they kept the outline better than CA's own 61/14/4 %.
LOD_SHARES = tuple(share for share, _d in CA_LODS)
PART_LOD_DISTANCES = {"body": (10.0, 20.0, 30.0, 500.0), "hair": (3.0, 6.0, 14.0, 200.0),
                      "shield": (4.0, 10.0, 15.0, 500.0), "weapon": (3.0, 5.0, 10.0, 300.0),
                      "horse": (15.0, 30.0, 45.0, 1000.0)}   # round 7 (separate AI, realdata): all 12 CA horse models read
SKELETON_KINDS = {"horse01": "horse"}   # round 7: a model on this skeleton takes this kind's distances (CA's horses)
# round 8 (separate AI, builder "beasts"): CA's ox (phar_sea_oxen_01) and camels (phar_uga_camel_01..03) switch at the
# horse's 15/30/45/1000 m too (read from the user's game, 8 Dec 2026)
SKELETON_KINDS.update({"oxen01": "horse", "camel01": "horse"})
SLOT_KINDS = {"Helm": "hair"}          # TW Slot -> kind; every other slot is "body"
_WEAPON_WORDS = ("sword", "khopesh", "spear", "axe", "mace", "club", "dagger", "knife", "weapon", "javelin", "bow",
                 "hammer", "sickle", "staff", "pike")


def part_kind(obj, slot: str | None = None) -> str:
    """D11: which of CA's distance sets a mesh follows. By its TW Slot (Helm -> hair) when it has one, otherwise by
    its weights: on be_prop bones -> shield (named so, or flat and wide) or weapon; on the head -> hair (a helmet,
    wig or hair); anything else -> body."""
    slot = slot or getattr(getattr(obj, "tw_part", None), "slot", "NONE")
    if slot and slot != "NONE":
        return SLOT_KINDS.get(slot, "body")
    me = obj.data
    names = {vg.index: vg.name for vg in obj.vertex_groups}
    totals: dict[str, float] = {}
    for v in me.vertices:
        for g in v.groups:
            if g.weight > 0 and g.group in names:
                totals[names[g.group]] = totals.get(names[g.group], 0.0) + g.weight
    whole = sum(totals.values())
    if whole <= 0:
        return "body"
    prop = sum(w for n, w in totals.items() if n.startswith("be_prop")) / whole
    if prop >= 0.9:
        low = obj.name.lower()
        if "shield" in low:
            return "shield"
        if any(w in low for w in _WEAPON_WORDS):
            return "weapon"
        dims = sorted(obj.dimensions, reverse=True)
        flat_wide = dims[0] > 0 and dims[1] >= 0.5 * dims[0] and dims[2] <= 0.35 * dims[0]
        return "shield" if flat_wide else "weapon"
    if totals.get("head", 0.0) / whole >= 0.9:
        return "hair"
    return "body"


def lod_plan(kinds) -> tuple[tuple[float, ...], dict[str, tuple[float, ...]]]:
    """D11: the model's LOD distances and each kind's share of its triangles per LOD. A model of one kind uses that
    kind's distances. A mixed model (a whole soldier with a helmet, shield or weapon) uses the distances of the kind
    that switches latest (the body's), and each other kind keeps, from each switch on, the share CA's distances for
    it would show there (a weapon past 10 m is at its last LOD, so it keeps 12 % from the model's LOD1 on)."""
    kinds = sorted(set(kinds) or {"body"})
    file_kind = max(kinds, key=lambda k: PART_LOD_DISTANCES[k])
    dist = PART_LOD_DISTANCES[file_kind]
    shares = {}
    for k in kinds:
        own = PART_LOD_DISTANCES[k]
        row = [LOD_SHARES[0]]
        for level in range(1, len(dist)):
            start = dist[level - 1]
            j = next((i for i, d in enumerate(own) if d > start), len(own) - 1)
            row.append(min(LOD_SHARES[j], row[-1]))
        shares[k] = tuple(row)
    return dist, shares
STANDIN_LODS = ((300, 500.0, 4), (150, 10000.0, 5))                    # triangles, distance, LOD level
MAX_VERTICES = 65535
_TABLES = Path(__file__).resolve().parent.parent / "profiles" / "skeletons" / "pharaoh_bone_tables.json"


def bone_tables() -> dict:
    tables = json.loads(_TABLES.read_text(encoding="utf-8"))
    # D10 P3 (separate AI, builder "horse"): rigs made from a skeleton file (horse01 ...) carry their bone order
    from .game_skeleton import bone_orders
    for name, order in bone_orders().items():
        tables.setdefault(name, order)
    return tables


def to_game(v: np.ndarray) -> np.ndarray:
    return np.stack([-v[:, 0], v[:, 2], -v[:, 1]], axis=1)


def _unit(v: np.ndarray, fallback) -> np.ndarray:
    n = np.linalg.norm(v, axis=1, keepdims=True)
    out = np.where(n > 1e-12, v / np.maximum(n, 1e-12), np.asarray(fallback, float))
    return out


def _quantize_weights(w: np.ndarray) -> np.ndarray:
    """(n, 4) weights summing to 1 -> bytes summing to 255 (largest remainder, as AssetEditor does)."""
    scaled = w * 255.0
    q = np.floor(scaled).astype(np.int32)
    rem = 255 - q.sum(axis=1)
    frac = scaled - q
    order = np.argsort(-frac, axis=1, kind="stable")
    for k in range(4):
        add = rem > k
        rows = np.nonzero(add)[0]
        q[rows, order[rows, k]] += 1
    return q.astype(np.uint8)


# ---------------------------------------------------------------- temporary mesh copies

def _baked_copy(context, obj, name: str) -> bpy.types.Object:
    """A plain mesh object with obj's evaluated shape (every modifier but the Armature), its vertex groups and
    world transform. Shape keys are dropped (the basis shape is used)."""
    hidden = [m for m in obj.modifiers if m.type == "ARMATURE" and m.show_viewport]
    for m in hidden:
        m.show_viewport = False
    try:
        deps = context.evaluated_depsgraph_get()
        deps.update()
        me = bpy.data.meshes.new_from_object(obj.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
    finally:
        for m in hidden:
            m.show_viewport = True
    me.name = name
    tmp = bpy.data.objects.new(name, me)
    tmp.matrix_world = obj.matrix_world.copy()
    for vg in obj.vertex_groups:
        tmp.vertex_groups.new(name=vg.name)
    context.scene.collection.objects.link(tmp)
    return tmp


def _decimated(context, src, ratio: float, name: str) -> bpy.types.Object:
    tmp = src.copy()
    tmp.data = src.data.copy()
    tmp.name = name
    context.scene.collection.objects.link(tmp)
    if ratio < 0.999:
        mod = tmp.modifiers.new(name="TW lod", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = max(0.001, ratio)
        mod.use_collapse_triangulate = True
        mod.use_symmetry = True
        mod.symmetry_axis = "X"
        with context.temp_override(object=tmp, active_object=tmp, selected_objects=[tmp]):
            bpy.ops.object.modifier_apply(modifier=mod.name)
    return tmp


def _remove(objs) -> None:
    meshes = [o.data for o in objs]
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    for me in meshes:
        if me.users == 0:
            bpy.data.meshes.remove(me)


def _triangles(obj) -> int:
    me = obj.data
    me.calc_loop_triangles()
    return len(me.loop_triangles)


# ---------------------------------------------------------------- one object -> parts

def _parts_of(obj, arm, table: list[str], part_names: list[str], used_slots: list[int]) -> list[rmv2.Part]:
    """The object's triangles as RMV2 parts, one per used material slot (in slot order)."""
    me = obj.data
    if not me.polygons:
        return []
    uv_layer = me.uv_layers.active or (me.uv_layers[0] if me.uv_layers else None)
    if uv_layer is None:
        raise ValueError(f"{obj.name} has no UV map, which the game's textures need")
    me.calc_tangents(uvmap=uv_layer.name)
    me.calc_loop_triangles()
    n_loops, n_verts = len(me.loops), len(me.vertices)

    def get(coll, attr, n, width, dtype=np.float32):
        a = np.zeros(n * width, dtype)
        coll.foreach_get(attr, a)
        return a.reshape(n, width) if width > 1 else a

    to_arm = np.array(arm.matrix_world.inverted() @ obj.matrix_world)
    lin = to_arm[:3, :3]
    nrm_mat = np.linalg.inv(lin).T
    co = get(me.vertices, "co", n_verts, 3) @ lin.T + to_arm[:3, 3]
    loop_vert = get(me.loops, "vertex_index", n_loops, 1, np.int32)
    loop_nrm = _unit(get(me.loops, "normal", n_loops, 3) @ nrm_mat.T, (0, 0, 1))
    loop_tan = get(me.loops, "tangent", n_loops, 3) @ lin.T
    loop_sign = get(me.loops, "bitangent_sign", n_loops, 1)
    uv = get(uv_layer.data, "uv", n_loops, 2)
    me.free_tangents()
    if np.linalg.det(lin) < 0:
        loop_sign = -loop_sign

    # bones and weights per Blender vertex: the 4 heaviest game bones, summing to 1
    gi_to_bone = {vg.index: table.index(vg.name) for vg in obj.vertex_groups if vg.name in table}
    bones = np.zeros((n_verts, 4), np.uint8)
    weights = np.zeros((n_verts, 4))
    unweighted = 0
    for v in me.vertices:
        ws = sorted(((g.weight, gi_to_bone[g.group]) for g in v.groups if g.group in gi_to_bone and g.weight > 0),
                    key=lambda x: -x[0])[:4]
        total = sum(w for w, _ in ws)
        if total <= 0:
            unweighted += 1
            continue
        for k, (w, b) in enumerate(ws):
            bones[v.index, k] = b
            weights[v.index, k] = w / total
    if unweighted:
        raise ValueError(f"{obj.name}: {unweighted} vertices have no weight on a bone of the game skeleton, so "
                         "they would not move. Run Move Mesh Skin to TW Rig, or paint those vertices")
    qweights = _quantize_weights(weights)

    # game-space corner data, packed as the 32-byte vertex
    g_pos = to_game(co)[loop_vert]
    g_nrm = to_game(loop_nrm)
    bit_blender = loop_sign[:, None] * np.cross(loop_nrm, _unit(loop_tan, (1, 0, 0)))
    g_tan = to_game(loop_tan)
    g_tan = _unit(g_tan - g_nrm * (g_nrm * g_tan).sum(1, keepdims=True), (1, 0, 0))
    g_ref = to_game(-bit_blender)                  # the game's v runs the other way
    cross = _unit(np.cross(g_nrm, g_tan), (0, 1, 0))
    g_bit = np.where(((cross * g_ref).sum(1) < 0)[:, None], -cross, cross)
    rec = np.zeros(n_loops, rmv2.VERTEX_DTYPES[rmv2.VERTEX_WEIGHTED4])
    rec["pos"][:, :3] = g_pos.astype(np.float16)
    rec["bone"] = bones[loop_vert]
    rec["weight"] = qweights[loop_vert]
    rec["normal"] = rmv2.pack_unit(g_nrm)
    rec["uv"][:, 0] = uv[:, 0].astype(np.float16)
    rec["uv"][:, 1] = (1.0 - uv[:, 1]).astype(np.float16)
    rec["bitangent"] = rmv2.pack_unit(g_bit)
    rec["tangent"] = rmv2.pack_unit(g_tan)

    tri_loops = get(me.loop_triangles, "loops", len(me.loop_triangles), 3, np.int32)
    tri_mat = get(me.loop_triangles, "material_index", len(me.loop_triangles), 1, np.int32)
    parts = []
    for name, slot in zip(part_names, used_slots):
        tl = tri_loops[tri_mat == slot]
        if not len(tl):
            parts.append(None)
            continue
        corners = tl[:, [0, 2, 1]].ravel()          # the game's winding
        keys = rec[corners].view(np.dtype((np.void, rec.dtype.itemsize)))
        uniq, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
        order = np.argsort(first)                     # keep first-use order
        remap = np.empty_like(order)
        remap[order] = np.arange(len(order))
        verts = rec[corners][first[order]]
        if len(verts) > MAX_VERTICES:
            raise ValueError(f"{name}: {len(verts):,} vertices, over the {MAX_VERTICES:,} a model part can hold. "
                             "Reduce to Budget first, or split the mesh")
        p = rmv2.Part(material_type=rmv2.MATERIAL_WEIGHTED, shader_name=b"\0" * 12)
        p.material = rmv2.Material(vertex_type=rmv2.VERTEX_WEIGHTED4, name=name[:31])
        p.vertices = verts
        p.indices = remap[inverse.ravel()].astype("<u2")
        pos = verts["pos"][:, :3].astype(np.float32)
        p.bbox = tuple(float(x) for x in np.concatenate([pos.min(0), pos.max(0)]))
        parts.append(p)
    return parts


def used_slots(obj) -> list[int]:
    """Material slots the object's faces use, in slot order (the add-on's texture export lists the same)."""
    idx = np.zeros(len(obj.data.polygons), np.int32)
    obj.data.polygons.foreach_get("material_index", idx)
    return sorted(set(idx.tolist())) or [0]


def part_names(obj, slots: list[int]) -> list[str]:
    """AssetEditor's names, which Section 7 of the unit editor matches: <object>, or <object>_part1.. per material."""
    return [obj.name] if len(slots) == 1 else [f"{obj.name}_part{k + 1}" for k in range(len(slots))]


def _attachment_names(skeleton: str, tables: dict) -> list:
    """The attach-point names CA's models on this skeleton carry: a built-in skeleton's own list (horse01: root,
    spine_1, spine_2, head, clav_left, clav_right, in that order on all 12 CA horse models read in round 7), else the
    soldier's. Round 7 (separate AI, builder "realdata")."""
    if not skeleton.startswith("humanoid"):
        from .game_skeleton import builtin_attachments
        names = builtin_attachments(skeleton)
        if names is not None:   # round 8 (beasts): [] is CA's camel (no attach points), not "unknown"
            return names
    return tables["ca_attachments"]


def _attachments(table: list[str], names: list[str]) -> list:
    identity = b"".join(np.array(r, "<f4").tobytes() for r in ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0)))
    return [(n, identity, table.index(n)) for n in names if n in table]


# ---------------------------------------------------------------- the model and its stand-in

def export_model(context, objects, arm, out_path: Path, skeleton: str,
                 standin_path: Path | None = None, set_names: dict | None = None, kinds=None) -> dict:
    """Write the model (4 LODs) and, if standin_path is given, the far-away stand-in.

    set_names: {object name: [texture set per used material]} from the texture export, for the stand-in's
    texture paths (<set>_diffuse.dds ...; the unit editor points them at the pack's copies).
    kinds (D11, added by a separate AI): None = each mesh's kind from part_kind(), a kind name for all meshes (a part
    exported by TW Slot), or {object name: kind}. They set the LOD distances and shares (lod_plan).
    """
    tables = bone_tables()
    if skeleton not in tables:
        raise ValueError(f"No bone table for the skeleton '{skeleton}' (known: humanoid01, humanoid01s)")
    table = tables[skeleton]
    meshes = [o for o in objects if o.type == "MESH" and o.data.polygons]
    if not meshes:
        raise ValueError("Select the mesh(es) to export")
    missing = sorted({vg.name for o in meshes for vg in o.vertex_groups if vg.name not in table})
    temps = []
    try:
        bases = []
        for o in meshes:
            b = _baked_copy(context, o, f"__tw_lod0_{o.name}")
            temps.append(b)
            slots = used_slots(o)
            bases.append((o, b, slots, part_names(o, slots)))
        first_tris = sum(_triangles(b) for _o, b, _s, _n in bases)
        # D11: per-kind distances and shares
        if kinds is None and skeleton in SKELETON_KINDS:   # round 7 (separate AI, realdata): a horse as CA's horses
            kinds = SKELETON_KINDS[skeleton]
        if isinstance(kinds, str):
            kind_of = {o.name: kinds for o in meshes}
        else:
            kind_of = {o.name: (kinds or {}).get(o.name) or part_kind(o) for o in meshes}
        distances, shares = lod_plan(kind_of.values())

        model = rmv2.Model(version=7, skeleton=skeleton)
        lod_tris = []
        for level, distance in enumerate(distances):
            lod = rmv2.Lod(distance=distance, level=level, quality=2 if level == 0 else 0, pad=b"\0\0\0")
            n = 0
            for o, b, slots, names in bases:
                share = shares[kind_of[o.name]][level]
                src = b if level == 0 else _decimated(context, b, share, f"__tw_lod{level}_{o.name}")
                if src is not b:
                    temps.append(src)
                for part in _parts_of(src, arm, table, names, slots):
                    if part is None:
                        raise ValueError(f"LOD {level + 1}: a material of {o.name} lost all its faces; "
                                         "give it more triangles or merge it")
                    part.material.attachments = _attachments(table, _attachment_names(skeleton, tables))
                    lod.parts.append(part)
                    n += len(part.indices) // 3
            model.lods.append(lod)
            lod_tris.append(n)
        data = rmv2.write(model)
        rmv2.read(data)                       # reads back, or this raises before anything is written
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(data)
        result = {"path": str(out_path), "lods": lod_tris, "parts": [p.material.name for p in model.lods[0].parts],
                  "skeleton": skeleton, "unmapped_groups": missing,
                  "distances": list(distances), "kinds": kind_of}          # D11

        if standin_path is not None:
            result.update(_write_standin(context, bases, first_tris, arm, table, tables, skeleton, standin_path,
                                         set_names, temps))
        return result
    finally:
        _remove(temps)


def _write_standin(context, bases, first_tris, arm, table, tables, skeleton, standin_path, set_names, temps) -> dict:
    stand = rmv2.Model(version=7, skeleton=skeleton)
    stand_tris = []
    for target, distance, level in STANDIN_LODS:
        lod = rmv2.Lod(distance=distance, level=level, quality=0, pad=b"\0\0\0")
        n = 0
        for o, b, slots, names in bases:
            src = _decimated(context, b, target / max(first_tris, 1), f"__tw_far{level}_{o.name}")
            temps.append(src)
            sets = (set_names or {}).get(o.name) or names
            for part, set_name in zip(_parts_of(src, arm, table, names, slots), sets):
                if part is None:
                    continue                  # a far-away stand-in may lose a tiny piece
                m = part.material
                m.attachments = _attachments(table, tables["ca_standin_attachments"])
                m.texture_dir = ""
                m.textures = [(rmv2.TEX_DIFFUSE, f"{set_name}_diffuse.dds"), (rmv2.TEX_NORMAL, f"{set_name}_normal.dds"),
                              (rmv2.TEX_SPECULAR, f"{set_name}_specular.dds"), (rmv2.TEX_MASK, f"{set_name}_mask.dds"),
                              (rmv2.TEX_GLOSS, f"{set_name}_specular.dds")]
                m.ints = [(0, 0)]
                lod.parts.append(part)
                n += len(part.indices) // 3
        stand.lods.append(lod)
        stand_tris.append(n)
    sdata = rmv2.write(stand)
    rmv2.read(sdata)
    Path(standin_path).write_bytes(sdata)
    return {"standin": str(standin_path), "standin_lods": stand_tris}


def export_standin(context, objects, arm, standin_path: Path, skeleton: str, set_names: dict | None = None) -> dict:
    """Added by a separate AI (v0.5.7): only the far-away stand-in, for a character exported as parts (built from
    the first version of each part, so the stand-in is one soldier)."""
    tables = bone_tables()
    table = tables[skeleton]
    meshes = [o for o in objects if o.type == "MESH" and o.data.polygons]
    temps = []
    try:
        bases = []
        for o in meshes:
            b = _baked_copy(context, o, f"__tw_far0_{o.name}")
            temps.append(b)
            slots = used_slots(o)
            bases.append((o, b, slots, part_names(o, slots)))
        first = sum(_triangles(b) for _o, b, _s, _n in bases)
        return _write_standin(context, bases, first, arm, table, tables, skeleton, standin_path, set_names, temps)
    finally:
        _remove(temps)
