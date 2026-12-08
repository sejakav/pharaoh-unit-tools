import bpy
import numpy as np
from mathutils import Matrix

from . import bone_matcher, calibration, profile_loader


def _merge_group(mesh_obj, src_name: str, dst_name: str) -> None:
    src_vg = mesh_obj.vertex_groups.get(src_name)
    if not src_vg:
        return
    dst_vg = mesh_obj.vertex_groups.get(dst_name) or mesh_obj.vertex_groups.new(name=dst_name)
    src_idx = src_vg.index
    for v in mesh_obj.data.vertices:
        for g in v.groups:
            if g.group == src_idx and g.weight > 1e-6:
                dst_vg.add([v.index], g.weight, "ADD")
                break
    mesh_obj.vertex_groups.remove(src_vg)


def _rebind_keep_world(mesh_obj, target_arm) -> None:
    """Parent to the target rig without moving anything: bake the object's world transform into the mesh data.

    The old code reused the source rig's parent matrix, which dropped the Mixamo FBX's 0.01 scale and 90 deg
    rotation and blew the mesh up ~100x.
    """
    world = mesh_obj.matrix_world.copy()
    to_target = target_arm.matrix_world.inverted() @ world
    mesh_obj.data.transform(to_target, shape_keys=True)
    if to_target.determinant() < 0:
        mesh_obj.data.flip_normals()
    mesh_obj.parent = target_arm
    mesh_obj.parent_type = "OBJECT"
    mesh_obj.matrix_parent_inverse = Matrix.Identity(4)
    mesh_obj.matrix_basis = Matrix.Identity(4)

    arm_mod = next((m for m in mesh_obj.modifiers if m.type == "ARMATURE"), None)
    if not arm_mod:
        arm_mod = mesh_obj.modifiers.new(name="Armature", type="ARMATURE")
    arm_mod.object = target_arm
    arm_mod.use_vertex_groups = True


def _bend_mesh_into_pose(context, mesh_obj, source_arm, basis: dict[str, Matrix]) -> str:
    """Deform the mesh by the source rig posed with `basis` and store the result as the mesh's new rest shape."""
    arm_mod = next((m for m in mesh_obj.modifiers if m.type == "ARMATURE" and m.object == source_arm), None)
    if arm_mod is None:
        return "not skinned to the source rig, so it was left in its current pose"

    anim = source_arm.animation_data
    saved_action = anim.action if anim else None
    saved_slot = getattr(anim, "action_slot", None) if anim else None
    saved_basis = {pb.name: pb.matrix_basis.copy() for pb in source_arm.pose.bones}
    saved_pose_position = source_arm.data.pose_position
    saved_mods = {m.name: m.show_viewport for m in mesh_obj.modifiers}
    keys = mesh_obj.data.shape_keys.key_blocks if mesh_obj.data.shape_keys else []
    saved_shape = (mesh_obj.show_only_shape_key, mesh_obj.active_shape_key_index)
    try:
        if anim:
            anim.action = None
        source_arm.data.pose_position = "POSE"
        for pb in source_arm.pose.bones:
            pb.matrix_basis = basis[pb.name]
        for m in mesh_obj.modifiers:
            m.show_viewport = m == arm_mod

        n = len(mesh_obj.data.vertices)

        def evaluated_coords() -> list[float]:
            deps = context.evaluated_depsgraph_get()
            deps.update()
            ev = mesh_obj.evaluated_get(deps)
            me = ev.to_mesh()
            try:
                if len(me.vertices) != n:
                    raise RuntimeError("vertex count changed while posing")
                co = [0.0] * (n * 3)
                me.vertices.foreach_get("co", co)
                return co
            finally:
                ev.to_mesh_clear()

        if keys:
            mesh_obj.show_only_shape_key = True
            new_coords = []
            for i in range(len(keys)):
                mesh_obj.active_shape_key_index = i
                new_coords.append(evaluated_coords())
            for kb, co in zip(keys, new_coords):
                kb.data.foreach_set("co", co)
            mesh_obj.data.vertices.foreach_set("co", new_coords[0])
        else:
            mesh_obj.data.vertices.foreach_set("co", evaluated_coords())
        mesh_obj.data.update()
        return ""
    finally:
        for m in mesh_obj.modifiers:
            if m.name in saved_mods:
                m.show_viewport = saved_mods[m.name]
        if keys:
            mesh_obj.show_only_shape_key, mesh_obj.active_shape_key_index = saved_shape
        for pb in source_arm.pose.bones:
            pb.matrix_basis = saved_basis[pb.name]
        source_arm.data.pose_position = saved_pose_position
        if anim:
            anim.action = saved_action
            if saved_slot is not None and getattr(anim, "action_slot", None) != saved_slot:
                try:
                    anim.action_slot = saved_slot
                except (AttributeError, TypeError, RuntimeError):
                    pass


