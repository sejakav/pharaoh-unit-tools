"""Horse clips of your own (roadmap D10 P3, part P1): "Who moves: Horse", Import CA Horse Clip, Retarget Quadruped Clip.

Written 8 Dec 2026 by a separate AI (Claude, builder "horseanim"), not the add-on's original author. Design:
docs/designs/horseanim.md. Untested in game.

Mixamo has no horses. A horse clip of yours starts from one of CA's (the unit editor's "Copy CA's horse for Blender"
copies a few) or from another quadruped rig, and must stay in step with what is paired with it: the rider's clip
carries the horse's path and length frame for frame (cavalry.md), and a chariot follows its team. So:

  * import(): a horse01 .anim becomes an action on a rig built from a game skeleton (Add Pharaoh Horse Rig), read with
    that skeleton's own bind pose (anim_export.apply_clip knows only humanoid01). The action remembers its source:
    CA's clip name, its frame count and its animroot (the path) on every frame (SOURCE_PROP).
  * export(): the action as a horse01 clip (every bone, every frame, 20 fps). An action with a source keeps the
    source's length and its animroot on every frame (only the body is yours); one whose frame range no longer matches
    is refused (HorseClipError, plain words). An action without one (retargeted) is written as it is; the unit editor
    fits it to the CA clip of each slot it goes in (phar_scan/unit_horse_anim.py).
  * match_quadruped() / retarget(): another quadruped's rig onto horse01 (a name and shape pass like D7's matcher,
    then each matched bone's rotation change from its rest pose, the hips' travel scaled by hip height).

Game axes: y up, +z forward; armature space from game by anim_export.C (game (x, y, z) -> (-x, -z, y)).

Round 9 (a separate AI, Claude, builder "beastclips"; docs/designs/beastclips.md): the same for the ox (oxen01, 110
bones) and the camel (camel01, 53 bones) on Add Pharaoh Ox / Camel Rig's rigs. CA's real ox and camel clips (read 8 Dec
2026) are all version 7, 20 fps, every bone; the camel riders pair with the camel frame for frame as horse riders do,
and the oxen pull the chariot as draught horses. MOUNT_SKELETONS / MOUNT_CHAINS / MOUNT_HOOVES hold each skeleton's
words and bones; an ox or camel clip's facts go in clips.json under "mount" (a horse clip's stay under "horse").
Horse clips are written exactly as before.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from .anim_export import C, C_INV, FPS, read_anim, write_anim, write_clips_list

SOURCE_PROP = "tw_horse_source"   # action: JSON {name, frames, fps, root: [[tx, ty, tz, qx, qy, qz, qw] per frame]}
HORSE_SKELETONS = ("horse01",)
HOOVES = ("toe_left_0", "toe_right_0", "finger_middle_left_0", "finger_middle_right_0")   # footsteps (battle_skeletons)
# round 9 (beastclips): every mount skeleton with a built-in rig (horse_rig_ui): its word, and the bones that touch the
# ground (the ends of the leg chains in oxen01_rig.json / camel01_rig.json)
MOUNT_SKELETONS = {"horse01": "horse", "oxen01": "ox", "camel01": "camel"}
MOUNT_HOOVES = {"horse01": HOOVES,
                "oxen01": ("foot_left", "foot_right", "finger_base_left", "finger_base_right"),
                "camel01": ("left_foot_index_0", "right_foot_index_0", "left_hand_index_0", "right_hand_index_0")}
BELOW_GROUND_M = 0.05           # a hoof lower than this under the animroot is mentioned
ROLES = (("death", ("death", "die", "dying")),
         ("jump attack", ("jumping", "jump", "leap")),
         ("attack", ("attack", "kick", "rear", "bite", "trample")),
         ("charge", ("charge",)), ("gallop", ("gallop",)), ("canter", ("canter",)), ("trot", ("trot",)),
         ("", ("walk_idle", "walk idle", "run_idle", "run idle", "step", "turn", "refuse", "defend")),
         ("walk", ("walk",)), ("combat idle", ("combat_idle", "combat idle")), ("idle", ("idle",)),
         ("stand", ("stand",)))


class HorseClipError(ValueError):
    """A horse clip that can't be imported or exported, in plain words."""


# ---------------------------------------------------------------- the rig's skeleton

