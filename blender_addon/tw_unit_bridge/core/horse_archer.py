"""Horse archers and javelin riders: a fire clip exported with Who moves = Rider (round 8).

Written 8 Dec 2026 by a separate AI (Claude, builder "horsearcher"), not the add-on's original author. Design:
docs/designs/horsearcher.md. Untested in game.

A rider's clip is seated at export (core/rider.py: the hips in the saddle, the legs in the stirrups, no travel). For a
fire clip two things must happen on the clip as you made it, before it is seated:
  * the release: a RELEASE marker keeps its time; without one the guess (core/missile.guess_release, the right hand's
    fastest move against the root) is made on your standing clip, not on the seated one, whose root no longer moves
    with your hips;
  * Face the Shot Forward: a bow shot that goes sideways is turned about the up axis. Turned after seating it would
    turn the seat with it (the rider sideways on the horse); turned before, the seat stays square and your upper body
    keeps the turn.
After seating, the release is put back, the launch hand's place is measured on the seated clip (what the unit editor
reads) and the loop and shot-line checks are measured on it (without turning anything).
The unit editor (phar_scan/unit_horsearcher.py) then turns the shot at the waist to CA's four directions.
"""
from __future__ import annotations

from . import missile

KEEP = ("release", "release_how", "missile", "turned_deg")


def rider_role(role: str, info: dict) -> str:
    """A rider's clip role: an aim clip ('Standing Draw Arrow', 'draw bow') is a whole shot from the saddle, so it is
    a fire clip (CA's rider has no aim loop: his shoot-ready is a seated stand, and each of his fire clips nocks, draws
    and looses). info['role'] says so for clips.json. Other roles stay."""
    if role == "aim":
        info["role"] = "fire"
        info["rider_shot_from"] = "aim"
        return "fire"
    return role


def before_seat(context, action, bones, frames, role, out_path) -> dict:
    """For a fire, moving fire or aim clip (or one with a RELEASE marker) about to be seated: the release worked out
    and the shot faced forward on the clip as made (frames turned in place when Face the Shot Forward turns it).
    Returns what after_seat puts back ({} for any other clip). Never raises."""
    try:
        if role not in missile.SHOT_ROLES and not missile.markers(action):
            return {}
        info = dict(missile.for_export(action, bones, frames, role, out_path))
        missile.check_and_face(context, action, bones, frames, role, out_path, info)
        out = {k: info[k] for k in KEEP if k in info}
        out["role"] = role
        return out
    except Exception:          # the export goes on as for any rider clip
        return {}


def after_seat(info: dict, pre: dict, bones, frames) -> None:
    """Put the release worked out before seating back into info, with the launch hand's place and the loop and
    shot-line checks measured on the seated clip."""
    from . import clip_checks
    if not pre:
        return
    for k in KEEP:
        if k in pre:
            info[k] = pre[k]
    info["release_through_seat"] = True
    t = info.get("release")
    kind = info.get("missile") or "bow"
    hand = missile.LAUNCH_HAND.get(kind, "hand_right")
    names = {n for n, _p in bones}
    try:
        if t is not None and {hand, "animroot"} <= names and len(frames) > 1:
            rel = missile._hand_track(bones, frames, hand)
            x = t * missile.FPS
            i = min(int(x), len(rel) - 2)
            p = rel[i].lerp(rel[i + 1], x - i)
            info.update(release_hand=hand, release_point=[float(p.x), float(p.y), float(p.z)])
        got = clip_checks.missile(bones, frames, missile.check_role(pre.get("role", "fire")), kind, t)
        if got:
            if not isinstance(info.get("checks"), dict):
                info["checks"] = {}
            info["checks"]["missile"] = got
    except Exception:          # a check must never fail an export
        return


def describe(info: dict) -> str:
    """'; the release kept through seating' for the export's report, or ''."""
    out = "; the release kept through seating" if info.get("release_through_seat") and "release" in info else ""
    if info.get("rider_shot_from") == "aim":
        out += "; a draw clip on a rider is a whole shot from the saddle (role fire)"
    return out

