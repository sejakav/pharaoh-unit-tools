"""Your own chariot break-up (roadmap D10 P3, part P1c): Break-up Pieces and Export Break-up.

Added 8 Dec 2026 by a separate AI (Claude, builder "breakup"), not the add-on's original author. Design:
docs/designs/breakup.md. Untested in game.

When a chariot dies the game plays its break-up: battlefield_engines.destruct_model `<model>_destruct.rigid_model_v2`
flown by destruct_anim `<model>_destruct.anim`, then leaves the wreck. Measured on CA's 49 break-ups (8 Dec 2026):
- a bone-less static model like the wreck (header "building", material 68, vertex layout 0, normals x/z swapped,
  positions around a pivot = the first three floats of the material transform), one part per flying piece whose
  material matrix index is the piece's bone in the clip (-1: the piece stays), one detail level at 1000 m;
- the clip's bones (`building_piece01_destruct01_anim`, no parents) place a piece at world = t + R (v + pivot);
- frame 0 is the live chariot moved SHIFT = 0.6 m forward (game +z): exact on 26 of 26 chariots whose pieces are cut
  from the live mesh;
- CA's wreck is the break-up's last frame (32 of 33), so the wreck shares that frame too.

make_pieces(): your chariot meshes (at rest) cut by CA's pieces: each face goes to the CA bone whose piece surface
(frame 0, moved back by SHIFT) is nearest its centre; a loose part whose faces mostly pick one bone goes whole to it. One object
per bone in the collection "Your break-up", custom property tw_breakup_bone = the bone (-1: stays), keyed to fly as
CA's clip (timeline frame 1 = your chariot) as a preview.

export_breakup(): the pieces -> <name>_destruct.rigid_model_v2 + <name>_destruct.json in CA's break-up format (CA's
header, level, part kind, shader and part name; the chariot body's material blocks: CA's textures or yours), one
static part per piece and material: matrix index = bone, stored v = R0^-1 (x + SHIFT - t0) - p, p = the piece's centre.
Optionally also the wreck where the pieces land (the clip's last frame), as CA's wreck is.

Game axes as the rest of the add-on: game (x, y, z) -> armature (-x, -z, y) (anim_export.C).
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

from . import chariot_body as cb, chariot_tex, chariot_wreck as cw, rmv2
from .anim_export import C, read_anim
from .ca_import import from_game
from .rmv2_export import _baked_copy, _parts_of, _remove, to_game, used_slots

SHIFT = (0.0, 0.0, 0.6)        # game axes: CA's break-up frame 0 (and wreck) = the live chariot moved 0.6 m forward
PIECE = "tw_breakup_bone"      # on a piece object: CA's break-up bone (-1 = the piece stays)
RIG = "tw_breakup_rig"         # on a piece object: the chariot rig it was cut from
COLLECTION = "Your break-up"
SUFFIX = "_destruct"
WHOLE = 0.8                    # a loose part whose faces pick one bone this often goes whole to it
MADE_BY = "Total War Unit Bridge, chariot break-up (separate AI)"


class BreakupError(ValueError):
    """A plain-words refusal."""


# ---------------------------------------------------------------- CA's break-up

def _game_matrix(t, q) -> Matrix:
    t = t if t is not None else (0.0, 0.0, 0.0)
    q = q if q is not None else (0.0, 0.0, 0.0, 1.0)
    return Matrix.Translation(Vector(t)) @ Quaternion((q[3], q[0], q[1], q[2])).normalized().to_matrix().to_4x4()


def to_armature(m_game: Matrix) -> Matrix:
    """A game-space 4x4 as the same move in the chariot rig's (armature) space."""
    return C @ m_game @ C.inverted()


def clip_worlds(anim: dict) -> list:
    """[[game world matrix per bone] per frame] of a break-up clip (parents composed; CA's have none)."""
    out = []
    for fr in anim["frames"]:
        ws = []
        for (_n, parent), (t, q) in zip(anim["bones"], fr):
            L = _game_matrix(t, q)
            ws.append(ws[parent] @ L if 0 <= parent < len(ws) else L)
        out.append(ws)
    return out


