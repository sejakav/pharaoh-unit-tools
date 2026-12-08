"""A unit's own animation table (roadmap B7, step B0): the copied unit's table, with chosen actions taking the clips of
another of the game's tables.

Written 8 Dec 2026 by a separate AI (Claude, from the Unit Bridge add-on chat), not by this toolkit's author.
Design: notes/B7 custom art design - separate AI draft.md, "Step B revisited". Step B0 (another table's clips)
confirmed in game 8 Dec 2026. Step B1 (8 Dec 2026, same AI): an action can take the unit's own clips instead, .anim
files the Unit Bridge add-on wrote from Blender (a folder with its clips.json); each own clip gets the settings of the
CA clip it replaces (hand poses and weapon docking in the .anm.meta, sounds, blend, weight), and the .anim goes into the
mod's pack under animations/battle/<skeleton>/<unit key>/. B1 seen working in game 8 Dec 2026.
Step B2 (8 Dec 2026, same AI): the replaced CA clip's timing files (.anm.meta / .meta and .snd.meta) are copied and
retimed to your clip (anim_meta.py): times before the blow stretch to fit before your clip's impact, times after it
to fit after (the add-on writes the impact into clips.json); the blow's position (IMPACT_POS) moves with your clip's
root. A clip without an impact is stretched evenly.

What was checked (Pharaoh's animations/animation_tables/animation_tables.animpack, read with AssetEditor's layout):
  the animpack: int count, then per file: i16-length path, int size, bytes. It holds animation_tables.bin and one
  .frg per table, named after it.
  .bin (version 2): int version, int entries; per entry: name, skeleton, mount (i16-length strings), int fragment
  count, per fragment a name and an int, then a short.
  .frg: int skeleton-name count and the names, int min slot, int max slot, int row count; per row: int id, int slot,
  strings anim, meta, sound meta, skeleton, float blend, float weight, int, int (weapon bone mask), string comment,
  byte ignore. Rows with the same slot are alternatives the game picks between.
A unit's table is land_units.man_animation, a battle_animations_table key. The mod gets a table of its own (key: the
unit's key), its own .frg and .bin in an animpack of its own, the battle_animations_table row and the unit's
man_animation pointing at it. Nothing of CA's is replaced. Whether Pharaoh reads a mod's animpack is the open question
the first in-game test answers.
"""
import json
import math
import os
import re
import struct

import unit_creator as uc
import anim_meta
import unit_missile   # D6 missile units (separate AI): the shooting actions and fire-clip timing
import unit_rider     # D10 P2b cavalry (separate AI, builder "cavalry"): rider clips seated on CA's
import unit_horsearcher   # round 8 (separate AI, builder "horsearcher"): riders that shoot

TABLES = 'animations/animation_tables/animation_tables.animpack'
GENERATED = {}          # table key -> .frg bytes built this run (the card renderer finds the stand pose there)
OWN_FILES = {}          # game path -> .anim bytes of the units' own clips built this run (the card renderer reads them)
CATEGORIES = (('stand', 'Standing'), ('idle', 'Idles'), ('walk', 'Walking'), ('run', 'Running'), ('charge', 'Charging'),
              ('jump attack', 'Charge attacks (jumping)'), ('attack', 'Attacks'), ('death', 'Deaths'), ('celebrat', 'Celebrating'), ('', 'Other'))
MAIN = {'stand', 'idle', 'walk', 'run', 'charge', 'attack', 'death', 'celebrat'}
CATEGORY_ORDER = ('death', 'celebrat', 'attack', 'charge', 'run', 'walk', 'idle', 'stand')   # first word found wins
JUMP_ATTACK = 'jump attack'   # D2 (separate AI): CA's jumping (charge) attacks, slots 530-533 and 513; the role too


# ---------------------------------------------------------------- the formats

def _str(b, i):
    n = struct.unpack_from('<h', b, i)[0]
    return b[i + 2:i + 2 + n].decode('utf-8', 'replace'), i + 2 + n


def _wstr(s):
    b = s.encode('utf-8')
    return struct.pack('<h', len(b)) + b


def read_animpack(b):
    n, i, out = struct.unpack_from('<i', b, 0)[0], 4, {}
    for _ in range(n):
        name, i = _str(b, i)
        size = struct.unpack_from('<i', b, i)[0]; i += 4
        out[name.replace('\\', '/').lower()] = b[i:i + size]; i += size
    return out


def write_animpack(files):
    out = [struct.pack('<i', len(files))]
    for name, data in files.items():
        out += [_wstr(name), struct.pack('<i', len(data)), data]
    return b''.join(out)


def read_bin(b):
    ver, n = struct.unpack_from('<ii', b, 0)
    i, out = 8, []
    for _ in range(n):
        name, i = _str(b, i); skel, i = _str(b, i); mount, i = _str(b, i)
        refs = []
        count = struct.unpack_from('<i', b, i)[0]; i += 4
        for _ in range(count):
            r, i = _str(b, i); x = struct.unpack_from('<i', b, i)[0]; i += 4; refs.append((r, x))
        tail = struct.unpack_from('<h', b, i)[0]; i += 2
        out.append({'name': name, 'skeleton': skel, 'mount': mount, 'fragments': refs, 'tail': tail})
    if i != len(b):
        raise uc.Problem('animations: the game\'s animation table has a layout this editor does not know')
    return ver, out


