"""Faction colours marked for you (round 10): Auto Faction Colours, Mark Selected Faces, preview colour sets.

Added 9 Dec 2026 by a separate AI (Claude, builder "factioncolours"), not the add-on's original author. See
docs/designs/factioncolours.md and core/faction_colours.py. Sits in the "Pharaoh look" box under the 0.5.8 faction
paint buttons, which stay for touch-ups. Untested in game.
"""
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty

from .core import ca_import, faction_colours as fc, look

TEXT = "TW Faction Colours"


def _colours(props):
    return (props.faction_primary, props.faction_secondary, props.faction_tertiary)


def _own_meshes(context):
    obs = [o for o in context.selected_objects if o.type == "MESH" and not o.get(ca_import.REF)]
    ob = context.active_object
    if not obs and ob is not None and ob.type == "MESH" and not ob.get(ca_import.REF):
        obs = [ob]
    return obs


def _show(context, obs):
    props = context.scene.tw_bridge
    for o in obs:
        look.set_preview(o, True, _colours(props))
    fc.sync_preview(obs)
    for area in context.screen.areas if context.screen else []:
        if area.type == "VIEW_3D" and area.spaces.active.shading.type in ("SOLID", "WIREFRAME"):
            area.spaces.active.shading.type = "MATERIAL"


def _text(lines):
    t = bpy.data.texts.get(TEXT) or bpy.data.texts.new(TEXT)
    t.clear()
    t.write("Faction colours (Unit Bridge, round 10)\n\n" + "\n".join(lines) + "\n")


class TWBRIDGE_OT_faction_auto(bpy.types.Operator):
    """Added by a separate AI (round 10, builder "factioncolours")."""
    bl_idname = "tw_bridge.faction_auto"
    bl_label = "Auto Faction Colours"
    bl_description = ("Mark where the selected meshes take the faction's colours: from CA's own masks where CA's parts "
                      "(Import CA Model, the unit you copy) are in the scene, else cloth-like material names. Each "
                      "material's TW Mask is made or overwritten there and kept in the .blend; the preview turns on")
    bl_options = {"REGISTER", "UNDO"}
    grey: BoolProperty(name="Grey Under Faction Colour", default=True,
                       description="Export makes the colour under the faction colour grey, as CA's is (else your "
                                   "colour multiplies with the faction's)")
    reach: FloatProperty(name="Reach", default=fc.REACH, min=0.005, max=0.5, unit="LENGTH",
                         description="How far CA's part may be from yours for its mask to count")

    def execute(self, context):
        obs = _own_meshes(context)
        if not obs:
            self.report({"ERROR"}, "Select your unit's mesh(es) (CA reference parts are only read).")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        try:
            notes, marked = fc.auto(context, obs, self.reach, self.grey)
        except Exception as exc:
            self.report({"ERROR"}, f"Auto Faction Colours failed: {exc}")
            return {"CANCELLED"}
        _show(context, obs)
        _text(notes)
        self.report({"INFO"}, f"Faction colours: {marked} material(s) marked; " + "; ".join(notes)[:300]
                    + f" (all in the Text Editor, '{TEXT}')")
        return {"FINISHED"}


class TWBRIDGE_OT_faction_mark(bpy.types.Operator):
    """Added by a separate AI (round 10, builder "factioncolours")."""
    bl_idname = "tw_bridge.faction_mark"
    bl_label = "Mark Selected Faces"
    bl_description = ("Edit Mode: the selected faces take this faction colour (their whole area in the TW Mask, one "
                      "colour only); Clear takes it away. L selects a linked piece")
    bl_options = {"REGISTER", "UNDO"}
    channel: EnumProperty(items=[("PRIMARY", "Primary", "The faction's first colour (red in the mask)"),
                                 ("SECONDARY", "Second", "The faction's second colour (green)"),
                                 ("TERTIARY", "Third", "The faction's third colour (blue)"),
                                 ("CLEAR", "Clear", "No faction colour")])
    grey: BoolProperty(name="Grey Under Faction Colour", default=True,
                       description="Export makes the colour under the faction colour grey, as CA's is")

    def execute(self, context):
        obs = [o for o in (context.objects_in_mode or []) if o.type == "MESH"] if context.mode == "EDIT_MESH" else []
        if not obs:
            self.report({"ERROR"}, "Go to Edit Mode on your mesh and select the faces first (L picks a linked piece).")
            return {"CANCELLED"}
        bpy.ops.object.mode_set(mode="OBJECT")      # the face selection reaches the mesh data
        notes, faces_n = [], 0
        try:
            for o in obs:
                faces = [p.index for p in o.data.polygons if p.select]
                if faces:
                    faces_n += len(faces)
                    notes += fc.mark_faces(o, self.channel, faces, self.grey)
        finally:
            bpy.ops.object.mode_set(mode="EDIT")
        if not faces_n:
            self.report({"ERROR"}, "No faces selected.")
            return {"CANCELLED"}
        _show(context, obs)
        self.report({"INFO"}, f"{faces_n} face(s): " + "; ".join(notes)[:300])
        return {"FINISHED"}


