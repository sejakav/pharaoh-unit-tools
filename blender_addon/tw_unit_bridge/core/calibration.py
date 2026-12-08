"""Rest-pose calibration: pose the source rig so each limb points the same way as the target's rest pose.

Mixamo rigs rest in a T-pose; Total War humanoids rest in an A-pose (arms ~30 deg down). Retargeting rotation
deltas measured from the T-pose would carry that 30 deg into every frame, so deltas are measured from this
calibrated pose instead. Skin transfer uses the same pose to bend the Mixamo mesh into the TW rest stance.
"""
import math

import bpy
from mathutils import Matrix, Vector

MIN_ANGLE = math.radians(0.25)


def _topological(arm_obj: bpy.types.Object) -> list[bpy.types.Bone]:
    order: list[bpy.types.Bone] = []
    seen = set()

    def visit(b):
        if b.name in seen:
            return
        if b.parent is not None:
            visit(b.parent)
        seen.add(b.name)
        order.append(b)

    for b in arm_obj.data.bones:
        visit(b)
    return order


def _nearest_mapped_descendants(bone: bpy.types.Bone, bone_map: dict[str, str]) -> list[bpy.types.Bone]:
    found = []
    stack = list(bone.children)
    while stack:
        c = stack.pop()
        if c.name in bone_map:
            found.append(c)
        else:
            stack.extend(c.children)
    return found


def _game_next(target_arm, tgt_name: str, mapped_targets: set) -> list[str]:
    """Mapped game bones that come next below tgt_name in the GAME skeleton (unmapped bones in between skipped).

    Added by a separate AI (D7): limb segments are decided on the game skeleton, which is the same for every
    source rig, rather than on the source's own tree (3ds Max Biped hangs the thighs on the spine, deform-only
    Rigify exports leave the upper arms loose)."""
    out, stack = [], list(target_arm.data.bones[tgt_name].children)
    while stack:
        c = stack.pop()
        if c.name in mapped_targets:
            out.append(c.name)
        else:
            stack.extend(c.children)
    return out


def _is_descendant(arm_obj, name: str, ancestor: str) -> bool:
    b = arm_obj.data.bones[name].parent
    while b is not None:
        if b.name == ancestor:
            return True
        b = b.parent
    return False


def calibrated_world_matrices(source_arm, target_arm, bone_map: dict[str, str]) -> tuple[dict[str, Matrix], int]:
    """World matrices of every source bone in the calibrated pose, and how many bones were re-aimed.

    A mapped bone is re-aimed only when it has exactly one mapped "next" bone (upper arm -> forearm, thigh ->
    calf, ...), so branch points like the hips, chest and hands keep their rest orientation.
    """
    src_w = source_arm.matrix_world
    tgt_w = target_arm.matrix_world
    rest = {b.name: src_w @ b.matrix_local for b in source_arm.data.bones}
    rest_head = {b.name: src_w @ b.head_local for b in source_arm.data.bones}
    tgt_head = {b.name: tgt_w @ b.head_local for b in target_arm.data.bones}

    calib: dict[str, Matrix] = {}
    aimed = 0
    # D7 (separate AI): a bone is a limb segment only if its GAME bone has exactly one mapped next bone. Rigs whose
    # tree differs from Mixamo's (Biped thighs on the spine, loose Rigify shoulders) otherwise re-aimed the pelvis
    # or chest and tilted the whole body 15-19 deg. For Mixamo rigs the two rules pick the same bones.
    tgt_mapped = set(bone_map.values())
    src_of = {t: s_ for s_, t in bone_map.items()}
    for b in _topological(source_arm):
        if b.parent is not None:
            p = b.parent.name
            calib[b.name] = calib[p] @ rest[p].inverted() @ rest[b.name]
        else:
            calib[b.name] = rest[b.name].copy()

        if b.name not in bone_map:
            continue
        t_b = bone_map[b.name]
        t_next = _game_next(target_arm, t_b, tgt_mapped)
        if len(t_next) != 1:
            continue
        t_c = t_next[0]
        c = source_arm.data.bones[src_of[t_c]]

        to_calib = calib[b.name] @ rest[b.name].inverted()
        head = calib[b.name].to_translation()
        d_src = (to_calib @ rest_head[c.name]) - head
        d_tgt = tgt_head[t_c] - tgt_head[t_b]
        if d_src.length < 1e-6 or d_tgt.length < 1e-6:
            continue
        rot = d_src.rotation_difference(d_tgt)
        if rot.angle < MIN_ANGLE:
            continue
        calib[b.name] = (Matrix.Translation(head) @ rot.to_matrix().to_4x4() @ Matrix.Translation(-head)) @ calib[b.name]
        aimed += 1
    return calib, aimed


