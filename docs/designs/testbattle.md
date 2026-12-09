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

1. **Straight into a battle without clicking.** (a) The helper pack carries its own `battle_benchmark.xml` with your
   unit against a CA unit, so *Options, Graphics, Benchmark* is the battle (CA's benchmark is untouched in normal
   play: the helper is loaded only in test runs). (b) If the game has a start command that runs a benchmark or battle
   file (the `.benchmark` file and CA's generator will tell), the start file can say it and the game opens in the
   battle. (c) A frontend script that clicks through the custom battle screens: works without CA's battle files but
   breaks when CA changes the screens. Recommended: (a), then try (b). Needs the files listed below.
2. **Where the helper lives.** Built: in `data/` like the mod's own pack, deleted after the run (while the game runs
   the launcher would list it, unticked). Alternative: outside `data/` via an `add_working_directory` line (the
   launcher uses this for Workshop mods; unproven for our files).
3. **Skipping the intro movies** would mean changing the game's preferences file (the user's settings): not built.
4. **A campaign test** (the unit in a campaign army) needs a save or a scripted new campaign: saves are off limits, so
   not built.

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
