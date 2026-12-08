"""Self-test of unit_horsearcher.py (horse archers and javelin riders: a rider's own fire clips, seated and turned).

Written 8 Dec 2026 by a separate AI (Claude, builder "horsearcher"), not by this toolkit's author. Design:
docs/designs/horsearcher.md. Pure Python over CA's animation tables, timing files and clips in ca_samples ("Extract
animation samples"). CA's horse rider fire clips are not among the samples (the game has them), so each is faked:
CA's seated rider walk held in place (the camel rider's shooting clips sit with the animroot at the origin), with
CA's own foot bow shot (or javelin throw) as the upper body, turned to where CA's real timing file says the shot
leaves and timed to its FIRE_POS. The camel's real bow string clips are used as they are. Parts are skipped without
the samples.

    py test_horsearcher.py

Prints PASS / FAIL / SKIP lines and exits with 1 on a FAIL.
"""
import json
import math
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np   # noqa: E402
import test_rider as tr   # noqa: E402
import anim_meta   # noqa: E402
import tw_anim   # noqa: E402
import unit_anim   # noqa: E402
import unit_horsearcher as uh   # noqa: E402
import unit_missile   # noqa: E402
import unit_rider as ur   # noqa: E402

RESULTS = tr.RESULTS
check = tr.check
Disk = tr.Disk
H = 'animations/battle/humanoid01/'
BOW_TABLE = 'hu1_centa_hr1_warhorse_sword_and_bow_elders'      # Assyrian and Cimmerian horse archers
JAV_TABLE = 'hu1_centa_hr1_warhorse_sword_and_javelin'
CAMEL_TABLE = 'hu1_warcamel_spear_and_bow'
LANCE_TABLE = 'hu1_centa_hr1_warhorse_lance_sword_shield'
CA_WALK = tr.CA_WALK
CAMEL_SEAT = H + 'rider/camel/bow/transitions/hu1s_camel_bow_rider_combat_idle_to_shoot_stand_01.anim'
FOOT_BOW = H + 'bow/missile_actions/hu1_archer_bow_aim_fire_stand_01.anim'               # "yours": 2.0 s, out at 0.26 s
FOOT_BOW_META = FOOT_BOW[:-5] + '.meta'
CA_BOW_UPPER = H + 'bow/hippolyta/missle_actions/hu1_hippo_bow_moving_fire_fwd_01.anim'  # the fakes' upper body
CA_BOW_UPPER_META = CA_BOW_UPPER[:-5] + '.anm.meta'
FOOT_JAV = H + 'sword_and_shield/javelin/sws_javelin_throw_001.anim'                     # "yours": 2.2 s
FOOT_JAV_META = FOOT_JAV[:-5] + '.anm.meta'
CA_JAV_UPPER = H + 'javelins/missile_actions/hu1_2hsp_moving_throw_stick_01.anim'
CA_JAV_UPPER_META = CA_JAV_UPPER[:-5] + '.anm.meta'
# CA's rider fire clip lengths: the camel's bow string clips (fwd 3.70, left 2.40, right 3.00, back 3.80 s, as the
# timing files' last keys) and the javelin riders' (2.30 s): as CA's real clips in ca_real2 measure
BOW_LEN = {2311: 3.7, 2314: 2.4, 2317: 3.0, 2320: 3.8}
JAV_LEN = {2311: 2.3, 2314: 2.3, 2317: 2.3, 2320: 2.3}
FPS = 20


def release_of(meta_path):
    return anim_meta.fires(anim_meta.read(Disk().read(meta_path)))[0][0]


# ---------------------------------------------------------------- fakes

def _frames(data):
    _a, names, parents, T, Q = ur._tracks(data)
    return _a, names, parents, T, Q


def _write(a, T, Q):
    n = len(T)
    frames = [{i: (tuple(T[k, i]), tuple(Q[k, i])) for i in range(T.shape[1])} for k in range(n)]
    return unit_anim._write_anim(a['skeleton'], a['bones'], frames, a['fps'])


def warp(data, length, rel_from, rel_to):
    """The clip played over `length` seconds with its moment rel_from landing on rel_to (piecewise linear)."""
    a, _n, _p, T, Q = _frames(data)
    src_len = (len(T) - 1) / a['fps']
    n = int(round(length * FPS)) + 1
    out_T, out_Q = [], []
    for k in range(n):
        t = k / FPS
        s = t * rel_from / rel_to if t <= rel_to else rel_from + (t - rel_to) * (src_len - rel_from) / max(length - rel_to, 1e-6)
        x = min(max(s * a['fps'], 0.0), len(T) - 1)
        i = min(int(x), len(T) - 2)
        u = x - i
        out_T.append(T[i] + (T[i + 1] - T[i]) * u)
        qa, qb = Q[i], Q[i + 1]
        qb = np.where((qa * qb).sum(-1, keepdims=True) < 0, -qb, qb)
        out_Q.append(ur._norm(qa + (qb - qa) * u))
    return _write(a, np.array(out_T), np.array(out_Q))


def seat_source(data, length, hold=True):
    """A seated CA clip as a seat: its animroot at the origin (hold) and stretched to `length` seconds."""
    a, _n, _p, T, Q = _frames(data)
    if hold:
        T[:, 0] = 0.0
        Q[:, 0] = (0.0, 0.0, 0.0, 1.0)
    T2, Q2 = ur._resample(T, Q, int(round(length * FPS)) + 1)
    return _write(a, T2, Q2)


