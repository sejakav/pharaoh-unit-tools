# Pharaoh unit tools

Tools for making new units for **Total War: Pharaoh Dynasties** without knowing the game's file formats: your own
models, looks and animations, built into a mod pack you can play in battle.

The goal is a tool a layperson can use: point it at a Mixamo character or a Blender model and some Mixamo clips,
and get a working unit. See the [roadmap](docs/roadmap.md) for what works today and what comes next.

## What's here

| Folder | What it is |
| --- | --- |
| `phar_scan/` | The unit editor (a local web page: `Unit Editor.bat`, `editor.py`, `editor.html`) and the toolkit behind it: unit, faction, campaign, building and battle-map creators, the game's file readers and writers, and design notes in `phar_scan/notes/`. |
| `blender_addon/tw_unit_bridge/` | **Total War Unit Bridge**, a Blender add-on (Blender 4.5+; tested on 5.3): retarget Mixamo clips onto the Total War skeleton, export models, parts, looks, far-away stand-ins and the game's own animation files. |
| `blender_addon/checks/` | The add-on's check script to run in your own Blender. |
| `examples/leopard_guard/` | The script that built the Leopard Guard test unit (a model built from scratch on CA's body). |
| `docs/` | The roadmap. |

## Setup

**The quick way (added by a separate AI, roadmap A11):**

1. **Python 3.10+** on Windows, from [python.org](https://www.python.org/downloads/). The toolkit uses the standard
   library only.
2. **Put `phar_scan` inside the game folder**, next to `data`:
   `...\steamapps\common\Total War PHARAOH DYNASTIES\phar_scan`, with `blender_addon` next to it (or in the folder
   above it).
3. **Double-click `phar_scan\Setup.bat`** (with Blender closed). It checks Python and the game folder, finds Blender
   (registry, the program that opens `.blend` files, Program Files, Steam; the newest that the add-on supports),
   installs or updates the Blender add-on in it and tells the add-on where the editor is, says where to download the
   RPFM schema if it is missing, and puts a **Pharaoh Unit Editor** shortcut on the desktop. It never changes the
   game's own files, and it is safe to run again: after an update of these tools, run it again to update the add-on.
   `py setup.py --check` only looks and reports; `--blender "C:\...\blender.exe"` and `--addon <folder or zip>` point
   it at the right ones if it guesses wrong.
4. If Setup says so, download **`schema_ph_dyn.ron`** from [rpfm-schemas](https://github.com/Frodo45127/rpfm-schemas)
   into `phar_scan/`.
5. Start the editor with the desktop shortcut (or `phar_scan/Unit Editor.bat`). It opens in your browser at
   `http://127.0.0.1:<port>`. If you closed the editor's window and the page is still open, **Restart editor for an
   open page.bat** starts it again on the same port (nothing to type), stopping an editor still running there.

**By hand:** steps 1, 2 and 4 above; then zip `blender_addon/tw_unit_bridge` and install it in Blender (Edit →
Preferences → Add-ons → Install from Disk), and set the add-on's **Unit Editor Folder** preference to `phar_scan`.

**Building while the game runs:** the editor refuses, and says so: close the game completely, then build. The game
keeps enabled mod packs open and only looks for new ones when it starts. Problems the editor shows say what to do in
plain words; the original message follows in brackets.

**Where Blender saves:** with the add-on's **Save in Library** (on by default) each unit and clip set goes into its own
folder in `<Output Folder>/library`, and the editor's sections 7 and 10 list them to pick from. Typed folders still
work.

## What's not in this repository

No game files and nothing extracted or generated from them: packs, models, textures, animations, maps, the game's
database, generated catalogues. The tools read your own install and write mods into your `data` folder. Folders
the tools fill locally (`phar_scan/out`, `battle_maps`, `caime_projects`) are listed in `.gitignore`.

## License

GNU General Public License, version 3 or (at your option) any later version (GPL-3.0-or-later), see
[LICENSE](LICENSE). Earlier commits were released under the MIT licence. Code ported from GPL-3.0-only projects
(such as MrJox's [Warscape Community Editor](https://github.com/MrJox/warscape_community_editor)) says so where it
is, and is under GPL-3.0-only.

## Authorship

The toolkit started as the owner's project. Parts were written with Claude (Anthropic's AI) in several sessions;
files and functions written that way say so in their docstrings or comments ("written by a separate AI").

Total War, Pharaoh Dynasties and their assets are trademarks and property of Creative Assembly and SEGA. This is an
unofficial fan project, not affiliated with or endorsed by them.
