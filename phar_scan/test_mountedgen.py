"""Self-test of generals on chariots and horses wearing the model and taking clips (general_mounted.py) and of the
general's own campaign-map clips (campaign_clips.py, D9 P2).

Written 8 Dec 2026 by a separate AI (Claude, builder "mountedgen"), not by this toolkit's author. Design:
docs/designs/mountedgen.md. Pure Python with fakes shaped like the real rows (test_realdata.py style): the Hittite
general's chariots as the editor read them on the user's PC (48 men on 16 chariots, crew bowman ap_crewposition_2,
shieldbearer _1, whip _0, the general as officer_1), an Egyptian bow general (56 men on 28 chariots, his officers row
shaped as the Assembly Kit's), a legendary lord on hu1s2_wm_chariot01_spear, one of Troy's one-figure mounted heroes
(officers A_blank_record) and a general riding as a cavalry unit's officer. The clip parts use CA's animation samples
(ca_samples: the real animation tables, crew and rider clips, campaign clips and timing files) and are skipped without
them; no CA file is needed or shipped. If the Assembly Kit's tables are found, the kinds are checked on CA's 1,666
generals too.

    py test_mountedgen.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import collections
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_creator as uc   # noqa: E402
import unit_anim as uanim   # noqa: E402
import unit_chariot as ch   # noqa: E402
import unit_rider as urider   # noqa: E402
import hero_creator as hc   # noqa: E402
import general_anim as ganim   # noqa: E402
import general_art as gart   # noqa: E402
import general_creator as gcr   # noqa: E402
import general_mounted as gm   # noqa: E402
import campaign_clips as cc   # noqa: E402
import unit_campaign_figure as cf   # noqa: E402
import anim_meta   # noqa: E402
import test_chariot as tc   # noqa: E402  (fakes and helpers; its tests run only as a script)
import test_hero as th   # noqa: E402
import test_campaign_figure as tcf   # noqa: E402
from assets import norm   # noqa: E402

RESULTS = []
KEY, MOD = 'my_mod_sun_generals', tc.MOD
AP = 'ap_crewposition_'
HITG = 'phar_main_bodyguard_hitt_gen_chariot_bow_heavy_large'
HITG_GEN = 'phar_main_bodyguard_hero_hitt_gen_chariot_bowman'
HITG_GRP = 'phar_main_bodyguard_hero_hitt_chariot_bow'
EGYG = 'phar_main_bodyguard_egy_gen_chariot_bow_medium'
EGYG_GEN = 'phar_main_bodyguard_hero_egy_gen_chariot_bowman'
EGYG_GRP = 'phar_main_bodyguard_hero_egy_chariot_bow'
RAMG = 'phar_main_bodyguard_egy_ram_chariot_spear_medium'
RAMG_GEN = 'phar_main_bodyguard_hero_egy_ram_chariot_spearman'
TROYH = 'troy_dlc1_hip_hero_killer_horse_melee'
RIDERG = 'my_test_bodyguard_gen_horse_spear'   # no such CA unit: the officer-on-a-horse shape, for patches and mods
RIDERG_GEN = 'my_test_bodyguard_hero_gen_horse_spearman'
BOWT, SPEART = 'hu1_wm_chariot01_sword_and_bow', 'hu1_wm_chariot01_spear'
RIDER_TABLE = 'hu1_centa_hr1_warhorse_lance_sword_shield'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


def problem(fn):
    try:
        fn()
    except uc.Problem as e:
        return str(e)
    return None


# ---------------------------------------------------------------- fakes shaped like the real rows

def game():
    """test_chariot's game plus the generals' shapes above."""
    g = tc.game()
    t = g.t
    chariots = (
        # unit, men, chariots, table, group, [(role, table, attach)], general, his table, his attach, his look
        (HITG, 48, 16, BOWT, HITG_GRP, [('bowman', BOWT, AP + '2'), ('shieldbearer', 'hu1_wm_chariot01_shield', AP + '1'),
                                         ('whip', 'hu1_wm_chariot01_whip', AP + '0')], HITG_GEN, BOWT, AP + '2'),
        (EGYG, 56, 28, BOWT, EGYG_GRP, [('bow', BOWT, AP + '1'), ('whip', 'hu1_wm_chariot01_whip', AP + '0')],
         EGYG_GEN, BOWT, AP + '1'),
        (RAMG, 56, 28, SPEART, 'phar_main_bodyguard_hero_egy_chariot_spear',
         [('spear', SPEART, AP + '1'), ('whip', 'hu1_wm_chariot01_whip', AP + '0')], RAMG_GEN, 'hu1s2_wm_chariot01_spear',
         AP + '1'))
    for unit, men, eng, table, group, roles, gen, gtable, gat in chariots:
        t['main_units'].append({'unit': unit, 'land_unit': unit, 'caste': 'lord', 'num_men': men})
        t['land_units'].append(tc.land(unit, table, 'phar_main_egy_seneny_light_chariots', 'phar_gen_egy_horse_medium',
                                       num_engines=eng, num_mounts=2, entity='phar_charioteer'))
        t['land_units_officers'].append(tc.officers(unit, group, gen))
        for role, rt, at in roles:
            k = f'{group}_{role}'
            if k not in {r['battle_personality'] for r in t[ch.JUNC]}:
                t[ch.JUNC].append({'battle_personality': k, 'group': group})
                t['battle_personalities'].append(dict(tc.pers(k, rt, attach=at), type='autonomous_rider',
                                                      battle_entity='troy_infantry_light'))
                t['variants'].append(tc.var(k))
        t['battle_personalities'].append(dict(tc.pers(gen, gtable, gen, attach=gat, entity='phar_chariot_hero'),
                                              type='autonomous_rider'))
        t['variants'].append(dict(tc.var(gen), scale='1.0499999523162842'))
        t['unit_variants'].append({'unit': unit, 'name': unit, 'faction': '', 'variant': f'{group}_{roles[0][0]}',
                                   'unit_card': unit})
    t['battle_animations_table'].append({'key': 'hu1s2_wm_chariot01_spear', 'skeleton': 'humanoid01s2'})
    # Troy's one-figure mounted hero (as the Assembly Kit has 72 of them) and an officer on a horse
    t['main_units'] += [{'unit': TROYH, 'land_unit': TROYH, 'caste': 'lord', 'num_men': 1},
                        {'unit': RIDERG, 'land_unit': RIDERG, 'caste': 'lord', 'num_men': 60}]
    t['land_units'] += [tc.land(TROYH, RIDER_TABLE, mount='troy_gen_horse_amazon_no_armor', officers_key='A_blank_record',
                                num_mounts=1, entity='troy_hero_standart'),
                        tc.land(RIDERG, RIDER_TABLE, mount='phar_map_horse_medium_meso', num_mounts=60, entity='phar_cavalry')]
    t['land_units_officers'] += [tc.officers('A_blank_record'), tc.officers(RIDERG, '', RIDERG_GEN)]
    t['battle_personalities'].append(dict(tc.pers(RIDERG_GEN, RIDER_TABLE, RIDERG_GEN, attach='', entity='phar_cavalry_hero'),
                                          type='general'))
    t['variants'] += [dict(tc.var(RIDERG_GEN), scale='1.0499999523162842'), tc.var('troy_amazon_rider'),
                      tc.var('phar_map_assur_rider')]
    t['unit_variants'] += [{'unit': TROYH, 'name': TROYH, 'faction': '', 'variant': 'troy_amazon_rider', 'unit_card': TROYH},
                           {'unit': RIDERG, 'name': RIDERG, 'faction': '', 'variant': 'phar_map_assur_rider', 'unit_card': RIDERG}]
    t['battle_animations_table'].append({'key': RIDER_TABLE, 'skeleton': 'humanoid01'})
    return g


def files():
    looks = {}
    for k in (HITG_GEN, EGYG_GEN):
        looks[k] = tc.definition(('weapon_1', tc.BOW), ('quiver', tc.QUIVER))
    for k in (RAMG_GEN, RIDERG_GEN, 'phar_main_bodyguard_hero_egy_chariot_spear_spear'):
        looks[k] = tc.definition(('weapon_1', tc.SPEAR))
    for k in (f'{HITG_GRP}_bowman', f'{EGYG_GRP}_bow'):
        looks[k] = tc.definition(('weapon_1', tc.BOW), ('quiver', tc.QUIVER))
    for k in (f'{HITG_GRP}_shieldbearer',):
        looks[k] = tc.definition(('shield', tc.SHIELD))
    for k in (f'{HITG_GRP}_whip', f'{EGYG_GRP}_whip', 'phar_main_bodyguard_hero_egy_chariot_spear_whip'):
        looks[k] = tc.definition(('weapon_1', tc.WHIP))
    for k in ('troy_amazon_rider', 'phar_map_assur_rider'):
        looks[k] = tc.definition(('weapon_1', tc.SPEAR), ('shield', tc.SHIELD))
    return tc.game_files({f'variantmeshes/variantmeshdefinitions/{k}.variantmeshdefinition': v for k, v in looks.items()})


def spec(src, wearer='general', art=True, **kw):
    s = {'clone_from': src, 'key': KEY, 'name': 'Sun General'}
    if art:
        s['art'] = {'folder': 'C:\\TWTest\\sun', 'mode': 'whole', 'skin': ['skin'], 'wearer': wearer}
    s.update(kw)
    return s


def built(g, s, f=None):
    """What the editor does: clone (fake) + own art (fake), general_mounted.apply, hero_creator.apply,
    unit_chariot.apply. Returns (rows, made files, log, warns)."""
    rows = tc.unit_rows(g, s['clone_from'], KEY)
    art = tc.own_art(rows, KEY) if s.get('art') else {}
    log, warns = {}, []
    f = f or files()
    made = gm.apply(g, f, s, rows, art, log, warns)
    hc.apply(g, s, rows, log, warns)
    ch.apply(g, f, s, rows, {**art, **made}, MOD, log, warns)
    return rows, made, log, warns


def one(rows, t, col, val):
    return next((r for r in rows.get(t, []) if r.get(col) == val), None)


# ---------------------------------------------------------------- gap 1: the general wears the model

def t_kinds():
    g = game()
    want = {HITG: 'chariot', EGYG: 'chariot', RAMG: 'chariot', TROYH: 'own_figure', RIDERG: 'rider',
            tc.FOOT: 'foot', tc.SRC: 'foot'}
    got = {u: gm.kind(g, {'clone_from': u}) for u in want}
    check('kinds: chariot generals, Troy\'s one-figure rider, an officer on a horse; non-generals are "foot"',
          got == want, str(got))


def t_hittite():
    g = game(); before = copy.deepcopy(g.t)
    rows, made, log, warns = built(g, spec(HITG))
    off = one(rows, 'land_units_officers', 'key', KEY)
    pers = one(rows, 'battle_personalities', 'key', KEY + '_general')
    v = one(rows, 'variants', 'variant_name', KEY + '_general')
    check('Hittite general: officers <key> -> <key>_general, CA\'s crew group kept (the crew keep their looks)',
          off and off['officer_1'] == KEY + '_general' and off['additional_personalities'] == HITG_GRP
          and one(rows, 'land_units', 'key', KEY)['officers'] == KEY, str(off))
    check('Hittite general: his personality keeps his crew table, crew place ap_crewposition_2, entity and type',
          pers and pers['man_animations_table'] == BOWT and pers['rider_attachment_point'] == AP + '2'
          and pers['battle_entity'] == 'phar_chariot_hero' and pers['type'] == 'autonomous_rider'
          and pers['variant'] == KEY + '_general', str(pers))
    check('Hittite general: his variant has CA\'s general scale 1.05 and his own definition',
          v and v['scale'] == '1.0499999523162842' and v['variant_filename'] == KEY + '_general', str(v))
    vmd = made.get(f'variantmeshes/variantmeshdefinitions/{KEY}_general.variantmeshdefinition', b'').decode()
    check('Hittite general: his definition is made from HIS CA look: he keeps the bow and quiver, wears your model',
          tc.BOW in vmd and tc.QUIVER in vmd and f'{KEY}.wsmodel' in vmd and 'kilt_01' not in vmd, vmd[:300])
    check('Hittite general: "the general": the rest of the unit keeps CA\'s look',
          one(rows, 'unit_variants', 'unit', KEY)['variant'] == f'{HITG_GRP}_bowman')
    notes = ' | '.join(log.get('notes', []))
    check('Hittite general: the note says where he rides (archer\'s place, ap_crewposition_2, one of 16 chariots)',
          "in the archer's place (ap_crewposition_2) on one of the 16 chariots" in notes, notes)
    check('Hittite general: no crew group copied, no crew rows, no false "pick who wears it" warning',
          not rows.get(ch.JUNC) and len(rows['battle_personalities']) == 1
          and not any('pick who wears it' in w for w in warns), str(warns))
    check('Hittite general: hero_creator.apply left him alone (one officers row, one personality, one variant copy)',
          len(rows['land_units_officers']) == 1 and len([r for r in rows['variants'] if r['variant_name'] == KEY + '_general']) == 1)
    check('Hittite general: Men 48 on 16 chariots is fine (no size problem)', 'notes' in log)
    check('Hittite general: nothing of CA\'s changed', g.t == before)
    # the read-out the page shows says the same seat
    d = ch.describe(g, files(), HITG)
    check('Hittite read-out: 3 crew, 3 roles, the general in the archer\'s place, no warning',
          d['crew'] == 3 and len(d['roles']) == 3 and d['warnings'] == [] and "archer's place" in d['general_figure']['rides'],
          str(d.get('general_figure')))


def t_egyptian_and_both():
    g = game()
    rows, made, log, warns = built(g, spec(EGYG))
    notes = ' | '.join(log.get('notes', []))
    check('Egyptian general: in the archer\'s place (ap_crewposition_1) on one of the 28 chariots, scale noted',
          "archer's place (ap_crewposition_1) on one of the 28 chariots" in notes and '1.05' in notes, notes)
    rows, made, log, warns = built(g, spec(EGYG, 'both'))
    check('"both" on a general\'s chariot: he wears it, a warning that the crew keep CA\'s looks',
          one(rows, 'battle_personalities', 'key', KEY + '_general') and one(rows, 'unit_variants', 'unit', KEY)['variant'] == KEY
          and any('crew keep CA' in w for w in warns), str(warns))
    rows, made, log, warns = built(g, spec(EGYG, 'bodyguards'))
    check('"his bodyguards" (or no wearer): nothing of the general is copied, as before',
          not made and not rows.get('battle_personalities') and not rows.get('land_units_officers')
          and 'mounted_general' not in log)
    s = spec(EGYG); s['art'].pop('wearer')
    rows, made, log, warns = built(g, s)
    check('an older spec without "wearer": builds as before', not made and not rows.get('battle_personalities'))


def t_legend_rider_troy():
    g = game()
    rows, made, log, warns = built(g, spec(RAMG))
    check('a legendary lord on hu1s2_wm_chariot01_spear: built, with the bigger-skeleton warning',
          one(rows, 'battle_personalities', 'key', KEY + '_general') and any('humanoid01s2' in w for w in warns), str(warns))
    vmd = made.get(f'variantmeshes/variantmeshdefinitions/{KEY}_general.variantmeshdefinition', b'').decode()
    check('a spear general keeps his spear (and the note says so, from his crew table)',
          tc.SPEAR in vmd and tc.BOW not in vmd and "he keeps CA's spear" in ' '.join(log.get('notes', [])))
    rows, made, log, warns = built(g, spec(RIDERG))
    pers = one(rows, 'battle_personalities', 'key', KEY + '_general')
    notes = ' | '.join(log.get('notes', []))
    check('an officer on a horse: his chain copied (his rider table kept), the note says in the saddle, horse stays CA\'s',
          pers and pers['man_animations_table'] == RIDER_TABLE and 'in the saddle' in notes
          and 'phar_map_horse_medium_meso' in notes and one(rows, 'land_units', 'key', KEY)['officers'] == KEY, notes)
    rows, made, log, warns = built(g, spec(TROYH))
    notes = ' | '.join(log.get('notes', []))
    check('Troy\'s one-figure rider: he IS the unit\'s figure: no chain copied, your model stays on the unit, a note',
          not made and not rows.get('battle_personalities') and one(rows, 'unit_variants', 'unit', KEY)['variant'] == KEY
          and "unit's own figure" in notes and log.get('mounted_general') == 'own_figure', notes)


def t_refusals():
    g = game()
    rows = tc.unit_rows(g, HITG, KEY); art = tc.own_art(rows, KEY)
    check('hero_creator.apply alone (older callers) still refuses a chariot general',
          'chariot or a mount' in (problem(lambda: hc.apply(g, spec(HITG), rows, {}, [])) or ''))
    g2 = game(); g2.t['land_units_officers'].append(tc.officers(KEY))
    rows = tc.unit_rows(g2, HITG, KEY); art = tc.own_art(rows, KEY)
    check('an officers record with the unit\'s key already in the game: plain problem',
          'officers record called' in (problem(lambda: gm.apply(g2, files(), spec(HITG), rows, art, {}, [])) or ''))
    g3 = game(); g3.t['variants'] = [v for v in g3.t['variants'] if v['variant_name'] != HITG_GEN]
    rows = tc.unit_rows(g3, HITG, KEY); art = tc.own_art(rows, KEY)
    check('his look missing from variants: plain problem',
          'not in the game\'s variants' in (problem(lambda: gm.apply(g3, files(), spec(HITG), rows, art, {}, [])) or ''))
    rows = tc.unit_rows(g, HITG, KEY)
    check('the unit\'s own model not made: plain problem',
          'own model was not made' in (problem(lambda: gm.apply(g, files(), spec(HITG), rows, {}, {}, [])) or ''))
    check('a general on foot is not touched here', gm.apply(g, files(), dict(spec(tc.FOOT)), tc.unit_rows(g, tc.FOOT, KEY), {}, {}, []) == {})
    g4 = game()
    rows = tc.unit_rows(g4, HITG, KEY)
    check('one hero figure stays for generals on foot only',
          'chariot or a mount' in (problem(lambda: hc.make_single(g4, spec(HITG, hero={'single': True}), rows, {}, [])) or ''))


def t_assembly_kit():
    db = os.environ.get('TW_AK_DB') or '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/assembly_kit/raw_data/db'
    if not os.path.isfile(os.path.join(db, 'land_units.xml')):
        print('[SKIP] Assembly Kit tables not found')
        return
    import xml.etree.ElementTree as ET

    def rows(t):
        return [{c.tag: (c.text or '') for c in e} for e in ET.parse(os.path.join(db, t + '.xml')).getroot()
                if e.tag != 'edit_uuid']
    g = tc.G({'main_units': rows('main_units'), 'land_units': rows('land_units'),
              'land_units_officers': rows('land_units_officers')})
    lords = [m for m in g.t['main_units'] if m.get('caste') == 'lord']
    kinds = collections.Counter((m['unit'][:4], gm.kind(g, {'clone_from': m['unit']})) for m in lords)
    check('Assembly Kit: all 96 Pharaoh chariot generals are "chariot" (an officer_1 on every one)',
          kinds[('phar', 'chariot')] == 96, str(kinds))
    check('Assembly Kit: no Pharaoh general rides a horse; Troy\'s 72 mounted heroes are one figure ("own_figure")',
          kinds[('phar', 'rider')] == 0 and kinds[('phar', 'own_figure')] == 0 and kinds[('troy', 'own_figure')] == 72,
          str(kinds))


# ---------------------------------------------------------------- gap 1: his own clips (CA's samples)

def t_clips():
    try:
        import test_chariot_anim as tca
    except Exception as e:   # noqa: BLE001
        print(f'[SKIP] clips: {e}')
        return
    if not tca.SAMPLES or not os.path.isfile(os.path.join(tca.SAMPLES, uanim.TABLES)):
        print('[SKIP] clips: CA\'s animation samples not on this machine')
        return
    tables = uanim.Tables(tca.Disk())
    if BOWT not in tables.entries:
        print(f'[SKIP] clips: {BOWT} not in the sample tables')
        return
    disk = tca.fake_game_files(tables)
    # the general's table (sword_and_bow, not test_chariot_anim's sword_and_bow2): its body clips faked the same way
    import unit_crew_anim as ucrew
    archer, stand = tca.raw(tca.ARCHER + '.anim'), tca.raw(tca.CREW_STAND + '.anim')
    for act in ucrew.crew_actions(tables, disk, BOWT):
        for r in tables.frg(BOWT)['rows']:
            if r['slot'] == act['slot'] and not disk.exists(r['anim']):
                disk.extra[norm(r['anim'])] = (uanim.turned(archer, act['bearing'] - tca.ARCHER_SHOT)
                                               if act['kind'] == 'fire' else stand)
    # the general's look files on top
    disk.extra.update({norm(k): v for k, v in files().d.items()})
    folder, _clips = tca.clips_folder()
    try:
        g = game()
        s = spec(EGYG, art=False, anim={'clips': folder, 'for': 'general'})
        rows = tc.unit_rows(g, EGYG, KEY)
        log, warns = {}, []
        entry, frgs, own = ganim.build(g, disk, tables, s, rows, log, warns)
        pers = one(rows, 'battle_personalities', 'key', KEY + '_general')
        off = one(rows, 'land_units_officers', 'key', KEY)
        check('chariot general, clips only: his chain copied with CA\'s look, his table -> <key>_general, crew group kept',
              entry and pers and pers['variant'] == EGYG_GEN and pers['man_animations_table'] == KEY + '_general'
              and off['additional_personalities'] == EGYG_GRP and pers['rider_attachment_point'] == AP + '1', str(pers))
        frg = uanim.read_frg(frgs[f'animations/animation_tables/{KEY}_general.frg'])
        acts = {a['slot']: a for a in __import__('unit_crew_anim').crew_actions(tables, disk, BOWT)}
        fire = [sl for sl, a in acts.items() if a['kind'] == 'fire']
        mine = {r['slot'] for r in frg['rows'] if f'/{KEY}_general/' in r['anim']}
        check('chariot general: his crew table filled the crewman\'s way (stand and all 4 shooting directions)',
              1 in mine and fire and set(fire) <= mine, f'{sorted(mine)} vs fire {fire}')
        turned = [p for p in own if '_slot' in p]
        check('chariot general: his shots are turned to CA\'s four directions (one clip per direction)',
              len(turned) >= len(fire), str(sorted(own)[:6]))
        check('chariot general: walk clips left out (he stands on the chariot)',
              not any('walking' in p for p in own), str(sorted(own)))
        slots, lines = gm.autofill(tables, disk, BOWT, uanim.own_clips(folder)['clips'])
        check('his Use my clips (the editor\'s /api/anim/general) fills by crew actions', set(slots) == {str(x) for x in mine},
              f'{sorted(slots)} / {sorted(mine)}')
        # with the model too: the copy hero/general_mounted made is reused, not made twice
        s2 = spec(EGYG, anim={'clips': folder, 'for': 'general'})
        rows = tc.unit_rows(g, EGYG, KEY); art = tc.own_art(rows, KEY); log, warns = {}, []
        gm.apply(g, disk, s2, rows, art, log, warns)
        hc.apply(g, s2, rows, log, warns)
        ganim.build(g, disk, tables, s2, rows, log, warns)
        ps = [r for r in rows['battle_personalities'] if r['key'] == KEY + '_general']
        check('chariot general with model and clips: one personality, his look and his table',
              len(ps) == 1 and ps[0]['variant'] == KEY + '_general' and ps[0]['man_animations_table'] == KEY + '_general')
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def t_rider_clips():
    try:
        import test_rider as trd
    except Exception as e:   # noqa: BLE001
        print(f'[SKIP] rider clips: {e}')
        return
    if not (trd.have(uanim.TABLES, trd.CA_WALK) and os.path.isfile(os.path.join(trd.OWN, 'clips.json'))):
        print('[SKIP] rider clips: CA\'s rider samples or own clips not on this machine')
        return
    disk = trd.Disk()
    tables = uanim.Tables(disk)
    tmp = tempfile.mkdtemp(prefix='mg_rider_')
    try:
        for n in ('sword_and_shield_walk.anim', 'sword_and_shield_run.anim', 'sword_and_shield_idle.anim', 'clips.json'):
            shutil.copy(os.path.join(trd.OWN, n), tmp)
        data = json.load(open(os.path.join(tmp, 'clips.json')))
        data['clips'] = [c for c in data['clips'] if os.path.isfile(os.path.join(tmp, c['file']))]
        json.dump(data, open(os.path.join(tmp, 'clips.json'), 'w'))
        g = game()
        slots, _lines = gm.autofill(tables, disk, RIDER_TABLE, uanim.own_clips(tmp)['clips'])
        check('officer on a horse: Use my clips fills his rider actions (walk 2001, gallop 2008, stand 1)',
              {'1', '2001', '2008'} <= set(slots), str(sorted(slots, key=int)))
        gs = {'2001': {'own': ['sword_and_shield_walk.anim']}, '2015': {'own': ['sword_and_shield_run.anim']}}   # CA clips in the samples
        s = spec(RIDERG, art=False, anim={'clips': tmp, 'for': 'general', 'general_slots': gs})
        rows = tc.unit_rows(g, RIDERG, KEY)
        log, warns = {}, []
        urider.SEATED.clear()
        entry, frgs, own = ganim.build(g, disk, tables, s, rows, log, warns)
        pers = one(rows, 'battle_personalities', 'key', KEY + '_general')
        check('officer on a horse: his own rider table, on the horse\'s mount', entry and entry['mount']
              and pers['man_animations_table'] == KEY + '_general', str(entry and entry.get('mount')))
        check('officer on a horse: his clips are seated on CA\'s rider clips (unit_rider)', urider.SEATED
              and any('seated' in n for n in log.get('notes', [])), str(log.get('notes', [])[:3]))
        # Troy's one-figure rider: his clips are the unit's own table
        s = spec(TROYH, art=False, anim={'clips': tmp, 'for': 'general', 'general_slots': gs})
        rows = tc.unit_rows(g, TROYH, KEY); log, warns = {}, []
        entry, frgs, own = ganim.build(g, disk, tables, s, rows, log, warns)
        check('Troy\'s one-figure rider: his clips become the unit\'s own table (he is the unit)',
              entry and one(rows, 'land_units', 'key', KEY)['man_animation'] == KEY and not rows.get('battle_personalities'))
        p, table = gm.general_table(g, one(g.t, 'land_units', 'key', TROYH))
        check('the editor\'s general read-out: the one-figure rider plays the unit\'s rider table', table == RIDER_TABLE)
        s = spec(TROYH, art=False, anim={'clips': tmp, 'for': 'both', 'slots': {'1': {'own': 'sword_and_shield_idle.anim'}}})
        rows = tc.unit_rows(g, TROYH, KEY); log, warns = {}, []
        entry, frgs, own = ganim.build(g, disk, tables, s, rows, log, warns)
        check('Troy\'s one-figure rider with section 10 clips too: nothing twice, a note',
              entry is None and any("unit's own figure" in n for n in log.get('notes', [])))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- gap 2: his own map clips (D9 P2)

CAMP = tcf.CAM
SAMPLES = '/home/claude/ca_samples/'
CA_RUN = 'animations/battle/humanoid01/bow/paris/locomotion/campaign/cam_hu1_paris_run_01.anim'
CA_WALK = 'animations/battle/humanoid01/sword_and_shield/locomotion/campaign/cam_hu1_sws_walk_01.anim'
CA_IDLE = 'animations/battle/humanoid01/sword_and_shield/stand/campaign/cam_hu1_sws_stand_idle_11.anim'
CA_FLY = 'animations/battle/humanoid01/sword_and_shield/locomotion/campaign/cam_hu1_sws_march_01.anim'
BONES = [('animroot', -1), ('root', 0)]


def clip(seconds=1.0, metres=0.0, skeleton='humanoid01'):
    n = int(round(seconds * 20)) + 1
    frames = [[((0.0, 0.0, metres * k / (n - 1)), (0, 0, 0, 1)), ((0.0, 1.0, 0.0), (0, 0, 0, 1))] for k in range(n)]
    return uanim._write_anim(skeleton, BONES, frames, 20)


def cam_set(name=CAMP, skeleton='humanoid01s'):
    """CA's shape (d9.md, AssetEditor): global docks and persistent metadata; status_normal and status_battle with
    idles, a walk, a run and an entry whose name says neither."""
    def status(n):
        return {'name': n,
                'idle': [[CA_IDLE, 'global', CA_IDLE[:-5] + '_not_in_game.anm.meta', '', 0.3, 1.0],
                         [CA_IDLE[:-7] + '12.anim', 'global', '', '', 0.3, 0.1]],
                'porthole': [[CA_IDLE, n, '', '', 0.2, 1.0]], 'selection': [], 'transitions': [],
                'actions': [['animations/battle/humanoid01/sword_and_shield/stand/campaign/cam_hu1_sws_celebrate_13.anim',
                             n, '', '', 0.2, 'celebrate', 7, False]],
                'unk1': [], 'unknown': [], 'unk3': [],
                'locomotion': [[CA_WALK, n, '', '', 0.2, 1.0, 1.6, 1.2],
                               [CA_RUN, n, CA_RUN[:-5] + '.anm.meta', '', 0.2, 1.0, 4.2, 3.1],
                               [CA_FLY, n, '', '', 0.2, 1.0, 2.0, 1.5]]}
    return {'version': 3, 'name': name, 'skeleton': skeleton, 'statuses': [
        {'name': 'global', 'persistent': [['animations/campaign/persistent/cam_hu1_base_persistent_metadata_0.anm.meta',
                                           'global', '', '', 0.0]],
         'poses': [], 'docks': [[CA_IDLE, 'global', '', '', 0.2, 'DOCK_EQPT_RHAND']]},
        status('status_normal'),
        dict(status('status_stance_march'), idle=[[CA_IDLE[:-14] + 'combat_idle_01.anim', 'global', '', '', 0.3, 0.0]],
             locomotion=[], porthole=[], actions=[]),
        status('status_battle')]}


class Disk(tc.Files):
    """Fake game files over CA's samples (the real campaign run and its timing file, when there)."""
    def exists(self, p):
        return super().exists(p) or os.path.isfile(SAMPLES + norm(p))

    def read(self, p):
        return super().read(p) if super().exists(p) else open(SAMPLES + norm(p), 'rb').read()


