"""Break-up Pieces and Export Break-up (roadmap D10 P3, part P1c: your chariot's break-up).

Added 8 Dec 2026 by a separate AI (Claude, builder "breakup"), not the add-on's original author. See
core/chariot_breakup.py and docs/designs/breakup.md. Drawn in the "Your chariot body" box (chariot_body_ui.draw).
"""
from pathlib import Path

import bpy
from bpy.props import BoolProperty, StringProperty

from .core import chariot_body, chariot_breakup, chariot_wreck, gltf_exporter


def _rig(context):
    objs = list(context.selected_objects) + ([context.active_object] if context.active_object else [])
    rig = chariot_body.chariot_rig_of(objs)
    if rig is None:   # a selected break-up piece knows its rig
        name = next((o.get(chariot_breakup.RIG) for o in objs if chariot_breakup.PIECE in o), None)
        rig = bpy.data.objects.get(name) if name else None
    return rig


class TWBRIDGE_OT_chariot_breakup_pieces(bpy.types.Operator):
    """Added by a separate AI (round 9, builder "breakup": D10 P3 part P1c)."""
    bl_idname = "tw_bridge.chariot_breakup_pieces"
    bl_label = "Break-up Pieces"
    bl_description = ("Cut your chariot into the pieces CA's chariot flies apart into when it is destroyed: each part of "
                      "your chariot goes to the nearest of CA's pieces, one object per piece in 'Your break-up'. Play "
                      "the timeline to watch them fly as CA's do. You may edit the pieces before Export Break-up")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        rig = _rig(context)
        if rig is None:
            self.report({"ERROR"}, "Select the chariot rig (made by Import CA Chariot) or one of its meshes.")
            return {"CANCELLED"}
        try:
            pieces, notes = chariot_breakup.make_pieces(context, rig)
        except (chariot_body.ChariotError, chariot_breakup.BreakupError, ValueError) as exc:
            self.report({"ERROR"}, f"Break-up Pieces: {exc}")
            return {"CANCELLED"}
        bones = len({int(o[chariot_breakup.PIECE]) for o in pieces})
        msg = (f"{len(pieces)} pieces on {bones} of CA's break-up bones in '{chariot_breakup.COLLECTION} ({rig.name})'; "
               "play the timeline from frame 1 to watch them fly")
        self.report({"INFO"}, msg + ("; " + "; ".join(notes) if notes else "."))
        return {"FINISHED"}


class TWBRIDGE_OT_export_chariot_breakup(bpy.types.Operator):
    """Added by a separate AI (round 9, builder "breakup": D10 P3 part P1c)."""
    bl_idname = "tw_bridge.export_chariot_breakup"
    bl_label = "Export Break-up"
    bl_description = ("Write your chariot's break-up (the pieces that fly when it is destroyed) as <name>_destruct next "
                      "to Export Chariot Body's files, flying with CA's break-up clip; and the wreck where the pieces "
                      "land. Without pieces it cuts your chariot by CA's pieces first (Break-up Pieces). The unit editor "
                      "uses it when its pieces fit CA's break-up of the unit's chariot; otherwise CA's stays")
    bl_options = {"REGISTER"}
    name: StringProperty(name="Name", description="File name of your chariot (empty: Export Name), as for Export "
                         "Chariot Body", default="")
    wreck: BoolProperty(name="Wreck where the pieces land", default=True,
                        description="Also write the wreck as your pieces lie at the end of the flight (CA's wrecks are "
                        "made so). A wreck written by Export Wreck is never replaced")

    def execute(self, context):
        props = context.scene.tw_bridge
        rig = _rig(context)
        if rig is None:
            self.report({"ERROR"}, "Select the chariot rig (made by Import CA Chariot) or one of its meshes.")
            return {"CANCELLED"}
        stem = gltf_exporter.safe_stem(self.name or props.export_name or rig.name)
        folder = Path(bpy.path.abspath(props.output_dir)) / "chariot"
        try:
            res = chariot_breakup.export_breakup(context, rig, folder, stem, wreck=self.wreck)
        except (chariot_body.ChariotError, chariot_breakup.BreakupError, chariot_wreck.WreckError, ValueError) as exc:
            self.report({"ERROR"}, f"Export Break-up: {exc}")
            return {"CANCELLED"}
        msg = (f"Wrote {Path(res['path']).name}: {len(res['pieces'])} pieces on {len(res['bones_used'])} of CA's "
               f"{res['bones']} break-up bones")
        if res.get("made_pieces"):
            msg += f" (cut by CA's pieces now; see '{chariot_breakup.COLLECTION} ({rig.name})', hidden)"
        w = res.get("wreck")
        if w and w.get("path"):
            msg += f", and {Path(w['path']).name} where they land"
        elif w and w.get("skipped"):
            msg += f"; {w['skipped']}"
        self.report({"WARNING"} if res["warnings"] else {"INFO"},
                    msg + ("; " + "; ".join(res["warnings"][:2]) if res["warnings"] else "."))
        return {"FINISHED"}


def draw(box):
    row = box.row(align=True)
    row.operator("tw_bridge.chariot_breakup_pieces", icon="MOD_EXPLODE")
    row.operator("tw_bridge.export_chariot_breakup", icon="EXPORT")


CLASSES = (TWBRIDGE_OT_chariot_breakup_pieces, TWBRIDGE_OT_export_chariot_breakup)
