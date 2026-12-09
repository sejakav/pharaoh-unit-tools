"""Sounds and voices of a new unit: whose voice it has, what it says when selected, and the sounds of its body, weapons,
armour, shield and mount, chosen from CA's own units in plain words, with an automatic default.

Written 8 Dec 2026 by a separate AI (Claude, builder "sounds", round 10), not by this toolkit's author.
Design: docs/designs/sounds.md. Untested in game.

How Pharaoh wires a unit's sounds (schema_ph_dyn.ron; values measured in the Assembly Kit's tables):
  - the clips' .snd.meta files say only WHEN (generic events: Footstep_Walk_Humanoid, Melee_Weapon_Whoosh...); the
    editor already copies and retimes them with your clips (unit_anim, anim_meta);
  - WHICH sound plays is a switch set from the unit's tables:
      voice lines          main_units.audio_voiceover_actor_group (+ _leader, audio_voiceover_culture, _override)
      the selection line   land_units.selection_vo ("battle_vo_order_sel_spears" on spearmen, ..._axes on axemen)
      body (steps, cries)  battle_entities.audio_entity_type      (land_units.man_entity)
      weapon swings, hits  melee_weapons.audio_type               (land_units.primary_melee_weapon)
      missile release      missile_weapons.audio_type             (land_units.primary_missile_weapon)
      armour               unit_armour_types.audio_type           (land_units.armour)
      shield               unit_shield_types.audio_type           (land_units.shield)
      mount armour         mounts.audio_armour_type               (land_units.mount)
A copied unit keeps all of these (clone_unit copies main_units and land_units whole and shares the rest). This module
lets the spec choose each ("sound": {...}), changes the weapon sounds and a weapon-specific selection line when the
unit's weapon kind changes, and warns when sounds and weapon don't match. Shared records get an own copy under the
unit's key, as stats edits do; nothing of CA's changes.
"""
import collections
import re

import unit_creator as uc

VOICE_FIELDS = ('audio_voiceover_actor_group', 'audio_voiceover_actor_group_leader', 'audio_voiceover_culture',
                'audio_voiceover_culture_override')
# sound -> (shared table, its sound field, the land_units field that points at it, the audio table it names)
LINKS = {'body': ('battle_entities', 'audio_entity_type', 'man_entity', 'audio_entity_types'),
         'weapon': ('melee_weapons', 'audio_type', 'primary_melee_weapon', 'audio_melee_weapon_types'),
         'missile': ('missile_weapons', 'audio_type', 'primary_missile_weapon', 'audio_missile_weapon_types'),
         'armour': ('unit_armour_types', 'audio_type', 'armour', 'audio_armour_types'),
         'shield': ('unit_shield_types', 'audio_type', 'shield', 'audio_shield_types'),
         'mount': ('mounts', 'audio_armour_type', 'mount', 'audio_armour_types')}
ROWS = (('voice', 'Voice', 'what its soldiers say in battle and in the campaign'),
        ('line', 'Selection line', 'what is said when you click the unit'),
        ('body', 'Body', 'footsteps, grunts and death cries'),
        ('weapon', 'Weapon', 'swings and hits'),
        ('missile', 'Missile', 'the sound of shooting or throwing'),
        ('armour', 'Armour', 'armour moving and being hit'),
        ('shield', 'Shield', 'blows on the shield'),
        ('mount', 'Mount armour', "the horse's or chariot team's armour"))
KEYS = tuple(k for k, _, _ in ROWS)

# weapon kinds, from words in CA's keys (phar_spear_tier_3, hu1_basic_2handed_axe, battle_vo_order_sel_axes)
MELEE = (('2h_spear', ('2h_spear', '2handed_spear'), 'a two-handed spear'),
         ('2h_axe', ('2h_axe', '2handed_axe', '2hax'), 'a two-handed axe'),
         ('2h_club', ('2h_club', '2handed_club', '2handed_hammer', '2h_hammer', '2h_mace'), 'a two-handed club'),
         ('spear', ('spear', 'lance', 'pike'), 'a spear'),
         ('axe', ('axe',), 'an axe'),
         ('club', ('club', 'mace', 'hammer'), 'a club or mace'),
         ('sword', ('sword', 'khopesh', 'dirk', 'dagger', 'sws'), 'a sword or khopesh'))