def fake_ca_fire(seat_bytes, upper, upper_rel, kind, length, ca_t, fire_pos, hold=True):
    """A stand-in for CA's rider fire clip: `upper` (a foot shot) timed to release at ca_t of `length`, turned so its
    launch hand is where CA's FIRE_POS is (seen from the hips), seated on seat_bytes."""
    timed = warp(upper, length, upper_rel, ca_t)
    seat = seat_source(seat_bytes, length, hold)
    c = unit_missile.Clip(seat)
    hips = [a - b for a, b in zip(c.at('root', ca_t)[0], c.at('animroot', ca_t)[0])]   # CA's FIRE_POS: a clip in place
    want = math.degrees(math.atan2(fire_pos[0] - hips[0], fire_pos[2] - hips[2]))
    deg = want - uh.shot_bearing(timed, ca_t, kind)
    for _ in range(4):   # seated, the hand sits elsewhere against the hips: correct until it points at FIRE_POS
        out, _rep = ur.seat(unit_anim.turned(timed, deg), seat)
        deg += uh._norm(want - uh.shot_bearing(out, ca_t, kind))
    return out


def fire_rows(tabs, table):
    return {r['slot']: r for r in tabs.frg(table)['rows'] if r['slot'] in uh.FIRE_SLOTS}


def fakes_for(tabs, table, seat_path, upper_path, upper_meta, kind, lengths, hold=True):
    """{CA fire clip path: fake bytes} for a table's four fire rows (their timing files are CA's real ones)."""
    d = Disk()
    upper, upper_rel = d.read(upper_path), release_of(upper_meta)
    out = {}
    for slot, r in fire_rows(tabs, table).items():
        m = anim_meta.read(d.read(r['meta']))
        ca_t, e = anim_meta.fires(m)[0]
        out[r['anim']] = fake_ca_fire(d.read(seat_path), upper, upper_rel, kind, lengths[slot], ca_t, anim_meta.vector(e), hold)
    return out


def string_follows(new, old, rel, ca_t, our_len, ca_len):
    """The warped bow string clip shows CA's string at the matching moment of CA's shot: a frame of yours before the
    release shows CA's at the same share of the time before CA's, after it the same share after (within 1 cm), and it
    lasts as long as your clip. Returns (ok, detail)."""
    fn, fo = list(tw_anim.frames(new)), list(tw_anim.frames(old))

    def ca_at(t):
        x = min(max(t * FPS, 0.0), len(fo) - 1)
        i = min(int(x), len(fo) - 2)
        u = x - i
        return [tuple(a + (b - a) * u for a, b in zip(fo[i][k][0], fo[i + 1][k][0])) for k in range(len(fo[0]))]
    worst = 0.0
    for k in range(len(fn)):
        t = k / FPS
        u = t * ca_t / rel if t <= rel else ca_t + (t - rel) * (ca_len - ca_t) / max(our_len - rel, 1e-6)
        worst = max(worst, max(math.dist(fn[k][b][0], p) for b, p in enumerate(ca_at(u))))
    ok = abs(new['duration'] - our_len) < 1e-3 and worst < 0.01
    return ok, f'worst {worst * 1000:.1f} mm from CA\'s string at the matching moment'


def clip_entry(file, name, rel, missile, role='fire', weapon=None):
    return {'file': file, 'name': name, 'role': role, 'release': rel, 'release_how': 'marked', 'missile': missile,
            'seconds': 0.0, 'speed': 0.0, 'direction': 'still', 'weapon': weapon or {}}


class G:
    def keys_of(self, t, c):
        return set()

    def table(self, t):
        return {'rows': [{'key': k, 'skeleton': 'humanoid01s'} for k in (BOW_TABLE, JAV_TABLE, CAMEL_TABLE)]}


def ready(*paths):
    return tr.have(unit_anim.TABLES, *paths)


# ---------------------------------------------------------------- section 10

def t_actions():
    if not ready():
        print('[SKIP] actions: CA\'s animation tables not on this machine')
        return
    tabs = unit_anim.Tables(Disk())
    shooters = [k for k, e in tabs.entries.items() if e['mount'] and any(r['slot'] == 2311 for r in tabs.frg(k)['rows'])]
    bad = []
    for k in shooters:
        acts = {a['slot']: a for a in tabs.actions(k)}
        for s in uh.FIRE_SLOTS:
            if acts.get(s, {}).get('category') != unit_missile.SHOOT or acts[s]['label'] != uh.LABELS[s]:
                bad.append((k, s, acts.get(s)))
    check(f'actions: the four rider fire actions are Shooting in plain words on all {len(shooters)} shooting rider tables',
          len(shooters) >= 9 and not bad, str(bad[:3]))
    acts = {a['slot']: a for a in tabs.actions(BOW_TABLE)}
    check('actions: shoot ready and the moves into and out of it are Shooting too', all(
        acts[s]['category'] == unit_missile.SHOOT for s in (2304, 2306, 2307, 1999, 2000)),
        str({s: (acts[s]['label'], acts[s]['category']) for s in (2304, 2306, 2307, 1999, 2000)}))
    crew = {a['slot']: a for a in tabs.actions('hu1_wm_chariot01_sword_and_bow')}
    check('actions: a chariot crewman\'s fire actions (same slots, no mount) are not relabelled',
          2311 in crew and crew[2311]['label'] not in uh.LABELS.values(), str(crew.get(2311)))
    check('actions: the kind of shot a rider table makes', uh.table_kind(tabs.actions(BOW_TABLE)) == 'bow'
          and uh.table_kind(tabs.actions(JAV_TABLE)) == 'javelin' and uh.table_kind(tabs.actions(CAMEL_TABLE)) == 'bow'
          and uh.table_kind(tabs.actions(LANCE_TABLE)) == '')


