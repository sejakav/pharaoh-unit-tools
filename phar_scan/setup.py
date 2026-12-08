"""One-time setup for the Pharaoh unit tools (roadmap A11). Double-click Setup.bat, or run: py setup.py

Written 8 Dec 2026 by a separate AI (Claude, builder "ux"), not by this toolkit's author.

What it does, in order, and safe to run again at any time (each step checks before it changes anything):
  1. checks Python (3.10 or later);
  2. checks the game folder: phar_scan's parent, with the game's data folder and its program;
  3. finds Blender: out/blender_path.txt if you made one, Blender's installer entries in the registry, the .blend file
     association, Program Files, and Steam libraries (Blender from Steam); the newest that meets the add-on's minimum;
  4. installs or updates the Total War Unit Bridge add-on in that Blender: zips blender_addon/tw_unit_bridge (next to
     phar_scan, in the folder above it, or the path given with --addon; a tw_unit_bridge*.zip works too) and runs Blender
     in the background with a small script that installs and enables it and tells it where the unit editor is (so the
     editor lists what Blender exports, roadmap A3);
  5. says where to get the RPFM schema (schema_ph_dyn.ron) if it is missing;
  6. makes a desktop shortcut to Unit Editor.bat.

It never touches CA's files: everything it writes goes to Blender's own user folder (through Blender), the desktop
shortcut, a temporary folder, or phar_scan/out (blender_path.txt, setup.json). write_guard() refuses any other path
inside the game folder.

    py setup.py [--addon PATH] [--blender PATH] [--no-shortcut] [--check]

--check only looks and reports; it installs and writes nothing.
The logic is plain functions with the paths, registry and programs passed in, so it is tested without Windows
(test_ux.py).
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.dirname(HERE)
OUT = os.path.join(HERE, 'out')
SCHEMA_NAME = 'schema_ph_dyn.ron'
SCHEMA_URL = 'https://github.com/Frodo45127/rpfm-schemas'
ADDON_ID = 'tw_unit_bridge'
ADDON_MODULE = 'bl_ext.user_default.' + ADDON_ID
SHORTCUT_NAME = 'Pharaoh Unit Editor.lnk'
MIN_PYTHON = (3, 10)


class SetupError(Exception):
    pass


# ---------------------------------------------------------------- safety
def _inside(path, folder):
    p, f = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return p == f or p.startswith(f.rstrip('\\/') + os.sep)


def write_guard(path, game=GAME, here=HERE):
    """Raise if setup would write path inside the game folder anywhere but phar_scan/out: CA's files are never touched."""
    if _inside(path, game) and not _inside(path, os.path.join(here, 'out')):
        raise SetupError(f'refusing to write {path}: setup writes nothing in the game folder outside phar_scan\\out')
    return path


def write_text(path, text, game=GAME, here=HERE):
    write_guard(path, game, here)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)


# ---------------------------------------------------------------- 1, 2: Python and the game
def check_python(version=None):
    v = tuple((version or sys.version_info)[:3])
    if v[:2] < MIN_PYTHON:
        return False, (f"Python {'.'.join(map(str, v))} is too old: the tools need {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or "
                       "later. Install the newest Python from https://www.python.org/downloads/ (tick \"Add python.exe "
                       "to PATH\"), then run Setup.bat again.")
    return True, f"Python {'.'.join(map(str, v))}"


def check_game(game):
    """(ok, message): the game folder holds data/ and the game's program."""
    sys.path.insert(0, HERE)
    import game_state
    if not os.path.isdir(os.path.join(game, 'data')):
        return False, (f"{game} has no data folder, so phar_scan is not inside the game folder. Move the phar_scan "
                       "folder into the game folder (Steam: right-click Total War: PHARAOH DYNASTIES, Manage, Browse "
                       "local files), then run Setup.bat from there.")
    present = {x.lower() for x in os.listdir(game)}
    exes = [n for n in game_state.game_exes(game) if n in present]
    if not exes:
        return True, f"game folder {game} (its data folder is there; no {', '.join(game_state.GAME_EXES)} found next to it)"
    return True, f"game folder {game} ({', '.join(exes)})"


# ---------------------------------------------------------------- 3: Blender
def _version_from_name(path):
    m = re.search(r'Blender[ _-]?(\d+)\.(\d+)', path, re.I)
    return (int(m.group(1)), int(m.group(2))) if m else None


def blender_version(path, run=None):
    """(major, minor) of a blender.exe: from its folder name (Blender 4.5), else by asking it (blender --version)."""
    v = _version_from_name(path)
    if v:
        return v
    try:
        text = (run or _run_version)(path)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'Blender (\d+)\.(\d+)', text or '')
    return (int(m.group(1)), int(m.group(2))) if m else None


