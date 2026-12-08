"""Cape and shoulder-pad motion for clips the add-on writes (roadmap D5).

Written by a separate AI (Claude), not the add-on's original author. numpy only (no bpy, no scipy), so the kit can
test it on its own.

humanoid01's cape is a chain hanging from spine_2: cape_0 -> cape_1 -> three strands (cape_left/middle/right_0 ->
_1), reaching to about the knees; shoulder_pad_left/right hang from the clavicles. CA keys all of them by hand in
every clip (the game's cloth only moves skirt_front_0/1/2), so a clip that leaves them at bind makes a cape hang
like a board glued to the back, and in a run the back heel kicks straight through it.

cape_dynamics() simulates each cape bone's tip as a damped spring particle ("spring bone"), 4 steps per frame:
pulled back toward where the bone points at bind under its moving parent, falling under gravity, losing world speed
to air drag (so travel streams the cape back, more the faster the soldier goes), keeping its length, and kept behind
the buttocks and leg capsules (pushed backward only, so a leg sweeping past never drags it through to the front; the
capsules shrink to whatever the bind pose clears). Each bone's rotation is written back as a swing from its bind
direction under its parent. Settings fitted to CA's sword-and-shield stand, walk, run, charge and attack: the mean
angle to CA's own cape keys drops from 19.9 degrees (cape left at bind) to 14.8.

Loops: a clip loops when its role is stand, walk, run or charge, or its last body pose equals its first. It is run
three times over, the root's travel carried on, and the last pass kept; its last frame is set equal to its first,
so it loops without a jump. Other clips start from the cape settled for one second on frame 0.

pad_follow() turns each shoulder pad with half of its upper arm's fore/aft swing, as CA's clips do (mean error to
CA's pads 14.2 -> 11.3 degrees).

Bones the action keys itself are left alone (their children are simulated from them).
"""
from __future__ import annotations

import math

import numpy as np

# (bone, parent bone)
CHAIN = (("cape_0", "spine_2"), ("cape_1", "cape_0"),
         ("cape_left_0", "cape_1"), ("cape_middle_0", "cape_1"), ("cape_right_0", "cape_1"),
         ("cape_left_1", "cape_left_0"), ("cape_middle_1", "cape_middle_0"), ("cape_right_1", "cape_right_0"))
CAPE_BONES = tuple(b for b, _p in CHAIN)
LEAF = 0.30          # cape_*_1 have no child: their cloth is taken as 30 cm long (CA's cape ends at the knees)
LOOP_ROLES = ("stand", "walk", "run", "charge")

# fitted to CA's sword-and-shield stand/walk/run/charge/attack (agents/d5/design.md); the best region is flat:
# 2.5-3 Hz, drag 4-6 /s, damping ratio 1-1.5 all score within 0.5 degrees. hang: pull toward hanging straight down
# (in the pelvis's heading), 0 = off; see the README's D5 section for why it is off.
PARAMS = dict(hz=2.5, zeta=1.5, drag=5.0, hang=0.0, sub=4, passes=3)
GRAVITY = np.array([0.0, -9.81, 0.0])           # game axes: y up, +z forward
# body capsules the strands are kept behind: (from bone, to bone, radius in metres)
BODY = (("upperleg_left", "upperleg_right", 0.14),            # buttocks
        ("upperleg_left", "lowerleg_left", 0.08), ("upperleg_right", "lowerleg_right", 0.08),
        ("lowerleg_left", "foot_left", 0.06), ("lowerleg_right", "foot_right", 0.06))
COLLIDES = ("cape_left_0", "cape_middle_0", "cape_right_0", "cape_left_1", "cape_middle_1", "cape_right_1")
GAP = 0.02

PADS = (("shoulder_pad_left", "upperarm_left"), ("shoulder_pad_right", "upperarm_right"))
PAD_BONES = tuple(p for p, _a in PADS)
PAD_SHARE = 0.5      # fitted on CA's five clips: error 14.2 -> 11.3 degrees (run 11.4 -> 6.0, attack 9.6 -> 4.5)


# ---------------------------------------------------------------- quaternions (x, y, z, w), numpy

