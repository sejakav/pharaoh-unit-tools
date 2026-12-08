"""Self-test of the unit editor's animation timing (anim_meta.py and unit_anim._timing). Pure Python, reads only.

Written 8 Dec 2026 by a separate AI (Claude, builder d23), not by this toolkit's author. Roadmap D2 (charge and
jumping attacks) and D3 (several blows in one attack).

    py test_anim_timing.py [samples]

samples: a folder holding animations/battle/humanoid01/... (CA's clips and timing files), or the zip that
"Extract animation samples.bat" writes (out/anim_samples.zip, the default). Prints PASS / FAIL lines and exits with 1
on a FAIL. What it checks:
  1. every CA timing file reads and writes back byte for byte; every DOCK_EQPT version 15 key lies within its entry;
  2. a two-blow CA clip retimed onto two blows: k-th impact on k-th blow, times between them stretched piecewise;
  3. the same clip onto one blow: one IMPACT_POS left, on your main blow;
  4. a one-blow CA attack onto two blows: two IMPACT_POS, CA's on your main blow, the extra one with copies of the
     whoosh / hit sounds just before CA's blow; the files read back byte-identical;
  5. the order-keeping pairing (3 CA impacts, 2 blows) and the DOCK_EQPT key times moving with a retime;
  6. unit_anim._timing on a travelling (jumping) attack: IMPACT_POS lands within CA's range (2.75 to 5.61 m ahead);
     the same clip in place gives the 'will not leap' note;
  7. with the game's animation_tables.animpack beside the samples: the jumping attacks' own category and labels, and
     Use my clips putting a '_jump' clip there and an in-place one in the standing attacks.
Added for roadmap D6 (missile units, parts P0 and P1; separate AI, builder "missile"):
  8. the missile tags (FIRE_POS, ANIMATED_PROP / PROP v12, SPLICE v12, WEAPON_ON v15, DOCK_EQPT v11) all read at
     their known size and decode;
  9. CA's bow fire timing file onto another CA bow clip, released at that clip's own FIRE_POS time (unit_anim._timing):
     FIRE_POS on the release, WEAPON_ON ending within a frame of it, DOCK_EQPT keys and the sounds moved by the same
     map, FIRE_POS within 15 cm of CA's own on that clip (bow-hand rule), read back byte-identical; both ways round;
 10. a sling and a javelin the same way (sling: CA's point moved with the root, within 1 cm), and a clip with no
     release: stretched evenly with a note;
 11. with animation_tables.animpack: the Shooting category (aim, fire, moving fire and the shooting-stance
     transitions, none left under Standing or Idles) and Use my clips putting fire and aim clips there.
Added for D6 round 5 (separate AI, builder "missile3"; docs/designs/missile3.md):
 15. a walking fire clip in fire while moving (1898) through unit_anim._own_rows: its root held in place (written as
     _slot1898), FIRE_POS on the release within 15 cm of CA's own point, a note; and the add-on's role rules
     (core/missile.travel_role, NAME_ROLES) giving 'moving fire', 'aim start' and 'aim end';
 16. with animation_tables.animpack: Use my clips putting moving fire into 1898 and aim start / aim end into the
     moves into (1801, 1804, 1808) and out of (1802, 1803, 1807) the shooting stance, on bow, sling and javelin tables;
 17. the sling cords following your hand: the prop's top-level bone keeps CA's offset from the right hand at every
     frame of your clip (within 1 mm).
"""
import io
import math
import os
import struct
import sys
import types
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    import unit_creator  # noqa: F401  (unit_anim's Problem class)
except Exception:          # the test needs only Problem from it
    sys.modules['unit_creator'] = types.SimpleNamespace(Problem=type('Problem', (Exception,), {}))
import anim_meta as am     # noqa: E402
import tw_anim             # noqa: E402
import unit_anim as ua     # noqa: E402
import unit_missile as um  # noqa: E402  (D6)

H = 'animations/battle/humanoid01/'
FAILS = []


def say(ok, what, detail=''):
    print(f"[{'PASS' if ok else 'FAIL'}] {what}" + (f': {detail}' if detail else ''))
    if not ok:
        FAILS.append(what)


class Samples:
    """CA's files from a folder or a zip, by game path (animations/battle/...)."""

    def __init__(self, where):
        self.zip = zipfile.ZipFile(where) if where.lower().endswith('.zip') else None
        if self.zip:
            self.names = {n.replace('\\', '/').lower().split(H.lower(), 1)[-1]: n for n in self.zip.namelist()
                          if H.lower() in n.replace('\\', '/').lower()}
        else:
            base = os.path.join(where, *H.strip('/').split('/'))
            self.names = {}
            for d, _s, fs in os.walk(base):
                for f in fs:
                    p = os.path.join(d, f)
                    self.names[os.path.relpath(p, base).replace('\\', '/').lower()] = p

    def find(self, name):
        """The game path of a file by its name."""
        return next((H + k for k in self.names if k.rsplit('/', 1)[-1] == name.lower()), None)

    def exists(self, path):
        return path.replace('\\', '/').lower()[len(H):] in self.names

    def read(self, path):
        n = self.names[path.replace('\\', '/').lower()[len(H):]]
        if self.zip:
            return self.zip.read(n)
        with open(n, 'rb') as fh:
            return fh.read()


