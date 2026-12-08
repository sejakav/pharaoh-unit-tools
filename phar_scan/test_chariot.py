"""Self-test of unit_chariot.py (roadmap D10 M0: the chariot crew read out; P0: the crew wear the user's model).

Written 8 Dec 2026 by a separate AI (Claude, builder "chariot"), not by this toolkit's author. Pure Python with a fake
game database shaped like CA's rows (keys and numbers as measured in the Assembly Kit; battle_personalities, the
crew group junctions, battlefield_engines and mounts shaped by schema_ph_dyn.ron, as their rows are only in data.pack)
and fake game files (small model definitions). One part builds a crew role's own folder with unit_art.build; it needs a
CA model to stand in for the user's (out/extracted/..., from "Extract unit art samples") and is skipped without one.
If the Assembly Kit's tables are found (TW_AK_DB or the usual folder), it also checks the measured shape on CA's units.

    py test_chariot.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import copy
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_creator as uc   # noqa: E402
import unit_art as ua   # noqa: E402
import unit_chariot as ch   # noqa: E402
from assets import norm   # noqa: E402

RESULTS = []
SRC = 'phar_main_nat_low_egyptian_chariots'
HIT = 'phar_main_fac_kuru_hittite_chariots'
OXEN = 'phar_sea_fac_pel_oxen_chariots'
FEN = 'phar_main_nat_fen_armoured_canaanite_chariots'   # shares another unit's officers row
CAN = 'phar_main_nat_can_armoured_canaanite_chariots'
HORSE = 'phar_map_fac_ash_assur_horsemen'
GENC = 'phar_main_bodyguard_can_bay_chariot_bow_medium'
FOOT = 'phar_main_nat_royal_khopesh_guards'
MILITIA = 'phar_main_nat_low_lower_egyptian_militia'
KEY, MOD = 'my_mod_sun_chariots', 'my_mod'
JUNC = ch.JUNC


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


class G:
    """Fake GameDB: table(t) -> {'rows': [...]}, keys_of(t, col)."""
    def __init__(self, tables, broken=()):
        self.t, self.broken = tables, set(broken)

    def table(self, t):
        if t in self.broken:
            raise ValueError(f'{t}: unknown table version 11')
        return {'rows': self.t.get(t, [])}

    def keys_of(self, t, col):
        return {r.get(col) for r in self.t.get(t, [])}


class Files:
    """Fake game files {path: bytes}, paths as the game's (lower case)."""
    def __init__(self, d):
        self.d = {norm(k): v for k, v in d.items()}

    def exists(self, p):
        return norm(p) in self.d

    def read(self, p):
        return self.d[norm(p)]

    def is_encrypted(self, p):
        return False


VM = 'variantmeshes/_variantmodels/humanoid01s'


def ws(path):
    return (f'<model version="1"><geometry>{path[:-len(".wsmodel")]}.rigid_model_v2</geometry>'
            '<materials></materials></model>').encode()


def definition(*held, body=True):
    """A small CA-like look: a body with face paint, a helm, and what he holds at attach points."""
    s = ['<?xml version="1.0" ?><VARIANT_MESH>']
    for i, (slot, model) in enumerate(held):
        if slot == 'quiver':
            s.append(f'<SLOT name="quiver"><VARIANT_MESH model="{model}"/></SLOT>')
        else:
            s.append(f'<SLOT name="{slot}" attach_point="be_prop_{i}"><VARIANT_MESH model="{model}"/></SLOT>')
    if body:
        s.append(f'<SLOT name="Body"><VARIANT_MESH model="{VM}/skin/body_01.wsmodel" decal_diffuse="{VM}/tex/facepaint" '
                 f'decal_normal="{VM}/tex/tattoo"><META_DATA>audio_entity_type:phar_human_male_egyptian</META_DATA>'
                 '</VARIANT_MESH></SLOT>')
    s.append(f'<SLOT name="Helm"><VARIANT_MESH model="{VM}/hair/hair_01.wsmodel"/></SLOT>')
    s.append(f'<SLOT name="Armor"><VARIANT_MESH model="{VM}/armour/kilt_01.wsmodel"/></SLOT></VARIANT_MESH>')
    return ''.join(s).encode()


BOW, QUIVER, WHIP = f'{VM}/weapons/bow_01.wsmodel', f'{VM}/weapons/quiver_01.wsmodel', f'{VM}/weapons/whip_01.wsmodel'
SPEAR, SHIELD = f'{VM}/weapons/spear_01.wsmodel', f'{VM}/shield/shield_01.wsmodel'
LOOKS = {MILITIA: definition(('weapon_1', SPEAR), ('shield', SHIELD)),
         f'{SRC}_bow': definition(('weapon_1', BOW), ('quiver', QUIVER)),
         f'{SRC}_whip': definition(('weapon_1', WHIP)),
         f'{HIT}_shield': definition(('shield', SHIELD)), f'{HIT}_spearman': definition(('weapon_1', SPEAR)),
         f'{HIT}_whip': definition(('weapon_1', WHIP)),
         f'{OXEN}_swordsman': definition(('weapon_1', SPEAR)), f'{OXEN}_whip': definition(('weapon_1', WHIP)),
         f'{CAN}_spearman': definition(('weapon_1', SPEAR)), f'{CAN}_whip': definition(('weapon_1', WHIP))}


