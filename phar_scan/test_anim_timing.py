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


def main():
    where = sys.argv[1] if len(sys.argv) > 1 else next(
        (p for p in ('/home/claude/ca_samples', os.path.join(HERE, 'out', 'anim_samples.zip')) if os.path.exists(p)), '')
    if not where:
        print('Give the samples folder or zip (Extract animation samples.bat writes out/anim_samples.zip).')
        return 2
    s = Samples(where)
    print(f'{len(s.names)} sample files in {where}')
    for test in (round_trip, two_blows, extra_blow, pairing_and_keys, jumping, tables):
        try:
            test(s, where) if test is tables else test(s)
        except Exception as exc:   # a crash is a failure of that test, the others still run
            say(False, test.__name__, f'crashed: {type(exc).__name__}: {exc}')
    print('all passed' if not FAILS else f'{len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