def round_trip(s):
    n = same = bad = keys = outside = 0
    for k in sorted(s.names):
        if not k.endswith('.meta'):
            continue
        n += 1
        b = s.read(H + k)
        try:
            m = am.read(b)
        except (ValueError, struct.error, UnicodeDecodeError):
            bad += 1
            continue
        same += am.write(m) == b
        for e in m['entries']:
            kt = am.key_times(e)
            if kt:
                t = am.times(e)
                span = 0.0 if abs(t[0]) < 1e-6 and abs(t[1]) < 1e-6 else t[1] - t[0]
                keys += len(kt)
                outside += sum(1 for x in kt if not -1e-3 <= x <= span + 1e-3)
    say(n > 0 and bad == 0 and same == n and outside == 0, '1 every CA timing file round-trips',
        f'{n} files, {same} byte-identical, {bad} unreadable; {keys} DOCK_EQPT v15 keys, {outside} outside their entry')


def clip_len(s, path):
    return ua.anim_head(s.read(path))[2]


def sounds(m):
    return sorted((round(am.times(e)[0], 3), am.sound_name(e)) for e in m['entries']
                  if am.sound_name(e).startswith(am.BLOW_SOUNDS))


def two_blows(s):
    base = s.find('hu1_alt_sp_jumping_attack_02.anm.meta')
    anim = s.find('hu1_alt_sp_jumping_attack_02.anim')
    if not base or not anim:
        return say(False, '2 two-blow clip onto two blows', 'hu1_alt_sp_jumping_attack_02 not in the samples')
    L = clip_len(s, anim)
    m = am.read(s.read(base))
    ca = [t for t, _e in am.impacts(m)]
    ours = [0.375, 1.575]
    mid_ca = (ca[0] + ca[1]) / 2
    f, pairs, rep = am.retime_blows(m, L, L + 0.4, ours, main=0)
    got = [t for t, _e in am.impacts(m)]
    want_mid = ours[0] + (mid_ca - ca[0]) * (ours[1] - ours[0]) / (ca[1] - ca[0])
    ok = (len(ca) == 2 and pairs == [(0, 0), (1, 1)] and all(abs(a - b) < 1e-4 for a, b in zip(got, ours))
          and abs(f(mid_ca) - want_mid) < 1e-6 and abs(f(L) - (L + 0.4)) < 1e-6)
    say(ok, '2 two-blow clip onto two blows', f'CA {[round(x, 3) for x in ca]} s -> {[round(x, 3) for x in got]} s; '
        f'half-way between them maps to {f(mid_ca):.3f} s (piecewise: {want_mid:.3f})')
    m = am.read(s.read(base))
    f, pairs, rep = am.retime_blows(m, L, L, [1.2], main=0)
    got = [t for t, _e in am.impacts(m)]
    say(len(got) == 1 and rep['dropped'] == 1 and abs(got[0] - 1.2) < 1e-4, '3 two-blow clip onto one blow',
        f'{len(got)} IMPACT_POS at {[round(x, 3) for x in got]} s, {rep["dropped"]} of CA\'s dropped')


def extra_blow(s):
    name = 'hu1_aeneas_attack_06'
    meta, snd, anim = s.find(name + '.anm.meta'), s.find(name + '.snd.meta'), s.find(name + '.anim')
    if not (meta and snd and anim):
        return say(False, '4 one-blow attack onto two blows', f'{name} not in the samples')
    L = clip_len(s, anim)
    m, sm = am.read(s.read(meta)), am.read(s.read(snd))
    ca = [t for t, _e in am.impacts(m)]
    before = sounds(sm)
    ours = [0.6, 1.5]
    f, pairs, rep = am.retime_blows(m, L, 2.2, ours, main=1, snd=sm)
    got = [t for t, _e in am.impacts(m)]
    after = sounds(sm)
    near = [x for x in after if ours[0] - am.SOUND_LEAD <= x[0] <= ours[0] + 0.05]
    back = am.read(am.write(m)), am.read(am.write(sm))
    same = am.write(back[0]) == am.write(m) and am.write(back[1]) == am.write(sm)
    ok = (len(ca) == 1 and pairs == [(0, 1)] and len(got) == 2 and abs(got[0] - 0.6) < 1e-4 and abs(got[1] - 1.5) < 1e-4
          and len(after) > len(before) and near and same)
    say(ok, '4 one-blow attack onto two blows', f'CA blow {ca[0]:.3f} s on your main blow 1.5 s; IMPACT_POS at '
        f'{[round(x, 3) for x in got]} s; whoosh/hit sounds {len(before)} -> {len(after)} (by the extra blow: '
        f'{", ".join(f"{n} {t}" for t, n in near)}); read back identical: {same}')


def pairing_and_keys(s):
    p = am.pair_blows([0.4, 1.0, 1.6], 2.0, [0.45, 1.55], 2.0)
    name = s.find('hu1_2ha_attack_13.anm.meta')
    ok_keys, detail = True, 'hu1_2ha_attack_13 not in the samples'
    if name:
        m = am.read(s.read(name))
        was = [(am.times(e), am.key_times(e)) for e in m['entries'] if am.key_times(e)]
        am.retime(m, 2.1, 4.2)
        now = [(am.times(e), am.key_times(e)) for e in m['entries'] if am.key_times(e)]
        ok_keys = all(all(abs(b - 2 * a) < 1e-4 for a, b in zip(k0, k1)) for (_t0, k0), (_t1, k1) in zip(was, now)) \
            and any(len(k) > 1 for _t, k in was)
        detail = '; '.join(f"{[round(x, 2) for x in k0]} -> {[round(x, 2) for x in k1]}" for (_a, k0), (_b, k1)
                           in zip(was, now) if len(k0) > 1)
    say(p == [(0, 0), (2, 1)] and ok_keys, '5 order-keeping pairing; DOCK_EQPT keys move',
        f'3 CA impacts, 2 blows: {p}; doubled length, keys {detail}')


