"""Self-test of unit_sounds.py (sounds and voices of a new unit, round 10).

Written 8 Dec 2026 by a separate AI (Claude, builder "sounds"), not by this toolkit's author. Pure Python.
Real rows: the Assembly Kit's main_units, land_units and battle_entities (TW_AK_DB, default the user's upload), and CA's
animation tables (CA's animation_tables.animpack from Extract animation samples) when present. The tables only the
game's data.pack holds (melee_weapons, missile_weapons, unit_armour_types, unit_shield_types, mounts and the audio_*
tables) are stand-ins shaped by schema_ph_dyn.ron, one record per key the real land_units name, with sound keys
named test_* so they can't be taken for CA's. With TW_SOUND_TABLES set to a folder holding the real tables
(db/<table>_tables/data__ files from data.pack), the catalog and the page read-out also run over them.

    py test_sounds.py

Prints PASS / FAIL / SKIP lines and exits with 1 on a FAIL.
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_creator as uc   # noqa: E402
import unit_sounds as us   # noqa: E402

UP = '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/'
AK_DB = os.environ.get('TW_AK_DB') or UP + 'assembly_kit/raw_data/db/'
SCHEMA = next((p for p in (os.path.join(HERE, 'schema_ph_dyn.ron'), UP + 'phar_scan/schema_ph_dyn.ron') if os.path.isfile(p)), None)
ANIMPACK_ROOTS = [os.environ.get('CA_SAMPLES', '/home/claude/ca_samples') + '/', UP + 'phar_scan/out/extracted/']
RESULTS = []
SPEARMEN = 'phar_main_nat_upp_upper_egyptian_spearmen'   # says the plain line
SAYS_SPEARS = None   # a CA spear-and-shield unit that says "spears" (found in the real land_units)


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


_DEFS = None


def defs():
    global _DEFS
    if _DEFS is None and SCHEMA:
        import ron
        import pickle
        cache = os.path.join(tempfile.gettempdir(), 'test_sounds_schema.pkl')
        try:
            if os.path.getmtime(cache) >= os.path.getmtime(SCHEMA):
                _DEFS = pickle.load(open(cache, 'rb'))
        except OSError:
            pass
        if _DEFS is None:
            _DEFS = ron.load(SCHEMA)['definitions']
            pickle.dump(_DEFS, open(cache, 'wb'))
    return _DEFS


def fields_of(t):
    d = max(defs()[t + '_tables'], key=lambda v: v['version'])
    return d['version'], [(f['name'], f['field_type']) for f in d['fields']]


def cast(t, row):
    """An Assembly Kit row (all text) typed and completed by the schema's latest layout of the table."""
    out = {}
    for n, ft in fields_of(t)[1]:
        v = row.get(n, None)
        if ft in ('I16', 'I32', 'I64'):
            out[n] = int(float(v)) if v not in (None, '') else 0
        elif ft in ('F32', 'F64'):
            out[n] = float(v) if v not in (None, '') else 0.0
        elif ft == 'ColourRGB':
            out[n] = int(v, 16) if isinstance(v, str) and v else 0
        elif ft == 'Boolean':
            out[n] = str(v).lower() in ('1', 'true')
        elif ft.startswith('OptionalI'):
            out[n] = None if v in (None, '') else int(float(v))
        else:
            out[n] = v or ''
    return out


def ak(t):
    rows = []
    for el in ET.parse(os.path.join(AK_DB, t + '.xml')).getroot():
        if el.tag == t:
            rows.append({c.tag: (c.text or '') for c in el})
    return rows


class DB:
    def __init__(self, tables):
        self.t = tables
        self.by_table = {k: [k] for k, v in tables.items() if v}

    def table(self, t):
        return {'rows': self.t.get(t, []), 'version': None, 'fields': None}

    def keys_of(self, t, c):
        return {r.get(c) for r in self.t.get(t, [])}


_BASE = None


