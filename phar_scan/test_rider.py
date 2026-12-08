"""Self-test of unit_rider.py (roadmap D10 P2: horsemen wearing the user's model, riders with the user's own clips).

Written 8 Dec 2026 by a separate AI (Claude, builder "cavalry"), not by this toolkit's author. Pure Python with the
fake game database of test_chariot.py (a horseman unit shaped like phar_map_fac_ash_assur_horsemen) and, where they
are on this machine, CA's animation tables and rider clips (ca_samples, from "Extract animation samples") and clips
the Unit Bridge add-on wrote from Mixamo (TW_OWN_CLIPS or the usual folder). Parts that need them are skipped without.

    py test_rider.py

Prints PASS / FAIL / SKIP lines and exits with 1 on a FAIL.
"""
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np   # noqa: E402
import test_chariot as tc   # noqa: E402
import tw_anim   # noqa: E402
import unit_anim   # noqa: E402
import unit_card_render as ucr   # noqa: E402
import unit_chariot as ch   # noqa: E402
import unit_creator as uc   # noqa: E402
import unit_rider as ur   # noqa: E402

RESULTS = tc.RESULTS
check = tc.check
HORSE, KEY = tc.HORSE, 'my_mod_sun_riders'
ROOTS = [os.environ.get('TW_CA_SAMPLES') or '/home/claude/ca_samples/',
         '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/out/extracted/']
OWN = os.environ.get('TW_OWN_CLIPS') or '/home/claude/mixsws/out_p1/anims/pharaoh'
RIDER_TABLE = 'hu1_centa_hr1_warhorse_lance_sword_shield'
R = 'animations/battle/humanoid01/rider/horse01/'
CA_WALK = R + 'spear_and_shield/locomotion/hu1_hr1_sps_rider1_walk_01.anim'
CA_CHARGE = R + 'lancer/locomotion/hu1_hr1_lancer_rider1_charge_01.anim'
CA_JUMP = R + 'lancer/attacks/hu1_hr1_lancer_rider1_jumping_attack_01.anim'


class Disk:
    """Game files from the sample folders, with overrides {path: bytes}."""
    def __init__(self, over=None):
        self.over = {k.lower(): v for k, v in (over or {}).items()}

    def _p(self, p):
        p = p.replace('\\', '/').lower()
        return next((r + p for r in ROOTS if os.path.isfile(r + p)), None)

    def exists(self, p):
        return p.replace('\\', '/').lower() in self.over or self._p(p) is not None

    def read(self, p):
        q = p.replace('\\', '/').lower()
        return self.over[q] if q in self.over else open(self._p(p), 'rb').read()


def have(*paths):
    d = Disk()
    return all(d.exists(p) for p in paths)


# ---------------------------------------------------------------- P2a

RIDER_LOOK = 'phar_map_assur_rider'


def cav_game():
    g = tc.game()
    g.t['variants'].append(tc.var(RIDER_LOOK, low='horse01\\troy_gen_horse_imposter\\troy_gen_horse_imposter_light'))
    return g


def cav_files():
    f = tc.game_files({f'variantmeshes/variantmeshdefinitions/{RIDER_LOOK}.variantmeshdefinition':
                       tc.definition(('weapon_1', tc.SPEAR), ('shield', tc.SHIELD))})
    return f


def t_p2a():
    g, f = cav_game(), cav_files()
    before = copy.deepcopy(g.t)
    d = ch.describe(g, f, HORSE)
    check('P2a read-out: the rider\'s CA look, what he holds, CA\'s horse stand-in', d['kind'] == 'cavalry'
          and d['rider']['look_read'] and d['rider']['held'] == ['spear', 'shield']
          and 'horse01' in d['rider']['standin'], str(d.get('rider')))
    rows = tc.unit_rows(g, src=HORSE, key=KEY)
    art = tc.own_art(rows, key=KEY)
    rows_before = copy.deepcopy(rows)
    log, warns = {}, []
    out = ch.apply(g, f, tc.spec(src=HORSE, key=KEY), rows, art, tc.MOD, log, warns)
    notes = ' | '.join(log.get('notes', []))
    check('P2a: a horseman unit with section 7 builds; nothing else added', out == {} and rows == rows_before
          and not warns, str((out, warns)))
    check('P2a: the notes say the rider wears it and the horse stays CA\'s', 'the rider wears your model' in notes
          and 'phar_map_horse_medium_meso' in notes and 'hr1_warhorse' in notes, notes)
    check('P2a: the far-away stand-in note (CA\'s horse imposter replaced by yours)', 'horse stand-in' in notes
          and 'Troy' in notes, notes)
    rows2 = tc.unit_rows(g, src=HORSE, key=KEY); tc.own_art(rows2, key=KEY)
    rows2['variants'][0]['low_poly_filename'] = ''
    log2 = {}
    ch.apply(g, f, tc.spec(src=HORSE, key=KEY), rows2, art, tc.MOD, log2, [])
    check('P2a: no stand-in of yours: the note says the rider keeps his own model', 'keeps his own model'
          in ' '.join(log2.get('notes', [])), str(log2))
    p = tc.problem(g, tc.spec({f'{tc.SRC}_bow': 'unit'}, src=HORSE, key=KEY), tc.unit_rows(g, src=HORSE, key=KEY))
    check('P2a: crew looks on a horseman unit are refused plainly', p and 'no chariot crew' in p, p)
    rows3 = tc.unit_rows(g, src=HORSE, key=KEY); ref = copy.deepcopy(rows3); log3 = {}
    ch.apply(g, f, tc.spec(art=False, src=HORSE, key=KEY), rows3, {}, tc.MOD, log3, [])
    check('P2a: without section 7 a horseman unit builds exactly as before', rows3 == ref and not log3.get('notes'))
    check('P2a: no CA row changed', g.t == before)