def in_place(data):
    """The clip with its root travel taken off evenly (as the Unit Bridge add-on does for an attack)."""
    a = tw_anim.read(data)
    fr = list(tw_anim.frames(a))
    n = len(fr) - 1
    d = [fr[-1][0][0][i] - fr[0][0][0][i] for i in range(3)]
    out = []
    for k, f in enumerate(fr):   # tw_anim frames: {bone index: (translation, rotation xyzw)}
        f = dict(f)
        t, q = f[0]
        f[0] = ((t[0] - d[0] * k / n, t[1], t[2] - d[2] * k / n), q)
        out.append(f)
    return ua._write_anim(a['skeleton'], a['bones'], out, a['fps'])


def jumping(s):
    ca = 'hu1_aeneas_jumping_attack_01'
    ours = 'hu1_2hsw_jumping_attack_01'
    paths = {k: s.find(n) for k, n in (('anim', ca + '.anim'), ('meta', ca + '.anm.meta'), ('snd', ca + '.snd.meta'),
                                       ('ours', ours + '.anim'))}
    if not all(paths.values()):
        return say(False, '6 jumping attack IMPACT_POS', 'sample clips missing')
    template = {'anim': paths['anim'], 'meta': paths['meta'], 'snd': paths['snd'], 'skeleton': 'humanoid01'}
    data = s.read(paths['ours'])
    # 'your' leap: a CA jumping attack of another weapon family, blow from its own timing file (as the add-on's guess)
    own_meta = s.find(ours + '.anm.meta') or s.find(ours + '.meta')
    hit = am.impacts(am.read(s.read(own_meta)))[0][0] if own_meta else 0.65
    travel = ua._travel(data)[0]
    results = {}
    for kind, clip, role in (('jump', data, ua.JUMP_ATTACK), ('in place', in_place(data), 'attack')):
        log = {}
        info = {'impact': hit, 'impacts': [hit], 'main': 0, 'role': role, 'travel_m': travel if kind == 'jump' else 0.0}
        fields, out = ua._timing(s, 'test', template, 530, 'animations/battle/humanoid01/test', 'mine', clip, info, log)
        meta = am.read(next(v for k, v in out.items() if k.endswith('.anm.meta')))
        pos = [am.vector(e) for _t, e in am.impacts(meta)]
        results[kind] = (math.hypot(pos[0][0], pos[0][2]) if pos else None, log.get('notes', []))
    ca_pos = [am.vector(e) for _t, e in am.impacts(am.read(s.read(paths['meta'])))]
    ca_ahead = math.hypot(ca_pos[0][0], ca_pos[0][2])
    j, p = results['jump'], results['in place']
    ok = (j[0] is not None and 2.75 <= j[0] <= 5.61 and p[0] is not None and p[0] < j[0]
          and any('will not leap' in x for x in p[1]) and not any('will not leap' in x for x in j[1]))
    say(ok, '6 jumping attack IMPACT_POS', f'{ours} ({travel:.2f} m) in {ca} (CA lands {ca_ahead:.2f} m ahead): '
        f'with its travel {j[0]:.2f} m ahead, in place {p[0]:.2f} m with the note "{next((x for x in p[1] if "leap" in x), "")}"')


class _Pack:
    """The game's animation tables file for unit_anim.Tables."""

    def __init__(self, path):
        self.path = path

    def exists(self, p):
        return p == ua.TABLES

    def read(self, p):
        with open(self.path, 'rb') as fh:
            return fh.read()


def tables(s, where):
    """7 (when the samples hold animation_tables.animpack): CA's moving and jumping attacks get their own labels,
    the jumping ones their own category, and Use my clips puts a 'jump attack' clip there and an in-place one in the
    standing attacks."""
    path = os.path.join(where, *ua.TABLES.split('/')) if not s.zip else ''
    if not path or not os.path.isfile(path):
        return print('[INFO] 7 jumping attack actions: no animation_tables.animpack beside the samples, not tested')
    t = ua.Tables(_Pack(path))
    foot = [k for k in sorted(t.entries) if t.entries[k]['skeleton'] == 'humanoid01' and not t.entries[k]['mount']]
    key = next((k for k in foot if any(r['slot'] == 530 and 'hu1_sws_jumping_attack_01' in r['anim'] for r in t.frg(k)['rows'])),
               next(k for k in foot if any('jumping' in r['anim'] for r in t.frg(k)['rows'])))   # a sword-and-shield table
    acts = {a['slot']: a for a in t.actions(key)}
    jump = sorted(sl for sl, a in acts.items() if a['category'] == ua.JUMP_ATTACK)
    moving = sorted(sl for sl, a in acts.items() if a['label'] == 'moving attack')
    clips = [{'file': 'a.anim', 'name': 'a', 'role': 'attack'}, {'file': 'a_jump.anim', 'name': 'a_jump', 'role': ua.JUMP_ATTACK}]
    slots, lines = ua.autofill(t, key, clips)
    into_jump = sorted(int(k) for k, v in slots.items() if 'a_jump.anim' in v['own'])
    into_plain = sorted(int(k) for k, v in slots.items() if 'a.anim' in v['own'])
    ok = (jump and set(jump) <= set(range(510, 540)) and all(acts[x]['label'] == 'jumping attack' for x in jump)
          and into_jump == jump and not set(into_plain) & set(jump) and not set(into_plain) & set(moving))
    say(ok, '7 jumping attack actions', f'{key}: jumping attacks in slots {jump}, moving attacks {moving}; Use my clips: '
        f'the _jump clip in {into_jump}, the in-place one in {into_plain}')


