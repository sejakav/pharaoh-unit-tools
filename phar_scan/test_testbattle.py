"""Self-test of Test in a battle (testbattle.py, testbattle_report.py and the editor's hooks).

Written 9 Dec 2026 by a separate AI (Claude, builder "testbattle", round 10), not by this toolkit's author. Pure
Python with fakes: no game, no Windows, no Lua. The game is a fake process list, the start of the game a recorded
call; everything is written into a temporary folder that stands for the game folder and the AppData folder.

    py test_testbattle.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import testbattle as tb   # noqa: E402
import testbattle_report as tbr   # noqa: E402
import unit_creator as uc   # noqa: E402
import packindex   # noqa: E402

RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail and not ok else ''))


def touch(path, data=b'x', mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def sha(path):
    return hashlib.sha1(open(path, 'rb').read()).hexdigest()


class FakeGDB:
    def __init__(self):
        self.t = {
            'main_units': [{'unit': 'phar_main_nat_khopesh', 'land_unit': 'phar_main_nat_khopesh_land', 'num_men': 120},
                           {'unit': 'phar_main_nat_spear', 'land_unit': 'phar_main_nat_spear', 'num_men': 90}],
            'units_custom_battle_permissions': [
                {'unit': 'phar_main_nat_khopesh', 'faction': 'phar_main_ramesses'},
                {'unit': 'phar_main_nat_khopesh', 'faction': 'phar_main_seti'},
                {'unit': 'phar_main_nat_spear', 'faction': 'phar_main_seti'}]}

    def table(self, t):
        return {'rows': self.t[t]}


NAMES = {'factions_screen_name_phar_main_ramesses': 'Ramesses', 'factions_screen_name_phar_main_seti': 'Seti',
         'land_units_onscreen_name_phar_main_nat_spear': 'Nile Spearmen', 'land_units_onscreen_name_phar_main_nat_khopesh': 'Khopesh Men'}


def name_of(prefix, key):
    return NAMES.get(prefix + key, key)


SPEC = {'mod_name': 'my_units', 'units': [
    {'key': 'my_sun_guard', 'name': 'Sun Guard', 'clone_from': 'phar_main_nat_khopesh', 'cb_same': True, 'set': {'main_units.num_men': 100}},
    {'key': 'my_desert_bows', 'name': 'Desert Bows', 'clone_from': 'phar_main_nat_khopesh', 'custom_battle_factions': ['my_faction']},
    {'kind': 'change', 'unit': 'phar_main_nat_spear', 'set': {}},
    {'key': 'my_lonely', 'name': 'Lonely', 'clone_from': 'phar_main_nat_khopesh', 'custom_battle_factions': []}],
    'factions': [{'key': 'my_faction', 'name': 'Sea People', 'roster': ['my_sun_guard', 'my_desert_bows']}]}


# ---------------------------------------------------------------- units, steps, start file
def t_units():
    us = tb.test_units(SPEC, FakeGDB(), name_of)
    by = {u['key']: u for u in us}
    check('every unit of the mod is looked for', set(by) == {'my_sun_guard', 'my_desert_bows', 'phar_main_nat_spear', 'my_lonely'}, sorted(by))
    check("same factions as the copied unit: the copied unit's custom battle factions",
          by['my_sun_guard']['factions'][:2] == [('phar_main_ramesses', 'Ramesses'), ('phar_main_seti', 'Seti')], by['my_sun_guard']['factions'])
    check("a mod faction whose army lists the unit is offered too", ('my_faction', 'Sea People') in by['my_sun_guard']['factions'])
    check('own factions: those, with the mod faction\'s own name', by['my_desert_bows']['factions'] == [('my_faction', 'Sea People')])
    check("a changed game unit: its own and its land unit's key, the game's name",
          by['phar_main_nat_spear']['keys'] == ['phar_main_nat_spear'] and by['phar_main_nat_spear']['name'] == 'Nile Spearmen', by['phar_main_nat_spear'])
    ch = tb.test_units({'units': [{'kind': 'change', 'unit': 'phar_main_nat_khopesh'}]}, FakeGDB(), name_of)[0]
    check('a changed unit whose land unit has another key: both keys', ch['keys'] == ['phar_main_nat_khopesh', 'phar_main_nat_khopesh_land'], ch['keys'])
    check('men: the spec\'s own number, else the copied unit\'s', by['my_sun_guard']['men'] == 100 and by['my_desert_bows']['men'] == 120, by)
    check('the test battle\'s opponent: the copied unit, with its name and men', by['my_sun_guard']['opponent'] == 'phar_main_nat_khopesh'
          and by['my_sun_guard']['opponent_name'] == 'Khopesh Men' and by['my_sun_guard']['opponent_men'] == 120, by['my_sun_guard'])
    check('a changed game unit meets itself', by['phar_main_nat_spear']['opponent'] == 'phar_main_nat_spear')
    auto = tb.in_game_steps(us, auto_battle=True)
    check('straight into the test battle: said, with who meets whom, then the custom battle way',
          auto[0].startswith('The game goes straight') and 'Sun Guard against Khopesh Men' in auto[0] and auto[2].startswith('Battle, Custom battle'), auto[:3])
    steps = tb.in_game_steps(us)
    check('what to click names the faction and the unit', steps[0].startswith('Battle, Custom battle, choose Ramesses (or Seti')
          and 'add Sun Guard' in steps[0], steps[0])
    check('a unit in no custom battle list: said, with what to do', 'no custom battle faction' in steps[3] and 'Lonely' in steps[3], steps[3])


def t_start_file(tmp):
    game = os.path.join(tmp, 'g1')
    lines, note = tb.launcher_lines(game)
    check("no launcher list: nothing copied, said", lines == [] and 'only this mod' in note, note)
    touch(os.path.join(game, 'used_mods.txt'), '\ufeffadd_working_directory "C:/Steam/workshop/content/1937780/123";\r\n'
          'mod "other_mod.pack";\r\nmod "my_units.pack";\r\n# a comment\r\ngame_startup_mode something;\r\nmod broken\r\n'
          'mod unit_editor_test_helper.pack;\r\n')
    before = sha(os.path.join(game, 'used_mods.txt'))
    lines, note = tb.launcher_lines(game)
    check("launcher list: only mod and add_working_directory lines", lines == [
        'add_working_directory "C:/Steam/workshop/content/1937780/123";', 'mod "other_mod.pack";', 'mod "my_units.pack";',
        'mod unit_editor_test_helper.pack;'], lines)
    check("launcher list: counted in the note", note.startswith('3 mod(s)'), note)
    text = tb.start_file_text('my_units', lines)
    check('start file: launcher lines first, without this mod or the helper, then ours', text.splitlines() == [
        'add_working_directory "C:/Steam/workshop/content/1937780/123";', 'mod "other_mod.pack";',
        'mod my_units.pack;', 'mod unit_editor_test_helper.pack;'], text)
    check('start file alone: this mod and the helper only', tb.start_file_text('my_units') == 'mod my_units.pack;\nmod unit_editor_test_helper.pack;\n')
    check('start file never carries a console command', not any(not (l.startswith('mod ') or l.startswith('add_working_directory '))
                                                             for l in tb.start_file_text('my_units', ['quit;', 'process_campaign_startpos x;']).splitlines()))
    check("the launcher's list is only read", sha(os.path.join(game, 'used_mods.txt')) == before)
    check('command line to copy', tb.command_line('E:\\Game') == 'cd /d "E:\\Game" && Pharaoh.exe unit_editor_test_run.txt;')


# ---------------------------------------------------------------- the helper's scripts
def lua_problems(src):
    """A light Lua 5.1 check: blocks closed, brackets balanced, no Python-isms. No Lua interpreter here."""
    code = re.sub(r'--[^\n]*', '', re.sub(r'"(?:\\.|[^"\\])*"', '""', src))
    words = re.findall(r'[A-Za-z_][A-Za-z0-9_]*', code)
    opens = sum(words.count(w) for w in ('function', 'if', 'for', 'while'))
    probs = []
    if opens != words.count('end'):
        probs.append(f'{opens} blocks opened, {words.count("end")} closed')
    for a, b in ('()', '{}', '[]'):
        if code.count(a) != code.count(b):
            probs.append(f'{a}{b} unbalanced')
    for bad in ('!=', '+=', '-=', '//', ' elif ', 'None', 'True', 'False', '&&', '||'):
        if bad in code:
            probs.append(f'python-ism {bad!r}')
    for w in ('then', 'do'):
        pass
    if len(re.findall(r'\bif\b', code)) != len(re.findall(r'\bthen\b', code)) - len(re.findall(r'\belseif\b', code)):
        probs.append('if/then mismatch')
    return probs


def t_lua():
    us = tb.test_units(SPEC, FakeGDB(), name_of)
    files = tb.helper_files('20261209-010203', 'my_units', us)
    check('helper pack: battle script, main-menu script, the log switch, nothing else',
          sorted(files) == sorted([tb.BATTLE_SCRIPT, tb.FRONTEND_SCRIPT, tb.LOG_SWITCH]), sorted(files))
    check('helper scripts sit in the mod folders CA\'s mod loader reads, not over any CA file',
          all(p.startswith(('script/battle/mod/', 'script/mod_frontend/')) for p in files if p.endswith('.lua')))
    auto = tb.helper_files('20261209-010203', 'my_units', us, auto_battle=True)
    check('with the test battle: its XML and script too, under a folder of their own',
          sorted(set(auto) - set(files)) == sorted([tb.TEST_BATTLE_XML, tb.TEST_BATTLE_LUA]) and tb.TEST_BATTLE_XML.startswith('script/unit_editor_test/'))
    fea = auto[tb.FRONTEND_SCRIPT].decode()
    check('main menu with the test battle: Lua balanced', not lua_problems(fea), lua_problems(fea))
    check('main menu: starts the test battle the way CA starts its tutorial battles', 'frontend.start_xml_battle(XML)' in fea
          and f'local XML = "{tb.TEST_BATTLE_XML}"' in fea and 'local AUTO = true' in fea)
    check('main menu: not again after the battle, nor twice in a run', 'previous_game_mode_was_battle()' in fea
          and 'test_battle_requested' in fea and 'asked_before()' in fea)
    check('main menu: started through try() after the UI is up', 'try("start test battle", start_battle)' in fea
          and 'add_ui_created_callback' in fea and 'is_ui_created()' in fea)
    check('main menu without the test battle: AUTO off', 'local AUTO = false' in files[tb.FRONTEND_SCRIPT].decode())
    tbl = auto[tb.TEST_BATTLE_LUA].decode()
    check('test battle script: starts like CA\'s battle scripts, Lua balanced', tbl.count('load_script_libraries();') == 1
          and 'bm = battle_manager:new(empire_battle:new());' in tbl and not lua_problems(tbl), lua_problems(tbl))
    import xml.etree.ElementTree as ET
    root = ET.fromstring(auto[tb.TEST_BATTLE_XML])
    al = root.findall('alliance')
    yours = [u.find('unit_type').get('type') for u in al[0].find('army').findall('unit')]
    theirs = [u.find('unit_type').get('type') for u in al[1].find('army').findall('unit')]
    check('test battle: your units with a CA general, against the copied units with a CA general',
          yours == ['phar_main_bodyguard_egy_taus_khopesh_light_average', 'my_sun_guard', 'my_desert_bows', 'phar_main_nat_spear', 'my_lonely']
          and theirs == ['phar_main_bodyguard_egy_amen_spear_medium_large', 'phar_main_nat_khopesh', 'phar_main_nat_khopesh', 'phar_main_nat_spear', 'phar_main_nat_khopesh'], (yours, theirs))
    men = [int(u.get('num_soldiers')) for u in al[0].find('army').findall('unit')]
    check('test battle: men at 3/4 of the table, as CA\'s benchmark', men == [68, 75, 90, 68, 90], men)
    check('test battle: its script is the helper\'s own', root.find('battle_description/battle_script').text == 'script\\unit_editor_test\\test_battle.lua')
    many = tb.battle_xml([dict(us[0], key=f'k{i}') for i in range(12)])
    r2 = ET.fromstring(many)
    pos = [(u.find('position').get('x'), u.find('position').get('y')) for u in r2.find('alliance').find('army').findall('unit')]
    check('test battle: at most 8 of your units, each in its own place', len(pos) == 1 + tb.MAX_TEST_UNITS and len(set(pos)) == len(pos), pos)
    bat, fe = files[tb.BATTLE_SCRIPT].decode(), files[tb.FRONTEND_SCRIPT].decode()
    for name, src in (('battle', bat), ('main menu', fe)):
        p = lua_problems(src)
        check(f'{name} script: Lua blocks and brackets balanced', not p, p)
        check(f'{name} script: marked as written by a separate AI', 'separate AI' in src.split('\n', 3)[1])
        check(f'{name} script: only in a test run (looks for the start file)', 'in_test_run()' in src and tb.START_FILE in src)
    check('battle script names every unit key', all(f'["{k}"]' in bat for u in us for k in u['keys']))
    check("battle script carries the run's id", 'local RUN = "20261209-010203"' in bat)
    main = bat[bat.rindex('if in_test_run() then'):]
    bm_lines = [l for l in main.splitlines() if 'bm:' in l]
    check('every battle-manager call at load runs inside try()', bm_lines and all('try(' in l for l in bm_lines), bm_lines)
    check('no battle-manager call outside a function or try', not [l for l in bat.splitlines() if l.startswith('bm')])
    check('camera, timer and phases go through try()', 'try("camera", look_at' in bat and 'try("timer"' in bat
          and bat.count('register_phase_change_callback') == 3)
    check('units found through the script units CA\'s battle manager makes', 'bm:get_scriptunits_for_army(a, b)' in bat
          and 'bm:num_alliances()' in bat and 'bm:num_armies_in_alliance(a)' in bat)
    check('no undocumented battle clock', 'time_elapsed_ms' not in bat and 'os.time()' in bat)
    check('every unit read goes through call() (pcall)', all(f'call(u, "{m}")' in bat or f'call(f.unit, "{m}")' in bat
                                                           for m in ('type', 'number_of_men_alive', 'initial_number_of_men', 'number_of_enemies_killed', 'position')))
    check('battle script writes nothing but its own log', bat.count('io.open(') == 2 and '"a")' in bat and '"r")' in bat)
    nasty = tb.battle_lua('r', 'm', [{'keys': ['a"b\\c'], 'name': 'Bad "name"\nline'}])
    check('quotes and new lines in names stay inside Lua strings', not lua_problems(nasty) and '"Bad \\"name\\" line"' in nasty, lua_problems(nasty))


def t_helper_pack(tmp):
    import dbcodec
    p = os.path.join(tmp, 'helper.pack')
    files = tb.helper_files('r1', 'my_units', tb.test_units(SPEC, FakeGDB(), name_of))
    uc.write_pack(p, tb.HELPER, {}, [], None, None, files)
    idx = packindex.read_index(p)
    names = sorted(f[0] for f in idx['files'])
    check('helper pack reads back as a mod pack', idx['type'] == 'mod', idx['type'])
    check('helper pack holds the three files and its empty text file', names == sorted(list(files) + ['text/db/unit_editor_test_helper.loc']), names)
    got = {f[0]: packindex.read_file(p, f) for f in idx['files']}
    check('helper pack files read back byte for byte', all(got[k] == v for k, v in files.items()))
    del dbcodec


# ---------------------------------------------------------------- a run: start, watch, report, tidy
class FakeGame:
    def __init__(self, states):
        self.states, self.calls, self.launched = list(states), 0, []

    def check(self, game_dir):
        self.calls += 1
        s = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return (s, ['pharaoh.exe'] if s else [], '' if s is not None else "couldn't check whether the game is running (test)")

    def launch(self, args, cwd):
        self.launched.append((args, cwd))


class Clock:
    def __init__(self):
        self.t = time.time()

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def make_runs(tmp, name, states, **kw):
    game = os.path.join(tmp, name)
    data = os.path.join(game, 'data')
    os.makedirs(data, exist_ok=True)
    touch(os.path.join(game, 'Pharaoh.exe'))
    fg, clk = FakeGame(states), Clock()
    appdata = os.path.join(tmp, name + '_appdata')
    os.makedirs(os.path.join(appdata, 'PharaohDynasties'), exist_ok=True)
    runs = tb.Runs(game, data, os.path.join(game, 'phar_scan', 'out'),
                   lambda path, n, files: uc.write_pack(path, n, {}, [], None, None, files),
                   check=fg.check, launch=kw.get('launch', fg.launch), clock=clk, sleep=clk.sleep, appdata=appdata)
    return runs, fg, clk, game, data, appdata


def t_run(tmp):
    units = tb.test_units(SPEC, FakeGDB(), name_of)
    # the game is already running: nothing is written
    runs, fg, clk, game, data, _ = make_runs(tmp, 'g_busy', [True])
    st = runs.start('my_units', units, [])
    check('game already running: refused in plain words, nothing written',
          'already running' in st.get('problem', '') and not os.listdir(data) and not os.path.exists(os.path.join(game, tb.START_FILE)))

    # a whole run: start, seen running, closed; report; our files removed, the launcher's list untouched
    runs, fg, clk, game, data, appdata = make_runs(tmp, 'g_run', [False, False, True, True, False])
    touch(os.path.join(game, 'used_mods.txt'), 'mod "other.pack";\n')
    lm = sha(os.path.join(game, 'used_mods.txt'))
    saves = touch(os.path.join(appdata, 'PharaohDynasties', 'save_games', 'my campaign.save'), b'SAVE', mtime=clk.t + 100)
    sv = (sha(saves), os.path.getmtime(saves))
    st = runs.start('my_units', units, ['db/land_units_tables/my_units', 'variantmeshes/my_units/sun_guard.rigid_model_v2'], watch=False)
    start = os.path.join(game, tb.START_FILE)
    helper = os.path.join(data, tb.HELPER_PACK)
    check('start: our start file and the helper pack written', os.path.exists(start) and os.path.exists(helper))
    check('start: the game started with our start file, from the game folder',
          fg.launched == [([os.path.join(game, 'Pharaoh.exe'), tb.START_FILE + ';'], game)], fg.launched)
    check('start: status, what to click and the line to copy', st['status'] == 'starting' and st['steps'] and 'Pharaoh.exe unit_editor_test_run.txt;' in st['command'], st)
    check('start file uses Windows line ends', open(start, 'rb').read() == b'mod my_units.pack;\r\nmod unit_editor_test_helper.pack;\r\n', open(start, 'rb').read())
    # the game runs and writes lines, then closes
    run_id = runs.state['run']
    touch(os.path.join(game, tbr.TEST_LOG), '\n'.join([
        f'old-run\t09:00:00\tfrontend\tmain menu scripts ran with mod my_units',
        f'{run_id}\t10:00:00\tfrontend\tmain menu scripts ran with mod my_units',
        f'{run_id}\t10:01:00\tbattle_loading\tlooking for my_sun_guard',
        f'{run_id}\t10:01:20\tunit_found\tmy_sun_guard\tmen=120/120\tkills=0\tt=0\tat=10,-200\tside=1',
        f'{run_id}\t10:01:20\tcamera\tmy_sun_guard',
        f'{run_id}\t10:02:00\tbattle_started\tt=0',
        f'{run_id}\t10:02:15\talive\tmy_sun_guard\tmen=118/120\tkills=3\tt=15\tat=10,-150\tside=1',
        f'{run_id}\t10:05:00\tbattle_over\tmy_sun_guard\tmen=90/120\tkills=41\tt=180\tat=0,0\tside=1',
        f'{run_id}\t10:05:00\tbattle_over\tt=180']) + '\n', mtime=clk.t + 60)
    runs._watch()
    st = runs.status()
    check('watch: the game was seen and has closed', st['status'] == 'closed' and st['seen_running'], st.get('status'))
    rep = st['report'] or {}
    check('report: a whole battle without a crash', rep.get('verdict', '').startswith('Your unit fought a whole battle'), rep.get('verdict'))
    check("report: only this run's lines", rep.get('units') == ['Sun Guard: on the field with 120 men; at the end: 90 of 120 alive, 41 kills.'], rep.get('units'))
    check('report: how far it got, in order', rep.get('reached', [])[:3] == ['the game started', 'the main menu was reached with your mod loaded', 'a battle was loading'], rep.get('reached'))
    check('tidy: our start file and helper pack removed', not os.path.exists(start) and not os.path.exists(helper) and sorted(st['tidied']) == sorted([tb.START_FILE, tb.HELPER_PACK]), st.get('tidied'))
    check("the launcher's list untouched", sha(os.path.join(game, 'used_mods.txt')) == lm)
    check('the save untouched and never read', (sha(saves), os.path.getmtime(saves)) == sv and not any('save' in p for p in rep.get('read', [])), rep.get('read'))
    check('state kept on disk (the report survives a restart)', json.load(open(os.path.join(game, 'phar_scan', 'out', tb.STATE)))['report']['verdict'] == rep['verdict'])
    again = tb.Runs(game, data, os.path.join(game, 'phar_scan', 'out'), None, check=fg.check)
    check('a new editor reads the last report', again.status().get('report', {}).get('verdict') == rep['verdict'])

    # a helper pack someone changed is not removed
    runs, fg, clk, game, data, _ = make_runs(tmp, 'g_changed', [False, True, False])
    runs.start('my_units', units, [], watch=False)
    touch(os.path.join(data, tb.HELPER_PACK), b'something else')
    runs._watch()
    check('tidy: a file that is no longer ours stays', os.path.exists(os.path.join(data, tb.HELPER_PACK))
          and tb.HELPER_PACK not in runs.status()['tidied'], runs.status().get('tidied'))

    # the game never shows up
    runs, fg, clk, game, data, _ = make_runs(tmp, 'g_never', [False])
    runs.start('my_units', units, [], watch=False)
    runs._watch()
    st = runs.status()
    check('the game never seen: stop waiting, report says nothing was found', st['status'] == 'not_seen'
          and st['report']['verdict'].startswith('Nothing from this test'), st.get('status'))
    check('the game never seen: waited about the set time', tb.NOT_STARTED_AFTER_S <= clk.t - runs.state['since'] - 5 <= tb.NOT_STARTED_AFTER_S + tb.WATCH_EVERY_S + 1)

    # not Windows: can't tell, the page asks the user to read the logs; nothing removed while the game may run
    runs, fg, clk, game, data, _ = make_runs(tmp, 'g_unknown', [False, None])
    runs.start('my_units', units, [], watch=False)
    runs._watch()
    st = runs.status()
    check("can't tell whether it runs: status unknown, files kept", st['status'] == 'unknown' and os.path.exists(os.path.join(data, tb.HELPER_PACK))
          and any("Read the game's logs" in n for n in st['notes']), st)
    runs.check = lambda g: (False, [], '')
    r = runs.read_logs()
    check("Read the game's logs: a report, then our files removed once the game is closed",
          r.get('report') and not os.path.exists(os.path.join(data, tb.HELPER_PACK)), r.get('tidied'))

    # the game can't be started
    def broken(args, cwd):
        raise OSError('Pharaoh.exe is missing')
    runs, fg, clk, game, data, _ = make_runs(tmp, 'g_broken', [False], launch=broken)
    st = runs.start('my_units', units, [], watch=False)
    check("the game can't be started: ready, with the line to start it by hand",
          st['status'] == 'ready' and any('Pharaoh.exe is missing' in n for n in st['notes']) and st['command'], st)

    # the launcher's mods, when asked for
    runs, fg, clk, game, data, _ = make_runs(tmp, 'g_mods', [False])
    touch(os.path.join(game, 'used_mods.txt'), 'mod "other.pack";\nmod "my_units.pack";\n')
    st = runs.start('my_units', units, [], launcher_mods=True, start_game=False, watch=False)
    check("also the launcher's mods: copied into our start file, ours once",
          open(os.path.join(game, tb.START_FILE)).read().splitlines() == ['mod "other.pack";', 'mod my_units.pack;', 'mod unit_editor_test_helper.pack;']
          and st['status'] == 'ready' and not fg.launched, open(os.path.join(game, tb.START_FILE)).read())


# ---------------------------------------------------------------- the report on made-up logs
def t_report(tmp):
    units = tb.test_units(SPEC, FakeGDB(), name_of)
    pack = ['db/land_units_tables/my_units', 'variantmeshes/wh_variantmodels/hu1/my_units/sun_guard_body.rigid_model_v2',
            'variantmeshes/wh_variantmodels/hu1/my_units/tex/sun_guard_body_base_colour.dds',
            'animations/battle/humanoid01/my_units/my_sun_guard_attack_1.anim', 'script/campaign/mod/my_units.lua']

    def scenario(name, test_lines=(), script_log=None, crash=False, crash_text=None, old_log=False, other=None, mod_log=None):
        game = os.path.join(tmp, 'r_' + name)
        ad = os.path.join(tmp, 'r_' + name + '_ad')
        os.makedirs(game); os.makedirs(os.path.join(ad, 'PharaohDynasties'))
        since = time.time() - 30
        if test_lines:
            touch(os.path.join(game, tbr.TEST_LOG), '\n'.join('R\t10:00:00\t' + l for l in test_lines) + '\n')
        if script_log is not None:
            touch(os.path.join(game, 'script_log_091226_1000.txt'), script_log)
        if old_log:
            touch(os.path.join(game, 'script_log_011226_0900.txt'), 'script error: very old', mtime=since - 3600)
        if crash:
            touch(os.path.join(ad, 'PharaohDynasties', 'crash_report', 'crash_2026', 'minidump.dmp'), b'MDMP\0\0\0binary')
            if crash_text:
                touch(os.path.join(ad, 'PharaohDynasties', 'crash_report', 'crash_2026', 'crash.txt'), crash_text)
        if other:
            touch(os.path.join(ad, 'PharaohDynasties', 'logs', 'game.log'), other)
        if mod_log:
            touch(os.path.join(ad, 'Troy', 'logs', 'lua_mod_log.txt'), mod_log)
        touch(os.path.join(ad, 'PharaohDynasties', 'save_games', 'a.save'), 'failed to load variantmeshes/wh_variantmodels/hu1/my_units/sun_guard_body.rigid_model_v2')
        g = tbr.gather(game, since, run='R', appdata=ad)
        return tbr.explain(g, units, pack, 'my_units'), g

    r, g = scenario('nothing', old_log=True)
    check('no sign of the run: said, with what to do', r['verdict'].startswith('Nothing from this test') and not r['crashed'], r['verdict'])
    check('an older script log is not read', not g['script_logs'])
    r, g = scenario('menu', ['frontend\tmain menu scripts ran with mod my_units'])
    check('main menu only: no battle played', 'reached the main menu' in r['verdict'] and 'no battle' in r['verdict'], r['verdict'])
    r, _ = scenario('missing', ['frontend\tx', 'battle_loading\tlooking for my_sun_guard',
                                'units_missing\tnone of this mod\'s units is in the battle; 2 units: phar_a phar_b'])
    check('a battle without the unit: says which faction to choose', 'none of your units was in it' in r['verdict']
          and 'choose Ramesses and add Sun Guard' in r['verdict'], r['verdict'])
    r, _ = scenario('crash_start', script_log='', crash=True)
    check('crash before the main menu: the pack\'s tables', r['crashed'] and r['verdict'].startswith('The game crashed before the main menu')
          and 'table' in r['verdict'], r['verdict'])
    r, _ = scenario('crash_load', ['frontend\tx', 'battle_loading\tlooking for my_sun_guard'], crash=True,
                    crash_text='Exception at 0x1234\nFailed to load mesh variantmeshes\\wh_variantmodels\\hu1\\my_units\\sun_guard_body.rigid_model_v2\n')
    check('crash while the battle loads: model, textures, animations', r['verdict'].startswith('The game crashed while the battle was being set up')
          and 'section 7' in r['verdict'] and 'section 10' in r['verdict'], r['verdict'])
    check('a crash line naming a pack file: which part and section', r['mentions'] and r['mentions'][0]['part'] == 'the model (section 7)'
          and r['mentions'][0]['file'].endswith('sun_guard_body.rigid_model_v2') and r['mentions'][0]['source'] == 'crash.txt', r['mentions'])
    check('the crash dump is listed, not read', 'minidump.dmp' in r['crash_files'] and not any(p.endswith('.dmp') for p in r['read']), r)
    check('a save naming the same file is never read', not any('save' in p.lower() for p in r['read']), r['read'])
    r, _ = scenario('crash_fight', ['frontend\tx', 'battle_loading\tx', 'unit_found\tmy_sun_guard\tmen=120/120\tkills=0\tt=0',
                                    'battle_started\tt=0', 'alive\tmy_sun_guard\tmen=117/120\tkills=2\tt=15',
                                    'alive\tmy_sun_guard\tmen=101/120\tkills=9\tt=75'], crash=True)
    check('crash in the fight: attack clips, and when', r['verdict'].startswith('The game crashed during the fight') and 'section 10' in r['verdict']
          and 'at 1:15 into the battle' in r['verdict'], r['verdict'])
    check('crash in the fight: the unit last seen', r['units'] == ['Sun Guard: on the field with 120 men; last seen at 1:15: 101 of 120 alive, 9 kills.'], r['units'])
    log = ('[out] <0.0s>   loading mods\n'
           'script error: [string "script/campaign/mod/my_units.lua"]:12: attempt to index a nil value\n'
           'stack traceback:\n'
           'ERROR: [string "script/_lib/lib_battle_manager.lua"]:400: attempt to call a nil value\n'
           'unit_editor_test: R\t10:00:00\tbattle_loading\tlooking for my_sun_guard\n'
           'unit_editor_test: R\t10:00:01\thelper_error\tcamera: attempt to call method move_to\n'
           'spawned my_sun_guard at 10,20\n')
    r, _ = scenario('errors', ['frontend\tx', 'battle_loading\tx', 'unit_found\tmy_sun_guard\tmen=120/120\tkills=0\tt=0',
                               'helper_error\tcamera: attempt to call method move_to'], script_log=log)
    wh = [e['where'] for e in r['errors']]
    check("Lua errors: your mod's script told apart", "your mod's script" in wh, r['errors'])
    check("Lua errors: the game's own scripts told apart", any(w.startswith("one of the game's own") for w in wh), wh)
    check('Lua errors: the helper\'s own error is the helper\'s, not yours', any(w.startswith('the test helper') for w in wh), wh)
    check('our own progress lines are not errors', not any('battle_loading' in e['line'] for e in r['errors']), r['errors'])
    check('the verdict counts the errors and yours', 'error line(s), 1 in your mod' in r['verdict'], r['verdict'])
    check("the camera couldn't move: said where to look", any('camera' in n for n in r['notes']), r['notes'])
    check('a log line naming the unit key: your unit', any(m['file'] == 'my_sun_guard' and m['part'] == 'your unit' for m in r['mentions']), r['mentions'])
    check('a log line naming your script: a script of your mod', any(m['part'] == 'a script of your mod' for m in r['mentions']), r['mentions'])
    r, _ = scenario('other', ['frontend\tx'], other='warning: texture sun_guard_body_base_colour.dds is not a power of two\n')
    check('other game logs: a texture named by its file name', any(m['part'] == 'a texture of the model (section 7)' for m in r['mentions']), r['mentions'])
    r, _ = scenario('tb_crash', ['frontend\tx', 'test_battle_requested\tscript/unit_editor_test/test_battle.xml'], crash=True)
    check('crash after the main menu started the test battle: the unit\'s files, and how to tell', r['verdict'].startswith(
        'The game crashed after the main menu started the test battle') and 'section 7' in r['verdict'] and 'by hand' in r['verdict'], r['verdict'])
    r, _ = scenario('tb_refused', ['frontend\tx', 'test_battle_requested\tscript/unit_editor_test/test_battle.xml'])
    check('the test battle asked for but never loaded: said, with the way round', 'may have refused the test battle' in r['verdict'], r['verdict'])
    r, _ = scenario('tb_back', ['frontend\tx', 'test_battle_requested\tx', 'battle_loading\tx', 'unit_found\tmy_sun_guard\tmen=75/75\tkills=0\tt=-1',
                                'camera\tmy_sun_guard', 'battle_started\tt=0', 'battle_over\tmy_sun_guard\tmen=70/75\tkills=12\tt=95',
                                'battle_over\tt=95', 'frontend\tx', 'frontend_back\tback from a battle'])
    check('back in the main menu after the test battle: a whole battle, and not started again (note)',
          r['verdict'].startswith('Your unit fought a whole battle') and any('not started again' in n for n in r['notes']), r)
    ml = ('****************************\nLoading Mods\nLoading mod file [script/battle/mod/unit_editor_test_battle.lua]\n'
          'Mod [script/battle/mod/unit_editor_test_battle.lua] loaded successfully\n'
          'Failed to execute loaded mod file [script/campaign/mod/my_units_events.lua], error is: attempt to call a nil value\n')
    r, g = scenario('modlog', ['frontend\tx'], mod_log=ml)
    check("the mod loader's log (CA's Troy path) is read", any(p.endswith('lua_mod_log.txt') for p in r['read']), r['read'])
    check("a script of your mod that failed to run: yours, from the mod loader's log",
          any(e['where'] == "your mod's script" and 'my_units_events' in e['line'] and e['source'] == 'lua_mod_log.txt' for e in r['errors']), r['errors'])
    check('loaded-successfully lines are not errors', not any('loaded successfully' in e['line'] for e in r['errors']), r['errors'])
    check('parts: tables, clips, cards', tbr.part_of('db/main_units_tables/x') == "the main_units table (the unit's data rows)"
          and tbr.part_of('animations/battle/humanoid01/x/y.anim') == 'an animation file (section 10)'
          and tbr.part_of('ui/units/icons/x.png') == 'the unit card or portrait (section 9)'
          and tbr.part_of('animations/x.anm.meta') == 'an animation file (section 10)')
    check('a UTF-16 log is read', tbr._text(touch(os.path.join(tmp, 'u16.txt'), 'abc failed to load'.encode('utf-16'))) == 'abc failed to load')


# ---------------------------------------------------------------- against the game's own files (when extracted)
def t_real():
    """The guesses of the first pass, checked against CA's scripts, docs and battle files from the user's game
    (TW_CA_REAL3, default /home/claude/ca_real3; skipped when absent)."""
    root = os.environ.get('TW_CA_REAL3') or '/home/claude/ca_real3'
    if not os.path.isfile(os.path.join(root, 'script', '_lib', 'lib_mod_loader.lua')):
        print('[SKIP] the game\'s scripts are not here (TW_CA_REAL3)')
        return
    rd = lambda *p: open(os.path.join(root, *p), 'rb').read()

    def txt(*p):
        b = rd(*p)
        return b.decode('utf-16') if b[:2] in (b'\xff\xfe', b'\xfe\xff') else b.decode('utf-8', 'replace')
    loader = txt('script', '_lib', 'lib_mod_loader.lua')
    check("CA's mod loader reads the battle helper's folder", '"/script/battle/mod/"' in loader and tb.BATTLE_SCRIPT.startswith('script/battle/mod/'))
    check("CA's mod loader reads the main-menu helper's folder", '"/script/mod_frontend/"' in loader and tb.FRONTEND_SCRIPT.startswith('script/mod_frontend/'))
    check("CA's mod log path is the one the report reads", 'The Creative Assembly/Troy/logs/lua_mod_log.txt' in loader and tbr.MOD_LOG == ('Troy', 'logs', 'lua_mod_log.txt'))
    alls = txt('script', 'all_scripted.lua')
    check("CA's script-log switch is the helper's file", 'filesystem_lookup("/script/", "enable_console_logging")' in alls
          and tb.LOG_SWITCH == 'script/enable_console_logging' and '"script_log_"' in alls)
    header = txt('script', '_lib', 'lib_header.lua')
    check('the battle manager exists before battle mods load', header.index('bm = battle_manager:new()') < header.index('force_require("lib_mod_loader")'))
    check("CA starts battles from XML in the main menu", 'frontend.start_xml_battle(' in txt('script', 'frontend_prelude.lua'))
    import re as _re
    import html as _html

    def doc(*p):
        return _html.unescape(_re.sub(r'<[^>]+>', ' ', txt(*p)))
    docs = ' '.join(doc('documentation', 'script', 'battle', f) for f in os.listdir(os.path.join(root, 'documentation', 'script', 'battle')))
    fdocs = ' '.join(doc('documentation', 'script', 'frontend', f) for f in os.listdir(os.path.join(root, 'documentation', 'script', 'frontend')) if f.endswith('.html'))
    scripts = loader + header + txt('script', '_lib', 'lib_core.lua') + txt('script', 'benchmarks', 'battle_benchmark', 'battle_benchmark.lua') \
        + txt('script', 'battle', 'intro_battles', 'qa_test', 'battle_start.lua') + txt('script', 'frontend_prelude.lua')
    us = tb.test_units(SPEC, FakeGDB(), name_of)
    files = tb.helper_files('r', 'my_units', us, auto_battle=True)
    lua = files[tb.BATTLE_SCRIPT].decode() + files[tb.FRONTEND_SCRIPT].decode()
    called = set(_re.findall(r'(?:bm|core|frontend|tm|cam|bm:camera\(\)):?\.?([a-z_]+)\(', lua)) | set(_re.findall(r'call\([a-z.]+, "([a-z_]+)"\)', lua))
    unknown = sorted(m for m in called if m not in docs + fdocs and f':{m}(' not in scripts and f'.{m}(' not in scripts)
    check("every game function the helper calls is in CA's docs or CA's own scripts", not unknown, unknown)
    import xml.etree.ElementTree as ET
    bench = ET.fromstring(txt('script', 'benchmarks', 'battle_benchmark', 'battle_benchmark.xml').encode('utf-8').replace(b'<?xml version="1.0"?>', b''))
    ours = ET.fromstring(files[tb.TEST_BATTLE_XML])

    def tags(e):
        return {c.tag for c in e}
    check('test battle XML: the same top-level parts as CA\'s benchmark', tags(ours) == tags(bench), (tags(ours), tags(bench)))
    check('test battle XML: armies, units and battle description shaped as CA\'s',
          tags(ours.find('alliance/army')) == tags(bench.find('alliance/army'))
          and tags(ours.find('alliance/army/unit')) == tags(bench.find('alliance/army/unit'))
          and tags(ours.find('battle_description')) == tags(bench.find('battle_description'))
          and tags(ours.find('alliance')) == tags(bench.find('alliance')))
    check("test battle XML: CA's benchmark map, weather and camera", all(ours.find(f'battle_map_definition/{t}').text == bench.find(f'battle_map_definition/{t}').text for t in ('name', 'catchment_area', 'campaign'))
          and [t.text for t in ours.findall("battle_map_definition/tile_upgrade")] == [t.text for t in bench.findall("battle_map_definition/tile_upgrade")]
          and ours.find('weather/environment_key').text == bench.find('weather/environment_key').text
          and ours.find('alliance/army/camera_start_position').attrib == bench.find('alliance/army/camera_start_position').attrib)
    for i, a in enumerate(bench.findall('alliance')):
        g = a.find('army/unit')
        side = tb.BENCH['sides'][i]
        check(f"test battle side {i + 1}: CA's faction, general and his place", a.find('army/faction').text == side['faction']
              and g.find('unit_type').get('type') == side['general']
              and (float(g.find('position').get('x')), float(g.find('position').get('y')), float(g.find('orientation').get('radians'))) == side['general_at'])
    lines_ca = {(float(u.find('position').get('x')), float(u.find('position').get('y'))) for u in bench.iter('unit')}
    check("test battle: every front-line place is one of CA's own unit places", all(p in lines_ca for s in tb.BENCH['sides'] for p in s['line']))
    pairs = [(int(u.get('num_soldiers')), u.find('unit_type').get('type')) for u in bench.iter('unit')]
    check("CA's benchmark: generals at 68 men (3/4 of 90)", all(n == tb.BENCH['general_men'] for n, t in pairs if 'bodyguard' in t))


# ---------------------------------------------------------------- the editor's hooks
def t_editor(tmp):
    import editor
    obj = editor.Data.__new__(editor.Data)
    built = {}

    def run(spec, build=False, capture=None):
        built['spec'], built['build'] = json.loads(json.dumps(spec)), build
        return {'ok': True, 'problems': [], 'warnings': [], 'log': [], 'files': ['db/land_units_tables/my_units'], 'pack': 'x.pack'}
    obj.run, obj.gdb, obj.name_of = run, FakeGDB(), name_of
    game = os.path.join(tmp, 'ed_game'); os.makedirs(os.path.join(game, 'data'))
    fg = FakeGame([False])
    obj._tb = tb.Runs(game, os.path.join(game, 'data'), os.path.join(game, 'out'),
                      lambda path, n, files: uc.write_pack(path, n, {}, [], None, None, files), check=fg.check, launch=fg.launch)
    body = dict(json.loads(json.dumps(SPEC)), test={'launcher_mods': False, 'start_game': False})
    r = editor.Data.testbattle_start(obj, body)
    check('editor: builds as Build pack does, without the test options in the spec', built['build'] is True and 'test' not in built['spec'])
    check('editor: then the test is ready, with what to click', r['ok'] and r['test']['status'] == 'ready' and r['test']['steps'], r.get('test'))
    obj.run = lambda spec, build=False, capture=None: {'ok': False, 'problems': ['Men: too many'], 'warnings': [], 'log': []}
    r = editor.Data.testbattle_start(obj, dict(SPEC, test={}))
    check('editor: a failed build starts nothing', r['ok'] is False and r['test'] is None)
    obj._tb.thread = None
    check('editor: status and logs answer', editor.Data.testbattle_status(obj).get('status') == 'ready'
          and 'report' in editor.Data.testbattle_logs(obj))
    html = open(os.path.join(HERE, 'editor.html'), encoding='utf-8').read()
    check('page: the button and its calls', 'id="testbattle"' in html and '/api/testbattle/start' in html
          and '/api/testbattle/status' in html and '/api/testbattle/logs' in html)


def main():
    tmp = tempfile.mkdtemp(prefix='tb_test_')
    try:
        for t in (t_units, lambda: t_start_file(tmp), t_lua, lambda: t_helper_pack(tmp), lambda: t_run(tmp),
                  lambda: t_report(tmp), t_real, lambda: t_editor(tmp)):
            try:
                t()
            except Exception as exc:   # a crash is a FAIL with its reason, the other parts still run
                import traceback
                traceback.print_exc()
                check(getattr(t, '__name__', 'test'), False, f'crashed: {type(exc).__name__}: {exc}')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == '__main__':
    main()