def t_card_pose():
    if not have(CA_WALK, ucr.FALLBACK_STAND, unit_anim.TABLES):
        print('[SKIP] card pose: CA\'s rider walk, sword-and-shield stand or animation tables not on this machine')
        return
    # the rider table's stand (slot 1) isn't in the samples: stand in CA's seated walk for it
    tabs = unit_anim.Tables(Disk())
    stand = next(r['anim'] for r in tabs.frg(RIDER_TABLE)['rows'] if r['slot'] == 1)
    files = Disk({stand: Disk().read(CA_WALK)})
    ucr._TABLES.clear()
    pose, how = ucr.stand_clip(files, RIDER_TABLE)
    check('card: a rider\'s seated stand is not used; CA\'s foot stand instead, said plainly',
          pose == ucr.FALLBACK_STAND and 'rider is shown standing' in how, f'{pose}: {how}')
    pose, how = ucr.stand_clip(Disk(), 'hu1_basic_sword_and_shield')
    check('card: a foot unit\'s stand is unchanged', pose and how.startswith('its stand pose'), f'{pose}: {how}')
    check('sits(): CA\'s rider clips sit, a foot stand does not', ur.sits(Disk().read(CA_WALK))
          and ur.sits(Disk().read(CA_CHARGE)) and not ur.sits(Disk().read(ucr.FALLBACK_STAND)))


# ---------------------------------------------------------------- P2b: seating

def _world(data, names):
    """{bone: (positions (F, 3), rotations (F, 4))} relative to the animroot, and the animroot track."""
    _a, bn, par, T, Q = ur._tracks(data)
    out = {n: ur._below_animroot(bn, par, T, Q, n) for n in names}
    return out, T[:, 0], Q[:, 0], bn, T, Q


