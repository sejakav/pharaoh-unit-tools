"""Panel rows for automatic bone matching (roadmap item D7, written by a separate AI).

Under the Source Rig field: one status line saying how the bones were matched. Only when the match is unsure
(names unreadable, names contradicting the body, a bone not found) a short question follows, in plain words, with
three buttons: Looks right / Swap left and right / Show me the list (game bone <- your bone, editable).
The answer is kept on the scene (TWBridgeSettings.bone_match_user) for that rig and used by every step, Batch
Retarget included.
"""
import json

import bpy
from bpy.props import EnumProperty, FloatProperty, StringProperty

from .core import bone_matcher, profile_loader


def _user(props) -> dict:
    try:
        return json.loads(props.bone_match_user) if props.bone_match_user else {}
    except ValueError:
        return {}


def with_user_choice(props, profile: dict) -> dict:
    """The profile with the user's answer for the Source Rig attached (built-in map only)."""
    user = _user(props)
    if user and not props.custom_skeleton_map and bone_matcher.is_mixamo_keyed(profile):
        profile = dict(profile, _bone_match_user=user)
    return profile


def current(props, profile: dict):
    """The profile the steps will use for the Source Rig, or the error text."""
    try:
        return bone_matcher.profile_for_source(props.source_armature, profile), ""
    except profile_loader.BoneMapError as exc:
        return None, str(exc)


def _save(props, slots: dict, confirmed: bool):
    props.bone_match_user = json.dumps({"fingerprint": bone_matcher.fingerprint(props.source_armature),
                                        "slots": slots, "confirmed": confirmed})


def _item_changed(self, context):
    props = context.scene.tw_bridge
    if props.source_armature is None or props.bone_match_filling:
        return
    _save(props, {it.slot: it.bone for it in props.bone_match_list if it.bone}, True)


class TWBoneMatchItem(bpy.types.PropertyGroup):
    """One row of Show me the list: a game bone and the bone of your rig that drives it."""
    slot: StringProperty()
    game_bone: StringProperty()
    bone: StringProperty(name="Your bone", update=_item_changed)
    confidence: FloatProperty(default=1.0)


class TWBRIDGE_OT_bone_match(bpy.types.Operator):
    """Answer the bone-match question for the Source Rig."""
    bl_idname = "tw_bridge.bone_match"
    bl_label = "Bone Match"
    bl_options = {"REGISTER", "UNDO"}

    action: EnumProperty(items=[
        ("CONFIRM", "Looks right", "The bones were matched correctly: use this match"),
        ("SWAP", "Swap left and right", "The character's left and right were mixed up: swap every left bone with its right twin"),
        ("LIST", "Show me the list", "Show which bone of your rig drives each game bone, and change any of them"),
    ])

    @classmethod
    def description(cls, _context, properties):
        return {"CONFIRM": "The bones were matched correctly: use this match",
                "SWAP": "The character's left and right were mixed up: swap every left bone with its right twin",
                "LIST": "Show (or hide) which bone of your rig drives each game bone, and change any of them",
                }.get(properties.action, "")

    def execute(self, context):
        from . import _profile   # the add-on's own profile loader (custom map + this answer)
        props = context.scene.tw_bridge
        if props.source_armature is None:
            return {"CANCELLED"}
        prof, err = current(props, _profile(props))
        if prof is None or not isinstance(prof, bone_matcher.AutoProfile):
            self.report({"ERROR"} if err else {"INFO"}, err or "This rig uses the built-in Mixamo map; nothing to check.")
            return {"CANCELLED"}
        slots = dict(prof.match.slots)
        if self.action == "CONFIRM":
            _save(props, slots, True)
            props.bone_match_show_list = False
        elif self.action == "SWAP":
            slots = bone_matcher.swap_sides(slots)
            _save(props, slots, False)
            self.report({"INFO"}, "Swapped left and right. Check again, then press Looks right.")
        if self.action == "LIST":
            props.bone_match_show_list = not props.bone_match_show_list
        if props.bone_match_show_list:
            prof, _err = current(props, _profile(props))
            _fill_list(props, prof)
        return {"FINISHED"}


def _fill_list(props, prof):
    base = prof.base or {}
    conf = prof.match.confidence
    props.bone_match_filling = True
    try:
        props.bone_match_list.clear()
        for slot in bone_matcher.ALL_SLOTS:
            key = f"mixamorig:{slot}"
            game = base.get("direct_map", {}).get(key) or base.get("merge_weights", {}).get(key)
            if not game:
                continue
            game = game[0] if isinstance(game, list) else game
            it = props.bone_match_list.add()
            it.slot, it.game_bone = slot, game if key in base.get("direct_map", {}) else f"{game} (shared)"
            it.bone = prof.match.slots.get(slot, "")
            it.confidence = conf.get(slot, 0.0)
    finally:
        props.bone_match_filling = False


def draw_status(layout, context, props):
    """The status line under Source Rig, and the question when the match is unsure."""
    try:
        _draw_status(layout, context, props)
    except Exception as exc:   # never break the panel
        layout.label(text=f"Couldn't check the bones: {exc}", icon="ERROR")


def _draw_status(layout, context, props):
    src = props.source_armature
    if src is None or props.custom_skeleton_map:
        return
    from . import _profile
    try:
        prof, _err = current(props, _profile(props))
    except FileNotFoundError:
        prof = None
    if prof is None:
        layout.label(text="Couldn't recognise this rig's bones (Auto-Align says why)", icon="ERROR")
        return
    text, icon = bone_matcher.describe(src, prof)
    layout.label(text=text, icon=icon)
    match = getattr(prof, "match", None)
    if match is None or not (match.ask_user or props.bone_match_show_list):
        return
    box = layout.box()
    if match.ask_user:
        col = box.column(align=True)
        col.label(text="Please check the bones of your character:", icon="QUESTION")
        doubts = match.doubts or ["Some bones were hard to recognise."]
        if match.by_user:
            doubts = ["You changed the match. If it looks right now, press Looks right."]
        for d in doubts[:4]:
            for line in _wrap(d, 52):
                col.label(text=line)
        row = box.row(align=True)
        row.operator("tw_bridge.bone_match", text="Looks right", icon="CHECKMARK").action = "CONFIRM"
        row.operator("tw_bridge.bone_match", text="Swap left and right", icon="ARROW_LEFTRIGHT").action = "SWAP"
    box.operator("tw_bridge.bone_match", text="Hide the list" if props.bone_match_show_list else "Show me the list",
                 icon="PRESET").action = "LIST"
    if props.bone_match_show_list:
        col = box.column(align=True)
        if not props.bone_match_list or any(it.bone and it.bone not in src.data.bones for it in props.bone_match_list):
            col.label(text="The list is for another rig: press the button twice to refresh it.")
            return
        for it in props.bone_match_list:
            row = col.row(align=True)
            low = it.confidence < bone_matcher.ASK_BELOW
            row.alert = low
            row.label(text=it.game_bone, icon="ERROR" if low else "BONE_DATA")
            row.prop_search(it, "bone", src.data, "bones", text="")


def _wrap(text, width):
    out, line = [], ""
    for w in text.split():
        if line and len(line) + 1 + len(w) > width:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return out + ([line] if line else [])


CLASSES = (TWBoneMatchItem, TWBRIDGE_OT_bone_match)
