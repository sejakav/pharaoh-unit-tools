"""Is the game running? (roadmap A5 "Safer building", written 8 Dec 2026 by a separate AI, Claude, builder "ux".)

The editor refuses to write a pack while Total War: Pharaoh runs: the game keeps the enabled mod packs open (Windows
then refuses to replace them) and reads the pack list only when it starts (a new pack would not be seen anyway).

How it looks: Windows' own `tasklist` (no extra dependency) lists the running programs; their names are compared with
the .exe files in the game folder, so the game's program name is read from the install, not guessed. GAME_EXES is the
fallback when the folder can't be listed: Pharaoh.exe is the program the toolkit already starts for BOB builds
(map_creator.py, startpos_build.py). Anywhere but Windows, or when tasklist fails, the answer is "couldn't check".
"""
import csv
import io
import os
import subprocess
import sys

GAME_EXES = ('Pharaoh.exe',)   # the game itself (map_creator.py and startpos_build.py start GAME\Pharaoh.exe)
# Programs in the game folder that never hold a mod pack open: crash reporters and installers
NOT_THE_GAME = ('crash', 'report', 'redist', 'setup', 'unins', 'vcredist', 'dxsetup', 'launcher')


def game_exes(game_dir):
    """The game's program names: the .exe files directly in the game folder (lower case), without crash reporters and
    installers; GAME_EXES when the folder holds none."""
    try:
        names = [n for n in os.listdir(game_dir) if n.lower().endswith('.exe')]
    except OSError:
        names = []
    names = [n for n in names if not any(w in n.lower() for w in NOT_THE_GAME)]
    return sorted({n.lower() for n in names} or {n.lower() for n in GAME_EXES})


def parse_tasklist(text):
    """Program names (lower case) from `tasklist /FO CSV /NH` output."""
    out = set()
    for row in csv.reader(io.StringIO(text)):
        if row and row[0].strip().lower().endswith('.exe'):
            out.add(row[0].strip().lower())
    return out


def _tasklist():
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    r = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, timeout=15, creationflags=flags)
    if r.returncode != 0:
        raise OSError(f'tasklist ended with code {r.returncode}')
    return r.stdout.decode(sys.getfilesystemencoding() or 'mbcs', 'replace')


def game_running(game_dir, platform=None, run=None):
    """(state, names, why): state True (the game runs: names are its programs), False (it doesn't) or None (couldn't
    check: why says why). platform and run (returns tasklist's CSV text) are for tests."""
    platform = platform or sys.platform
    if not platform.startswith('win'):
        return None, [], "couldn't check whether the game is running (this check works on Windows only)"
    try:
        running = parse_tasklist((run or _tasklist)())
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        return None, [], f"couldn't check whether the game is running ({e})"
    if not running:
        return None, [], "couldn't check whether the game is running (Windows listed no programs)"
    hits = [n for n in game_exes(game_dir) if n in running]
    return bool(hits), hits, ''


RUNNING_MESSAGE = ("The game is running ({names}), so the pack was not written. Close Total War: Pharaoh completely "
                   "(quit to the desktop, not just to the main menu), then click Build again. The game keeps mod packs "
                   "open while it runs and only looks for new ones when it starts.")


def guard_build(game_dir, problems, warnings, check=None):
    """Before a pack is written: add a problem when the game runs (the build then stops), or a warning when that
    couldn't be checked. Returns the state (True, False or None). check is game_running, or a fake for tests."""
    running, names, why = (check or game_running)(game_dir)
    if running:
        problems.append(RUNNING_MESSAGE.format(names=', '.join(names)))
    elif running is None:
        warnings.append(why[0].upper() + why[1:] + '. If the game is open, close it and build again.')
    return running