# ---------------------------------------------------------------- D6 missile units (separate AI, builder "missile")

MISSILE_TAGS = (('FIRE_POS', 10), ('ANIMATED_PROP', 12), ('PROP', 12), ('SPLICE', 12), ('WEAPON_ON', 15),
                ('DOCK_EQPT_RHAND', 11), ('DOCK_EQPT_LHAND', 11), ('DOCK_EQPT_BACK', 11))


def missile_tags(s):
    count = dict.fromkeys(MISSILE_TAGS, 0)
    props, bad = set(), 0
    for k in sorted(s.names):
        if not k.endswith('.meta'):
            continue
        try:
            m = am.read(s.read(H + k))      # read() checks every known tag's size
        except (ValueError, struct.error, UnicodeDecodeError):
            bad += 1
            continue
        for e in m['entries']:
            key = (e['tag'], e['ver'])
            if key in count:
                count[key] += 1
                d = am.decode(e)
                if d is None:
                    bad += 1
                elif e['tag'] == 'ANIMATED_PROP':
                    props.add(d[2].rsplit('/', 1)[-1])
    ok = bad == 0 and count[('FIRE_POS', 10)] > 200 and count[('ANIMATED_PROP', 12)] > 0 and count[('WEAPON_ON', 15)] > 0
    say(ok, '8 missile tags read at their size', ', '.join(f'{t} v{v}: {n}' for (t, v), n in count.items())
        + f'; {bad} bad; prop models e.g. {", ".join(sorted(props)[:3])}')


def _fire_case(s, ca, ca_meta_ext, ours, slot=1889):
    """CA clip `ca`'s timing files retimed onto CA clip `ours`, released at ours' own FIRE_POS time."""
    tpl = {'anim': s.find(ca + '.anim'), 'meta': s.find(ca + ca_meta_ext), 'snd': s.find(ca + '.snd.meta'),
           'skeleton': 'humanoid01'}
    tpl = {k: v for k, v in tpl.items() if v}
    own_meta = s.find(ours + '.anm.meta') or s.find(ours + '.meta')
    data = s.read(s.find(ours + '.anim'))
    truth = am.fire(am.read(s.read(own_meta)))
    info = {'release': truth[0], 'release_how': 'marked', 'role': 'fire'}
    log = {}
    _fields, out = ua._timing(s, 'test', tpl, slot, 'animations/battle/humanoid01/test', 'mine', data, info, log)
    return tpl, data, truth, out, log


def bow_fire(s):
    lines, ok = [], True
    for ca, ext, ours in (('hu1_archer_bow_aim_fire_stand_01', '.meta', 'hu1_hippo_bow_moving_fire_fwd_01'),
                          ('hu1_hippo_bow_moving_fire_fwd_01', '.anm.meta', 'hu1_archer_bow_aim_fire_stand_01')):
        tpl, data, truth, out, log = _fire_case(s, ca, ext, ours)
        before = am.read(s.read(tpl['meta']))
        meta_b = next(v for k, v in out.items() if k.endswith(ext))
        m = am.read(meta_b)
        same = am.write(m) == meta_b
        ca_len, our_len = clip_len(s, tpl['anim']), ua.anim_head(data)[2]
        ca_t = am.fire(before)[0]
        f = am.warp([(ca_t, truth[0])], ca_len, our_len)
        t, pos = am.fire(m)
        off_cm = 100 * math.dist(pos, truth[1])
        won = [am.times(e)[1] for e in m['entries'] if e['tag'] == 'WEAPON_ON' and am.times(e)[0] < t]
        mapped = all(abs(a - b) < 1e-4 for e0, e1 in zip(before['entries'], m['entries'])
                     for a, b in zip(am.times(e1) or (), (am.times(e0) if am.times(e0) == (0.0, 0.0) else
                                                          tuple(f(x) for x in am.times(e0))) if am.times(e0) else ()))
        keys = [(am.key_times(e0), am.key_times(e1), am.times(e0)) for e0, e1 in zip(before['entries'], m['entries'])
                if am.key_times(e0)]
        keys_ok = all(abs(b - (f(t0[0] + a) - f(t0[0]))) < 1e-4 or (t0 == (0.0, 0.0) and abs(a) < 1e-6)
                      for k0, k1, t0 in keys for a, b in zip(k0, k1) if not (t0 == (0.0, 0.0) and a == 0))
        snd = next((v for k, v in out.items() if k.endswith('.snd.meta')), None)
        snd_ok = True
        if snd and tpl.get('snd'):
            s0, s1 = am.read(s.read(tpl['snd'])), am.read(snd)
            snd_ok = all(abs(am.times(b)[0] - (am.times(a)[0] if am.times(a) == (0.0, 0.0) else f(am.times(a)[0]))) < 1e-4
                         for a, b in zip(s0['entries'], s1['entries']) if am.times(a))
        good = (abs(t - truth[0]) < 1e-4 and won and abs(won[0] - t) <= 0.05 and mapped and keys_ok and snd_ok
                and off_cm < 15 and same and any('bow hand' in n for n in log.get('notes', [])))
        ok = ok and good
        lines.append(f'{ca} onto {ours}: FIRE_POS {ca_t:.3f} -> {t:.3f} s (release {truth[0]:.3f}), arrow hidden at '
                     f'{won[0] if won else None:.3f} s, {off_cm:.1f} cm from CA\'s own point; times mapped {mapped}, '
                     f'{sum(len(k[0]) for k in keys)} dock keys {keys_ok}, sounds {snd_ok}, identical {same}')
    say(ok, '9 bow fire clip retimed on the release', '; '.join(lines))


