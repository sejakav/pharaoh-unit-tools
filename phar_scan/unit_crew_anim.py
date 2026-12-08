"""Chariot crew with their own animations (roadmap D10, part P1): a crew role's own animation table, filled from the
user's clips, built like a foot unit's (unit_anim.py).

Written 8 Dec 2026 by a separate AI (Claude, builder "chariot2"), not by this toolkit's author. Design:
docs/designs/d10-chariots-and-mounts.md, "Build notes, round 5". Untested in game.

What was measured (CA's animation tables; the samples in ca_samples):
  * A crew table (hu1_wm_chariot01_<whip, sword_and_bow, sword_and_bow2, spear, javelin, shield>) is CA's foot set
    plus the crewman's own slots, exactly the rows whose clip is under animations/battle/humanoid01/rider/chariot01/:
    stand 1 and idles 32-36 for every role; fire 2311 / 2314 / 2317 / 2320 for the bow and javelin men; attacks
    565-568 for the spearman; shield up 1598 and its idles 1604-1606 for the shield bearer.
  * The four fire slots shoot four ways. Where CA's arrow leaves (FIRE_POS), seen from the root (0 = forward,
    + = the soldier's right): bow 12 / -54 / 86 / -163 degrees, javelin 1 / -71 / 81 / -167. The spear's blows land at
    37 / 28 / -176 / -79 degrees, 1.8-2.9 m out. So one clip of the user's, made shooting forward, is turned to each
    direction (unit_anim.turned) before its timing is fitted on its release (D6) or its blow (D3).

Use my clips for a crew role (autofill): stand clips go to the stand, those named idle to the idles, those named
shield / block / guard to the shield-up actions; fire clips to the four fire directions; attack clips to the spear's
four attacks. Everything else (deaths, falls, the foot set) keeps CA's clips. The role's table is a copy of its CA
table under <unit key>_<role>, in the mod's own animpack; unit_chariot.apply points the role's copied personality at it.
"""
import math
import re

import unit_creator as uc
import unit_anim as uanim
import unit_chariot as uchar
import anim_meta

CREW_DIR = '/rider/chariot01/'
SHIELD_WORDS = ('shield', 'block', 'guard', 'brace', 'cover', 'defend')
TRAVELS = ('forward', 'backward', 'sideways')
SIDES = ((22.5, 'front'), (67.5, 'front-right'), (112.5, 'right'), (157.5, 'back-right'), (202.5, 'back'),
         (247.5, 'back-left'), (292.5, 'left'), (337.5, 'front-left'), (360.1, 'front'))


def side(deg):
    """A bearing (degrees, + to the right) in a word: front, front-right, right ... front-left."""
    d = deg % 360.0
    return next(w for lim, w in SIDES if d < lim)


def _bearing(v):
    return math.degrees(math.atan2(v[0], v[2]))


def _norm(deg):
    return (deg + 180.0) % 360.0 - 180.0


FOOT_IDLES = ('stand idle', 'combat idle')   # round 7 (realdata): a foot table's idles a crewman can play standing


def _foot_rows(tables, table):
    """Round 7 (separate AI, builder "realdata"): the rows of a FOOT soldier's table that a crewman standing on the
    chariot plays: the stand (slot 1), the standing and combat idles, and the standing attacks (not moving, jumping or
    charging). Measured: the oxen chariot's three swordsmen are crew on hu1_basic_sword_and_shield (the editor's
    read-out of the real tables, 8 Dec 2026); its actions in CA's sample tables: stand 1, stand idles 32-41, combat
    idles 482-496, attacks 505-514."""
    keep = set()
    for a in tables.actions(table):
        if a['slot'] == 1 or (a['slot'] < 1000 and a['label'] in FOOT_IDLES) or \
                (a['category'] == 'attack' and a['label'] == 'attack'):
            keep.add(a['slot'])
    return [r for r in tables.frg(table)['rows'] if r['slot'] in keep]


