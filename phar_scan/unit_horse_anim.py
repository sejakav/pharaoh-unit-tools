"""Horse clips of your own (roadmap D10 P3, part P1): a copied horsemen or chariot unit's horses move with the user's
clips, in a horse animation table of the unit's own.

Written 8 Dec 2026 by a separate AI (Claude, builder "horseanim"), not by this toolkit's author. Design:
docs/designs/horseanim.md (and cavalry.md for how riders and horses pair). Untested in game.

What was measured (the game's animation tables, animation_tables.animpack in ca_samples):
  * hr1_warhorse (84 rows) and hr1_warhorse_draught (47 rows, chariot horses: no trot, one attack), skeleton horse01,
    no mount of their own. Slots by CA's clip: stand 1 (and 5, 6, 8, 9, 1263, 1598, 2304 replay hr1_stand_01),
    idles 32-36, walk 42 (+1609), trot 43, canter 53 (+1614), gallop 54, charge 128 (the gallop clips), combat idles
    482-486, attacks 505-511, jumping attack 530-532, deaths 230-261. Rows 0 and 2 name the skeleton file itself.
    Alternatives come in pairs (walk 42 = hr1_walk_01 + hr1_sandstorm_walk_01).
  * A rider table (hu1_centa_hr1_warhorse_*) names its horse's table in the .bin's mount column (hr1_warhorse); its
    rider slots pair with the horse's (unit_rider.RIDER_SLOTS: walk 2001 with 42, gallop 2008 with 54 ...), clip for
    clip, frame for frame: CA's rider clip carries the horse's path and length.
So a horse clip of yours goes into a slot only as CA's clip of that row: CA's frame count (yours stretched in time to
it) and CA's animroot (the path) on every frame. CA's timing files stay as they are (the length is CA's). One clip
fills every alternative of a slot (fitted to each), or one clip per alternative. No CA horse clip was on the build
machine: the tests use synthetic clips on the real horse01 skeleton.

Spec field on a copied unit:  "horse_anim": {"clips": <folder the Unit Bridge add-on wrote (Who moves: Horse)>,
                                             "slots": {slot: {"own": [clip files], "mode": "replace"}}}
build() makes, under the unit's own key only (no CA row or file changes):
  animations/battle/horse01/<key>/<clip>_on_<CA clip>.anim (your clip fitted to each CA clip it replaces),
  the table <key>_horse (a copy of CA's horse table with those rows; .frg and .bin entry in the mod's animpack) and its
  battle_animations_table row; the mounts row <key>_horse (unit_horse's, or a copy of CA's) names the table and
  land_units.mount points at it; for horsemen, the rider's table (the unit's own, or a plain copy of CA's under the
  unit's key) names <key>_horse as its mount. Rider clips stay CA's, or the user's seated on CA's (unit_rider).
"""
import json
import math
import os
import re

import numpy as np

import tw_anim
import unit_anim as uanim
import unit_creator as uc
import unit_horse as uhorse
import unit_rider as urider

SKELETON = 'horse01'
SUFFIX = '_horse'
MAX_STRETCH = 1.5         # a clip may play up to 1.5 times faster or slower to keep CA's length; beyond it is refused
NOTE_STRETCH = 0.05       # say so above 5%
SLIDE_NOTE = 0.25         # say so when your clip travels more than 25% more or less than CA's (its legs will slide)
NOT_CLIPS = (0, 2)        # rows naming the skeleton file itself (2: the persistent face/tail metadata)
ROLE_ORDER = (('stand', 'Standing'), ('idle', 'Idles'), ('combat idle', 'Combat idles'), ('walk', 'Walking'),
              ('trot', 'Trotting'), ('canter', 'Cantering'), ('gallop', 'Galloping'), ('charge', 'Charging'),
              ('attack', 'Attacks'), ('jump attack', 'Charge attack (the horse leaps)'))
FALLBACK = {'charge': 'gallop'}   # CA's charge (128) plays the gallop clips: your gallop goes there too
# a clip's role from CA's (or your) file name; the same words as the add-on's core/horse_clip.role_of
ROLES = (('death', ('death', 'die', 'dying')), ('jump attack', ('jumping', 'jump', 'leap')),
         ('attack', ('attack', 'kick', 'rear', 'bite', 'trample')), ('charge', ('charge',)), ('gallop', ('gallop',)),
         ('canter', ('canter',)), ('trot', ('trot',)),
         ('', ('walk_idle', 'walk idle', 'run_idle', 'run idle', 'step', 'turn', 'refuse', 'defend', 'skeletons/')),
         ('walk', ('walk',)), ('combat idle', ('combat_idle', 'combat idle')), ('idle', ('idle',)), ('stand', ('stand',)))
