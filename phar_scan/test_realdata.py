"""Self-test against the shapes read from CA's REAL files and rows (round 7, builder "realdata").

Written 8 Dec 2026 by a separate AI (Claude, builder "realdata"), not by this toolkit's author. Design:
docs/designs/realdata.md. Pure Python with fakes shaped exactly like what the unit editor read from the user's game on
8 Dec 2026 (the "Chariot and crew" / "Chariot body" read-outs of 10 chariot units, and the chariots and horses copied
for Blender): no CA file is needed or shipped; the numbers below are facts, not CA data.

- Crews: the Hittite general's chariots (48 men, 16 chariots, 3 roles + the general), the oxen chariot (64 men, 16
  chariots, 4 roles: 3 swordsmen on the FOOT table hu1_basic_sword_and_shield at ap_crewposition_1..3 + the whip at
  ap_crewposition_0), the Mesopotamian bowman_1 / bowman_2, the Mycenaean 'spearmen' and 'wip' (CA's typo).
- Chariot bodies: the real tombchariot01 bone list (35 bones; the oxen 36 with ap_crewposition_3 at 33), one model row
  at range 0 for a 4-LOD model at 30/60/120/1000 m, engine key, model key and file name all different (Mycenaean),
  weighted2 vertices with CA's one-byte blends.
- Horses: CA's real look slot names [body, trappings], [body, Skin, trappings], [body, Skin], [reins, horse],
  [horse, reins].
The foot-table crew's own clips use CA's animation samples (ca_samples) and are skipped without them.

    py test_realdata.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import copy
import json
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np   # noqa: E402
import rmv2   # noqa: E402
import unit_creator as uc   # noqa: E402
import unit_chariot as ch   # noqa: E402
import unit_chariot_body as cb   # noqa: E402
import unit_horse as uh   # noqa: E402
import test_chariot as tc   # noqa: E402  (its fakes and helpers; its tests run only as a script)
import test_chariot_body as tcb   # noqa: E402
from assets import norm   # noqa: E402

RESULTS = []
HITG = 'phar_main_bodyguard_hitt_gen_chariot_bow_heavy_large'
OXEN = 'phar_sea_fac_pel_oxen_chariots'
MESO = 'phar_map_meso_elite_euphrats_tigers_chariots'
MYC = 'phar_map_fac_myc_heavy_reinforced_chariots'
FOOTSWS = 'hu1_basic_sword_and_shield'
AP = 'ap_crewposition_'
KEY, MOD = 'my_mod_real_chariots', 'my_mod'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


# ---------------------------------------------------------------- crews, as read from the real tables

def real_game():
    """test_chariot's game plus four units shaped as the real read-out (roles, tables, attach points, men, chariots)."""
    g = tc.game()
    t = g.t
    units = (
        # unit, men, chariots, caste, [(role, table, attach)], general personality
        (HITG, 48, 16, 'lord', [('bowman', 'hu1_wm_chariot01_sword_and_bow', AP + '2'),
                                ('shieldbearer', 'hu1_wm_chariot01_shield', AP + '1'),
                                ('whip', 'hu1_wm_chariot01_whip', AP + '0')], f'{HITG}_general'),
        (OXEN, 64, 16, 'chariot', [('whip', 'hu1_wm_chariot01_whip', AP + '0')]
         + [(f'swordsman{i}', FOOTSWS, f'{AP}{i}') for i in (1, 2, 3)], ''),
        (MESO, 48, 16, 'chariot', [('bowman_1', 'hu1_wm_chariot01_sword_and_bow', AP + '1'),
                                   ('bowman_2', 'hu1_wm_chariot01_sword_and_bow', AP + '2'),
                                   ('whip', 'hu1_wm_chariot01_whip', AP + '0')], ''),
        (MYC, 32, 16, 'chariot', [('spearmen', 'hu1_wm_chariot01_spear', AP + '1'),
                                  ('wip', 'hu1_wm_chariot01_whip', AP + '0')], ''))
    for unit, men, eng, caste, roles, gen in units:
        t['main_units'] = [r for r in t['main_units'] if r['unit'] != unit]
        t['land_units'] = [r for r in t['land_units'] if r['key'] != unit]
        t['land_units_officers'] = [r for r in t['land_units_officers'] if r['key'] != unit]
        t[ch.JUNC] = [r for r in t[ch.JUNC] if r['group'] != unit]   # test_chariot's older oxen guess goes
        t['battlefield_engines'].append({'key': f'{unit}_engine', 'model': f'{unit}_model', 'variant': '',
                                         'battle_entity': 'phar_chariot_heavy', 'engine_type': 'Generic_No_Crew_Rotate',
                                         'rider_attachment_point': '', 'draught_attachment_point': 'ap_draughtposition',
                                         'gun_animation_table': 'wm_tomb_chariot01', 'missile_weapon': ''})
        t['main_units'].append({'unit': unit, 'land_unit': unit, 'caste': caste, 'num_men': men})
        t['land_units'].append(tc.land(unit, roles[0][1], f'{unit}_engine', 'phar_gen_egy_horse_medium',
                                       num_engines=eng, num_mounts=2))
        t['land_units_officers'].append(tc.officers(unit, unit, gen))
        for role, table, at in roles:
            k = f'{unit}_{role}'
            t[ch.JUNC].append({'battle_personality': k, 'group': unit})
            t['battle_personalities'].append(dict(tc.pers(k, table, attach=at), type='autonomous_rider',
                                                  battle_entity='troy_infantry_light'))
            t['variants'].append(tc.var(k))
        if gen:
            t['battle_personalities'].append(tc.pers(gen, 'hu1_gen_wm_chariot01_sword_and_bow', f'{unit}_bowman',
                                                     attach=AP + '2', entity='phar_chariot_hero'))
        t['unit_variants'].append({'unit': unit, 'name': unit, 'faction': '', 'variant': f'{unit}_{roles[0][0]}',
                                   'unit_card': unit})
        t['battle_animations_table'] += [{'key': tb, 'skeleton': 'humanoid01'} for _r, tb, _a in roles
                                         if tb not in {r['key'] for r in t['battle_animations_table']}]
    return g