def pose_basis_from_world(arm_obj, world_mats: dict[str, Matrix]) -> dict[str, Matrix]:
    """Convert per-bone world matrices into pose-bone matrix_basis values."""
    w_inv = arm_obj.matrix_world.inverted()
    pose = {n: w_inv @ m for n, m in world_mats.items()}
    basis = {}
    for b in arm_obj.data.bones:
        if b.parent is not None:
            rest_rel = b.parent.matrix_local.inverted() @ b.matrix_local
            basis[b.name] = rest_rel.inverted() @ pose[b.parent.name].inverted() @ pose[b.name]
        else:
            basis[b.name] = b.matrix_local.inverted() @ pose[b.name]
    return basis


def rest_world_matrices(arm_obj) -> dict[str, Matrix]:
    w = arm_obj.matrix_world
    return {b.name: w @ b.matrix_local for b in arm_obj.data.bones}



def _aim_stretch(head: Vector, frm: Vector, to: Vector) -> Matrix:
    """About `head`: turn the direction head->frm onto head->to and stretch along it so frm lands on to."""
    d0, d1 = frm - head, to - head
    if d0.length < 1e-6 or d1.length < 1e-6:
        return Matrix.Translation(to - frm)
    rot = d0.rotation_difference(d1).to_matrix()
    u, s = d1.normalized(), d1.length / d0.length
    stretch = Matrix.Identity(3)
    for i in range(3):
        for j in range(3):
            stretch[i][j] += (s - 1.0) * u[i] * u[j]
    return Matrix.Translation(head) @ (stretch @ rot).to_4x4() @ Matrix.Translation(-head)


RESHAPE_LIMITS = (0.8, 1.25)  # a branch (hips, chest, hand) is squashed or stretched no further than this


def _soft_affine(points: list[Vector], targets: list[Vector], rot: Matrix, softness: float = 1e-2,
                 limits: tuple[float, float] = RESHAPE_LIMITS) -> Matrix:
    """The linear map (plus move) taking points onto targets as well as it can within `limits` per direction;
    directions the points don't pin down stay `rot`."""
    import numpy as np
    P = np.array([list(p) for p in points]); Q = np.array([list(q) for q in targets])
    pc, qc = P.mean(axis=0), Q.mean(axis=0)
    Pt, Qt = P - pc, Q - qc
    R = np.array(rot)
    lam = softness * max(float(np.trace(Pt.T @ Pt)), 1e-8)
    L = (Qt.T @ Pt + lam * R) @ np.linalg.inv(Pt.T @ Pt + lam * np.eye(3))
    U, S, Vt = np.linalg.svd(L)
    if np.linalg.det(U @ Vt) > 0:   # a proper rotation part: limit how far each direction is squashed or stretched
        L = U @ np.diag(np.clip(S, *limits)) @ Vt
    m = Matrix.Identity(4)
    for i in range(3):
        for j in range(3):
            m[i][j] = L[i, j]
        m[i][3] = qc[i] - (L @ pc)[i]
    return m


