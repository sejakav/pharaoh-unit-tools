"""Self-test of unit cards that show the mount (unit_card_mount.py, card_mount_blender.py; builder "mountcards").

Written 9 Dec 2026 by a separate AI (Claude, builder "mountcards"), not by this toolkit's author. Design:
docs/designs/mountcards.md.

    py test_mountcards.py
    py test_mountcards.py --render <blender.exe> [<output folder>]

The first part uses fakes only (rows shaped like CA's, the model and clip readers replaced): which groups a rider,
camel rider, chariot and oxen chariot get, where each is placed, the focus figure, the user's own horse / crew / chariot
rows on top of CA's, the fallbacks (each with a note) and that a foot unit, a portrait and Copy parts for Blender get
exactly the job they got before. The second part needs CA's real mount and chariot files (TW_CA_REAL2, default
/home/claude/ca_real2, from "Extract mount and chariot samples") and the Royal Khopesh Guards' models (out/extracted,
from "Extract unit art samples", standing in for the rider's and crew's look); it is skipped without them. With
--render it also renders the cards through unit_card_render.render (Blender; <blender.exe> may be a wrapper that runs
Blender as a Python module) and checks the posed bones and the framing in render.json; the cards are kept in the
output folder (default: a temporary folder) as <case>_icons_big.png.
Prints PASS / FAIL / SKIP lines and exits with 1 on a FAIL.
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import atexit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_card_mount as ucm          # noqa: E402
import unit_card_render as ucr         # noqa: E402
import unit_chariot_body as ucb        # noqa: E402
from assets import norm                # noqa: E402

RESULTS = []
KEY = 'my_mod_sun_riders'
HORSEMEN, CAMELS, CHARIOTS, OXEN = ('phar_map_fac_ash_assur_horsemen', 'phar_map_nat_aber_ahlamu_camel_riders',
                                    'phar_main_nat_low_egyptian_chariots', 'phar_sea_fac_pel_oxen_chariots')
RIDER_T, CAMEL_RIDER_T = 'hu1_centa_hr1_warhorse_lance_sword_shield', 'hu1_warcamel_spear_and_shield'
ARCHERS, ARCHER_T = 'phar_map_nat_zag_cimmerian_horse_archers', 'hu1_centa_hr1_warhorse_sword_and_bow'
BLACK = 'mountcards_test_black_horse'   # CA's textured black horse alone (made here from ca_real3's files; no trappings)
BLACK_MODEL = 'variantmeshes/_variantmodels/horse01/troy_gen_horse_black/troy_gen_horse_mane01_black.wsmodel'
GEN = tempfile.mkdtemp(prefix='mountcards_defs_')   # the test's own look definition (not a CA file)
atexit.register(shutil.rmtree, GEN, True)
os.makedirs(os.path.join(GEN, 'variantmeshes', 'variantmeshdefinitions'))
with open(os.path.join(GEN, 'variantmeshes', 'variantmeshdefinitions', BLACK + '.variantmeshdefinition'), 'w') as _fh:
    _fh.write(f'<VARIANT_MESH><SLOT name="body"><VARIANT_MESH model="{BLACK_MODEL}"/></SLOT></VARIANT_MESH>')
HORSE_T, DRAUGHT_T, CAMEL_T, OX_T = 'hr1_warhorse', 'hr1_warhorse_draught', 'camel01_warcamel', 'ox1_oxen_draught'
BOW_T, WHIP_T, SWS_T = 'hu1_wm_chariot01_sword_and_bow', 'hu1_wm_chariot01_whip', 'hu1_basic_sword_and_shield'
RKG = 'phar_main_pharaoh_elite_royal_khopesh_guards'   # CA's sample look, standing in for every man's look
STANDS = {   # slot 1 of each table, as in CA's animation_tables.animpack (read 9 Dec 2026)
    RIDER_T: 'animations/battle/humanoid01/rider/horse01/spear_and_shield/stand/hu1_hr1_sps_rider1_stand_01.anim',
    ARCHER_T: 'animations/battle/humanoid01/rider/horse01/spear_and_shield/stand/hu1_hr1_sps_rider1_stand_01.anim',
    CAMEL_RIDER_T: 'animations/battle/humanoid01/rider/camel/cycles/hu1s_camel_rider_stand.anim',
    HORSE_T: 'animations/battle/horse01/stand/hr1_stand_01.anim',
    DRAUGHT_T: 'animations/battle/horse01/stand/hr1_stand_01.anim',
    CAMEL_T: 'animations/battle/camel01/cycles/camel01_stand.anim',
    OX_T: 'animations/battle/oxen01/stand/ox_cathay_stand_01.anim',
    BOW_T: 'animations/battle/humanoid01/rider/chariot01/bow/stand/hu1_wm_chariot01_bow_stand_01.anim',
    WHIP_T: 'animations/battle/humanoid01/rider/chariot01/whip/stand/hu1_wm_chariot01_whip_stand_01.anim',
    SWS_T: 'animations/battle/humanoid01/sword_and_shield/stand/hu1_sws_stand_01.anim'}
CHARIOT_MODEL = 'warmachines/chariot/phar_can_maryannu_chariot/phar_can_maryannu_chariot.rigid_model_v2'   # textured in ca_real2
OX_CHARIOT_MODEL = 'warmachines/chariot/phar_sea_pel_chariot_hamashhith/phar_sea_pel_chariot_hamashhith.rigid_model_v2'
JUNC = 'land_units_additional_personalities_groups_junctions'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail and not ok else ''))


def skip(name, why):
    print(f'[SKIP] {name}: {why}')


class G:
    def __init__(self, t):
        self.t = t

    def table(self, t):
        if t not in self.t and t in ('mounts', 'battlefield_engines'):
            raise ValueError(f'{t}: unknown table version')
        return {'rows': self.t.get(t, [])}

    def keys_of(self, t, col):
        return {r.get(col) for r in self.t.get(t, [])}


def var(name, filename=None):
    return {'variant_name': name, 'variant_filename': filename or name}


def pers(key, table, attach, variant=RKG):
    return {'key': key, 'man_animations_table': table, 'variant': variant, 'rider_attachment_point': attach,
            'type': 'autonomous_rider', 'battle_entity': 'troy_infantry_light'}


def game():
    """CA's rows for the four kinds of mounted unit (keys, tables and places as read on the user's PC, 8 Dec 2026)."""
    t = {
        'main_units': [{'unit': u, 'land_unit': u, 'num_men': n, 'caste': c} for u, n, c in (
            (HORSEMEN, 60, 'cavalry'), (ARCHERS, 60, 'cavalry'), (CAMELS, 60, 'cavalry'), (CHARIOTS, 32, 'chariot'), (OXEN, 64, 'chariot'))],
        'land_units': [
            {'key': HORSEMEN, 'mount': 'phar_map_horse_medium_meso', 'engine': '', 'man_animation': RIDER_T, 'num_mounts': 60},
            {'key': ARCHERS, 'mount': 'phar_black_horse', 'engine': '', 'man_animation': ARCHER_T, 'num_mounts': 60},
            {'key': CAMELS, 'mount': 'phar_map_camel', 'engine': '', 'man_animation': CAMEL_RIDER_T, 'num_mounts': 60},
            {'key': CHARIOTS, 'mount': 'phar_gen_egy_horse_medium', 'engine': 'phar_main_egy_seneny_light_chariots',
             'man_animation': SWS_T, 'num_engines': 16, 'officers': CHARIOTS},
            {'key': OXEN, 'mount': 'phar_sea_oxen', 'engine': 'phar_sea_pel_oxen_chariot', 'man_animation': SWS_T,
             'num_engines': 16, 'officers': OXEN}],
        'unit_variants': [{'unit': u, 'variant': RKG} for u in (HORSEMEN, ARCHERS, CAMELS, CHARIOTS, OXEN)],
        'variants': [var(RKG), var('phar_gen_egy_horse_medium'), var(BLACK), var('phar_uga_camel'), var('phar_sea_pel_oxen')],
        'battle_animations_table': [{'key': k, 'skeleton': s} for k, s in (
            (RIDER_T, 'humanoid01s'), (ARCHER_T, 'humanoid01s'), (CAMEL_RIDER_T, 'humanoid01s'), (SWS_T, 'humanoid01s'), (HORSE_T, 'horse01'),
            (DRAUGHT_T, 'horse01'), (CAMEL_T, 'camel01'), (OX_T, 'oxen01'), (BOW_T, 'humanoid01s'), (WHIP_T, 'humanoid01s'))],
        'mounts': [{'key': 'phar_map_horse_medium_meso', 'animation': HORSE_T, 'variant': 'phar_gen_egy_horse_medium'},
                   {'key': 'phar_gen_egy_horse_medium', 'animation': DRAUGHT_T, 'variant': 'phar_gen_egy_horse_medium'},
                   {'key': 'phar_black_horse', 'animation': HORSE_T, 'variant': BLACK},
                   {'key': 'phar_map_camel', 'animation': CAMEL_T, 'variant': 'phar_uga_camel'},
                   {'key': 'phar_sea_oxen', 'animation': OX_T, 'variant': 'phar_sea_pel_oxen'}],
        'battlefield_engines': [
            {'key': 'phar_main_egy_seneny_light_chariots', 'model': 'seneny', 'draught_attachment_point': 'ap_draughtposition',
             'rider_attachment_point': '', 'gun_animation_table': 'wm_tomb_chariot01'},
            {'key': 'phar_sea_pel_oxen_chariot', 'model': 'pel', 'draught_attachment_point': 'ap_draughtposition',
             'rider_attachment_point': '', 'gun_animation_table': 'wm_tomb_chariot01'}],
        'warscape_animated': [{'key': 'seneny'}, {'key': 'pel'}],
        'warscape_animated_lod': [{'animated': 'seneny', 'filename': CHARIOT_MODEL[:-len('.rigid_model_v2')], 'range': 0},
                                  {'animated': 'pel', 'filename': OX_CHARIOT_MODEL, 'range': 0}],
        'land_units_officers': [{'key': CHARIOTS, 'additional_personalities': CHARIOTS},
                                {'key': OXEN, 'additional_personalities': OXEN}],
        JUNC: [{'group': CHARIOTS, 'battle_personality': f'{CHARIOTS}_bow'},
               {'group': CHARIOTS, 'battle_personality': f'{CHARIOTS}_whip'}]
        + [{'group': OXEN, 'battle_personality': f'{OXEN}_swordsman{i}'} for i in (1, 2, 3)]
        + [{'group': OXEN, 'battle_personality': f'{OXEN}_whip'}],
        'battle_personalities': [pers(f'{CHARIOTS}_bow', BOW_T, 'ap_crewposition_1'),
                                 pers(f'{CHARIOTS}_whip', WHIP_T, 'ap_crewposition_0')]
        + [pers(f'{OXEN}_swordsman{i}', SWS_T, f'ap_crewposition_{i}') for i in (1, 2, 3)]
        + [pers(f'{OXEN}_whip', WHIP_T, 'ap_crewposition_0')]}
    return G(t)


def spec(src):
    return {'key': KEY, 'clone_from': src, 'name': 'Sun riders', 'art': {'folder': 'x'}, 'card': {'mode': 'render'}}


def own_rows(g, src):
    """The unit's own rows as the build copies them (unit_creator.clone_unit): its land_units and unit_variants."""
    land = dict(next(r for r in g.t['land_units'] if r['key'] == src), key=KEY)
    return {'land_units': [land], 'unit_variants': [{'unit': KEY, 'variant': RKG}],
            'main_units': [dict(next(r for r in g.t['main_units'] if r['unit'] == src), unit=KEY, land_unit=KEY)]}


