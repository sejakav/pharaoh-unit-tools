"""Self-test of unit_horse_anim.py (roadmap D10 P3, part P1: horse clips of your own).

Written 8 Dec 2026 by a separate AI (Claude, builder "horseanim"), not by this toolkit's author. Pure Python with the
fake game database of test_chariot.py / test_horse.py (a horsemen unit shaped like phar_map_fac_ash_assur_horsemen, a
chariot unit like phar_main_nat_low_egyptian_chariots), CA's real animation tables from ca_samples ("Extract animation
samples": hr1_warhorse, hr1_warhorse_draught and the rider tables), and SYNTHETIC CA horse clips: no CA horse clip was
on the build machine, so every horse01 clip the tables name is made here on the real horse01 skeleton (horse01_bind.json),
with the lengths of the paired rider clips (walk 1.30 s, trot 0.80, canter and gallop 0.70). The user's clips are made
the same way and listed in a clips.json as the Unit Bridge add-on writes it (Who moves: Horse).

    py test_horse_anim.py

Prints PASS / FAIL / SKIP lines and exits with 1 on a FAIL.
"""
import copy
import json
import math
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np   # noqa: E402
import test_chariot as tc   # noqa: E402
import test_horse as th   # noqa: E402
import test_rider as tr   # noqa: E402
import tw_anim   # noqa: E402
import unit_anim as uanim   # noqa: E402
import unit_creator as uc   # noqa: E402
import unit_horse_anim as uha   # noqa: E402

RESULTS = tc.RESULTS
check = tc.check
HORSE, CHARIOT, OXEN, FOOT = tc.HORSE, tc.SRC, tc.OXEN, tc.FOOT
KEY, CKEY = 'my_mod_proud_riders', 'my_mod_proud_chariots'
RIDER_TABLE = 'hu1_centa_hr1_warhorse_lance_sword_shield'
with open(os.path.join(HERE, 'horse01_bind.json'), encoding='utf-8') as _fh:
    SK = json.load(_fh)
BONES = [(n, [b[0] for b in SK['bones']].index(p) if p else -1) for n, p in SK['bones']]
NAMES = [n for n, _p in BONES]
LEN = {'walk': (27, 1.3), 'trot': (17, 3.2), 'canter': (15, 5.2), 'gallop': (15, 9.6), 'charge': (15, 9.6),
       'stand': (41, 0.0), 'idle': (61, 0.0), 'combat idle': (41, 0.0), 'attack': (31, 0.0),
       'jump attack': (39, 6.0), 'death': (41, 2.0), '': (21, 0.0)}


def _qmul(a, b):
    x1, y1, z1, w1 = a
    x2, y2, z2, w2 = b
    return (w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
            w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2)


def gait(n, speed, neck_deg=0.0, swing=20.0, path_scale=1.0):
    """A synthetic horse01 clip: bind pose, animroot travelling +z at speed, legs swinging, neck turned neck_deg."""
    frames = []
    phase = {'upperarm_left': 0.0, 'leg_right_0': 0.25, 'upperarm_right': 0.5, 'leg_left_0': 0.75, 'tail_0': 0.3}
    for k in range(n):
        u = k / (n - 1)
        fr = {}
        for i, nm in enumerate(NAMES):
            t, q = [tuple(x) for x in SK['bind'][nm]]
            if nm == 'animroot':
                t = (0.0, 0.0, path_scale * speed * k / 20.0)   # CA's start at the origin (measured, real clips)
            elif nm == 'root':
                t = (t[0], t[1] + 0.03 * math.sin(4 * math.pi * u), t[2])
            elif nm in phase or nm == 'neck_0':
                a = math.radians(neck_deg if nm == 'neck_0' else swing * math.sin(2 * math.pi * (u + phase[nm]))) / 2
                q = _qmul(q, (math.sin(a), 0.0, 0.0, math.cos(a)))
            fr[i] = (t, q)
        frames.append(fr)
    return uanim._write_anim('horse01', BONES, frames, 20.0)