def _run_version(path):
    r = subprocess.run([path, '--version'], capture_output=True, timeout=60,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return r.stdout.decode('utf-8', 'replace')


def _reg_query_windows(root, key, value):
    import winreg
    roots = {'HKLM': winreg.HKEY_LOCAL_MACHINE, 'HKCU': winreg.HKEY_CURRENT_USER, 'HKCR': winreg.HKEY_CLASSES_ROOT}
    out = []
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(roots[root], key, 0, winreg.KEY_READ | view) as k:
                out.append(winreg.QueryValueEx(k, value)[0])
        except OSError:
            pass
    return out


def _reg_subkeys_windows(root, key):
    import winreg
    roots = {'HKLM': winreg.HKEY_LOCAL_MACHINE, 'HKCU': winreg.HKEY_CURRENT_USER}
    out = []
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(roots[root], key, 0, winreg.KEY_READ | view) as k:
                i = 0
                while True:
                    try:
                        out.append(winreg.EnumKey(k, i)); i += 1
                    except OSError:
                        break
        except OSError:
            pass
    return out


class Registry:
    """The registry, as setup reads it. Tests pass a fake with the same two methods."""
    def values(self, root, key, value):
        return _reg_query_windows(root, key, value) if os.name == 'nt' else []

    def subkeys(self, root, key):
        return _reg_subkeys_windows(root, key) if os.name == 'nt' else []


def steam_libraries(steam_dir):
    """Every Steam library folder listed in steamapps/libraryfolders.vdf (and Steam's own folder)."""
    libs = [steam_dir] if steam_dir else []
    vdf = os.path.join(steam_dir or '', 'steamapps', 'libraryfolders.vdf')
    try:
        text = open(vdf, encoding='utf-8', errors='replace').read()
    except OSError:
        return libs
    for m in re.finditer(r'"path"\s+"([^"]+)"', text):
        libs.append(m.group(1).replace('\\\\', '\\'))
    return libs


def blender_candidates(env=None, reg=None, game=GAME, out=OUT):
    """[(path, how found)] of blender.exe files that exist, best guesses first, no duplicates."""
    env = os.environ if env is None else env
    reg = reg or Registry()
    found = []

    def add(p, how):
        p = (p or '').strip().strip('"')
        if p and os.path.isfile(p) and all(os.path.normcase(p) != os.path.normcase(q) for q, _ in found):
            found.append((p, how))

    try:
        add(open(os.path.join(out, 'blender_path.txt'), encoding='utf-8').read(), 'out\\blender_path.txt')
    except OSError:
        pass
    for root in ('HKLM', 'HKCU'):   # Blender's installer (MSI): its own key (two levels deep), and Windows' uninstall list
        keys = [r'SOFTWARE\BlenderFoundation']
        keys += [keys[0] + '\\' + a for a in reg.subkeys(root, keys[0])]
        keys += [k + '\\' + b for k in keys[1:] for b in reg.subkeys(root, k)]
        for k in keys:
            for d in reg.values(root, k, 'Install_Dir'):
                add(os.path.join(d, 'blender.exe'), 'registry')
        un = r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
        for sub in reg.subkeys(root, un):
            if any(str(n).lower().startswith('blender') for n in reg.values(root, un + '\\' + sub, 'DisplayName')):
                for d in reg.values(root, un + '\\' + sub, 'InstallLocation'):
                    add(os.path.join(d, 'blender.exe'), 'registry')
    for cmd in reg.values('HKCR', r'blendfile\shell\open\command', ''):   # what opens .blend files
        m = re.match(r'\s*"([^"]+\.exe)"|\s*(\S+\.exe)', cmd or '', re.I)
        if m:
            add(m.group(1) or m.group(2), '.blend file association')
    for var in ('ProgramFiles', 'ProgramW6432', 'ProgramFiles(x86)'):
        base = env.get(var)
        if base:
            for p in glob.glob(os.path.join(base, 'Blender Foundation', 'Blender*', 'blender.exe')):
                add(p, 'Program Files')
    steam = [s for s in reg.values('HKCU', r'Software\Valve\Steam', 'SteamPath')]
    steam += reg.values('HKLM', r'SOFTWARE\Valve\Steam', 'InstallPath')
    libs = []
    common = os.path.dirname(game)   # the game itself sits in <library>\steamapps\common
    if os.path.basename(common).lower() == 'common':
        libs.append(os.path.dirname(os.path.dirname(common)))
    for s in steam:
        libs += steam_libraries(s)
    for lib in libs:
        add(os.path.join(lib, 'steamapps', 'common', 'Blender', 'blender.exe'), 'Steam')
    return found


def pick_blender(cands, minimum, version_of=blender_version):
    """(path, version, how, too_old): the newest Blender at or above minimum; too_old lists those below it."""
    best, old = None, []
    for p, how in cands:
        v = version_of(p)
        if v is None:
            continue
        if v < minimum:
            old.append((p, v))
        elif best is None or v > best[1]:
            best = (p, v, how)
    return (best + (old,)) if best else (None, None, None, old)


# ---------------------------------------------------------------- 4: the add-on
def find_addon(here=HERE, given=None):
    """The add-on to install: a folder holding blender_manifest.toml, or a .zip. None when there is none."""
    cands = []
    if given:
        cands.append(given)
    for base in (os.path.dirname(here), here):
        cands.append(os.path.join(base, 'blender_addon', ADDON_ID))
        cands.append(os.path.join(base, ADDON_ID))
        cands += sorted(glob.glob(os.path.join(base, ADDON_ID + '*.zip')), reverse=True)
    for c in cands:
        if os.path.isdir(c) and os.path.isfile(os.path.join(c, 'blender_manifest.toml')):
            return c
        if os.path.isdir(c) and os.path.isfile(os.path.join(c, ADDON_ID, 'blender_manifest.toml')):
            return os.path.join(c, ADDON_ID)
        if os.path.isfile(c) and c.lower().endswith('.zip') and manifest_of(c):
            return c
    return None


def manifest_of(path):
    """The add-on's blender_manifest.toml text (from a folder or a zip), or ''."""
    try:
        if os.path.isdir(path):
            return open(os.path.join(path, 'blender_manifest.toml'), encoding='utf-8').read()
        with zipfile.ZipFile(path) as z:
            n = next((n for n in z.namelist() if n.endswith('blender_manifest.toml')), None)
            return z.read(n).decode('utf-8') if n else ''
    except (OSError, zipfile.BadZipFile, KeyError):
        return ''


def manifest_value(text, key):
    m = re.search(rf'^\s*{key}\s*=\s*"([^"]*)"', text or '', re.M)
    return m.group(1) if m else ''


def version_tuple(s):
    return tuple(int(x) for x in re.findall(r'\d+', s or '')[:3]) or (0,)


def make_zip(src, dest):
    """Zip an add-on folder as Blender installs it (the folder at the top, no __pycache__); a .zip is used as it is."""
    if os.path.isfile(src):
        return src
    with zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED) as z:
        top = os.path.basename(src.rstrip('\\/'))
        for root, dirs, files in os.walk(src):
            dirs[:] = sorted(d for d in dirs if d != '__pycache__')
            for f in sorted(files):
                if f.endswith('.pyc'):
                    continue
                full = os.path.join(root, f)
                z.write(full, os.path.join(top, os.path.relpath(full, src)).replace('\\', '/'))
    return dest


