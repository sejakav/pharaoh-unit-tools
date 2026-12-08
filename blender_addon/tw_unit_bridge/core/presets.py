"""Weapon-type presets and Mixamo shopping lists (roadmap A8 and A9).

Written by a separate AI (presets, 8 Dec 2026), not the add-on's original author. Pure Python (no bpy), so the unit
editor's tests and the check kit can read it too.

One choice, "What does this unit fight with?", sets:
- the weapon set (D1's measured grips, profiles/skeletons/wh3_humanoid01.json),
- extra words that tell a clip's role from its file name (anim_export.role_of),
- which CA unit to copy in the unit editor, and its animation table, so the actions your clips don't replace still
  hold the same weapon (written into clips.json as 'unit_preset'),
- the Mixamo clips to download and how (the shopping list), ticked against the clips folder.

How the CA units and tables were chosen (CA's animation_tables.animpack read with phar_scan/unit_anim.py, matched-combat
clips left out; units from the Assembly Kit's land_units / main_units): the table's ATTACK actions play clips from the
weapon's own folder under animations/battle/humanoid01/, and the unit is an ordinary Pharaoh foot unit using it.
  hu1_basic_sword_and_shield  attacks: sword_and_shield 18, axe 6        (Royal Khopesh Guards' table)
  hu1_basic_spear_and_shield  attacks: spear_and_shield 13, sword_and_shield 4
  hu1_basic_axe_and_shield    attacks: sword_and_shield 17, axe 7        (CA's own axemen mostly swing sword clips)
  hu1_basic_2handed_spear     attacks: spear 14 (the two-handed spear folder)
  hu1_basic_2handed_axe       attacks: 2handed_axe 6, 2handed_hammer 3

Mixamo names: exact names only where the user's own downloads show them (the Sword And Shield pack's files:
'sword and shield idle', 'walk', 'run', 'slash', 'attack', 'death', 'block idle', numbered copies like 'idle (2)').
Everything else is written as 'e.g.' plus the motion, and is ticked by what the clip turns out to be (its role).
"""

from __future__ import annotations

import re
from pathlib import Path

CLIP_EXTS = (".fbx", ".glb", ".gltf", ".bvh")

# Mixamo's download window, the same for every weapon type. (setting, value, why) in plain words.
DOWNLOAD_SETTINGS = (
    ("Format", "FBX Binary (.fbx)", "Blender reads it directly; Collada (.dae) is not read"),
    ("Skin", "Without Skin for clips, With Skin for the character", "the character needs its mesh; clips don't"),
    ("Frames per Second", "30", "the add-on resamples to the game's 20; 60 only makes files bigger"),
    ("Keyframe Reduction", "none", "reduction thins the keys and softens quick moves such as the blow"),
    ("In Place", "off for walks, runs and charges", "the unit editor matches the pace from how far the clip travels"),
)

SWORD_PACK = "Sword And Shield Pack"
GREAT_SWORD = "a two-handed pack, e.g. Mixamo's great sword clips (search \"great sword\")"


def _item(role, what, names=(), example="", pack=SWORD_PACK, travel="either", needed=True, words=()):
    """One line of a shopping list. names: exact Mixamo names (as the download's file name, any case); example: an
    'e.g.' description when no exact name can be vouched for. travel: 'keep' (In Place off), 'in place' or 'either'.
    words (round 6, separate AI "polish"): a clip of the role ticks this line only with one of these in its name."""
    it = {"role": role, "what": what, "names": tuple(names), "example": example, "pack": pack, "travel": travel,
          "needed": needed}
    if words:
        it["words"] = tuple(words)
    return it


_CHARACTER = _item("character", "the character (your soldier's body)", names=("Y Bot",),
                   example="any Mixamo character, downloaded With Skin in its T-pose (the pack download includes Y Bot)",
                   pack="any", travel="either")


def _sword_pack_list(attack_note=""):
    """The Sword And Shield pack's clips: the names are those of the user's own pack download."""
    return [
        _CHARACTER,
        _item("stand", "standing", names=("sword and shield idle",), travel="in place"),
        _item("walk", "walking", names=("sword and shield walk",), travel="keep"),
        _item("run", "running", names=("sword and shield run",), travel="keep"),
        _item("attack", "an attack" + attack_note, names=("sword and shield slash", "sword and shield attack")),
        _item("death", "a death", names=("sword and shield death",)),
        _item("stand", "more standing (picked at random by the game)",
              names=("sword and shield block idle", "sword and shield idle (2)", "sword and shield idle (4)"),
              travel="in place", needed=False),
        _item("celebrate", "a cheer", example="e.g. a cheer or power-up from the same pack (arms raised)", needed=False),
    ]