def write_bin(ver, entries):
    out = [struct.pack('<ii', ver, len(entries))]
    for e in entries:
        out += [_wstr(e['name'].lower()), _wstr(e['skeleton'].lower()), _wstr(e['mount'].lower()),
                struct.pack('<i', len(e['fragments']))]
        for r, x in e['fragments']:
            out += [_wstr(r.lower()), struct.pack('<i', x)]
        out.append(struct.pack('<h', e['tail']))
    return b''.join(out)


def read_frg(b):
    i, skels = 4, []
    for _ in range(struct.unpack_from('<i', b, 0)[0]):
        s, i = _str(b, i); skels.append(s)
    lo, hi, count = struct.unpack_from('<iii', b, i); i += 12
    rows = []
    for _ in range(count):
        rid, slot = struct.unpack_from('<ii', b, i); i += 8
        anim, i = _str(b, i); meta, i = _str(b, i); snd, i = _str(b, i); skel, i = _str(b, i)
        blend, weight, a, wb = struct.unpack_from('<ffii', b, i); i += 16
        comment, i = _str(b, i)
        ignore = b[i]; i += 1
        rows.append({'id': rid, 'slot': slot, 'anim': anim, 'meta': meta, 'snd': snd, 'skeleton': skel, 'blend': blend,
                     'weight': weight, 'a': a, 'weapon_bone': wb, 'comment': comment, 'ignore': ignore})
    if i != len(b):
        raise uc.Problem('animations: an animation fragment has a layout this editor does not know')
    return {'skeletons': skels, 'min': lo, 'max': hi, 'rows': rows}


def write_frg(f):
    out = [struct.pack('<i', len(f['skeletons']))] + [_wstr(s) for s in f['skeletons']]
    out.append(struct.pack('<iii', f['min'], f['max'], len(f['rows'])))
    for r in f['rows']:
        out += [struct.pack('<ii', r['id'], r['slot']), _wstr(r['anim']), _wstr(r['meta']), _wstr(r['snd']),
                _wstr(r['skeleton']), struct.pack('<ffii', r['blend'], r['weight'], r['a'], r['weapon_bone']),
                _wstr(r['comment']), bytes([r['ignore']])]
    return b''.join(out)


# ---------------------------------------------------------------- the game's tables

class Tables:
    """The game's animation tables, read once from data.pack."""

    def __init__(self, files):
        if not files.exists(TABLES):
            raise uc.Problem('animations: the game\'s animation tables are not in its packs')
        self.pack = read_animpack(files.read(TABLES))
        self.ver, entries = read_bin(self.pack['animations/animation_tables/animation_tables.bin'])
        self.entries = {e['name']: e for e in entries}
        self._frg = {}

    def frg(self, key):
        key = key.lower()
        if key not in self._frg:
            b = self.pack.get(f'animations/animation_tables/{key}.frg')
            if b is None:
                raise uc.Problem(f'animations: the game has no animation fragment for {key}')
            self._frg[key] = read_frg(b)
        return self._frg[key]

    def actions(self, key):
        """The table's actions (slots) for the page: slot, label, category, clip count, a few clip names."""
        f = self.frg(key)
        by = {}
        for r in f['rows']:
            if r['slot'] == 0:
                continue
            by.setdefault(r['slot'], []).append(r)
        out = []
        for slot, rs in by.items():
            names = [clip_name(r['anim']) for r in rs]
            label = action_label(names[0])
            cat = next((c for c in CATEGORY_ORDER if c in label), '')
            if 'jumping' in names[0].lower():   # D2: CA's jumping attacks travel 2.5 to 4.4 m; their own category
                cat = JUMP_ATTACK
            cat, label = unit_missile.shooting(slot, names[0], cat, label)   # D6 (separate AI): Shooting
            if '_rider' in names[0].lower():   # D10 P2b (separate AI "cavalry"): a horseman's rider actions
                label, cat = unit_rider.action(slot, names[0], CATEGORY_ORDER, JUMP_ATTACK)
            label, cat = unit_horsearcher.action(slot, label, cat, self.entries.get(key.lower(), {}).get('mount'))   # round 8 (separate AI "horsearcher")
            out.append({'slot': slot, 'label': label, 'category': cat, 'count': len(rs), 'clips': names[:4]})
        return out

    def sources(self, base_key, slot):
        """Other tables with the same skeleton that have this action: [(table, clip count, first clip)]."""
        skel = self.entries[base_key.lower()]['skeleton']
        out = []
        for name, e in self.entries.items():
            if name == base_key.lower() or e['skeleton'] != skel or e['mount'] != self.entries[base_key.lower()]['mount']:   # cavalry (separate AI): same mount
                continue
            if '_wm_chariot' in name and '_wm_chariot' not in base_key.lower():   # D10 note (separate AI): crew clips
                continue                                                           # stand still on a chariot
            try:
                rs = [r for r in self.frg(name)['rows'] if r['slot'] == slot]
            except uc.Problem:
                continue
            if rs:
                out.append((name, len(rs), clip_name(rs[0]['anim'])))
        return out


def clip_name(path):
    return re.sub(r'\.anim$', '', path.replace('\\', '/').split('/')[-1])


ACTION_WORDS = {'stand', 'idle', 'walk', 'run', 'charge', 'attack', 'death', 'die', 'dying', 'dead', 'celebrate',
                'celebration', 'taunt', 'combat', 'sprint', 'turn', 'jump', 'fall', 'knock', 'knocked', 'hit', 'block',
                'dodge', 'shuffle', 'crouch', 'kneel', 'sit', 'fire', 'reload', 'aim', 'throw', 'climb', 'push', 'cheer',
                'stagger', 'recoil', 'getup', 'get', 'rout', 'flee', 'panic', 'ready', 'unready', 'equip', 'unequip',
                'draw', 'sheathe', 'swim', 'wade', 'brace', 'parry', 'defend', 'defence', 'defense', 'kill', 'killed',
                'small', 'large', 'shield', 'formation', 'march', 'pose', 'look', 'react', 'reaction', 'step', 'strafe'}


