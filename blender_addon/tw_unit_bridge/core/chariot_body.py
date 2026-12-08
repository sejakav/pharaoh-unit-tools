"""Your own chariot body on a CA chariot's skeleton (roadmap D10 P3, part P0).

Added 8 Dec 2026 by a separate AI (Claude, builder "chariotbody"), not the add-on's original author. Design:
docs/designs/chariotbody.md. Untested in game.

A Pharaoh chariot is a war machine: its model (warmachines/chariot/<folder>/<model>.rigid_model_v2) is skinned to the
chariot's own skeleton, tech/<model>.anim (35 bones on 53 of CA's 54 chariot skeletons, measured from the file sizes:
the wheels, the pole pivot and the crew and horse attach points). The rule here: the skeleton is never written. Your
model is bound to the copied chariot's skeleton, which the unit editor ships as an unchanged copy, so the wheels, the
pole and the attach points stay exactly CA's.

import_chariot(): the tech skeleton's first frame becomes a "chariot rig" (game_skeleton.build_rig: every bone where CA put
it, the file's bone order kept), and the model's
first detail level becomes your meshes on it (vertex groups = CA's bones, CA's UVs and textures). The rig remembers
(custom property tw_chariot, JSON) the skeleton name and bone order, every bone's bind place, the RMV2 header's
skeleton name, CA's detail levels (distance, level, quality, triangles) and each part's material block (attach points,
texture paths, parameters), so the export can write a model the game reads the way it reads CA's.

export_chariot(): your meshes on that rig -> <name>.rigid_model_v2 (version 7, CA's skeleton name, bone indices in the
skeleton's order, 2 bone weights per vertex as CA's chariot materials are "weighted2", CA's number of detail levels at
CA's distances, each cut to CA's share of triangles, CA's material block for each part) and <name>_chariot.json for the
unit editor. Vertices without weights take the bone of the nearest weighted vertex (a new piece on the body follows
the body, a new spoke the wheel); a mesh parented to a bone follows that bone.

Game axes: as the add-on's other importers, game (x, y, z) -> armature (-x, -z, y) (ca_import.from_game).
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.kdtree import KDTree

from . import game_skeleton, rmv2   # game_skeleton: the horse builder's rig from a skeleton file (reused)
from .anim_export import C, read_anim
from .ca_import import _start_material, from_game
from .rmv2_export import _baked_copy, _decimated, _parts_of, _remove, _triangles, part_names, to_game, used_slots

PROP = "tw_chariot"            # on the chariot rig: what it came from (JSON)
PART = "tw_chariot_part"       # on a material (and the imported meshes): which CA part's material block it uses
COLLECTION = "Your chariot (from CA)"
MOVED_LIMIT = 0.001            # a rig bone more than 1 mm from CA's place is refused: the game plays CA's skeleton
SIZE_WARN = 0.15               # length, width or height more than 15 % off CA's: crew and beam stay at CA's places
TRIS_WARN = 1.5                # first detail level more than 1.5 x CA's triangles
TEX_KEYS = {rmv2.TEX_DIFFUSE: "diffuse", rmv2.TEX_NORMAL: "normal", rmv2.TEX_SPECULAR: "specular", rmv2.TEX_MASK: "mask"}


class ChariotError(ValueError):
    """A plain-words refusal."""


# ---------------------------------------------------------------- reading CA's files

def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))


def read_skeleton(data: bytes) -> dict:
    """A tech skeleton .anim (two frames, as every skeleton file): {name, bones [(name, parent)], bind [(t, q)]} in
    game axes, local to the parent, from the first frame."""
    a = read_anim(data)
    if not a["frames"] or not a["bones"]:
        raise ChariotError("the skeleton file has no bones (a wreck's skeleton has none: pick the chariot's own)")
    bind = []
    for t, q in a["frames"][0]:
        bind.append((tuple(t) if t is not None else (0.0, 0.0, 0.0), tuple(q) if q is not None else (0.0, 0.0, 0.0, 1.0)))
    return {"name": a["skeleton"], "bones": [(n, p) for n, p in a["bones"]], "bind": bind}


def bind_worlds(sk: dict) -> list:
    """Game-space bind world matrix of every bone."""
    out = []
    for (name, parent), (t, q) in zip(sk["bones"], sk["bind"]):
        L = Matrix.Translation(Vector(t)) @ Quaternion((q[3], q[0], q[1], q[2])).normalized().to_matrix().to_4x4()
        out.append(out[parent] @ L if 0 <= parent < len(out) else L)
    return out


def find_inputs(path) -> dict:
    """{model, skeleton, textures: {game path or name: local file}, ca_model} from a chariot.json the unit editor's
    "Copy chariot for Blender" wrote, or a .rigid_model_v2 with its tech skeleton (tech/<stem>.anim, or <stem>.anim)
    next to it."""
    path = Path(path)
    if path.suffix.lower() == ".json":
        man = json.loads(path.read_text(encoding="utf-8"))
        folder = path.parent
        model, skel = folder / man.get("file", ""), folder / man.get("tech", "")
        tex = {k: str(folder / v) for k, v in (man.get("textures") or {}).items()}
        out = {"model": model, "skeleton": skel, "textures": tex, "ca_model": man.get("model", ""),
               "ca_tech": man.get("tech_path", ""), "engine": man.get("engine", "")}
        # round 8 (separate AI, chariottex): CA's wreck, when Copy chariot for Blender copied it (its format is kept)
        if man.get("wreck_file") and (folder / man["wreck_file"]).is_file():
            out["wreck_file"], out["wreck_ca_path"] = folder / man["wreck_file"], man.get("wreck", "")
    else:
        model = path
        cands = [path.parent / "tech" / f"{path.stem}.anim", path.with_suffix(".anim")]
        skel = next((c for c in cands if c.is_file()), cands[0])
        out = {"model": model, "skeleton": skel, "textures": {}, "ca_model": "", "ca_tech": "", "engine": ""}
    if not out["model"].is_file():
        raise ChariotError(f"the chariot model {out['model'].name} is not there")
    if not out["skeleton"].is_file():
        raise ChariotError(f"the chariot's skeleton is missing: put tech/{out['model'].stem}.anim (from the same CA "
                           "chariot folder) next to the model, or use the unit editor's Copy chariot for Blender")
    return out


def _texture_file(game_path: str, textures: dict, folder: Path) -> str | None:
    """A texture the model names, found in the manifest's list or next to the model (by file name)."""
    if not game_path:
        return None
    if game_path in textures:
        return textures[game_path]
    name = game_path.replace("\\", "/").rsplit("/", 1)[-1]
    for k, v in textures.items():
        if k.replace("\\", "/").rsplit("/", 1)[-1].lower() == name.lower():
            return v
    for cand in (folder / name, folder / "tex" / name):
        if cand.is_file():
            return str(cand)
    return None


