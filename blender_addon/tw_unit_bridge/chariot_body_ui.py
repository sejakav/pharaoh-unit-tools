"""Import CA Chariot and Export Chariot Body (roadmap D10 P3, part P0).

Added 8 Dec 2026 by a separate AI (Claude, builder "chariotbody"), not the add-on's original author. See
core/chariot_body.py and docs/designs/chariotbody.md.
"""
from pathlib import Path

import bpy
from bpy.props import StringProperty

from .core import chariot_body, chariot_tex, chariot_wreck, gltf_exporter
from . import chariot_breakup_ui   # round 9 (separate AI, breakup): your chariot's break-up


class TWBRIDGE_OT_import_ca_chariot(bpy.types.Operator):
    """Added by a separate AI (D10 P3, chariot body)."""
    bl_idname = "tw_bridge.import_ca_chariot"
    bl_label = "Import CA Chariot"
    bl_description = ("Start your own chariot from one of CA's: pick the chariot.json the unit editor's \"Copy chariot "
                      "for Blender\" wrote (or a chariot .rigid_model_v2 with its tech skeleton next to it). You get "
                      "the chariot's own rig (wheels, pole, crew and horse attach points where CA put them) and CA's "
                      "chariot as meshes of yours to reshape and repaint")
    bl_options = {"REGISTER", "UNDO"}
    filter_glob: StringProperty(default="*.json;*.rigid_model_v2", options={"HIDDEN"})
    filepath: StringProperty(subtype="FILE_PATH", options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            rig, meshes, notes = chariot_body.import_chariot(context, self.filepath)
        except (chariot_body.ChariotError, ValueError, OSError) as exc:
            self.report({"ERROR"}, f"Import CA Chariot: {exc}")
            return {"CANCELLED"}
        msg = (f"{rig.name}: {len(rig.data.bones)} bones and {len(meshes)} mesh(es) of yours in "
               f"'{chariot_body.COLLECTION}'. Keep the bones where they are; reshape, add and repaint the meshes")
        self.report({"WARNING"} if notes else {"INFO"}, msg + ("; " + "; ".join(notes[:3]) if notes else "."))
        return {"FINISHED"}


class TWBRIDGE_OT_export_chariot_body(bpy.types.Operator):
    """Added by a separate AI (D10 P3, chariot body)."""
    bl_idname = "tw_bridge.export_chariot_body"
    bl_label = "Export Chariot Body"
    bl_description = ("Write your chariot (the meshes on the chariot rig) as a Pharaoh model on CA's chariot skeleton, "
                      "with CA's detail levels, into <Output>/chariot/, plus a _chariot.json for the unit editor's "
                      "\"Your chariot body\". Select the chariot rig or one of its meshes")
    bl_options = {"REGISTER"}
    name: StringProperty(name="Name", description="File name of your chariot (empty: Export Name)", default="")

    def execute(self, context):
        props = context.scene.tw_bridge
        rig = chariot_body.chariot_rig_of(list(context.selected_objects) + ([context.active_object]
                                                                            if context.active_object else []))
        if rig is None:
            self.report({"ERROR"}, "Select the chariot rig (made by Import CA Chariot) or one of its meshes.")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        stem = gltf_exporter.safe_stem(self.name or props.export_name or rig.name)
        out = Path(bpy.path.abspath(props.output_dir)) / "chariot" / f"{stem}.rigid_model_v2"
        try:
            res = chariot_body.export_chariot(context, rig, out)
        except (chariot_body.ChariotError, ValueError) as exc:
            self.report({"ERROR"}, f"Export Chariot Body: {exc}")
            return {"CANCELLED"}
        lods = ", ".join(f"{l['triangles']:,} at {l['distance']:g} m" for l in res["lods"])
        msg = f"Wrote {out.name} ({lods}) and {Path(res['manifest']).name} on {res['bones']} CA bones"
        if res.get("textures"):   # round 8 (separate AI, chariottex): your own textures
            msg += f", and your textures ({len(res['textures']['files'])} files, {res['textures']['size']} px)"
        self.report({"WARNING"} if res["warnings"] else {"INFO"},
                    msg + ("; " + "; ".join(res["warnings"][:3]) if res["warnings"] else "."))
        return {"FINISHED"}


class TWBRIDGE_OT_export_chariot_wreck(bpy.types.Operator):
    """Added by a separate AI (round 8, builder "chariottex": D10 P3 part P1b, your own wreck)."""
    bl_idname = "tw_bridge.export_chariot_wreck"
    bl_label = "Export Wreck"
    bl_description = ("Write your chariot as the wreck the game leaves on the field when it is destroyed: the chariot's "
                      "meshes as they are posed now (pose the chariot rig to tip it over or drop a wheel, or leave it "
                      "standing), without bones, as <name>_destroyed next to Export Chariot Body's files. The unit "
                      "editor uses it only if it matches the format of CA's wreck; otherwise CA's wreck stays")
    bl_options = {"REGISTER"}
    name: StringProperty(name="Name", description="File name of your chariot (empty: Export Name), as for Export "
                         "Chariot Body", default="")

    def execute(self, context):
        props = context.scene.tw_bridge
        rig = chariot_body.chariot_rig_of(list(context.selected_objects) + ([context.active_object]
                                                                            if context.active_object else []))
        if rig is None:
            self.report({"ERROR"}, "Select the chariot rig (made by Import CA Chariot) or one of its meshes.")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        stem = gltf_exporter.safe_stem(self.name or props.export_name or rig.name)
        folder = Path(bpy.path.abspath(props.output_dir)) / "chariot"
        try:
            res = chariot_wreck.export_wreck(context, rig, folder, stem)
        except (chariot_body.ChariotError, chariot_wreck.WreckError, ValueError) as exc:
            self.report({"ERROR"}, f"Export Wreck: {exc}")
            return {"CANCELLED"}
        lods = ", ".join(f"{l['triangles']:,} at {l['distance']:g} m" for l in res["lods"])
        msg = f"Wrote {Path(res['path']).name} ({lods}), no bones"
        self.report({"WARNING"} if res["warnings"] else {"INFO"},
                    msg + ("; " + "; ".join(res["warnings"][:2]) if res["warnings"] else "."))
        return {"FINISHED"}


def draw(layout):
    """The "Your chariot body" box (panel 3)."""
    box = layout.box()
    box.label(text="Your chariot body", icon="AUTO")
    row = box.row(align=True)
    row.operator("tw_bridge.import_ca_chariot", icon="IMPORT")
    row.operator("tw_bridge.export_chariot_body", icon="EXPORT")
    # round 8 (separate AI, chariottex): your own textures (a checkbox kept on the chariot rig) and your own wreck
    ctx = bpy.context
    rig = chariot_body.chariot_rig_of(list(getattr(ctx, "selected_objects", None) or [])
                                      + ([ctx.active_object] if getattr(ctx, "active_object", None) else []))
    row = box.row(align=True)
    if rig is not None and chariot_tex.ROOT_PROP in rig:
        row.prop(rig, f'["{chariot_tex.ROOT_PROP}"]', text="My own textures")
    row.operator("tw_bridge.export_chariot_wreck", icon="MOD_EXPLODE")
    chariot_breakup_ui.draw(box)   # round 9 (separate AI, breakup): Break-up Pieces, Export Break-up


CLASSES = (TWBRIDGE_OT_import_ca_chariot, TWBRIDGE_OT_export_chariot_body, TWBRIDGE_OT_export_chariot_wreck,
           *chariot_breakup_ui.CLASSES)   # round 9 (separate AI, breakup)
