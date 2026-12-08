"""Join Clips (roadmap D6 part P2): draw + aim + release actions on the TW rig into one fire clip.

Added 8 Dec 2026 by a separate AI (Claude, builder "missile3"), not the add-on's original author. Design:
docs/designs/missile3.md. The joining itself is core/join_clips.py; this is the operator and its few rows, drawn
under Mark Release Here (missile_ui.draw). The settings are join_draw, join_aim, join_release and join_full_draw on
the scene's tw_bridge settings.
"""
import bpy

from .core import anim_export, clip_checks, join_clips, missile, profile_loader


def _sample(context, arm, act, names) -> list:
    """The action's poses on the rig, one per frame: [{bone: matrix_basis}] for the bones in `names`."""
    scene = context.scene
    arm.animation_data.action = act
    f0, f1 = (int(round(x)) for x in act.frame_range)
    out = []
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        out.append({n: arm.pose.bones[n].matrix_basis.copy() for n in names})
    return out


def _key(arm, poses, start: int):
    """Key every pose (pose bones' location, rotation in their own mode, scale) from frame `start`."""
    prev = {}
    for k, pose in enumerate(poses):
        f = start + k
        for n, m in pose.items():
            pb = arm.pose.bones[n]
            pb.matrix_basis = m
            pb.keyframe_insert("location", frame=f, group=n)
            if pb.rotation_mode == "QUATERNION":
                if n in prev and pb.rotation_quaternion.dot(prev[n]) < 0:   # keep neighbouring keys on one side
                    pb.rotation_quaternion = -pb.rotation_quaternion
                prev[n] = pb.rotation_quaternion.copy()
                pb.keyframe_insert("rotation_quaternion", frame=f, group=n)
            elif pb.rotation_mode == "AXIS_ANGLE":
                pb.keyframe_insert("rotation_axis_angle", frame=f, group=n)
            else:
                pb.keyframe_insert("rotation_euler", frame=f, group=n)
            pb.keyframe_insert("scale", frame=f, group=n)


def _base(name: str) -> str:
    return name[:-3] if name.endswith("_TW") else name


def join_actions(context, arm, draw, aim, release, full_draw=True, weapon_set="", profile=None):
    """The joined fire clip as a new action on `arm` (made active): (action, report dict). Raises ValueError when there
    is nothing to join."""
    if release is None:
        raise ValueError("Pick the Release clip (the one that lets go of the arrow, stone or javelin).")
    parts = join_clips.order(draw, aim, release, full_draw)
    names = set()
    for _w, act in parts:
        names |= anim_export.keyed_bones(act)
    names = sorted(n for n in names if n in arm.pose.bones)
    if not names:
        raise ValueError("The chosen clips key none of the TW rig's bones; pick actions made on this rig.")
    if arm.animation_data is None:
        arm.animation_data_create()
    scene = context.scene
    old_frame = scene.frame_current
    kind = missile.kind_of(release.name, release.get("tw_weapon_set", "") or weapon_set, profile)
    # the release moment on the release clip alone: its marker, else the export's guess on it
    marks = missile.markers(release)
    r0 = int(round(release.frame_range[0]))
    r_len = int(round(release.frame_range[1])) - r0 + 1
    if marks:
        rel_k, how = min(max(int(round(marks[0][0])) - r0, 0), r_len - 1), "marked"
    else:
        bones, frames, _info = anim_export.sample_action(context, arm, release)
        t = missile.guess_release(bones, frames, kind)
        if t is None:
            raise ValueError("No release found on the Release clip (no right hand, or too short); mark one with Mark "
                             "Release Here on it first.")
        rel_k, how = int(round(t * anim_export.FPS)), "guessed on the release clip"
    try:
        poses = [_sample(context, arm, act, names) for _w, act in parts]
        joined, starts = join_clips.join(poses)
        start = int(round(parts[0][1].frame_range[0]))
        new = bpy.data.actions.new(f"{_base(release.name)}_fire_TW")
        for key in ("tw_weapon_set",):
            if key in release:
                new[key] = release[key]
        arm.animation_data.action = new
        _key(arm, joined, start)
        which = [w for w, _a in parts].index("release")
        frame = start + starts[which] + rel_k
        new.pose_markers.new(missile.RELEASE_MARKER).frame = frame
    finally:
        scene.frame_set(old_frame)
    secs = (len(joined) - 1) / anim_export.FPS
    t_rel = (frame - start) / anim_export.FPS
    bones, frames, _info = anim_export.sample_action(context, arm, new)
    checks = clip_checks.missile(bones, frames, "fire", kind, t_rel)
    gap = (checks.get("loop") or {}).get("gap_cm")
    rep = {"parts": [(w, a.name) for w, a in parts], "frames": len(joined), "seconds": secs, "release": t_rel,
           "release_how": how, "kind": kind, "loop_gap_cm": gap, "starts": starts, "start": start, "release_frame": frame}
    return new, rep


class TWBRIDGE_OT_join_fire_clip(bpy.types.Operator):
    """Added by a separate AI (D6 round 5, missile3)."""
    bl_idname = "tw_bridge.join_fire_clip"
    bl_label = "Join into Fire Clip"
    bl_description = ("Put the chosen Draw, Aim and Release actions end to end as one new fire clip on the TW rig "
                      "(<release>_fire), with a short cross-fade at each seam and the release clip's RELEASE marker "
                      "carried over (guessed on the release clip if it has none). Start at Full Draw puts the release "
                      "first so the clip starts and ends at full draw, like the game's own fire clips")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.tw_bridge
        arm = props.target_armature
        if arm is None:
            self.report({"ERROR"}, "Set the Target Rig (TW) first.")
            return {"CANCELLED"}
        try:
            prof = profile_loader.load_skeleton_profile(bpy.path.abspath(props.custom_skeleton_map)
                                                        if props.custom_skeleton_map else "")
        except (OSError, ValueError):
            prof = None
        try:
            new, rep = join_actions(context, arm, props.join_draw, props.join_aim, props.join_release,
                                    props.join_full_draw, props.weapon_set, prof)
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        gap = rep["loop_gap_cm"]
        loop = ("" if gap is None else f"; the hands end {gap:.0f} cm from where they start"
                + (" (it will jump when it loops: trim the clips or try Start at Full Draw)" if gap > clip_checks.LOOP_CM else ""))
        self.report({"WARNING"} if gap is not None and gap > clip_checks.LOOP_CM else {"INFO"},
                    f"Made {new.name} from {' + '.join(n for _w, n in rep['parts'])}: {rep['seconds']:.2f} s, "
                    f"{missile.WHAT.get(rep['kind'], 'the shot')} leaves at {rep['release']:.2f} s ({rep['release_how']})"
                    f"{loop}. Export it with Export Pharaoh Animation.")
        return {"FINISHED"}


def draw(box):
    """The Join Clips rows (under Mark Release Here)."""
    props = getattr(bpy.context.scene, "tw_bridge", None)
    if props is None or not hasattr(props, "join_release"):
        return
    sub = box.box()
    sub.label(text="Join Clips: draw + aim + release into one fire clip", icon="NLA")
    sub.prop(props, "join_draw")
    sub.prop(props, "join_aim")
    sub.prop(props, "join_release")
    row = sub.row(align=True)
    row.prop(props, "join_full_draw")
    row.operator("tw_bridge.join_fire_clip", icon="NLA_PUSHDOWN")


CLASSES = (TWBRIDGE_OT_join_fire_clip,)
