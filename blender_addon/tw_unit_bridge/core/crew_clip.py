"""Chariot crew clips (roadmap D10, part P1): a crewman stands still on a moving floor.

Added 8 Dec 2026 by a separate AI (Claude, builder "chariot2"), not the add-on's original author. Design:
docs/designs/d10-chariots-and-mounts.md, "Build notes, round 5".

What was measured: CA's crew clips (hu1_wm_chariot01_bow2_stand_01 and the sandstorm stand) have animroot at the
origin with no rotation in all 105 frames; the hips ('root' bone) are 0.905-0.918 m up, like a foot soldier's. The
game glues the crewman to the chariot's crew bone (battle_personalities.rider_attachment_point), so any travel in the
clip would walk him off the chariot.

pin() makes a clip like that: the root's facing in the first frame and its height are put into every bone hung on
animroot (the body and the weapon bones), the root's travel along the ground and any turning after the first frame are
dropped, and animroot is left at the origin with no rotation in every frame. The pose itself is not changed.
"""
from __future__ import annotations

import math

BODIES = (("FOOT", "Foot soldier", "Clips for a soldier on foot: walks and runs travel, as before"),
          ("CHARIOT", "Chariot crew (stands on the chariot)",
           "Clips for a chariot's crewman: the root stays on the chariot (no travel, no turning), as CA's crew clips"),
          # coordinator (separate AI), merging chariot2 + cavalry: one "Who moves" choice for both
          ("RIDER", "Rider (sits on a horse)",
           "For a horsemen unit: written seated (hips in the saddle, legs in the stirrups, no travel), your upper body "
           "as made. The unit editor then puts it on the horse's path of the CA rider clip it replaces"),
          # D10 P3 P1 (separate AI, builder "horseanim"): the horse's own clip, on the horse rig (core/horse_clip.py)
          ("HORSE", "Horse, ox or camel (on its rig)",   # round 9 (separate AI, beastclips): label only, value kept
           "The animal's own clip, on Add Pharaoh Horse / Ox / Camel Rig's rig: an imported CA clip keeps CA's length and "
           "path (riders and chariots stay in step); the unit editor's Horse / Ox / Camel clips put it in its actions"))


def rider_on(props) -> bool:
    """The scene's Who moves choice is Rider (cavalry, core/rider.py)."""
    return getattr(props, "clip_body", "FOOT") == "RIDER"


def attached_on(context) -> bool:
    """The scene's Who moves choice is Chariot crew."""
    props = getattr(getattr(context, "scene", None), "tw_bridge", None)
    return getattr(props, "clip_body", "FOOT") == "CHARIOT"


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def _qrot(q, v):
    x, y, z, w = q
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return (v[0] + w * tx + y * tz - z * ty, v[1] + w * ty + z * tx - x * tz, v[2] + w * tz + x * ty - y * tx)


def _yaw_deg(q) -> float:
    """The turn about the game's up axis (y) of a rotation (x, y, z, w): where it takes forward (+z)."""
    f = _qrot(q, (0.0, 0.0, 1.0))
    return math.degrees(math.atan2(f[0], f[2]))


def _world_y(bones, fr, name):
    """Height of a bone in one frame (game axes, y up)."""
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    if name not in idx:
        return None
    chain, i = [], idx[name]
    while i >= 0:
        chain.append(i)
        i = bones[i][1]
    t, q = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)
    for i in reversed(chain):
        lt, lq = fr[i]
        r = _qrot(q, lt)
        t, q = (t[0] + r[0], t[1] + r[1], t[2] + r[2]), _qmul(q, lq)
    return t[1]


def pin(bones, frames) -> dict:
    """Pin the clip's root to the chariot, in place (frames: [[(t xyz, q xyzw) per bone]], game axes). Returns
    {travel_removed_m, turn_removed_deg, hips_m: [lowest, highest]} for clips.json and the report."""
    root = next((i for i, (n, _p) in enumerate(bones) if n == "animroot"), None)
    if root is None or not frames:
        return {}
    kids = [i for i, (_n, p) in enumerate(bones) if p == root]
    (x0, _y0, z0), q0 = frames[0][root]
    yaw0 = _yaw_deg(q0)
    a = math.radians(yaw0) / 2.0
    face = (0.0, math.sin(a), 0.0, math.cos(a))      # the first frame's facing, about up only
    travel = turn = 0.0
    for fr in frames:
        (x, y, z), q = fr[root]
        travel = max(travel, math.hypot(x - x0, z - z0), math.hypot(x, z))
        d = (_yaw_deg(q) - yaw0 + 180.0) % 360.0 - 180.0
        turn = max(turn, abs(d))
        for i in kids:
            t, qk = fr[i]
            r = _qrot(face, t)
            fr[i] = ((r[0], r[1] + y, r[2]), _qmul(face, qk))
        fr[root] = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
    hips = [h for h in (_world_y(bones, fr, "root") for fr in frames) if h is not None]
    return {"travel_removed_m": round(travel, 3), "turn_removed_deg": round(turn, 1),
            "hips_m": [round(min(hips), 3), round(max(hips), 3)] if hips else []}


def describe(info: dict) -> str:
    """'; chariot crew: 1.20 m of travel taken off, hips 0.93 m' for the export's report, or ''."""
    a = info.get("attached")
    if not isinstance(a, dict):
        return ""
    bits = []
    if a.get("travel_removed_m", 0) > 0.01:
        bits.append(f"{a['travel_removed_m']:.2f} m of travel taken off")
    if a.get("turn_removed_deg", 0) > 1:
        bits.append(f"a {a['turn_removed_deg']:.0f} degree turn taken off")
    if a.get("hips_m"):
        bits.append(f"hips {sum(a['hips_m']) / 2:.2f} m up")
    return "; chariot crew (stays on the chariot" + (": " + ", ".join(bits) if bits else "") + ")"
