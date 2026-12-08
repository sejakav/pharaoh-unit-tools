"""Cavalry (roadmap D10 P2): horsemen wearing the user's model (P2a), and riders with the user's own clips (P2b).

Written 8 Dec 2026 by a separate AI (Claude, builder "cavalry"), not by this toolkit's author. Design:
docs/designs/cavalry.md. Untested in game.

P2a. On a copied horseman unit (land_units.mount set, no engine) the rider is the unit's own unit_variants look, so
unit_art.build already dresses him; unit_chariot.apply no longer refuses it and calls look_notes() here. The horse
(mounts: look, table hr1_warhorse, clips) stays CA's.

P2b. CA's rider clips are "synchronized" with the horse (measured on CA's 7 horse01 rider clips): the animroot starts
0.53-0.59 m ahead and carries the horse's whole path (walk 1.3 m/s ... gallop 9.6 m/s), the hips (bone "root") sit
over it 1.49-1.72 m up, and the legs hold the stirrups. A rider slot's clip is paired with a horse clip of the same
length (walk 2001 with the horse's 42, gallop 2008 with 54, charge 2015 with 128 ...). So seat() turns one of the
user's clips into a rider clip for the slot it replaces: CA's length, CA's animroot on every frame, CA's hips, legs and
kilt; the user's upper body (stretched to CA's length, keeping its lean against the hips) and the user's weapon bones
re-attached to the hand that held them. unit_anim._own_rows calls it for slots of a mounted table whose CA clip sits.
"""
import math
import re

import numpy as np

import tw_anim
import unit_horsearcher   # round 8 (separate AI "horsearcher"): riders that shoot

SIT_HIPS_M = 1.2          # a clip whose hips are this high above its animroot sits on a mount (CA's: 1.49-1.72 m)
SEAT_BONES = ('animroot', 'root', 'upperleg_left', 'upperleg_right', 'lowerleg_left', 'lowerleg_right', 'foot_left',
              'foot_right', 'toe_left_0', 'toe_right_0', 'skirt_back_0', 'skirt_back_1', 'skirt_back_2',
              'skirt_front_left_0', 'skirt_front_left_1', 'skirt_front_right_0', 'skirt_front_right_1')
PROP_ANCHORS = ('hand_right', 'hand_left', 'lowerarm_left', 'lowerarm_right', 'spine_2', 'root')
STRETCH_NOTE = 0.25       # say so when a clip plays more than 25% faster or slower to fit the horse
SEATED = set()            # game paths of the clips seated this run (unit_checks skips the foot-sliding checks for them)

# CA's rider slots (rider table, e.g. hu1_centa_hr1_warhorse_lance_sword_shield) and the horse's paired slot
# (hr1_warhorse), from the D10 measurements: (plain words, horse slot, horse action)
RIDER_SLOTS = {1: ('stand', 1, 'stand'), 1996: ('stand', 1, 'stand'), 1998: ('stand', 1, 'stand'),
               2001: ('walk', 42, 'walk'), 2002: ('trot', 43, 'trot'), 2007: ('canter', 53, 'canter'),
               2008: ('gallop', 54, 'gallop'), 2015: ('charge', 128, 'charge gallop'),
               2112: ('combat idle', 482, 'combat idle'), 2113: ('combat idle', 483, 'combat idle'),
               2114: ('combat idle', 484, 'combat idle'), 2115: ('combat idle', 485, 'combat idle'),
               2116: ('combat idle', 486, 'combat idle'),
               2127: ('attack', 505, 'attack'), 2128: ('attack', 506, 'attack'), 2129: ('attack', 507, 'attack'),
               2130: ('attack', 508, 'attack'), 2131: ('attack', 509, 'attack'),
               2147: ('moving attack', None, ''), 2152: ('jumping attack', 530, 'jumping attack'),
               2180: ('stand idle', 32, 'idle'), 2181: ('stand idle', 33, 'idle'), 2182: ('stand idle', 34, 'idle'),
               2183: ('stand idle', 35, 'idle'), 2184: ('stand idle', 36, 'idle'),
               2190: ('stand death', 230, 'death'), 2191: ('stand death', 231, 'death'),
               2192: ('stand death', 232, 'death'), 2193: ('stand death', 233, 'death'),
               2210: ('walk death', 250, 'walk death'), 2211: ('walk death', 251, 'walk death'),
               2215: ('canter death', 255, 'canter death'), 2216: ('canter death', 256, 'canter death'),
               2220: ('gallop death', 260, 'gallop death'), 2221: ('gallop death', 261, 'gallop death')}
