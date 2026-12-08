"""Game frame rates and weapon-bone (be_prop_*) rules per weapon set.

Added by a separate AI (v0.5.2), not the add-on's original author.

CA's clips hold each weapon bone at a fixed spot in a hand bone's frame (measured to within 0.15 cm over every
frame), but that spot is about 1.3 m away from where the skeleton's rest pose puts the weapon bone. So "keep the
rest offset" leaves the weapon at the feet; the measured grip puts it in the hand.

Grips are stored in the game's own .anim axes. AssetEditor's glTF, as Blender imports it, is the game skeleton
mirrored on X, for the armature and for every bone's own axes alike, so a grip G becomes M @ G @ M in Blender
(M = mirror X). Before trusting that, each grip's 'rest' relation (hand -> weapon bone in the skeleton's rest pose)
is compared with the rig in Blender; on a mismatch the bone falls back to the rest offset, with a note.
"""

from __future__ import annotations

import math

from mathutils import Matrix, Quaternion, Vector

GAMES = {
    "PHARAOH": ("Pharaoh / Dynasties", 20),
    "WH3": ("Warhammer III", 30),
}
DEFAULT_SET = {"PHARAOH": "pharaoh_mixamo_shield", "WH3": "wh3_two_handed"}
MIRROR_X = Matrix.Diagonal((-1.0, 1.0, 1.0, 1.0))
REST_TOL_CM, REST_TOL_DEG = 2.0, 3.0


def game_fps(game: str) -> int:
    return GAMES.get(game, GAMES["WH3"])[1]


def _matrix(d: dict) -> Matrix:
    x, y, z, w = d["q_xyzw"]
    return Matrix.Translation(Vector(d["t"])) @ Quaternion((w, x, y, z)).normalized().to_matrix().to_4x4()


def game_to_blender(m: Matrix) -> Matrix:
    """A bone-local transform in .anim axes -> the same transform in AssetEditor-glTF bone axes in Blender."""
    return MIRROR_X @ m @ MIRROR_X


def difference(a: Matrix, b: Matrix) -> tuple[float, float]:
    """(cm, degrees) between two transforms."""
    cm = (a.translation - b.translation).length * 100.0
    ang = a.to_quaternion().rotation_difference(b.to_quaternion()).angle
    return cm, math.degrees(min(ang, 2.0 * math.pi - ang))


def get_set(profile: dict, set_key: str) -> dict:
    sets = profile.get("weapon_sets")
    if not sets:  # a custom map from before v0.5.2: its prop_follow / prop_bone_candidates keep working
        return {"label": "From the bone map", "slots": {k: (v[0] if v else "") for k, v in profile.get("prop_bone_candidates", {}).items()},
                "follow": {p: {"hand": h} for p, h in profile.get("prop_follow", {}).items()}}
    if not set_key:  # callers from before v0.5.2
        set_key = "rest_offset" if "rest_offset" in sets else next(iter(sets))
    if set_key not in sets:
        raise ValueError(f"The bone map has no weapon set '{set_key}' (it has: {', '.join(sorted(sets))}).")
    return sets[set_key]


def slot_bone(profile: dict, set_key: str, slot: str) -> str:
    return get_set(profile, set_key).get("slots", {}).get(slot, "")


def resolve(profile: dict, set_key: str, arm, driven: set[str] = frozenset()) -> tuple[dict[str, tuple[str, Matrix]], list[str]]:
    """Weapon bone -> (hand bone, its transform in the hand's frame, Blender axes); plus notes for the user.

    Bones missing from the rig, or driven directly by the bone map, are left out.
    """
    bones = arm.data.bones
    follow: dict[str, tuple[str, Matrix]] = {}
    notes: list[str] = []
    for prop, rule in get_set(profile, set_key).get("follow", {}).items():
        hand = rule.get("hand", "")
        if prop not in bones or hand not in bones or prop in driven:
            continue
        rest_rel = bones[hand].matrix_local.inverted() @ bones[prop].matrix_local
        local = rest_rel
        if "grip" in rule:
            if "rest" in rule:
                cm, deg = difference(rest_rel, game_to_blender(_matrix(rule["rest"])))
                if cm > REST_TOL_CM or deg > REST_TOL_DEG:
                    notes.append(f"{prop}: this rig's rest pose differs from the skeleton the grip was measured on "
                                 f"({cm:.1f} cm, {deg:.1f} deg), so it keeps its rest offset instead")
                    follow[prop] = (hand, local)
                    continue
            local = game_to_blender(_matrix(rule["grip"]))
        if rule.get("forearm_shield"):
            local = forearm_shield(bones, hand, local, rule["forearm_shield"])
        follow[prop] = (hand, local)
    return follow, notes