def ca_horse_files(tables):
    """{game path: synthetic clip} for every horse01 clip the two horse tables name; sandstorm canters are 13 frames
    (so the alternatives of one slot differ in length)."""
    out = {}
    for t in ('hr1_warhorse', 'hr1_warhorse_draught'):
        for r in tables.frg(t)['rows']:
            p = r['anim'].replace('\\', '/').lower()
            if p in out or 'skeletons/' in p:
                continue
            role = uha.slot_role(r['slot'], uanim.clip_name(p))
            n, v = LEN.get(role, LEN[''])
            if 'sandstorm_canter' in p:
                n = 13
            out[p] = gait(n, v, swing=12.0)
    return out


def own_folder(clips):
    """A clip set folder as the add-on writes it: {file: (bytes, role)} plus clips.json."""
    d = tempfile.mkdtemp(prefix='horseanim_test_')
    listed = []
    for f, (data, role) in clips.items():
        open(os.path.join(d, f), 'wb').write(data)
        a = tw_anim.read(data)
        n = len(list(tw_anim.frames(a)))
        horse = a['skeleton'] == 'horse01'
        e = {'file': f, 'name': f[:-5], 'seconds': (n - 1) / 20, 'frames': n, 'speed': 0, 'direction': 'forward',
             'role': role}
        if horse:
            e.update(skeleton='horse01', horse={'source': '', 'kept_path': False})
        listed.append(e)
    json.dump({'format': 'tw_unit_bridge pharaoh clips 1', 'skeleton': 'horse01', 'fps': 20, 'clips': listed},
              open(os.path.join(d, 'clips.json'), 'w'))
    return d


def game():
    g = th.game()
    g.t['battle_animations_table'] += [{'key': 'hr1_warhorse_draught_x', 'skeleton': 'horse01'}]
    return g


def tracks(data):
    a = tw_anim.read(data)
    fr = list(tw_anim.frames(a))
    return a, fr


def spec(src, key, folder, slots):
    return {'clone_from': src, 'key': key, 'name': 'Proud', 'horse_anim': {'clips': folder, 'slots': slots}}


def run(g, files, tables, s, rows=None, entries=()):
    rows = rows or tc.unit_rows(g, s['clone_from'], s['key'])
    log = {}
    res = uha.build(g, files, tables, s, rows, log, list(entries))
    return res, rows, log


def problem(g, files, tables, s, rows=None):
    try:
        run(g, files, tables, s, rows)
    except uc.Problem as e:
        return str(e)
    return None