def action_label(clip):
    """'hu1_sws_run_01_slow' -> 'run slow': CA's file name without the skeleton and weapon prefixes and numbers."""
    words = clip.lower().split('_')
    k = next((i for i, w in enumerate(words[:4]) if w in ACTION_WORDS), min(2, len(words) - 1))
    # D2 (separate AI): 'moving attack' (slots 525-527) and 'jumping attack' (530-533), not plain 'attack'
    k = next((i for i, w in enumerate(words[:5]) if w in ('moving', 'jumping') and words[i + 1:i + 2] == ['attack']), k)
    words = [w for w in words[k:] if not w.isdigit()]
    return ' '.join(words) or clip


def slot_label(slot, clip):
    """The build notes' name for an action: a rider table's rider slot in unit_rider's plain words ('rider walk (with
    the horse's walk)'), not from CA's file name ('sps rider1 walk'); anything else as action_label. Round 6 (separate
    AI, builder "polish")."""
    if '_rider' in (clip or '').lower():
        return unit_rider.label(slot, clip) or action_label(clip)
    return action_label(clip)


# ---------------------------------------------------------------- the build

CLIPS_LIST = 'clips.json'


def own_clips(folder):
    """The clips the Unit Bridge add-on wrote into a folder: {'folder', 'skeleton', 'clips': [{file, name, seconds,
    speed, direction, role}]}, only those whose .anim is there."""
    folder = (folder or '').strip().strip('"')
    path = os.path.join(folder, CLIPS_LIST)
    if not folder or not os.path.isfile(path):
        raise uc.Problem(f'animations: no {CLIPS_LIST} in {folder or "(no folder)"}; write the clips with the Unit Bridge '
                         "add-on's Export Pharaoh Animation or Batch Retarget first")
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except ValueError as exc:
        raise uc.Problem(f'animations: {path} is not readable ({exc})')
    clips = [c for c in data.get('clips', []) if os.path.isfile(os.path.join(folder, c.get('file', '')))]
    return {'folder': folder, 'skeleton': data.get('skeleton', ''), 'fps': data.get('fps', 20), 'clips': clips,
            'unit_preset': made_for(data)}   # A8 (presets, separate AI)


def made_for(data):
    """A8 (presets, separate AI): what the Unit Bridge add-on says the clips were made for ("What does this unit fight
    with?" in Blender): {key, label, weapon_set, copy_from: {unit, table, name}, alternatives: [...]}, or None for
    clips.json files from before it."""
    up = data.get('unit_preset') if isinstance(data, dict) else None
    if not isinstance(up, dict) or not isinstance(up.get('copy_from'), dict):
        return None
    return up


def preset_fit(unit_preset, table):
    """A8 (presets, separate AI): does the copied unit's animation table suit the weapon the clips were made for?
    '' if it does (or nothing is known), else a plain line proposing the CA unit to copy instead."""
    if not unit_preset or not table:
        return ''
    c = unit_preset['copy_from']
    tables = {c.get('table', '')} | {a.get('table', '') for a in unit_preset.get('alternatives', [])}
    if table.lower() in tables:
        return ''
    return (f"Your clips were made for {unit_preset.get('label', 'another weapon')}, but this unit plays {table}: the "
            f"actions your clips don't replace hold another weapon. Copy {c.get('name', c.get('unit'))} "
            f"({c.get('unit')}) instead, or take those actions from {c.get('table')}.")


def anim_head(b):
    """(version, skeleton name, seconds) of an .anim file."""
    if len(b) < 18:
        raise ValueError('too short')
    ver, _one, fps = struct.unpack_from('<IIf', b, 0)
    n = struct.unpack_from('<h', b, 12)[0]
    skel = b[14:14 + n].decode('latin-1')
    # round 8 (separate AI "horsearcher"): CA's version 5 clips (15 of CA's rider clips read from the game, e.g. the
    # horse archer's fire left) have no list of strings before the length, as tw_anim.read reads them
    secs = struct.unpack_from('<f', b, 14 + n + (4 if ver > 6 else 0))[0]
    return ver, skel, secs


def _qrot(q, v):
    x, y, z, w = q
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return (v[0] + w * tx + y * tz - z * ty, v[1] + w * ty + z * tx - x * tz, v[2] + w * tz + x * ty - y * tx)


def _root_at(data, secs):
    """The clip's root (animroot, translation and rotation xyzw) at a time."""
    import tw_anim
    a = tw_anim.read(data)
    fr = list(tw_anim.frames(a))
    if not fr or a['bones'][0][0] != 'animroot':
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)
    return fr[max(0, min(len(fr) - 1, int(round(secs * a['fps']))))][0]


def _move_impact(pos, ca_root, our_root):
    """A point given against CA's root at its blow, put at the same place against your clip's root at yours."""
    (ct, cq), (ot, oq) = ca_root, our_root
    rel = _qrot((-cq[0], -cq[1], -cq[2], cq[3]), tuple(pos[i] - ct[i] for i in range(3)))
    turned = _qrot(oq, rel)
    return tuple(ot[i] + turned[i] for i in range(3))


# ---------------------------------------------------------------- D1 (weapon grips, separate AI): docking our clips

CUSTOM_POSES = range(6, 10)      # CA's blow poses (RHAND_POSE 8 at the thrust); kept