def rig_skeleton(arm) -> dict | None:
    """{'skeleton', 'bones': [(name, parent index)], 'bind': {name: (t, q)}} of a rig made from a game skeleton (Add
    Pharaoh Horse Rig, Add Rig from Skeleton File), or None for the soldier rig."""
    from .game_skeleton import ORDER_PROP, SKELETON_PROP, BIND_PROP
    data = getattr(arm, "data", None)
    if data is None or not data.get(SKELETON_PROP) or not data.get(ORDER_PROP) or not data.get(BIND_PROP):
        return None
    order = list(json.loads(data[ORDER_PROP]))
    bind = {n: (tuple(t), tuple(q)) for n, (t, q) in json.loads(data[BIND_PROP]).items()}
    idx = {n: i for i, n in enumerate(order)}
    bones = []
    for n in order:
        b = data.bones.get(n)
        p = b.parent.name if b is not None and b.parent is not None else ""
        bones.append((n, idx.get(p, -1)))
    return {"skeleton": str(data[SKELETON_PROP]), "bones": bones, "bind": bind}


def is_horse_rig(arm) -> bool:
    sk = rig_skeleton(arm) if arm is not None else None
    return bool(sk and sk["skeleton"] in HORSE_SKELETONS)


def mount_of(arm) -> str:
    """Round 9 (beastclips): the rig's mount skeleton (horse01, oxen01, camel01), or '' (the soldier's, another)."""
    sk = rig_skeleton(arm) if arm is not None else None
    return sk["skeleton"] if sk and sk["skeleton"] in MOUNT_SKELETONS else ""


def is_mount_rig(arm) -> bool:
    """Round 9 (beastclips): the Target Rig is a horse, ox or camel (Add Pharaoh Horse / Ox / Camel Rig)."""
    return bool(mount_of(arm))


def word(skeleton) -> str:
    """'horse', 'ox' or 'camel'."""
    return MOUNT_SKELETONS.get(skeleton, "horse")


def _offsets(arm, sk):
    from .game_skeleton import bind_worlds
    bw = bind_worlds(sk)
    return {b.name: (C @ bw[b.name]).inverted() @ b.matrix_local for b in arm.data.bones if b.name in bw}


def _local(t, q):
    from mathutils import Matrix, Quaternion, Vector
    return Matrix.Translation(Vector(t)) @ Quaternion((q[3], q[0], q[1], q[2])).normalized().to_matrix().to_4x4()


# ---------------------------------------------------------------- import

def read_clip(data: bytes) -> dict:
    """A horse clip as anim_export.read_anim gives it, for version 7 and for the older layouts 4-6 CA still ships
    among its horse clips (measured on the user's game, 8 Dec 2026: hr1_trot_01.anim, the trot's first alternative,
    is version 5: no extra-names count and no static block, every track per frame)."""
    import struct
    ver = struct.unpack_from("<I", data, 0)[0]
    if ver == 7:
        return read_anim(data)
    if ver not in (4, 5, 6):
        raise ValueError(f"animation version {ver}; Pharaoh's are 7 (CA's older 4-6 are read too)")
    o = 12
    fps = struct.unpack_from("<f", data, 8)[0]

    def s():
        nonlocal o
        n = struct.unpack_from("<h", data, o)[0]
        v = data[o + 2:o + 2 + n].decode("utf-8")
        o += 2 + n
        return v
    skel = s()
    dur = struct.unpack_from("<f", data, o)[0]
    nb = struct.unpack_from("<I", data, o + 4)[0]
    o += 8
    bones = []
    for _ in range(nb):
        name = s()
        bones.append((name, struct.unpack_from("<i", data, o)[0]))
        o += 4
    tm = struct.unpack_from(f"<{nb}i", data, o)
    qm = struct.unpack_from(f"<{nb}i", data, o + 4 * nb)
    o += 8 * nb
    ap, ar, fc = struct.unpack_from("<iii", data, o)
    o += 12
    frames = []
    for _ in range(fc if (ap or ar) else 0):
        ts = [struct.unpack_from("<3f", data, o + 12 * k) for k in range(ap)]
        o += 12 * ap
        qs = [tuple(c / 32767.0 for c in struct.unpack_from("<4h", data, o + 8 * k)) for k in range(ar)]
        o += 8 * ar
        frames.append([(ts[tm[i]] if 0 <= tm[i] < 10000 else None, qs[qm[i]] if 0 <= qm[i] < 10000 else None)
                       for i in range(nb)])
    if o != len(data):
        raise ValueError("the animation has bytes this reader does not know")
    return {"fps": fps, "skeleton": skel, "duration": dur, "bones": bones,
            "frames": frames or [[(None, None)] * nb]}