def main():
    if not tr.have(uanim.TABLES):
        print("[SKIP] CA's animation tables (ca_samples) not on this machine")
        return
    tables = uanim.Tables(tr.Disk())
    ca = ca_horse_files(tables)
    files = tr.Disk(ca)
    g = game()
    before = copy.deepcopy(g.t)
    walk = gait(31, 1.3, neck_deg=-15.0)              # a prouder walk, a little longer than CA's (1.50 s vs 1.30)
    gallop = gait(15, 9.6, neck_deg=-10.0)
    attack = gait(33, 0.0, neck_deg=20.0)
    idle = gait(200, 0.0)                              # 10 s: far longer than CA's idles
    rider = uanim._write_anim('humanoid01', [('animroot', -1), ('root', 0)],
                              [{0: ((0, 0, 0), (0, 0, 0, 1)), 1: ((0, 1, 0), (0, 0, 0, 1))}] * 3, 20.0)
    folder = own_folder({'proud_walk.anim': (walk, 'walk'), 'my_gallop.anim': (gallop, 'gallop'),
                         'my_rear.anim': (attack, 'attack'), 'long_idle.anim': (idle, 'idle'),
                         'my_death.anim': (gait(41, 0.0), 'death'), 'rider_walk.anim': (rider, 'walk')})
    try:
        _page(g, tables, folder)
        _cavalry(g, files, tables, folder, ca)
        _chariot(g, files, tables, folder)
        _refusals(g, files, tables, folder)
        _copy(g, files, tables)
        check('no CA row changed', g.t == before)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _page(g, tables, folder):
    import unit_chariot as ch
    f = th.horse_files()
    d = uha.add_to(g, tables, ch.describe(g, f, HORSE))
    c = d['horse'].get('clips') or {}
    check('page: horsemen can take horse clips (hr1_warhorse, with a trot)', c.get('can') and c.get('table') == 'hr1_warhorse'
          and 'trot' in c.get('roles', []) and 'charge' in c.get('roles', []), str(c))
    d = uha.add_to(g, tables, ch.describe(g, f, CHARIOT))
    c = d['horse'].get('clips') or {}
    check('page: chariot horses (hr1_warhorse_draught) have no trot', c.get('can') and 'trot' not in c.get('roles', [])
          and 'walk' in c.get('roles', []), str(c))
    gu = th.unknown_beast()   # round 9 (separate AI, beastclips): oxen take clips now (test_beastclips.py); a mount on
    d = uha.add_to(gu, tables, ch.describe(gu, f, OXEN))   # a skeleton the tools don't know (dragon01) is refused
    c = (d.get('horse') or {}).get('clips') or {}
    check('page: a mount on an unknown skeleton is refused in plain words', not c.get('can')
          and 'dragon01' in c.get('why', '') and 'horses, oxen and camels' in c.get('why', ''), str(c))
    acts = {a['slot']: a for a in uha.actions(tables, 'hr1_warhorse')}
    check('actions: roles by CA\'s clip (128 is the charge, 43 the trot, 0 and 2 left out), paired rider slots',
          acts[128]['role'] == 'charge' and acts[43]['role'] == 'trot' and acts[53]['role'] == 'canter'
          and acts[42]['count'] == 2 and acts[42]['paired'] == 2001 and 0 not in acts and 2 not in acts
          and acts[230]['role'] == 'death' and acts[48]['role'] == '', str({s: acts[s] for s in (42, 43, 128, 48)}))
    own = uanim.own_clips(folder)['clips']
    slots, lines = uha.autofill(tables, 'hr1_warhorse', own)
    text = ' | '.join(lines)
    check('autofill: walk in 42 and 1609, gallop in 54 and the charge 128, attacks 505-511, idles 32-36',
          slots.get('42', {}).get('own') == ['proud_walk.anim'] and slots.get('1609', {}).get('own') == ['proud_walk.anim']
          and slots.get('54', {}).get('own') == ['my_gallop.anim'] and slots.get('128', {}).get('own') == ['my_gallop.anim']
          and all(str(s) in slots for s in range(505, 512)) and all(str(s) in slots for s in range(32, 37))
          and '230' not in slots and '43' not in slots, str(sorted(slots)))
    check('autofill: says deaths stay CA\'s, the rider clip is left out, the charge borrows the gallop',
          "Deaths: CA's kept" in text and 'rider_walk' in text and 'gallop there too' in text, text)
    slots, lines = uha.autofill(tables, 'hr1_warhorse_draught', own)
    check('autofill on a chariot horse: one attack slot (505), no trot', '505' in slots and '506' not in slots
          and '43' not in slots, str(sorted(slots)))


def _fitted_ok(files, data, ca_path, user):
    """(frames equal, worst animroot error m, worst neck error deg against the user's clip resampled)."""
    a, fr = tracks(data)
    c, cf = tracks(files.read(ca_path))
    u, uf = tracks(user)
    root = max(np.linalg.norm(np.subtract(x[0][0], y[0][0])) + (1 - abs(np.dot(x[0][1], y[0][1]))) for x, y in zip(fr, cf))
    ni = NAMES.index('neck_0')
    # the neck at the first and last frames equals the user's first and last (a stretch keeps the ends)
    def nq(q):
        return np.asarray(q, float) / np.linalg.norm(q)
    neck = max(math.degrees(2 * math.acos(min(1.0, abs(np.dot(nq(fr[k][ni][1]), nq(uf[j][ni][1]))))))
               for k, j in ((0, 0), (-1, -1)))
    return len(fr) == len(cf), root, neck


