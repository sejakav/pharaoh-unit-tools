"""Self-test of ox and camel clips of your own (round 9, docs/designs/beastclips.md; unit_horse_anim.py).

Written 8 Dec 2026 by a separate AI (Claude, builder "beastclips"), not by this toolkit's author. Pure Python with the
fakes of test_beasts.py (the Sea Peoples' oxen chariot on ox1_oxen_draught, the Ahlamu camel riders and pack camels on
camel01_warcamel with the rider table hu1_warcamel_spear_and_shield), CA's real animation tables (ca_samples' animpack,
or TW_CA_REAL2's), and SYNTHETIC CA ox and camel clips on the real oxen01 / camel01 skeletons (oxen01_bind.json,
camel01_bind.json) with the lengths and paths of CA's real clips (measured 8 Dec 2026: ox walk 17 frames 1.20 m, slot 53
19 frames 2.60 m, run 11 frames 2.76 m starting 0.49 m ahead; camel walk 33 frames 2.12 m, trot 17 / 4.63 m, canter and
gallop 11 / 5.94 and 9.89 m). Where CA's real mount samples are on this machine (/home/claude/ca_real2, or
TW_CA_REAL2), CA's own ox and camel clips, the rider pairing and a build on them are checked (skipped otherwise).

    py test_beastclips.py

Prints PASS / FAIL / SKIP lines and exits with 1 on a FAIL.
"""
import copy
import glob
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np   # noqa: E402
import test_beasts as tb   # noqa: E402
import test_chariot as tc   # noqa: E402
import test_horse as th   # noqa: E402
import test_rider as tr   # noqa: E402
import tw_anim   # noqa: E402
import unit_anim as uanim   # noqa: E402
import unit_chariot as ch   # noqa: E402
import unit_creator as uc   # noqa: E402
import unit_horse_anim as uha   # noqa: E402
import unit_rider as urider   # noqa: E402

RESULTS = tc.RESULTS
check = tc.check
OXEN, CAMEL, PACK, HORSE, FOOT = tb.OXEN, tb.CAMEL, tb.PACK, tb.HORSE, tb.FOOT
OKEY, CKEY = 'my_mod_proud_oxen', 'my_mod_proud_camels'
OX_T, CAMEL_T = 'ox1_oxen_draught', 'camel01_warcamel'
SK = {s: json.load(open(os.path.join(HERE, f'{s}_bind.json'), encoding='utf-8')) for s in ('oxen01', 'camel01', 'horse01')}
LEGS = {'oxen01': {'upperarm_left': 0.0, 'upperarm_right': 0.5, 'leg_left_0': 0.75, 'leg_right_0': 0.25},
        'camel01': {'left_upperarm': 0.0, 'right_upperarm': 0.5, 'left_leg_0': 0.75, 'right_leg_0': 0.25},
        'horse01': {'upperarm_left': 0.0, 'upperarm_right': 0.5, 'leg_left_0': 0.75, 'leg_right_0': 0.25}}
# (frames, travel m, animroot start z) of CA's real clips per slot role (measured); anything else: 41 frames, still
LEN = {'oxen01': {'walk': (17, 1.2, 0.0), 'canter': (19, 2.6, 0.0), 'gallop': (11, 2.76, 0.487),
                  'charge': (9, 2.62, 0.476), 'stand': (125, 0.0, 0.0), 'idle': (105, 0.0, 0.0),
                  'attack': (27, 0.0, 0.0), 'death': (67, 0.0, 0.0)},
       'camel01': {'walk': (33, 2.12, 0.0), 'trot': (17, 4.63, 0.0), 'canter': (11, 5.94, 0.0),
                   'gallop': (11, 9.888, 0.0), 'charge': (11, 9.888, 0.0), 'stand': (93, 0.0, 0.0),
                   'idle': (47, 0.0, 0.0), 'combat idle': (63, 0.0, 0.0), 'attack': (63, 0.0, 0.0),
                   'death': (41, 0.0, 0.0)}}


def _qmul(a, b):
    x1, y1, z1, w1 = a
    x2, y2, z2, w2 = b
    return (w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
            w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2)


