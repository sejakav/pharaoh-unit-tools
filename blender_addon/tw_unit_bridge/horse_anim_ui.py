"""Horse clips of your own (D10 P3, part P1): Import CA Horse Clip, Retarget Quadruped Clip, Export as Horse.

Added 8 Dec 2026 by a separate AI (Claude, builder "horseanim"), not the add-on's original author. See
docs/designs/horseanim.md and core/horse_clip.py. Untested in game.

On the horse rig (Add Pharaoh Horse Rig): Import CA Horse Clip makes one of CA's horse clips (the unit editor's "Copy
CA's horse for Blender" copies a few) an action to edit; Export Pharaoh Animation with "Who moves: Horse" writes it
back as a horse01 clip with CA's length and path kept, for the unit editor's "Horse clips". Retarget Quadruped Clip
brings another four-legged rig's action (the Source Rig's) onto the horse rig.

Round 9 (a separate AI, Claude, builder "beastclips"; docs/designs/beastclips.md): the same on the ox and camel rigs
(Add Pharaoh Ox / Camel Rig): the import button reads Import CA Ox Clip / Import CA Camel Clip there, Who moves keeps
its value HORSE (now labelled "Horse, ox or camel"), and the export writes an oxen01 / camel01 clip. Untested in game.
"""
from pathlib import Path

import bpy
from bpy.props import StringProperty
from bpy_extras.io_utils import ImportHelper

from .core import anim_export, horse_clip


def horse_on(props) -> bool:
    """The scene's Who moves choice is Horse (round 9: Horse, ox or camel)."""
    return getattr(props, "clip_body", "FOOT") == "HORSE"


def _word(arm) -> str:
    """Round 9 (beastclips): 'horse', 'ox' or 'camel' for the rig."""
    return horse_clip.word(horse_clip.mount_of(arm))


def _who(arm) -> str:
    """Round 9: how the Who moves choice reads for this rig's clips ('Horse' on the horse rig, as before)."""
    return "Horse" if horse_clip.mount_of(arm) in ("", "horse01") else "Horse, ox or camel"


class TWBRIDGE_OT_import_ca_horse_clip(bpy.types.Operator, ImportHelper):
    """Added by a separate AI (round 8, builder "horseanim")."""
    bl_idname = "tw_bridge.import_ca_horse_clip"
    bl_label = "Import CA Mount Clip"   # round 9 (beastclips): the button reads Import CA Horse / Ox / Camel Clip
    bl_description = ("Read one of CA's horse, ox or camel clips (a horse01 / oxen01 / camel01 .anim: the unit editor's "
                      "Copy CA's horse (mount) for Blender puts some in its clips folder) onto that animal's rig as an "
                      "action to edit. Its length and path are kept when you export it with Who moves: Horse, ox or "
                      "camel, so riders and chariots stay in step")
    filename_ext = ".anim"
    filter_glob: StringProperty(default="*.anim", options={"HIDDEN"})

    def execute(self, context):
        props = context.scene.tw_bridge
        arm = props.target_armature
        if not horse_clip.is_mount_rig(arm):   # round 9 (beastclips): the ox and camel rigs too
            self.report({"ERROR"}, "Import CA Mount Clip: the Target Rig must be the horse, ox or camel (Add Pharaoh "
                                   "Horse / Ox / Camel Rig).")
            return {"CANCELLED"}
        W = _word(arm).capitalize()
        path = Path(bpy.path.abspath(self.filepath))
        try:
            act, clip = horse_clip.import_clip(context, arm, path.read_bytes(), path.stem)
        except (OSError, horse_clip.HorseClipError) as exc:
            self.report({"ERROR"}, f"Import CA {W} Clip: {path.name}: {exc}")
            return {"CANCELLED"}
        n = len(clip["frames"])
        context.scene.frame_start, context.scene.frame_end = 1, n
        context.scene.frame_set(1)
        props.clip_body = "HORSE"
        self.report({"INFO"}, f"{act.name}: {n} frames ({(n - 1) / clip['fps']:.2f} s) on the {_word(arm)} rig. Edit it "
                              f"without changing its length (frames 1-{n}), then Export Pharaoh Animation (Who moves: "
                              f"{_who(arm)}).")
        return {"FINISHED"}