def map_files(name=CAMP, skeleton='humanoid01s', path=None):
    d = {path or f'{cf.BIN_DIR}{name}.bin': cf.write_cam_bin(cam_set(name, skeleton)),
         CA_IDLE: clip(5.0), CA_WALK: clip(1.2, 0.0), CA_FLY: clip(1.0)}
    if not os.path.isfile(SAMPLES + CA_RUN):
        d[CA_RUN] = clip(0.9)
    return Disk(d)


def map_clips(tmp, roles=None):
    d = tempfile.mkdtemp(dir=tmp)
    roles = roles or (('my_stand_idle', 'stand', 3.0, 0.0, 'still'), ('my_stand', 'stand', 2.0, 0.0, 'still'),
                      ('my_shield_block', 'stand', 1.0, 0.0, 'still'), ('my_walk', 'walk', 1.0, 1.25, 'forward'),
                      ('my_walk_back', 'walk', 1.0, -1.0, 'backward'), ('my_run', 'run', 0.8, 3.6, 'forward'))
    cl = []
    for name, role, secs, metres, way in roles:
        with open(os.path.join(d, name + '.anim'), 'wb') as f:
            f.write(clip(secs, metres))
        cl.append({'file': name + '.anim', 'name': name, 'role': role, 'seconds': secs, 'direction': way})
    with open(os.path.join(d, 'clips.json'), 'w') as f:
        json.dump({'skeleton': 'humanoid01', 'fps': 20, 'clips': cl}, f)
    return d