def gait(skel, n, travel, start=0.0, neck_deg=0.0, swing=20.0):
    """A synthetic clip on a mount skeleton: bind pose, the animroot from `start` along +z by `travel` m, legs swinging,
    the neck turned neck_deg."""
    sk = SK[skel]
    names = [b[0] for b in sk['bones']]
    bones = [(nm, names.index(p) if p else -1) for nm, p in sk['bones']]
    frames = []
    for k in range(n):
        u = k / (n - 1)
        fr = {}
        for i, nm in enumerate(names):
            t, q = [tuple(x) for x in sk['bind'][nm]]
            if nm == 'animroot':
                t = (0.0, 0.0, start + travel * u)
            elif nm == 'root':
                t = (t[0], t[1] + 0.03 * math.sin(4 * math.pi * u), t[2])
            elif nm in LEGS[skel] or nm == 'neck_0':
                a = math.radians(neck_deg if nm == 'neck_0' else swing * math.sin(2 * math.pi * (u + LEGS[skel][nm]))) / 2
                q = _qmul(q, (math.sin(a), 0.0, 0.0, math.cos(a)))
            fr[i] = (t, q)
        frames.append(fr)
    return uanim._write_anim(skel, bones, frames, 20.0)


def ca_files(tables):
    """{game path: synthetic clip} for every clip the ox and camel tables name, CA's lengths and paths by slot role."""
    out = {}
    for t, skel in ((OX_T, 'oxen01'), (CAMEL_T, 'camel01')):
        for r in tables.frg(t)['rows']:
            p = r['anim'].replace('\\', '/').lower()
            if p in out or 'skeletons/' in p:
                continue
            n, d, z = LEN[skel].get(uha.slot_role(r['slot'], uanim.clip_name(p), skel), (41, 0.0, 0.0))
            out[p] = gait(skel, n, d, z, swing=12.0)
    return out


def own_folder(clips):
    """A clip set folder as the add-on writes it (round 9): {file: (bytes, role, source)} plus clips.json, the ox and
    camel clips' facts under "mount", a horse clip's under "horse"."""
    d = tempfile.mkdtemp(prefix='beastclips_test_')
    listed = []
    for f, (data, role, source) in clips.items():
        open(os.path.join(d, f), 'wb').write(data)
        a = tw_anim.read(data)
        n = len(list(tw_anim.frames(a)))
        e = {'file': f, 'name': f[:-5], 'seconds': (n - 1) / 20, 'frames': n, 'speed': 0, 'direction': 'forward',
             'role': role}
        facts = {'source': source, 'kept_path': bool(source), 'frames': n}
        if a['skeleton'] in ('oxen01', 'camel01'):
            e.update(skeleton=a['skeleton'], mount=dict(facts, animal='ox' if a['skeleton'] == 'oxen01' else 'camel'))
        elif a['skeleton'] == 'horse01':
            e.update(skeleton='horse01', horse=facts)
        listed.append(e)
    json.dump({'format': 'tw_unit_bridge pharaoh clips 1', 'skeleton': 'humanoid01', 'fps': 20, 'clips': listed},
              open(os.path.join(d, 'clips.json'), 'w'))
    return d


def spec(src, key, folder, slots):
    return {'clone_from': src, 'key': key, 'name': 'Proud', 'horse_anim': {'clips': folder, 'slots': slots}}


def run(g, files, tables, s, rows=None, entries=()):
    rows = rows or tc.unit_rows(g, s['clone_from'], s['key'])
    log = {}
    res = uha.build(g, files, tables, s, rows, log, list(entries))
    return res, rows, log


def problem(g, files, tables, s):
    try:
        run(g, files, tables, s)
    except uc.Problem as e:
        return str(e)
    return None


def tracks(data):
    a = tw_anim.read(data)
    return a, list(tw_anim.frames(a, uha._bind(a['bones'], a['skeleton'])))


def same_path(files, out, ca_path):
    """(frame counts equal, worst animroot error in m) of a fitted clip against its CA clip."""
    a, fa = tracks(out)
    c, fc = tracks(files.read(ca_path))
    err = max(float(np.linalg.norm(np.subtract(x[0][0], y[0][0]))) + (1 - abs(float(np.dot(x[0][1], y[0][1]))))
              for x, y in zip(fa, fc))
    return len(fa) == len(fc), err, a


# ---------------------------------------------------------------- the fakes

