"""Checks on a written clip that the unit editor shows before a build (roadmap A7).

Written by a separate AI (Claude), not the add-on's original author. numpy only (no bpy), so the kit and the
editor's tests can run it on their own.

measure(bones, frames) looks at a clip as it is written (local bone transforms in game axes, after the kilt rule)
and returns plain numbers for clips.json's "checks":
  - "shield": when the clip holds something in the left hand (a weapon bone that keeps its place against hand_left,
    as the add-on's grips do), CA's shield plate is put on that bone (CA's generic Egyptian shield, measured on
    phar_elit_pha_generic_shield_01: x -0.19 to 0.38 m, z -0.43 to 0.43 m, its face across the bone's y), and every
    frame the right arm and hand, both legs and the head are tested against it as capsules. A capsule that crosses
    the plate inside its outline, or comes closer to it than its own thickness, goes through the shield.
  - "kilt": the back panel (skirt_back_0 and _1, as written, so after the kilt rule) against both legs, side-on in
    the panel's hinge plane as the rule tests it; and the front flaps (skirt_front_left/right_0 to _1, 10 cm of cloth
    below) against the other leg, in 3D.
Each gives {"frames": frames in which something goes into it, "worst_cm": the deepest, "parts": what goes in,
worst first}; the shield also "through": frames in which a part passes right through it, out the other side. Bone level only: a part that goes through at bone level shows in game whatever the mesh; a mesh much
bulkier than CA's can still show through when these say 0.
"""
from __future__ import annotations

import numpy as np

from .skirt_clear import _norm, _qrot, _seg_dist, _worlds, LEGS, PANEL

SHIELD_X, SHIELD_Z = (-0.19, 0.38), (-0.43, 0.43)   # CA's generic shield in its bone's frame (game axes), metres
SHIELD_HALF = 0.02                                   # half its thickness
HELD_MAX_M, HELD_STEADY_M = 0.35, 0.02               # a weapon bone this close to hand_left, this steady, is held there
# what can go through the shield: (from bone, to bone or None for a ball, radius m, extra length past 'to' m)
SHIELD_PARTS = (("lowerarm_right", "hand_right", 0.045, 0.0, "right forearm"),
                ("hand_right", "finger_index_right_0", 0.04, 0.06, "right hand"),
                ("upperleg_left", "lowerleg_left", 0.075, 0.0, "left thigh"),
                ("lowerleg_left", "foot_left", 0.055, 0.0, "left shin"),
                ("upperleg_right", "lowerleg_right", 0.075, 0.0, "right thigh"),
                ("lowerleg_right", "foot_right", 0.055, 0.0, "right shin"),
                ("head", None, 0.11, 0.0, "head"))
FLAPS = (("skirt_front_left_0", "skirt_front_left_1", "right"), ("skirt_front_right_0", "skirt_front_right_1", "left"))
FLAP_EXTRA, FLAP_R = 0.10, 0.02
MIN_CM = 1.0      # less than this is a touch, not counted


def _arrays(bones, frames):
    T = np.array([[t for t, _q in fr] for fr in frames], float)
    Q = _norm(np.array([[q for _t, q in fr] for fr in frames], float))
    return _worlds(bones, T, Q)


def _result(depth: dict) -> dict:
    """depth: {part: (F,) depth in metres, 0 where clear}."""
    if not depth:
        return {"frames": 0, "worst_cm": 0.0, "parts": []}
    D = np.stack(list(depth.values()))
    hit = D * 100 >= MIN_CM
    worst = {n: float(d.max()) for n, d in depth.items() if (d * 100 >= MIN_CM).any()}
    return {"frames": int(hit.any(0).sum()), "worst_cm": round(float(D.max()) * 100, 1),
            "parts": sorted(worst, key=lambda n: -worst[n])}