def crew_actions(tables, files, table):
    """The crewman's own actions of a CA crew table: [{slot, kind, clips, bearing}], kind one of stand, idle,
    shield_up, fire, attack; bearing (degrees, fire and attack only) from CA's timing file, None if unreadable.
    A crewman on a foot soldier's table (round 7): its stand, idles and standing attacks."""
    if uchar.foot_table(table):
        rows = _foot_rows(tables, table)
    else:
        rows = [r for r in tables.frg(table)['rows'] if CREW_DIR in r['anim'].replace('\\', '/').lower()]
    by = {}
    for r in rows:
        by.setdefault(r['slot'], []).append(r)
    out = []
    for slot, rs in sorted(by.items()):
        first = rs[0]
        names = [uanim.clip_name(r['anim']) for r in rs]
        kind, bearing = None, None
        m = None
        if first.get('meta') and files.exists(first['meta']):
            try:
                m = anim_meta.read(files.read(first['meta']))
            except Exception:   # an unreadable timing file: the action is still listed, without a direction
                m = None
        shots, blows = (anim_meta.fires(m), anim_meta.impacts(m)) if m else ([], [])
        if shots:
            kind, bearing = 'fire', _bearing(anim_meta.vector(shots[0][1]))
        elif blows:
            kind, bearing = 'attack', _bearing(anim_meta.vector(blows[0][1]))
        elif 'shield_up' in names[0].lower():
            kind = 'shield_up'
        elif slot == 1:
            kind = 'stand'
        elif 'attack' in names[0].lower() or 'fire' in names[0].lower():   # a shot or blow whose timing can't be read
            kind = 'fire' if table_kind(table) in ('bow', 'javelin') else 'attack'
        else:
            kind = 'idle'
        out.append({'slot': slot, 'kind': kind, 'clips': names, 'bearing': None if bearing is None else round(bearing, 1)})
    return out


def table_kind(table):
    """bow, javelin, spear, shield or whip from a crew table's name."""
    t = (table or '').lower()
    for k, words in (('bow', ('bow',)), ('javelin', ('javelin',)), ('spear', ('spear',)), ('shield', ('shield',)),
                     ('whip', ('whip',))):
        if any(w in t for w in words):
            return k
    return ''


def _shot_deg(c):
    """Where your fire clip shoots (degrees from forward, + right): clips.json's checks (the add-on measured it at
    export, after any Face the Shot Forward turn), else straight ahead."""
    shot = ((c.get('checks') or {}).get('missile') or {}).get('shot') or {}
    try:
        return float(shot.get('deg')) if shot.get('deg') is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


def _shield_up(name):
    """A shield-up clip by its name. Coordinator (separate AI), build check of 8 Dec: Mixamo's pack names every clip
    'sword_and_shield_...', so the bare word shield made every stand clip a shield-up clip and a crewman got none of
    your stands or idles. The weapon set's name is taken off before the words are looked for."""
    n = re.sub(r'(sword|spear|axe|mace|club|khopesh|javelin)?_?and_shield', '', (name or '').lower())
    return any(w in n for w in SHIELD_WORDS)