def _cavalry(g, files, tables, folder, ca):
    s = spec(HORSE, KEY, folder, {'42': {'own': ['proud_walk.anim'], 'mode': 'replace'},
                                  '54': {'own': ['my_gallop.anim'], 'mode': 'replace'},
                                  '128': {'own': ['my_gallop.anim'], 'mode': 'replace'},
                                  '505': {'own': ['my_rear.anim'], 'mode': 'replace'}})
    res, rows, log = run(g, files, tables, s)
    hk = f'{KEY}_horse'
    names = [e['name'] for e, _f, _o in res]
    check('cavalry: a horse table <key>_horse and a copy of the rider\'s table under the unit\'s key',
          names == [hk, KEY], str(names))
    entry, frgs, own = res[0]
    frg = uanim.read_frg(frgs[f'animations/animation_tables/{hk}.frg'])
    ca_rows = tables.frg('hr1_warhorse')['rows']
    s42 = [r for r in frg['rows'] if r['slot'] == 42]
    ca42 = [r for r in ca_rows if r['slot'] == 42]
    check('slot 42 keeps CA\'s 2 alternatives, in order, each your walk fitted to that CA clip, CA\'s timing files kept',
          len(s42) == 2 and [r['anim'].rsplit('/', 1)[-1] for r in s42] ==
          ['proud_walk_on_hr1_walk_01.anim', 'proud_walk_on_hr1_sandstorm_walk_01.anim']
          and [(r['meta'], r['snd'], r['blend'], r['weight']) for r in s42] ==
          [(r['meta'], r['snd'], r['blend'], r['weight']) for r in ca42], str([r['anim'] for r in s42]))
    untouched = [r for r in frg['rows'] if r['slot'] not in (42, 54, 128, 505)]
    check('every other row is CA\'s, unchanged', untouched == [r for r in ca_rows if r['slot'] not in (42, 54, 128, 505)])
    worst_root, worst_neck, same_len = 0.0, 0.0, True
    for r, c in zip(s42 + [r for r in frg['rows'] if r['slot'] in (54, 128, 505)],
                    ca42 + [r for r in ca_rows if r['slot'] in (54, 128, 505)]):
        user = {'proud_walk': gait(31, 1.3, neck_deg=-15.0), 'my_gallop': gait(15, 9.6, neck_deg=-10.0),
                'my_rear': gait(33, 0.0, neck_deg=20.0)}[r['anim'].rsplit('/', 1)[-1].split('_on_')[0]]
        ok, root, neck = _fitted_ok(files, own[r['anim']], c['anim'], user)
        same_len &= ok
        worst_root, worst_neck = max(worst_root, root), max(worst_neck, neck)
    check('each fitted clip has CA\'s frame count and CA\'s animroot on every frame; the body is yours',
          same_len and worst_root < 1e-3 and worst_neck < 0.1, f'animroot {worst_root * 1000:.3f} mm, neck {worst_neck:.3f} deg')
    w = tw_anim.read(own[s42[0]['anim']])
    check('the fitted walk is 1.30 s (CA\'s), skeleton horse01, 99 bones', abs(w['duration'] - 1.3) < 1e-3
          and w['skeleton'] == 'horse01' and len(w['bones']) == 99, f"{w['duration']} {w['skeleton']}")
    check('one file per CA clip: the gallop in 54 and 128 (both hr1_gallop_01 / sandstorm) is written once each',
          len([p for p in own if 'my_gallop' in p]) == 2, str([p for p in own if 'my_gallop' in p]))
    check('the horse table\'s .bin entry: horse01, no mount, CA\'s fragments', entry['skeleton'] == 'horse01'
          and entry['mount'] == '' and entry['fragments'] == tables.entries['hr1_warhorse']['fragments'], str(entry))
    mt = next(r for r in rows['mounts'] if r['key'] == hk)
    land = rows['land_units'][0]
    check('mounts <key>_horse: CA\'s row (look, entity) with the new table; land_units.mount and man_animation pointed',
          mt['animation'] == hk and mt['variant'] == 'phar_map_horse_medium_meso' and mt['entity'] == 'phar_horse_medium'
          and land['mount'] == hk and land['man_animation'] == KEY, str((mt, land['mount'], land['man_animation'])))
    rider_e, rider_f, _o = res[1]
    check('the rider\'s copy rides <key>_horse, clips unchanged', rider_e['mount'] == hk
          and uanim.read_frg(rider_f[f'animations/animation_tables/{KEY}.frg']) == tables.frg(RIDER_TABLE), str(rider_e))
    bat = {r['key']: r for r in rows['battle_animations_table']}
    check('battle_animations_table rows for both', bat.get(hk, {}).get('skeleton') == 'horse01' and KEY in bat, str(bat))
    notes = ' '.join(log.get('notes', []))
    check('notes: each clip on CA\'s length and path, the stretch said, the rider copy said',
          'proud_walk on CA\'s hr1_walk_01 (slot 42, 1.30 s' in notes and 'times faster' in notes
          and f'a copy of CA\'s {RIDER_TABLE}' in notes, notes)
    # the unit's own rider table built this run is pointed instead of copied
    rows2 = tc.unit_rows(g, HORSE, KEY)
    rows2['land_units'][0]['man_animation'] = KEY.lower()
    mine = dict(tables.entries[RIDER_TABLE], name=KEY.lower())
    res2, rows2, log2 = run(g, files, tables, s, rows2, entries=[mine])
    check('with the unit\'s own rider table (Use my clips), its mount is set to <key>_horse, no copy made',
          [e['name'] for e, _f, _o in res2] == [hk] and mine['mount'] == hk, str((mine['mount'], [e['name'] for e, _f, _o in res2])))
    # your horse's look (unit_horse) made the mounts row first: it is reused
    rows3 = tc.unit_rows(g, HORSE, KEY)
    rows3['mounts'] = [dict(next(r for r in g.t['mounts'] if r['key'] == 'phar_map_horse_medium_meso'), key=hk, variant=hk)]
    rows3['land_units'][0]['mount'] = hk
    run(g, files, tables, s, rows3)
    check('with your own horse look: its mounts row gets the table (no second row)', len(rows3['mounts']) == 1
          and rows3['mounts'][0]['animation'] == hk and rows3['mounts'][0]['variant'] == hk, str(rows3['mounts']))
    # the mod's animpack lists both, and reads back
    pack = uanim.pack('my_mod', tables.ver, [e for e, _f, _o in res], {k: v for _e, f, _o in res for k, v in f.items()})
    inner = uanim.read_animpack(next(iter(pack.values())))
    _v, ents = uanim.read_bin(inner['animations/animation_tables/my_mod_tables.bin'])
    check('the mod\'s animpack: the horse table and the rider table (mount <key>_horse)',
          {(e['name'], e['mount']) for e in ents} == {(hk, ''), (KEY, hk)}, str([(e['name'], e['mount']) for e in ents]))