def held_left(bones, frames, RW=None, PW=None) -> str | None:
    """The weapon bone the left hand holds all clip long (be_prop_*), or None."""
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    if "hand_left" not in idx or not frames:
        return None
    if PW is None:
        RW, PW = _arrays(bones, frames)
    hand_r, hand_p = RW[idx["hand_left"]], PW[idx["hand_left"]]
    best = None
    for n, i in idx.items():
        if not n.startswith("be_prop_"):
            continue
        rel = PW[i] - hand_p
        d = np.linalg.norm(rel, axis=1)
        inv = hand_r * np.array([-1.0, -1.0, -1.0, 1.0])
        local = _qrot(inv, rel)                            # in the hand's frame: steady if held
        spread = float(np.linalg.norm(local - local.mean(0), axis=1).max())
        if d.max() <= HELD_MAX_M and spread <= HELD_STEADY_M and (best is None or d.mean() < best[0]):
            best = (float(d.mean()), n)
    return best[1] if best else None


def _points(a, b, extra, n=9):
    """(F, n, 3) points along a capsule's axis from a to b, and extra metres past b."""
    if b is None:
        return a[:, None, :]
    d = b - a
    if extra:
        d = d * (1.0 + extra / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6))
    s = np.linspace(0.0, 1.0, n)[None, :, None]
    return a[:, None, :] + d[:, None, :] * s


def shield(bones, frames, bone=None, RW=None, PW=None) -> dict | None:
    """Frames in which a hand, arm, leg or the head goes through the shield on `bone` (found when None)."""
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    if PW is None:
        RW, PW = _arrays(bones, frames)
    bone = bone or held_left(bones, frames, RW, PW)
    if not bone or bone not in idx:
        return None
    sr, sp = RW[idx[bone]], PW[idx[bone]]
    inv = sr * np.array([-1.0, -1.0, -1.0, 1.0])
    depth, through = {}, {}
    for a, b, r, extra, label in SHIELD_PARTS:
        if a not in idx or (b is not None and b not in idx):
            continue
        pts = _points(PW[idx[a]], PW[idx[b]] if b else None, extra)          # (F, n, 3) world
        loc = _qrot(np.broadcast_to(inv[:, None, :], pts.shape[:2] + (4,)), pts - sp[:, None, :])   # shield frame
        x, y, z = loc[..., 0], loc[..., 1], loc[..., 2]
        inside = (x >= SHIELD_X[0]) & (x <= SHIELD_X[1]) & (z >= SHIELD_Z[0]) & (z <= SHIELD_Z[1])
        near = np.where(inside, r + SHIELD_HALF - np.abs(y), 0.0).max(1)     # closer than its own thickness
        # crossing: the axis passes from one side of the plate to the other between two points both inside it;
        # how far through is then the shorter way back out, plus the part's thickness
        crossed = (inside[:, :-1] & inside[:, 1:] & (np.sign(y[:, :-1]) != np.sign(y[:, 1:]))).any(1)
        front = np.where(inside, np.maximum(y, 0.0), 0.0).max(1)
        back = np.where(inside, np.maximum(-y, 0.0), 0.0).max(1)
        deep = np.where(crossed, np.minimum(front, back) + r, 0.0)
        depth[label] = np.maximum(near, deep).clip(min=0.0)
        through[label] = crossed
    out = _result(depth)
    out["through"] = int(np.stack(list(through.values())).any(0).sum()) if through else 0   # frames it passes right through
    out["bone"] = bone
    return out


