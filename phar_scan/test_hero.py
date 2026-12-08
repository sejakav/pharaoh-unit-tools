"""Self-test of hero_creator.py (roadmap D8 P0: the general wears the unit's own model).

Written 8 Dec 2026 by a separate AI (Claude, builder "d8"), not by this toolkit's author. Pure Python with a fake
game database shaped like CA's records (keys as measured in the Assembly Kit; no game files needed). If the Assembly
Kit's land_units / land_units_officers / variants XML is found (TW_AK_DB or the usual folder), it also checks the
measured chain on every Pharaoh general: officers -> officer_1 -> a variants row of the same name.

    py test_hero.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_creator as uc   # noqa: E402
import hero_creator as hc   # noqa: E402

RESULTS = []
SRC = 'phar_main_bodyguard_can_bay_axe_heavy_average'
GEN = 'phar_main_bodyguard_hero_can_bay_axe_heavy_average'
KEY = 'my_mod_leopard_general'


def check(name, ok, detail=''):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


class G:
    """Fake GameDB: table(t) -> {'rows': [...]}, keys_of(t, col)."""
    def __init__(self, tables):
        self.t = tables

    def table(self, t):
        return {'rows': self.t.get(t, [])}

    def keys_of(self, t, col):
        return {r.get(col) for r in self.t.get(t, [])}


def game(anim_skeleton='humanoid01s'):
    return G({
        'main_units': [{'unit': SRC, 'land_unit': SRC, 'caste': 'lord', 'num_men': '90'},
                       {'unit': 'phar_main_nat_royal_khopesh_guards', 'land_unit': 'phar_main_nat_royal_khopesh_guards',
                        'caste': 'melee_infantry', 'num_men': '120'}],
        'land_units': [{'key': SRC, 'officers': GEN, 'man_entity': 'phar_infantry_heavy_med_shield',
                        'man_animation': 'hu1_basic_axe_and_shield', 'bonus_hit_points': 100}],
        'battle_entities': [{'key': 'phar_infantry_heavy_med_shield', 'hit_points': 10},
                            {'key': 'phar_infantry_hero_heavy_med_shield', 'hit_points': 150}],
        'land_units_officers': [{'key': GEN, 'officer_1': GEN, 'officer_2': '', 'standard_bearer_1': '',
                                 'standard_bearer_2': '', 'musician_1': '', 'musician_2': '',
                                 'personality_location': 'front', 'additional_personalities': ''},
                                {'key': 'A_blank_record', 'officer_1': ''}],
        'battle_personalities': [{'key': GEN, 'man_animations_table': 'hu1_gen_axe_and_shield', 'type': 'general',
                                  'variant': GEN, 'battle_entity': 'phar_infantry_hero_heavy_med_shield',
                                  'rider_attachment_point': '', 'battle_entity_stats': GEN, 'autonomous_rider_hero': False}],
        'unit_variants': [{'name': SRC, 'faction': '', 'unit': SRC, 'variant': SRC,
                           'unit_card': 'phar_main_bodyguard_hero_can_bay_axe_average_default'}],
        'variants': [{'variant_name': SRC, 'variant_filename': SRC, 'scale': '1', 'low_poly_filename': 'x\\standin'},
                     {'variant_name': GEN, 'variant_filename': 'phar_main_bodyguard_hero_can_bay_axe_average',
                      'scale': '1.0499999523162842', 'low_poly_filename': '', 'super_low_poly_filename': ''}],
        'battle_animations_table': [{'key': 'hu1_gen_axe_and_shield', 'skeleton': anim_skeleton}],
    })


def unit_rows(g, key=KEY):
    """The rows clone_unit + unit_art.build would have made for a copied general with its own model."""
    land = dict(next(r for r in g.t['land_units'] if r['key'] == SRC), key=key)
    uv = dict(g.t['unit_variants'][0], name=key, unit=key, variant=key)
    own = dict(g.t['variants'][0], variant_name=key, variant_filename=key, low_poly_filename='')
    return {'main_units': [{'unit': key, 'land_unit': key, 'caste': 'lord', 'num_men': 90}], 'land_units': [land],
            'unit_variants': [uv], 'variants': [own]}


def spec(wearer='general', **kw):
    s = {'clone_from': SRC, 'key': KEY, 'name': 'Leopard General', 'art': {'folder': 'x', 'mode': 'whole', 'wearer': wearer}}
    s.update(kw)
    return s


def run(g, s, rows):
    log, warns = {}, []
    hc.apply(g, s, rows, log, warns)
    return log, warns


def t_general():
    g = game(); before = copy.deepcopy(g.t); rows = unit_rows(g)
    log, warns = run(g, spec('general'), rows)
    off = rows.get('land_units_officers', [])
    pers = rows.get('battle_personalities', [])
    vs = {r['variant_name']: r for r in rows['variants']}
    check('general: officers row under the unit key, officer_1 -> <key>_general',
          len(off) == 1 and off[0]['key'] == KEY and off[0]['officer_1'] == KEY + '_general'
          and off[0]['personality_location'] == 'front', str(off))
    check('general: personality copied from CA\'s, wearing <key>_general, same entity and animations',
          len(pers) == 1 and pers[0]['key'] == KEY + '_general' and pers[0]['variant'] == KEY + '_general'
          and pers[0]['battle_entity'] == 'phar_infantry_hero_heavy_med_shield'
          and pers[0]['man_animations_table'] == 'hu1_gen_axe_and_shield', str(pers))
    gv = vs.get(KEY + '_general', {})
    check('general: his variant uses the own model definition at CA\'s general scale',
          gv.get('variant_filename') == KEY and gv.get('scale') == '1.0499999523162842', str(gv))
    check('general: land_units.officers points at the copy', rows['land_units'][0]['officers'] == KEY)
    check('general: bodyguards go back to the copied unit\'s look', rows['unit_variants'][0]['variant'] == SRC,
          rows['unit_variants'][0]['variant'])
    check('general: nothing of CA\'s changed', g.t == before)
    check('general: a note says who wears it', any('general wears' in n for n in log.get('notes', [])), str(log))
    check('general: no warning on a generic general', warns == [], str(warns))
    # every reference the new rows make resolves within the game + the new rows
    have = lambda t, c: g.keys_of(t, c) | {r.get(c) for r in rows.get(t, [])}
    ok = (rows['land_units'][0]['officers'] in have('land_units_officers', 'key')
          and off[0]['officer_1'] in have('battle_personalities', 'key')
          and pers[0]['variant'] in have('variants', 'variant_name'))
    check('general: the chain unit -> officers -> personality -> variant resolves', ok)


def t_both():
    g = game(); rows = unit_rows(g)
    run(g, spec('both'), rows)
    check('both: bodyguards keep the own model too', rows['unit_variants'][0]['variant'] == KEY)
    check('both: the general wears it', rows['battle_personalities'][0]['variant'] == KEY + '_general')


def t_bodyguards_and_default():
    g = game(); rows = unit_rows(g); ref = copy.deepcopy(rows)
    run(g, spec('bodyguards'), rows)
    check('bodyguards: nothing changes (as before this module)', rows == ref)
    s = spec(); del s['art']['wearer']; rows = unit_rows(g); ref = copy.deepcopy(rows)
    check('no wearer (older specs): the bodyguards, as before', not hc.wanted(s) and run(g, s, rows) and rows == ref)
    check('wanted() only with an own model', hc.wanted(spec()) and not hc.wanted(dict(spec(), art=None)))


def problem(g, s, rows):
    try:
        run(g, s, rows)
    except uc.Problem as e:
        return str(e)
    return None


def t_problems():
    g = game()
    p = problem(g, spec(clone_from='phar_main_nat_royal_khopesh_guards'), unit_rows(g))
    check('a regular unit is refused in plain words', p and 'not a general' in p, p)
    p = problem(g, spec('chief'), unit_rows(g))
    check('an unknown wearer is refused', p and 'must be one of' in p, p)
    rows = unit_rows(g); rows['variants'] = []
    p = problem(g, spec(), rows)
    check('no own model made: refused', p and 'own model was not made' in p, p)
    g2 = game(); g2.t['battle_personalities'] = []
    p = problem(g2, spec(), unit_rows(g2))
    check('the general figure missing from battle_personalities: refused', p and 'battle_personalities' in p, p)
    g3 = game(); g3.t['land_units_officers'] = []
    p = problem(g3, spec(), unit_rows(g3))
    check('no officers record: refused, suggests the bodyguards', p and 'bodyguards' in p, p)
    g4 = game(); g4.t['battle_personalities'].append({'key': KEY + '_general'})
    p = problem(g4, spec(), unit_rows(g4))
    check('a personality key taken by the game: refused', p and 'another key' in p, p)
    g5 = game(); g5.t['land_units'][0]['articulated_record'] = 'phar_chariot_2_horse'
    p = problem(g5, spec(), unit_rows(g5))
    check('a general on a chariot or mount: refused for now', p and 'chariot' in p, p)
    rows = unit_rows(g); s = spec(); s.pop('art')
    check('without an own model nothing happens', problem(g, s, rows) is None and 'land_units_officers' not in rows)


def t_big_skeleton():
    g = game('humanoid01s2'); rows = unit_rows(g)
    _, warns = run(g, spec(), rows)
    check('a legendary lord\'s bigger skeleton warns', len(warns) == 1 and 'humanoid01s2' in warns[0], str(warns))


def t_measured():
    """The chain on CA's real general units, if the Assembly Kit tables are on this machine."""
    db = os.environ.get('TW_AK_DB') or '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/assembly_kit/raw_data/db'
    need = ('main_units', 'land_units', 'land_units_officers', 'variants')
    if not all(os.path.isfile(os.path.join(db, t + '.xml')) for t in need):
        print('[SKIP] measured chain: Assembly Kit tables not found')
        return
    import xml.etree.ElementTree as ET

    def rows(t):
        return [{c.tag: (c.text or '') for c in e} for e in ET.parse(os.path.join(db, t + '.xml')).getroot() if e.tag == t]
    lords = [r for r in rows('main_units') if r['caste'] == 'lord' and r['unit'].startswith('phar') and r['num_men'] != '1']
    land = {r['key']: r for r in rows('land_units')}
    off = {r['key']: r for r in rows('land_units_officers')}
    var = {r['variant_name'] for r in rows('variants')}
    foot = [r for r in lords if not any(land[r['land_unit']].get(f) for f in ('mount', 'engine', 'articulated_record'))]
    has = [r for r in foot if (off.get(land[r['land_unit']]['officers']) or {}).get('officer_1')]
    same = [r for r in has if off[land[r['land_unit']]['officers']]['officer_1'] in var]
    check('measured: every Pharaoh foot general unit has a general figure (officers -> officer_1)',
          len(has) == len(foot) and len(foot) > 1000, f'{len(has)} of {len(foot)} ({len(lords) - len(foot)} on chariots or mounts)')
    check('measured: nearly all generic ones wear a variant named after the figure',
          len(same) >= 0.95 * len(foot), f'{len(same)} of {len(foot)} (the rest: legendary characters)')
    # the one-figure hit point rule against CA's own test hero and Setnakhte's 90-man general unit
    ents = {r['key']: r for r in rows('battle_entities')} if os.path.isfile(os.path.join(db, 'battle_entities.xml')) else {}
    mu = {r['unit']: r for r in rows('main_units')}
    t, g = 'phar_mer_hero_egy_setnakhte_test', 'phar_mer_bodyguard_egy_setn_axe_light_average'
    if ents and t in mu and g in mu:
        hp = lambda u: int(mu[u]['num_men']) * (int(ents[land[u]['man_entity']]['hit_points']) + int(land[u]['bonus_hit_points']))
        check("measured: CA's one-figure test hero has about its 90-man unit's hit points together",
              abs(hp(t) - hp(g)) <= 0.02 * hp(g), f'{hp(t)} vs {hp(g)}')


