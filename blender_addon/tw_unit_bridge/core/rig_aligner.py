import math

import bpy
from mathutils import Matrix, Vector

from . import bone_matcher, profile_loader


def _bone_world_head(arm_obj: bpy.types.Object, bone_name: str) -> Vector:
    return arm_obj.matrix_world @ arm_obj.data.bones[bone_name].head_local


def _facing_yaw_from_shoulders(left_pos: Vector, right_pos: Vector) -> float:
    lr = Vector((right_pos.x - left_pos.x, right_pos.y - left_pos.y, 0.0))
    if lr.length < 1e-5:
        return 0.0
    forward = lr.cross(Vector((0.0, 0.0, 1.0)))
    return math.atan2(forward.y, forward.x)


def auto_align_source_to_target(source_arm: bpy.types.Object, target_arm: bpy.types.Object, profile: dict) -> dict:
    """Turn, scale and move the source rig object so it faces, stands and measures like the target rig."""
    profile = bone_matcher.profile_for_source(source_arm, profile)   # D7: rigs without Mixamo names (separate AI)
    src_bones = [b.name for b in source_arm.data.bones]
    tgt_bones = [b.name for b in target_arm.data.bones]
    bone_map = profile_loader.require_core_bones(src_bones, tgt_bones, profile, target_arm.name)

    def src(*names):
        return profile_loader.resolve_first_matching_bone(src_bones, list(names))

    # D7 (separate AI): find the source bones through the map (game bone -> source bone), so rigs without Mixamo
    # names align too; the Mixamo-name lookup stays as the fallback.
    by_tgt = {t: s_ for s_, t in bone_map.items()}

    def via(tgt_name, *names):
        return by_tgt.get(tgt_name) or src(*names)

    stood_up = ""
    if isinstance(profile, bone_matcher.AutoProfile):
        up = bone_matcher.match_armature(source_arm).up
        if up != "+Z":   # a rig lying down (a BVH read with the wrong up axis): stand it up first
            source_arm.matrix_world = Matrix(bone_matcher.stand_up_matrix(up)).to_4x4() @ source_arm.matrix_world
            bpy.context.view_layer.update()
            stood_up = up

    src_l, src_r = via("upperarm_left", "mixamorig:LeftArm", "LeftArm"), via("upperarm_right", "mixamorig:RightArm", "RightArm")
    src_head, src_foot = via("head", "mixamorig:Head", "Head"), via("foot_left", "mixamorig:LeftFoot", "LeftFoot")
    src_hips = src(profile.get("root_motion", {}).get("source_hips", "mixamorig:Hips"), "Hips")
    needed = {"LeftArm": src_l, "RightArm": src_r, "Head": src_head, "LeftFoot": src_foot, "Hips": src_hips}
    unmapped = [label for label, bone in needed.items() if bone not in bone_map]
    if unmapped:
        raise profile_loader.BoneMapError(f"Auto-align needs these Mixamo bones mapped: {', '.join(unmapped)}.")
    tgt_hips = bone_map[src_hips]

    src_yaw = _facing_yaw_from_shoulders(_bone_world_head(source_arm, src_l), _bone_world_head(source_arm, src_r))
    tgt_yaw = _facing_yaw_from_shoulders(_bone_world_head(target_arm, bone_map[src_l]), _bone_world_head(target_arm, bone_map[src_r]))
    yaw_delta = (tgt_yaw - src_yaw + math.pi) % (2.0 * math.pi) - math.pi
    source_arm.rotation_mode = "XYZ"
    source_arm.rotation_euler.z += yaw_delta
    bpy.context.view_layer.update()

    scale_factor = 1.0
    src_h = abs(_bone_world_head(source_arm, src_head).z - _bone_world_head(source_arm, src_foot).z)
    tgt_h = abs(_bone_world_head(target_arm, bone_map[src_head]).z - _bone_world_head(target_arm, bone_map[src_foot]).z)
    if src_h > 1e-4 and tgt_h > 1e-4:
        scale_factor = tgt_h / src_h
        source_arm.scale = source_arm.scale * scale_factor
    bpy.context.view_layer.update()

    sh, th = _bone_world_head(source_arm, src_hips), _bone_world_head(target_arm, tgt_hips)
    sf, tf = _bone_world_head(source_arm, src_foot), _bone_world_head(target_arm, bone_map[src_foot])
    offset = Vector((th.x - sh.x, th.y - sh.y, tf.z - sf.z))
    source_arm.location += offset
    bpy.context.view_layer.update()

    return {
        "yaw_delta_deg": round(math.degrees(yaw_delta), 1),
        "scale_factor": round(scale_factor, 4),
        "offset": [round(offset.x, 3), round(offset.y, 3), round(offset.z, 3)],
        "stood_up": stood_up,
        "bones": bone_matcher.describe(source_arm, profile)[0],
        "bones_asked": bool(getattr(profile, "match", None) and profile.match.ask_user),
    }