def ca_files(info: dict) -> dict:
    """CA's break-up files Copy chariot for Blender copied next to the chariot (chariot.json beside the model Import
    CA Chariot read): {model, clip, json, ca_model, ca_clip}."""
    src = Path(info.get("source") or "")
    man_path = src.parent / "chariot.json"
    if not man_path.is_file():
        raise BreakupError("CA's break-up was not found: Import CA Chariot from the chariot.json the unit editor's Copy "
                           "chariot for Blender wrote (it copies the break-up too), and keep that folder")
    man = json.loads(man_path.read_text(encoding="utf-8"))
    model, clip = man.get("break_up_file") or "", man.get("break_up_anim_file") or ""
    if not model or not (man_path.parent / model).is_file():
        raise BreakupError("this chariot's folder has no copy of CA's break-up: press Copy chariot for Blender again in "
                           "the unit editor (it copies the break-up since round 8) and import the chariot again")
    if not clip or not (man_path.parent / clip).is_file():
        raise BreakupError("CA's break-up clip was not copied with the chariot, so there is no flight to reuse; CA's "
                           "break-up stays")
    return {"model": man_path.parent / model, "clip": man_path.parent / clip, "json": man_path,
            "ca_model": man.get("break_up") or "", "ca_clip": man.get("break_up_anim") or ""}


def read_ca(info: dict) -> dict:
    """CA's break-up of the imported chariot: its format, its clip's frames and its pieces at frame 0 (where they sit
    on the live chariot, in armature space)."""
    f = ca_files(info)
    model = rmv2.read(f["model"].read_bytes())
    try:
        anim = read_anim(f["clip"].read_bytes())
    except (ValueError, IndexError, struct.error) as exc:
        raise BreakupError(f"CA's break-up clip {f['clip'].name} can't be read ({exc}); CA's break-up stays")
    # CA's 13 empty clips: no bones (54 bytes), or one bone held still with no frames of motion (120 bytes)
    if not anim["bones"] or len(anim["frames"]) < 2:
        raise BreakupError(f"CA's break-up clip {f['clip'].name} is empty: on this chariot nothing flies apart (13 of "
                           "CA's chariots are so). CA's break-up stays")
    worlds = clip_worlds(anim)
    n = len(anim["bones"])
    shift = np.asarray(SHIFT)
    pts, owners, tris, tri_owner, off = [], [], [], [], 0
    for p in model.lods[0].parts:
        if p.material.vertex_type != rmv2.VERTEX_STATIC:
            raise BreakupError(f"CA's break-up part {p.material.name} is not a static part (layout "
                               f"{p.material.vertex_type}); this add-on writes only CA's static kind")
        v = np.frombuffer(p.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64)
        v = v + np.frombuffer(p.material.transform[:12], "<f4").astype(np.float64)
        b = p.material.matrix_index
        if 0 <= b < n:
            G = np.array(worlds[0][b])
            v = v @ G[:3, :3].T + G[:3, 3]
        pts.append(from_game(v - shift))
        owners += [b if 0 <= b < n else -1] * len(v)
        t = p.indices.reshape(-1, 3).astype(np.int64)
        t = t[(t < len(v)).all(1)]
        tris.append(t + off)
        tri_owner += [b if 0 <= b < n else -1] * len(t)
        off += len(v)
    first = model.lods[0].parts[0] if model.lods[0].parts else None
    lod = model.lods[0]
    tpl = {"skeleton": model.skeleton, "skeleton_raw": model.skeleton_raw,
           "lod": {"distance": lod.distance, "level": lod.level, "quality": lod.quality, "pad": lod.pad},
           "material_type": first.material_type if first else cw.MATERIAL_DEFAULT, "flags": first.flags if first else 0,
           "shader": (first.shader_name, first.shader_unknown, first.shader_zero) if first else None,
           "part_name": first.material.name if first else "building_piece01_destruct01_ani"}
    return {"files": f, "bones": n, "frames": worlds, "fps": anim["fps"], "points": np.concatenate(pts) if pts else
            np.zeros((0, 3)), "owners": np.asarray(owners, np.int64), "template": tpl,
            "tris": np.concatenate(tris) if tris else np.zeros((0, 3), np.int64),
            "tri_owners": np.asarray(tri_owner, np.int64),
            "used": sorted({p.material.matrix_index for p in model.lods[0].parts})}


# ---------------------------------------------------------------- the pieces