def source_of(action) -> dict | None:
    try:
        s = json.loads(action[SOURCE_PROP]) if action is not None and SOURCE_PROP in action else None
    except (ValueError, TypeError):
        return None
    return s if isinstance(s, dict) and s.get("root") else None


def import_clip(context, arm, data: bytes, name: str):
    """A horse clip (.anim bytes) as a new action on `arm` (a rig from a game skeleton), keyed on every frame from 1;
    remembers CA's length and path. Returns (action, clip)."""
    sk = rig_skeleton(arm)
    if sk is None:
        raise HorseClipError("the Target Rig is the soldier's; use Add Pharaoh Horse Rig first")
    try:
        clip = read_clip(data)
    except (ValueError, IndexError, UnicodeDecodeError, __import__("struct").error) as exc:
        raise HorseClipError(f"not an animation file this add-on can read ({exc})")
    if clip["skeleton"] != sk["skeleton"]:
        raise HorseClipError(f"this clip moves the {clip['skeleton']} skeleton, the rig is {sk['skeleton']}"
                             + (" (a rider's clip, not the horse's)" if clip["skeleton"].startswith("humanoid") else ""))
    if not clip["frames"]:
        raise HorseClipError("the clip has no frames")
    names = {n for n, _p in sk["bones"]}
    extra = [n for n, _p in clip["bones"] if n not in names]
    if extra:
        raise HorseClipError(f"the clip names bones the {sk['skeleton']} rig doesn't have: {', '.join(extra[:4])}")
    R = _offsets(arm, sk)
    bones = clip["bones"]
    act = __import__("bpy").data.actions.new(name)
    if arm.animation_data is None:
        arm.animation_data_create()
    arm.animation_data.action = act
    rest = {b.name: b.matrix_local for b in arm.data.bones}
    root = []
    for f, fr in enumerate(clip["frames"]):
        W = {}
        for i, (n, p) in enumerate(bones):
            t, q = fr[i]
            bt, bq = sk["bind"].get(n, ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)))
            t, q = t if t is not None else bt, q if q is not None else bq
            if i == 0:
                root.append([*t, *q])
            L = _local(t, q)
            W[n] = (W[bones[p][0]] @ L) if p >= 0 else L
        for n, _p in bones:
            pb = arm.pose.bones.get(n)
            if pb is None:
                continue
            arm_m = C @ W[n] @ R[n]
            par = pb.parent
            if par is None:
                basis = rest[n].inverted() @ arm_m
            else:
                par_m = C @ W[par.name] @ R[par.name] if par.name in W else par.matrix
                basis = (par_m @ rest[par.name].inverted() @ rest[n]).inverted() @ arm_m
            pb.rotation_mode = "QUATERNION"
            pb.matrix_basis = basis
            pb.keyframe_insert("location", frame=f + 1)
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
    act[SOURCE_PROP] = json.dumps({"name": name, "frames": len(clip["frames"]), "fps": clip["fps"],
                                   "seconds": round((len(clip["frames"]) - 1) / clip["fps"], 4),
                                   "root": [[round(x, 6) for x in r] for r in root]})
    act.use_fake_user = True
    return act, clip


# ---------------------------------------------------------------- export

def sample(context, arm, action, sk=None):
    """The action on `arm` as game frames of the rig's own skeleton: (bones, frames), every frame of its range."""
    sk = sk or rig_skeleton(arm)
    bones = sk["bones"]
    R_inv = {n: r.inverted() for n, r in _offsets(arm, sk).items()}
    scene = context.scene
    old_action = arm.animation_data.action if arm.animation_data else None
    old_frame = scene.frame_current
    if arm.animation_data is None:
        arm.animation_data_create()
    arm.animation_data.action = action
    pose_was = arm.data.pose_position
    arm.data.pose_position = "POSE"
    f0, f1 = (int(round(x)) for x in action.frame_range)
    frames = []
    try:
        for f in range(f0, f1 + 1):
            scene.frame_set(f)
            W = {}
            for n, p in bones:
                pb = arm.pose.bones.get(n)
                if pb is not None:
                    W[n] = C_INV @ pb.matrix @ R_inv[n]
                else:   # a bone the rig lacks keeps its bind pose under its parent
                    L = _local(*sk["bind"][n])
                    W[n] = (W[bones[p][0]] @ L) if p >= 0 else L
            fr = []
            for n, p in bones:
                L = (W[bones[p][0]].inverted() @ W[n]) if p >= 0 else W[n]
                t, q = L.to_translation(), L.to_quaternion()
                fr.append(((t.x, t.y, t.z), (q.x, q.y, q.z, q.w)))
            frames.append(fr)
    finally:
        arm.animation_data.action = old_action
        arm.data.pose_position = pose_was
        scene.frame_set(old_frame)
    return bones, frames


