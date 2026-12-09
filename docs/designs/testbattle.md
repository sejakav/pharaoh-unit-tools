# testbattle: build, start the game, find the unit, read what broke

Design by a separate AI (Claude, builder "testbattle"), 9 Dec 2026, round 10. Reviewed by the coordinator.

## Problem

The slowest part of making a unit is the loop after Build: start the launcher, tick the mod, start the game, sit
through the intro, Battle, Custom battle, find the faction, find the unit, deploy, then find it on the field. When the
game crashes nobody says why: the editor's only words are "the crash report is in your AppData folder". The user wants
one button that builds and gets them into a battle with the unit as fast as the game allows, and that afterwards says
in plain words what broke and where. Hard limit: the editor must never change the launcher's mod list or the saves.

## What existed

- `editor.py` `run(spec, build=True)` writes `data/<mod>.pack` and returns its file list; `game_state.py` refuses a
  build while the game runs (`tasklist`); `plain_errors.py` words problems. The success message says "Enable <mod> in
  the game launcher, then look for your units in a custom battle".
- `startpos_build.py` and `map_creator.StartJob` already start the game without the launcher, as RPFM does:
  a text file in the game folder (`mod zz_map_build.pack;` then console commands such as `process_campaign_startpos`,
  `quit_after_campaign_processing;`) and `Pharaoh.exe <file>;` with the game folder as working folder. The launcher
  does the same with its own `used_mods.txt`. So the game takes **its mod list from the file named on its command
  line**: a file of our own loads exactly our packs, and the launcher's `used_mods.txt` is never written.
- `script_common.py`: mod scripts in `script/campaign/mod/` are run by CA's `lib_mod_loader.lua` (`core:load_mods`),
  each in its own pcall; a name the game already uses is skipped.

## What the game's files say (pack index, file names only; contents not yet read)

- Script environments: `script/frontend_scripted.lua`, `script/battle_scripted.lua`, `script/campaign_scripted.lua`,
  `script/all_scripted.lua`, `script/_lib/lib_mod_loader.lua`, and CA's own mod folder `script/_lib/mod/`
  (`qa_console.lua`, `qa_spawn_army.lua`, `debugging_helpers.lua`, `test_script_here.lua`). By the campaign pattern,
  `script/battle/mod/` and `script/frontend/mod/` are the battle and frontend mod folders (to confirm in the two
  `*_scripted.lua` files).
- The battle script API is documented in the game (`documentation/script/battle/`): `battle_manager`,
  `battle_alliances` / `battle_alliance` / `battle_armies` / `battle_army` / `battle_units` / `battle_unit`,
  `battle_camera`, `battle_vector`, `script_unit`. Enough to find a unit by key, count its men and move the camera.