def real_files():
    extra = {}
    for unit, roles in ((HITG, ('bowman', 'shieldbearer', 'whip')), (OXEN, ('whip', 'swordsman1', 'swordsman2', 'swordsman3')),
                        (MESO, ('bowman_1', 'bowman_2', 'whip')), (MYC, ('spearmen', 'wip'))):
        for r in roles:
            held = {'whip': tc.WHIP, 'wip': tc.WHIP, 'spearmen': tc.SPEAR, 'shieldbearer': tc.SHIELD}.get(r, tc.BOW)
            if r.startswith('swordsman'):
                held = tc.SPEAR   # CA's: a dirk and a shield; any held model will do here
            extra[f'variantmeshes/variantmeshdefinitions/{unit}_{r}.variantmeshdefinition'] = tc.definition(('weapon_1', held))
    return tc.game_files(extra)


def t_crews():
    g, f = real_game(), real_files()
    d = ch.describe(g, f, HITG)
    check("Hittite general: 3 crew per chariot (48 men on 16), 3 roles and the general: no warning (it was false)",
          d['crew'] == 3 and len(d['roles']) == 3 and d['warnings'] == [] and 'others' not in d, str(d['warnings']))
    gf = d.get('general_figure') or {}
    check("Hittite general: the read-out says he rides one chariot, in the archer's place (his attach point)",
          'rides one of the 16 chariots' in gf.get('rides', '') and "archer's place" in gf.get('rides', ''), gf.get('rides'))
    check('Hittite general: roles in plain words (Archer, Shield bearer, Driver)',
          [r['label'] for r in d['roles']] == ['Archer', 'Shield bearer', 'Driver'], str([r['label'] for r in d['roles']]))
    g2 = real_game()
    g2.t['battle_personalities'] = [dict(p, rider_attachment_point='') if p['key'] == f'{HITG}_general' else p
                                    for p in g2.t['battle_personalities']]
    gf = ch.describe(g2, f, HITG).get('general_figure') or {}
    check("a general without an attach point: 'in a crewman's place'", "a crewman's place" in gf.get('rides', ''),
          gf.get('rides'))
    g3 = real_game()
    for r in g3.t['main_units']:
        if r['unit'] == HITG:
            r['num_men'] = 32   # 2 per chariot: 3 roles really are too many
    d3 = ch.describe(g3, f, HITG)
    check('a real overcount is still warned (3 roles on 2-man chariots), without the general in it',
          any('3 crew roles, more than the 2 men' in w for w in d3['warnings']), str(d3['warnings']))

    d = ch.describe(g, f, OXEN)
    sw = [r for r in d['roles'] if r['role'].startswith('swordsman')]
    check('oxen chariot: 4 crew, 4 real roles (3 swordsmen + the whip), nobody left over',
          d['crew'] == 4 and len(d['roles']) == 4 and 'others' not in d and d['warnings'] == [], str(d.get('others')))
    check("oxen swordsmen: 'Swordsman 1..3', sword and shield, on the foot table, at ap_crewposition_1..3",
          [r['label'] for r in sw] == ['Swordsman 1', 'Swordsman 2', 'Swordsman 3']
          and all(r['weapon'] == 'sword and shield' and r['foot_table'] and r['animations'] == FOOTSWS for r in sw)
          and [r['attach'] for r in sw] == [AP + '1', AP + '2', AP + '3'],
          str([(r['label'], r['weapon'], r['foot_table'], r['attach']) for r in sw]))
    check('oxen whip: a chariot table, not a foot table',
          [(r['label'], r['foot_table']) for r in d['roles'] if r['role'] == 'whip'] == [('Driver', False)])
    d = ch.describe(g, f, MESO)
    check("Mesopotamian bowman_1 / bowman_2 read 'Archer 1' / 'Archer 2'",
          [r['label'] for r in d['roles']] == ['Archer 1', 'Archer 2', 'Driver'], str([r['label'] for r in d['roles']]))
    d = ch.describe(g, f, MYC)
    check("Mycenaean 'spearmen' and CA's typo 'wip' read Spearman and Driver",
          [(r['label'], r['weapon']) for r in d['roles']] == [('Spearman', 'spear'), ('Driver', 'whip')],
          str([(r['label'], r['weapon']) for r in d['roles']]))
    check('the old fakes still read as before (Egyptian: Archer + Driver, no warning)',
          [r['label'] for r in ch.describe(g, f, tc.SRC)['roles']] == ['Archer', 'Driver'])
    # the build: an oxen swordsman wears your model (the foot table changes nothing for P0)
    rows = tc.unit_rows(g, OXEN, KEY)
    art = tc.own_art(rows, key=KEY)
    log, warns = {}, []
    out = ch.apply(g, f, tc.spec({f'{OXEN}_swordsman2': 'unit'}, src=OXEN, key=KEY), rows, art, MOD, log, warns)
    ps = {r['key']: r for r in rows.get('battle_personalities', [])}
    check('oxen build: swordsman 2 wears your model, keeps his foot table and his attach point',
          ps.get(f'{KEY}_swordsman2', {}).get('man_animations_table') == FOOTSWS
          and ps[f'{KEY}_swordsman2']['rider_attachment_point'] == AP + '2'
          and len(rows[ch.JUNC]) == 4, str(ps)[:200])


