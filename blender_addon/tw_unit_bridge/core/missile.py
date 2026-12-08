"""Bows, slings and javelins (roadmap D6, part P1): when a fire clip lets go of its projectile, for the unit editor.

Added 8 Dec 2026 by a separate AI (Claude, builder "missile"), not the add-on's original author. Design:
docs/designs/d6-missile-units.md (approved by the user) and docs/designs/missile.md.

The game launches the arrow, stone or javelin at the fire clip's FIRE_POS moment, from FIRE_POS's place, and hides
the one in the hand then. The unit editor copies the replaced CA clip's timing file and fits it to your clip around
its release, so the export writes into clips.json:
  release       seconds into the clip (a pose marker named RELEASE wins, else the guess below)
  release_how   'marked' or 'guessed'
  missile       bow, sling or javelin (from the clip's name, else the weapon set it was baked with, else bow)
  release_hand  the launch hand: the bow hand (hand_left) for bows, the throwing hand (hand_right) otherwise
  release_point that hand's place against the soldier's root at the release (game axes, metres)
The guess, measured on CA's clips (prototype /home/claude/agents/d6/proto.py): the middle of the step where the right
hand moves fastest against the root lands 0.03 to 0.07 s from CA's FIRE_POS, just after it for bows (the string hand
flies back) and just before it for throws; nudged by PEAK_TO_RELEASE it is within 0.02 s on 4 CA clips.
"""
from __future__ import annotations

from pathlib import Path

RELEASE_MARKER = "RELEASE"
FPS = 20
PEAK_TO_RELEASE = {"bow": -0.05, "sling": 0.04, "javelin": 0.06}
LAUNCH_HAND = {"bow": "hand_left", "sling": "hand_right", "javelin": "hand_right"}
ROLES = ("fire", "aim")
STILL_MPS = 0.5          # a fire or aim clip whose root travels faster than this walks: no role (moving fire is P3)
# words in a clip's name; the first that matches wins (a 'spear' throw is a javelin)
KIND_WORDS = (("sling", ("sling",)), ("bow", ("bow", "arrow", "archer")),
              ("javelin", ("javelin", "jav", "spear", "throw", "stick", "pilum")))
CLIP_KEYS = ("release", "release_how", "missile", "release_hand", "release_point")
WHAT = {"bow": "the arrow", "sling": "the stone", "javelin": "the javelin"}


def markers(action) -> list:
    """Pose markers named RELEASE (or RELEASE.001 ...), in time order: [(frame, name)]."""
    return sorted((m.frame, m.name) for m in getattr(action, "pose_markers", [])
                  if m.name.strip().upper().startswith(RELEASE_MARKER))


def set_missile(profile: dict, set_key: str) -> str:
    """The weapon set's missile ('bow', 'javelin') or ''."""
    try:
        return (profile.get("weapon_sets", {}).get(set_key or "", {}) or {}).get("missile", "")
    except AttributeError:
        return ""


def kind_of(name: str, set_key: str = "", profile: dict | None = None) -> str:
    """bow, sling or javelin: the clip's name first, then the weapon set it was baked with, then bow."""
    n = name.lower()
    for kind, words in KIND_WORDS:
        if any(w in n for w in words):
            return kind
    if set_key:
        if profile is None:
            from . import profile_loader
            profile = profile_loader.load_skeleton_profile("")
        got = set_missile(profile, set_key)
        if got:
            return got
    return "bow"


def _hand_track(bones, frames, hand):
    from .anim_export import _weapon_track      # the bone against the soldier's root, every frame (game axes)
    return _weapon_track(bones, frames, hand)


def guess_release(bones, frames, kind: str) -> float | None:
    """Seconds: the middle of the step where the right hand moves fastest against the root, plus the weapon's nudge,
    kept a frame inside the clip. None without hands or with under 3 frames."""
    names = {n for n, _p in bones}
    if not {"animroot", "hand_right"} <= names or len(frames) < 3:
        return None
    rel = _hand_track(bones, frames, "hand_right")
    step = max(range(len(rel) - 1), key=lambda i: (rel[i + 1] - rel[i]).length)
    t = (step + 0.5) / FPS + PEAK_TO_RELEASE.get(kind, 0.0)
    return min(max(t, 1.0 / FPS), (len(frames) - 2) / FPS)