# Runs inside Blender (blender -b --python-exit-code 3 -P this -- <zip> <phar_scan>). Prints one line "TWSETUP {json}".
INSTALL_SCRIPT = r'''
# Written by phar_scan/setup.py (roadmap A11, a separate AI): installs the Total War Unit Bridge add-on.
import json, os, sys
import bpy, addon_utils
argv = sys.argv[sys.argv.index("--") + 1:]
zip_path, phar_scan = argv[0], argv[1]
MOD = "bl_ext.user_default.tw_unit_bridge"
res = {"before": "", "after": "", "legacy": [], "prefs": False, "saved": False}
base = bpy.utils.user_resource("EXTENSIONS", path="user_default")
def version():
    try:
        t = open(os.path.join(base, "tw_unit_bridge", "blender_manifest.toml"), encoding="utf-8").read()
        return next((l.split('"')[1] for l in t.splitlines() if l.strip().startswith("version")), "")
    except OSError:
        return ""
res["before"] = version()
res["legacy"] = [m.__name__ for m in addon_utils.modules() if m.__name__ in ("tw_unit_bridge", "tw_bridge")]
r = bpy.ops.extensions.package_install_files(filepath=zip_path, repo="user_default", enable_on_install=True)
res["install"] = sorted(r)
res["after"] = version()
addon = bpy.context.preferences.addons.get(MOD)
res["enabled"] = addon is not None
prefs = getattr(addon, "preferences", None) if addon else None
if prefs is not None and hasattr(prefs, "phar_scan_folder"):
    prefs.phar_scan_folder = phar_scan
    res["prefs"] = True
bpy.ops.wm.save_userpref()
res["saved"] = True
print("TWSETUP " + json.dumps(res))
'''