# ---------------------------------------------------------------- a foot-table crewman takes your clips (CA's samples)

def t_foot_crew_clips():
    import test_chariot_anim as tca
    import unit_anim as uanim
    import unit_crew_anim as ucrew
    if not tca.SAMPLES or not os.path.isfile(os.path.join(tca.SAMPLES, uanim.TABLES)):
        print('[SKIP] foot-table crew clips: no CA animation samples (Extract animation samples; or set TW_CA_SAMPLES)')
        return
    tables = uanim.Tables(tca.Disk())
    files = tca.fake_game_files(tables)
    # the foot table's clips the samples lack, faked as test_chariot_anim fakes the crew's: CA's crew stand for stands
    # and idles, CA's spearman turned to the blow's direction for attacks
    stand, spear = tca.raw(tca.CREW_STAND + '.anim'), tca.raw(tca.SPEARMAN + '.anim')
    for a in ucrew.crew_actions(tables, files, FOOTSWS):
        for r in tables.frg(FOOTSWS)['rows']:
            if r['slot'] == a['slot'] and not files.exists(r['anim']):
                files.extra[norm(r['anim'])] = uanim.turned(spear, a['bearing'] or 0.0) if a['kind'] == 'attack' else stand
    acts = ucrew.crew_actions(tables, files, FOOTSWS)
    kinds = {}
    for a in acts:
        kinds.setdefault(a['kind'], []).append(a['slot'])
    check('foot table: the crewman\'s own actions are its stand, standing/combat idles and standing attacks',
          kinds.get('stand') == [1] and 32 in kinds.get('idle', []) and 482 in kinds.get('idle', [])
          and set(range(505, 515)) <= set(kinds.get('attack', [])) and not {525, 526, 527} & set(kinds.get('attack', []))
          and all(a['slot'] < 1000 for a in acts), str({k: v[:6] for k, v in kinds.items()}))
    check('foot table: walking, running and charging are not his', not any(
        k in ('walk', 'run', 'charge') for k in kinds), str(sorted(kinds)))
    folder, clips = tca.clips_folder()
    try:
        slots, lines = ucrew.autofill(tables, files, FOOTSWS, clips)
        check('Use my clips on a foot-table crewman: stand, idles and attacks filled (not "no chariot crew actions")',
              '1' in slots and '505' in slots and any(l.startswith('Attacks in') for l in lines)
              and not any('no chariot crew actions' in l for l in lines), ' | '.join(lines)[:300])
        g = real_game()
        u = tc.spec(None, art=False, src=OXEN, key=KEY)
        u['crew_anim'] = {f'{OXEN}_swordsman1': {'clips': folder, 'slots': slots}}
        rows = tc.unit_rows(g, OXEN, KEY)
        log, warns = {}, []
        ch.apply(g, files, u, rows, {}, MOD, log, warns)
        got = ucrew.build(g, files, tables, u, rows, log)
        rk = f'{KEY}_swordsman1'
        p = next((r for r in rows.get('battle_personalities', []) if r['key'] == rk), {})
        frg = uanim.read_frg(got[0][1][f'animations/animation_tables/{rk}.frg']) if got else {'rows': []}
        mine = {r['slot']: r for r in frg['rows']}
        check('build: swordsman 1 gets his own table (a copy of the foot table) with your stand and attacks',
              p.get('man_animations_table') == rk and len(got) == 1 and rk in mine.get(1, {}).get('anim', '')
              and rk in mine.get(505, {}).get('anim', ''), str({s: mine[s]['anim'] for s in (1, 505) if s in mine}))
        ca = {r['slot']: r for r in tables.frg(FOOTSWS)['rows']}
        walk = next((s for s, r in ca.items() if '_walk' in r['anim'].lower()), None)
        check("build: the foot table's walk stays CA's in his copy", walk is None or mine[walk]['anim'] == ca[walk]['anim'],
              str(walk))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- chariot bodies, as the real files and rows

