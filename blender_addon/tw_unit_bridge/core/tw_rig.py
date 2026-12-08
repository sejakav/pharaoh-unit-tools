"""The Pharaoh Target Rig built from data the add-on carries (roadmap A2).

Added by a separate AI (Claude), v0.7.0, not the add-on's original author. Before this a Target Rig had to be a
glTF exported from AssetEditor. profiles/skeletons/humanoid01s_rig.json holds that rig's bone layout (75 bones);
build_rig() makes the same armature, plus the '//skeleton//humanoid01s' marker the exporters look for.
"""
from __future__ import annotations

import json
from pathlib import Path

import bpy
from mathutils import Matrix

DATA = Path(__file__).resolve().parent.parent / "profiles" / "skeletons" / "humanoid01s_rig.json"
RIG_NAME = "TW Rig (humanoid01s)"


def rig_data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def build_rig(context, name: str = RIG_NAME):
    """A new armature object with Pharaoh's humanoid01s rest pose, linked to the scene, and its skeleton marker."""
    data = rig_data()
    arm = bpy.data.armatures.new(data["skeleton"])
    obj = bpy.data.objects.new(name, arm)
    context.scene.collection.objects.link(obj)
    obj.matrix_world = Matrix(data["armature_matrix"])
    view = context.view_layer
    prev_active = view.objects.active
    prev_mode = context.object.mode if context.object else "OBJECT"
    if prev_mode != "OBJECT" and context.object is not None:
        bpy.ops.object.mode_set(mode="OBJECT")
    view.update()
    view.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for b in data["bones"]:
            e = arm.edit_bones.new(b["name"])
            e.head, e.tail, e.roll = b["head"], b["tail"], b["roll"]
        for b in data["bones"]:
            if b["parent"]:
                arm.edit_bones[b["name"]].parent = arm.edit_bones[b["parent"]]
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    marker = bpy.data.objects.new(f"//skeleton//{data['skeleton']}", None)
    context.scene.collection.objects.link(marker)
    marker.parent = obj
    obj.select_set(False)
    if prev_active is not None and prev_active.name in view.objects:
        view.objects.active = prev_active
    view.update()
    return obj