MISSILE = (('bow', ('bow', 'longbow', 'archer', 'composite'), 'a bow'),
           ('sling', ('sling', 'slinger'), 'a sling'),
           ('javelin', ('javelin', 'harpoon'), 'javelins'))
PLAIN = {k: p for k, _, p in MELEE + MISSILE}
SAME_SOUND = {'2h_spear': 'spear', '2h_axe': 'axe', '2h_club': 'club'}   # kinds whose sounds may stand in for another
GENERIC_LINE = 'battle_vo_order_sel_gen'

CULTURES = {'egy': 'Egyptian', 'hit': 'Hittite', 'can': 'Canaanite', 'sea': 'Sea Peoples', 'mes': 'Mesopotamian',
            'nub': 'Nubian', 'des': 'desert', 'achaean': 'Achaean', 'trojan': 'Trojan', 'amazon': 'Amazon',
            'mycenaean': 'Mycenaean', 'wilusian': 'Wilusian', 'assyrian': 'Assyrian', 'babylonian': 'Babylonian',
            'peleset': 'Peleset', 'sherden': 'Sherden', 'aegean': 'Aegean', 'thracian': 'Thracian',
            'egyptian': 'Egyptian', 'hittite': 'Hittite', 'canaanite': 'Canaanite', 'nubian': 'Nubian',
            'mesopotamian': 'Mesopotamian', 'native': "local troops'", 'mth': 'monster'}


def noun(kind):
    """'2h_axe' -> 'two-handed axe' (PLAIN without its article)."""
    p = PLAIN.get(kind, kind)
    return p[2:] if p.startswith('a ') else p[3:] if p.startswith('an ') else p


def _tokens(text):
    return [t for t in re.split(r'[^a-z0-9]+', (text or '').lower()) if t]


def kind_of(text, kinds=MELEE):
    """The weapon kind named in a key ('phar_2h_axe_tier_4' -> '2h_axe', 'battle_vo_order_sel_spears' -> 'spear',
    'hu1_basic_sword_and_longbow' -> 'sword' in MELEE, 'bow' in MISSILE), '' if none: the first named, a longer
    name winning at the same place."""
    toks = _tokens(text)
    best = None
    for kind, words, _ in kinds:
        for w in words:
            wt = _tokens(w)
            n = len(wt)
            for i in range(len(toks) - n + 1):
                last = toks[i + n - 1]
                if toks[i:i + n - 1] == wt[:-1] and last in (wt[-1], wt[-1] + 's', wt[-1] + 'es'):
                    if best is None or (i, -n) < best[0]:
                        best = ((i, -n), kind)
                    break
    return best[1] if best else ''


def _humanize(key, drop=()):
    toks = [t for t in _tokens(key) if t not in drop]
    return ' '.join(toks) or key


def _rows(gdb, t):
    try:
        return gdb.table(t)['rows']
    except Exception:   # a table the game (or a fake) does not have
        return []


def _has(gdb, t):
    by = getattr(gdb, 'by_table', None)
    return bool(by.get(t)) if isinstance(by, dict) else bool(_rows(gdb, t))


# ---------------------------------------------------------------- plain words

def voice_label(main):
    g = main.get('audio_voiceover_actor_group') or ''
    toks = _tokens(g)
    toks = toks[3:] if toks[:3] == ['vo', 'actor', 'group'] else toks
    toks = [t for t in toks if t not in ('phar', 'troy', 'rem')]
    who = ' '.join(CULTURES.get(t, t) for t in toks if t not in ('units', 'genheroes', 'genhero', 'default', 'deafult'))
    if 'units' in toks:
        who = (who + ' soldiers').strip()
    elif 'genheroes' in toks or 'genhero' in toks:
        who = (who + ' generals').strip()
    c = main.get('audio_voiceover_culture_override') or main.get('audio_voiceover_culture') or ''
    ct = [t for t in _tokens(c) if t not in ('vo', 'culture', 'phar')]
    speech = 'no culture' if ct in ([], ['none']) else ' '.join(CULTURES.get(t, t.capitalize()) for t in ct) + ' speech'
    return f"{who or g or 'no voice'}, {speech}"