class TWBRIDGE_OT_retarget_quadruped(bpy.types.Operator):
    """Added by a separate AI (round 8, builder "horseanim")."""
    bl_idname = "tw_bridge.retarget_quadruped"
    bl_label = "Retarget Quadruped Clip"
    bl_description = ("Bring the Source Rig's active action (another four-legged animal's rig: a horse pack, a Rigify "
                      "quadruped) onto the horse rig: hips, back, neck, head, tail and the four legs are found by shape "
                      "and name. A first pass: check the legs in the viewport. The unit editor fits it to CA's length "
                      "and path of each horse action it fills")

    def execute(self, context):
        props = context.scene.tw_bridge
        src, dst = props.source_armature, props.target_armature
        act = src.animation_data.action if src is not None and src.animation_data else None
        if not horse_clip.is_mount_rig(dst):   # round 9 (beastclips): the ox and camel rigs too
            self.report({"ERROR"}, "Retarget Quadruped Clip: the Target Rig must be the horse, ox or camel (Add Pharaoh "
                                   "Horse / Ox / Camel Rig).")
            return {"CANCELLED"}
        if src is None or act is None:
            self.report({"ERROR"}, "Retarget Quadruped Clip: set the Source Rig (the other animal) with an active action.")
            return {"CANCELLED"}
        try:
            new, match = horse_clip.retarget(context, src, dst, act, name=f"{act.name}_{_word(dst)}")
        except horse_clip.HorseClipError as exc:
            self.report({"ERROR"}, f"Retarget Quadruped Clip: {exc}")
            return {"CANCELLED"}
        props.clip_body = "HORSE"
        n = int(round(new.frame_range[1] - new.frame_range[0])) + 1
        context.scene.frame_start, context.scene.frame_end = 1, n
        notes = "; ".join(match.get("notes") or [])
        self.report({"WARNING"} if match.get("missing") else {"INFO"},
                    f"{new.name}: {n} frames on the {_word(dst)} rig, {len(match['map'])} {_word(dst)} bones matched"
                    + (f" ({notes})" if notes else "") + f". Check the legs, then Export Pharaoh Animation (Who moves: "
                    f"{_who(dst)}).")
        return {"FINISHED"}


def export(op, context, folder) -> set:
    """Export Pharaoh Animation for Who moves: Horse (called by that operator). Writes <folder>/<action>.anim and
    clips.json."""
    props = context.scene.tw_bridge
    arm = props.target_armature
    act = arm.animation_data.action if arm and arm.animation_data else None
    if act is None:
        op.report({"ERROR"}, f"The {_word(arm)} rig needs an active action (Import CA {_word(arm).capitalize()} Clip first).")
        return {"CANCELLED"}
    name = anim_export.safe(act.name)
    try:
        info = horse_clip.export(context, arm, act, folder / f"{name}.anim")
        horse_clip.write_clips(folder, [info])
    except horse_clip.HorseClipError as exc:
        op.report({"ERROR"}, f"Export refused: {exc}")
        return {"CANCELLED"}
    op.report({"INFO"}, f"Wrote {name}.anim ({horse_clip.describe(info)}).")
    return {"FINISHED"}


def mismatch(props) -> str:
    """'' when Who moves suits the Target Rig, else the plain reason Export Pharaoh Animation refuses."""
    horse = horse_clip.is_mount_rig(props.target_armature)   # round 9 (beastclips): the ox and camel rigs too
    if horse_on(props) and not horse:
        return ("Who moves is Horse, but the Target Rig is the soldier's: set Who moves back, or use Add Pharaoh Horse "
                "Rig for horse clips")
    if horse and not horse_on(props):
        sk = horse_clip.mount_of(props.target_armature)
        if sk != "horse01":
            w = horse_clip.word(sk)
            return f"the Target Rig is the {w} ({sk}): set Who moves to Horse, ox or camel to export {w} clips"
        return "the Target Rig is the horse (horse01): set Who moves to Horse to export a horse clip"
    return ""


def draw(box, context):
    """Under Who moves (Animation panel): the horse rig's buttons and where the active clip came from."""
    props = context.scene.tw_bridge
    arm = props.target_armature
    if not (horse_clip.is_mount_rig(arm) or horse_on(props)):   # round 9: the ox and camel rigs too
        return
    row = box.row(align=True)
    row.operator("tw_bridge.import_ca_horse_clip", text=f"Import CA {_word(arm).capitalize()} Clip", icon="IMPORT")
    row.operator("tw_bridge.retarget_quadruped", text="Retarget Quadruped", icon="ARMATURE_DATA")
    act = arm.animation_data.action if arm is not None and arm.animation_data else None
    src = horse_clip.source_of(act)
    if src:
        box.label(text=f"From CA's {src['name']}: frames 1-{src['frames']} ({src['seconds']:.2f} s), length and path "
                       "kept", icon="LINKED")
    elif act is not None and horse_clip.is_mount_rig(arm):
        box.label(text="No CA clip behind this action: the unit editor fits it to CA's", icon="INFO")


CLASSES = (TWBRIDGE_OT_import_ca_horse_clip, TWBRIDGE_OT_retarget_quadruped)
