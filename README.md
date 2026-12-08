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
| `blender_addon/checks/` | The add-on's check script (17 checks) to run in your own Blender. |
| `examples/leopard_guard/` | The script that built the Leopard Guard test unit (a model built from scratch on CA's body). |
| `docs/` | The roadmap. |

## Setup

1. **Python 3.10+** on Windows (`py` on the path). The toolkit uses the standard library only.
2. **RPFM schema**: download `schema_ph_dyn.ron` from [rpfm-schemas](https://github.com/Frodo45127/rpfm-schemas)
   into `phar_scan/`.
3. **Put `phar_scan` inside the game folder**, next to `data`:
   `...\steamapps\common\Total War PHARAOH DYNASTIES\phar_scan`. The tools find the game's packs from there.
4. **Blender add-on**: zip `blender_addon/tw_unit_bridge` and install it in Blender (Edit → Preferences → Add-ons →
   Install from Disk), or drop the folder into Blender's extensions folder.
5. Start the editor with `phar_scan/Unit Editor.bat`. It opens in your browser at `http://127.0.0.1:<port>`.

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