# ---------------------------------------------------------------- part 1: fakes

CHARIOT_BONES = ['animroot', 'root', 'chassis_0', 'pivot_0', 'ap_crewposition_0', 'ap_crewposition_1',
                 'ap_crewposition_2', 'ap_draughtposition_0', 'ap_draughtposition_1']


class FakeFiles:
    def __init__(self, paths):
        self.p = {norm(x) for x in paths}

    def exists(self, p):
        return norm(p) in self.p

    def read(self, p):
        if norm(p) not in self.p:
            raise KeyError(p)
        if p.endswith('.variantmeshdefinition'):
            return (f'<VARIANT_MESH><SLOT name="body"><VARIANT_MESH model="{p[:-22]}_body.wsmodel"/></SLOT>'
                    '</VARIANT_MESH>').encode()
        return b''

    def is_encrypted(self, p):
        return False


def skeleton_of(model):
    return next((sk for w, sk in (('horse', 'horse01'), ('camel', 'camel01'), ('oxen', 'oxen01')) if w in model), 'humanoid01s')


def fake_files(drop=()):
    paths = set(STANDS.values()) | {f'animations/skeletons/{s}.anim' for s in ('horse01', 'camel01', 'oxen01', 'humanoid01s')}
    paths |= set() | {f'variantmeshes/variantmeshdefinitions/{v}.variantmeshdefinition'
                                    for v in (RKG, 'phar_gen_egy_horse_medium', 'phar_uga_camel', 'phar_sea_pel_oxen',
                                              f'{KEY}_horse', f'{KEY}_bow')}
    return FakeFiles(paths - set(drop))


