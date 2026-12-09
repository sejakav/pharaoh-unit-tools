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

## 8. Follow-up: compared with CA's own cards (9 Dec 2026, files in ca_real3)
CA's cards of six mounted units (icons_big 544x1112, icons_medium 244x520, icons 136x280, plus alt sets) were laid
side by side with ours (sheet in the report). What CA does, and what changed here:
- **Riders**: the mount seen from its near side, head to the card's RIGHT, nearer the camera than the rider; the rider
  at the left edge (often cut by it), the top of his head 0.24-0.30 down the card, the card ending at the horse's chest.
  Ours now: azimuth +30, elevation -4 (a slightly low camera, so the horse's head rises to the rider's shoulders as on
  CA's), 50 mm, centred 65% of the way to the horse's head, bottom 0.75 m; camels the same with bottom 1.3 m, top 0.30.
- **Chariots**: a close three-quarter view of the BOX with ONE crewman behind its rim, the pole running to the right;
  no horses in sight. Ours now: azimuth +45, elevation 8, 50 mm, the card's bottom 0.35 m below the crewman's feet
  (the box fills the lower half), only the focus crewman drawn (`frame.crew = "focus"`; the other crew and the team are
  still placed, for the notes and tests, but not drawn).
- **A bug found by the comparison**: CA's chariot meshes are made facing forwards in the animroot's own space while the
  tech skeleton's bind turns the animroot half round. The first build turned the mesh with the pose, so the chariot
  body faced backwards (its pole ran away from the horses). The turn is now taken off the bind and the pose alike.
- **Alpha**: a model part whose material int 0 (alpha mode) is set (CA's manes, tails, tassels, plumes) is now cut out
  of its diffuse's alpha on mounted cards (card_mount_blender.cut_out). The textured black horse (troy_gen_horse_black,
  BC3 sRGB) renders with its coat, mane and reins.
- **Masks** (`<card>_mask1.png`, `_mask2.png`, same size as each card): white pictures whose alpha marks the parts the
  UI tints in the faction's first and second colour (plumes, kilt hems, saddle cloths, hat tops). Optional: 2,802 of
  the game's 4,854 cards have none (factioncolours' count). Not written by this renderer (as for foot cards); a later
  step could render them from the models' colour masks (red channel -> mask1, green -> mask2) in two extra passes.
- **Brightness (all rendered cards, not only mounted)**: measured mean luminance of the figure's opaque pixels, CA vs
  ours: Royal Khopesh Guards foot card 0.27 vs 0.53, horsemen 0.30 vs 0.77 (untextured horse here), horse archers
  0.15 vs 0.61, Maryannu chariots 0.25 vs 0.40. The foot card's lights are about twice CA's, and a near-black coat
  (albedo 0.02) still renders mid-grey under its large area lights (checked by forcing the albedo). Left as it is so
  that foot and mounted cards match; `frame.exposure` (stops, default 0) is in the mounted job for tuning. Fixing it
  belongs in card_render_blender's lights (every card would render again once): coordinator's call.

## 9. Brightness fix (9 Dec 2026, approved by the user)
- `card_render_blender.py`: the card's lights are one shared set (`CARD_LIGHTS`, `card_lights()`), used by the foot
  card and the mounted card; `LIGHT_SCALE` 0.25 (all three lights at a quarter of their old power, directions and
  colours unchanged) and `WORLD_STRENGTH` 0.12 (was 0.25). render.json now gives the figure's mean `luminance`.
  `unit_card_render.RENDERER` 4 and `unit_card_mount.MOUNT_RENDERER` 3: every card renders again once.
- Measured (Cycles; mean Rec. 709 luminance of the opaque pixels of icons_big; ours with the Royal Khopesh Guards' bare
  body as rider and crew):

  | card | CA | before | after |
  |---|---|---|---|
  | Royal Khopesh Guards (foot; the same unit) | 0.267 | 0.532 (2.0x) | 0.284 (1.06x) |
  | Cimmerian horse archers (black horse, textured) | 0.147 | 0.611 (4.2x) | 0.197 (1.34x: bare skin against CA's dressed rider) |
  | the horse's head and neck only (same card region) | 0.187 | 0.567 | 0.217 (1.16x): dark, as on CA's card |
  | Maryannu chariots (textured box) | 0.252 | 0.396 (1.6x) | 0.205 (0.81x) |

  Sweep: light scale 1.0 / 0.5 / 0.3 / 0.25 / 0.15 gave the foot card 2.00 / 1.46 / 1.15 / 1.05 / 0.81 times CA's; the
  world strength (0.08-0.25) moved it by under 3%. Horsemen, camel riders and the oxen chariot are not comparable here:
  their animals and the oxen chariot have no textures in the samples, so they show the renderer's plain grey.
- Not changed: the general's portrait (`main_portrait`) keeps its own copy of the old lights, so rendered portraits
  stay as they were (they may now look brighter than the cards; no CA portrait was here to measure). Clip previews
  are grey Workbench renders with their own studio light: unchanged. Both are cached by the script's bytes, so they
  render once more, looking the same.

## 10. General portraits checked against CA's (9 Dec 2026; six generic generals' portraits in ca_real3)
- **CA's framing** (measured on all six): `portholes` 675x1016 and `portholes/large` 1350x2032 (the same picture at
  twice the size) show the **whole general standing**, from just above the ankles to a little over the head (the
  skull's top about 17-19% down, plumes and crowns above it), near-frontal and centred, **empty-handed** (no weapon or
  shield, though the looks have them); `minspec_portholes` 568x600 shows him **from the waist up** (skull top about
  25% down). Our renderer 1 drew the head and shoulders for all three (and squeezed it into minspec's shape).
- **Now** (`main_portrait`, `PORTRAIT_RENDERER` 2, so existing portraits render once more): two framings
  (`PORTRAIT_FRAMES`: full = bottom 7% of the figure's height, skull top 18% down; bust = bottom 47%, skull top 25%
  down), each rendered at its own largest size; models at attach points left out (a note says which); the upper body
  not turned (portrait_twist 0), azimuth -8, 2 degrees above; centred between hips and head; the card's shared lights
  (`card_lights`, dimmed in section 9) instead of the portrait's own copy of the old ones.
- **Brightness** (mean luminance of opaque pixels; ours with the Royal Khopesh Guards' bare body standing in):
  portholes ours 0.302 vs CA's mean 0.309 (0.257-0.400 over the six); minspec 0.338 vs 0.326. Before: the portrait
  used the old card lights, about twice as bright (as the cards were).
- **Masks** (`<card>_mask1.png`, `_mask2.png` beside a portrait, each the size of its picture): as on cards, white
  pictures whose alpha (soft-edged) marks where the UI tints the portrait in the faction's first and second colour
  (headbands, sashes, plumes). Optional: 2 of the 6 (can_bay, seti) have none, and portholes/large of the egy/hitt
  generals none either. "Copy" (unit_portrait) copies CA's masks under the unit's card name; "Render" writes none
  (as for cards). A later step could render them from the models' colour masks.
- Checked by `test_portrait.py --render` (framings, nothing held, brightness within 15% of CA's mean when
  `TW_CA_REAL3` has CA's portraits).