def line_label(v):
    toks = _tokens(v)
    toks = toks[4:] if toks[:4] == ['battle', 'vo', 'order', 'sel'] else toks
    if toks == ['gen']:
        return 'a plain line (no weapon named)'
    if toks == ['unit', 'name']:
        return 'its unit name'
    return 'says "' + ' '.join(toks) + '"' if toks else (v or 'none')


def body_label(v):
    t = _tokens(v)
    if not t or t == ['none']:
        return 'none'
    who = ('woman' if 'female' in t else 'man' if 'male' in t or 'human' in t else
           'horse' if 'horse' in t else 'camel' if 'camel' in t else _humanize(v, ('phar', 'troy')))
    extra = [w for w in t if w in ('hero', 'rider', 'amazon', 'giants', 'cyclops', 'minotaur')]
    game = ' (Pharaoh)' if t[0] == 'phar' else ' (Troy)' if t[0] == 'troy' else ''
    return who + (', ' + ', '.join(extra) if extra else '') + game


# ---------------------------------------------------------------- what CA's units have

class Catalog:
    """Every sound CA's units use, with the units that use it, read once from the game's tables."""

    def __init__(self, gdb, name=None):
        self.gdb = gdb
        self.name = name or (lambda key: key)
        self.mu = {r['unit']: r for r in _rows(gdb, 'main_units')}
        self.lu = {r['key']: r for r in _rows(gdb, 'land_units')}
        self.rec = {t: {r.get('key'): r for r in _rows(gdb, t)} for t, _, _, _ in LINKS.values()}
        self.users = {k: collections.defaultdict(list) for k in KEYS}   # sound -> value -> [unit keys]
        self.voice_rep = {}   # voice fields tuple -> first unit
        self.kinds = collections.defaultdict(collections.Counter)   # ('weapon', audio) -> Counter(kind of the weapons)
        self.line_kinds = collections.defaultdict(collections.Counter)   # melee kind -> Counter(weapon-specific lines)
        for u in sorted(self.mu, key=lambda k: (not k.startswith('phar_'), k)):
            m = self.mu[u]
            if m.get('caste') == 'hero' or m.get('land_unit') not in self.lu:
                continue
            l = self.lu[m['land_unit']]
            vt = tuple(m.get(f) or '' for f in VOICE_FIELDS)
            self.voice_rep.setdefault(vt, u)
            self.users['voice'][self.voice_rep[vt]].append(u)
            if l.get('selection_vo'):
                self.users['line'][l['selection_vo']].append(u)
            for snd, (t, f, lf, _a) in LINKS.items():
                r = self.rec[t].get(l.get(lf))
                if r is not None and r.get(f):
                    self.users[snd][r[f]].append(u)
                    if snd in ('weapon', 'missile'):
                        k = kind_of(r.get('key'), MELEE if snd == 'weapon' else MISSILE)
                        if k:
                            self.kinds[(snd, r[f])][k] += 1
            mk = self.unit_kind(u)
            lk = kind_of(l.get('selection_vo'), MELEE)   # a line naming the unit's own melee weapon ("axes" on axemen)
            if mk and lk and (lk == mk or SAME_SOUND.get(mk) == lk):
                self.line_kinds[mk][l['selection_vo']] += 1

    def unit_kind(self, unit, missile=False):
        """The weapon kind a CA unit fights (or shoots) with: its weapon record's name, else its animation table's."""
        m = self.mu.get(unit)
        l = self.lu.get((m or {}).get('land_unit'))
        if not l:
            return ''
        kinds = MISSILE if missile else MELEE
        w = self.rec['missile_weapons' if missile else 'melee_weapons'].get(
            l.get('primary_missile_weapon' if missile else 'primary_melee_weapon')) or {}
        if missile and not l.get('primary_missile_weapon'):
            return ''
        return (kind_of(w.get('key') or l.get('primary_missile_weapon' if missile else 'primary_melee_weapon'), kinds)
                or kind_of(w.get('melee_weapon_type'), kinds) or kind_of(l.get('man_animation'), kinds))

    def sound_kind(self, snd, value):
        """The weapon kind of a weapon or missile sound: most of CA's weapons that use it, else its own name."""
        c = self.kinds.get((snd, value))
        if c:
            return c.most_common(1)[0][0]
        return kind_of(value, MELEE if snd == 'weapon' else MISSILE)

    def best_for_kind(self, snd, kind):
        """The sound most of CA's weapons of this kind use ('' if none)."""
        c = collections.Counter()
        for (s, v), kinds in self.kinds.items():
            if s == snd and kinds.get(kind):
                c[v] += kinds[kind]
        return c.most_common(1)[0][0] if c else ''

    def line_for_kind(self, kind):
        c = self.line_kinds.get(kind)
        return c.most_common(1)[0][0] if c else ''

    def label(self, snd, value):
        if snd == 'voice':
            m = self.mu.get(value)
            return voice_label(m) if m else value
        if snd == 'line':
            return line_label(value)
        if snd == 'body':
            return body_label(value)
        if snd in ('weapon', 'missile'):
            k = self.sound_kind(snd, value)
            return f"{noun(k)} sounds ({value})" if k else _humanize(value)
        if snd in ('armour', 'shield', 'mount'):
            t, f, _lf, _a = LINKS[snd]
            vals = [r.get('armour_value') if snd == 'armour' else r.get('shield_defence_value') for r in self.rec[t].values()
                    if r.get(f) == value and isinstance(r.get('armour_value' if snd == 'armour' else 'shield_defence_value'), (int, float))]
            rng = (f", CA's {'armour' if snd == 'armour' else 'shields'} {min(vals):g}-{max(vals):g}" if vals and snd != 'mount' else '')
            return f"{_humanize(value)}{rng}"
        return value

    def options(self, snd, lord=None):
        """[{value, label, examples, units, troy}] for one sound, the most used first (Troy leftovers last)."""
        out = []
        for v, us in self.users[snd].items():
            if snd == 'voice' and lord is not None and (self.mu[v].get('caste') == 'lord') != lord:
                continue
            phar = [u for u in us if u.startswith('phar_')]
            ex = []
            for u in (phar or us):
                n = self.name(u)
                if n not in ex:
                    ex.append(n)
                if len(ex) == 3:
                    break
            out.append({'value': v, 'label': self.label(snd, v), 'examples': ex, 'units': len(us), 'troy': not phar})
        out.sort(key=lambda o: (o['troy'], -o['units'], o['label']))
        return out

    def current(self, unit):
        """The copied CA unit's own sounds: {sound: value}."""
        m = self.mu[unit]
        l = self.lu[m['land_unit']]
        vt = tuple(m.get(f) or '' for f in VOICE_FIELDS)
        cur = {'voice': self.voice_rep.get(vt, unit), 'line': l.get('selection_vo') or ''}
        for snd, (t, f, lf, _a) in LINKS.items():
            cur[snd] = (self.rec[t].get(l.get(lf)) or {}).get(f) or ''
        return cur