def t_autofill():
    if not ready():
        print('[SKIP] autofill: CA\'s animation tables not on this machine')
        return
    tabs = unit_anim.Tables(Disk())
    shot = clip_entry('bow_shot.anim', 'bow_shot', 1.0, 'bow')
    back = clip_entry('bow_fire_back.anim', 'bow_fire_back', 1.0, 'bow')
    moving = clip_entry('bow_moving_fire.anim', 'bow_moving_fire', 0.8, 'bow', role='moving fire')
    jav = clip_entry('javelin_throw.anim', 'javelin_throw', 0.6, 'javelin')
    stand = {'file': 'stand.anim', 'name': 'stand', 'role': 'stand'}
    slots, lines = unit_anim.autofill(tabs, BOW_TABLE, [shot, back, moving, jav, stand])
    txt = ' | '.join(lines)
    check('Use my clips (horse archers): your shots go forward, left and right, a back clip to back',
          all(slots.get(str(s), {}).get('own') == ['bow_shot.anim', 'bow_moving_fire.anim'] for s in (2311, 2314, 2317))
          and slots.get('2320', {}).get('own') == ['bow_fire_back.anim'], json.dumps({k: v for k, v in slots.items() if int(k) > 2300}))
    check('Use my clips: a javelin clip is not put in a horse archer\'s actions, said plainly; the stand still fills',
          'javelin_throw' in txt and 'left out' in txt and '1' in slots and not any('javelin_throw.anim' in v['own'] for v in slots.values()), txt)
    slots2, lines2 = unit_anim.autofill(tabs, BOW_TABLE, [shot])
    check('Use my clips: without a back clip, back keeps CA\'s, said plainly', '2320' not in slots2
          and any("Shooting back: CA's clip kept" in x for x in lines2), ' | '.join(lines2))
    slots3, lines3 = unit_anim.autofill(tabs, JAV_TABLE, [shot, jav])
    check('Use my clips (javelin riders): the throw fills, the bow shot is left out',
          slots3.get('2311', {}).get('own') == ['javelin_throw.anim'] and any('bow_shot' in x and 'left out' in x for x in lines3),
          ' | '.join(lines3))
    slots4, lines4 = unit_anim.autofill(tabs, LANCE_TABLE, [shot, stand])
    check('Use my clips: a lancer table has no fire actions: said plainly, the stand still fills',
          not any(int(s) in uh.FIRE_SLOTS for s in slots4) and '1' in slots4 and any("doesn't shoot" in x for x in lines4),
          ' | '.join(lines4))


# ---------------------------------------------------------------- building

def _in_hips(data, bone):
    """(F, 3) a bone against the animroot, and (F, 3) the hips."""
    _a, bn, par, T, Q = ur._tracks(data)
    return ur._below_animroot(bn, par, T, Q, bone)[0], ur._below_animroot(bn, par, T, Q, 'root')[0]


def _build(tabs, table, over, clip_files, infos, slots, key, disk=None):
    tmp = tempfile.mkdtemp(prefix='horsearcher_')
    for name, data in clip_files.items():
        open(os.path.join(tmp, name), 'wb').write(data)
    json.dump({'format': 'x', 'skeleton': 'humanoid01', 'fps': 20, 'clips': infos}, open(os.path.join(tmp, 'clips.json'), 'w'))
    u = {'key': key, 'anim': {'clips': tmp, 'slots': slots}}
    rows = {'land_units': [{'key': key, 'man_animation': table}]}
    log = {}
    ur.SEATED.clear()
    try:
        entry, frgs, own = unit_anim.build(G(), (disk or Disk)(over), tabs, u, rows, log)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    built = {}
    for r in unit_anim.read_frg(frgs[f'animations/animation_tables/{key}.frg'])['rows']:
        built.setdefault(r['slot'], []).append(r)
    return built, own, log.get('notes', [])