def sling_javelin(s):
    lines, ok = [], True
    for ca, ours, kind, limit in (('hu1_switch_swsl_fire_to_sling_01', 'hu1_switch_swsl_fire_to_sling_02', 'sling', 1.0),
                                  ('hu1_switch_swsl_fire_to_sling_02', 'hu1_switch_swsl_fire_to_sling_01', 'sling', 1.0),
                                  ('hu1_2hax_throw_torch_01', 'hu1_2hsp_throw_torch_01', 'javelin', 15.0),
                                  ('sws_javelin_throw_moving_fwd_001', 'sws_javelin_throw_001', 'javelin', None)):
        tpl, data, truth, out, log = _fire_case(s, ca, '.anm.meta', ours)
        m = am.read(next(v for k, v in out.items() if k.endswith('.anm.meta')))
        t, pos = am.fire(m)
        cm = 100 * math.dist(pos, truth[1])
        # the throwing hand keeps CA's distance to the launch point (CA's own javelin clips: 0.3 to 1.4 m)
        ca_clip, our_clip = um.Clip(s.read(tpl['anim'])), um.Clip(data)
        ca_t, ca_p = am.fire(am.read(s.read(tpl['meta'])))
        hand = um.LAUNCH_HAND.get(kind)
        kept = True if not hand else abs(math.dist(pos, our_clip.at(hand, t)[0]) - math.dist(ca_p, ca_clip.at(hand, ca_t)[0])) < 1e-3
        good = abs(t - truth[0]) < 1e-4 and (limit is None or cm < limit) and kept
        ok = ok and good
        lines.append(f'{kind} {ca} onto {ours}: at {t:.3f} s, {cm:.1f} cm from CA\'s own point'
                     + (' (CA puts these two 63 cm apart in height: no rule predicts that; hand distance kept '
                        f'{kept})' if limit is None else ''))
    # no release: an even stretch and a note
    tpl = {'anim': s.find('sws_javelin_throw_001.anim'), 'meta': s.find('sws_javelin_throw_001.anm.meta'),
           'skeleton': 'humanoid01'}
    data = s.read(s.find('hu1_2hsp_moving_throw_stick_01.anim'))
    log = {}
    _f, out = ua._timing(s, 'test', tpl, 1889, 'animations/battle/humanoid01/test', 'mine', data, {'role': 'fire'}, log)
    t = am.fire(am.read(next(iter(out.values()))))[0]
    want = 0.58 * ua.anim_head(data)[2] / clip_len(s, tpl['anim'])
    note = any('Mark Release Here' in n for n in log.get('notes', []))
    ok = ok and abs(t - want) < 1e-3 and note
    lines.append(f'no release: shot stretched to {t:.3f} s (even: {want:.3f}), note given {note}')
    say(ok, '10 sling and javelin fire clips; no release', '; '.join(lines))


def shooting_actions(s, where):
    path = os.path.join(where, *ua.TABLES.split('/')) if not s.zip else ''
    if not path or not os.path.isfile(path):
        return print('[INFO] 11 shooting actions: no animation_tables.animpack beside the samples, not tested')
    t = ua.Tables(_Pack(path))
    lines, ok = [], True
    clips = [{'file': 'f.anim', 'name': 'my_fire', 'role': 'fire'}, {'file': 'a.anim', 'name': 'my_aim', 'role': 'aim'}]
    for key in ('hu1_basic_sword_and_longbow', 'hu1_basic_sword_and_sling', 'hu1_basic_sword_and_shield_javelin'):
        acts = {a['slot']: a for a in t.actions(key)}
        shoot = sorted(sl for sl, a in acts.items() if a['category'] == 'shoot')
        want = {1880, 1883, 1886, 1889, 1801, 1802, 1803, 1804, 1807, 1808}
        slots, fill = ua.autofill(t, key, clips)
        into = {int(k): v['own'] for k, v in slots.items()}
        good = (want <= set(shoot) and not any(acts[x]['category'] in ('stand', 'idle') for x in want)
                and into.get(1889) == ['f.anim'] and into.get(1880) == ['a.anim'] and set(into) <= {1880, 1889})
        ok = ok and good
        lines.append(f"{key}: Shooting {shoot} ({', '.join(acts[x]['label'] for x in (1880, 1883, 1889, 1803))}); "
                     f"Use my clips: {sorted(into)}")
    slots, fill = ua.autofill(t, 'hu1_basic_sword_and_shield', clips)
    left_out = not slots and any('no aim or fire' in x for x in fill)
    say(ok and left_out, '11 Shooting actions and Use my clips', '; '.join(lines) + f'; a sword unit: {fill}')


# ---- D6 round 3 (separate AI, missile2): the missile presets' CA tables, and the fire / aim clip warnings