def map_build(g, s, fs):
    """What the editor does: the unit (fake clone + hero), bodyguard rows, then the map figure and the map clips with
    one shared ArtSetCopies."""
    rows = th.unit_rows(g)
    log, warns = {}, []
    hc.apply(g, s, rows, log, warns)
    all_rows, ch_over = collections.defaultdict(list), collections.defaultdict(list)
    for t, rs in rows.items():
        all_rows[t] += rs
    if s.get('bodyguard_for'):
        ch_over[gcr.JUNC] += gcr.bodyguard_rows(g, s, s['key'], log)
    logs = [{'key': s['key'], 'copied': [], 'skipped': [], 'factions': [], 'own_copies': [], 'notes': log.get('notes', [])}]
    copies = gart.ArtSetCopies(g, all_rows)
    probs = cf.apply_all(g, fs, [s], all_rows, ch_over, logs, warns, copies=copies)
    p2, out = cc.apply_all(g, fs, [s], all_rows, logs, warns, copies=copies)
    return all_rows, out, logs, warns, probs + p2


def t_map_clips():
    tmp = tempfile.mkdtemp(prefix='mg_map_')
    try:
        folder = map_clips(tmp)
        g = tcf.game(); before = copy.deepcopy(g.t)
        s = tcf.spec(); s['art']['campaign_clips'] = folder
        k = s['key']
        a, out, logs, warns, probs = map_build(g, s, map_files())
        new = f'{CAMP}_{k}'
        binp = f'{cf.BIN_DIR}{new}.bin'
        check('map clips: no problems, the set copied as <CA set>_<key>.bin', not probs and binp in out, str(probs))
        arts = a[cf.ARTS]
        check('map clips: the unit\'s copied looks (young and elder) point at the copy; CA\'s looks keep CA\'s set',
              len(arts) == 2 and all(r['land_animation'] == new for r in arts)
              and all(r['land_animation'] == CAMP for r in g.t[cf.ARTS]) and g.t == before, str([r['land_animation'] for r in arts]))
        st = cf.read_cam_bin(out[binp])
        ca = cf.read_cam_bin(cf.write_cam_bin(cam_set()))   # CA's numbers as the file holds them (f32)
        check('map clips: the copy reads back, its own name, CA\'s skeleton, global docks and metadata kept',
              st['name'] == new and st['skeleton'] == 'humanoid01s' and st['statuses'][0] == ca['statuses'][0],
              str(st['statuses'][0]))
        check('a stance keeps CA\'s own idles (march: its combat idle)', st['statuses'][2] == ca['statuses'][2],
              str(st['statuses'][2].get('idle')))
        for i, sn in ((1, 'status_normal'), (3, 'status_battle')):
            s1 = st['statuses'][i]
            idle = [(r[0].rsplit('_', 1)[0].rsplit(k + '_', 1)[-1] + '_' + r[0].rsplit('_', 1)[-1], round(r[5], 2)) for r in s1['idle']]
            check(f'{sn}: idles: your plain stand as CA\'s main stand (1.0), your idle as CA\'s idle (0.1); no shield block',
                  [r[0].rsplit('/', 1)[1] for r in s1['idle']] == [f'cam_{k}_my_stand.anim', f'cam_{k}_my_stand_idle.anim']
                  and [round(r[5], 2) for r in s1['idle']] == [1.0, 0.1] and s1['idle'][0][1] == 'global', str(idle))
            loco = s1['locomotion']
            check(f'{sn}: the walk and run entries are yours, the one named neither (and not longest) stays CA\'s',
                  loco[0][0].endswith('_my_walk.anim') and loco[1][0].endswith('_my_run.anim') and loco[2][0] == CA_FLY,
                  str([r[0] for r in loco]))
            check(f'{sn}: CA\'s distances and scale kept', [[round(x, 2) for x in r[5:]] for r in loco]
                  == [[1.0, 1.6, 1.2], [1.0, 4.2, 3.1], [1.0, 2.0, 1.5]], str([r[5:] for r in loco]))
            check(f'{sn}: CA\'s porthole and actions kept', s1['porthole'] == ca['statuses'][i]['porthole'] and s1['actions'] == ca['statuses'][i]['actions'])
        run = out.get(f'animations/battle/humanoid01s/{k}/campaign/cam_{k}_my_run.anim')
        check('map clips: your walk and run are held in place like CA\'s map clips (0.0 m travel)',
              run is not None and uanim._travel(run)[0] < 1e-4
              and uanim._travel(out[f'animations/battle/humanoid01s/{k}/campaign/cam_{k}_my_walk.anim'])[0] < 1e-4)
        check('map clips: the clips keep their length (the map sets the pace)', abs(uanim.anim_head(run)[2] - 0.8) < 1e-3)
        metas = [p for p in out if p.endswith('.anm.meta')]
        if os.path.isfile(SAMPLES + CA_RUN[:-5] + '.anm.meta'):
            ours = out.get(f'animations/battle/humanoid01s/{k}/campaign/cam_{k}_my_run.anm.meta')
            check('map clips: CA\'s run timing file retimed to your run, written next to it',
                  ours is not None and len(anim_meta.read(ours)['entries']) == len(
                      anim_meta.read(open(SAMPLES + CA_RUN[:-5] + '.anm.meta', 'rb').read())['entries'])
                  and st['statuses'][1]['locomotion'][1][2].endswith('_my_run.anm.meta'), str(metas))
        else:
            print('[SKIP] map clips: CA\'s campaign run timing file not on this machine')
        check('map clips: the idle\'s CA timing file is missing in the game: your idle goes without one',
              st['statuses'][1]['idle'][0][2] == '')
        notes = ' | '.join(n for l in logs for n in l.get('notes', []))
        check('map clips: the notes say the set copied, the swaps and the in-place hold',
              'Campaign map clips' in notes and new in notes and 'held in place' in notes, notes[-400:])
        check('map clips: backward walk and the shield block left out',
              not any('walk_back' in p or 'shield_block' in p for p in out), str(sorted(out)))

        # off / not asked
        s2 = tcf.spec()
        a, out, logs, warns, probs = map_build(tcf.game(), s2, map_files())
        check('no map clips folder: nothing written, CA\'s map set kept', not out and all(r['land_animation'] == CAMP for r in a[cf.ARTS]))
        s3 = tcf.spec(figure=False); s3['art']['campaign_clips'] = folder
        check('a folder without "Also on the campaign map": not wanted', not cc.wanted(s3))

        # a path value keeps its form
        pv = f'{cf.BIN_DIR}{CAMP}.bin'
        a, out, logs, warns, probs = map_build(tcf.game(land_animation=pv), dict(tcf.spec(), art=dict(tcf.spec()['art'], campaign_clips=folder)),
                                              map_files(path=pv))
        check('a land_animation given as a path: the copy is a path too', not probs
              and all(r['land_animation'] == f'{cf.BIN_DIR}{CAMP}_{k}.bin' for r in a[cf.ARTS]), str([r['land_animation'] for r in a[cf.ARTS]]))

        # warnings and problems
        sp = dict(tcf.spec(), art=dict(tcf.spec()['art'], campaign_clips=folder))
        a, out, logs, warns, probs = map_build(tcf.game(), sp, map_files(skeleton='humanoid01s2'))
        check('a map set on the bigger skeleton: your clips not used for it, a warning',
              not any(p.endswith('.bin') for p in out) and any('humanoid01s2' in w and 'not used' in w for w in warns), str(warns))
        a, out, logs, warns, probs = map_build(tcf.game(), sp, Disk({}))
        check('CA\'s set file not found: a warning, CA\'s kept', not out and any('were not found' in w for w in warns), str(warns))
        nofit = map_clips(tmp, (('wave', 'attack', 1.0, 0.0, 'still'),))
        a, out, logs, warns, probs = map_build(tcf.game(), dict(tcf.spec(), art=dict(tcf.spec()['art'], campaign_clips=nofit)),
                                              map_files())
        check('no stand, walk or run clip: a warning, CA\'s kept', not out and any('stand, walk or run' in w for w in warns), str(warns))
        bad = tempfile.mkdtemp(dir=tmp)
        with open(os.path.join(bad, 'x.anim'), 'wb') as f:
            f.write(clip(1.0, 1.0, skeleton='horse01'))
        with open(os.path.join(bad, 'clips.json'), 'w') as f:
            json.dump({'clips': [{'file': 'x.anim', 'name': 'x', 'role': 'walk', 'direction': 'forward'}]}, f)
        a, out, logs, warns, probs = map_build(tcf.game(), dict(tcf.spec(), art=dict(tcf.spec()['art'], campaign_clips=bad)),
                                              map_files())
        check('a clip on another skeleton: a plain problem', any('horse01' in p for p in probs), str(probs))
        a, out, logs, warns, probs = map_build(tcf.game(), dict(tcf.spec(), art=dict(tcf.spec()['art'], campaign_clips=tmp + '/none')),
                                              map_files())
        check('a folder without clips.json: a plain problem', any('clips.json' in p for p in probs), str(probs))

        # the walk/run rule
        rows = [['a/cam_x_stand_march_01.anim', '', '', '', 0.2, 1.0, 2.0, 1.0], ['a/cam_x_fly_01.anim', '', '', '', 0.2, 1.0, 5.0, 3.0]]
        check('an entry named neither: the longest distance is the run when no entry is named run',
              cc.loco_kind(rows[1], rows) == 'run' and cc.loco_kind(rows[0], rows) is None)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- real CA files (round 8 read-outs; skipped without)

