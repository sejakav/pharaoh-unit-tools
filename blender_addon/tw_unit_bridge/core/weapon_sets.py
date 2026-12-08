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