def t_build_bow():
    if not ready(CA_WALK, FOOT_BOW, FOOT_BOW_META, CA_BOW_UPPER, CA_BOW_UPPER_META):
        print('[SKIP] build (horse archers): CA\'s rider walk or foot bow clips not on this machine')
        return
    tabs = unit_anim.Tables(Disk())
    fakes = fakes_for(tabs, BOW_TABLE, CA_WALK, CA_BOW_UPPER, CA_BOW_UPPER_META, 'bow', BOW_LEN)
    ours = Disk().read(FOOT_BOW)
    rel = release_of(FOOT_BOW_META)
    weapon = {'bones': {'be_prop_3': 'hand_left'}}
    info = clip_entry('bow_shot.anim', 'bow_shot', rel, 'bow', weapon=weapon)
    slots = {str(s): {'own': 'bow_shot.anim'} for s in uh.FIRE_SLOTS}
    built, own, notes = _build(tabs, BOW_TABLE, fakes, {'bow_shot.anim': ours}, [info], slots, 'my_horse_archers')
    txt = ' | '.join(notes)
    ca_rows = fire_rows(tabs, BOW_TABLE)
    fitted = [s for s in uh.FIRE_SLOTS if built[s][0]['anim'].endswith(f'bow_shot_slot{s}.anim')]
    check('build: forward, left and right take your shot, seated (slot-named files, counted as seated)',
          fitted == [2311, 2314, 2317] and all(built[s][0]['anim'] in ur.SEATED for s in fitted),
          str({s: built[s][0]['anim'].rsplit('/', 1)[-1] for s in uh.FIRE_SLOTS}))
    check('build: back keeps CA\'s clip (too far to turn at the waist), said plainly; the build goes on',
          len(built[2320]) == 1 and built[2320][0]['anim'] == ca_rows[2320]['anim'] and 'keeps CA\'s clip instead of bow_shot'
          in txt and 'turn' in txt.split('keeps CA\'s clip instead of bow_shot', 1)[1][:200], txt[-400:])
    d = Disk(fakes)
    worst = {}
    for s in fitted:
        data = own[built[s][0]['anim']]
        ca = d.read(ca_rows[s]['anim'])
        a = tw_anim.read(data)
        n = len(list(tw_anim.frames(a)))
        seat = seat_source(ca, (n - 1) / FPS, hold=False)   # CA's seat at your length
        ca_t = release_of(ca_rows[s]['meta'])
        # length yours, animroot / hips / feet CA's
        fo, fs = list(tw_anim.frames(a)), list(tw_anim.frames(tw_anim.read(seat)))
        root = max(np.linalg.norm(np.subtract(x[0][0], y[0][0])) for x, y in zip(fo, fs))
        hips = max(float(np.max(np.linalg.norm(_in_hips(data, b)[0] - _in_hips(seat, b)[0], axis=1)))
                   for b in ('root', 'foot_left', 'foot_right'))
        # the shot goes where CA's does
        b_ca = uh.shot_bearing(ca, ca_t, 'bow')
        b_ours = uh.shot_bearing(data, rel, 'bow')
        # the timing file: FIRE_POS on your release, the arrow hidden then, FIRE_POS where CA's is (seen from the hips)
        m = anim_meta.read(own[built[s][0]['meta']])
        t_fire, e = anim_meta.fires(m)[0]
        won = [anim_meta.times(x)[1] for x in m['entries'] if x['tag'] == 'WEAPON_ON' and anim_meta.times(x)[1] > 0]
        cm = anim_meta.read(d.read(ca_rows[s]['meta']))
        fp_ca = anim_meta.vector(anim_meta.fires(cm)[0][1])
        fp = anim_meta.vector(e)
        hc = unit_missile.Clip(ca).at('root', ca_t)[0]
        ho = unit_missile.Clip(data).at('root', t_fire)[0]
        brg = lambda p, h: math.degrees(math.atan2(p[0] - h[0], p[2] - h[2]))
        # the bow stays in the left hand
        pu, hu = _in_hips(ours, 'hand_left')
        _a, bn, par, T, Q = ur._tracks(data)
        Pn, Rn = ur._below_animroot(bn, par, T, Q, 'hand_left')
        _a2, bn2, par2, T2, Q2 = ur._tracks(ours)
        T2r, Q2r = ur._resample(T2, Q2, len(T))
        Pu, Ru = ur._below_animroot(bn2, par2, T2r, Q2r, 'hand_left')
        i = bn.index('be_prop_3')
        prop = float(np.max(np.linalg.norm(ur._qrot(ur._qinv(Ru), T2r[:, i] - Pu) - ur._qrot(ur._qinv(Rn), T[:, i] - Pn), axis=1)))
        worst[s] = dict(len=round(a['duration'], 2), root_mm=round(root * 1000, 2), seat_cm=round(hips * 100, 2),
                        ca_deg=round(b_ca, 1), ours_deg=round(b_ours, 1), fire=round(t_fire, 3),
                        won=[round(w, 3) for w in won], fp_deg=(round(brg(fp_ca, hc), 1), round(brg(fp, ho), 1)),
                        fp_y=(round(fp_ca[1], 2), round(fp[1], 2)), prop_cm=round(prop * 100, 2))
    ok_len = all(abs(w['len'] - (len(list(tw_anim.frames(tw_anim.read(ours)))) - 1) / FPS) < 1e-3 for w in worst.values())
    check('build: your shot keeps its own length (CA\'s fire clip stays in place, its seat is resampled)', ok_len,
          str({s: w['len'] for s, w in worst.items()}))
    check('build: animroot, hips and feet are CA\'s seat (within 1 mm / 1 cm)', all(
        w['root_mm'] < 1 and w['seat_cm'] < 1 for w in worst.values()), str({s: (w['root_mm'], w['seat_cm']) for s, w in worst.items()}))
    check('build: turned at the waist, the bow hand is where CA\'s is at the release (within 10 degrees)', all(
        abs(uh._norm(w['ca_deg'] - w['ours_deg'])) < 10 for w in worst.values()),
        str({s: (w['ca_deg'], w['ours_deg']) for s, w in worst.items()}))
    check('build: FIRE_POS on your release, the arrow hidden then (WEAPON_ON ends within a frame)', all(
        abs(w['fire'] - rel) < 0.01 and any(abs(x - rel) <= 0.05 for x in w['won']) for w in worst.values()),
        str({s: (w['fire'], w['won']) for s, w in worst.items()}))
    check('build: the arrow leaves where CA\'s does, seen from the hips (within 20 degrees, 30 cm in height)', all(
        abs(uh._norm(w['fp_deg'][0] - w['fp_deg'][1])) < 20 and abs(w['fp_y'][0] - w['fp_y'][1]) < 0.3
        for w in worst.values()), str({s: (w['fp_deg'], w['fp_y']) for s, w in worst.items()}))
    check('build: the bow stays in the left hand (within 1 cm)', all(w['prop_cm'] < 1 for w in worst.values()),
          str({s: w['prop_cm'] for s, w in worst.items()}))
    check('build notes: seated, kept its length, turned at the waist, when the arrow leaves', txt.count('seated on CA') == 3
          and 'turned' in txt and 'at the waist' in txt and f'it shoots at {rel:.2f} s' in txt and 'keeps its' in txt, txt[:900])
    mask = {s: built[s][0]['weapon_bone'] for s in fitted}
    check('build: the row keeps CA\'s weapon-bone mask with the bow\'s bit added', all(
        m_ & ca_rows[s]['weapon_bone'] == ca_rows[s]['weapon_bone'] and m_ & (1 << 3) for s, m_ in mask.items()), str(mask))
    return worst