def _two_hand_list(weapon):
    return [
        _CHARACTER,
        _item("stand", "standing with the weapon in both hands", example="e.g. a great sword idle", pack=GREAT_SWORD,
              travel="in place"),
        _item("walk", "walking", example="e.g. a great sword walk (forward, not in place)", pack=GREAT_SWORD, travel="keep"),
        _item("run", "running", example="e.g. a great sword run (forward)", pack=GREAT_SWORD, travel="keep"),
        _item("attack", f"an attack with the {weapon}", example="e.g. a two-handed overhead or sideways swing; for a spear, "
              "a two-handed thrust (search \"thrust\")", pack=GREAT_SWORD),
        _item("death", "a death", example="e.g. a great sword death, or any falling death", pack=GREAT_SWORD),
        _item("jump attack", "a leaping charge attack", example="e.g. a great sword jump attack (travels forward)",
              pack=GREAT_SWORD, travel="keep", needed=False),
    ]


PRESETS = {
    "SWORD_SHIELD": {
        "label": "Sword or Khopesh and Shield",
        "description": "One-hand sword or khopesh in the right hand, shield on the left arm",
        "weapon_set": "pharaoh_mixamo_shield",
        "roles": (("attack", ("thrust", "jab", "combo", "spin")),),
        "copy_from": {"unit": "phar_main_pharaoh_elite_royal_khopesh_guards", "table": "hu1_basic_sword_and_shield",
                      "name": "Royal Khopesh Guards"},
        "alternatives": [{"unit": "phar_main_nat_upp_upper_egyptian_swordsmen", "table": "hu1_basic_sword_and_shield",
                          "name": "Upper Egyptian swordsmen"}],
        "shopping": _sword_pack_list(),
        "note": "Mixamo's Sword And Shield pack is made for this: download the whole pack.",
    },
    "SPEAR_SHIELD": {
        "label": "Spear and Shield",
        "description": "Spear in the right hand, shield on the left arm",
        "weapon_set": "pharaoh_spear_shield",
        "roles": (("attack", ("thrust", "jab", "poke", "combo", "spin")),),
        "copy_from": {"unit": "phar_main_nat_upp_upper_egyptian_spearmen", "table": "hu1_basic_spear_and_shield",
                      "name": "Upper Egyptian spearmen"},
        "alternatives": [{"unit": "phar_main_fac_taus_egyptian_spearmen", "table": "hu1_basic_spear_and_shield",
                          "name": "Egyptian spearmen (Tausret)"},
                         {"unit": "phar_main_pharaoh_elite_braves_of_the_king", "table": "hu1_basic_spear_and_bodyshield",
                          "name": "Braves of the King (big shields)"}],
        "shopping": _sword_pack_list(" (a slash or stab; a spear held overhand is turned to point at the blow)"),
        "note": "Mixamo has no spear-and-shield pack. The Sword And Shield pack holds the shield the same way and the "
                "spear sits in the right fist (as in the weapon-grip test).",
    },
    "AXE": {
        "label": "Axe or Mace (with or without shield)",
        "description": "One-hand axe, mace or club in the right hand; a shield, if any, on the left arm",
        "weapon_set": "pharaoh_one_hand_axe",
        "roles": (("attack", ("chop", "smash", "hack", "combo", "spin")),),
        "copy_from": {"unit": "phar_main_fac_taus_egyptian_axemen", "table": "hu1_basic_axe_and_shield",
                      "name": "Egyptian axemen (Tausret)"},
        "alternatives": [{"unit": "phar_main_nat_nub_nubian_clubmen", "table": "hu1_basic_club_and_shield",
                          "name": "Nubian clubmen (mace or club)"}],
        "shopping": _sword_pack_list(" (CA's own axemen mostly swing the sword clips too)"),
        "note": "CA's axe-and-shield units play mostly sword-and-shield clips, so the Sword And Shield pack fits. "
                "Without a shield the left arm still moves as if holding one.",
    },
    "TWO_HANDED_SPEAR": {
        "label": "Two-Handed Spear",
        "description": "Spear held in both hands, no shield",
        "weapon_set": "pharaoh_two_handed_spear",
        "roles": (("attack", ("thrust", "jab", "poke", "combo", "spin")),),
        "copy_from": {"unit": "phar_main_fac_irsu_sabunagib_spearmen", "table": "hu1_basic_2handed_spear",
                      "name": "Sabunagib spearmen"},
        "alternatives": [{"unit": "phar_main_fac_taus_egyptian_peasants", "table": "hu1_basic_2handed_spear",
                          "name": "Egyptian peasants"}],
        "shopping": _two_hand_list("spear"),
        "note": "Mixamo has no spear pack: use clips that hold one weapon in both hands. The spear is aimed through both "
                "fists in every frame; where the hands are close together (a sword hilt) it stays in the right hand.",
    },
    "TWO_HANDED_AXE": {
        "label": "Two-Handed Axe or Hammer",
        "description": "Axe, hammer or mace held in both hands, no shield",
        "weapon_set": "pharaoh_two_handed_axe",
        "roles": (("attack", ("chop", "smash", "hack", "overhead", "combo", "spin")),),
        "copy_from": {"unit": "phar_main_fac_seti_levy_axemen", "table": "hu1_basic_2handed_axe",
                      "name": "Levy axemen (Seti)"},
        "alternatives": [{"unit": "phar_main_pharaoh_elite_pharaoh_guard", "table": "hu1_basic_2handed_axe",
                          "name": "Pharaoh's Guard"},
                         {"unit": "phar_main_fac_irsu_hupshu_clubmen", "table": "hu1_basic_2handed_club",
                          "name": "Hupshu clubmen (two-handed club)"}],
        "shopping": _two_hand_list("axe or hammer"),
        "note": "Use clips that swing one weapon in both hands; the head goes past the higher hand.",
    },
    # ---- Missile units (roadmap D6): added by a separate AI (Claude, builder "missile2", 8 Dec 2026). CA units and
    # tables: see MISSILE_SOURCES below. The fire clip's release moment is guessed at export or marked (Mark Release
    # Here); Make Animations from Folder reports it, and the unit editor fits CA's FIRE_POS timing to it.
    "BOW": {
        "label": "Bow",
        "description": "Bow in the left hand, arrows drawn with the right; CA's archers carry a sword for melee",
        "weapon_set": "pharaoh_bow",
        "roles": (("fire", ("loose", "nock and", "shoot arrow")), ("aim", ("draw", "full draw", "hold aim"))),
        "copy_from": {"unit": "phar_main_nat_upp_upper_egyptian_archers", "table": "hu1_basic_sword_and_longbow",
                      "name": "Upper Egyptian archers"},
        "alternatives": [{"unit": "phar_main_pharaoh_elite_royal_archers", "table": "hu1_basic_sword_and_longbow",
                          "name": "Royal Archers"},
                         {"unit": "phar_main_fac_ram_elite_medjai_archers", "table": "hu1_basic_sword_and_shield_bow",
                          "name": "Medjai archers (with shields)"}],
        "shopping": None,   # filled below (_missile_list)
        "note": "Mixamo's bow clips are not one named pack here: search Mixamo for \"bow\" or \"arrow\". The fire clip "
                "matters most: it should start and end at full draw (it loops with the aim). Whatever you don't download "
                "(the aim loop, melee, transitions) is played from CA's archers.",
    },
    "JAVELIN_SHIELD": {
        "label": "Javelins and Shield",
        "description": "Javelins thrown with the right hand, shield on the left arm; a sword for melee",
        "weapon_set": "pharaoh_javelin_shield",
        "roles": (("fire", ("hurl", "toss", "javelin")), ("attack", ("thrust", "jab", "combo"))),
        "copy_from": {"unit": "phar_main_nat_hig_kaskian_javelin_throwers", "table": "hu1_basic_sword_and_shield_javelin",
                      "name": "Kaskian javelin throwers"},
        "alternatives": [{"unit": "phar_main_sea_seafaring_javelinmen", "table": "hu1_basic_sword_and_shield_javelin",
                          "name": "Seafaring javelinmen"},
                         {"unit": "phar_main_nat_hig_phrygian_skirmishers", "table": "hu1_basic_sword_javelin",
                          "name": "Phrygian skirmishers (no shield)"}],
        "shopping": None,
        "note": "Walk, run and death can come from Mixamo's Sword And Shield pack (it holds the shield the same way); the "
                "throw is a separate download (search \"throw\"). CA's throwers keep their aim and melee where you add "
                "none.",
    },
    "SLING": {
        "label": "Sling (shield optional)",
        "description": "Sling in the right hand, a small shield (if any) on the left arm",
        "weapon_set": "pharaoh_sling_shield",
        "roles": (("fire", ("hurl", "toss", "whirl")),),
        "copy_from": {"unit": "phar_main_sea_seafaring_slings", "table": "hu1_basic_sling_and_shield",
                      "name": "Seafaring slingers"},
        "alternatives": [{"unit": "phar_main_fac_sup_hittite_slingers", "table": "hu1_basic_sling_and_shield",
                          "name": "Hittite slingers"},
                         {"unit": "phar_main_nat_low_lower_egyptian_militia_slingers", "table": "hu1_basic_sword_and_sling",
                          "name": "Lower Egyptian militia slingers (no shield)"}],
        "shopping": None,
        "note": "Mixamo has no sling clips: an overhand or underarm throw stands in for the shot (search \"throw\"). The "
                "sling's cords are CA's own animated prop and keep CA's timing (they may not match your throw exactly).",
    },
}