def game_files(extra=None):
    d = {f'variantmeshes/variantmeshdefinitions/{k}.variantmeshdefinition': v for k, v in LOOKS.items()}
    for p in (BOW, QUIVER, WHIP, SPEAR, SHIELD, f'{VM}/skin/body_01.wsmodel', f'{VM}/hair/hair_01.wsmodel',
              f'{VM}/armour/kilt_01.wsmodel'):
        d[p] = ws(p)
        d[p[:-len('.wsmodel')] + '.rigid_model_v2'] = b'RMV2'
    for _, path in ua.TEMPLATES.values():   # CA's material templates the art build fills in
        d[path] = (b'<material><name>ca</name>' + b''.join(
            f'<texture><slot>{slot}</slot><source>{VM}/tex/ca_{s}.dds</source></texture>'.encode()
            for s, slot in ua.TEXTURES) + b'</material>')
    d.update(extra or {})
    return Files(d)


def pers(key, table, variant=None, attach='be_crew_0', entity='phar_charioteer'):
    return {'key': key, 'man_animations_table': table, 'type': 'additional', 'variant': variant or key,
            'battle_entity': entity, 'rider_attachment_point': attach, 'battle_entity_stats': '',
            'autonomous_rider_hero': False}


def var(name, filename=None, scale_variation='0', low='man\\skin\\troy_imposters\\troy_imposter_tunic_sword'):
    return {'variant_name': name, 'tech_folder': '', 'variant_filename': filename or name, 'low_poly_filename': low,
            'mount_scale': '1', 'scale': '1', 'scale_variation': scale_variation,
            'super_low_poly_filename': '\\man\\skin\\troy_imposters\\phar_man_billboard_white'}


def officers(key, group='', officer_1=''):
    return {'key': key, 'officer_1': officer_1, 'officer_2': '', 'standard_bearer_1': '', 'standard_bearer_2': '',
            'musician_1': '', 'musician_2': '', 'personality_location': 'front', 'additional_personalities': group}


def land(key, men_anim, engine='', mount='', officers_key=None, num_engines=0, num_mounts=0, entity='phar_charioteer'):
    return {'key': key, 'man_animation': men_anim, 'man_entity': entity, 'engine': engine, 'mount': mount,
            'num_engines': num_engines, 'num_mounts': num_mounts, 'officers': officers_key or key,
            'articulated_record': 'phar_chariot_medium' if engine else ''}