def _whole(e, length=None):
    """0/0 (the whole clip), or a window covering it (within 5% at each end) when the clip's length is given."""
    t = anim_meta.times(e)
    if t is None:
        return False
    if abs(t[0]) < 1e-6 and abs(t[1]) < 1e-6:
        return True
    return bool(length) and t[0] <= 0.05 * length and t[1] >= 0.95 * length


def _dock_to_clip(m, weapon, length=None):
    """Make a copied timing file dock what your clip holds. The Unit Bridge add-on keys your clip's weapon bones in
    the hands for the whole clip (clips.json 'weapon': bones, dock ids, hand poses), so: CA's dockings of those bones
    anywhere (hand-over windows to the other hand, back, waist) and CA's dockings of other bones into the hands yours
    use (both hands for a two-handed weapon) are dropped; each of your bones gets a whole-clip dock in its hand; the
    hand poses become GRIP for the whole clip, CA's custom poses at the blow kept. Returns how many of CA's dockings
    were dropped that did not already say the same thing (0: nothing a player would see changed)."""
    dock = (weapon or {}).get('dock') or {}
    if not dock:
        return 0
    ours = set(dock.values())
    hands = set(dock) | ({'DOCK_EQPT_LHAND'} if weapon.get('two_handed') else set())
    kept, changed, same = [], 0, set()
    for e in m['entries']:
        is_dock = e['tag'].startswith('DOCK_EQPT') and e['ver'] >= 2
        other_whole = (is_dock and anim_meta.first_int(e) not in ours and not weapon.get('two_handed') and _whole(e))
        # (coordinator, merge): another bone CA docks in the same hand for the whole clip (sword and shield tables
        # dock be_prop_0 in the right hand too) is kept for one-handed weapons; only two-handed ones need both hands
        if is_dock and not other_whole and (
                anim_meta.first_int(e) in ours or e['tag'] in hands):
            if _whole(e) and dock.get(e['tag']) == anim_meta.first_int(e) and e['tag'] not in same:
                same.add(e['tag'])        # CA's own whole-clip dock already says it: kept as it is
                kept.append(e)
            elif not (_whole(e, length) and dock.get(e['tag']) == anim_meta.first_int(e)):
                changed += 1
            continue
        kept.append(e)
    kept += [anim_meta.dock_entry(tag, pid) for tag, pid in sorted(dock.items()) if tag not in same]
    for tag, pose in sorted(((weapon or {}).get('hand_poses') or {}).items()):
        have = [e for e in kept if e['tag'] == tag and e['ver'] >= 10]
        for e in have:
            if anim_meta.first_int(e) not in CUSTOM_POSES and anim_meta.first_int(e) != pose:
                anim_meta.set_first_int(e, pose)
        if not any(_whole(e) for e in have):
            kept.append(anim_meta.hand_pose_entry(tag, pose))
    m['entries'] = kept
    return changed


PROJECTILE_BONES = ('be_prop_4', 'be_prop_5')   # D6: the arrow at the nock, the javelin in the throwing hand


def _without_projectiles(weapon):
    """Added by a separate AI (coordinator, merging D1 with D6). In a fire or aim clip the arrow or javelin must not be
    docked in the hand for the whole clip: CA's copied timing undocks and hides it at the release (WEAPON_ON,
    DOCK_EQPT windows), which unit_missile.fire_timing has moved onto your release. The bow, shield and other bones
    are still docked as D1 does."""
    ids = {int(b.rsplit('_', 1)[1]) + 1 for b in PROJECTILE_BONES}   # DOCK ids are 1-based: be_prop_N is N + 1
    out = dict(weapon)
    out['dock'] = {t: i for t, i in (weapon.get('dock') or {}).items() if i not in ids}
    out['bones'] = {b: h for b, h in (weapon.get('bones') or {}).items() if b not in PROJECTILE_BONES}
    return out


def _weapon_mask(row_mask, weapon):
    """The row's weapon-bone mask (bit N for be_prop_N) with your clip's weapon bones added; CA's bits are kept."""
    for b in ((weapon or {}).get('bones') or {}):
        try:
            row_mask |= 1 << int(b.rsplit('_', 1)[1])
        except ValueError:
            pass
    return row_mask