# D6 presets (separate AI, missile2): how the CA units were checked. CA's animation_tables.animpack read with
# phar_scan/unit_anim.Tables; the units from the Assembly Kit's land_units (man_animation, category inf_ranged, class
# inf_mis / inf_mis_shock) and main_units. Every table has aim 1880, aim/ready 1883/1886, fire 1889 and moving fire 1898
# (the sling tables: no 1898, two fire clips).
#   hu1_basic_sword_and_longbow         fire/aim from bow/          51 Pharaoh units (Upper Egyptian, Royal archers...)
#   hu1_basic_sword_and_shield_bow      fire/aim from bow/          Medjai archers, Kushite armoured archers
#   hu1_basic_sword_and_shield_javelin  fire/aim from javelins/     Kaskian javelin throwers, Seafaring javelinmen (+ melee units)
#   hu1_basic_sword_javelin             fire/aim from javelins/     Phrygian / Canaanite skirmishers (no shield)
#   hu1_basic_sling_and_shield          fire/aim from sling/        Seafaring, Hittite, Canaanite slingers
#   hu1_basic_sword_and_sling           fire/aim from sling/        Lower Egyptian militia slingers (no shield)
MISSILE_SOURCES = {"BOW": "bow", "JAVELIN_SHIELD": "javelins", "SLING": "sling"}
BOW_PACK = "a bow clip, e.g. search Mixamo for \"bow\" or \"arrow\""
THROW_PACK = "a throw clip, e.g. search Mixamo for \"throw\""