def main():
    if not tr.have(uanim.TABLES):
        print("[SKIP] CA's animation tables (ca_samples) not on this machine")
        return
    tables = uanim.Tables(tr.Disk())
    if OX_T not in tables.entries or CAMEL_T not in tables.entries:
        print('[SKIP] the animation tables have no ox1_oxen_draught / camel01_warcamel')
        return
    ca = ca_files(tables)
    files = tr.Disk(ca)
    g = tb.game()
    before = copy.deepcopy(g.t)
    clips = {'ox_walk.anim': (gait('oxen01', 21, 1.5, neck_deg=-12.0), 'walk', ''),
             'ox_run.anim': (gait('oxen01', 11, 2.8, neck_deg=-8.0), 'gallop', ''),
             # an edit of CA's slot 53 clip: the add-on guessed "idle" from CA's name, it goes back to slot 53
             'ox_jog_edit.anim': (gait('oxen01', 19, 2.6, neck_deg=-5.0), 'idle', 'ox_cathay_locomotion_idle_01'),
             'ox_long.anim': (gait('oxen01', 61, 2.0), 'charge', ''),
             'ox_death.anim': (gait('oxen01', 41, 0.0), 'death', ''),
             'camel_walk.anim': (gait('camel01', 33, 2.4, neck_deg=-15.0), 'walk', ''),
             'camel_gallop.anim': (gait('camel01', 11, 9.0, neck_deg=-10.0), 'gallop', ''),
             'camel_bite.anim': (gait('camel01', 63, 0.0, neck_deg=25.0), 'attack', ''),
             'camel_long_idle.anim': (gait('camel01', 200, 0.0), 'idle', ''),
             'camel_death.anim': (gait('camel01', 41, 0.0), 'death', ''),
             'horse_walk.anim': (gait('horse01', 27, 1.7), 'walk', '')}
    folder = own_folder(clips)
    try:
        _page(g, tables, folder)
        _oxen(g, files, tables, folder)
        _camels(g, files, tables, folder)
        _refusals(g, files, tables, folder)
        _copy(g, files, tables)
        _editor(g, tables, folder)
        check('no CA row changed', g.t == before)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _page(g, tables, folder):
    f = tb.beast_files()
    c = (uha.add_to(g, tables, ch.describe(g, f, OXEN))['horse'].get('clips') or {})
    check('page: the oxen chariot takes ox clips (ox1_oxen_draught: walk, jog, run, charge, no trot)', c.get('can')
          and c.get('one') == 'ox' and c.get('skeleton') == 'oxen01' and c.get('table') == OX_T
          and {'walk', 'canter', 'gallop', 'charge', 'attack'} <= set(c.get('roles', [])) and 'trot' not in c['roles'], str(c))
    for unit in (CAMEL, PACK):
        c = (uha.add_to(g, tables, ch.describe(g, f, unit))['horse'].get('clips') or {})
        check(f'page: {"camel riders" if unit == CAMEL else "pack camels"} take camel clips (camel01_warcamel, with a trot)',
              c.get('can') and c.get('one') == 'camel' and c.get('table') == CAMEL_T and 'trot' in c.get('roles', []),
              str(c))
    c = (uha.add_to(g, tables, ch.describe(g, f, HORSE))['horse'].get('clips') or {})
    check('page: horses read as before (no ox/camel words added)', c.get('can') and 'one' not in c and 'skeleton' not in c,
          str(c))
    ox = {a['slot']: a for a in uha.actions(tables, OX_T, 'oxen01')}
    check('ox slots by number: 53 (CA plays ox_cathay_locomotion_idle_01, a jog) is the canter, 54 (oxen_run_02) the '
          'gallop, 128 the charge, 48/59 no role, 230 a death', ox[53]['role'] == 'canter' and ox[54]['role'] == 'gallop'
          and ox[128]['role'] == 'charge' and ox[48]['role'] == '' and ox[59]['role'] == '' and ox[230]['role'] == 'death'
          and 0 not in ox and 2 not in ox, str({s: ox[s]['role'] for s in (48, 53, 54, 59, 128)}))
    cam = {a['slot']: a for a in uha.actions(tables, CAMEL_T, 'camel01')}
    check('camel slots: 505-512 (camel01_sync_atk_* / atk_*) are attacks, 1811 the walk copy, 1263 a combat idle, '
          '505 pairs with the rider\'s 2127', all(cam[s]['role'] == 'attack' for s in range(505, 513))
          and cam[1811]['role'] == 'walk' and cam[1263]['role'] == 'combat idle' and cam[505]['paired'] == 2127,
          str({s: cam[s]['role'] for s in (505, 512, 1811, 1263)}))
    own = uanim.own_clips(folder)['clips']
    slots, lines = uha.autofill(tables, OX_T, own, 'oxen01')
    text = ' | '.join(lines)
    check('ox autofill: walk 42, your run in 54, the charge 128 (your charge clip), CA\'s jog edit back in 53 (not the '
          'idles), no horse or camel clip', slots.get('42', {}).get('own') == ['ox_walk.anim']
          and slots.get('54', {}).get('own') == ['ox_run.anim'] and slots.get('53', {}).get('own') == ['ox_jog_edit.anim']
          and slots.get('128', {}).get('own') == ['ox_long.anim'] and '32' not in slots and '230' not in slots
          and not any('camel' in x['own'][0] or 'horse' in x['own'][0] for x in slots.values()), str(sorted(slots)))
    check('ox autofill words: Jogging / Running, the chariot crashes with CA\'s ox fall, others left out as not ox clips',
          'Jogging: your ox_jog_edit' in text and 'Running: your ox_run' in text and "CA's ox fall" in text
          and 'Left out, not ox clips' in text and 'horse_walk' in text and 'on the ox rig' in text, text)
    slots, lines = uha.autofill(tables, CAMEL_T, own, 'camel01')
    text = ' | '.join(lines)
    check('camel autofill: walk in 42 and 1811, gallop in 54, 1817 and the charge 128, attacks 505-512, idles',
          slots.get('42', {}).get('own') == ['camel_walk.anim'] and slots.get('1811', {}).get('own') == ['camel_walk.anim']
          and all(slots.get(s, {}).get('own') == ['camel_gallop.anim'] for s in ('54', '128', '1817'))
          and all(str(s) in slots for s in range(505, 513)) and '32' in slots and '230' not in slots, str(sorted(slots)))
    check('camel autofill words: the charge takes your gallop, deaths stay CA\'s (the rider falls with the camel)',
          'your gallop there too' in text and "CA's camel fall" in text and 'Left out, not camel clips' in text, text)