def qmul(a, b):
    ax, ay, az, aw = np.moveaxis(np.asarray(a, float), -1, 0)
    bx, by, bz, bw = np.moveaxis(np.asarray(b, float), -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def qrot(q, v):
    q = np.asarray(q, float)
    u, w = q[..., :3], q[..., 3:]
    t = 2 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def qinv(q):
    q = np.array(q, float)
    q[..., :3] *= -1
    return q


def qnorm(q):
    return q / np.maximum(np.linalg.norm(q, axis=-1, keepdims=True), 1e-12)


def qslerp(a, b, u):
    d = float(np.dot(a, b))
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        return qnorm(a + (b - a) * u)
    th = math.acos(d)
    return (math.sin((1 - u) * th) * a + math.sin(u * th) * b) / math.sin(th)


def qbetween(u, v):
    """The shortest rotation taking unit vector u to unit vector v."""
    c = np.cross(u, v)
    d = float(np.dot(u, v))
    if d < -0.999999:
        ax = np.cross(u, [1.0, 0, 0])
        if np.linalg.norm(ax) < 1e-6:
            ax = np.cross(u, [0, 1.0, 0])
        ax /= np.linalg.norm(ax)
        return np.array([*ax, 0.0])
    return qnorm(np.array([c[0], c[1], c[2], 1.0 + d]))


def qangle(a, b) -> np.ndarray:
    """Angle in degrees between quaternions (last axis)."""
    d = np.abs(np.sum(np.asarray(a, float) * np.asarray(b, float), -1)).clip(0, 1)
    return np.degrees(2 * np.arccos(d))


def worlds(bones, T, Q):
    """World rotations and positions per bone, lists of (F, 4) and (F, 3) arrays, from local T (F, B, 3), Q (F, B, 4)."""
    RW, PW = [None] * len(bones), [None] * len(bones)
    for i, (_n, p) in enumerate(bones):
        if p < 0:
            RW[i], PW[i] = Q[:, i], T[:, i]
        else:
            RW[i], PW[i] = qmul(RW[p], Q[:, i]), PW[p] + qrot(RW[p], T[:, i])
    return RW, PW


def arrays(frames):
    T = np.array([[t for t, _q in fr] for fr in frames], float)
    Q = qnorm(np.array([[q for _t, q in fr] for fr in frames], float))
    return T, Q


def _seg_seg(p0, p1, q0, q1):
    """Closest points between segments p0-p1 and q0-q1: (s, t) parameters."""
    d1, d2, r = p1 - p0, q1 - q0, p0 - q0
    a, e, f = float(d1 @ d1), float(d2 @ d2), float(d2 @ r)
    c, b = float(d1 @ r), float(d1 @ d2)
    den = a * e - b * b
    s = min(1.0, max(0.0, (b * f - c * e) / den)) if den > 1e-12 else 0.0
    t = (b * s + f) / e if e > 1e-12 else 0.0
    if t < 0:
        t, s = 0.0, min(1.0, max(0.0, -c / a)) if a > 1e-12 else 0.0
    elif t > 1:
        t, s = 1.0, min(1.0, max(0.0, (b - c) / a)) if a > 1e-12 else 0.0
    return s, t


def _clear_segment(head, x, a, b, r, back):
    """Move tip x (the bone is head->x) backward until the whole bone is r clear of capsule a-b. The cape hangs
    behind the body, so it is always pushed backward (never through to the front when a limb sweeps past)."""
    s, t = _seg_seg(head, x, a, b)
    p, c = head + (x - head) * s, a + (b - a) * t
    d = p - c
    dist = float(np.linalg.norm(d))
    if dist >= r or s < 1e-3:
        return x
    db = float(d @ back)
    perp2 = float(d @ d) - db * db
    k = (math.sqrt(max(r * r - perp2, 0.0)) - db) if perp2 < r * r else 0.0
    return x + back * (k / s)


def _heading(rot_root, inv_bind_root):
    """The pelvis's (bone 'root') heading as a turn about the vertical, from its bind heading."""
    f = qrot(qmul(rot_root, inv_bind_root), np.array([0.0, 0.0, 1.0]))
    yaw = math.atan2(float(f[0]), float(f[2]))
    return np.array([0.0, math.sin(yaw / 2), 0.0, math.cos(yaw / 2)])


def is_loop(bones, Q, tol_deg=2.0) -> bool:
    """True when the clip's last body pose equals its first (within tol_deg on the main body bones)."""
    names = [n for n, _p in bones]
    body = [names.index(n) for n in ("root", "spine_2", "upperleg_left", "upperleg_right", "lowerleg_left",
                                     "lowerleg_right", "upperarm_left", "upperarm_right") if n in names]
    return len(Q) > 2 and bool(body) and float(qangle(Q[0, body], Q[-1, body]).max()) < tol_deg


def collision_radii(bones, bind, sim=None, length=None):
    """The body capsules as (from index, to index, radius), each radius shrunk to what the cape at bind clears."""
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    caps = [(idx[a], idx[b], r) for a, b, r in BODY if a in idx and b in idx]
    sim = [b for b, _p in CHAIN if b in idx] if sim is None else sim
    length = _lengths(idx, bind) if length is None else length
    bT = np.array([[bind[n][0] for n, _p in bones]], float)
    bQ = qnorm(np.array([[bind[n][1] for n, _p in bones]], float))
    bR, bP = worlds(bones, bT, bQ)
    segs = []
    for b in sim:
        if b in COLLIDES:
            h = bP[idx[b]][0]
            segs.append((h, h + qrot(bR[idx[b]][0], np.array([length[b], 0, 0]))))
    fitted = []
    for ia, ib, r in caps:
        a, bb = bP[ia][0], bP[ib][0]
        near = r + GAP
        for h, x in segs:
            ss, tt = _seg_seg(h, x, a, bb)
            near = min(near, float(np.linalg.norm(h + (x - h) * ss - a - (bb - a) * tt)) - 0.005)
        fitted.append((ia, ib, max(0.0, near)))
    return fitted


def _lengths(idx, bind):
    kids = {}
    for b, p in CHAIN:
        kids.setdefault(p, []).append(b)
    length = {}
    for b, _p in CHAIN:
        ch = [c for c in kids.get(b, []) if c in idx]
        if ch:   # the strand child in line with it (middle), else the first
            c = next((c for c in ch if "middle" in c), ch[0])
            length[b] = float(np.linalg.norm(np.asarray(bind[c][0], float)))
        else:
            length[b] = LEAF
    return length


def cape_dynamics(bones, frames, bind, keep=(), fps=20.0, loop=None, role=None, collide=True, **settings) -> dict:
    """bones [(name, parent index)], frames [[(t, q xyzw) per bone]] (local, game axes; changed in place), bind
    {name: (t, q)} (pharaoh_anim_skeletons.json's "bind"), keep: bones the action keys itself (left alone, their
    children simulated from them). loop: None to decide from role (stand/walk/run/charge loop) or the poses.
    settings: hz, zeta, drag, hang, sub, passes (defaults PARAMS). Returns info: "swing" (largest turn from bind per
    bone, degrees), "seam" (how far the next pass would start from frame 0, degrees) and "loop"."""
    st = dict(PARAMS, **{k: v for k, v in settings.items() if v is not None})
    hz, zeta, drag, hang, sub, passes = (st[k] for k in ("hz", "zeta", "drag", "hang", "sub", "passes"))
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    keep = set(keep)
    sim = [(b, p) for b, p in CHAIN if b in idx and p in idx and b not in keep]
    if not frames or not sim:
        return {}
    T, Q = arrays(frames)
    F = len(frames)
    RW, PW = worlds(bones, T, Q)
    if loop is None:
        loop = role in LOOP_ROLES or is_loop(bones, Q)
    loop = bool(loop) and F > 2
    length = _lengths(idx, bind)
    w2 = (2 * math.pi * hz) ** 2
    dt = 1.0 / (fps * sub)
    cdamp = 2 * zeta * math.sqrt(w2)       # damping of the swing relative to the parent (fraction of critical)
    shift = (PW[0][-1] - PW[0][0]) if loop else np.zeros(3)      # the root's travel, carried on from pass to pass
    shift = np.array([shift[0], 0.0, shift[2]])
    caps = collision_radii(bones, bind, [b for b, _p in sim], length) if collide else []
    bT = np.array([[bind[n][0] for n, _p in bones]], float)
    bQ = qnorm(np.array([[bind[n][1] for n, _p in bones]], float))
    bR, _bP = worlds(bones, bT, bQ)
    hang_dir = {b: qrot(bR[idx[b]][0], np.array([1.0, 0, 0])) for b, _p in sim}     # at bind, animroot upright
    ir = idx.get("root")
    inv_root = qinv(bR[ir][0]) if ir is not None else None

    def pose(f, u, k):
        """World (rot, pos) getter for the driving bones at frame f + u (0 <= u < 1) of pass k."""
        g = min(f + 1, F - 1)
        off = shift * k

        def get(i):
            return qslerp(RW[i][f], RW[i][g], u), PW[i][f] * (1 - u) + PW[i][g] * u + off
        return get

    state = {}       # bone -> [tip, previous tip, previous rest tip]
    out_q = {b: np.zeros((F, 4)) for b, _p in sim}

    def step(get, first=False, record=None):
        rot, pos = {}, {}
        yaw = _heading(get(ir)[0], inv_root) if (hang > 0 and ir is not None) else None
        for b, p in sim:
            if p in rot:
                prot, ppos = rot[p], pos[p]
            else:                                     # a driving bone (spine_2, or a cape bone the action keys)
                prot, ppos = get(idx[p])
            head = ppos + qrot(prot, np.asarray(bind[b][0], float))
            rrest = qmul(prot, bind[b][1])
            d0 = qrot(rrest, np.array([1.0, 0, 0]))
            dt_ = d0
            if yaw is not None:    # part of the way toward how it hangs on an upright soldier, in the pelvis's heading
                dt_ = d0 * (1 - hang) + qrot(yaw, hang_dir[b]) * hang
                dt_ = dt_ / max(np.linalg.norm(dt_), 1e-9)
            rest_tip = head + dt_ * length[b]
            if first or b not in state:
                x = rest_tip
                state[b] = [x, x.copy(), rest_tip]
            else:
                x, xp, rp = state[b]
                v = (x - xp) / dt
                vr = (rest_tip - rp) / dt
                # implicit (backward) Euler for spring + damping: stable for any step, converges as it shrinks
                v = (v + dt * (w2 * (rest_tip - x) + cdamp * vr + GRAVITY)) / (1 + dt * (cdamp + drag) + dt * dt * w2)
                x = x + v * dt
                x = head + (x - head) / max(np.linalg.norm(x - head), 1e-9) * length[b]
                if caps and b in COLLIDES:
                    back = qrot(get(0)[0], np.array([0, 0, -1.0]))     # the soldier's backward (animroot -z)
                    for _it in range(2):
                        for ia, ib, r in caps:
                            x = _clear_segment(head, x, get(ia)[1], get(ib)[1], r, back)
                x = head + (x - head) / max(np.linalg.norm(x - head), 1e-9) * length[b]
                state[b] = [x, state[b][0], rest_tip]
            dirn = (x - head) / max(np.linalg.norm(x - head), 1e-9)
            rw = qmul(qbetween(d0, dirn), rrest)
            rot[b], pos[b] = rw, head
            if record is not None:
                record[b] = qnorm(qmul(qinv(prot), rw))     # local to its parent
        return rot

    seam_q = {}
    if loop:
        step(pose(0, 0.0, 0), first=True)
        last = F - 1                                   # frame F-1 equals frame 0: each pass plays 0..F-2
        for k in range(passes):
            for f in range(last):
                for s in range(sub):
                    rec = {} if (k == passes - 1 and s == 0) else None
                    step(pose(f, s / sub, k), record=rec)
                    if rec is not None:
                        for b in rec:
                            out_q[b][f] = rec[b]
        rec = {}
        step(pose(0, 0.0, passes), record=rec)         # where the next pass would start
        for b, _p in sim:
            seam_q[b] = rec[b]
            out_q[b][F - 1] = out_q[b][0]
    else:
        step(pose(0, 0.0, 0), first=True)
        for _ in range(int(fps * sub)):                # one second settling on frame 0
            step(pose(0, 0.0, 0))
        for f in range(F):
            for s in range(sub):
                rec = {} if s == 0 else None
                step(pose(f, s / sub, 0), record=rec)
                if rec is not None:
                    for b in rec:
                        out_q[b][f] = rec[b]
    info = {"loop": loop, "swing": {}, "seam": 0.0}
    for b, _p in sim:
        i = idx[b]
        info["swing"][b] = round(float(qangle(out_q[b], np.asarray(bind[b][1], float)).max()), 1)
        if b in seam_q:
            info["seam"] = max(info["seam"], round(float(qangle(seam_q[b], out_q[b][0])), 2))
        for f in range(F):
            frames[f][i] = (frames[f][i][0], tuple(float(c) for c in out_q[b][f]))
    return info


def pad_follow(bones, frames, bind, keep=(), share=PAD_SHARE) -> dict:
    """Each shoulder pad turns with share (half) of its upper arm's fore/aft swing (the swing's part about the pad's
    own z axis, which is near vertical), as CA's clips do, so a raised or swung arm does not go through a rigid pad.
    frames changed in place; returns the largest turn per pad (degrees)."""
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    out = {}
    for pad, arm in PADS:
        if pad not in idx or arm not in idx or pad in keep:
            continue
        qpb = np.asarray(bind[pad][1], float)
        qab = np.asarray(bind[arm][1], float)
        best = 0.0
        for fr in frames:
            s = qmul(np.asarray(fr[idx[arm]][1], float), qinv(qab))     # the arm's swing, in the clavicle frame
            s = qmul(qmul(qinv(qpb), s), qpb)                           # ... in the pad's frame
            s = qnorm(s) * (1 if s[3] >= 0 else -1)
            ang = 2 * math.atan2(float(np.linalg.norm(s[:3])), float(s[3]))
            axis = s[:3] / max(float(np.linalg.norm(s[:3])), 1e-12)
            a = axis[2] * ang * share                                    # keep the part about local z
            fr[idx[pad]] = (fr[idx[pad]][0],
                            tuple(float(c) for c in qmul(qpb, [0, 0, math.sin(a / 2), math.cos(a / 2)])))
            best = max(best, abs(math.degrees(a)))
        out[pad] = round(best, 1)
    return out


def summary(cape: dict, pads: dict) -> str:
    """One line for the export report."""
    parts = []
    if cape.get("swing"):
        parts.append(f"cape swings up to {max(cape['swing'].values()):.0f} deg"
                     + (", loops cleanly" if cape.get("loop") else ""))
    if pads:
        parts.append(f"shoulder pads follow the arms (up to {max(pads.values()):.0f} deg)")
    return "; ".join(parts)