HORSE_OF_RIDER = {h: r for r, (_w, h, _a) in urider.RIDER_SLOTS.items() if h is not None}   # horse slot -> rider slot


def role_of(name):
    n = (name or '').lower()
    return next((role for role, words in ROLES if any(w in n for w in words)), '')


def slot_role(slot, clip):
    """The role of a horse table's slot from its CA clip (slot 128, the charge, plays the gallop clips)."""
    return 'charge' if slot == 128 else role_of(clip)


def label(slot, clip):
    """Plain words for a horse slot: its role ('walk', 'charge', 'combat idle'), else CA's clip name in words."""
    return slot_role(slot, clip) or uanim.action_label(uanim.clip_name(clip))


def _rows(gdb, t):
    try:
        return gdb.table(t)['rows']
    except Exception:
        return []


def wanted(u):
    h = u.get('horse_anim')
    return h if isinstance(h, dict) and h.get('slots') else None


# ---------------------------------------------------------------- the page

def actions(tables, table):
    """The horse table's actions: [{slot, role, label, count, clips, paired}] (paired: the rider slot it pairs with)."""
    by = {}
    for r in tables.frg(table)['rows']:
        if r['slot'] in NOT_CLIPS:
            continue
        by.setdefault(r['slot'], []).append(r)
    out = []
    for slot, rs in sorted(by.items()):
        clip = uanim.clip_name(rs[0]['anim'])
        out.append({'slot': slot, 'role': slot_role(slot, clip), 'label': label(slot, clip), 'count': len(rs),
                    'clips': [uanim.clip_name(r['anim']) for r in rs][:4], 'paired': HORSE_OF_RIDER.get(slot)})
    return out


def add_to(gdb, tables, desc):
    """unit_chariot.describe()'s result with the Horse clips choice under desc['horse']['clips']."""
    h = desc.get('horse') if isinstance(desc, dict) else None
    if not h:
        return desc
    try:
        mt, _v, _vmd, skel = uhorse.mount_chain(gdb, h.get('key'))
    except Exception as e:
        h['clips'] = {'can': False, 'why': f"the game's mounts could not be read ({type(e).__name__}: {e})"}
        return desc
    c = {'can': False, 'why': '', 'table': (mt or {}).get('animation', '')}
    if mt is None:
        c['why'] = f"its mount {h.get('key')} is not in the game's mounts table"
    elif skel != SKELETON:
        c['why'] = f"its {uhorse.BEASTS.get(skel, 'animals')} move on {skel or 'an unknown skeleton'}; only horses for now"
    elif tables is None or c['table'].lower() not in tables.entries:
        c['why'] = f"its horses' animations ({c['table'] or 'none'}) are not in the game's animation tables"
    else:
        c['can'] = True
        acts = actions(tables, c['table'].lower())
        c['roles'] = [r for r, _t in ROLE_ORDER if any(a['role'] == r for a in acts)]
    h['clips'] = c
    return desc


def autofill(tables, table, clips):
    """Your clips (clips.json entries) to the horse table's actions by role: ({slot: spec}, plain lines)."""
    acts = actions(tables, table)
    horse = [c for c in clips if c.get('skeleton') == SKELETON or c.get('horse')]
    others = [c['name'] for c in clips if c not in horse]
    by_role = {}
    for c in horse:
        if c.get('role'):
            by_role.setdefault(c['role'], []).append(c)
    slots, lines = {}, []
    for role, title in ROLE_ORDER:
        mine = by_role.get(role) or by_role.get(FALLBACK.get(role), [])
        hit = [a for a in acts if a['role'] == role]
        if not mine:
            continue
        if not hit:
            lines.append(f"{title}: this horse has no such action ({table}), so your "
                         f"{', '.join(c['name'] for c in mine)} {'was' if len(mine) == 1 else 'were'} left out")
            continue
        for a in hit:
            use = mine if len(mine) in (1, a['count']) else mine[:1]
            slots[str(a['slot'])] = {'own': [c['file'] for c in use], 'mode': 'replace'}
        borrowed = role not in by_role
        lines.append(f"{title}: your {', '.join(c['name'] for c in mine)} in {len(hit)} action"
                     f"{'s' if len(hit) > 1 else ''}{' (CA plays the gallop there too)' if borrowed else ''}, each "
                     "fitted to the length and path of the CA clip it replaces")
    if by_role.get('death'):
        lines.append("Deaths: CA's kept (the rider falls with CA's horse fall, frame for frame)")
    if others:
        lines.append(f"Left out, not horse clips: {', '.join(others[:6])} (in Blender, Who moves: Horse on the horse rig)")
    if slots:
        lines.append("Everything else (turns, steps, deaths, refusals) keeps CA's clips")
    return slots, lines


