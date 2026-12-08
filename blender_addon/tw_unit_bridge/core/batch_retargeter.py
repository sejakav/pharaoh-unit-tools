import json
from pathlib import Path

import bpy

from . import anim_export, bone_matcher, gltf_exporter, mixamo_check, profile_loader, retargeter, rig_aligner, weapon_sets

SUPPORTED_EXTS = {".fbx", ".glb", ".gltf", ".bvh"}   # .bvh: D7, added by a separate AI
_TRACKED = ("objects", "meshes", "armatures", "materials", "images", "textures", "node_groups",
            "actions", "collections", "cameras", "lights", "curves")


def _snapshot() -> dict[str, set]:
    return {name: set(getattr(bpy.data, name)) for name in _TRACKED}


def _remove_new(before: dict[str, set], keep: set = frozenset()) -> None:
    doomed = []
    for name in _TRACKED:
        doomed.extend(i for i in getattr(bpy.data, name) if i not in before[name] and i not in keep)
    if doomed:
        bpy.data.batch_remove(doomed)
        bpy.context.view_layer.update()


def _import_clip(filepath: Path) -> list[bpy.types.Object]:
    before = set(bpy.data.objects)
    if filepath.suffix.lower() == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(filepath))
    elif filepath.suffix.lower() == ".bvh":   # D7 (separate AI): mocap files; the scene takes the file's frame rate
        try:
            bpy.ops.import_anim.bvh.get_rna_type()
        except (AttributeError, KeyError):   # Blender's own BVH add-on switched off
            import addon_utils
            addon_utils.enable("io_anim_bvh", default_set=False)
        bpy.ops.import_anim.bvh(filepath=str(filepath), update_scene_fps=True, update_scene_duration=False)
    else:
        bpy.ops.import_scene.gltf(filepath=str(filepath))
    return [o for o in bpy.data.objects if o not in before]