def release_info(action, bones, frames, frame_start: int, name: str, set_key: str = "", profile=None) -> dict:
    """The clips.json keys of a fire or aim clip (CLIP_KEYS); {} when there is no release (an aim loop has none
    unless marked)."""
    kind = kind_of(name, set_key, profile)
    marks = markers(action)
    if marks:
        t = max(0.0, min((len(frames) - 1) / FPS, (marks[0][0] - frame_start) / FPS))
        how = "marked"
    else:
        t = guess_release(bones, frames, kind)
        how = "guessed"
    if t is None:
        return {"missile": kind}
    hand = LAUNCH_HAND[kind]
    out = {"release": t, "release_how": how, "missile": kind}
    if hand in {n for n, _p in bones} and "animroot" in {n for n, _p in bones}:
        rel = _hand_track(bones, frames, hand)
        x = t * FPS
        i = min(int(x), len(rel) - 2)
        u = x - i
        p = rel[i].lerp(rel[i + 1], u)
        out.update(release_hand=hand, release_point=[float(p.x), float(p.y), float(p.z)])
    return out


def for_export(action, bones, frames, role: str, out_path) -> dict:
    """What export_action adds for a fire clip (role 'fire', or a RELEASE marker on any clip); {} otherwise."""
    if role not in ("fire", MOVING_FIRE) and not markers(action):   # moving fire: round 5 (separate AI, missile3)
        return {}
    return release_info(action, bones, frames, int(round(action.frame_range[0])), Path(out_path).stem,
                        action.get("tw_weapon_set", "") if hasattr(action, "get") else "")


def clip_entry(info: dict) -> dict:
    """The keys write_clips_list copies into clips.json (rounded)."""
    out = {}
    for k in CLIP_KEYS:
        if k in info:
            v = info[k]
            out[k] = round(v, 3) if isinstance(v, float) else [round(x, 5) for x in v] if isinstance(v, list) else v
    return out


def describe(info: dict) -> str:
    """'; the arrow leaves at 0.42 s (guessed)' for the export's report, or ''."""
    if "release" not in info:
        return ""
    return f"; {WHAT.get(info.get('missile'), 'the shot')} leaves at {info['release']:.2f} s ({info['release_how']})"


# ---------------------------------------------------------------- round 3 (separate AI, "missile2"): the clip checks
# Added 8 Dec 2026 by a separate AI (Claude, builder "missile2"), not the add-on's original author. Design:
# docs/designs/missile2.md. The fire-loop and shot-line checks (core/clip_checks.missile) go into clips.json's
# "checks" as "missile"; a bow clip whose shot is more than clip_checks.SHOT_DEG off forward is turned to shoot
# forward when Face the Shot Forward is on (the default), and clips.json records "turned_deg".

def face_forward_on(context) -> bool:
    props = getattr(getattr(context, "scene", None), "tw_bridge", None)
    return bool(getattr(props, "missile_face_forward", True))


def check_and_face(context, action, bones, frames, role, out_path, info) -> None:
    """For a fire or aim clip: measure the loop and the shot line into info['checks']['missile'], and turn a bow clip
    that shoots sideways (frames changed in place, the release recomputed). Never raises."""
    from . import clip_checks
    if role not in SHOT_ROLES:   # round 5 (separate AI, missile3): a moving fire is checked as a fire
        return
    role = check_role(role)
    try:
        kind = info.get("missile") or kind_of(Path(out_path).stem, action.get("tw_weapon_set", "") if hasattr(action, "get") else "")
        got = clip_checks.missile(bones, frames, role, kind, info.get("release"))
        shot = got.get("shot") or {}
        if shot.get("off") and kind == "bow" and face_forward_on(context):
            clip_checks.turn_about_up(bones, frames, -shot["deg"])
            info["turned_deg"] = round(-shot["deg"], 1)
            if "release" in info:
                info.update(for_export(action, bones, frames, role, out_path))
            got = clip_checks.missile(bones, frames, role, kind, info.get("release"))
        if got:
            info.setdefault("checks", {})
            if not isinstance(info["checks"], dict):
                info["checks"] = {}
            info["checks"]["missile"] = got
    except Exception:          # a check must never fail an export
        return