def _oxen(g, files, tables, folder):
    s = spec(OXEN, OKEY, folder, {'42': {'own': ['ox_walk.anim']}, '53': {'own': ['ox_jog_edit.anim']},
                                  '54': {'own': ['ox_run.anim']}})
    res, rows, log = run(g, files, tables, s)
    hk = f'{OKEY}_oxen'
    check('oxen: one table of the unit\'s own, <key>_oxen, no rider table (the oxen pull the chariot)',
          [e['name'] for e, _f, _o in res] == [hk] and res[0][0]['skeleton'] == 'oxen01', str([e['name'] for e, _f, _o in res]))
    frg = uanim.read_frg(res[0][1][f'animations/animation_tables/{hk}.frg'])
    ca_rows = tables.frg(OX_T)['rows']
    own = res[0][2]
    want = {42: 'ox_walk_on_ox_cathay_walk_1_01.anim', 53: 'ox_jog_edit_on_ox_cathay_locomotion_idle_01.anim',
            54: 'ox_run_on_oxen_run_02.anim'}
    got = {r['slot']: r['anim'] for r in frg['rows'] if r['slot'] in want}
    check('oxen: slots 42/53/54 play your clips under animations/battle/oxen01/<key>/, every other row CA\'s, CA\'s '
          'timing files kept', all(got[k] == f'animations/battle/oxen01/{OKEY}/{v}' for k, v in want.items())
          and [r for r in frg['rows'] if r['slot'] not in want] == [r for r in ca_rows if r['slot'] not in want]
          and all((r['meta'], r['snd']) == (c['meta'], c['snd']) for r in frg['rows'] for c in ca_rows
                  if r['slot'] == c['slot'] and r['slot'] in want), str(got))
    ok = []
    for slot, name in want.items():
        ca_path = next(r['anim'] for r in ca_rows if r['slot'] == slot)
        frames_ok, err, a = same_path(files, own[f'animations/battle/oxen01/{OKEY}/{name}'], ca_path)
        ok.append((slot, frames_ok, round(err * 1000, 3), a['skeleton'], len(a['bones']), a['version']))
    check('oxen: each fitted clip has its CA clip\'s frame count and animroot on every frame (the run\'s 0.49 m start '
          'too), version 7, oxen01, 110 bones', all(x[1] and x[2] < 0.1 and x[3:] == ('oxen01', 110, 7) for x in ok), str(ok))
    _a, fr = tracks(own[f'animations/battle/oxen01/{OKEY}/ox_run_on_oxen_run_02.anim'])
    check('oxen: the run starts where CA\'s does, 0.49 m ahead', abs(fr[0][0][0][2] - 0.487) < 1e-3, str(fr[0][0][0]))
    m = {r['key']: r for r in rows.get('mounts', [])}
    land = rows['land_units'][0]
    bat = {r['key']: r for r in rows.get('battle_animations_table', [])}
    check('oxen: mounts row <key>_oxen (a copy of CA\'s) names the table, the chariot\'s oxen pointed at it, its '
          'battle_animations_table row on oxen01; the crew\'s table untouched', m.get(hk, {}).get('animation') == hk
          and m[hk]['entity'] == 'phar_oxen' and land['mount'] == hk and bat.get(hk, {}).get('skeleton') == 'oxen01'
          and land['man_animation'] == 'hu1_wm_chariot01_spear', str((m.get(hk), land['mount'], bat.get(hk))))
    notes = ' '.join(log.get('notes', []))
    check('oxen notes: Ox clips, the team stays in step with the chariot, the jog edit plays as CA\'s length',
          'Ox clips: its own ox table' in notes and 'stays in step with the chariot' in notes, notes)
    # your own ox (round 8) and your own ox clips share one mounts row
    model = th.sample_model('oxen01')
    if not model:
        print('[SKIP] own ox + own ox clips: no CA sample model to stand in for the user\'s ox')
        return
    d = th.folder_with(model)
    try:
        g2 = tb.game()
        s2 = dict(spec(OXEN, OKEY, folder, {'42': {'own': ['ox_walk.anim']}}), horse={'folder': d})
        _out, rows2, _log, _w = tb.run(g2, s2)
        res2, rows2, log2 = run(g2, files, tables, s2, rows=rows2)
        m2 = [r for r in rows2.get('mounts', []) if r['key'].startswith(OKEY)]
        check('your own ox AND your own ox clips: one mounts row <key>_oxen, your look and your table',
              len(m2) == 1 and m2[0]['variant'] == hk and m2[0]['animation'] == hk and "your ox's look" in
              ' '.join(log2.get('notes', [])), str(m2))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _camels(g, files, tables, folder):
    s = spec(CAMEL, CKEY, folder, {'42': {'own': ['camel_walk.anim']}, '54': {'own': ['camel_gallop.anim']},
                                   '128': {'own': ['camel_gallop.anim']}, '505': {'own': ['camel_bite.anim']}})
    res, rows, log = run(g, files, tables, s)
    hk = f'{CKEY}_camel'
    names = [e['name'] for e, _f, _o in res]
    check('camel riders: a camel table <key>_camel and a copy of the rider\'s table under the unit\'s key that rides it',
          names == [hk, CKEY] and res[1][0]['mount'] == hk and res[0][0]['skeleton'] == 'camel01', str(names))
    rider = uanim.read_frg(res[1][1][f'animations/animation_tables/{CKEY}.frg'])
    check('camel riders: the rider table copy has CA\'s rows unchanged (clips stay paired slot for slot)',
          rider['rows'] == tables.frg(tb.CAMEL_TABLE)['rows'], '')
    land = rows['land_units'][0]
    check('camel riders: land unit rides <key>_camel and plays <key> as the rider\'s table',
          land['mount'] == hk and land['man_animation'] == CKEY, str((land['mount'], land['man_animation'])))
    frg = uanim.read_frg(res[0][1][f'animations/animation_tables/{hk}.frg'])
    ca_rows = tables.frg(CAMEL_T)['rows']
    ok = []
    for slot in (42, 54, 128, 505):
        r = next(r for r in frg['rows'] if r['slot'] == slot)
        ca_path = next(c['anim'] for c in ca_rows if c['slot'] == slot)
        frames_ok, err, a = same_path(files, res[0][2][r['anim']], ca_path)
        ok.append((slot, frames_ok, round(err * 1000, 3), a['skeleton'], len(a['bones'])))
    check('camel riders: walk, gallop, charge and attack fitted to CA\'s frame count and animroot (camel01, 53 bones), '
          'so the rider\'s clips stay paired frame for frame', len(frg['rows']) == len(ca_rows)
          and all(x[1] and x[2] < 0.1 and x[3:] == ('camel01', 53) for x in ok), str(ok))
    notes = ' '.join(log.get('notes', []))
    check('camel notes: Camel clips, the rider\'s table rides the camel table', 'Camel clips: its own camel table' in notes
          and f'rides {hk}' in notes, notes)
    # the unit's own rider table built this run (Use my clips for the rider) is pointed at the camel's table
    entry = dict(tables.entries[tb.CAMEL_TABLE], name=tb.CAMEL_TABLE)
    res2, _r, log2 = run(g, files, tables, s, entries=[entry])
    check('camel riders: a rider table built this run is pointed at <key>_camel instead of a copy',
          [e['name'] for e, _f, _o in res2] == [hk] and entry['mount'] == hk, str(entry.get('mount')))
    # the bind pose that fills tracks a clip leaves out is the camel's own
    b = uha._bind([('hump', 5), ('neck_4', 37)], 'camel01')
    check('fitting fills left-out tracks with the camel\'s own bind pose (camel01_bind.json)',
          b[0] == tuple(map(tuple, SK['camel01']['bind']['hump'])) and b[1] == tuple(map(tuple, SK['camel01']['bind']['neck_4'])),
          str(b))