def kilt(bones, frames, RW=None, PW=None) -> dict | None:
    """Frames in which a leg is inside the kilt's back panel or a front flap (as written)."""
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    if any(n not in idx for n, _c, _e in PANEL):
        return None
    if PW is None:
        RW, PW = _arrays(bones, frames)
    depth = {}
    for side in ("left", "right"):
        for a, b, r in LEGS:
            a, b = a.format(s=side), b.format(s=side)
            if a not in idx or b not in idx:
                continue
            la, lb = PW[idx[a]], PW[idx[b]]
            got = np.zeros(len(frames))
            for name, child, extra in PANEL:          # side-on in the hinge plane, as the rule tests it
                i, ci = idx[name], idx[child]
                piv = PW[i]
                e1 = _qrot(RW[i], np.array([1.0, 0, 0]))
                e2 = _qrot(RW[i], np.array([0, 1.0, 0]))
                length = float(np.linalg.norm(np.array([t for t, _q in frames[0]])[ci])) + extra
                seg = np.zeros((len(frames), 1, 2))
                seg[:, 0, 0] = length
                qa = np.stack([((la - piv) * e1).sum(-1), ((la - piv) * e2).sum(-1)], -1)[:, None]
                qb = np.stack([((lb - piv) * e1).sum(-1), ((lb - piv) * e2).sum(-1)], -1)[:, None]
                got = np.maximum(got, (r - _seg_dist(seg, qa, qb)[:, 0]).clip(min=0.0))
            if got.any():
                key = f"{side} {'thigh' if 'upper' in a else 'shin' if 'lower' in a else 'foot'} (back of the kilt)"
                depth[key] = np.maximum(depth.get(key, 0.0), got)
    for flap, tip, other in FLAPS:
        if flap not in idx or tip not in idx:
            continue
        fp = _points(PW[idx[flap]], PW[idx[tip]], FLAP_EXTRA)
        for a, b, r in LEGS[:2]:
            a, b = a.format(s=other), b.format(s=other)
            if a not in idx or b not in idx:
                continue
            lp = _points(PW[idx[a]], PW[idx[b]], 0.0)
            d = np.linalg.norm(fp[:, :, None, :] - lp[:, None, :, :], axis=-1).min((1, 2))
            got = (r + FLAP_R - d).clip(min=0.0)
            if got.any():
                key = f"{other} {'thigh' if 'upper' in a else 'shin'} (front of the kilt)"
                depth[key] = np.maximum(depth.get(key, 0.0), got)
    return _result(depth)


def measure(bones, frames, shield_bone=None) -> dict:
    """{"shield": ..., "kilt": ...} for clips.json (a key is left out when the clip has no shield or kilt bones).
    Never raises: a clip it can't measure gets {}."""
    try:
        if not frames:
            return {}
        RW, PW = _arrays(bones, frames)
        out = {}
        s = shield(bones, frames, shield_bone, RW, PW)
        if s is not None:
            out["shield"] = s
        k = kilt(bones, frames, RW, PW)
        if k is not None:
            out["kilt"] = k
        return out
    except Exception:          # a check must never fail an export
        return {}


# ---------------------------------------------------------------- D6 fire and aim clips (separate AI, "missile2")
# Added 8 Dec 2026 by a separate AI (Claude, builder "missile2"), not the add-on's original author. Design:
# docs/designs/missile2.md. A fire clip loops with the aim clip (CA's fire loop starts and ends at full draw), so its
# hands must end where they start; and the game launches the shot forward (+z) from FIRE_POS, so the clip's shot line
# should point forward too (a Mixamo archer can stand side-on).
LOOP_CM = 5.0        # a fire or aim clip's hands end within this of where they start (against the root)
SHOT_DEG = 20.0      # the shot line within this of forward (bows; turned at export when off, see anim_export)
SHOT_DEG_THROW = 35.0   # throws: the shoulder-to-hand line is rougher (CA's own: 3 to 29 degrees); warned only
LOOP_HANDS = ("hand_left", "hand_right")


def _in_root(RW, PW, idx, bone):
    """(F, 3) the bone against the soldier's root (animroot), every frame (game axes)."""
    r = idx.get("animroot", 0)
    inv = RW[r] * np.array([-1.0, -1.0, -1.0, 1.0])
    return _qrot(inv, PW[idx[bone]] - PW[r])