def game():
    return G({
        'main_units': [{'unit': SRC, 'land_unit': SRC, 'caste': 'chariot', 'num_men': 56},
                       {'unit': HIT, 'land_unit': HIT, 'caste': 'chariot', 'num_men': 48},
                       {'unit': OXEN, 'land_unit': OXEN, 'caste': 'chariot', 'num_men': 64},
                       {'unit': FEN, 'land_unit': FEN, 'caste': 'chariot', 'num_men': 56},
                       {'unit': HORSE, 'land_unit': HORSE, 'caste': 'cavalry', 'num_men': 60},
                       {'unit': GENC, 'land_unit': GENC, 'caste': 'lord', 'num_men': 56},
                       {'unit': FOOT, 'land_unit': FOOT, 'caste': 'melee_infantry', 'num_men': 120}],
        'land_units': [land(SRC, 'hu1_wm_chariot01_sword_and_bow2', 'phar_main_egy_seneny_light_chariots',
                            'phar_gen_egy_horse_medium', num_engines=28, num_mounts=2),
                       land(HIT, 'hu1_wm_chariot01_spear', 'phar_main_hit_chariots', 'phar_gen_hit_horse_heavy',
                            num_engines=16, num_mounts=2),
                       land(OXEN, 'hu1_wm_chariot01_spear', 'phar_sea_pel_oxen_chariots', 'phar_sea_pel_oxen',
                            num_engines=16, num_mounts=2, entity='phar_infantry_medium_no_shield'),
                       land(FEN, 'hu1_wm_chariot01_spear', 'phar_main_can_chariots', 'phar_gen_can_horse_heavy_armour_medium',
                            officers_key=CAN, num_engines=28, num_mounts=2),
                       land(HORSE, 'hu1_centa_hr1_warhorse_lance_sword_shield', mount='phar_map_horse_medium_meso',
                            num_mounts=60, entity='phar_cavalry'),
                       land(GENC, 'hu1_wm_chariot01_sword_and_bow', 'phar_main_egy_seneny_light_chariots',
                            'phar_gen_egy_horse_medium', num_engines=28, num_mounts=2),
                       land(FOOT, 'hu1_basic_sword_and_shield', entity='phar_infantry')],
        'land_units_officers': [officers(SRC, SRC), officers(HIT, HIT), officers(OXEN, OXEN), officers(CAN, CAN),
                                officers(HORSE), officers(GENC, 'phar_main_bodyguard_hero_can_chariot_bow',
                                                          'phar_main_bodyguard_hero_can_bay_chariot_bowman')],
        JUNC: [{'battle_personality': f'{SRC}_bow', 'group': SRC}, {'battle_personality': f'{SRC}_whip', 'group': SRC},
               {'battle_personality': f'{HIT}_shield', 'group': HIT}, {'battle_personality': f'{HIT}_spearman', 'group': HIT},
               {'battle_personality': f'{HIT}_whip', 'group': HIT},
               {'battle_personality': f'{OXEN}_swordsman', 'group': OXEN}, {'battle_personality': f'{OXEN}_whip', 'group': OXEN},
               {'battle_personality': f'{CAN}_spearman', 'group': CAN}, {'battle_personality': f'{CAN}_whip', 'group': CAN},
               {'battle_personality': 'phar_main_bodyguard_hero_can_chariot_bow_whip',
                'group': 'phar_main_bodyguard_hero_can_chariot_bow'}],
        'battle_personalities': [
            pers(f'{SRC}_bow', 'hu1_wm_chariot01_sword_and_bow2', attach='be_crew_1'),
            pers(f'{SRC}_whip', 'hu1_wm_chariot01_whip'),
            pers(f'{HIT}_shield', 'hu1_wm_chariot01_shield', attach='be_crew_2'),
            pers(f'{HIT}_spearman', 'hu1_wm_chariot01_spear', attach='be_crew_1'), pers(f'{HIT}_whip', 'hu1_wm_chariot01_whip'),
            pers(f'{OXEN}_swordsman', 'hu1_wm_chariot01_spear'), pers(f'{OXEN}_whip', 'hu1_wm_chariot01_whip'),
            pers(f'{CAN}_spearman', 'hu1_wm_chariot01_spear'), pers(f'{CAN}_whip', 'hu1_wm_chariot01_whip'),
            pers('phar_main_bodyguard_hero_can_chariot_bow_whip', 'hu1_wm_chariot01_whip', f'{SRC}_whip'),
            pers('phar_main_bodyguard_hero_can_bay_chariot_bowman', 'hu1_gen_wm_chariot01_sword_and_bow',
                 f'{SRC}_bow', entity='phar_chariot_hero')],
        'battlefield_engines': [{'key': 'phar_main_egy_seneny_light_chariots', 'model': 'phar_chariot_egy_light',
                                 'variant': 'phar_main_egyptian_chariot_01', 'battle_entity': 'phar_chariot_medium',
                                 'engine_type': 'chariot', 'rider_attachment_point': 'be_crew_0',
                                 'draught_attachment_point': 'be_horse_0', 'gun_animation_table': '', 'missile_weapon': ''},
                                {'key': 'phar_main_hit_chariots', 'model': 'phar_chariot_hit', 'variant': '',
                                 'battle_entity': 'phar_chariot_heavy', 'engine_type': 'chariot'}],
        'mounts': [{'key': 'phar_gen_egy_horse_medium', 'animation': 'hr1_warhorse_draught', 'entity': 'phar_chariot_horse_medium',
                    'variant': 'phar_gen_egy_horse_medium', 'voiceover': '', 'audio_armour_type': ''},
                   {'key': 'phar_map_horse_medium_meso', 'animation': 'hr1_warhorse', 'entity': 'phar_horse_medium',
                    'variant': 'phar_map_horse_medium_meso', 'voiceover': '', 'audio_armour_type': ''}],
        'unit_variants': [{'unit': u, 'name': u, 'faction': '', 'variant': v, 'unit_card': u} for u, v in (
            (SRC, MILITIA), (HIT, MILITIA), (OXEN, f'{OXEN}_swordsman'), (FEN, MILITIA), (HORSE, 'phar_map_assur_rider'),
            (GENC, MILITIA), (FOOT, 'phar_main_nat_royal_khopesh_guards'))],
        'variants': [var(MILITIA), var(f'{SRC}_bow', scale_variation='0.06'), var(f'{SRC}_whip'),
                     var(f'{HIT}_shield'), var(f'{HIT}_spearman'), var(f'{HIT}_whip'), var(f'{OXEN}_swordsman'),
                     var(f'{OXEN}_whip'), var(f'{CAN}_spearman'), var(f'{CAN}_whip')],
        'battle_animations_table': [{'key': k, 'skeleton': 'humanoid01'} for k in (
            'hu1_wm_chariot01_sword_and_bow2', 'hu1_wm_chariot01_whip', 'hu1_wm_chariot01_spear', 'hu1_wm_chariot01_shield',
            'hu1_wm_chariot01_sword_and_bow', 'hu1_basic_sword_and_shield')] +
        [{'key': 'hr1_warhorse_draught', 'skeleton': 'horse01'}],
    })


# ---------------------------------------------------------------- M0