def _refusals(g, files, tables, folder):
    def p(src, key, slots, gg=None):
        return problem(gg or g, files, tables, spec(src, key, folder, slots))
    g2 = tb.game()
    g2.t['battle_animations_table'].append({'key': f'{OKEY}_oxen', 'skeleton': 'oxen01'})
    cases = [
        ('an ox death', p(OXEN, OKEY, {'230': {'own': ['ox_death.anim']}}), "the ox's deaths stay CA's"),
        ('a trot on oxen (no slot 43)', p(OXEN, OKEY, {'43': {'own': ['ox_walk.anim']}}), "the ox's table ox1_oxen_draught "
                                                                                          'has no action in slot 43'),
        ('a horse clip on oxen', p(OXEN, OKEY, {'42': {'own': ['horse_walk.anim']}}), "not the ox's (oxen01)"),
        ('a camel clip on oxen', p(OXEN, OKEY, {'42': {'own': ['camel_walk.anim']}}), "it's a camel01 clip"),
        ('an ox clip on camels', p(CAMEL, CKEY, {'42': {'own': ['ox_walk.anim']}}), "not the camel's (camel01): it's an "
                                                                                     'oxen01 clip'),
        ('an ox clip seven times CA\'s charge', p(OXEN, OKEY, {'128': {'own': ['ox_long.anim']}}),
         "An ox clip can't change the length of its slot: the chariot is paired"),
        ('a camel idle ten times too long', p(CAMEL, CKEY, {'32': {'own': ['camel_long_idle.anim']}}),
         "the rider's clip (slot 2180) is paired"),
        ('row 2 (the skeleton)', p(OXEN, OKEY, {'2': {'own': ['ox_walk.anim']}}), "holds the ox's skeleton"),
        ('a key already taken', p(OXEN, OKEY, {'42': {'own': ['ox_walk.anim']}}, gg=g2), 'already has'),
        ('a mount on an unknown skeleton', p(OXEN, OKEY, {'42': {'own': ['ox_walk.anim']}}, gg=th.unknown_beast()),
         "which the tools don't know"),
    ]
    for what, got, want in cases:
        check(f'refused in plain words: {what}', got and want in got, got)
    long = p(CAMEL, CKEY, {'32': {'own': ['camel_long_idle.anim']}})
    check('the length refusal names the way out in the camel\'s words (Import CA Camel Clip)',
          long and 'Import CA Camel Clip' in long and "the camel's idle" in long, long)