# "Use my clips" on a horseman unit: the user's roles to rider slots (deaths stay CA's: he falls off with the horse)
AUTOFILL = (('stand', 'Standing (in the saddle)', (1, 1996, 1998, 2180, 2181, 2182, 2183, 2184)),
            ('walk', 'Walking (horse walks and trots)', (2001, 2002)),
            ('run', 'Running (horse canters and gallops)', (2007, 2008)),
            ('charge', 'Charging', (2015,)),
            ('attack', 'Attacking from the saddle', (2127, 2128, 2129, 2130, 2131)),
            ('jump attack', 'Charge attack (the horse leaps)', (2152,)))


# ---- round 8 (separate AI, builder "beasts"; docs/designs/beasts.md): riders on camels
# CA's camel riders (hu1_warcamel_spear_and_shield / _spear_and_bow, humanoid01s, mount camel01_warcamel) use the
# horse's rider slots with hu1s_camel_rider_* clips: 1, 1996, 1998 stand, 2001 walk, 2002 trot, 2007 canter, 2008
# gallop, 2015 charge, 2016-2023 steps and turns, 2112-2116 combat idles, 2127-2134 attacks, 2137-2140 defends,
# 2180-2184 idles, 2190-2220 deaths (the bow table adds 2273-2320 and its fire slots). No jumping attack (2152).
# Their seat (CA's two camel rider clips in ca_samples): hips 2.15-2.16 m above the animroot (a horse's 1.66 m), 0.13 m
# further back, the feet only 0.26-0.30 m below the hips (knees folded up). seat() takes the animroot, hips and legs of
# the CA clip each slot replaces, so a camel rider clip is seated at the camel's height without anything new; only the
# words change (the camel's walk, not the horse's).
MOUNT_SEAT_FOLDERS = ('horse01', 'camel01', 'oxen01')   # a rider look's far-away stand-in on a mount's model folder


def beast(text):
    """'camel' if a clip, table or mount name is a camel's, else 'horse'."""
    return 'camel' if 'camel' in str(text or '').lower() else 'horse'


# ---------------------------------------------------------------- P2a: the rider wears the model

def look_notes(gdb, u, rows, src_land, log):
    """Build notes for a horseman unit whose rider wears the model of section 7 (after unit_art.build)."""
    key = u['key']
    mt = next((r for r in _rows(gdb, 'mounts') if r.get('key') == src_land.get('mount')), None)
    horse = src_land.get('mount') + (f" ({mt.get('animation')} animations, look {mt.get('variant')})" if mt else '')
    notes = log.setdefault('notes', [])
    b = beast(f"{src_land.get('mount')} {(mt or {}).get('animation')} {src_land.get('man_animation')}")   # round 8 (beasts)
    notes.append(f"{'Camel riders' if b == 'camel' else 'Horsemen'}: the rider wears your model; the {b} stays CA's "
                 f"{horse}. The rider keeps CA's {src_land.get('man_animation')} animations, which sit him in the saddle")
    src_v = _variant_of(gdb, u.get('clone_from'))
    own_v = next((r for r in rows.get('variants', []) if r.get('variant_name') == key), None)
    was = (src_v or {}).get('low_poly_filename') or ''
    if own_v is not None and any(f in was.lower() for f in MOUNT_SEAT_FOLDERS):   # round 8 (beasts): camels too
        now = own_v.get('low_poly_filename') or ''
        notes.append(f"Far away (past 500 m) CA's rider look names a {beast(was)} stand-in (" + was + "); "
                     + (f"yours now names your rider's stand-in ({now}), as Troy's horsemen name a man's"
                        if now and now != was else "yours names none, so the rider keeps his own model until the "
                        "picture card"))


def describe_rider(files, rider, variant_row):
    """Adds to the read-out of a horseman unit's rider: what his CA look wears and holds (for the page)."""
    try:
        import unit_chariot
        sl = unit_chariot._slots(files, unit_chariot.definition_path(variant_row)) if variant_row else None
    except Exception:
        sl = None
    rider.update(look_read=sl is not None, worn=sl[0] if sl else [], held=sl[1] if sl else [],
                 standin=(variant_row or {}).get('low_poly_filename', ''))
    return rider