def t_describe():
    g, f = game(), game_files()
    d = ch.describe(g, f, SRC)
    check('M0: a chariot unit is a chariot, 28 chariots, 2 crew each', d['kind'] == 'chariot' and d['chariot']['count'] == 28
          and d['crew'] == 2 and d['men'] == 56, str({k: d.get(k) for k in ('kind', 'crew', 'men')}))
    check('M0: the chariot and its horses (2 per chariot, CA\'s draught table)',
          d['chariot']['model'] == 'phar_chariot_egy_light' and d['horse']['per'] == 2
          and d['horse']['animations'] == 'hr1_warhorse_draught', str(d['horse']))
    r = {x['role']: x for x in d.get('roles', [])}
    check('M0: two crew roles in CA\'s order, in plain words', [x['role'] for x in d['roles']] == ['bow', 'whip']
          and r['bow']['label'] == 'Archer' and r['bow']['weapon'] == 'bow' and r['whip']['label'] == 'Driver'
          and r['whip']['weapon'] == 'whip', str([(x['role'], x['label'], x['weapon']) for x in d['roles']]))
    check('M0: each role\'s animation table, skeleton, look and attach bone',
          r['bow']['animations'] == 'hu1_wm_chariot01_sword_and_bow2' and r['bow']['skeleton'] == 'humanoid01'
          and r['bow']['look'] == f'{SRC}_bow' and r['bow']['attach'] == 'be_crew_1'
          and r['whip']['animations'] == 'hu1_wm_chariot01_whip', str(r['bow']))
    check('M0: the look read from its model list: what he wears and holds',
          r['bow']['look_read'] and r['bow']['held'] == ['bow'] and 'quiver' in r['bow']['worn']
          and 'body' in r['bow']['worn'], str((r['bow']['worn'], r['bow']['held'])))
    check('M0: no leftover crew, no warnings', 'others' not in d and d['warnings'] == [], str(d['warnings']))

    d = ch.describe(g, f, HIT)
    check('M0: a 3-crew chariot lists 3 roles (shield bearer, spearman, driver)',
          d['crew'] == 3 and [x['label'] for x in d['roles']] == ['Shield bearer', 'Spearman', 'Driver'],
          str([x['label'] for x in d['roles']]))
    d = ch.describe(g, f, OXEN)
    check('M0: oxen chariot, 4 crew and 2 roles: the other 2 are the unit\'s own figure',
          d['crew'] == 4 and len(d['roles']) == 2 and (d.get('others') or {}).get('count') == 2
          and d['others']['look'] == f'{OXEN}_swordsman', str(d.get('others')))
    d = ch.describe(g, f, FEN)
    check('M0: a unit sharing another unit\'s officers row reads that group',
          d['officers'] == CAN and [x['role'] for x in d['roles']] == ['spearman', 'whip'], str(d.get('roles')))
    d = ch.describe(g, f, HORSE)
    check('M0: a horseman unit: rider and horse, no crew', d['kind'] == 'cavalry' and d['rider']['animations']
          == 'hu1_centa_hr1_warhorse_lance_sword_shield' and d['horse']['animations'] == 'hr1_warhorse', str(d))
    d = ch.describe(g, f, FOOT)
    check('M0: a foot unit is none', d['kind'] == 'none' and 'roles' not in d)
    d = ch.describe(g, f, GENC)
    check('M0: a general\'s chariot: him plus a shared crew group', d['general'] and d['general_figure']['personality']
          == 'phar_main_bodyguard_hero_can_bay_chariot_bowman' and len(d['roles']) == 1 and d['warnings'] == [],
          str((d.get('general_figure'), d['warnings'])))

    gb = game(); gb.broken = {'battle_personalities'}
    d = ch.describe(gb, f, SRC)
    check('M0: an unreadable table is reported, not a crash', 'error' in d and 'battle_personalities' in d['error'], d.get('error'))
    g2 = game(); g2.t['battle_personalities'] = [p for p in g2.t['battle_personalities'] if p['key'] != f'{SRC}_bow']
    d = ch.describe(g2, f, SRC)
    check('M0: a missing role is a warning', any(f'{SRC}_bow' in w for w in d['warnings']), str(d['warnings']))
    g3 = game(); g3.t['variants'] = [v for v in g3.t['variants'] if v['variant_name'] != f'{SRC}_whip']
    d = ch.describe(g3, game_files(), SRC)
    check('M0: a look not in variants is a warning', any('not in the game\'s variants' in w for w in d['warnings']), str(d['warnings']))


# ---------------------------------------------------------------- P0

def unit_rows(g, src=SRC, key=KEY, men=None):
    """What clone_unit makes for a copied unit (before its own art)."""
    m = dict(next(r for r in g.t['main_units'] if r['unit'] == src), unit=key, land_unit=key)
    if men is not None:
        m['num_men'] = men
    lr = dict(next(r for r in g.t['land_units'] if r['key'] == src), key=key)
    uv = dict(next(r for r in g.t['unit_variants'] if r['unit'] == src), name=key, unit=key)
    return {'main_units': [m], 'land_units': [lr], 'unit_variants': [uv]}


def own_art(rows, key=KEY, mode='whole', template=MILITIA):
    """The files unit_art.build writes for the unit's own model (section 7), made by its own functions."""
    base = f'variantmeshes/_variantmodels/humanoid01s/{MOD}/{key}'
    geo, wsm, mat = f'{base}/{key}.rigid_model_v2', f'{base}/{key}.wsmodel', f'{base}/materials/{key}_weighted4.xml.material'
    tex = {s: f'{base}/tex/{key}_{s}.dds' for s, _ in ua.TEXTURES}
    blank = f'{base}/tex/{key}_no_decal'
    if mode == 'parts':
        text, _ = ua.make_parts_definition(LOOKS[template], {'Body': [wsm], 'Helm': [wsm]}, keep_decals=True, blank_decal=blank)
    else:
        text, _ = ua.make_definition(LOOKS[template], wsm, mode, keep_decals=True, blank_decal=blank)
    files = {f'variantmeshes/variantmeshdefinitions/{key}.variantmeshdefinition': text.encode(), geo: b'RMV2',
             wsm: ua.make_wsmodel(geo, [[mat]] * 4).encode(),
             mat: ua.make_material(game_files().read(ua.TEMPLATES[4][1]), f'{key}_weighted4.xml', tex).encode(),
             blank + '.texture_array': b'x', blank + '_01.dds': ua.blank_decal_dds()}
    files.update({p: b'DDS ' for p in tex.values()})
    v = dict(var(MILITIA), variant_name=key, variant_filename=key, low_poly_filename=f'{MOD}\\{key}\\{key}_standin')
    rows.setdefault('variants', []).append(v)
    for r in rows['unit_variants']:
        r['variant'] = key
    return files


