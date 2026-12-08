# D6 round 3 ("missile2"): bows, slings and javelins in the weapon-type presets, and two fire-clip checks

*Written by a separate AI (Claude, builder "missile2"), 8 Dec 2026. Builds on [missile.md](missile.md) (D6 P0/P1) and
[presets.md](presets.md) (A8/A9/A6). The full approved design is [d6-missile-units.md](d6-missile-units.md).*

## The problem
"What does this unit fight with?" offers only melee weapons, so a layperson making archers, slingers or javelin men gets
no shopping list, no CA unit to copy and no help from Make Animations from Folder. And two P1 checks were left out: a
fire or aim clip that doesn't close its loop jumps every shot, and a Mixamo archer that stands side-on shoots sideways
(the game launches the arrow forward from FIRE_POS while the body aims elsewhere).

## What is built
1. **Three presets** in `core/presets.PRESETS` at the marked place: **Bow**, **Javelin + Shield**, **Sling** (shield
   optional). The CA units and tables were chosen by reading CA's animation_tables.animpack (fire 1889 / aim 1880 /
   moving fire 1898 rows) and the Assembly Kit's land_units / main_units (ordinary Pharaoh foot units, class inf_mis
   or inf_mis_shock, whose man_animation is that table):
   - Bow: Upper Egyptian archers, `hu1_basic_sword_and_longbow` (51 Pharaoh units play it; fire and aim from the bow
     folder); alternatives Royal Archers (same table), Medjai archers with shields (`hu1_basic_sword_and_shield_bow`).
   - Javelin + Shield: Kaskian javelin throwers, `hu1_basic_sword_and_shield_javelin`; alternatives Seafaring
     javelinmen (same table) and Phrygian skirmishers (no shield, `hu1_basic_sword_javelin`).
   - Sling: Seafaring slingers, `hu1_basic_sling_and_shield`; alternative Lower Egyptian militia slingers (no shield,
     `hu1_basic_sword_and_sling`).
   A new weapon set **Sling (+ shield)** (`pharaoh_sling_shield`, missile "sling"): the shield bone as in the javelin
   set; the sling has no hand bone (its cords are CA's animated prop), so nothing goes in the right hand.
   Shopping lists say "e.g." for every bow / throw clip (no exact Mixamo bow names can be vouched for here), mark the
   fire clip needed and the aim loop nice to have, and tell the user CA's melee and shooting actions are kept for what
   they don't download. Clip names with bow / arrow / archer, javelin, sling pick the preset in Make Animations.
2. **Make Animations from Folder** lists fire and aim clips under their roles with "(the arrow leaves at 0.42 s,
   guessed)" and adds any loop or shot-line warnings.
3. **Two checks** in A7's `core/clip_checks.py` (`missile()`), written into clips.json "checks" for fire / aim clips:
   - `loop`: how far each hand (against the root) ends from where it started, worst in cm; more than 5 cm warns.
   - `shot`: the shot line's angle from forward (+z) at the release in the ground plane: bow = string hand to bow hand
     (for an aim loop, averaged over the clip); javelin and sling = the throwing hand's path over the release (fire
     clips only). More than 20 degrees warns.
   **Face the Shot Forward** (on by default, in the bow panel): a fire or aim clip whose shot is more than 20 degrees
   off is turned about the up axis at export so it shoots forward; clips.json records `turned_deg`. Off: a plain
   warning only. The unit editor's `unit_checks.anim_warnings` shows both warnings beside the shield and kilt ones.

## What a layperson sees
Three more weapon types in the Start Here panel with their shopping lists and the archer / slinger / javelin unit to
copy; the batch report naming fire and aim clips with their release; a checkbox "Face the Shot Forward" (left on);
in the editor, a warning if a fire clip doesn't loop or shoots sideways.

## How it is checked
Kit check 30: the three presets resolve to real weapon sets, roles and tables (and with CA_ANIMS_DIR, CA's own bow
fire and aim clips pass both checks); a side-on fire clip is turned forward at export (or warned with the option
off); a clip whose hands end 10 cm away warns. `phar_scan/test_anim_timing.py`: the editor warnings with fakes, and the
chosen tables play fire/aim clips from the right folder. P2 (bow string / sling cord prop clips, moving fire) is left
for later unless time remains; see the end of the report.

## Part P2, the weapon's own clip (added in the same round, after the above was built)
A CA bow or sling fire clip's timing file also plays a clip on the weapon's own model (ANIMATED_PROP: the bow string,
the sling cords), timed to CA's body clip; with your fire clip the string would snap at CA's moment. The editor now
warps that clip with the same map the timing file gets (CA's release lands on yours, the ends on the ends), writes it
beside your clip as `<clip>_slot<N>_prop1.anim` and points ANIMATED_PROP at it (`unit_missile.prop_clips`, called from
`unit_anim._timing`). A prop clip that isn't in the game's files keeps CA's, with a note. Checked in
`test_anim_timing.py` test 14 (CA's prop clips are not among the samples, so another CA sling clip stands in for one:
CA's release frame shows at your release within 0.4 mm, the last frame on the last). Left out: re-parenting the sling
cords onto your hand (the prop is in model space; a throw far from CA's hand path leaves the cords where CA's hand
was), the custom bow model (ANIMATED_PROP swaps in CA's bow while firing), moving fire (1898, P3) and Join clips.