TOMB = (['animroot', 'root', 'chassis_0', 'axel_0', 'flag_pole_0'] +
        [f'flag_banner_{s}_0' for s in ('left', 'lower_left', 'lower_right', 'mid_left', 'mid_right', 'right')] +
        ['wheel_left_0', 'wheel_right_0', 'flag_banner_left_1', 'flag_banner_lower_left_1', 'flag_banner_lower_left_2',
         'flag_banner_lower_right_1', 'flag_banner_lower_right_2', 'flag_banner_mid_left_1', 'flag_banner_mid_right_1',
         'flag_banner_right_1', 'flag_banner_left_2', 'flag_banner_mid_left_2', 'flag_banner_mid_right_2',
         'flag_banner_right_2', 'pivot_0', 'arkhan_horse_left_0', 'arkhan_horse_outer_left_0',
         'arkhan_horse_outer_right_0', 'arkhan_horse_right_0', AP + '0', AP + '1', AP + '2',
         'ap_draughtposition_0', 'ap_draughtposition_1'])
TOMB_OXEN = TOMB[:33] + [AP + '3'] + TOMB[33:]
MYC_DIR = 'warmachines/chariot/troy_ach_generic_chariot_heavy'
MYC_MODEL = f'{MYC_DIR}/troy_ach_generic_chariot_heavy.rigid_model_v2'
OX_DIR = 'warmachines/chariot/phar_sea_pel_chariot_hamashhith'
OX_MODEL = f'{OX_DIR}/phar_sea_pel_chariot_hamashhith.rigid_model_v2'
USED = (1, 2, 3, 11, 12, 25)   # root, chassis_0, axel_0, wheels, pivot_0: the bones CA's chariot models use


