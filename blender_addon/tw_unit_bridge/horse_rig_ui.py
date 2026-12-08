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
    """One button, under Add Rig from Skeleton File (panel 1)."""
    if box is not None:
        box.operator("tw_bridge.add_pharaoh_horse_rig", icon="ARMATURE_DATA")


CLASSES = (TWBRIDGE_OT_add_pharaoh_horse_rig,)
