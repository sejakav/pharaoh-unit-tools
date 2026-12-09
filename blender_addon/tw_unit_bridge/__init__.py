from pathlib import Path

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, PointerProperty, StringProperty
from mathutils import Vector

from . import bone_match_ui   # D7: other animation sources (separate AI)
from . import library_ui   # A3: the shared library folder (separate AI, builder ux)
from . import one_button      # A8, A9, A6: weapon type, Mixamo shopping list, one button per job (separate AI)
from . import missile_ui   # D6: bows, slings and javelins (separate AI)
from . import chariot_body_ui   # D10 P3: your own chariot body (separate AI, builder "chariotbody")
from . import horse_rig_ui   # round 7 (separate AI, builder "realdata"): Add Pharaoh Horse Rig
from . import horse_anim_ui   # round 8 (separate AI, builder "horseanim"): horse clips of your own
from . import armoury_ui   # round 10 (separate AI, builder "armoury"): CA's parts library, Import CA Part
from . import faction_colours_ui   # round 10 (separate AI, builder "factioncolours"): faction colours marked for you
from . import variety_ui   # round 10 (separate AI, builder "variety"): slots from collections, colour variants
from .bridge import ae_bridge
from .core import cape_weights   # D5 (separate AI)
from .core import anim_export, batch_retargeter, tw_rig, budget, ca_import, look, standin, gltf_exporter, rmv2_export, pharaoh_textures, profile_loader, retargeter, rig_aligner, skin_merger, validator, weapon_sets
from .core import missile   # D6 (separate AI)
from .core import crew_clip   # D10 P1 (separate AI, chariot2): chariot crew clips
from .core import rider   # D10 P2b: rider clips (separate AI, builder "cavalry")


def _is_armature(self, obj):
    return obj.type == "ARMATURE"


def _profile(props) -> dict:
    prof = profile_loader.load_skeleton_profile(bpy.path.abspath(props.custom_skeleton_map) if props.custom_skeleton_map else "")
    return bone_match_ui.with_user_choice(props, prof)   # D7: the user's answer to "please check the bones"


def _fps(props) -> int:
    return weapon_sets.game_fps(props.game)


def _game_changed(self, _context):
    # added by a separate AI (v0.5.2): switching game picks that game's measured weapon set
    self.weapon_set = weapon_sets.DEFAULT_SET.get(self.game, self.weapon_set)


def _budget(props) -> tuple[str, int]:
    if props.tri_budget == "CUSTOM":
        return "custom", props.tri_budget_custom
    label, limit, _desc = budget.BUDGETS[props.tri_budget]
    return label, limit


def _out_dir(props) -> Path:
    return Path(bpy.path.abspath(props.output_dir))


class TWBridgeIssueItem(bpy.types.PropertyGroup):
    severity: StringProperty()
    obj_name: StringProperty()
    message: StringProperty()


def _faction_update(self, context):   # added by a separate AI (v0.5.8): the preview follows the colours
    look.preview_group((self.faction_primary, self.faction_secondary, self.faction_tertiary))


class TWPartSettings(bpy.types.PropertyGroup):
    """Added by a separate AI (v0.5.7): which part of a character a mesh is, for Export Pharaoh Unit as parts."""
    slot: EnumProperty(
        name="TW Slot",
        description="The slot of the game's model definition this mesh fills. Meshes with the same slot and version "
                    "are written as one model; the game picks one version per soldier",
        items=[("NONE", "Not a part", "Not tagged: for Whole soldier or Armour only")]
              + [(sl, sl, f"The {sl} slot of the unit's model definition") for sl in ca_import.PART_SLOTS],
        default="NONE",
    )
    version: StringProperty(
        name="Version",
        description="Meshes of the same slot with different versions become alternatives the game picks from per "
                    "soldier (1, 2, 3 or names such as wig, headcloth)",
        default="1",
    )
    weight: IntProperty(   # round 10 (separate AI, builder "variety")
        name="How often",
        description="How often the game gives a man this version, against the slot's other versions (2 = twice as "
                    "often as a version at 1). Written to the parts list; the unit editor writes it CA's way",
        default=1, min=1, max=9,
    )