class Files:
    """Fake game files: {path: bytes}."""
    def __init__(self, d):
        self.d = d

    def exists(self, p):
        return p in self.d

    def read(self, p):
        return self.d[p]


def png(w, h):
    import struct
    return b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + b'IHDR' + struct.pack('>II', w, h) + b'\x08\x06\0\0\0'


def t_portraits():
    hc._SIZES.clear()
    card = 'phar_main_bodyguard_hero_can_bay_axe_average_default'
    f = Files({f'ui/units/portholes/{card}.png': png(300, 400), f'ui/units/minspec_portholes/{card}.png': png(150, 200)})
    g = game(); rows = unit_rows(g); rows['unit_variants'][0]['unit_card'] = KEY
    log, warns = {}, []
    hc.portrait_check(g, f, spec(), rows, log, warns)
    check('portraits: CA\'s sizes for the copied general\'s card are noted',
          any('portholes 300x400' in n and 'minspec_portholes 150x200' in n for n in log.get('notes', [])), str(log))
    check('portraits: an own card without a portrait warns', len(warns) == 1 and 'portrait' in warns[0], str(warns))
    rows = unit_rows(g); log, warns = {}, []
    hc.portrait_check(g, f, spec(), rows, log, warns)
    check('portraits: the copied general card has them, no warning', warns == [], str(warns))
    g.t['main_units'][1]['unit'] = 'phar_main_nat_royal_khopesh_guards'
    rows = unit_rows(g); rows['unit_variants'][0]['unit_card'] = KEY; log, warns = {}, []
    hc.portrait_check(g, f, spec(clone_from='phar_main_nat_royal_khopesh_guards'), rows, log, warns)
    check('portraits: a regular unit is left alone', warns == [] and not log, str(warns))


