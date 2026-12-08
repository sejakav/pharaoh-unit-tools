# Pharaoh Mod Editor: handoff for a new chat

Read this first in a new chat. It holds what the earlier chats learnt, so they don't need to be repeated.
Also read `Modding tool roadmap.md` (what's done and what's next) and `Map expansion notes.md` (the paused map work).

## Ground rules from the user (still in force)

- Keep `caime_db_support.pack` disabled in the launcher.
- Enable only one map pack at a time.
- Never save the map in the CAIME editor.
- Computer control: until 6 Dec 2026, 22:01, clicking on the PC was allowed only for setting up CAIME. Then the user asked for it to be enabled and for work to go on through the night. It is for: running the tool's `.bat` files, copying generated maps into the Assembly Kit's `raw_data` (new folders only), opening them in Terry, running BOB's export and reading its errors. Not for: the launcher's mod list, CAIME, saves, or deleting anything. Each app needs the user's approval; Terry and BOB can only be asked for while they are open (they aren't Start-menu apps). Command Prompt is click-only.
- Write plain, short user-facing text in the editor; check things before claiming them; say what's untested in game.

## What the tool is

`E:\SteamLibrary\steamapps\common\Total War PHARAOH DYNASTIES\phar_scan\`
- `Unit Editor.bat` starts `editor.py` (a small local web server) and opens `editor.html` in the browser. Despite the name it is a whole mod editor.
- It reads the game's packs directly (`packindex.py`, `dbcodec.py`, schema `schema_ph_dyn.ron`), and writes a mod pack to `data\<mod>.pack`.
- Saved mods are JSON in `phar_scan\units\<mod>.json` (the "spec"). `editor.html` builds the spec; `editor.py` `run(spec, build)` checks it and writes the pack.
- Game scripts can be extracted with `Extract game scripts.bat` (copies `script/campaign/**` and `script/_lib/**` to `out\extracted\script`). The editor reads scripts from the packs on the PC, or from `out\extracted`.
- Campaign start changes go through the Assembly Kit at `...\assembly_kit\`: the editor writes start tables (`raw_data\db\start_pos_*.xml` and a few map tables), the user runs BOB, the editor collects the new `startpos.esf` and restores the kit from `out\ak_backup`.

## Modules (one line each)

| Module | Does |
|---|---|
| editor.py / editor.html | The server and the page. API routes `/api/...`; the page's left panel lists every kind of change. The page also has Undo/Redo (`hist*` functions) and Duplicate (`dupUnit`, `dupItem`, `dupArea`) |
| unit_creator.py | New units (clone a game unit), checks, `write_pack`, `GameDB`, `fresh_int`, `_template`, `Problem` |
| unit_changer.py | Change a game unit in place (override rows; removals ship the whole table, with a clash warning) |
| faction_creator.py | Custom battle factions |
| item_creator.py | Items, titles, followers; `EffectKnowledge` (effects and scopes the game uses) |
| tech_creator.py | Technologies (= Royal Decrees in Pharaoh) |
| loading_creator.py | Loading screen tips, faction texts |
| general_creator.py | General types and campaign bodyguards |
| building_creator.py | New building chains (copies) and changes to game buildings |
| recruit_creator.py | Who recruits what, from which buildings |
| area_creator.py | Local (native) areas, copied from a game area |
| campaign_creator.py | Campaign start: owners, capitals, armies, diplomacy, AI; `XmlTable` (edits AK XML in place); `Workflow` (prepare, BOB, collect, restore) |
| map_creator.py, maphex.py, map_split.py, region_creator.py, province_creator.py, lookup_images.py, fix_map_data.py, startpos_build.py | New regions (split a region, or open unplayable land), borders, provinces, ports for new towns, the CAIME and game build of map files |
| event_creator.py | Missions, dilemmas, incidents (DB records plus `script/campaign/mod/<mod>_events.lua`) |
| deity_creator.py | Deities: bonuses per favour level, realms, names; deity rules (script patch) |
| legacy_creator.py | Ancient legacies and the court: settings trees read from the game's scripts; numbers, switches, units, factions by script patch; bundles, costs, texts by DB |
| economy_creator.py | Region economy: town resource, starting buildings, port building, starting public order |
| lua_table.py | Reads Lua table literals from CA scripts (with comments), skipping functions and expressions |
| bundle_creator.py | The mod's own effect bundles: their rows, and `expand()`, which puts a bundle's effects into every effect list that includes it (with scopes fitted to the holder) before the build |
| script_common.py | What every campaign script of a mod starts with (MOD, log, try) and the names it ships under |
| battlemap_read.py, battlemap_check.py, battlemap_draw.py | Battle maps: read a Terry map source, check it against CA's guides, draw a review page (roadmap section H) |
| battlemap_patterns.py, `Make pattern library.bat` | CA's small towns cut into reusable clusters (battlemap_patterns.json and a review page) |
| battlemap_fit.py | Fits CA's clusters into a generated town: lanes cut the ground between roads into blocks; blocks filled one at a time from the middle (along their roads and lanes, then packed from the inside by each cluster's mask) to CA's share, then yards; no overlaps; only where a cluster's own ground meets the new ground round its edge; lanes with nothing beside them dropped |
| battlemap_terrace.py | Terraces: blocks on sloping ground made level platforms; CA's cliff pieces along the steps (the writer cuts the steps and stands the pieces); hill towns via `"site": "hill"` in a brief's battle |
| battlemap_compiled.py, `Extract CA towns.bat` | CA's compiled maps from the packs (every map the game ships): pieces, plants, heights. The source of the pattern library (roadmap section H) |
| battlemap_settlement.py, battlemap_town.py | Towns without walls: the stage, and the plan (squares, streets, houses, battle logic; geometry only, no asset names) |
| battlemap_batch.py, battlemap_signature.py, `Make battle map batch.bat` | Many maps at once: the plan (one brief per battle place), the parallel run, the sameness check, the contact sheet; and the signatures (one marked feature per map) |
| battlemap_run.py, battlemap_stages.py, battlemap_terrain.py, battlemap_sites.py, battlemap_ground.py, battlemap_cover.py | The generator: the runner (brief in, map out) and its stages. `battlemap_make.py` only passes calls on to the runner |
| battlemap_model.py, battlemap_catalogue.py (+ battlemap_catalogue.json), `Build battle map catalogue.bat`, `Extract battle map assets.bat` | The agreed battle map design's first two pieces: the map model (operations, stages' own random streams, claims, the log) and the catalogue (ground types, climates with materials, cultures with their pieces). Roadmap section H |
| battlemap_paint.py, battlemap_campaign.py, battlemap_kit.py (battlemap_kits.json is no longer used), battlemap_tiff.py, battlemap_write.py, battlemap_make.py, `Make battle map.bat`, battle_briefs\ | Battle maps made by code: a painting (layers + strokes), the campaign map as its starting ground, climate kits counted from CA's sources, image files, the Terry source writer, and brief in / map out (roadmap section H). Output in battle_maps\ |
| clash_check.py | Where two parts of one mod meet in the pack: combines changes to different fields of a row, reports the rest naming both parts |
| unit_art.py | *Added 7 Dec 2026 by a separate AI (Claude, from the Unit Bridge add-on chat), not by this note's author.* A new unit's own model and textures (roadmap B7; design in `B7 custom art design - separate AI draft.md`): reads the art folder, writes model, textures, `.wsmodel`, `.material`, `.variantmeshdefinition` and the `variants` rows; page section 7 of a unit, `/api/art/check`. Untested in game |

## How changes reach the game (patterns to reuse)

- **New records**: normal DB tables in the mod pack.
- **Changing game records**: rows in `db/<table>_tables/!<mod>_overrides` (the `!` loads before the base game's `data__`), and `!<mod>_overrides.loc` for text.
- **Removing game rows**: only by shipping the whole table (`table_files`), which clashes with other mods. The editor warns; where possible offer "set to 0" instead.
- **Script-driven systems** (deities, legacies, court): the settings live in Lua tables. The mod ships `script/campaign/mod/<mod>_<system>.lua` that sets values in the game's tables when the scripts load (`patch()` at load and again in `cm:add_pre_first_tick_callback`), each wrapped in `pcall`. Instances read their templates through metatables, so template changes reach them.
- **Campaign start**: AK XML tables, then BOB. `XmlTable` keeps untouched records byte for byte. Optional AK tables (like `slot_template_to_building_superchain_junctions`) are backed up only if the kit has them.
- **Parts of a mod meeting in the pack** (`run()` in editor.py): each part of the build ends with `mark('<part name>')`, which labels the rows, removals and texts it added; `cl.resolve` then combines or reports clashes before tables with removed rows are shipped whole. **A new part of the build must call `mark()` after adding its rows**, or its clashes are reported as "another part of the mod".
- **Campaign scripts**: every generated script starts with `script_common.header()` and runs each change, callback and listener through `try()`; a new generator must do the same. Testing them: `pip install lupa` here and run them together with stand-ins for cm and core (load each file in its own pcall, then the pre-first-tick and first-tick callbacks, then FactionTurnStart and MissionSucceeded; also with the game's tables broken, to see each failure logged and the rest still work).
- **Costs**: one cost table in the page for every holder (`costTableHtml(id, options)`, `wireCosts(root)`); a new feature with costs should use it.
- **Effects**: one editor in the page for every holder (`effectsHtml(id, options)` draws a list, `wireEffects(root)` makes it work; options say where the list lives, the game's list, the catalog, and how to redraw). The server's `effect_catalog` gives each feature its effects (with `typical`, `lo`/`hi` range, `good_up`); `EffectKnowledge.advise` gives every holder the same warnings. A new feature with effects should use these, not a copy. Effect lists may also hold `{"bundle": key}` entries (the mod's own effect bundles): `run()` expands them on a copy of the spec first, so a new holder of effects must be added to `bundle_creator._holders` and to `linksTo('bundle')`.
- **Links between parts of the mod** (`linksTo` in editor.html): every place one part names another by key. Renames follow them (`followKeys`, run before each redraw and check), Remove lists and drops them (`confirmRemove`), editors show "Used by". **A new place that stores another part's key must be added to `linksTo`**, or renaming and removing will leave it pointing at nothing.
- **Undo in the page**: a snapshot of the page's lists after each change (`histParts`). **A new kind of change kept in a new page-level list must be added to `HIST_PARTS`, `histParts` and `histRestore` (and its selection to `histSel`), or Undo won't cover it.** Search boxes and open/closed branches (`_q`, `_open`…, in `UI_ONLY`) aren't changes. Opening a saved mod is one step (`hist.busy` holds recording while it loads).

## Things learnt about the game (keep)

- **Pathing**: islands of land with no route get their own pathing group and no heuristics, so the game refuses moves into them. New land must join walkable land (the editor's cut-off check).
- **Map geography**: hex ≈ (lon×69.17−1373.4, lat×60.58−930.0), row 0 at the bottom; map covers about 20–49.5°E, 15.4–42.5°N.
- **Towns on the map** (`map.hex`): each hex has a town slot: 0 = the town, 1 = its port (one land hex by the town plus 2–3 water hexes beside it). Port type follows the water: Nile, Tigris/Euphrates, or coast.
- **Slots**: `start_pos_region_slot_templates` (primary, secondary, port, infrastructure per region) → `slot_template_to_building_superchain_junctions`. A minor town's resource is its primary template `..._minor_primary_<area>_<resource>`; its secondary template is region-specific. `campaign_map_settlements.production_type` is only the resource icon. Starting buildings are in `start_pos_settlements` (primary_building, building1-5, port_building, infrastructure1-5). Population and wealth are uniform defaults, unused.
- **Recruitment in a mod** is said in three places: a unit's own recruitment (`recruit`), a building's level units (`levels[].units`) and a local area's swaps (`areas[].units`). The page shows each in the others (`recruitElsewhere`, `viaUnits` in editor.html); the build checks them together (`recruit_creator.agreement`).
- **Recruitment**: `building_units_allowed`, `units_to_groupings_military_permissions`; availability through `building_chain_availabilities` → `building_chain_availability_sets`. Faction variants of a building share a superchain.
- **Costs**: `resource_costs` → `resource_cost_pooled_resource_junctions` (amounts negative; factor = `pooled_resource_factor_junctions.unique_id`).
- **Events**: payload formats like `RESOURCE[troy_gold];FACTOR[troy_resource_factor_events];AMOUNT[100]`; an effect bundle used as a payload needs a `cdir_events_payloads` row; a choice with nothing gets `TEXT_DISPLAY` `LOOKUP[dummy_do_nothing]`. Pharaoh shows a dilemma only in that faction's turn (`cm:trigger_dilemma` checks `whose_turn_is_it`). Checked against Pharaoh's `lib_campaign_manager.lua` and `lib_campaign_mission_manager.lua`.
- **Deities**: `script/campaign/phar_local_deities.lua`, table `deities.config` and `deities.gods`; 3 favour levels (0, 300, 800); devoted armies from level II; Aten builds his bonuses from other gods'.
- **Legacies**: `script/campaign/ancient_legacies/*`; **court**: `script/campaign/court/*` (`court.config`, `court.position_templates`, `court.<x>_court.config.available_positions`, intrigues, plots, AI).
- **Battle maps, how to work**: the user wants a system that makes many maps (height variation, settlements, terrain modifiers like mud), and wants the code designed before it is built. The agreed design is in roadmap section H: follow it, and don't polish single sample maps. Each culture has its own assets: keep climate and culture as separate keys everywhere.
- **Battle map model and catalogue**: nothing changes a map except `MapModel.apply(op, stage)`. A new kind of change is an `_op_<name>` method (or a brush in `battlemap_paint.py`); a stage never calls another stage, it posts a claim. Only `battlemap_catalogue.py` may name a CA asset; a new culture goes in its `CULTURES`, a new material in `MATERIALS`. Buildings are checked against the map's culture when placed.
- **Battle map stages**: a stage is `design(model, plan, catalogue, rng) -> [operations]` listed in `battlemap_stages.STAGES`; it changes nothing itself and never calls another stage. It gets its chance only from the rng passed in. What the user may set goes in the brief and is read from `plan`; anything a stage decides that must stay fixed on the next run is written back into the brief by `battlemap_run.make` (as the battles' centres are).
- **Judge towns against CA's own in Terry, not against the validator.** The first town passed every check and still looked nothing like a town. The bar for a generated minor town is CA's `phar_minor_settlement/phar_anatolian_hit_low_360_01_14x10`; the approved design and its order are in the roadmap. Show the user a map in Terry after each step.
- **Standing buildings on the ground**: never clamp a house or prefab and never put a prefab's origin on the ground without its base. A prefab's pieces store heights from its origin (`phar_hit_small_poor_10`'s start 14.96 m above it). The settlement stage gives each object its `box` and `base` (`catalogue.base`); the writer levels the ground under it and stands it (`battlemap_write.seat`, `objects_into`). Grass grows from the texture blend alone: a square or yard needs the climate's bare material (`catalogue.bare_material`), claimed with the `bare` need.
- **Towns**: `battlemap_town.py` names no CA asset and writes nothing; sizes and distances in it are CA's own (measured from the logic prefabs) and say so. The entry node's type name `SANT_ENTRY` is inferred, not seen: say so until Terry confirms it. After changing the footprint reader, the catalogue must be built again on the PC (`Build battle map catalogue.bat`); the copy shipped on 7 Dec was patched here with the 26 Trojan houses and the burn list only.
- **Battle map signatures**: a new one is an entry in `battlemap_signature.SIGNATURES` (words, recipes it suits, what the climate must have, weight) plus a branch in `terrain()` or `tune()`. Bump `battlemap_run.VERSION` when a change makes old briefs give different maps (the batch then remakes them).
- **Battle map generator**: a new brush is a `_b_<name>` method in `battlemap_paint.py` (its settings are its arguments; it must draw only from the `rng` it is given, so the same strokes give the same map). A new layer goes in `MASKS`, then in `battlemap_write.blend_image` or `plants_layer`. A new kind of battle needs its layout in `battlemap_make`, its entities in `battlemap_write.logic_layer`, and must pass `battlemap_check`. Maps go to `phar_scan\battle_maps`; a copy goes into `assembly_kit\raw_data` only as new folders and with the user's go-ahead, never over CA's own.
- **Battle maps**: see roadmap section H for the file layout. In a `.layer`, a shape's points are local: map x = position.x + x, map z = position.z + y, turned by the yaw in `rotation` (the reader's `_matrix`, confirmed on CA's rotated nodes); children under a "Transform" association are relative to their parent. CA's own Memphis repeats 23 ids among art entities and has many streets under the guide's 32 m, so those are notes, not problems.
- **Royal decrees are technologies** (the tech screen is called Royal Decrees).

## Testing without the game (how the earlier chats did it)

The chat's workspace is separate from the PC. The earlier chats copied the needed game files in and ran the editor there:
- Packs needed: `data\data_db.pack` and `data\local_en.pack`, the schema, the Assembly Kit `raw_data\db` start tables and `map.hex`, and `out\extracted` scripts. They were put under `/tmp/game` laid out like the game folder, with `phar_scan` inside, and the editor run as `python3 editor.py 8765 --no-browser`.
- Pages were driven with Playwright (headless Chromium) to click through the editor; generated Lua was run against the game's real tables with `lupa`.
- Also needed (6 Dec, #18): `out\requirements_profile.json` from the PC (otherwise the editor tries to rebuild it from the Assembly Kit). Unit card art is in `ui.pack` (4 GB), so for tests make empty loose files `data/ui/units/{icons,icons_medium,icons_big}/<unit_card>.png` and delete `out/pack_index.json.gz` so it is rebuilt with them. `out\ak_backup\*.xml` (untouched copies of the kit's start tables) can stand in for `assembly_kit/raw_data/db` for region areas, but the campaign-start check needs more of the kit (`start_pos_diplomacy`…).
- Model and catalogue tests: `bm/test_model.py` (48 checks). They need the game's tables (`data_db.pack` in the workspace's `data`) and the list of every file in the packs (the PC's `out\pack_index.json.gz`).
- Town tests: `bm/test_town.py` (46 checks). `bm/logic_prefab.py` reads CA's compiled logic prefabs (`prefabs/*_logic.bmd`).
- Pattern tests: `bm/test_patterns.py` (10 checks): needs a few towns' compiled files (bmd_data.bin, tree_list.bin, hf_height_map.data) under `out\extracted`.
- Compiled map tests: `bm/test_compiled.py` (11 checks; also the ground textures: names, orientation, channel order): the reader against the Hittite town's source. Needs that town's compiled files from the PC's `out\extracted\terrain\tiles\battle\phar_minor_settlement`.
- Terrace tests: `bm/test_terrace.py` (12 checks): a hill town (on a hill, platforms level, cliff pieces faced the right way, reaching below the lower ground, every high step faced) and a gentle town with few terraces.
- Cluster town tests: `bm/test_fit.py` (16 checks; also CA's share of houses, yards, edges within 2 m, CA's ground textures painted, no piece over 10 m up, CA's street ground along every road): a Hittite and an Egyptian town built from the pattern library (no overlaps, the right culture's clusters, pieces at CA's height above the new ground, plants written, no findings). Needs `battlemap_patterns.json`. The town, ground, run and batch tests switch the library off (`battlemap_settlement._library` returns `([], [])`), so they test the fallback of single houses.
- Ground tests: `bm/test_ground.py` (20 checks): prefab bases and grass rules, standing buildings on level ground, bare squares, and the ground check catching a raised, a sunk and a grassed map. They need the house prefabs from the PC's `out\extracted\prefabs` and its grass rules (`out\extracted\terrain\vegetation`).
- Staged generator tests: `bm/test_run.py` (37 checks, about 6 minutes); `bm/test_batch.py` (32 checks: plan, signatures, batch run, sameness). `bm/test_make.py` belongs to the first version and no longer runs.
- Battle map generator tests of the first version lived in the workspace (`bm/test_make.py`, 58 checks; `bm/sheet.py` drafts several places side by side). They need the campaign files from `out\extracted\terrain` (heights, ground textures, battle locations), the three CA tile sources with their art layers and height images, and the battle folders of `claude_canyon_01` and `phar_anatolian_hit_high_360_01_14x10`. numpy and tifffile are used only as independent readers; the tool itself must run with them blocked (the last test does that).
- Battle map sources: the user granted read access to `assembly_kit\raw_data` and `assembly_kit\Documentation` (6 Dec). Copy the `.terry` and `.layer` files (and the height `.tif` for shading) of a map to test the battlemap modules; CA's height images are LZW TIFFs (Pillow reads them here).
- The Assembly Kit's start tables (`assembly_kit\raw_data\db\start_pos_*.xml`, 39 files, 4 MB) are needed for the event editor and the campaign-start checks; the user granted read access to `assembly_kit\raw_data` on 6 Dec. Copy them, never write there.
- Building a pack also saves the spec to `units\<mod>.json`, so a test build overwrites that saved mod in the test copy.
- Nothing has been tested in the game itself yet for most features (see below).

## Not yet tried in the game

Provinces and borders, the joined land test, recruitment, local areas, costs, changed units, diplomacy and AI, generals, buildings, events, deities and deity rules, legacies, court, region economy and ports. In-game reports from the user are the next source of truth.

## Next steps (the user's choice)

The plan the user set on 6 Dec 2026 is section G of `Modding tool roadmap.md` (consolidate and make features work together first, then depth; ease of use later; new campaign factions last). Ask the user which item to do next.

Remaining roadmap items: #1 campaign factions, #7 unit appearance, #10 area carver, #11 battle maps for new towns, #12 renaming, #15 effect bundles, #16 compatibility check, #17 publishing checklist; the town and economy panel for new regions; and the paused map expansion work (open the unplayable land, matched to real geography).
