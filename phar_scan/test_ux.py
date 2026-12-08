"""Self-test of safer building (A5), the shared library folder (A3, editor side) and the one-time setup (A11).

Written 8 Dec 2026 by a separate AI (Claude, builder "ux"), not by this toolkit's author. Pure Python, no game files
and no Windows needed: the Windows parts (tasklist, the registry, the desktop shortcut, Blender) are passed in as fakes.
It writes only into a temporary folder and starts a local web server on a free port for the restart handshake.

    py test_ux.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import zipfile
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import game_state, plain_errors, editor_control, unit_library, setup   # noqa: E402

RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


def touch(path, data=b'x'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())
    return path


# ---------------------------------------------------------------- A5: is the game running?
def t_game_state(tmp):
    game = os.path.join(tmp, 'game')
    touch(os.path.join(game, 'Pharaoh.exe')); touch(os.path.join(game, 'CrashReporter.exe'))
    touch(os.path.join(game, 'vcredist_x64.exe')); os.makedirs(os.path.join(game, 'data'))
    check('game programs read from the game folder', game_state.game_exes(game) == ['pharaoh.exe'], game_state.game_exes(game))
    check('fallback name when the folder has none', game_state.game_exes(os.path.join(tmp, 'nowhere')) == ['pharaoh.exe'])
    csv_text = ('"System Idle Process","0","Services","0","8 K"\r\n"explorer.exe","4321","Console","1","90,000 K"\r\n'
                '"Pharaoh.exe","999","Console","1","5,000,000 K"\r\n')
    check('tasklist output parsed', game_state.parse_tasklist(csv_text) == {'explorer.exe', 'pharaoh.exe'})
    st = game_state.game_running(game, 'win32', lambda: csv_text)
    check('running game found', st[0] is True and st[1] == ['pharaoh.exe'], st)
    st = game_state.game_running(game, 'win32', lambda: '"explorer.exe","1","Console","1","1 K"\r\n')
    check('no game running', st[0] is False, st)
    st = game_state.game_running(game, 'linux')
    check("not Windows: couldn't check", st[0] is None and "couldn't check" in st[2], st)

    def broken():
        raise OSError('tasklist is missing')
    st = game_state.game_running(game, 'win32', broken)
    check("tasklist fails: couldn't check", st[0] is None and 'tasklist is missing' in st[2], st)
    probs, warns = [], []
    game_state.guard_build(game, probs, warns, lambda g: (True, ['pharaoh.exe'], ''))
    check('Build refused while the game runs', len(probs) == 1 and probs[0].startswith('The game is running (pharaoh.exe)')
          and 'Close Total War: Pharaoh' in probs[0] and not warns, probs)
    probs, warns = [], []
    game_state.guard_build(game, probs, warns, lambda g: (None, [], "couldn't check whether the game is running (x)"))
    check("Build goes on with a note when it couldn't check", not probs and warns and warns[0].startswith("Couldn't check"), warns)
    check('the plain-words pass leaves the game message alone', plain_errors.explain(probs[0] if probs else
          game_state.RUNNING_MESSAGE) == (probs[0] if probs else game_state.RUNNING_MESSAGE))


# ---------------------------------------------------------------- A5: plain problems
def t_plain(tmp):
    e = plain_errors.explain(r"Pack not written: [Errno 13] Permission denied: 'C:\\Games\\Pharaoh\\data\\my_units.pack'")
    check('pack in use', 'my_units.pack is in use' in e and 'game has it open' in e and 'Details:' in e, e)
    e = plain_errors.explain("PermissionError: [WinError 32] The process cannot access the file because it is being used "
                             "by another process: 'C:\\\\x\\\\out\\\\cards\\\\a.png'")
    check('other file in use', 'a.png is in use' in e, e)
    e = plain_errors.explain('Pack not written: [Errno 28] No space left on device')
    check('disk full', e.startswith('The disk is full'), e)
    nowhere = os.path.join(tmp, 'no such folder')
    e = plain_errors.explain(f"animations: no clips.json in {nowhere}; write the clips with the Unit Bridge add-on's "
                             "Export Pharaoh Animation or Batch Retarget first")
    check('clips folder missing', f'there is no folder {nowhere}' in e and 'library list in section 10' in e, e)
    e = plain_errors.explain(f"animations: no clips.json in {tmp}; write the clips with the Unit Bridge add-on's "
                             "Export Pharaoh Animation or Batch Retarget first")
    check('clips folder without clips.json', 'has no clips.json' in e and 'Batch' in e, e)
    e = plain_errors.explain(f'custom art: no folder at {nowhere}')
    check('art folder missing', 'Own model (section 7): there is no folder' in e, e)
    e = plain_errors.explain("KeyError: 'land_unit'")
    check('a crash in plain words', e.startswith('Something went wrong inside the editor') and "KeyError" in e, e)
    e = plain_errors.explain(f"FileNotFoundError: [Errno 2] No such file or directory: '{os.path.join(tmp, 'schema_ph_dyn.ron')}'")
    check('schema missing', 'schema_ph_dyn.ron' in e and plain_errors.SCHEMA_URL in e, e)
    plain = "Mod name: use 3-80 lowercase letters, digits and underscores."
    check('plain messages pass unchanged', plain_errors.explain(plain) == plain)
    game = os.path.join(tmp, 'g2'); here = os.path.join(game, 'phar_scan'); os.makedirs(here)
    m = plain_errors.startup_checks(here, game, os.path.join(here, 'schema_ph_dyn.ron'),
                                    os.path.join(game, 'assembly_kit', 'raw_data', 'db'), os.path.join(here, 'out', 'p.json'))
    check('startup: no data folder, no schema, no Assembly Kit', len(m) == 3 and 'data folder' in m[0]
          and 'schema_ph_dyn.ron' in m[1] and 'Assembly Kit' in m[2], m)
    os.makedirs(os.path.join(game, 'data')); touch(os.path.join(here, 'schema_ph_dyn.ron')); touch(os.path.join(here, 'out', 'p.json'))
    m = plain_errors.startup_checks(here, game, os.path.join(here, 'schema_ph_dyn.ron'),
                                    os.path.join(game, 'assembly_kit', 'raw_data', 'db'), os.path.join(here, 'out', 'p.json'))
    check('startup: all there (the Assembly Kit is only needed on the first run)', m == [], m)
    exc = FileNotFoundError(2, 'No such file or directory', os.path.join(here, 'x', 'schema_ph_dyn.ron'))
    check('startup crash on the schema explained', 'schema_ph_dyn.ron' in (plain_errors.startup_problem(exc, here, game) or ''))


# ---------------------------------------------------------------- A5: restart on the same port
def _serve(handler):
    srv = ThreadingHTTPServer(('127.0.0.1', 0), handler)

    def run():   # as the editor's process does: the port closes when serving stops
        srv.serve_forever()
        srv.server_close()
    threading.Thread(target=run, daemon=True).start()
    return srv


def t_restart(tmp):
    import editor
    out = os.path.join(tmp, 'out')
    editor.OUT, editor.DATA_OBJ = out, None
    editor.TOKEN = editor_control.new_token(out)
    srv = _serve(editor.Handler)
    port = srv.server_address[1]
    with open(os.path.join(out, editor_control.PORT_FILE), 'w') as fh:
        fh.write(str(port))
    check('port remembered', editor_control.remembered_port(out) == port)
    check('the editor answers /api/ping', editor_control.ping(port) == 'editor')
    ok, msg = editor_control.stop(port, 'not the token', timeout=3)
    check('a wrong token does not stop it', not ok and 'did not accept' in msg and editor_control.ping(port) == 'editor', msg)
    ok, msg = editor_control.stop(port, editor_control.read_token(out), timeout=10)
    check('the right token stops it and frees the port', ok and editor_control.port_free(port), msg)
    ok, msg = editor_control.stop(port, 'x', timeout=1)
    check('nothing on the port: nothing to stop', ok and 'no editor' in msg, msg)

    class Old(BaseHTTPRequestHandler):   # an editor from before /api/ping: its 404 answer
        def log_message(self, *a):
            pass

        def do_GET(self):
            b = json.dumps({'error': 'not found'}).encode()
            self.send_response(404); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

    class Other(Old):
        def do_GET(self):
            self.send_response(200); self.send_header('Content-Length', '2'); self.end_headers(); self.wfile.write(b'hi')
    for h, want, words in ((Old, 'old', 'older unit editor'), (Other, '', 'another program')):
        s2 = _serve(h)
        p2 = s2.server_address[1]
        ok, msg = editor_control.stop(p2, 'x', timeout=1)
        check(f'{"an older editor" if want else "another program"} on the port is not stopped', editor_control.ping(p2) == want and not ok
              and words in msg, msg)
        s2.shutdown(); s2.server_close()
    # the library through the editor's own handler
    lib = os.path.join(tmp, 'lib_e')
    touch(os.path.join(lib, 'set1', 'a.anim')); touch(os.path.join(lib, 'set1', 'clips.json'), json.dumps({'clips': [{'file': 'a.anim', 'role': 'walk'}]}))
    unit_library.set_library(out, lib)
    srv = _serve(editor.Handler)
    import urllib.request
    with urllib.request.urlopen(f'http://127.0.0.1:{srv.server_address[1]}/api/library') as r:
        got = json.loads(r.read())
    req = urllib.request.Request(f'http://127.0.0.1:{srv.server_address[1]}/api/library', method='POST',
                                 data=json.dumps({'folder': os.path.join(tmp, 'nope')}).encode(),
                                 headers={'Content-Type': 'application/json'})
    try:
        urllib.request.urlopen(req)
        err = ''
    except urllib.error.HTTPError as e:
        err = json.loads(e.read()).get('error', '')
    srv.shutdown(); srv.server_close()
    check('/api/library lists the clip set', [c['name'] for c in got['clip_sets']] == ['set1'], got)
    check('/api/library refuses a folder that is not there', 'Library folder: there is no folder' in err, err)


# ---------------------------------------------------------------- A3: the library, editor side
def t_library(tmp):
    out = os.path.join(tmp, 'out_l')
    lib, lib2 = os.path.join(tmp, 'library'), os.path.join(tmp, 'other library')
    touch(os.path.join(lib, 'leopard', 'leopard_body_1.rigid_model_v2'))
    touch(os.path.join(lib, 'leopard', 'leopard_standin.rigid_model_v2'))
    touch(os.path.join(lib, 'leopard', 'leopard_diffuse.dds'))
    touch(os.path.join(lib, 'leopard', 'leopard_parts.json'), json.dumps(
        {'models': [{'file': 'leopard_body_1.rigid_model_v2', 'slot': 'Body', 'version': '1'},
                    {'file': 'leopard_helm_2.rigid_model_v2', 'slot': 'Helm', 'version': '2'}]}))
    touch(os.path.join(lib, 'whole', 'whole.rigid_model_v2'))
    touch(os.path.join(lib, 'texonly', 'texonly_diffuse.dds'))
    touch(os.path.join(lib, 'empty', 'readme.txt'))
    touch(os.path.join(lib, 'swords', 'walk.anim')); touch(os.path.join(lib, 'swords', 'slash.anim'))
    touch(os.path.join(lib, 'swords', 'clips.json'), json.dumps({'skeleton': 'humanoid01', 'clips': [
        {'file': 'walk.anim', 'role': 'walk'}, {'file': 'slash.anim', 'role': 'attack'}, {'file': 'gone.anim', 'role': 'run'}]}))
    touch(os.path.join(lib2, 'spears', 'clips.json'), json.dumps({'clips': []}))
    check('no library.json: nothing listed', unit_library.listing(out)['units'] == [])
    unit_library.set_library(out, lib2)
    unit_library.set_library(out, lib)
    unit_library.set_library(out, lib + os.sep)   # the same folder again is not listed twice
    note = unit_library.read_note(out)
    check('library.json: newest first, no duplicates', note['library'] == lib + os.sep and len(note['known']) == 2
          and os.path.normpath(note['known'][1]) == lib2, note)
    got = unit_library.listing(out)
    units = {u['name']: u for u in got['units']}
    check('units listed with their kind', set(units) == {'leopard', 'whole', 'texonly'}
          and units['leopard']['mode'] == 'parts' and units['leopard']['what'] == 'parts: Body 1, Helm 1'
          and units['whole']['mode'] == 'whole' and units['whole']['ready'] and not units['texonly']['ready'], units)
    sets = {s['name']: s for s in got['clip_sets']}
    check('clip sets listed, only clips that are there', set(sets) == {'swords', 'spears'} and sets['swords']['clips'] == 2
          and sets['swords']['roles'] == {'walk': 1, 'attack': 1}, sets)
    check('both libraries listed', len(got['folders']) == 2, got['folders'])
    shutil.rmtree(lib2)
    check('a library that is gone is skipped', len(unit_library.listing(out)['folders']) == 1)
    try:
        unit_library.set_library(out, os.path.join(tmp, 'missing'))
        check('a missing folder is refused', False)
    except ValueError as e:
        check('a missing folder is refused', 'there is no folder' in str(e))


# ---------------------------------------------------------------- A11: setup
class FakeReg:
    def __init__(self, values, subkeys):
        self.v, self.s = values, subkeys

    def values(self, root, key, value):
        return list(self.v.get((root, key, value), []))

    def subkeys(self, root, key):
        return list(self.s.get((root, key), []))


def t_setup(tmp):
    lib = os.path.join(tmp, 'SteamLibrary')
    game = os.path.join(lib, 'steamapps', 'common', 'Total War PHARAOH DYNASTIES')
    here = os.path.join(game, 'phar_scan')
    os.makedirs(os.path.join(game, 'data')); touch(os.path.join(game, 'Pharaoh.exe'))
    touch(os.path.join(game, 'data', 'data.pack'), b'CA')
    os.makedirs(here)
    # the guard
    for p, ok in ((os.path.join(game, 'data', 'x.pack'), False), (os.path.join(game, 'x.txt'), False),
                  (os.path.join(here, 'editor.py'), False), (os.path.join(here, 'out', 'setup.json'), True),
                  (os.path.join(tmp, 'Desktop', 'a.lnk'), True)):
        try:
            setup.write_guard(p, game, here)
            got = True
        except setup.SetupError:
            got = False
        check(f'write guard: {os.path.relpath(p, tmp)} {"allowed" if ok else "refused"}', got == ok)
    check('Python 3.9 refused', not setup.check_python((3, 9, 1))[0] and setup.check_python((3, 12, 0))[0])
    ok, msg = setup.check_game(game)
    check('game folder recognised', ok and 'pharaoh.exe' in msg, msg)
    ok, msg = setup.check_game(os.path.join(tmp, 'Downloads'))
    check('phar_scan outside the game folder: stop', not ok and 'no data folder' in msg, msg)
    # Blender: Program Files, registry (installer key, uninstall list), file association, Steam
    pf = os.path.join(tmp, 'Program Files')
    b45 = touch(os.path.join(pf, 'Blender Foundation', 'Blender 4.5', 'blender.exe'))
    b41 = touch(os.path.join(pf, 'Blender Foundation', 'Blender 4.1', 'blender.exe'))
    b50 = touch(os.path.join(tmp, 'Apps', 'Blender 5.0', 'blender.exe'))
    b44 = touch(os.path.join(tmp, 'Apps', 'Blender 4.4', 'blender.exe'))
    steam_b = touch(os.path.join(lib, 'steamapps', 'common', 'Blender', 'blender.exe'))
    lib2 = os.path.join(tmp, 'D', 'Steam2')
    steam2_b = touch(os.path.join(lib2, 'steamapps', 'common', 'Blender', 'blender.exe'))
    steam_home = os.path.join(tmp, 'Steam')
    touch(os.path.join(steam_home, 'steamapps', 'libraryfolders.vdf'),
          '"libraryfolders"\n{\n "0"\n {\n  "path"  "%s"\n }\n "1"\n {\n  "path"  "%s"\n }\n}\n'
          % (steam_home.replace('\\', '\\\\'), lib2.replace('\\', '\\\\')))
    un = r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
    reg = FakeReg({('HKLM', r'SOFTWARE\BlenderFoundation\Blender\4.4', 'Install_Dir'): [os.path.dirname(b44)],
                   ('HKLM', un + r'\{B5}', 'DisplayName'): ['Blender'], ('HKLM', un + r'\{B5}', 'InstallLocation'): [os.path.dirname(b50)],
                   ('HKLM', un + r'\{XX}', 'DisplayName'): ['Notepad++'],
                   ('HKCR', r'blendfile\shell\open\command', ''): [f'"{b45}" "%1"'],
                   ('HKCU', r'Software\Valve\Steam', 'SteamPath'): [steam_home]},
                  {('HKLM', r'SOFTWARE\BlenderFoundation'): ['Blender'], ('HKLM', r'SOFTWARE\BlenderFoundation\Blender'): ['4.4'],
                   ('HKLM', un): ['{XX}', '{B5}']})
    out = os.path.join(here, 'out')
    cands = setup.blender_candidates({'ProgramFiles': pf}, reg, game, out)
    paths = [p for p, _ in cands]
    check('Blender found in the registry, the file association, Program Files and both Steam libraries',
          set(paths) == {b45, b41, b50, b44, steam_b, steam2_b} and len(paths) == 6, cands)
    versions = {steam_b: (4, 3), steam2_b: None}
    best = setup.pick_blender(cands, (4, 2), lambda p: versions[p] if p in versions else setup.blender_version(p))
    check('the newest Blender at or above the minimum is picked', best[0] == b50 and best[1] == (5, 0)
          and [p for p, _ in best[3]] == [b41], best)
    check('version from asking Blender', setup.blender_version(steam_b, lambda p: 'Blender 4.3.2\nbuild date: x') == (4, 3))
    touch(os.path.join(out, 'blender_path.txt'), steam_b + '\n')
    check('out\\blender_path.txt comes first', setup.blender_candidates({'ProgramFiles': pf}, reg, game, out)[0][0] == steam_b)
    os.remove(os.path.join(out, 'blender_path.txt'))
    # the add-on: next to phar_scan (as in the repository), or a zip
    src = os.path.join(os.path.dirname(HERE), 'blender_addon', 'tw_unit_bridge')
    have_src = os.path.isfile(os.path.join(src, 'blender_manifest.toml'))
    check('the add-on is found in the repository layout', not have_src or setup.find_addon(HERE) == src, setup.find_addon(HERE))
    check('no add-on: None', setup.find_addon(here) is None)
    fake_addon = os.path.join(game, 'blender_addon', 'tw_unit_bridge')
    touch(os.path.join(fake_addon, 'blender_manifest.toml'), 'id = "tw_unit_bridge"\nversion = "0.7.0"\nblender_version_min = "4.2.0"\n')
    touch(os.path.join(fake_addon, '__init__.py'), '# add-on\n'); touch(os.path.join(fake_addon, '__pycache__', 'x.pyc'))
    touch(os.path.join(fake_addon, 'core', 'a.py'), '# core\n')
    check('the add-on next to phar_scan is found', setup.find_addon(here) == fake_addon)
    z = setup.make_zip(fake_addon, os.path.join(tmp, 'a.zip'))
    names = sorted(zipfile.ZipFile(z).namelist())
    check('the zip has the add-on folder at the top and no __pycache__', names == ['tw_unit_bridge/__init__.py',
          'tw_unit_bridge/blender_manifest.toml', 'tw_unit_bridge/core/a.py'], names)
    check('the version and minimum Blender read from a zip', setup.manifest_value(setup.manifest_of(z), 'version') == '0.7.0'
          and setup.version_tuple(setup.manifest_value(setup.manifest_of(z), 'blender_version_min'))[:2] == (4, 2))
    check('install output read', setup.parse_install_output('noise\nTWSETUP {"after": "0.7.0"}\nmore') == {'after': '0.7.0'})
    cmd = setup.install_command('C:/B/blender.exe', 's.py', 'a.zip', here)
    check('Blender runs in the background with the script', cmd[:5] == ['C:/B/blender.exe', '-b', '--python-exit-code', '3', '-P']
          and cmd[-3:] == ['--', 'a.zip', here])
    calls = []

    def fake_blender(c):
        calls.append(c)
        return 0, 'Blender 5.0\nTWSETUP ' + json.dumps({'before': '0.6.1' if len(calls) == 1 else '0.7.0', 'after': '0.7.0',
                                                      'enabled': True, 'prefs': True, 'legacy': []})
    res = setup.install_addon(b50, fake_addon, here, run=fake_blender, tmp=os.path.join(tmp, 'i1'))
    check('install script written and Blender called', res['after'] == '0.7.0' and os.path.isfile(calls[0][5])
          and 'package_install_files' in open(calls[0][5]).read())
    try:
        setup.install_addon(b50, fake_addon, here, run=lambda c: (3, 'Traceback...\nRuntimeError: no repo'),
                            tmp=os.path.join(tmp, 'i2'))
        check('a failed install stops with Blender\'s last lines', False)
    except setup.SetupError as e:
        check("a failed install stops with Blender's last lines", 'no repo' in str(e))
    ps = setup.shortcut_command("C:\\Games\\O'Brien\\Unit Editor.bat", "C:\\Games\\O'Brien", 'C:\\G\\Pharaoh.exe')
    check('shortcut PowerShell quotes paths with apostrophes', "'C:\\Games\\O''Brien\\Unit Editor.bat'" in ps[-1]
          and "GetFolderPath('Desktop')" in ps[-1] and "'C:\\G\\Pharaoh.exe,0'" in ps[-1] and ps[0] == 'powershell', ps[-1])

    # the whole run, twice, with fakes; then --check
    def snapshot():
        return sorted(os.path.relpath(os.path.join(r, f), game) for r, _, fs in os.walk(game) for f in fs)
    before = [p for p in snapshot() if not p.startswith('phar_scan')]
    say_lines = []
    installs = []

    def fake_install(blender, addon, ph):
        installs.append(blender)
        return {'before': '' if len(installs) == 1 else '0.7.0', 'after': '0.7.0', 'enabled': True, 'prefs': True, 'legacy': []}
    kw = dict(here=here, game=game, env={'ProgramFiles': pf}, reg=reg, running=set(), install=fake_install,
              shortcut=lambda h, g: os.path.join(tmp, 'Desktop', setup.SHORTCUT_NAME), say=say_lines.append)
    codes = [setup.main([], **kw), setup.main([], **kw)]
    text = '\n'.join(say_lines)
    check('setup run twice: installed, then reinstalled the same version', 'installed 0.7.0' in text
          and 'reinstalled 0.7.0 (it was already this version)' in text and installs == [b50, b50], text)
    check('missing schema: TODO with where to get it, exit code 2', codes == [2, 2] and 'TODO  download schema_ph_dyn.ron' in text)
    after = snapshot()
    check("CA's files untouched; only phar_scan/out written", [p for p in after if not p.startswith('phar_scan')] == before
          and sorted(p for p in after if p.startswith('phar_scan')) == [os.path.join('phar_scan', 'out', 'blender_path.txt'),
                                                                         os.path.join('phar_scan', 'out', 'setup.json')], after)
    check('blender_path.txt names the Blender used', open(os.path.join(out, 'blender_path.txt')).read() == b50)
    touch(os.path.join(here, 'schema_ph_dyn.ron'))
    say_lines.clear()
    check('all done: exit code 0', setup.main([], **kw) == 0 and 'All set' in say_lines[-1], say_lines[-3:])
    say_lines.clear()
    kw['running'] = {'blender.exe', 'explorer.exe'}
    check('Blender open: stop before installing', setup.main([], **kw) == 1 and any('Blender is open' in l for l in say_lines)
          and len(installs) == 3)
    kw['running'] = set()
    shutil.rmtree(out)
    say_lines.clear()
    setup.main(['--check'], **kw)
    check('--check writes nothing and installs nothing', not os.path.exists(out) and len(installs) == 3
          and any('would install the add-on 0.7.0' in l for l in say_lines), say_lines)
    say_lines.clear()
    kw['env'], kw['reg'] = {}, FakeReg({}, {})
    setup.main(['--no-shortcut'], **dict(kw, game=game))
    check('no Blender found: TODO with the download address', any('TODO  Blender 4.2 or later was not found' in l
          for l in say_lines), say_lines)


def main():
    tmp = tempfile.mkdtemp(prefix='test_ux_')
    try:
        for t in (t_game_state, t_plain, t_restart, t_library, t_setup):
            try:
                os.makedirs(os.path.join(tmp, t.__name__))
                t(os.path.join(tmp, t.__name__))
            except Exception as exc:
                import traceback
                traceback.print_exc()
                check(t.__name__, False, f'crashed: {type(exc).__name__}: {exc}')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bad = RESULTS.count(False)
    print(f'\n{len(RESULTS) - bad} of {len(RESULTS)} passed')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
