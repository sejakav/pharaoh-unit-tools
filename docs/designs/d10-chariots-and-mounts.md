# D10 Chariots and mounts: horses, chariot crews and rider timing (design and measurements)

Builder d10 (a separate AI, Claude), 8 Dec 2026. Design and measurement only: no feature code. Throwaway scripts were
in /tmp/d10 (not in the repository). Sources: the Assembly Kit db (land_units, main_units, battle_entities,
battle_skeletons, battle_animations_table, land_units_officers, unit_variants, variants), CA's animation tables
(animation_tables.animpack, 178 tables), the 19 rider clips and 565 rider timing files in ca_samples, the pack index
(417,407 file names), schema_ph_dyn.ron and AssetEditor's rider tool (Editors/RiderAnimationEditor).

## 1. The problem
The tools make foot soldiers. A layperson who wants "my own chariot archers" or "my own horsemen" meets three new
things: a second body (the horse, on its own skeleton), a vehicle (the chariot, a model with its own skeleton and its
own crew slots), and timing between two bodies (a rider has to move with the horse step for step). Get any of these
wrong and the crew floats beside the chariot, or the rider slides off the saddle.

## 2. What was measured
**How the units are built (land_units, 140 Pharaoh chariot units, 12 Pharaoh cavalry units).**
- Chariot, e.g. `phar_main_nat_low_egyptian_chariots`: category war_machine, class chariot_mis; `engine`
  phar_main_egy_seneny_light_chariots (battlefield_engines), `num_engines` 28, `mount` phar_gen_egy_horse_medium with
  `num_mounts` 2 (horses per chariot), `articulated_record` phar_chariot_medium, `man_entity` phar_charioteer,
  `man_animation` hu1_wm_chariot01_sword_and_bow2. main_units.num_men 56 = 2 crew per chariot. Across Pharaoh:
  121 units have 2 crew per chariot, 18 have 3, 1 has 4; all have 2 horses.
- The crew are not the unit's unit_variants model. That row points at a stand-in (here
  phar_main_nat_low_lower_egyptian_militia). Each crew role has its own variant (`<unit>_bow`, `<unit>_whip`; 61
  `_whip` variants), and no Assembly Kit table we have references them. The schema shows where they go:
  **battle_personalities** (key, man_animations_table, variant, battle_entity, **rider_attachment_point**, ...),
  reached through land_units_officers.additional_personalities (= the unit key for every chariot) and
  land_units_additional_personalities_groups_junctions. So each crew member is a "personality" with its own
  animation table, its own look and a named attach bone on the chariot. battlefield_engines (model, variant,
  battle_entity, rider_attachment_point, draught_attachment_point, destroyed/destruct model and anim) and mounts
  (animation, entity, variant) are built the same way. These tables are in data.pack but not in the Assembly Kit
  extract here, so their rows still have to be read (step M0 below).
- Cavalry, e.g. `phar_map_fac_ash_assur_horsemen`: `mount` phar_map_horse_medium_meso, `num_mounts` 60, `man_animation`
  hu1_centa_hr1_warhorse_lance_sword_shield, no engine. Here the rider IS the unit_variants model.
- battle_entities: the chariot, its horses and its "articulation" are separate entities (phar_chariot_medium:
  run 10.3, charge 12.8 m/s, radius 1.7; phar_chariot_horse_medium; phar_chariot_medium_articulation: radius 2.5,
  mass 150). The crew is phar_charioteer (type man). The editor already warns that a mounted unit's speed belongs to
  the mount (unit_creator.py:206).

**Skeletons.** battle_skeletons:
- **humanoid01 / humanoid01s**: crew and riders. They have the same nodes; the add-on's built-in rig is humanoid01s
  (75 bones).
- **horse01**: category mount, quadruped, footsteps on 4 toes, filter "wing_, barding_, tail_". Its file
  is 7,157 bytes against 4,868 for humanoid01's 72 bones, so roughly 100 bones (estimated from size).
- **chariot01**: category engine, locomotion wheeled; nodes root, wheel_left_, wheel_right_ and articulation node
  pivot_0. Its file is 492 bytes, so about 5 bones.
- Each chariot model also carries its own skeleton, e.g. warmachines/chariot/phar_chariots_base/tech/phar_chariots_base_01.anim
  (2,593 bytes, roughly 30 bones, which must include the crew and horse attach bones).