def base():
    """The real AK rows plus stand-ins for the data.pack-only tables (one per key the land_units name)."""
    global _BASE
    if _BASE is None:
        mu = [cast('main_units', r) for r in ak('main_units')]
        lu = [cast('land_units', r) for r in ak('land_units')]
        be = [cast('battle_entities', r) for r in ak('battle_entities')]
        names = {r['key']: r.get('onscreen_name') if (r.get('onscreen_name') or '{{').strip()[:2] != '{{' else r['key']
                 for r in ak('land_units')}
        t = {'main_units': mu, 'land_units': lu, 'battle_entities': be}

        def stand_in(table, key, **kw):
            return dict(cast(table, {}), key=key, **kw)
        mw, ms, ar, sh, mo = {}, {}, {}, {}, {}
        for l in lu:
            w = l['primary_melee_weapon']
            if w and w not in mw:
                mw[w] = stand_in('melee_weapons', w, audio_type=f"test_melee_{us.kind_of(w) or 'plain'}")
            w = l['primary_missile_weapon']
            if w and w not in ms:
                ms[w] = stand_in('missile_weapons', w, audio_type=f"test_missile_{us.kind_of(w, us.MISSILE) or 'plain'}")
            a = l['armour']
            if a and a not in ar:
                val = int(a.rsplit('_', 1)[-1]) if a.rsplit('_', 1)[-1].isdigit() else 30
                ar[a] = stand_in('unit_armour_types', a, armour_value=val,
                                 audio_type='test_armour_heavy' if val >= 70 else 'test_armour_light')
            s = l['shield']
            if s and s not in sh:
                sh[s] = stand_in('unit_shield_types', s, audio_type='test_shield_none' if s == 'none' else
                                 f"test_shield_{'bronze' if 'bronze' in s else 'wood'}")
            m = l['mount']
            if m and m not in mo:
                mo[m] = stand_in('mounts', m, entity='phar_chariot_horse_medium', animation='hr1_warhorse', variant=m,
                                 audio_armour_type='test_mount_armour_heavy' if 'heavy' in m else '')
        t.update({'melee_weapons': list(mw.values()), 'missile_weapons': list(ms.values()),
                  'unit_armour_types': list(ar.values()), 'unit_shield_types': list(sh.values()), 'mounts': list(mo.values())})
        for snd, (tab, f, _lf, audio) in us.LINKS.items():
            have = {r['key'] for r in t.get(audio, [])}
            for r in t[tab]:
                if r.get(f) and r[f] not in have:
                    have.add(r[f])
                    t.setdefault(audio, []).append({'key': r[f], 'switch': r[f]})
        t['audio_armour_types'] = t.get('audio_armour_types', []) + [{'key': 'test_armour_cloth', 'switch': 'cloth'}]
        _BASE = (t, names)
    return _BASE


def game():
    t, names = base()
    g = DB({k: [dict(r) for r in v] for k, v in t.items()})
    return g, (lambda k: names.get(k, k))


def says_spears():
    global SAYS_SPEARS
    if SAYS_SPEARS is None:
        t, _ = base()
        lu = {r['key']: r for r in t['land_units']}
        SAYS_SPEARS = next(m['unit'] for m in sorted(t['main_units'], key=lambda m: m['unit']) if m['unit'].startswith('phar_main')
                           and m['caste'] == 'melee_infantry' and lu[m['land_unit']]['selection_vo'] == 'battle_vo_order_sel_spears'
                           and lu[m['land_unit']]['man_animation'] == 'hu1_basic_spear_and_shield')
    return SAYS_SPEARS


def spec(src=None, key='my_mod_axemen', **kw):
    src = src or says_spears()
    return dict({'clone_from': src, 'key': key, 'name': 'My axemen'}, **kw)


def clone(g, u):
    """main_units and land_units copied as clone_unit copies them (the rest shared)."""
    m = dict(next(r for r in g.t['main_units'] if r['unit'] == u['clone_from']), unit=u['key'], land_unit=u['key'])
    src_land = m and next(r['land_unit'] for r in g.t['main_units'] if r['unit'] == u['clone_from'])
    l = dict(next(r for r in g.t['land_units'] if r['key'] == src_land), key=u['key'])
    return {'main_units': [m], 'land_units': [l]}


_TABLES = None