def _presets():
    import importlib.util
    path = os.path.join(HERE, '..', 'blender_addon', 'tw_unit_bridge', 'core', 'presets.py')
    spec = importlib.util.spec_from_file_location('tw_presets', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def missile_presets(s, where):
    path = os.path.join(where, *ua.TABLES.split('/')) if not s.zip else ''
    if not path or not os.path.isfile(path):
        return print('[INFO] 12 missile presets: no animation_tables.animpack beside the samples, not tested')
    pr, t = _presets(), ua.Tables(_Pack(path))
    lines, ok = [], True
    for key, folder in pr.MISSILE_SOURCES.items():
        p = pr.PRESETS[key]
        for c in [p['copy_from']] + p['alternatives']:
            rows = t.frg(c['table'])['rows']
            fire = [r['anim'].replace('\\', '/').lower() for r in rows if r['slot'] == 1889]
            aim = [r['anim'].replace('\\', '/').lower() for r in rows if r['slot'] == 1880]
            good = bool(fire and aim) and all(f'/humanoid01/{folder}/' in a for a in fire + aim)
            ok = ok and good
            lines.append(f"{key} {c['table']}: fire {len(fire)}, aim {len(aim)} from {folder}/{'' if good else ' NO'}")
        fits, _why = pr.guess_from_names([f'standing {w} clip.fbx' for w in ('arrow',)])
        ok = ok and pr.guess_from_names(['Sling Shot.fbx'])[0] == ['SLING'] and fits == ['BOW']
        ok = ok and any(it['role'] == 'fire' and it['needed'] for it in p['shopping'])
    say(ok, '12 missile presets copy CA units whose tables shoot from the right folder', '; '.join(lines))


def missile_checks(s):
    base = {'name': 'my_fire', 'role': 'fire'}
    loop = dict(base, checks={'missile': {'loop': {'gap_cm': 9.6, 'hand': 'hand_right', 'off': True},
                                          'shot': {'deg': 4.0, 'off': False, 'kind': 'bow'}}})
    side = dict(base, checks={'missile': {'loop': {'gap_cm': 0.4, 'hand': 'hand_left', 'off': False},
                                          'shot': {'deg': -64.0, 'off': True, 'kind': 'bow'}}})
    turned = dict(side, turned_deg=64.0)
    throw = dict(base, checks={'missile': {'shot': {'deg': 50.0, 'off': True, 'kind': 'javelin'}}})
    w = {n: um.check_warnings(i, 'my_fire', 'fire') for n, i in
         (('loop', loop), ('side', side), ('turned', turned), ('throw', throw), ('none', base))}
    ok = ([k for k, _t in w['loop']] == ['loop'] and '10 cm' in w['loop'][0][1]
          and [k for k, _t in w['side']] == ['shot'] and 'to the left' in w['side'][0][1] and 'Face the Shot Forward' in w['side'][0][1]
          and w['turned'] == [] and 'to the right' in w['throw'][0][1] and 'turn the soldier' in w['throw'][0][1].lower()
          and w['none'] == [])
    import unit_checks
    hooked = 'unit_missile.check_warnings' in open(unit_checks.__file__, encoding='utf-8').read()
    say(ok and hooked, '13 fire / aim clip warnings (loop, shot line)', ' | '.join(t for v in w.values() for _k, t in v))


class _PropAlias:
    """Samples, plus CA's sling prop clip (not among the samples) answered with another sling clip of CA's."""

    def __init__(self, s, alias):
        self.s, self.alias = s, alias

    def exists(self, path):
        return self.s.exists(path) or path.replace('\\', '/').lower().endswith('/sling/sling/hu1_swsl_fire_to_sling_01.anim')

    def read(self, path):
        return self.s.read(path if self.s.exists(path) else self.alias)

    def find(self, name):
        return self.s.find(name)


def prop_warp(s):
    """D6 P2 (separate AI, missile2): the sling's own clip (ANIMATED_PROP) fitted to your release."""
    alias = s.find('hu1_swsl_sling_to_stand_01.anim')
    if not alias or not s.find('hu1_switch_swsl_fire_to_sling_01.anim'):
        return print('[INFO] 14 prop clip warp: CA sling clips not among the samples, not tested')
    f = _PropAlias(s, alias)
    tpl, data, truth, out, log = _fire_case(f, 'hu1_switch_swsl_fire_to_sling_01', '.anm.meta', 'hu1_switch_swsl_fire_to_sling_02')
    m = am.read(next(v for k, v in out.items() if k.endswith('.anm.meta')))
    props = [am.decode(e)[um.PROP_ANIM_FIELD] for e in m['entries'] if e['tag'] == um.PROP_TAG]
    ca_t = am.fire(am.read(s.read(tpl['meta'])))[0]
    ours = truth[0]
    new = out.get(props[0]) if props else None
    src = tw_anim.read(s.read(alias))
    ok, detail = bool(new), f'prop entries {props}'
    if new:
        w = tw_anim.read(new)
        fs, fw = list(tw_anim.frames(src)), list(tw_anim.frames(w))
        our_len = ua.anim_head(data)[2]

        def at(fr, fps, t):
            x = min(t * fps, len(fr) - 1)
            i = min(int(x), len(fr) - 2)
            u = x - i
            return [tuple(a + (b - a) * u for a, b in zip(fr[i][k][0], fr[i + 1][k][0])) for k in range(len(fr[0]))
                    if src['bones'][k][1] >= 0]   # round 5 (missile3): the top-level bones follow your hand (test 17)
        err = max(math.dist(a, b) for a, b in zip(at(fs, src['fps'], ca_t), at(fw, w['fps'], ours))) * 1000
        end = max(math.dist(a, b) for a, b in zip(at(fs, src['fps'], src['duration']), at(fw, w['fps'], w['duration']))) * 1000
        noted = any('fitted to your release' in n for n in log.get('notes', []))
        ok = (props[0].startswith('animations/battle/humanoid01/test/mine_slot1889_prop') and abs(w['duration'] - our_len) < 0.051
              and err < 5.0 and noted and w['skeleton'] == src['skeleton'])
        detail = (f"ANIMATED_PROP -> {props[0]}; {src['duration']:.2f} s -> {w['duration']:.2f} s (your clip "
                  f"{our_len:.2f} s); CA's release {ca_t:.3f} s shows at yours {ours:.3f} s within {err:.2f} mm, last frame "
                  f"{end:.2f} mm; note given {noted}")
    # without the prop clip in the files: CA's kept, with a note
    _t, _d, _tr, out2, log2 = _fire_case(s, 'hu1_switch_swsl_fire_to_sling_01', '.anm.meta', 'hu1_switch_swsl_fire_to_sling_02')
    m2 = am.read(next(v for k, v in out2.items() if k.endswith('.anm.meta')))
    kept = [am.decode(e)[um.PROP_ANIM_FIELD] for e in m2['entries'] if e['tag'] == um.PROP_TAG]
    ok = ok and kept and kept[0].endswith('hu1_swsl_fire_to_sling_01.anim') and any('keeps CA' in n for n in log2.get('notes', []))
    say(ok, '14 the sling\'s own clip fitted to your release (D6 P2)', detail + f'; not in the files: kept {kept}')


# ---- D6 round 5 (separate AI, missile3): fire while moving, the shooting-stance transitions, sling cords at your hand

def _core_missile():
    """The add-on's core/missile.py on its own (it imports nothing from Blender at module level)."""
    import importlib.util
    path = os.path.join(HERE, '..', 'blender_addon', 'tw_unit_bridge', 'core', 'missile.py')
    spec = importlib.util.spec_from_file_location('tw_core_missile', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _walking(data, mps):
    """The clip with its root walking forward (+z) at mps."""
    a = tw_anim.read(data)
    bind = um._bind()
    out = []
    for k, f in enumerate(tw_anim.frames(a, [(tuple(bind[n][0]), tuple(bind[n][1])) if n in bind else
                                             ((0, 0, 0), (0, 0, 0, 1)) for n, _p in a['bones']])):
        f = dict(f)
        t, q = f[0]
        f[0] = ((t[0], t[1], t[2] + mps * k / a['fps']), q)
        out.append(f)
    return ua._write_anim(a['skeleton'], a['bones'], out, a['fps'])


def moving_fire(s):
    import tempfile
    ca, ours = 'hu1_hippo_bow_moving_fire_fwd_01', 'hu1_archer_bow_aim_fire_stand_01'
    tpl = {'anim': s.find(ca + '.anim'), 'meta': s.find(ca + '.anm.meta'), 'snd': s.find(ca + '.snd.meta'),
           'skeleton': 'humanoid01', 'weapon_bone': 0, 'slot': 1898}
    truth = am.fire(am.read(s.read(s.find(ours + '.meta'))))
    data = _walking(s.read(s.find(ours + '.anim')), 1.2)
    info = {'role': 'moving fire', 'release': truth[0], 'release_how': 'marked'}
    log = {}
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, 'mine_walk.anim'), 'wb') as fh:
            fh.write(data)
        rows, out = ua._own_rows('test', d, ['mine_walk.anim'], tpl, 1898, files=s, infos={'mine_walk.anim': info}, log=log)
    anim = rows[0]['anim']
    fr = list(tw_anim.frames(tw_anim.read(out[anim])))
    held = max(math.dist(fr[0][0][0], f[0][0]) for f in fr)
    meta = am.read(next(v for k, v in out.items() if k.endswith('.anm.meta')))
    t, pos = am.fire(meta)
    cm = 100 * math.dist(pos, truth[1])
    noted = any('held in place' in n for n in log.get('notes', []))
    ok = anim.endswith('mine_walk_slot1898.anim') and held < 1e-5 and abs(t - truth[0]) < 1e-4 and cm < 15 and noted
    # the add-on's roles (core/missile.py): a fire clip walking forward fires while moving; names
    m = _core_missile()
    roles = {'walk fwd': m.travel_role('fire', {'speed': 1.2, 'direction': 'forward'}),
             'walk back': m.travel_role('fire', {'speed': 1.2, 'direction': 'backward'}),
             'still': m.travel_role('fire', {'speed': 0.0, 'direction': 'still'}),
             'aim walking': m.travel_role('aim', {'speed': 1.2, 'direction': 'forward'}),
             'named': m.travel_role(m.MOVING_FIRE, {'speed': 0.0, 'direction': 'still'})}

    def named(n):
        return next((r for r, words in m.NAME_ROLES if any(w in n.lower() for w in words)), '')
    names = {n: named(n) for n in ('standing_aim_start', 'Standing Aim End', 'bow_moving_fire', 'aim_to_idle',
                                   'stand_to_shoot_stand', 'shoot_stand_to_combat_idle', 'standing_aim_recoil')}
    ok = ok and roles == {'walk fwd': 'moving fire', 'walk back': '', 'still': 'fire', 'aim walking': '',
                          'named': 'moving fire'} and list(names.values()) == [
        'aim start', 'aim end', 'moving fire', 'aim end', 'aim start', 'aim end', '']
    say(ok, '15 fire while moving: held in place, fitted to the release', f'{anim}: root moves {held * 100:.2f} cm (was '
        f'1.2 m/s), FIRE_POS {t:.3f} s (release {truth[0]:.3f}), {cm:.1f} cm from CA\'s own point, note {noted}; '
        f'roles {roles}; names {names}')