def _rows(gdb, t):
    try:
        return gdb.table(t)['rows']
    except Exception:
        return []


def _variant_of(gdb, unit):
    mu = next((r for r in _rows(gdb, 'main_units') if r.get('unit') == unit), {})
    uv = next((r for r in _rows(gdb, 'unit_variants') if r.get('unit') == mu.get('land_unit')), None)
    return next((r for r in _rows(gdb, 'variants') if uv and r.get('variant_name') == uv.get('variant')), None)


def sits(data):
    """True if a clip sits on a mount: its hips are SIT_HIPS_M or more above its animroot on average."""
    try:
        a = tw_anim.read(data)
        names = [b[0] for b in a['bones']]
        if 'root' not in names or names[0] != 'animroot':
            return False
        i = names.index('root')
        ys = [f[i][0][1] for f in tw_anim.frames(a)]
        return bool(ys) and sum(ys) / len(ys) >= SIT_HIPS_M and a['bones'][i][1] == 0
    except Exception:
        return False


# ---------------------------------------------------------------- P2b: labels and "Use my clips" for rider tables

def label(slot, clip):
    """Plain words for a rider slot: 'rider gallop (with the horse's gallop)'; None if not a rider slot."""
    if slot in unit_horsearcher.LABELS:   # round 8 (separate AI "horsearcher"): the rider's shooting actions
        return unit_horsearcher.LABELS[slot]
    if slot in RIDER_SLOTS:
        words, _hs, horse = RIDER_SLOTS[slot]
        return f"rider {words}" + (f" (with the {beast(clip)}'s {horse})" if horse else '')   # round 8: camels
    if '_rider' in clip.lower():
        words = clip.lower().split('_rider', 1)[1].split('_', 1)[-1] if '_' in clip.lower().split('_rider', 1)[1] else ''
        return 'rider ' + (' '.join(w for w in words.split('_') if w and not w.isdigit()) or 'action')
    return None


RIDER_CATEGORY = {'trot': 'walk', 'canter': 'run', 'gallop': 'run'}


def action(slot, clip, order, jump):
    """(label, category) of a rider table's action whose CA clip is a rider clip."""
    text = label(slot, clip)
    words = text.split(' (')[0]
    if 'jumping' in words:
        return text, jump
    cat = next((RIDER_CATEGORY[w] for w in RIDER_CATEGORY if w in words.split()), None)
    return text, cat or next((c for c in order if c in words), '')


def autofill(acts, clips):
    """Your clips (clips.json entries) to a rider table's actions by role: ({slot: spec}, plain lines)."""
    have = {a['slot'] for a in acts}
    by_role = {}
    for c in clips:
        if c.get('role'):
            by_role.setdefault(c['role'], []).append(c)
    slots, lines = {}, []
    b = beast(' '.join(c for a in acts for c in a.get('clips', [])[:1] if '_rider' in c.lower()))   # round 8 (beasts)
    for role, title, rider_slots in AUTOFILL:
        mine = by_role.get(role, [])
        hit = [s for s in rider_slots if s in have]
        if not mine or not hit:
            continue
        if b != 'horse':
            title = title.replace('horse', b)
        for s in hit:
            slots[str(s)] = {'own': [c['file'] for c in mine], 'mode': 'replace'}
        seated = sum(1 for c in mine if c.get('seat') == 'rider')
        lines.append(f"{title}: your {', '.join(c['name'] for c in mine)} in {len(hit)} rider action"
                     f"{'s' if len(hit) > 1 else ''}, seated on CA's clips (the {b}'s path and length)"
                     + ('' if seated == len(mine) else "; tip: export rider clips with 'Clip is for: Rider' in Blender"))
    unit_horsearcher.autofill(acts, by_role, slots, lines)   # round 8 (separate AI "horsearcher"): fire clips
    if by_role.get('death'):
        lines.append("Deaths: CA's rider deaths kept (the rider falls off with the horse)")
    return slots, lines


# ---------------------------------------------------------------- P2b: seating a clip on CA's rider clip

def _qmul(a, b):
    ax, ay, az, aw = np.moveaxis(a, -1, 0)
    bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def _qinv(q):
    return q * np.array([-1.0, -1.0, -1.0, 1.0])


def _qrot(q, v):
    u, w = q[..., :3], q[..., 3:]
    t = 2 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def _norm(q):
    return q / np.maximum(np.linalg.norm(q, axis=-1, keepdims=True), 1e-12)


