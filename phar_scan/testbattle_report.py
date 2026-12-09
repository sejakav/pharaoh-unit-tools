"""After a test run: read what the game wrote and say in plain words what broke and where.

Written 9 Dec 2026 by a separate AI (Claude, builder "testbattle", round 10), not by this toolkit's author.
Design: docs/designs/testbattle.md.

Read (only files written since the test started, never anything else):
- TEST_LOG in the game folder: one line per event from the test helper's scripts (testbattle.py), tab-separated:
  run, time, stage, details. Stages: frontend, battle_loading, unit_found / units_missing, camera, battle_started,
  alive, battle_over, helper_error.
- CA's script log (`script_log*.txt` in the game folder; written when the data holds `script/enable_console_logging`,
  which the helper pack ships): Lua errors with their file.
- The game's AppData folder (%APPDATA%\\The Creative Assembly\\PharaohDynasties): files under `crash_report` (a crash)
  and `logs`; small text files are read for lines naming a pack file or a unit. Save folders are never entered.
- The mod loader's own log, which CA's lib_mod_loader.lua (ModLog) writes to %APPDATA%\\The Creative Assembly\\Troy\\
  logs\\lua_mod_log.txt even in Pharaoh: "Failed to load mod file [...]" / "Failed to execute loaded mod file [...]"
  for any mod script, the user's own included. It is rewritten each time scripts start (main menu, battle), so it
  holds the last of them.
Nothing is written. The file layouts of the crash report and of the AppData folder are not yet seen on the user's PC
(design: "Game files needed"), so the reader takes any file there and reads only text it can decode.
"""
import os
import re

TEST_LOG = 'unit_editor_test_log.txt'
APPDATA_GAME_DIRS = ('PharaohDynasties', 'Pharaoh')    # under %APPDATA%\The Creative Assembly
MOD_LOG = ('Troy', 'logs', 'lua_mod_log.txt')          # CA's ModLog path (lib_mod_loader.lua), under the same folder
NEVER_ENTER = ('save_games', 'save_games_cloud', 'saves', 'savegames')
TEXT_EXT = ('.txt', '.log', '.xml', '.json', '.ini', '.csv', '')
MAX_TEXT = 4 * 1024 * 1024
MAX_FILES = 300

STAGES = ('started', 'frontend', 'test_battle_requested', 'battle_loading', 'unit_found', 'battle_started', 'alive',
          'battle_over')
STAGE_WORDS = {
    'started': 'the game started',
    'frontend': 'the main menu was reached with your mod loaded',
    'test_battle_requested': 'the main menu started the test battle',
    'battle_loading': 'a battle was loading',
    'units_missing': "a battle loaded without your unit in it",
    'unit_found': 'your unit was on the battlefield (deployment)',
    'battle_started': 'the battle started',
    'alive': 'the fight was going on',
    'battle_over': 'the battle ended',
}
CRASH_WHY = {
    'started': ('before the main menu. The game reads every table of the loaded packs then, so the most likely cause is '
                'a table in the pack it can\'t read (for example one the last game patch changed). Click Check in the '
                'editor; if it passes, send the crash report.'),
    'frontend': ('after the main menu, before a battle\'s scripts ran: while the custom battle screen or the battle '
                 'was loading. The unit card and portrait (section 9) are shown in the custom battle screen; the model, '
                 'textures and animations (sections 7 and 10) are loaded with the battle.'),
    'test_battle_requested': ('after the main menu started the test battle, before the battle\'s scripts ran: while the '
                              'battle was loading. Your unit\'s model and textures (section 7) and its animations '
                              '(section 10) are loaded then. If it happens again with Straight into a test battle '
                              'unticked and a custom battle set up by hand, it is your unit; if not, tell the editor\'s author.'),
    'battle_loading': ('while the battle was being set up. Your unit\'s model and textures (section 7) and its '
                       'animation table and clips (section 10) are loaded now: the most likely cause is one of them.'),
    'units_missing': ('during a battle your unit wasn\'t in, so most likely not because of your unit. Test again with '
                      'your unit in the army.'),
    'unit_found': ('during deployment with your unit on the field: most likely its model, textures (section 7) or '
                   'its standing and walking clips (section 10).'),
    'battle_started': ('just after the battle started: most likely one of your unit\'s clips (section 10), the first '
                       'moves it makes (walk, run), or its sounds.'),
    'alive': ('during the fight: most often an attack, hit or death clip of your unit or its timing file '
              '(section 10), or a weapon effect or sound it uses.'),
    'battle_over': 'after the battle ended (results screen or leaving the battle), most likely not because of your unit.',
}
ERROR_RE = re.compile(r'script error|stack traceback|\berror\b|attempt to (?:index|call|compare|perform|concatenate)|'
                      r'\.lua:\d+:|failed to|could not (?:load|find|open)|missing', re.I)