def t_build_camel():
    """The camel rider: CA's real bow string clips (the samples have them) warped to your release."""
    if not ready(CAMEL_SEAT, FOOT_BOW, FOOT_BOW_META, CA_BOW_UPPER, CA_BOW_UPPER_META):
        print('[SKIP] build (camel): CA\'s camel rider or foot bow clips not on this machine')
        return
    tabs = unit_anim.Tables(Disk())
    fakes = fakes_for(tabs, CAMEL_TABLE, CAMEL_SEAT, CA_BOW_UPPER, CA_BOW_UPPER_META, 'bow', BOW_LEN)
    ours = Disk().read(FOOT_BOW)
    rel = release_of(FOOT_BOW_META)
    info = clip_entry('bow_shot.anim', 'bow_shot', rel, 'bow', weapon={'bones': {'be_prop_3': 'hand_left'}})
    built, own, notes = _build(tabs, CAMEL_TABLE, fakes, {'bow_shot.anim': ours}, [info],
                               {'2311': {'own': 'bow_shot.anim'}, '2314': {'own': 'bow_shot.anim'}}, 'my_camel_archers')
    txt = ' | '.join(notes)
    props = {p: b for p, b in own.items() if '_prop' in p}
    ok, detail = bool(props), []
    ca_rows = fire_rows(tabs, CAMEL_TABLE)
    for s in (2311, 2314):
        m = anim_meta.read(own[built[s][0]['meta']])
        e = next(x for x in m['entries'] if x['tag'] == 'ANIMATED_PROP')
        path = anim_meta.decode(e)[unit_missile.PROP_ANIM_FIELD]
        cm = anim_meta.read(Disk().read(ca_rows[s]['meta']))
        src = anim_meta.decode(next(x for x in cm['entries'] if x['tag'] == 'ANIMATED_PROP'))[unit_missile.PROP_ANIM_FIELD]
        ca_t = anim_meta.fires(cm)[0][0]
        new, old = tw_anim.read(props.get(path, b'')) if path in props else None, tw_anim.read(Disk().read(src))
        if new is None:
            ok = False
            detail.append(f'{s}: {path} not written')
            continue
        ok_s, d = string_follows(new, old, rel, ca_t, unit_anim.anim_head(own[built[s][0]['anim']])[2],
                                 unit_anim.anim_head(Disk(fakes).read(ca_rows[s]['anim']))[2])
        ok = ok and ok_s
        detail.append(f'{s}: {path.rsplit("/", 1)[-1]} {new["duration"]:.2f} s; {d}')
    check('camel: CA\'s bow string clip is warped to your shot (your length; CA\'s string at CA\'s moment of the shot)', ok,
          '; '.join(detail))
    check('camel: notes say the bow string was fitted, and the camel seat (hips 2.1 m) is used', 'bow string or sling cords'
          in txt and txt.count('seated on CA') == 2, txt[:600])
    data = own[built[2311][0]['anim']]
    hips = _in_hips(data, 'root')[0][:, 1]
    check('camel: your archer sits at the camel\'s saddle height', float(hips.min()) > 2.0, f'{hips.min():.2f}-{hips.max():.2f} m')


def t_build_javelin():
    if not ready(CA_WALK, FOOT_JAV, FOOT_JAV_META, CA_JAV_UPPER, CA_JAV_UPPER_META):
        print('[SKIP] build (javelin riders): CA\'s rider walk or javelin throws not on this machine')
        return
    tabs = unit_anim.Tables(Disk())
    fakes = fakes_for(tabs, JAV_TABLE, CA_WALK, CA_JAV_UPPER, CA_JAV_UPPER_META, 'javelin', JAV_LEN)
    ours = Disk().read(FOOT_JAV)
    rel = release_of(FOOT_JAV_META)
    info = clip_entry('javelin_throw.anim', 'javelin_throw', rel, 'javelin', weapon={'bones': {'be_prop_5': 'hand_right'}})
    slots = {str(s): {'own': 'javelin_throw.anim'} for s in (2311, 2314, 2317)}
    built, own, notes = _build(tabs, JAV_TABLE, fakes, {'javelin_throw.anim': ours}, [info], slots, 'my_javelin_riders')
    ca_rows = fire_rows(tabs, JAV_TABLE)
    d = Disk(fakes)
    got = {}
    for s in (2311, 2314, 2317):
        data = own.get(built[s][0]['anim'])
        if data is None:
            got[s] = None
            continue
        ca_t = release_of(ca_rows[s]['meta'])
        m = anim_meta.read(own[built[s][0]['meta']])
        got[s] = (round(uh.shot_bearing(d.read(ca_rows[s]['anim']), ca_t, 'javelin'), 1),
                  round(uh.shot_bearing(data, rel, 'javelin'), 1), round(anim_meta.fires(m)[0][0], 3))
    check('javelin riders: your throw seated and turned to CA\'s three directions; the javelin leaves at your release',
          all(g and abs(uh._norm(g[0] - g[1])) < 10 and abs(g[2] - rel) < 0.01 for g in got.values()), str(got))
    m = anim_meta.read(own[built[2311][0]['meta']])
    whole = [x for x in m['entries'] if x['tag'].startswith('DOCK_EQPT') and x['ver'] >= 2
             and anim_meta.first_int(x) == 6 and unit_anim._whole(x)]
    check('javelin riders: the javelin is left to CA\'s timing (not docked in the hand for the whole clip)', not whole,
          f'{len(whole)} whole-clip docks of be_prop_5')