_CATALOGS = {}


def catalog(gdb, name=None):
    c = _CATALOGS.get(id(gdb))
    if c is None or c.gdb is not gdb:
        c = _CATALOGS[id(gdb)] = Catalog(gdb, name)
    if name:
        c.name = name
    return c


# ---------------------------------------------------------------- the new unit's weapon

def _attack_slots(tables, base_key, slots):
    """The slots of the unit's own table that are attacks (CA's clip there is named as an attack)."""
    import unit_anim as uanim
    out = set()
    try:
        rows = tables.frg(base_key)['rows']
    except Exception:
        return out
    for r in rows:
        if r['slot'] in slots and 'attack' in uanim.action_label(uanim.clip_name(r['anim'])):
            out.add(r['slot'])
    return out


def new_kind(cat, u, rows, tables=None):
    """(kind, why, copied kind) of the melee weapon the new unit fights with. Why is a plain phrase."""
    src = u.get('clone_from')
    was = cat.unit_kind(src) if src in cat.mu else ''
    land = (rows.get('land_units') or [{}])[0]
    src_land = cat.lu.get((cat.mu.get(src) or {}).get('land_unit')) or {}
    anim = u.get('anim') or {}
    slots = {int(k): v for k, v in (anim.get('slots') or {}).items()}
    if any(isinstance(v, dict) and v.get('own') for v in slots.values()) and anim.get('clips'):
        import unit_anim as uanim
        try:
            up = uanim.own_clips(anim['clips']).get('unit_preset')
        except Exception:
            up = None
        if up:
            k = kind_of((up.get('copy_from') or {}).get('table')) or kind_of(up.get('key')) or kind_of(up.get('label'))
            if k:
                return k, f"your clips are made for {up.get('label') or PLAIN[k]}", was
    froms = {s: (v.get('from') or '') for s, v in slots.items() if isinstance(v, dict) and v.get('from')}
    if froms and tables is not None:
        base = (src_land.get('man_animation') or '').lower()
        try:
            tabs = tables() if callable(tables) else tables
        except Exception:   # the game's animation tables can't be read: the attacks can't be told; the next sign decides
            tabs = None
        atk = _attack_slots(tabs, base, set(froms)) if tabs is not None else set()
        c = collections.Counter(kind_of(froms[s]) for s in atk if kind_of(froms[s]))
        if c:
            k = c.most_common(1)[0][0]
            t = next(froms[s] for s in atk if kind_of(froms[s]) == k)
            return k, f"its attacks come from {t}", was
    w = land.get('primary_melee_weapon')
    if w and w != src_land.get('primary_melee_weapon') and kind_of(w):
        return kind_of(w), f"its melee weapon is {w}", was
    return was, 'as the copied unit' if was else '', was