def forearm_shield(bones, hand: str, grip: Matrix, rule: dict) -> Matrix:
    """v0.6.0 (added by a separate AI). Mixamo's sword-and-shield clips hold the shield strapped along the back of the
    forearm, fist upright; CA's clips grip it with the knuckles pointing through it. Same bone, other hold: the shield
    is laid flat against the forearm, its face outward from the back of the hand, 'clearance_cm' out from the bones
    (the arm's own thickness), keeping CA's choice of which edge is up."""
    hb = bones[hand]
    to_hand = hb.matrix_local.inverted()
    fore = (to_hand.to_3x3() @ (hb.head_local - hb.parent.head_local)).normalized()
    kids = {c.name: c for c in hb.children}
    first, last = (kids.get(n) for n in rule.get("knuckles", ("finger_index_left_0", "finger_ring_left_0")))
    if first is None or last is None:
        knuck = fore.orthogonal().normalized()
    else:
        knuck = to_hand.to_3x3() @ (first.head_local - last.head_local)
        knuck = (knuck - fore * knuck.dot(fore)).normalized()
    back = fore.cross(knuck).normalized() * rule.get("back_sign", 1.0)   # out of the back of the hand
    rot = grip.to_3x3()
    axes = [rot.col[i].normalized() for i in range(3)]
    face = rule.get("face_axis", 2)     # the weapon bone's axis through the shield (z for CA's shields)
    along = max((i for i in range(3) if i != face), key=lambda i: abs(axes[i].dot(fore)))
    new = [None, None, None]
    new[face] = back * (1.0 if axes[face].dot(back) >= 0 else -1.0) * rule.get("face_sign", 1.0)
    new[along] = fore * (1.0 if axes[along].dot(fore) >= 0 else -1.0)
    third = 3 - face - along
    new[third] = new[(third + 1) % 3].cross(new[(third + 2) % 3])
    m = Matrix((new[0], new[1], new[2])).transposed().to_4x4()
    m.translation = (new[face] * rule.get("clearance_cm", 4.0) + fore * rule.get("along_cm", 0.0)
                     + new[third] * rule.get("slide_cm", 0.0)) / 100.0
    return m


def grip_relocation(arm, prop: str, hand: str, grip_local: Matrix) -> Matrix:
    """Armature-space transform that moves something held in the hand (as posed now) to where CA keeps weapon
    meshes: at the weapon bone's rest spot, so the grip carries it into the hand when animated."""
    hand_now = arm.pose.bones[hand].matrix
    return arm.data.bones[prop].matrix_local @ grip_local.inverted() @ hand_now.inverted()


# ------------------------------------------------------------------------------------------------------------------
# v0.7 (D1, added by a separate AI): holds that change during a clip. A two-handed weapon is aimed through both fists
# every frame; a spear held overhand in the blow is turned so its tip points at the blow. Measured on CA's clips: every
# CA melee grip runs the shaft through the same point of the fist ('fist', hand frame, game axes); grips differ only
# by where along the shaft the mesh origin sits (the 'slide') and a little tilt. In CA's two-handed clips the shaft
# passes within 1 to 2.8 cm of both fists in every frame, while a grip fixed in the right hand misses the left fist by
# 12 to 31 cm. See docs/designs/d1-weapon-grips.md.

GAME_X = Vector((-1.0, 0.0, 0.0))     # the weapon's +X (tip or head) in game axes, as seen in Blender's bone axes
HOLD_CM = 20.0                         # left fist further than this from the right-hand shaft (median): one-handed clip
BACKWARD_FWD, BACKWARD_UP = -0.3, 0.3  # a spear tip pointing back: forward part below -0.3 and up part below 0.3