def _missile_list(kind):
    """A missile unit's shopping list. Only the Sword And Shield pack's names are exact (the user's own downloads);
    every bow and throw clip is an 'e.g.'. The fire clip is needed; the aim loop and melee are nice to have (CA's
    are kept)."""
    if kind == "bow":
        return [
            _CHARACTER,
            _item("stand", "standing with the bow", example="e.g. a standing bow or archer idle", pack=BOW_PACK,
                  travel="in place"),
            _item("walk", "walking", example="e.g. a bow walk, or any relaxed walk (forward)", pack=BOW_PACK, travel="keep"),
            _item("run", "running", example="e.g. a bow run, or any run (forward)", pack=BOW_PACK, travel="keep"),
            _item("fire", "a shot that starts and ends at full draw (it loops with the aim)",
                  example="e.g. a standing 'aim recoil' clip (the shot and the hand back to the string); if the release "
                          "is guessed wrong, use Mark Release Here where the string lets go", pack=BOW_PACK, travel="in place"),
            _item("death", "a death", example="e.g. any falling death", pack="any"),
            _item("aim", "holding at full draw (the aim loop)", example="e.g. a standing aim, overdraw or 'draw arrow' clip",
                  pack=BOW_PACK, travel="in place", needed=False),
            _item("attack", "a melee blow (archers fight with a sword)", names=("sword and shield slash",),
                  example="CA's archers' melee is kept if you skip it", needed=False),
        ]
    shield_pack = [
        _CHARACTER,
        _item("stand", "standing", names=("sword and shield idle",), travel="in place"),
        _item("walk", "walking", names=("sword and shield walk",), travel="keep"),
        _item("run", "running", names=("sword and shield run",), travel="keep"),
    ]
    if kind == "javelin":
        return shield_pack + [
            _item("fire", "a javelin throw (overhand, one hand)",
                  example="e.g. a standing overhand throw; the javelin leaves as the arm whips forward", pack=THROW_PACK,
                  travel="in place"),
            _item("death", "a death", names=("sword and shield death",)),
            _item("aim", "holding the javelin back, ready to throw", example="e.g. a throw clip's wind-up, cut to a loop",
                  pack=THROW_PACK, travel="in place", needed=False),
            _item("attack", "a melee blow", names=("sword and shield slash", "sword and shield attack"), needed=False),
        ]
    return shield_pack + [
        _item("fire", "a sling shot (a throw stands in)",
              example="e.g. an overhand or underarm throw; the stone leaves as the arm comes through", pack=THROW_PACK,
              travel="in place"),
        _item("death", "a death", names=("sword and shield death",)),
        _item("attack", "a melee blow", names=("sword and shield slash",), needed=False),
    ]


# ---- Round 6 (separate AI, builder "polish", 8 Dec 2026): the clips round 5 taught the add-on to use (core/missile.py
# NAME_ROLES) on the missile lists, and lists for Who moves = Chariot crew / Rider (shopping(key, body)).

def _missile_extras(kind):
    """'Nice to have' lines for fire while moving and the moves into and out of the shooting stance. Fire while moving
    only for bows and javelins: CA's sling tables have no slot 1898 (hu1_basic_sling_and_shield, hu1_basic_sword_and_sling
    read with phar_scan/unit_anim.Tables)."""
    pack = BOW_PACK if kind == "bow" else THROW_PACK
    what = {"bow": "the bow", "javelin": "the javelin", "sling": "the sling"}[kind]
    out = []
    if kind != "sling":
        out.append(_item("moving fire", "shooting while walking (fire while moving)",
                         example=f"e.g. a walking shoot or throw, forward; or name a clip with 'moving fire'. The unit "
                                 "editor holds it in place (the game walks the legs)", pack=pack, travel="keep",
                         needed=False))
    out += [
        _item("aim start", f"raising {what} from standing to the shooting stance",
              example="e.g. a 'draw' or 'equip' clip from standing to aiming; put 'aim start' in its file name",
              pack=pack, travel="in place", needed=False),
        _item("aim end", f"lowering {what} from the shooting stance back to standing",
              example="e.g. a 'disarm' or 'put away' clip; put 'aim end' in its file name", pack=pack,
              travel="in place", needed=False),
    ]
    return out