def t_refusals():
    if not ready(FOOT_BOW, FOOT_BOW_META, CA_WALK, CA_BOW_UPPER, CA_BOW_UPPER_META):
        print('[SKIP] refusals: CA\'s clips not on this machine')
        return
    tabs = unit_anim.Tables(Disk())
    ours = Disk().read(FOOT_BOW)
    rel = release_of(FOOT_BOW_META)
    info = clip_entry('bow_shot.anim', 'bow_shot', rel, 'bow')
    ca_rows = fire_rows(tabs, BOW_TABLE)
    built, _own, notes = _build(tabs, BOW_TABLE, {}, {'bow_shot.anim': ours}, [info], {'2311': {'own': 'bow_shot.anim'}},
                                'my_horse_archers_r')
    txt = ' | '.join(notes)
    check('refusal: CA\'s fire clip missing here: CA\'s row kept, plain note, the build goes on',
          len(built[2311]) == 1 and built[2311][0]['anim'] == ca_rows[2311]['anim'] and "isn't in the game's files" in txt, txt[-300:])
    # a CA fire clip that travels with the horse: CA's length and path are used, with the stretch said
    fakes = fakes_for(tabs, BOW_TABLE, CA_WALK, CA_BOW_UPPER, CA_BOW_UPPER_META, 'bow', BOW_LEN, hold=False)
    built, own, notes = _build(tabs, BOW_TABLE, fakes, {'bow_shot.anim': ours}, [info], {'2311': {'own': 'bow_shot.anim'}},
                               'my_horse_archers_t')
    data = own[built[2311][0]['anim']]
    ca = Disk(fakes).read(ca_rows[2311]['anim'])
    fo, fc = list(tw_anim.frames(tw_anim.read(data))), list(tw_anim.frames(tw_anim.read(ca)))
    root = max(math.dist(x[0][0], y[0][0]) for x, y in zip(fo, fc)) if len(fo) == len(fc) else 99
    m = anim_meta.read(own[built[2311][0]['meta']])
    want = rel * (len(fc) - 1) / (len(list(tw_anim.frames(tw_anim.read(ours)))) - 1)
    check('a travelling CA fire clip: CA\'s length and the horse\'s path, your release scaled with it',
          len(fo) == len(fc) and root < 1e-3 and abs(anim_meta.fires(m)[0][0] - want) < 0.01
          and 'slower to keep with the horse' in ' | '.join(notes), f'{len(fo)}/{len(fc)} frames, root {root:.4f} m, '
          f'fire {anim_meta.fires(m)[0][0]:.3f} want {want:.3f}')
    # no release: measured at CA's share of the clip, said so
    info2 = dict(info, release=None)
    built, own, notes = _build(tabs, BOW_TABLE, fakes_for(tabs, BOW_TABLE, CA_WALK, CA_BOW_UPPER, CA_BOW_UPPER_META, 'bow',
                                                          BOW_LEN), {'bow_shot.anim': ours}, [info2],
                               {'2311': {'own': 'bow_shot.anim'}}, 'my_horse_archers_n')
    txt = ' | '.join(notes)
    check('a shot without a release: seated anyway, its shot measured at CA\'s share, the timing stretched with a note',
          built[2311][0]['anim'].endswith('_slot2311.anim') and "CA's share of the clip" in txt and 'no release moment' in txt, txt[:500])


def t_unchanged():
    """The cavalry seat on a rider walk and a foot archer's fire are as before."""
    if not ready(CA_WALK, FOOT_BOW, FOOT_BOW_META):
        print('[SKIP] unchanged: CA\'s clips not on this machine')
        return
    tabs = unit_anim.Tables(Disk())
    walk_row = next(r for r in tabs.frg(BOW_TABLE)['rows'] if r['slot'] == 2001 and r['anim'] == CA_WALK)
    log = {}
    data, info, seated = ur.seat_for_slot(Disk(), 'k', 'w.anim', Disk().read(FOOT_BOW), walk_row, 2001, {'role': 'walk'}, log)
    check('unchanged: a rider walk is still seated on CA\'s walk (its length, the horse\'s path)', seated
          and abs(unit_anim.anim_head(data)[2] - unit_anim.anim_head(Disk().read(CA_WALK))[2]) < 1e-4
          and 'rider_fire' not in info, ' '.join(log.get('notes', []))[:200])
    foot = 'hu1_basic_sword_and_longbow'
    if foot in tabs.entries and any(r['slot'] == 1889 for r in tabs.frg(foot)['rows']):
        acts = {a['slot']: a for a in tabs.actions(foot)}
        check('unchanged: a foot archer\'s fire action keeps its label', acts[1889]['label'] == unit_missile.SHOOT_LABELS[1889]
              and acts[1889]['category'] == unit_missile.SHOOT)


