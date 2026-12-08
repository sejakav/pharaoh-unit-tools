"""Self-test of unit_crew_anim.py (roadmap D10 P1: chariot crew with their own animations).

Written 8 Dec 2026 by a separate AI (Claude, builder "chariot2"), not by this toolkit's author. Pure Python with fakes:
the game database is test_chariot.py's (rows shaped like CA's), the game files are CA's samples from "Extract animation
samples" (ca_samples: the animation tables, the crew's timing files, two crew stand clips and the bow-string clips)
with the crew's body clips the samples don't have (the crew's fire, idle and spear clips) faked from CA's foot archer
and spearman turned to the crew's directions. "Your" clips are CA's foot clips copied into a folder with a clips.json
like the Unit Bridge add-on writes (Who moves: Chariot crew). Skipped without the samples.

    py test_chariot_anim.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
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
import unit_creator as uc   # noqa: E402
import unit_anim as uanim   # noqa: E402
import unit_chariot as ch   # noqa: E402
import unit_crew_anim as ucrew   # noqa: E402
import unit_missile   # noqa: E402
import anim_meta   # noqa: E402
import test_chariot as tc   # noqa: E402  (the fake game database and helpers)
from assets import norm   # noqa: E402

RESULTS = []
SAMPLES = next((p for p in (os.environ.get('TW_CA_SAMPLES', ''), '/home/claude/ca_samples',
                            os.path.join(HERE, 'out', 'ca_samples')) if p and os.path.isdir(p)), None)
H = 'animations/battle/humanoid01/'
ARCHER = H + 'bow/missile_actions/hu1_archer_bow_aim_fire_stand_01'
SPEARMAN = H + 'spear/attacks/hu1_2hsp_attack_11'
CREW_STAND = H + 'rider/chariot01/bow/stand/hu1_wm_chariot01_bow2_stand_01'
BOW, SPEAR, SHIELD, WHIP = ('hu1_wm_chariot01_sword_and_bow2', 'hu1_wm_chariot01_spear', 'hu1_wm_chariot01_shield',
                            'hu1_wm_chariot01_whip')
KEY, MOD = tc.KEY, tc.MOD


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


class Disk:
    """CA's samples on disk with fake files over them (game paths, lower case)."""
    def __init__(self, extra=None):
        self.extra = {norm(k): v for k, v in (extra or {}).items()}

    def exists(self, p):
        return norm(p) in self.extra or os.path.isfile(os.path.join(SAMPLES, norm(p)))

    def read(self, p):
        if norm(p) in self.extra:
            return self.extra[norm(p)]
        with open(os.path.join(SAMPLES, norm(p)), 'rb') as fh:
            return fh.read()

    def is_encrypted(self, p):
        return False


def raw(p):
    with open(os.path.join(SAMPLES, p), 'rb') as fh:
        return fh.read()


def bearing_of(v):
    return math.degrees(math.atan2(v[0], v[2]))


def first_time(path, which):
    m = anim_meta.read(raw(path))
    got = which(m)
    return got[0][0] if got else None


def fake_game_files(tables):
    """The crew's body clips the samples lack, faked: a fire or attack slot gets CA's foot archer or spearman turned
    to the slot's direction; stands and idles get CA's crew stand. Plus test_chariot's model files."""
    extra = dict(tc.game_files().d)
    archer, spearman, stand = raw(ARCHER + '.anim'), raw(SPEARMAN + '.anim'), raw(CREW_STAND + '.anim')
    disk = Disk(extra)
    for table in (BOW, SPEAR, SHIELD, WHIP, 'hu1_wm_chariot01_javelin'):
        for a in ucrew.crew_actions(tables, disk, table):
            for r in tables.frg(table)['rows']:
                if r['slot'] != a['slot'] or disk.exists(r['anim']):
                    continue
                if a['kind'] == 'fire':
                    extra[norm(r['anim'])] = uanim.turned(archer, a['bearing'] - ARCHER_SHOT)
                elif a['kind'] == 'attack':
                    extra[norm(r['anim'])] = uanim.turned(spearman, a['bearing'])
                else:
                    extra[norm(r['anim'])] = stand
    return Disk(extra)


ARCHER_SHOT = 13.0   # the shot line of CA's foot archer, measured by the add-on's check (D6 round 3): 13 degrees


