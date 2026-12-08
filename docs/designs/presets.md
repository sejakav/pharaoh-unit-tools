# A8, A9, A6: weapon-type presets, Mixamo shopping lists, one button per job (design, round 2)

*Written by a separate AI (presets), 8 Dec 2026, before building. Reviewed by the coordinator.*

## Problem
A layperson making a spearman today picks a weapon set in panel 1, has to guess which Mixamo clips to download and
with which settings, presses about ten buttons in the right order, and in the unit editor has to know which CA unit
to copy so the actions they don't replace still hold a spear. A wrong Mixamo setting (In Place on a walk, keyframe
reduction, a character without skin) only shows up later as a walk that doesn't move or a missing mesh.

## What I measured
- **CA tables per weapon** (CA's animation_tables.animpack, rows read with unit_anim.py, matched-combat clips left
  out): the table whose **attack** actions play the weapon's own folder, and Pharaoh units that use it (Assembly
  Kit land_units/main_units):
  | Weapon type | Weapon set (D1) | Suggested table | Attack clips from | Unit to copy (example) |
  |---|---|---|---|---|
  | Sword or khopesh + shield | pharaoh_mixamo_shield | hu1_basic_sword_and_shield | sword_and_shield 18, axe 6 | phar_main_pharaoh_elite_royal_khopesh_guards |
  | Spear + shield | pharaoh_spear_shield | hu1_basic_spear_and_shield | spear_and_shield 13, sword_and_shield 4 | phar_main_nat_upp_upper_egyptian_spearmen |
  | Axe or mace, shield optional | pharaoh_one_hand_axe | hu1_basic_axe_and_shield | sword_and_shield 17, axe 7 | phar_main_fac_taus_egyptian_axemen |
  | Two-handed spear | pharaoh_two_handed_spear | hu1_basic_2handed_spear | spear 14 | phar_main_fac_irsu_sabunagib_spearmen |
  | Two-handed axe or hammer | pharaoh_two_handed_axe | hu1_basic_2handed_axe | 2handed_axe 6, 2handed_hammer 3 | phar_main_fac_seti_levy_axemen |
  Alternatives kept with each (big shields: hu1_basic_spear_and_bodyshield; clubs: hu1_basic_club_and_shield,
  hu1_basic_2handed_club; CA's Pharaoh axe-and-shield attacks: hu1s_amen_axe_and_shield).
- **The user's Mixamo downloads** (sword-and-shield pack, 11 clips, and Walking.fbx) after Blender's FBX import:
  all 30 fps; clips have no mesh, Walking.fbx and the pack's Y Bot.fbx have one; Y Bot has no motion (a 2-frame
  T-pose: today Batch Retarget turns it into a useless "y_bot" clip). Root travel: walk 1.35-1.58 m, run 2.25-2.78 m,
  attack 3.48 m, slash and idles 0.00-0.01 m. Keys on moving rotation curves: Walking.fbx every frame (100%); the pack
  clips 31-95% (idles 31-52%), with all bones sharing the same key times. Either the pack was downloaded with keyframe
  reduction or Mixamo ships it that way; these clips worked in game, so sparse keys are a note, not an error.

## What I'll build
- **core/presets.py** (pure Python): one entry per weapon type: label, weapon set, extra role words for clip names,
  the suggested CA unit and table (plus alternatives), and the Mixamo shopping list (clip, pack, role, travel kept or
  in place, needed or nice to have) and the download settings. A marked place for bows, slings and javelins (D6).
  Exact Mixamo names only where the user's own files show them (the sword-and-shield pack); elsewhere "e.g." plus the
  motion. `checklist(folder, key)` ticks what's in the clips folder (by name, or by role for "e.g." items).
- **core/mixamo_check.py**: checks on each imported download: frame rate other than 30, sparse keys, a walk/run/charge
  that doesn't travel (In Place ticked), a "clip" with no motion (the character: left out, not baked), a character
  without skin, Collada or ASCII FBX files. Each with a one-line plain fix. Batch Retarget runs it per clip (small hook).
- **anim_export**: role_of also knows the chosen weapon type's words; clips.json gets `unit_preset` (weapon type,
  weapon set, CA unit and table to copy). The unit editor's section 10 shows it and says when the copied unit's table
  is made for another weapon.
- **one_button.py** (new panel "Start here", on top): "What does this unit fight with?", the shopping list with ticks,
  **Check Downloads**, and two buttons:
  **Make Animations from Folder** (rig if missing, retarget every clip, guess impacts, write .anim + clips.json, summary)
  and **Make Unit from Model** (selected model: skin to the game rig with Fit to TW Proportions, or weights from CA's
  body; budget; look report; export whole, armour or parts; detail check; summary). They call the existing operators and
  core functions. One popup only when needed: no clips folder; weapon type never chosen; whole soldier or armour when
  CA reference parts are in the scene.

## What a layperson sees
Panel "Start here": a dropdown, a ticked list ("✓ sword and shield walk", "☐ a death: Sword And Shield Death"), the
settings to use on Mixamo, two big buttons, and afterwards a short summary ("5 clips written: stand, walk, run, attack
(blow at 0.62 s), death. Missing: nothing. In the unit editor copy Royal Khopesh Guards, section 10: your clips folder").

## How it's checked
Kit check 28: presets point at real weapon sets and switch them; role words; the checklist ticks MIXAMO_CLIPS_DIR's
clips; bad downloads made from a good one (60 fps, sparse keys, In Place walk, character without skin, .dae) are each
caught with their fix and good ones pass; Make Animations from Folder on an empty scene writes the clips and clips.json
with `unit_preset`; Make Unit from Model on the Mixamo character writes the model; the popup asks only in the cases
above. In game: a spear unit made with the two buttons and the suggested CA unit (phase 3 gate).