# ---------------------------------------------------------------- reading
def _ca_base(appdata=None):
    return appdata if appdata is not None else os.path.join(os.environ.get('APPDATA', ''), 'The Creative Assembly')


def appdata_dir(appdata=None):
    """The game's AppData folder, or None."""
    base = _ca_base(appdata)
    for n in APPDATA_GAME_DIRS:
        p = os.path.join(base, n)
        if base and os.path.isdir(p):
            return p
    return None


def _text(path):
    try:
        if os.path.getsize(path) > MAX_TEXT:
            with open(path, 'rb') as fh:
                fh.seek(-MAX_TEXT, os.SEEK_END)
                data = fh.read()
        else:
            data = open(path, 'rb').read()
    except OSError:
        return None
    if b'\0' in data[:4096]:
        if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
            try:
                return data.decode('utf-16', 'replace')
            except UnicodeError:
                return None
        return None   # binary (a crash dump): listed, not read
    return data.decode('utf-8', 'replace')


def _newer(root, since, limit=MAX_FILES):
    """Files under root modified at or after since (newest first), never entering a save folder."""
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x.lower() not in NEVER_ENTER]
        for n in files:
            p = os.path.join(d, n)
            try:
                m = os.path.getmtime(p)
            except OSError:
                continue
            if m >= since:
                out.append((m, p))
    out.sort(reverse=True)
    return [p for _, p in out[:limit]]


def parse_test_log(text, run=None):
    """Our helper's lines: [{run, time, stage, details}] of this run (all runs when run is None)."""
    out = []
    for ln in (text or '').splitlines():
        parts = ln.rstrip('\r').split('\t')
        if len(parts) < 3 or (run and parts[0] != run):
            continue
        out.append({'run': parts[0], 'time': parts[1], 'stage': parts[2], 'details': '\t'.join(parts[3:])})
    return out


def gather(game_dir, since, run=None, appdata=None):
    """Everything written since `since` (epoch seconds): {'test': [...], 'script_logs': [(path, text)],
    'crash_files': [paths], 'crash_texts': [(path, text)], 'other_texts': [(path, text)], 'read': [paths]}."""
    g = {'test': [], 'script_logs': [], 'crash_files': [], 'crash_texts': [], 'other_texts': [], 'mod_log': [], 'read': []}
    p = os.path.join(game_dir, TEST_LOG)
    if os.path.exists(p) and os.path.getmtime(p) >= since:
        g['test'] = parse_test_log(_text(p), run)
        g['read'].append(p)
    try:
        logs = [os.path.join(game_dir, n) for n in os.listdir(game_dir)
                if n.lower().startswith('script_log') and n.lower().endswith('.txt')]
    except OSError:
        logs = []
    logs = sorted((x for x in logs if os.path.getmtime(x) >= since), key=os.path.getmtime, reverse=True)[:2]
    for x in logs:
        t = _text(x)
        if t is not None:
            g['script_logs'].append((x, t)); g['read'].append(x)
    base = _ca_base(appdata)
    ml = os.path.join(base, *MOD_LOG) if base else ''
    if ml and os.path.isfile(ml) and os.path.getmtime(ml) >= since:
        t = _text(ml)
        if t is not None:
            g['mod_log'].append((ml, t)); g['read'].append(ml)
    ad = appdata_dir(appdata)
    if ad:
        for sub, files_key, texts_key in (('crash_report', 'crash_files', 'crash_texts'), ('logs', None, 'other_texts')):
            root = os.path.join(ad, sub)
            if not os.path.isdir(root):
                continue
            for x in _newer(root, since):
                if files_key:
                    g[files_key].append(x)
                if os.path.splitext(x)[1].lower() in TEXT_EXT and len(g[texts_key]) < 20:
                    t = _text(x)
                    if t is not None:
                        g[texts_key].append((x, t)); g['read'].append(x)
    return g