def t_seat():
    own = os.path.join(OWN, 'sword_and_shield_attack.anim')
    if not (have(CA_WALK, CA_CHARGE, CA_JUMP) and os.path.isfile(own)):
        print('[SKIP] seat: CA\'s rider clips (ca_samples) or own Mixamo clips not on this machine')
        return
    mine = open(own, 'rb').read()
    for ca_path in (CA_WALK, CA_CHARGE, CA_JUMP):
        ca = Disk().read(ca_path)
        name = ca_path.rsplit('/', 1)[1][:-5]
        out, rep = ur.seat(mine, ca, {'bones': {'be_prop_0': 'hand_right'}})
        a, c = tw_anim.read(out), tw_anim.read(ca)
        fo, fc = list(tw_anim.frames(a)), list(tw_anim.frames(c))
        check(f'seat {name}: CA\'s length and frame count', len(fo) == len(fc) and abs(a['duration'] - c['duration']) < 1e-4,
              f"{len(fo)}/{len(fc)} frames, {a['duration']:.3f}/{c['duration']:.3f} s")
        d_root = max(np.linalg.norm(np.subtract(x[0][0], y[0][0])) for x, y in zip(fo, fc))
        check(f'seat {name}: the animroot is CA\'s on every frame (the horse\'s path)', d_root < 1e-3, f'{d_root * 1000:.2f} mm')
        W, _t, _q, bn, _T, _Q = _world(out, ['root', 'foot_left', 'foot_right', 'head', 'hand_right'])
        Wc, *_ = _world(ca, ['root', 'foot_left', 'foot_right'])
        hips = float(np.max(np.linalg.norm(W['root'][0] - Wc['root'][0], axis=1)))
        feet = max(float(np.max(np.linalg.norm(W[f][0] - Wc[f][0], axis=1))) for f in ('foot_left', 'foot_right'))
        check(f'seat {name}: hips in CA\'s saddle (within 1 cm), feet in CA\'s stirrups', hips < 0.01 and feet < 0.01,
              f'hips {hips * 100:.2f} cm, feet {feet * 100:.2f} cm; hips {Wc["root"][0][:, 1].min():.2f}-'
              f'{Wc["root"][0][:, 1].max():.2f} m up')
        # the upper body keeps its lean against the hips: head rotation relative to the hips equals yours (stretched)
        Tm, Qm = ur._resample(*ur._tracks(mine)[3:], len(fo))
        Wm = {n: ur._below_animroot(bn, ur._tracks(mine)[2], Tm, Qm, n) for n in ('root', 'head', 'hand_right')}
        Qc = ur._tracks(ca)[4][:, bn.index('root')]
        rock = ur._qmul(Qc, ur._qinv(np.tile(ur.mean_rotation(Qc), (len(Qc), 1))))   # CA's hips about their average
        dq = np.abs(np.sum(W['head'][1] * ur._qmul(rock, Wm['head'][1]), axis=1))
        tilt = np.degrees(2 * np.arccos(np.clip(np.abs(np.sum(W['head'][1] * Wm['head'][1], axis=1)), 0, 1))).max()
        check(f'seat {name}: your upper body, upright as you made it, rocking with CA\'s saddle', float(dq.min()) > 0.9999,
              f'min |dot| {dq.min():.6f}; head turned at most {tilt:.1f} deg from yours')
        i0 = bn.index('be_prop_0')
        pu, ru = Wm['hand_right']
        pn, rn = W['hand_right']
        rel_u = ur._qrot(ur._qinv(ru), Tm[:, i0] - pu)
        rel_n = ur._qrot(ur._qinv(rn), _T[:, i0] - pn)
        dp = float(np.max(np.linalg.norm(rel_u - rel_n, axis=1)))
        check(f'seat {name}: the held weapon bone stays in the hand', dp < 0.01 and rep['props'].get('be_prop_0') == 'hand_right',
              f'{dp * 100:.2f} cm, {rep["props"]}')
    check('seat: plays faster to fit CA\'s length, and says how much', rep['factor'] > 1 and rep['ca_seconds'] > 0,
          str(rep))
    info = ur.scaled_info({'impact': 1.0, 'impacts': [1.0, 2.0], 'release': 0.5, 'role': 'attack'}, 2.0)
    check('seat: blows and release scaled to the seated length', info['impact'] == 0.5 and info['impacts'] == [0.5, 1.0]
          and info['release'] == 0.25 and info['role'] == 'attack', str(info))


# ---------------------------------------------------------------- P2b: the table

class G:
    def keys_of(self, t, c):
        return set()

    def table(self, t):
        return {'rows': [{'key': RIDER_TABLE, 'skeleton': 'humanoid01s'},
                         {'key': 'hu1_basic_sword_and_shield', 'skeleton': 'humanoid01s'}]}