# ---------------------------------------------------------------- CA's real rider clips (ca_real2)
# Copied from the user's game by the coordinator (extract_mount_samples.py; never committed): CA's own horse rider fire
# clips with their timing files and bow string clips, and the complete animation_tables.animpack. Skipped without.
REAL = os.environ.get('TW_CA_REAL2') or '/home/claude/ca_real2/'
REAL_BOW = {2311: H + 'rider/horse01/bow/missile/hu1_hr1_bow_rider1_fire_fwd_01.anim',
            2314: H + 'rider/horse01/bow/missile/hu1_hr_bow_rider1_fire_left_01.anim',
            2320: H + 'rider/horse01/bow/missile/hu1_hr_bow_rider1_fire_bwd_01.anim'}


class RealDisk(Disk):
    """The real files first, then the samples, with overrides."""
    def _p(self, p):
        p = p.replace('\\', '/').lower()
        return next((r + p for r in [REAL.rstrip('/') + '/'] + tr.ROOTS if os.path.isfile(r + p)), None)


def real_ready():
    return os.path.isdir(REAL) and all(RealDisk().exists(p) for p in [unit_anim.TABLES] + list(REAL_BOW.values()))


def t_real_clips():
    """What the design assumed about CA's rider fire clips, on CA's own files."""
    if not real_ready():
        print(f'[SKIP] real clips: {REAL} (CA\'s rider clips from the game) not on this machine')
        return
    d = RealDisk()
    tabs = unit_anim.Tables(d)
    rider_tables = [k for k, e in tabs.entries.items() if e['mount'] and fire_rows(tabs, k)]
    words = {2311: 'fwd', 2314: 'left', 2317: 'right', 2320: 'bwd'}
    named = all(words[s] in r['anim'].lower() for k in rider_tables for s, r in fire_rows(tabs, k).items())
    check(f'real tables: the rider fire slots 2311 / 2314 / 2317 / 2320 shoot fwd / left / right / bwd in all '
          f'{len(rider_tables)} shooting rider tables; the horse table has none',
          len(rider_tables) >= 9 and named and not any(r['slot'] in uh.FIRE_SLOTS for r in tabs.frg('hr1_warhorse')['rows']),
          str(rider_tables))
    rows, bad = [], []
    for k in (BOW_TABLE, JAV_TABLE, CAMEL_TABLE):
        for s, r in fire_rows(tabs, k).items():
            if not d.exists(r['anim']):
                continue
            data = d.read(r['anim'])
            fr = list(tw_anim.frames(tw_anim.read(data)))
            ln = (len(fr) - 1) / FPS
            moved = max(math.dist(fr[0][0][0], f[0][0]) for f in fr)
            ca_t = release_of(r['meta'])
            want = (BOW_LEN if 'bow' in k else JAV_LEN)[s]
            rows.append(f'{k[4:22]} {s}: {ln:.2f} s, out at {ca_t / ln:.0%}')
            if not (ur.sits(data) and moved < 1e-4 and abs(ln - want) < 0.051):
                bad.append(f'{k} {s}: sits {ur.sits(data)}, animroot moves {moved:.3f} m, {ln:.2f} s (want {want})')
    check('real clips: every rider fire clip sits with the animroot fixed (no travel), lengths as the fakes use',
          rows and not bad, '; '.join(bad) or '; '.join(rows[:6]))
    import glob
    v5 = [f for f in glob.glob(os.path.join(REAL, 'animations/battle/humanoid01/**/*.anim'), recursive=True)
          if open(f, 'rb').read(4) == b'\x05\x00\x00\x00']
    wrong = [f for f in v5 if abs(unit_anim.anim_head(open(f, 'rb').read())[2] - tw_anim.read(open(f, 'rb').read())['duration']) > 1e-5]
    check(f'real clips: the length of CA\'s version 5 clips ({len(v5)} here, e.g. the horse archer\'s fire left) is read right',
          v5 and not wrong, str(wrong[:2]))
    off = []
    for s, path in REAL_BOW.items():
        r = fire_rows(tabs, BOW_TABLE)[s]
        data = d.read(path)
        t, e = anim_meta.fires(anim_meta.read(d.read(r['meta'])))[0]
        h = unit_missile.Clip(data).at('root', t)[0]
        fp = anim_meta.vector(e)
        a, b = math.degrees(math.atan2(fp[0] - h[0], fp[2] - h[2])), uh.shot_bearing(data, t, 'bow')
        off.append((s, round(a), round(b)))
    check('real clips: the bow hand seen from the hips points where FIRE_POS leaves (within 10 degrees)',
          all(abs(uh._norm(a - b)) < 10 for _s, a, b in off), str(off))


