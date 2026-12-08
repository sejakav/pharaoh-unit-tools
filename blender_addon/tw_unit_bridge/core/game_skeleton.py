"""A game rig from a skeleton file (roadmap D10 P3, your own horses): "Add Rig from Skeleton File".

Added by a separate AI (Claude, builder "horse"), 8 Dec 2026, not the add-on's original author. Design:
docs/designs/horse.md. Untested in game.

The add-on carries only the soldier skeleton (humanoid01s_rig.json). Other game skeletons, the horse's horse01 above
all (99 bones; its names and bind pose are only in the game's data.pack), come from their skeleton .anim: the unit
editor's "Copy CA's horse for Blender" copies animations/skeletons/horse01.anim next to CA's horse. A skeleton .anim is
an ordinary version 7 clip whose first frame is the bind pose (each bone's translation and rotation local to its
parent, game axes; the card renderer reads it the same way).

build_rig() makes the armature: every bone's head where the bind pose puts it, in armature space by anim_export's axis
change C (game (x, y, z) -> armature (-x, -z, y)), each bone pointing at its child (or on along its parent), roll 0, and
the //skeleton//<name> marker the exporters look for. The bone order of the file is kept on the armature
(ORDER_PROP), because an RMV2 vertex names its bones by position in that order: rmv2_export.bone_tables() lists it for
any rig in the file, so Export Pharaoh Unit, Import CA Model and Weights from CA Body work on it unchanged. The bind
pose is kept too (BIND_PROP), for horse clips later (P1: anim_export's per-bone offsets need it).
"""
from __future__ import annotations

import json
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

from .anim_export import C, read_anim

ORDER_PROP = "tw_bone_order"     # armature data: JSON list of the skeleton's bone names in file order
SKELETON_PROP = "tw_skeleton"    # armature data: the skeleton's name (horse01)
BIND_PROP = "tw_bind"            # armature data: JSON {bone: [[tx, ty, tz], [qx, qy, qz, qw]]}, game axes, local
MARKER_PREFIX = "//skeleton//"
MIN_LENGTH = 0.02                # a bone shorter than 2 cm is drawn 2 cm long (Blender drops zero-length bones)


def read_skeleton(data: bytes) -> dict:
    """{'skeleton', 'bones': [(name, parent index)], 'bind': {name: ((x, y, z), (qx, qy, qz, qw))}}."""
    a = read_anim(data)
    if not a["bones"]:
        raise ValueError("the file has no bones")
    first = a["frames"][0] if a["frames"] else [(None, None)] * len(a["bones"])
    bind = {}
    for i, ((name, parent), (t, q)) in enumerate(zip(a["bones"], first)):
        if parent >= i:
            raise ValueError(f"bone {name} names a parent ({parent}) that comes after it; not a skeleton file")
        bind[name] = (tuple(t) if t else (0.0, 0.0, 0.0), tuple(q) if q else (0.0, 0.0, 0.0, 1.0))
    if len(bind) != len(a["bones"]):
        raise ValueError("two bones share a name; not a skeleton file")
    return {"skeleton": a["skeleton"], "bones": [tuple(b) for b in a["bones"]], "bind": bind}


def _local(t, q) -> Matrix:
    return Matrix.Translation(Vector(t)) @ Quaternion((q[3], q[0], q[1], q[2])).normalized().to_matrix().to_4x4()


def bind_worlds(sk: dict) -> dict:
    """Game-space bind world matrix of every bone."""
    out = {}
    for name, parent in sk["bones"]:
        L = _local(*sk["bind"][name])
        out[name] = (out[sk["bones"][parent][0]] @ L) if parent >= 0 else L
    return out


def layout(sk: dict) -> list:
    """[{name, parent, head, tail, roll}] in armature space (no bpy objects needed; Vector maths only)."""
    worlds = bind_worlds(sk)
    heads = {n: (C @ w).to_translation() for n, w in worlds.items()}
    names = [n for n, _p in sk["bones"]]
    parent_of = {n: (names[p] if p >= 0 else "") for n, p in sk["bones"]}
    children = {n: [] for n in names}
    for n, p in parent_of.items():
        if p:
            children[p].append(n)
    out, direction = [], {}
    for n in names:                       # parents come first in a skeleton file
        h = heads[n]
        away = [heads[c] - h for c in children[n] if (heads[c] - h).length > 1e-4]
        if away:                          # towards the children (their middle, or the farthest if they cancel out)
            d = sum(away, Vector()) / len(away)
            if d.length < 1e-4:
                d = max(away, key=lambda v: v.length)
            length = max(d.length, MIN_LENGTH)
        else:                             # a tip: on along the parent, half its length
            p = parent_of[n]
            d = direction.get(p, Vector((0.0, 0.0, 1.0)))
            length = max(0.5 * direction.get(p + ":len", 0.1) if p else 0.1, MIN_LENGTH)
        d = d.normalized()
        direction[n], direction[n + ":len"] = d, length
        out.append({"name": n, "parent": parent_of[n], "head": tuple(h), "tail": tuple(h + d * length), "roll": 0.0})
    return out