def _copy(g, files, tables):
    for unit, skel, roles, first in ((OXEN, 'oxen01', ['stand', 'idle', 'combat idle', 'walk', 'canter', 'gallop', 'charge',
                                                         'attack'], 'ox_cathay_locomotion_idle_01'),
                                     (CAMEL, 'camel01', ['stand', 'idle', 'combat idle', 'walk', 'trot', 'canter', 'gallop',
                                                         'charge', 'attack'], 'camel01_canter')):
        d = tempfile.mkdtemp(prefix='beastclips_copy_')
        try:
            json.dump({'unit': unit, 'skeleton': skel, 'models': []}, open(os.path.join(d, 'parts.json'), 'w'))
            got = uha.copy_clips(g, files, tables, unit, d)
            parts = json.load(open(os.path.join(d, 'parts.json')))
            canter = next((c for c in got['clips'] if c['role'] == 'canter'), {})
            word = 'Ox' if skel == 'oxen01' else 'Camel'
            check(f'Copy CA\'s mount ({word.lower()}): one CA clip per role into clips/, the canter slot\'s {first}, '
                  f'parts.json says Add Pharaoh {word} Rig', [c['role'] for c in got['clips']] == roles
                  and canter.get('file') == f'clips/{first}.anim'
                  and all(os.path.isfile(os.path.join(d, c['file'])) for c in got['clips'])
                  and parts.get('clips') == got['clips'] and f'Add Pharaoh {word} Rig' in parts.get('clips_note', '')
                  and f'Import CA {word} Clip' in parts['clips_note'], str([(c['role'], c['file']) for c in got['clips']]))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    d = tempfile.mkdtemp(prefix='beastclips_copy_')
    try:
        got = uha.copy_clips(th.unknown_beast(), files, tables, OXEN, d)
        check('Copy CA\'s mount: an unknown skeleton copies nothing, said plainly', not got['clips']
              and "don't know" in ' '.join(got['clip_notes']), str(got))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _editor(g, tables, folder):
    try:
        import editor
    except Exception as e:   # the editor needs its own folder layout; say so rather than fail
        print(f'[SKIP] editor hooks: editor.py did not import here ({type(e).__name__}: {e})')
        return

    class Fake:
        gdb, files, lock = g, tb.beast_files(), threading.Lock()

        def _anim_tables(self):
            return tables
    f = Fake()
    d = editor.Data.chariot(f, CAMEL)
    check('editor: the rider read-out carries the Camel clips choice', (d['horse'].get('clips') or {}).get('one') == 'camel',
          str(d['horse'].get('clips')))
    r = editor.Data.horse_anim_autofill(f, OXEN, folder)
    check('editor: Use my clips for the oxen (/api/horse/anim/autofill) fills by the ox\'s slots',
          r['table'] == OX_T and {'42', '53', '54', '128'} <= set(r['slots']), str(r['slots']))