def _timing(files, key, template, slot, game_dir, stem, data, info, log):
    """The replaced CA clip's timing files, retimed to your clip: {row field: new path}, {path: bytes}."""
    ca_anim = files.read(template['anim'])
    ca_len = anim_head(ca_anim)[2]
    our_len = anim_head(data)[2]
    parsed = {}
    for field in ('meta', 'snd'):
        path = template.get(field)
        if path and files.exists(path):
            try:
                parsed[field] = (path, anim_meta.read(files.read(path)))
            except (ValueError, struct.error, UnicodeDecodeError) as exc:
                raise uc.Problem(f'{key}: could not read the timing file {path} of the clip it replaces ({exc})')
    # D3 (separate AI): every blow of CA's and of yours, paired; times stretch piecewise between the pairs
    hold = next((fld for fld, (_p, m) in parsed.items() if anim_meta.impacts(m)), None)
    ca_hits = [t for t, _e in anim_meta.impacts(parsed[hold][1])] if hold else []
    our_hits = list(info.get('impacts') or ([info['impact']] if info.get('impact') is not None else []))
    main = info.get('main', 0) if info.get('impacts') else 0
    notes = log.setdefault('notes', [])
    ca_name = clip_name(template['anim'])
    if ca_hits and not our_hits:
        notes.append(f"Animations: {stem} has no impact moment (mark one in Blender with Mark Impact Here); the blow "
                     f"of {ca_name} was stretched to {ca_hits[0] * our_len / ca_len:.2f} s")
    ahead = None   # (yours, CA's): metres from the start to where the main blow lands
    props = {}   # D6 P2 (separate AI, missile2): the bow string / sling cord clips, fitted to your release
    if not ca_hits and any(anim_meta.fires(m) for _p, m in parsed.values()):   # D6 (separate AI): a fire clip
        rep = unit_missile.fire_timing(parsed, ca_anim, data, ca_len, our_len, info, notes, stem, ca_name)
        props = unit_missile.prop_clips(parsed, files, rep['map'], ca_len, our_len, game_dir, stem, slot, notes,
                                        follow=rep)   # follow: D6 round 5 (separate AI, missile3), sling cords at your hand
    elif ca_hits and our_hits:
        m = parsed[hold][1]
        other = next((mm for fld, (_p, mm) in parsed.items() if fld != hold), None)
        _f, pairs, rep = anim_meta.retime_blows(m, ca_len, our_len, our_hits, main, snd=other)
        roots = {}

        def root(which, t):
            if (which, t) not in roots:
                roots[(which, t)] = _root_at(ca_anim if which == 'ca' else data, t)
            return roots[(which, t)]
        main_e = next((e for _c, ot, e in rep['moved'] if ot == our_hits[main]), rep['moved'][0][2] if rep['moved'] else None)
        for ca_t, our_t, e in rep['moved'] + rep['added']:   # each blow lands at the same place against the root
            before = anim_meta.vector(e)
            anim_meta.set_vector(e, _move_impact(before, root('ca', ca_t), root('ours', our_t)))
            if e is main_e:
                after = anim_meta.vector(e)
                ahead = (math.hypot(after[0], after[2]), math.hypot(before[0], before[2]))
        if rep['dropped'] or rep['added'] or len(our_hits) > 1:
            notes.append(f"Animations: {stem} has {len(our_hits)} blow{'s' if len(our_hits) > 1 else ''}, {ca_name} "
                         f"{len(ca_hits)}" + (f"; {rep['dropped']} of CA's left out" if rep['dropped'] else '')
                         + (f"; {len(rep['added'])} of yours copy CA's nearest blow (where it lands"
                            f"{', and ' + str(rep['sounds']) + ' whoosh/hit sounds' if rep['sounds'] else ''})"
                            if rep['added'] else ''))
    else:
        for _p, m in parsed.values():
            anim_meta.retime(m, ca_len, our_len)
    _kind_note(notes, stem, slot, ca_name, info, ahead)
    fields, out = {}, {}
    for field, (path, m) in parsed.items():
        if field == 'meta' and info.get('weapon'):   # D1: dock what your clip holds, for the whole clip
            weapon = info['weapon']
            if info.get('role') in unit_missile.PROJECTILE_ROLES or anim_meta.fires(m):   # roles: D6 round 5 (missile3)
                weapon = _without_projectiles(weapon)   # D6 (coordinator, merge): CA's timing hides the arrow at release
            dropped = _dock_to_clip(m, weapon, our_len)
            if dropped:
                notes.append(f"Animations: {stem} holds its weapon in the hand for the whole clip; {dropped} of "
                             f"{clip_name(template['anim'])}'s weapon dockings (hand-overs, back) left out")
        ext = next(x for x in ('.anm.meta', '.snd.meta', '.meta') if path.lower().endswith(x))
        new = f'{game_dir}/{stem}_slot{slot}{ext}'
        out[new] = anim_meta.write(m)
        fields[field] = new
    out.update(props)   # D6 P2 (separate AI, missile2)
    return fields, out


def _kind_note(notes, stem, slot, ca_name, info, ahead):
    """D2 (separate AI): a note when a clip goes into the wrong kind of attack action."""
    jumping = 'jumping' in ca_name.lower()
    if info.get('role') == JUMP_ATTACK and not jumping:
        notes.append(f"Animations: {stem} travels {info.get('travel_m') or 0:.1f} m, but {ca_name} (slot {slot}) "
                     f"stays in place; use its in-place copy{' ' + stem[:-5] if stem.endswith('_jump') else ''} there")
    elif info.get('role') == 'attack' and jumping:
        notes.append(f"Animations: {stem} stays in place, but CA's {ca_name} in slot {slot} leaps, so the soldier will "
                     f"not leap there" + (f"; the blow lands {ahead[0]:.1f} m ahead where CA's lands {ahead[1]:.1f} m"
                                          if ahead else '') + "; a clip that travels (its _jump copy) fits better")