def role_of(name: str, skeleton: str = "horse01") -> str:
    """A horse clip's role from its name: walk, trot, canter, gallop, charge, attack, jump attack, stand, idle,
    combat idle, death, or '' (walk idles, steps, turns, refusals: no role). Round 9: an ox's or camel's clip also
    reads atk as attack (CA's camel01_sync_atk_*) and a run as the gallop (CA's oxen_run_02)."""
    n = (name or "").lower()
    role = next((role for role, words in ROLES if any(w in n for w in words)), "")
    if skeleton != "horse01" and not role and not any(w in n for w in dict(ROLES)[""] + ("impact", "knockback")):
        role = "attack" if "atk" in n else "gallop" if "run" in n else ""
    return role


def _hoof_low(bones, frames, hooves_of=HOOVES):
    """The lowest any hoof gets, in metres above the animroot (game y), over the clip."""
    names = [n for n, _p in bones]
    hooves = [names.index(h) for h in hooves_of if h in names]
    if not hooves:
        return None
    low = None
    for fr in frames:
        W = []
        for (n, p), (t, q) in zip(bones, fr):
            L = _local(t, q)
            W.append(W[p] @ L if p >= 0 else L)
        base = W[0].to_translation().y
        for h in hooves:
            y = W[h].to_translation().y - base
            low = y if low is None else min(low, y)
    return low


def export(context, arm, action, out_path, role=None) -> dict:
    """Write the action as a horse clip. Returns the info dict for clips.json (role, horse: {...})."""
    sk = rig_skeleton(arm)
    if sk is None or sk["skeleton"] not in MOUNT_SKELETONS:   # round 9 (beastclips): the ox and the camel too
        raise HorseClipError("Who moves is Horse, but the Target Rig is not the horse's: use Add Pharaoh Horse Rig "
                             "(and Import CA Horse Clip), or set Who moves back to Foot soldier")
    skel = sk["skeleton"]
    beast = word(skel)
    src = source_of(action)
    bones, frames = sample(context, arm, action, sk)
    if len(frames) < 2:
        raise HorseClipError("the action has fewer than 2 frames")
    kept = False
    if src:
        n = int(src["frames"])
        if len(frames) != n:
            f0, f1 = (int(round(x)) for x in action.frame_range)
            raise HorseClipError(
                f"{action.name} came from CA's {src['name']}, {n} frames ({(n - 1) / FPS:.2f} s); the action now runs "
                f"{len(frames)} frames ({f0}-{f1}). Its length can't change: the rider's clip (and a chariot) is paired "
                f"with it frame for frame. Put the keys back within frames 1-{n} (scale them in the Dope Sheet to "
                "fit), or import CA's clip again")
        for fr, r in zip(frames, src["root"]):
            fr[0] = (tuple(r[:3]), tuple(r[3:7]))
        kept = True
    name = Path(out_path).stem
    role = (role_of(name, skel) or role_of(action.name, skel) or role_of((src or {}).get("name", ""), skel)
            if role is None else role)
    size = write_anim(out_path, sk["skeleton"], bones, frames, FPS)
    secs = (len(frames) - 1) / FPS
    r0, r1 = frames[0][0][0], frames[-1][0][0]
    travel = math.dist(r0, r1)
    fwd = r1[2] - r0[2]
    direction = ("still" if travel < 0.15 else "forward" if fwd > 0.7 * travel else
                 "backward" if -fwd > 0.7 * travel else "sideways")
    low = _hoof_low(bones, frames, MOUNT_HOOVES[skel])
    info = {"path": str(out_path), "bytes": size, "frames": len(frames), "seconds": secs, "speed": travel / secs,
            "direction": direction, "role": role, "skeleton": sk["skeleton"], "missing": [],
            "horse": {"source": (src or {}).get("name", ""), "frames": len(frames), "seconds": round(secs, 3),
                      "kept_path": kept, "travel_m": round(travel, 3),
                      "hoof_low_m": None if low is None else round(low, 3)}}
    if skel != "horse01":   # round 9 (beastclips): an ox's or camel's facts under "mount" (the editor's Ox/Camel clips)
        info["mount"] = dict(info.pop("horse"), animal=beast)
    return info