# ---------------------------------------------------------------- CA's real ox and camel files (when on this machine)
REAL = os.environ.get('TW_CA_REAL2') or '/home/claude/ca_real2'


class RealDisk:
    """Game files from the folder of real CA samples (never committed), then ca_samples."""
    def __init__(self):
        self.base = tr.Disk()

    def _p(self, p):
        q = os.path.join(REAL, p.replace('\\', '/').lower())
        return q if os.path.isfile(q) else None

    def exists(self, p):
        return self._p(p) is not None or self.base.exists(p)

    def read(self, p):
        q = self._p(p)
        return open(q, 'rb').read() if q else self.base.read(p)


def real():
    clips = {s: sorted(glob.glob(os.path.join(REAL, f'animations/battle/{s}/**/*.anim'), recursive=True))
             for s in ('oxen01', 'camel01')}
    if not all(clips.values()) or not os.path.isfile(os.path.join(REAL, uanim.TABLES)):
        print(f'[SKIP] real CA ox and camel clips: none under {REAL}')
        return
    disk = RealDisk()
    tables = uanim.Tables(disk)
    for skel, paths in clips.items():
        bad, vers = [], set()
        for f in paths:
            b = open(f, 'rb').read()
            vers.add(struct.unpack_from('<I', b, 0)[0])
            a = tw_anim.read(b)
            if a['fps'] != 20 or a['skeleton'] != skel or [[n, ''] for n, _p in a['bones']][:1] != [['animroot', '']] \
                    or [n for n, _p in a['bones']] != [n for n, _p in SK[skel]['bones']]:
                bad.append(os.path.basename(f))
        check(f'real: all {len(paths)} CA {skel} clips are version 7, 20 fps, the bones of {skel}_bind.json in its order',
              not bad and vers == {7}, f'{bad[:4]} versions {vers}')
    # the camel riders pair with the camel frame for frame (deaths and the rider's 1998 against the camel's stand apart)
    pairs, off = [], []
    for rt in sorted(n for n, e in tables.entries.items() if e.get('mount') == CAMEL_T):
        rrows, crows = tables.frg(rt)['rows'], tables.frg(CAMEL_T)['rows']
        for rs, (_w, cs, _a) in urider.RIDER_SLOTS.items():
            if cs is None or cs == 1:
                continue
            for x, y in zip([r['anim'] for r in rrows if r['slot'] == rs], [r['anim'] for r in crows if r['slot'] == cs]):
                if disk.exists(x) and disk.exists(y):
                    _a, fa = tracks(disk.read(x))
                    _c, fc = tracks(disk.read(y))
                    d = abs((fa[-1][0][0][2] - fa[0][0][0][2]) - (fc[-1][0][0][2] - fc[0][0][0][2]))
                    pairs.append((rs, len(fa) == len(fc), d))
                    if 'death' not in y and (len(fa) != len(fc) or d > 0.01):
                        off.append((rs, uanim.clip_name(x), len(fa), uanim.clip_name(y), len(fc), round(d, 3)))
    check(f'real: CA\'s camel rider clips and the camel clips they pair with have the same length and path ({len(pairs)} '
          'pairs; deaths apart)', pairs and not off and sum(p[1] for p in pairs) >= len(pairs) - 2, str(off[:6]))
    # CA's own clips fit to themselves exactly (the ox run starts 0.49 m ahead)
    for path in ('animations/battle/oxen01/locomotion/oxen_run_02.anim', 'animations/battle/camel01/cycles/camel01_walk.anim'):
        data, rep = uha.fit(disk.read(path), disk.read(path))
        frames_ok, err, a = same_path(disk, data, path)
        check(f'real: CA\'s {uanim.clip_name(path)} fitted onto itself keeps its {len(tracks(data)[1])} frames and path '
              f'exactly', frames_ok and err < 1e-4 and abs(rep['factor'] - 1) < 1e-9, f'{err * 1000:.4f} mm')
    # a build on the real files: oxen and camels from synthetic clips of yours
    g = tb.game()
    folder = own_folder({'ox_walk.anim': (gait('oxen01', 19, 1.4), 'walk', ''),
                         'ox_run.anim': (gait('oxen01', 11, 2.9), 'gallop', ''),
                         'camel_walk.anim': (gait('camel01', 31, 2.0), 'walk', ''),
                         'camel_trot.anim': (gait('camel01', 17, 4.5), 'trot', ''),
                         'camel_gallop.anim': (gait('camel01', 11, 9.5), 'gallop', '')})
    try:
        for unit, key, table, skel in ((OXEN, OKEY, OX_T, 'oxen01'), (CAMEL, CKEY, CAMEL_T, 'camel01')):
            slots, _lines = uha.autofill(tables, table, uanim.own_clips(folder)['clips'], skel)
            res, rows, log = run(g, disk, tables, spec(unit, key, folder, slots))
            own = res[0][2]
            rows_by = {r['anim']: r for r in uanim.read_frg(next(iter(res[0][1].values())))['rows']}
            worst, bad = 0.0, []
            for pth, dat in own.items():
                ca_path = next(r['anim'] for r in tables.frg(table)['rows'] if rows_by.get(pth, {}).get('slot') == r['slot'])
                frames_ok, err, _a = same_path(disk, dat, ca_path)
                worst = max(worst, err)
                if not frames_ok:
                    bad.append(pth)
            check(f'real: a {skel} build on CA\'s real clips: {len(own)} fitted clips, each with its CA clip\'s length and '
                  'path', len(own) >= 3 and not bad and worst < 1e-4, f'{bad[:3]} worst {worst * 1000:.3f} mm')
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    for unit, n, walk_s in ((OXEN, 8, 0.8), (CAMEL, 9, 1.6)):
        d = tempfile.mkdtemp(prefix='beastclips_realcopy_')
        try:
            json.dump({'unit': unit, 'models': []}, open(os.path.join(d, 'parts.json'), 'w'))
            got = uha.copy_clips(tb.game(), disk, tables, unit, d)
            walk = next((c for c in got['clips'] if c['role'] == 'walk'), {})
            check(f'real: Copy CA\'s mount copies {n} real clips, the walk {walk_s:.2f} s',
                  len(got['clips']) == n and walk.get('seconds') == walk_s, str([(c['role'], c['seconds']) for c in got['clips']]))
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    main()
    real()
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