def clips_folder(attached=True):
    """'Your' clips, as the Unit Bridge add-on writes them with Who moves = Chariot crew."""
    d = tempfile.mkdtemp(prefix='crew_clips_')
    rel = first_time(ARCHER + '.meta', anim_meta.fires)
    hit = first_time(SPEARMAN + '.anm.meta', anim_meta.impacts)
    pinned = {'travel_removed_m': 0.0, 'turn_removed_deg': 0.0, 'hips_m': [0.9, 0.92]} if attached else None
    clips = []
    for name, src, role, more in (
            ('crew_stand', CREW_STAND, 'stand', {}), ('crew_stand_idle', CREW_STAND, 'stand', {}),
            ('crew_shield_block', CREW_STAND, 'stand', {}),
            ('crew_bow_fire', ARCHER, 'fire', {'release': rel, 'release_how': 'marked', 'missile': 'bow',
                                              'checks': {'missile': {'shot': {'deg': ARCHER_SHOT, 'off': False, 'kind': 'bow'}}}}),
            ('crew_spear_attack', SPEARMAN, 'attack', {'impact': hit, 'impacts': [hit], 'main': 0, 'impact_how': 'marked'}),
            ('walking', CREW_STAND, 'walk', {})):
        shutil.copy(os.path.join(SAMPLES, src + '.anim'), os.path.join(d, name + '.anim'))
        c = {'file': name + '.anim', 'name': name, 'seconds': 1.0, 'frames': 21, 'speed': 0.0, 'role': role,
             'direction': 'forward' if role == 'walk' else 'still'}
        if pinned:
            c['attached'] = pinned
        c.update(more)
        clips.append(c)
    with open(os.path.join(d, 'clips.json'), 'w', encoding='utf-8') as fh:
        json.dump({'format': 'tw_unit_bridge pharaoh clips 1', 'skeleton': 'humanoid01', 'fps': 20, 'clips': clips}, fh)
    return d, clips


# ---------------------------------------------------------------- the crew's own actions (CA's tables)

def t_actions(tables, files):
    want = {BOW: {1: 'stand', 32: 'idle', 36: 'idle', 2311: 'fire', 2320: 'fire'},
            SPEAR: {1: 'stand', 34: 'idle', 565: 'attack', 568: 'attack'},
            SHIELD: {1: 'stand', 35: 'idle', 1598: 'shield_up', 1604: 'shield_up'},
            WHIP: {1: 'stand', 35: 'idle'}}
    slots = {BOW: [1, 32, 33, 34, 35, 36, 2311, 2314, 2317, 2320], SPEAR: [1, 32, 33, 34, 565, 566, 567, 568],
             SHIELD: [1, 32, 33, 34, 35, 36, 1598, 1604, 1605, 1606], WHIP: [1, 32, 33, 34, 35]}
    for table, kinds in want.items():
        acts = {a['slot']: a for a in ucrew.crew_actions(tables, files, table)}
        check(f'crew actions of {table}: exactly the clips under rider/chariot01, by kind',
              sorted(acts) == slots[table] and all(acts[s]['kind'] == k for s, k in kinds.items()),
              str({s: acts[s]['kind'] for s in acts}))
    b = {a['slot']: a['bearing'] for a in ucrew.crew_actions(tables, files, BOW)}
    check('bow: the four directions from CA\'s FIRE_POS (12, -54, 86, -163 degrees)',
          all(abs(b[s] - w) < 1 for s, w in zip((2311, 2314, 2317, 2320), (12, -54, 86, -163))), str(b))
    s = {a['slot']: a['bearing'] for a in ucrew.crew_actions(tables, files, SPEAR)}
    check('spear: the four blows from CA\'s IMPACT_POS (37, 28, -176, -79 degrees)',
          all(abs(s[x] - w) < 1 for x, w in zip((565, 566, 567, 568), (37, 28, -176, -79))), str(s))
    j = {a['slot']: a['bearing'] for a in ucrew.crew_actions(tables, files, 'hu1_wm_chariot01_javelin')}
    check('javelin: four throwing directions', all(abs(j[x] - w) < 1 for x, w in zip((2311, 2314, 2317, 2320), (1, -71, 81, -167))),
          str(j))
    check('directions in words', [ucrew.side(x) for x in (12, -54, 86, -163, 37, -79)] ==
          ['front', 'front-left', 'right', 'back', 'front-right', 'left'])