# ---------------------------------------------------------------- fitting a clip to CA's

_BIND = None


def _bind(bones):
    global _BIND
    if _BIND is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'horse01_bind.json'), encoding='utf-8') as fh:
            _BIND = json.load(fh)['bind']
    return [tuple(map(tuple, _BIND.get(n, ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))))) for n, _p in bones]


def _tracks(data):
    a = tw_anim.read(data)
    fr = list(tw_anim.frames(a, _bind(a['bones'])))
    nb = len(a['bones'])
    T = np.array([[f[i][0] for i in range(nb)] for f in fr], float)
    Q = urider._norm(np.array([[f[i][1] for i in range(nb)] for f in fr], float))
    return a, T, Q


def fit(data, ca_data):
    """Your horse clip fitted to CA's: CA's frame count (yours stretched in time; a loop stays a loop) and CA's
    animroot on every frame. Returns (.anim bytes, report {seconds, ca_seconds, factor, travel, ca_travel})."""
    a, T, Q = _tracks(data)
    ca, CT, CQ = _tracks(ca_data)
    if a['bones'][0][0] != 'animroot' or ca['bones'][0][0] != 'animroot':
        raise ValueError('a clip without an animroot')
    n, fps = len(CT), ca['fps']
    secs = (len(T) - 1) / a['fps'] if len(T) > 1 else 0.0
    ca_secs = (n - 1) / fps if n > 1 else 0.0
    T, Q = urider._resample(T, Q, n)

    def travel(X):
        return float(math.hypot(X[-1, 0, 0] - X[0, 0, 0], X[-1, 0, 2] - X[0, 0, 2])) if len(X) > 1 else 0.0
    ours_m, ca_m = travel(T), travel(CT)
    T[:, 0], Q[:, 0] = CT[:, 0], CQ[:, 0]
    frames = [{i: (tuple(T[k, i]), tuple(Q[k, i])) for i in range(len(a['bones']))} for k in range(n)]
    out = uanim._write_anim(a['skeleton'], a['bones'], frames, fps)
    return out, {'seconds': secs, 'ca_seconds': ca_secs, 'factor': (secs / ca_secs) if ca_secs else 1.0,
                 'travel': ours_m, 'ca_travel': ca_m}


# ---------------------------------------------------------------- the build

def _source_mount(gdb, u):
    _mu, src_land = uhorse._source(gdb, u)
    return src_land


def _check_clip(key, folder, name):
    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        raise uc.Problem(f'{key}: your horse clip {name} is not in {folder}')
    with open(path, 'rb') as fh:
        data = fh.read()
    try:
        ver, skel, _s = uanim.anim_head(data)
    except Exception:
        raise uc.Problem(f'{key}: {name} is not an animation file')
    if ver != 7:
        raise uc.Problem(f"{key}: {name} is a version {ver} animation file; Pharaoh's are version 7")
    if skel != SKELETON:
        raise uc.Problem(f"{key}: {name} moves the {skel} skeleton, not the horse's (horse01): it's a "
                         f"{'rider' if skel.startswith('humanoid') else skel} clip. Horse clips are exported in Blender "
                         "with Who moves: Horse on the horse rig")
    return data