- Other skeletons the game has but Pharaoh's chariots don't use: oxen01 (the sea-peoples oxen chariot), camel01 and
  tombchariot01.

**Animation tables (animpack .bin has a `mount` column).**
- Horse tables are on horse01: hr1_warhorse (78 slots: stand, walk, trot, canter, gallop, charge, turns, deaths,
  attacks, jumping attack) and **hr1_warhorse_draught** (47 slots, for chariot horses: no trot, one draught attack).
- Rider tables are on humanoid01s with mount = hr1_warhorse: 10 tables, stacked from hu1_empire_base +
  sword_and_shield + hu1_empire_rider_base + the weapon fragment. About 470 rows, of which about 65 are rider slots;
  the rest is the on-foot set.
- Chariot crew tables are on humanoid01s with **no mount**: hu1_wm_chariot01_{whip, sword_and_bow, sword_and_bow2,
  spear, javelin, shield}, each about 165 rows. The crew-specific slots are:
  - all: 1 stand, 32-36 idles (from rider/chariot01/...).
  - bow and javelin: fire in 4 directions at 2311/2314/2317/2320.
  - spear: attacks at 565-568.
  - shield: shield-up at 1598/1604-1606.
  - The rest (walk, run, deaths, knock-downs, falls) are ordinary foot clips.
- All rows name skeleton humanoid01, which is what our tools already write.

**Two ways of riding (measured on CA's clips; AssetEditor's RiderAttachmentConverter names them).**
| clip | animroot | hips height | travel | verdict |
|---|---|---|---|---|
| hu1_wm_chariot01_bow2_stand_01 (5.20 s) | origin, every frame | 0.91 m (same as a foot stand) | 0 | **attached**: glued to a chariot bone |
| hu1_hr1_sps_rider1_walk_01 (1.30 s) | starts 0.59 m forward, moves | 1.64-1.68 m (saddle) | 1.71 m | **synchronized** with the horse |
| rider trot / canter / gallop (0.8 / 0.7 / 0.7 s) | moves | 1.49-1.72 m | 2.53 / 3.62 / 6.70 m | synchronized |
| hu1_hr1_lancer_rider1_charge_01 (0.70 s) | moves | 1.50-1.65 m | 6.70 m (9.6 m/s) | synchronized |

So a chariot crewman is a foot soldier standing still on a moving floor. A rider carries the horse's own path and
length in his clip.

**Rider and horse slots pair up.** Rider/horse:
- walk 2001/42, trot 2002/43, canter 2007/53, gallop 2008/54, charge 2015/128
- combat idles 2112-2116/482-486, attacks 2127-2131/505-511, jumping attack 2152/530
- stand deaths 2190-2193/230-233, walk/canter/gallop deaths 2210/250, 2215/255, 2220/260

Alternatives pair in row order: the "sandstorm" walk is the 2nd row in both 42 and 2001.

**Timing tags.** Same families as foot clips; the only tag found in rider files but never in 17,470 foot timing
files is BLEND_OVERRIDE.
- Chariot bow fire: FIRE_POS at 1.617 / 1.728 / 1.813 / 1.590 s for directions 1-4, identical across 9 CA variants.
  WEAPON_ON 0.37-1.60 s. ANIMATED_PROP (the bow string).
- Chariot javelin fire: 1.57-1.83 s.
- Chariot spear: IMPACT_POS 0.61-1.37 s, landing 1.8-2.9 m out to the side or back, off the chariot.
- Horse-archer fire: fwd 2.347 s, bwd 2.289 s, left 1.45 s, right 1.69 s.
- Lance attacks: impact about 0.65 s at 2.3-2.9 m ahead; the jumping attack at 8.05 m.

**Chariot model parts (pack index, chariot.pack, 41 chariot folders, 22 Pharaoh).** Each has:
- <name>.rigid_model_v2 (phar_main_egyptian_chariot_01: 883 KB)
- _destroyed.rigid_model_v2, plus _destruct.rigid_model_v2 with _destruct.anim (the break-up)
- tech/<name>.anim + .bone_inv_trans_mats (its skeleton)
- 3 materials (part1-3 "weighted2"), textures (diffuse/normal/specular, props, feathers), sometimes a .wsmodel

