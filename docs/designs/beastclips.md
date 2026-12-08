# Ox and camel clips of your own (addendum to horseanim.md and beasts.md)

Builder "beastclips" (a separate AI, Claude), 8 Dec 2026, round 9. Written before the code. Untested in game.

## 1. The problem
Round 8 gave horses clips of the user's own (horseanim.md) and gave oxen and camels the user's own models (beasts.md),
but an ox or camel unit still says "only horses for now" under Horse clips, Copy CA's mount copies no clips for them,
and in Blender Import CA Horse Clip / Who moves: Horse work on the horse rig only. A layperson who made their own camel
wants it to walk and gallop their way, in step with the riders, exactly as a horse can.

## 2. What CA's real files say (/home/claude/ca_real2, read here, never committed)
- **Clips.** 31 oxen01 and 65 camel01 sample clips: every one version 7, 20 fps, on its own skeleton with all its bones
  (oxen01 110, camel01 53), no version 5 among them. (animations/battle/camel/ holds 3 version 5 clips of an older
  49-bone "camel" skeleton, matched combat camel-v-horse; no Pharaoh mount table plays them.)
- **Root motion.** The animroot travels along +z only. Every clip starts at the origin except the ox's run and charge
  (oxen_run_02, oxen_charge_01), whose animroot starts 0.48-0.49 m ahead. Ox: walk 1.20 m in 0.80 s, slot 53 (the
  horse's canter slot) 2.60 m in 0.90 s, run 2.76 m in 0.50 s, charge 2.62 m in 0.40 s. Camel: walk 2.12 m / 1.60 s,
  trot 4.63 / 0.80, canter 5.94 / 0.50, gallop and charge 9.89 / 0.50.
- **Tables.** `ox1_oxen_draught` (oxen01): 34 rows, one clip per slot (no alternatives), rows 0 and 2 the skeleton
  file; stand 1 (5, 6, 8, 9 replay it), idles 32-34, walk 42, 53 and 54 (CA's ox clips here are named
  ox_cathay_locomotion_idle_01 and oxen_run_02), charge 128, steps/turns 64-71, deaths 230, 231, 265, 266, defend 413,
  combat idles 482-483, attacks 505-507; no trot, no jumping attack. No rider table names it: it pulls the Sea Peoples'
  oxen chariot, which follows its team (there is no chariot01 animation table) as with draught horses.
  `camel01_warcamel` (camel01): 92 rows, one clip per slot, the horse's slot numbers (walk 42, trot 43, canter 53,
  gallop 54, charge 128 plays the gallop, idles 32-36, combat idles 482-486, attacks 505-512 named camel01_sync_atk_* /
  camel01_atk_*, deaths 230-260) plus copies of stand/idle/walk/trot/canter/gallop/steps in 1775-2000. It is the mount
  of `hu1_warcamel_spear_and_shield` and `hu1_warcamel_spear_and_bow` (humanoid01s): the camel riders and pack camels.
