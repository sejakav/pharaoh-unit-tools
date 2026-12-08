"""Self-test of oxen and camels as your own mount (round 8, docs/designs/beasts.md; unit_horse.py, unit_rider.py).

Written 8 Dec 2026 by a separate AI (Claude, builder "beasts"), not by this toolkit's author. Pure Python with the fakes
of test_chariot.py / test_horse.py, extended with the units read on the user's PC (8 Dec, /api/chariot): the Sea
Peoples' oxen chariot (phar_sea_fac_pel_oxen_chariots: 64 men, 16 chariots, 4 crew, 2 oxen per chariot on
ox1_oxen_draught, skeleton oxen01) and the Ahlamu camel riders and pack camels (rider table
hu1_warcamel_spear_and_shield on humanoid01s, camels on camel01_warcamel, skeleton camel01). CA's camel and oxen look
names, model files and slot shapes are the game's (read 8 Dec: phar_sea_pel_oxen [body (3 coats), Skin, trappings],
phar_uga_camel [body (3 coats)]). The camel mount key is made up (not in the read-outs). Where CA's sample clips,
animation tables and the real mount samples (/home/claude/ca_real2, or TW_CA_REAL2) are on this machine, the camel
rider seat, the tables, CA's oxen01/camel01 skeletons, looks and models are checked on them (skipped otherwise).

    py test_beasts.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_creator as uc   # noqa: E402
import unit_art as ua   # noqa: E402
import unit_chariot as ch   # noqa: E402
import unit_horse as uh   # noqa: E402
import unit_rider as ur   # noqa: E402
import test_chariot as tc   # noqa: E402
import test_horse as th   # noqa: E402
from assets import norm   # noqa: E402

RESULTS = []
OXEN, HORSE, FOOT, MOD = tc.OXEN, tc.HORSE, tc.FOOT, tc.MOD
CAMEL = 'phar_map_nat_aber_ahlamu_camel_riders'
PACK = 'phar_map_nat_aber_ahlamu_pack_camels'
CAMEL_MOUNT = 'phar_map_camel_ahlamu'          # made up: the read-outs don't name the camel mount key
CAMEL_LOOK, OX_LOOK = 'phar_uga_camel', 'phar_sea_pel_oxen'   # the game's look names (pack index)
CV, OV = 'variantmeshes/_variantmodels/camel01', 'variantmeshes/_variantmodels/oxen01'
CAMEL_TABLE = 'hu1_warcamel_spear_and_shield'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


def _model(base, stem, files, coat_tex=True):
    """A CA-like model: wsmodel, rigid model, material and textures."""
    mat = f'{base}/materials/{stem}_weighted4_alpha_off.xml.material'
    files[f'{base}/{stem}.wsmodel'] = (f'<model version="1"><geometry>{base}/{stem}.rigid_model_v2</geometry><materials>'
                                       f'<material lod_index="0" part_index="0">{mat}</material></materials></model>').encode()
    files[f'{base}/{stem}.rigid_model_v2'] = f'RMV2-{stem}'.encode()
    files[mat] = (f'<material><name>{stem}</name>' + ''.join(
        f'<texture><slot>{slot}</slot><source>{base}/tex/{stem}_{s}.dds</source></texture>'
        for s, slot in ua.TEXTURES) + '</material>').encode()
    for s, _ in ua.TEXTURES:
        files[f'{base}/tex/{stem}_{s}.dds'] = b'DDS ' + stem.encode()


def beast_files(camel_slots=('body',)):
    """Game files: test_horse's plus CA's oxen and camel looks, models and skeleton files."""
    extra = {'animations/skeletons/oxen01.anim': b'ANIM-oxen01', 'animations/skeletons/camel01.anim': b'ANIM-camel01'}
    for i in (1, 2, 3):
        _model(OV, f'phar_sea_oxen_0{i}', extra)
        _model(f'{CV}/phar_uga_camel', f'phar_uga_camel_0{i}', extra)
    _model(f'{CV}/phar_uga_camel', 'phar_uga_camel_saddle_01', extra)
    # oxen as CA's: [body (three coats), Skin, trappings] (Skin and trappings empty in CA's look)
    extra[f'variantmeshes/variantmeshdefinitions/{OX_LOOK}.variantmeshdefinition'] = (
        '<?xml version="1.0" ?><VARIANT_MESH><SLOT name="body">' + ''.join(
            f'<VARIANT_MESH model="{OV}/phar_sea_oxen_0{i}.wsmodel"><META_DATA>audio_entity_type:oxen_normal</META_DATA>'
            '</VARIANT_MESH>' for i in (1, 2, 3)) + '</SLOT><SLOT name="Skin" /><SLOT name="trappings" /></VARIANT_MESH>').encode()
    s = ['<?xml version="1.0" ?><VARIANT_MESH>']
    for n in camel_slots:
        if n.lower() == 'saddle':
            s.append(f'<SLOT name="{n}"><VARIANT_MESH model="{CV}/phar_uga_camel/phar_uga_camel_saddle_01.wsmodel"/></SLOT>')
        else:
            s.append(f'<SLOT name="{n}">' + ''.join(f'<VARIANT_MESH model="{CV}/phar_uga_camel/phar_uga_camel_0{i}.wsmodel">'
                                                    '<META_DATA>audio_entity_type:camel_normal</META_DATA></VARIANT_MESH>'
                                                    for i in (1, 2, 3)) + '</SLOT>')
    s.append('</VARIANT_MESH>')
    extra[f'variantmeshes/variantmeshdefinitions/{CAMEL_LOOK}.variantmeshdefinition'] = ''.join(s).encode()
    for look in (f'{CAMEL}', f'{PACK}_rider'):   # the riders' own looks (a soldier's)
        extra[f'variantmeshes/variantmeshdefinitions/{look}.variantmeshdefinition'] = tc.definition(('weapon_1', tc.SPEAR))
    f = th.horse_files()
    f.d.update({norm(k): v for k, v in extra.items()})
    return f


def game():
    g = th.game()
    for unit, men in ((CAMEL, 60), (PACK, 40)):
        g.t['main_units'].append({'unit': unit, 'land_unit': unit, 'caste': 'cavalry', 'num_men': men})
        g.t['land_units'].append(tc.land(unit, CAMEL_TABLE, mount=CAMEL_MOUNT, num_mounts=men, entity='phar_cavalry'))
        g.t['land_units_officers'].append(tc.officers(unit))
    g.t['unit_variants'] += [{'unit': CAMEL, 'name': CAMEL, 'faction': '', 'variant': CAMEL, 'unit_card': CAMEL},
                             {'unit': PACK, 'name': PACK, 'faction': '', 'variant': f'{PACK}_rider', 'unit_card': PACK}]
    g.t['mounts'].append({'key': CAMEL_MOUNT, 'animation': 'camel01_warcamel', 'entity': 'phar_camel',
                          'variant': CAMEL_LOOK, 'voiceover': '', 'audio_armour_type': ''})
    g.t['variants'] = [v for v in g.t['variants'] if v['variant_name'] != OX_LOOK]
    g.t['variants'] += [tc.var(OX_LOOK, low='oxen01\\phar_sea_oxen_imposter'), tc.var(CAMEL_LOOK, low='camel01\\camel_imposter'),
                        tc.var(CAMEL, low='camel01\\camel_imposter'), tc.var(f'{PACK}_rider')]
    g.t['battle_animations_table'] += [{'key': 'camel01_warcamel', 'skeleton': 'camel01'},
                                       {'key': CAMEL_TABLE, 'skeleton': 'humanoid01s'}]
    return g


def spec(src, key, folder=None, **kw):
    s = {'clone_from': src, 'key': key, 'name': 'Mine'}
    if folder is not None:
        s['horse'] = {'folder': folder}
    s.update(kw)
    return s


def run(g, s, files=None, rows=None):
    rows = rows or tc.unit_rows(g, s['clone_from'], s['key'])
    log, warns = {}, []
    out = uh.apply(g, files or beast_files(), s, rows, {}, MOD, log, warns)
    return out, rows, log, warns


def problem(g, s, files=None):
    try:
        run(g, s, files)
    except uc.Problem as e:
        return str(e)
    return None


# ---------------------------------------------------------------- the page

def t_page():
    g, f = game(), beast_files()
    o = uh.add_to(g, f, ch.describe(g, f, OXEN))['horse']
    own = o.get('own') or {}
    check('page: the oxen chariot can take your ox (oxen01, 2 per chariot, CA\'s ox1_oxen_draught)',
          own.get('can') and own.get('skeleton') == 'oxen01' and own.get('noun') == 'ox' and own.get('plural') == 'oxen'
          and own.get('suffix') == '_oxen' and own.get('builtin_rig') is True and o['per'] == 2
          and o['animations'] == 'ox1_oxen_draught', str(o))
    check('page: CA\'s oxen look [body, Skin, trappings] (the last two empty in CA\'s): your ox in body',
          own.get('slots') == ['body'] and own.get('body_slot') == 'body' and own.get('emptied') == [], str(own))
    d = uh.add_to(g, f, ch.describe(g, f, CAMEL))
    own = d['horse'].get('own') or {}
    check('page: camel riders are cavalry and their camels can take your camel (camel01)', d['kind'] == 'cavalry'
          and own.get('can') and own.get('skeleton') == 'camel01' and own.get('noun') == 'camel'
          and own.get('body_slot') == 'body' and own.get('emptied') == [] and own.get('builtin_rig') is True, str(own))
    own = uh.add_to(g, f, ch.describe(g, f, PACK))['horse'].get('own') or {}
    check('page: pack camels too', own.get('can') and own.get('noun') == 'camel', str(own))
    own = uh.add_to(g, f, ch.describe(g, f, HORSE))['horse'].get('own') or {}
    check('page: a horse unit as before (horse01, _horse, the built-in rig)', own.get('can') and own.get('noun') == 'horse'
          and own.get('suffix') == '_horse' and own.get('builtin_rig') is True, str(own))
    check('Copy CA\'s mount: default folders <unit>_oxen / _camel / _horse',
          [uh.parts_dir_name(g, u) for u in (OXEN, CAMEL, HORSE, FOOT)]
          == [f'{OXEN}_oxen', f'{CAMEL}_camel', f'{HORSE}_horse', f'{FOOT}_horse'])


def t_slots():
    names = [(['default'], {}, ''), (['Camel', 'saddle'], {}, 'Camel'), (['oxen'], {}, 'oxen'),
             (['harness', 'yoke'], {}, ''), (['body', 'Skin', 'trappings'], {}, 'body'), (['body'], {}, 'body'),
             (['body'], {'body': 'be_prop_0'}, '')]
    got = [uh.body_slot(n, a) for n, a, _w in names]
    check('whole-animal slot: body/horse/camel/ox/oxen/mount without an attach point, else none (a Body slot is added)',
          got == [w for _n, _a, w in names], str(got))
    import xml.etree.ElementTree as ET
    text, notes = uh.make_definition(beast_files().read(f'variantmeshes/variantmeshdefinitions/{OX_LOOK}.variantmeshdefinition'),
                                     'x/mine.wsmodel', 'ox')
    root = ET.fromstring(text)
    check('definition: CA\'s oxen look holds your model once in body, its sound kept', [(s.get('name'), [m.get('model') for m in s])
          for s in root.findall('SLOT')] == [('body', ['x/mine.wsmodel']), ('Skin', []), ('trappings', [])]
          and 'oxen_normal' in text and 'your ox' in notes[0], text)
    text, notes = uh.make_definition(beast_files(('saddle',)).read(f'variantmeshes/variantmeshdefinitions/{CAMEL_LOOK}.variantmeshdefinition'),
                                     'x/mine.wsmodel', 'camel')
    check('definition: a look with no animal slot gets a Body slot (unit_art\'s way)', 'name="Body"' in text, text[:200])


def t_build():
    model = th.sample_model('oxen01')
    if not model:
        print('[SKIP] build: no CA sample model to stand in for the user\'s ox / camel (Extract unit art samples)')
        return
    d = th.folder_with(model)
    try:
        g = game(); before = copy.deepcopy(g.t)
        out, rows, log, warns = run(g, spec(OXEN, 'my_mod_oxen_chariots', d))
        hk, base = 'my_mod_oxen_chariots_oxen', f'{OV}/{MOD}/my_mod_oxen_chariots_oxen'
        vmd = out.get(f'variantmeshes/variantmeshdefinitions/{hk}.variantmeshdefinition', b'').decode()
        check('oxen build: model, wsmodel, materials and textures under oxen01/<mod>/<key>_oxen',
              f'{base}/{hk}.rigid_model_v2' in out and f'{base}/{hk}.wsmodel' in out
              and f'{base}/tex/{hk}_diffuse.dds' in out, str(sorted(out))[:300])
        check('oxen build: CA\'s oxen look with your model as the whole ox (CA\'s three coats gone)',
              f'{base}/{hk}.wsmodel' in vmd and 'phar_sea_oxen_0' not in vmd and 'oxen_normal' in vmd, vmd[:300])
        m = {r['key']: r for r in rows.get('mounts', [])}
        land = rows['land_units'][0]
        check('oxen build: a mounts row of its own (ox1_oxen_draught, CA\'s entity), the variant ours, the chariot\'s '
              'oxen pointed (2 each)', m.get(hk, {}).get('animation') == 'ox1_oxen_draught' and m[hk]['variant'] == hk
              and m[hk]['entity'] == 'phar_oxen' and land['mount'] == hk and land['num_mounts'] == 2
              and land['engine'] == 'phar_sea_pel_oxen_chariots', str((m, land)))
        check('oxen build: CA\'s far-away stand-in kept', rows['variants'][0]['low_poly_filename'] == 'oxen01\\phar_sea_oxen_imposter',
              str(rows['variants']))
        notes = ' | '.join(log.get('notes', []))
        check('oxen build: the log says it in plain words', 'Oxen: your model' in notes and '2 pull each chariot' in notes
              and 'ox1_oxen_draught' in notes and "your ox in CA's body slot" in notes, notes)
        check('oxen build: no warning about the skeleton; nothing of CA\'s changed',
              not any('skeleton' in w for w in warns) and g.t == before, str(warns))
        # the crew (P0) and the oxen together, in the editor's order
        g = game(); rows = tc.unit_rows(g, OXEN, 'my_mod_oxen_chariots'); log, warns = {}, []
        s = spec(OXEN, 'my_mod_oxen_chariots', d)
        ch.apply(g, beast_files(), s, rows, {}, MOD, log, warns)
        out = uh.apply(g, beast_files(), s, rows, {}, MOD, log, warns)
        check('oxen build: after the chariot step, as the editor runs it', bool(out) and rows['land_units'][0]['mount'] == hk)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    d = th.folder_with(th.sample_model('camel01'))
    try:
        for src, key in ((CAMEL, 'my_mod_camels'), (PACK, 'my_mod_pack_camels')):
            g = game()
            out, rows, log, warns = run(g, spec(src, key, d))
            hk, base = f'{key}_camel', f'{CV}/{MOD}/{key}_camel'
            vmd = out.get(f'variantmeshes/variantmeshdefinitions/{hk}.variantmeshdefinition', b'').decode()
            m = {r['key']: r for r in rows.get('mounts', [])}
            check(f'camel build ({src.rsplit("_", 2)[-2]}): under camel01/<mod>/<key>_camel; your camel in CA\'s body '
                  'slot (its sound kept, CA\'s coats gone); mount row on camel01_warcamel',
                  f'{base}/{hk}.rigid_model_v2' in out and f'{base}/{hk}.wsmodel' in vmd and 'phar_uga_camel_0' not in vmd
                  and 'audio_entity_type:camel_normal' in vmd and m.get(hk, {}).get('animation') == 'camel01_warcamel'
                  and rows['land_units'][0]['mount'] == hk and any('Camels: your model' in n and 'each man rides one' in n
                                                                   for n in log['notes']), vmd[:400])
        # the rider wears section 7 and the camel its folder
        g = game(); rows = tc.unit_rows(g, CAMEL, 'my_mod_camels'); log, warns = {}, []
        art = tc.own_art(rows, key='my_mod_camels')
        s = spec(CAMEL, 'my_mod_camels', d, art={'folder': 'x', 'mode': 'whole'})
        ch.apply(g, beast_files(), s, rows, art, MOD, log, warns)
        out = uh.apply(g, beast_files(), s, rows, art, MOD, log, warns)
        notes = ' | '.join(log.get('notes', []))
        check('camel riders: the rider wears your model (cavalry\'s code) and the camel its own; notes say camel',
              bool(out) and 'Camel riders: the rider wears your model; the camel stays' in notes
              and 'camel stand-in' in notes and 'Camels: your model' in notes, notes)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_refusals():
    g = game()
    d = th.folder_with(th.sample_model('horse01')) if th.sample_model() else tempfile.mkdtemp(prefix='beast_')
    try:
        if th.sample_model():
            p = problem(g, spec(CAMEL, 'my_mod_camels', d))
            check('refused: a horse model on camels, with what to do', p and 'bound to horse01, but camels move on camel01'
                  in p and 'Add Pharaoh Camel Rig' in p, p)
            i = uh.check_folder(d, 'camel01')
            check('Check folder (camel): the skeleton is checked against camel01', i['expected'] == 'camel01'
                  and any('not to the camel skeleton (camel01)' in w for w in i['warnings']), str(i['warnings']))
            i = uh.check_folder(d, 'nonsense')
            check('Check folder: an unknown skeleton argument means horse01 (as before)', i['expected'] == 'horse01'
                  and not any('skeleton' in w for w in i['warnings']), str(i))
            d2 = th.folder_with(th.sample_model('camel01'))
            p = problem(g, th.spec(folder=d2), files=beast_files())
            p2 = problem(g, spec(OXEN, 'my_mod_oxen_chariots', d2))
            shutil.rmtree(d2, ignore_errors=True)
            check('refused: a camel model on horses (the horse words, unchanged) and on oxen',
                  p and 'but horses move on horse01' in p and 'Add Pharaoh Horse Rig' in p
                  and p2 and 'but oxen move on oxen01' in p2, f'{p} || {p2}')
        g3 = game(); g3.t['variants'].append(tc.var('my_mod_camels_camel'))
        p = problem(g3, spec(CAMEL, 'my_mod_camels', d))
        check('refused: the key is taken (<key>_camel)', p and 'my_mod_camels_camel' in p and 'another key' in p, p)
        empty = tempfile.mkdtemp(prefix='beast_empty_')
        p = problem(g, spec(OXEN, 'my_mod_oxen_chariots', empty))
        shutil.rmtree(empty, ignore_errors=True)
        check('refused: an empty folder, in the ox\'s words', p and p.startswith('your ox: no model'), p)
        p = problem(g, spec(CAMEL, 'my_mod_camels', ''))
        check('refused: no folder given (Mount: my camel folder)', p and 'Mount: my camel folder' in p, p)
        f = beast_files(); del f.d[norm(f'variantmeshes/variantmeshdefinitions/{CAMEL_LOOK}.variantmeshdefinition')]
        p = problem(g, spec(CAMEL, 'my_mod_camels', d), files=f)
        check('refused: CA\'s camel look missing from the packs', p and "CA's camel look" in p, p)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_copy():
    g, f = game(), beast_files()
    for unit, sk, first, n in ((OXEN, 'oxen01', 'phar_sea_oxen_01.rigid_model_v2', 1),
                               (CAMEL, 'camel01', 'phar_uga_camel_01.rigid_model_v2', 1)):
        d = tempfile.mkdtemp(prefix='beast_copy_')
        try:
            r = uh.copy_for_blender(g, f, unit, d)
            man = json.load(open(os.path.join(d, 'parts.json'), encoding='utf-8'))
            names = sorted(os.listdir(d))
            check(f'Copy CA\'s mount ({sk}): its models, textures, {sk}.anim and a parts.json naming the skeleton',
                  f'{sk}.anim' in names and first in names and man['skeleton'] == sk and man['skeleton_file'] == f'{sk}.anim'
                  and r['skeleton'] == f'{sk}.anim' and r['skeleton_name'] == sk and r['builtin_rig'] is True
                  and len(man['models']) == n and f"Add Pharaoh {r['noun'].capitalize()} Rig" in man['note'],
                  str((names, man.get('note'))))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    d = tempfile.mkdtemp(prefix='beast_copy_')
    try:
        r = uh.copy_for_blender(g, f, HORSE, d)
        man = json.load(open(os.path.join(d, 'parts.json'), encoding='utf-8'))
        check('Copy CA\'s mount (horse): as before, horse01.anim, the built-in rig named', man['skeleton'] == 'horse01'
              and r['builtin_rig'] is True and 'Add Pharaoh Horse Rig' in man['note'])
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- riders on camels

SAMPLES = os.environ.get('TW_CA_SAMPLES') or '/home/claude/ca_samples/'
CAMEL_CLIP = 'animations/battle/humanoid01/rider/camel/bow/transitions/hu1s_camel_bow_rider_combat_idle_to_shoot_stand_01.anim'
HORSE_CLIP = 'animations/battle/humanoid01/rider/horse01/spear_and_shield/locomotion/hu1_hr1_sps_rider1_walk_01.anim'
FOOT_CLIP = 'animations/battle/humanoid01/sword_and_shield/agamemnon/locomotion/hu1_agam_walk_01.anim'


def t_rider_words():
    check('rider labels: a camel rider\'s walk is with the camel\'s walk; a horse rider\'s unchanged',
          ur.label(2001, 'hu1s_camel_rider_walk') == "rider walk (with the camel's walk)"
          and ur.label(2001, 'hu1_hr1_sps_rider1_walk_01') == "rider walk (with the horse's walk)")
    # rows shaped like the real camel rider table's (animation_tables.animpack, read 8 Dec): rider slots with
    # hu1s_camel_rider_* clips, rider attacks 2127-2131, and CA's foot spear attacks in 505-509 (not rider slots)
    acts = ([{'slot': s, 'label': '', 'category': '', 'count': 1, 'clips': [c]} for s, c in (
        (1, 'hu1s_camel_rider_stand'), (1996, 'hu1s_camel_rider_stand'), (1998, 'hu1s_camel_rider_combat_idle_01'),
        (2001, 'hu1s_camel_rider_walk'), (2002, 'hu1s_camel_rider_trot'), (2007, 'hu1s_camel_rider_canter'),
        (2008, 'hu1s_camel_rider_gallop'), (2015, 'hu1s_camel_rider_gallop'), (2129, 'hu1s_camel_rider_atk_sps_01'))]
        + [{'slot': s, 'label': 'attack', 'category': 'attack', 'count': 2, 'clips': ['hu1_sps_attack_01']} for s in range(505, 510)])
    clips = [{'file': 'w.anim', 'name': 'walk', 'role': 'walk', 'seat': 'rider'},
             {'file': 'a.anim', 'name': 'stab', 'role': 'attack', 'seat': 'rider'}]
    slots, lines = ur.autofill(acts, clips)
    check('Use my clips on camel riders: walk in 2001/2002, the attack in the rider attack 2129 (not the foot 505-509); '
          'the camel\'s words', sorted(slots) == ['2001', '2002', '2129'] and any('camel walks and trots' in x for x in lines)
          and all("the camel's path" in x for x in lines), str((slots, lines)))
    if not all(os.path.isfile(SAMPLES + p) for p in (CAMEL_CLIP, HORSE_CLIP, FOOT_CLIP)):
        print('[SKIP] camel seat: CA\'s camel rider / horse rider / foot walk samples not on this machine')
        return
    import tw_anim
    read = lambda p: open(SAMPLES + p, 'rb').read()   # noqa: E731
    camel, horse, foot = read(CAMEL_CLIP), read(HORSE_CLIP), read(FOOT_CLIP)
    check('sits(): CA\'s camel rider clip sits (hips 2.15 m up), a foot walk does not', ur.sits(camel) and not ur.sits(foot))
    hips = {}
    for name, ca in (('camel', camel), ('horse', horse)):
        out, rep = ur.seat(foot, ca)
        a = tw_anim.read(out)
        names = [b[0] for b in a['bones']]
        fr = list(tw_anim.frames(a, ur._bind(a['bones'])))
        hips[name] = sum(f[names.index('root')][0][1] for f in fr) / len(fr)
    check('seat: the same clip sits at the camel\'s height on a camel slot (2.1-2.2 m) and the horse\'s on a horse '
          'slot (1.6-1.7 m): no camel-only seating needed', 2.1 <= hips['camel'] <= 2.2 and 1.6 <= hips['horse'] <= 1.7,
          f"camel {hips['camel']:.3f} m, horse {hips['horse']:.3f} m")


def t_real_table():
    import unit_anim
    path = SAMPLES + unit_anim.TABLES
    if not os.path.isfile(path):
        print('[SKIP] real table: animation_tables.animpack not on this machine')
        return

    class Pack:
        def exists(self, p):
            return p == unit_anim.TABLES

        def read(self, p):
            return open(path, 'rb').read()
    t = unit_anim.Tables(Pack())
    e = t.entries
    check('real tables: camel01_warcamel on camel01, ox1_oxen_draught on oxen01, the camel rider table mounted',
          e['camel01_warcamel']['skeleton'] == 'camel01' and e['ox1_oxen_draught']['skeleton'] == 'oxen01'
          and e[CAMEL_TABLE]['mount'] == 'camel01_warcamel' and ur.is_rider_table(t, CAMEL_TABLE))
    acts = {a['slot']: a for a in t.actions(CAMEL_TABLE)}
    check('real tables: the camel rider walk reads "rider walk (with the camel\'s walk)"',
          acts[2001]['label'] == "rider walk (with the camel's walk)" and acts[2001]['category'] == 'walk', str(acts.get(2001)))
    slots, lines = unit_anim.autofill(t, CAMEL_TABLE, [{'file': 's.anim', 'name': 'stand', 'role': 'stand'},
                                                       {'file': 'g.anim', 'name': 'gallop', 'role': 'run'},
                                                       {'file': 'a.anim', 'name': 'stab', 'role': 'attack'}])
    check('real tables: Use my clips fills the camel rider stand, run and rider attack slots (not the foot 505)',
          {'1', '1996', '1998', '2007', '2008', '2127', '2131'} <= set(slots) and '505' not in slots
          and all("the camel's path" in x for x in lines), str((sorted(slots), lines)))


# ---------------------------------------------------------------- CA's real oxen and camel files (skipped without them)

REAL2 = os.environ.get('TW_CA_REAL2') or '/home/claude/ca_real2'
RIG_DIR = os.path.join(HERE, '..', 'blender_addon', 'tw_unit_bridge', 'profiles', 'skeletons')


class RealFiles:
    """CA's files under REAL2 by game path, case ignored (CA's definitions write VariantMeshes/_VariantModels)."""
    def __init__(self, root):
        self.idx = {}
        for d, _s, fs in os.walk(root):
            for f in fs:
                full = os.path.join(d, f)
                self.idx[norm(os.path.relpath(full, root).replace(os.sep, '/'))] = full

    def exists(self, p):
        return norm(p) in self.idx

    def read(self, p):
        return open(self.idx[norm(p)], 'rb').read()

    def is_encrypted(self, p):
        return False


def t_real_files():
    if not os.path.isfile(os.path.join(REAL2, 'animations/skeletons/oxen01.anim')):
        print(f'[SKIP] real files: CA\'s mount samples not in {REAL2}')
        return
    import tw_anim
    rf = RealFiles(REAL2)
    for sk, n in (('oxen01', 110), ('camel01', 53)):
        a = tw_anim.read(rf.read(f'animations/skeletons/{sk}.anim'))
        names = [b[0] for b in a['bones']]
        inv = (len(rf.read(f'animations/skeletons/{sk}.bone_inv_trans_mats')) - 8) // 48
        rig = json.load(open(os.path.join(RIG_DIR, f'{sk}_rig.json'), encoding='utf-8'))
        rig_names = [b['name'] for b in rig['bones']]
        rig_par = [rig_names.index(b['parent']) if b['parent'] else -1 for b in rig['bones']]
        check(f'real {sk}: {n} bones (file and inverse matrices); the add-on\'s built-in rig has the same names, '
              'order and parents', a['skeleton'] == sk and len(names) == n == inv and rig_names == names
              and rig_par == [b[1] for b in a['bones']], f'{len(names)} / {inv} / {len(rig_names)}')
    for look, sk, models in ((OX_LOOK, 'oxen01', 3), (CAMEL_LOOK, 'camel01', 3)):
        vmd = f'variantmeshes/variantmeshdefinitions/{look}.variantmeshdefinition'
        text, notes = uh.make_definition(rf.read(vmd), f'x/{look}_mine.wsmodel', words := uh.words(sk)[0])
        import xml.etree.ElementTree as ET
        root = ET.fromstring(text)
        got = {sl.get('name'): [m.get('model') for m in sl.findall('VARIANT_MESH')] for sl in root.findall('SLOT')}
        check(f'real look {look}: your {words} alone in CA\'s body slot, CA\'s other slots kept empty, its sound kept',
              got.get('body') == [f'x/{look}_mine.wsmodel'] and all(not v for k, v in got.items() if k != 'body')
              and f'{words}_normal' in text.replace('oxen_normal', 'ox_normal'), str(got))
    # CA's own models stand in for the user's: they pass Check folder for their animal, and build on the fake units
    for sk, src, key, rel in (('oxen01', OXEN, 'my_mod_oxen_chariots', 'variantmeshes/_variantmodels/oxen01/phar_sea_oxen_01.rigid_model_v2'),
                              ('camel01', CAMEL, 'my_mod_camels', 'variantmeshes/_variantmodels/camel01/phar_uga_camel/phar_uga_camel_01.rigid_model_v2')):
        d = tempfile.mkdtemp(prefix='beast_real_')
        try:
            open(os.path.join(d, 'my_beast.rigid_model_v2'), 'wb').write(rf.read(rel))
            for s_, _ in ua.TEXTURES:
                open(os.path.join(d, f'my_beast_{s_}.dds'), 'wb').write(b'DDS ' + s_.encode())
            i = uh.check_folder(d, sk)
            info = ua.rmv2_info(rf.read(rel))
            check(f'real {sk} model: skeleton {sk}, 4 LODs, no warning in Check folder ({"/".join(str(t) for t in info["tris"])} '
                  'triangles)', i['skeleton'] == sk and i['lods'] == 4 and not i['warnings'], str(i))
            f = beast_files()
            f.d.update({norm(f'variantmeshes/variantmeshdefinitions/{lk}.variantmeshdefinition'):
                        rf.read(f'variantmeshes/variantmeshdefinitions/{lk}.variantmeshdefinition') for lk in (OX_LOOK, CAMEL_LOOK)})
            for k in list(rf.idx):   # CA's real models, wsmodels and materials beside the fakes
                if k.startswith(('variantmeshes/_variantmodels/oxen01/', 'variantmeshes/_variantmodels/camel01/')):
                    f.d[k] = open(rf.idx[k], 'rb').read()
            out, rows, log, warns = run(game(), spec(src, key, d), files=f)
            hk = f'{key}{uh.words(sk)[2]}'
            check(f'real {sk}: a build on CA\'s own look file and model', rows['land_units'][0]['mount'] == hk
                  and any(p.startswith(f'variantmeshes/_variantmodels/{sk}/{MOD}/{hk}/') for p in out) and not warns,
                  str(warns or log.get('notes')))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    # camel rider clips (the full set): every seated one sits, at the camel's height
    seated = [p for p in rf.idx if p.startswith('animations/battle/humanoid01/rider/camel/') and p.endswith('.anim')
              and '/hu1s_camel_rider_' in p and ('walk.anim' in p or 'gallop.anim' in p or 'stand.anim' in p)]
    ok = [ur.sits(rf.read(p)) for p in seated]
    check(f'real camel rider walk/gallop/stand clips sit (hips 2.0-2.3 m up): {sum(ok)} of {len(seated)}',
          seated and all(ok), str(seated))


if __name__ == '__main__':
    for t in (t_page, t_slots, t_build, t_refusals, t_copy, t_rider_words, t_real_table, t_real_files):
        t()
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