# ---------------------------------------------------------------- import

def import_chariot(context, path, name: str | None = None) -> tuple:
    """CA's chariot as your starting meshes on its own skeleton. (rig, meshes, notes)."""
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    src = find_inputs(path)
    skel_bytes = Path(src["skeleton"]).read_bytes()
    sk = read_skeleton(skel_bytes)
    model = rmv2.read(Path(src["model"]).read_bytes())
    stem = name or Path(src["model"]).stem
    bones = [b for b, _p in sk["bones"]]
    notes = []
    # the rig: game_skeleton's (bones at the bind pose, file bone order kept, //skeleton// marker), so the add-on's
    # other tools see the chariot skeleton too
    rig = game_skeleton.build_rig(context, skel_bytes, name=f"TW Chariot ({stem})")
    col = bpy.data.collections.get(COLLECTION) or bpy.data.collections.new(COLLECTION)
    if col.name not in context.scene.collection.children:
        context.scene.collection.children.link(col)
    meshes, parts_info, mats = [], [], {}
    lod0 = model.lods[0]
    for pi, part in enumerate(lod0.parts):
        parts_info.append({"name": part.material.name, "material": _b64(part.material.write()),
                           "material_type": part.material_type, "flags": part.flags,
                           "shader": _b64(part.shader_name), "shader_unknown": _b64(part.shader_unknown),
                           "shader_zero": _b64(part.shader_zero), "vertex_type": part.material.vertex_type})
        if part.vertices is None:
            notes.append(f"part {pi + 1} ({part.material.name}): not a skinned part, left out (kept as CA's in the "
                         "model you export only if you add it back)")
            continue
        v = part.vertices
        top = int(v["bone"].max()) if len(v) else 0
        if top >= len(bones):
            raise ChariotError(f"part {pi + 1} uses bone {top}, but the skeleton {Path(src['skeleton']).name} has "
                               f"{len(bones)}: the model and skeleton are not from the same chariot")
        pos = from_game(v["pos"][:, :3].astype(np.float64))
        nrm = from_game(rmv2.unpack_unit(v["normal"]).astype(np.float64))
        uv = v["uv"].astype(np.float64)
        uv[:, 1] = 1.0 - uv[:, 1]
        tri = part.indices.reshape(-1, 3)[:, [0, 2, 1]].astype(np.int64)
        nm = f"{stem}_part{pi + 1}" if len(lod0.parts) > 1 else stem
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
        ob.parent = rig
        ob.matrix_world = rig.matrix_world.copy()
        ob.modifiers.new("Armature", "ARMATURE").object = rig
        w = rmv2.weights(v)   # round 7 (separate AI, realdata): weighted2 = first byte and 255 minus it, as the game
        groups = {}
        for k in range(v["bone"].shape[1]):
            for vi in np.nonzero(w[:, k] > 0)[0]:
                bn = bones[int(v["bone"][vi, k])]
                g = groups.get(bn) or groups.setdefault(bn, ob.vertex_groups.new(name=bn))
                g.add([int(vi)], float(w[vi, k]), "ADD")
        tex = {}
        for slot, key in TEX_KEYS.items():
            f = _texture_file(part.material.texture(slot), src["textures"], Path(src["model"]).parent)
            if f:
                tex[key] = f
        mat = _start_material(nm, tex, skin=False)
        mat[PART] = pi
        ob.data.materials.append(mat)
        ob[PART] = pi
        mats[pi] = mat
        meshes.append(ob)
        if not tex:
            notes.append(f"{nm}: CA's textures were not found next to the model (shown plain; the export keeps "
                         "CA's texture paths)")
    worlds = bind_worlds(sk)
    allpos = np.concatenate([p.vertices["pos"][:, :3].astype(np.float64) for p in lod0.parts
                             if p.vertices is not None]) if meshes else np.zeros((1, 3))
    info = {"made_by": "Total War Unit Bridge, chariot body (separate AI)",
            "skeleton": sk["name"], "bones": [[b, p] for b, p in sk["bones"]],
            "bind_heads": {b: list((C @ W).to_translation()) for (b, _p), W in zip(sk["bones"], worlds)},
            "model_skeleton": _b64(model.skeleton_raw or b""), "model_skeleton_name": model.skeleton,
            "lods": [{"distance": l.distance, "level": l.level, "quality": l.quality, "pad": _b64(l.pad),
                      "triangles": sum(len(p.indices) // 3 for p in l.parts)} for l in model.lods],
            "parts": parts_info,
            "bbox": [allpos.min(0).tolist(), allpos.max(0).tolist()],
            "ca_model": src["ca_model"] or Path(src["model"]).name, "ca_tech": src["ca_tech"],
            "engine": src["engine"], "source": str(src["model"]), "skeleton_file": str(src["skeleton"])}
    # round 8 (separate AI, chariottex): CA's wreck format for Export Wreck, and the "My own textures" checkbox (off)
    if src.get("wreck_file"):
        from . import chariot_wreck
        try:
            info["wreck_template"] = chariot_wreck.template(Path(src["wreck_file"]).read_bytes())
            info["wreck_ca_path"] = src.get("wreck_ca_path", "")
        except (ValueError, OSError, IndexError) as exc:
            notes.append(f"CA's wreck could not be read ({exc}); Export Wreck will guess its format")
    rig[PROP] = json.dumps(info)
    from . import chariot_tex
    rig[chariot_tex.ROOT_PROP] = False
    context.view_layer.update()
    return rig, meshes, notes


def rig_info(rig) -> dict:
    if rig is None or rig.type != "ARMATURE" or PROP not in rig:
        raise ChariotError("pick the chariot rig that Import CA Chariot made (it remembers CA's skeleton)")
    return json.loads(rig[PROP])


def chariot_rig_of(objects):
    """The chariot rig among / behind the given objects (selected rig, or the parent / armature of a mesh)."""
    for o in objects:
        if o.type == "ARMATURE" and PROP in o:
            return o
    for o in objects:
        cands = [o.parent] + [m.object for m in getattr(o, "modifiers", []) if m.type == "ARMATURE"]
        for c in cands:
            if c is not None and c.type == "ARMATURE" and PROP in c:
                return c
    return None


def meshes_of(rig) -> list:
    """Mesh objects that belong to the chariot rig (parented to it or deformed by it), visible ones only."""
    out = []
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.data.polygons or o.hide_get():
            continue
        if o.parent == rig or any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers):
            out.append(o)
    return out


# ---------------------------------------------------------------- export

def moved_bones(rig, info) -> list:
    """[(bone, mm)] of rig bones more than MOVED_LIMIT from CA's place, plus CA bones the rig lacks (inf)."""
    out = []
    for b, head in info["bind_heads"].items():
        bone = rig.data.bones.get(b)
        if bone is None:
            out.append((b, float("inf")))
            continue
        d = (bone.head_local - Vector(head)).length
        if d > MOVED_LIMIT:
            out.append((b, d * 1000.0))
    return out


def _fill_weights(bases, rig, table) -> int:
    """Give every vertex without weight on a chariot bone the dominant bone of the nearest weighted vertex (of all the
    meshes); a mesh parented to a bone and without vertex groups follows that bone. Returns the vertices filled."""
    to_arm = rig.matrix_world.inverted()
    pts, owners, todo = [], [], []
    for o, b, _s, _n in bases:
        me = b.data
        idx = {vg.index: vg.name for vg in b.vertex_groups if vg.name in table}
        if o.parent == rig and o.parent_type == "BONE" and o.parent_bone in table and not idx:
            g = b.vertex_groups.get(o.parent_bone) or b.vertex_groups.new(name=o.parent_bone)
            g.add(list(range(len(me.vertices))), 1.0, "REPLACE")
            continue
        M = to_arm @ b.matrix_world
        for v in me.vertices:
            ws = [(g.weight, idx[g.group]) for g in v.groups if g.group in idx and g.weight > 0]
            if ws:
                pts.append(M @ v.co)
                owners.append(max(ws)[1])
            else:
                todo.append((b, v.index, M @ v.co))
    if not todo:
        return 0
    if not pts:
        root = "root" if "root" in table else table[min(1, len(table) - 1)]
        for b, vi, _co in todo:
            (b.vertex_groups.get(root) or b.vertex_groups.new(name=root)).add([vi], 1.0, "REPLACE")
        return len(todo)
    kd = KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    for b, vi, co in todo:
        _c, i, _d = kd.find(co)
        bn = owners[i]
        (b.vertex_groups.get(bn) or b.vertex_groups.new(name=bn)).add([vi], 1.0, "REPLACE")
    return len(todo)


def _two_weights(part: rmv2.Part) -> None:
    """A 4-weight part from rmv2_export -> 2 weights (the two heaviest, summing to 255), as CA's chariot parts."""
    v4 = part.vertices
    v2 = np.zeros(len(v4), rmv2.VERTEX_DTYPES[rmv2.VERTEX_WEIGHTED2])
    for f in ("pos", "normal", "uv", "bitangent", "tangent"):
        v2[f] = v4[f]
    w = v4["weight"].astype(np.int32)
    b = v4["bone"]
    order = np.argsort(-w, axis=1, kind="stable")[:, :2]
    rows = np.arange(len(v4))[:, None]
    top_w, top_b = w[rows, order], b[rows, order]
    s = np.maximum(top_w.sum(1), 1)
    first = np.rint(top_w[:, 0] * 255.0 / s).astype(np.int32)
    v2["weight"][:, 0] = first
    v2["weight"][:, 1] = 255 - first
    v2["bone"][:, 0] = top_b[:, 0]
    v2["bone"][:, 1] = np.where(255 - first > 0, top_b[:, 1], top_b[:, 0])
    part.vertices = v2


def _material_for(info, ca_index: int, name: str) -> rmv2.Material:
    raw = _unb64(info["parts"][ca_index]["material"])
    m = rmv2.Material.read(raw, 0, len(raw))
    m.vertex_type = rmv2.VERTEX_WEIGHTED2
    m.name = name[:31]
    m._raw_names = None
    return m


def _part_index(obj, slot: int, info) -> int:
    n = len(info["parts"])
    mats = obj.data.materials
    mat = mats[slot] if slot < len(mats) else None
    for src in (mat, obj):
        if src is not None and PART in src and 0 <= int(src[PART]) < n:
            return int(src[PART])
    return 0


def export_chariot(context, rig, out_path, objects=None, own_textures=None, texture_size=None) -> dict:
    """Your meshes on the chariot rig -> out_path (.rigid_model_v2) and <stem>_chariot.json. Returns a summary.
    own_textures (round 8, separate AI "chariottex"): None = the rig's "My own textures" checkbox; on, the four Pharaoh
    textures of every material are written next to the model and its parts name them (core/chariot_tex.py)."""
    from . import chariot_tex
    info = rig_info(rig)
    if own_textures is None:
        own_textures = chariot_tex.wanted(rig)
    table = [b for b, _p in info["bones"]]
    moved = moved_bones(rig, info)
    if moved:
        raise ChariotError("the chariot rig's bones must stay where CA put them (the game plays CA's skeleton): "
                           + ", ".join(f"{b} moved {mm:.1f} mm" if mm != float("inf") else f"{b} is missing"
                                       for b, mm in moved[:5]) + ". Undo the move, or import the chariot again")
    meshes = [o for o in (objects if objects is not None else meshes_of(rig)) if o.type == "MESH" and o.data.polygons]
    meshes.sort(key=lambda o: (PART not in o, int(o[PART]) if PART in o else 0, o.name))   # CA's parts first, in order
    if not meshes:
        raise ChariotError("no meshes on the chariot rig to export")
    stray = sorted({vg.name for o in meshes for vg in o.vertex_groups if vg.name not in table and
                    any(g.group == vg.index and g.weight > 0 for v in o.data.vertices for g in v.groups)})
    if stray:
        raise ChariotError("some vertices are weighted to bones the chariot doesn't have: " + ", ".join(stray[:6])
                           + ". Weight them to a chariot bone (root for the body, wheel_left_/right_ for wheels)")
    out_path = Path(out_path)
    pose_was = rig.data.pose_position
    rig.data.pose_position = "REST"
    context.view_layer.update()
    temps, warnings = [], []
    try:
        bases = []
        for o in meshes:
            b = _baked_copy(context, o, f"__tw_chariot0_{o.name}")
            temps.append(b)
            slots = used_slots(o)
            bases.append((o, b, slots, part_names(o, slots)))
        filled = _fill_weights(bases, rig, table)
        lods = info["lods"]
        ca_first = max(lods[0]["triangles"], 1)
        model = rmv2.Model(version=7, skeleton=info.get("model_skeleton_name") or info["skeleton"],
                           skeleton_raw=_unb64(info["model_skeleton"]) or None)
        lod_tris, part_mats = [], []   # part_mats: (part, its Blender material) for own textures
        for li, L in enumerate(lods):
            share = min(1.0, L["triangles"] / ca_first)
            lod = rmv2.Lod(distance=L["distance"], level=L["level"], quality=L["quality"], pad=_unb64(L["pad"]) or b"\0\0\0")
            n = 0
            for o, b, slots, names in bases:
                src = b if li == 0 else _decimated(context, b, share, f"__tw_chariot{li}_{o.name}")
                if src is not b:
                    temps.append(src)
                for part, slot, pname in zip(_parts_of(src, rig, table, names, slots), slots, names):
                    if part is None:
                        if li == 0:
                            raise ChariotError(f"{o.name}: a material has no faces")
                        continue   # a far detail level may lose a tiny piece
                    ci = _part_index(o, slot, info)
                    ca = info["parts"][ci]
                    _two_weights(part)
                    part.material = _material_for(info, ci, pname)
                    part.material_type = ca["material_type"]
                    part.flags = ca["flags"]
                    part.shader_name, part.shader_unknown, part.shader_zero = (
                        _unb64(ca["shader"]), _unb64(ca["shader_unknown"]), _unb64(ca["shader_zero"]))
                    lod.parts.append(part)
                    n += len(part.indices) // 3
                    mats = o.material_slots
                    part_mats.append((part, mats[slot].material if slot < len(mats) else None, li))
            if not lod.parts:
                raise ChariotError(f"detail level {li + 1} lost every part; give the model more triangles")
            model.lods.append(lod)
            lod_tris.append(n)
        tex = None
        if own_textures:   # round 8 (separate AI, chariottex): your own textures, next to the model
            if not any(m is not None for _p, m, _l in part_mats):
                raise ChariotError("My own textures is on, but the chariot meshes have no materials to make textures from")
            tex = chariot_tex.export_sets(meshes, out_path.parent, out_path.stem, texture_size or chariot_tex.SIZE)
            for part, mat, li in part_mats:
                prefix = tex["sets"].get(mat.name) if mat is not None else None
                if prefix:
                    chariot_tex.point_at(part.material, prefix)
                elif li == 0:
                    warnings.append(f"{part.material.name}: no material, so it keeps CA's textures")
            warnings += tex["warnings"][:3]
        data = rmv2.write(model)
        back = rmv2.read(data)              # reads back, or this raises before anything is written
        pos = np.concatenate([p.vertices["pos"][:, :3].astype(np.float64) for p in back.lods[0].parts])
        bbox = [pos.min(0).tolist(), pos.max(0).tolist()]
        ca_size = np.subtract(info["bbox"][1], info["bbox"][0])
        size = np.subtract(bbox[1], bbox[0])
        for axis, word in ((2, "length"), (0, "width"), (1, "height")):
            if ca_size[axis] > 0.05 and abs(size[axis] / ca_size[axis] - 1.0) > SIZE_WARN:
                warnings.append(f"the {word} is {size[axis]:.2f} m against CA's {ca_size[axis]:.2f} m: the crew still "
                                "stand at CA's places and the horses pull at CA's pole")
        if lod_tris[0] > TRIS_WARN * ca_first:
            warnings.append(f"{lod_tris[0]:,} triangles at the first detail level, CA's chariot has {ca_first:,}")
        if filled:
            warnings.append(f"{filled} vertices had no chariot bone and took the bone of the nearest weighted vertex")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(data)
        summary = {"made_by": "Total War Unit Bridge, chariot body (separate AI)", "model": out_path.name,
                   "ca_model": info["ca_model"], "ca_tech": info["ca_tech"], "engine": info.get("engine", ""),
                   "skeleton": info["skeleton"], "model_skeleton": model.skeleton, "bones": len(table),
                   "lods": [{"distance": l.distance, "triangles": t} for l, t in zip(model.lods, lod_tris)],
                   "ca_lods": [{"distance": L["distance"], "triangles": L["triangles"]} for L in lods],
                   "parts": [{"name": p.material.name, "textures": [rmv2._cstr(t) if isinstance(t, bytes) else t
                                                                    for _s, t in p.material.textures]}
                             for p in model.lods[0].parts],
                   "bbox": bbox, "ca_bbox": info["bbox"], "filled_vertices": filled, "warnings": warnings,
                   "textures": tex}   # round 8 (separate AI, chariottex): {sets, files, size} or None (CA's)
        man = out_path.with_name(f"{out_path.stem}_chariot.json")
        man.write_text(json.dumps(summary, indent=1), encoding="utf-8")
        summary["path"], summary["manifest"] = str(out_path), str(man)
        return summary
    finally:
        _remove(temps)
        rig.data.pose_position = pose_was