def _own_rows(key, folder, names, template, slot, files=None, infos=None, log=None, turn=None, mount=''):
    """Rows and files for the unit's own clips in one action: each clip takes the replaced CA clip's settings, its
    timing files retimed to the clip (with files given). turn (D10 P1, separate AI, chariot2): {clip file: degrees}
    (or one number for all): the clip is turned about the up axis first (turned()), for a chariot crewman's
    fire or attack in one of CA's four directions."""
    rows, out = [], {}
    infos = infos or {}
    kept_ca = False   # round 8 (separate AI "horsearcher"): a rider shot kept CA's clip
    for name in names:
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            raise uc.Problem(f'{key}: your clip {name} is not in {folder}')
        with open(path, 'rb') as fh:
            data = fh.read()
        try:
            ver, skel, _secs = anim_head(data)
        except (ValueError, struct.error, UnicodeDecodeError):
            raise uc.Problem(f'{key}: {name} is not an animation file')
        if ver != 7:
            raise uc.Problem(f"{key}: {name} is a version {ver} animation file; Pharaoh's are version 7")
        same = {skel, template['skeleton']} <= SAME_BONES   # D10 P1 (separate AI): CA mixes the two in its rows
        if skel != template['skeleton'] and not same:
            raise uc.Problem(f"{key}: {name} moves the {skel} skeleton; the clip it replaces (slot {slot}) moves "
                             f"{template['skeleton']}")
        game_dir = f"animations/battle/{template['skeleton']}/{key}"
        game_path = f"{game_dir}/{re.sub(r'[^a-z0-9_.]', '_', name.lower())}"
        role = (infos.get(name) or {}).get('role')
        info_n, seated = infos.get(name, {}), False
        if mount and files is not None:   # D10 P2b (separate AI "cavalry", unit_rider.py): seated on CA's rider clip
            try:
                data, info_n, seated = unit_rider.seat_for_slot(files, key, name, data, template, slot, info_n,
                                                                log if log is not None else {})
            except unit_horsearcher.KeepCA as why:   # round 8 (separate AI "horsearcher"): a rider shot that can't be fitted
                unit_horsearcher.keep_note(log if log is not None else {}, name, slot, str(why))
                kept_ca = True
                continue
            if seated:
                game_path = game_path[:-5] + f'_slot{slot}.anim'
                unit_rider.SEATED.add(game_path)
        if files is not None and role in ('walk', 'run') and not seated and files.exists(template['anim']):   # A1: CA's pace
            ours_m, ours_s = _travel(data)
            ca_m, ca_s = _travel(files.read(template['anim']))
            if ours_m > 0.2 and ours_s > 0 and ca_m > 0.2 and ca_s > 0:
                ours_v, ca_v = ours_m / ours_s, ca_m / ca_s
                if abs(ours_v / ca_v - 1) > SPEED_TOLERANCE:
                    data = retimed(data, ours_m / ca_v)
                    game_path = game_path[:-5] + f'_slot{slot}.anim'
                    (log if log is not None else {}).setdefault('notes', []).append(
                        f"Animations: {name[:-5]} in slot {slot} played at {ca_v:.2f} m/s like CA's "
                        f"{clip_name(template['anim'])} (it travels {ours_v:.2f} m/s as made)")
        deg = (turn.get(name) if isinstance(turn, dict) else turn) if turn is not None else None
        if deg and abs(float(deg)) >= 0.5:   # D10 P1 (separate AI, chariot2): faced to CA's direction for this slot
            data = turned(data, float(deg))
            if not game_path.endswith(f'_slot{slot}.anim'):
                game_path = game_path[:-5] + f'_slot{slot}.anim'
        if slot in unit_missile.MOVING_SLOTS:   # D6 round 5 (separate AI, missile3): fire while moving stays in place
            data, game_path = unit_missile.held_in_place(data, game_path, slot, name, log if log is not None else {})
        out[game_path] = data
        row = dict(template, anim=game_path)
        if files is not None:
            stem = re.sub(r'[^a-z0-9_]', '_', name.lower()[:-5] if name.lower().endswith('.anim') else name.lower())
            fields, got = _timing(files, key, template, slot, game_dir, stem, data, info_n, log if log is not None else {})
            row.update(fields)
            row['weapon_bone'] = _weapon_mask(row['weapon_bone'], infos.get(name, {}).get('weapon'))   # D1
            out.update(got)
        rows.append(row)
    if kept_ca and not rows:   # round 8 (separate AI "horsearcher"): none of yours fitted: CA's clip stays
        rows.append(dict(template))
    return rows, out


# ---------------------------------------------------------------- your clips fill the table (roadmap A1, v0.7.0)

SPECIAL = ('moving', 'jump', 'projectile', 'burning', 'land', 'walk_death', 'run_death', 'sandstorm', 'dramatic',
           'flag', 'shield', 'react', 'shattered')
FALL_TO_DEATH = {'back': 'front', 'forward': 'back', 'left': 'right', 'right': 'left'}   # hit from the front: falls back


def _plain(a, word):
    """The action is plainly `word`: its label is the word (or a 'small'/'slow' variant) and none of its CA clips is a
    special kind (moving, jumping, burning, hit by a missile...)."""
    if not a['clips'] or any(x in a['clips'][0].lower() for x in SPECIAL):   # CA's main clip for the action
        return False
    return a['label'] in (word, f'{word} slow', f'small {word}')


def autofill(tables, base_key, clips):
    """Your clips (clips.json entries) to the copied unit's actions by role: {slot: spec}, plus plain lines for the
    page. Stand, walk, run, charge and attack replace CA's in every plain action of that kind; deaths go to the death
    actions on the side they fall from (a fall backwards = hit from the front)."""
    acts = tables.actions(base_key)
    if unit_rider.is_rider_table(tables, base_key):   # D10 P2b (separate AI "cavalry"): a horseman's rider slots
        return unit_rider.autofill(acts, clips)
    by_role = {}
    for c in clips:
        if c.get('role'):
            by_role.setdefault(c['role'], []).append(c)
    slots, lines = {}, []
    for role, title in (('stand', 'Standing'), ('walk', 'Walking'), ('run', 'Running'), ('charge', 'Charging'),
                        ('attack', 'Attacking'), (JUMP_ATTACK, 'Charge attacks (jumping)')):
        mine = by_role.get(role, [])
        if not mine:
            continue
        hit = [a for a in acts if (a['category'] == JUMP_ATTACK if role == JUMP_ATTACK else _plain(a, role))]   # D2
        for a in hit:
            slots[str(a['slot'])] = {'own': [c['file'] for c in mine], 'mode': 'replace'}
        if hit:
            lines.append(f"{title}: your {', '.join(c['name'] for c in mine)} instead of CA's clips in "
                         f"{len(hit)} action{'s' if len(hit) > 1 else ''}")
    for c in by_role.get('death', []):
        side = FALL_TO_DEATH.get(c.get('fall') or '')
        if not side:
            lines.append(f"Deaths: {c['name']} doesn't fall clearly one way, so it was left out")
            continue
        hit = [a for a in acts if a['label'] in (f'death {side}', f'small death {side}')
               and a['clips'] and not any(x in a['clips'][0].lower() for x in SPECIAL)]
        for a in hit:
            spec = slots.setdefault(str(a['slot']), {'own': [], 'mode': 'replace'})
            spec['own'].append(c['file'])
        if hit:
            lines.append(f"Deaths: {c['name']} (falls {c['fall']}) in the {len(hit)} 'hit from the {side}' death actions")
    unit_missile.autofill(acts, by_role, slots, lines)   # D6 (separate AI): fire and aim clips
    return slots, lines