def chariot_model(bones=TOMB, lods=(30.0, 60.0, 120.0, 1000.0), tris=(64, 32, 16, 8), second_byte=0):
    """A weighted2 RMV2 shaped as CA's chariots: skeleton tombchariot01 in the header, 4 LODs, the bones CA's models use,
    some vertices blended CA's way (bones (chassis_0, pivot_0), first byte 127/191/229, second byte 0 or 255)."""
    m = rmv2.Model(version=7, skeleton='tombchariot01')
    for i, (d, n) in enumerate(zip(lods, tris)):
        lod = rmv2.Lod(distance=d, level=i, quality=2 if i == 0 else 0, pad=b'\0\0\0')
        p = rmv2.Part(material_type=rmv2.MATERIAL_WEIGHTED, shader_name=b'default_dry\0')
        p.material = rmv2.Material(vertex_type=rmv2.VERTEX_WEIGHTED2, name='chariot')
        nv = 3 * n
        v = np.zeros(nv, rmv2.VERTEX_DTYPES[rmv2.VERTEX_WEIGHTED2])
        v['pos'][:, 0] = (np.arange(nv) * 0.01).astype(np.float16)
        b = np.array(USED)[np.arange(nv) % len(USED)]
        v['bone'][:, 0], v['bone'][:, 1] = b, b
        v['weight'][:, 0], v['weight'][:, 1] = 255, second_byte
        for k, w in enumerate((127, 191, 229)):
            v['bone'][k] = (2, 25)
            v['weight'][k] = (w, second_byte)
        p.vertices, p.indices = v, np.arange(nv, dtype='<u2')
        lod.parts.append(p)
        m.lods.append(lod)
    return rmv2.write(m)


def body_game():
    """Engine rows as read: one warscape_animated_lod row at range 0 naming the 4-LOD model; the Mycenaean engine's key,
    its model key and its file name all differ; the oxen chariot on its 36-bone skeleton."""
    g = tcb.game()
    t = g.t
    for unit, eng, wa, model, men in ((MYC, MYC, 'troy_ach_heavy_chariot', MYC_MODEL, 32),
                                      (OXEN, 'phar_sea_pel_oxen_chariots', 'phar_sea_pel_chariot_hamashhith', OX_MODEL, 64)):
        t['main_units'].append({'unit': unit, 'land_unit': unit, 'caste': 'chariot', 'num_men': men})
        t['land_units'].append({'key': unit, 'engine': eng, 'num_engines': 16, 'mount': 'phar_gen_egy_horse_medium',
                                'num_mounts': 2, 'articulated_record': 'phar_chariot_heavy', 'officers': unit})
        folder = model.rsplit('/', 1)[0]
        stem = model.rsplit('/', 1)[1][:-len('.rigid_model_v2')]
        t['battlefield_engines'].append(tcb.engine(
            key=eng, model_key=wa, asset_folder=folder, destroyed_model=f'{folder}/{stem}_destroyed.rigid_model_v2',
            destruct_model=f'{folder}/{stem}_destruct.rigid_model_v2', destruct_anim=f'{folder}/{stem}_destruct.anim',
            draught_attachment_point='ap_draughtposition', rider_attachment_point=''))
        t['warscape_animated'].append({'key': wa, 'texture_filename_base': '', 'category': 'war_machine'})
        t['warscape_animated_lod'].append({'key': f'{wa}_0', 'filename': model, 'range': 0.0, 'animated': wa})
    return g


def body_files():
    extra = {}
    for model, bones in ((MYC_MODEL, TOMB), (OX_MODEL, TOMB_OXEN)):
        folder, stem = model.rsplit('/', 1)
        stem = stem[:-len('.rigid_model_v2')]
        extra[model] = chariot_model(bones, second_byte=255 if 'troy' in stem else 0)
        extra[f'{folder}/tech/{stem}.anim'] = tcb.skeleton_anim(bones, 'tombchariot01')
        extra[f'{folder}/tech/{stem}.bone_inv_trans_mats'] = tcb.bitm(len(bones))
        extra[f'{folder}/{stem}_destroyed.rigid_model_v2'] = b'RMV2'
    return tcb.game_files(extra)