def spec(crew=None, art=True, src=SRC, key=KEY, **kw):
    s = {'clone_from': src, 'key': key, 'name': 'Sun Chariots'}
    if art:
        s['art'] = {'folder': 'C:\\TWTest\\sun', 'mode': 'whole', 'skin': ['skin']}
    if crew is not None:
        s['crew'] = crew
    s.update(kw)
    return s


def run(g, s, rows, art_files=None, files=None):
    log, warns = {}, []
    out = ch.apply(g, files or game_files(), s, rows, art_files or {}, MOD, log, warns)
    return out, log, warns


def problem(g, s, rows, art_files=None):
    try:
        run(g, s, rows, art_files)
    except uc.Problem as e:
        return str(e)
    return None


def t_crew_wears_unit_model():
    g = game(); before = copy.deepcopy(g.t); rows = unit_rows(g); art = own_art(rows)
    out, log, warns = run(g, spec({f'{SRC}_bow': 'unit', f'{SRC}_whip': 'unit'}), rows, art)
    vs = {r['variant_name']: r for r in rows['variants']}
    ps = {r['key']: r for r in rows.get('battle_personalities', [])}
    check('P0: a variants row per crew role, under the unit\'s key', {f'{KEY}_bow', f'{KEY}_whip'} <= set(vs), str(list(vs)))
    check('P0: the role keeps its CA scale; the own far-away stand-in', vs[f'{KEY}_bow']['scale_variation'] == '0.06'
          and vs[f'{KEY}_bow']['low_poly_filename'] == f'{MOD}\\{KEY}\\{KEY}_standin', str(vs[f'{KEY}_bow']))
    check('P0: personality copies: CA\'s animations, figure, attach bone; the own look',
          ps.get(f'{KEY}_bow', {}).get('variant') == f'{KEY}_bow'
          and ps[f'{KEY}_bow']['man_animations_table'] == 'hu1_wm_chariot01_sword_and_bow2'
          and ps[f'{KEY}_bow']['rider_attachment_point'] == 'be_crew_1' and ps[f'{KEY}_whip']['battle_entity'] == 'phar_charioteer',
          str(ps.get(f'{KEY}_bow')))
    j = rows.get(JUNC, [])
    check('P0: the crew group under the unit\'s key, in CA\'s order',
          [(r['battle_personality'], r['group']) for r in j] == [(f'{KEY}_bow', KEY), (f'{KEY}_whip', KEY)], str(j))
    off = rows.get('land_units_officers', [])
    check('P0: officers row copied under the key, pointing at the new group; the unit points at it',
          len(off) == 1 and off[0]['key'] == KEY and off[0]['additional_personalities'] == KEY
          and off[0]['personality_location'] == 'front' and rows['land_units'][0]['officers'] == KEY, str(off))
    bow_def = out.get(f'variantmeshes/variantmeshdefinitions/{KEY}_bow.variantmeshdefinition', b'').decode()
    whip_def = out.get(f'variantmeshes/variantmeshdefinitions/{KEY}_whip.variantmeshdefinition', b'').decode()
    wsm = f'variantmeshes/_variantmodels/humanoid01s/{MOD}/{KEY}/{KEY}.wsmodel'
    check('P0: the archer\'s look is from HIS CA look: keeps bow and quiver, wears the model',
          BOW in bow_def and QUIVER in bow_def and wsm in bow_def and SPEAR not in bow_def)
    check('P0: the driver keeps his whip', WHIP in whip_def and wsm in whip_def and BOW not in whip_def)
    check('P0: the skin\'s face paint is the blank decal, as section 7\'s', f'{KEY}_no_decal' in bow_def)
    check('P0: section 7\'s model files are reused, not copied (only 2 new definitions)',
          sorted(out) == sorted([f'variantmeshes/variantmeshdefinitions/{KEY}_bow.variantmeshdefinition',
                                 f'variantmeshes/variantmeshdefinitions/{KEY}_whip.variantmeshdefinition']), str(list(out)))
    check('P0: nothing of CA\'s changed', g.t == before)
    check('P0: a note in plain words', any('Chariot crew' in n and 'archer (bow) wears your model' in n
                                           for n in log.get('notes', [])), str(log.get('notes')))
    check('P0: no warnings', warns == [], str(warns))
    have = lambda t, c: g.keys_of(t, c) | {r.get(c) for r in rows.get(t, [])}
    ok = (rows['land_units'][0]['officers'] in have('land_units_officers', 'key')
          and all(r['battle_personality'] in have('battle_personalities', 'key') for r in j)
          and all(p['variant'] in have('variants', 'variant_name') for p in rows['battle_personalities']))
    check('P0: the chain unit -> officers -> group -> personality -> variant resolves', ok)
    check('P0: unit size untouched (56 men, 28 chariots)', rows['land_units'][0]['num_engines'] == 28)


