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

## Known limits

Direct references only (variant to model chain not followed yet). Art files live in game packs, not the
Assembly Kit, so they're listed but not checked. Lua scripts, the campaign start position and map regions
aren't in the database.
