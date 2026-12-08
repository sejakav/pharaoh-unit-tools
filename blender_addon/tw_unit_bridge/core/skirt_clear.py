"""Kilt and skirt motion for clips the add-on writes (roadmap D4).

Written by a separate AI (Claude), not the add-on's original author. numpy only (no bpy, no scipy), so the kit can
test it on its own.

CA's hand-keyed humanoid01 clips (hu1_sws_walk_01, run_01, charge_01, attack_01) move the back panel of the kilt
(skirt_back_0, skirt_back_1 under it) as a hinge about the bone's own z axis, and only when a leg would otherwise go
through it: as the back thigh, and later the shin and heel of the leg that kicks up behind, reach the panel, it is
turned back, and it drops back at once when the leg has passed. skirt_clear() does the same: each frame, each panel
bone is turned back from its bind pose by the smallest angle at which it clears the legs (thigh, shin and foot as
capsules, seen side-on in the hinge's plane). Being a function of each frame's pose alone, a clip that loops keeps
looping (its last frame's skirt equals its first's when the legs do). Bones the action keys itself are left alone.

Not touched: the front flaps skirt_front_left/right_0 and _1 (children of the thighs: they follow them, as in CA's
walk; CA's run and attack flourishes are hand-keyed and no simple rule came closer than leaving them), skirt_back_2
(CA keeps it at bind except in attacks) and skirt_front_0/1/2, which only humanoid01s has and the game's cloth moves.
"""
from __future__ import annotations

import numpy as np

# leg capsules of humanoid01: from bone, to bone, radius (m)
LEGS = (("upperleg_{s}", "lowerleg_{s}", 0.075), ("lowerleg_{s}", "foot_{s}", 0.055), ("foot_{s}", "toe_{s}_0", 0.045))
# panel bone, the bone whose position ends its segment, extra length (m) of cloth below that bone
PANEL = (("skirt_back_0", "skirt_back_1", 0.0), ("skirt_back_1", "skirt_back_2", 0.1))
GAP = 0.02                       # clearance kept between cloth and leg
ANGLES = np.radians(np.arange(0.0, 111.0, 1.0))      # 0..110 degrees, 1 degree steps


def _qmul(a, b):
    ax, ay, az, aw = np.moveaxis(a, -1, 0)
    bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def _qrot(q, v):
    """Rotate vectors v (..., 3) by quaternions q (..., 4) (x, y, z, w)."""
    u, w = q[..., :3], q[..., 3:]
    t = 2 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def _norm(q):
    return q / np.maximum(np.linalg.norm(q, axis=-1, keepdims=True), 1e-12)


def _worlds(bones, T, Q):
    RW, PW = [None] * len(bones), [None] * len(bones)
    for i, (_n, p) in enumerate(bones):
        if p < 0:
            RW[i], PW[i] = Q[:, i], T[:, i]
        else:
            RW[i], PW[i] = _qmul(RW[p], Q[:, i]), PW[p] + _qrot(RW[p], T[:, i])
    return RW, PW


def _seg_dist(p1, q0, q1):
    """2D distance between segments (0,0)->p1 (F, A, 2) and q0->q1 (F, 1, 2)."""
    def pt_seg(a, b, x):
        ab = b - a
        t = np.clip(((x - a) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-12), 0, 1)
        return np.linalg.norm(a + ab * t[..., None] - x, axis=-1)
    z = np.zeros_like(p1)
    q0, q1 = np.broadcast_to(q0, p1.shape), np.broadcast_to(q1, p1.shape)
    d = np.minimum.reduce([pt_seg(z, p1, q0), pt_seg(z, p1, q1), pt_seg(q0, q1, z), pt_seg(q0, q1, p1)])

    def cr(a, b):
        return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
    s = q1 - q0
    den = cr(p1, s)
    ok = np.abs(den) > 1e-12
    safe = np.where(ok, den, 1.0)
    t, u = cr(q0, s) / safe, cr(q0, p1) / safe
    return np.where(ok & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1), 0.0, d)


def skirt_clear(bones, frames, bind, keep=()) -> dict:
    """bones [(name, parent)], frames [[(t, q xyzw) per bone]] (local, game axes; changed in place), bind
    {name: (t, q)} (pharaoh_anim_skeletons.json's "bind"), keep: bone names the action keys itself.
    Returns {bone: angles in degrees per frame} for the bones it turned."""
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    if len(frames) == 0 or any(n not in idx for n, _c, _e in PANEL):
        return {}
    T = np.array([[t for t, _q in fr] for fr in frames], float)          # (F, B, 3)
    Q = _norm(np.array([[q for _t, q in fr] for fr in frames], float))   # (F, B, 4)
    F = len(frames)
    RW, PW = _worlds(bones, T, Q)
    legs = [(PW[idx[a.format(s=s)]], PW[idx[b.format(s=s)]], r) for s in ("left", "right") for a, b, r in LEGS
            if a.format(s=s) in idx and b.format(s=s) in idx]
    out = {}
    for name, child, extra in PANEL:
        if name in keep:
            continue
        i, p = idx[name], bones[idx[name]][1]
        qb = np.tile(_norm(np.asarray(bind[name][1], float)), (F, 1))
        R0 = _qmul(RW[p], qb)                                   # the bone at its bind pose under its (posed) parent
        pivot = PW[p] + _qrot(RW[p], T[:, i])
        e1 = _qrot(R0, np.array([1.0, 0, 0]))                   # along the bone
        e2 = _qrot(R0, np.array([0, 1.0, 0]))                   # where +angle about local z turns it
        length = np.linalg.norm(T[0, idx[child]]) + extra
        sign = -1.0                                             # CA turns the back panel back with -z
        th = ANGLES * sign
        seg = np.stack([np.cos(th), np.sin(th)], -1)[None] * length          # (1, A, 2)
        seg = np.broadcast_to(seg, (F, len(th), 2))
        clear = np.ones((F, len(th)), bool)
        for a, b, r in legs:
            qa = np.stack([((a - pivot) * e1).sum(-1), ((a - pivot) * e2).sum(-1)], -1)[:, None]
            qb_ = np.stack([((b - pivot) * e1).sum(-1), ((b - pivot) * e2).sum(-1)], -1)[:, None]
            clear &= _seg_dist(seg, qa, qb_) >= r + GAP
        k = np.where(clear.any(1), clear.argmax(1), len(th) - 1)
        ang = th[k]
        turn = np.stack([np.zeros(F), np.zeros(F), np.sin(ang / 2), np.cos(ang / 2)], -1)
        Q[:, i] = _qmul(qb, turn)
        RW, PW = _worlds(bones, T, Q)                           # the next panel bone hangs from this one
        out[name] = np.degrees(ang)
        for f in range(F):
            frames[f][i] = (frames[f][i][0], tuple(float(c) for c in Q[f, i]))
    return out