class TWBridgeSettings(bpy.types.PropertyGroup):
    output_dir: StringProperty(
        name="Output Folder",
        description="Where .glb files and bone maps are written; import them in AssetEditor from here",
        subtype="DIR_PATH",
    )
    game_skeleton: StringProperty(
        name="Game Skeleton",
        default="humanoid01",
        description="Game skeleton AssetEditor should bind to. Used when the scene has no //skeleton//<name> "
                    "object (one comes in with every AssetEditor glTF). Leave blank to make AssetEditor build a new skeleton",
    )
    game: EnumProperty(
        name="Game",
        items=[("PHARAOH", "Pharaoh / Dynasties", "Animations are baked at 20 FPS, like CA's Pharaoh clips"),
               ("WH3", "Warhammer III", "Animations are baked at 30 FPS")],
        default="PHARAOH",
        update=_game_changed,
    )
    weapon_set: EnumProperty(
        # v0.7 (D1, separate AI): "Weapon" with plain choices. The identifiers and the numbers of the first four items
        # are unchanged (saved .blend files store the number), so older files and scripts keep their choice.
        name="Weapon",
        description="What the soldier holds: picks the weapon bones the hands hold, and where, in baked clips and for "
                    "Bind Prop. How it is held (two hands, overhand, Mixamo's shield on the forearm) is worked out from "
                    "each clip and reported after baking",
        items=[("pharaoh_mixamo_shield", "Sword or Khopesh + Shield",
                "One-hand weapon in the right hand (be_prop_1), shield on the left forearm (be_prop_2), as Mixamo's "
                "sword-and-shield clips hold it. Grip measured from CA's sword-and-shield clips", "NONE", 0),
               ("pharaoh_spear_shield", "Spear + Shield",
                "Spear in the right hand (be_prop_1, tip at the bone's +X), shield on the left forearm. A spear held "
                "overhand in a blow is turned so the tip points at the blow. Grip measured from CA's spear-and-shield clips",
                "NONE", 4),
               ("pharaoh_one_hand_axe", "Axe, Mace or Club (shield optional)",
                "One-hand axe, mace or club in the right hand (be_prop_1); a shield, if any, on the left forearm. Grip "
                "measured from CA's axe clips", "NONE", 5),
               ("pharaoh_two_handed_spear", "Two-Handed Spear",
                "Spear in both hands (be_prop_0), aimed through both fists in every frame; where the left hand lets go "
                "it stays in the right hand. Measured from CA's two-handed spear clips", "NONE", 6),
               ("pharaoh_two_handed_axe", "Two-Handed Axe, Hammer or Mace",
                "Axe, hammer or mace in both hands (be_prop_0), aimed through both fists in every frame, head past the "
                "higher hand. Measured from CA's two-handed hammer and axe clips", "NONE", 7),
               # D6 (separate AI): missile units; numbers 8 and 9, after D1's
               ("pharaoh_bow", "Bow",
                "Bow in the left hand (be_prop_3), arrow at the right-hand nock (be_prop_4), as CA's archers hold them. "
                "Clips baked with it that are named fire, shoot or aim tell the unit editor when the arrow leaves",
                "NONE", 8),
               ("pharaoh_javelin_shield", "Javelin + Shield",
                "Javelin in the right hand (be_prop_5), shield on the left forearm. Grip measured from CA's javelin "
                "clips; fire / throw clips tell the unit editor when the javelin leaves", "NONE", 9),
               # D6 round 3 (separate AI, missile2): number 10
               ("pharaoh_sling_shield", "Sling (+ Shield)",
                "Shield on the left forearm (be_prop_2) as Mixamo holds it; the sling needs no bone in the hand (CA's "
                "sling cords are their own animated prop). Fire clips tell the unit editor when the stone leaves",
                "NONE", 10),
               ("pharaoh_one_hand_shield", "Older: Sword + Shield, CA's Own Shield Grip",
                "Right hand holds be_prop_1, left hand holds be_prop_2, at the grip measured from CA's sword-and-shield "
                "clips (the knuckles through the shield: looks flat in Mixamo's poses)", "NONE", 1),
               ("wh3_two_handed", "Warhammer III: Two-Handed Weapon",
                "Right hand holds be_prop_0 at the grip measured from CA's two-handed hammer clips", "NONE", 2),
               ("rest_offset", "Older: Keep Rest Offset (not measured)",
                "be_prop_0 / be_prop_1 follow the right / left hand at their rest-pose distance (not measured; "
                "with CA's skeletons that is about 1.3 m from the hand)", "NONE", 3)],
        default="pharaoh_mixamo_shield",
    )
    asset_editor_exe: StringProperty(name="AssetEditor.exe", description="Optional, for the Launch button", subtype="FILE_PATH")

    source_armature: PointerProperty(name="Source Rig", type=bpy.types.Object, poll=_is_armature,
                                     description="The character or clip to take from: Mixamo, Unreal, Character "
                                                 "Creator, VRoid, Rigify, Biped, BVH mocap ... (bones are matched automatically)")
    target_armature: PointerProperty(name="Target Rig (TW)", type=bpy.types.Object, poll=_is_armature)
    custom_skeleton_map: StringProperty(
        name="Skeleton Map JSON",
        description="Optional bone map. Blank = built-in Mixamo -> Warhammer III humanoid01",
        subtype="FILE_PATH",
    )
    # D7 (separate AI): the user's answer when the automatic bone match asked them to check it
    bone_match_user: StringProperty(options={"HIDDEN"})
    bone_match_list: CollectionProperty(type=bone_match_ui.TWBoneMatchItem)
    bone_match_show_list: BoolProperty(options={"HIDDEN"})
    bone_match_filling: BoolProperty(options={"HIDDEN", "SKIP_SAVE"})
    match_rest_pose: BoolProperty(
        name="Match TW Rest Pose",
        description="Measure motion from the TW rig's rest stance (A-pose) instead of Mixamo's T-pose, so arms don't sit ~30 deg low",
        default=True,
    )
    fit_proportions: BoolProperty(
        name="Fit to TW Proportions",
        description="Also move each joint of the mesh onto the TW skeleton's joint: limbs are stretched or shortened along "
                    "their length (thickness, head, hands and feet keep their size), so elbows, knees and wrists bend where "
                    "the game bends them and weapons sit in the hand. Includes Match TW Rest Pose",
        default=True,
    )
    prune_unmapped_groups: BoolProperty(
        name="Remove Leftover Groups",
        description="After merging Mixamo weights onto TW bones, delete vertex groups that aren't TW bones",
        default=True,
    )
    prop_slot: EnumProperty(
        name="Prop Slot",
        items=[
            ("right_weapon", "Right Hand / Weapon", "Bind to the weapon set's right-hand weapon bone"),
            ("left_shield", "Left Hand / Shield", "Bind to the weapon set's left-hand bone (shield or off-hand)"),
            ("head_helmet", "Head / Helmet", "Bind to the head bone"),
        ],
        default="right_weapon",
    )
    props_follow_hands: BoolProperty(
        name="Weapon Bones Follow Hands",
        description="Key the weapon set's weapon bones into the hands in retargeted clips",
        default=True,
    )
    action_output_name: StringProperty(name="Output Action", description="Blank = <SourceAction>_TW")
    extract_root_motion: BoolProperty(
        name="Root Motion (XY)",
        description="Move the TW root bone with the Mixamo hips' horizontal travel",
        default=True,
    )
    in_place_anim: BoolProperty(name="Force In-Place", description="No horizontal travel (idles, combat loops)", default=False)

    batch_input_dir: StringProperty(name="Mixamo Clips Folder", subtype="DIR_PATH")
    batch_include_mesh: BoolProperty(
        name="Include Mesh in Clip Files",
        description="AssetEditor 0.79 only imports animations from a .glb that also has a mesh. On: each clip file "
                    "also carries the TW rig's meshes (AssetEditor then also makes a model you can delete)",
        default=True,
    )
    attacks_return: BoolProperty(   # added by a separate AI (v0.6.1)
        name="Attacks End Where They Start",
        description="CA's attacks step in and back, ending where they started. A clip named as an attack that travels "
                    "(Mixamo's lunging attack goes 3.3 m) has that travel taken off evenly when written as a Pharaoh .anim",
        default=True,
    )
    batch_write_anims: BoolProperty(   # added by a separate AI (v0.6.0)
        name="Write Pharaoh .anim Files",
        description="Also write each clip as the game's own animation file (humanoid01, 20 FPS, no AssetEditor step) "
                    "to <Output Folder>/anims/pharaoh, with clips.json for the unit editor's section 10",
        default=True,
    )
    batch_auto_in_place: BoolProperty(
        name="Guess In-Place From Filename",
        description="Idle/stand/block... clips stay in place; walk/run/charge... clips keep root motion",
        default=True,
    )

    export_name: StringProperty(name="Export Name", default="custom_unit")
    # A3 (added by a separate AI, builder ux): exports go into one library folder the unit editor lists
    save_to_library: BoolProperty(
        name="Save in Library",
        description="Save each unit and clip set in a folder of its own in the library (<Output Folder>/library, or the "
                    "Library Folder in the add-on's preferences), where the unit editor lists them. Off: the old "
                    "<Output Folder>/textures and <Output Folder>/anims/pharaoh",
        default=True,
    )
    clip_set_name: StringProperty(
        name="Clip Set Name",
        description="The library folder Export Pharaoh Animation and Batch Retarget write .anim files to. Empty: the "
                    "Mixamo Clips Folder's name, else my_clips",
        default="",
    )
    export_include_anims: BoolProperty(name="Include Active Animation", default=False)
    open_folder_after: BoolProperty(name="Open Folder After Export", default=False)
    texture_size: EnumProperty(
        name="Texture Size",
        items=[("0", "Auto", "The size of the material's biggest image (256 to 4096)"),
               ("512", "512", ""), ("1024", "1024", ""), ("2048", "2048", ""), ("4096", "4096", "")],
        default="0",
    )
    faction_mask: PointerProperty(
        name="Faction Mask",
        type=bpy.types.Image,
        description="Optional picture whose red, green and blue mark where the game paints the faction's colours. "
                    "Blank = no faction colours",
    )
    # added by a separate AI (v0.5.5): your own armour on CA's bodies
    export_part: EnumProperty(
        name="The model is",
        items=[("WHOLE", "Whole soldier", "Your model is the whole soldier (with a far-away stand-in)"),
               ("ARMOUR", "Armour only", "Your model is armour worn over CA's body: CA reference parts are skipped, no "
                                         "stand-in is written (the unit keeps CA's), and the armour budget applies"),
               ("PARTS", "Parts", "A character in parts (v0.5.7): each mesh's TW Slot and Version say which part it is; "
                                  "one model per slot and version, one far-away stand-in from the first versions, and "
                                  "a parts list for the unit editor's \"parts\" mode")],
        default="WHOLE",
    )
    ca_weights_from: EnumProperty(
        name="Weights From",
        items=[("BODY", "CA body", "The imported CA body parts (slot Body); all CA parts if there is no body"),
               ("ALL", "All CA parts", "Every imported CA part, helmets and armour too")],
        default="BODY",
    )
    # added by a separate AI (v0.5.8): the look pass
    faction_primary: bpy.props.FloatVectorProperty(
        name="Primary", subtype="COLOR", size=3, min=0, max=1, default=look.DEFAULT_FACTION[0],
        description="Faction preview: the colour where the mask is red", update=_faction_update)
    faction_secondary: bpy.props.FloatVectorProperty(
        name="Secondary", subtype="COLOR", size=3, min=0, max=1, default=look.DEFAULT_FACTION[1],
        description="Faction preview: the colour where the mask is green", update=_faction_update)
    faction_tertiary: bpy.props.FloatVectorProperty(
        name="Tertiary", subtype="COLOR", size=3, min=0, max=1, default=look.DEFAULT_FACTION[2],
        description="Faction preview: the colour where the mask is blue", update=_faction_update)
    standin_kind: EnumProperty(   # added by a separate AI (v0.5.9)
        name="Far Away",
        items=[("SHAPES", "Built from the parts", "Simple shapes per body segment, with the weapon and shield imported "
                                                  "as CA reference, painted from the real model (as CA's stand-ins)"),
               ("CUT", "Cut-down copy", "The model itself cut down to about 300 triangles (0.5.4-0.5.8)")],
        default="SHAPES",
    )
    bake_distance: bpy.props.FloatProperty(
        name="Bake Reach", default=0.02, min=0.001, max=0.5, unit="LENGTH",
        description="How far from the game mesh the detailed mesh's surface is looked for (cage extrusion)")

    # added by a separate AI (v0.5.6)
    ca_weights_cloth: BoolProperty(
        name="Skirt or kilt",
        description="The selected meshes are a skirt or kilt in one closed piece: take weights from every CA part (so it "
                    "follows CA's kilt and its skirt bones), leave out CA's side-flap bones (they swing CA's wrapped "
                    "flaps outward, which folds a closed kilt into a wedge), and smooth the weights",
        default=False,
    )

    tri_budget: EnumProperty(
        name="Triangle Budget",
        description="How many triangles the selected meshes may have, from CA's own Pharaoh models",
        items=[(k, f"{v[0]} ({v[1]:,})", v[2]) for k, v in budget.BUDGETS.items()]
              + [("CUSTOM", "Custom", "Your own number")],
        default="WHOLE",
    )
    tri_budget_custom: bpy.props.IntProperty(name="Triangles", default=10000, min=100, max=200000)

    # D11 (added by a separate AI): the last detail-level check
    detail_check_line: StringProperty(name="Detail Levels", description="The last detail-level check's result")
    detail_check_flat: StringProperty(description="Meshes the last detail-level check found flat-shaded (comma list)")

    # A8, A9, A6 (presets, separate AI): the panel "Start here" (one_button.py)
    unit_preset: EnumProperty(
        name="What does this unit fight with?",
        description="Sets the weapon grips (panel 1's Weapon), how clip names are read, which CA unit to copy in the unit "
                    "editor (written into clips.json) and the Mixamo shopping list",
        items=one_button.presets.enum_items(), default=one_button.presets.DEFAULT, update=one_button.preset_changed)
    unit_preset_chosen: BoolProperty(options={"HIDDEN"})
    show_shopping: BoolProperty(name="Mixamo shopping list", default=True)
    one_button_summary: StringProperty(options={"HIDDEN"})
    download_notes: StringProperty(options={"HIDDEN"})
    # D6 round 3 (separate AI, missile2): a bow fire or aim clip that shoots more than 20 degrees off forward is turned
    missile_face_forward: BoolProperty(
        name="Face the Shot Forward", default=True,
        description="A bow's fire or aim clip whose shot points more than 20 degrees away from forward (a Mixamo archer "
                    "standing side-on) is turned at export so the arrow leaves straight ahead, where the game launches it. "
                    "Off: the clip is written as it is and the export warns")
    # D10 P1 (separate AI, chariot2): chariot crew clips stand still on the chariot (core/crew_clip.py)
    clip_body: EnumProperty(
        name="Who moves",
        description="Who the Pharaoh .anim clips are for. Chariot crew: the root stays where the chariot puts the "
                    "crewman (no travel, no turning), as CA's crew clips; for the unit editor's Chariot and crew section. "
                    "Rider: seated in the saddle for a horsemen unit (the editor puts it on the horse's path)",
        items=crew_clip.BODIES, default="FOOT")

    # D6 round 5 (separate AI, missile3): Join Clips (join_ui.py): draw + aim + release actions into one fire clip
    join_draw: PointerProperty(name="Draw", type=bpy.types.Action,
                               description="Optional: the clip that draws the arrow (or winds up the throw)")
    join_aim: PointerProperty(name="Aim (hold)", type=bpy.types.Action,
                              description="Optional: the clip that holds the aim at full draw")
    join_release: PointerProperty(name="Release", type=bpy.types.Action,
                                  description="The clip that lets go of the arrow, stone or javelin; its RELEASE "
                                              "marker is carried over (guessed on it when it has none)")
    join_full_draw: BoolProperty(
        name="Start at Full Draw", default=True,
        description="Join as release, draw, aim so the fire clip starts and ends at full draw, like the game's own fire "
                    "clips (it then loops after the aim without a jump). Off: draw, aim, release, in that order")

    issues: CollectionProperty(type=TWBridgeIssueItem)


def _store_issues(props, found):
    props.issues.clear()
    for issue in found:
        item = props.issues.add()
        item.severity, item.obj_name, item.message = issue.severity, issue.obj_name, issue.message


class _RigOperator:
    """Shared checks and error reporting for operators that need both rigs."""

    def rigs(self, props, need_source=True):
        if props.target_armature is None and props.game == "PHARAOH":   # v0.7.0 (A2): the add-on's own rig
            props.target_armature = tw_rig.build_rig(bpy.context)
            self.report({"INFO"}, "No Target Rig was set: added Pharaoh's rig (humanoid01s) and used it.")
        if (need_source and not props.source_armature) or not props.target_armature:
            self.report({"ERROR"}, "Assign the Source Rig and Target Rig (TW) first.")
            return False
        return True

    def fail(self, exc):
        self.report({"ERROR"}, str(exc))
        return {"CANCELLED"}


class TWBRIDGE_OT_add_pharaoh_rig(bpy.types.Operator):
    """Added by a separate AI (v0.7.0, roadmap A2)."""
    bl_idname = "tw_bridge.add_pharaoh_rig"
    bl_label = "Add Pharaoh Rig"
    bl_description = ("Add Pharaoh's soldier skeleton (humanoid01s) and make it the Target Rig. The same rig AssetEditor "
                      "exports, built from data the add-on carries, so no AssetEditor export is needed")

    def execute(self, context):
        props = context.scene.tw_bridge
        props.target_armature = tw_rig.build_rig(context)
        self.report({"INFO"}, f"Added {props.target_armature.name} (75 bones) as the Target Rig.")
        return {"FINISHED"}