def anim_tables():
    global _TABLES
    if _TABLES is None:
        import unit_anim as uanim

        class Files:
            def _p(self, p):
                return next((r + p for r in ANIMPACK_ROOTS if os.path.isfile(r + p)), None)

            def exists(self, p):
                return self._p(p) is not None

            def read(self, p):
                return open(self._p(p), 'rb').read()
        try:
            _TABLES = uanim.Tables(Files())
        except uc.Problem:
            _TABLES = False
    return _TABLES or None


def run(u, g=None, tables=None):
    g, name = g or game()
    rows = clone(g, u)
    log, warns = {}, []
    us._CATALOGS.clear()
    us.apply(g, u, rows, log, warns, tables=tables, name=name)
    return rows, log, warns, g


# ---------------------------------------------------------------- tests

def t_kinds():
    t, _ = base()
    regular = [m for m in t['main_units'] if m['unit'].startswith('phar_') and m['caste'] not in ('lord', 'hero')]
    lu = {r['key']: r for r in t['land_units']}
    agree = both = 0
    for m in regular:
        l = lu[m['land_unit']]
        a, b = us.kind_of(l['primary_melee_weapon']), us.kind_of(l['man_animation'])
        if a and b:
            both += 1
            agree += a == b
    check('kinds: weapon record and animation table name the same weapon on most real Pharaoh units',
          both > 150 and agree / both > 0.8, f'{agree} of {both}')
    check('kinds: CA key words', [us.kind_of(k) for k in ('phar_2h_axe_tier_4', 'phar_khopesh_tier_5', 'phar_club_tier_2',
                                                            'hu1_basic_2handed_spear', 'battle_vo_order_sel_axes')]
          == ['2h_axe', 'sword', 'club', '2h_spear', 'axe'])
    check('kinds: missile words', [us.kind_of(k, us.MISSILE) for k in ('phar_composite_tier_4_fire', 'phar_sling_tier_1',
                                                                       'phar_javelin_precursor_tier_5', 'phar_sword_tier_2')]
          == ['bow', 'sling', 'javelin', ''])


def t_catalog():
    g, name = game()
    us._CATALOGS.clear()
    c = us.catalog(g, name)
    lines = {k: c.line_for_kind(k) for k in ('spear', 'axe', 'club', 'sword', '2h_axe')}
    check("catalog: CA's selection line per weapon (real land_units)", lines['spear'] == 'battle_vo_order_sel_spears'
          and lines['axe'] == 'battle_vo_order_sel_axes' and lines['club'] == 'battle_vo_order_sel_clubs'
          and lines['sword'] == 'battle_vo_order_sel_swords' and lines['2h_axe'] == 'battle_vo_order_sel_axes', str(lines))
    vo = c.options('voice', lord=False)
    egy = next((o for o in vo if o['label'].startswith('Egyptian soldiers')), None)
    check('catalog: voices in plain words with real examples', egy is not None and len(egy['examples']) == 3
          and not egy['troy'] and len(vo) >= 10, (egy or {}).get('label', '') + ' e.g. ' + ', '.join((egy or {}).get('examples', [])))
    hit = [o['label'] for o in vo if o['label'].startswith('Hittite')]
    check('catalog: Hittite voices are offered', bool(hit), '; '.join(hit))
    lords = c.options('voice', lord=True)
    check("catalog: a general's voices are generals' (leader groups)", lords and all(c.mu[o['value']]['caste'] == 'lord' for o in lords)
          and not set(o['value'] for o in lords) & set(o['value'] for o in vo))
    body = c.options('body')
    check('catalog: bodies, the Pharaoh man first', body[0]['value'] == 'phar_human_male_default'
          and body[0]['label'] == 'man (Pharaoh)', f"{body[0]['label']} ({body[0]['units']} units)")
    amazon = next((o for o in body if o['value'] == 'troy_human_female_amazon'), None)
    check('catalog: the Amazon body is a woman and a Troy leftover', amazon and amazon['label'].startswith('woman')
          and amazon['troy'], (amazon or {}).get('label', ''))
    check('catalog: a weapon sound says its kind', c.label('weapon', 'test_melee_axe') == 'axe sounds (test_melee_axe)'
          and c.best_for_kind('weapon', 'axe') == 'test_melee_axe')