PRESETS["BOW"]["shopping"] = _missile_list("bow") + _missile_extras("bow")
PRESETS["JAVELIN_SHIELD"]["shopping"] = _missile_list("javelin") + _missile_extras("javelin")
PRESETS["SLING"]["shopping"] = _missile_list("sling") + _missile_extras("sling")

# Who moves (core/crew_clip.BODIES): FOOT, CHARIOT, RIDER. The crew list follows phar_scan/unit_crew_anim.autofill (stand
# clips named idle go to the idles, those named shield / block / guard to shield up); the rider list follows
# phar_scan/unit_rider.AUTOFILL (stand, walk, run, charge, attack, jump attack; deaths stay CA's).
BODIES = ("FOOT", "CHARIOT", "RIDER")
BODY_LABEL = {"CHARIOT": " (chariot crewman)", "RIDER": " (rider)"}
IDLE_WORDS = ("idle",)
SHIELD_WORDS = ("shield up", "shield_up", "block", "guard", "brace", "cover", "defend")
BODY_NOTES = {
    "CHARIOT": "Chariot crew: the crewman stands on the chariot, so no walk, run or death is needed (CA's are kept). "
               "Clips are written with the root pinned to the chariot.",
    "RIDER": "Rider: the clips are written seated (hips in the saddle, legs in the stirrups); the unit editor puts each "
             "on the horse's path, so walks and runs may be made forward or in place. Deaths stay CA's (he falls with "
             "the horse).",
}


NEXT_STEP = {
    "CHARIOT": "In the unit editor, copy one of CA's chariot units; in Chariot and crew set a crewman's Animations to "
               "your clips folder and press Use my clips (only the crewman's own actions take them).",
    "RIDER": "In the unit editor, copy one of CA's horsemen units; put your clips folder under Your clips and press Use "
             "my clips: each clip is seated on the CA rider clip it replaces.",
}


def body_note(key: str, body: str) -> str:
    """What the list is for, in plain words, when Who moves is not a foot soldier ('' for a foot soldier)."""
    body = body_of(key, body)   # round 8 (separate AI "horsearcher")
    note = BODY_NOTES.get(body, "")
    if body == "RIDER" and (key in MISSILE_SOURCES or key in RIDER_MISSILE):   # round 8 ("horsearcher"): riders shoot now
        note += " " + RIDER_SHOOT_NOTE.get(RIDER_MISSILE.get(key, ""), RIDER_SHOOT_NOTE[""])
    return note


def _first(key, role):
    return next((dict(i) for i in get(key)["shopping"] if i["role"] == role), None)


def _crew_list(key):
    stand = _first(key, "stand") or _item("stand", "standing", example="e.g. any standing idle", travel="in place")
    out = [_CHARACTER, dict(stand, what="standing on the chariot", travel="in place", needed=True),
           _item("stand", "a standing idle (the game picks idles at random)",
                 example="e.g. any standing idle with 'idle' in its file name", pack=stand["pack"], travel="in place",
                 needed=False, words=IDLE_WORDS),
           _item("stand", "standing with the shield up (shield bearer)",
                 names=("sword and shield block idle",), example="any guard stance with 'block' or 'shield up' in its "
                 "file name", travel="in place", needed=False, words=SHIELD_WORDS)]
    if key in MISSILE_SOURCES:
        fire = _first(key, "fire")
        out.append(dict(fire, what=fire["what"] + "; turned by the unit editor to each of CA's four directions",
                        travel="in place", needed=True))
    else:
        att = _first(key, "attack") or _item("attack", "an attack", example="e.g. a thrust or slash")
        out.append(dict(att, what="an attack (only the spearman crewman attacks from the chariot)", travel="in place",
                        needed=False))
    return out


def _rider_list(key):
    out = [_CHARACTER]
    for role, what, needed in (("stand", "standing (sitting in the saddle)", True), ("walk", "walking", True),
                               ("run", "running (for the canter and gallop)", True),
                               ("attack", "an attack from the saddle", True)):
        it = _first(key, role) or _item(role, what, example=f"e.g. a {role} clip")
        out.append(dict(it, what=what, travel="either", needed=needed, example="" if it["names"] else it["example"]))
    out.append(_item("charge", "charging", example="e.g. a run with the weapon forward, or name a clip with 'charge'",
                     pack="any", travel="either", needed=False))
    out.append(_item("jump attack", "a charge attack (the horse leaps)",
                     example="e.g. a jumping or lunging attack", pack=GREAT_SWORD if key.startswith("TWO_") else SWORD_PACK,
                     travel="either", needed=False))
    if key in RIDER_MISSILE:   # round 8 (separate AI "horsearcher"): a horse archer's or javelin rider's shot
        out += _rider_fire_lines(RIDER_MISSILE[key])
    return out


def shopping(key: str, body: str = "FOOT") -> list:
    """The shopping list for a weapon type and Who moves (FOOT, CHARIOT or RIDER)."""
    body = body_of(key, body)   # round 8 (separate AI "horsearcher"): Horse archer and Javelin rider are riders
    if body == "CHARIOT":
        return _crew_list(key)
    if body == "RIDER":
        return _rider_list(key)
    return list(get(key)["shopping"])