class TWBRIDGE_OT_add_rig_from_skeleton(bpy.types.Operator):
    """Added by a separate AI (builder "horse", D10 P3): a game rig from a skeleton .anim (the horse's horse01)."""
    bl_idname = "tw_bridge.add_rig_from_skeleton"
    bl_label = "Add Rig from Skeleton File"
    bl_description = ("Add a game skeleton from its .anim file (the horse: horse01.anim, which the unit editor's \"Copy "
                      "CA's horse for Blender\" copies) and make it the Target Rig. Import CA Model, Weights from CA "
                      "Body and Export Pharaoh Unit then work on it")
    filter_glob: StringProperty(default="*.anim", options={"HIDDEN"})
    filepath: StringProperty(subtype="FILE_PATH")

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        from .core import game_skeleton
        try:
            obj = game_skeleton.build_rig_from_file(context, bpy.path.abspath(self.filepath))
        except (OSError, ValueError, KeyError) as exc:
            self.report({"ERROR"}, f"Not a game skeleton file: {exc}")
            return {"CANCELLED"}
        context.scene.tw_bridge.target_armature = obj
        n = len(obj.data.bones)
        self.report({"INFO"}, f"Added {obj.name} ({n} bones) as the Target Rig. Next: Import CA Model (CA's horse), "
                              "fit your model over it, Weights from CA Body, Export Pharaoh Unit.")
        return {"FINISHED"}


class TWBRIDGE_OT_validate(bpy.types.Operator):
    bl_idname = "tw_bridge.validate_selection"
    bl_label = "Validate Selection"
    bl_description = "Check selected meshes and rigs against Total War limits"

    def execute(self, context):
        props = context.scene.tw_bridge
        found = validator.validate_selection(context, _fps(props), weapon_sets.GAMES[props.game][0], _budget(props))
        _store_issues(context.scene.tw_bridge, found)
        if not found:
            self.report({"INFO"}, "All checks passed.")
        else:
            errs = sum(1 for i in found if i.severity == "ERROR")
            self.report({"WARNING"}, f"Found {errs} error(s) and {len(found) - errs} warning(s).")
        return {"FINISHED"}


class TWBRIDGE_OT_fix_weights(bpy.types.Operator):
    bl_idname = "tw_bridge.fix_weights"
    bl_label = "Fix 4-Bone Weights"
    bl_description = "Limit vertex weights to 4 bones and normalize on selected meshes"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        fixed = 0
        for obj in list(context.selected_objects):
            if obj.type != "MESH" or not obj.vertex_groups:
                continue
            with context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
                bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
                bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
            fixed += 1
        self.report({"INFO"}, f"Limited & normalized weights on {fixed} mesh(es).")
        return {"FINISHED"}


class TWBRIDGE_OT_auto_align(_RigOperator, bpy.types.Operator):
    bl_idname = "tw_bridge.auto_align"
    bl_label = "Auto-Align Mixamo to TW Rig"
    bl_description = "Turn, scale and move the Mixamo rig to face, stand and measure like the TW rig"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.tw_bridge
        if not self.rigs(props):
            return {"CANCELLED"}
        try:
            stats = rig_aligner.auto_align_source_to_target(props.source_armature, props.target_armature, _profile(props))
        except (profile_loader.BoneMapError, FileNotFoundError) as exc:
            return self.fail(exc)
        msg = f"Aligned: turned {stats['yaw_delta_deg']} deg, scaled {stats['scale_factor']}x."
        if stats.get("stood_up"):   # D7
            msg += " The rig was lying down; it now stands."
        if stats.get("bones_asked"):
            msg += " Bones matched by shape: please check them under Source Rig."
        self.report({"WARNING"} if stats.get("bones_asked") else {"INFO"}, msg)
        return {"FINISHED"}


class TWBRIDGE_OT_export_bone_map(_RigOperator, bpy.types.Operator):
    bl_idname = "tw_bridge.export_bone_map"
    bl_label = "Save Map JSON"
    bl_description = "Save the current bone match as an editable JSON map (for other skeletons)"

    def execute(self, context):
        props = context.scene.tw_bridge
        if not self.rigs(props):
            return {"CANCELLED"}
        if not props.output_dir:
            self.report({"ERROR"}, "Set an Output Folder first.")
            return {"CANCELLED"}
        try:
            saved = profile_loader.export_resolved_profile(
                [b.name for b in props.source_armature.data.bones],
                [b.name for b in props.target_armature.data.bones],
                bone_match_ui.bone_matcher.profile_for_source(props.source_armature, _profile(props)),   # D7: this rig's names
                _out_dir(props) / f"bonemap_{gltf_exporter.safe_stem(props.target_armature.name)}.json",
            )
        except (FileNotFoundError, profile_loader.BoneMapError) as exc:
            return self.fail(exc)
        props.custom_skeleton_map = str(saved)
        self.report({"INFO"}, f"Saved bone map to {saved}")
        return {"FINISHED"}


class TWBRIDGE_OT_transfer_skin(_RigOperator, bpy.types.Operator):
    bl_idname = "tw_bridge.transfer_skin"
    bl_label = "Move Mesh Skin to TW Rig"
    bl_description = "Bend the selected Mixamo mesh(es) into the TW rest pose, move their weights onto TW bones, and rebind"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.tw_bridge
        if not self.rigs(props):
            return {"CANCELLED"}
        meshes = [o for o in context.selected_objects if o.type == "MESH"]
        if not meshes:
            self.report({"ERROR"}, "Select at least one rigged mesh.")
            return {"CANCELLED"}
        notes = []
        try:
            profile = _profile(props)
            for mesh_obj in meshes:
                stats = skin_merger.transfer_mesh_skin_to_tw_rig(
                    context, mesh_obj, props.source_armature, props.target_armature, profile,
                    remove_unmapped_groups=props.prune_unmapped_groups, match_rest_pose=props.match_rest_pose,
                    fit_proportions=props.fit_proportions,
                )
                if stats["note"]:
                    notes.append(f"{mesh_obj.name}: {stats['note']}")
        except (profile_loader.BoneMapError, FileNotFoundError, RuntimeError) as exc:
            return self.fail(exc)
        fitted = " Fitted to the TW skeleton's joints." if props.fit_proportions and not notes else ""
        self.report({"WARNING"} if notes else {"INFO"},
                    f"Moved {len(meshes)} mesh(es) to {props.target_armature.name}.{fitted}" + (" " + "; ".join(notes) if notes else ""))
        return {"FINISHED"}


class TWBRIDGE_OT_bind_rigid_prop(_RigOperator, bpy.types.Operator):
    bl_idname = "tw_bridge.bind_rigid_prop"
    bl_label = "Bind Selected Prop"
    bl_description = ("Bind the selected weapon, shield or helmet mesh 100% to the weapon set's bone. A weapon placed in "
                      "the hand is first moved to that bone's rest spot (where CA keeps weapon meshes) so it lands in the hand in game")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.tw_bridge
        if not self.rigs(props, need_source=False):
            return {"CANCELLED"}
        meshes = [o for o in context.selected_objects if o.type == "MESH"]
        if not meshes:
            self.report({"ERROR"}, "Select a prop mesh (weapon, shield, or helmet).")
            return {"CANCELLED"}
        arm = props.target_armature
        try:
            profile = _profile(props)
            bone = weapon_sets.slot_bone(profile, props.weapon_set, props.prop_slot)
            follow, notes = weapon_sets.resolve(profile, props.weapon_set, arm)
        except (FileNotFoundError, ValueError) as exc:
            return self.fail(exc)
        if not bone or bone not in arm.data.bones:
            self.report({"ERROR"}, f"No bone for slot '{props.prop_slot}' on {arm.name} (weapon set wants '{bone}').")
            return {"CANCELLED"}
        moved = []
        for mesh_obj in meshes:
            if bone in follow and props.weapon_set != "rest_offset":
                hand, in_hand = follow[bone]
                # added by a separate AI (v0.5.2): a weapon modelled in the hand goes to CA's spot for weapon meshes
                held = arm.matrix_world @ arm.pose.bones[hand].matrix.to_translation()
                rest = arm.matrix_world @ arm.data.bones[bone].head_local
                centre = mesh_obj.matrix_world @ (sum((Vector(c) for c in mesh_obj.bound_box), Vector()) / 8.0)
                if (centre - held).length < (centre - rest).length:
                    move = weapon_sets.grip_relocation(arm, bone, hand, in_hand)
                    mesh_obj.matrix_world = arm.matrix_world @ move @ arm.matrix_world.inverted() @ mesh_obj.matrix_world
                    moved.append(mesh_obj.name)
            skin_merger.bind_rigid_prop_to_bone(mesh_obj, arm, bone)
        msg = f"Bound {len(meshes)} prop(s) to '{bone}'."
        if moved:
            msg += (f" Moved {', '.join(moved)} from the hand to {bone}'s rest spot, as CA does; "
                    "it shows in the hand once a clip plays.")
        if notes:
            msg += " " + "; ".join(notes)
        self.report({"WARNING"} if notes else {"INFO"}, msg)
        return {"FINISHED"}


class TWBRIDGE_OT_retarget_anim(_RigOperator, bpy.types.Operator):
    bl_idname = "tw_bridge.retarget_anim"
    bl_label = "Retarget Active Mixamo Action"
    bl_description = "Bake the Mixamo rig's active animation onto the TW rig at the game's frame rate (Pharaoh 20, Warhammer III 30 FPS)"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.tw_bridge
        if not self.rigs(props):
            return {"CANCELLED"}
        try:
            stats = retargeter.retarget_action_to_tw_rig(
                context, props.source_armature, props.target_armature, _profile(props),
                action_name=props.action_output_name, extract_root_motion=props.extract_root_motion,
                in_place=props.in_place_anim, match_rest_pose=props.match_rest_pose,
                props_follow_hands=props.props_follow_hands, tw_fps=_fps(props), weapon_set=props.weapon_set,
            )
        except (profile_loader.BoneMapError, FileNotFoundError, ValueError) as exc:
            return self.fail(exc)
        msg = f"Baked '{stats['action_name']}': {stats['frames']} frames at {stats['fps']} FPS, {stats['mapped_bones']} bones."
        if stats["props_following"]:
            msg += f" Weapon bones in hand: {', '.join(stats['props_following'])}."
        if stats["prop_notes"]:
            msg += " " + "; ".join(stats["prop_notes"])
        if stats.get("hold_notes"):   # v0.7 (D1, separate AI): what the weapon hold checks changed, one line each
            msg += " " + "; ".join(stats["hold_notes"])
        self.report({"WARNING"} if stats["prop_notes"] else {"INFO"}, msg)
        return {"FINISHED"}


