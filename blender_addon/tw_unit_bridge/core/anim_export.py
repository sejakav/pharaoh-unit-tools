"""Pharaoh battle animations (.anim) written straight from Blender, and CA's read back onto the rig.

Added by a separate AI (Claude) in v0.6.0, not the add-on's original author.

The format (checked on CA's Pharaoh clips, e.g. hu1_sws_stand_01.anim, read to the last byte by the unit editor's
tw_anim.py, a port of AssetEditor's AnimationFile.cs), version 7:
    u32 7 | u32 1 | f32 frames per second (20) | i16-length skeleton name | u32 0 (no extra names) | f32 length
    (seconds; (frames - 1) / fps) | u32 bones, each: name, i32 parent | i32 x bones: translation index per bone,
    i32 x bones: rotation index per bone (-1 none, 10000 + n a static value, n a per-frame one) | u32, u32 static
    counts, the static values | i32, i32 per-frame counts, i32 frames, then per frame the translations (3 x f32) and
    rotations (x, y, z, w as i16 / 32767).
Each bone's translation and rotation are local to its parent, in game axes; world = parent world x T x R.
CA's clips play on humanoid01 (72 bones, the skirt included, keyed by hand, except skirt_front_0/1/2, which only
humanoid01s has and the game's cloth moves). Checked: CA's stand and attack clips read onto the rig and written back
come out the same (translations exact, rotations within 0.003 degrees, the 16-bit rounding).

Blender to game: the rig's rest pose is the game's bind pose (checked: AssetEditor's Pharaoh rig, heads within
0.1 mm). With C the game-to-armature axes (game (x, y, z) -> armature (-x, -z, y)) and, per bone, the fixed offset
R = (C x bind world)^-1 x rest world (Blender's bones point along their own y, the game's do not), a posed bone's
game world matrix is C^-1 x posed world x R^-1, and its local one parent^-1 x world.
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

from .skirt_clear import skirt_clear
from .cape_motion import CAPE_BONES, PAD_BONES, cape_dynamics, pad_follow, summary as cloth_summary   # D5, separate AI
from . import clip_checks   # A7 (separate AI)
from . import missile   # D6 (separate AI): bows, slings and javelins
from . import crew_clip   # D10 P1 (separate AI, chariot2): chariot crew clips stay on the chariot
from . import horse_archer   # round 8 (separate AI "horsearcher"): a rider's fire clip, seated after its release
from . import rider   # D10 P2b (separate AI, builder "cavalry"): rider clips seated in the saddle

FPS = 20
C = Matrix(((-1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
C_INV = C.inverted()
# the kilt (D4, separate AI): the back panel is turned out of the legs' way frame by frame, as CA's clips do; see
# core/skirt_clear.py. An earlier rule that turned it with the thighs came out further from CA's than leaving it.
SKIRT_PANEL = ("skirt_back_0", "skirt_back_1")


def skeletons() -> dict:
    p = Path(__file__).resolve().parent.parent / "profiles" / "skeletons" / "pharaoh_anim_skeletons.json"
    return json.loads(p.read_text(encoding="utf-8"))


def _local(t, q) -> Matrix:
    return Matrix.Translation(Vector(t)) @ Quaternion((q[3], q[0], q[1], q[2])).normalized().to_matrix().to_4x4()


def bind_worlds(sk: dict) -> dict:
    """Game-space bind world matrix of every bone of humanoid01s."""
    bones = sk["humanoid01s"]["bones"]
    out = {}
    for name, parent in bones:
        L = _local(*sk["bind"][name])
        out[name] = (out[bones[parent][0]] @ L) if parent >= 0 else L
    return out


def offsets(arm, bind_w: dict) -> dict:
    """Per bone: R = (C x bind world)^-1 x rest world (armature space)."""
    return {b.name: (C @ bind_w[b.name]).inverted() @ b.matrix_local for b in arm.data.bones if b.name in bind_w}


# ---------------------------------------------------------------- writing

def _wstr(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack("<h", len(b)) + b


def write_anim(path, skeleton: str, bones: list, frames: list, fps: float = FPS) -> int:
    """bones: [(name, parent index)]; frames: [[(t xyz, q xyzw) per bone]]. Every bone per frame (no static data)."""
    nb = len(bones)
    out = [struct.pack("<IIf", 7, 1, float(fps)), _wstr(skeleton), struct.pack("<I", 0),
           struct.pack("<f", (len(frames) - 1) / fps), struct.pack("<I", nb)]
    for name, parent in bones:
        out += [_wstr(name), struct.pack("<i", parent)]
    out.append(struct.pack(f"<{nb}i", *range(nb)))
    out.append(struct.pack(f"<{nb}i", *range(nb)))
    out.append(struct.pack("<II", 0, 0))
    out.append(struct.pack("<iii", nb, nb, len(frames)))
    for fr in frames:
        out.append(struct.pack(f"<{3 * nb}f", *[c for t, _q in fr for c in t]))
        qs = []
        for _t, q in fr:
            q = np.asarray(q, np.float64)
            q = q / max(np.linalg.norm(q), 1e-12)
            qs += [int(round(max(-1.0, min(1.0, c)) * 32767)) for c in q]
        out.append(struct.pack(f"<{4 * nb}h", *qs))
    data = b"".join(out)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(data)
    return len(data)


def read_anim(data: bytes) -> dict:
    """Version 7 only (Pharaoh's), every layout CA uses: static and per-frame values."""
    o = 0

    def u(fmt):
        nonlocal o
        v = struct.unpack_from(fmt, data, o)
        o += struct.calcsize(fmt)
        return v

    def s():
        nonlocal o
        n = struct.unpack_from("<h", data, o)[0]
        v = data[o + 2:o + 2 + n].decode("utf-8")
        o += 2 + n
        return v
    ver, _one, fps = u("<IIf")
    if ver != 7:
        raise ValueError(f"animation version {ver}; Pharaoh's are 7")
    skel = s()
    for _ in range(u("<I")[0]):
        s()
    dur, = u("<f")
    nb, = u("<I")
    bones = []
    for _ in range(nb):
        bones.append((s(), u("<i")[0]))
    tm, qm = u(f"<{nb}i"), u(f"<{nb}i")

    def block(nt, nq):
        ts = [u("<3f") for _ in range(nt)]
        qs = [tuple(c / 32767.0 for c in u("<4h")) for _ in range(nq)]
        return ts, qs
    sp, sr = u("<II")
    st = block(sp, sr) if (sp or sr) else ([], [])
    ap, ar, fc = u("<iii")
    frames = []
    for _ in range(fc if (ap or ar) else 0):
        frames.append(block(ap, ar))
    if o != len(data):
        raise ValueError("the animation has bytes this reader does not know")

    def value(m, static, dyn):
        if m < 0:
            return None
        return static[m - 10000] if m >= 10000 else dyn[m]
    out = []
    for ts, qs in frames or [([], [])]:
        out.append([(value(tm[i], st[0], ts), value(qm[i], st[1], qs)) for i in range(nb)])
    return {"fps": fps, "skeleton": skel, "duration": dur, "bones": bones, "frames": out}


# ---------------------------------------------------------------- from the rig

def sample_action(context, arm, action, skeleton="humanoid01", frame_range=None) -> tuple[list, list, dict]:
    """The action on `arm` as game frames for `skeleton`: (bones, frames, info). Every frame of the action's range at
    the scene's frame rate (the add-on retargets at 20 for Pharaoh)."""
    sk = skeletons()
    bones = sk[skeleton]["bones"]
    bind_w = bind_worlds(sk)
    R_inv = {n: r.inverted() for n, r in offsets(arm, bind_w).items()}
    scene = context.scene
    old_action = arm.animation_data.action if arm.animation_data else None
    old_frame = scene.frame_current
    if arm.animation_data is None:
        arm.animation_data_create()
    arm.animation_data.action = action
    pose_was = arm.data.pose_position
    arm.data.pose_position = "POSE"
    f0, f1 = (int(round(x)) for x in (frame_range or action.frame_range))
    missing = [n for n, _ in bones if n not in arm.pose.bones]
    frames = []
    try:
        for f in range(f0, f1 + 1):
            scene.frame_set(f)
            W = {}
            for n, _p in bones:
                pb = arm.pose.bones.get(n)
                W[n] = (C_INV @ pb.matrix @ R_inv[n]) if pb is not None else None
            # bones the rig lacks keep their bind pose under their (posed) parent
            for i, (n, p) in enumerate(bones):
                if W[n] is None:
                    L = _local(*sk["bind"][n])
                    W[n] = (W[bones[p][0]] @ L) if p >= 0 else L
            fr = []
            for n, p in bones:
                L = (W[bones[p][0]].inverted() @ W[n]) if p >= 0 else W[n]
                t = L.to_translation()
                q = L.to_quaternion()
                fr.append(((t.x, t.y, t.z), (q.x, q.y, q.z, q.w)))
            frames.append(fr)
    finally:
        arm.animation_data.action = old_action
        arm.data.pose_position = pose_was
        scene.frame_set(old_frame)
    return bones, frames, {"frames": len(frames), "fps": scene.render.fps, "missing": missing}


def apply_clip(context, arm, clip: dict, name: str):
    """A game clip (read_anim) as a Blender action on `arm`: the bones the rig has, keyed every frame."""
    sk = skeletons()
    bind_w = bind_worlds(sk)
    R = offsets(arm, bind_w)
    bones = clip["bones"]
    act = bpy.data.actions.new(name)
    if arm.animation_data is None:
        arm.animation_data_create()
    arm.animation_data.action = act
    scene = context.scene
    rest = {b.name: b.matrix_local for b in arm.data.bones}
    for f, fr in enumerate(clip["frames"]):
        W = {}
        for i, (n, p) in enumerate(bones):
            t, q = fr[i]
            if t is None or q is None:
                bt, bq = sk["bind"].get(n, ((0, 0, 0), (0, 0, 0, 1)))
                t, q = t or bt, q or bq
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
            pb.matrix_basis = basis
            pb.keyframe_insert("location", frame=f + 1)
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
    return act


IMPACT_MARKER = "IMPACT"
WEAPON_BONE = "be_prop_1"      # the right hand's weapon in Pharaoh's one-hand sets
# D2/D3 (v0.7, separate AI, design notes/d23): several blows, the weapon set's own bone, travelling attacks
JUMP_ROLE = "jump attack"
JUMP_MIN_M = 1.0               # an attack whose root ends this far forward is a jumping (charge) attack
EDGE_S = 0.10                  # the guess skips the clip's first and last 0.1 s (where the game blends clips)
PEAK_SHARE = 0.65              # another blow swings at least this share of the main blow's speed,
MIN_GAP_S = 0.5                # ... at least this long after or before every other blow,
DIP_SHARE = 0.3                # ... with the weapon slowing below this share of the slower of the two in between,
TOWARD_MIN = 0.25              # ... and moving forward or down ((forward - up) / speed), not back and up (a wind-up)


def _worlds(bones, fr):
    """Game-space world matrices of one frame of local (t, q xyzw) pairs."""
    W = []
    for (n, p), (t, q) in zip(bones, fr):
        L = _local(t, q)
        W.append(W[p] @ L if p >= 0 else L)
    return {n: W[i] for i, (n, _p) in enumerate(bones)}


def impact_markers(action) -> list:
    """D3 (separate AI): every pose marker whose name starts with IMPACT (Blender names copies IMPACT.001 and so on),
    in time order: [(frame, name)]."""
    return sorted((m.frame, m.name) for m in getattr(action, "pose_markers", [])
                  if m.name.strip().upper().startswith(IMPACT_MARKER))


def weapon_bone_for(profile: dict, weapon_set: str) -> str:
    """D3 (separate AI): the weapon set's own weapon bone (its right_weapon slot; be_prop_0 for two-handed and spear
    sets), or WEAPON_BONE when the set has none."""
    try:
        from . import weapon_sets
        return weapon_sets.slot_bone(profile, weapon_set, "right_weapon") or WEAPON_BONE
    except (ValueError, KeyError, TypeError):
        return WEAPON_BONE


def _weapon_track(bones, frames, bone):
    """The weapon bone's place against the soldier's root, every frame (game axes)."""
    rel = []
    for fr in frames:
        W = _worlds(bones, fr)
        rel.append((W["animroot"].inverted() @ W[bone]).to_translation())
    return rel


def guess_impacts(bones, frames, weapon_bone=None) -> tuple[list, int]:
    """D3 (separate AI): (fractional frames of each blow in time order, index of the main blow), or ([], 0).
    The main blow is the middle of the step where the weapon moves fastest against the root, in the first 80% of the
    clip, skipping its first and last EDGE_S. Another fast swing is a blow too when it is PEAK_SHARE as fast, MIN_GAP_S
    away from every other blow, the weapon slows below DIP_SHARE in between, and it moves forward or down. Measured on
    CA's 55 attacks with impacts: median error 0.041 s, 46 within 0.1 s; both blows of CA's two-blow clip found."""
    names = [n for n, _p in bones]
    bone = weapon_bone if weapon_bone in names else WEAPON_BONE
    if bone not in names or "animroot" not in names or len(frames) < 4:
        return [], 0
    rel = _weapon_track(bones, frames, bone)
    sp = [(rel[i + 1] - rel[i]).length * FPS for i in range(len(rel) - 1)]
    n = len(sp)
    e = min(int(EDGE_S * FPS), max(0, n // 4))
    last = max(e + 1, int((n + 1) * 0.8))
    main = max((sp[i], i) for i in range(e, min(last, n)))[1]
    top = sp[main]
    sm = [(sp[max(0, i - 1)] + 2 * sp[i] + sp[min(n - 1, i + 1)]) / 4 for i in range(n)]
    edge = max(1, e)
    peaks = [i for i in range(edge, n - edge) if sm[i] >= sm[i - 1] and sm[i] >= sm[i + 1]]
    got = [main]
    for i in sorted(peaks, key=lambda i: -sm[i]):
        k = max(range(max(0, i - 1), min(n, i + 2)), key=lambda q: sp[q])      # the fastest raw step there
        if top <= 0 or sp[k] < PEAK_SHARE * top or any(abs(k - j) < MIN_GAP_S * FPS for j in got):
            continue
        if any(min(sm[min(k, j):max(k, j) + 1]) > DIP_SHARE * min(sp[k], sp[j]) for j in got):
            continue
        d = rel[k + 1] - rel[k]
        if (d.z - d.y) / max(d.length, 1e-6) < TOWARD_MIN:      # game axes: +z forward, +y up
            continue
        got.append(k)
    got.sort()
    return [k + 0.5 for k in got], got.index(main)


def impact_frames(action, bones, frames, frame_start, weapon_bone=None) -> tuple[list, int, str]:
    """D3 (separate AI): (frames into `frames` of each blow, in time order; the main blow's index; 'marked' or
    'guessed'). Markers named IMPACT, IMPACT.001... win: the one named exactly IMPACT is the main blow, else the
    first. Without markers the blows are guessed (guess_impacts)."""
    marks = impact_markers(action)
    if marks:
        ks = [max(0, min(len(frames) - 1, int(round(f - frame_start)))) for f, _n in marks]
        main = next((i for i, (_f, n) in enumerate(marks) if n.strip().upper() == IMPACT_MARKER), 0)
        return ks, main, "marked"
    ks, main = guess_impacts(bones, frames, weapon_bone)
    return ks, main, "guessed" if ks else ""


def impact_frame(action, bones, frames, frame_start):
    """(frame into frames, may be fractional; 'marked' or 'guessed'). A pose marker named IMPACT on the action wins;
    else the middle of the step where the weapon moves fastest against the soldier's root, in the first 80% of the
    clip. On CA's hu1_sws_attack_01 that guess is frame 16.5, CA's own impact 16.6 (0.828 s).
    Since v0.7 (D3) the main blow of impact_frames, kept for older callers."""
    ks, main, how = impact_frames(action, bones, frames, frame_start)
    return (ks[main], how) if ks else (None, "")


def fall_direction(bones, frames) -> str:
    """Which way a death falls (v0.7.0, roadmap A1): 'back', 'forward', 'left', 'right' or '' when the head ends
    within 20 cm of where it started (all against the soldier's own facing at the clip's start). The unit editor puts
    a fall backwards in CA's 'death front' actions (hit from the front), and so on round."""
    names = {n for n, _p in bones}
    if len(frames) < 2 or not {"animroot", "head", "upperleg_left"} <= names:
        return ""
    w0, w1 = _worlds(bones, frames[0]), _worlds(bones, frames[-1])
    to_start = w0["animroot"].inverted()
    d = (to_start @ w1["head"]).to_translation() - (to_start @ w0["head"]).to_translation()
    d.y = 0.0                                                  # the game's y is up
    if d.length < 0.2:
        return ""
    if abs(d.z) >= abs(d.x):                                   # the game's forward is +z
        return "forward" if d.z > 0 else "back"
    left_x = (to_start @ w0["upperleg_left"]).to_translation().x
    return "left" if d.x * left_x > 0 else "right"


def end_at_start(frames) -> float:
    """CA's attacks step in and back: the root ends where it started. A clip that travels (Mixamo's lunging attack)
    has the travel taken off evenly over its length. Returns the metres taken off."""
    if len(frames) < 2:
        return 0.0
    t0, t1 = Vector(frames[0][0][0]), Vector(frames[-1][0][0])
    drift = Vector((t1.x - t0.x, 0.0, t1.z - t0.z))       # along the ground only (y is up)
    n = len(frames) - 1
    for k, fr in enumerate(frames):
        t, q = fr[0]
        d = drift * (k / n)
        fr[0] = ((t[0] - d.x, t[1], t[2] - d.z), q)
    return drift.length


def keyed_bones(action) -> set:
    """Bones the action has its own keys for (Blender 4.4+ layered actions and older ones)."""
    paths = []
    for fc in getattr(action, "fcurves", None) or []:
        paths.append(fc.data_path)
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                paths += [fc.data_path for fc in bag.fcurves]
    return {p.split('"')[1] for p in paths if p.startswith('pose.bones["')}


def export_action(context, arm, action, out_path, skeleton="humanoid01", skirt=True, role=None,
                  attacks_return=True, weapon_bone=None, cloth=True, attached=None, seat=None, weapon=None) -> dict:
    """skirt (D4): turn the kilt's back panel out of the legs (core/skirt_clear.py). cloth (D5, separate AI): swing
    the cape and turn the shoulder pads with the arms (core/cape_motion.py). role: the clip's role (stand, walk, run, charge, attack, death, celebrate); guessed from the file name when
    None. Attacks (v0.6.1) get an impact moment (a marker named IMPACT, or guessed) and, with attacks_return, end
    where they start.
    v0.7 (D2/D3, separate AI): every blow (markers IMPACT, IMPACT.001..., or guessed with weapon_bone, the weapon
    set's own bone) goes into info['impacts']; an attack whose root ends JUMP_MIN_M or more forward is also written
    as <name>_jump.anim with its travel kept, role 'jump attack' (info['jump'], the same keys); a 'jump attack'
    (by name) keeps its travel.
    attached (D10 P1, separate AI, chariot2): a chariot crewman's clip, pinned to the chariot (core/crew_clip.py);
    None: the scene's Who moves choice (Foot soldier by default).
    seat (D10 P2b, separate AI "cavalry"): "rider" writes the clip seated in the saddle, in place (core/rider.py);
    weapon: what it holds (weapon_sets.clip_weapon), so the seated hands keep their weapon bones."""
    bones, frames, info = sample_action(context, arm, action, skeleton)
    pinned = crew_clip.attached_on(context) if attached is None else bool(attached)   # D10 P1 (separate AI)
    if pinned:   # a chariot crewman: root at the origin, no travel
        info["attached"] = crew_clip.pin(bones, frames)
    if skirt:   # D4: the kilt's back panel kept out of the legs, unless the action keys it itself
        keep = keyed_bones(action) & set(SKIRT_PANEL)
        turned = skirt_clear(bones, frames, skeletons()["bind"], keep=keep)
        info["skirt"] = {n: round(float(max(0.0, -a.min())), 1) for n, a in turned.items()}   # largest turn, degrees
    if cloth:   # D5 (separate AI): the cape swings and trails, the pads follow the arms, unless the action keys them
        keyed = keyed_bones(action)
        bind = skeletons()["bind"]
        info["cape"] = cape_dynamics(bones, frames, bind, keep=keyed & set(CAPE_BONES),
                                     role=role_of(Path(out_path).stem) if role is None else role)
        info["pads"] = pad_follow(bones, frames, bind, keep=keyed & set(PAD_BONES))
        info["cloth_note"] = cloth_summary(info["cape"], info["pads"])
    pre_seat = {}   # round 8 (separate AI "horsearcher"): a rider's fire clip keeps the release it has as made
    if seat == "rider":   # D10 P2b (separate AI "cavalry"): hips in the saddle, legs in the stirrups, no travel
        role = horse_archer.rider_role(role_of(Path(out_path).stem) if role is None else role, info)
        pre_seat = horse_archer.before_seat(context, action, bones, frames, role, out_path)
        info.update(rider.seat_frames(bones, frames, weapon))
    info["checks"] = clip_checks.measure(bones, frames)   # A7 (separate AI): shield and kilt, for the unit editor
    role = role_of(Path(out_path).stem) if role is None else role
    if role == "death":   # v0.7.0 (A1): which way it falls, for the editor's death actions
        info["fall"] = fall_direction(bones, frames)
    marked = bool(impact_markers(action))
    if role in ("attack", JUMP_ROLE) or marked:
        ks, main, how = impact_frames(action, bones, frames, int(round(action.frame_range[0])), weapon_bone)
        fwd, along = _forward_travel(frames)
        if role == "attack" and fwd >= JUMP_MIN_M and fwd >= 0.7 * along:   # D2: a travelling attack, kept as a leap
            jump = dict(info, role=JUMP_ROLE, travel_m=fwd)
            jump_path = Path(out_path).with_name(Path(out_path).stem + "_jump.anim")
            _blows(jump, frames, ks, main, how)
            info["jump"] = _write_info(jump, skeleton, bones, frames, jump_path)
        if attacks_return and role == "attack":
            info["returned_m"] = end_at_start(frames)
        _blows(info, frames, ks, main, how)
    info.update(missile.for_export(action, bones, frames, role, out_path))   # D6 (separate AI): the release
    if pre_seat:   # round 8 (separate AI "horsearcher"): worked out before seating; never turns the seat
        horse_archer.after_seat(info, pre_seat, bones, frames)
    else:
        missile.check_and_face(context, action, bones, frames, role, out_path, info)   # D6 round 3 (separate AI): loop, shot line
    return _write_info(info, skeleton, bones, frames, out_path)


def _forward_travel(frames) -> tuple[float, float]:
    """D2 (separate AI): (metres the root ends forward of its start (+z), metres along the ground in all)."""
    if len(frames) < 2:
        return 0.0, 0.0
    t0, t1 = frames[0][0][0], frames[-1][0][0]
    return t1[2] - t0[2], math.hypot(t1[0] - t0[0], t1[2] - t0[2])


def _blows(info, frames, ks, main, how):
    """D3 (separate AI): the blows into info: impacts (seconds), impact_roots (the root there, for the game's
    IMPACT_POS), main, travel_m; impact / impact_root stay the main blow (for older unit editors)."""
    if not ks:
        return
    roots = []
    for k in ks:
        t, q = frames[min(len(frames) - 1, int(k + 0.5))][0]
        roots.append([*t, *q])
    info.update(impact=ks[main] / FPS, impact_how=how, impact_root=roots[main], impacts=[k / FPS for k in ks],
                impact_roots=roots, main=main, travel_m=max(0.0, _forward_travel(frames)[0]))


def _write_info(info, skeleton, bones, frames, out_path) -> dict:
    size = write_anim(out_path, skeleton, bones, frames, FPS)
    root = [fr[0][0] for fr in frames]
    travel = math.dist(root[0], root[-1]) if len(root) > 1 else 0.0
    secs = (len(frames) - 1) / FPS
    fwd = (root[-1][2] - root[0][2]) if len(root) > 1 else 0.0      # the game's forward is +z (CA's walk and run)
    direction = "still" if travel < 0.15 else "forward" if fwd > 0.7 * travel else "backward" if -fwd > 0.7 * travel else "sideways"
    info.update(path=str(out_path), bytes=size, seconds=secs, speed=travel / secs if secs else 0.0, direction=direction)
    return info


# ---------------------------------------------------------------- the clips list for the unit editor

CLIPS_FORMAT = "tw_unit_bridge pharaoh clips 1"
ROLES = (("death", ("death", "die", "dying")), ("celebrate", ("celebrat", "cheer", "victory", "power up", "taunt")),
         ("attack", ("attack", "slash", "stab", "strike", "kick", "swing")), ("charge", ("charge",)),
         # D6 (separate AI): a missile unit's fire and aim clips (core/missile.py); before walk and stand, so
         # "standing aim idle" is an aim clip (a fire or aim clip that travels gets no role, see write_clips_list)
         *missile.NAME_ROLES,   # D6 round 5 (separate AI, missile3): moving fire, aim start, aim end
         ("fire", ("fire", "shoot", "throw", "recoil", "release")),
         ("aim", ("aim", "overdraw", "draw_arrow", "draw arrow", "draw_bow", "draw bow")),
         ("run", ("run", "sprint")), ("walk", ("walk",)), ("stand", ("idle", "stand", "block idle")))


def safe(name: str) -> str:
    keep = "".join(ch if ch.isalnum() else "_" for ch in name.lower())
    while "__" in keep:
        keep = keep.replace("__", "_")
    return keep.strip("_") or "clip"


JUMP_WORDS = ("jump", "leap", "lunge")   # D2 (separate AI): with an attack word, a jumping (charge) attack


# A8 (presets, separate AI): the weapon type chosen in the add-on ("What does this unit fight with?"), set by
# core/presets via one_button.use_preset: 'roles' adds (role, words) pairs checked after ROLES, 'clips' is what
# clips.json says the clips were made for (weapon type, weapon set, the CA unit and table to copy).
PRESET = {"roles": (), "clips": None}


def role_of(name: str) -> str:
    n = name.lower()
    role = next((role for role, words in ROLES + tuple(PRESET["roles"]) if any(w in n for w in words)), "")
    spaced = n.replace("_", " ")
    if ("lunge" in n or "charge attack" in spaced
            or (role == "attack" and any(w in n for w in JUMP_WORDS))):   # D2: 'charge attack' would read as attack
        return JUMP_ROLE
    return role


def role_by_travel(info: dict) -> str:
    """When the name says nothing: a clip that walks forward at a walking pace is a walk, faster is a run."""
    if info.get("direction") != "forward":
        return ""
    return "run" if info["speed"] > 2.5 else "walk" if info["speed"] > 0.8 else ""


def write_clips_list(folder, infos: list) -> Path:
    """<folder>/clips.json: every .anim there with its length, travel speed and a guessed role (stand, walk, run,
    charge, attack, death, celebrate), merged with what the file already listed."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "clips.json"
    old = {}
    made_for = PRESET["clips"]   # A8 (presets, separate AI)
    if path.is_file():
        try:
            prev = json.loads(path.read_text(encoding="utf-8"))
            old = {c["file"]: c for c in prev.get("clips", [])}
            made_for = made_for or prev.get("unit_preset")
        except (ValueError, KeyError, AttributeError):
            old = {}
    infos = [x for info in infos for x in ([info] + ([info["jump"]] if info.get("jump") else []))]   # D2: _jump copies
    for info in infos:
        f = Path(info["path"]).name
        role = old.get(f, {}).get("role") or info.get("role") or role_of(Path(f).stem) or role_by_travel(info)
        if info.get("rider_shot_from"):   # round 8 (separate AI "horsearcher"): a rider's draw clip is a fire clip now
            role = info["role"]
        if role in ("walk", "run", "charge") and info.get("direction") != "forward" and not info.get("seat"):   # a rider's walk sits still (cavalry)
            role = ""      # a walk backwards or sideways is not the unit's walk
        old[f] = {"file": f, "name": Path(f).stem, "seconds": round(info["seconds"], 3), "frames": info["frames"],
                  "speed": round(info["speed"], 3), "direction": info.get("direction", ""), "role": role}
        if "impact" in info:   # v0.6.1: when the blow lands, and the root there (for the game's IMPACT_POS)
            old[f].update(impact=round(info["impact"], 3), impact_how=info["impact_how"],
                          impact_root=[round(x, 5) for x in info["impact_root"]])
            if "impacts" in info:   # v0.7 (D3, separate AI): every blow, the main one's index, the forward travel
                old[f].update(impacts=[round(x, 3) for x in info["impacts"]], main=info["main"],
                              impact_roots=[[round(x, 5) for x in r] for r in info["impact_roots"]])
        if "travel_m" in info:   # v0.7 (D2): how far the root ends forward of its start
            old[f]["travel_m"] = round(info["travel_m"], 3)
        if info.get("returned_m"):
            old[f]["returned_m"] = round(info["returned_m"], 3)
        if info.get("fall"):   # v0.7.0
            old[f]["fall"] = info["fall"]
        if info.get("checks"):   # A7 (separate AI): what goes through the shield or the kilt
            old[f]["checks"] = info["checks"]
        if info.get("weapon"):   # v0.7 (D1, separate AI): the weapon bones it holds and their docking, for timing files
            old[f]["weapon"] = info["weapon"]
        if "release" in info or "missile" in info:   # D6 (separate AI): when and from which hand the shot leaves
            old[f].update(missile.clip_entry(info))
        if info.get("seat"):   # D10 P2b (separate AI "cavalry"): a rider clip, for the unit editor's rider actions
            old[f]["seat"] = info["seat"]
        else:
            old[f].pop("seat", None)
        if info.get("turned_deg"):   # D6 round 3 (separate AI): turned to shoot forward (Face the Shot Forward)
            old[f]["turned_deg"] = info["turned_deg"]
        if info.get("attached"):   # D10 P1 (separate AI, chariot2): a chariot crewman's clip, pinned to the chariot
            old[f]["attached"] = info["attached"]
        # D6: aiming or shooting while walking is not the unit's standing aim or fire; round 5 (separate AI,
        # missile3): a fire clip walking forward is the unit's fire while moving
        old[f]["role"] = missile.travel_role(role, info)
    data = {"format": CLIPS_FORMAT, "skeleton": "humanoid01", "fps": FPS,
            "clips": [old[k] for k in sorted(old) if (folder / k).is_file()]}
    if made_for:   # A8 (presets, separate AI): the weapon type and the CA unit to copy, for the unit editor
        data["unit_preset"] = made_for
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path