def t_autofill(tables, files):
    folder, clips = clips_folder()
    try:
        slots, lines = ucrew.autofill(tables, files, BOW, clips)
        check('bow autofill: stand -> 1, idle -> 32-36, fire -> 2311-2320; nothing else',
              sorted(int(k) for k in slots) == [1, 32, 33, 34, 35, 36, 2311, 2314, 2317, 2320]
              and slots['1']['own'] == ['crew_stand.anim'] and slots['32']['own'] == ['crew_stand_idle.anim']
              and slots['2311']['own'] == ['crew_bow_fire.anim'], str(slots)[:300])
        turns = [slots[str(x)]['turn']['crew_bow_fire.anim'] for x in (2311, 2314, 2317, 2320)]
        check('bow autofill: each direction turned from the clip\'s own shot line (13 deg) to CA\'s',
              all(abs(t - (b - ARCHER_SHOT)) < 1 for t, b in zip(turns, (12, -54, 86, -163))), str(turns))
        check('bow autofill: plain lines (standing, idles, shooting with directions, the rest CA\'s)',
              any(l.startswith('Standing on the chariot') for l in lines) and any(l.startswith('Idles') for l in lines)
              and any('Shooting in 4 directions' in l and 'back' in l for l in lines)
              and any("keeps CA's clips" in l for l in lines), ' | '.join(lines))
        check('bow autofill: the shield clip is not a stand; the walk left alone',
              'crew_shield_block.anim' not in slots['1']['own'] and not any('walking' in s['own'] for s in slots.values()))
        slots, lines = ucrew.autofill(tables, files, SPEAR, clips)
        check('spear autofill: attacks 565-568, each turned to CA\'s blow, the fire clip left out with a line',
              all(abs(slots[str(x)]['turn']['crew_spear_attack.anim'] - w) < 1 for x, w in zip((565, 566, 567, 568), (37, 28, -176, -79)))
              and '2311' not in slots and any("doesn't shoot" in l for l in lines), ' | '.join(lines))
        slots, lines = ucrew.autofill(tables, files, SHIELD, clips)
        check('shield autofill: a block clip -> shield up (1598, 1604-1606)',
              all(slots[str(x)]['own'] == ['crew_shield_block.anim'] for x in (1598, 1604, 1605, 1606)), str(lines))
        slots, lines = ucrew.autofill(tables, files, WHIP, clips)
        check('driver autofill: stand and idles only; attack and fire clips left out with lines',
              sorted(int(k) for k in slots) == [1, 32, 33, 34, 35] and any('no attacks' in l for l in lines), ' | '.join(lines))
        loose = [dict(c, attached=None) for c in clips]
        _, lines = ucrew.autofill(tables, files, BOW, loose)
        check('clips made for a foot soldier: used, with a line about Who moves', any('Who moves to Chariot crew' in l
                                                                                      for l in lines), ' | '.join(lines))
        moving = [dict(c, direction='forward', attached=None) if c['role'] == 'stand' else c for c in clips]
        slots, lines = ucrew.autofill(tables, files, BOW, moving)
        check('a stand clip that travels is left out', '1' not in slots and any('they travel' in l for l in lines),
              ' | '.join(lines))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def t_turned(files):
    data = raw(ARCHER + '.anim')
    a, b = unit_missile.Clip(data), unit_missile.Clip(uanim.turned(data, 90.0))
    t = 0.5
    h0, h1 = a.at('hand_left', t)[0], b.at('hand_left', t)[0]
    r0, r1 = a.at('animroot', t), b.at('animroot', t)
    check('turned(): 90 degrees takes the bow hand from forward to the right, about the root; the root stays',
          abs(h1[0] - h0[2]) < 1e-3 and abs(h1[2] + h0[0]) < 1e-3 and abs(h1[1] - h0[1]) < 1e-3
          and max(abs(x - y) for x, y in zip(r0[0], r1[0])) < 1e-6, f'{h0} -> {h1}')
    back = unit_missile.Clip(uanim.turned(uanim.turned(data, 37.0), -37.0))
    worst = max(abs(x - y) for k in range(len(a.frames)) for i in a.frames[k]
                for x, y in zip(a.frames[k][i][0], back.frames[k][i][0]))
    check('turned(): turning back gives the clip again', worst < 1e-4, f'{worst:.2e} m')


# ---------------------------------------------------------------- the build

def built(g, files, tables, crew_anim, crew=None, art=False, src=tc.SRC, key=KEY, rows=None):
    u = tc.spec(crew, art=art, src=src, key=key)
    u['crew_anim'] = crew_anim
    rows = rows or tc.unit_rows(g, src=src, key=key)
    art_files = tc.own_art(rows, key=key) if art else {}
    log, warns = {}, []
    out = ch.apply(g, files, u, rows, art_files, MOD, log, warns)
    got = ucrew.build(g, files, tables, u, rows, log)
    return u, rows, out, got, log, warns