def t_mixed_and_modes():
    g = game(); rows = unit_rows(g); art = own_art(rows)
    out, log, _ = run(g, spec({f'{SRC}_bow': 'unit'}), rows, art)
    j = rows.get(JUNC, [])
    check('P0 mixed: the driver keeps CA\'s look (CA\'s personality in the new group, no copy)',
          [(r['battle_personality'], r['group']) for r in j] == [(f'{KEY}_bow', KEY), (f'{SRC}_whip', KEY)]
          and [p['key'] for p in rows['battle_personalities']] == [f'{KEY}_bow'], str(j))
    check('P0 mixed: the note says who keeps CA\'s look', any("driver (whip) keeps CA's look" in n for n in log['notes']),
          str(log['notes']))
    g = game(); rows = unit_rows(g); art = own_art(rows, mode='parts')
    s = spec({f'{SRC}_bow': 'unit'}); s['art']['mode'] = 'parts'
    out, _, _ = run(g, s, rows, art)
    d = out[f'variantmeshes/variantmeshdefinitions/{KEY}_bow.variantmeshdefinition'].decode()
    check('P0 parts: the role gets the parts in their slots, keeps bow and quiver',
          d.count(f'{KEY}.wsmodel') == 2 and BOW in d and QUIVER in d and 'kilt_01' not in d)
    g = game(); rows = unit_rows(g); art = own_art(rows, mode='armour')
    s = spec({f'{SRC}_bow': 'unit'}); s['art']['mode'] = 'armour'
    out, _, _ = run(g, s, rows, art)
    d = out[f'variantmeshes/variantmeshdefinitions/{KEY}_bow.variantmeshdefinition'].decode()
    v = next(r for r in rows['variants'] if r['variant_name'] == f'{KEY}_bow')
    check('P0 armour only: CA\'s body stays, the armour is the model, the role\'s own CA stand-in',
          'body_01' in d and 'kilt_01' not in d and BOW in d
          and v['low_poly_filename'] == 'man\\skin\\troy_imposters\\troy_imposter_tunic_sword', v['low_poly_filename'])
    g = game(); rows = unit_rows(g, src=HIT, key=KEY); art = own_art(rows)
    out, _, _ = run(g, spec({f'{HIT}_spearman': 'unit', f'{HIT}_shield': 'unit', f'{HIT}_whip': 'ca'}, src=HIT), rows, art)
    check('P0 3 crew: two roles dressed, the driver CA\'s, all three in the group',
          [r['battle_personality'] for r in rows[JUNC]] == [f'{KEY}_shield', f'{KEY}_spearman', f'{HIT}_whip'], str(rows[JUNC]))
    g = game(); rows = unit_rows(g, src=FEN); art = own_art(rows)
    out, _, _ = run(g, spec({f'{CAN}_spearman': 'unit'}, src=FEN), rows, art)
    check('P0 shared officers row: copied from the shared one, the roles named after it',
          rows['land_units_officers'][0]['key'] == KEY and f'{KEY}_spearman' in {p['key'] for p in rows['battle_personalities']},
          str(rows['land_units_officers']))


def t_unit_size():
    g = game(); rows = unit_rows(g, men=60); log = {}
    ch.unit_size(g, spec(set={'main_units.num_men': 60}), rows, log)
    check('size: 60 men -> 30 chariots of 2, with a note', rows['land_units'][0]['num_engines'] == 30
          and any('30 chariots of 2 crew' in n for n in log.get('notes', [])), str(log))
    rows = unit_rows(g, men='60'); rows['land_units'][0]['num_engines'] = '28'
    ch.unit_size(g, spec(), rows, {})
    check('size: numbers written as text stay text', rows['land_units'][0]['num_engines'] == '30')
    p = problem(g, spec(art=False), unit_rows(g, men=57))
    check('size: 57 men on 2-crew chariots is refused, with the nearest sizes', p and 'multiple of 2' in p and '56' in p
          and '58' in p, p)
    rows = unit_rows(g, men=60); rows['land_units'][0]['num_engines'] = 20
    p = problem(g, spec(art=False, set={'main_units.num_men': 60, 'land_units.num_engines': 20}), rows)
    check('size: men and chariots both typed and not matching: refused', p and 'Leave the chariots empty' in p, p)
    rows = unit_rows(g, src=HIT, men=45)
    _, log, _ = run(g, spec(art=False, src=HIT), rows)
    check('size: 3-crew chariots: 45 men -> 15 chariots', rows['land_units'][0]['num_engines'] == 15, str(log))
    rows = unit_rows(g, src=FOOT, men=99); ref = copy.deepcopy(rows)
    run(g, spec(art=False, src=FOOT), rows)
    check('size: a foot unit is left alone', rows == ref)