def new_missile_kind(cat, u):
    """(missile kind, why) from your clips' 'made for' weapon, else the copied unit's."""
    src = u.get('clone_from')
    was = cat.unit_kind(src, missile=True) if src in cat.mu else ''
    anim = u.get('anim') or {}
    if anim.get('clips') and any(isinstance(v, dict) and v.get('own') for v in (anim.get('slots') or {}).values()):
        import unit_anim as uanim
        try:
            up = uanim.own_clips(anim['clips']).get('unit_preset')
        except Exception:
            up = None
        if up:
            k = kind_of((up.get('copy_from') or {}).get('table'), MISSILE) or kind_of(up.get('key'), MISSILE)
            if k:
                return k, f"your clips are made for {up.get('label') or PLAIN[k]}"
    return was, 'as the copied unit'


# ---------------------------------------------------------------- the build

def _own(gdb, rows, snd, key, log):
    """The unit's own record behind a sound (made from CA's shared one if needed), or None if it has none."""
    t, _f, lf, _a = LINKS[snd]
    land = rows['land_units'][0]
    cur = land.get(lf)
    if not cur or (snd == 'shield' and cur == 'none'):   # CA's shieldless units name the record 'none'
        return None
    mine = next((r for r in rows.get(t, []) if r.get('key') == cur), None)
    if mine is not None:
        return mine
    src = next((r for r in _rows(gdb, t) if r.get('key') == cur), None)
    if src is None:
        raise uc.Problem(f"sounds: {t} '{cur}' not found in the game")
    used = {r.get('key') for r in _rows(gdb, t)} | {r.get('key') for r in rows.get(t, [])}
    nk = key if key not in used else f'{key}_{t}'
    while nk in used:
        nk += '_x'
    row = dict(src, key=nk)
    rows.setdefault(t, []).append(row)
    land[lf] = nk
    if t == 'missile_weapons':   # alternate projectiles belong to the weapon (as unit_creator._own_copy)
        for j in _rows(gdb, 'missile_weapons_to_projectiles'):
            if j.get('missile_weapon') == cur:
                rows.setdefault('missile_weapons_to_projectiles', []).append(dict(j, missile_weapon=nk))
    log.setdefault('own_copies', []).append(f"own copy of its {uc.LABELS.get(t, t.replace('_', ' '))} for its sounds "
                                            f"({cur}, shared by the game's units, is unchanged)")
    return row


def _value(rows, snd):
    t, f, lf, _a = LINKS[snd]
    cur = rows['land_units'][0].get(lf)
    mine = next((r for r in rows.get(t, []) if r.get('key') == cur), None)
    return cur, mine