def describe(info: dict) -> str:
    """One line for the export's report."""
    h = info.get("horse") or info.get("mount") or {}   # round 9: an ox's or camel's under "mount"
    bits = [f"{h.get('animal', 'horse')} clip, {info['frames']} frames, {info['seconds']:.2f} s, role "
            f"{info.get('role') or 'none guessed'}"]
    if h.get("kept_path"):
        bits.append(f"CA's length and path kept from {h['source']} ({h['travel_m']:.2f} m)")
    else:
        bits.append("no CA clip behind it: the unit editor fits it to the CA clip of each action it fills")
    low = h.get("hoof_low_m")
    if low is not None and low < -BELOW_GROUND_M:
        bits.append(f"a hoof goes {-low * 100:.0f} cm under the ground")
    return "; ".join(bits)


def write_clips(folder, infos) -> Path:
    """clips.json with the horse clips marked: the add-on's list (anim_export.write_clips_list), then each horse
    clip's entry gets its horse facts and role, and the list says horse01 when every clip in it is a horse's."""
    path = write_clips_list(folder, infos)
    data = json.loads(path.read_text(encoding="utf-8"))
    by = {Path(i["path"]).name: i for i in infos if i.get("horse") or i.get("mount")}
    for c in data.get("clips", []):
        i = by.get(c.get("file"))
        if i and i.get("horse"):
            c.update(role=i.get("role", ""), skeleton=i["skeleton"], horse=i["horse"])
            for k in ("seat", "attached"):
                c.pop(k, None)
        elif i:   # round 9 (beastclips): an ox or camel clip
            c.update(role=i.get("role", ""), skeleton=i["skeleton"], mount=i["mount"])
            for k in ("seat", "attached", "horse"):
                c.pop(k, None)
    clips = data.get("clips", [])
    if clips and all(c.get("skeleton") in HORSE_SKELETONS for c in clips):
        data["skeleton"] = clips[0]["skeleton"]
    elif clips and clips[0].get("skeleton") in MOUNT_SKELETONS and all(c.get("skeleton") == clips[0]["skeleton"]
                                                                      for c in clips):
        data["skeleton"] = clips[0]["skeleton"]   # round 9: oxen01 / camel01
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


# ---------------------------------------------------------------- another quadruped's clips (a first pass)
# The horse's chains, as horse01 names them (horse01_rig.json): what the matcher fills.
HORSE_CHAINS = {
    "hips": ["root"], "spine": ["spine_0", "spine_1", "spine_2"],
    "neck": ["neck_0", "neck_1", "neck_2", "neck_3", "neck_4"], "head": ["head"],
    "tail": ["tail_0", "tail_1", "tail_2", "tail_3", "tail_4", "tail_5"],
    "front_left": ["clav_left", "upperarm_left", "lowerarm_left", "hand_left", "finger_middle_left_0"],
    "front_right": ["clav_right", "upperarm_right", "lowerarm_right", "hand_right", "finger_middle_right_0"],
    "hind_left": ["leg_left_0", "leg_left_1", "leg_left_2", "foot_left", "toe_left_0"],
    "hind_right": ["leg_right_0", "leg_right_1", "leg_right_2", "foot_right", "toe_right_0"]}
