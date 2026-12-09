"""Slots from Collections and Export Colour Variant (round 10, builder "variety": variety inside a unit).

Added 9 Dec 2026 by a separate AI (Claude, builder "variety"), not the add-on's original author. See core/variety.py
and docs/designs/variety.md. Drawn in the "Pharaoh unit (no AssetEditor)" box.
"""
import bpy
from bpy.props import StringProperty

from . import library_ui
from .core import ca_import, gltf_exporter, pharaoh_textures
from .core import variety


def _meshes(context):
    return [o for o in context.scene.objects if o.type == "MESH" and o.data.polygons and not o.get(ca_import.REF)]


class TWBRIDGE_OT_parts_from_collections(bpy.types.Operator):
    """Added by a separate AI (round 10, builder "variety")."""
    bl_idname = "tw_bridge.parts_from_collections"
    bl_label = "Slots from Collections"
    bl_description = ("Give every mesh its TW Slot, Version and How often from where it sits: a collection named after "
                      "a slot (Body, Helm/Helmet/Head/Hair, Armour/Torso, Boots/Legs, Bracelet, Amulet, Beard) makes each "
                      "mesh in it a version; a collection inside it is one version named after it, its meshes worn "
                      "together; 'x2' at the end of a name makes it twice as common. Other meshes are tagged from their "
                      "names (Helm.2, helm_wig). Sets The model is: Parts")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        meshes = _meshes(context)
        parents = {}
        for c in bpy.data.collections:
            for ch in c.children:
                parents[ch.name] = c.name
        for c in bpy.data.collections:
            parents.setdefault(c.name, None)
        tags, unplaced = variety.plan_tags([(o.name, [c.name for c in o.users_collection]) for o in meshes], parents)
        if not tags:
            self.report({"ERROR"}, "No mesh sits in a collection named after a slot (Body, Helm, Armour, Boots, Bracelet, "
                                   "Amulet, Beard) or has a slot in its name (Helm.2)")
            return {"CANCELLED"}
        per = {}
        for o in meshes:
            if o.name in tags:
                slot, ver, w = tags[o.name]
                o.tw_part.slot, o.tw_part.version, o.tw_part.weight = slot, ver, w
                per.setdefault(slot, {}).setdefault(ver, w)
        props = context.scene.tw_bridge
        props.export_part = "PARTS"
        msg = "; ".join(f"{s}: " + ", ".join(f"{v}{' x' + str(w) if w > 1 else ''}" for v, w in vs.items())
                        for s, vs in per.items())
        if unplaced:
            msg += f"; not placed (no slot): {', '.join(unplaced[:6])}{'...' if len(unplaced) > 6 else ''}"
        self.report({"WARNING"} if unplaced else {"INFO"}, f"Tagged {len(tags)} mesh(es): {msg}")
        return {"FINISHED"}


class TWBRIDGE_OT_export_colour_variant(bpy.types.Operator):
    """Added by a separate AI (round 10, builder "variety")."""
    bl_idname = "tw_bridge.export_colour_variant"
    bl_label = "Export Colour Variant"
    bl_description = ("After Export Pharaoh Unit: recolour the materials (or swap their images), then press this. Only the "
                      "textures that changed are written, under the export's own file names, into variants/<name> next "
                      "to it; the unit editor makes them another alternative of every model wearing them (same mesh, "
                      "other colours), so the men don't all look alike")
    bl_options = {"REGISTER"}
    name: StringProperty(name="Name", description="Name of this colour variant (red, worn, gold...)", default="variant")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        props = context.scene.tw_bridge
        out = library_ui.unit_dir(props)
        stem = gltf_exporter.safe_stem(props.export_name)
        names = set()
        try:
            import json
            names = {e["object"] for e in json.loads((out / f"{stem}_parts.json").read_text(encoding="utf-8")).get("parts", [])}
        except (OSError, ValueError, KeyError):
            pass
        objs = [o for o in _meshes(context) if o.name in names]

        def export(tmp):
            if not objs:
                raise ValueError(f"none of the exported meshes ({', '.join(sorted(names)[:4]) or 'none'}) is in the scene")
            _, manifest = pharaoh_textures.export_pharaoh_textures(objs, tmp, props.export_name,
                                                                    size=int(props.texture_size), mask_image=props.faction_mask)
            return manifest
        try:
            files, notes = variety.colour_variant(out, stem, self.name, export)
        except (ValueError, OSError) as exc:
            self.report({"ERROR"}, f"Export Colour Variant: {exc}")
            return {"CANCELLED"}
        self.report({"WARNING"} if notes else {"INFO"},
                    f"Wrote {len(files)} texture(s) to {out / 'variants' / variety.version_name(self.name)}: "
                    f"{', '.join(files[:4])}{'...' if len(files) > 4 else ''}" + ("; " + "; ".join(notes) if notes else "."))
        return {"FINISHED"}


def draw(box, context):
    """The variety row of the Pharaoh unit box."""
    row = box.row(align=True)
    row.operator("tw_bridge.parts_from_collections", icon="OUTLINER_COLLECTION")
    row.operator("tw_bridge.export_colour_variant", icon="COLOR")


CLASSES = (TWBRIDGE_OT_parts_from_collections, TWBRIDGE_OT_export_colour_variant)