def stance_actions(s, where):
    path = os.path.join(where, *ua.TABLES.split('/')) if not s.zip else ''
    if not path or not os.path.isfile(path):
        return print('[INFO] 16 moving fire and stance transitions: no animation_tables.animpack beside the samples, not tested')
    t = ua.Tables(_Pack(path))
    clips = [{'file': 'f.anim', 'name': 'my_fire', 'role': 'fire'}, {'file': 'm.anim', 'name': 'my_walk_fire', 'role': 'moving fire'},
             {'file': 's.anim', 'name': 'my_aim_start', 'role': 'aim start'}, {'file': 'e.anim', 'name': 'my_aim_end', 'role': 'aim end'}]
    lines, ok = [], True
    for key in ('hu1_basic_sword_and_longbow', 'hu1_basic_sword_and_sling', 'hu1_basic_sword_and_shield_javelin'):
        acts = {a['slot']: a for a in t.actions(key)}
        slots, fill = ua.autofill(t, key, clips)
        into = {}
        for k, v in slots.items():
            for f in v['own']:
                into.setdefault(f, []).append(int(k))
        want_m = [1898] if 1898 in acts else []
        good = (sorted(into.get('m.anim', [])) == want_m and sorted(into.get('s.anim', [])) == [1801, 1804, 1808]
                and sorted(into.get('e.anim', [])) == [1802, 1803, 1807] and into.get('f.anim') == [1889]
                and all(acts[x]['category'] == 'shoot' for x in (1801, 1802, 1803, 1804, 1807, 1808)))
        ok = ok and good
        lines.append(f"{key}: moving fire {into.get('m.anim')}, aim start {sorted(into.get('s.anim', []))} "
                     f"({', '.join(acts[x]['label'] for x in (1801, 1804, 1808))}), aim end {sorted(into.get('e.anim', []))}")
    slots, fill = ua.autofill(t, 'hu1_basic_sword_and_shield', [clips[2]])
    ok = ok and not slots and any('no aim or fire' in x for x in fill)
    say(ok, '16 Use my clips: fire while moving and the shooting-stance transitions', '; '.join(lines))