def t_refusals():
    g = game(); before = copy.deepcopy(g.t)
    p = problem(g, spec(src=HORSE), unit_rows(g, src=HORSE))   # changed by builder "cavalry" (D10 P2a): allowed now
    check('a horseman unit with an own model builds (D10 P2a, test_rider.py); crew on it refused', p is None
          and 'no chariot crew' in (problem(g, spec({'x': 'unit'}, src=HORSE), unit_rows(g, src=HORSE)) or ''), p)
    rows = unit_rows(g, src=HORSE); ref = copy.deepcopy(rows)
    check('a horseman unit without an own model builds as before', problem(g, spec(art=False, src=HORSE), rows) is None
          and rows == ref)
    rows = unit_rows(g, src=GENC); art = own_art(rows)
    p = problem(g, spec({'phar_main_bodyguard_hero_can_chariot_bow_whip': 'unit'}, src=GENC), rows, art)
    # round 9 (separate AI, breakup): a general's crew can be dressed now (test_chariot_breakup.py checks the rows)
    check('a general\'s chariot: dressing its crew builds (round 9; was refused)', p is None, p)
    p = problem(g, spec({'x_bow': 'unit'}, src=FOOT), unit_rows(g, src=FOOT))
    check('refused: crew looks on a unit with no chariot', p and 'no chariot' in p, p)
    rows = unit_rows(g); art = own_art(rows)
    p = problem(g, spec({f'{HIT}_whip': 'unit'}), rows, art)
    check('refused: a role that is not this chariot\'s', p and 'not one of' in p, p)
    rows = unit_rows(g)
    p = problem(g, spec({f'{SRC}_bow': 'unit'}, art=False), rows)
    check('refused: "the unit\'s model" with section 7 off', p and 'section 7 is off' in p, p)
    rows = unit_rows(g); art = own_art(rows)
    p = problem(g, spec({f'{SRC}_bow': 'helmet'}), rows, art)
    check('refused: an unknown look choice', p and 'must be CA' in p, p)
    rows = unit_rows(g); art = own_art(rows)
    p = problem(g, spec({f'{SRC}_bow': {'folder': ''}}), rows, art)
    check('refused: a role folder not given', p and 'art folder' in p, p)
    g2 = game(); g2.t['land_units_officers'].append(officers(KEY))
    rows = unit_rows(g2); art = own_art(rows)
    p = problem(g2, spec({f'{SRC}_bow': 'unit'}), rows, art)
    check('refused: an officers key taken by the game', p and 'another key' in p, p)
    g3 = game(); g3.t['variants'].append(var(f'{KEY}_bow'))
    rows = unit_rows(g3); art = own_art(rows)
    p = problem(g3, spec({f'{SRC}_bow': 'unit'}), rows, art)
    check('refused: a role variant key taken by the game', p and 'another key' in p, p)
    rows = unit_rows(g)
    p = problem(g, spec({f'{SRC}_bow': 'unit'}), rows, {})
    check('refused: section 7 on but its model not made', p and 'was not made' in p, p)
    f = game_files(); del f.d[norm(f'variantmeshes/variantmeshdefinitions/{SRC}_bow.variantmeshdefinition')]
    rows = unit_rows(g); art = own_art(rows)
    try:
        ch.apply(g, f, spec({f'{SRC}_bow': 'unit'}), rows, art, MOD, {}, [])
        p = None
    except uc.Problem as e:
        p = str(e)
    check('refused: the role\'s CA look not in the packs', p and 'not in the game\'s packs' in p, p)
    rows = unit_rows(g); art = own_art(rows); del art[f'variantmeshes/_variantmodels/humanoid01s/{MOD}/{KEY}/{KEY}.rigid_model_v2']
    p = problem(g, spec({f'{SRC}_bow': 'unit'}), rows, art)
    check('refused: a crew look that does not resolve', p and 'does not resolve' in p, p)
    gb = game(); gb.broken = {'battle_personalities'}
    rows = unit_rows(gb); art = own_art(rows)
    p = problem(gb, spec({f'{SRC}_bow': 'unit'}), rows, art)
    check('refused in plain words: crew roles wanted but the table unreadable', p and 'could not be read' in p, p)
    f = game_files(); del f.d[norm(QUIVER)]
    rows = unit_rows(g); art = own_art(rows); w = []
    ch.apply(g, f, spec({f'{SRC}_bow': 'unit'}), rows, art, MOD, {}, w)
    check('a file CA\'s own role look already misses: a warning, not a refusal', any('quiver_01' in x for x in w), str(w))
    check('refusals: nothing of CA\'s changed', g.t == before)


def t_warnings():
    g = game(); rows = unit_rows(g); art = own_art(rows); ref = copy.deepcopy(rows)
    out, log, warns = run(g, spec(), rows, art)
    check('an own model but no crew role chosen: a warning, nothing else changes (older specs build as before)',
          out == {} and rows == ref and any('no chariot crew wears your model' in w for w in warns), str(warns))
    rows = unit_rows(g); art = own_art(rows)
    _, _, warns = run(g, spec({f'{SRC}_bow': 'unit'}, look={'slots': {'helm': 'x'}}, anim={'slots': {'1': 'x'}}), rows, art)
    check('sections 8 and 10 on a chariot unit warn that the crew keep theirs', any('section 8' in w for w in warns)
          and any('section 10' in w for w in warns), str(warns))
    s = spec({f'{SRC}_bow': 'ca', f'{SRC}_whip': None})
    check('wanted(): CA choices are not wanted', ch.wanted(s) == {} and ch.wanted(spec({f'{SRC}_bow': 'unit'})) == {f'{SRC}_bow': 'unit'})


def _sample_model():
    for root in (os.path.join(HERE, 'out', 'extracted'),
                 '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/out/extracted'):
        p = os.path.join(root, 'variantmeshes/_variantmodels/humanoid01s/leg/phar_elit_pha_generic_leg_01/'
                         'phar_elit_pha_generic_leg_01.rigid_model_v2')
        if os.path.isfile(p):
            return p
    return None