DEFAULT = "SWORD_SHIELD"


def enum_items():
    """For the add-on's EnumProperty: (key, label, description, icon, number). Numbers are fixed per key so saved
    .blend files keep their choice when entries are added."""
    numbers = {"SWORD_SHIELD": 0, "SPEAR_SHIELD": 1, "AXE": 2, "TWO_HANDED_SPEAR": 3, "TWO_HANDED_AXE": 4,
               "BOW": 5, "JAVELIN_SHIELD": 6, "SLING": 7,   # D6 (separate AI, missile2)
               "HORSE_ARCHER": 8, "JAVELIN_RIDER": 9}   # round 8 (separate AI "horsearcher")
    nxt = 100
    out = []
    for k, p in PRESETS.items():
        n = numbers.get(k)
        if n is None:
            n, nxt = nxt, nxt + 1
        out.append((k, p["label"], p["description"], "NONE", n))
    return out


def get(key: str) -> dict:
    return PRESETS.get(key) or PRESETS[DEFAULT]


def for_weapon_set(weapon_set: str) -> str:
    """The preset whose weapon set this is ('' if none)."""
    return next((k for k, p in PRESETS.items() if p["weapon_set"] == weapon_set), "")


def clips_entry(key: str) -> dict:
    """What clips.json says the clips were made for: the unit editor proposes copying this CA unit."""
    p = get(key)
    return {"key": key if key in PRESETS else DEFAULT, "label": p["label"], "weapon_set": p["weapon_set"],
            "copy_from": dict(p["copy_from"]), "alternatives": [dict(a) for a in p["alternatives"]]}


# ---------------------------------------------------------------- names and the shopping-list ticks

def clip_key(name: str) -> str:
    """'Sword And Shield Idle (2).fbx' -> 'sword and shield idle (2)'; underscores and repeated spaces made plain."""
    stem = Path(name).stem if Path(name).suffix.lower() in CLIP_EXTS + (".dae",) else name
    return re.sub(r"\s+", " ", stem.replace("_", " ")).strip().lower()


def base_key(name: str) -> str:
    """Without a trailing ' (2)': 'sword and shield idle (2)' -> 'sword and shield idle'."""
    return re.sub(r"\s*\(\d+\)$", "", clip_key(name))


def folder_clips(folder) -> list[Path]:
    folder = Path(folder) if folder else None
    if not folder or not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in CLIP_EXTS)


def checklist(folder, key: str, role_of=None, body: str = "FOOT") -> list[dict]:
    """The shopping list with what's already in the clips folder ticked: by the exact Mixamo name, else by any clip of
    that role not used by an earlier line (role_of(name) -> role: anim_export.role_of, with this preset's words). Each
    row: the shopping item plus 'have' (file names that tick it). body (round 6, separate AI "polish"): Who moves,
    for the chariot crew's and the rider's lists; a line with 'words' ticks only clips named with one of them, and
    those lines are ticked first (shield up before idle, as the unit editor's crew autofill sorts them)."""
    files = folder_clips(folder)
    if role_of is not None and body_of(key, body) == "RIDER":   # round 8 (separate AI "horsearcher"): a rider's draw
        plain_role = role_of                                    # clip is his whole shot (core/horse_archer.rider_role)

        def role_of(name, _f=plain_role):
            r = _f(name)
            return "fire" if r == "aim" else r
    have_keys = {clip_key(f.name): f.name for f in files}
    used: set[str] = set()
    idles: set[str] = set()
    items = shopping(key, body)
    order = [i for i in reversed(range(len(items))) if items[i].get("words")] + \
            [i for i in range(len(items)) if not items[i].get("words")]
    ticks = {}
    for i in order:
        it = items[i]
        got = []
        for n in it["names"]:
            k = clip_key(n)
            got += [fname for fk, fname in have_keys.items() if fk == k]
        if not got and it["role"] == "character":
            # a character file: any 'bot', 'character' or skinned download the batch reports as the character
            got = [f.name for f in files if re.search(r"\b(bot|character|t-?pose)\b", clip_key(f.name))]
        if not got and role_of is not None and it["role"] != "character":   # renamed or other clips of that role
            of_role = [f.name for f in files if role_of(f.stem) == it["role"]
                       and (not it.get("words") or any(w in clip_key(f.name) for w in it["words"]))]
            got = [f for f in of_role if f not in used]
            if not got and body == "CHARIOT" and it["role"] == "stand" and not it.get("words"):
                got = [f for f in of_role if f in idles]   # the editor stands the crewman on his idles then
        used.update(got)
        if it.get("words") == IDLE_WORDS:
            idles.update(got)
        ticks[i] = sorted(set(got))
    return [dict(it, have=ticks[i]) for i, it in enumerate(items)]


def missing_roles(key: str, roles_found, body: str = "FOOT") -> list[str]:
    """Needed shopping-list roles (not the character) that none of the written clips has (body: Who moves)."""
    found = set(roles_found)
    need = []
    for it in shopping(key, body):
        if it["needed"] and it["role"] != "character" and it["role"] not in found and it["role"] not in need:
            need.append(it["role"])
    return need