# ---------------------------------------------------------------- walk and run at CA's pace (roadmap A1, v0.7.0)

SPEED_TOLERANCE = 0.03


def _travel(data):
    """(metres along the ground, seconds) of a clip's root."""
    import tw_anim
    a = tw_anim.read(data)
    fr = list(tw_anim.frames(a))
    if len(fr) < 2 or a['bones'][0][0] != 'animroot':
        return 0.0, 0.0
    t0, t1 = fr[0][0][0], fr[-1][0][0]
    return math.hypot(t1[0] - t0[0], t1[2] - t0[2]), (len(fr) - 1) / a['fps']


def _write_anim(skeleton, bones, frames, fps):
    """A version 7 .anim with every bone in every frame (the Unit Bridge add-on's layout)."""
    nb = len(bones)
    out = [struct.pack('<IIf', 7, 1, float(fps)), _wstr(skeleton), struct.pack('<I', 0),
           struct.pack('<f', (len(frames) - 1) / fps), struct.pack('<I', nb)]
    for name, parent in bones:
        out += [_wstr(name), struct.pack('<i', parent)]
    out += [struct.pack(f'<{nb}i', *range(nb)), struct.pack(f'<{nb}i', *range(nb)), struct.pack('<II', 0, 0),
            struct.pack('<iii', nb, nb, len(frames))]
    for fr in frames:
        out.append(struct.pack(f'<{3 * nb}f', *[c for i in range(nb) for c in fr[i][0]]))
        qs = []
        for i in range(nb):
            q = fr[i][1]
            n = math.sqrt(sum(c * c for c in q)) or 1.0
            qs += [int(round(max(-1.0, min(1.0, c / n)) * 32767)) for c in q]
        out.append(struct.pack(f'<{4 * nb}h', *qs))
    return b''.join(out)


def _nlerp(a, b, t):
    if sum(x * y for x, y in zip(a, b)) < 0:
        b = tuple(-x for x in b)
    q = tuple(x + (y - x) * t for x, y in zip(a, b))
    n = math.sqrt(sum(c * c for c in q)) or 1.0
    return tuple(c / n for c in q)


def retimed(data, seconds):
    """The clip played over `seconds` instead of its own length, at its own frame rate (linear in time; a loop stays
    a loop, since its first and last frames stay where they are)."""
    import tw_anim
    a = tw_anim.read(data)
    fr = list(tw_anim.frames(a))
    fps = a['fps']
    n_new = max(2, int(round(seconds * fps)) + 1)
    nb = len(a['bones'])
    out = []
    for k in range(n_new):
        x = k * (len(fr) - 1) / (n_new - 1)
        i = min(int(x), len(fr) - 2)
        t = x - i
        out.append({b: (tuple(p + (q - p) * t for p, q in zip(fr[i][b][0], fr[i + 1][b][0])),
                        _nlerp(fr[i][b][1], fr[i + 1][b][1], t)) for b in range(nb)})
    return _write_anim(a['skeleton'], a['bones'], out, fps)


# ---------------------------------------------------------------- D10 P1 (separate AI, chariot2): turned clips
# Added 8 Dec 2026 by a separate AI (Claude, builder "chariot2"), not by this toolkit's author. Design:
# docs/designs/d10-chariots-and-mounts.md, "Build notes, round 5". A chariot crewman fires (or thrusts his spear) in
# four directions, one CA clip each; one clip of yours is turned to each. CA's rows name humanoid01 or humanoid01s
# (the same bones) and CA itself plays humanoid01 clips from humanoid01s rows, so either is accepted for the other.
SAME_BONES = {'humanoid01', 'humanoid01s'}


def turned(data, deg):
    """The clip with the soldier turned about the up axis by deg degrees (positive turns forward, +z, toward +x, the
    soldier's right): every bone hung on animroot turns about the root, which stays (as the Unit Bridge add-on's
    clip_checks.turn_about_up). Same bones and frame rate; every bone in every frame."""
    import tw_anim
    a = tw_anim.read(data)
    bind = unit_missile._bind()   # bones a CA file leaves out are at humanoid01's bind pose; written out in full
    fr = list(tw_anim.frames(a, [(tuple(bind[n][0]), tuple(bind[n][1])) if n in bind else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
                                 for n, _p in a['bones']]))
    names = [n for n, _p in a['bones']]
    root = names.index('animroot') if 'animroot' in names else 0
    kids = [i for i, (_n, p) in enumerate(a['bones']) if p == root]
    h = math.radians(deg) / 2.0
    y1, w1 = math.sin(h), math.cos(h)
    c, s_ = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    out = []
    for f in fr:
        g = dict(enumerate(f)) if not isinstance(f, dict) else dict(f)
        for i in kids:
            (tx, ty, tz), (x2, y2, z2, w2) = g[i]
            g[i] = ((c * tx + s_ * tz, ty, -s_ * tx + c * tz),
                    (w1 * x2 + y1 * z2, w1 * y2 + y1 * w2, w1 * z2 - y1 * x2, w1 * w2 - y1 * y2))
        out.append(g)
    return _write_anim(a['skeleton'], a['bones'], out, a['fps'])


