"""Start here: weapon type, Mixamo shopping list, and one button per job (roadmap A8, A9, A6).

Written by a separate AI (presets, 8 Dec 2026), not the add-on's original author.

The panel "Start here" sits above panels 1 to 3. It asks one thing, "What does this unit fight with?", shows what to
download from Mixamo (ticked when it's in the clips folder) and has two buttons that run the whole chain:

- Make Animations from Folder: rig if missing -> retarget every clip -> guess the blows -> write the game's .anim
  files and clips.json (with the weapon type and the CA unit to copy) -> a summary.
- Make Unit from Model: the selected model -> onto the game rig (skin moved with Fit to TW Proportions, or weights
  from CA's body) -> triangle budget -> look report -> export whole, as armour or as parts -> detail check -> a summary.

Both call the existing operators and core functions; nothing here repeats their logic. They ask (one popup) only when
they can't decide: no clips folder, the weapon type never chosen, or whole soldier vs armour when CA's reference
parts are in the scene.
"""


import json
import textwrap
from pathlib import Path

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, StringProperty

from .core import anim_export, batch_retargeter, budget, ca_import, missile, mixamo_check, presets, tw_rig

SUMMARY_TEXT = "TW Summary"
SHOPPING_TEXT = "TW Mixamo Shopping List"


# ---------------------------------------------------------------- the weapon type (A8)

def effective_preset(props) -> str:
    """The weapon type the clips are baked for: the chosen one, unless panel 1's Weapon was changed by hand to another
    type's set (then that type), or to an older set no type uses ('')."""
    key = props.unit_preset
    if props.game == "PHARAOH" and presets.get(key)["weapon_set"] != props.weapon_set:
        return presets.for_weapon_set(props.weapon_set)
    return key


def use_preset(props) -> str:
    """Point anim_export at the scene's weapon type: its role words, and what clips.json says the clips are for."""
    key = effective_preset(props)
    anim_export.PRESET["roles"] = tuple(presets.get(key)["roles"]) if key else ()
    anim_export.PRESET["clips"] = presets.clips_entry(key) if key else None
    return key


def preset_changed(self, _context):
    self.unit_preset_chosen = True
    if self.game == "PHARAOH":
        self.weapon_set = presets.get(self.unit_preset)["weapon_set"]
    if presets.get(self.unit_preset).get("body") and hasattr(self, "clip_body"):   # round 8 (separate AI "horsearcher"):
        self.clip_body = presets.get(self.unit_preset)["body"]                     # Horse archer / Javelin rider ride
    use_preset(self)


@persistent
def _on_load(_dummy):
    scene = bpy.context.scene
    if scene is not None and hasattr(scene, "tw_bridge"):
        use_preset(scene.tw_bridge)


# ---------------------------------------------------------------- helpers

def _pkg():
    from . import _fps, _out_dir, _profile   # the add-on's own helpers (imported late: this module loads first)
    return _profile, _fps, _out_dir


def _budget_of(props):
    from . import _budget
    return _budget(props)


def _abs(path: str) -> Path | None:
    return Path(bpy.path.abspath(path)) if path and path.strip() else None


def _select(context, objs, active=None):
    for o in context.view_layer.objects:
        o.select_set(o in objs)
    context.view_layer.objects.active = active or (objs[0] if objs else None)


def _op(step: str, fn, **kw):
    """Run one of the add-on's operators; an ERROR report becomes a plain 'stopped' message."""
    try:
        r = fn(**kw)
    except RuntimeError as exc:
        raise _Stop(f"Stopped at {step}: {str(exc).replace('Error: ', '').strip()}") from None
    if r != {"FINISHED"}:
        raise _Stop(f"Stopped at {step}.")
    return r


class _Stop(Exception):
    pass


def _store_summary(props, lines):
    props.one_button_summary = "\n".join(lines)
    txt = bpy.data.texts.get(SUMMARY_TEXT) or bpy.data.texts.new(SUMMARY_TEXT)
    txt.clear()
    txt.write("\n".join(lines) + "\n")


