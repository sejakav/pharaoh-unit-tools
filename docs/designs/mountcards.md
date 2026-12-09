# Unit cards for horsemen, camel riders and chariots that show the mount

Builder "mountcards" (a separate AI, Claude), round 10, 8-9 Dec 2026. Written before the code. Untested in game.

## 1. The problem
A layperson copies a horsemen, camel or chariot unit, gives it a model and lets the editor render its unit card. Today
the card shows one man standing on the ground in CA's sword-and-shield stand: no horse, no camel, no chariot
(`unit_card_render.stand_clip` skips a rider's own stand because it "sits on a horse the card doesn't draw";
phar_scan/README.md says so). In the game's recruitment bar that card looks like an infantry unit.

## 2. What exists (built on, not beside)
- `unit_card_render.plan()` gathers the unit's look (unit_variants -> variant mesh definition -> models, textures),
  its skeleton and stand clip into a job; `render()` runs Blender on `card_render_blender.py`, which poses on the CPU,
  lights and frames like CA's foot cards (`icons_big` 544x1112, `icons_medium` 244x520, `icons` 136x280). Cards are
  cached by a hash of the job, its files and the Blender script.
- The editor already reads everything a mounted card needs: `unit_horse.mount_chain` (land_units.mount -> mounts ->
  variants -> definition, and the mount's table and skeleton), `unit_chariot.crew_chain` (officers -> crew group ->
  battle_personalities: each role's look, table and `rider_attachment_point`), `unit_chariot_body.body_of`
  (battlefield_engines -> warscape_animated(_lod) -> chariot model and its tech skeleton with `ap_crewposition_N` and
  `ap_draughtposition_N`). The user's own horse/camel/ox (`unit_horse.apply`: mounts and variants `<key>_horse` in the
  unit's rows), own chariot body (`unit_chariot_body.apply`: engine copy whose model is the user's), own crew looks
  (`unit_chariot.apply`: personalities `<key>_<role>`) and own horse clips (`unit_horse_anim`: table in
  `unit_anim.GENERATED`) all land in the unit's rows and files before the card is rendered.

## 3. Measured (CA's real files in ca_real2, first frame of each stand clip, game axes, y up)
- Rider (`hu1_hr1_sps_rider1_stand_01`, rider table slot 1) and horse (`hr1_stand_01`, hr1_warhorse slot 1) both start
  at the entity origin: horse animroot (0,0,0), its root 1.36 m up at z 0, head 1.90 m up at z +1.49; the rider's
  animroot is 0.58 m ahead, hips 1.64 m up, head 2.25 m up. So drawing both clips at the same origin seats the rider.
- Camel rider (`hu1s_camel_rider_stand`) on `camel01_stand`: rider hips 2.19 m up at z 0.17, head 2.82 m; camel root
  1.78 m, head 2.05 m at z +1.85.
- Chariots (all 34 tech skeletons in ca_real2, `tombchariot01`): the bind pose is the chariot at rest (root 0.5 m up);
  the animroot is turned 180 degrees (the chariot faces -z); `ap_draughtposition_0/1` at (+-0.77, 0.09, -3.59)
  (oxen -4.2), turned the same way, are where each horse's (ox's) animroot goes; `ap_crewposition_0` (driver) about
  -1.4 m, `_1` -0.62 m, `_2` -0.2 m (turned to face forwards; `_2`/`_3` on some chariots look sideways or back).
  The crew stand clips (`hu1_wm_chariot01_*_stand_01`, on humanoid01s) have the animroot at 0 and the feet on it.
  The chariot's own stand clip (`wm_tomb_chariot01` table) is not needed: the bind pose stands.
- CA's own cards of these units were NOT available here (only the Royal Khopesh Guards' card is extracted). The framing
  below is a first choice checked on renders; the exact files to compare against are listed in the report and in 6.

## 4. The design
**Editor, new module `phar_scan/unit_card_mount.py`** (one marked hook in `unit_card_render.plan()`, one in `render()`):
- `plan(..., mount=True)` only from `render()` (the unit card). Copy parts for Blender, portraits and clip previews call
  plan() as before and get exactly what they got.
- Rider (land_units.mount, no engine): the rider is the unit's own look in its table's **seated** stand (slot 1, now
  accepted); the mount is the mounts row's look (the user's `<key>_horse`/`_camel` when the unit has one) in its
  table's stand (`unit_anim.GENERATED` first, so the user's own horse clips pose it). Both at the origin.