def _mirror_point(p) -> Vector:
    """A point in a bone's frame, game axes -> Blender bone axes (mirror X)."""
    return Vector((-p[0], p[1], p[2]))


def hold_rules(profile: dict, set_key: str, follow: dict) -> dict:
    """Weapon bone -> its per-clip hold rule in Blender bone axes, for the bones `resolve` put at their measured grip
    and whose set has a 'two_hand' or 'tip_flip' rule. Bones that fell back to their rest offset get no rule."""
    rules: dict[str, dict] = {}
    for prop, rule in get_set(profile, set_key).get("follow", {}).items():
        if prop not in follow or "grip" not in rule or not (rule.get("two_hand") or rule.get("tip_flip")):
            continue
        hand, local = follow[prop]
        G = _matrix(rule["grip"])
        if difference(local, game_to_blender(G))[0] > 0.01:   # the rig's rest pose did not match: no measured grip
            continue
        th = rule.get("two_hand") or {}
        fist = Vector(th.get("fist", G.translation))
        f_p = G.inverted() @ fist                                      # the fist in the weapon's own frame
        flip = Matrix.Translation(f_p) @ Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Translation(-f_p)
        r = {"hand": hand, "base": local, "flipped": game_to_blender(G @ flip), "fist": _mirror_point(fist),
             "tip_flip": bool(rule.get("tip_flip"))}
        if th:
            # held the other way round (tip or head beyond the right fist instead of the left, or the reverse): the
            # right fist takes the place along the shaft CA's left fist has
            shift = f_p.x - th.get("other_slide", f_p.x)
            r["two_hand"] = {
                "other": th.get("other", "hand_left"), "other_fist": _mirror_point(th.get("other_fist", fist)),
                "reversed": game_to_blender(G @ flip @ Matrix.Translation((shift, 0.0, 0.0))),
                "tip_toward_other": bool(th.get("tip_toward_other", True)), "tip_beyond": th.get("tip_beyond", "ahead"),
                "min_cm": th.get("min_cm", 15.0), "max_cm": th.get("max_cm", 110.0), "max_deg": th.get("max_deg", 60.0),
                "smooth_s": th.get("smooth_s", 0.15), "hold_cm": th.get("hold_cm", HOLD_CM)}
        rules[prop] = r
    return rules


def fist_point(profile: dict, set_key: str, prop: str) -> Vector | None:
    """Where the weapon's shaft crosses the holding fist, in the hand bone's frame (Blender axes): the set's 'fist', or
    for one-hand grips the grip's own origin (CA's one-hand weapons have their origin in the fist)."""
    rule = get_set(profile, set_key).get("follow", {}).get(prop, {})
    if "grip" not in rule:
        return None
    return _mirror_point((rule.get("two_hand") or {}).get("fist", rule["grip"]["t"]))


def rig_forward(arm, up: Vector) -> Vector:
    """The soldier's forward in armature space, from the rest pose (feet to toes); -Y if the rig has no toes."""
    bones = arm.data.bones
    v = Vector((0.0, 0.0, 0.0))
    for foot, toe in (("foot_left", "toe_left_0"), ("foot_right", "toe_right_0")):
        if foot in bones and toe in bones:
            v += bones[toe].head_local - bones[foot].head_local
    v -= up * v.dot(up)
    if v.length < 1e-4:
        v = Vector((0.0, -1.0, 0.0))
        v -= up * v.dot(up)
    return v.normalized()


def _tip(m: Matrix) -> Vector:
    return (m.to_3x3() @ GAME_X).normalized()


def line_cm(m: Matrix, point: Vector) -> float:
    """cm from a point to the weapon bone's long axis (its +X line), all in one space."""
    x = _tip(m)
    v = point - m.translation
    return (v - x * v.dot(x)).length * 100.0


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def _smooth(ws: list[float], half: int) -> list[float]:
    n = len(ws)
    return [sum(ws[max(0, k - half):k + half + 1]) / len(ws[max(0, k - half):k + half + 1]) for k in range(n)]