def pieces_of(rig) -> list:
    """The break-up pieces cut from this chariot rig (hidden ones too)."""
    return [o for o in bpy.data.objects if o.type == "MESH" and PIECE in o and o.get(RIG) == rig.name]


def _islands(me) -> np.ndarray:
    """Island id per face (faces sharing a vertex are one loose part)."""
    nv = len(me.vertices)
    parent = np.arange(nv)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for poly in me.polygons:
        vs = poly.vertices
        r0 = find(vs[0])
        for v in vs[1:]:
            r = find(v)
            if r != r0:
                parent[r] = r0
    return np.array([find(p.vertices[0]) for p in me.polygons], np.int64)


def labels(me, to_arm: Matrix, bvh: BVHTree, owners: np.ndarray) -> np.ndarray:
    """CA's bone for every face of `me` (the CA piece whose surface is nearest the face's centre; a loose part whose
    faces mostly pick one bone goes whole to it)."""
    lab = np.empty(len(me.polygons), np.int64)
    for i, poly in enumerate(me.polygons):
        _loc, _n, k, _d = bvh.find_nearest(to_arm @ poly.center)
        lab[i] = owners[k] if k is not None else -1
    isl = _islands(me)
    for iid in np.unique(isl):
        sel = isl == iid
        vals, counts = np.unique(lab[sel], return_counts=True)
        if counts.max() >= WHOLE * sel.sum():
            lab[sel] = vals[counts.argmax()]
    return lab


def _collection(context, rig):
    name = f"{COLLECTION} ({rig.name})"
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if col.name not in context.scene.collection.children:
        context.scene.collection.children.link(col)
    return col


def _key_flight(obj, rig, ca, bone: int) -> None:
    """Preview: the piece flies as CA's clip moves its bone (timeline frame 1 = the chariot as it stands)."""
    obj.rotation_mode = "QUATERNION"
    s = Matrix.Translation(Vector(SHIFT))
    G0inv = ca["frames"][0][bone].inverted()
    for f, ws in enumerate(ca["frames"]):
        M = rig.matrix_world @ to_armature(s.inverted() @ ws[bone] @ G0inv @ s)
        loc, rot, _sc = M.decompose()
        obj.location, obj.rotation_quaternion = loc, rot
        obj.keyframe_insert("location", frame=f + 1)
        obj.keyframe_insert("rotation_quaternion", frame=f + 1)
    obj.matrix_world = rig.matrix_world.copy()


def make_pieces(context, rig, objects=None, preview=True, hide=False) -> tuple:
    """Your chariot cut by CA's break-up pieces: (piece objects, notes). Earlier pieces of this rig are replaced."""
    info = cb.rig_info(rig)
    ca = read_ca(info)
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    meshes = [o for o in (objects if objects is not None else cb.meshes_of(rig))
              if o.type == "MESH" and o.data.polygons and PIECE not in o]
    if not meshes:
        raise BreakupError("no chariot meshes on the rig to cut into pieces")
    if not len(ca["tris"]):
        raise BreakupError("CA's break-up has no faces to cut your chariot by")
    bvh = BVHTree.FromPolygons([tuple(p) for p in ca["points"]], [tuple(int(i) for i in t) for t in ca["tris"]],
                               all_triangles=True)
    old = pieces_of(rig)
    _remove(old)
    col = _collection(context, rig)
    pose_was = rig.data.pose_position
    rig.data.pose_position = "REST"
    context.view_layer.update()
    temps, made, notes = [], [], []
    to_rig = rig.matrix_world.inverted()
    try:
        for o in meshes:
            base = _baked_copy(context, o, f"__tw_breakup_{o.name}")
            temps.append(base)
            to_arm = to_rig @ base.matrix_world
            lab = labels(base.data, to_arm, bvh, ca["tri_owners"])
            for bone in sorted(set(lab.tolist())):
                me = base.data.copy()
                bm = bmesh.new()
                bm.from_mesh(me)
                bm.faces.ensure_lookup_table()
                drop = [bm.faces[i] for i in np.nonzero(lab != bone)[0]]
                bmesh.ops.delete(bm, geom=drop, context="FACES")
                bm.to_mesh(me)
                bm.free()
                me.transform(to_arm)
                me.name = f"piece {bone:02d}" if bone >= 0 else "piece stays"
                ob = bpy.data.objects.new(me.name, me)
                col.objects.link(ob)
                ob.matrix_world = rig.matrix_world.copy()
                ob[PIECE], ob[RIG] = int(bone), rig.name
                if preview and bone >= 0:
                    _key_flight(ob, rig, ca, int(bone))
                made.append(ob)
    finally:
        _remove(temps)
        rig.data.pose_position = pose_was
    used = {int(o[PIECE]) for o in made}
    left = [b for b in ca["used"] if b >= 0 and b not in used]
    if left:
        notes.append(f"{len(left)} of CA's {ca['bones']} pieces got none of your chariot (they fly empty)")
    if old:
        notes.append(f"replaced {len(old)} earlier pieces")
    if hide:
        lc = context.view_layer.layer_collection.children.get(col.name)
        if lc is not None:
            lc.hide_viewport = True
    return made, notes