def _default_output(props) -> Path | None:
    clips = _abs(props.batch_input_dir)
    if clips is not None:
        return clips / "tw_unit"
    if bpy.data.filepath:
        return Path(bpy.data.filepath).parent / "tw_unit"
    return None


# ---------------------------------------------------------------- Make Animations from Folder (A6)

def animation_questions(props) -> list[str]:
    """What Make Animations from Folder has to ask: 'folder' (no clips folder set) and/or 'weapon' (the weapon type was
    never chosen and the clip names don't decide it)."""
    asks = []
    folder = _abs(props.batch_input_dir)
    if folder is None or not folder.is_dir():
        asks.append("folder")
    if not props.unit_preset_chosen:
        fits, _why = presets.guess_from_names([f.name for f in presets.folder_clips(folder)])
        if len(fits) != 1:
            asks.append("weapon")
        elif fits[0] != props.unit_preset:
            props.unit_preset = fits[0]     # the names decide it: no question
    return asks


def make_animations(context, props) -> tuple[str, list[str]]:
    """The whole chain; returns (INFO or WARNING, summary lines). Raises _Stop with a plain message."""
    _profile, _fps, _out_dir = _pkg()
    folder = _abs(props.batch_input_dir)
    if folder is None or not folder.is_dir():
        raise _Stop("Choose the folder with your Mixamo clips (Mixamo Clips Folder).")
    lines, setup, warn = [], [], False
    if not props.unit_preset_chosen:
        setup.append(f"Weapon type not chosen: made for {presets.get(props.unit_preset)['label']}.")
    key = use_preset(props)
    if not props.output_dir:
        props.output_dir = str(folder / "tw_unit")
        setup.append(f"Output Folder was empty: using {props.output_dir}")
    if props.target_armature is None:
        if props.game != "PHARAOH":
            raise _Stop("Set the Target Rig (TW) in panel 1 first (Warhammer III has no built-in rig).")
        props.target_armature = tw_rig.build_rig(context)
        setup.append(f"Added Pharaoh's rig ({props.target_armature.name}) as the Target Rig.")
    unreadable = mixamo_check.scan_folder(folder)
    out = _out_dir(props) / "anims"
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    try:
        results = batch_retargeter.batch_retarget_folder(
            context, folder, out, props.target_armature, _profile(props), extract_root_motion=props.extract_root_motion,
            auto_detect_in_place=props.batch_auto_in_place, default_in_place=props.in_place_anim,
            match_rest_pose=props.match_rest_pose, props_follow_hands=props.props_follow_hands,
            game_skeleton=props.game_skeleton, include_meshes=props.batch_include_mesh, tw_fps=_fps(props),
            weapon_set=props.weapon_set, write_anims=props.game == "PHARAOH", attacks_return=props.attacks_return,
            seat="rider" if getattr(props, "clip_body", "FOOT") == "RIDER" else None)   # D10 P2b (separate AI "cavalry")
    except Exception as exc:
        raise _Stop(f"Stopped while retargeting: {exc}") from None
    ok = [r for r in results if r["status"] == "OK"]
    skipped = [r for r in results if r["status"] == "SKIPPED"]
    failed = [r for r in results if r["status"] == "ERROR"]
    clips_json = out / "pharaoh" / "clips.json"
    listed = {}
    if clips_json.is_file():
        listed = {c["file"]: c for c in json.loads(clips_json.read_text(encoding="utf-8")).get("clips", [])}
    by_role: dict[str, list[str]] = {}
    shot_notes: list[str] = []   # D6 round 3 (separate AI, missile2): fire / aim clip checks
    for r in ok:
        info = r.get("anim") or {}
        names = [Path(info["path"]).name] + ([Path(info["jump"]["path"]).name] if info.get("jump") else []) if info else []
        for f in names:
            c = listed.get(f, {})
            what = c.get("name", Path(f).stem)
            if c.get("impacts"):
                bl = c["impacts"]
                what += f" (blow at {bl[0]:.2f} s)" if len(bl) == 1 else f" ({len(bl)} blows at {', '.join(f'{x:.2f}' for x in bl)} s)"
            elif not c.get("role") and c.get("direction") in ("backward", "sideways"):
                what += f" (moves {c['direction']})"
            if c.get("release") is not None:   # D6 round 3 (separate AI, missile2): when the shot leaves
                what += f" ({missile.WHAT.get(c.get('missile'), 'the shot')} leaves at {c['release']:.2f} s, {c.get('release_how', 'guessed')})"
            shot_notes.extend(missile.check_notes(c))
            by_role.setdefault(c.get("role") or "no role", []).append(what)
    if props.game == "PHARAOH":
        lines.insert(0, f"Wrote {sum(len(v) for v in by_role.values())} clip(s) for "
                        f"{presets.get(key)['label'] if key else 'an older weapon set'}"
                        f"{presets.BODY_LABEL.get(getattr(props, 'clip_body', 'FOOT'), '')} to {out / 'pharaoh'}:")   # body: round 6 ("polish")
        order = ["stand", "walk", "run", "charge", "attack", anim_export.JUMP_ROLE, "fire", "aim", "death", "celebrate",
                 "no role"]   # fire, aim: D6 round 3 (separate AI, missile2)
        order[8:8] = [missile.MOVING_FIRE, missile.AIM_START, missile.AIM_END]   # D6 round 5 (separate AI, missile3)
        for role in sorted(by_role, key=lambda r: order.index(r) if r in order else 50):
            lines.append(f"  {role}: {', '.join(by_role[role])}")
        if "no role" in by_role:
            lines.append("  (no role: the unit editor's Use my clips leaves these out; pick them by hand there)")
        if shot_notes:   # D6 round 3 (separate AI, missile2)
            warn = warn or any("turned" not in n for n in shot_notes)
            lines += [f"  {n}" for n in shot_notes]
    else:
        lines.insert(0, f"Baked {len(ok)} clip(s) to {out} (.glb for AssetEditor).")
    for r in skipped:
        lines.append(f"Left out {r['clip']}: {r.get('reason', '')}")
    for r in failed:
        warn = True
        lines.append(f"Could not bake {r['clip']}: {r.get('reason', '')}")
    for name, fix in unreadable:
        warn = True
        lines.append(f"Not read: {name}: {fix}")
    fixes = [n for r in ok for n in r.get("download_notes", []) if r.get("download_fix")]
    fixes = [n for n in fixes if "With Skin" not in n or "again" in n]
    if fixes:
        warn = True
        lines.append("Mixamo download settings to change:")
        lines += [f"  {n}" for n in fixes[:6]] + ([f"  (+{len(fixes) - 6} more: press Check Downloads)"] if len(fixes) > 6 else [])
    if key and props.game == "PHARAOH":
        body = getattr(props, "clip_body", "FOOT")   # round 6 (separate AI "polish"): the list for Who moves
        missing = presets.missing_roles(key, [r for r in by_role if r != "no role"], body)
        if missing:
            warn = True
            lines.append(f"Missing for a full unit: {', '.join(missing)} (see the Mixamo shopping list).")
        holds = [n for r in ok for n in r.get("hold_notes", [])]
        if holds:
            lines.append(f"Weapon holds: {holds[0]}" + (f" (+{len(holds) - 1} more in batch_report.json)" if len(holds) > 1 else ""))
        c = presets.get(key)["copy_from"]
        if getattr(props, "clip_body", "FOOT") == "CHARIOT":   # D10 P1 (separate AI, chariot2): chariot crew clips
            lines.append("Made for a chariot crewman: each clip's root stays on the chariot (no travel, no turning).")
            lines.append(f"Next, in the unit editor: copy one of CA's chariot units; in Chariot and crew set a crewman's "
                         f"Animations to your clips, put {out / 'pharaoh'} under Clips and press Use my clips.")
        elif body == "RIDER":   # round 6 (separate AI "polish"): rider clips (core/rider.py)
            lines.append("Made for a rider: each clip is seated (hips in the saddle, legs in the stirrups, no travel).")
            lines.append(f"Next, in the unit editor: copy one of CA's horsemen units; in section 10 put {out / 'pharaoh'} "
                         "under Your clips and press Use my clips (each clip is seated on the CA rider clip it replaces).")
        else:
            lines.append(f"Next, in the unit editor: copy {c['name']} ({c['unit']}); in section 10 put {out / 'pharaoh'} "
                         "under Your clips and press Use my clips.")
    lines += setup
    return ("WARNING" if warn or not ok else "INFO"), lines