def mean_rotation(Q):
    """The average of a rotation track (signs aligned to the first frame), normalised."""
    q = np.where((Q * Q[0]).sum(-1, keepdims=True) < 0, -Q, Q).mean(0)
    return q / max(np.linalg.norm(q), 1e-12)


_BIND = None


def _bind(bones):
    """humanoid01's bind pose per bone of a clip (CA's clips leave many translations out: the spine, arms, kilt)."""
    global _BIND
    if _BIND is None:
        import json
        import os
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'humanoid01_bind.json'), encoding='utf-8') as fh:
            _BIND = json.load(fh)['bind']
    return [tuple(map(tuple, _BIND.get(n, ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))))) for n, _p in bones]


def _tracks(data):
    """(anim, bone names, parents, T (F, B, 3), Q (F, B, 4)); bones a clip leaves out stay at the bind pose."""
    a = tw_anim.read(data)
    fr = list(tw_anim.frames(a, _bind(a['bones'])))
    nb = len(a['bones'])
    T = np.array([[f[i][0] for i in range(nb)] for f in fr], float)
    Q = _norm(np.array([[f[i][1] for i in range(nb)] for f in fr], float))
    return a, [b[0] for b in a['bones']], [b[1] for b in a['bones']], T, Q


def _resample(T, Q, n):
    """Tracks stretched (or squeezed) to n frames, linear in time (a loop stays a loop)."""
    m = len(T)
    if m == n:
        return T.copy(), Q.copy()
    x = np.linspace(0, m - 1, n) if n > 1 else np.zeros(1)
    i = np.minimum(x.astype(int), max(m - 2, 0))
    t = (x - i)[:, None, None]
    j = np.minimum(i + 1, m - 1)
    T2 = T[i] + (T[j] - T[i]) * t
    qa, qb = Q[i], Q[j]
    qb = np.where((qa * qb).sum(-1, keepdims=True) < 0, -qb, qb)
    return T2, _norm(qa + (qb - qa) * t)


def _below_animroot(names, parents, T, Q, bone):
    """(F, 3), (F, 4): a bone's transform relative to the animroot (everything under it, the animroot left out)."""
    chain = []
    i = names.index(bone)
    while i > 0:
        chain.append(i)
        i = parents[i]
    F = len(T)
    P, R = np.zeros((F, 3)), np.tile(np.array([0.0, 0.0, 0.0, 1.0]), (F, 1))
    for i in reversed(chain):
        P, R = P + _qrot(R, T[:, i]), _qmul(R, Q[:, i])
    return P, R


def seat(data, ca_data, weapon=None):
    """Your clip seated on CA's rider clip. Returns (.anim bytes, report): CA's length, animroot, hips, legs and kilt;
    your upper body stretched to CA's length; your weapon bones kept where they were against the hand (or the body
    part) that held them. report: {'seconds', 'ca_seconds', 'factor' (how much faster yours plays), 'props': {...}}."""
    import unit_anim
    ua_, names, parents, T, Q = _tracks(data)
    ca, cnames, _cparents, CT, CQ = _tracks(ca_data)
    if names[0] != 'animroot' or 'root' not in names or 'root' not in cnames:
        raise ValueError('the clip has no animroot and hips (root) bones')
    n, fps = len(CT), ca['fps']
    secs = (len(T) - 1) / ua_['fps'] if len(T) > 1 else 0.0
    ca_secs = (n - 1) / fps if n > 1 else 0.0
    T, Q = _resample(T, Q, n)
    UT, UQ = T.copy(), Q.copy()        # yours, stretched: the reference for the upper body and the props
    ci = {b: i for i, b in enumerate(cnames)}
    for b in SEAT_BONES:
        if b in names and b in ci:
            T[:, names.index(b)], Q[:, names.index(b)] = CT[:, ci[b]], CQ[:, ci[b]]
    r = names.index('root')
    # the upper body keeps your clip's lean against the ground (a rider sits upright as you stand), rocking with CA's
    # hips around their average: spine_0 under CA's hips = CA_mean^-1 x your hips x your spine_0
    turn = _qmul(_qinv(np.tile(mean_rotation(Q[:, r]), (n, 1))), UQ[:, r])
    for i, p in enumerate(parents):
        if p == r and names[i] not in SEAT_BONES:
            Q[:, i] = _norm(_qmul(turn, UQ[:, i]))
            T[:, i] = _qrot(turn, UT[:, i])
    held = dict((weapon or {}).get('bones') or {})
    props = {}
    for i, b in enumerate(names):
        if not b.startswith('be_prop_') or parents[i] != 0:
            continue
        anchor = held.get(b)
        if anchor not in names:
            best = None
            for a in PROP_ANCHORS:
                if a in names:
                    P, _R = _below_animroot(names, parents, UT, UQ, a)
                    d = float(np.linalg.norm(P[0] - UT[0, i]))
                    if best is None or d < best[0]:
                        best = (d, a)
            anchor = best[1] if best else 'root'
        Pu, Ru = _below_animroot(names, parents, UT, UQ, anchor)
        Pn, Rn = _below_animroot(names, parents, T, Q, anchor)
        rel_t = _qrot(_qinv(Ru), UT[:, i] - Pu)
        rel_q = _qmul(_qinv(Ru), UQ[:, i])
        T[:, i], Q[:, i] = Pn + _qrot(Rn, rel_t), _norm(_qmul(Rn, rel_q))
        props[b] = anchor
    frames = [{i: (tuple(T[k, i]), tuple(Q[k, i])) for i in range(len(names))} for k in range(n)]
    out = unit_anim._write_anim(ua_['skeleton'], ua_['bones'], frames, fps)
    return out, {'seconds': secs, 'ca_seconds': ca_secs, 'factor': (secs / ca_secs) if ca_secs else 1.0, 'props': props}


