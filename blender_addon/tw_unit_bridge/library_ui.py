"""The shared library folder (roadmap A3), add-on side. Written 8 Dec 2026 by a separate AI (Claude, builder "ux").

The add-on and the unit editor agree on one library folder: <Output Folder>/library, or the Library Folder set in the
add-on's preferences. With "Save in Library" on (the default) exports go into a folder of their own there:
  - Export Pharaoh Unit (whole, armour or parts), Textures Only, Check Detail Levels: library/<Export Name>/
  - Export Pharaoh Animation, and Batch Retarget's .anim files: library/<Clip Set Name>/ (Clip Set Name empty: the
    Mixamo Clips Folder's name, else my_clips). The .glb files Batch Retarget makes for AssetEditor stay in
    <Output Folder>/anims.
Off: the old places, <Output Folder>/textures and <Output Folder>/anims/pharaoh.

Each export into the library also records it in <Unit Editor Folder>/out/library.json (Setup.bat fills the Unit
Editor Folder preference in), so the editor's sections 7 and 10 list what is there. The editor reads the same file
(phar_scan/unit_library.py).
"""
import json
import os
import re
import time
from pathlib import Path

import bpy
from bpy.props import StringProperty

NOTE = "library.json"
MAX_KNOWN = 8


def safe_name(name: str, fallback: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_.-]+", "_", (name or "").strip()).strip("._")
    return s[:80] or fallback


def prefs():
    addon = bpy.context.preferences.addons.get(__package__)
    return getattr(addon, "preferences", None) if addon else None


def library_root(props) -> Path:
    p = prefs()
    lib = (getattr(p, "library_folder", "") or "").strip() if p else ""
    if lib:
        return Path(bpy.path.abspath(lib))
    return Path(bpy.path.abspath(props.output_dir)) / "library"


def clip_set_name(props) -> str:
    if props.clip_set_name.strip():
        return safe_name(props.clip_set_name, "my_clips")
    src = bpy.path.abspath(props.batch_input_dir) if props.batch_input_dir else ""
    return safe_name(Path(src.rstrip("\\/")).name if src else "", "my_clips")


def unit_dir(props) -> Path:
    """Where a unit's model, textures and parts list go (see the module docstring); records the library."""
    from .core import gltf_exporter
    if not props.save_to_library:
        return Path(bpy.path.abspath(props.output_dir)) / "textures"
    root = library_root(props)
    note_library(root)
    return root / gltf_exporter.safe_stem(props.export_name)


def clip_dir(props) -> Path:
    """Where Pharaoh .anim files and clips.json go; records the library."""
    if not props.save_to_library:
        return Path(bpy.path.abspath(props.output_dir)) / "anims" / "pharaoh"
    root = library_root(props)
    note_library(root)
    return root / clip_set_name(props)


def note_library(root: Path) -> str:
    """Write <Unit Editor Folder>/out/library.json with root first. Returns the note's path, or '' when the Unit
    Editor Folder isn't set or isn't a phar_scan folder. Never fails an export."""
    p = prefs()
    ps = (getattr(p, "phar_scan_folder", "") or "").strip() if p else ""
    if not ps:
        return ""
    ps = Path(bpy.path.abspath(ps))
    if not (ps / "editor.py").is_file():
        return ""
    out = ps / "out"
    try:
        out.mkdir(exist_ok=True)
        f = out / NOTE
        try:
            old = json.loads(f.read_text(encoding="utf-8"))
            old = old if isinstance(old, dict) else {}
        except (OSError, ValueError):
            old = {}
        key = os.path.normcase(os.path.normpath(str(root)))
        known = [str(root)] + [k for k in old.get("known", []) if isinstance(k, str)
                               and os.path.normcase(os.path.normpath(k)) != key]
        tmp = out / (NOTE + ".tmp")
        tmp.write_text(json.dumps({"library": str(root), "known": known[:MAX_KNOWN], "by": "Total War Unit Bridge",
                                   "when": time.strftime("%Y-%m-%d %H:%M")}, indent=1), encoding="utf-8")
        os.replace(tmp, f)
        return str(f)
    except OSError:
        return ""


def draw_export(box, props):
    """Rows under the Output Folder: the library switch and where exports go."""
    box.prop(props, "save_to_library")
    if props.save_to_library and props.output_dir:
        from .core import gltf_exporter
        root = library_root(props)
        box.label(text=f"Unit: {root.name}/{gltf_exporter.safe_stem(props.export_name)}", icon="ASSET_MANAGER")
        p = prefs()
        if p is not None and not (getattr(p, "phar_scan_folder", "") or "").strip():
            box.label(text="Set the Unit Editor Folder in the add-on's preferences (Setup.bat does)", icon="INFO")


def draw_anim(box, props):
    """The clip set row in the Animation panel."""
    if props.save_to_library:
        row = box.row(align=True)
        row.prop(props, "clip_set_name")
        if not props.clip_set_name.strip():
            box.label(text=f"Clips go to library/{clip_set_name(props)}", icon="ASSET_MANAGER")


class TWBridgePreferences(bpy.types.AddonPreferences):
    """Added by a separate AI (A3, A11)."""
    bl_idname = __package__

    phar_scan_folder: StringProperty(
        name="Unit Editor Folder",
        description="The phar_scan folder in the game folder. Exports into the library are recorded there "
                    "(out/library.json), so the unit editor lists them. Setup.bat fills this in",
        subtype="DIR_PATH",
    )
    library_folder: StringProperty(
        name="Library Folder",
        description="Where units and clip sets are saved, one folder each. Empty: <Output Folder>/library",
        subtype="DIR_PATH",
    )

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "phar_scan_folder")
        col.prop(self, "library_folder")


CLASSES = (TWBridgePreferences,)