def _chariot(g, files, tables, folder):
    s = spec(CHARIOT, CKEY, folder, {'42': {'own': ['proud_walk.anim']}, '54': {'own': ['my_gallop.anim']}})
    res, rows, log = run(g, files, tables, s)
    hk = f'{CKEY}_horse'
    frg = uanim.read_frg(res[0][1][f'animations/animation_tables/{hk}.frg'])
    check('chariot: the draught table is copied (47 rows), no rider table touched',
          [e['name'] for e, _f, _o in res] == [hk] and len(frg['rows']) == 47
          and rows['land_units'][0]['man_animation'] == 'hu1_wm_chariot01_sword_and_bow2'
          and rows['land_units'][0]['mount'] == hk, str([e['name'] for e, _f, _o in res]))
    canter = gait(19, 5.2)
    f2 = own_folder({'my_canter.anim': (canter, 'canter')})
    try:
        res2, _r, log2 = run(g, files, tables, spec(CHARIOT, CKEY, f2, {'53': {'own': ['my_canter.anim']}}))
        own = res2[0][2]
        lens = sorted(len(list(tw_anim.frames(tw_anim.read(d)))) for d in own.values())
        check('canter alternatives of different lengths: one clip fitted to each (15 and 13 frames)', lens == [13, 15],
              str(lens))
    finally:
        shutil.rmtree(f2, ignore_errors=True)
    check('chariot notes: the team stays in step with the chariot', 'stays in step with the chariot'
          in ' '.join(log.get('notes', [])), str(log))