def guess_from_names(names) -> tuple[list[str], str]:
    """Which weapon types the clip names fit, and why. Several when the names don't decide (the Sword And Shield pack
    serves sword, spear and axe units); [] when nothing is recognised."""
    keys = [clip_key(n) for n in names]
    # D6 (separate AI, missile2): a bow, sling or javelin word decides it, even beside the Sword And Shield pack's
    # walks and runs (a thrower's list uses them)
    for words, key in ((("sling",), "SLING"), (("bow", "arrow", "archer", "longbow"), "BOW"),
                       (("javelin",), "JAVELIN_SHIELD")):
        hit = next((w for w in words if any(re.search(rf"\b{w}", k) for k in keys)), None)
        if hit:
            return [key], f"a clip name says '{hit}'"
    if any("sword and shield" in k for k in keys):
        return ["SWORD_SHIELD", "SPEAR_SHIELD", "AXE"], "the clips are from Mixamo's Sword And Shield pack"
    if any("great sword" in k or "greatsword" in k for k in keys):
        return ["TWO_HANDED_SPEAR", "TWO_HANDED_AXE"], "the clips hold one weapon in both hands (great sword)"
    for word, key in (("spear", "SPEAR_SHIELD"), ("axe", "AXE"), ("mace", "AXE"), ("hammer", "TWO_HANDED_AXE")):
        if any(word in k for k in keys):
            return [key], f"a clip name says '{word}'"
    return [], "the clip names don't say"


def plain_list(key: str, rows=None, body: str = "FOOT") -> str:
    """The shopping list as plain text (for the Text Editor and the README). body: Who moves (round 6, "polish")."""
    p = get(key)
    body = body_of(key, body)   # round 8 (separate AI "horsearcher")
    who = BODY_LABEL.get(body, "")
    lines = [f"Mixamo shopping list: {p['label']}{who}", "", p["note"]] + ([body_note(key, body)] if body in BODY_NOTES else [])
    lines += ["", "Download settings on Mixamo:"]
    lines += [f"  {s}: {v}  ({why})" for s, v, why in DOWNLOAD_SETTINGS]
    lines += ["", "Clips:"]
    for it in rows if rows is not None else [dict(i, have=[]) for i in shopping(key, body)]:
        tick = "[x]" if it.get("have") else "[ ]"
        names = ", ".join(f'"{n}"' for n in it["names"]) if it["names"] else it["example"]
        if it["names"] and it["example"]:
            names += f" (or {it['example']})"
        travel = {"keep": "; In Place off", "in place": "; in place"}.get(it["travel"], "")
        opt = "" if it["needed"] else " (nice to have)"
        lines.append(f"  {tick} {it['what']}{opt}: {names}; pack: {it['pack']}{travel}"
                     + (f"  -> {', '.join(it['have'])}" if it.get("have") else ""))
    c = p["copy_from"]
    if body in NEXT_STEP:   # round 6 (separate AI, "polish")
        lines += ["", next_step(key, body)]   # next_step: round 8 (separate AI "horsearcher")
        return "\n".join(lines)
    lines += ["", f"In the unit editor, copy {c['name']} ({c['unit']}): its animation table {c['table']} holds this "
                  "weapon in the actions your clips don't replace."]
    return "\n".join(lines)


# ---- Round 8 (separate AI, builder "horsearcher", 8 Dec 2026): riders that shoot. Design: docs/designs/horsearcher.md.
# The unit editor seats a rider's fire clip on CA's rider fire clips (slots 2311 / 2314 / 2317 / 2320: forward, left,
# right, back) and turns it at the waist to each direction (phar_scan/unit_horsearcher.py). CA's units, from the
# Assembly Kit's land_units (mounted, no engine, class cav_mis) and CA's animation tables:
#   hu1_centa_hr1_warhorse_sword_and_bow_elders  Assyrian horse archers, Cimmerian horse archers (Pharaoh's own)
#   hu1_warcamel_spear_and_bow                   Ahlamu heavy camelry (a camel; the rider sits 2.16 m up)
#   hu1_centa_hr1_warhorse_sword_and_javelin     no Pharaoh unit: Troy's mounted skirmishers and huntresses, still in the
#                                                game's data (whether their art is in Pharaoh's packs is for the PC check)
# CA's rider fire clips (read from the game, 8 Dec): a whole shot from the shoot-ready pose, seated, in place; bows 2.4-3.8 s
# released at 56-63%, javelins 2.3 s released at 40-45%.
RIDER_MISSILE = {"BOW": "bow", "JAVELIN_SHIELD": "javelin", "HORSE_ARCHER": "bow", "JAVELIN_RIDER": "javelin"}
RIDER_SHOOT_NOTE = {
    "bow": "Horse archers: your shot from the saddle goes into CA's rider's four shooting directions, seated and turned "
           "at the waist (forward, left, right; back only for a clip named 'fire back').",
    "javelin": "Javelin riders: your throw from the saddle goes into CA's rider's four throwing directions, seated and "
               "turned at the waist (forward, left, right; back only for a clip named 'fire back').",
    "": "No CA rider shoots this weapon: your fire clips are left out of a rider's actions.",
}