# ---------------------------------------------------------------- export

def _piece_parts(context, rig, ob, bone, ca, info, name, temps) -> list:
    """(rmv2.Part, its Blender material, pivot) of one piece in CA's break-up layout."""
    base = _baked_copy(context, ob, f"__tw_breakup_x_{ob.name}")
    temps.append(base)
    base.vertex_groups.clear()
    g = base.vertex_groups.new(name="root")
    g.add(list(range(len(base.data.vertices))), 1.0, "REPLACE")
    # the mesh's own coordinates are the chariot rig's space (the object's place is only the flight preview)
    n = len(base.data.vertices)
    co = np.zeros(n * 3)
    base.data.vertices.foreach_get("co", co)
    x = to_game(co.reshape(n, 3))
    s = Matrix.Translation(Vector(SHIFT))
    G0inv = ca["frames"][0][bone].inverted() if bone >= 0 else Matrix.Identity(4)
    A = G0inv @ s
    An = np.array(A)
    y = x @ An[:3, :3].T + An[:3, 3]
    pivot = (y.min(0) + y.max(0)) / 2.0
    A = Matrix.Translation(Vector(-pivot)) @ A
    base.matrix_world = rig.matrix_world @ to_armature(A)
    slots = used_slots(ob)
    out = []
    for part, slot in zip(_parts_of(base, rig, ["root"], [name] * len(slots), slots), slots):
        if part is None:
            continue
        mats = ob.material_slots
        out.append((part, mats[slot].material if slot < len(mats) else None, pivot, ob, slot))
    return out