- Chariot (land_units.engine): the chariot model on its tech skeleton (the user's body when the unit has one), turned to
  face forwards; each horse (or ox) at `ap_draughtposition_<i>` in its stand; one man per crew role at his
  `rider_attachment_point` in his table's stand, wearing the role's look (the user's model when section 7 or the role's
  own folder dresses it). A unit without a crew group puts its own figure at the crew positions.
- The job becomes a list of **groups** (models + skeletons + pose + where it is placed: none, or a bone of an earlier
  group); `render()` sends it to a new Blender script `card_mount_blender.py`, which reuses card_render_blender's
  posing, materials, lights and resampling. `card_render_blender.py` is not changed, so every foot card keeps its id
  and is not rendered again.
- **Framing** (first choice, numbers in the job so they can be tuned to CA's cards; final values in 7): a
  three-quarter front view, centred on the rider (the chosen crewman: role at `ap_crewposition_1`, else the first)
  moved part of the way towards the mount's head, the top of his head about 22% down the card. The narrow card crops
  the rump or the team at the sides, as a portrait card must. Lights scale with the distance so the look matches foot
  cards.
- Anything not readable (no mount row, no stand clip of the mount, models missing, a chariot without its tech skeleton)
  falls back to today's card (rider standing), with a note naming what was missing. Never a problem that stops a build.
- **Opt-out**: section 9 (Render) shows, for a horsemen/camel/chariot unit only, a tick **Show the horse (camel,
  chariot) on the card**, on by default. Unticked: `"card": {"mode": "render", "mount": false}`, today's card.

**What a layperson sees**: Render card now on a horsemen unit draws the rider in the saddle on his horse; on a chariot
unit the chariot, its two horses and its crew. Build notes: "card: the rider on his horse (phar_gen_egy_horse_medium,
posed in hr1_stand_01)" / "card: the chariot ..., 2 horses, crew: driver, archer".

**Checks**: `phar_scan/test_mountcards.py`: fakes (rider, camel rider, chariot with crew, chariot without crew group,
own horse rows, missing stand clip -> fallback, opt-out, foot unit job byte-identical to before, portrait/parts plan
unchanged) and, with `TW_CA_REAL2` (or /home/claude/ca_real2) and the Royal Khopesh models, real renders through Blender
(`--render <blender>`): the job poses and frames (horse under the rider: hips within 0.25 m above the horse's back;
crew feet on the chariot floor; the focus head 15-30% down the card; three sizes written). All phar_scan tests and
the editor.html node check. No add-on change, so no kit check (53 stays free).

## 5. Size and risks
S-M (one module, one Blender script, ~4 marked lines in shared files, one small page addition).
Risks: the framing is not compared to CA's cards yet; the rider's seated pose is CA's stand (a user's own rider stand
clip from Use my clips is seated by unit_rider and used too); horses or oxen without textures here render grey.

## 6. Files wanted from the game (for the coordinator)
To match CA's framing: `ui/units/icons_big/phar_map_fac_ash_assur_horsemen.png`,
`.../phar_map_nat_zag_cimmerian_horse_archers.png`, `.../phar_map_nat_aber_ahlamu_camel_riders.png`,
`.../phar_main_nat_low_egyptian_chariots.png`, `.../phar_sea_fac_pel_oxen_chariots.png`,
`.../phar_main_fac_irsu_maryannu_chariots.png` (and their `icons/` 136x280 versions).

## 7. Build notes (9 Dec 2026)
Built as above. Files: `phar_scan/unit_card_mount.py`, `phar_scan/card_mount_blender.py`, `phar_scan/test_mountcards.py`;
hooks in `unit_card_render.plan()` (`mount=False` keyword, 3 lines) and `render()` (asks for the mount unless
`card.mount` is false; runs card_mount_blender.py for a job with groups); `editor.html` (the tick, its wiring, one spec
line). `card_render_blender.py` is untouched, so foot cards keep their cache ids.
- **Framing tried** (Workbench renders of CA's real horse, camel, two chariots and oxen with the Royal Khopesh Guards'
  look as the men): riders azimuth +32 (the first choice) put the horse's head at the card's edge and the driver of a
  chariot off the card; +-10 hid the rider's legs and the chariot behind the team. Chosen: riders azimuth -20 (the foot
  card's side, -12), 8 degrees above, 30% of the way to the mount's head, bottom 0.45 m (horse) / 0.75 m (camel);
  chariots azimuth -32, 16 degrees above, 15% towards the team, bottom 0.05 m: the crew in full on the floor, the
  wheel, and the near horse's quarters at the bottom corner. All in `unit_card_mount.FRAME` / `BOTTOM_M`.
- **Measured on the renders** (render.json): rider's hips 0.28 m above the horse's spine bones (camel 0.41 m, over
  the hump), within 0.05 m of its middle; each crewman's animroot exactly on a crew place, feet 0.1 m above it; head
  top 22% down the card in all four.
- A crewman whose place is not on the chariot's skeleton is left out with a note (CA's oxen chariot unit names
  `ap_crewposition_3`, which only the hamashhith chariot has). CA's chariot crew clips carry humanoid01s kilt bones
  that humanoid01 lacks: the mounted script's pose() reads them (the foot card's would stop).
- Horse, camel and ox textures are not in ca_real2, so the example renders show them grey-white; on the PC the
  game's textures are read as for any model.