def t_role_folder():
    """A crew role wearing its own folder, built by unit_art.build from the role's CA look."""
    sample = _sample_model()
    if not sample:
        print('[SKIP] role folder: no CA sample model to stand in for the user\'s (Extract unit art samples)')
        return
    tmp = tempfile.mkdtemp(prefix='chariot_test_')
    try:
        shutil.copy(sample, os.path.join(tmp, 'driver.rigid_model_v2'))
        for s, _ in ua.TEXTURES:
            open(os.path.join(tmp, f'driver_{s}.dds'), 'wb').write(b'DDS ')
        g = game(); before = copy.deepcopy(g.t); rows = unit_rows(g); art = own_art(rows)
        role_art = {'folder': tmp, 'mode': 'whole', 'skin': []}
        out, log, warns = run(g, spec({f'{SRC}_bow': 'unit', f'{SRC}_whip': role_art}), rows, art)
        base = f'variantmeshes/_variantmodels/humanoid01s/{MOD}/{KEY}_whip'
        d = out.get(f'variantmeshes/variantmeshdefinitions/{KEY}_whip.variantmeshdefinition', b'').decode()
        v = next((r for r in rows['variants'] if r['variant_name'] == f'{KEY}_whip'), {})
        check('role folder: its model under <key>_whip, from the driver\'s CA look (keeps the whip)',
              f'{base}/{KEY}_whip.rigid_model_v2' in out and f'{base}/{KEY}_whip.wsmodel' in d and WHIP in d, str(sorted(out))[:300])
        check('role folder: its variants row is the driver\'s (scale), pointing at its own definition',
              v.get('variant_filename') == f'{KEY}_whip' and v.get('scale_variation') == '0', str(v))
        check('role folder: no unit_variants row left behind, the unit\'s own stays',
              [r['variant'] for r in rows['unit_variants']] == [KEY], str(rows['unit_variants']))
        check('role folder: the archer still wears section 7\'s model', f'{KEY}_bow' in {p['key'] for p in rows['battle_personalities']})
        check('role folder: nothing of CA\'s changed', g.t == before)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_unit_art_option():
    g = game()
    row, path = ua.source_variant(g, SRC)
    check('unit_art.source_variant: as before, the unit\'s own look', row['variant_name'] == MILITIA, path)
    row, path = ua.source_variant(g, SRC, f'{SRC}_bow')
    check('unit_art.source_variant(variant=...): a crew role\'s look', row['variant_name'] == f'{SRC}_bow'
          and path.endswith(f'{SRC}_bow.variantmeshdefinition'), path)


def t_pack_rows():
    """The new crew rows write and read back with the game's table layouts (schema_ph_dyn.ron, latest versions)."""
    path = next((p for p in (os.path.join(HERE, 'schema_ph_dyn.ron'),
                             '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/schema_ph_dyn.ron') if os.path.isfile(p)), None)
    if not path:
        print('[SKIP] pack rows: schema_ph_dyn.ron not found')
        return
    import ron, dbcodec
    defs = ron.load(path)['definitions']
    g = game(); rows = unit_rows(g); art = own_art(rows)
    run(g, spec({f'{SRC}_bow': 'unit'}), rows, art)
    for t in ('battle_personalities', JUNC, 'land_units_officers'):
        d = max(defs[t + '_tables'], key=lambda v: v['version'])
        fields = [(f['name'], f['field_type']) for f in d['fields']]
        missing = [n for n, _ in fields if any(n not in r for r in rows[t])]
        back = dbcodec.decode(dbcodec.encode({'version': d['version'], 'fields': fields, 'rows': rows[t]}), defs, t)['rows']
        same = all(b.get(n) == (r.get(n) or (False if ft == 'Boolean' else '')) for b, r in zip(back, rows[t]) for n, ft in fields)
        check(f'pack rows: {t} (version {d["version"]}) has every field and reads back', not missing and same
              and len(back) == len(rows[t]), f'missing {missing}' if missing else '')


def t_measured():
    """The shape the module relies on, on CA's own chariot units, if the Assembly Kit tables are on this machine."""
    db = os.environ.get('TW_AK_DB') or '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/assembly_kit/raw_data/db'
    need = ('main_units', 'land_units', 'land_units_officers', 'variants')
    if not all(os.path.isfile(os.path.join(db, t + '.xml')) for t in need):
        print('[SKIP] measured: Assembly Kit tables not found')
        return
    import xml.etree.ElementTree as ET

    def rows(t):
        return [{c.tag: (c.text or '') for c in e} for e in ET.parse(os.path.join(db, t + '.xml')).getroot() if e.tag == t]
    mu = {r['land_unit']: r for r in rows('main_units')}
    off = {r['key']: r for r in rows('land_units_officers')}
    var = {r['variant_name'] for r in rows('variants')}
    chariots = [r for r in rows('land_units') if r.get('engine') and r['key'].startswith('phar') and r['key'] in mu
                and mu[r['key']]['caste'] == 'chariot']
    even = [r for r in chariots if int(r['num_engines'] or 0) and int(mu[r['key']]['num_men']) % int(r['num_engines']) == 0]
    check('measured: every regular chariot unit\'s men share evenly over its chariots', len(even) == len(chariots)
          and len(chariots) > 30, f'{len(even)} of {len(chariots)}')
    grouped = [r for r in chariots if (off.get(r['officers']) or {}).get('additional_personalities')]
    named = [r for r in grouped if any(v.startswith(off[r['officers']]['additional_personalities'] + '_') for v in var)]
    check('measured: most have a crew group with role looks named <group>_<role>',
          len(named) >= 0.6 * len(chariots), f'{len(named)} of {len(chariots)} ({len(grouped)} with a group)')


if __name__ == '__main__':
    for t in (t_describe, t_crew_wears_unit_model, t_mixed_and_modes, t_unit_size, t_refusals, t_warnings,
              t_role_folder, t_unit_art_option, t_pack_rows, t_measured):
        t()
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