def impact_index(frames: list[dict], hand: str, fist: Vector) -> int:
    """The frame where the fist moves fastest against the soldier's root, in the clip's first 80% (as anim_export
    guesses the impact)."""
    pts = []
    for f in frames:
        p = f[hand] @ fist
        if "animroot" in f:
            p = f["animroot"].inverted() @ p
        pts.append(p)
    last = max(2, int(len(pts) * 0.8))
    steps = [((pts[i + 1] - pts[i]).length, i) for i in range(min(last, len(pts) - 1))]
    return min(len(pts) - 1, max(steps)[1] + 1) if steps else 0


def two_hand_pose(hand_m: Matrix, other_m: Matrix, base_local: Matrix, rule: dict, th: dict, tip_at_other: bool):
    """One frame of the two-hand rule -> (aimed weapon matrix, raw weight 0..1, fists' distance in cm, aim angle in
    degrees). The weapon's +X runs from one fist through the other; its roll is the base grip's, turned the least
    way; the right fist keeps its place along the shaft."""
    base = hand_m @ base_local
    pr = hand_m @ rule["fist"]
    pl = other_m @ th["other_fist"]
    v = (pl - pr) if tip_at_other else (pr - pl)
    dist = v.length
    if dist < 1e-6:
        return base, 0.0, 0.0, 180.0
    d = v / dist
    xb = _tip(base)
    ang = math.degrees(xb.angle(d, math.pi))
    w = (_clamp01((dist * 100.0 - th["min_cm"]) / 5.0) * _clamp01((th["max_cm"] - dist * 100.0) / 10.0)
         * _clamp01((th["max_deg"] - ang) / 20.0))
    slide = -(base_local.inverted() @ rule["fist"]).x          # the right fist's place along the shaft (game +X)
    rot = xb.rotation_difference(d) @ base.to_quaternion()
    return Matrix.LocRotScale(pr - d * slide, rot, None), w, dist * 100.0, ang


def _blend(a: Matrix, b: Matrix, w: float) -> Matrix:
    if w >= 1.0:
        return b
    if w <= 0.0:
        return a
    qa, qb = a.to_quaternion(), b.to_quaternion()
    if qa.dot(qb) < 0.0:
        qb = -qb
    return Matrix.LocRotScale(a.translation.lerp(b.translation, w), qa.slerp(qb, w), None)