def t_describe():
    g, name = game()
    us._CATALOGS.clear()
    d = us.describe(g, SPEARMEN, name)
    ids = [r['id'] for r in d['rows']]
    line = next(r for r in d['rows'] if r['id'] == 'line')
    check('describe: the spearmen read out (no missile or mount rows)', ids == ['voice', 'line', 'body', 'weapon', 'armour', 'shield']
          and d['kind'] == 'spear', f"{ids}, fights with {d['kind_label']}; says {line['current_label']}")
    d4 = us.describe(g, says_spears(), name)
    check('describe: a unit that says "spears"', next(r for r in d4['rows'] if r['id'] == 'line')['current_label'] == 'says "spears"',
          says_spears())
    voice = next(r for r in d['rows'] if r['id'] == 'voice')
    check('describe: the current voice is one of the choices', voice['current'] in [o['value'] for o in voice['options']],
          voice['current_label'])
    archers = next(m['unit'] for m in g.t['main_units'] if m['unit'].startswith('phar_main_') and 'archers' in m['unit']
                   and m['caste'] == 'missile_infantry')
    d2 = us.describe(g, archers, name)
    check('describe: archers get a Missile row and a bow', 'missile' in [r['id'] for r in d2['rows']] and d2['missile_kind'] == 'bow',
          archers)
    rider = next(l['key'] for l in g.t['land_units'] if l['key'].startswith('phar_') and l['mount'] == 'phar_gen_hit_horse_heavy'
                 and any(m['unit'] == l['key'] and m['caste'] != 'lord' for m in g.t['main_units']))
    d3 = us.describe(g, rider, name)
    check('describe: a unit with horses gets a Mount armour row', 'mount' in [r['id'] for r in d3['rows']], rider)


def own_clips_folder(table='hu1_basic_axe_and_shield', label='Axe or Mace (with or without shield)'):
    d = tempfile.mkdtemp(prefix='test_sounds_')
    open(os.path.join(d, 'attack.anim'), 'wb').write(b'x')
    json.dump({'skeleton': 'humanoid01', 'clips': [{'file': 'attack.anim', 'name': 'attack', 'role': 'attack'}],
               'unit_preset': {'key': 'AXE', 'label': label, 'weapon_set': 'pharaoh_one_hand_axe',
                               'copy_from': {'unit': 'phar_main_fac_taus_egyptian_axemen', 'table': table}}},
              open(os.path.join(d, 'clips.json'), 'w'))
    return d


def t_auto_from_clips():
    d = own_clips_folder()
    try:
        u = spec(anim={'clips': d, 'slots': {'54': {'own': 'attack.anim'}}})
        rows, log, warns, g = run(u)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    mw = rows.get('melee_weapons', [])
    land = rows['land_units'][0]
    check('automatic: clips made for an axe give axe swing sounds on an own weapon copy',
          len(mw) == 1 and mw[0]['key'] == u['key'] and mw[0]['audio_type'] == 'test_melee_axe'
          and land['primary_melee_weapon'] == u['key'], str([(r['key'], r['audio_type']) for r in mw]))
    ca = next(r for r in g.t['melee_weapons'] if r['key'] == 'phar_spear_tier_2' or r['key'].startswith('phar_spear'))
    check("automatic: CA's spear weapon is unchanged", ca['audio_type'] == 'test_melee_spear')
    check('automatic: the spearmen\'s "spears" line becomes "axes"', land['selection_vo'] == 'battle_vo_order_sel_axes',
          land['selection_vo'])
    note = ' '.join(log.get('notes', []))
    check('automatic: the build note says why', 'your clips are made for Axe' in note and 'selection line' in note, note[:220])
    check('automatic: no warnings once adjusted', not warns, '; '.join(warns))