def t_chariot_bodies():
    g, f = body_game(), body_files()
    d = cb.describe(g, f, MYC)
    check("Mycenaean: engine key, model key and file differ; the model row's file is found (range 0, 4 LODs inside)",
          d.get('engine') == MYC and d.get('model_key') == 'troy_ach_heavy_chariot' and d.get('model') == MYC_MODEL
          and [m['range'] for m in d['models']] == [0.0] and [l['distance'] for l in d['lods']] == [30, 60, 120, 1000]
          and d['warnings'] == [], str({k: d.get(k) for k in ('engine', 'model_key', 'model', 'warnings')}))
    check('Mycenaean: tombchariot01 in the tech file and the model header, 35 bones, 5 attach points',
          d['skeleton'] == 'tombchariot01' and d['model_skeleton'] == 'tombchariot01' and d['bones'] == 35
          and d['attach'] == [AP + '0', AP + '1', AP + '2', 'ap_draughtposition_0', 'ap_draughtposition_1'], str(d['attach']))
    d = cb.describe(g, f, OXEN)
    check('oxen: 36 bones, ap_crewposition_3 before the draught bones',
          d['bones'] == 36 and d['attach'] == [AP + '0', AP + '1', AP + '2', AP + '3', 'ap_draughtposition_0',
                                                'ap_draughtposition_1'], str(d['attach']))
    tmp = tempfile.mkdtemp(prefix='realdata_body_')
    try:
        folder = tcb.user_folder(tmp, data=chariot_model(TOMB, second_byte=0),
                                 man={'ca_model': MYC_MODEL, 'bones': 35, 'skeleton': 'tombchariot01'})
        rows = tcb.unit_rows(g, MYC, KEY)
        before = copy.deepcopy(g.t)
        log, warns = {}, []
        out = cb.apply(g, f, tcb.spec(folder, MYC, KEY), rows, MOD, log, warns)
        lod = rows.get('warscape_animated_lod', [])
        eng = (rows.get('battlefield_engines') or [{}])[0]
        check('Mycenaean build: one model row (range 0) pointing at ours, engine copied from the engine key with model -> ours',
              len(lod) == 1 and lod[0]['range'] == 0.0 and lod[0]['filename'].endswith(f'{KEY}/{KEY}.rigid_model_v2')
              and lod[0]['animated'] == KEY and eng.get('key') == KEY and eng.get('model') == KEY
              and rows['land_units'][0]['engine'] == KEY, str(lod))
        check('Mycenaean build: CA-style blended weighted2 vertices accepted, no warnings, CA unchanged',
              warns == [] and g.t == before and any(p.endswith('.rigid_model_v2') for p in out), str(warns))
        # oxen: a body made on the 35-bone skeleton is refused, one on its 36 accepted
        p = None
        try:
            cb.apply(g, f, tcb.spec(folder, OXEN, KEY + '_ox'), tcb.unit_rows(g, OXEN, KEY + '_ox'), MOD, {}, [])
        except uc.Problem as e:
            p = str(e)
        check('oxen: a chariot made on 35 bones is refused (the oxen skeleton has 36)', p and '35-bone' in p
              and '36' in p, p)
        ox = tcb.user_folder(tmp, data=chariot_model(TOMB_OXEN), name='my_oxen',
                             man={'ca_model': OX_MODEL, 'bones': 36, 'skeleton': 'tombchariot01'})
        rows = tcb.unit_rows(g, OXEN, KEY + '_ox')
        out = cb.apply(g, f, tcb.spec(ox, OXEN, KEY + '_ox'), rows, MOD, {}, [])
        check('oxen: a body on its own 36 bones builds, with the oxen tech skeleton copied',
              f'warmachines/chariot/{MOD}/{KEY}_ox/tech/{KEY}_ox.anim' in out
              and out[f'warmachines/chariot/{MOD}/{KEY}_ox/tech/{KEY}_ox.anim'] == f.read(
                  f'{OX_DIR}/tech/phar_sea_pel_chariot_hamashhith.anim'), str(sorted(out))[:200])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # the weighted2 rule the add-on and the editor share
    m = rmv2.read(chariot_model(TOMB, second_byte=255))
    w = rmv2.weights(m.lods[0].parts[0].vertices)
    check("weighted2: CA's second byte is not a weight (127/0 and 191/255 read 0.50/0.50 and 0.75/0.25)",
          abs(w[0, 0] - 127 / 255) < 1e-9 and abs(w[0, 1] - 128 / 255) < 1e-9 and abs(w[1, 0] - 0.749) < 1e-3
          and abs(w[1, 1] - 0.251) < 1e-3 and np.allclose(w.sum(1), 1.0), str(w[:3].round(3).tolist()))