class TWBRIDGE_OT_faction_preset(bpy.types.Operator):
    """Added by a separate AI (round 10, builder "factioncolours")."""
    bl_idname = "tw_bridge.faction_preset"
    bl_label = "Faction Colour Set"
    bl_description = "Preview in this faction's army colours (faction_uniform_colours, as the game tints its soldiers)"
    bl_options = {"REGISTER", "UNDO"}
    preset: StringProperty()

    def execute(self, context):
        name, cols = fc.PRESETS.get(self.preset, (None, None))
        if cols is None:
            return {"CANCELLED"}
        _set(context, cols)
        self.report({"INFO"}, f"Preview colours: {name}")
        return {"FINISHED"}


def _set(context, cols):
    props = context.scene.tw_bridge
    props.faction_primary, props.faction_secondary, props.faction_tertiary = (fc.srgb255_to_linear(c) for c in cols)
    fc.sync_preview(context.scene.objects)


_ITEMS = []   # Blender needs the enum items kept alive


def _game_items(self, context):
    _ITEMS[:] = [(f["key"], f.get("name") or f["key"], f["key"]) for f in fc.editor_factions()] or \
        [("NONE", "No list yet (open the unit editor once)", "")]
    return _ITEMS


class TWBRIDGE_OT_faction_game(bpy.types.Operator):
    """Added by a separate AI (round 10, builder "factioncolours")."""
    bl_idname = "tw_bridge.faction_game"
    bl_label = "Game Faction"
    bl_description = ("Preview in a game faction's own army colours (the list the unit editor saves in its out folder, "
                      "faction_colours.json; set the Unit Editor Folder in the add-on's preferences)")
    bl_options = {"REGISTER", "UNDO"}
    bl_property = "faction"
    faction: EnumProperty(items=_game_items)

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        f = next((x for x in fc.editor_factions() if x["key"] == self.faction), None)
        if f is None:
            self.report({"WARNING"}, "No faction list from the unit editor yet.")
            return {"CANCELLED"}
        _set(context, f["army"])
        self.report({"INFO"}, f"Preview colours: {f.get('name') or f['key']}")
        return {"FINISHED"}


def draw(box, context):
    """Rows in the Pharaoh look box."""
    col = box.column(align=True)
    col.label(text="Faction colours, marked for you", icon="COLOR")
    col.operator("tw_bridge.faction_auto", icon="AUTO")
    row = col.row(align=True)
    row.label(text="Faces:")
    for ch, lab in (("PRIMARY", "1st"), ("SECONDARY", "2nd"), ("TERTIARY", "3rd"), ("CLEAR", "Clear")):
        row.operator("tw_bridge.faction_mark", text=lab).channel = ch
    keys = list(fc.PRESETS)
    for i in range(0, len(keys), 4):          # the playable leaders' colours, four a row; the magnifier: any faction
        row = col.row(align=True)
        for key in keys[i:i + 4]:
            row.operator("tw_bridge.faction_preset", text=fc.PRESETS[key][0]).preset = key
        if i + 4 >= len(keys):
            row.operator("tw_bridge.faction_game", text="", icon="VIEWZOOM")


CLASSES = (TWBRIDGE_OT_faction_auto, TWBRIDGE_OT_faction_mark, TWBRIDGE_OT_faction_preset, TWBRIDGE_OT_faction_game)