def t_auto_from_table():
    tables = anim_tables()
    if not tables:
        print("[SKIP] automatic from another table's attacks: CA's animation tables not found")
        return
    base = next(r for r in clone(game()[0], spec())['land_units'])['man_animation']
    atk = sorted({r['slot'] for r in tables.frg(base)['rows'] if 'attack' in __import__('unit_anim').action_label(
        __import__('unit_anim').clip_name(r['anim']))})
    walk = next(r['slot'] for r in tables.frg(base)['rows'] if __import__('unit_anim').action_label(
        __import__('unit_anim').clip_name(r['anim'])).startswith('walk'))
    u = spec(anim={'slots': {str(s): {'from': 'hu1_basic_axe_and_shield'} for s in atk[:2]}})
    rows, log, _w, _g = run(u, tables=tables)
    check(f"automatic: attacks taken from hu1_basic_axe_and_shield (slots {atk[:2]} of {base}) give axe sounds",
          rows.get('melee_weapons') and rows['melee_weapons'][0]['audio_type'] == 'test_melee_axe'
          and rows['land_units'][0]['selection_vo'] == 'battle_vo_order_sel_axes', ' '.join(log.get('notes', []))[:200])
    u2 = spec(anim={'slots': {str(walk): {'from': 'hu1_basic_axe_and_shield'}}})
    rows2, log2, _w2, _g2 = run(u2, tables=tables)
    check('automatic: only a walk from the axe table changes no sound', not rows2.get('melee_weapons')
          and rows2['land_units'][0]['selection_vo'] == clone(game()[0], spec())['land_units'][0]['selection_vo']
          and not log2.get('notes'))


def t_nothing_changes():
    u = spec()
    g, _ = game()
    before = clone(g, u)
    rows, log, warns, _g = run(u)
    check('no choice and the same weapon: rows unchanged, no note, no warning', rows == before and not log and not warns)


def t_choices():
    g, name = game()
    us._CATALOGS.clear()
    c = us.catalog(g, name)
    hit = next(o for o in c.options('voice', lord=False) if o['label'].startswith('Hittite soldiers'))
    u = spec(sound={'voice': hit['value'], 'body': 'troy_human_female_amazon', 'armour': 'test_armour_cloth',
                    'shield': 'test_shield_bronze', 'line': 'battle_vo_order_sel_spears'})
    rows, log, warns, g2 = run(u)
    m = rows['main_units'][0]
    src = next(r for r in g2.t['main_units'] if r['unit'] == hit['value'])
    check('choice: the voice fields are the Hittite unit\'s', all(m[f] == src[f] for f in us.VOICE_FIELDS if f in src),
          f"{m['audio_voiceover_actor_group']} / {m['audio_voiceover_culture']}")
    be = rows.get('battle_entities', [])
    check('choice: the body gets its own battle entity with the Amazon sounds', len(be) == 1 and be[0]['key'] == u['key']
          and be[0]['audio_entity_type'] == 'troy_human_female_amazon' and rows['land_units'][0]['man_entity'] == u['key'])
    check('choice: own armour and shield copies', rows['unit_armour_types'][0]['audio_type'] == 'test_armour_cloth'
          and rows['unit_shield_types'][0]['audio_type'] == 'test_shield_bronze'
          and rows['land_units'][0]['armour'] == u['key'] and rows['land_units'][0]['shield'] == u['key'])
    check("choice: a woman's body with a man's voice is a warning", any("woman's but its voice is a man's" in w for w in warns),
          '; '.join(warns))
    check('choice: notes and own copies', 'Sounds: voice: Hittite' in ' '.join(log['notes'])
          and len(log.get('own_copies', [])) == 3, ' '.join(log['notes'])[:200])
    # a record the unit already owns (a stats edit) is changed in place, not copied again
    g3, _ = game()
    rows3 = clone(g3, u)
    own = dict(next(r for r in g3.t['unit_armour_types'] if r['key'] == rows3['land_units'][0]['armour']), key=u['key'], armour_value=99)
    rows3['unit_armour_types'] = [own]
    rows3['land_units'][0]['armour'] = u['key']
    us._CATALOGS.clear()
    log3 = {}
    us.apply(g3, spec(sound={'armour': 'test_armour_cloth'}), rows3, log3, [], name=None)
    check('choice: an armour already its own is changed in place', len(rows3['unit_armour_types']) == 1
          and rows3['unit_armour_types'][0]['armour_value'] == 99 and rows3['unit_armour_types'][0]['audio_type'] == 'test_armour_cloth')