class TWBRIDGE_OT_batch_retarget(_RigOperator, bpy.types.Operator):
    bl_idname = "tw_bridge.batch_retarget"
    bl_label = "Batch Retarget Folder"
    bl_description = "Retarget every .fbx/.glb/.bvh clip in the folder onto the TW rig and export one .glb per clip"

    def execute(self, context):
        props = context.scene.tw_bridge
        if not self.rigs(props, need_source=False):
            return {"CANCELLED"}
        if not props.output_dir or not props.batch_input_dir:
            self.report({"ERROR"}, "Set both the Output Folder and the Mixamo Clips Folder.")
            return {"CANCELLED"}
        if horse_anim_ui.horse_on(props):   # round 8 (separate AI, horseanim)
            self.report({"ERROR"}, "Batch Retarget makes soldier clips from Mixamo, which has no horses: with Who moves: "
                                   "Horse use Import CA Horse Clip or Retarget Quadruped Clip on the horse rig.")
            return {"CANCELLED"}
        try:
            results = batch_retargeter.batch_retarget_folder(
                context, Path(bpy.path.abspath(props.batch_input_dir)), _out_dir(props) / "anims",
                props.target_armature, _profile(props), extract_root_motion=props.extract_root_motion,
                auto_detect_in_place=props.batch_auto_in_place, default_in_place=props.in_place_anim,
                match_rest_pose=props.match_rest_pose, props_follow_hands=props.props_follow_hands,
                game_skeleton=props.game_skeleton, include_meshes=props.batch_include_mesh,
                tw_fps=_fps(props), weapon_set=props.weapon_set,
                write_anims=props.batch_write_anims and props.game == "PHARAOH",
                attacks_return=props.attacks_return,
                anim_dir=library_ui.clip_dir(props),   # A3 (separate AI): the library's clip set folder
                seat="rider" if crew_clip.rider_on(props) else None,   # D10 P2b (separate AI "cavalry")
            )
        except (FileNotFoundError, profile_loader.BoneMapError) as exc:
            return self.fail(exc)
        ok = [r for r in results if r["status"] == "OK"]
        bad = [r for r in results if r["status"] != "OK"]
        msg = f"Exported {len(ok)}/{len(results)} clip(s) to {_out_dir(props) / 'anims'}."
        if props.batch_write_anims and props.game == "PHARAOH":   # A3 (separate AI): where the game's clips went
            msg = msg[:-1] + f"; .anim files and clips.json in {library_ui.clip_dir(props)}."
        if bad:
            msg += f" {bad[0]['clip']}: {bad[0].get('reason', bad[0]['status'])}"
        notes = next((r["prop_notes"] for r in ok if r.get("prop_notes")), [])
        notes = notes + [r["bones_note"] for r in ok if r.get("bones_note")][:1]   # D7: matched by shape
        if notes:
            msg += " " + "; ".join(notes)
            bad = bad or notes
        holds = [n for r in ok for n in r.get("hold_notes", [])]   # v0.7 (D1, separate AI)
        if holds:
            msg += " Weapon holds: " + "; ".join(holds[:3]) + (f" (+{len(holds) - 3} more in batch_report.json)" if len(holds) > 3 else "")
        self.report({"WARNING"} if bad else {"INFO"}, msg)
        return {"FINISHED"}


class TWBRIDGE_OT_export_pharaoh_anim(_RigOperator, bpy.types.Operator):
    """Added by a separate AI (v0.6.0)."""
    bl_idname = "tw_bridge.export_pharaoh_anim"
    bl_label = "Export Pharaoh Animation"
    bl_description = ("Write the TW rig's active action as the game's own animation file (.anim, humanoid01, 20 FPS) "
                      "to the library (library/<Clip Set Name>; Save in Library off: <Output Folder>/anims/pharaoh), "
                      "and add it to clips.json for the unit editor's section 10")

    def execute(self, context):
        props = context.scene.tw_bridge
        arm = props.target_armature
        act = arm.animation_data.action if arm and arm.animation_data else None
        if arm is None or act is None:
            self.report({"ERROR"}, "The Target Rig (TW) needs an active action (retarget one first).")
            return {"CANCELLED"}
        if not props.output_dir:
            self.report({"ERROR"}, "Set an Output Folder first.")
            return {"CANCELLED"}
        folder = library_ui.clip_dir(props)   # A3 (separate AI): library/<clip set>, or anims/pharaoh
        folder.mkdir(parents=True, exist_ok=True)
        why = horse_anim_ui.mismatch(props)   # round 8 (separate AI, horseanim): Who moves: Horse on the horse rig
        if why:
            self.report({"ERROR"}, f"Export refused: {why}.")
            return {"CANCELLED"}
        if horse_anim_ui.horse_on(props):
            return horse_anim_ui.export(self, context, folder)
        name = anim_export.safe(act.name[:-3] if act.name.endswith("_TW") else act.name)
        try:
            info = anim_export.export_action(context, arm, act, folder / f"{name}.anim", attacks_return=props.attacks_return,
                                             weapon_bone=anim_export.weapon_bone_for(_profile(props), props.weapon_set),
                                             seat="rider" if crew_clip.rider_on(props) else None,   # D10 P2b (cavalry)
                                             weapon=weapon_sets.clip_weapon(_profile(props), act["tw_weapon_set"])
                                             if "tw_weapon_set" in act and crew_clip.rider_on(props) else None)
            if "tw_weapon_set" in act:   # v0.7 (D1, separate AI): what the clip holds, for the unit editor's timing files
                info["weapon"] = weapon_sets.clip_weapon(_profile(props), act["tw_weapon_set"])
            anim_export.write_clips_list(folder, [info])
        except Exception as exc:
            self.report({"ERROR"}, f"Export failed: {exc}")
            return {"CANCELLED"}
        miss = f"; bones the rig lacks kept their bind pose: {', '.join(info['missing'][:4])}" if info["missing"] else ""
        hit = (f"; blow lands at {info['impact']:.2f} s ({info['impact_how']})" if "impact" in info else "")
        if len(info.get("impacts", [])) > 1:   # v0.7 (D3, separate AI)
            hit = f"; {len(info['impacts'])} blows at {', '.join(f'{x:.2f}' for x in info['impacts'])} s ({info['impact_how']})"
        if info.get("jump"):   # v0.7 (D2, separate AI)
            hit += f"; also {Path(info['jump']['path']).name}, its {info['jump']['travel_m']:.1f} m leap kept (role: jump attack)"
        hit += missile.describe(info)   # D6 (separate AI): when the arrow, stone or javelin leaves
        hit += crew_clip.describe(info)   # D10 P1 (separate AI, chariot2): pinned to the chariot
        hit += anim_export.horse_archer.describe(info)   # round 8 (separate AI "horsearcher"): a rider's shot
        back = f"; {info['returned_m']:.2f} m of travel taken off" if info.get("returned_m", 0) > 0.05 else ""
        back += f"; {info['cloth_note']}" if info.get("cloth_note") else ""   # D5 (separate AI): the cape and pads
        back += "; seated as a rider (hips in the saddle, no travel)" if info.get("seat") else ""   # D10 P2b (cavalry)
        self.report({"WARNING"} if miss else {"INFO"},
                    f"Wrote {name}.anim: {info['frames']} frames, {info['seconds']:.2f} s, travels {info['speed']:.2f} m/s "
                    f"(role: {anim_export.role_of(name) or 'none guessed'}){hit}{back}{miss}.")
        return {"FINISHED"}


class TWBRIDGE_OT_mark_impact(bpy.types.Operator):
    """Added by a separate AI (v0.6.1)."""
    bl_idname = "tw_bridge.mark_impact"
    bl_label = "Mark Impact Here"
    bl_description = ("Mark the current frame as the moment the blow lands (a pose marker named IMPACT on the TW rig's "
                      "action). The game deals the damage there; without a mark the export guesses the frame where "
                      "the weapon moves fastest")

    def execute(self, context):
        arm = context.scene.tw_bridge.target_armature
        act = arm.animation_data.action if arm and arm.animation_data else None
        if act is None:
            self.report({"ERROR"}, "The Target Rig (TW) needs an active action.")
            return {"CANCELLED"}
        for m in [m for m in act.pose_markers if m.name.strip().upper() == anim_export.IMPACT_MARKER]:
            act.pose_markers.remove(m)
        act.pose_markers.new(anim_export.IMPACT_MARKER).frame = context.scene.frame_current
        secs = (context.scene.frame_current - act.frame_range[0]) / anim_export.FPS
        self.report({"INFO"}, f"Impact marked at frame {context.scene.frame_current} ({secs:.2f} s into {act.name}).")
        return {"FINISHED"}


class TWBRIDGE_OT_guess_impacts(bpy.types.Operator):
    """Added by a separate AI (v0.7, roadmap D3)."""
    bl_idname = "tw_bridge.guess_impacts"
    bl_label = "Guess Impacts"
    bl_description = ("Put markers where the blows seem to land (IMPACT, then IMPACT.001 for a second blow...), from "
                      "the fastest swings of the weapon set's weapon. Drag or delete them on the timeline if a guess "
                      "looks wrong; the export uses the markers")

    def execute(self, context):
        props = context.scene.tw_bridge
        arm = props.target_armature
        act = arm.animation_data.action if arm and arm.animation_data else None
        if act is None:
            self.report({"ERROR"}, "The Target Rig (TW) needs an active action.")
            return {"CANCELLED"}
        bones, frames, _info = anim_export.sample_action(context, arm, act)
        ks, main = anim_export.guess_impacts(bones, frames, anim_export.weapon_bone_for(_profile(props), props.weapon_set))
        if not ks:
            self.report({"WARNING"}, "No blow found (the rig has no weapon bone, or the clip is too short).")
            return {"CANCELLED"}
        for m in [m for m in act.pose_markers if m.name.strip().upper().startswith(anim_export.IMPACT_MARKER)]:
            act.pose_markers.remove(m)
        f0 = int(round(act.frame_range[0]))
        order = [main] + [i for i in range(len(ks)) if i != main]     # the main blow is IMPACT, the others IMPACT.001...
        for n, i in enumerate(order):
            act.pose_markers.new(anim_export.IMPACT_MARKER if n == 0 else f"{anim_export.IMPACT_MARKER}.{n:03d}").frame = f0 + int(ks[i] + 0.5)
        self.report({"INFO"}, f"{len(ks)} blow{'s' if len(ks) > 1 else ''} marked at "
                              f"{', '.join(f'{k / anim_export.FPS:.2f}' for k in ks)} s; the main one is IMPACT.")
        return {"FINISHED"}


class TWBRIDGE_OT_export(bpy.types.Operator):
    bl_idname = "tw_bridge.export_for_ae"
    bl_label = "Validate & Export .glb"
    bl_description = "Check the selection, then export it as a .glb for AssetEditor's glTF importer"

    def execute(self, context):
        props = context.scene.tw_bridge
        if not props.output_dir:
            self.report({"ERROR"}, "Set an Output Folder first.")
            return {"CANCELLED"}
        found = validator.validate_selection(context, _fps(props), weapon_sets.GAMES[props.game][0], _budget(props))
        _store_issues(props, found)
        errors = [i for i in found if i.severity == "ERROR"]
        if errors:
            self.report({"ERROR"}, f"Blocked by {len(errors)} error(s): {errors[0].obj_name}: {errors[0].message}")
            return {"CANCELLED"}
        try:
            path, marker = gltf_exporter.export_staging_glb(
                context, _out_dir(props), props.export_name,
                export_animations=props.export_include_anims, game_skeleton=props.game_skeleton,
            )
        except Exception as exc:
            self.report({"ERROR"}, f"Export failed: {exc}")
            return {"CANCELLED"}
        if props.open_folder_after:
            ae_bridge.open_folder_in_os(_out_dir(props))
        bind = f"binds to game skeleton '{marker[len(gltf_exporter.MARKER_PREFIX):]}'" if marker else "no skeleton marker (AssetEditor will build a new skeleton)"
        self.report({"INFO"}, f"Exported {path.name}: {bind}.")
        return {"FINISHED"}