def autofill(tables, files, table, clips):
    """Your clips (clips.json entries) to a crew role's own actions: ({slot: spec}, plain lines). Only the crewman's
    own actions are filled; a fire or attack clip goes into each direction turned to face it."""
    acts = crew_actions(tables, files, table)
    slots, lines = {}, []
    if not acts:
        return slots, [f"{table} has no chariot crew actions, so your clips were left out"]
    usable, moving = [], []
    for c in clips:
        if c.get('role') in ('stand', 'fire', 'attack') and c.get('direction') in TRAVELS and not c.get('attached'):
            moving.append(c['name'])
        else:
            usable.append(c)
    by_role = {}
    for c in usable:
        if c.get('role'):
            by_role.setdefault(c['role'], []).append(c)
    stands = by_role.get('stand', [])
    shield = [c for c in stands if _shield_up(c['name'])]
    rest = [c for c in stands if c not in shield]
    idles = [c for c in rest if 'idle' in c['name'].lower()]
    plain = [c for c in rest if c not in idles] or idles
    used = []

    def put(kind, mine, title):
        hit = [a for a in acts if a['kind'] == kind]
        if not mine or not hit:
            return 0
        for a in hit:
            slots[str(a['slot'])] = {'own': [c['file'] for c in mine], 'mode': 'replace'}
        used.extend(c for c in mine if c not in used)
        lines.append(f"{title}: your {', '.join(c['name'] for c in mine)} instead of CA's clips in {len(hit)} "
                     f"action{'s' if len(hit) > 1 else ''}")
        return len(hit)

    put('stand', plain, 'Standing on the chariot')
    if not put('idle', idles, 'Idles') and plain and any(a['kind'] == 'idle' for a in acts):
        lines.append("Idles: CA's kept (a stand clip with idle in its name would go there)")
    put('shield_up', shield, 'Shield up')
    attacks = 'Attacks' if uchar.foot_table(table) else 'Spear attacks'   # round 7 (realdata): a foot table's blows
    for kind, role, title, what in (('fire', 'fire', 'Shooting', 'where CA\'s shot leaves'),
                                    ('attack', 'attack', attacks, 'where CA\'s blow lands')):
        mine = by_role.get(role, [])
        hit = [a for a in acts if a['kind'] == kind]
        if not mine or not hit:
            continue
        ways = []
        for a in hit:
            turn = {}
            for c in mine:
                ours = _shot_deg(c) if kind == 'fire' else 0.0
                turn[c['file']] = round(_norm((a['bearing'] or 0.0) - ours), 1) if a['bearing'] is not None else 0.0
            slots[str(a['slot'])] = {'own': [c['file'] for c in mine], 'mode': 'replace', 'turn': turn}
            ways.append(f"{side(a['bearing'])} ({a['bearing']:.0f} deg)" if a['bearing'] is not None else
                        f"slot {a['slot']} (not turned: CA's timing file could not be read)")
        used.extend(c for c in mine if c not in used)
        lines.append(f"{title} in {len(hit)} direction{'s' if len(hit) > 1 else ''}: your "
                     f"{', '.join(c['name'] for c in mine)}, turned to face {what}: {', '.join(ways)}")
    if by_role.get('fire') and not any(a['kind'] == 'fire' for a in acts):
        lines.append("Shooting: this crewman doesn't shoot, so your fire clips were left out")
    if by_role.get('attack') and not any(a['kind'] == 'attack' for a in acts):
        lines.append("Attacks: this crewman has no attacks of his own on the chariot, so your attack clips were left out")
    if moving:
        lines.append(f"Left out, they travel: {', '.join(moving)} (a crewman stands on the chariot)")
    loose = [c['name'] for c in used if not c.get('attached')]
    if loose:
        lines.append(f"{', '.join(loose)} {'was' if len(loose) == 1 else 'were'} made for a foot soldier in Blender; "
                     "they are used, but set Who moves to Chariot crew in the Unit Bridge add-on and export them again, "
                     "so they can't drift off the chariot")
    kept = len({a['slot'] for a in acts} - {int(k) for k in slots})
    if slots:
        lines.append(f"Everything else (deaths, falls, the on-foot actions{', ' + str(kept) + ' crew actions' if kept else ''}) "
                     "keeps CA's clips")
    return slots, lines


def role_table(gdb, personality):
    """The CA animation table of one crew role of a game unit (its battle_personalities row)."""
    p = next((r for r in gdb.table('battle_personalities')['rows'] if r.get('key') == personality), None)
    if p is None:
        raise uc.Problem(f'animations: no crew role {personality} in the game')
    return (p.get('man_animations_table') or '').lower()


def build(gdb, files, tables, u, rows, log):
    """The crew roles' own tables (after unit_chariot.apply made their personality copies): [(bin entry, {.frg path:
    bytes}, {.anim path: bytes})], one per role with your clips."""
    anims = uchar.anim_wanted(u)
    if not anims:
        return []
    out = []
    for p, _short, rk, label in uchar.role_keys(gdb, u):
        spec = anims.get(p['key'])
        if not spec:
            continue
        mine = next((r for r in rows.get('battle_personalities', []) if r.get('key') == rk), None)
        if mine is None or (mine.get('man_animations_table') or '').lower() != rk.lower():
            raise uc.Problem(f"{u['key']}: the {label.lower()}'s own record was not made, so his clips can't be used")
        table = (p.get('man_animations_table') or '').lower()
        if table not in tables.entries:
            raise uc.Problem(f"{u['key']}: the {label.lower()}'s animations ({table or 'none'}) are not in the game's "
                             "animation tables")
        sub = {'key': rk, 'anim': {'clips': spec.get('clips') or '', 'slots': spec.get('slots') or {}}}
        sub_rows = {'land_units': [{'key': rk, 'man_animation': table}]}   # unit_anim.build's way in; thrown away
        sub_log = {}
        entry, frgs, own = uanim.build(gdb, files, tables, sub, sub_rows, sub_log)
        if entry is None:
            continue
        rows.setdefault('battle_animations_table', []).extend(sub_rows.get('battle_animations_table', []))
        log.setdefault('notes', []).extend(f"{label}: {re.sub(r'^Animations: ', '', n)}" for n in sub_log.get('notes', []))
        out.append((entry, frgs, own))
    return out