def build(gdb, files, tables, u, rows, log, entries=()):
    """The unit's horse table with your clips: [(bin entry, {.frg path: bytes}, {.anim path: bytes})] (the horse table,
    and for horsemen maybe a plain copy of the rider's table naming it). Changes `rows` and, for a rider table built
    this run (in `entries`), its mount."""
    spec = wanted(u)
    if not spec:
        return []
    key = u['key']
    hk = f'{key}{SUFFIX}'.lower()
    src_land = _source_mount(gdb, u)
    mkey = src_land.get('mount')
    if not mkey:
        raise uc.Problem(f"{key}: {u.get('clone_from')} has no horses, so there are no horse clips to change (copy a "
                         "horsemen or chariot unit)")
    mt, _v, _vmd, skel = uhorse.mount_chain(gdb, mkey)
    if mt is None:
        raise uc.Problem(f"{key}: {u.get('clone_from')}'s mount {mkey} is not in the game's mounts table")
    if skel != SKELETON:
        raise uc.Problem(f"{key}: {u.get('clone_from')}'s {uhorse.BEASTS.get(skel, 'animals')} ({mkey}) are not horses: "
                         f"they move on {skel or 'an unknown skeleton'}. Only horses can take your clips for now")
    table = (mt.get('animation') or '').lower()
    if table not in tables.entries:
        raise uc.Problem(f"{key}: its horses' animations ({table or 'none'}) are not in the game's animation tables")
    land = next((r for r in rows.get('land_units', []) if r.get('key') == key), None)
    if land is None:
        raise uc.Problem(f'{key}: the copied unit\'s rows are missing')
    if hk in tables.entries or hk in gdb.keys_of('battle_animations_table', 'key') \
            or any(e.get('name') == hk for e in entries if e):
        raise uc.Problem(f'animations: the game already has an animation table called {hk}; give the unit another key')
    folder = (spec.get('clips') or '').strip().strip('"')
    try:
        infos = {c['file']: c for c in uanim.own_clips(folder)['clips']}
    except uc.Problem as e:
        raise uc.Problem(f"{key}: horse clips: {str(e).replace('animations: ', '')}")
    f = tables.frg(table)
    new_rows = list(f['rows'])
    out, made, notes = {}, {}, []
    game_dir = f'animations/battle/{SKELETON}/{key.lower()}'
    cavalry = not src_land.get('engine')
    for slot_s, c in sorted((spec.get('slots') or {}).items(), key=lambda kv: int(kv[0])):
        slot = int(slot_s)
        names = [c['own']] if isinstance(c.get('own'), str) else list(c.get('own') or [])
        if not names:
            continue
        had = [r for r in new_rows if r['slot'] == slot]
        if slot in NOT_CLIPS:
            raise uc.Problem(f"{key}: row {slot} of the horse's table holds the horse's skeleton, not a clip; it can't "
                             "take your clips")
        if not had:
            raise uc.Problem(f"{key}: the horse's table {table} has no action in slot {slot}; give your clips to an "
                             "action it has")
        ca_clip = uanim.clip_name(had[0]['anim'])
        what = label(slot, ca_clip)
        if slot_role(slot, ca_clip) == 'death':
            raise uc.Problem(f"{key}: the horse's deaths stay CA's: the rider (or the chariot) falls with CA's horse "
                             f"fall frame for frame, so your {', '.join(names)} can't go in slot {slot} ({ca_clip})")
        if len(names) not in (1, len(had)):
            raise uc.Problem(f"{key}: the horse's {what} (slot {slot}) has {len(had)} clips the game picks between, each "
                             f"paired with the rider's clip in the same place; give 1 clip (it fills all {len(had)}) or "
                             f"{len(had)}, not {len(names)}")
        if (c.get('mode') or 'replace') != 'replace':
            raise uc.Problem(f"{key}: the horse's {what} (slot {slot}) keeps CA's count of clips (the rider's pair with "
                             "them in order); your clips can only replace CA's there, not be added")
        datas = {n: _check_clip(key, folder, n) for n in names}
        src = []
        for i, r in enumerate(had):
            name = names[0] if len(names) == 1 else names[i]
            if not files.exists(r['anim']):
                raise uc.Problem(f"{key}: CA's horse clip {r['anim']} is not in the game's packs")
            ca_name = uanim.clip_name(r['anim'])
            stem = re.sub(r'[^a-z0-9_]', '_', name.lower()[:-5] if name.lower().endswith('.anim') else name.lower())
            path = f'{game_dir}/{stem}_on_{ca_name.lower()}.anim'
            if path not in made:
                try:
                    data, rep = fit(datas[name], files.read(r['anim']))
                except (ValueError, IndexError, KeyError) as exc:
                    raise uc.Problem(f"{key}: {name} could not be fitted to CA's {ca_name} ({exc})")
                fct = rep['factor']
                if fct > MAX_STRETCH or fct < 1 / MAX_STRETCH:
                    pair = HORSE_OF_RIDER.get(slot)
                    with_ = (f"the rider's clip (slot {pair})" if cavalry and pair else
                             "the rider's clip" if cavalry else "the chariot")
                    raise uc.Problem(
                        f"{key}: your {name[:-5] if name.endswith('.anim') else name} is {rep['seconds']:.2f} s, CA's "
                        f"{ca_name} in the horse's {what} (slot {slot}) is {rep['ca_seconds']:.2f} s. A horse clip "
                        f"can't change the length of its slot: {with_} is paired with it frame for frame, so yours "
                        f"would play {fct if fct > 1 else 1 / fct:.1f} times {'faster' if fct > 1 else 'slower'}. In "
                        f"Blender, Import CA Horse Clip of {ca_name} and edit that (its length is kept), or make yours "
                        f"nearer {rep['ca_seconds']:.2f} s")
                made[path] = rep
                out[path] = data
                bits = []
                if abs(fct - 1) > NOTE_STRETCH:
                    bits.append(f"plays {fct:.2f} times faster to keep CA's {rep['ca_seconds']:.2f} s" if fct > 1 else
                                f"plays {1 / fct:.2f} times slower to keep CA's {rep['ca_seconds']:.2f} s")
                if rep['ca_travel'] > 0.2 and abs(rep['travel'] / rep['ca_travel'] - 1) > SLIDE_NOTE:
                    bits.append(f"it travels {rep['travel']:.2f} m where CA's travels {rep['ca_travel']:.2f} m, so its "
                                "hooves may slide on CA's path")
                notes.append(f"{name[:-5] if name.endswith('.anim') else name} on CA's {ca_name} (slot {slot}, "
                             f"{rep['ca_seconds']:.2f} s, CA's path)" + (': ' + '; '.join(bits) if bits else ''))
            src.append(dict(r, anim=path))
        new_rows = [r for r in new_rows if r['slot'] != slot] + src
    if not out:
        return []
    frg = dict(f, rows=new_rows)
    frg['min'] = min(f['min'], *(r['slot'] for r in new_rows))
    frg['max'] = max(f['max'], *(r['slot'] for r in new_rows))
    data = uanim.write_frg(frg)
    if uanim.read_frg(data)['rows'] != new_rows:
        raise uc.Problem('animations: the horse\'s new fragment does not read back the same')
    uanim.GENERATED[hk] = data
    result = [(dict(tables.entries[table], name=hk), {f'animations/animation_tables/{hk}.frg': data}, out)]
    bat = next((r for r in _rows(gdb, 'battle_animations_table') if (r.get('key') or '').lower() == table), None)
    rows.setdefault('battle_animations_table', []).append(dict(bat or {'skeleton': SKELETON}, key=hk))
    # the mount: unit_horse's own row (your horse's look), or a copy of CA's, names the new table
    mounts = rows.setdefault('mounts', [])
    own = next((r for r in mounts if (r.get('key') or '').lower() == hk), None)
    if own is None:
        if hk in gdb.keys_of('mounts', 'key'):
            raise uc.Problem(f"{key}: the game already has a mounts record called {hk}; give the unit another key")
        own = dict(mt, key=hk)
        mounts.append(own)
        look = f"CA's look {mt.get('variant')}"
    else:
        look = f"your horse's look {own.get('variant')}"
    own['animation'] = hk
    land['mount'] = own['key']
    lines = [f"Horse clips: its own horse table {hk} (from {table}), mount {own['key']} ({look}): " + '; '.join(notes)]
    if cavalry:
        result += _rider_names_horse(gdb, tables, u, rows, land, hk, entries, lines)
    else:
        lines.append(f"the chariot keeps CA's clips; each horse clip keeps CA's length and path, so the team stays in "
                     f"step with the chariot")
    log.setdefault('notes', []).append('. '.join(lines))
    uanim.OWN_FILES.update(out)
    return result