class TWBRIDGE_OT_make_animations(bpy.types.Operator):
    """Added by a separate AI (presets, roadmap A6)."""
    bl_idname = "tw_bridge.make_animations"
    bl_label = "Make Animations from Folder"
    bl_description = ("Turn every Mixamo clip in the folder into the game's animation files in one go: adds Pharaoh's "
                      "rig if there is none, retargets each clip with the weapon type's grips, guesses where the blows "
                      "land, writes the .anim files and clips.json for the unit editor, and sums up what's there and what's "
                      "missing. Asks only for what it can't work out")
    bl_options = {"REGISTER"}

    clips_dir: StringProperty(name="Mixamo clips folder", subtype="DIR_PATH",
                              description="The folder you downloaded the Mixamo clips into (unzipped)")
    weapon: EnumProperty(name="What does this unit fight with?", items=presets.enum_items())

    def invoke(self, context, event):
        props = context.scene.tw_bridge
        self._asks = animation_questions(props)
        if not self._asks:
            return self.execute(context)
        self.clips_dir = props.batch_input_dir
        self.weapon = props.unit_preset
        return context.window_manager.invoke_props_dialog(self, width=420, title="Make Animations from Folder",
                                                          confirm_text="Make Animations")

    def draw(self, context):
        col = self.layout.column()
        asks = getattr(self, "_asks", ["folder", "weapon"])
        if "folder" in asks:
            col.label(text="Where are the clips you downloaded from Mixamo?")
            col.prop(self, "clips_dir", text="")
        if "weapon" in asks:
            fits, why = presets.guess_from_names([f.name for f in presets.folder_clips(_abs(self.clips_dir))])
            col.label(text="What does this unit fight with?")
            if fits:
                col.label(text=f"({why}: that fits {len(fits)} weapon types)")
            col.prop(self, "weapon", text="")

    def execute(self, context):
        props = context.scene.tw_bridge
        if self.properties.is_property_set("clips_dir") and self.clips_dir:
            props.batch_input_dir = self.clips_dir
        if self.properties.is_property_set("weapon"):
            props.unit_preset = self.weapon     # also marks it chosen and sets panel 1's Weapon
        try:
            level, lines = make_animations(context, props)
        except _Stop as exc:
            _store_summary(props, [str(exc)])
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        _store_summary(props, lines)
        self.report({level}, lines[0] + " Summary in the Start here panel and the Text Editor (\"TW Summary\").")
        return {"FINISHED"}