# ---------------------------------------------------------------- explaining
def part_of(path):
    """Which part of the unit (and which editor section) a pack file belongs to, in plain words."""
    p = path.replace('\\', '/').lower()
    ext = os.path.splitext(p)[1]
    if p.startswith('db/'):
        return f"the {p.split('/')[1].replace('_tables', '')} table (the unit's data rows)"
    if p.startswith('text/'):
        return 'the names and descriptions'
    if p.startswith('script/'):
        return 'a script of your mod'
    if p.startswith('animations/') or ext in ('.anim', '.animpack', '.frg') or p.endswith('.anm.meta') or p.endswith('.snd.meta'):
        return 'an animation file (section 10)'
    if p.startswith('ui/'):
        return 'the unit card or portrait (section 9)'
    if p.startswith('warmachines/'):
        return 'the chariot body (Chariot and crew)'
    if ext in ('.dds', '.png', '.tga'):
        return 'a texture of the model (section 7)'
    if ext in ('.rigid_model_v2', '.wsmodel', '.variantmeshdefinition', '.material', '.xml') or p.startswith('variantmeshes/'):
        return 'the model (section 7)'
    return 'a file of the pack'


def _where_error(line, mod):
    low = line.lower().replace('\\', '/')
    if 'unit_editor_test' in low:
        return "the test helper (not your mod: tell the editor's author)"
    if mod and (f'/mod/{mod.lower()}' in low or f'{mod.lower()}.lua' in low or f'{mod.lower()}_' in low):
        return "your mod's script"
    if '.lua' in low:
        return "one of the game's own scripts (often not caused by your mod)"
    return 'the game'


def _mentions(texts, pack_files, unit_keys, limit=20):
    """Lines naming a file of the pack or a unit key: [(file or key, part, line, source)]."""
    names = {}
    for f in pack_files:
        n = f.replace('\\', '/').lower()
        names[n] = f
        b = n.rsplit('/', 1)[-1]
        if len(b) > 8 and not b.startswith('data__') and '.' in b:
            names.setdefault(b, f)
    keys = [k.lower() for k in unit_keys if k]
    out, seen = [], set()
    for src, text in texts:
        for ln in text.splitlines():
            low = ln.replace('\\', '/').lower()
            hit = next((n for n in names if n in low), None)
            if hit:
                what, part = names[hit], part_of(names[hit])
            else:
                k = next((k for k in keys if re.search(r'(?<![a-z0-9_])' + re.escape(k) + r'(?![a-z0-9_])', low)), None)
                if not k:
                    continue
                what, part = k, 'your unit'
            sig = (what, ln.strip()[:120])
            if sig in seen:
                continue
            seen.add(sig)
            out.append({'file': what, 'part': part, 'line': ln.strip()[:300], 'source': os.path.basename(src)})
            if len(out) >= limit:
                return out
    return out


def _errors(script_logs, mod, limit=20):
    out, seen = [], set()
    for src, text in script_logs:
        for ln in text.splitlines():
            if 'unit_editor_test:' in ln and 'helper_error' not in ln:
                continue   # our own progress lines
            if ERROR_RE.search(ln):
                s = ln.strip()
                if not s or s[:160] in seen:
                    continue
                seen.add(s[:160])
                out.append({'line': s[:300], 'where': _where_error(s, mod), 'source': os.path.basename(src)})
                if len(out) >= limit:
                    return out
    return out


def _men(details):
    m = re.search(r'men=([0-9?]+)/([0-9?]+)', details or '')
    return (m.group(1), m.group(2)) if m else ('?', '?')


def _secs(details):
    m = re.search(r'\bt=(-?\d+)', details or '')
    return int(m.group(1)) if m and int(m.group(1)) >= 0 else None


def _clock(s):
    return f'{s // 60}:{s % 60:02d}' if s is not None else '?'


