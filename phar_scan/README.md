# phar_scan

Maps what Total War: Pharaoh Dynasties' own data says a complete unit and a complete faction need.
It learns the rules by counting what CA's vanilla records have; nothing is typed in from memory.

## Run it

Needs Python 3.10+ (standard library only).

1. Get the community RPFM schema for Pharaoh Dynasties: `schema_ph_dyn.ron` from
   https://github.com/Frodo45127/rpfm-schemas
2. Point the scanner at your Assembly Kit database folder:

```
python scan.py --ak-db "E:\SteamLibrary\steamapps\common\Total War PHARAOH DYNASTIES\assembly_kit\raw_data\db" --rpfm-schema schema_ph_dyn.ron --out out
```

It reads only your own install and the public schema, and ships no game data.

To also check that every file units and factions refer to exists in the game's packs, add
`--game-data "<Pharaoh>\data"`. The first run reads the file lists of all packs (a minute or two) and
caches them in `out/pack_index.json.gz`; it never loads whole packs. Mod packs are left out.

## Output

- `out/requirements_profile.json`: the machine-readable profile the checker and editors will read.
  - `unit.groups` / `faction.groups`: per kind of record (regular, lord and hero units; playable, AI, rebel and
    quest factions), every table that references it, with coverage and an `always` / `usually` / `sometimes` class.
  - `unit.own_fields` / `faction.own_fields`: required references, files the game looks up by name, and display text.
  - `vanilla_outliers`: CA records missing an "always" table (special cases or CA bugs).
  - `vanilla_dangling_references`: references in CA's data that point at nothing.
  - `tables_without_data_in_ak`: referencing tables with no data file here.
- `out/summary.md`: the same in short, readable form.
- `out/asset_summary.md` / `asset_report.json` (with `--game-data`): image files named by database fields, and
  each unit's model chain (mesh definition, models, materials, textures) checked against the packs.
- `out/samples/`: a few of the XML files the model check read, to confirm it understood them.

## Files

- `scan.py`: command-line entry point and the reference integrity check.
- `footprint.py`: coverage mining and the always / usually / sometimes classes (95% and 50% cut-offs).
- `akdb.py`: reads CA's table data (`<table>.xml`) and definitions (`TWaD_<table>.xml`), with RPFM's schema as
  a fallback for tables whose CA definition isn't loaded.
- `ron.py`: a small parser for RPFM's schema format.
- `packindex.py`: reads pack file lists (PFH5/PFH6), following RPFM's reader.
- `assets.py`: the file and model-chain checks, with a built-in self-test that plants broken references.

## Unit editor: previews and checks before building (added by a separate AI, roadmap A4 and A7)

- **Preview** (section 10, beside each action): a short looping grey picture of the unit doing that action, 240x320
  at 10 frames a second, made in Blender (the one that renders unit cards) in the background while you carry on.
  Actions that play your own clips get one by themselves when you open their group; any other action on request.
  The clip is the one the build puts in the unit's table (yours after speed matching), with the blows of its timing
  file: the blow's picture has a red border and stays a moment longer, and red marks on the strip along the bottom
  show where the blows fall. The soldier is played in place over a ground of stripes that moves at the clip's own
  pace, so feet that slide against the stripes slide in battle. Previews are kept in `out/previews/`, named after
  everything that went into them, and made again only when the unit, its clips or the renderer change.
  Files: `anim_preview.py` (jobs, cache, background), `anim_png.py` (the animated PNG, standard library only),
  `card_render_blender.py` (the job kind `clip`). `py test_anim_preview.py <parts folder> <skeleton.anim>
  <clip.anim>` tests the Blender side on its own.