# ---------------------------------------------------------------- Make Unit from Model (A6)

def _armature_of(mesh):
    for m in mesh.modifiers:
        if m.type == "ARMATURE" and m.object is not None:
            return m.object
    return mesh.parent if mesh.parent is not None and mesh.parent.type == "ARMATURE" and mesh.vertex_groups else None


def _is_game_rig(arm, target) -> bool:
    return arm is target or ("be_prop_1" in arm.data.bones and "animroot" in arm.data.bones)


def plan_unit(context, props) -> dict:
    """What Make Unit from Model will do with the selection, before doing anything:
    {'meshes', 'move' {source armature name: [mesh names]}, 'from_ca' [mesh names], 'on_rig' [mesh names],
     'mode' WHOLE/ARMOUR/PARTS, 'ask' (whole or armour: CA's reference parts are in the scene), 'stop' (a plain
     message when it can't go on)}."""
    sel = list(context.selected_objects)
    meshes = [o for o in sel if o.type == "MESH" and o.data.polygons and not o.get(ca_import.REF)]
    for arm in [o for o in sel if o.type == "ARMATURE"]:
        meshes += [o for o in context.scene.objects if o.type == "MESH" and o not in meshes and o.data.polygons
                   and not o.get(ca_import.REF) and (o.parent is arm or _armature_of(o) is arm)]
    plan = {"meshes": meshes, "move": {}, "from_ca": [], "on_rig": [], "mode": "WHOLE", "ask": False, "stop": ""}
    if not meshes:
        arms = [o.name for o in sel if o.type == "ARMATURE"]
        plan["stop"] = (f"{arms[0]} has no mesh: download the character again from Mixamo with Skin: With Skin"
                        if arms else "Select your model (its meshes, or its armature).")
        return plan
    target = props.target_armature
    refs = ca_import.reference_objects(context, body_only=False)
    bare = []
    for m in meshes:
        arm = _armature_of(m)
        if arm is not None and _is_game_rig(arm, target):
            plan["on_rig"].append(m.name)
        elif arm is not None:
            plan["move"].setdefault(arm.name, []).append(m.name)
        elif refs:
            plan["from_ca"].append(m.name)
        else:
            bare.append(m.name)
    if bare:
        plan["stop"] = (f"{', '.join(bare[:4])} {'has' if len(bare) == 1 else 'have'} no skeleton: give the model one "
                        "(upload it to Mixamo's auto-rigger and download it With Skin), or Import CA Model to copy "
                        "weights from CA's body")
        return plan
    tagged = [m for m in meshes if m.tw_part.slot != "NONE"]
    if tagged and len(tagged) < len(meshes):
        rest = [m.name for m in meshes if m.tw_part.slot == "NONE"]
        plan["stop"] = (f"Some meshes have a TW Slot and some don't: give {', '.join(rest[:4])} a TW Slot too (panel 3, "
                        "Pharaoh unit, The model is: Parts), or set the others back to Not a part")
    elif tagged:
        plan["mode"] = "PARTS"
    elif refs:
        plan["ask"] = True
        plan["mode"] = props.export_part if props.export_part in ("WHOLE", "ARMOUR") else "WHOLE"
    return plan