# round 9 (beastclips): the ox's and camel's chains, as oxen01_rig.json / camel01_rig.json name them
MOUNT_CHAINS = {
    "horse01": HORSE_CHAINS,
    "oxen01": {"hips": ["root"], "spine": ["spine_0", "spine_1", "spine_2", "spine_3"], "neck": ["neck_0", "neck_1"],
               "head": ["head"], "tail": ["tail_0", "tail_1", "tail_2", "tail_3"],
               "front_left": ["clav_left", "upperarm_left", "lowerarm_left", "hand_left", "finger_base_left"],
               "front_right": ["clav_right", "upperarm_right", "lowerarm_right", "hand_right", "finger_base_right"],
               "hind_left": ["leg_left_0", "leg_left_1", "leg_left_2", "foot_left"],
               "hind_right": ["leg_right_0", "leg_right_1", "leg_right_2", "foot_right"]},
    "camel01": {"hips": ["root"], "spine": ["spine_0", "spine_1", "spine_2"],
                "neck": ["neck_0", "neck_1", "neck_2", "neck_3", "neck_4"], "head": ["head"],
                "tail": ["tail_0", "tail_1", "tail_2", "tail_3"],
                "front_left": ["left_shoulder_0", "left_shoulder_1", "left_upperarm", "left_lowerarm", "left_hand",
                               "left_hand_index_0"],
                "front_right": ["right_shoulder_0", "right_shoulder_1", "right_upperarm", "right_lowerarm", "right_hand",
                                "right_hand_index_0"],
                "hind_left": ["left_leg_0", "left_leg_1", "left_leg_2", "left_leg_3", "left_leg_4", "left_foot_index_0"],
                "hind_right": ["right_leg_0", "right_leg_1", "right_leg_2", "right_leg_3", "right_leg_4",
                               "right_foot_index_0"]}}
_SKIP = re.compile(r"(^|[_.\-\s])(ik|fk|ctrl|ctl|mch|pole|target|helper|twist|roll|end|nub|null|ref)([_.\-\s]|$|\d)",
                   re.I)
_WORDS = {"tail": ("tail",), "head": ("head", "skull"), "neck": ("neck",),
          "spine": ("spine", "back", "chest", "torso", "rib"), "hips": ("hips", "pelvis", "hip", "root", "cog")}


def _side(name, x):
    n = name.lower()
    if re.search(r"(^|[_.\-\s])(l|left)([_.\-\s]|$)|left|\.l$|_l$", n):
        return "left"
    if re.search(r"(^|[_.\-\s])(r|right)([_.\-\s]|$)|right|\.r$|_r$", n):
        return "right"
    return "left" if x > 1e-3 else "right" if x < -1e-3 else ""