def place_props(frames: list[dict], follow: dict, rules: dict, fps: float = 20.0, up: Vector = Vector((0.0, 0.0, 1.0)),
                forward: Vector = Vector((0.0, -1.0, 0.0)), role: str = "", clip: str = "clip",
                info: dict | None = None) -> tuple[list[dict], list[str]]:
    """Every frame's weapon-bone matrices (armature space) for a whole clip, plus plain one-line notes on anything the
    hold rules changed. frames: per frame, bone name -> posed armature-space matrix (the hands at least; 'animroot' if
    there is one). Bones without a rule stay at their fixed spot in the hand, exactly as before v0.7. info, if given,
    gets per weapon bone what was decided (two_handed, reversed, flipped, the per-frame two-hand weights)."""
    out = [dict() for _ in frames]
    notes: list[str] = []
    if not frames:
        return out, notes
    for prop, (hand, local) in follow.items():
        rule = rules.get(prop)
        placed = [f[hand] @ local for f in frames]
        th = rule.get("two_hand") if rule else None
        what = "spear" if rule and rule["tip_flip"] else "weapon"
        two_handed = reverse = flip = False
        ws: list[float] = []
        if th and th["other"] in frames[0]:
            pr = [f[hand] @ rule["fist"] for f in frames]
            pl = [f[th["other"]] @ th["other_fist"] for f in frames]
            off = sorted(line_cm(placed[k], pl[k]) for k in range(len(frames)))
            med = off[len(off) // 2]
            if med > th["hold_cm"]:
                notes.append(f"{clip}: two-handed {what} chosen but the left hand never reaches it (median {med:.0f} cm "
                             f"from the shaft), so it stays in the right hand. Are these one-handed clips?")
            else:
                two_handed = True
                if th["tip_beyond"] == "higher":      # axes and hammers: the head beyond the higher fist at the start
                    m = max(1, min(len(frames), int(round(0.25 * fps))))
                    tip_at_other = sum((pl[k] - pr[k]).dot(up) for k in range(m)) > 0.0
                else:                                 # spears: the tip beyond the fist that is ahead over the clip
                    tip_at_other = sum((pl[k] - pr[k]).dot(forward) for k in range(len(frames))) >= 0.0
                reverse = tip_at_other != th["tip_toward_other"]
                base_local = th["reversed"] if reverse else local
                poses = [two_hand_pose(f[hand], f[th["other"]], base_local, rule, th, tip_at_other) for f in frames]
                ws = _smooth([p[1] for p in poses], max(1, int(round(th["smooth_s"] * fps))))
                placed = [_blend(frames[k][hand] @ base_local, poses[k][0], ws[k]) for k in range(len(frames))]
                if reverse:
                    notes.append(f"{clip}: right hand ahead of the left, spear tip turned past the right hand"
                                 if th["tip_beyond"] == "ahead" else
                                 f"{clip}: left hand higher on the shaft, the head turned past the left hand")
                off_share = sum(1 for w in ws if w < 0.5) / len(ws)
                if off_share >= 0.05:
                    notes.append(f"{clip}: left hand off the {what} {off_share:.0%} of the clip, {what} kept in the "
                                 f"right hand there")
        if rule and rule["tip_flip"] and not two_handed:
            back = [(_tip(m).dot(forward) < BACKWARD_FWD and _tip(m).dot(up) < BACKWARD_UP) for m in placed]
            if role == "attack":
                flip = back[impact_index(frames, hand, rule["fist"])]
            else:
                flip = sum(back) > 0.5 * len(back)
            if flip:
                placed = [f[hand] @ rule["flipped"] for f in frames]
                notes.append(f"{clip}: spear held overhand, tip turned toward the blow" if role == "attack" else
                             f"{clip}: spear tip pointed backward most of the clip, turned to point forward")
        if info is not None:
            info[prop] = {"two_handed": two_handed, "reversed": reverse, "flipped": flip, "weights": ws}
        for k, m in enumerate(placed):
            out[k][prop] = m
    return out, notes


HAND_DOCKS = {"hand_right": ("DOCK_EQPT_RHAND", "RHAND_POSE"), "hand_left": ("DOCK_EQPT_LHAND", "LHAND_POSE")}
GRIP_POSE = 3      # AssetEditor's KnownPoseId: 0 RELAX, 1 FLAT, 2 CLENCH, 3 GRIP, 4 HALF_OPEN, 5 THUMB_GRIP, 6-9 CUSTOM


def clip_weapon(profile: dict, set_key: str) -> dict:
    """v0.7 (D1, separate AI). What a clip baked with this set holds, for the unit editor's timing files (clips.json):
    {'set', 'bones': {weapon bone: hand}, 'dock': {DOCK_EQPT_RHAND/LHAND: prop id}, 'hand_poses': {RHAND_POSE/
    LHAND_POSE: pose id}, 'two_handed'}. Dock prop ids are 1-based (be_prop_N is N + 1), as in CA's timing files.
    Only bones held at a measured grip count; a set without any gives {}."""
    try:
        ws = get_set(profile, set_key)
    except ValueError:
        return {}
    bones, dock, poses, two = {}, {}, {}, False
    for prop, rule in ws.get("follow", {}).items():
        hand = rule.get("hand", "")
        if "grip" not in rule or hand not in HAND_DOCKS or not prop.startswith("be_prop_"):
            continue
        bones[prop] = hand
        dock[HAND_DOCKS[hand][0]] = int(prop.rsplit("_", 1)[1]) + 1
        poses[HAND_DOCKS[hand][1]] = GRIP_POSE
        if rule.get("two_hand"):
            two = True
            poses[HAND_DOCKS.get(rule["two_hand"].get("other", "hand_left"), HAND_DOCKS["hand_left"])[1]] = GRIP_POSE
    if not bones:
        return {}
    table = ws.get("docking", {})
    for k in list(dock) + list(poses):
        if k in table:
            (dock if k.startswith("DOCK") else poses)[k] = table[k]
    return {"set": set_key, "bones": bones, "dock": dock, "hand_poses": poses, "two_handed": two}