def make_unit(context, props, mode: str) -> tuple[str, list[str]]:
    plan = plan_unit(context, props)
    if plan["stop"]:
        raise _Stop(plan["stop"])
    _profile, _fps, _out_dir = _pkg()
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    lines, warn = [], False
    use_preset(props)
    if not props.output_dir:
        out = _default_output(props)
        if out is None:
            raise _Stop("Set an Output Folder (panel 3), or save the .blend first so the unit goes next to it.")
        props.output_dir = str(out)
        lines.append(f"Output Folder was empty: using {out}")
    meshes = plan["meshes"]
    if props.target_armature is None:
        if props.game != "PHARAOH":
            raise _Stop("Set the Target Rig (TW) in panel 1 first (Warhammer III has no built-in rig).")
        _op("Add Pharaoh Rig", bpy.ops.tw_bridge.add_pharaoh_rig)
        lines.append(f"Added Pharaoh's rig ({props.target_armature.name}) as the Target Rig.")
    # 1. onto the game rig
    for arm_name, names in plan["move"].items():
        src = bpy.data.objects[arm_name]
        props.source_armature = src
        _select(context, [src], src)
        _op("Auto-Align", bpy.ops.tw_bridge.auto_align)
        objs = [bpy.data.objects[n] for n in names]
        _select(context, objs)
        _op("Move Mesh Skin to TW Rig", bpy.ops.tw_bridge.transfer_skin)
        fit = " and fitted to the game skeleton's proportions" if props.fit_proportions else ""
        lines.append(f"Moved {', '.join(names[:4])}{' ...' if len(names) > 4 else ''} from {arm_name} onto the game rig{fit}.")
    if plan["from_ca"]:
        objs = [bpy.data.objects[n] for n in plan["from_ca"]]
        _select(context, objs)
        _op("Weights from CA Body", bpy.ops.tw_bridge.weights_from_ca)
        lines.append(f"Weighted {', '.join(plan['from_ca'][:4])} from CA's body.")
    if plan["on_rig"] and not plan["move"] and not plan["from_ca"]:
        lines.append("Already on the game rig.")
    # 2. triangle budget
    if mode == "ARMOUR" and props.tri_budget == "WHOLE":
        props.tri_budget = "ARMOUR"
    if mode != "PARTS":
        label, limit = (budget.BUDGETS["ARMOUR"][0], budget.BUDGETS["ARMOUR"][1]) if mode == "ARMOUR" else _budget_of(props)
        before = budget.total(meshes)
        if before > limit:
            _select(context, meshes)
            _op("Reduce to Budget", bpy.ops.tw_bridge.reduce_to_budget)
            after = budget.total(meshes)
            lines.append(f"Triangles {before:,} -> {after:,} (the {label.lower()} budget is {limit:,}).")
            warn = warn or after > limit
        else:
            lines.append(f"Triangles {before:,}: within the {label.lower()} budget ({limit:,}).")
    # 3. the look, against CA's soldiers
    _select(context, meshes)
    _op("Looks Like CA?", bpy.ops.tw_bridge.look_report)
    looks = [f"{i.obj_name}: {i.message}" for i in props.issues]
    lines.append("Look: everything within CA's range." if not looks else
                 f"Look: {len(looks)} thing(s) outside CA's range (full report in the Text Editor, \"TW Look Report\"):")
    lines += [f"  {x}" for x in looks[:4]] + ([f"  (+{len(looks) - 4} more)"] if len(looks) > 4 else [])
    # 4. export (and its detail-level check)
    props.export_part = mode
    _select(context, meshes)
    _op("Export Pharaoh Unit", bpy.ops.tw_bridge.export_pharaoh_unit)
    out = _out_dir(props) / "textures"
    stem = _stem(props)
    what = {"WHOLE": "the whole soldier", "ARMOUR": "armour over CA's body", "PARTS": "a character in parts"}[mode]
    files = sorted(p.name for p in out.glob(f"{stem}*") if p.suffix in (".rigid_model_v2", ".json"))
    lines.insert(0, f"Exported {what} to {out}: {', '.join(files[:6])}{' ...' if len(files) > 6 else ''}.")
    tex = [f"{i.obj_name}: {i.message}" for i in props.issues]
    if tex:
        warn = True
        lines.append(f"Textures: {len(tex)} warning(s), e.g. {tex[0]}")
    if props.detail_check_line:
        lines.append(props.detail_check_line)
        warn = warn or ": PASS" not in props.detail_check_line
    lines.append("Next, in the unit editor: section 7 (the unit's art), folder " + str(out) + ".")
    return ("WARNING" if warn or looks else "INFO"), lines