def t_real_build():
    """Your shots seated on CA's real horse archer and javelin rider clips."""
    if not (real_ready() and ready(FOOT_BOW, FOOT_BOW_META, FOOT_JAV, FOOT_JAV_META)):
        print('[SKIP] real build: CA\'s real rider clips or the foot shots not on this machine')
        return
    d = RealDisk()
    tabs = unit_anim.Tables(d)
    ca_rows = fire_rows(tabs, BOW_TABLE)
    ours = d.read(FOOT_BOW)
    rel = release_of(FOOT_BOW_META)
    info = clip_entry('bow_shot.anim', 'bow_shot', rel, 'bow', weapon={'bones': {'be_prop_3': 'hand_left'}})
    slots = {str(s): {'own': 'bow_shot.anim'} for s in uh.FIRE_SLOTS}
    built, own, notes = _build(tabs, BOW_TABLE, {}, {'bow_shot.anim': ours}, [info], slots, 'real_horse_archers', RealDisk)
    txt = ' | '.join(notes)
    fitted = [s for s in uh.FIRE_SLOTS if built[s][0]['anim'].endswith(f'_slot{s}.anim')]
    res = {}
    for s in fitted:
        data = own[built[s][0]['anim']]
        ca = d.read(ca_rows[s]['anim'])
        ca_t = release_of(ca_rows[s]['meta'])
        m = anim_meta.read(own[built[s][0]['meta']])
        t_fire, e = anim_meta.fires(m)[0]
        fp, fp_ca = anim_meta.vector(e), anim_meta.vector(anim_meta.fires(anim_meta.read(d.read(ca_rows[s]['meta'])))[0][1])
        hips = unit_missile.Clip(data).at('root', t_fire)[0]
        twist = next((n.split('turned ', 1)[1].split(' at the waist')[0] for n in notes if f'rider fire {uh.FIRE_SLOTS[s]}' in n
                      and 'turned ' in n), '0')
        prop = next((p for p in own if p.endswith(f'_slot{s}_prop1.anim')), None)
        pr = None
        if prop:
            src = anim_meta.decode(next(x for x in anim_meta.read(d.read(ca_rows[s]['meta']))['entries']
                                        if x['tag'] == 'ANIMATED_PROP'))[unit_missile.PROP_ANIM_FIELD]
            pr = string_follows(tw_anim.read(own[prop]), tw_anim.read(d.read(src)), rel, ca_t,
                                unit_anim.anim_head(data)[2], unit_anim.anim_head(ca)[2])
        res[s] = dict(ca=round(uh.shot_bearing(ca, ca_t, 'bow')), ours=round(uh.shot_bearing(data, rel, 'bow')),
                      fire=round(t_fire, 3), fp=(round(math.degrees(math.atan2(fp_ca[0] - hips[0], fp_ca[2] - hips[2]))),
                                                round(math.degrees(math.atan2(fp[0] - hips[0], fp[2] - hips[2])))),
                      y=(round(fp_ca[1], 2), round(fp[1], 2)), twist=twist, string=pr)
    check('real build (horse archers): forward, left and right fitted on CA\'s real clips, back keeps CA\'s',
          fitted == [2311, 2314, 2317] and built[2320][0]['anim'] == ca_rows[2320]['anim'], txt[-300:])
    check('real build: the bow hand where CA\'s is at the release; FIRE_POS on your release, where CA\'s leaves (20 deg, 30 cm)',
          res and all(abs(uh._norm(r['ca'] - r['ours'])) < 10 and abs(r['fire'] - rel) < 0.01
                      and abs(uh._norm(r['fp'][0] - r['fp'][1])) < 20 and abs(r['y'][0] - r['y'][1]) < 0.3 for r in res.values()),
          str(res))
    check('real build: CA\'s real bow string clips warped to your shot', all(r['string'] and r['string'][0] for r in res.values()),
          str({s: r['string'] for s, r in res.items()}))
    # javelin riders
    jrows = fire_rows(tabs, JAV_TABLE)
    jours = d.read(FOOT_JAV)
    jrel = release_of(FOOT_JAV_META)
    jinfo = clip_entry('javelin_throw.anim', 'javelin_throw', jrel, 'javelin', weapon={'bones': {'be_prop_5': 'hand_right'}})
    built, own, notes = _build(tabs, JAV_TABLE, {}, {'javelin_throw.anim': jours}, [jinfo],
                               {str(s): {'own': 'javelin_throw.anim'} for s in uh.FIRE_SLOTS}, 'real_javelin_riders', RealDisk)
    got = {}
    for s in uh.FIRE_SLOTS:
        if not built[s][0]['anim'].endswith(f'_slot{s}.anim'):
            got[s] = 'kept CA\'s'
            continue
        data = own[built[s][0]['anim']]
        ca_t = release_of(jrows[s]['meta'])
        got[s] = (round(uh.shot_bearing(d.read(jrows[s]['anim']), ca_t, 'javelin')), round(uh.shot_bearing(data, jrel, 'javelin')))
    twists = {s: n.split('turned ', 1)[1].split(' at the waist')[0] for s in uh.FIRE_SLOTS for n in notes
              if f'rider fire {uh.FIRE_SLOTS[s]}' in n and 'turned ' in n}
    check('real build (javelin riders): your throw turned to CA\'s forward, left and right throws (hand moving within 10 deg)',
          all(isinstance(got[s], tuple) and abs(uh._norm(got[s][0] - got[s][1])) < 10 for s in (2311, 2314, 2317)),
          f'{got}; turned {twists}')


if __name__ == '__main__':
    for t in (t_actions, t_autofill, t_build_bow, t_build_camel, t_build_javelin, t_refusals, t_unchanged,
              t_real_clips, t_real_build):
        t()
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
