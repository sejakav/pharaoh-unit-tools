import math

import bpy
from mathutils import Matrix, Quaternion, Vector

from . import anim_export, bone_matcher, calibration, profile_loader, weapon_sets

TW_FPS = 30  # default; the add-on's Game setting passes tw_fps (Pharaoh 20, Warhammer III 30)


def _topological_bone_order(arm_obj: bpy.types.Object) -> list[str]:
    return [b.name for b in calibration._topological(arm_obj)]


def _key(pbone, rot: Quaternion, loc: Vector | None, frame: int, prev: dict) -> None:
    if pbone.name in prev and rot.dot(prev[pbone.name]) < 0.0:
        rot = -rot
    prev[pbone.name] = rot.copy()
    pbone.rotation_quaternion = rot
    pbone.keyframe_insert(data_path="rotation_quaternion", frame=frame)
    if loc is not None:
        pbone.location = loc
        pbone.keyframe_insert(data_path="location", frame=frame)


def retarget_action_to_tw_rig(
    context,
    source_arm: bpy.types.Object,
    target_arm: bpy.types.Object,
    profile: dict,
    action_name: str = "",
    extract_root_motion: bool = True,
    in_place: bool = False,
    match_rest_pose: bool = True,
    props_follow_hands: bool = True,
    source_fps: float | None = None,
    tw_fps: int = TW_FPS,
    weapon_set: str = "",
) -> dict:
    """Bake the source rig's active action onto the TW rig as a new action at tw_fps (20 for Pharaoh, 30 for WH3).

    Each mapped target bone copies the source bone's world-space rotation *change* from a reference pose.
    With match_rest_pose the reference is the source posed into the target's rest stance (see calibration.py),
    so T-pose vs. A-pose differences don't leak into the animation.
    """
    anim = source_arm.animation_data
    if not anim or not anim.action:
        raise ValueError(f"Source armature '{source_arm.name}' has no active Action to retarget.")
    src_action = anim.action
    profile = bone_matcher.profile_for_source(source_arm, profile)   # D7: rigs without Mixamo names (separate AI)

    src_bones = [b.name for b in source_arm.data.bones]
    tgt_bones = [b.name for b in target_arm.data.bones]
    bone_map = profile_loader.require_core_bones(src_bones, tgt_bones, profile, target_arm.name)
    tgt_to_src = {tgt: src for src, tgt in bone_map.items()}

    scene = context.scene
    if source_fps is None:
        source_fps = scene.render.fps / scene.render.fps_base
    start, end = (float(x) for x in src_action.frame_range)
    span_s = (end - start) / source_fps
    # Whole frames that span the clip end to end: the last frame lands on the source's last pose, so loops stay
    # seamless (a 1.033 s Mixamo walk becomes 22 frames at 20 FPS = 1.05 s, under 2% slower, instead of losing its end).
    n_frames = int(round(span_s * tw_fps)) + 1
    if n_frames < 2:
        raise ValueError("Source action must be at least 2 frames long (single-frame animations crash TW).")
    tgt_first = int(round(start))

    rm_cfg = profile.get("root_motion", {})
    src_hips_name = profile_loader.resolve_first_matching_bone(src_bones, [rm_cfg.get("source_hips", "mixamorig:Hips"), "Hips"])
    tgt_root_name = profile_loader.resolve_first_matching_bone(tgt_bones, rm_cfg.get("target_root_candidates", ["animroot"]))
    tgt_hips_name = profile_loader.resolve_first_matching_bone(tgt_bones, rm_cfg.get("target_hips_candidates", ["root"]))
    prop_follow, prop_notes = {}, []
    if props_follow_hands:  # weapon bone -> (hand, its spot in the hand's frame); see weapon_sets.py
        prop_follow, prop_notes = weapon_sets.resolve(profile, weapon_set, target_arm, driven=set(bone_map.values()))
    hold_rules = weapon_sets.hold_rules(profile, weapon_set, prop_follow) if prop_follow else {}  # v0.7 (D1, separate AI)

    src_world = source_arm.matrix_world.copy()
    tgt_world = target_arm.matrix_world.copy()

    if match_rest_pose:
        ref_world, aimed = calibration.calibrated_world_matrices(source_arm, target_arm, bone_map)
    else:
        ref_world, aimed = calibration.rest_world_matrices(source_arm), 0
    src_ref_q = {n: m.to_quaternion().normalized() for n, m in ref_world.items()}

    tgt_rest_local = {b.name: b.matrix_local.copy() for b in target_arm.data.bones}
    tgt_rest_local_inv = {k: m.inverted() for k, m in tgt_rest_local.items()}
    tgt_rest_world_q = {n: (tgt_world @ m).to_quaternion().normalized() for n, m in tgt_rest_local.items()}

    scale_ratio = 1.0
    if src_hips_name and tgt_hips_name:
        src_hips_z = (src_world @ source_arm.data.bones[src_hips_name].head_local).z
        tgt_hips_z = (tgt_world @ target_arm.data.bones[tgt_hips_name].head_local).z
        if abs(src_hips_z) > 1e-4:
            scale_ratio = tgt_hips_z / src_hips_z

    new_action = bpy.data.actions.new(name=action_name.strip() or f"{src_action.name}_TW")
    if not target_arm.animation_data:
        target_arm.animation_data_create()
    target_arm.animation_data.action = new_action

    for pb in target_arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)

    scene.render.fps = tw_fps
    scene.render.fps_base = 1.0

    topo = _topological_bone_order(target_arm)
    prev: dict[str, Quaternion] = {}
    orig_frame = scene.frame_current
    identity = Quaternion((1.0, 0.0, 0.0, 0.0))

    clip_poses: list[dict[str, Matrix]] = []   # v0.7 (D1, separate AI): the weapon bones are placed once the whole clip is posed

    def goto(k: int) -> None:
        f = start + (end - start) * k / (n_frames - 1)
        whole = int(math.floor(f))
        scene.frame_set(whole, subframe=f - whole)

    try:
        goto(0)
        hips_start = (src_world @ source_arm.pose.bones[src_hips_name].matrix).to_translation() if src_hips_name else None

        for k in range(n_frames):
            goto(k)
            frame = tgt_first + k
            hips_delta = Vector((0.0, 0.0, 0.0))
            if hips_start is not None:
                hips_delta = ((src_world @ source_arm.pose.bones[src_hips_name].matrix).to_translation() - hips_start) * scale_ratio

            pose_mats: dict[str, Matrix] = {}
            for name in topo:
                bone = target_arm.data.bones[name]
                if bone.parent is not None:
                    p = bone.parent.name
                    ref_arm = pose_mats[p] @ tgt_rest_local_inv[p] @ tgt_rest_local[name]
                else:
                    ref_arm = tgt_rest_local[name]
                ref_world_mat = tgt_world @ ref_arm

                src_name = tgt_to_src.get(name)
                if src_name:
                    src_q = (src_world @ source_arm.pose.bones[src_name].matrix).to_quaternion().normalized()
                    delta = src_q @ src_ref_q[src_name].inverted()
                    rot = (ref_world_mat.to_quaternion().normalized().inverted() @ delta @ tgt_rest_world_q[name]).normalized()
                else:
                    rot = identity.copy()

                loc = None
                if name == tgt_root_name and extract_root_motion and not in_place:
                    loc = ref_world_mat.to_3x3().inverted() @ Vector((hips_delta.x, hips_delta.y, 0.0))
                elif name == tgt_hips_name:
                    disp = Vector((0.0, 0.0, hips_delta.z)) if (extract_root_motion or in_place) else hips_delta
                    loc = ref_world_mat.to_3x3().inverted() @ disp

                offset = loc if loc is not None else Vector((0.0, 0.0, 0.0))
                pose_mats[name] = ref_arm @ Matrix.Translation(offset) @ rot.to_matrix().to_4x4()
                if src_name or loc is not None:
                    _key(target_arm.pose.bones[name], rot, loc, frame, prev)

            clip_poses.append(pose_mats)

        # weapon bones: held at CA's measured grip (or their rest offset) in the hand they follow; v0.7 (D1, added by a
        # separate AI): two-handed weapons aimed through both fists, spears held overhand turned toward the blow
        up = (tgt_world.to_3x3().inverted() @ Vector((0.0, 0.0, 1.0))).normalized()
        clip_name = new_action.name[:-3] if new_action.name.endswith("_TW") else new_action.name
        placed, hold_notes = weapon_sets.place_props(
            clip_poses, prop_follow, hold_rules, tw_fps, up, weapon_sets.rig_forward(target_arm, up),
            anim_export.role_of(clip_name), clip_name)
        for k, pose_mats in enumerate(clip_poses):
            frame = tgt_first + k
            for prop in prop_follow:
                pbone = target_arm.data.bones[prop]
                desired = placed[k][prop]
                if pbone.parent is not None:
                    pp = pbone.parent.name
                    ref_arm = pose_mats[pp] @ tgt_rest_local_inv[pp] @ tgt_rest_local[prop]
                else:
                    ref_arm = tgt_rest_local[prop]
                basis = ref_arm.inverted() @ desired
                loc, rot, _scale = basis.decompose()
                _key(target_arm.pose.bones[prop], rot.normalized(), loc, frame, prev)
    finally:
        scene.frame_set(orig_frame)
    new_action.use_frame_range = True  # the clip's own range, so exporters and the timeline use exactly it
    if prop_follow:   # v0.7 (D1, separate AI): which weapon set the clip was baked with, for clips.json
        new_action["tw_weapon_set"] = weapon_set or ""
    new_action.frame_start, new_action.frame_end = tgt_first, tgt_first + n_frames - 1

    return {
        "action_name": new_action.name,
        "frames": n_frames,
        "mapped_bones": len(bone_map),
        "aimed_bones": aimed,
        "props_following": sorted(prop_follow),
        "prop_notes": prop_notes,
        "hold_notes": hold_notes,
        "fps": tw_fps,
        "time_scale": round(span_s / ((n_frames - 1) / tw_fps), 4) if n_frames > 1 else 1.0,
        "root_bone": tgt_root_name or "(none)",
        "scale_ratio": round(scale_ratio, 3),
        "source_fps": source_fps,
        "source_range": (round(start, 3), round(end, 3)),
        "in_place": in_place,
    }