- **Checks before building** (`unit_checks.py`): plain warnings in the check list, with what to do, for each new
  unit that plays your clips or has your art: a walk or run made in place or played much faster or slower than
  made, feet slipping while planted (against CA's clip in that action), hands or legs through the shield or kilt
  (numbers the Blender add-on writes into clips.json), an attack without a blow or with a guessed blow far from
  CA's, a death that doesn't fall clearly or doesn't end low, and what the add-on's look report and detail-level
  check found (`unit_checks.json` in the art folder). Warnings never block a build.

## Unit editor: generals and heroes (added by a separate AI, builder "d8", roadmap D8 parts P0-P2)

- A unit copied from a general that gets its own model (section 7) shows **Who wears it**: *the general* (set when
  you tick "Give this unit its own model"), *his bodyguards*, or *both*. A general's unit is the general plus his
  bodyguards; the general is the unit's officer (land_units.officers -> land_units_officers.officer_1 ->
  battle_personalities, whose `variant` is his model). With *the general*, the pack gets that chain copied under the
  unit's key (`land_units_officers` `<key>`, `battle_personalities` and `variants` `<key>_general`, at CA's general
  scale) and the bodyguards keep the copied unit's look; nothing of CA's changes. Older specs without the choice
  build as before (bodyguards). Generals on chariots or horses are refused for now; a legendary lord's bigger
  skeleton (humanoid01s2) gives a warning (round 9: a fitted copy of the model instead, see "the general's bigger
  skeleton" below). Files: `hero_creator.py`; `py test_hero.py` tests it with fakes.
  A general whose card has no portrait (`ui/units/portholes/<card>.png`, which all 62 of the game's general cards
  have) gets a warning, and the notes give CA's portrait sizes for the copied general's card.
- **One hero figure** (D8 P2, experimental): a general's unit can tick "The general alone, without bodyguards
  (custom battles)". The unit becomes one figure (Men 1, no officers) with the general's own figure, animations and
  look (or your model), and the hit points of the whole copied unit together, as CA's own one-figure test unit has
  them. Not for the campaign yet; a warning says it is untested in game.
- None of this is tested in game yet. Design and next parts (rendered portraits, campaign portraits and models):
  `docs/designs/d8.md`.
- **General's portrait** (D8 P1, added by a separate AI, builder "portrait"): a general's unit whose card is not the
  copied one shows, in section 9, *Copy the game general's portrait* (the default) or *Render from my model* (with
  *Render portrait now*). Copy puts the copied general's `ui/units/portholes/`, `portholes/large/` and
  `minspec_portholes/` files (and their `_mask1`/`_mask2`) into the pack under the unit's card name; Render has
  Blender draw the unit (round 10: framed as CA's portraits, the whole general standing empty-handed, waist up for minspec) at the pixel sizes of CA's own portraits (read on your PC when you build)
  and falls back to the copy, with a warning, if Blender is not found. A card picked from the game's general cards
  keeps its own portrait. Files: `unit_portrait.py`, `unit_card_render.render_portrait`, the `portrait` job in
  `card_render_blender.py`; `py test_portrait.py` (fakes) and `py test_portrait.py --render <blender.exe>
  <folder with the game's files>` (a real render). Design: `docs/designs/portrait.md`. Not yet seen in game.
- **The general's own clips** (D8, added by a separate AI, builder "general2"): in section 10 of a general's unit,
  with your clips loaded, **Animations for** chooses who *Use my clips* is for: *his bodyguards* (as before, the
  default), *the general*, or *the general and his bodyguards*. The general plays his own table
  (`battle_personalities.man_animations_table`), not the unit's, so he gets a table of his own, `<key>_general`,
  built by `unit_anim.build` from his CA table with his actions filled by role (stand, walk, run, attacks, deaths...;
  walks and runs at his CA clips' pace, timing files fitted as for the unit). The pack gets his officer chain under the
  unit's key (as for *Who wears it*, keeping his CA look if the bodyguards wear the model), the table in the mod's
  animpack and the clips under `animations/battle/humanoid01/<key>_general/`. A one-figure hero is the general alone,
  so his clips become the unit's table. Generals on chariots or horses are refused for now; a legendary lord's bigger
  skeleton gives a warning. Spec: `"anim": {"for": "general", "general_slots": {...}}`. Files: `general_anim.py`,
  `GET /api/anim/general`.
- **Campaign portrait and card** (D8 P3, same AI): section 6 of a general's unit has the tick **Show this unit's
  portrait and card for its general in the campaign**. Generals who lead the unit in the campaign (the general types
  ticked in section 6, and new general types whose bodyguard swap names the unit) then get an art set of their own
  (`campaign_character_art_sets` `<art set>_<key>`, `main_unit` the unit; its `campaign_character_arts` rows copied
  with fresh ids) whose `portrait` and `card` are the unit's card name, written in the same form as CA's value (a bare
  name or a path). That copy is the same one D9's *Also on the campaign map* makes (`general_art.ArtSetCopies`,
  shared): with both ticks the general's looks get your map figure and your pictures. The card and portrait files are the ones section 9 already puts in the pack. The campaign-map
  figure (`uniform`) stays CA's unless *Also on the campaign map* is ticked too. The build notes say what CA's rows held (to confirm on your PC). Spec:
  `"portrait": {"campaign": true}`. Files: `general_art.py`. `py test_general2.py` tests both with fakes. Design:
  `docs/designs/general2.md`. Not yet seen in game.

## Unit editor: the general's bigger skeleton (added by a separate AI, builder "s2fit", round 9)

- Every chariot general and every legendary lord moves on **humanoid01s2** (97 bones), not the soldiers'
  humanoid01s (75). Measured on CA's files: its body is exactly the soldiers' (every body bone's rest pose agrees);
  only the cape and the front of the kilt have more, shorter bones, and from bone 68 on the numbers differ. CA's own
  tables and map sets for it play ordinary humanoid01 clips.
- So nothing is asked of you: when the general who wears your model (section 7, *Who wears it*) moves on humanoid01s2,
  the build gives his look a **copy of your model fitted to it**: each vertex keeps its bones by name, renumbered into
  humanoid01s2's order, with humanoid01s2 in the model's header (`<model>_s2.rigid_model_v2` / `.wsmodel` next to
  yours, same materials and textures; the far-away stand-in too). A model that uses only body bones is worn as it is
  (as CA's own chariot generals wear soldier models); the build note says which. Before, this was a "may look
  stretched" warning.
- On the campaign map (*Also on the campaign map*), a look whose CA map set is on humanoid01s2 wears a fitted twin
  (`<variant>_s2`); a fitted general on a soldier map set wears the model as made (`<variant>_hu1s`).
- The general's own clips (*Animations for: the general*) on a humanoid01s2 table play as CA's do; the copies of
  your clips in his table get humanoid01s2's own lengths on the 9 cape and kilt-flap bones (CA's clips leave those to
  the skeleton; the add-on's write every bone).
- If the game's skeleton files can't be read, the old warning comes back with the reason. Files: `s2fit.py` (hooks in
  `hero_creator.py`, `general_mounted.py`, `unit_campaign_figure.py`, `general_anim.py`); `py test_s2fit.py` (fakes,
  plus checks on CA's real files when `TW_CA_REAL2` or /home/claude/ca_real2 has them). Design and measurements:
  `docs/designs/s2fit.md`. Not yet seen in game.

## Unit editor: chariots (added by a separate AI, builder "chariot", roadmap D10 parts M0 and P0)

- A unit copied from a chariot unit shows a **Chariot and crew** section under section 7, read from the game's
  tables (land_units, battlefield_engines, mounts, land_units_officers, the crew group junctions,
  battle_personalities, variants): the chariot and how many, the horses per chariot, the crew on each chariot, and
  each crew role (driver, archer, spearman...) with the animations he moves with, his look, what he wears and holds,
  and where he stands. A horseman unit shows its rider and horse. If a table can't be read the section says so.
- Each crew role's **Look**: *CA's*, *your model (section 7)* (set for every role when you tick section 7), or *a
  folder of its own* (folder, library pick, whole/armour/parts and skin, as section 7). A role that wears a model of
  yours gets, under the unit's key, a copy of CA's role (`battle_personalities` and `variants` `<key>_<role>`) and a
  model list made from the role's own CA look, so the archer keeps his bow and quiver and the driver his whip; the
  unit gets its own crew group and officers row (`<key>`). Section 7's files are reused, not copied. The chariot,
  horses and the crew's animations stay CA's; nothing of CA's changes.
- Men must be a multiple of the crew per chariot; the number of chariots follows Men.
- A general's chariot: his crew can wear your model too (round 9, a separate AI, builder "breakup"): with "his
  bodyguards" or "the general and his bodyguards" every crew role is set to your model, with "the general" they keep
  CA's (pick per role). Their animations stay CA's (animating a general's crew is refused for now). An own model on a
  horseman unit is allowed since the cavalry section below. Own chariot bodies and horses: see "Your own chariot body" below and the horse
  section. Not tested in game. Files: `unit_chariot.py`; `py test_chariot.py` tests it with
  fakes. Design: `docs/designs/d10-chariots-and-mounts.md`, "Build notes, round 4".
- **The crew's own animations** (added by a separate AI, builder "chariot2", D10 P1). Each crew role also has
  **Animations**: *CA's* (the default) or *your clips*: a clips folder or a clip set from the library, made in
  Blender with **Who moves: Chariot crew** (the root stays on the chariot), and **Use my clips**. It fills only the
  crewman's own actions (CA's clips under `rider/chariot01`): standing, idles (clips named idle), shield up (clips
  named shield, block or guard), the four shooting directions (bow and javelin men) and the spear's four thrusts.
  CA's crewmen shoot and thrust in four directions (bow 12 / -54 / 86 / -163 degrees from forward), so one clip of
  yours is turned to each, then fitted on its release (the arrow, the bow string) or its blow as for foot units.
  Everything else in CA's table (deaths, falls, the foot set) stays CA's. The role gets a copy of CA's table under
  `<key>_<role>` in the mod's animpack and its copied personality points at it (with or without a look of its own).
  Files: `unit_crew_anim.py` (and small additions to `unit_anim.py` and `unit_chariot.py`); `py test_chariot_anim.py`
  tests it over CA's animation samples with fakes. Design: "Build notes, round 5". Not tested in game.
- **Your own chariot body** (added by a separate AI, builder "chariotbody", D10 P3). Under the chariot line,
  **Chariot body** reads the chariot's model from the game (battlefield_engines -> warscape_animated and its
  warscape_animated_lod rows -> the model files; the skeleton `tech/<model>.anim` next to it with its bones and crew
  and horse places, the model's detail levels, the wreck and the break-up). **Copy chariot for Blender** copies CA's
  model, skeleton and textures (read-only) into `out/ca_chariots/<unit>/` with a `chariot.json`, which the Unit
  Bridge add-on's **Import CA Chariot** opens. **Body: CA's / yours**: give the folder the add-on's **Export Chariot
  Body** wrote. The build adds, under the unit's key only, your model and byte copies of CA's skeleton files
  (`warmachines/chariot/<mod>/<key>/`), copies of CA's `warscape_animated` and `warscape_animated_lod` rows pointing at
  your model, and a copy of CA's `battlefield_engines` row whose model is yours; the copied unit drives it. The
  skeleton, wheels, pole, crew and horse places, the beam, the wreck and the break-up stay CA's. Refused: a model on
  another skeleton or past its bones, a general's chariot, rows that don't name a model file. Files:
  `unit_chariot_body.py`; `py test_chariot_body.py` tests it with fakes. Design: `docs/designs/chariotbody.md`. Not
  tested in game; first read the Chariot body line on a chariot unit, since the model rows were never read here.
  **Your break-up** (round 9, a separate AI, builder "breakup"; `unit_chariot_breakup.py`, `py test_chariot_breakup.py`,
  design `docs/designs/breakup.md`): when the folder holds the add-on's Export Break-up output (`<name>_destruct.*`),
  it is used if it was cut by this chariot's own break-up and every piece is one CA's clip flies: your break-up model
  and byte copies of CA's clip (and break-up skeleton and .meta where CA has them) go in under the unit key and the
  engine row's destruct_model / destruct_anim point at them. Otherwise CA's pieces fly, with a warning.

- **Horse clips of your own** (added by a separate AI, builder "horseanim", D10 P3 part P1). Under the horse line,
  **Horse clips: CA's / your clips** with **Use my clips** fills the horse's actions by role (stand, idles, walk, trot,
  canter, gallop, charge (CA plays the gallop there), attacks, the leaping attack) from a folder of horse clips the
  Unit Bridge add-on wrote (Who moves: Horse). The build gives the horses their own table `<key>_horse` (a copy of
  CA's hr1_warhorse or hr1_warhorse_draught), each of your clips fitted to every CA clip it replaces: CA's frame count
  (yours stretched in time) and CA's root path, so the rider's clips (or the chariot) stay paired frame for frame; CA's
  timing files kept. The mounts row `<key>_horse` (your horse look's, or a copy of CA's) names the table; for
  horsemen the rider's table (the unit's own, or a plain copy of CA's under the unit's key) names it as its mount.
  Refused in plain words: deaths, rows 0 and 2 (the skeleton), a clip that would play more than 1.5 times faster or
  slower than CA's in its slot, the wrong number of clips for a slot's alternatives, rider clips, camels and oxen.
  **Copy CA's horse for Blender** now also copies one CA horse clip per role into `clips/` (listed in parts.json).
  Files: `unit_horse_anim.py`, `horse01_bind.json` (numbers only); `py test_horse_anim.py` tests it with fakes and,
  when present, CA's real horse clips. Design: `docs/designs/horseanim.md`. Not tested in game.

## Unit editor: the general on the campaign map (added by a separate AI, builder "d9", roadmap D9 part P0)

- On a copied general's unit whose general wears your model (section 7, *Who wears it*: the general, or the general
  and his bodyguards), the tick **Also on the campaign map** (off by default) dresses the army's figure on the
  campaign map in your model too. It works wherever a general leads the unit in the campaign: the general types
  ticked in section 6, and new general types that have the unit as a bodyguard.
- For each CA art set those generals use there, the pack gets a copy under the unit's key
  (`campaign_character_art_sets <art set>_<key>`, its `campaign_character_arts` looks under fresh ids, and
  `agent_uniforms <key>_map_<n>` wearing `<key>_general`, the general's variant from D8), and the unit's campaign
  rows point at the copy. The general keeps CA's map scale, portraits, card and CA's campaign animation set
  (`animations/campaign/database/bin/<set>.bin`, read to say its skeleton in the build notes; a set made for the
  legendary lords' bigger skeleton is a warning). Ships at sea stay CA's; nothing of CA's changes.
- **Elder model folder** (optional, added by a separate AI, builder "polish", round 6): CA gives old generals their
  own older map figure (its `_elder` looks). Empty, they wear the same model as young ones (the build note says so).
  A folder exported from Blender like the unit's own: it is built as `<key>_elder` and the variant
  `<key>_general_elder` (the general's scale), and the copied uniforms of CA's elder looks wear it. Portraits and
  cards stay the same at every age. Files: `general_elder.py`; tested in `test_campaign_figure.py`.
- Not covered yet: the general's own campaign clips, generals on horses or chariots on the map. Not
  tested in game. Files: `unit_campaign_figure.py`; `py test_campaign_figure.py` tests it with fakes. Design and
  measurements: `docs/designs/d9.md`.

## Unit editor: horsemen (added by a separate AI, builder "cavalry", roadmap D10 part P2)

- **Your model on the rider (P2a).** Copy a CA horsemen unit and tick section 7: the rider (the unit's own figure)
  wears your model and keeps CA's weapons (lance, sword, shield); the horse, its look and its animations stay CA's.
  The **Rider and horse** section says so. CA's Pharaoh riders name a horse stand-in for far away; yours names your
  rider's stand-in (as Troy's horsemen name a man's) or none. The unit card shows the rider standing (CA's rider
  stand sits on a horse the card doesn't draw; since round 10 the card shows him in the saddle, see "Unit cards of
  mounted units" below).
- **Your rider clips (P2b).** In section 10 of a horsemen unit the rider actions have plain names ("rider gallop
  (with the horse's gallop)"). A clip of yours put in one is seated on the CA rider clip it replaces: CA's length and
  path (the horse's step, so rider and horse stay paired), CA's hips and legs in the saddle, your upper body and the
  weapon in your hand; the build log says so, and how much faster or slower your clip plays to fit. Use my clips fills
  stand, walk/trot, canter/gallop, charge, attacks and the jumping attack; deaths stay CA's. Other tables offered for
  a rider action are only those on the same mount. Export rider clips from Blender with "Clip is for: Rider".
- Not tested in game. Files: `unit_rider.py` (hooks in unit_anim, unit_chariot, unit_checks, unit_card_render);
  `py test_rider.py` (fakes plus CA's rider clips from Extract animation samples). Design: `docs/designs/cavalry.md`.

## Unit editor: unit cards of mounted units (added by a separate AI, builder "mountcards", round 10)

- A rendered card (section 9, *A picture of the unit, rendered from its models*) of a horsemen, camel rider or chariot
  unit now shows the mount: the rider **in the saddle on his horse or camel** (his table's seated stand and the mount's
  stand clip, both at the entity origin as CA's clips place them), or **the chariot with its team and crew** (the
  chariot on its own skeleton, a horse or ox at each draught point, one man per crew role at his place, each in his
  table's stand). Your own horse, camel or ox (*Horses: my horse folder*), your chariot body, crew wearing your model
  and your own horse or rider stand clips are what is drawn. Framed like CA's own cards of such units: the mount from
  its near side with its head to the right and the rider at the left; a chariot as a close view of its box with one
  crewman (the man at the second place, usually the archer) behind the rim and the pole to the right.
- The tick **Show the rider in the saddle / the chariot, its team and its crew on the card** (on by default; shown only
  for mounted units) brings back the old card (the man standing) when unticked: spec `"card": {"mode": "render",
  "mount": false}`. If something can't be found (the mount's look or stand clip, the chariot's skeleton), the card is
  the old one and the build note says what was missing. Foot units, portraits, previews and Copy parts for Blender
  are unchanged (their cards keep their ids and are not rendered again).
- Files: `unit_card_mount.py` (the job), `card_mount_blender.py` (Blender; reuses `card_render_blender.py`), one hook
  each in `unit_card_render.plan()`/`render()`. `py test_mountcards.py` (fakes, plus CA's real mount and chariot files
  with `TW_CA_REAL2`) and `py test_mountcards.py --render <blender.exe> [<folder>]` (real renders). Design:
  `docs/designs/mountcards.md` (section 8: compared with CA's cards; no faction masks written, as for foot cards).
  Round 10 follow-up: all rendered cards (foot and mounted) were about twice as bright as CA's; the card's lights are
  now dimmed to CA's brightness (section 9), so every rendered card renders once more.
  Not seen in game.

## Unit editor: your own horses (added by a separate AI, builder "horse", roadmap D10 part P3)

- A copied horsemen or chariot unit's **Rider and horse** / **Chariot and crew** section has **Horses: CA's / my
  horse folder**. With a folder (one the Blender add-on's Export Pharaoh Unit wrote, model bound to the horse
  skeleton horse01) every horse of the unit (both on each chariot) wears your model as the whole horse; CA's
  mane, armour and reins go. The horses keep CA's animations, speed and sounds. The unit gets its own look and mount
  rows and model definition (`<key>_horse`, copies of CA's), and its `land_units.mount` points at them; nothing of
  CA's changes. Far away: your stand-in if the folder has one, else CA's horse stand-in as it was.
- **Copy CA's horse for Blender** copies the unit's CA horse (models, textures), the horse skeleton `horse01.anim`
  and a `parts.json` into `out\ca_parts\<unit>_horse`, for the add-on's Add Rig from Skeleton File and Import CA Model.
- Refused in plain words: a unit without horses, camels and oxen (other skeletons), a model not bound to horse01, a
  mount missing from the game's mounts table, a key already taken. Not tested in game. Files: `unit_horse.py`
  (one hook each in editor.py and editor.html); `py test_horse.py` tests it with fakes. Design: `docs/designs/horse.md`.
- The page now also sends a chariot crew's looks and clips (`crew`, `crew_anim`) with the unit; before, they were
  shown but never reached the build.

## Unit editor: sounds and voices (added by a separate AI, builder "sounds", round 10)

- A new unit's page has **Sounds and voices** (after Animations): *Voice* (battle and campaign voice lines), *Selection
  line* (what is said when you click the unit), *Body* (footsteps, grunts, death cries), *Weapon* (swings and hits),
  *Missile* (shooting units), *Armour*, *Shield* and *Mount armour* (units with horses). Each is a list made from CA's own
  units, in plain words with examples ("Hittite soldiers, Hittite speech – e.g. ...", "axe sounds (...)", "man
  (Pharaoh)"), with **Automatic** first.
- **Automatic** keeps the copied unit's sounds, except when the unit fights with another weapon: your clips are made
  for one (clips.json's "made for", from the add-on's "What does this unit fight with?"), its attack actions come from
  another CA table, or its melee weapon record was changed. Then its weapon sounds become the ones most of CA's weapons
  of that kind use, and a selection line that names a weapon ("spears!") becomes CA's usual line for the new one
  ("axes!"); a plain line stays. The build notes say what changed and why.
- How it is built: the voice fields (`main_units.audio_voiceover_actor_group`, `_leader`, `audio_voiceover_culture`) are
  copied from the CA unit picked; the selection line is `land_units.selection_vo`; the rest give the unit its own copy
  of the shared record (`battle_entities.audio_entity_type`, `melee_weapons.audio_type`, `missile_weapons.audio_type`,
  `unit_armour_types.audio_type`, `unit_shield_types.audio_type`, `mounts.audio_armour_type`) under its key, as stats
  edits do; a record it already owns (a stats edit, the horse builder's mount) is changed in place. Nothing of CA's
  changes. The clips' own sound timing (.snd.meta) was already copied and fitted with your clips.
- Warnings (never block): weapon sounds of another weapon, a selection line naming another weapon, a missile sound of
  another missile, a woman's body with a man's voice (or the reverse). Unknown choices are refused in plain words.
- Spec: `"sound": {"voice": "<CA unit key>", "line": ..., "body": ..., "weapon": ..., "missile": ..., "armour": ...,
  "shield": ..., "mount": ...}` (missing = automatic). Not for changed game units. Chariot crew and the general's own
  figure keep CA's body sounds. Files: `unit_sounds.py` (one hook in `editor.py`, `GET /api/sounds`); `py test_sounds.py`
  (the Assembly Kit's real unit rows, stand-ins for the data.pack-only tables; with `TW_SOUND_TABLES` also the real ones).
  Design: `docs/designs/sounds.md`. Not yet heard in game.
## Unit editor: stats with a comparison (added by a separate AI, builder "stats", round 10)

- In section 3 (Stats) each stat now also says **similar a-b**: the range among similar CA units (same class, same
  weapon kind, tier within one; widened to the class, then the category, when fewer than 4), in the warning colour
  with *very high* / *very low* when far outside it. Under the stats a few lines say who those units are, the hit
  points per man, what **CA's own prices** say the stats are worth against the custom battle cost, and the campaign
  costs (all resources together) against similar units and against that worth. Refreshed as you type.
- *Worth by CA's prices*: a fit of CA's custom battle cost on the stats (men, attack, defence, charge, morale, hit
  points, speed, armour, shield, weapon and projectile damage, range, reload, ammo, accuracy) over the CA units of the
  same class, each stat's price kept the right way round, then scaled so the copied unit is worth exactly its cost.
  On CA's own melee infantry it guesses a left-out unit's cost within about 6% (half of them).
- Plain warnings, only for what you changed, in section 3 and in the check list (never blocking a build): a cost far
  below or above the worth, naming CA units ("Cheap for its stats: costs 320, less than Levy Fighters (330), but by
  CA's own prices its stats are worth about 1,570, more than Royal Khopesh Guards (1,400)"), stats far outside similar
  units (one line), and campaign costs far from what CA would ask for those stats.
- Files: `unit_stats.py` (`compare`, `warnings`), `POST /api/stats/compare`; `py test_stats.py` (the Assembly Kit's
  real unit tables; weapon, armour and cost rows are stand-ins until `TW_STATS_DB` points at the game's own db
  tables). Design: `docs/designs/stats.md`. Abilities and traits are not priced.
## Unit editor: CA's parts library (added by a separate AI, builder "armoury", round 10)

- Section 8 (*Look*): a slot's **Change…** has two tabs, *Like another unit* (as before) and **CA's parts library**:
  every soldier weapon, shield, helmet, hair, armour piece and legs in the game's packs, searchable by name, kind
  (spear, khopesh, bow, axe, shield, helmet…) and culture (Egyptian, Hittite, Sea Peoples, Achaean…), with small
  pictures drawn in Blender in the background (`out/armoury/thumbs/`; without Blender, names only). Click parts to put
  them in the slot as its alternatives (up to 6; the game gives each soldier one), x to take one out.
- Only parts that fit are listed: a held slot shows the parts CA hangs on the **same attach point** (be_prop_0 both
  hands, be_prop_1 right hand, be_prop_2 shield, be_prop_3/4 bow and arrows on the back), so the model sits in the grip
  CA made it for; a worn slot shows parts of its kind. **fits**: a CA foot unit with this unit's animations holds it,
  or holds one of its kind there (swords, khopeshes and daggers count as one kind);
  **other style**: CA's units that hold it fight otherwise (allowed; a warning at build, check the Preview);
  **unused by CA**: no CA definition uses it (its sounds are guessed from its kind).
- On a **whole** model of your own (section 7), the emptied Helm, Armor, Boots… slots can take library parts too
  (a CA helmet over your model); Body stays yours. Armour-only and parts keep their rule.
- The build writes each part exactly as CA wrote it in its own definition (sounds, cloth, decals), makes a missing
  slot on CA's attach point, and refuses a part on another attach point, an unknown part or more than 6. Nothing of
  CA's changes; the pack only points at CA's models. Spec: `"look": {"slots": {"weapon_2": {"library": [<model path>,
  ...]}}}`.
- **Copy for Blender** (under the picked parts) copies them, read-only, into `out/armoury/parts/<part>/` (model,
  textures, `parts.json`, picture) for the Blender add-on's **Import CA Part**.
- The library index is read once from the pack index and every CA variant mesh definition, and kept in
  `out/armoury/index.json` until the packs change. Files: `armoury.py` (hooks in `unit_look.py`, `editor.py`,
  `editor.html`, the `thumbs` job in `card_render_blender.py`); `py test_armoury.py` (fakes, plus CA's real pack
  index, definitions and khopesh guards' files when present, and the pictures when a Python with Blender's bpy is
  there). Design: `docs/designs/armoury.md`. Not yet seen in game.
## Unit editor: variety inside a unit (added by a separate AI, builder "variety", round 10)

- Measured on CA's 436 look files read from the game: a slot's alternatives carry no weight; CA writes how often one
  shows by **repeating** it (Hittite bodies var1, var1, var2 = 2:1) and "sometimes nothing" as an **empty**
  `<VARIANT_MESH/>` (1 man in 5 without a beard). Never more than 6 entries in a slot. A recolour is another `.wsmodel`
  over the same mesh.
- Section 8 has **Variety: how often each part shows**: every slot of the unit's look (yours, your colour variants,
  CA's) with a number 0-9 per alternative (0 = never), a **none** number, and, where your model fills or emptied the
  slot, **also the copied unit's (N)** (CA's heads with your body, CA's beards with their "none"). The build writes the
  numbers CA's way (divided by their common factor; above 12 entries scaled down with a warning) and puts the commonest
  alternative first, so the unit card shows the most common man. Slots you don't touch stay exactly as written; a unit
  with no numbers and no colour folder builds as before. Your parts' numbers start from the add-on's How often.
- **Colour variants**: a subfolder `variants\<name>` of the art folder holding repainted copies of the folder's
  textures (same file names; the add-on's Export Colour Variant writes one) gives each model of yours that wears a
  changed texture set a twin `.wsmodel` over the same mesh, with its own materials and only the changed textures; the
  twin is another alternative, as common as its model unless you say otherwise. Works for whole, armour and parts.
- The unit card's *Another soldier* now steps through distinct alternatives (repeats skipped) and draws CA's whole
  sub-looks (`VARIANT_MESH_REFERENCE`, e.g. Hittite charioteers' armour).
- Spec: `"variety": {"slots": {"helm": {"weights": {"mine:helm_1": 2}, "none": 1, "keep_ca": true}}}`. Files:
  `unit_variety.py` (after `unit_look.build`), `POST /api/unit/variety`; `py test_variety.py` (fakes; CA's real looks
  with `TW_CA_REAL2`; CA's sample models standing in for yours; the add-on's own output from kit check 50 when
  present). Design: `docs/designs/variety.md`. Not yet seen in game. Not covered: matched sets ("helm 2 only with
  armour 2"), a general's fitted (humanoid01s2) copy of the look gets no colour twins.

## Unit editor: steps to a new unit (added by a separate AI, roadmap A10)

At the top of every new unit's page, six steps in the order to do them: 1 copy a game unit, 2 your own model,
3 its look, 4 animations, 5 unit card, 6 check and build. Each shows **done**, **needs you**, **optional** or
**have a look** (a check before building warned about it), with one line on what to do, and a **Next:** line under
them names the first step that needs you. Click a step to jump to its section, with the cursor on its first
control. The states come from the unit, what its art and clips folders hold, and the last check of the mod
(`unit_steps.py`, `POST /api/unit/steps`); nothing is changed by looking. `py test_steps.py` tests it without the game.

## Unit editor: test in a battle (added by a separate AI, builder "testbattle", round 10)

- **Test in a battle** (top bar, beside Build pack) builds the pack exactly as Build pack does, then starts the game
  with **only this mod** loaded, the way the map tools and RPFM do: our own start file `unit_editor_test_run.txt` in
  the game folder (`mod <mod>.pack;`, `mod unit_editor_test_helper.pack;`) and `Pharaoh.exe unit_editor_test_run.txt;`.
  The launcher's list (`used_mods.txt`) is never written and saves are never opened. The page says what to click
  (Battle, Custom battle, the faction, the unit) and shows the command line, for starting the same test by hand.
  A tick, off by default, also loads the mods ticked in the launcher (their lines are read and copied, read only).
- A small **test helper pack** (`data/unit_editor_test_helper.pack`, named only in our start file) carries a battle
  script that finds this mod's units by key, moves the camera onto the first one at deployment and writes what happens
  (battle loading, units found with their men, battle started, men alive every 15 s, battle over) to
  `unit_editor_test_log.txt` in the game folder; a main-menu script that writes one line; and the empty
  `script/enable_console_logging` that turns on CA's script log. Nothing of CA's is replaced.
- The editor watches the game; when it closes, a **test report** comes on the page: how far the game got, whether it
  crashed and at which point (with the likely cause there: the pack's tables before the main menu, the model, textures
  or clips while the battle loads, attack or death clips in the fight), Lua errors from the script log with whose
  script they are in, and any log line naming a file of the pack or a unit key, with the editor section that made it.
  It reads only files written since the test started: our log, the newest `script_log*.txt`, and the game's AppData
  `crash_report` and `logs` folders (never the save folders). Then the start file and the helper pack are removed.
  **Read the game's logs** gives the same report at any time.
- **Straight into a test battle** (a tick, on by default): the helper pack also carries a battle of its own
  (`script/unit_editor_test/test_battle.xml`, on CA's battle benchmark map with its generals): your units (up to 8)
  against the units they were copied from. The main-menu helper starts it with `frontend.start_xml_battle`, as CA's
  main menu starts its tutorial battles, once per run. Nothing of CA's is replaced.
- Checked against the game's own scripts (round 10, second pass): main-menu mods load from `script/mod_frontend/`,
  battle mods from `script/battle/mod/`; the log switch is CA's; CA's mod loader writes `lua_mod_log.txt` under
  `%APPDATA%\The Creative Assembly\Troy\logs`, which the report reads too (errors in your mod's own scripts show
  there). Not built (decisions for the user): skipping the intro, a campaign test. Not yet seen in game; CA's crash
  report layout is not known yet. Files: `testbattle.py`, `testbattle_report.py`; `py test_testbattle.py` tests it with
  fakes. Design and the game files still to read: `docs/designs/testbattle.md`.
## Unit editor: faction colours (added by a separate AI, builder "factioncolours", round 10)

unit_colours.py. A new unit's parts take each faction's colours where the Blender add-on's masks say (its texture
sets' `_mask.dds` go into each material's `t_colour_mask_map`, as before). New: a copied unit keeps the copied unit's
own special colours (its `unit_variants_colours` rows are copied for the new unit's renamed variant; nothing when CA
has none); the build notes say which masks carry faction colour, or that none does (every faction's unit would look
the same), and flag a mask over 60% of a part (CA's armour: 1-17%); opening the editor saves `out/faction_colours.json`
(each faction's army colours from `faction_uniform_colours`) for the add-on's preview. Test: test_factioncolours.py.

## Known limits

Direct references only (variant to model chain not followed yet). Art files live in game packs, not the
Assembly Kit, so they're listed but not checked. Lua scripts, the campaign start position and map regions
aren't in the database.