TIME_KEYS = ('impact', 'release')
TIME_LISTS = ('impacts',)


def scaled_info(info, factor):
    """clips.json entry with its moments (blows, the release) scaled to the seated clip's length."""
    out = dict(info or {})
    if factor and factor != 1.0:
        for k in TIME_KEYS:
            if isinstance(out.get(k), (int, float)):
                out[k] = out[k] / factor
        for k in TIME_LISTS:
            if isinstance(out.get(k), list):
                out[k] = [x / factor for x in out[k]]
    return out


def seat_for_slot(files, key, name, data, template, slot, info, log):
    """unit_anim._own_rows' hook: (data, info) seated on the CA clip of a rider slot, or unchanged when that CA clip
    doesn't sit on a horse (the mount/dismount and on-foot rows of a rider table)."""
    if slot in unit_horsearcher.FIRE_SLOTS:   # round 8 (separate AI "horsearcher"): shooting from the saddle
        return unit_horsearcher.seat_fire(files, key, name, data, template, slot, info, log)
    if not files.exists(template['anim']):
        return data, info, False
    ca = files.read(template['anim'])
    if not sits(ca):
        return data, info, False
    try:
        out, rep = seat(data, ca, (info or {}).get('weapon'))
    except (ValueError, IndexError, KeyError) as exc:
        import unit_creator as uc
        raise uc.Problem(f"{key}: {name} could not be seated on {template['anim'].rsplit('/', 1)[-1]} ({exc})")
    ca_name = re.sub(r'\.anim$', '', template['anim'].replace('\\', '/').rsplit('/', 1)[-1])
    # round 6 (separate AI, builder "polish"): the slot in plain words, CA's file name in brackets
    b = beast(ca_name)   # round 8 (beasts): a camel rider is seated at the camel's height by CA's clip
    note = (f"Animations: {name[:-5] if name.endswith('.anim') else name} in the {(label(slot, ca_name) or 'rider').split(' (')[0]} "
            f"action seated on CA's clip ({ca_name}, {rep['ca_seconds']:.2f} s, the {b}'s path; your hips and legs "
            f"replaced by CA's seat)")
    f = rep['factor']
    if f and abs(f - 1) > STRETCH_NOTE:
        note += (f"; it plays {f:.1f} times faster to keep with the {b}" if f > 1 else
                 f"; it plays {1 / f:.1f} times slower to keep with the {b}")
    log.setdefault('notes', []).append(note)
    info = scaled_info(info, f)
    if info.get('role') in ('attack', 'jump attack'):   # the leap (or not) is CA's path now, so it always fits
        info['role'] = 'jump attack' if 'jumping' in ca_name.lower() else 'attack'
    return out, info, True


def is_rider_table(tables, key):
    e = getattr(tables, 'entries', {}).get((key or '').lower())
    return bool(e and e.get('mount'))