REAL = os.environ.get('TW_CA_REAL2') or '/home/claude/ca_real2'


class RealDisk(tc.Files):
    """Fake files over the real CA files copied from the user's game (never in the repository)."""
    def exists(self, p):
        return super().exists(p) or os.path.isfile(os.path.join(REAL, norm(p)))

    def read(self, p):
        return super().read(p) if super().exists(p) else open(os.path.join(REAL, norm(p)), 'rb').read()


def t_real_sets():
    import glob
    sets = sorted(glob.glob(os.path.join(REAL, cf.BIN_DIR, '*.bin')))
    if not sets:
        print('[SKIP] real campaign sets: not on this machine (TW_CA_REAL2)')
        return
    got, same, vers, gens = {}, 0, collections.Counter(), []
    for f in sets:
        b = open(f, 'rb').read()
        try:
            st = cf.read_cam_bin(b)
        except uc.Problem as e:
            got[os.path.basename(f)] = str(e)
            continue
        same += cf.write_cam_bin(st) == b
        vers[st['version']] += 1
        if os.path.basename(f).startswith(('cam_hu1s_', 'cam_hu1_')):
            gens.append((os.path.basename(f), st))
    check(f'real sets: all {len(sets)} of the game\'s campaign sets read (version 4) and write back byte for byte',
          not got and same == len(sets) and set(vers) == {4}, f'{same}/{len(sets)} {dict(vers)} {list(got.items())[:2]}')
    one_run = [n for n, st in gens if sum(len(x.get('locomotion') or []) for x in st['statuses']) == 1
               and cc.loco_kind(next(x for x in st['statuses'] if x['name'] == 'status_normal')['locomotion'][0],
                                next(x for x in st['statuses'] if x['name'] == 'status_normal')['locomotion']) == 'run']
    check('real sets: every general\'s set has one locomotion entry, a run, in status_normal (what P2 replaces)',
          len(one_run) == len(gens) and gens, f'{len(one_run)} of {len(gens)}')
    skel, note = cf.set_skeleton(RealDisk({}), 'cam_hu1s_warlord_axe_and_shield')
    check('real sets: D9\'s map-set note reads the generic warlord\'s skeleton (humanoid01s; version 4 was refused)',
          skel == 'humanoid01s', note)
    skel, _n = cf.set_skeleton(RealDisk({}), 'cam_hu1s_amen_axe_and_shield')
    check('real sets: a legendary lord\'s map set is on humanoid01s2 (D9 warns for it)', skel == 'humanoid01s2', str(skel))

    path = os.path.join(REAL, cf.BIN_DIR, CAMP + '.bin')
    if not os.path.isfile(path):
        print(f'[SKIP] real set copy: {CAMP} not there')
        return
    tmp = tempfile.mkdtemp(prefix='mg_real_')
    try:
        folder = map_clips(tmp)
        s = tcf.spec(); s['art']['campaign_clips'] = folder
        k = s['key']
        a, out, logs, warns, probs = map_build(tcf.game(), s, RealDisk({}))
        binp = f'{cf.BIN_DIR}{CAMP}_{k}.bin'
        check('real warlord set: copied with your clips, no problems', not probs and binp in out, str(probs))
        if binp not in out:
            return
        ca = cf.read_cam_bin(open(path, 'rb').read())
        st = cf.read_cam_bin(out[binp])
        same_idles = [x['name'] for x in ca['statuses'] if x['name'] != 'global' and [r[0] for r in x['idle']]
                      == [r[0] for r in ca['statuses'][1]['idle']]]
        changed = [x['name'] for x, y in zip(st['statuses'], ca['statuses']) if x != y]
        check('real warlord set: version 4, 14 statuses; only status_normal and the statuses with its idles change',
              st['version'] == 4 and len(st['statuses']) == 14 and set(changed) == set(same_idles), f'{changed} vs {same_idles}')
        n = next(x for x in st['statuses'] if x['name'] == 'status_normal')
        check('real warlord set: your stand (1.0) and idle (CA\'s 0.1) in place of CA\'s 4 idles',
              [r[0].rsplit('/', 1)[1] for r in n['idle']] == [f'cam_{k}_my_stand.anim', f'cam_{k}_my_stand_idle.anim']
              and [round(r[5], 2) for r in n['idle']] == [1.0, 0.1], str([(r[0], r[5]) for r in n['idle']]))
        check('real warlord set: CA\'s one run is yours, distances 5.0 / 0.0 and scale 1.0 kept',
              len(n['locomotion']) == 1 and n['locomotion'][0][0].endswith('_my_run.anim')
              and [round(x, 2) for x in n['locomotion'][0][5:]] == [1.0, 5.0, 0.0], str(n['locomotion']))
        notes = ' | '.join(x for l in logs for x in l.get('notes', []))
        check('real warlord set: the note says CA\'s general has no walk on the map', 'no walk on the map' in notes, notes[-300:])
        check('real warlord set: CA\'s docks, poses, persistent metadata, selection and porthole kept',
              st['statuses'][0] == ca['statuses'][0] and n['selection'] == ca['statuses'][1]['selection']
              and n['porthole'] == ca['statuses'][1]['porthole'])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_real_general_looks():
    import glob
    looks = sorted(p for p in glob.glob(os.path.join(REAL, 'variantmeshes/variantmeshdefinitions/*_bodyguard_hero_*_chariot_*.variantmeshdefinition')))
    if not looks:
        print('[SKIP] real chariot generals\' looks: not on this machine (TW_CA_REAL2)')
        return
    held, empty = collections.Counter(), []
    for p in looks:
        sl = ch._slots(RealDisk({}), 'variantmeshes/variantmeshdefinitions/' + os.path.basename(p))
        if not sl or not sl[1]:
            empty.append(os.path.basename(p))
        for h in (sl or ([], []))[1]:
            held[h] += 1
    check(f'real looks: all {len(looks)} chariot generals\' looks (bowman/spearman, alt, elder) hold something at an '
          'attach point (bow and arrow, or spear)', not empty, f'{empty[:3]} {held.most_common(6)}')
    name = 'phar_main_bodyguard_hero_hitt_gen_chariot_bowman.variantmeshdefinition'
    if not os.path.isfile(os.path.join(REAL, 'variantmeshes/variantmeshdefinitions', name)):
        return
    g = game()
    f = RealDisk({k: v for k, v in files().d.items() if not k.endswith(name)})
    rows, made, log, warns = built(g, spec(HITG), f)
    vmd = made.get(f'variantmeshes/variantmeshdefinitions/{KEY}_general.variantmeshdefinition', b'').decode()
    check('real Hittite general look: his copy keeps CA\'s bow (and the regalia bow), the arrow, all at their attach '
          'points; your model is his body; helmet and armour emptied',
          'phar_gen_egy_generic_bow_01' in vmd and 'phar_hit_gen_bow_regalia' in vmd and 'troy_ach_arrow' in vmd
          and 'be_prop_3' in vmd and f'{KEY}.wsmodel' in vmd and 'phar_gen_hit_commander_heavy_armour_01' not in vmd
          and 'phar_gen_hit_commander_heavy_helmet' not in vmd, vmd[:400])
    check('real Hittite general look: CA files his look names that this machine lacks are only a warning',
          not any('does not resolve' in w for w in warns), str(warns)[:300])


if __name__ == '__main__':
    t_kinds()
    t_hittite()
    t_egyptian_and_both()
    t_legend_rider_troy()
    t_refusals()
    t_assembly_kit()
    t_clips()
    t_rider_clips()
    t_map_clips()
    t_real_sets()
    t_real_general_looks()
    print(f'{sum(RESULTS)} of {len(RESULTS)} checks passed')
    sys.exit(0 if all(RESULTS) else 1)
