"""Test in a battle: build, start the game with only this mod, put the camera on the unit, read what happened.

Written 9 Dec 2026 by a separate AI (Claude, builder "testbattle", round 10), not by this toolkit's author.
Design: docs/designs/testbattle.md.

How the game is started. The game takes its mod list from the text file named on its command line: the launcher
writes `used_mods.txt` and starts `Pharaoh.exe used_mods.txt;`, RPFM and this toolkit's map tools (startpos_build.py,
map_creator.StartJob) write a file of their own. This module does the same with START_FILE in the game folder, so the
launcher's own list is never written (`used_mods.txt` is at most read, when the user ticks "also my launcher mods").
Saves are never opened: the report reads only log and crash files, and skips any save folder.

What goes into the game besides the mod's own pack: a small helper pack (HELPER_PACK, in data/ next to the mod's pack,
named only in our start file, removed when the game has closed) with a battle script that finds the mod's units,
moves the camera onto the first one and writes one line per event to TEST_LOG in the game folder, a frontend script
that writes one line when the main menu's scripts run, and the empty `script/enable_console_logging` that turns on
CA's script log. Nothing of CA's is replaced. Every game call in the scripts runs inside pcall.

Not built (decisions for the user, see the design): starting straight into a prepared battle, skipping the intro,
a campaign test.
"""
import hashlib
import json
import os
import subprocess
import threading
import time

import game_state
import testbattle_report as tbr

START_FILE = 'unit_editor_test_run.txt'          # our own start file in the game folder (not the launcher's)
HELPER = 'unit_editor_test_helper'               # the helper pack's name (data/<HELPER>.pack)
HELPER_PACK = HELPER + '.pack'
TEST_LOG = tbr.TEST_LOG                          # unit_editor_test_log.txt in the game folder, written by the scripts
LAUNCHER_LIST = 'used_mods.txt'                  # the launcher's list: read only, never written
STATE = 'testbattle_state.json'                  # in phar_scan/out
BATTLE_SCRIPT = 'script/battle/mod/unit_editor_test_battle.lua'
FRONTEND_SCRIPT = 'script/frontend/mod/unit_editor_test_frontend.lua'
LOG_SWITCH = 'script/enable_console_logging'
ALIVE_EVERY_MS = 15000
WATCH_EVERY_S = 10
NOT_STARTED_AFTER_S = 240       # no sign of the game this long after starting it: stop waiting, report
WATCH_AT_MOST_S = 12 * 3600


# ---------------------------------------------------------------- which units, and where to find them in the game
def test_units(spec, gdb=None, name_of=None):
    """The units to look for in the battle: [{key, keys (main and land unit keys), name, factions [(key, name)]}].
    New units carry their own key; changed game units the game unit's. Custom battle factions are the spec's own when
    it chooses them, else the copied unit's (as the build does)."""
    name_of = name_of or (lambda prefix, key: key)
    cbp = gdb.table('units_custom_battle_permissions')['rows'] if gdb else []
    main = {r['unit']: r for r in gdb.table('main_units')['rows']} if gdb else {}
    mod_facs = {f.get('key'): f.get('name') or f.get('key') for f in spec.get('factions') or [] if f.get('key')}
    rosters = {f.get('key'): list(f.get('roster') or []) for f in spec.get('factions') or [] if f.get('key')}
    out = []
    for u in spec.get('units') or []:
        key = u.get('unit') if u.get('kind') == 'change' else u.get('key')
        if not key:
            continue
        if 'custom_battle_factions' in u:
            facs = list(u['custom_battle_factions'])
        else:
            src = key if u.get('kind') == 'change' else u.get('clone_from')
            facs = sorted({r['faction'] for r in cbp if r['unit'] == src})
        for fk, roster in rosters.items():   # a faction of this mod whose army list names the unit
            if fk not in facs and key in roster:
                facs.append(fk)
        keys = [key]
        land = (main.get(key) or main.get(u.get('clone_from') or '') or {}).get('land_unit')
        if u.get('kind') == 'change' and land and land not in keys:
            keys.append(land)
        name = u.get('name') or (name_of('land_units_onscreen_name_', key) if u.get('kind') == 'change' else key)
        out.append({'key': key, 'keys': keys, 'name': name,
                    'factions': [(f, mod_facs.get(f) or name_of('factions_screen_name_', f)) for f in facs]})
    return out