def parse_install_output(text):
    for line in (text or '').splitlines():
        if line.startswith('TWSETUP '):
            try:
                return json.loads(line[8:])
            except ValueError:
                return None
    return None


def install_command(blender, script, zip_path, phar_scan):
    return [blender, '-b', '--python-exit-code', '3', '-P', script, '--', zip_path, phar_scan]


def install_addon(blender, addon, phar_scan=HERE, run=None, tmp=None):
    """Install or update the add-on in Blender. Returns the TWSETUP result dict; raises SetupError."""
    tmp = tmp or tempfile.mkdtemp(prefix='twsetup_')
    os.makedirs(tmp, exist_ok=True)
    zip_path = make_zip(addon, os.path.join(tmp, ADDON_ID + '.zip'))
    script = os.path.join(tmp, 'install_tw_unit_bridge.py')
    with open(script, 'w', encoding='utf-8') as fh:
        fh.write(INSTALL_SCRIPT)
    cmd = install_command(blender, script, zip_path, phar_scan)
    if run is None:
        r = subprocess.run(cmd, capture_output=True, timeout=600, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        code, text = r.returncode, r.stdout.decode('utf-8', 'replace') + r.stderr.decode('utf-8', 'replace')
    else:
        code, text = run(cmd)
    res = parse_install_output(text)
    if code != 0 or res is None:
        tail = '\n'.join(text.strip().splitlines()[-8:])
        raise SetupError(f'Blender could not install the add-on (exit code {code}). Its last lines:\n{tail}')
    return res


# ---------------------------------------------------------------- 6: the desktop shortcut
def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def shortcut_command(target, workdir, icon='', name=SHORTCUT_NAME):
    """The PowerShell that makes (or remakes) the desktop shortcut and prints its path. Desktop folder from Windows
    itself, so a desktop moved to OneDrive works."""
    ps = ("$d = [Environment]::GetFolderPath('Desktop'); "
          f"$p = Join-Path $d {_ps_quote(name)}; "
          "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($p); "
          f"$s.TargetPath = {_ps_quote(target)}; $s.WorkingDirectory = {_ps_quote(workdir)}; "
          "$s.Description = 'Total War: Pharaoh unit editor (phar_scan)'; "
          + (f"$s.IconLocation = {_ps_quote(icon + ',0')}; " if icon else '')
          + "$s.Save(); Write-Output $p")
    return ['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', ps]


def make_shortcut(here=HERE, game=GAME, run=None):
    target = os.path.join(here, 'Unit Editor.bat')
    icon = next((os.path.join(game, n) for n in ('Pharaoh.exe',) if os.path.isfile(os.path.join(game, n))), '')
    cmd = shortcut_command(target, here, icon)
    if run is None:
        r = subprocess.run(cmd, capture_output=True, timeout=60, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        code, text = r.returncode, r.stdout.decode('utf-8', 'replace').strip() or r.stderr.decode('utf-8', 'replace')
    else:
        code, text = run(cmd)
    if code != 0:
        raise SetupError(f'the desktop shortcut was not made ({text.strip()[:200]})')
    return text.strip().splitlines()[-1] if text.strip() else ''


# ---------------------------------------------------------------- the whole run
def running_programs():
    sys.path.insert(0, HERE)
    import game_state
    try:
        return game_state.parse_tasklist(game_state._tasklist()) if os.name == 'nt' else set()
    except (OSError, subprocess.SubprocessError):
        return set()


def main(argv=None, here=HERE, game=GAME, env=None, reg=None, running=None, install=install_addon, shortcut=make_shortcut,
         say=print):
    ap = argparse.ArgumentParser(description='One-time setup for the Pharaoh unit tools.')
    ap.add_argument('--addon', help='the add-on folder (tw_unit_bridge) or its .zip, if it is not next to phar_scan')
    ap.add_argument('--blender', help='blender.exe to install into, if setup does not find the right one')
    ap.add_argument('--no-shortcut', action='store_true', help='make no desktop shortcut')
    ap.add_argument('--check', action='store_true', help='only look and report; install and write nothing')
    a = ap.parse_args(argv)
    out = os.path.join(here, 'out')
    done, todo = [], []

    ok, msg = check_python()
    say(('OK    ' if ok else 'STOP  ') + msg)
    if not ok:
        return 1
    ok, msg = check_game(game)
    say(('OK    ' if ok else 'STOP  ') + msg)
    if not ok:
        return 1

    # the add-on and Blender
    addon = find_addon(here, a.addon)
    want = manifest_value(manifest_of(addon), 'version') if addon else ''
    minimum = version_tuple(manifest_value(manifest_of(addon), 'blender_version_min'))[:2] if addon else (4, 2)
    if a.blender:
        cands = [(a.blender, '--blender')] if os.path.isfile(a.blender) else []
        if not cands:
            say(f'STOP  there is no {a.blender}')
            return 1
    else:
        cands = blender_candidates(env, reg, game, out)
    blender, bver, how, too_old = pick_blender(cands, minimum)
    if blender:
        say(f"OK    Blender {bver[0]}.{bver[1]}: {blender} (found in {how})")
    else:
        old = '; '.join(f'{p} is {v[0]}.{v[1]}' for p, v in too_old)
        say(f"TODO  Blender {minimum[0]}.{minimum[1]} or later was not found{' (' + old + ')' if old else ''}. Install it "
            "from https://www.blender.org/download/ (or from Steam), then run Setup.bat again. If it is installed "
            "somewhere unusual, run: py setup.py --blender \"C:\\path\\to\\blender.exe\"")
        todo.append('Blender')
    if not addon:
        say("TODO  the Total War Unit Bridge add-on was not found: setup looks for blender_addon\\tw_unit_bridge next to "
            "phar_scan or in the folder above it, or a tw_unit_bridge*.zip there. Copy it there, or run: "
            "py setup.py --addon \"C:\\path\\to\\tw_unit_bridge\"")
        todo.append('add-on')
    if blender and addon:
        running = running_programs() if running is None else running
        if 'blender.exe' in running:
            say('STOP  Blender is open. Close every Blender window (Blender saves its preferences when it closes, '
                'which would undo the install), then run Setup.bat again.')
            return 1
        if a.check:
            say(f'INFO  would install the add-on {want} from {addon} into that Blender')
        else:
            say(f'...   installing the add-on {want} into Blender (in the background, up to a minute)...')
            try:
                res = install(blender, addon, here)
            except SetupError as e:
                say(f'STOP  {e}')
                return 1
            before, after = res.get('before') or '', res.get('after') or ''
            what = (f'installed {after}' if not before else f'updated {before} to {after}' if before != after
                    else f'reinstalled {after} (it was already this version)')
            if res.get('enabled') and after:
                say(f"OK    Total War Unit Bridge {what}, enabled" + ('' if res.get('prefs') else
                    ' (this version has no Unit Editor Folder setting; the editor learns the library when you set it '
                    'on its page)'))
                done.append('add-on')
            else:
                say(f"STOP  Blender ran but the add-on is not enabled ({json.dumps(res)}). Open Blender, Edit, "
                    "Preferences, Add-ons, and look for Total War Unit Bridge.")
                return 1
            if res.get('legacy'):
                say('NOTE  an older copy installed the old way is also in Blender (' + ', '.join(res['legacy']) + '). '
                    'Turn it off in Edit, Preferences, Add-ons, so only one Total War Unit Bridge is active.')
            if not os.path.isfile(os.path.join(out, 'blender_path.txt')):   # the unit card renderer uses the same Blender
                write_text(os.path.join(out, 'blender_path.txt'), blender, game, here)

    # the schema
    schema = os.path.join(here, SCHEMA_NAME)
    if os.path.isfile(schema):
        say(f'OK    {SCHEMA_NAME} is in phar_scan')
    else:
        say(f'TODO  download {SCHEMA_NAME} from {SCHEMA_URL} (the file {SCHEMA_NAME}) and put it in {here}. The editor '
            'reads the game\'s tables with it.')
        todo.append('schema')

    # the shortcut
    if a.no_shortcut or a.check:
        say('INFO  no desktop shortcut made' + (' (--check)' if a.check else ''))
    elif os.name != 'nt' and shortcut is make_shortcut:
        say('INFO  no desktop shortcut: this is not Windows')
    else:
        try:
            p = shortcut(here, game)
            say(f'OK    desktop shortcut: {p or SHORTCUT_NAME} (starts Unit Editor.bat)')
            done.append('shortcut')
        except SetupError as e:
            say(f'NOTE  {e}. Start the editor with Unit Editor.bat in phar_scan instead.')

    if not a.check:
        write_text(os.path.join(out, 'setup.json'), json.dumps(
            {'blender': blender or '', 'addon': addon or '', 'addon_version': want, 'done': done, 'todo': todo,
             'by': 'phar_scan/setup.py (a separate AI)'}, indent=1), game, here)
    say('')
    say('All set. Start the editor with the desktop shortcut or Unit Editor.bat.' if not todo else
        'Almost: do the TODO steps above, then run Setup.bat again (it is safe to run as often as you like).')
    return 0 if not todo else 2


if __name__ == '__main__':
    sys.exit(main())