PRESETS["HORSE_ARCHER"] = {
    "label": "Horse archer (bow, on a horse)",
    "description": "A rider with a bow (Who moves: Rider); CA's horse archers shoot forward, left, right and back",
    "weapon_set": "pharaoh_bow",
    "body": "RIDER",
    "roles": PRESETS["BOW"]["roles"],
    "copy_from": {"unit": "phar_map_fac_ash_assur_horse_archers", "table": "hu1_centa_hr1_warhorse_sword_and_bow_elders",
                  "name": "Assyrian horse archers"},
    "alternatives": [{"unit": "phar_map_nat_zag_cimmerian_horse_archers",
                      "table": "hu1_centa_hr1_warhorse_sword_and_bow_elders", "name": "Cimmerian horse archers"},
                     {"unit": "phar_map_nat_aber_ahlamu_heavy_camelry", "table": "hu1_warcamel_spear_and_bow",
                      "name": "Ahlamu heavy camelry (on camels)"}],
    "shopping": PRESETS["BOW"]["shopping"],   # the foot list the rider list is made from (shopping() gives the rider's)
    "note": "Search Mixamo for \"bow\" or \"arrow\". The shot matters most: one whole shot (take an arrow, draw, "
            "loose), made facing forward; the unit editor sits it on CA's horse and turns it to shoot left and right too.",
}
PRESETS["JAVELIN_RIDER"] = {
    "label": "Javelin rider (javelins, on a horse)",
    "description": "A rider throwing javelins (Who moves: Rider); no Pharaoh unit does, Troy's mounted skirmishers do",
    "weapon_set": "pharaoh_javelin_shield",
    "body": "RIDER",
    "roles": PRESETS["JAVELIN_SHIELD"]["roles"],
    "copy_from": {"unit": "troy_dlc1_ama_pen_mounted_skirmishers", "table": "hu1_centa_hr1_warhorse_sword_and_javelin",
                  "name": "Mounted skirmishers (a Troy unit kept in Pharaoh's data)"},
    "alternatives": [{"unit": "troy_dlc1_ama_gen_mounted_huntress", "table": "hu1_centa_hr1_warhorse_sword_and_javelin",
                      "name": "Mounted huntresses (Troy)"}],
    "shopping": PRESETS["JAVELIN_SHIELD"]["shopping"],
    "note": "Pharaoh has no javelin cavalry of its own: copy Troy's mounted skirmishers, which are still in the game's "
            "data, or copy a Pharaoh horseman and take the four throws from hu1_centa_hr1_warhorse_sword_and_javelin. "
            "Search Mixamo for \"throw\"; one overhand throw made facing forward is enough.",
}


def body_of(key: str, body: str = "FOOT") -> str:
    """Who moves for a weapon type's lists: Horse archer and Javelin rider are always riders."""
    return get(key).get("body", body) if body == "FOOT" else body


def next_step(key: str, body: str) -> str:
    """The unit editor's next step for a list (NEXT_STEP), naming the CA unit for a horse archer or javelin rider."""
    p = get(key)
    if body == "RIDER" and key in RIDER_MISSILE:   # Bow or Javelins with Who moves = Rider: the same CA unit
        p = get("HORSE_ARCHER" if RIDER_MISSILE[key] == "bow" else "JAVELIN_RIDER")
        c = p["copy_from"]
        return (f"In the unit editor, copy one of CA's horsemen units that shoot, {c['name']} ({c['unit']}); put your "
                "clips folder under Your clips and press "
                "Use my clips: each clip is seated on the CA rider clip it replaces, and your shot is turned to each "
                "of the rider's shooting directions.")
    return NEXT_STEP.get(body, "")


def _rider_fire_lines(kind: str) -> list:
    """A rider's shot for the shopping list: one whole shot made facing forward (needed), a back shot (nice to have)."""
    if kind == "bow":
        return [
            _item("fire", "a whole shot from the saddle (take an arrow, draw and loose), facing forward",
                  example="e.g. a 'Standing Draw Arrow' style clip: nock, draw, loose and back; the unit editor turns it "
                          "left and right for CA's other directions", pack=BOW_PACK, travel="in place"),
            _item("fire", "a shot back over the shoulder (the Parthian shot)",
                  example="e.g. a bow shot turned backward; name it 'fire back'", pack=BOW_PACK, travel="in place",
                  needed=False, words=("back", "behind", "parthian")),
        ]
    return [
        _item("fire", "a javelin throw from the saddle (overhand, one hand), facing forward",
              example="e.g. a standing overhand throw; the unit editor turns it left and right for CA's other directions",
              pack=THROW_PACK, travel="in place"),
        _item("fire", "a throw back over the shoulder",
              example="e.g. a throw turned backward; name it 'fire back'", pack=THROW_PACK, travel="in place",
              needed=False, words=("back", "behind")),
    ]