def in_game_steps(units):
    """What to click in the game, in plain words (one line per unit)."""
    lines = []
    for u in units:
        if u['factions']:
            fac = u['factions'][0][1] + (f" (or {', '.join(n for _, n in u['factions'][1:4])})" if len(u['factions']) > 1 else '')
            lines.append(f"Battle, Custom battle, choose {fac}, add {u['name']} to your army, Start.")
        else:
            lines.append(f"{u['name']} is in no custom battle faction's list, so it can't be added to a custom battle. "
                         "Tick a faction under Custom battle factions and test again.")
    return lines


# ---------------------------------------------------------------- the start file
def _unquote(s):
    s = s.strip().rstrip(';').strip()
    return s[1:-1] if len(s) > 1 and s[0] == s[-1] == '"' else s


def launcher_lines(game_dir):
    """The launcher's own mod lines (`mod ...;` and `add_working_directory ...;`) from its used_mods.txt, read only.
    Returns (lines, note)."""
    p = os.path.join(game_dir, LAUNCHER_LIST)
    try:
        text = open(p, 'rb').read().decode('utf-8-sig', 'replace')
    except OSError:
        return [], f"the launcher's list ({LAUNCHER_LIST}) wasn't found in the game folder, so only this mod is loaded"
    keep = []
    for ln in text.splitlines():
        s = ln.strip()
        low = s.lower()
        if (low.startswith('mod ') or low.startswith('add_working_directory ')) and s.endswith(';'):
            keep.append(s)
    return keep, f"{sum(1 for s in keep if s.lower().startswith('mod '))} mod(s) from the launcher's list are loaded too"


def start_file_text(mod, extra_lines=()):
    """Our start file: the launcher's lines (when asked for, without this mod or the helper), then this mod, then the
    helper. Only `mod` and `add_working_directory` lines: no console command that writes anything."""
    ours = {f'{mod}.pack', HELPER_PACK}
    lines = []
    for s in extra_lines:
        low = s.lower()
        if low.startswith('mod ') and _unquote(s[4:]).lower() in {o.lower() for o in ours}:
            continue
        if low.startswith('mod ') or low.startswith('add_working_directory '):
            lines.append(s)
    lines += [f'mod {mod}.pack;', f'mod {HELPER_PACK};']
    return '\n'.join(lines) + '\n'


def command_line(game_dir, exe='Pharaoh.exe'):
    """The line a user can paste into a Command Prompt to start the same test by hand."""
    return f'cd /d "{game_dir}" && {exe} {START_FILE};'


def game_exe(game_dir):
    """The game's program file: Pharaoh.exe as the map tools start it, with the case found in the game folder."""
    try:
        for n in os.listdir(game_dir):
            if n.lower() == 'pharaoh.exe':
                return n
    except OSError:
        pass
    return 'Pharaoh.exe'