HAND_WORDS = {"hand_left": "left hand", "hand_right": "right hand"}


def check_notes(entry: dict) -> list[str]:
    """Plain warnings for a clips.json entry (the batch report and the unit editor use the same words)."""
    m = (entry.get("checks") or {}).get("missile") or {}
    name, out = entry.get("name") or entry.get("file", "the clip"), []
    loop, shot = m.get("loop") or {}, m.get("shot") or {}
    if loop.get("off"):
        out.append(f"{name}: the {HAND_WORDS.get(loop.get('hand'), 'hand')} ends {loop['gap_cm']:.0f} cm from where it "
                   "starts, so it jumps each time the shot loops; trim the clip to start and end in the same pose "
                   "(full draw for a bow)")
    if entry.get("turned_deg"):
        out.append(f"{name}: turned {abs(entry['turned_deg']):.0f} degrees to shoot forward (Face the Shot Forward)")
    elif shot.get("off"):
        out.append(f"{name}: the shot goes {abs(shot['deg']):.0f} degrees to the {'right' if shot['deg'] > 0 else 'left'} "
                   "of forward, but the game launches it straight ahead; "
                   + ("turn on Face the Shot Forward and export it again" if shot.get("kind", "bow") == "bow"
                      else "turn the soldier in Blender so the throw goes forward, and export it again"))
    return out


# ---------------------------------------------------------------- round 5 (separate AI, "missile3"): D6 part P3
# Added 8 Dec 2026 by a separate AI (Claude, builder "missile3"), not the add-on's original author. Design:
# docs/designs/missile3.md. Three more roles for the unit editor's Use my clips:
#   moving fire  fire while moving (slot 1898): a fire clip whose root walks forward faster than STILL_MPS, or one
#                named like it. CA's own moving fire clips stay in place with frozen legs (the game lays their upper
#                body over the walk), so the unit editor holds the root of yours in place there.
#   aim start    into the shooting stance (1801, 1804, 1808)
#   aim end      out of it (1802, 1803, 1807)
# NAME_ROLES go into anim_export.ROLES before 'fire' and 'aim' (an 'aim_start' clip is not an aim loop).
MOVING_FIRE, AIM_START, AIM_END = "moving fire", "aim start", "aim end"


def _both(*words):
    """Each word as written and with spaces for underscores (clip stems are written with underscores)."""
    return tuple(dict.fromkeys(x for w in words for x in (w, w.replace("_", " "))))


NAME_ROLES = (
    (MOVING_FIRE, _both("moving_fire", "fire_moving", "moving_shoot", "shoot_moving", "moving_throw", "throw_moving",
                        "walking_shoot", "walking_fire", "walk_shoot", "walk_and_shoot", "fire_while_moving",
                        "shoot_while_walking")),
    (AIM_START, _both("aim_start", "start_aim", "aim_begin", "begin_aim", "stand_to_aim", "idle_to_aim",
                      "to_shoot_stand", "equip_bow", "ready_bow", "raise_bow")),
    (AIM_END, _both("aim_end", "end_aim", "aim_stop", "stop_aim", "aim_to_stand", "aim_to_idle", "shoot_stand_to",
                    "disarm_bow", "lower_bow", "put_away_bow")),
)
SHOT_ROLES = ("fire", "aim", MOVING_FIRE)       # clips that get the release, loop and shot-line checks


def check_role(role: str) -> str:
    """The role the release guess and clip_checks.missile see: a moving fire is a fire."""
    return "fire" if role == MOVING_FIRE else role


def travel_role(role: str, info: dict) -> str:
    """The clips.json role once the clip's travel is known: a fire clip whose root walks forward faster than STILL_MPS
    fires while moving; any other fire or aim clip that travels gets no role (it is not the unit's standing aim or
    fire). Other roles, and a clip already named moving fire, stay."""
    if role in ROLES and info.get("speed", 0.0) > STILL_MPS:
        return MOVING_FIRE if role == "fire" and info.get("direction") == "forward" else ""
    return role