def _stem(props) -> str:
    from .core import gltf_exporter
    return gltf_exporter.safe_stem(props.export_name)


class TWBRIDGE_OT_make_unit(bpy.types.Operator):
    """Added by a separate AI (presets, roadmap A6)."""
    bl_idname = "tw_bridge.make_unit"
    bl_label = "Make Unit from Model"
    bl_description = ("Turn the selected model into the game's unit files in one go: puts it on the game rig (moving "
                      "its skin and fitting it to the game's proportions, or copying weights from CA's body), keeps it "
                      "within CA's triangle budget, checks the look against CA's soldiers, exports it whole, as armour "
                      "or in parts, checks the detail levels, and sums up. Asks only what it can't work out")
    bl_options = {"REGISTER", "UNDO"}

    model_is: EnumProperty(
        name="The model is",
        items=[("WHOLE", "The whole soldier", "Your model is the whole person (it gets its own far-away stand-in)"),
               ("ARMOUR", "Armour over CA's body", "Your model is worn over CA's body (CA's reference parts are not "
                                                    "exported; the unit keeps CA's stand-in)")])

    def invoke(self, context, event):
        props = context.scene.tw_bridge
        plan = plan_unit(context, props)
        if plan["stop"]:
            self.report({"ERROR"}, plan["stop"])
            return {"CANCELLED"}
        if props.output_dir or _default_output(props) is not None:
            if not plan["ask"]:
                return self.execute(context)
        self._plan = plan
        self.model_is = plan["mode"] if plan["mode"] in ("WHOLE", "ARMOUR") else "WHOLE"
        return context.window_manager.invoke_props_dialog(self, width=420, title="Make Unit from Model",
                                                          confirm_text="Make Unit")

    def draw(self, context):
        col = self.layout.column()
        props = context.scene.tw_bridge
        plan = getattr(self, "_plan", {"ask": True})
        if not props.output_dir and _default_output(props) is None:
            col.label(text="Where should the unit's files go?")
            col.prop(props, "output_dir", text="")
        if plan.get("ask"):
            col.label(text="CA's parts are in the scene. Is your model")
            col.prop(self, "model_is", expand=True)

    def execute(self, context):
        props = context.scene.tw_bridge
        plan = plan_unit(context, props)
        mode = plan["mode"]
        if plan["ask"] and self.properties.is_property_set("model_is"):   # answered in the popup (or given by a script)
            mode = self.model_is
        try:
            level, lines = make_unit(context, props, mode)
        except _Stop as exc:
            _store_summary(props, [str(exc)])
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        _store_summary(props, lines)
        self.report({level}, lines[0] + " Summary in the Start here panel and the Text Editor (\"TW Summary\").")
        return {"FINISHED"}