def shot_direction(bones, frames, role, kind, release=None, RW=None, PW=None):
    """The shot line in the root's frame, flat on the ground: (x, z) unit vector or None. Bow: string hand (right) to
    bow hand (left) at the release, or averaged over an aim loop (CA's archer: 13 degrees). Javelin: the throwing
    shoulder to the hand at the release (fire clips with a release only; CA's throws: 3 to 29 degrees, so a looser
    limit, SHOT_DEG_THROW, and never turned). Sling: None (the pouch whips round; no steady line)."""
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    if not {"hand_left", "hand_right"} <= set(idx) or len(frames) < 2:
        return None
    if PW is None:
        RW, PW = _arrays(bones, frames)
    left, right = _in_root(RW, PW, idx, "hand_left"), _in_root(RW, PW, idx, "hand_right")
    n = len(frames)

    def at(track, t):
        x = min(max(t * 20.0, 0.0), n - 1.0)
        i = min(int(x), n - 2)
        return track[i] + (track[i + 1] - track[i]) * (x - i)

    if kind == "bow":
        if release is not None:
            d = at(left, release) - at(right, release)
        elif role == "aim":
            d = (left - right).mean(0)
        else:
            return None
    elif kind == "javelin":
        if release is None or role != "fire" or "upperarm_right" not in idx:
            return None
        d = at(right, release) - at(_in_root(RW, PW, idx, "upperarm_right"), release)
    else:
        return None
    v = np.array([d[0], d[2]])
    L = float(np.linalg.norm(v))
    return v / L if L > 0.05 else None


def shot_degrees(v) -> float:
    """Degrees from forward (+z), signed: positive toward +x, the soldier's right (the game's axes are left-handed:
    the bind pose's right hand is at +x)."""
    return float(np.degrees(np.arctan2(v[0], v[1])))


def missile(bones, frames, role, kind="bow", release=None) -> dict:
    """{"loop": {"gap_cm", "hand"}, "shot": {"deg", "off"}} for a fire or aim clip ({} for any other role). gap_cm: the
    farthest a hand ends from where it starts (against the root); deg: the shot line from forward, signed. Never
    raises."""
    if role not in ("fire", "aim"):
        return {}
    try:
        idx = {n: i for i, (n, _p) in enumerate(bones)}
        RW, PW = _arrays(bones, frames)
        out = {}
        gaps = {h: float(np.linalg.norm(_in_root(RW, PW, idx, h)[-1] - _in_root(RW, PW, idx, h)[0])) * 100
                for h in LOOP_HANDS if h in idx}
        if gaps:
            h = max(gaps, key=gaps.get)
            out["loop"] = {"gap_cm": round(gaps[h], 1), "hand": h, "off": gaps[h] > LOOP_CM}
        v = shot_direction(bones, frames, role, kind, release, RW, PW)
        if v is not None:
            deg = shot_degrees(v)
            out["shot"] = {"deg": round(deg, 1), "off": abs(deg) > (SHOT_DEG if kind == "bow" else SHOT_DEG_THROW),
                           "kind": kind}
        return out
    except Exception:          # a check must never fail an export
        return {}


def turn_about_up(bones, frames, deg):
    """Turn the soldier about the root's up axis (y) by deg degrees, in place: every bone hung on the root (animroot)
    turns about the root, so the whole body and what it holds turn together while the root itself, the unit's place and
    heading in the game, stays. Positive turns +z toward +x. Returns frames."""
    a = np.radians(deg) / 2.0
    x1, y1, z1, w1 = 0.0, float(np.sin(a)), 0.0, float(np.cos(a))
    c, s = float(np.cos(np.radians(deg))), float(np.sin(np.radians(deg)))
    root = next((i for i, (n, _p) in enumerate(bones) if n == "animroot"), 0)
    kids = [i for i, (_n, p) in enumerate(bones) if p == root]
    for fr in frames:
        for i in kids:
            (tx, ty, tz), (x2, y2, z2, w2) = fr[i]
            qn = (w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                  w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2)
            fr[i] = ((c * tx + s * tz, ty, -s * tx + c * tz), qn)
    return frames