Horses are variantmodels/horse01/<armour or coat>/*.rigid_model_v2 (48 models); each mount names a variant such as
phar_gen_egy_horse_medium.

## 3. What a custom chariot or cavalry unit needs, and what the tools can reuse
| part | reuse | new work |
|---|---|---|
| crew / rider look | the add-on's parts pipeline on humanoid01s, unchanged | editor writes the crew's battle_personalities rows (or the cavalry unit_variants row) |
| crew clips (stand, idles, fire, spear) | B1/B2 own clips, D6 fire retiming (same FIRE_POS/WEAPON_ON/ANIMATED_PROP) | an "attached" export: animroot pinned to origin, no travel |
| rider clips | retargeting, timing retime | "synchronized" export: take animroot path and length from the CA rider clip being replaced; keep hips in the saddle |
| horse, chariot, horse clips | keep CA's | horse01 rig profile, quadruped clips, chariot model with tech skeleton (later, if ever) |

## 4. Phased plan
- **M0, measure (S, editor, read-only).** For a CA unit with an engine or mount, the editor reads battlefield_engines,
  mounts, battle_personalities and the personality groups from the packs and shows the crew. It is the first piece
  built because the rows behind several later steps are only known by schema.
- **P0, reskin the crew or rider (M).** Copy a CA chariot or cavalry unit; give each crew role (or the rider) the user's
  parts. For chariots: new variants plus copies of the unit's personality rows pointing at them, with a new group
  key. Chariot, horses, tables and clips stay CA's. Unit size: keep num_men = crew x num_engines (2 or 3).
- **P1, crew clips (M).** Own stand/idle/fire clips for the fighting crewman's table. The add-on exports them
  "attached": animroot at origin, feet at 0, travel 0. They are retimed like D6. The driver keeps CA's whip table.
- **P2, rider clips (M-L).** Own rider clips. The animroot track and length come from the CA rider clip of the same
  slot (which already matches CA's horse clip). The body comes from the user's clip, hips held at saddle height.
  Alternatives keep CA's count and order per paired slot.
- **P3, later.**
  - Horse looks: a horse01 rig profile; armour parts on CA horses.
  - Custom horse clips: no Mixamo source for quadrupeds.
  - A custom chariot body: tech skeleton with attach bones, destroyed/destruct models and break-up clip.
  - Each needs its own design.

## 5. What a layperson sees
- **Editor, M0/P0.** Pick a CA chariot unit to copy. Its page shows:
  - "Crew per chariot: driver (whip), archer (bow)". Each role has a "Look: CA's / my parts folder" picker.
  - "Chariot and horses: CA's".
  - For cavalry: "Rider: my parts", "Horse: CA's".
- **Add-on, P1/P2.** One new choice on the clip set: "Foot soldier / Chariot crew (stands on the chariot) / Rider
  (sits on a horse)". The add-on pins or syncs the root by itself. The preview shows the crewman on a flat box at
  CA's platform height, or the rider over a saddle marker.

## 6. How each part is checked
- **M0:** editor test with fakes. A chariot unit lists 2 roles with their tables (whip, bow) and variants. An unknown
  table layout reports, not crashes.
- **P0:**
  - Fakes: new personality/variant rows; no CA row changed.
  - num_men check: it is an error if num_men isn't crew x num_engines.
  - In game: the crew stand on the CA chariot wearing the user's parts; the chariot drives and shoots.
- **P1:**
  - Kit check, "attached clip": animroot at (0,0,0) with identity rotation on every frame, travel under 1 cm, hips
    0.8-1.0 m like CA's 0.91 m.
  - FIRE_POS retimed to the user's release.
  - In game: arrows leave at the release, from the platform.
- **P2:**
  - Kit check, "synchronized clip": length equals the CA rider clip's; the animroot track matches CA's within 1 cm
    on every frame; hips stay within 0.1 m of CA's saddle height.
  - In game: the rider stays seated at walk, trot, canter, gallop and charge, and on deaths.

## 7. Risks and unknowns (need an in-game test)
1. **Where the crew look comes from.** The schema and naming say battle_personalities; whether a mod's new personality
   rows and group are honoured, or the game ties them to CA's keys, is untested (P0's first test).
2. **Attach bones.** The attach bone names live in battle_personalities / battlefield_engines rows and the
   chariot's tech skeleton. Neither has been read yet (M0).
3. **Rider pairing.** It is inferred from names and row order. If the game pairs by something else, a rider clip
   set must keep CA's alternative count and order exactly (P2's design already does).
4. **Our clips:**
   - It is untested whether an attached crew clip with a small root drift is tolerated, or clamped by the game.
   - It is untested whether the game fixes the rider's height from the clip (measured: yes, hips are in the clip)
     or from mounts / variants mount_scale (all 1 for the units checked).
5. **Horse timing.** CA's horse clips weren't in the local samples. Horse lengths are taken to equal the paired
   rider clips (as AssetEditor's tool assumes). This should be confirmed by reading hr1_walk_01 etc. on the user's PC.
6. **Animation tables.** Chariot crew tables have no mount column, so the editor's Tables.sources already offers them
   (it skips only mounted tables). Rider tables are skipped today and would need that rule relaxed for P2. Side note: this means a foot unit can
   today be offered a chariot crewman's stand or idle as a source (same skeleton, no mount); harmless but odd, and
   worth filtering out (tables named *_wm_chariot01_*).

## Build notes, round 4 (M0 and P0)

Builder "chariot" (a separate AI, Claude), 8 Dec 2026. The user decided chariots before cavalry, and that the editor
may read battle_personalities, battlefield_engines, mounts and the personality-group junctions from data.pack.

**What more was measured (Assembly Kit land_units, land_units_officers, variants, unit_variants).** Of the 44
regular Pharaoh chariot units, 28 have an officers row of their own key whose additional_personalities is also their
own key; 16 share another unit's officers row (Troy leftovers and the armoured Canaanite/Anatolian pairs). The crew
variants are named `<officers key>_<role>`, with roles whip, driver, bow, archer, spearman, shield, javelin,
javelinman, swordsman. 3-crew units have 3 role variants (archer + shield + whip...). The oxen chariot has 4 crew per
chariot but only 2 role variants (whip, swordsman), and its unit_variants row wears `<key>_swordsman`. So the working
reading is: the crew are the group's personalities, one figure each, and any crew left over are the unit's own figure
(unit_variants look, land_units.man_animation). The 96 generals on chariots add the general himself as officer_1.
The group key has no table of its own in Pharaoh's schema (only the junctions), so a new group is just new junction rows.

**M0, read-only (new module phar_scan/unit_chariot.py, `describe`).** For a copied unit with an engine or a mount the
editor reads land_units -> battlefield_engines (chariot model, look, attach points), mounts (horse table, look) x
num_mounts, land_units_officers -> additional_personalities -> the junctions -> battle_personalities (one row per crew
role: animation table and its skeleton, look, figure, attach bone) -> variants -> the look's model list (which slots it
fills, what it holds). Crew per chariot = num_men / num_engines. A new section "Chariot and crew" on the unit page shows
it in plain words ("Driver (whip): CA's hu1_wm_chariot01_whip animations, looks like ..."). Anything missing or a
table that can't be read is said in the section, never a crash. Cavalry is shown too (rider, horse), read-only.

**P0, the crew wear the user's model.** Spec field `crew`: {CA personality key: "unit" | {art folder settings}}; a role
not named keeps CA's look. "unit" = the model of section 7; an art dict = that role's own folder (the same folder,
mode, skin and library picker as section 7). Ticking section 7 on a chariot unit sets every crew role to "unit" (as a
general's page sets "the general"). The build, after unit_art.build, all under the unit's own key:
- per changed role: a variants row `<key>_<role>` (copy of the role's CA variants row: its scale; the user's far-away
  stand-in as in section 7) and `<key>_<role>.variantmeshdefinition` made from the ROLE's CA definition (so the archer
  keeps his bow and quiver, the driver his whip) with the user's models put in. "unit" roles reuse section 7's model
  and texture files (no copies); a role folder is built by unit_art.build itself under `<key>_<role>` with the role's
  CA look as template (one optional field in unit_art, `variant_from`).
- battle_personalities `<key>_<role>`: copy of CA's role row, variant -> `<key>_<role>` (animations, figure, attach
  bone unchanged). Roles keeping CA's look stay CA's personality, referenced by the new group.
- land_units_additional_personalities_groups_junctions: the group's rows under group `<key>`, in CA's order.
- land_units_officers `<key>`: copy of the copied unit's officers row, additional_personalities -> `<key>`; the unit's
  land_units.officers -> `<key>`.
Unit size: for every copied chariot unit, Men must be a multiple of the crew per chariot; the number of chariots
(land_units.num_engines) follows Men (a note says so); Men and chariots both typed and not matching is refused.
Refused plainly: crew looks on a general's chariot (later), an own model on a horseman unit (cavalry comes after
chariots), any own chariot or horse body (not offered). Chariot, horses, animation tables and clips stay CA's.

**Checks.** phar_scan/test_chariot.py with a fake database shaped like the measured rows (2-crew bow chariot, 3-crew,
oxen 4-crew/2-role, shared officers row, cavalry, general, unreadable table). In game (first build on the PC): see
the hand-back report; the main unknown stays risk 1 above, whether the game honours a mod's own group and personality
copies.

## Build notes, round 5 (P1: the crew's own animations)

Builder "chariot2" (a separate AI, Claude), 8 Dec 2026. Design addendum written before building.

**What more was measured (CA's animation tables and the samples in ca_samples).**
- A crew table's own slots are exactly the rows whose clip lives under `rider/chariot01/` (the rest are the foot
  set). Whip: stand 1, idles 32-35. Bow (sword_and_bow, sword_and_bow2, artemis): 1, 32-36, fire 2311/2314/2317/2320.
  Javelin: 1, 32-34, fire 2311-2320. Spear: 1, 32-34, attacks 565-568. Shield: 1, 32-36, shield up 1598, 1604-1606.
- The four fire slots are four directions. FIRE_POS bearing from the root (0 = forward, + = the soldier's right):
  bow 12 / -54 / 86 / -163 degrees (2311 / 2314 / 2317 / 2320, the same in all three bow tables), javelin 1 / -71 /
  81 / -167. The spear attacks land at 37 / 28 / -176 / -79 degrees, 1.8-2.9 m out. So one forward-shooting clip of
  the user's cannot simply go into all four: it has to be turned to each direction.
- CA's crew stand clips (bow2_stand_01, bow_sandstorm_stand_01): animroot at the origin with identity rotation in all
  105 frames, hips ('root' bone) 0.905-0.918 m. The crew's fire and attack body clips are not in the samples (only
  their timing files and the bow-string prop clips under bow/attacks/bow/, skeleton p_longbow01_hu1); tests fake them.
- Row skeletons: the bow and shield tables' rows say humanoid01, the spear and javelin tables' rows humanoid01s. CA
  itself plays humanoid01 clips from humanoid01s rows (11 of the sample rows) and the reverse (1), so a humanoid01 clip
  of ours is accepted in either.

**Add-on: "Who moves: Foot soldier / Chariot crew (stands on the chariot)".** One choice in the Start Here panel and
in panel 2 (scene setting `clip_body`, default Foot soldier, so nothing changes for existing users). With Chariot crew,
every Pharaoh .anim export (Export Pharaoh Animation, Batch Retarget, Make Animations from Folder) pins the clip
(new core/crew_clip.py, called once at the top of anim_export.export_action): the root's frame-0 facing and its
height are put into the bones hung on animroot, the root's travel and later turning are dropped, and animroot is left
at the origin with no rotation in every frame. The body's pose is otherwise untouched (hips stay where the rig has
them, 0.9-1.0 m for the built-in rig). Attacks get no _jump copy and nothing to "return". The bow's fire clip keeps the
release marker / guess (core/missile.py) as before. clips.json marks each clip `"attached": true` with the travel and
turn removed; the Make Animations summary says so and points at the editor's Chariot and crew section.

**Editor: each crew role can get its own animation table (opt-in).** In "Chariot and crew", under each role:
"Animations: CA's / your clips". With your clips: a clips folder (or a clip set from the library) and "Use my clips",
which fills only that role's crew slots (new module phar_scan/unit_crew_anim.py):
- stand clips -> stand (1); stand clips named idle -> the idles; named shield/block/guard -> shield up (shield bearer);
- fire clips -> the four fire directions, each turned (about the up axis, the whole body) from the clip's own shot line
  (clips.json checks.missile.shot.deg, else forward) to CA's FIRE_POS bearing of that slot; the timing is then fitted
  on the release exactly as for foot archers (D6: FIRE_POS at your bow hand, WEAPON_ON, docks, the bow string clip);
- attack clips -> the spear attacks 565-568, turned to CA's blow bearing; the blow moved to your impact (D3);
- everything else (deaths, falls, the foot set) stays CA's. Clips that travel are left out with a line; clips not made
  as chariot crew get a line suggesting the Blender setting.
The slot spec is section 10's ({own, mode}) plus `turn` {clip file: degrees}; unit_anim._own_rows turns the clip with a
new unit_anim.turned() before its timing is fitted. Spec field `crew_anim`: {CA personality key: {clips, slots}}.
The build: unit_chariot.apply copies the role's battle_personalities row under `<key>_<role>` (as P0 does for a look;
look and animations can be chosen separately) with man_animations_table -> `<key>_<role>`, the group and officers rows
as in P0; unit_crew_anim.build then makes table `<key>_<role>` from the role's CA table with unit_anim.build (same
code path as foot units), and it goes into the mod's animpack with the unit's own table if any. CA's tables and
rows are not changed. A general's chariot is still refused.

**Checks.** Kit check 32 "chariot crew clip": a Mixamo walk exported as Chariot crew has animroot at the origin with
identity rotation in every frame, under 1 cm of travel, hips 0.8-1.0 m; the same clip as Foot soldier still travels;
clips.json says attached. phar_scan/test_chariot_anim.py (fakes over ca_samples): crew slots per table, the four turned
fire copies (FIRE_POS within reach of CA's bearing, release fitted, bow string prop clip warped), spear attacks turned,
personality and table rows, refusals, CA rows unchanged, older specs unchanged. In game: the archer stands on the
chariot (no sliding off), shoots in all four directions with the arrow leaving the bow at the release; the driver
still whips with CA's clips.

## Measured on CA's own rows and files (round 7, builder "realdata", a separate AI)
From the editor's read-out of 10 chariot units on the user's PC (8 Dec 2026, real data.pack) and six chariots and six
horse looks copied for Blender. Details: chariotbody.md and horse.md ("Measured on CA's own files").
- **Crews.** engine_type Generic_No_Crew_Rotate everywhere; battle_entity phar_chariot_light/medium/heavy; crew roles
  are type autonomous_rider at ap_crewposition_0 (always the whip/driver), _1, _2 (and _3 on the oxen chariot).
  Role names seen: bow, whip, spearman, javelin, archer, shield, bowman, shieldbearer, bowman_1/bowman_2,
  swordsman1..3, and CA's own typo 'wip' (Mycenaean driver) with 'spearmen'. All now read in plain words
  (Archer 1/2, Swordsman 1..3, Driver).
- **The oxen chariot has 4 real roles**, not 2 roles + 2 of the unit's own figure (the round 4 guess): the whip and
  three swordsmen, and the swordsmen use the FOOT table hu1_basic_sword_and_shield (dirk and shield). So crew tables
  are not always hu1_wm_chariot01_*. The crew clips (P1) now handle a foot-table crewman: his own actions are its stand,
  standing and combat idles and standing attacks (in CA's sample tables: 1, 32-41, 482-496, 505-514); walking,
  running and charging stay CA's. Before, Use my clips said he had "no chariot crew actions".
- **The general's chariot.** The Hittite general's unit has 48 men on 16 chariots (3 each), 3 crew roles (bowman
  ap2, shieldbearer ap1, whip ap0) and the general as officer_1. The read-out counted the general on every chariot and
  warned "3 crew roles and a general, more than the 3 men on each chariot": false. The general rides one chariot, in a
  crewman's place (the read-out names whose, by his attach point); the per-chariot count is the roles. Untested in
  game which crewman he replaces when the attach points don't say.
- **Horses.** 2 per chariot on hr1_warhorse_draught; the oxen on ox1_oxen_draught (oxen01, still refused for your own
  model). Chariot horse stand-ins troy_gen_horse_imposter_light/_dark; the cavalry swap (man imposter on the horse,
  horse imposter on the rider) confirmed as CA has it.
- **Chariot body rows.** One model row (range 0) per engine, the model holding 4 LODs; wreck <model>_destroyed,
  break-up <model>_destruct; articulated records phar_chariot_light/medium/heavy and phar_sea_chariot_oxen;
  crew_attach (rider_attachment_point) empty and horse_attach ap_draughtposition on the engine row.
Tests: phar_scan/test_realdata.py (33 checks, fakes shaped as these rows), kit check 40.