def build_rig(context, data: bytes, name: str | None = None):
    """A new armature object from a skeleton file's bytes, linked to the scene, with its marker and bone order."""
    return build_rig_from_skeleton(context, read_skeleton(data), name)


# ---- round 7 (separate AI, builder "realdata"; docs/designs/realdata.md): built-in game skeletons
BUILTIN_DIR = Path(__file__).resolve().parent.parent / "profiles" / "skeletons"


def builtin_skeleton(skeleton: str) -> dict:
    """A game skeleton the add-on carries (profiles/skeletons/<name>_rig.json: horse01; oxen01 and camel01 since
    round 8), as read_skeleton()
    gives it: {'skeleton', 'bones': [(name, parent index)], 'bind': {name: ((x, y, z), (qx, qy, qz, qw))}}. The
    file holds numbers only (bone names, parents and the bind pose as CA's skeleton file stores it), measured on the
    real horse01.anim; no CA file ships."""
    path = BUILTIN_DIR / f"{skeleton}_rig.json"
    if not path.is_file():
        raise ValueError(f"the add-on carries no {skeleton} skeleton (use Add Rig from Skeleton File)")
    d = json.loads(path.read_text(encoding="utf-8"))
    names = [b["name"] for b in d["bones"]]
    bones = [(b["name"], names.index(b["parent"]) if b["parent"] else -1) for b in d["bones"]]
    bind = {n: (tuple(t), tuple(q)) for n, (t, q) in d["bind"].items()}
    return {"skeleton": d["skeleton"], "bones": bones, "bind": bind}


def builtin_attachments(skeleton: str):
    """The attach-point names CA's models on a built-in skeleton carry, in CA's order. None if not known (no built-in
    file, or no list in it). Round 8 (separate AI, builder "beasts"): an empty list is kept as measured (CA's camel
    models carry no attach points), where before it read as "not known" (then the soldier's list was written)."""
    path = BUILTIN_DIR / f"{skeleton}_rig.json"
    try:
        names = json.loads(path.read_text(encoding="utf-8")).get("attachments")
    except (OSError, ValueError):
        return None
    return list(names) if isinstance(names, list) else None


def build_builtin_rig(context, skeleton: str = "horse01", name: str | None = None):
    """The built-in skeleton as a rig: the same armature Add Rig from Skeleton File makes from CA's file."""
    return build_rig_from_skeleton(context, builtin_skeleton(skeleton), name)


def build_rig_from_skeleton(context, sk: dict, name: str | None = None):
    """A new armature object from a read_skeleton()-shaped dict (round 7: split out of build_rig, unchanged)."""
    bones = layout(sk)
    arm = bpy.data.armatures.new(sk["skeleton"])
    obj = bpy.data.objects.new(name or f"TW Rig ({sk['skeleton']})", arm)
    context.scene.collection.objects.link(obj)
    view = context.view_layer
    prev_active = view.objects.active
    if context.object is not None and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    view.update()
    view.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for b in bones:
            e = arm.edit_bones.new(b["name"])
            e.head, e.tail, e.roll = b["head"], b["tail"], b["roll"]
        for b in bones:
            if b["parent"]:
                arm.edit_bones[b["name"]].parent = arm.edit_bones[b["parent"]]
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    arm[SKELETON_PROP] = sk["skeleton"]
    arm[ORDER_PROP] = json.dumps([n for n, _p in sk["bones"]])
    arm[BIND_PROP] = json.dumps({n: [list(t), list(q)] for n, (t, q) in sk["bind"].items()})
    marker = bpy.data.objects.new(f"{MARKER_PREFIX}{sk['skeleton']}", None)
    context.scene.collection.objects.link(marker)
    marker.parent = obj
    obj.select_set(False)
    if prev_active is not None and prev_active.name in view.objects:
        view.objects.active = prev_active
    view.update()
    return obj


def build_rig_from_file(context, path) -> object:
    return build_rig(context, Path(path).read_bytes())


def bone_orders() -> dict:
    """{skeleton name: [bone names in file order]} of every rig in the file made from a skeleton file."""
    out = {}
    for a in bpy.data.armatures:
        sk, order = a.get(SKELETON_PROP), a.get(ORDER_PROP)
        if sk and order and sk not in out:
            try:
                out[sk] = list(json.loads(order))
            except ValueError:
                continue
    return out