def export_breakup(context, rig, out_dir, stem: str, wreck: bool = True) -> dict:
    """Your break-up pieces (made now if there are none) -> out_dir/<stem>_destruct.rigid_model_v2 + .json, and, when
    `wreck`, the wreck where they land (<stem>_destroyed, unless Export Wreck wrote one there)."""
    info = cb.rig_info(rig)
    ca = read_ca(info)
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    pieces = [o for o in pieces_of(rig) if o.data.polygons]
    made_now = False
    notes = []
    if not pieces:
        pieces, notes = make_pieces(context, rig, hide=True)
        made_now = True
    bad = sorted({int(o[PIECE]) for o in pieces if not -1 <= int(o[PIECE]) < ca["bones"]})
    if bad:
        raise BreakupError(f"piece bone number {bad[0]} is not one of CA's break-up bones (0 to {ca['bones'] - 1}, or "
                           "-1 for a piece that stays); fix the tw_breakup_bone of that piece")
    out_dir = Path(out_dir)
    own = None
    if chariot_tex.wanted(rig):
        own = cw._body_textures(out_dir, stem)
        if not own or not own.get("sets"):
            raise BreakupError(f"My own textures is on, but {stem}_chariot.json in {out_dir} lists no textures of yours: "
                               "run Export Chariot Body first (the pieces wear the body's textures)")
    tpl = ca["template"]
    temps, warnings = [], list(notes)
    try:
        lod = rmv2.Lod(distance=tpl["lod"]["distance"], level=tpl["lod"]["level"], quality=tpl["lod"]["quality"],
                       pad=tpl["lod"]["pad"] or b"\0\0\0")
        pieces.sort(key=lambda o: (int(o[PIECE]), o.name))
        summary_pieces = []
        for ob in pieces:
            bone = int(ob[PIECE])
            got = _piece_parts(context, rig, ob, bone, ca, info, tpl["part_name"], temps)
            tris = 0
            for part, mat, pivot, src, slot in got:
                ci = cb._part_index(src, slot, info)
                tp = info["parts"][min(ci, len(info["parts"]) - 1)]
                v = part.vertices
                part.raw_vertices = cw.to_static(v, np.zeros(3)).tobytes()
                part.vertex_count, part.vertices = len(v), None
                pos = v["pos"][:, :3].astype(np.float64)
                part.bbox = tuple(float(a) for a in np.concatenate([pos.min(0) + pivot, pos.max(0) + pivot]))
                part.material = cw._material(tp, tpl["part_name"], pivot)
                part.material.matrix_index = bone
                part.material_type, part.flags = tpl["material_type"], tpl["flags"]
                if tpl["shader"]:
                    part.shader_name, part.shader_unknown, part.shader_zero = tpl["shader"]
                if own:
                    prefix = own["sets"].get(mat.name) if mat is not None else None
                    if prefix:
                        chariot_tex.point_at(part.material, prefix)
                    else:
                        warnings.append(f"{ob.name}: its material has no texture set of yours; it keeps CA's")
                lod.parts.append(part)
                tris += len(part.indices) // 3
            summary_pieces.append({"object": ob.name, "bone": bone, "triangles": tris})
        if not lod.parts:
            raise BreakupError("the pieces have no faces to write")
        model = rmv2.Model(version=7, skeleton=tpl["skeleton"], skeleton_raw=tpl["skeleton_raw"] or None)
        model.lods.append(lod)
        data = rmv2.write(model)
        rmv2.read(data)                      # reads back, or this raises before anything is written
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{stem}{SUFFIX}.rigid_model_v2"
        path.write_bytes(data)
        used = sorted({p["bone"] for p in summary_pieces})
        summary = {"made_by": MADE_BY, "model": path.name, "ca_break_up": ca["files"]["ca_model"],
                   "ca_break_up_file": ca["files"]["model"].name, "ca_clip": ca["files"]["ca_clip"],
                   "bones": ca["bones"], "frames": len(ca["frames"]), "shift": list(SHIFT), "pieces": summary_pieces,
                   "bones_used": used, "skeleton": model.skeleton, "textures": own, "warnings": warnings,
                   "made_pieces": made_now}
        man = out_dir / f"{stem}{SUFFIX}.json"
        man.write_text(json.dumps(summary, indent=1), encoding="utf-8")
        summary["path"], summary["manifest"] = str(path), str(man)
    finally:
        _remove(temps)
    if wreck:
        summary["wreck"] = landing_wreck(context, rig, ca, pieces, out_dir, stem)
    return summary


def landing_wreck(context, rig, ca, pieces, out_dir, stem) -> dict | None:
    """The wreck where the pieces land (CA's wreck is its break-up's last frame), through Export Wreck's writer.
    Not written over a wreck that Export Wreck made (its json has no "source": "break-up")."""
    out_dir = Path(out_dir)
    old = out_dir / f"{stem}{cw.SUFFIX}.json"
    if old.is_file():
        try:
            if json.loads(old.read_text(encoding="utf-8")).get("source") != "break-up":
                return {"skipped": f"{old.name} was written by Export Wreck; it stays"}
        except ValueError:
            return {"skipped": f"{old.name} can't be read; it stays"}
    s = Matrix.Translation(Vector(SHIFT))
    temps = []
    try:
        for ob in pieces:
            bone = int(ob[PIECE])
            M = (ca["frames"][-1][bone] @ ca["frames"][0][bone].inverted() @ s) if bone >= 0 else s
            me = ob.data.copy()
            t = bpy.data.objects.new(f"__tw_breakup_land_{ob.name}", me)
            context.scene.collection.objects.link(t)
            t.matrix_world = rig.matrix_world @ to_armature(M)
            temps.append(t)
        res = cw.export_wreck(context, rig, out_dir, stem, objects=temps, shift=(0.0, 0.0, 0.0))
    finally:
        _remove(temps)
    man = Path(res["manifest"])
    j = json.loads(man.read_text(encoding="utf-8"))
    j["source"] = "break-up"
    man.write_text(json.dumps(j, indent=1), encoding="utf-8")
    return res
