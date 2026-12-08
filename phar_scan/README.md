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

## Unit editor: steps to a new unit (added by a separate AI, roadmap A10)

At the top of every new unit's page, six steps in the order to do them: 1 copy a game unit, 2 your own model,
3 its look, 4 animations, 5 unit card, 6 check and build. Each shows **done**, **needs you**, **optional** or
**have a look** (a check before building warned about it), with one line on what to do, and a **Next:** line under
them names the first step that needs you. Click a step to jump to its section, with the cursor on its first
control. The states come from the unit, what its art and clips folders hold, and the last check of the mod
(`unit_steps.py`, `POST /api/unit/steps`); nothing is changed by looking. `py test_steps.py` tests it without the game.

## Known limits

Direct references only (variant to model chain not followed yet). Art files live in game packs, not the
Assembly Kit, so they're listed but not checked. Lua scripts, the campaign start position and map regions
aren't in the database.