# ---------------------------------------------------------------- Mixamo shopping list (A9)

class TWBRIDGE_OT_check_downloads(bpy.types.Operator):
    """Added by a separate AI (presets, roadmap A9)."""
    bl_idname = "tw_bridge.check_downloads"
    bl_label = "Check Downloads"
    bl_description = ("Open every file in the Mixamo clips folder and check how it was downloaded (format, skin, frames "
                      "per second, keyframe reduction, In Place), with what to choose on Mixamo instead. Also writes the "
                      "shopping list, ticked, to the Text Editor (\"TW Mixamo Shopping List\")")
    bl_options = {"REGISTER"}

    def execute(self, context):
        props = context.scene.tw_bridge
        folder = _abs(props.batch_input_dir)
        if folder is None or not folder.is_dir():
            self.report({"ERROR"}, "Set the Mixamo Clips Folder first.")
            return {"CANCELLED"}
        key = use_preset(props) or props.unit_preset
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        rows = mixamo_check.check_folder(context, folder)
        fixes = [n for r in rows for n in r["notes"] if r["fix"]]
        chars = [r["file"] for r in rows if r.get("character") and r.get("skin")]
        props.download_notes = "\n".join(fixes)
        body = getattr(props, "clip_body", "FOOT")   # round 6 (separate AI "polish"): the list for Who moves
        text = presets.plain_list(key, presets.checklist(folder, key, anim_export.role_of, body), body)
        text += "\n\nDownload check:\n" + ("\n".join(f"  {n}" for r in rows for n in r["notes"]) or "  all good")
        txt = bpy.data.texts.get(SHOPPING_TEXT) or bpy.data.texts.new(SHOPPING_TEXT)
        txt.clear()
        txt.write(text + "\n")
        msg = (f"Checked {len(rows)} file(s): " + (f"{len(fixes)} to download again with other settings (listed in the "
               "panel)" if fixes else "all downloaded right") + (f"; character: {', '.join(chars)}" if chars else ""))
        self.report({"WARNING"} if fixes else {"INFO"}, msg)
        return {"FINISHED"}


_CACHE: dict = {}


def _checklist_cached(folder: Path | None, key: str, body: str = "FOOT"):
    try:
        stamp = folder.stat().st_mtime if folder is not None and folder.is_dir() else 0
    except OSError:
        stamp = 0
    ck = (str(folder), stamp, key, anim_export.PRESET["roles"], body)   # body: round 6 (separate AI "polish")
    if _CACHE.get("key") != ck:
        _CACHE.update(key=ck, rows=presets.checklist(folder, key, anim_export.role_of, body))
    return _CACHE["rows"]