class Patch:
    """Replaces the readers that need real files: model_entry, the look's slots, table_stand, body_of."""
    def __init__(self, stands=None, body=None):
        self.stands = dict(STANDS if stands is None else stands)
        self.body = body

    def __enter__(self):
        self.saved = (ucm.model_entry, ucm.table_stand, ucb.body_of, ucr._slots)
        ucm.model_entry = lambda files, model, slot, attach, put: (
            {'name': slot, 'file': put(model, '.rigid_model_v2'), 'attach': attach}, skeleton_of(model))
        ucm.table_stand = lambda files, table: self.stands.get(table) if table and files.exists(self.stands.get(table) or '') else None
        ucr._slots = lambda files, vmd, depth=0, soldier=0: [('body', '', vmd[:-22] + '_body.wsmodel')] if files.exists(vmd) else []

        def body_of(gdb, files, engine):
            eng = next((r for r in gdb.table('battlefield_engines')['rows'] if r.get('key') == engine), None)
            if eng is None:
                raise ucr.uc.Problem(f"the chariot {engine} is not in the game's battlefield_engines table")
            b = {'model': CHARIOT_MODEL, 'tech': 'warmachines/chariot/x/tech/x.anim', 'bones': list(CHARIOT_BONES),
                 'skeleton': 'tombchariot01', 'row': eng, 'engine': engine}
            b.update(self.body or {})
            return b
        ucb.body_of = body_of
        return self

    def __exit__(self, *a):
        ucm.model_entry, ucm.table_stand, ucb.body_of, ucr._slots = self.saved