def t_mount():
    g, name = game()
    rider = next(l['key'] for l in g.t['land_units'] if l['key'].startswith('phar_') and l['mount'] == 'phar_gen_hit_horse_heavy'
                 and any(m['unit'] == l['key'] and m['caste'] != 'lord' for m in g.t['main_units']))
    u = spec(src=rider, key='my_mod_riders', sound={'mount': 'test_armour_cloth'})
    rows, log, _w, g2 = run(u)
    check('mount: an own mounts copy with the chosen armour sound', rows['mounts'][0]['key'] == u['key']
          and rows['mounts'][0]['audio_armour_type'] == 'test_armour_cloth' and rows['land_units'][0]['mount'] == u['key']
          and next(r for r in g2.t['mounts'] if r['key'] == 'phar_gen_hit_horse_heavy')['audio_armour_type'] == 'test_mount_armour_heavy')
    g3, _ = game()
    rows3 = clone(g3, u)
    horse = dict(next(r for r in g3.t['mounts'] if r['key'] == 'phar_gen_hit_horse_heavy'), key='my_mod_riders_horse')
    rows3['mounts'] = [horse]
    rows3['land_units'][0]['mount'] = 'my_mod_riders_horse'   # as the horse builder leaves it
    us._CATALOGS.clear()
    us.apply(g3, u, rows3, {}, [], name=None)
    check("mount: the horse builder's own mount is changed in place", len(rows3['mounts']) == 1
          and rows3['mounts'][0]['audio_armour_type'] == 'test_armour_cloth')


def t_warnings():
    d = own_clips_folder()
    try:
        u = spec(anim={'clips': d, 'slots': {'54': {'own': 'attack.anim'}}},
                 sound={'weapon': 'test_melee_spear', 'line': 'battle_vo_order_sel_spears'})
        rows, _log, warns, _g = run(u)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    check('warnings: spear sounds and a "spears" line on an axe unit', len(warns) == 2 and 'weapon sounds are spear sounds' in warns[0]
          and 'says "spears"' in warns[1], '; '.join(warns))
    slingers = next(m['unit'] for m in game()[0].t['main_units'] if m['unit'].startswith('phar_')
                    and m['caste'] == 'missile_infantry' and 'sling' in m['unit'])
    u2 = spec(src=slingers, key='my_mod_slingers', sound={'missile': 'test_missile_bow'})
    _r, _l, warns2, _g = run(u2)
    check('warnings: a bow sound on slingers', any('shoots with a sling' in w for w in warns2), '; '.join(warns2))


def t_refusals():
    for s, want in (({'drums': 'x'}, 'unknown sound'), ({'weapon': 'no_such_sound'}, 'is not a weapon sound'),
                    ({'voice': 'no_such_unit'}, 'is not a voice sound')):
        try:
            run(spec(sound=s))
            check(f'refused: {s}', False, 'not refused')
        except uc.Problem as e:
            check(f'refused: {s}', want in str(e), str(e))
    g, _ = game()
    bare = next(m['unit'] for m in g.t['main_units'] if m['unit'].startswith('phar_') and m['caste'] == 'missile_infantry'
                and next(l for l in g.t['land_units'] if l['key'] == m['land_unit'])['shield'] == 'none')
    try:
        run(spec(src=bare, key='my_mod_bare', sound={'shield': 'test_shield_wood'}))
        check('refused: a shield sound on a unit without a shield', False, 'not refused')
    except uc.Problem as e:
        check('refused: a shield sound on a unit without a shield', 'has no shield' in str(e), str(e))
    check('a changed game unit is left alone', not us.wanted({'kind': 'change', 'unit': SPEARMEN, 'clone_from': SPEARMEN}))