def _deform_mesh_by_world(mesh_obj, source_arm, rest_world: dict[str, Matrix], pose_world: dict[str, Matrix]) -> str:
    """Linear-blend skin the mesh from the source rig's rest to `pose_world` and keep the result as its rest shape.

    Added by a separate AI (v0.5.3) for Fit to TW Proportions: the pose stretches bones along a line, which pose
    bones can't hold, so the deformation is applied here directly, the way Blender's armature modifier blends
    (weights of the rig's bones, divided by their sum; vertices with no such weight stay put). Shape keys too.
    """
    arm_mod = next((m for m in mesh_obj.modifiers if m.type == "ARMATURE" and m.object == source_arm), None)
    if arm_mod is None:
        return "not skinned to the source rig, so it was left in its current shape"
    me = mesh_obj.data
    n = len(me.vertices)
    deform = {name: np.array(pose_world[name] @ rest_world[name].inverted()) for name in pose_world}
    groups = {vg.index: vg.name for vg in mesh_obj.vertex_groups if vg.name in deform}
    names = sorted(set(groups.values()))
    col = {name: i for i, name in enumerate(names)}
    weights = np.zeros((n, len(names)))
    for v in me.vertices:
        for g in v.groups:
            if g.group in groups and g.weight > 0.0:
                weights[v.index, col[groups[g.group]]] += g.weight
    total = weights.sum(axis=1)
    moved = total > 1e-4
    weights[moved] /= total[moved, None]
    mats = np.stack([deform[name] for name in names]) if names else np.zeros((0, 4, 4))
    mw = np.array(mesh_obj.matrix_world)
    mw_inv = np.linalg.inv(mw)

    def apply(flat: np.ndarray) -> np.ndarray:
        local = flat.reshape(n, 3)
        world = local @ mw[:3, :3].T + mw[:3, 3]
        hom = np.c_[world, np.ones(n)]
        blended = np.einsum("vb,bij,vj->vi", weights, mats, hom)[:, :3]
        out = np.where(moved[:, None], blended, world)
        return (out @ mw_inv[:3, :3].T + mw_inv[:3, 3]).ravel()

    keys = me.shape_keys.key_blocks if me.shape_keys else []
    co = np.zeros(n * 3)
    if keys:
        for kb in keys:
            kb.data.foreach_get("co", co)
            kb.data.foreach_set("co", apply(co))
        keys[0].data.foreach_get("co", co)
        me.vertices.foreach_set("co", co)
    else:
        me.vertices.foreach_get("co", co)
        me.vertices.foreach_set("co", apply(co))
    me.update()
    return ""


def transfer_mesh_skin_to_tw_rig(
    context,
    mesh_obj: bpy.types.Object,
    source_arm: bpy.types.Object,
    target_arm: bpy.types.Object,
    profile: dict,
    remove_unmapped_groups: bool = True,
    match_rest_pose: bool = True,
    fit_proportions: bool = False,
) -> dict:
    profile = bone_matcher.profile_for_source(source_arm, profile)   # D7: rigs without Mixamo names (separate AI)
    src_bones = [b.name for b in source_arm.data.bones]
    tgt_bones = [b.name for b in target_arm.data.bones]
    bone_map = profile_loader.require_core_bones(src_bones, tgt_bones, profile, target_arm.name)

    note = ""
    stretched = 0
    if fit_proportions:  # implies the rest-pose match; joints also land on the TW joints
        fit, fit_stats = calibration.fitted_world_matrices(
            source_arm, target_arm, bone_map, free_heads=frozenset(profile.get("fit_free_heads", [])),
            merges=profile.get("merge_weights", {}), joint_numbers=bone_matcher.joint_numbers(profile))
        stretched = fit_stats["stretched"] + fit_stats["reshaped"]
        note = _deform_mesh_by_world(mesh_obj, source_arm, calibration.rest_world_matrices(source_arm), fit)
    elif match_rest_pose:
        calib, _aimed = calibration.calibrated_world_matrices(source_arm, target_arm, bone_map)
        note = _bend_mesh_into_pose(context, mesh_obj, source_arm, calibration.pose_basis_from_world(source_arm, calib))

    parents = {b.name: (b.parent.name if b.parent else None) for b in source_arm.data.bones}
    merges = profile_loader.resolve_weight_merges(src_bones, parents, bone_map, tgt_bones, profile)

    merged = 0
    for src_name, tgt_name in merges.items():
        if src_name in mesh_obj.vertex_groups:
            _merge_group(mesh_obj, src_name, tgt_name)
            merged += 1

    renamed = 0
    for src_name, tgt_name in bone_map.items():
        if src_name == tgt_name or src_name not in mesh_obj.vertex_groups:
            continue
        if tgt_name in mesh_obj.vertex_groups:
            _merge_group(mesh_obj, src_name, tgt_name)
        else:
            mesh_obj.vertex_groups[src_name].name = tgt_name
        renamed += 1

    pruned = 0
    if remove_unmapped_groups:
        valid = set(tgt_bones)
        for vg in list(mesh_obj.vertex_groups):
            if vg.name not in valid:
                mesh_obj.vertex_groups.remove(vg)
                pruned += 1

    _rebind_keep_world(mesh_obj, target_arm)

    with context.temp_override(object=mesh_obj, active_object=mesh_obj, selected_objects=[mesh_obj]):
        bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
        bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)

    return {
        "mapped_bones": len(bone_map),
        "merged_groups": merged,
        "renamed_groups": renamed,
        "pruned_groups": pruned,
        "stretched_bones": stretched,
        "fit": fit_stats if fit_proportions else None,
        "note": note,
    }


def bind_rigid_prop_to_bone(mesh_obj: bpy.types.Object, target_arm: bpy.types.Object, bone_name: str) -> None:
    if bone_name not in target_arm.data.bones:
        raise ValueError(f"Bone '{bone_name}' does not exist in armature '{target_arm.name}'.")
    mesh_obj.vertex_groups.clear()
    vg = mesh_obj.vertex_groups.new(name=bone_name)
    vg.add([v.index for v in mesh_obj.data.vertices], 1.0, "REPLACE")
    _rebind_keep_world(mesh_obj, target_arm)