def _rider_names_horse(gdb, tables, u, rows, land, hk, entries, lines):
    """Horsemen: the rider's table names its horse's table (the .bin's mount column). The unit's own rider table,
    built this run, is pointed at hk; otherwise CA's rider table is copied, clips unchanged, under the unit's key."""
    key = u['key']
    rt = (land.get('man_animation') or '').lower()
    mine = next((e for e in entries if e and e.get('name') == rt), None)
    if mine is not None:
        mine['mount'] = hk
        lines.append(f"the rider's own table {rt} rides {hk}; rider clips stay paired slot for slot (CA's length and path)")
        return []
    if rt not in tables.entries:
        raise uc.Problem(f"{key}: the rider's animations ({rt or 'none'}) are not in the game's animation tables")
    base = tables.entries[rt]
    if not base.get('mount'):
        lines.append(f"the rider's table {rt} names no horse, so it was left as it is")
        return []
    nk = key.lower()
    if nk in tables.entries or nk in gdb.keys_of('battle_animations_table', 'key') \
            or any(e and e.get('name') == nk for e in entries):
        raise uc.Problem(f'animations: the game already has an animation table called {nk}; give the unit another key')
    data = uanim.write_frg(tables.frg(rt))
    uanim.GENERATED[nk] = data
    bat = next((r for r in _rows(gdb, 'battle_animations_table') if (r.get('key') or '').lower() == rt), None)
    rows.setdefault('battle_animations_table', []).append(dict(bat or {'skeleton': base['skeleton']}, key=nk))
    for r in rows.get('land_units', []):
        if r.get('key') == key:
            r['man_animation'] = nk
    lines.append(f"the rider's table: a copy of CA's {rt} as {nk} (clips unchanged) that rides {hk}")
    return [(dict(base, name=nk, mount=hk), {f'animations/animation_tables/{nk}.frg': data}, {})]