def _known(gdb, cat, snd, v):
    if snd == 'voice':
        return v in cat.mu and cat.mu[v].get('caste') != 'hero'
    if snd == 'line':
        return v in cat.users['line']
    a = LINKS[snd][3]
    if _has(gdb, a):
        return v in {r.get('key') for r in _rows(gdb, a)}
    return v in cat.users[snd]


def wanted(u):
    return bool(u.get('clone_from')) and u.get('kind') != 'change'


def apply(gdb, u, rows, log, warns, tables=None, name=None):
    """Set the new unit's sounds in its rows (after the other builders: it reads the final weapon and mount).
    tables: the game's animation tables (or a function returning them), to tell attack actions taken from another
    table; optional."""
    if not wanted(u) or not rows.get('land_units') or not rows.get('main_units'):
        return
    cat = catalog(gdb, name)
    s = u.get('sound') or {}
    if not isinstance(s, dict):
        raise uc.Problem('sounds: the choice must be a list of sounds')
    bad = [k for k in s if k not in KEYS]
    if bad:
        raise uc.Problem(f"sounds: unknown sound(s) {', '.join(bad)}")
    key = u['key']
    main, land = rows['main_units'][0], rows['land_units'][0]
    notes = []
    for snd in KEYS:
        v = (s.get(snd) or '').strip() if isinstance(s.get(snd), str) else s.get(snd)
        if not v:
            continue
        if not _known(gdb, cat, snd, v):
            raise uc.Problem(f"sounds: '{v}' is not a {dict((k, l) for k, l, _ in ROWS)[snd].lower()} sound in the game")
        if snd == 'voice':
            for f in VOICE_FIELDS:
                if f in main or f in cat.mu[v]:
                    main[f] = cat.mu[v].get(f) or ''
            notes.append(f"voice: {voice_label(cat.mu[v])}, as {cat.name(v)}")
        elif snd == 'line':
            land['selection_vo'] = v
            notes.append(f"selection line: {line_label(v)}")
        else:
            row = _own(gdb, rows, snd, key, log)
            if row is None:
                raise uc.Problem(f"sounds: this unit has no {dict((k, l) for k, l, _ in ROWS)[snd].lower()} to give a sound to")
            row[LINKS[snd][1]] = v
            notes.append(f"{dict((k, l) for k, l, _ in ROWS)[snd].lower()}: {cat.label(snd, v)}")
    # automatic: follow a change of weapon kind
    kind, why, was = new_kind(cat, u, rows, tables)
    if kind and was and kind != was:
        if not s.get('weapon'):
            cur, mine = _value(rows, 'weapon')
            snd_now = (mine or cat.rec['melee_weapons'].get(cur) or {}).get('audio_type') or ''
            have = cat.sound_kind('weapon', snd_now)
            best = cat.best_for_kind('weapon', kind)
            if best and have != kind and best != snd_now:
                row = _own(gdb, rows, 'weapon', key, log)
                row['audio_type'] = best
                notes.append(f"weapon swings and hits of {PLAIN[kind]} ({best}), as {why}; "
                             f"the copied unit's were {cat.label('weapon', snd_now)}")
        if not s.get('line'):
            lk = kind_of(land.get('selection_vo'), MELEE + MISSILE)
            if lk and lk in dict((k, 1) for k, _, _ in MELEE) and lk != kind:
                nl = cat.line_for_kind(kind) or GENERIC_LINE
                notes.append(f"selection line: {line_label(nl)} instead of {line_label(land.get('selection_vo'))}, as {why}")
                land['selection_vo'] = nl
    mkind, mwhy = new_missile_kind(cat, u)
    mwas = cat.unit_kind(u.get('clone_from'), missile=True) if u.get('clone_from') in cat.mu else ''
    if mkind and mwas and mkind != mwas and not s.get('missile') and land.get('primary_missile_weapon'):
        cur, mine = _value(rows, 'missile')
        snd_now = (mine or cat.rec['missile_weapons'].get(cur) or {}).get('audio_type') or ''
        best = cat.best_for_kind('missile', mkind)
        if best and cat.sound_kind('missile', snd_now) != mkind and best != snd_now:
            row = _own(gdb, rows, 'missile', key, log)
            row['audio_type'] = best
            notes.append(f"missile sounds of {PLAIN[mkind]} ({best}), as {mwhy}")
    if notes:
        log.setdefault('notes', []).append('Sounds: ' + '; '.join(notes))
    warns += check(cat, u, rows, kind, why, mkind)