def base_job(put):
    return {'renderer': ucr.RENDERER, 'models': [{'name': 'body', 'file': put('rider.rigid_model_v2', '.rigid_model_v2')}],
            'skeletons': {'humanoid01s': put('animations/skeletons/humanoid01s.anim', '.anim')}, 'skeleton': 'humanoid01s',
            'pose': put(STANDS[SWS_T], '.anim')}


def extend(g, src, files=None, rows=None, stands=None, body=None):
    names = {}

    def put(path, ext):
        names.setdefault(path, f'f{len(names)}{ext}')
        return names[path]
    notes = []
    with Patch(stands, body):
        job0 = base_job(put)
        job, how = ucm.extend(files or fake_files(), g, spec(src), rows if rows is not None else own_rows(g, src),
                              copy.deepcopy(job0), 'its stand pose', put, notes)
    back = {v: k for k, v in names.items()}
    return job0, job, how, notes, back


def t_fakes():
    g = game()
    # horsemen
    job0, job, how, notes, f = extend(g, HORSEMEN)
    gs = job.get('groups') or []
    check('horsemen: two groups, the rider (the unit\'s own look) and the horse', [x['name'] for x in gs] == ['rider', 'horse'])
    check('horsemen: the rider sits in his table\'s stand (slot 1), not the standing fallback',
          gs and f.get(gs[0]['pose']) == STANDS[RIDER_T] and gs[0]['models'] == job0['models'])
    check('horsemen: the horse wears its mounts row\'s look and stands in hr1_warhorse\'s stand, both at the origin',
          len(gs) == 2 and f.get(gs[1]['pose']) == STANDS[HORSE_T] and 'phar_gen_egy_horse_medium' in f.get(gs[1]['models'][0]['file'], '')
          and not gs[0].get('place') and not gs[1].get('place'))
    check('horsemen: framed on the rider, the card\'s bottom at the horse\'s knees', job.get('focus') == 0
          and job['frame'] == ucm.FRAME['horse01'] and job.get('kind') == 'mounted_card', str(job.get('frame')))
    check('horsemen: the note says how', 'saddle on his horse' in how and 'hr1_stand_01' in how, how)
    # camel riders
    _j0, job, how, notes, f = extend(g, CAMELS)
    gs = job.get('groups') or []
    check('camel riders: the rider on a camel, in the camel rider\'s stand and camel01_stand, bottom at the camel\'s knees',
          [x['name'] for x in gs] == ['rider', 'camel'] and f.get(gs[0]['pose']) == STANDS[CAMEL_RIDER_T]
          and f.get(gs[1]['pose']) == STANDS[CAMEL_T] and job['frame'] == ucm.FRAME['camel01'], how)
    # chariots
    _j0, job, how, notes, f = extend(g, CHARIOTS)
    gs = job.get('groups') or []
    names = [x['name'] for x in gs]
    check('chariot: the chariot, two horses and the two crew roles', names == ['chariot', 'horse0', 'horse1', 'crew_bow', 'crew_whip'],
          str(names))
    check('chariot: the chariot on its tech skeleton, turned to face forwards, no clip',
          gs and gs[0].get('unturn') and gs[0]['pose'] is None and f.get(next(iter(gs[0]['skeletons'].values()))).endswith('/tech/x.anim'))
    check('chariot: each horse at its draught point, in the draught table\'s stand',
          [x.get('place') for x in gs[1:3]] == [{'group': 0, 'bone': 'ap_draughtposition_0'}, {'group': 0, 'bone': 'ap_draughtposition_1'}]
          and all(f.get(x['pose']) == STANDS[DRAUGHT_T] for x in gs[1:3]))
    check('chariot: each crewman at his place in his table\'s stand; the archer (place 1) is the focus',
          gs[3].get('place') == {'group': 0, 'bone': 'ap_crewposition_1'} and f.get(gs[3]['pose']) == STANDS[BOW_T]
          and gs[4].get('place') == {'group': 0, 'bone': 'ap_crewposition_0'} and job.get('focus') == 3)
    check('chariot: the note names the chariot, the horses and the crew',
          'phar_can_maryannu_chariot' in how and '2 horses' in how and 'archer' in how and 'driver' in how, how)
    check('chariot: like CA\'s chariot cards, only the focus crewman is drawn, framed from his feet; the note says so',
          job['frame'].get('crew') == 'focus' and job['frame'].get('bottom_from') == 'focus'
          and 'the card shows the archer' in how, how)
    # oxen
    _j0, job, how, notes, f = extend(g, OXEN, body={'bones': CHARIOT_BONES + ['ap_crewposition_3'],
                                                    'model': OX_CHARIOT_MODEL})
    gs = job.get('groups') or []
    check('oxen chariot: two oxen and four crew (three swordsmen on the foot table)',
          [x['name'] for x in gs][1:3] == ['ox0', 'ox1'] and len(gs) == 7
          and sum(f.get(x['pose']) == STANDS[SWS_T] for x in gs) == 3, str([x['name'] for x in gs]))
    check('oxen chariot: the note says oxen', '2 oxen' in how, how)
    # own rows on top
    g2 = game()
    rows = own_rows(g2, HORSEMEN)
    rows['land_units'][0]['mount'] = f'{KEY}_horse'
    rows['mounts'] = [{'key': f'{KEY}_horse', 'animation': HORSE_T, 'variant': f'{KEY}_horse'}]
    rows['variants'] = [var(f'{KEY}_horse')]
    _j0, job, how, notes, f = extend(g2, HORSEMEN, rows=rows)
    gs = job.get('groups') or []
    check('your own horse (unit_horse\'s <key>_horse rows): the card draws it', len(gs) == 2
          and f'{KEY}_horse' in f.get(gs[1]['models'][0]['file'], '') and '(yours)' in how, how)
    rows = own_rows(g2, CHARIOTS)
    rows['land_units'][0]['officers'] = KEY
    rows['land_units_officers'] = [{'key': KEY, 'additional_personalities': KEY}]
    rows[JUNC] = [{'group': KEY, 'battle_personality': f'{KEY}_bow'}, {'group': KEY, 'battle_personality': f'{CHARIOTS}_whip'}]
    rows['battle_personalities'] = [pers(f'{KEY}_bow', BOW_T, 'ap_crewposition_1', f'{KEY}_bow')]
    rows['variants'] = [var(f'{KEY}_bow')]
    _j0, job, how, notes, f = extend(g2, CHARIOTS, rows=rows)
    gs = job.get('groups') or []
    check('crew wearing your model (unit_chariot\'s <key>_<role> rows): the archer wears it, the driver CA\'s',
          len(gs) == 5 and f'{KEY}_bow' in f.get(gs[3]['models'][0]['file'], '') and RKG in f.get(gs[4]['models'][0]['file'], ''),
          str([f.get(x['models'][0]['file']) for x in gs]))
    rows = own_rows(g2, CHARIOTS)
    rows['battlefield_engines'] = [dict(g2.t['battlefield_engines'][0], key=KEY, model=KEY)]
    rows['land_units'][0]['engine'] = KEY
    _j0, job, how, notes, f = extend(g2, CHARIOTS, rows=rows)
    check('your own chariot body (unit_chariot_body\'s engine copy under the unit\'s key): said so', '(yours)' in how, how)
    # no crew group: the unit's own figure at the crew places
    g3 = game()
    next(r for r in g3.t['land_units'] if r['key'] == CHARIOTS)['officers'] = ''
    _j0, job, how, notes, f = extend(g3, CHARIOTS)
    gs = job.get('groups') or []
    check('a chariot without a crew group: the unit\'s own figure at two crew places (32 men / 16 chariots)',
          [x.get('place', {}).get('bone') for x in gs[3:]] == ['ap_crewposition_0', 'ap_crewposition_1']
          and all(x['models'] == job0['models'] for x in gs[3:]) and job.get('focus') == 4, str([x['name'] for x in gs]))
    # fallbacks
    for name, kw, word in (
            ('no stand clip for the horse', {'stands': {k: v for k, v in STANDS.items() if k != HORSE_T}}, 'stand clip'),
            ("the horse's look is missing", {'files': fake_files(drop={'variantmeshes/variantmeshdefinitions/phar_gen_egy_horse_medium.variantmeshdefinition'})}, 'look'),
            ("the rider's seated stand is missing", {'stands': {k: v for k, v in STANDS.items() if k != RIDER_T}}, "rider's stand")):
        j0, job, how, notes, f = extend(g, HORSEMEN, **kw)
        check(f'fallback, {name}: the job is the foot card\'s, unchanged, with a note', job == j0
              and how == 'its stand pose' and any(word in n for n in notes), str(notes))
    g4 = game()
    g4.t['mounts'] = [r for r in g4.t['mounts'] if r['key'] != 'phar_map_horse_medium_meso']
    j0, job, how, notes, f = extend(g4, HORSEMEN)
    check("fallback, the mount isn't in the mounts table: unchanged, with a note", job == j0
          and any('mounts table' in n for n in notes), str(notes))
    j0, job, how, notes, f = extend(g, CHARIOTS, body={'tech': ''})
    check("fallback, the chariot's skeleton is missing: unchanged, with a note", job == j0
          and any('skeleton' in n for n in notes), str(notes))
    j0, job, how, notes, f = extend(g, CHARIOTS, stands={k: v for k, v in STANDS.items() if k != DRAUGHT_T})
    check("the team's stand clip is missing: the chariot and crew without horses, with a note",
          [x['name'] for x in job.get('groups', [])] == ['chariot', 'crew_bow', 'crew_whip'] and any('without them' in n for n in notes),
          str(notes))
    g5 = game()
    j0, job, how, notes, f = extend(g5, 'phar_main_nat_royal_khopesh_guards', rows={'land_units': [{'key': KEY, 'man_animation': SWS_T}]})
    check('a foot unit: the job is untouched and nothing is noted', job == j0 and not notes)
    asked = []

    def plan(*a, **kw):
        asked.append(kw.get('mount'))
        raise ucr.uc.Problem('stop')
    saved, ucr.plan = ucr.plan, plan
    try:
        for card in ({'mode': 'render'}, {'mode': 'render', 'mount': False}):
            try:
                ucr.render(None, g, dict(spec(HORSEMEN), card=card), {}, {}, 'c', 'j', 'o')
            except ucr.uc.Problem:
                pass
    finally:
        ucr.plan = saved
    check('render(): the card asks for the mount unless the spec says "mount": false (the tick in section 9)',
          asked == [True, False], str(asked))
    check('kind(): rider / chariot / None', (ucm.kind(g, spec(HORSEMEN), {}), ucm.kind(g, spec(OXEN), {}),
                                             ucm.kind(g, spec('x'), {'land_units': [{'key': KEY}]})) == ('rider', 'chariot', None))