# ---------------------------------------------------------------- horse look slots, as CA's real definitions

HV = 'variantmeshes/_variantmodels/horse01'
SHAPES = {'pharaoh chariot': ['body', 'trappings'], 'troy heavy': ['body', 'Skin', 'trappings'],
          'thracian': ['body', 'Skin'], 'meso cavalry': ['reins', 'horse'], 'cimmerian cavalry': ['horse', 'reins']}


def horse_look(slots):
    s = ['<?xml version="1.0" ?><VARIANT_MESH>']
    for n in slots:
        s.append(f'<SLOT name="{n}"><VARIANT_MESH model="{HV}/ca/{n.lower()}_01.wsmodel"><META_DATA>'
                 f'meta_{n.lower()}</META_DATA></VARIANT_MESH></SLOT>')
    s.append('</VARIANT_MESH>')
    return ''.join(s).encode()


def t_horse_slots():
    import xml.etree.ElementTree as ET
    mine = f'{HV}/{MOD}/x_horse/x_horse.wsmodel'
    for what, slots in SHAPES.items():
        text, notes = uh.make_definition(horse_look(slots), mine)
        root = ET.fromstring(text)
        got = [(s.get('name'), [m.get('model') for m in s.findall('VARIANT_MESH')]) for s in root.findall('SLOT')]
        body = uh.body_slot(slots)
        want = [(n, [mine] if n == body else []) for n in slots]
        metas = [m.text for m in root.iter('META_DATA')]
        check(f'horse look {slots} ({what}): your horse in CA\'s {body} slot, the others emptied, CA\'s slot order kept',
              got == want and metas == [f'meta_{body.lower()}'] and notes and body in notes[0], str(got))
    text, notes = uh.make_definition(horse_look(['Skin', 'trappings']), mine)
    root = ET.fromstring(text)
    check('a horse look with neither body nor horse: a Body slot is added (unit_art\'s way)',
          [s.get('name') for s in root.findall('SLOT')] == ['Skin', 'trappings', 'Body'], text[:200])
    # the page names the slot
    import test_horse as th
    g, f = th.game(), th.horse_files()
    look = th.CAV_LOOK
    f.d[norm(f'variantmeshes/variantmeshdefinitions/{look}.variantmeshdefinition')] = horse_look(['reins', 'horse'])
    for n in ('reins', 'horse'):
        p = f'{HV}/ca/{n}_01.wsmodel'
        f.d[norm(p)] = (f'<model version="1"><geometry>{p[:-8]}.rigid_model_v2</geometry><materials></materials>'
                        '</model>').encode()
        f.d[norm(p[:-8] + '.rigid_model_v2')] = b'RMV2'
    d = uh.add_to(g, f, ch.describe(g, f, th.HORSE))
    own = d['horse'].get('own') or {}
    check("page: a cavalry horse look [reins, horse]: your horse goes in 'horse', reins emptied",
          own.get('body_slot') == 'horse' and own.get('emptied') == ['reins'], str(own))
    model = th.sample_model()
    if not model:
        print('[SKIP] horse build on [reins, horse]: no CA sample model (Extract unit art samples)')
        return
    d = th.folder_with(model)
    try:
        out, rows, log, warns = th.run(g, th.spec(folder=d), files=f)
        hk = 'my_mod_horsemen_horse'
        vmd = out.get(f'variantmeshes/variantmeshdefinitions/{hk}.variantmeshdefinition', b'').decode()
        root = ET.fromstring(vmd)
        got = {s.get('name'): [m.get('model') for m in s.findall('VARIANT_MESH')] for s in root.findall('SLOT')}
        check("build on [reins, horse]: the definition keeps CA's slots, your horse in 'horse', reins empty",
              list(got) == ['reins', 'horse'] and got['reins'] == [] and got['horse'] == [f'{HV}/{MOD}/{hk}/{hk}.wsmodel']
              and any("CA's horse slot" in n for n in log['notes']), str(got))
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    for t in (t_crews, t_foot_crew_clips, t_chariot_bodies, t_horse_slots):
        t()
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