class TWBRIDGE_OT_reduce_to_budget(bpy.types.Operator):
    bl_idname = "tw_bridge.reduce_to_budget"
    bl_label = "Reduce to Budget"
    bl_description = ("Simplify the selected meshes until together they fit the triangle budget. Keeps UVs, skin weights "
                      "and left-right symmetry; pieces under 5% of the total are left alone. Ctrl+Z undoes it")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.tw_bridge
        meshes = [o for o in context.selected_objects if o.type == "MESH"]
        if not meshes:
            self.report({"ERROR"}, "Select the mesh(es) to simplify.")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        label, limit = _budget(props)
        rows, notes = budget.reduce_to_budget(context, meshes, limit)
        before, after = sum(r[1] for r in rows), sum(r[2] for r in rows)
        if before <= limit:
            self.report({"INFO"}, f"{before:,} triangles already fit the {label.lower()} budget ({limit:,}).")
            return {"FINISHED"}
        msg = f"{before:,} -> {after:,} triangles (budget {limit:,}): " + ", ".join(f"{n} {a:,}" for n, b, a in rows if a != b)
        if notes:
            msg += ". " + "; ".join(notes)
        self.report({"WARNING"} if notes or after > limit else {"INFO"}, msg)
        return {"FINISHED"}


def _rig_of(meshes, props):
    for o in meshes:
        for m in o.modifiers:
            if m.type == "ARMATURE" and m.object is not None:
                return m.object
    return props.target_armature


def _skeleton_name(context, props) -> str:
    markers = gltf_exporter.scene_markers(context)
    if markers:
        return markers[0].name[len(gltf_exporter.MARKER_PREFIX):]
    return props.game_skeleton.strip() or "humanoid01s"


def _far_away(context, props, meshes, arm, out, stem, skel, set_names):
    """Added by a separate AI (v0.5.9): the far-away stand-in, built from the parts (falling back to the cut-down
    copy if that fails). Returns (result, note)."""
    tables = rmv2_export.bone_tables()
    if props.standin_kind == "SHAPES" and skel.startswith("humanoid"):   # a horse (separate AI, D10 P3): its shapes are a man's
        try:
            r = standin.export(context, meshes, arm, out, stem, skel, tables[skel], tables,
                               rmv2_export._baked_copy, rmv2_export._parts_of)
            got = ", ".join(r["props"]) if r["props"] else "no weapon or shield (Import CA Model brings the unit's)"
            return r, f"built from the parts, with {got}"
        except Exception as exc:
            note = f"could not be built from the parts ({exc}); a cut-down copy instead"
    else:
        note = "a cut-down copy" + ("" if skel.startswith("humanoid") else f" (the {skel} skeleton has no stand-in shapes)")
    r = rmv2_export.export_standin(context, meshes, arm, out / f"{stem}_standin.rigid_model_v2", skel, set_names=set_names)
    return r, note