def batch_retarget_folder(
    context,
    input_dir: Path,
    out_dir: Path,
    target_arm: bpy.types.Object,
    profile: dict,
    extract_root_motion: bool = True,
    auto_detect_in_place: bool = True,
    default_in_place: bool = False,
    match_rest_pose: bool = True,
    props_follow_hands: bool = True,
    game_skeleton: str = "humanoid01",
    include_meshes: bool = True,
    tw_fps: int = retargeter.TW_FPS,
    weapon_set: str = "",
    write_anims: bool = False,
    attacks_return: bool = True,
    anim_dir: Path | None = None,
    seat: str | None = None,   # D10 P2b (separate AI "cavalry"): "rider" writes every clip seated (core/rider.py)
) -> list[dict]:
    """write_anims (v0.6.0, added by a separate AI): also write each clip as a Pharaoh .anim (humanoid01, 20 fps) to
    <out_dir>/pharaoh, with clips.json listing them for the unit editor. anim_dir (A3, separate AI): write them there
    instead (the library's clip set folder)."""
    anim_dir = Path(anim_dir) if anim_dir else out_dir / "pharaoh"
    clip_files = sorted(p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS)
    if not clip_files:
        raise FileNotFoundError(f"No .fbx, .glb, .gltf or .bvh clips found in {input_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)

    scene = context.scene
    anim = target_arm.animation_data
    orig_action = anim.action if anim else None
    orig_slot = getattr(anim, "action_slot", None) if anim else None
    orig_pose = {pb.name: (pb.rotation_mode, pb.matrix_basis.copy()) for pb in target_arm.pose.bones}
    orig_sel = list(context.selected_objects)
    orig_active = context.view_layer.objects.active
    orig_range = (scene.frame_start, scene.frame_end)
    orig_frame = scene.frame_current

    results: list[dict] = []
    try:
        for clip in clip_files:
            before = _snapshot()
            try:
                scene.render.fps, scene.render.fps_base = tw_fps, 1.0
                imported = _import_clip(clip)
                source_fps = scene.render.fps / scene.render.fps_base  # the FBX importer switches to the file's rate
                src = next((o for o in imported if o.type == "ARMATURE" and o.animation_data and o.animation_data.action), None)
                # A9 (presets, separate AI): wrong Mixamo download settings, with a plain fix; the character is left out
                dl = mixamo_check.check_clip(context, src or next((o for o in imported if o.type == "ARMATURE"), None),
                                             imported, source_fps, clip.stem)
                if src is None or dl["character"]:
                    results.append({"clip": clip.name, "status": "SKIPPED", "download_notes": dl["notes"],
                                    "reason": dl["notes"][0] if dl["notes"] else "no animated armature in file"})
                    continue
                clip_profile = bone_matcher.profile_for_source(src, profile)   # D7: each clip's own rig
                rig_aligner.auto_align_source_to_target(src, target_arm, clip_profile)
                in_place = (profile_loader.infer_clip_in_place(clip.stem, profile, default_in_place)
                            if auto_detect_in_place else default_in_place)
                stats = retargeter.retarget_action_to_tw_rig(
                    context=context, source_arm=src, target_arm=target_arm, profile=clip_profile,
                    action_name=f"{clip.stem}_TW", extract_root_motion=extract_root_motion, in_place=in_place,
                    match_rest_pose=match_rest_pose, props_follow_hands=props_follow_hands, source_fps=source_fps,
                    tw_fps=tw_fps, weapon_set=weapon_set,
                )
                rig_meshes = {o for o in context.view_layer.objects if o.type == "MESH" and not o.hide_get()
                              and any(m.type == "ARMATURE" and m.object is target_arm for m in o.modifiers)} if include_meshes else set()
                for o in context.view_layer.objects:
                    o.select_set(o is target_arm or o in rig_meshes)
                context.view_layer.objects.active = target_arm
                glb, marker = gltf_exporter.export_staging_glb(
                    context, out_dir, clip.stem, export_animations=True, game_skeleton=game_skeleton)
                res = {"clip": clip.name, "status": "OK", "output_glb": str(glb), "frames": stats["frames"],
                       "source_fps": source_fps, "fps": tw_fps, "source_range": stats["source_range"], "in_place": in_place,
                       "skeleton_marker": marker, "prop_notes": stats["prop_notes"],
                       "bones": bone_matcher.describe(src, clip_profile)[0],
                       "hold_notes": stats.get("hold_notes", []),   # v0.7 (D1, separate AI): what the hold checks changed
                       "download_notes": dl["notes"], "download_fix": dl["fix"]}   # A9 (presets, separate AI)
                if getattr(clip_profile, "match", None) is not None and clip_profile.match.ask_user:
                    res["bones_note"] = f"{clip.name}: bones matched by shape - check the result"
                if write_anims:   # v0.6.0: the game's own clip format, no AssetEditor step
                    act = target_arm.animation_data.action
                    info = anim_export.export_action(context, target_arm, act, anim_dir / f"{anim_export.safe(clip.stem)}.anim",
                                                    attacks_return=attacks_return,
                                                    weapon_bone=anim_export.weapon_bone_for(profile, weapon_set),   # v0.7 (D3)
                                                    seat=seat, weapon=weapon_sets.clip_weapon(profile, weapon_set)
                                                    if seat and props_follow_hands else None)   # D10 P2b (cavalry)
                    if props_follow_hands:   # v0.7 (D1, separate AI): what the clip holds, for the unit editor
                        info["weapon"] = weapon_sets.clip_weapon(profile, weapon_set)
                    res["anim"] = info
                results.append(res)
            except Exception as exc:  # keep going; report per clip
                results.append({"clip": clip.name, "status": "ERROR", "reason": str(exc)})
            finally:
                if anim is None and target_arm.animation_data:
                    anim = target_arm.animation_data
                if anim is not None:
                    anim.action = None
                _remove_new(before)  # imported rig, meshes, materials, images, actions, and this clip's baked action
    finally:
        if anim is not None:
            anim.action = orig_action
            if orig_slot is not None:
                try:
                    anim.action_slot = orig_slot
                except (AttributeError, TypeError, RuntimeError):
                    pass
        for pb in target_arm.pose.bones:
            mode, basis = orig_pose[pb.name]
            pb.rotation_mode = mode
            pb.matrix_basis = basis
        scene.frame_start, scene.frame_end = orig_range
        scene.frame_set(orig_frame)
        for o in context.view_layer.objects:
            o.select_set(o in orig_sel)
        if orig_active is not None and orig_active.name in context.view_layer.objects:
            context.view_layer.objects.active = orig_active

    (out_dir / "batch_report.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    if write_anims:
        anim_export.write_clips_list(anim_dir, [r["anim"] for r in results if r.get("anim")])
    return results