def t_pack_rows():
    """The own copies write and read back with the game's table layouts (schema_ph_dyn.ron, latest versions)."""
    import dbcodec
    d = own_clips_folder()
    try:
        u = spec(anim={'clips': d, 'slots': {'54': {'own': 'attack.anim'}}},
                 sound={'body': 'troy_human_female_amazon', 'armour': 'test_armour_cloth', 'shield': 'test_shield_bronze'})
        rows, _l, _w, _g = run(u)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    for t in ('melee_weapons', 'battle_entities', 'unit_armour_types', 'unit_shield_types', 'land_units', 'main_units'):
        ver, fields = fields_of(t)
        back = dbcodec.decode(dbcodec.encode({'version': ver, 'fields': fields, 'rows': rows[t]}), defs(), t)['rows']
        same = all(str(b.get(n)) == str(r.get(n) if r.get(n) is not None else '') for b, r in zip(back, rows[t])
                   for n, ft in fields if ft not in ('F32', 'F64'))
        check(f'pack rows: {t} (version {ver}) reads back', same and len(back) == len(rows[t]))


def t_editor():
    """The editor's endpoint and where the build calls the sounds (after the weapon, mount and clips builders)."""
    import editor
    obj = editor.Data.__new__(editor.Data)
    obj.gdb, _ = game()
    obj.text = {}
    us._CATALOGS.clear()
    d = obj.sounds(says_spears())
    check('/api/sounds: the read-out of a copied unit', d['kind'] == 'spear' and [r['id'] for r in d['rows']][:2] == ['voice', 'line'])
    src = open(os.path.join(HERE, 'editor.py'), encoding='utf-8').read()
    i = src.index('usnd.apply(self.gdb, u, rows, log, warns')
    check('editor: sounds set after the horse, clip and horse-clip builders, before the checks',
          src.index('uhorse.apply(') < i and src.index('uhanim.build(') < i and src.index('ganim.build(') < i
          < src.index('a7 = uchecks.check(') and "'/api/sounds'" in src)
    html = open(os.path.join(HERE, 'editor.html'), encoding='utf-8').read()
    check('page: the Sounds and voices section, wired and saved in the spec', 'soundsHtml(u)' in html and 'wireSounds(u)' in html
          and 'o.sound = Object.assign({}, u.sound)' in html and "'/api/sounds?unit='" in html)


def t_real_tables():
    """Over the game's own tables, when the coordinator has extracted them (TW_SOUND_TABLES)."""
    folder = os.environ.get('TW_SOUND_TABLES')
    if not folder or not os.path.isdir(folder):
        print('[SKIP] real data.pack tables: set TW_SOUND_TABLES to a folder with db/<table>_tables/<file>')
        return
    import dbcodec
    tabs = {}
    for root, _d, names in os.walk(folder):
        for n in names:
            t = os.path.basename(root)
            if t.endswith('_tables'):
                tabs.setdefault(t[:-7], []).extend(dbcodec.decode(open(os.path.join(root, n), 'rb').read(), defs(), t[:-7])['rows'])
    real, names = base()
    t = dict(real, **tabs)
    g = DB(t)
    us._CATALOGS.clear()
    c = us.catalog(g, lambda k: names.get(k, k))
    for snd in ('weapon', 'missile', 'armour', 'shield', 'body', 'mount'):
        opts = c.options(snd)
        print(f'  {snd}: ' + '; '.join(f"{o['label']} [{o['units']}]" for o in opts[:8]))
    kinds = {k: c.best_for_kind('weapon', k) for k, _, _ in us.MELEE}
    check('real tables: a weapon sound for every melee kind', all(kinds.values()), str(kinds))
    d = us.describe(g, SPEARMEN, lambda k: names.get(k, k))
    check('real tables: the spearmen read out', d['kind'] == 'spear' and len(d['rows']) >= 5)


if __name__ == '__main__':
    if not os.path.isdir(AK_DB) or not SCHEMA:
        print('[SKIP] the Assembly Kit tables or schema_ph_dyn.ron not found (TW_AK_DB)')
        sys.exit(0)
    for t in (t_kinds, t_catalog, t_describe, t_auto_from_clips, t_auto_from_table, t_nothing_changes, t_choices, t_mount,
              t_warnings, t_refusals, t_pack_rows, t_editor, t_real_tables):
        t()
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
