"""Add Pharaoh Horse Rig (round 7): the horse skeleton horse01 from numbers the add-on carries.

Added 8 Dec 2026 by a separate AI (Claude, builder "realdata"), not the add-on's original author. See
docs/designs/realdata.md and core/game_skeleton.py. The rig is the same one "Add Rig from Skeleton File" builds from
CA's horse01.anim (99 bones, the file's bone order and bind pose; checked on the real file), so no copied skeleton file
is needed any more. Untested in game.
"""
import bpy

from .core import game_skeleton


class TWBRIDGE_OT_add_pharaoh_horse_rig(bpy.types.Operator):
    """Added by a separate AI (round 7, builder "realdata")."""
    bl_idname = "tw_bridge.add_pharaoh_horse_rig"
    bl_label = "Add Pharaoh Horse Rig"
    bl_description = ("Add Pharaoh's horse skeleton (horse01, 99 bones, as CA's own file has it) and make it the "
                      "Target Rig. Then Import CA Model (CA's horse, from the unit editor's \"Copy CA's horse for "
                      "Blender\"), fit your horse over it, Weights from CA Body, Export Pharaoh Unit")

    def execute(self, context):
        try:
            obj = game_skeleton.build_builtin_rig(context, "horse01", name="TW Horse Rig (horse01)")
        except (OSError, ValueError, KeyError) as exc:
            self.report({"ERROR"}, f"Add Pharaoh Horse Rig: {exc}")
            return {"CANCELLED"}
        context.scene.tw_bridge.target_armature = obj
        self.report({"INFO"}, f"Added {obj.name} ({len(obj.data.bones)} bones) as the Target Rig. Next: Import CA "
                              "Model (CA's horse), fit your model over it, Weights from CA Body, Export Pharaoh Unit.")
        return {"FINISHED"}


def draw(box):
    """One button, under Add Rig from Skeleton File (panel 1). Round 8 (beasts): the ox and camel rigs on one row."""
    if box is not None:
        box.operator("tw_bridge.add_pharaoh_horse_rig", icon="ARMATURE_DATA")
        row = box.row(align=True)
        for sk, (word, _o, _n) in MOUNT_RIGS.items():
            row.operator("tw_bridge.add_pharaoh_mount_rig", text=f"Add Pharaoh {word} Rig", icon="ARMATURE_DATA").skeleton = sk


# ---- round 8 (separate AI, builder "beasts"; docs/designs/beasts.md): the ox and camel skeletons, built in the same way
# (profiles/skeletons/oxen01_rig.json, 110 bones; camel01_rig.json, 53 bones; measured on CA's oxen01.anim and
# camel01.anim read from the user's game on 8 Dec 2026, numbers only). For the Sea Peoples' oxen chariot and the
# Ahlamu camel riders / pack camels: the unit editor's "Copy CA's mount for Blender" copies CA's ox or camel.
MOUNT_RIGS = {"oxen01": ("Ox", "TW Ox Rig (oxen01)", 110), "camel01": ("Camel", "TW Camel Rig (camel01)", 53)}


class TWBRIDGE_OT_add_pharaoh_mount_rig(bpy.types.Operator):
    """Added by a separate AI (round 8, builder "beasts")."""
    bl_idname = "tw_bridge.add_pharaoh_mount_rig"
    bl_label = "Add Pharaoh Mount Rig"
    bl_description = ("Add Pharaoh's ox (oxen01) or camel (camel01) skeleton, as CA's own file has it, and make it the "
                      "Target Rig. Then Import CA Model (CA's ox or camel, from the unit editor's \"Copy CA's mount for "
                      "Blender\"), fit your animal over it, Weights from CA Body, Export Pharaoh Unit")
    skeleton: bpy.props.EnumProperty(items=[(k, v[0], f"{v[0]} ({k}, {v[2]} bones)") for k, v in MOUNT_RIGS.items()],
                                     name="Animal", default="oxen01")

    def execute(self, context):
        word, obj_name, _n = MOUNT_RIGS[self.skeleton]
        try:
            obj = game_skeleton.build_builtin_rig(context, self.skeleton, name=obj_name)
        except (OSError, ValueError, KeyError) as exc:
            self.report({"ERROR"}, f"Add Pharaoh {word} Rig: {exc}")
            return {"CANCELLED"}
        context.scene.tw_bridge.target_armature = obj
        self.report({"INFO"}, f"Added {obj.name} ({len(obj.data.bones)} bones) as the Target Rig. Next: Import CA "
                              f"Model (CA's {word.lower()}), fit your model over it, Weights from CA Body, Export Pharaoh Unit.")
        return {"FINISHED"}


CLASSES = (TWBRIDGE_OT_add_pharaoh_horse_rig, TWBRIDGE_OT_add_pharaoh_mount_rig)