def single(g, s, rows):
    log, warns = {}, []
    if s.get('art'):
        hc.apply(g, s, rows, log, warns)
    hc.make_single(g, s, rows, log, warns)
    return log, warns


def t_single():
    g = game(); before = copy.deepcopy(g.t)
    s = spec(); s.pop('art'); s['hero'] = {'single': True}
    rows = unit_rows(g); rows['variants'] = []; rows['unit_variants'][0]['variant'] = SRC
    log, warns = single(g, s, rows)
    m, l, uv = rows['main_units'][0], rows['land_units'][0], rows['unit_variants'][0]
    check('single: one man, no officers, the general\'s figure and animations',
          m['num_men'] == 1 and l['officers'] == 'A_blank_record' and l['man_entity'] == 'phar_infantry_hero_heavy_med_shield'
          and l['man_animation'] == 'hu1_gen_axe_and_shield', f'{m} {l}')
    check('single: hit points = the copied 90 men together (90 x (10 + 100) = 9,900 = 150 + 9,750)',
          l['bonus_hit_points'] == 9750, str(l['bonus_hit_points']))
    check('single, no own model: he looks like CA\'s general', uv['variant'] == GEN, uv['variant'])
    check('single: experimental warning and a note', any('Troy' in w for w in warns)
          and any('One hero figure' in n for n in log.get('notes', [])), str(warns))
    check('single: nothing of CA\'s changed', g.t == before)

    s = spec('general'); s['hero'] = {'single': True}; rows = unit_rows(g)
    log, warns = single(g, s, rows)
    check('single with own model: wears <key>_general (CA\'s general scale)',
          rows['unit_variants'][0]['variant'] == KEY + '_general'
          and KEY + '_general' in {v['variant_name'] for v in rows['variants']}, rows['unit_variants'][0]['variant'])
    check('single with own model: no leftover officers or personality rows',
          'land_units_officers' not in rows and 'battle_personalities' not in rows, str(list(rows)))

    s = spec('general'); s['hero'] = {'single': True}; s['set'] = {'land_units.bonus_hit_points': 3000, 'main_units.num_men': 5}
    rows = unit_rows(g); log, warns = single(g, s, rows)
    check('single: the user\'s own hit points win; Men other than 1 warns',
          rows['land_units'][0]['bonus_hit_points'] == 3000 and any('Men is 1' in w for w in warns), str(warns))
    s = spec(); s['hero'] = {'single': True}; s['bodyguard_for'] = ['phar_main_general_libu']
    p = None
    try:
        single(g, s, unit_rows(g))
    except uc.Problem as e:
        p = str(e)
    check('single as a campaign bodyguard: refused (custom battles only)', p and 'custom battles only' in p, p)
    s = spec(); s.pop('art')
    rows = unit_rows(g); ref = copy.deepcopy(rows); single(g, s, rows)
    check('no hero.single: nothing changes', rows == ref)


if __name__ == '__main__':
    for t in (t_general, t_both, t_bodyguards_and_default, t_problems, t_big_skeleton, t_portraits, t_single, t_measured):
        t()
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