def match_quadruped(bones, chains=None) -> dict:
    """Which bone of another quadruped's rig plays each part of the horse. bones: [{name, parent, head, tail}] in a
    z-up world, the animal facing either way along y or x. Returns {'map': {horse01 bone: source bone}, 'chains':
    {chain: [source bones]}, 'forward': (x, y, z), 'missing': [chain], 'notes': [...]}.
    Shape first (the four legs are the chains that end lowest, front/hind by where they sit along the body, sides
    by x across it), names second (tail, neck, head, spine words); helper and control bones are skipped.
    chains (round 9, beastclips): the target's chains (MOUNT_CHAINS[skeleton]); the horse's by default."""
    chains = chains or HORSE_CHAINS
    by = {b["name"]: b for b in bones if not _SKIP.search(b["name"])}
    kids = {n: [] for n in by}
    for b in by.values():
        if b.get("parent") in kids:
            kids[b["parent"]].append(b["name"])

    def chain_from(n):
        out = [n]
        while kids.get(out[-1]):
            out.append(max(kids[out[-1]], key=lambda k: _length_below(k)))
        return out

    def _length_below(n, seen=0):
        return 1 + max([_length_below(k) for k in kids.get(n, [])] or [0]) if seen < 64 else 0

    lowest = min(by.values(), key=lambda b: min(b["head"][2], b["tail"][2]))["head"][2] if by else 0.0
    height = max((max(b["head"][2], b["tail"][2]) for b in by.values()), default=1.0) - lowest or 1.0
    # legs: chains whose tips reach within 15% of the ground, starting from a bone at least 40% up
    tips = [n for n, ks in kids.items() if not ks and min(by[n]["head"][2], by[n]["tail"][2]) - lowest < 0.15 * height]
    body_words = _WORDS["spine"] + _WORDS["hips"] + _WORDS["neck"]
    legs = []
    for t in tips:   # up from the hoof while the bone above holds only this chain (a hip or a chest holds more)
        ch = [t]
        while True:
            p = by[ch[-1]].get("parent")
            if p not in by or any(w in p.lower() for w in body_words):
                break
            if len(kids[p]) != 1 and len(ch) >= 2:
                break
            ch.append(p)
        if len(ch) >= 2:
            legs.append(list(reversed(ch)))
    notes, out_chains = [], {}
    if len(legs) < 4:
        return {"map": {}, "chains": {}, "forward": (0, 1, 0), "missing": list(chains),
                "notes": [f"found {len(legs)} legs reaching the ground, not 4: is this a four-legged animal standing "
                          "in its rest pose?"]}
    legs = sorted(legs, key=lambda c: -len(c))[:4]
    # the body's long axis: from the hind legs' tops to the front legs' tops (front: the pair nearer the head words)
    tops = [by[c[0]]["head"] for c in legs]
    span_x = max(t[0] for t in tops) - min(t[0] for t in tops)
    span_y = max(t[1] for t in tops) - min(t[1] for t in tops)
    axis = 1 if span_y >= span_x else 0
    head = next((n for n in by if any(w in n.lower() for w in _WORDS["head"])), None)
    tail = next((n for n in by if any(w in n.lower() for w in _WORDS["tail"])), None)
    mid = sum(t[axis] for t in tops) / 4
    if head:
        sign = 1 if by[head]["head"][axis] > mid else -1
    elif tail:
        sign = -1 if by[tail]["head"][axis] > mid else 1
    else:
        sign = -1   # Blender's convention: an animal faces -y
        notes.append("no head or tail bone by name: the animal is taken to face -y (Blender's front view)")
    forward = tuple(float(sign) if i == axis else 0.0 for i in range(3))
    across = 1 - axis
    legs.sort(key=lambda c: -sign * by[c[0]]["head"][axis])
    for pair, label in ((legs[:2], "front"), (legs[2:], "hind")):
        for c in pair:
            x = by[c[0]]["head"][across] * (-sign if axis == 1 else sign)   # + = the animal's left
            s = _side(c[0], x) or _side(c[-1], x)
            out_chains[f"{label}_{s or 'left'}"] = c
    if len({k for k in out_chains}) < 4:
        notes.append("two legs on one side: sides taken from where the legs sit")
        for pair, label in ((legs[:2], "front"), (legs[2:], "hind")):
            a, b = sorted(pair, key=lambda c: by[c[0]]["head"][across] * (-sign if axis == 1 else sign), reverse=True)
            out_chains[f"{label}_left"], out_chains[f"{label}_right"] = a, b
    leg_bones = {n for c in out_chains.values() for n in c}
    # the hips: the bone the hind legs hang from; spine/neck/head: the path from the hips to the head bone
    hp = by[out_chains["hind_left"][0]].get("parent")
    if hp in by:
        out_chains["hips"] = [hp]
    if head:
        path, n = [], head
        while n in by and n != hp:
            path.append(n)
            n = by[n].get("parent")
        path = list(reversed(path))
        necks = [p for p in path if any(w in p.lower() for w in _WORDS["neck"])]
        out_chains["head"] = [head]
        out_chains["neck"] = necks
        out_chains["spine"] = [p for p in path if p not in necks and p != head and p not in leg_bones]
    if tail:
        root_tail = tail
        while by.get(by[root_tail].get("parent"), {}).get("name") and \
                any(w in by[root_tail]["parent"].lower() for w in _WORDS["tail"]):
            root_tail = by[root_tail]["parent"]
        out_chains["tail"] = chain_from(root_tail)
    mp = {}
    for chain, horse in chains.items():
        src = out_chains.get(chain) or []
        n, m = len(src), len(horse)
        if not n:
            continue
        if n >= m or chain.startswith(("front", "hind")):   # spread: first to first, last to last
            for j, h in enumerate(horse):
                mp[h] = src[round(j * (n - 1) / (m - 1))] if m > 1 else src[0]
        else:   # fewer source bones: one each, the rest follow their parents
            for j in range(n):
                mp[horse[j]] = src[j]
    missing = [c for c in chains if not out_chains.get(c)]
    if missing:
        notes.append("not found (they keep CA's horse's pose): " + ", ".join(missing))
    return {"map": mp, "chains": out_chains, "forward": forward, "missing": missing, "notes": notes}