def _refusals(g, files, tables, folder):
    def p(src, slots, key=KEY, rows=None, gg=None):
        return problem(gg or g, files, tables, spec(src, key, folder, slots), rows)
    cases = [
        ('a foot unit', p(FOOT, {'42': {'own': ['proud_walk.anim']}}), 'has no horses'),
        ('an unknown mount skeleton (round 9: oxen take clips now)', p(OXEN, {'42': {'own': ['proud_walk.anim']}},
                                                                       gg=th.unknown_beast()), "which the tools don't know"),
        ('row 2 (the skeleton)', p(HORSE, {'2': {'own': ['proud_walk.anim']}}), "holds the horse's skeleton"),
        ('a death', p(HORSE, {'230': {'own': ['my_death.anim']}}), "deaths stay CA's"),
        ('trot on chariot horses', p(CHARIOT, {'43': {'own': ['proud_walk.anim']}}, key=CKEY), 'has no action in slot 43'),
        ('3 clips for 2 alternatives', p(HORSE, {'42': {'own': ['proud_walk.anim'] * 3}}), 'give 1 clip'),
        ('a clip that would change the slot\'s length', p(HORSE, {'32': {'own': ['long_idle.anim']}}),
         "can't change the length of its slot"),
        ('a rider clip', p(HORSE, {'42': {'own': ['rider_walk.anim']}}), 'not the horse\'s (horse01)'),
        ('added, not replacing', p(HORSE, {'42': {'own': ['proud_walk.anim'], 'mode': 'add'}}), 'only replace'),
    ]
    g2 = game()
    g2.t['battle_animations_table'].append({'key': f'{KEY}_horse', 'skeleton': 'horse01'})
    cases.append(('a key already taken', p(HORSE, {'42': {'own': ['proud_walk.anim']}}, gg=g2), 'already has'))
    for what, got, want in cases:
        check(f'refused in plain words: {what}', got and want in got, got)
    long = p(HORSE, {'32': {'own': ['long_idle.anim']}})
    check('the length refusal names the rider\'s paired clip and the way out (Import CA Horse Clip)',
          long and "rider's clip (slot 2180)" in long and 'Import CA Horse Clip' in long, long)