- Prepared battles the game can load without the custom battle screen: `script/benchmarks/battle_benchmark/
  battle_benchmark.xml` + `.lua` started by `benchmarks/battle_benchmark.benchmark` (107 bytes; the graphics options'
  Benchmark button), CA's template and generator for such battles (`script/benchmarks/__battle_benchmark_template/
  battle_benchmark.xml`, `generator.py`), a QA battle `script/battle/intro_battles/qa_test/battle.xml`, and set-piece
  battles (`battle_set_pieces`, `battle_set_piece_armies*`, `battle_set_piece_frontend_groups`: rows a mod can add;
  whether Pharaoh's frontend lists them is unknown).
- Logs: CA's script library writes the script log when the data has `script/enable_console_logging` (the convention in
  CA's Warhammer-era libraries; to confirm in `all_scripted.lua` / `lib_core.lua`). Crashes go to
  `%APPDATA%\The Creative Assembly\PharaohDynasties\crash_report` (map_creator's message; contents not yet seen).

## What gets built now (safe, no decision needed)

**One button, "Test in a battle"** (header, beside Build pack). It:
1. Builds the pack exactly as Build pack does (all checks; refused while the game runs).
2. Writes a small **test helper pack** `data/unit_editor_test_helper.pack` (never ticked anywhere; rebuilt each run)
   holding only: `script/battle/mod/unit_editor_test_battle.lua`, `script/frontend/mod/unit_editor_test_frontend.lua`,
   `script/enable_console_logging` (empty). Nothing of CA's is replaced.
3. Writes our own start file `unit_editor_test_run.txt` in the game folder (`mod <mod>.pack;` and
   `mod unit_editor_test_helper.pack;`; optionally the launcher's own mod lines, read-only, see below) and starts
   `Pharaoh.exe unit_editor_test_run.txt;` from the game folder, as the map tools do. Only this mod (and the helper)
   are loaded, so other mods can't confuse the result. The page also shows that command line to copy, for anyone who
   would rather start it themselves.
4. Says what to click in the game: *Battle, Custom battle, <a faction that can field the unit> (from the unit's custom
   battle factions), add <unit name>, Start.*
5. In the battle the helper script finds every unit of this mod by key, moves the camera onto the first one at
   deployment, and writes one line per event to `unit_editor_test_log.txt` in the game folder: frontend reached,
   battle loading, units found (men, position), battle started, every 15 s the men alive, battle ended (men alive,
   kills). Every call is in a pcall; with no file access it only logs to the script log.
6. Watches the game (`game_state`, every 10 s). When it closes, it reads the logs and shows a **test report**; the
   start file and the helper pack are removed (our own files only). **Read the game's logs** does the same at any
   time (also after a game started from the launcher).

**The test report** (`testbattle_report.py`) reads only files written since the test started: our test log, the
newest `script_log*.txt` in the game folder, and files under the AppData game folder's `crash_report` and `logs`
(never `save_games`, never anything it would write). It says, in this order:
- how far the game got (started, main menu with the mod, battle loading, unit on the field, fighting, battle over);
- whether it crashed, and at which of those stages, with the likely cause for that stage (before the menu: a table in
  the pack the game can't read; while a battle loads with the unit: its model, textures or animations; during the
  fight: an attack or death clip, a sound or effect it uses);
- Lua errors from the script log, each with its file (your mod's script, CA's, or the test helper);
- any log line naming a file of the pack or a unit key, translated to the editor section that made it (model and
  textures: section 7; clips and tables: section 10; card and portrait: section 9; tables: stats).

**Also loading the launcher's mods** (a tick, off by default): copies the `mod ...;` and `add_working_directory ...;`
lines of the launcher's `used_mods.txt` into our start file. Read-only.

## Decisions for the user (not built)

1. **Straight into a battle without clicking**: answered and built in the second pass below (no CA file replaced).
2. **Where the helper lives.** Built: in `data/` like the mod's own pack, deleted after the run (while the game runs
   the launcher would list it, unticked). Alternative: outside `data/` via an `add_working_directory` line (the
   launcher uses this for Workshop mods; unproven for our files).
3. **Skipping the intro movies** would mean changing the game's preferences file (the user's settings): not built.
4. **A campaign test** (the unit in a campaign army): `frontend.start_xml_battle` can start a new campaign after the
   battle (its second argument), but a new campaign writes saves (autosaves): not built.

## Game files needed (paths from pack_index; the coordinator extracts)

`script/all_scripted.lua`, `script/battle_scripted.lua`, `script/frontend_scripted.lua`, `script/campaign_scripted.lua`,
`script/_lib/lib_mod_loader.lua`, `script/_lib/lib_header.lua`, `script/_lib/lib_core.lua`, `script/_lib/mod/*.lua`
(4 files), `script/frontend_prelude.lua`, `script/frontend_battle_tutorial_data.lua`, `benchmarks/*.benchmark` (3),
`script/benchmarks/battle_benchmark/battle_benchmark.{xml,lua}`, `script/benchmarks/__battle_benchmark_template/*`
(3, incl. `generator.py`), `script/battle/intro_battles/qa_test/{battle.xml,battle_start.lua}`,
`script/battle/default_battle/battle_start.lua`, `documentation/script/battle/{battle_manager,battle_unit,battle_camera,
battle_vector}.html`, `documentation/script/frontend/frontend.html`, `db/battle_set_pieces_tables/data__` and the other
`db/battle_set_piece_*` tables with `text/db/battle_set_pieces.loc`. From the PC (no pack): the game folder's file
names, the launcher's `used_mods.txt` (read only), the folder names under `%APPDATA%\The Creative Assembly\
PharaohDynasties\` and one `crash_report` entry's file names.

## How it's checked

`phar_scan/test_testbattle.py` (fakes, no game): the start file's lines; the launcher's lines copied and nothing else;
the helper pack's files and that it reads back; the Lua scripts name every unit key and wrap every call; the watch
with a fake process list (starts, closes, report once, our files removed, nothing else touched); the report on made-up
logs (no run, menu only, unit not in the battle, clean battle, crash while loading, crash in the fight, Lua errors, a
log line naming a pack file) and that `save_games` is never opened. All phar_scan tests and the node check.
In game (next PC check): see the report.

Size: M. Risks: a direct `Pharaoh.exe` start might be relaunched through Steam without our argument (the map tools'
runs say it works); the battle and frontend mod folders and the log switch are by analogy until the files are read.

## Second pass: checked against the game's own files (9 Dec, files from the user's game in ca_real3)

What the first pass guessed, and what CA's files say:

| Guess | CA's files | Change |
| --- | --- | --- |
| battle mods in `script/battle/mod/` | `lib_mod_loader.lua`: `/script/_lib/mod/`, `/script/battle/mod/` | none |
| main-menu mods in `script/frontend/mod/` | **`/script/mod_frontend/`** | **fixed**: `script/mod_frontend/unit_editor_test_frontend.lua` |
| `bm` exists when battle mods load | `lib_header.lua` makes `bm`, then loads the mods; `battle_manager:new()` returns the first object (docs) | none |
| script-log switch `script/enable_console_logging` | `all_scripted.lua`: `common.filesystem_lookup("/script/", "enable_console_logging")`; log `script_log_DDMMYY_HHMM.txt` in the working folder | none |
| `bm:alliances()...units()` | `alliances()` and `armies():item()` are used by CA's scripts; `army:units()` is not in the docs read | now `bm:num_alliances()`, `bm:num_armies_in_alliance()`, `bm:get_scriptunits_for_army()` (documented; `.unit` as CA's scripts use it), the old path only as fallback |
| `unit:type()` is the unit key | docs: "the unit type ... from the land_units table" | none (a new unit's land unit has its key; a changed unit's land key was already looked for) |
| `bm:time_elapsed_ms()` | not documented | **fixed**: the helper counts seconds from the start of the fight (`os.time`) |
| `camera:move_to(pos, target, 1, false, 0)`, `v()`, `repeat_callback(f, ms, name)`, phases Deployment / Deployed / Complete | as documented and used by CA | none |

Also found: CA's mod loader logs every mod script it loads or fails to load ("Failed to execute loaded mod file [...],
error is ...") to `%APPDATA%\The Creative Assembly\Troy\logs\lua_mod_log.txt` (Troy's path, kept in Pharaoh),
rewritten each time scripts start. The report now reads it: an error in the user's own campaign scripts shows there.
The test checks every game function the helper calls against CA's docs and scripts (`t_real`, with `TW_CA_REAL3`).

### Decision 1, worked out: the helper's own test battle (built, on by default, a tick turns it off)

- **CA's benchmark (option a) is not needed.** `benchmarks/battle_benchmark.benchmark` only names
  `script\benchmarks\battle_benchmark\battle_benchmark.xml`; overriding it would replace a CA file in the helper
  pack and still need the Options clicks. Better: CA's main menu starts its tutorial battles with
  **`frontend.start_xml_battle(<xml path>)`** (`frontend_prelude.lua`; `frontend.html`: "Starts a battle from xml"),
  and the battle XML format is the one of CA's benchmark and QA battles.
- So the helper pack carries a battle of its own, under a path of its own (`script/unit_editor_test/test_battle.xml`
  and `test_battle.lua`), and the main-menu helper starts it 3 s after the main menu is up. Nothing of CA's is
  replaced; the files exist only in the helper pack, which only our start file names and which is removed afterwards.
  No launcher list, preference or save is touched (no campaign follows the battle).
- The battle: CA's benchmark map, catchment, weather, camera and its two generals and factions (Tausret's
  `phar_main_bodyguard_egy_taus_khopesh_light_average`, Amenmesse's `phar_main_bodyguard_egy_amen_spear_medium_large`,
  both still in main_units), on CA's own unit places. On the player's side the mod's units (up to 8); against each
  the unit it was copied from (a changed game unit meets itself), so the fight is even and the difference is the
  user's model and clips. Men at 3/4 of main_units, as CA's benchmark sets every unit (120 -> 90, 90 -> 68). CA's
  benchmark mixes units of many factions in each army, so the user's unit can stand with Tausret whatever its faction.
- The battle script starts as CA's do (`load_script_libraries(); bm = battle_manager:new(empire_battle:new())`), which
  also loads the battle helper: camera on the unit, the log lines. The armies fight under the game's own control.
- Once per run: not again when the player returns to the main menu from the battle (`core:previous_game_mode_was_battle()`)
  or when our log already has this run's request. Then the custom battle way still works, with the same helper.
- Unknown until the PC: whether the AI side advances by itself in an XML battle without a script ordering it, and
  whether `start_xml_battle` accepts a battle from a mod pack (it reads through the game's file system, as the log
  switch does). The report says so when the battle was asked for and never loaded.
