"""CA's parts library box and Import CA Part (round 10).

Added 8 Dec 2026 by a separate AI (Claude, builder "armoury"), not the add-on's original author. See core/armoury.py
and docs/designs/armoury.md. The box sits in "Armour on CA's bodies": the parts the unit editor copied (section 8,
CA's parts library, Copy for Blender) as a picture grid with a search, and Import CA Part.
"""
from pathlib import Path

import bpy
import bpy.utils.previews
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty

from .core import armoury

_PREVIEWS = None
_ITEMS = []        # Blender needs the enum items kept alive (a callback's list may be freed otherwise)
_CACHE = {"folder": None, "entries": []}


def _prefs_folder() -> str:
    from . import library_ui
    p = library_ui.prefs()
    return getattr(p, "phar_scan_folder", "") if p is not None else ""


def library_folder(s) -> Path | None:
    f = (s.folder or "").strip()
    return Path(bpy.path.abspath(f)) if f else armoury.default_folder(_prefs_folder())


def entries(s, refresh=False) -> list[dict]:
    folder = library_folder(s)
    key = str(folder) if folder else None
    if refresh or _CACHE["folder"] != key:
        _CACHE["folder"], _CACHE["entries"] = key, armoury.scan(folder) if folder else []
    return _CACHE["entries"]


def _icon(entry) -> int:
    global _PREVIEWS
    if not entry["thumb"]:
        return 0
    if _PREVIEWS is None:
        _PREVIEWS = bpy.utils.previews.new()
    key = entry["thumb"]
    if key not in _PREVIEWS:
        _PREVIEWS.load(key, key, "IMAGE")
    return _PREVIEWS[key].icon_id


def _kind_items(self, context):
    global _KIND_ITEMS
    _KIND_ITEMS = [("ALL", "All kinds", "Every kind of part")] + \
        [(k, k.title(), f"Only {k}") for k in armoury.kinds(entries(self))]
    return _KIND_ITEMS


_KIND_ITEMS = []


def _pick_items(self, context):
    global _ITEMS
    shown = [e for e in entries(self) if armoury.matches(e, self.search, self.kind)]
    _ITEMS = [(e["id"], e["name"], f"{e['name']} ({e['kind']}{', two-handed' if e['two_handed'] else ''}"
               f"{', ' + e['culture'] if e['culture'] else ''}; {e['where'] or 'worn'})", _icon(e), i)
              for i, e in enumerate(shown)] or [("NONE", "No part", "No copied part matches", 0, 0)]
    return _ITEMS


class TWArmourySettings(bpy.types.PropertyGroup):
    """Added by a separate AI (builder "armoury")."""
    folder: StringProperty(
        name="Library", subtype="DIR_PATH",
        description="Where the unit editor's Copy for Blender put CA's parts. Empty: <Unit Editor Folder>/out/armoury/parts",
    )
    search: StringProperty(name="Search", description="Words in the part's name, kind or culture (khopesh, hittite helmet...)",
                           options={"TEXTEDIT_UPDATE"})
    kind: EnumProperty(name="Kind", items=_kind_items)
    pick: EnumProperty(name="Part", items=_pick_items)
    editable: BoolProperty(name="As a starting mesh",
                           description="Helmets and worn parts: import as yours to change (CA's weights, slot and "
                                       "textures), not as reference. Weapons and shields always stay CA's",
                           default=False)

    @classmethod
    def register(cls):
        bpy.types.WindowManager.tw_armoury = PointerProperty(type=cls)

    @classmethod
    def unregister(cls):
        global _PREVIEWS
        del bpy.types.WindowManager.tw_armoury
        if _PREVIEWS is not None:
            bpy.utils.previews.remove(_PREVIEWS)
            _PREVIEWS = None


class TWBRIDGE_OT_armoury_refresh(bpy.types.Operator):
    """Added by a separate AI (builder "armoury")."""
    bl_idname = "tw_bridge.armoury_refresh"
    bl_label = "Refresh"
    bl_description = "Read the library folder again (after Copy for Blender in the unit editor)"

    def execute(self, context):
        n = len(entries(context.window_manager.tw_armoury, refresh=True))
        self.report({"INFO"}, f"{n} CA part(s) in the library")
        return {"FINISHED"}


class TWBRIDGE_OT_import_ca_part(bpy.types.Operator):
    """Added by a separate AI (builder "armoury")."""
    bl_idname = "tw_bridge.import_ca_part"
    bl_label = "Import CA Part"
    bl_description = ("Load the picked CA part onto the Target Rig, to fit your model around it: a helmet or armour "
                      "skinned as reference (or as a starting mesh), a weapon or shield on its prop bone. In game the "
                      "unit editor's look puts CA's part itself in the slot")
    bl_options = {"REGISTER", "UNDO"}
    part: StringProperty(name="Part", description="The part's folder name (empty: the one picked in the grid)", default="")

    def execute(self, context):
        s = context.window_manager.tw_armoury
        arm = context.scene.tw_bridge.target_armature
        if arm is None:
            self.report({"ERROR"}, "Set the Target Rig (TW) first (section 1).")
            return {"CANCELLED"}
        want = self.part or s.pick
        entry = next((e for e in entries(s, refresh=True) if e["id"] == want), None)
        if entry is None:
            folder = library_folder(s)
            self.report({"ERROR"}, "No CA part picked. In the unit editor, section 8, CA's parts library: pick parts and "
                                   f"Copy for Blender (library: {folder or 'set the Unit Editor Folder in the preferences'})")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        try:
            objs, notes = armoury.import_part(context, entry, arm, editable=s.editable and not entry["held"])
        except (ValueError, OSError) as exc:
            self.report({"ERROR"}, f"Import CA Part: {exc}")
            return {"CANCELLED"}
        context.view_layer.update()
        msg = f"{entry['name']}: {len(objs)} object(s) on {arm.name}"
        self.report({"INFO"}, msg + ("; " + "; ".join(notes[:3]) if notes else "."))
        return {"FINISHED"}


def draw(box, context):
    """The library rows inside the "Armour on CA's bodies" box."""
    s = getattr(context.window_manager, "tw_armoury", None)
    if s is None:
        return
    col = box.column(align=True)
    col.label(text="CA's parts library", icon="ASSET_MANAGER")
    row = col.row(align=True)
    row.prop(s, "folder", text="")
    row.operator("tw_bridge.armoury_refresh", text="", icon="FILE_REFRESH")
    found = entries(s)
    if not found:
        col.label(text="Empty: unit editor, section 8, CA's parts library, Copy for Blender", icon="INFO")
        return
    row = col.row(align=True)
    row.prop(s, "search", text="", icon="VIEWZOOM")
    row.prop(s, "kind", text="")
    col.template_icon_view(s, "pick", show_labels=True, scale=5.0, scale_popup=4.0)
    e = next((x for x in found if x["id"] == s.pick), None)
    if e:
        col.label(text=f"{e['name']}: {e['kind']}{', two-handed' if e['two_handed'] else ''}"
                       f"{', ' + e['culture'] if e['culture'] else ''}", icon="OBJECT_DATA")
        col.label(text=f"Held: {e['where']} ({e['attach']})" if e["held"] else "Worn, skinned to the rig")
    row = col.row(align=True)
    row.operator("tw_bridge.import_ca_part", icon="IMPORT")
    sub = row.row(align=True)
    sub.active = not (e and e["held"])
    sub.prop(s, "editable", text="Starting Mesh", toggle=True)


CLASSES = (TWArmourySettings, TWBRIDGE_OT_armoury_refresh, TWBRIDGE_OT_import_ca_part)