# ---------------------------------------------------------------- the helper pack's scripts
def _lua(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ').replace('\r', ' ') + '"'


def _lua_common(run, mod, env):
    return [
        f'-- unit_editor_test ({env}): written by the phar_scan unit editor for a test run of mod "{mod}"',
        '-- (code by a separate AI, builder "testbattle"). It is in the test helper pack only, which the editor names in',
        f'-- its own start file ({START_FILE}) and removes after the run. It changes nothing in the game: it reads,',
        f'-- moves the camera, and writes lines to {TEST_LOG} in the game folder. Every game call runs in pcall.',
        f'local RUN = {_lua(run)}',
        f'local MOD = {_lua(mod)}',
        f'local LOGFILE = {_lua(TEST_LOG)}',
        'local function stamp()',
        '  local ok, t = pcall(function() return os.date("%H:%M:%S") end)',
        '  if ok and t then return t end',
        '  return "?"',
        'end',
        'local function line(stage, text)',
        '  local s = RUN .. "\\t" .. stamp() .. "\\t" .. stage .. "\\t" .. tostring(text or "")',
        '  pcall(function() if out then out("unit_editor_test: " .. s) end end)',
        '  pcall(function()',
        '    local f = io.open(LOGFILE, "a")',
        '    if f then f:write(s .. "\\n") f:close() end',
        '  end)',
        'end',
        'local function try(where, f, ...)',
        '  local ok, err = pcall(f, ...)',
        '  if not ok then line("helper_error", where .. ": " .. tostring(err)) end',
        '  return ok',
        'end',
        '-- only in a test run: the start file is there (with no file access at all, carry on)',
        'local function in_test_run()',
        '  local ok, f = pcall(function() return io.open(' + _lua(START_FILE) + ', "r") end)',
        '  if not ok then return true end',
        '  if f then pcall(function() f:close() end) return true end',
        '  return false',
        'end',
    ]


def frontend_lua(run, mod):
    return '\n'.join(_lua_common(run, mod, 'main menu') + [
        'if in_test_run() then',
        '  line("frontend", "main menu scripts ran with mod " .. MOD)',
        'end',
    ]) + '\n'


def battle_lua(run, mod, units):
    """The battle helper: find the mod's units by key, camera onto the first at deployment, men alive every 15 s,
    the end of the battle."""
    keys = {}
    for u in units:
        for k in u['keys']:
            keys[k] = u['name']
    key_lines = ['local KEYS = {'] + [f'  [{_lua(k)}] = {_lua(n)},' for k, n in sorted(keys.items())] + ['}']
    return '\n'.join(_lua_common(run, mod, 'battle') + key_lines + [
        'local function call(obj, name, ...)',
        '  local args = {...}',
        '  local ok, v = pcall(function() return obj[name](obj, unpack(args)) end)',
        '  if ok then return v end',
        '  return nil',
        'end',
        'local function secs()',
        '  local ok, t = pcall(function() return bm:time_elapsed_ms() end)',
        '  if ok and t then return math.floor(t / 1000) end',
        '  return -1',
        'end',
        'local found = {}',
        'local function scan()',
        '  found = {}',
        '  local seen, count = {}, 0',
        '  local alliances = bm:alliances()',
        '  for a = 1, alliances:count() do',
        '    local armies = alliances:item(a):armies()',
        '    for b = 1, armies:count() do',
        '      local units = armies:item(b):units()',
        '      for c = 1, units:count() do',
        '        local u = units:item(c)',
        '        local k = call(u, "type") or "?"',
        '        count = count + 1',
        '        if count <= 40 then seen[#seen + 1] = k end',
        '        if KEYS[k] then found[#found + 1] = {unit = u, key = k, side = a} end',
        '      end',
        '    end',
        '  end',
        '  return seen, count',
        'end',
        'local function where(u)',
        '  local p = call(u, "position")',
        '  if not p then return "?" end',
        '  local x, z = call(p, "get_x"), call(p, "get_z")',
        '  if not x or not z then return "?" end',
        '  return math.floor(x) .. "," .. math.floor(z)',
        'end',
        'local function men(u)',
        '  return tostring(call(u, "number_of_men_alive") or "?") .. "/" .. tostring(call(u, "initial_number_of_men") or "?")',
        'end',
        'local function report(stage)',
        '  for _, f in ipairs(found) do',
        '    line(stage, f.key .. "\\tmen=" .. men(f.unit) .. "\\tkills=" .. tostring(call(f.unit, "number_of_enemies_killed") or "?")',
        '      .. "\\tt=" .. secs() .. "\\tat=" .. where(f.unit) .. "\\tside=" .. f.side)',
        '  end',
        'end',
        'local function look_at(u)',
        '  local p = u:position()',
        '  local x, y, z = p:get_x(), p:get_y(), p:get_z()',
        '  bm:camera():move_to(v(x + 18, y + 14, z - 18), v(x, y + 1, z), 1, false, 0)',
        'end',
        'local function deployment()',
        '  local seen, count = scan()',
        '  if #found == 0 then',
        '    line("units_missing", "none of this mod\'s units is in the battle; " .. count .. " units: " .. table.concat(seen, " "))',
        '    return',
        '  end',
        '  report("unit_found")',
        '  if not try("camera", look_at, found[1].unit) then line("camera", "not moved") else line("camera", found[1].key) end',
        'end',
        'local function alive()',
        '  report("alive")',
        'end',
        'local function started()',
        '  line("battle_started", "t=" .. secs())',
        '  if #found == 0 then try("scan", scan) end',
        '  try("timer", function() bm:repeat_callback(function() try("alive", alive) end, ' + str(ALIVE_EVERY_MS) + ', "unit_editor_test_alive") end)',
        'end',
        'local function over()',
        '  report("battle_over")',
        '  line("battle_over", "t=" .. secs())',
        'end',
        'if in_test_run() then',
        '  local keys = {}',
        '  for k, _ in pairs(KEYS) do keys[#keys + 1] = k end',
        '  line("battle_loading", "looking for " .. table.concat(keys, " "))',
        '  if not bm then',
        '    line("helper_error", "no battle manager (bm) when the helper loaded")',
        '  else',
        '    try("phase Deployment", function() bm:register_phase_change_callback("Deployment", function() try("deployment", deployment) end) end)',
        '    try("phase Deployed", function() bm:register_phase_change_callback("Deployed", function() try("started", started) end) end)',
        '    try("phase Complete", function() bm:register_phase_change_callback("Complete", function() try("over", over) end) end)',
        '  end',
        'end',
    ]) + '\n'


def helper_files(run, mod, units):
    return {BATTLE_SCRIPT: battle_lua(run, mod, units).encode('utf-8'),
            FRONTEND_SCRIPT: frontend_lua(run, mod).encode('utf-8'),
            LOG_SWITCH: b''}


# ---------------------------------------------------------------- a test run: start, watch, report, tidy up
def _digest(path):
    try:
        return hashlib.sha1(open(path, 'rb').read()).hexdigest()
    except OSError:
        return None


class Runs:
    """One test run at a time. write_pack(path, name, files) writes the helper pack (unit_creator.write_pack in the
    editor); check(game_dir) is game_state.game_running; launch(args, cwd) starts the game; clock and sleep for tests."""

    def __init__(self, game_dir, data_dir, out_dir, write_pack, check=None, launch=None, clock=None, sleep=None,
                 appdata=None):
        self.game, self.data, self.out = game_dir, data_dir, out_dir
        self.write_pack = write_pack
        self.check = check or game_state.game_running
        self.launch = launch or self._launch
        self.clock = clock or time.time
        self.sleep = sleep or time.sleep
        self.appdata = appdata
        self.lock = threading.Lock()
        self.thread = None
        self.state = self._load()

    # state on disk, so a report can still be read after the editor restarts
    def _path(self):
        return os.path.join(self.out, STATE)

    def _load(self):
        try:
            return json.load(open(self._path(), encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def _save(self):
        os.makedirs(self.out, exist_ok=True)
        json.dump(self.state, open(self._path(), 'w', encoding='utf-8'), indent=1)

    @staticmethod
    def _launch(args, cwd):
        flags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
        subprocess.Popen(args, cwd=cwd, creationflags=flags, close_fds=True)

    def watching(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, mod, units, pack_files, launcher_mods=False, start_game=True, watch=True):
        """Write the helper pack and our start file, start the game (unless start_game is False: the page then shows
        the command line), and watch for it to close. Returns the status."""
        with self.lock:
            if self.watching():
                return dict(self.status(), problem='A test run is still going: close the game first, or click Read the game\'s logs.')
            running, names, _ = self.check(self.game)
            if running:
                return {'problem': 'The game is already running. Quit it to the desktop, then click Test in a battle again: '
                                   'the game only reads its list of mods when it starts.'}
            run = time.strftime('%Y%m%d-%H%M%S', time.localtime(self.clock()))
            notes = []
            extra = []
            if launcher_mods:
                extra, note = launcher_lines(self.game)
                notes.append(note[0].upper() + note[1:] + '.')
            helper = os.path.join(self.data, HELPER_PACK)
            start = os.path.join(self.game, START_FILE)
            log = os.path.join(self.game, TEST_LOG)   # our own log: lines carry the run's id; start afresh when big
            if os.path.exists(log) and os.path.getsize(log) > 1024 * 1024:
                try:
                    os.remove(log)
                except OSError:
                    pass
            self.write_pack(helper, HELPER, helper_files(run, mod, units))
            with open(start, 'w', encoding='utf-8', newline='\r\n') as fh:
                fh.write(start_file_text(mod, extra))
            exe = game_exe(self.game)
            self.state = {'run': run, 'mod': mod, 'units': units, 'pack_files': list(pack_files or []),
                          'since': self.clock() - 5, 'helper': helper, 'helper_sha1': _digest(helper),
                          'start_file': start, 'start_sha1': _digest(start), 'command': command_line(self.game, exe),
                          'steps': in_game_steps(units), 'notes': notes, 'status': 'ready', 'seen_running': False,
                          'report': None}
            if start_game:
                try:
                    self.launch([os.path.join(self.game, exe), START_FILE + ';'], self.game)
                    self.state['status'] = 'starting'
                except OSError as e:
                    self.state['status'] = 'ready'
                    self.state['notes'].append(f"The game couldn't be started ({e}). Start it with the line below.")
            self._save()
            if watch and self.state['status'] == 'starting':
                self.thread = threading.Thread(target=self._watch, daemon=True)
                self.thread.start()
            return self.status()

    def _watch(self):
        t0 = self.clock()
        while self.clock() - t0 < WATCH_AT_MOST_S:
            self.sleep(WATCH_EVERY_S)
            running, _, why = self.check(self.game)
            with self.lock:
                if running:
                    if not self.state.get('seen_running'):
                        self.state['seen_running'] = True
                        self.state['status'] = 'running'
                        self._save()
                    continue
                if running is None:   # can't tell (not Windows): the user reads the logs when done
                    self.state['status'] = 'unknown'
                    self.state['notes'].append(why[0].upper() + why[1:] + ". Click Read the game's logs when you have quit the game.")
                    self._save()
                    return
                if self.state.get('seen_running') or self.clock() - t0 > NOT_STARTED_AFTER_S:
                    self._finish()
                    return
        with self.lock:
            self._finish()

    def _finish(self):
        """The game has closed: report, then remove our own start file and helper pack (only if unchanged)."""
        self.state['report'] = self.report_now()
        self.state['status'] = 'closed' if self.state.get('seen_running') else 'not_seen'
        self.state['tidied'] = self.tidy()
        self._save()

    def tidy(self):
        """Remove the start file and the helper pack we wrote, if they are still the files we wrote."""
        gone = []
        for key, sha in (('start_file', 'start_sha1'), ('helper', 'helper_sha1')):
            p = self.state.get(key)
            if p and os.path.exists(p) and _digest(p) == self.state.get(sha):
                try:
                    os.remove(p)
                    gone.append(os.path.basename(p))
                except OSError:
                    pass
        return gone

    def report_now(self, since=None):
        st = self.state or {}
        since = since if since is not None else st.get('since', self.clock() - 6 * 3600)
        found = tbr.gather(self.game, since, run=st.get('run'), appdata=self.appdata)
        return tbr.explain(found, st.get('units') or [], st.get('pack_files') or [], st.get('mod') or '')

    def read_logs(self):
        """Read the game's logs now (any time; after a game started from the launcher too)."""
        with self.lock:
            running, _, _ = self.check(self.game)
            rep = self.report_now()
            if running:
                rep['notes'] = ['The game is still running: this is what it has written so far.'] + rep.get('notes', [])
            if self.state:
                self.state['report'] = rep
                if not running and not self.watching() and self.state.get('status') in ('ready', 'unknown', 'starting'):
                    self.state['tidied'] = self.tidy()
                self._save()
            return dict(self.status(), report=rep)

    def status(self):
        st = self.state or {}
        keep = ('run', 'mod', 'status', 'steps', 'notes', 'command', 'report', 'tidied', 'seen_running')
        return {k: st.get(k) for k in keep if k in st}
