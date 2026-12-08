"""Mark Release Here and Guess Release (roadmap D6, missile units, part P1).

Added 8 Dec 2026 by a separate AI (Claude, builder "missile"), not the add-on's original author. See core/missile.py.
"""
import bpy

from . import join_ui   # D6 round 5 (separate AI, missile3)
from .core import anim_export, missile, profile_loader


def _action(context):
    arm = context.scene.tw_bridge.target_armature
    return arm, (arm.animation_data.action if arm and arm.animation_data else None)


def _clear(act):
    for m in [m for m in act.pose_markers if m.name.strip().upper().startswith(missile.RELEASE_MARKER)]:
        act.pose_markers.remove(m)


class TWBRIDGE_OT_mark_release(bpy.types.Operator):
    """Added by a separate AI (D6)."""
    bl_idname = "tw_bridge.mark_release"
    bl_label = "Mark Release Here"
    bl_description = ("Mark the current frame as the moment the arrow, stone or javelin leaves the hand (a pose marker "
                      "named RELEASE on the TW rig's action). The game launches the shot there and hides the one in "
                      "the hand; without a mark the export guesses it from the right hand's fastest move")

    def execute(self, context):
        _arm, act = _action(context)
        if act is None:
            self.report({"ERROR"}, "The Target Rig (TW) needs an active action.")
            return {"CANCELLED"}
        _clear(act)
        act.pose_markers.new(missile.RELEASE_MARKER).frame = context.scene.frame_current
        secs = (context.scene.frame_current - act.frame_range[0]) / anim_export.FPS
        self.report({"INFO"}, f"Release marked at frame {context.scene.frame_current} ({secs:.2f} s into {act.name}).")
        return {"FINISHED"}


class TWBRIDGE_OT_guess_release(bpy.types.Operator):
    """Added by a separate AI (D6)."""
    bl_idname = "tw_bridge.guess_release"
    bl_label = "Guess Release"
    bl_description = ("Put the RELEASE marker where the export would guess it: the right hand's fastest move, a little "
                      "before it for a bow (the string hand flies back after letting go), a little after for a throw "
                      "or a sling. Drag it on the timeline if it looks wrong")

    def execute(self, context):
        props = context.scene.tw_bridge
        arm, act = _action(context)
        if act is None:
            self.report({"ERROR"}, "The Target Rig (TW) needs an active action.")
            return {"CANCELLED"}
        bones, frames, _info = anim_export.sample_action(context, arm, act)
        try:
            prof = profile_loader.load_skeleton_profile(bpy.path.abspath(props.custom_skeleton_map) if props.custom_skeleton_map else "")
        except (OSError, ValueError):
            prof = None
        kind = missile.kind_of(act.name, act.get("tw_weapon_set", "") or props.weapon_set, prof)
        t = missile.guess_release(bones, frames, kind)
        if t is None:
            self.report({"WARNING"}, "No release found (the rig has no right hand, or the clip is too short).")
            return {"CANCELLED"}
        _clear(act)
        act.pose_markers.new(missile.RELEASE_MARKER).frame = int(round(act.frame_range[0])) + int(round(t * anim_export.FPS))
        self.report({"INFO"}, f"Release ({kind}) marked at {t:.2f} s into {act.name}.")
        return {"FINISHED"}


def draw(box):
    """The Mark Release Here row, under Mark Impact Here."""
    row = box.row(align=True)
    row.operator("tw_bridge.mark_release", icon="MARKER_HLT")
    row.operator("tw_bridge.guess_release", text="Guess", icon="MARKER")
    props = getattr(bpy.context.scene, "tw_bridge", None)   # round 3 (separate AI, missile2)
    if props is not None and hasattr(props, "missile_face_forward"):
        box.prop(props, "missile_face_forward")
    join_ui.draw(box)   # D6 round 5 (separate AI, missile3): Join Clips


CLASSES = (TWBRIDGE_OT_mark_release, TWBRIDGE_OT_guess_release, *join_ui.CLASSES)   # join_ui: round 5 (missile3)