# ---------------------------------------------------------------- part 2: CA's real files

def real_roots():
    r2 = os.environ.get('TW_CA_REAL2') or '/home/claude/ca_real2'
    r3 = os.environ.get('TW_CA_REAL3') or '/home/claude/ca_real3'   # CA's mounted cards and a textured horse (optional)
    ex = os.environ.get('TW_CA_EXTRACTED') or os.path.join(HERE, 'out', 'extracted')
    if not os.path.isdir(ex):
        ex = '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/out/extracted'
    need = (os.path.join(r2, STANDS[HORSE_T]), os.path.join(r2, CHARIOT_MODEL),
            os.path.join(ex, f'variantmeshes/variantmeshdefinitions/{RKG}.variantmeshdefinition'))
    missing = [p for p in need if not os.path.isfile(p)]
    return ([r2, ex] + ([r3, GEN] if os.path.isdir(r3) else []), None) if not missing else (None, 'missing ' + ', '.join(missing))


class RealFiles:
    def __init__(self, roots):
        self.roots = roots

    def _p(self, p):
        return next((os.path.join(r, p) for r in self.roots if os.path.isfile(os.path.join(r, p))), None)

    def exists(self, p):
        return self._p(norm(p)) is not None

    def read(self, p):
        q = self._p(norm(p))
        if q is None:
            raise KeyError(p)
        with open(q, 'rb') as fh:
            return fh.read()

    def is_encrypted(self, p):
        return False


