# Mounted generals wear the model, and the general's own campaign-map clips (round 8, builder "mountedgen")

Design, 8 Dec 2026, by a separate AI (Claude, builder "mountedgen"), written before the code. Builds on d8.md (P0),
general2.md (the general's own clips), d9.md (P0 map figure, P2 own map clips), realdata.md (where the general rides)
and cavalry.md (seated rider clips). Opt-in and additive: a spec without the new fields builds exactly as before.

## 1. The problem

"Who wears it: the general" refuses every general on a chariot or a horse ("only a general on foot can wear the own
model for now"), and so does "Animations for: the general". In Pharaoh that is every chariot general: 96 of CA's 1,666
generals' units. And on the campaign map the general wears the user's model (D9 P0) but still moves with CA's map clips.

## 2. What the tables say (measured on the Assembly Kit's tables; realdata read-outs)

- **Chariot generals: 96, all `phar_*`.** 56 men on 28 chariots (56 units), 72 on 36 (30), 48 on 16 (10, incl. the
  Hittite `phar_main_bodyguard_hitt_gen_chariot_bow_heavy_large`). Unit table `hu1_wm_chariot01_sword_and_bow` (48) or
  `hu1_wm_chariot01_spear` (48). Each has its own officers row: `officer_1` = the general
  (`phar_main_bodyguard_hero_<culture>_<who>_chariot_bowman | _spearman`, 94 distinct), `additional_personalities` =
  a crew group shared by several generals (`phar_*_bodyguard_hero_<culture>_chariot_bow | _spear`, 34 groups), no other
  officers. Real read-out of the Hittite general: 3 crew roles (bowman `ap_crewposition_2`, shieldbearer `_1`, whip
  `_0`) on each of 16 chariots, and the general as `officer_1`: he rides ONE chariot in a crewman's place (realdata).
  The general's battle personality is crew-shaped: `man_animations_table` a crew table, `rider_attachment_point` his
  place on the chariot, `battle_entity`, `variant` his look (what he holds: bow and quiver, or spear).
- **Crew tables** (CA's animpack): `hu1_wm_chariot01_{sword_and_bow, sword_and_bow2, spear, javelin, shield, whip}` on
  humanoid01s; legendary lords' `hu1s2_wm_chariot01_{spear, sword_and_bow}` on humanoid01s2 (a warning, as in D8).
  There is no separate "general's chariot" table: he plays a crewman's.
- **Horse generals: none in Pharaoh.** The 72 mounted lords are Troy's Amazon heroes (`troy_dlc1_*_horse_*`), one
  figure each: officers `A_blank_record`, the rider is the unit's own figure, rider tables `hu1_*_hr1_warhorse_*`.
  So two shapes are handled: a **rider officer** (officer_1 on a mounted unit: the same chain as a chariot general,
  his table a rider table; none in CA's data today, covered for patches and mods) and **the general is the unit**
  (no officer_1: the unit's own figure is him; unit_art already dresses him).
- **Campaign sets** (d9.md): `.bin` version 3; every status (`status_normal`, `status_battle`, stances) has idle and
  locomotion lists; an entry is (clip, type = the status name, .anm.meta, .snd.meta, blend, ...); a locomotion entry
  adds model scale (1.0) and two distances. CA's map runs are 0.9-1.0 s clips (`cam_*_run_01`).

## 3. What gets built

**Gap 1, new `phar_scan/general_mounted.py`** (called once in editor.py before `hero_creator.apply`):
- `kind(gdb, unit)`: foot / chariot / rider / own_figure, from the copied unit's land_units row.
- `apply()` for a chariot or rider general whose wearer is the general (or both): the officer chain copied under the
  unit's key, as D8 P0 does on foot, but crew-shaped: `land_units_officers <key>` (officer_1 -> `<key>_general`,
  **the crew group kept as CA's**, so the crew keep their looks), `battle_personalities <key>_general` (CA's row: his
  crew table, his attach point, his entity; variant -> his own), `variants <key>_general` + its model definition made
  **from his CA look** (unit_chariot's crew way: he keeps the bow and quiver, or the spear, he holds; CA's general
  scale). "The general": the unit's own look goes back to CA's; "both" on a chariot: a warning that the crew keep CA's
  looks (dressing a general's crew is still for later). The notes say where he rides ("in the archer's place,
  ap_crewposition_2, on one of the 16 chariots"). The chariot, the horses and their animations stay CA's.
  own_figure: nothing to copy; a note that he is the unit's own figure and the horse stays CA's.
- `hero_creator.apply` keeps its refusal only when general_mounted did not make the general (3 lines).
- **His clips** (`general_anim`): `_chain` lets general_mounted copy the chain for chariot and rider generals;
  his actions are filled by role on his own table: a crew table with `unit_crew_anim.autofill` (stand, idles, his four
  shooting directions or spear thrusts, each turned to CA's way), a rider table with `unit_anim.autofill` (which seats
  them on CA's rider clips via unit_rider). own_figure: his clips are the unit's table (as the one-figure hero).
  The editor's `/api/anim/general` answers for them too.
- One hero figure (D8 P2) stays foot only.

**Gap 2 (D9 P2), new `phar_scan/campaign_clips.py`** (called once in editor.py after the map figure):
- Spec: `"art": {..., "campaign_figure": true, "campaign_clips": "<folder the add-on wrote>"}`; no folder = CA's clips.
- For every art set copy the map figure made for the unit (the shared `ArtSetCopies`), each CA map set its looks name
  is copied once as `<CA set>_<key>` (`.bin` read and written with unit_campaign_figure's reader/writer; skeleton
  checked) and the copied looks' `land_animation` points at it (bare name or path, as CA's value). In the copy, every
  status's **idle** entries become the user's stand clips, **locomotion** entries named walk / run (by CA's clip name;
  otherwise the longest distance is the run) become the user's walk / run. Walk and run play at CA's map pace (the
  A1 rule: retimed so the root travels at CA's clip's speed) and the entry's distances follow the clip; CA's timing
  files are retimed to the clip. Docks, poses, persistent metadata, porthole, selection, actions and transitions stay
  CA's. Clips go to `animations/battle/humanoid01s/<key>/campaign/cam_<key>_<clip>.anim`.
- A ticked unit whose general rides on the map (chariot/horse) or whose clips have no stand/walk/run gets a warning.

**Page** (small, in the existing style): the "Who wears it" hint loses "can't wear it yet" and says where a chariot
general rides; under "Also on the campaign map" one optional field **Map clips folder** with the hint "your stand,
walk and run clips (Unit Bridge export folder); empty: CA's map animations".

## 4. Checks

`phar_scan/test_mountedgen.py`, pure Python with fakes shaped like the real rows (the Hittite general: 48 men, 16
chariots, bowman ap2 / shieldbearer ap1 / whip ap0, general as officer_1; an Egyptian 56/28 bow general; a Troy-style
one-figure horse general; a rider officer): rows made, CA's rows untouched, crew group kept, his look from his CA look
(bow kept), scale, seat note, refusals and warnings, older specs unchanged; his clips on a crew table (turned shots)
and a rider table (seated); the map set copy: idle/walk/run swapped, pace, distances, metas retimed, docks kept,
`.bin` read back, land_animation re-pointed, no-op without the folder. Plus every `phar_scan/test_*.py` and a node
syntax check of editor.html. No add-on change, so no kit check 44.

## 5. Risks / what the PC must show

Untested in game. (1) The real general personality's attach point and table (read-out: does he take the bowman's
place?). (2) Whether the game draws the officer on his own chariot with his own variant (CA does it for its own look).
(3) What the locomotion distances mean (scaled with the clip so speed per second stays CA's either way). (4) Whether
`land_animation` holds a bare set name (the build note says which).

## 6. Build notes (round 8): what CA's real files changed

Built as above (`phar_scan/general_mounted.py`, `phar_scan/campaign_clips.py`, small hooks in hero_creator.apply,
general_anim, unit_chariot.apply's crew warning, editor.py and editor.html; `phar_scan/test_mountedgen.py`, 80 checks).
Then checked against the real files the coordinator copied from the user's game (`/home/claude/ca_real2`, never
committed; the real-file checks skip without it):
- **The game's campaign sets are version 4, not 3.** All 47 `.bin` files; version 4 adds two lists after every
  status's locomotion: the start (idle to run) and stop (run to idle) clips, entry (clip, type, metas, blend, f32,
  f32, f32, i32), filled only in 12 legendary lords' sets. `unit_campaign_figure.read_cam_bin`/`write_cam_bin` now
  read and write both versions; all 47 files round-trip byte for byte. (D9 P0's map-set note would have said
  "version 4, this editor knows version 3" on the PC for every set.)
- **Real set shape:** type is `global` in every entry; 14 statuses in the generic warlord's set (normal, battle,
  deploy, 11 stances); exactly **one locomotion entry, a run, in status_normal** in every general's set, distances
  5.0 / 0.0; stances carry their own combat idles; status_normal idles: stand 1.0 + idles 0.1 / 0.1 / 0.05. So P2
  now: idles change only in status_normal and statuses with the same idles (stances keep their poses); the user's
  plain stand takes CA's main stand, idle-named stands the occasional idles; the run takes the user's run (his walk if
  he has no run; a note says the general has no walk on the map); **CA's distances are kept** (the first version set
  them from the clip; every CA general uses 5.0). Clips held in place as before (CA's map clips travel 0.0 m).
- **Legendary lords' map sets are on humanoid01s2** (`cam_hu1s_amen_*` etc.; 25 sets on humanoid01s2, 7 on
  humanoid01s, 11 humanoid01), not humanoid01s as d9.md guessed; P0 warns and P2 leaves them CA's.
- **Chariot generals' looks** (192: bowman/spearman, `_alt`, `_elder`): all hold their weapon at an attach point
  (bow at be_prop_3 + arrow at be_prop_4, or `troy_spear_handed_chariot` at be_prop_0), with tagged bodies and crowns.
  The general's copy made from the real Hittite look keeps both bows (default and regalia) and the arrow, puts the
  user's model in the body slot and empties helmet/armour/boots. The note names his weapon from his crew table
  (the spear's file name reads "chariot").
- The complete animation tables have no general-only chariot table: generals play `hu1_wm_chariot01_sword_and_bow`
  / `_spear` (legendary lords `hu1s2_wm_chariot01_*`), as built.