def explain(g, units, pack_files, mod):
    """The report: {'verdict': one or two sentences, 'reached': [stage words], 'crashed': bool, 'crash_stage',
    'crash_files': [names], 'errors': [...], 'mentions': [...], 'units': [per-unit lines], 'notes': [...],
    'read': [files read]}."""
    names = {}
    for u in units:
        for k in u.get('keys') or [u.get('key')]:
            names[k] = u.get('name') or k
    test = g.get('test') or []
    stages = [e['stage'] for e in test]
    script_text = '\n'.join(t for _, t in g.get('script_logs') or [])
    crashed = bool(g.get('crash_files'))
    any_sign = bool(test or g.get('script_logs') or crashed or g.get('other_texts') or g.get('mod_log'))
    reached = []
    if any_sign:
        reached.append('started')
    if 'frontend' in stages or (not test and re.search(r'frontend', script_text, re.I)):
        reached.append('frontend')
    for s in ('test_battle_requested', 'battle_loading', 'units_missing', 'unit_found', 'battle_started', 'alive', 'battle_over'):
        if s in stages:
            reached.append(s)
    last = reached[-1] if reached else None

    # each unit's own lines
    unit_lines = []
    by_key = {}
    for e in test:
        if e['stage'] in ('unit_found', 'alive', 'battle_over') and 'men=' in (e['details'] or ''):
            k = e['details'].split('\t')[0]
            by_key.setdefault(k, {})[e['stage']] = e
    for k, ev in by_key.items():
        n = names.get(k, k)
        first, end = ev.get('unit_found'), ev.get('battle_over') or ev.get('alive')
        s = f'{n}: on the field'
        if first:
            s += f' with {_men(first["details"])[0]} men'
        if end:
            alive, start = _men(end['details'])
            kills = re.search(r'kills=([0-9?]+)', end['details'])
            s += (f'; {"at the end" if "battle_over" in ev else "last seen at " + _clock(_secs(end["details"]))}: '
                  f'{alive} of {start} alive, {kills.group(1) if kills else "?"} kills')
        unit_lines.append(s + '.')

    errors = _errors(list(g.get('script_logs') or []) + list(g.get('mod_log') or []), mod)
    for e in test:
        if e['stage'] == 'helper_error':
            errors.append({'line': e['details'], 'where': "the test helper (not your mod: tell the editor's author)",
                           'source': TEST_LOG})
    texts = (list(g.get('script_logs') or []) + list(g.get('mod_log') or []) + list(g.get('crash_texts') or [])
             + list(g.get('other_texts') or []))
    mentions = _mentions(texts, pack_files, list(names))
    notes = []
    camera_ok = any(e['stage'] == 'camera' and e['details'] != 'not moved' for e in test)
    if 'unit_found' in reached and not camera_ok:
        notes.append("The camera couldn't be moved onto your unit; look for it near your army's deployment area.")
    if test and 'frontend' not in stages and 'battle_loading' in stages:
        notes.append('The main-menu helper left no line (the battle one did): the main-menu mod folder may differ.')
    if 'frontend_back' in stages:
        notes.append('Back in the main menu after the battle: the test battle was not started again (set up a custom '
                     'battle to test once more, or quit and click Test in a battle).')

    # the verdict
    if not any_sign:
        verdict = ('Nothing from this test was found in the game\'s logs: the game may not have started, or it was '
                   'started without the test (from the launcher). Click Test in a battle again, or start it with the '
                   'command line shown.')
    elif crashed:
        stage = last or 'started'
        when = STAGE_WORDS.get(stage, '')
        verdict = f'The game crashed {CRASH_WHY.get(stage, "")}'
        if stage in ('alive', 'battle_started'):
            secs = max((_secs(e['details']) for e in test if e['stage'] in ('alive', 'battle_started')
                        and _secs(e['details']) is not None), default=None)
            if secs is not None:
                verdict += f' The last sign was at {_clock(secs)} into the battle.'
        if when:
            verdict += f' Last thing seen: {when}.'
    elif 'units_missing' in reached and 'unit_found' not in reached:
        steps = []
        for u in units:
            if u.get('factions'):
                steps.append(f"choose {u['factions'][0][1]} and add {u.get('name')}")
        verdict = ('A battle loaded, but none of your units was in it. In the custom battle screen '
                   + ('; '.join(steps) if steps else 'add your unit to your army') + '.')
    elif 'battle_over' in reached:
        verdict = 'Your unit fought a whole battle and the game didn\'t crash.'
    elif 'battle_started' in reached or 'alive' in reached:
        verdict = 'Your unit was in the battle and the game didn\'t crash; the battle was left before it ended.'
    elif 'unit_found' in reached:
        verdict = 'Your unit was on the field and the game didn\'t crash; the battle was left during deployment.'
    elif 'test_battle_requested' in reached:
        verdict = ('The main menu started the test battle, but no battle\'s scripts ran and the game closed without a '
                   'crash report: the game may have refused the test battle. Untick Straight into a test battle and set '
                   'up a custom battle by hand, and tell the editor\'s author.')
    elif 'frontend' in reached:
        verdict = 'The game reached the main menu with your mod and closed without a crash; no battle was played.'
    else:
        verdict = 'The game started and closed without a crash report; no line of the test helper was found.'
    if errors:
        mine = sum(1 for e in errors if e['where'] == "your mod's script")
        verdict += f' The script log has {len(errors)} error line(s)' + (f', {mine} in your mod\'s scripts.' if mine else '.')
    if mentions:
        verdict += f' {len(mentions)} log line(s) name a file of your pack or your unit: see below.'
    return {'verdict': verdict, 'reached': [STAGE_WORDS[s] for s in reached if s in STAGE_WORDS], 'crashed': crashed,
            'crash_stage': last if crashed else None,
            'crash_files': [os.path.basename(p) for p in g.get('crash_files') or []][:20],
            'errors': errors, 'mentions': mentions, 'units': unit_lines, 'notes': notes,
            'read': list(g.get('read') or [])}