def changes(u):
    return bool(((u.get('anim') or {}).get('slots')))


def build(gdb, files, tables, u, rows, log):
    """The unit's own table. Returns (bin entry, {.frg path: bytes}) and sets rows (battle_animations_table row, the
    unit's man_animation)."""
    spec = u.get('anim') or {}
    chosen = {int(k): v for k, v in (spec.get('slots') or {}).items()}
    if not chosen:
        return None, {}, {}
    key = u['key'].lower()
    land = [r for r in rows.get('land_units', []) if r.get('key') == u['key']]
    if not land:
        raise uc.Problem(f'{key}: no land_units row to give its own animations to')
    base_key = (land[0].get('man_animation') or '').lower()
    if base_key not in tables.entries:
        raise uc.Problem(f"{key}: its animations ({base_key or 'none'}) are not in the game's animation tables")
    if key in tables.entries or key in gdb.keys_of('battle_animations_table', 'key'):
        raise uc.Problem(f'animations: the game already has an animation table called {key}; give the unit another key')
    base = tables.entries[base_key]
    f = tables.frg(base_key)
    new_rows = list(f['rows'])
    notes, own_files = [], {}
    infos = None   # your clips.json, read when an action takes your clips
    for slot, c in sorted(chosen.items()):
        own = c.get('own')
        if own:   # step B1: the unit's own clips
            names = [own] if isinstance(own, str) else list(own)
            had = [r for r in new_rows if r['slot'] == slot]
            if not had:
                raise uc.Problem(f"{key}: its table has no clip in slot {slot} to take the hand poses and sounds from; "
                                 "give your clips to an action it already has")
            if infos is None:
                infos = {c['file']: c for c in own_clips(spec.get('clips') or '')['clips']}
            src, got = _own_rows(key, spec.get('clips') or '', names, had[0], slot, files, infos, log,
                                 turn=c.get('turn'),   # turn: D10 P1 (separate AI, chariot2), chariot crew directions
                                 mount=base.get('mount') or '')   # D10 P2b (separate AI "cavalry")
            own_files.update(got)
            mode = c.get('mode') or 'replace'
            if mode == 'replace':
                new_rows = [r for r in new_rows if r['slot'] != slot]
            new_rows += src
            notes.append(f"{slot_label(slot, clip_name(had[0]['anim']))}: your {', '.join(clip_name(n) for n in names)} "
                         f"{'instead of' if mode == 'replace' else 'added to'} its {len(had)} clip(s)")
            continue
        src_key = (c.get('from') or '').lower()
        if src_key not in tables.entries:
            raise uc.Problem(f'{key}: no animation table {src_key} in the game')
        if tables.entries[src_key]['skeleton'] != base['skeleton']:
            raise uc.Problem(f"{key}: {src_key} plays on {tables.entries[src_key]['skeleton']}, the unit on "
                             f"{base['skeleton']}")
        src = [dict(r) for r in tables.frg(src_key)['rows'] if r['slot'] == slot]
        if not src:
            raise uc.Problem(f'{key}: {src_key} has no clips for that action (slot {slot})')
        for r in src:
            if not files.exists(r['anim']):
                raise uc.Problem(f"{key}: the clip {r['anim']} is not in the game's packs")
        mode = c.get('mode') or 'replace'
        had = [r for r in new_rows if r['slot'] == slot]
        if mode == 'replace':
            new_rows = [r for r in new_rows if r['slot'] != slot]
        new_rows += src
        notes.append(f"{slot_label(slot, clip_name((had or src)[0]['anim']))}: "
                     f"{'instead of' if mode == 'replace' else 'added to'} its {len(had)} clip(s), {len(src)} from {src_key}")
    frg = dict(f, rows=new_rows)
    frg['min'] = min(f['min'], *(r['slot'] for r in new_rows))
    frg['max'] = max(f['max'], *(r['slot'] for r in new_rows))
    data = write_frg(frg)
    if read_frg(data)['rows'] != new_rows:
        raise uc.Problem('animations: the new fragment does not read back the same')
    GENERATED[key] = data
    entry = dict(base, name=key)
    bat = next((r for r in gdb.table('battle_animations_table')['rows'] if r.get('key') == base_key), None)
    row = dict(bat) if bat else {'key': key, 'skeleton': base['skeleton']}
    row['key'] = key
    rows.setdefault('battle_animations_table', []).append(row)
    for r in land:
        r['man_animation'] = key
    log.setdefault('notes', []).append(f"Animations: its own table {key} (from {base_key}): " + '; '.join(notes))
    OWN_FILES.update(own_files)
    return entry, {f'animations/animation_tables/{key}.frg': data}, own_files


def pack(mod, ver, entries, frgs):
    """The mod's animpack, with its .bin listing the units' own tables."""
    if not entries:
        return {}
    name = f'animations/animation_tables/{mod.lower()}_tables'
    files = {f'{name}.bin': write_bin(ver, entries)}
    files.update(frgs)
    return {f'{name}.animpack': write_animpack(files)}