# ---------------------------------------------------------------- Copy CA's horse for Blender: a few of its clips

def copy_clips(gdb, files, tables, unit, folder):
    """One CA clip per role of the unit's horse table (stand, idle, walk, trot, canter, gallop, charge, attack, jump
    attack), read-only, into <folder>/clips/, listed in <folder>/parts.json under 'clips'. Returns
    {'clips': [{file, role, slot, seconds}], 'clip_notes': [...]}; nothing when the unit has no horse table."""
    mu = next((r for r in _rows(gdb, 'main_units') if r.get('unit') == unit), None)
    land = next((r for r in _rows(gdb, 'land_units') if r.get('key') == (mu or {}).get('land_unit')), None) or {}
    mt, _v, _vmd, skel = uhorse.mount_chain(gdb, land.get('mount')) if land.get('mount') else (None, None, '', '')
    table = ((mt or {}).get('animation') or '').lower()
    if mt is not None and skel and skel != SKELETON:   # oxen and camels: no clips of their own yet (separate AI, after the round 8 sweep)
        return {'clips': [], 'clip_notes': [f"no clips copied: its mounts move on {skel}, and clips of your own are for horses only for now"]}
    if mt is None or skel != SKELETON or tables is None or table not in tables.entries:
        return {'clips': [], 'clip_notes': ["no horse clips copied (the unit's horse table could not be read)"]}
    os.makedirs(os.path.join(folder, 'clips'), exist_ok=True)
    got, notes, seen = [], [], set()
    acts = actions(tables, table)
    for role, _title in ROLE_ORDER:
        a = next((a for a in acts if a['role'] == role), None)
        if a is None:
            continue
        r = next(r for r in tables.frg(table)['rows'] if r['slot'] == a['slot'])
        name = r['anim'].replace('\\', '/').rsplit('/', 1)[-1]
        if name in seen:
            got.append({'file': f'clips/{name}', 'role': role, 'slot': a['slot'], 'seconds': next(
                g['seconds'] for g in got if g['file'] == f'clips/{name}')})
            continue
        if not files.exists(r['anim']):
            notes.append(f"{role}: {r['anim']} not in the game's packs, left out")
            continue
        data = files.read(r['anim'])
        with open(os.path.join(folder, 'clips', name), 'wb') as fh:
            fh.write(data)
        seen.add(name)
        try:   # tw_anim reads CA's older version 5 too (hr1_trot_01 is one), anim_head only version 7
            clip = tw_anim.read(data)
            nf = len(clip['parts'][0][1])
            secs = round((nf - 1) / clip['fps'], 3) if nf > 1 else round(clip['duration'], 3)
        except Exception:
            secs = None
        got.append({'file': f'clips/{name}', 'role': role, 'slot': a['slot'], 'seconds': secs})
    pj = os.path.join(folder, 'parts.json')
    if os.path.isfile(pj):
        with open(pj, encoding='utf-8') as fh:
            parts = json.load(fh)
        parts['clips'] = got
        parts['clips_note'] = ("CA's horse clips, read-only, one per role of " + table + ". In Blender: Add Pharaoh Horse "
                               "Rig, Import CA Horse Clip, edit (keep its length), Export Pharaoh Animation with Who "
                               "moves: Horse.")
        with open(pj, 'w', encoding='utf-8') as fh:
            json.dump(parts, fh, indent=1)
    return {'clips': got, 'clip_notes': notes}