def sling_follow(s):
    alias = s.find('hu1_swsl_sling_to_stand_01.anim')
    if not alias or not s.find('hu1_switch_swsl_fire_to_sling_01.anim'):
        return print('[INFO] 17 sling cords follow the hand: CA sling clips not among the samples, not tested')
    f = _PropAlias(s, alias)
    tpl, data, truth, out, log = _fire_case(f, 'hu1_switch_swsl_fire_to_sling_01', '.anm.meta', 'hu1_switch_swsl_fire_to_sling_02')
    m = am.read(next(v for k, v in out.items() if k.endswith('.anm.meta')))
    new = next(out[am.decode(e)[um.PROP_ANIM_FIELD]] for e in m['entries'] if e['tag'] == um.PROP_TAG)
    ca_len, our_len = clip_len(s, tpl['anim']), ua.anim_head(data)[2]
    ca_t = am.fire(am.read(s.read(tpl['meta'])))[0]
    fmap = am.warp([(ca_t, truth[0])], ca_len, our_len)
    ca_clip, our_clip = um.Clip(s.read(tpl['anim'])), um.Clip(data)
    src, w = tw_anim.read(s.read(alias)), tw_anim.read(new)
    fs, fw = list(tw_anim.frames(src)), list(tw_anim.frames(w))

    def at(fr, fps, t):
        x = min(t * fps, len(fr) - 1)
        i = min(int(x), len(fr) - 2)
        u = x - i
        return tuple(a + (b - a) * u for a, b in zip(fr[i][0][0], fr[i + 1][0][0]))
    err, moved = 0.0, 0.0
    for k in range(len(fw)):
        t = k / w['fps']
        u = um._inverse(fmap, t, ca_len)
        ours = tuple(p - h for p, h in zip(fw[k][0][0], um._in_root(our_clip, 'hand_right', t)))
        cas = tuple(p - h for p, h in zip(at(fs, src['fps'], u), um._in_root(ca_clip, 'hand_right', u)))
        err = max(err, math.dist(ours, cas))
        moved = max(moved, math.dist(fw[k][0][0], at(fs, src['fps'], u)))
    noted = any('moved to your hand' in n for n in log.get('notes', []))
    ok = err < 1e-3 and moved > 0.01 and noted
    say(ok, '17 the sling cords follow your hand', f'prop root keeps CA\'s offset from the right hand within '
        f'{err * 1000:.2f} mm over {len(fw)} frames (moved up to {moved * 100:.1f} cm from CA\'s place); note given {noted}')


def main():
    where = sys.argv[1] if len(sys.argv) > 1 else next(
        (p for p in ('/home/claude/ca_samples', os.path.join(HERE, 'out', 'anim_samples.zip')) if os.path.exists(p)), '')
    if not where:
        print('Give the samples folder or zip (Extract animation samples.bat writes out/anim_samples.zip).')
        return 2
    s = Samples(where)
    print(f'{len(s.names)} sample files in {where}')
    for test in (round_trip, two_blows, extra_blow, pairing_and_keys, jumping, tables,
                 missile_tags, bow_fire, sling_javelin, shooting_actions,   # D6 (separate AI): these four
                 missile_presets, missile_checks, prop_warp,   # D6 round 3 (separate AI, missile2)
                 moving_fire, stance_actions, sling_follow):   # D6 round 5 (separate AI, missile3)
        try:
            test(s, where) if test in (tables, shooting_actions, missile_presets, stance_actions) else test(s)
        except Exception as exc:   # a crash is a failure of that test, the others still run
            say(False, test.__name__, f'crashed: {type(exc).__name__}: {exc}')
    print('all passed' if not FAILS else f'{len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