def _shared_joint_targets(source_arm, target_arm, calib, bone_map, tgt_head, merges,
                          joint_numbers: dict | None = None) -> dict[str, tuple[str, Vector]]:
    """Source bones that share a game bone with a sibling (Mixamo's middle and little fingers ride on the index and
    ring bones): where each of their joints should go so the shared bone bends them at their own knuckles.

    Added by a separate AI (v0.5.4). CA curls finger bones about each bone's own Z axis (measured in the sword and
    shield clips: within 1 deg standing and attacking, about 25 deg off in the charge). A finger hinged off that line
    swings sideways as it curls, and the error adds up joint by joint (Mixamo's middle fingertip ended 7.7 cm from
    the khopesh handle, the index tip 3.4 cm). So each shared joint goes onto the game joint's hinge line, keeping
    its sideways distance along that line.
    """
    import re
    inv = {t: s_ for s_, t in bone_map.items()}
    head = {n: m.to_translation() for n, m in calib.items()}
    tgt_rot = target_arm.matrix_world.to_3x3()
    out = {}
    for s_, t in (merges or {}).items():
        p = inv.get(t)
        if s_ in bone_map or s_ not in head or p is None or p not in head or t not in target_arm.data.bones:
            continue
        ms, mp = re.search(r"(\d+)$", s_), re.search(r"(\d+)$", p)
        if joint_numbers and s_ in joint_numbers and p in joint_numbers:   # D7: auto maps know their joints
            if joint_numbers[s_] != joint_numbers[p]:
                continue
        elif not ms or not mp or ms.group(1) != mp.group(1):
            continue                    # only joint for joint (Middle2 with Index2), not finger tips
        hinge = (tgt_rot @ target_arm.data.bones[t].matrix_local.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        off = head[s_] - head[p]
        out[s_] = (t, tgt_head[t] + hinge * off.dot(hinge))
    return out


def fitted_world_matrices(source_arm, target_arm, bone_map: dict[str, str],
                          free_heads: frozenset = frozenset(), merges: dict | None = None,
                          joint_numbers: dict | None = None) -> tuple[dict[str, Matrix], dict]:
    """Like calibrated_world_matrices, and the source's joints also land on the target's joints.

    Added by a separate AI (v0.5.3), for Fit to TW Proportions. Bones are visited parent first:
    - a bone with one mapped next bone (a limb, spine or finger segment) keeps its start where its parent put it,
      then turns and stretches along that line so the next joint lands on the target's (thickness is kept);
    - a branch bone (hips, chest, hand: several mapped next bones) gets the linear reshape that brings all of them
      onto the target's at once; directions they don't pin down are left as they were, so nothing folds;
    - target bones listed in free_heads (CA's collarbones start on the body's centre line, Mixamo's 4.5 cm out)
      are not pulled onto the target's start; their own segment takes up the difference instead;
    - end bones (head, toes, finger tips) and unmapped bones (end bones, Mixamo's middle/pinky fingers) follow.
    Returns world matrices (they may hold scale and shear) and stats.
    """
    calib, _aimed = calibrated_world_matrices(source_arm, target_arm, bone_map)
    tgt_w = target_arm.matrix_world
    tgt_head = {b.name: tgt_w @ b.head_local for b in target_arm.data.bones}
    fit_map = dict(bone_map)                                   # source bone -> game bone it bends with
    tgt_mapped = set(bone_map.values())
    src_of = {t: s_ for s_, t in bone_map.items()}
    targets = {s_: tgt_head[t] for s_, t in bone_map.items()}  # where each fitted source joint goes
    for s_, (t, pos) in _shared_joint_targets(source_arm, target_arm, calib, bone_map, tgt_head, merges,
                                                     joint_numbers).items():
        fit_map[s_], targets[s_] = t, pos

    fit: dict[str, Matrix] = {}
    stats = {"stretched": 0, "reshaped": 0, "worst_mm": 0.0, "max_stretch": 1.0, "min_stretch": 1.0}
    for b in _topological(source_arm):
        p = b.parent.name if b.parent is not None else None
        inherited = (fit[p] @ calib[p].inverted() @ calib[b.name]) if p else calib[b.name].copy()
        fit[b.name] = inherited
        if b.name not in fit_map:
            continue
        head_c = calib[b.name].to_translation()
        if p is None:
            head = targets[b.name]                             # the root lands on the target's root
        else:
            head = inherited.to_translation()
        rigid = Matrix.Translation(head - head_c) @ calib[b.name]  # calibrated orientation, moved to its start
        kids = [c for c in _nearest_mapped_descendants(b, fit_map)
                if _is_descendant(target_arm, fit_map[c.name], fit_map[b.name])]
        if b.name in bone_map:   # D7 (separate AI): the game skeleton decides what comes next, as in calibration
            t_next = set(_game_next(target_arm, bone_map[b.name], tgt_mapped))
            if {c.name for c in kids if c.name in bone_map} != {src_of[t] for t in t_next}:
                kids = [source_arm.data.bones[src_of[t]] for t in sorted(t_next)] + \
                       [c for c in kids if c.name not in bone_map and fit_map[c.name] in t_next]
        pinned = [c for c in kids if fit_map[c.name] not in free_heads]
        if len(pinned) == 1 and len(kids) == 1:
            c = pinned[0]
            frm = calib[c.name].to_translation() + (head - head_c)
            fit[b.name] = _aim_stretch(head, frm, targets[c.name]) @ rigid
            stats["stretched"] += 1
            ratio = (targets[c.name] - head).length / max((frm - head).length, 1e-9)
            stats["max_stretch"] = max(stats["max_stretch"], ratio)
            stats["min_stretch"] = min(stats["min_stretch"], ratio)
        elif pinned:
            pts = [calib[c.name].to_translation() for c in pinned]
            tgts = [targets[c.name] for c in pinned]
            if p is not None:   # the joint with the parent counts; the root's own pivot is not a joint of the skin
                pts, tgts = [head_c] + pts, [head] + tgts
            if len(pinned) == 1 and p is not None:   # one pinned kid of several: turn and stretch toward it
                aff = _aim_stretch(head, pts[1] + (head - head_c), tgts[1]) @ Matrix.Translation(head - head_c)
            else:
                aff = _soft_affine(pts, tgts, Matrix.Identity(3))
            fit[b.name] = aff @ calib[b.name]
            stats["reshaped"] += 1
            for pt, tg in zip(pts, tgts):
                stats["worst_mm"] = max(stats["worst_mm"], ((aff @ pt) - tg).length * 1000)
        else:
            fit[b.name] = rigid
    return fit, stats