def check(cat, u, rows, kind, why, mkind=''):
    """Plain warnings when the sounds don't match the unit's weapon (never block a build)."""
    out = []
    key = u.get('key') or 'unit'
    land, main = rows['land_units'][0], rows['main_units'][0]
    cur, mine = _value(rows, 'weapon')
    snd = (mine or cat.rec['melee_weapons'].get(cur) or {}).get('audio_type') or ''
    sk = cat.sound_kind('weapon', snd)
    if kind and sk and sk != kind and SAME_SOUND.get(kind) != sk and SAME_SOUND.get(sk) != kind:
        out.append(f"{key}: it fights with {PLAIN[kind]} ({why}) but its weapon sounds are {cat.label('weapon', snd)}: "
                   f"pick {noun(kind)} sounds under Sounds and voices, or leave Weapon on Automatic")
    lk = kind_of(land.get('selection_vo'), MELEE + MISSILE)
    mk = {k for k, _, _ in MELEE}
    if kind and lk in mk and lk != kind and SAME_SOUND.get(kind) != lk and SAME_SOUND.get(lk) != kind:
        out.append(f"{key}: when selected it says {line_label(land.get('selection_vo'))[5:]} but it fights with "
                   f"{PLAIN[kind]}: pick another Selection line under Sounds and voices")
    if land.get('primary_missile_weapon'):
        mc, mm = _value(rows, 'missile')
        ms = (mm or cat.rec['missile_weapons'].get(mc) or {}).get('audio_type') or ''
        msk = cat.sound_kind('missile', ms)
        if mkind and msk and msk != mkind:
            out.append(f"{key}: it shoots with {PLAIN[mkind]} but its missile sounds are {cat.label('missile', ms)}")
    bc, bm = _value(rows, 'body')
    body = (bm or cat.rec['battle_entities'].get(bc) or {}).get('audio_entity_type') or ''
    vg = ' '.join(main.get(f) or '' for f in VOICE_FIELDS[:2])
    woman_body = 'female' in _tokens(body)
    woman_voice = any(t in _tokens(vg) for t in ('female', 'amazon', 'amazons'))
    if body and vg.strip() and woman_body != woman_voice:
        out.append(f"{key}: its body sounds are a {'woman' if woman_body else 'man'}'s but its voice is a "
                   f"{'woman' if woman_voice else 'man'}'s ({voice_label(main)})")
    return out


# ---------------------------------------------------------------- the page

def describe(gdb, unit, name=None):
    """What the page's Sounds and voices section shows for a copied CA unit: per sound its current value and the
    choices in plain words; the copied unit's weapon kinds."""
    cat = catalog(gdb, name)
    if unit not in cat.mu:
        raise uc.Problem(f'unknown unit {unit}')
    m = cat.mu[unit]
    l = cat.lu.get(m.get('land_unit')) or {}
    cur = cat.current(unit)
    out = []
    for snd, label, hint in ROWS:
        if snd == 'mount' and not l.get('mount'):
            continue
        if snd == 'missile' and not l.get('primary_missile_weapon'):
            continue
        if snd == 'shield' and l.get('shield') in ('', None, 'none'):
            continue
        opts = cat.options(snd, lord=(m.get('caste') == 'lord') if snd == 'voice' else None)
        out.append({'id': snd, 'label': label, 'hint': hint, 'current': cur.get(snd, ''),
                    'current_label': cat.label(snd, cur[snd]) if cur.get(snd) else 'none',
                    'options': [{'value': o['value'], 'label': o['label'] + (' (Troy)' if o['troy'] else ''),
                                 'examples': o['examples'], 'units': o['units']} for o in opts]})
    k = cat.unit_kind(unit)
    mk = cat.unit_kind(unit, missile=True)
    return {'rows': out, 'kind': k, 'kind_label': PLAIN.get(k, ''), 'missile_kind': mk,
            'missile_kind_label': PLAIN.get(mk, '')}
