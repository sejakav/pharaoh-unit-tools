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


def _item(role, what, names=(), example="", pack=SWORD_PACK, travel="either", needed=True):
    """One line of a shopping list. names: exact Mixamo names (as the download's file name, any case); example: an
    'e.g.' description when no exact name can be vouched for. travel: 'keep' (In Place off), 'in place' or 'either'."""
    return {"role": role, "what": what, "names": tuple(names), "example": example, "pack": pack, "travel": travel,
            "needed": needed}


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
    # ---- Missile units (roadmap D6): bows, slings and javelins are added here by the missile builder. --------------
    # Add an entry with the same keys (weapon_set: the missile weapon set, copy_from: e.g. a hu1_basic_*_bow table's
    # unit, shopping: the bow / throw clips and the release moment), and it appears in the add-on's choice, the
    # shopping list and clips.json without other changes.
}

DEFAULT = "SWORD_SHIELD"


def enum_items():
    """For the add-on's EnumProperty: (key, label, description, icon, number). Numbers are fixed per key so saved
    .blend files keep their choice when entries are added."""
    numbers = {"SWORD_SHIELD": 0, "SPEAR_SHIELD": 1, "AXE": 2, "TWO_HANDED_SPEAR": 3, "TWO_HANDED_AXE": 4}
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


def checklist(folder, key: str, role_of=None) -> list[dict]:
    """The shopping list with what's already in the clips folder ticked: by the exact Mixamo name, else by any clip of
    that role not used by an earlier line (role_of(name) -> role: anim_export.role_of, with this preset's words). Each
    row: the shopping item plus 'have' (file names that tick it)."""
    files = folder_clips(folder)
    have_keys = {clip_key(f.name): f.name for f in files}
    used: set[str] = set()
    rows = []
    for it in get(key)["shopping"]:
        got = []
        for n in it["names"]:
            k = clip_key(n)
            got += [fname for fk, fname in have_keys.items() if fk == k]
        if not got and it["role"] == "character":
            # a character file: any 'bot', 'character' or skinned download the batch reports as the character
            got = [f.name for f in files if re.search(r"\b(bot|character|t-?pose)\b", clip_key(f.name))]
        if not got and role_of is not None and it["role"] != "character":   # renamed or other clips of that role
            got = [f.name for f in files if role_of(f.stem) == it["role"] and f.name not in used]
        used.update(got)
        rows.append(dict(it, have=sorted(set(got))))
    return rows


def missing_roles(key: str, roles_found) -> list[str]:
    """Needed shopping-list roles (not the character) that none of the written clips has."""
    found = set(roles_found)
    need = []
    for it in get(key)["shopping"]:
        if it["needed"] and it["role"] != "character" and it["role"] not in found and it["role"] not in need:
            need.append(it["role"])
    return need


def guess_from_names(names) -> tuple[list[str], str]:
    """Which weapon types the clip names fit, and why. Several when the names don't decide (the Sword And Shield pack
    serves sword, spear and axe units); [] when nothing is recognised."""
    keys = [clip_key(n) for n in names]
    if any("sword and shield" in k for k in keys):
        return ["SWORD_SHIELD", "SPEAR_SHIELD", "AXE"], "the clips are from Mixamo's Sword And Shield pack"
    if any("great sword" in k or "greatsword" in k for k in keys):
        return ["TWO_HANDED_SPEAR", "TWO_HANDED_AXE"], "the clips hold one weapon in both hands (great sword)"
    for word, key in (("spear", "SPEAR_SHIELD"), ("axe", "AXE"), ("mace", "AXE"), ("hammer", "TWO_HANDED_AXE")):
        if any(word in k for k in keys):
            return [key], f"a clip name says '{word}'"
    return [], "the clip names don't say"


def plain_list(key: str, rows=None) -> str:
    """The shopping list as plain text (for the Text Editor and the README)."""
    p = get(key)
    lines = [f"Mixamo shopping list: {p['label']}", "", p["note"], "", "Download settings on Mixamo:"]
    lines += [f"  {s}: {v}  ({why})" for s, v, why in DOWNLOAD_SETTINGS]
    lines += ["", "Clips:"]
    for it in rows if rows is not None else [dict(i, have=[]) for i in p["shopping"]]:
        tick = "[x]" if it.get("have") else "[ ]"
        names = ", ".join(f'"{n}"' for n in it["names"]) if it["names"] else it["example"]
        if it["names"] and it["example"]:
            names += f" (or {it['example']})"
        travel = {"keep": "; In Place off", "in place": "; in place"}.get(it["travel"], "")
        opt = "" if it["needed"] else " (nice to have)"
        lines.append(f"  {tick} {it['what']}{opt}: {names}; pack: {it['pack']}{travel}"
                     + (f"  -> {', '.join(it['have'])}" if it.get("have") else ""))
    c = p["copy_from"]
    lines += ["", f"In the unit editor, copy {c['name']} ({c['unit']}): its animation table {c['table']} holds this "
                  "weapon in the actions your clips don't replace."]
    return "\n".join(lines)