def _copy(g, files, tables):
    d = tempfile.mkdtemp(prefix='horseanim_copy_')
    try:
        json.dump({'unit': HORSE, 'models': []}, open(os.path.join(d, 'parts.json'), 'w'))
        got = uha.copy_clips(g, files, tables, HORSE, d)
        roles = [c['role'] for c in got['clips']]
        parts = json.load(open(os.path.join(d, 'parts.json')))
        check('Copy CA\'s horse for Blender: one CA clip per role into clips/, listed in parts.json',
              roles == ['stand', 'idle', 'combat idle', 'walk', 'trot', 'canter', 'gallop', 'charge', 'attack', 'jump attack']
              and all(os.path.isfile(os.path.join(d, c['file'])) for c in got['clips'])
              and parts.get('clips') == got['clips'] and parts.get('models') == [], str(roles))
        walk = next(c for c in got['clips'] if c['role'] == 'walk')
        check('the copied walk is CA\'s file, byte for byte (read-only copy)', open(os.path.join(d, walk['file']), 'rb').read()
              == files.read('animations/battle/horse01/locomotion/hr1_walk_01.anim') and abs(walk['seconds'] - 1.3) < 1e-3,
              str(walk))
        got2 = uha.copy_clips(g, files, tables, FOOT, d)
        check('a foot unit: nothing copied, said plainly', not got2['clips'] and got2['clip_notes'], str(got2))
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- CA's real horse clips (when on this machine)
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
    """CA's own horse clips (read from the user's game, 8 Dec 2026): what our writer and the fitting assume."""
    import glob
    import struct
    clips = sorted(glob.glob(os.path.join(REAL, 'animations/battle/horse01/**/*.anim'), recursive=True))
    if not clips or not os.path.isfile(os.path.join(REAL, uanim.TABLES)):
        print(f'[SKIP] real CA horse clips: none under {REAL}')
        return
    disk = RealDisk()
    tables = uanim.Tables(disk)
    vers, bad, starts = {}, [], 0.0
    for f in clips:
        b = open(f, 'rb').read()
        v = struct.unpack_from('<I', b, 0)[0]
        vers[v] = vers.get(v, 0) + 1
        a = tw_anim.read(b)
        if a['fps'] != 20 or a['skeleton'] != 'horse01' or [n for n, _p in a['bones']] != NAMES \
                or [p for _n, p in a['bones']] != [p for _n, p in BONES]:
            bad.append(os.path.basename(f))
        fr = list(tw_anim.frames(a))
        starts = max(starts, float(np.linalg.norm(fr[0][0][0])))
    check(f'real: all {len(clips)} CA horse clips are horse01, 20 fps, the 99 bones of horse01_bind.json in its order',
          not bad, str(bad[:5]))
    check('real: CA\'s versions are 7, and one 5 (hr1_trot_01: the readers take both)', set(vers) <= {5, 7}, str(vers))
    check('real: every CA horse clip starts with the animroot at the origin', starts < 1e-3, f'{starts:.4f} m')
    # rider and horse pair frame for frame (the rule the fitting keeps): rider slot -> horse slot, same length, same path
    pairs, worst = [], 0.0
    for rt in sorted(n for n, e in tables.entries.items() if e.get('mount') == 'hr1_warhorse'):
        try:
            rrows = tables.frg(rt)['rows']
        except uc.Problem:
            continue
        hrows = tables.frg('hr1_warhorse')['rows']
        for rs, (_w, hs, _a) in urider_slots().items():
            if hs is None or hs in (1,):
                continue
            ra = [r['anim'] for r in rrows if r['slot'] == rs]
            ha = [r['anim'] for r in hrows if r['slot'] == hs]
            for x, y in zip(ra, ha):
                if disk.exists(x) and disk.exists(y):
                    a, fa = tracks(disk.read(x))
                    h, fh = tracks(disk.read(y))
                    d_r = fa[-1][0][0][2] - fa[0][0][0][2]
                    d_h = fh[-1][0][0][2] - fh[0][0][0][2]
                    pairs.append((uanim.clip_name(x), uanim.clip_name(y), len(fa), len(fh), round(d_r, 3), round(d_h, 3)))
                    if 'death' not in y:   # deaths: same length, but the rider falls his own way (measured)
                        worst = max(worst, abs(d_r - d_h))
    same = [p for p in pairs if p[2] == p[3]]
    check('real: CA\'s rider clips and the horse clips they pair with have the same frame count (all), and the same travel (all but deaths, where the rider falls off his own way)',
          pairs and len(same) == len(pairs) and worst < 0.01,
          f'{len(same)}/{len(pairs)} pairs, travel differs by {worst * 100:.1f} cm at most; e.g. {pairs[:3]}; off: {sorted({p for p in pairs if abs(p[4] - p[5]) > 0.01})[:8]}')
    # fitting onto CA's real walk and its (version 5) trot
    for ca_path in ('animations/battle/horse01/locomotion/hr1_walk_01.anim',
                    'animations/battle/horse01/locomotion/hr1_trot_01.anim'):
        if not disk.exists(ca_path):
            continue
        data, rep = uha.fit(gait(31, 1.3, neck_deg=-15.0), disk.read(ca_path))
        a, fa = tracks(data)
        c, fc = tracks(disk.read(ca_path))
        err = max(float(np.linalg.norm(np.subtract(x[0][0], y[0][0]))) for x, y in zip(fa, fc))
        check(f'real: your walk fitted to CA\'s {uanim.clip_name(ca_path)}: CA\'s {len(fc)} frames and path, version 7, '
              '99 bones', len(fa) == len(fc) and err < 1e-4 and a['version'] == 7 and a['bones'] == c['bones'],
              f'{len(fa)}/{len(fc)} frames, path {err * 1000:.3f} mm, factor {rep["factor"]:.2f}')
    # a build on the real files: walk, trot (v5 + v7 alternatives), gallop and charge
    g = game()
    folder = own_folder({'proud_walk.anim': (gait(27, 1.3, neck_deg=-15.0), 'walk'),
                         'proud_trot.anim': (gait(17, 3.2, neck_deg=-12.0), 'trot'),
                         'my_gallop.anim': (gait(15, 9.6, neck_deg=-10.0), 'gallop')})
    try:
        slots, _lines = uha.autofill(tables, 'hr1_warhorse', uanim.own_clips(folder)['clips'])
        res, rows, log = run(g, disk, tables, spec(HORSE, KEY, folder, slots))
        own = res[0][2]
        ok = all(len(list(tw_anim.frames(tw_anim.read(d)))) ==
                 len(list(tw_anim.frames(tw_anim.read(disk.read(next(r['anim'] for r in tables.frg('hr1_warhorse')['rows']
                                                                    if r['anim'].lower().endswith(p.split('_on_')[1])))))))
                 for p, d in own.items())
        check('real: a horsemen build on CA\'s real clips: every fitted clip has its CA clip\'s length',
              ok and len(own) >= 6, f'{len(own)} clips: {sorted(p.rsplit("/", 1)[1] for p in own)[:4]}')
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    d = tempfile.mkdtemp(prefix='horseanim_realcopy_')
    try:
        json.dump({'unit': HORSE, 'models': []}, open(os.path.join(d, 'parts.json'), 'w'))
        got = uha.copy_clips(game(), disk, tables, HORSE, d)
        trot = next((c for c in got['clips'] if c['role'] == 'trot'), {})
        check('real: Copy CA\'s horse copies real clips, the version 5 trot\'s length read right (0.80 s)',
              len(got['clips']) == 10 and trot.get('seconds') == 0.8, str([(c['role'], c['seconds']) for c in got['clips']]))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def editor_hooks():
    """The editor's own methods (Data.chariot, horse_anim_autofill, horse_parts) on a fake self."""
    if not tr.have(uanim.TABLES):
        return
    import threading
    try:
        import editor
    except Exception as e:   # the editor needs its own folder layout; say so rather than fail
        print(f'[SKIP] editor hooks: editor.py did not import here ({type(e).__name__}: {e})')
        return
    tables = uanim.Tables(tr.Disk())

    class Fake:
        gdb, files, lock = game(), th.horse_files(), threading.Lock()

        def _anim_tables(self):
            return tables
    f = Fake()
    d = editor.Data.chariot(f, HORSE)
    check('editor: the chariot/rider read-out carries the Horse clips choice', (d['horse'].get('clips') or {}).get('can'),
          str(d['horse'].get('clips')))
    folder = own_folder({'proud_walk.anim': (gait(27, 1.3), 'walk')})
    try:
        r = editor.Data.horse_anim_autofill(f, HORSE, folder)
        check('editor: Use my clips for the horses (/api/horse/anim/autofill)', r['table'] == 'hr1_warhorse'
              and set(r['slots']) == {'42', '1609'}, str(r))
        try:
            editor.Data.horse_anim_autofill(f, FOOT, folder)
            p = None
        except uc.Problem as e:
            p = str(e)
        check('editor: a foot unit is refused in plain words', p and 'has no horses' in p, p)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def urider_slots():
    import unit_rider
    return unit_rider.RIDER_SLOTS


if __name__ == '__main__':
    main()
    editor_hooks()
    real()
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