def retarget(context, src_arm, dst_arm, action, name=None, mapping=None):
    """Another quadruped's action onto the horse rig: each mapped horse bone turns from its rest pose as its source
    bone turns from its own (world space, the source's facing turned to the horse's), the horse's hips travel as the
    source's hips, scaled by hip height. Returns (action, match)."""
    import bpy
    from mathutils import Matrix, Vector
    sk = rig_skeleton(dst_arm)
    if sk is None:
        raise HorseClipError("the Target Rig is the soldier's; use Add Pharaoh Horse Rig first")
    bones = [{"name": b.name, "parent": b.parent.name if b.parent else "",
              "head": tuple(src_arm.matrix_world @ b.head_local), "tail": tuple(src_arm.matrix_world @ b.tail_local)}
             for b in src_arm.data.bones]
    chains = MOUNT_CHAINS.get(sk["skeleton"], HORSE_CHAINS)   # round 9 (beastclips): the ox's and camel's bones
    match = mapping or match_quadruped(bones, chains)
    mp = match["map"]
    if "root" not in mp or not any(k in mp for k in chains["front_left"] + chains["front_right"]):
        raise HorseClipError("could not find the other rig's hips and legs: " + "; ".join(match.get("notes") or []))
    fx, fy, _fz = match["forward"]
    # turn the source's world so its forward is the horse rig's forward (-y in armature space, the game's +z)
    ang = math.atan2(fx, -fy) if (fx or fy) else 0.0
    turn = Matrix.Rotation(-ang, 4, "Z") if abs(ang) > 1e-6 else Matrix.Identity(4)
    src_rest = {b.name: turn @ src_arm.matrix_world @ b.matrix_local for b in src_arm.data.bones}
    dst_rest = {b.name: dst_arm.matrix_world @ b.matrix_local for b in dst_arm.data.bones}
    s_hip = src_rest[mp["root"]].to_translation()
    d_hip = dst_rest["root"].to_translation()
    s_ground = min(min((turn @ src_arm.matrix_world @ b.head_local).z, (turn @ src_arm.matrix_world @ b.tail_local).z)
                   for b in src_arm.data.bones)
    d_ground = min(min((dst_arm.matrix_world @ b.head_local).z, (dst_arm.matrix_world @ b.tail_local).z)
                   for b in dst_arm.data.bones)
    scale = (d_hip.z - d_ground) / max(1e-6, s_hip.z - s_ground)
    scene = context.scene
    f0, f1 = (int(round(x)) for x in action.frame_range)
    old = src_arm.animation_data.action if src_arm.animation_data else None
    if src_arm.animation_data is None:
        src_arm.animation_data_create()
    src_arm.animation_data.action = action
    act = bpy.data.actions.new(name or f"{action.name}_horse")
    if dst_arm.animation_data is None:
        dst_arm.animation_data_create()
    dst_arm.animation_data.action = act
    order = [n for n, _p in sk["bones"]]
    inv_w = dst_arm.matrix_world.inverted()
    try:
        for k, f in enumerate(range(f0, f1 + 1)):
            scene.frame_set(f)
            want = {}
            if "root" in mp and mp["root"] in src_arm.pose.bones and "animroot" in dst_rest:   # travel on the animroot
                p = (turn @ src_arm.matrix_world @ src_arm.pose.bones[mp["root"]].matrix).to_translation()
                d = (p - s_hip) * scale
                ar = dst_rest["animroot"].copy()
                ar.translation = ar.to_translation() + Vector((d.x, d.y, 0.0))
                want["animroot"] = (ar.to_quaternion().to_matrix().to_4x4(), ar.to_translation())
            for h in order:
                pb = dst_arm.pose.bones.get(h)
                if pb is None:
                    continue
                s = mp.get(h)
                if s and s in src_arm.pose.bones:
                    sw = turn @ src_arm.matrix_world @ src_arm.pose.bones[s].matrix
                    delta = sw.to_quaternion() @ src_rest[s].to_quaternion().inverted()
                    rot = (delta @ dst_rest[h].to_quaternion()).to_matrix().to_4x4()
                    if h == "root":
                        p = sw.to_translation()
                        loc = d_hip + (p - s_hip) * scale
                    else:
                        loc = None
                    want[h] = (rot, loc)
            for h in order:   # parents first: set each bone's world rotation (and the hips' place)
                pb = dst_arm.pose.bones.get(h)
                if pb is None or h not in want:
                    continue
                rot, loc = want[h]
                cur = dst_arm.matrix_world @ pb.matrix
                m = rot.copy()
                m.translation = loc if loc is not None else cur.to_translation()
                pb.matrix = inv_w @ m
                context.view_layer.update()
            for pb in dst_arm.pose.bones:
                pb.keyframe_insert("location", frame=k + 1)
                pb.keyframe_insert("rotation_quaternion", frame=k + 1)
    finally:
        src_arm.animation_data.action = old
    act.use_fake_user = True
    return act, match
