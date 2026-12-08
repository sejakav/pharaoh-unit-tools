# ux: safer building, one library folder, one-time setup (A5, A3, A11)

Design by a separate AI (Claude, builder "ux"), 8 Dec 2026. Reviewed by the coordinator.

## Problem

Three expert steps still sit in a layperson's path. **Building**: a build while the game runs fails with
"Pack not written: [Errno 13] Permission denied", or quietly writes a pack the game never sees; the restart .bat asks
for a port number read off the address bar; other errors name files and tables, not what to do. **Paths**: the add-on
writes to `<Output Folder>/textures` and `<Output Folder>/anims/pharaoh`, and the editor wants those paths typed into
sections 7 and 10. **Setup**: installing means zipping the add-on, finding Blender's preferences, downloading a schema
and knowing where phar_scan goes.

## What gets built

**A5 Safer building** (`phar_scan/game_state.py`, `phar_scan/plain_errors.py`, small blocks in `editor.py`).
- Before writing a pack the editor asks Windows which programs run (`tasklist`, no new dependency) and compares them
  with the `.exe` files in the game folder (so the name is read, not guessed; `Pharaoh.exe` is the fallback name).
  If the game runs, Build refuses: "The game is running. Close Total War: Pharaoh completely, then click Build again."
  Check (not Build) still works. Elsewhere than Windows the answer is "couldn't check" and the build goes on with a note.
- `Restart editor for an open page.bat` runs `editor.py --restart`: it reads the port from `out/editor_port.txt`,
  asks an editor still on that port to stop (`POST /api/shutdown` with a token from `out/editor_token.txt`, which a web
  page can't read), waits for the port, and starts there. No typing.
- Problems shown on the page go through `plain_errors.explain()`: file in use (game, launcher, RPFM), disk full,
  missing schema, missing clips or art folder, unexpected crashes. Each says what happened and what to do; the original
  text stays at the end for experts. The editor also starts with a plain message when the schema or Assembly Kit is
  missing instead of a traceback.

**A3 Shared library folder** (`blender_addon/tw_unit_bridge/library_ui.py`, `phar_scan/unit_library.py`).
- New add-on settings: *Save in Library* (on) and *Clip Set Name* (empty: the Mixamo clips folder's name, else
  `my_clips`); add-on preferences *Library Folder* (empty: `<Output Folder>/library`) and *Unit Editor Folder*
  (phar_scan; Setup fills it in).
- Export Pharaoh Unit (whole, armour, parts), Textures Only and Check Detail Levels use `library/<Export Name>/`;
  Export Pharaoh Animation and Batch Retarget's .anim files use `library/<clip set>/`. With *Save in Library* off the old
  folders are used. Each export records the library in `phar_scan/out/library.json` (a list, newest first).
- The editor reads `library.json` (or a folder set on the page) and lists what's there: units in section 7 ("From the
  library", picking the folder and the parts/whole mode), clip sets in section 10 (picking and loading them). Typed paths
  still work.

**A11 One-time setup** (`phar_scan/Setup.bat`, `phar_scan/setup.py`). Checks Python, checks the game folder
(phar_scan's parent: `data` and the game's .exe), finds Blender (registry, file association, Program Files, Steam
libraries; newest that meets the add-on's minimum), zips `blender_addon/tw_unit_bridge` (next to phar_scan, its parent,
or a path given) and runs Blender in the background to install or update it and set *Unit Editor Folder*, points at the
schema download if `schema_ph_dyn.ron` is missing, and makes a desktop shortcut to `Unit Editor.bat`. Safe to run twice
(same version: says so and skips). Writes only to Blender's user extensions, the desktop shortcut, a temp folder and
`phar_scan/out`; a guard refuses any other write inside the game folder.

## What a layperson sees

Double-click Setup.bat once. In Blender, exports land in the library without choosing folders. In the editor, sections 7
and 10 show a list ("Leopard Guard, parts, 3 models", "sword_clips, 14 clips"); pick one. Build while the game is open:
one sentence saying close the game. Restart after closing the editor window: double-click, nothing to type.

## How it's checked

Kit check 25: the add-on writes a clip, a unit's textures and (with clips) a batch into `library/<name>/`, records the
library in `out/library.json`, and with *Save in Library* off keeps the old folders. Pure-Python tests
(`phar_scan/test_ux.py`): tasklist parsing and the exe names, plain messages, the restart handshake against a real local
server, library listing, Blender discovery with a fake registry and file tree, the add-on zip, the shortcut command and
the write guard. In game: build with the game open (refused), closed (built); run Setup.bat twice.

Size S+S+S. Risks: Windows-only parts (tasklist, registry, shortcut) are tested with fakes only; Blender's
`package_install_files` in background mode is tested here on Blender 5.3 only.