def t_build_bow(tables, files):
    folder, clips = clips_folder()
    try:
        g = tc.game()
        before = copy.deepcopy(g.t)
        slots, _ = ucrew.autofill(tables, files, BOW, clips)
        bow = f'{tc.SRC}_bow'
        u, rows, out, got, log, warns = built(g, files, tables, {bow: {'clips': folder, 'slots': slots}})
        ps = {r['key']: r for r in rows.get('battle_personalities', [])}
        rk = f'{KEY}_bow'
        check('the archer gets a personality copy: CA\'s look, his own table; the driver stays CA\'s',
              set(ps) == {rk} and ps[rk]['variant'] == bow and ps[rk]['man_animations_table'] == rk
              and ps[rk]['rider_attachment_point'] == 'be_crew_1', str(ps))
        check('the crew group and officers under the unit\'s key (as P0)',
              [(r['battle_personality'], r['group']) for r in rows[ch.JUNC]] == [(rk, KEY), (f'{tc.SRC}_whip', KEY)]
              and rows['land_units'][0]['officers'] == KEY, str(rows[ch.JUNC]))
        bat = rows.get('battle_animations_table', [])
        check('one new battle_animations_table row, from CA\'s row of the role\'s table',
              [r['key'] for r in bat] == [rk] and bat[0]['skeleton'] == 'humanoid01', str(bat))
        check('the unit\'s own table (man_animation) is untouched', rows['land_units'][0]['man_animation'] == BOW)
        check('one table built', len(got) == 1 and got[0][0]['name'] == rk, str([e['name'] for e, _f, _o in got]))
        entry, frgs, own = got[0]
        frg = uanim.read_frg(frgs[f'animations/animation_tables/{rk}.frg'])
        ca = tables.frg(BOW)
        mine = {r['slot']: r for r in frg['rows']}
        crew_slots = {1, 32, 33, 34, 35, 36, 2311, 2314, 2317, 2320}
        same = [r for r in ca['rows'] if r['slot'] not in crew_slots]
        check('CA\'s other actions unchanged in the copy (deaths, falls, the foot set)',
              [r for r in frg['rows'] if r['slot'] not in crew_slots] == same, f'{len(same)} rows')
        d = f'animations/battle/humanoid01/{rk}'
        check('his own clips in the mod under the role\'s key', mine[1]['anim'] == f'{d}/crew_stand.anim'
              and mine[32]['anim'] == f'{d}/crew_stand_idle.anim' and f'{d}/crew_stand.anim' in own, mine[1]['anim'])
        check('each fire direction plays its own turned copy', all(mine[s]['anim'] == f'{d}/crew_bow_fire_slot{s}.anim'
                                                                   and mine[s]['anim'] in own for s in (2311, 2314, 2317, 2320)),
              str([mine[s]['anim'] for s in (2311, 2320)]))
        rel = next(c['release'] for c in clips if c['name'] == 'crew_bow_fire')
        worst = 0.0
        for s in (2311, 2314, 2317, 2320):
            m = anim_meta.read(own[mine[s]['meta']])
            t, e = anim_meta.fires(m)[0]
            ca_m = anim_meta.read(files.read(next(r for r in ca['rows'] if r['slot'] == s)['meta']))
            ca_b = bearing_of(anim_meta.vector(anim_meta.fires(ca_m)[0][1]))
            off = abs((bearing_of(anim_meta.vector(e)) - ca_b + 180) % 360 - 180)
            worst = max(worst, off)
            if abs(t - rel) > 0.03:
                worst = 999
        check('each direction shoots at your release, from where CA\'s shot leaves (within 15 deg)', worst < 15,
              f'worst {worst:.1f} deg')
        props = [p for p in own if '_prop' in p]
        check('the bow string\'s clip fitted to each direction\'s release', len(props) == 4, str(props))
        check('notes in plain words name the archer', any(n.startswith('Archer:') and 'shoots at' in n
                                                         for n in log.get('notes', [])), str(log.get('notes'))[:300])
        check('nothing of CA\'s changed', g.t == before)
        check('no warnings', warns == [], str(warns))
        pack = uanim.pack(MOD, tables.ver, [entry], frgs)
        files_in = uanim.read_animpack(next(iter(pack.values())))
        _v, entries = uanim.read_bin(files_in[f'animations/animation_tables/{MOD}_tables.bin'])
        check('the mod\'s animpack lists the archer\'s table', [e['name'] for e in entries] == [rk]
              and f'animations/animation_tables/{rk}.frg' in files_in)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def t_build_spear_and_look(tables, files):
    folder, clips = clips_folder()
    try:
        g = tc.game()
        sp = f'{tc.HIT}_spearman'
        slots, _ = ucrew.autofill(tables, files, SPEAR, clips)
        u, rows, out, got, log, warns = built(g, files, tables, {sp: {'clips': folder, 'slots': slots}},
                                              crew={sp: 'unit'}, art=True, src=tc.HIT)
        rk = f'{KEY}_spearman'
        p = next(r for r in rows['battle_personalities'] if r['key'] == rk)
        check('look and animations together: one copy with both', p['variant'] == rk and p['man_animations_table'] == rk)
        frg = uanim.read_frg(got[0][1][f'animations/animation_tables/{rk}.frg'])
        mine = {r['slot']: r for r in frg['rows']}
        check('humanoid01s rows take your humanoid01 clips (as CA\'s own rows do)',
              mine[565]['skeleton'] == 'humanoid01s' and mine[565]['anim'].endswith('crew_spear_attack_slot565.anim'))
        hit = next(c['impact'] for c in clips if c['name'] == 'crew_spear_attack')
        ok = True
        for s, want in ((565, 37), (566, 28), (567, -176), (568, -79)):
            m = anim_meta.read(got[0][2][mine[s]['meta']])
            t, e = anim_meta.impacts(m)[0]
            ok = ok and abs(t - hit) < 0.03 and abs((bearing_of(anim_meta.vector(e)) - want + 180) % 360 - 180) < 5
        check('each spear blow lands at your impact, where CA\'s lands', ok)
        check('the shield bearer and driver stay CA\'s', [r['battle_personality'] for r in rows[ch.JUNC]] ==
              [f'{tc.HIT}_shield', rk, f'{tc.HIT}_whip'], str(rows[ch.JUNC]))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def t_refusals_and_old(tables, files):
    folder, clips = clips_folder()
    try:
        g = tc.game()
        slots, _ = ucrew.autofill(tables, files, BOW, clips)
        spec = {'clips': folder, 'slots': slots}

        def problem(**kw):
            try:
                built(g, files, tables, **kw)
            except uc.Problem as e:
                return str(e)
            return None
        p = problem(crew_anim={'phar_main_bodyguard_hero_can_chariot_bow_whip': spec}, src=tc.GENC)
        check('refused: a general\'s chariot', p and 'general' in p, p)
        p = problem(crew_anim={'x_bow': spec}, src=tc.FOOT)
        check('refused: a unit with no chariot', p and 'no chariot' in p, p)
        p = problem(crew_anim={f'{tc.HIT}_whip': spec})
        check('refused: a role that isn\'t this chariot\'s', p and 'not one of' in p, p)
        p = problem(crew_anim={f'{tc.SRC}_bow': spec}, src=tc.HORSE)
        check('refused: a horseman unit', p and 'rides horses' in p, p)
        g2 = tc.game(); g2.t['battle_animations_table'].append({'key': f'{KEY}_bow', 'skeleton': 'humanoid01'})
        try:
            built(g2, files, tables, {f'{tc.SRC}_bow': spec})
            p = None
        except uc.Problem as e:
            p = str(e)
        check('refused: the table key is taken by the game', p and 'another key' in p, p)
        u, rows, out, got, log, warns = built(g, files, tables, {f'{tc.SRC}_bow': {'clips': folder, 'slots': {}}})
        check('"your clips" chosen but not filled: nothing changes (no copy, no table)', got == [] and out == {}
              and 'battle_personalities' not in rows and 'land_units_officers' not in rows)
        rows = tc.unit_rows(g); ref = copy.deepcopy(rows)
        u = tc.spec(None, art=False)
        log, warns = {}, []
        ch.apply(g, files, u, rows, {}, MOD, log, warns)
        check('an older spec (no crew_anim) builds as before', ucrew.build(g, files, tables, u, rows, log) == []
              and rows == ref)
        rows = tc.unit_rows(g); w = []
        ch.apply(g, files, dict(tc.spec(None, art=False), anim={'slots': {'1': {}}}), rows, {}, MOD, {}, w)
        check('section 10 on a chariot unit: the warning points at Chariot and crew', any(
            'Chariot and crew' in x for x in w), str(w))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == '__main__':
    if not SAMPLES or not os.path.isfile(os.path.join(SAMPLES, uanim.TABLES)):
        print('[SKIP] no CA animation samples (Extract animation samples; or set TW_CA_SAMPLES)')
        sys.exit(0)
    TABLES = uanim.Tables(Disk())
    FILES = fake_game_files(TABLES)
    for t in (t_actions, t_autofill):
        t(TABLES, FILES)
    t_turned(FILES)
    for t in (t_build_bow, t_build_spear_and_look, t_refusals_and_old):
        t(TABLES, FILES)
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