def png_luminance(path):
    """Mean luminance of the opaque pixels of an 8-bit RGBA PNG (CA's cards), pure Python: as figure_luminance."""
    import struct
    import zlib
    b = open(path, 'rb').read()
    i, w, h, idat = 8, 0, 0, b''
    while i < len(b):
        n, kind = struct.unpack('>I4s', b[i:i + 8])
        body = b[i + 8:i + 8 + n]
        if kind == b'IHDR':
            w, h, depth, colour = struct.unpack('>IIBB', body[:10])
            if (depth, colour) != (8, 6):
                return None
        elif kind == b'IDAT':
            idat += body
        i += 12 + n
    raw, stride, prev, tot, cnt = zlib.decompress(idat), w * 4, bytearray(w * 4), 0.0, 0
    for y in range(h):
        f, row = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a, up = row[x - 4] if x >= 4 else 0, prev[x]
            c = prev[x - 4] if x >= 4 else 0
            if f == 1: row[x] = (row[x] + a) & 255
            elif f == 2: row[x] = (row[x] + up) & 255
            elif f == 3: row[x] = (row[x] + (a + up) // 2) & 255
            elif f == 4:
                p = a + up - c
                pa, pb, pc = abs(p - a), abs(p - up), abs(p - c)
                row[x] = (row[x] + (a if pa <= pb and pa <= pc else up if pb <= pc else c)) & 255
        for x in range(0, stride, 4):
            if row[x + 3] > 229:
                tot += 0.2126 * row[x] + 0.7152 * row[x + 1] + 0.0722 * row[x + 2]
                cnt += 1
        prev = row
    return tot / cnt / 255 if cnt else None


CA_CARDS = {'foot': 'phar_main_pharaoh_elite_royal_khopesh_guards', 'horse_archers': 'phar_map_nat_zag_cimmerian_horse_archers',
            'chariot': 'phar_main_fac_irsu_maryannu_chariots'}   # cases whose models are all textured here


# how close the figure's mean brightness must come to CA's card: the foot card is the same unit (15%); here the rider
# and crew wear only the Royal Khopesh Guards' body (bare skin against CA's dressed men), hence the wider limits
BRIGHT_LIMIT = {'foot': 0.15, 'horse_archers': 0.35, 'chariot': 0.25}


def ca_card(roots, name):
    return next((os.path.join(r, f'ui/units/icons_big/{CA_CARDS[name]}.png') for r in roots
                 if name in CA_CARDS and os.path.isfile(os.path.join(r, f'ui/units/icons_big/{CA_CARDS[name]}.png'))), None)


def t_real_foot(files):
    g = game()
    g.t['main_units'].append({'unit': RKG, 'land_unit': RKG, 'num_men': 80})
    g.t['land_units'].append({'key': RKG, 'man_animation': SWS_T})
    rows = {'land_units': [{'key': KEY, 'man_animation': SWS_T}], 'unit_variants': [{'unit': KEY, 'variant': RKG}]}
    u = spec(RKG)
    a = ucr.plan(files, g, u, rows, {})
    b = ucr.plan(files, g, u, rows, {}, mount=True)
    check('real foot unit: plan(mount=True) gives the same job and id as plan() (no mount)',
          a[0] == b[0] and a[2] == b[2] and 'groups' not in b[0])
    return g, u, rows


CASES = (('horsemen', HORSEMEN), ('horse_archers', ARCHERS), ('camel_riders', CAMELS), ('chariot', CHARIOTS), ('oxen_chariot', OXEN))


def t_real(blender=None, out=None):
    roots, why = real_roots()
    if roots is None:
        skip('real files', why)
        return
    files = RealFiles(roots)
    fg, fu, frows = t_real_foot(files)
    if blender:   # the foot card's brightness against CA's own card of the same unit
        tmp = tempfile.mkdtemp(prefix='mountcards_foot_')
        try:
            with open(os.path.join(tmp, 'blender_path.txt'), 'w') as fh:
                fh.write(blender)
            rid, _ = ucr.render(files, fg, fu, frows, {}, os.path.join(tmp, 'cards'), os.path.join(tmp, 'jobs'), tmp)
            ours = json.load(open(os.path.join(tmp, 'cards', rid, 'render.json'))).get('luminance')
            ca = ca_card(roots + ['/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/out/extracted'], 'foot')
            if ca:
                cl = png_luminance(ca)
                check(f'real foot card: as bright as CA\'s card of the unit (ours {ours:.3f}, CA {cl:.3f}, within 15%)',
                      abs(ours / cl - 1) <= 0.15)
            if out:
                os.makedirs(out, exist_ok=True)
                for f in ('icons_big', 'icons_medium'):
                    shutil.copy(os.path.join(tmp, 'cards', rid, f + '.png'), os.path.join(out, f'foot_{f}.png'))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    for name, src in CASES:
        if src == ARCHERS and not files.exists(BLACK_MODEL):
            skip(f'real {name}', f'the textured black horse ({BLACK}) is not here (TW_CA_REAL3)')
            continue
        g = game()
        u, rows = spec(src), own_rows(g, src)
        try:
            job, blobs, cid, notes = ucr.plan(files, g, u, rows, {}, mount=True)
        except Exception as e:
            check(f'real {name}: planned', False, f'{type(e).__name__}: {e}')
            continue
        gs = job.get('groups') or []
        want = {'horsemen': ['rider', 'horse'], 'horse_archers': ['rider', 'horse'], 'camel_riders': ['rider', 'camel']}.get(name)
        ok = [x['name'] for x in gs] == want if want else (len(gs) >= 5 and gs[0]['name'] == 'chariot')
        check(f'real {name}: planned with the mount ({len(blobs)} files)', ok, str([x['name'] for x in gs]) + str(notes))
        job_foot, _b, cid_foot, _n = ucr.plan(files, g, u, rows, {})
        check(f'real {name}: without mount=True (portraits, Copy parts) plan() gives the foot job as before',
              'groups' not in job_foot and cid_foot != cid)
        if not blender:
            continue
        tmp = tempfile.mkdtemp(prefix='mountcards_')
        try:
            with open(os.path.join(tmp, 'blender_path.txt'), 'w') as fh:
                fh.write(blender)
            cards, jobs = os.path.join(tmp, 'cards'), os.path.join(tmp, 'jobs')
            try:
                rid, rnotes = ucr.render(files, g, u, rows, {}, cards, jobs, tmp)
            except Exception as e:
                check(f'real {name}: rendered', False, f'{type(e).__name__}: {e}')
                continue
            info = json.load(open(os.path.join(cards, rid, 'render.json')))
            check(f'real {name}: rendered the three sizes as a mounted card', info.get('kind') == 'mounted_card'
                  and all(os.path.isfile(os.path.join(cards, rid, f + '.png')) for f in ('icons', 'icons_medium', 'icons_big')))
            bones, lo_hi = info['bones'], info['frame_m']
            share = (lo_hi[1] - info['head_top_m']) / (lo_hi[1] - lo_hi[0])
            check(f'real {name}: the focus head {share:.0%} down the card (15-30%)', 0.15 <= share <= 0.30)
            if want:
                rider, beast = bones['rider'], bones[want[1]]
                above = rider['root'][2] - max(beast[b][2] for b in ('spine_0', 'spine_1', 'root') if b in beast)
                ahead = abs(rider['root'][0] - beast['root'][0])
                check(f'real {name}: the rider\'s hips {above:.2f} m above the {want[1]}\'s back, over its middle',
                      0.05 <= above <= 0.6 and ahead < 0.2, json.dumps({'rider': rider['root'], 'beast': beast}))
            else:
                ch = bones['chariot']
                crew = [v for k, v in bones.items() if k.startswith('crew_')]
                places = [ch[b] for b in ch if b.startswith('ap_crewposition')]
                on = [any(abs(c['animroot'][2] - p[2]) < 0.01 and abs(c['animroot'][0] - p[0]) < 0.01 for p in places)
                      and 0.0 <= min(c['foot_left'][2], c['foot_right'][2]) - c['animroot'][2] <= 0.25 for c in crew]
                check(f'real {name}: every crewman stands at one of the chariot\'s crew places, feet on its floor',
                      crew and all(on), json.dumps([c['animroot'] for c in crew]))
                check(f'real {name}: the chariot body runs forwards to the team (its pole past the pivot), not backwards',
                      info['bounds']['chariot'][0][1] < ch['pivot_0'][1] - 1.0, str(info['bounds']['chariot']))
                check(f'real {name}: only the focus crewman is drawn, as on CA\'s chariot cards',
                      sum(1 for k in info['bounds'] if k.startswith('crew_')) == 1, str(sorted(info['bounds'])))
                horses = [v for k, v in bones.items() if k.startswith(('horse', 'ox'))]
                check(f'real {name}: the team ahead of the chariot, facing the same way as the crew',
                      horses and all(h['head'][1] < ch['pivot_0'][1] < ch['root'][1] for h in horses)
                      and all(c['head'][1] < c['root'][1] + 0.5 for c in crew), str([h['head'] for h in horses]))
            ca = ca_card(roots, name)
            if ca:
                cl, ours = png_luminance(ca), info.get('luminance')
                lim = BRIGHT_LIMIT[name]
                check(f'real {name}: about as bright as CA\'s card of such a unit (ours {ours:.3f}, CA {cl:.3f}, '
                      f'within {lim:.0%})', abs(ours / cl - 1) <= lim)
            if name == 'horse_archers':
                check('real horse_archers: the textured black horse\'s mane is cut out of its diffuse\'s alpha',
                      info.get('cut_out_parts', 0) >= 1, str(info.get('cut_out_parts')))
            if out:
                os.makedirs(out, exist_ok=True)
                for f in ('icons_big', 'icons_medium', 'icons'):
                    shutil.copy(os.path.join(cards, rid, f + '.png'), os.path.join(out, f'{name}_{f}.png'))
                shutil.copy(os.path.join(cards, rid, 'render.json'), os.path.join(out, f'{name}_render.json'))
            rid2, _ = ucr.render(files, g, u, rows, {}, cards, jobs, tmp)
            check(f'real {name}: the second time it is not rendered again (same id, cached)', rid2 == rid)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    args = sys.argv[1:]
    t_fakes()
    if args[:1] == ['--render'] and len(args) >= 2:
        t_real(args[1], args[2] if len(args) > 2 else None)
    else:
        t_real()
    print(f'{sum(RESULTS)}/{len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