def t_table():
    if not (have(unit_anim.TABLES, CA_WALK, CA_CHARGE, CA_JUMP) and os.path.isfile(os.path.join(OWN, 'clips.json'))):
        print('[SKIP] table: CA\'s animation tables / rider clips or own clips not on this machine')
        return
    tabs = unit_anim.Tables(Disk())
    acts = {a['slot']: a for a in tabs.actions(RIDER_TABLE)}
    check('actions: rider slots in plain words, gallop is running, walk is walking',
          acts[2008]['label'] == "rider gallop (with the horse's gallop)" and acts[2008]['category'] == 'run'
          and acts[2001]['category'] == 'walk' and acts[2152]['category'] == unit_anim.JUMP_ATTACK
          and acts[2127]['category'] == 'attack', str({s: (acts[s]['label'], acts[s]['category']) for s in (2001, 2008, 2152, 2127)}))
    foot = {a['slot']: a['label'] for a in tabs.actions('hu1_basic_sword_and_shield')} if 'hu1_basic_sword_and_shield' in tabs.entries else {}
    check('actions: a foot table\'s labels are unchanged (no rider words)', foot and not any('rider' in x for x in foot.values()))
    srcs = tabs.sources(RIDER_TABLE, 2008)
    check('sources: a rider action is offered only from tables on the same mount',
          srcs and all(tabs.entries[n]['mount'] == 'hr1_warhorse' for n, _c, _f in srcs), str(srcs[:3]))
    fs = tabs.sources('hu1_basic_sword_and_shield', 1) if 'hu1_basic_sword_and_shield' in tabs.entries else [(None,)]
    check('sources: a foot table is never offered mounted tables', fs and all(not tabs.entries[x[0]]['mount'] for x in fs))
    clips = unit_anim.own_clips(OWN)['clips']
    slots, lines = unit_anim.autofill(tabs, RIDER_TABLE, clips)
    want = {'1', '1996', '1998', '2001', '2002', '2007', '2008', '2127', '2128', '2129', '2130', '2180'}
    check('Use my clips: roles go to rider actions (stand, walk/trot, canter/gallop, attacks); deaths stay CA\'s',
          want <= set(slots) and not any(int(s) >= 2190 for s in slots) and any('Deaths' in x for x in lines),
          f'{sorted(slots, key=int)}; {lines}')
    tmp = tempfile.mkdtemp(prefix='rider_')
    try:
        for n in ('sword_and_shield_walk.anim', 'sword_and_shield_attack.anim', 'sword_and_shield_run.anim'):
            shutil.copy(os.path.join(OWN, n), tmp)
        data = json.load(open(os.path.join(OWN, 'clips.json')))
        for c in data['clips']:
            if c['file'] == 'sword_and_shield_attack.anim':
                c['weapon'] = {'bones': {'be_prop_0': 'hand_right'}}
        json.dump(data, open(os.path.join(tmp, 'clips.json'), 'w'))
        u = {'key': KEY, 'anim': {'clips': tmp, 'slots': {'2001': {'own': 'sword_and_shield_walk.anim'},
                                                          '2015': {'own': 'sword_and_shield_run.anim'},
                                                          '2152': {'own': 'sword_and_shield_attack.anim'}}}}
        rows = {'land_units': [{'key': KEY, 'man_animation': RIDER_TABLE}]}
        log = {}
        ur.SEATED.clear()
        entry, frgs, own = unit_anim.build(G(), Disk(), tabs, u, rows, log)
        built = {r['slot']: r for r in unit_anim.read_frg(frgs[f'animations/animation_tables/{KEY}.frg'])['rows']}
        check('build: the table keeps the mount (the .bin entry) and the rider fragments', entry['mount'] == 'hr1_warhorse'
              and entry['fragments'] == tabs.entries[RIDER_TABLE]['fragments'], str(entry))
        ok = True
        for slot, ca_path in ((2001, CA_WALK), (2015, CA_CHARGE), (2152, CA_JUMP)):
            data = own.get(built[slot]['anim'])
            ca = Disk().read(ca_path)
            if data is None or abs(unit_anim.anim_head(data)[2] - unit_anim.anim_head(ca)[2]) > 1e-4:
                ok = False
            fo, fc = list(tw_anim.frames(tw_anim.read(data))), list(tw_anim.frames(tw_anim.read(ca)))
            ok = ok and max(np.linalg.norm(np.subtract(x[0][0], y[0][0])) for x, y in zip(fo, fc)) < 1e-3
        check('build: own clips in rider slots are seated (CA\'s length and path, slot-named files)', ok
              and all(built[s]['anim'].endswith(f'_slot{s}.anim') for s in (2001, 2015, 2152))
              and len(ur.SEATED) == 3, str({s: built[s]['anim'] for s in (2001, 2015, 2152)}))
        notes = ' | '.join(log.get('notes', []))
        check('build: notes say seated on CA\'s clip; no A1 pace change, no "stays in place" note (the leap is CA\'s)',
              notes.count('seated on CA') == 3 and 'played at' not in notes and 'stays in place' not in notes, notes[:600])
        metas = [p for p in own if p.endswith('meta')]
        check('build: CA\'s rider timing files copied for your clips (where the samples have them)',
              all(built[s]['meta'] in own or not built[s]['meta'] for s in (2001, 2015, 2152)), str(metas))
        foot = {'key': KEY + '_f', 'anim': {'clips': tmp, 'slots': {'1': {'own': 'sword_and_shield_walk.anim'}}}}
        log2 = {}
        try:
            unit_anim.build(G(), Disk(), tabs, foot, {'land_units': [{'key': KEY + '_f', 'man_animation': 'hu1_basic_sword_and_shield'}]}, log2)
            check('build: a foot unit\'s clip is not seated', 'seated' not in ' '.join(log2.get('notes', [])))
        except uc.Problem as e:
            print(f'[SKIP] foot build: {e}')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_polish():
    """Round 6 (separate AI, builder "polish"): the build notes name rider slots in plain words, and the "blow guessed
    far from CA's" check scales a seated clip's blow by its stretch (a clip three times CA's length whose blow sits
    where CA's does once stretched gives no warning; the same clip unseated does)."""
    import unit_checks
    if not (have(unit_anim.TABLES, CA_WALK, CA_JUMP) and os.path.isfile(os.path.join(OWN, 'clips.json'))):
        print('[SKIP] polish: CA\'s animation tables / rider clips or own clips not on this machine')
        return
    tabs = unit_anim.Tables(Disk())
    ca_row = next(r for r in tabs.frg(RIDER_TABLE)['rows'] if r['slot'] == 2152)
    ca_hits = unit_checks._blows(Disk(), ca_row)
    if not ca_hits:
        print('[SKIP] polish: CA\'s jumping attack timing file is not in the samples')
        return
    tmp = tempfile.mkdtemp(prefix='rider_polish_')
    try:
        src = open(os.path.join(OWN, 'sword_and_shield_attack.anim'), 'rb').read()
        ca_secs = unit_anim.anim_head(Disk().read(ca_row['anim']))[2]
        made = 3.0 * ca_secs
        open(os.path.join(tmp, 'long_attack.anim'), 'wb').write(unit_anim.retimed(src, made))
        shutil.copy(os.path.join(OWN, 'sword_and_shield_walk.anim'), tmp)
        walk = next(c for c in json.load(open(os.path.join(OWN, 'clips.json')))['clips'] if c['file'] == 'sword_and_shield_walk.anim')
        made = unit_anim.anim_head(open(os.path.join(tmp, 'long_attack.anim'), 'rb').read())[2]
        clip = {'file': 'long_attack.anim', 'name': 'long_attack', 'seconds': round(made, 3), 'frames': int(round(made * 20)) + 1,
                'speed': 0.0, 'direction': '', 'role': 'attack', 'impact': round(ca_hits[0] * made / ca_secs, 3),
                'impact_how': 'guessed'}
        json.dump({'format': 'x', 'skeleton': 'humanoid01', 'fps': 20, 'clips': [clip, walk]},
                  open(os.path.join(tmp, 'clips.json'), 'w'))
        u = {'key': KEY + '_p', 'clone_from': 'src_unit', 'name': 'Sun riders',
             'anim': {'clips': tmp, 'slots': {'2152': {'own': 'long_attack.anim'}, '2001': {'own': 'sword_and_shield_walk.anim'}}}}
        rows = {'land_units': [{'key': KEY + '_p', 'man_animation': RIDER_TABLE}]}
        log = {}
        ur.SEATED.clear()
        _entry, _frgs, own = unit_anim.build(G(), Disk(), tabs, u, rows, log)
        notes = ' | '.join(log.get('notes', []))
        check('polish: build notes name rider slots in plain words, not CA\'s file names',
              "rider walk (with the horse's walk): your sword_and_shield_walk" in notes
              and 'rider jumping attack' in notes and 'sps rider1' not in notes and 'lancer rider1' not in notes
              and 'in the rider walk action seated on CA\'s clip (hu1_hr1_sps_rider1_walk_01' in notes, notes[:700])

        class GD:
            def table(self, t):
                return {'rows': {'main_units': [{'unit': 'src_unit', 'land_unit': 'src_land'}],
                                 'land_units': [{'key': 'src_land', 'man_animation': RIDER_TABLE}]}.get(t, [])}

            def keys_of(self, t, c):
                return set()
        row = next(r for r in unit_anim.read_frg(unit_anim.GENERATED[KEY + '_p'])['rows'] if r['slot'] == 2152)
        scale = unit_checks.seated_scale(clip, row, own.get(row['anim']))
        seated = unit_checks.anim_warnings(GD(), Disk(), tabs, u, own)
        ur.SEATED.clear()   # the same clip, as if it had not been seated: the unscaled blow is far from CA's
        unseated = unit_checks.anim_warnings(GD(), Disk(), tabs, u, own)
        check('polish: a seated clip\'s guessed blow is scaled by its stretch before comparing with CA\'s',
              abs(scale - ca_secs / made) < 0.02 and not [w for w in seated if 'was guessed at' in w]
              and [w for w in unseated if 'was guessed at' in w],
              f'scale {scale:.3f} (want {ca_secs / made:.3f}); seated {seated}; unseated {unseated}')
        check('polish: a clip that was not seated is not scaled', unit_checks.seated_scale(clip, row, own.get(row['anim'])) == 1.0)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        ur.SEATED.clear()


if __name__ == '__main__':
    for t in (t_p2a, t_card_pose, t_seat, t_table, t_polish):   # t_polish: round 6 (separate AI "polish")
        t()
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
