"""Self-test of the guided new-unit steps (roadmap A10, unit_steps.py and the editor's /api/unit/steps).

Written 8 Dec 2026 by a separate AI (Claude, builder "a10"), not by this toolkit's author. Pure Python, no game files:
the art and clips folders are made in a temporary folder, the editor's Data is a bare object (nothing of the game is
read), and the endpoint is called over a local web server on a free port.

    py test_steps.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_steps as us   # noqa: E402

RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


def touch(path, data=b'x'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())
    return path


def base(**kw):
    u = {'clone_from': 'phar_main_pharaoh_elite_royal_khopesh_guards', 'key': 'mymod_sun_guard', 'name': 'Sun Guard'}
    u.update(kw)
    return u


def by_n(r):
    return {s['n']: s for s in r['steps']}


JARGON = ('slot', 'table', 'frg', 'rigid_model', 'land_units', 'variantmesh', '.bin')


def t_copy(tmp):
    r = us.steps({'clone_from': '', 'key': '', 'name': ''})
    s = by_n(r)
    check('nothing copied: step 1 needs you, the rest waits', s[1]['state'] == 'todo' and s[1]['go']['focus'] == '#q'
          and all(s[n]['line'] == 'After step 1.' for n in (2, 3, 4, 5, 6)), [x['state'] for x in r['steps']])
    check('the next line points at step 1', r['current'] == 1 and r['next'].startswith('Step 1'), r['next'])
    s = by_n(us.steps(base(name='')))
    check('no name: step 1 asks for one in section 2', s[1]['state'] == 'todo' and s[1]['go'] == {'section': 2, 'focus': '#name'})
    s = by_n(us.steps(base(key='Bad Key')))
    check('a bad key: step 1 says what a key needs', s[1]['state'] == 'todo' and 'lowercase' in s[1]['line'])
    s = by_n(us.steps(base(), ui={}, src_name='Royal Khopesh Guards'))
    check('copied: step 1 done, says from what', s[1]['state'] == 'done' and 'Royal Khopesh Guards' in s[1]['line'])


def t_model(tmp):
    s = by_n(us.steps(base()))
    check('no own model: step 2 optional, goes to the tick box', s[2]['state'] == 'optional' and s[2]['go'] == {'section': 7, 'focus': '#arton'})
    s = by_n(us.steps(base(), ui={'art_on': True}))
    check('ticked, no folder: needs you, to the library list', s[2]['state'] == 'todo' and s[2]['go']['focus'] == '[data-lib=art]')
    s = by_n(us.steps(base(art={'folder': os.path.join(tmp, 'gone'), 'mode': 'whole'})))
    check('folder missing: needs you', s[2]['state'] == 'todo' and 'isn\'t there' in s[2]['line'])
    empty = os.path.join(tmp, 'art_empty'); os.makedirs(empty)
    touch(os.path.join(empty, 'sun_guard_base_colour.dds'))
    s = by_n(us.steps(base(art={'folder': empty, 'mode': 'whole'})))
    check('textures but no model: export from Blender', s[2]['state'] == 'todo' and 'Export Pharaoh Unit' in s[2]['line'])
    whole = os.path.join(tmp, 'art_whole')
    touch(os.path.join(whole, 'sun_guard.rigid_model_v2')); touch(os.path.join(whole, 'sun_guard_standin.rigid_model_v2'))
    s = by_n(us.steps(base(art={'folder': '"' + whole + '"', 'mode': 'whole'})))
    check('a model (stand-in not counted, quotes ignored): done', s[2]['state'] == 'done' and 'whole soldier' in s[2]['line'], s[2]['line'])
    parts = os.path.join(tmp, 'art_parts')
    for p in ('helm_0', 'helm_1', 'body_0'):
        touch(os.path.join(parts, p + '.rigid_model_v2'))
    touch(os.path.join(parts, 'sun_guard_parts.json'), json.dumps({'models': []}))
    s = by_n(us.steps(base(art={'folder': parts, 'mode': 'whole'})))
    check('parts exported, "whole soldier" picked: choose parts', s[2]['state'] == 'todo' and s[2]['go']['focus'] == '#artmode')
    s = by_n(us.steps(base(art={'folder': parts, 'mode': 'parts'})))
    check('parts with parts picked: done', s[2]['state'] == 'done' and 'in parts' in s[2]['line'])
    s = by_n(us.steps(base(art={'folder': whole, 'mode': 'parts'})))
    check('parts picked, no parts list: needs you', s[2]['state'] == 'todo' and 'parts list' in s[2]['line'])
    two = os.path.join(tmp, 'art_two')
    touch(os.path.join(two, 'a.rigid_model_v2')); touch(os.path.join(two, 'b.rigid_model_v2'))
    s = by_n(us.steps(base(art={'folder': two, 'mode': 'whole'})))
    check('two models, not parts: keep one', s[2]['state'] == 'todo' and 'more than one' in s[2]['line'])
    packed = os.path.join(tmp, 'art_pack'); touch(os.path.join(packed, 'sun_guard.pack'))
    s = by_n(us.steps(base(art={'folder': packed, 'mode': 'armour'})))
    check('AssetEditor pack counts as a model', s[2]['state'] == 'done' and 'armour only' in s[2]['line'])
    # A7: the add-on's detail-level check warned (unit_checks.json in the art folder)
    touch(os.path.join(whole, 'unit_checks.json'), json.dumps({'detail': {'status': 'WARN', 'line': 'LOD1 keeps too few triangles'}}))
    s = by_n(us.steps(base(art={'folder': whole, 'mode': 'whole'}), check={'problems': [], 'warnings': []}))
    check('A7 detail warning turns step 2 yellow, without the unit name', s[2]['state'] == 'warn'
          and s[2]['line'].startswith('LOD1 keeps too few') and 'Sun Guard:' not in s[2]['line'], s[2]['line'])
    os.remove(os.path.join(whole, 'unit_checks.json'))


def t_look(tmp):
    s = by_n(us.steps(base()))
    check('no look: optional', s[3]['state'] == 'optional' and s[3]['go']['section'] == 8)
    s = by_n(us.steps(base(look={'slots': {'helm': {'from': 'x'}, 'shield': {'from': 'y'}}, 'standin': 'auto'})))
    check('two parts mixed in: done, no slot names', s[3]['state'] == 'done' and s[3]['line'].startswith('2 parts'))


def clips_dir(tmp, name, clips, write=True):
    d = os.path.join(tmp, name)
    os.makedirs(d, exist_ok=True)
    for c in clips:
        if write:
            touch(os.path.join(d, c['file']), b'\0' * 32)
    touch(os.path.join(d, 'clips.json'), json.dumps({'skeleton': 'humanoid01', 'fps': 20, 'clips': clips}))
    return d


def t_anim(tmp):
    s = by_n(us.steps(base()))
    check('no clips: optional, to the clip sets list', s[4]['state'] == 'optional' and s[4]['go'] == {'section': 10, 'focus': '[data-lib=clips]'})
    d = clips_dir(tmp, 'clips_ok', [{'file': 'idle.anim', 'name': 'idle', 'role': 'stand'}, {'file': 'walk.anim', 'name': 'walk', 'role': 'walk'}])
    s = by_n(us.steps(base(anim={'clips': d, 'slots': {}})))
    check('clips loaded, not used: press Use my clips', s[4]['state'] == 'todo' and 'Use my clips' in s[4]['line']
          and s[4]['line'].startswith('2 clips') and s[4]['go']['focus'] == '#aautofill', s[4]['line'])
    s = by_n(us.steps(base(anim={'clips': os.path.join(tmp, 'nowhere'), 'slots': {}})))
    check('clips folder without clips.json: needs you, in plain words', s[4]['state'] == 'todo' and 'clips.json' in s[4]['line']
          and not s[4]['line'].startswith('animations:'), s[4]['line'])
    e = clips_dir(tmp, 'clips_none', [{'file': 'idle.anim', 'name': 'idle'}], write=False)
    s = by_n(us.steps(base(anim={'clips': e, 'slots': {}})))
    check('clips.json but no .anim files: export them', s[4]['state'] == 'todo' and 'no clips yet' in s[4]['line'])
    slots = {'1': {'own': 'idle.anim'}, '42': {'own': ['walk.anim'], 'mode': 'add'}, '507': {'from': 'hu1_spear', 'count': 3}}
    s = by_n(us.steps(base(anim={'clips': d, 'slots': slots})))
    check('clips in use: done, counts actions, no slot numbers', s[4]['state'] == 'done' and s[4]['line'].startswith('2 actions play your clips, 1 plays')
          and not any(n in s[4]['line'] for n in ('42', '507')), s[4]['line'])
    w = ['Sun Guard: walk slides its feet about 12 cm a step (CA: 3 cm). Mark the feet planted in Blender and export again']
    s = by_n(us.steps(base(anim={'clips': d, 'slots': slots}), anim_warns=w))
    check('A7 clip warning turns step 4 yellow', s[4]['state'] == 'warn' and s[4]['line'].startswith('walk slides'), s[4]['line'])


def t_card(tmp):
    s = by_n(us.steps(base()))
    check('no own art: the copied card, optional', s[5]['state'] == 'optional')
    s = by_n(us.steps(base(look={'slots': {'helm': {'from': 'x'}}})))
    check('changed look: rendered card by default (as unit_card.default_mode)', s[5]['state'] == 'done' and 'made from its models' in s[5]['line'])
    s = by_n(us.steps(base(look={'slots': {'helm': {'from': 'x'}}}, card={'mode': 'copied'})))
    check('changed look but the copied card: have a look', s[5]['state'] == 'warn')
    s = by_n(us.steps(base(), ui={'card_mode': 'own'}))
    check('own picture chosen, none given: needs you', s[5]['state'] == 'todo' and 'picture' in s[5]['line'])
    s = by_n(us.steps(base(card={'mode': 'own', 'id': '0123456789abcdef'})))
    check('own picture given: done', s[5]['state'] == 'done')
    s = by_n(us.steps(base(), ui={'card_mode': 'game'}))
    check('another game card, none picked: needs you', s[5]['state'] == 'todo')


def t_build(tmp):
    s = by_n(us.steps(base()))
    check('no check yet: step 6 waits for it', s[6]['state'] == 'todo' and 'Checking' in s[6]['line'])
    ok = {'problems': [], 'warnings': [], 'built': False}
    r = us.steps(base(), check=ok)
    s = by_n(r)
    check('all fine: press Build pack, and that is next', s[6]['state'] == 'todo' and 'Build pack' in s[6]['line']
          and r['current'] == 6 and s[6]['go']['focus'] == '#build', r['next'])
    r = us.steps(base(), check={'problems': ['Sun Guard: custom art: no folder at C:\\x'], 'warnings': []})
    check('a problem with this unit: fix this first', by_n(r)[6]['state'] == 'todo' and 'custom art' in by_n(r)[6]['line'])
    r = us.steps(base(), check={'problems': ['Mod name: use 3-80 lowercase letters'], 'warnings': []})
    check('a problem elsewhere: says so', 'elsewhere' in by_n(r)[6]['line'])
    r = us.steps(base(), ui={'card_mode': 'game'}, check=ok)
    check('an earlier step needs you: step 6 says finish it, Next names it', 'step 5' in by_n(r)[6]['line'] and r['current'] == 5
          and r['next'].startswith('Step 5, unit card:'), r['next'])
    r = us.steps(base(), check={'problems': [], 'warnings': ['Sun Guard: x', 'Other Unit: y', 'mymod_sun_guard z']})
    check('warnings about this unit (name or key) counted', by_n(r)[6]['state'] == 'warn' and '2 warnings' in by_n(r)[6]['line'], by_n(r)[6]['line'])
    r = us.steps(base(), check={'problems': [], 'warnings': [], 'built': True})
    check('built: done, everything done', by_n(r)[6]['state'] == 'done' and r['current'] == 0 and r['next'].startswith('Everything'), r['next'])


def t_words(tmp):
    d = clips_dir(tmp, 'clips_w', [{'file': 'idle.anim', 'name': 'idle'}])
    lines = []
    for u, ui in ((base(), {}), (base(anim={'clips': d, 'slots': {}}), {'art_on': True}), (base(), {'card_mode': 'game'})):
        r = us.steps(u, ui=ui, check={'problems': [], 'warnings': []})
        lines += [x['line'] for x in r['steps']] + [x['title'] for x in r['steps']] + [r['next']]
    bad = [ln for ln in lines if any(j in ln.lower() for j in JARGON)]
    check('no game jargon in any line', not bad, bad[:2])
    check('every state is a known one', all(x['state'] in us.STATES for x in us.steps(base())['steps']))


def t_endpoint(tmp):
    import editor
    obj = editor.Data.__new__(editor.Data)   # a bare Data: the steps read nothing of the game
    obj.a7_by_unit = {'mymod_sun_guard': ['Sun Guard: the death "die_a" doesn\'t end low']}
    editor.DATA_OBJ = obj
    srv = ThreadingHTTPServer(('127.0.0.1', 0), editor.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        body = {'unit': base(anim={'slots': {'2': {'own': 'die_a.anim'}}}), 'ui': {'src_name': 'Royal Khopesh Guards'},
                'check': {'problems': [], 'warnings': [], 'built': False}}
        req = urllib.request.Request(f'http://127.0.0.1:{srv.server_address[1]}/api/unit/steps', json.dumps(body).encode(),
                                     {'Content-Type': 'application/json'})
        r = json.load(urllib.request.urlopen(req, timeout=10))
        s = by_n(r)
        check('POST /api/unit/steps answers six steps', [x['n'] for x in r['steps']] == [1, 2, 3, 4, 5, 6])
        check('the endpoint uses the last check\'s A7 warnings for the unit', s[4]['state'] == 'warn' and 'die_a' in s[4]['line'], s[4]['line'])
        check('the endpoint passes the copied unit\'s name', 'Royal Khopesh Guards' in s[1]['line'])
    finally:
        srv.shutdown()
    src = open(os.path.join(HERE, 'editor.py'), encoding='utf-8').read()
    check('Data.run keeps the A7 warnings per unit', 'self.a7_by_unit[u.get(\'key\')] = a7' in src and 'self.a7_by_unit.pop(' in src)
    html = open(os.path.join(HERE, 'editor.html'), encoding='utf-8').read()
    check('the page mounts the strip and passes the check on', 'stepsMount(u);' in html and 'stepsAfterCheck(r, build);' in html
          and "'/api/unit/steps'" in html)


def main():
    tmp = tempfile.mkdtemp(prefix='steps_')
    try:
        for t in (t_copy, t_model, t_look, t_anim, t_card, t_build, t_words, t_endpoint):
            try:
                t(tmp)
            except Exception as exc:   # a crash is a FAIL, not the end of the test
                import traceback
                traceback.print_exc()
                check(t.__name__ + ' ran', False, f'{type(exc).__name__}: {exc}')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == '__main__':
    main()