- **Pairing.** Over both camel rider tables, the rider and camel clips in paired slots (unit_rider.RIDER_SLOTS) have the
  same frame count and animroot travel in 28 of 30 pairs (within 1 mm); the two others are 1998 (a rider combat idle
  against the camel's stand) and a death. So camels pair with riders frame for frame as horses do, and an ox pulls its
  chariot as a draught horse: keeping CA's length and animroot per row is the rule for both.
- **Names lie for mounts.** By name, the ox's slot 53 clip reads as an idle (it is a 2.9 m/s cycle), the ox's run and
  the camel's attacks have no role word. So for oxen and camels a slot's role comes from its slot number (the game's
  action ids, the same as the horse's: 42 walk, 43 trot, 53 canter, 54 gallop, 128 charge, 505-512 attack ...), and
  a clip imported from CA's goes where CA's clip was.

## 3. What will be built (smallest change to round 8; horses unchanged byte for byte)
**Add-on (core/horse_clip.py, horse_anim_ui.py, one label in crew_clip.BODIES).** The horse code is made per mount
skeleton (horse01, oxen01, camel01, the rigs Add Pharaoh Horse / Ox / Camel Rig make):
- **Who moves** keeps its stored value HORSE; its label becomes "Horse, ox or camel (on its rig)".
- **Import CA Mount Clip** (the same operator; the button reads Import CA Horse / Ox / Camel Clip on that rig) reads
  CA's ox or camel clip onto the ox or camel rig, remembering CA's length and path as for horses.
- **Export Pharaoh Animation** with that choice writes an oxen01 / camel01 clip (every bone, every frame, 20 fps), CA's
  length and animroot kept, a changed frame range refused in plain words; clips.json says `"skeleton": "oxen01"` and
  carries the facts under `"mount"` (horses keep `"horse"`, so a horse folder reads exactly as before). Roles from the
  name with two mount words more (atk = attack, run = gallop).
- **Retarget Quadruped** maps onto the ox's and camel's own leg, spine, neck and tail bones (a chain table per skeleton).
**Editor (phar_scan/unit_horse_anim.py; small edits in editor.py, editor.html).** Everything keyed on the mount's
skeleton (unit_horse.MOUNTS): Horse clips becomes **Ox clips / Camel clips** for those units, the table `<key>_oxen` /
`<key>_camel` (the suffix of the round-8 model rows, so a unit with its own ox AND its own ox clips shares one mounts
row), clips under `animations/battle/<skeleton>/<key>/`, fitted with the skeleton's own bind pose
(new oxen01_bind.json, camel01_bind.json: numbers from the add-on's rig files, as horse01_bind.json). Camel riders'
tables are pointed at the camel's table as horse riders' are; the oxen chariot keeps CA's crew tables. Use my clips
fills by slot role (and a clip from CA's goes to CA's slots); Copy CA's mount for Blender copies one CA clip per role.
Refused in words as for horses (deaths, rows 0/2, more than 1.5 times faster or slower, wrong count, a clip of another
skeleton); a mount on a skeleton the tools don't know (not horse01/oxen01/camel01) is refused instead of oxen.

## 4. How it is checked
- **phar_scan/test_beastclips.py**: fakes (the oxen chariot and camel riders of test_beasts, the real animation tables,
  synthetic ox/camel clips on the real skeletons) for the page, Use my clips, the build (lengths and animroot per row,
  table/mount/land/rider table pointed, CA rows unchanged), refusals and Copy CA's mount; with TW_CA_REAL2, CA's real
  ox and camel clips fit to themselves exactly and the pairing facts above are re-measured. test_horse_anim.py keeps
  every horse check; its two oxen refusals become an unknown-skeleton refusal.
- **Kit check 47**: on Add Pharaoh Ox Rig and Camel Rig, a synthetic CA walk imports and exports unchanged, an edited
  neck keeps CA's length and animroot, a longer action and Foot on the ox rig are refused, clips.json says oxen01 /
  camel01, a quadruped retargets onto the camel; with CA_REAL_DIR, CA's own ox and camel clips round-trip. Kit check 41
  must pass unchanged.
- **In game (next PC check)**: an oxen chariot and camel riders with an edited walk/gallop/charge: oxen still pull in
  step with the chariot, riders stay seated in step.

## 5. Risks
The 1775-2000 camel slots are taken by name (CA plays the same clips there). Matched-combat camel attacks (sync_atk)
also pair with the victim; length and path are kept, so they should still line up. Not tried in game.

## Build notes (same builder, after the code)
- Built as designed. Horses are unchanged: every result of unit_horse_anim during test_horse_anim (tables, clips,
  rows, notes, refusals, Copy CA's horse; 71 calls hashed before and after) is identical except the two oxen cases,
  which now test a made-up dragon01 skeleton instead. Kit check 41 passes unchanged.
- Editor: `unit_horse_anim.py` takes the mount's skeleton everywhere (`slot_role`/`actions`/`autofill` get `skel`,
  `MOUNT_SLOT_ROLES`, `TITLES` for the ox's Jogging/Running, `_bind` per skeleton), `oxen01_bind.json` /
  `camel01_bind.json` (numbers from the add-on's rig files); `editor.py` passes the skeleton to Use my clips;
  `editor.html` writes Ox clips / Camel clips and the matching Blender steps (horse wording kept).
- Add-on: `core/horse_clip.py` (`MOUNT_SKELETONS`, `MOUNT_HOOVES`, `MOUNT_CHAINS`, `mount_of`, `is_mount_rig`, mount
  words in `role_of`; clips.json facts under `"mount"` for oxen01/camel01), `horse_anim_ui.py` (Import CA Mount Clip,
  the button in the animal's word), `crew_clip.BODIES` HORSE label "Horse, ox or camel (on its rig)". No `__init__.py`
  edit. Kit check 47. While running the whole kit, check 45 turned out to have lost its report line in the round 8
  merge (it ran but printed nothing); the line is restored.
- Tests: `phar_scan/test_beastclips.py` (50 checks; the 9 real-file ones skip without TW_CA_REAL2): on CA's real files
  all 31 ox and 65 camel clips are v7 / 20 fps / the bind files' bones, 54 camel rider pairs have equal length and path
  (deaths apart), CA's ox run (0.49 m start) and camel walk fit onto themselves exactly, and real builds keep every CA
  length and path.