class TWBRIDGE_OT_export_pharaoh_unit(bpy.types.Operator):
    """Added by a separate AI (v0.5.4): textures, model and far-away stand-in in one go, without AssetEditor."""
    bl_idname = "tw_bridge.export_pharaoh_unit"
    bl_label = "Export Pharaoh Unit"
    bl_description = ("Write everything Section 7 of the unit editor needs to the library (library/<Export Name>; "
                      "Save in Library off: <Output Folder>/textures): the textures, "
                      "the model (.rigid_model_v2, 4 LODs like CA's soldiers) and a far-away stand-in model. "
                      "No AssetEditor step")
    bl_options = {"REGISTER"}

    def execute(self, context):
        import json
        props = context.scene.tw_bridge
        if not props.output_dir:
            self.report({"ERROR"}, "Set an Output Folder first.")
            return {"CANCELLED"}
        meshes = [o for o in context.selected_objects if o.type == "MESH" and not o.get(ca_import.REF)]
        if not meshes:
            self.report({"ERROR"}, "Select the unit's mesh(es) (CA reference parts are never exported).")
            return {"CANCELLED"}
        armour = props.export_part == "ARMOUR"
        arm = _rig_of(meshes, props)
        if props.export_part == "PARTS" and arm is not None:
            return self.export_parts(context, props, meshes, arm)
        if arm is None:
            self.report({"ERROR"}, "The meshes are not bound to a game rig (Move Mesh Skin to TW Rig first).")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        out = library_ui.unit_dir(props)   # A3 (separate AI): library/<Export Name>, or textures
        stem = gltf_exporter.safe_stem(props.export_name)
        try:
            results, manifest = pharaoh_textures.export_pharaoh_textures(
                meshes, out, props.export_name, size=int(props.texture_size), mask_image=props.faction_mask)
            sets = {e["object"]: e["sets"] for e in json.loads(Path(manifest).read_text(encoding="utf-8")).get("parts", [])}
            skel = _skeleton_name(context, props)
            res = rmv2_export.export_model(context, meshes, arm, out / f"{stem}.rigid_model_v2", skel)
            far_note = ""
            if not armour:   # v0.5.9: the far-away stand-in, built from the parts
                far, far_note = _far_away(context, props, meshes, arm, out, stem, skel, sets)
                res.update(standin=far["standin"], standin_lods=far["standin_lods"])
        except Exception as exc:
            self.report({"ERROR"}, f"Export failed: {exc}")
            return {"CANCELLED"}
        props.issues.clear()
        for r in results:
            for w in r.warnings:
                item = props.issues.add()
                item.severity, item.obj_name, item.message = "WARNING", r.material, w
        label, limit = (budget.BUDGETS["ARMOUR"][0], budget.BUDGETS["ARMOUR"][1]) if armour else _budget(props)
        notes = [f"{sum(len(r.warnings) for r in results)} texture warning(s) in the panel"] if any(r.warnings for r in results) else []
        if res["lods"][0] > limit:
            notes.append(f"{res['lods'][0]:,} triangles is over the {label.lower()} budget ({limit:,}): Reduce to Budget")
        if res["unmapped_groups"]:
            notes.append("vertex groups not in the game skeleton were ignored: " + ", ".join(res["unmapped_groups"][:5]))
        stand = ("no stand-in (armour only: the unit keeps CA's)" if armour else
                 f"{stem}_standin.rigid_model_v2 ({' / '.join(str(t) for t in res.get('standin_lods', []))} triangles, {far_note})")
        msg = (f"Wrote {stem}.rigid_model_v2 ({res['skeleton']}; LODs {' / '.join(f'{t:,}' for t in res['lods'])} "
               f"triangles), {stand} and {sum(len(r.files) for r in results)} textures to {out}")
        line, warn = _detail_check(context, props, out, stem, props.export_part, res.get("kinds"))   # D11
        if warn:
            notes.append(line)
        else:
            msg += "; " + line
        self.report({"WARNING"} if notes else {"INFO"}, msg + ("; " + "; ".join(notes) if notes else "."))
        return {"FINISHED"}


    # added by a separate AI (v0.5.7)
    SLOT_BUDGET = {"Body": 6800, "Helm": 4900, "Armor": 8200, "Boots": 1100, "Bracelet": 1600, "Amulet": 1600,
                   "Beard": 1600}   # CA's own parts (budget.py); amulet and beard taken as the bracelet's

    def export_parts(self, context, props, meshes, arm):
        import json
        import re
        untagged = [o.name for o in meshes if o.tw_part.slot == "NONE"]
        if untagged:
            self.report({"ERROR"}, "Give each selected mesh a TW Slot (box \"Pharaoh unit\", Part of a character): "
                                   + ", ".join(untagged[:5]))
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        out = library_ui.unit_dir(props)   # A3 (separate AI): library/<Export Name>, or textures
        stem = gltf_exporter.safe_stem(props.export_name)
        skel = _skeleton_name(context, props)
        groups = {}
        for o in meshes:
            ver = re.sub(r"[^a-z0-9]+", "_", o.tw_part.version.strip().lower()).strip("_") or "1"
            groups.setdefault((o.tw_part.slot, ver), []).append(o)
        order = lambda k: (ca_import.PART_SLOTS.index(k[0]), [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", k[1])])
        keys = sorted(groups, key=order)
        try:
            results, manifest = pharaoh_textures.export_pharaoh_textures(
                meshes, out, props.export_name, size=int(props.texture_size), mask_image=props.faction_mask)
            man = json.loads(Path(manifest).read_text(encoding="utf-8"))
            sets = {e["object"]: e["sets"] for e in man.get("parts", [])}
            models, notes = [], []
            for slot, ver in keys:
                objs = groups[(slot, ver)]
                fname = f"{stem}_{slot.lower()}_{ver}.rigid_model_v2"
                res = rmv2_export.export_model(context, objs, arm, out / fname, skel,
                                               kinds=rmv2_export.SLOT_KINDS.get(slot, "body"))   # D11
                models.append({"file": fname, "slot": slot, "version": ver, "attach": None,
                               "weight": max(o.tw_part.weight for o in objs),   # How often (separate AI, builder "variety")
                               "objects": [o.name for o in objs if o.type == "MESH" and o.data.polygons],
                               "textures": [{k: f"{st}_{k}.dds" for k in pharaoh_textures.SUFFIXES}
                                            for o in objs if o.data.polygons for st in sets.get(o.name, [])],
                               "lods": res["lods"]})
                limit = self.SLOT_BUDGET.get(slot)
                if limit and res["lods"][0] > limit * 1.15:
                    notes.append(f"{slot} {ver}: {res['lods'][0]:,} triangles, CA's are about {limit:,}")
                if res["unmapped_groups"]:
                    notes.append(f"{slot} {ver}: vertex groups not in the game skeleton were ignored: "
                                 + ", ".join(res["unmapped_groups"][:4]))
            first = {}
            for slot, ver in keys:
                first.setdefault(slot, groups[(slot, ver)])
            stand_name = f"{stem}_standin.rigid_model_v2"
            sres, far_note = _far_away(context, props, [o for objs in first.values() for o in objs], arm, out, stem,
                                       skel, sets)
            man.update(skeleton=skel, models=models, standin=stand_name)
            Path(manifest).write_text(json.dumps(man, indent=1), encoding="utf-8")
        except Exception as exc:
            self.report({"ERROR"}, f"Export failed: {exc}")
            return {"CANCELLED"}
        props.issues.clear()
        for r in results:
            for w in r.warnings:
                item = props.issues.add()
                item.severity, item.obj_name, item.message = "WARNING", r.material, w
        if any(r.warnings for r in results):
            notes.insert(0, f"{sum(len(r.warnings) for r in results)} texture warning(s) in the panel")
        per_slot = {}
        for m in models:
            per_slot.setdefault(m["slot"], []).append(m["version"])
        msg = (f"Wrote {len(models)} part model(s) ({'; '.join(f'{k}: {len(v)} version(s)' for k, v in per_slot.items())}), "
               f"{stand_name} ({' / '.join(str(t) for t in sres['standin_lods'])} triangles, {far_note}), "
               f"{sum(len(r.files) for r in results)} textures and {Path(manifest).name} to {out}")
        line, warn = _detail_check(context, props, out, stem, "PARTS")   # D11
        if warn:
            notes.append(line)
        else:
            msg += "; " + line
        self.report({"WARNING"} if notes else {"INFO"}, msg + ("; " + "; ".join(notes) if notes else "."))
        return {"FINISHED"}


# ---- D11 (added by a separate AI): detail-level check and Smooth Flat Parts ------------------------------------
def _detail_check(context, props, out, stem, mode, kinds=None):
    """Run the detail-level check on what Export Pharaoh Unit wrote to out; remember and show the result.
    Returns (report line, whether it warns). Never fails the export."""
    from .core import lod_check
    res = lod_check.run_for_export(context, out, stem, mode, kinds)
    from .core import unit_report   # A7 (separate AI): kept beside the parts for the unit editor's checks
    unit_report.save(out, "detail", unit_report.detail_entry(res))
    props.detail_check_line = res["line"]
    props.detail_check_flat = ", ".join(res["flat"])
    try:
        lod_check.show_picture(context, res["picture"])
    except Exception:
        pass
    return res["line"], res["status"] == "WARN"


class TWBRIDGE_OT_check_detail_levels(bpy.types.Operator):
    """Added by a separate AI (D11)."""
    bl_idname = "tw_bridge.check_detail_levels"
    bl_label = "Check Detail Levels"
    bl_description = ("Look at the exported unit's cut-down copies (LOD1-3) at the size and distance the game shows "
                      "them, against full detail: PASS or WARN, and a picture (<name>_detail_check.png, lost pixels "
                      "red, added blue) next to the export. Runs by itself after Export Pharaoh Unit")
    bl_options = {"REGISTER"}

    def execute(self, context):
        props = context.scene.tw_bridge
        out = library_ui.unit_dir(props)   # A3 (separate AI): library/<Export Name>, or textures
        stem = gltf_exporter.safe_stem(props.export_name)
        mode = props.export_part
        wanted = out / (f"{stem}_parts.json" if mode == "PARTS" else f"{stem}.rigid_model_v2")
        if not props.output_dir or not wanted.exists():
            self.report({"ERROR"}, f"Nothing exported as {wanted.name} yet: Export Pharaoh Unit first.")
            return {"CANCELLED"}
        kinds = {}
        if mode != "PARTS":
            kinds = {o.name: rmv2_export.part_kind(o) for o in context.scene.objects
                     if o.type == "MESH" and o.data.polygons and not o.get(ca_import.REF)}
        line, warn = _detail_check(context, props, out, stem, mode, kinds)
        self.report({"WARNING"} if warn else {"INFO"}, line)
        return {"FINISHED"}


class TWBRIDGE_OT_smooth_flat_parts(bpy.types.Operator):
    """Added by a separate AI (D11)."""
    bl_idname = "tw_bridge.smooth_flat_parts"
    bl_label = "Smooth Flat Parts"
    bl_description = ("Shade the selected meshes smooth, keeping edges sharper than 30 degrees sharp (Shade Smooth by "
                      "Angle). Flat shading makes every triangle corner its own vertex, about 3 times what CA's parts "
                      "use. With nothing selected: the meshes the last detail check found flat-shaded. Ctrl+Z undoes it")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        from .core import lod_check
        props = context.scene.tw_bridge
        objs = [o for o in context.selected_objects if o.type == "MESH" and not o.get(ca_import.REF)]
        if not objs:
            objs = lod_check.objects_named([n.strip() for n in props.detail_check_flat.split(",") if n.strip()])
        if not objs:
            self.report({"ERROR"}, "Select the meshes to smooth (or run Check Detail Levels first).")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        done = lod_check.smooth_flat(objs, 30.0)
        props.detail_check_flat = ""
        self.report({"INFO"}, f"Smoothed {len(done)} mesh(es), edges over 30 degrees kept sharp: {', '.join(done[:6])}. "
                              "Export again to check the detail levels")
        return {"FINISHED"}


class TWBRIDGE_OT_faction_paint(bpy.types.Operator):
    """Added by a separate AI (v0.5.8)."""
    bl_idname = "tw_bridge.faction_paint"
    bl_label = "Set Up Faction Paint"
    bl_description = ("Give each material of the active mesh a \"TW Mask\" image (a new black one if it has none), "
                      "show the faction preview, and switch to Texture Paint on the mask: red is the faction's primary "
                      "colour, green secondary, blue tertiary")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        ob = context.active_object
        if ob is None or ob.type != "MESH" or not ob.material_slots:
            self.report({"ERROR"}, "Make a mesh with materials active.")
            return {"CANCELLED"}
        props = context.scene.tw_bridge
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        size = int(props.texture_size) or 1024
        notes = look.setup_faction_paint(ob, size)
        look.set_preview(ob, True, (props.faction_primary, props.faction_secondary, props.faction_tertiary))
        for area in context.screen.areas if context.screen else []:
            if area.type == "VIEW_3D":
                area.spaces.active.shading.type = "MATERIAL"
        bpy.ops.object.mode_set(mode="TEXTURE_PAINT")
        ip = context.tool_settings.image_paint
        ip.mode = "MATERIAL"
        look.set_brush_colour(context, look.PAINT["PRIMARY"])
        self.report({"INFO"}, "Painting the faction mask (brush: primary). " + "; ".join(notes) +
                    (". " if notes else "") + "Save or pack the mask images with the .blend.")
        return {"FINISHED"}


class TWBRIDGE_OT_faction_brush(bpy.types.Operator):
    """Added by a separate AI (v0.5.8)."""
    bl_idname = "tw_bridge.faction_brush"
    bl_label = "Faction Brush"
    bl_description = "Set the Texture Paint brush to a faction channel of the mask"
    bl_options = {"REGISTER"}
    channel: EnumProperty(items=[("PRIMARY", "Primary", "Red in the mask"), ("SECONDARY", "Secondary", "Green"),
                                 ("TERTIARY", "Tertiary", "Blue"), ("ERASE", "Erase", "Black: no faction colour")])

    def execute(self, context):
        ok = look.set_brush_colour(context, look.PAINT[self.channel])
        self.report({"INFO"} if ok else {"WARNING"},
                    f"Brush: {self.channel.lower()}" if ok else "Could not set the brush colour; set it to "
                    + str(look.PAINT[self.channel]) + " by hand")
        return {"FINISHED"}


class TWBRIDGE_OT_faction_preview(bpy.types.Operator):
    """Added by a separate AI (v0.5.8)."""
    bl_idname = "tw_bridge.faction_preview"
    bl_label = "Faction Preview"
    bl_description = ("Show (or hide) the selected meshes tinted in the three faction colours where their TW Mask says, "
                      "as the game tints them. Export is not affected")
    bl_options = {"REGISTER", "UNDO"}
    on: BoolProperty(default=True)

    def execute(self, context):
        props = context.scene.tw_bridge
        obs = [o for o in context.selected_objects if o.type == "MESH"] or [context.active_object]
        n = sum(look.set_preview(o, self.on, (props.faction_primary, props.faction_secondary, props.faction_tertiary))
                for o in obs if o is not None and o.type == "MESH")
        faction_colours_ui.fc.sync_preview([o for o in obs if o is not None])   # round 10 (factioncolours): greying
        self.report({"INFO"}, f"Faction preview {'on' if self.on else 'off'} for {n} material(s)"
                    + ("" if n or not self.on else " (no material has a TW Mask: Set Up Faction Paint first)"))
        return {"FINISHED"}


class TWBRIDGE_OT_bake_normals(bpy.types.Operator):
    """Added by a separate AI (v0.5.8)."""
    bl_idname = "tw_bridge.bake_normals"
    bl_label = "Bake Normals"
    bl_description = ("Select the detailed mesh(es), then the game mesh last (active): bakes their surface detail into "
                      "a normal map for each material of the game mesh (Cycles), which the export then uses")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        low = context.active_object
        highs = [o for o in context.selected_objects if o.type == "MESH" and o is not low]
        if low is None or low.type != "MESH" or not highs:
            self.report({"ERROR"}, "Select the detailed mesh(es), then the game mesh last so it is active.")
            return {"CANCELLED"}
        if not low.data.uv_layers:
            self.report({"ERROR"}, f"{low.name} has no UVs to bake into.")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        props = context.scene.tw_bridge
        try:
            notes = look.bake_normals(context, low, highs, int(props.texture_size) or 1024, props.bake_distance)
        except Exception as exc:
            self.report({"ERROR"}, f"Bake failed: {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, "; ".join(notes))
        return {"FINISHED"}


class TWBRIDGE_OT_look_report(bpy.types.Operator):
    """Added by a separate AI (v0.5.8)."""
    bl_idname = "tw_bridge.look_report"
    bl_label = "Looks Like CA?"
    bl_description = ("Measure the selected meshes' textures as the export would write them (brightness, metal, gloss, "
                      "surface detail, faction colour, texture detail per metre, triangles) against CA's own soldiers. "
                      "The full report goes to the Text Editor (\"TW Look Report\"), what is outside CA's range to the "
                      "issues list")
    bl_options = {"REGISTER"}

    def execute(self, context):
        obs = [o for o in context.selected_objects if o.type == "MESH" and not o.get(ca_import.REF)]
        if not obs:
            self.report({"ERROR"}, "Select the unit's meshes.")
            return {"CANCELLED"}
        props = context.scene.tw_bridge
        rows = look.report(obs, int(props.texture_size))
        txt = bpy.data.texts.get("TW Look Report") or bpy.data.texts.new("TW Look Report")
        txt.clear(); txt.write(look.report_text(rows))
        if props.output_dir:   # A7 (separate AI): kept beside the parts for the unit editor's checks
            from .core import unit_report
            unit_report.save(_out_dir(props) / "textures", "look", unit_report.look_entry(rows))
        props.issues.clear()
        flags = 0
        for r in rows:
            for f in r["flags"]:
                item = props.issues.add()
                item.severity, item.obj_name, item.message = "WARNING", f"{r['object']} / {r['material']}", f
                flags += 1
        self.report({"WARNING"} if flags else {"INFO"},
                    f"{len(rows)} material(s) measured: " + (f"{flags} thing(s) outside CA's range, listed in the panel"
                    if flags else "all within CA's range") + "; full report in the Text Editor, \"TW Look Report\"")
        return {"FINISHED"}


class TWBRIDGE_OT_import_ca_model(bpy.types.Operator):
    """Added by a separate AI (v0.5.5)."""
    bl_idname = "tw_bridge.import_ca_model"
    bl_label = "Import CA Model"
    bl_description = ("Load CA's own models (.rigid_model_v2) onto the game rig, skinned and textured, to build armour on. "
                      "Pick the parts.json the unit editor's \"Copy parts for Blender\" wrote to load them all, or "
                      "single models. They are marked as reference and never exported")
    bl_options = {"REGISTER", "UNDO"}
    filter_glob: StringProperty(default="*.rigid_model_v2;*parts.json", options={"HIDDEN"})
    editable: BoolProperty(   # added by a separate AI (v0.5.7)
        name="As a starting mesh",
        description="Import the parts as yours to change (reshape, repaint, add to), not as reference: they keep "
                    "CA's slot, weights and textures and are exported with your meshes",
        default=False,
    )
    files: CollectionProperty(type=bpy.types.OperatorFileListElement, options={"HIDDEN", "SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        props = context.scene.tw_bridge
        arm = props.target_armature
        if arm is None:
            self.report({"ERROR"}, "Set the Target Rig (TW) first (section 1).")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        names = [f.name for f in self.files if f.name]
        folder = Path(self.directory)
        manifests = [n for n in names if n.lower().endswith("parts.json")]
        try:
            if not names or manifests:
                objs, notes = ca_import.import_folder(context, folder, arm, editable=self.editable,
                                                      manifest_name=manifests[0] if manifests else "parts.json")
            else:
                objs, notes = ca_import.import_folder(context, folder, arm, files=[folder / n for n in names],
                                                      editable=self.editable)
        except Exception as exc:
            self.report({"ERROR"}, f"Import failed: {exc}")
            return {"CANCELLED"}
        context.view_layer.update()   # Blender 5.3: new objects are selectable only after this
        where = ca_import.START_COLLECTION if self.editable else ca_import.COLLECTION
        msg = f"Imported {len(objs)} CA part(s) into the '{where}' collection, skinned to {arm.name}"
        if self.editable:
            msg += " (yours to change; each keeps its TW Slot)"
        self.report({"WARNING"} if notes else {"INFO"}, msg + ("; " + "; ".join(notes[:4]) if notes else "."))
        return {"FINISHED"}


class TWBRIDGE_OT_weights_from_ca(bpy.types.Operator):
    """Added by a separate AI (v0.5.5)."""
    bl_idname = "tw_bridge.weights_from_ca"
    bl_label = "Weights from CA Body"
    bl_description = ("Give the selected meshes (your armour) the bone weights of the nearest point of the imported CA "
                      "body, at most 4 bones, normalised, and bind them to the game rig: they bend like the skin under them")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        props = context.scene.tw_bridge
        targets = [o for o in context.selected_objects if o.type == "MESH" and not o.get(ca_import.REF)]
        cloth = props.ca_weights_cloth   # v0.5.6: a skirt follows CA's kilt, so it takes weights from every CA part
        sources = ca_import.reference_objects(context, body_only=props.ca_weights_from == "BODY" and not cloth)
        arm = props.target_armature or (sources[0].parent if sources else None)
        if not targets:
            self.report({"ERROR"}, "Select your armour mesh(es).")
            return {"CANCELLED"}
        if not sources or arm is None:
            self.report({"ERROR"}, "Import CA Model first (the body to take weights from), and set the Target Rig (TW).")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        try:
            st = ca_import.weights_from_reference(targets, sources, arm)
        except Exception as exc:
            self.report({"ERROR"}, f"Weights failed: {exc}")
            return {"CANCELLED"}
        far = (f"; {st['far']} vertices are over 15 cm from the CA surface (check those)" if st["far"] else "")
        warn = bool(st["far"])
        extra = ""
        if cloth:
            ts = [ca_import.tidy_cloth(t, arm) for t in targets]
            flaps, skirt = sum(t["flap_vertices"] for t in ts), sum(t["skirt_vertices"] for t in ts)
            extra = f"; skirt: {flaps:,} vertices taken off CA's side-flap bones, weights smoothed"
            if not skirt:
                warn = True
                extra += ("; no CA skirt bones under it: import CA's kilt too (in parts.json it is in the Armor slot), "
                          "or it will split between the legs")
        else:
            flaps = sum(ca_import.flap_vertices(t, arm) for t in targets)
            if flaps > 20:
                warn = True
                extra = (f"; {flaps:,} vertices follow CA's side-flap bones: if this is a skirt or kilt in one piece, "
                         f"tick Skirt or kilt and run it again")
        self.report({"WARNING"} if warn else {"INFO"},
                    f"Weighted {st['vertices']:,} vertices of {len(targets)} mesh(es) from {len(sources)} CA part(s); "
                    f"furthest {st['max_distance'] * 100:.1f} cm from the CA surface{far}{extra}.")
        return {"FINISHED"}


class TWBRIDGE_OT_cape_weights(bpy.types.Operator):
    """Added by a separate AI (v0.7.0, roadmap D5): weights for a cape, cloak or shoulder pads on the rig's own cape
    and pad bones, which CA's bodies never give (core/cape_weights.py)."""
    bl_idname = "tw_bridge.cape_weights"
    bl_label = "Cape or Cloak"
    bl_description = ("Weight the selected mesh's cape (its loose parts that hang down the back, or the vertices "
                      "selected in Edit Mode) to the rig's cape bones, so it swings and trails in the clips the add-on "
                      "writes. Its top and front edges blend into the body's weights")
    bl_options = {"REGISTER", "UNDO"}
    part: EnumProperty(name="Part", items=[("CAPE", "Cape or cloak", "Down the back, to the cape bones"),
                                           ("PADS", "Shoulder pads", "Over the shoulders, to the shoulder-pad bones")],
                       default="CAPE")

    @classmethod
    def description(cls, context, props):
        if props.part == "PADS":
            return ("Weight the selected mesh's shoulder pads (its loose parts over a shoulder, or the vertices "
                    "selected in Edit Mode) to the rig's shoulder-pad bones, so they turn with the arm swing")
        return cls.bl_description

    def execute(self, context):
        props = context.scene.tw_bridge
        edit = context.mode == "EDIT_MESH"
        targets = [o for o in context.selected_objects if o.type == "MESH" and not o.get(ca_import.REF)]
        if edit and context.edit_object is not None and context.edit_object not in targets:
            targets.append(context.edit_object)
        if not targets:
            self.report({"ERROR"}, "Select your cape mesh (or, in Edit Mode, the cape's vertices).")
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        part = "cape_0" if self.part == "CAPE" else "shoulder_pad_left"
        arm = next((m.object for o in targets for m in o.modifiers if m.type == "ARMATURE" and m.object
                    and part in m.object.data.bones), None) or props.target_armature
        if arm is None and props.game == "PHARAOH":   # as the other rig tools: the add-on's own rig
            arm = props.target_armature = tw_rig.build_rig(context)
        if arm is None or part not in arm.data.bones:
            self.report({"ERROR"}, "Set the Target Rig (TW) to Pharaoh's rig (it has the cape bones), or add it.")
            return {"CANCELLED"}
        done, refused = [], []
        try:
            for ob in targets:
                sel = None
                if edit:
                    flags = [v.select for v in ob.data.vertices]
                    sel = flags if any(flags) and not all(flags) else None
                if self.part == "CAPE":
                    st = cape_weights.weight_cape(ob, arm, sel)
                    done.append((ob.name, st["cape"], st["edge"]))
                else:
                    st = cape_weights.weight_pads(ob, arm, sel)
                    if st.get("not_pads"):
                        refused.append(ob.name)
                        continue
                    done.append((ob.name, st["left"] + st["right"], 0))
        except ValueError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if edit:
            bpy.ops.object.mode_set(mode="EDIT")
        n = sum(d[1] for d in done)
        what = "cape bones" if self.part == "CAPE" else "shoulder-pad bones"
        more = (f"; {', '.join(refused[:3])} left alone: more than shoulder pads, so in Edit Mode select the pads' "
                f"vertices and run it again" if refused else "")
        if not n and refused:
            self.report({"WARNING"}, more[2:].capitalize() + ".")
            return {"FINISHED"}
        if not n:
            self.report({"WARNING"}, f"No loose part found {'hanging down the back' if self.part == 'CAPE' else 'over a shoulder'} "
                                     f"of {arm.name}: in Edit Mode, select the vertices to weight and run it again.")
            return {"FINISHED"}
        edge = sum(d[2] for d in done)
        self.report({"WARNING"} if refused else {"INFO"}, f"Weighted {n:,} vertices of {', '.join(d[0] for d in done[:3])} to {arm.name}'s {what}"
                              + (f" ({edge:,} at the edges blended into the body)" if edge else "")
                              + f"; exported clips move them{more}.")
        return {"FINISHED"}


class TWBRIDGE_OT_export_pharaoh_textures(bpy.types.Operator):
    bl_idname = "tw_bridge.export_pharaoh_textures"
    bl_label = "Export Pharaoh Textures"
    bl_description = ("Write the selected meshes' materials as Pharaoh's four textures (_diffuse, _specular, _normal, "
                      "_mask .dds) to library/<Export Name> (Save in Library off: <Output Folder>/textures), named after "
                      "Export Name, plus <name>_parts.json for the unit editor")

    def execute(self, context):
        props = context.scene.tw_bridge
        if not props.output_dir:
            self.report({"ERROR"}, "Set an Output Folder first.")
            return {"CANCELLED"}
        meshes = [o for o in context.selected_objects if o.type == "MESH"] or (
            [context.active_object] if context.active_object and context.active_object.type == "MESH" else [])
        if not meshes:
            self.report({"ERROR"}, "Select the mesh(es) whose materials should become textures.")
            return {"CANCELLED"}
        try:
            results, manifest = pharaoh_textures.export_pharaoh_textures(
                meshes, library_ui.unit_dir(props), props.export_name,   # A3 (separate AI)
                size=int(props.texture_size), mask_image=props.faction_mask)
        except Exception as exc:
            self.report({"ERROR"}, f"Texture export failed: {exc}")
            return {"CANCELLED"}
        props.issues.clear()
        for res in results:
            for w in res.warnings:
                item = props.issues.add()
                item.severity, item.obj_name, item.message = "WARNING", res.material, w
        n_warn = sum(len(r.warnings) for r in results)
        msg = (f"Wrote {sum(len(r.files) for r in results)} textures for {len(results)} material(s) at "
               f"{results[0].size}px to {library_ui.unit_dir(props)}")
        msg += f", with {manifest.name} (which part wears which set)"
        self.report({"WARNING"} if n_warn else {"INFO"}, msg + (f"; {n_warn} warning(s) listed in the panel" if n_warn else "."))
        return {"FINISHED"}


class TWBRIDGE_OT_launch_ae(bpy.types.Operator):
    bl_idname = "tw_bridge.launch_ae"
    bl_label = "Launch AssetEditor"

    def execute(self, context):
        props = context.scene.tw_bridge
        ok, msg = ae_bridge.launch_asset_editor(bpy.path.abspath(props.asset_editor_exe) if props.asset_editor_exe else "")
        self.report({"INFO"} if ok else {"ERROR"}, msg)
        return {"FINISHED"} if ok else {"CANCELLED"}


class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "TW Bridge"


class TWBRIDGE_PT_rigging(_Panel, bpy.types.Panel):
    bl_label = "1. Character -> TW Rig"
    bl_idname = "TWBRIDGE_PT_rigging"

    def draw(self, context):
        layout, props = self.layout, context.scene.tw_bridge
        box = layout.box()
        box.prop(props, "game")
        box.prop(props, "weapon_set", text="Weapon")
        box.prop(props, "source_armature")
        bone_match_ui.draw_status(box, context, props)   # D7: how the bones were matched
        box.prop(props, "target_armature")
        if props.game == "PHARAOH" and props.target_armature is None:   # v0.7.0 (A2)
            box.operator("tw_bridge.add_pharaoh_rig", icon="ARMATURE_DATA")
        box.operator("tw_bridge.add_rig_from_skeleton", icon="FILE_FOLDER")   # D10 P3 (separate AI, builder "horse")
        horse_rig_ui.draw(box)   # round 7 (separate AI, builder "realdata")
        box.prop(props, "custom_skeleton_map")
        box.prop(props, "match_rest_pose")
        row = box.row(align=True)
        row.operator("tw_bridge.auto_align", text="Auto-Align", icon="ORIENTATION_GLOBAL")
        row.operator("tw_bridge.export_bone_map", text="Save Map JSON", icon="FILE_NEW")

        box = layout.box()
        box.label(text="Meshes", icon="ARMATURE_DATA")
        box.prop(props, "fit_proportions")
        box.prop(props, "prune_unmapped_groups")
        box.operator("tw_bridge.transfer_skin", icon="GROUP_VERTEX")
        row = box.row(align=True)
        row.prop(props, "prop_slot", text="")
        row.operator("tw_bridge.bind_rigid_prop", text="Bind Prop", icon="CONSTRAINT_BONE")


class TWBRIDGE_PT_anim(_Panel, bpy.types.Panel):
    bl_label = "2. Animation"
    bl_idname = "TWBRIDGE_PT_anim"

    def draw(self, context):
        layout, props = self.layout, context.scene.tw_bridge
        box = layout.box()
        box.label(text=f"{weapon_sets.GAMES[props.game][0]}: clips baked at {_fps(props)} FPS", icon="TIME")
        row = box.row(align=True)
        row.prop(props, "extract_root_motion")
        row.prop(props, "in_place_anim")
        box.prop(props, "props_follow_hands")
        box.prop(props, "action_output_name")
        box.operator("tw_bridge.retarget_anim", icon="PLAY")
        if props.game == "PHARAOH":   # v0.6.0
            row = box.row(align=True)
            row.operator("tw_bridge.mark_impact", icon="MARKER_HLT")
            row.operator("tw_bridge.guess_impacts", text="Guess", icon="MARKER")   # v0.7 (D3)
            row.prop(props, "attacks_return", text="Attacks Return")
            missile_ui.draw(box)   # D6 (separate AI): Mark Release Here, Guess
            box.prop(props, "clip_body")   # D10 P1/P2b (separate AI): foot soldier, chariot crew or rider
            horse_anim_ui.draw(box, context)   # round 8 (separate AI, horseanim): horse clips
            box.operator("tw_bridge.export_pharaoh_anim", icon="EXPORT")
            library_ui.draw_anim(box, props)   # A3 (separate AI): which clip set in the library

        box = layout.box()
        box.label(text="Batch: folder -> one .glb per clip", icon="FILE_FOLDER")
        box.prop(props, "batch_input_dir")
        box.prop(props, "batch_auto_in_place")
        if props.game == "PHARAOH":   # v0.6.0
            box.prop(props, "batch_write_anims")
        box.prop(props, "batch_include_mesh")
        box.operator("tw_bridge.batch_retarget", icon="RENDER_ANIMATION")


class TWBRIDGE_PT_export(_Panel, bpy.types.Panel):
    bl_label = "3. Export to AssetEditor"
    bl_idname = "TWBRIDGE_PT_export"

    def draw(self, context):
        layout, props = self.layout, context.scene.tw_bridge
        box = layout.box()
        box.prop(props, "output_dir")
        library_ui.draw_export(box, props)   # A3 (separate AI)
        markers = gltf_exporter.scene_markers(context)
        if markers:
            box.label(text=f"Skeleton marker: {markers[0].name}" + (f" (+{len(markers) - 1} more)" if len(markers) > 1 else ""), icon="CHECKMARK")
        else:
            box.prop(props, "game_skeleton")

        box = layout.box()
        row = box.row(align=True)
        row.operator("tw_bridge.validate_selection", icon="VIEWZOOM")
        row.operator("tw_bridge.fix_weights", icon="MOD_VERTEX_WEIGHT")
        for item in props.issues:
            box.label(text=f"[{item.obj_name}] {item.message}", icon="ERROR" if item.severity == "ERROR" else "INFO")

        box = layout.box()   # added by a separate AI (v0.5.3)
        label, limit = _budget(props)
        tris = budget.total(context.selected_objects)
        row = box.row()
        row.label(text=f"Triangles: {tris:,} / {limit:,}", icon="ERROR" if tris > limit else "CHECKMARK")
        row.prop(props, "tri_budget", text="")
        if props.tri_budget == "CUSTOM":
            box.prop(props, "tri_budget_custom")
        box.operator("tw_bridge.reduce_to_budget", icon="MOD_DECIM")

        box = layout.box()
        box.prop(props, "export_name")
        box.prop(props, "export_include_anims")
        box.prop(props, "open_folder_after")
        col = box.column(align=True)
        col.scale_y = 1.25
        col.operator("tw_bridge.export_for_ae", icon="EXPORT")

        box = layout.box()   # added by a separate AI (v0.5.5)
        box.label(text="Armour on CA's bodies", icon="MOD_CLOTH")
        box.operator("tw_bridge.import_ca_model", icon="IMPORT")
        box.operator("tw_bridge.import_ca_model", text="Start from CA Model", icon="DUPLICATE").editable = True   # v0.5.7
        armoury_ui.draw(box, context)   # round 10 (separate AI, armoury): CA's parts library, Import CA Part
        row = box.row(align=True)
        row.operator("tw_bridge.weights_from_ca", icon="MOD_VERTEX_WEIGHT")
        sub = row.row(align=True)
        sub.active = not props.ca_weights_cloth   # a skirt always takes weights from every CA part
        sub.prop(props, "ca_weights_from", text="")
        box.prop(props, "ca_weights_cloth")   # v0.5.6
        row = box.row(align=True)   # D5 (separate AI): weights on the rig's cape and shoulder-pad bones
        row.operator("tw_bridge.cape_weights", text="Cape or Cloak", icon="MOD_CLOTH").part = "CAPE"
        row.operator("tw_bridge.cape_weights", text="Shoulder Pads", icon="MOD_VERTEX_WEIGHT").part = "PADS"

        box = layout.box()   # added by a separate AI (v0.5.8)
        box.label(text="Pharaoh look", icon="BRUSHES_ALL")
        box.operator("tw_bridge.faction_paint", icon="TPAINT_HLT")
        row = box.row(align=True)
        for ch, lab in (("PRIMARY", "Primary"), ("SECONDARY", "Second"), ("TERTIARY", "Third"), ("ERASE", "Erase")):
            row.operator("tw_bridge.faction_brush", text=lab).channel = ch
        row = box.row(align=True)
        row.prop(props, "faction_primary", text="")
        row.prop(props, "faction_secondary", text="")
        row.prop(props, "faction_tertiary", text="")
        row = box.row(align=True)
        row.operator("tw_bridge.faction_preview", text="Preview On", icon="HIDE_OFF").on = True
        row.operator("tw_bridge.faction_preview", text="Off", icon="HIDE_ON").on = False
        faction_colours_ui.draw(box, context)   # round 10 (separate AI, builder "factioncolours")
        row = box.row(align=True)
        row.operator("tw_bridge.bake_normals", icon="RENDER_STILL")
        row.prop(props, "bake_distance", text="Reach")
        box.operator("tw_bridge.look_report", icon="VIEWZOOM")

        box = layout.box()
        box.label(text="Pharaoh unit (no AssetEditor)", icon="TEXTURE")
        box.prop(props, "export_part")
        if props.export_part != "ARMOUR":
            box.prop(props, "standin_kind")   # v0.5.9
        ob = context.active_object
        if props.export_part == "PARTS" and ob is not None and ob.type == "MESH":   # v0.5.7
            col = box.column(align=True)
            col.label(text=f"Part of a character: {ob.name}")
            row = col.row(align=True)
            row.prop(ob.tw_part, "slot", text="")
            row.prop(ob.tw_part, "version", text="Version")
            row.prop(ob.tw_part, "weight", text="x")   # How often (separate AI, builder "variety")
        variety_ui.draw(box, context)   # Slots from Collections, Export Colour Variant (separate AI, builder "variety")
        box.prop(props, "texture_size")
        box.prop(props, "faction_mask")
        col = box.column(align=True)
        col.scale_y = 1.25
        col.operator("tw_bridge.export_pharaoh_unit", icon="EXPORT")
        box.operator("tw_bridge.export_pharaoh_textures", text="Textures Only", icon="IMAGE_DATA")
        row = box.row(align=True)   # D11 (added by a separate AI)
        row.operator("tw_bridge.check_detail_levels", icon="MOD_DECIM")
        sub = row.row(align=True)
        sub.alert = bool(props.detail_check_flat)
        sub.operator("tw_bridge.smooth_flat_parts", icon="MOD_SMOOTH")
        if props.detail_check_line:
            box.label(text=props.detail_check_line, icon="CHECKMARK" if ": PASS" in props.detail_check_line else "INFO")

        chariot_body_ui.draw(layout)   # D10 P3 (separate AI, chariotbody): Import CA Chariot, Export Chariot Body

        row = layout.row(align=True)
        row.prop(props, "asset_editor_exe", text="")
        row.operator("tw_bridge.launch_ae", text="Launch", icon="WINDOW")


CLASSES = (
    TWPartSettings,
    TWBridgeIssueItem,
    *bone_match_ui.CLASSES,
    *library_ui.CLASSES,   # A3/A11 (separate AI): the add-on's preferences
    TWBridgeSettings,
    TWBRIDGE_OT_validate,
    TWBRIDGE_OT_fix_weights,
    TWBRIDGE_OT_auto_align,
    TWBRIDGE_OT_export_bone_map,
    TWBRIDGE_OT_transfer_skin,
    TWBRIDGE_OT_bind_rigid_prop,
    TWBRIDGE_OT_retarget_anim,
    TWBRIDGE_OT_batch_retarget,
    TWBRIDGE_OT_export,
    TWBRIDGE_OT_reduce_to_budget,
    TWBRIDGE_OT_export_pharaoh_unit,
    TWBRIDGE_OT_export_pharaoh_textures,
    TWBRIDGE_OT_import_ca_model,
    TWBRIDGE_OT_weights_from_ca,
    TWBRIDGE_OT_cape_weights,
    TWBRIDGE_OT_export_pharaoh_anim,
    TWBRIDGE_OT_add_pharaoh_rig,
    TWBRIDGE_OT_add_rig_from_skeleton,   # D10 P3 (separate AI, builder "horse")
    TWBRIDGE_OT_mark_impact,
    TWBRIDGE_OT_guess_impacts,
    *missile_ui.CLASSES,   # D6
    *chariot_body_ui.CLASSES,   # D10 P3 (separate AI, chariotbody)
    *horse_rig_ui.CLASSES,   # round 7 (separate AI, realdata)
    *horse_anim_ui.CLASSES,   # round 8 (separate AI, horseanim)
    *armoury_ui.CLASSES,   # round 10 (separate AI, armoury)
    *variety_ui.CLASSES,   # round 10 (separate AI, variety)
    TWBRIDGE_OT_faction_paint,
    TWBRIDGE_OT_faction_brush,
    TWBRIDGE_OT_faction_preview,
    *faction_colours_ui.CLASSES,   # round 10 (separate AI, builder "factioncolours")
    TWBRIDGE_OT_bake_normals,
    TWBRIDGE_OT_look_report,
    TWBRIDGE_OT_check_detail_levels, TWBRIDGE_OT_smooth_flat_parts,   # D11
    TWBRIDGE_OT_launch_ae,
    *one_button.CLASSES,   # A8, A9, A6 (separate AI): the "Start here" panel comes first
    TWBRIDGE_PT_rigging,
    TWBRIDGE_PT_anim,
    TWBRIDGE_PT_export,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.tw_bridge = PointerProperty(type=TWBridgeSettings)
    bpy.types.Object.tw_part = PointerProperty(type=TWPartSettings)   # v0.5.7


def unregister():
    del bpy.types.Scene.tw_bridge
    del bpy.types.Object.tw_part
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