def _wrapped(col, text, icon="NONE", width=62):
    for k, part in enumerate(textwrap.wrap(text, width) or [""]):
        col.label(text=part, icon=icon if k == 0 else "BLANK1")


class TWBRIDGE_PT_start(bpy.types.Panel):
    """Added by a separate AI (presets, roadmap A8, A9, A6)."""
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "TW Bridge"
    bl_label = "Start Here"
    bl_idname = "TWBRIDGE_PT_start"

    def draw(self, context):
        layout, props = self.layout, context.scene.tw_bridge
        key = use_preset(props)
        col = layout.column()
        col.label(text="What does this unit fight with?")
        col.prop(props, "unit_preset", text="")
        if not key:
            col.label(text="Panel 1's Weapon was set to an older choice by hand", icon="INFO")
        elif key != props.unit_preset:
            col.label(text=f"Panel 1's Weapon says {presets.get(key)['label']}: that is used", icon="INFO")
        if hasattr(props, "clip_body"):   # D10 P1 (separate AI, chariot2): foot soldier or chariot crew
            col.prop(props, "clip_body", text="Who moves")
        col.prop(props, "batch_input_dir", text="Clips")
        big = col.column(align=True)
        big.scale_y = 1.4
        big.operator("tw_bridge.make_animations", icon="RENDER_ANIMATION")
        big.operator("tw_bridge.make_unit", icon="OUTLINER_OB_ARMATURE")
        if props.one_button_summary:
            box = layout.box()
            for k, line in enumerate(props.one_button_summary.splitlines()[:16]):
                _wrapped(box, line, "INFO" if k == 0 else "NONE")

        box = layout.box()
        row = box.row()
        row.prop(props, "show_shopping", text="", icon="TRIA_DOWN" if props.show_shopping else "TRIA_RIGHT", emboss=False)
        row.label(text="Mixamo shopping list", icon="IMPORT")
        if not props.show_shopping:
            return
        p = presets.get(key or props.unit_preset)
        body = getattr(props, "clip_body", "FOOT")   # round 6 (separate AI "polish"): the list for Who moves
        _wrapped(box, p["note"])
        if presets.body_note(key or props.unit_preset, body):
            _wrapped(box, presets.body_note(key or props.unit_preset, body), "INFO")
        sub = box.column(align=True)
        sub.label(text="Download settings on Mixamo:")
        for setting, value, _why in presets.DOWNLOAD_SETTINGS:
            sub.label(text=f"{setting}: {value}", icon="DOT")
        sub = box.column(align=True)
        for it in _checklist_cached(_abs(props.batch_input_dir), key or props.unit_preset, body):
            names = ", ".join(it["names"]) if it["names"] else it["example"]
            got = f"  ({', '.join(it['have'][:2])})" if it["have"] and not it["names"] else ""
            _wrapped(sub, f"{it['what']}{'' if it['needed'] else ' (nice to have)'}: {names}{got}",
                     "CHECKBOX_HLT" if it["have"] else "CHECKBOX_DEHLT")
        box.operator("tw_bridge.check_downloads", icon="VIEWZOOM")
        for line in props.download_notes.splitlines()[:6]:
            _wrapped(box, line, "ERROR")
        c = p["copy_from"]
        if body in presets.NEXT_STEP:   # round 6 (separate AI "polish")
            _wrapped(box, presets.next_step(key or props.unit_preset, body), "COPYDOWN")   # next_step: round 8 ("horsearcher")
        else:
            _wrapped(box, f"Unit editor: copy {c['name']} ({c['table']})", "COPYDOWN")

    @classmethod
    def register(cls):     # Blender calls this when the panel is registered: keep the weapon type after a file loads
        if _on_load not in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.append(_on_load)

    @classmethod
    def unregister(cls):
        if _on_load in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(_on_load)


CLASSES = (TWBRIDGE_OT_make_animations, TWBRIDGE_OT_make_unit, TWBRIDGE_OT_check_downloads, TWBRIDGE_PT_start)
