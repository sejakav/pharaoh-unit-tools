"""Rider clips (roadmap D10 P2b): "Clip is for: Rider (sits on a horse)" in the Animation panel.

Written 8 Dec 2026 by a separate AI (Claude, builder "cavalry"), not by this add-on's author. Design:
docs/designs/cavalry.md. Untested in game.

A rider's clip in Pharaoh sits in the saddle and moves with the horse: CA's rider clips (7 horse01 clips measured)
carry the horse's path in the animroot and hold the hips 1.49-1.72 m up with the legs in the stirrups. The unit
editor seats every clip put in a rider action on the CA clip it replaces (the horse's path and length, CA's hips and
legs, phar_scan/unit_rider.py). This module does the same here with ONE fixed seat, so a rider clip already looks
seated in Blender, in previews and on its own: no travel (animroot at the origin), the hips and legs in SEAT, your
upper body upright as you made it, your weapon bones kept where they were against the hand (or body part) holding
them. clips.json marks it "seat": "rider".

SEAT: the average pose of CA's hu1_hr1_sps_rider1_walk_01 (rider walk, 1.30 s) over its 27 frames, as numbers:
the hips' local translation and rotation under the animroot, and the local rotations of the legs and kilt.
"""
import numpy as np

SEAT_HIPS = ((0.0, 1.6577, 0.0), (0.4989, 0.507, 0.5028, 0.4911))
SEAT_ROT = {   # local rotation (x, y, z, w) in the game's axes
    "upperleg_left": (-0.2191, 0.1811, 0.9005, 0.3292), "upperleg_right": (0.1874, -0.2211, 0.8902, 0.3515),
    "lowerleg_left": (-0.1993, -0.0362, 0.5902, 0.7814), "lowerleg_right": (0.1837, 0.0219, 0.5735, 0.7981),
    "foot_left": (0.0003, -0.0059, -0.0467, 0.9989), "foot_right": (-0.0002, 0.0007, -0.0049, 1.0),
    "toe_left_0": (0.0, 0.0, -0.7071, 0.7071), "toe_right_0": (0.0, 0.0, -0.7071, 0.7071),
    "skirt_back_0": (-0.2431, 0.97, 0.0015, -0.0071), "skirt_back_1": (0.0, -0.001, -0.0441, 0.999),
    "skirt_back_2": (0.0, 0.0049, 0.0409, 0.9992), "skirt_front_left_0": (-0.002, -0.0285, 0.0852, 0.996),
    "skirt_front_left_1": (0.0, 0.0095, 0.161, 0.9869), "skirt_front_right_0": (0.0003, 0.004, 0.1066, 0.9943),
    "skirt_front_right_1": (-0.0001, -0.0213, 0.1847, 0.9826)}
ANCHORS = ("hand_right", "hand_left", "lowerarm_left", "lowerarm_right", "spine_2", "root")
KINDS = (("FOOT", "Foot soldier", "The clip is written as made: a foot soldier walking, running and fighting"),
         ("RIDER", "Rider (sits on a horse)",
          "For a horsemen unit: written seated (hips in the saddle, legs in the stirrups, no travel), your upper body "
          "as made. The unit editor then puts it on the horse's path of the CA rider clip it replaces"))


def _n(q):
    q = np.asarray(q, float)
    return q / max(np.linalg.norm(q), 1e-12)


def _mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz])


def _inv(q):
    return np.array([-q[0], -q[1], -q[2], q[3]])


def _rot(q, v):
    u, w = np.asarray(q[:3]), q[3]
    t = 2 * np.cross(u, v)
    return np.asarray(v, float) + w * t + np.cross(u, t)


def _under_animroot(bones, fr, name):
    """(position, rotation) of a bone relative to the animroot in one frame."""
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    chain, i = [], idx[name]
    while i > 0:
        chain.append(i)
        i = bones[i][1]
    P, R = np.zeros(3), np.array([0.0, 0.0, 0.0, 1.0])
    for i in reversed(chain):
        P, R = P + _rot(R, fr[i][0]), _n(_mul(R, fr[i][1]))
    return P, R


def seat_frames(bones, frames, weapon=None) -> dict:
    """Seat a clip in place (frames: per frame a list of ((x, y, z), (x, y, z, w)) per bone, game axes, changed in
    place). weapon: clips.json's 'weapon' ({'bones': {be_prop_N: hand}}), for which hand holds what.
    Returns {'seat': 'rider', 'seat_hips_m', 'props': {prop: anchor}}."""
    names = [n for n, _p in bones]
    if not frames or names[0] != "animroot" or "root" not in names:
        raise ValueError("the clip has no animroot and hips (root) bones to seat")
    r = names.index("root")
    held = dict((weapon or {}).get("bones") or {})
    props = [i for i, (n, p) in enumerate(bones) if n.startswith("be_prop_") and p == 0]
    anchors = {}
    for i in props:   # which body part holds each weapon bone (the clip's first frame)
        a = held.get(names[i])
        if a not in names:
            best = min(((float(np.linalg.norm(_under_animroot(bones, frames[0], c)[0] - np.asarray(frames[0][i][0]))), c)
                        for c in ANCHORS if c in names), default=(0.0, "root"))
            a = best[1]
        anchors[names[i]] = a
    seat_q = _n(SEAT_HIPS[1])
    for fr in frames:
        before = {a: _under_animroot(bones, fr, a) for a in set(anchors.values())}
        rel = {}
        for i in props:
            P, R = before[anchors[names[i]]]
            rel[i] = (_rot(_inv(R), np.asarray(fr[i][0]) - P), _n(_mul(_inv(R), fr[i][1])))
        turn = _n(_mul(_inv(seat_q), fr[r][1]))   # your hips -> the seat's: the upper body keeps its lean
        for i, (n, p) in enumerate(bones):
            if p == r and n not in SEAT_ROT:
                fr[i] = (tuple(_rot(turn, fr[i][0])), tuple(_n(_mul(turn, fr[i][1]))))
        fr[0] = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
        fr[r] = (SEAT_HIPS[0], tuple(seat_q))
        for i, n in enumerate(names):
            if n in SEAT_ROT:
                fr[i] = (fr[i][0], SEAT_ROT[n])
        for i in props:
            P, R = _under_animroot(bones, fr, anchors[names[i]])
            fr[i] = (tuple(P + _rot(R, rel[i][0])), tuple(_n(_mul(R, rel[i][1]))))
    return {"seat": "rider", "seat_hips_m": SEAT_HIPS[0][1], "props": anchors}
