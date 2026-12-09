"""Self-test of armoury.py: CA's weapons, shields, helmets and worn parts as a library for a unit's look.

Written 8 Dec 2026 by a separate AI (Claude, builder "armoury"), not by this toolkit's author. Design:
docs/designs/armoury.md. Real-file checks run on what is here and are skipped without it (nothing of CA's is shipped):
  - the pack index of the user's game (every file's path; TW_PACK_INDEX or phar_scan/out/pack_index.json.gz),
  - CA's variant mesh definitions read from the user's game (TW_CA_REAL2 or /home/claude/ca_real2),
  - CA's Royal Khopesh Guards files (TW_CA_EXTRACTED or phar_scan/out/extracted),
  - a Python with Blender's bpy module for the pictures (TW_BPY_PYTHON or /home/claude/venv53/bin/python),
  - every look definition of the game, its database tables and sample parts with their textures (TW_CA_REAL3 or
    /home/claude/ca_real3: variantmeshes/variantmeshdefinitions/, db/<table>_tables/, variantmeshes/_variantmodels/)
    with RPFM's schema (TW_SCHEMA): the whole game's index, CA's own units' parts, "fits", a real build, pictures.
The rest uses made-up definitions with CA's slot and attach-point layout.

    py test_armoury.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import glob
import gzip
import json
import os
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import armoury as arm   # noqa: E402
import unit_art as ua   # noqa: E402
import unit_creator as uc   # noqa: E402
import unit_look as ulook   # noqa: E402
from assets import norm   # noqa: E402

RESULTS = []
USER_OUT = '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/out'
PACK_INDEX = os.environ.get('TW_PACK_INDEX') or next(
    (p for p in (os.path.join(HERE, 'out', 'pack_index.json.gz'), os.path.join(USER_OUT, 'pack_index.json.gz'))
     if os.path.isfile(p)), '')
REAL2 = os.environ.get('TW_CA_REAL2') or '/home/claude/ca_real2'
EXTRACTED = os.environ.get('TW_CA_EXTRACTED') or next(
    (p for p in (os.path.join(HERE, 'out', 'extracted'), os.path.join(USER_OUT, 'extracted')) if os.path.isdir(p)), '')
BPY = os.environ.get('TW_BPY_PYTHON') or '/home/claude/venv53/bin/python'
REAL3 = os.environ.get('TW_CA_REAL3') or '/home/claude/ca_real3'
SCHEMA = os.environ.get('TW_SCHEMA') or next(
    (p for p in (os.path.join(HERE, 'schema_ph_dyn.ron'),
                 '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/schema_ph_dyn.ron') if os.path.isfile(p)), '')
KHOPESH = 'variantmeshes/_variantmodels/humanoid01s/weapons/phar_elit_pha_royal_khopesh_guards_sword/' \
          'phar_elit_pha_royal_khopesh_guards_sword_01.wsmodel'
GUARDS_VMD = 'variantmeshes/variantmeshdefinitions/phar_main_pharaoh_elite_royal_khopesh_guards.variantmeshdefinition'
SWS = 'hu1_basic_sword_and_shield'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


def skip(name, why):
    print(f'[SKIP] {name}: {why}')


# ---------------------------------------------------------------- fakes

class Files:
    """The game's files: `listed` paths (as the pack index lists them) and `blobs` / local roots that can be read."""

    def __init__(self, listed=(), blobs=None, roots=()):
        self.blobs = {norm(k): v for k, v in (blobs or {}).items()}
        self.roots = list(roots)
        self.listed = sorted({norm(p) for p in listed} | set(self.blobs))

    def _local(self, p):
        p = norm(p)
        for r in self.roots:
            hits = glob.glob(os.path.join(r, p))
            if hits:
                return hits[0]
        return None

    def exists(self, p):
        return norm(p) in self.blobs or self._local(p) is not None

    def read(self, p):
        p = norm(p)
        if p in self.blobs:
            return self.blobs[p]
        return open(self._local(p), 'rb').read()

    def glob_prefix(self, prefix):
        return [k for k in self.listed if k.startswith(prefix.lower())]


class G:
    def __init__(self, tables):
        self.tables = tables

    def table(self, t):
        return {'rows': self.tables.get(t, [])}

    def keys_of(self, t, c):
        return {r.get(c) for r in self.tables.get(t, [])}


class Cat:
    """unit_look.Catalogue's shape: the copied unit and the units whose parts are known."""

    def __init__(self, units):
        self._u = units

    def units(self):
        return self._u

    def unit(self, key):
        return self._u[key]

    def standins(self):
        return []


def vmd(*slots):
    """A made-up definition: slots = (name, attach, [model paths] or [(model, metas)])."""
    root = ET.Element('VARIANT_MESH')
    for name, attach, models in slots:
        s = ET.SubElement(root, 'SLOT', {'name': name, **({'attach_point': attach} if attach else {})})
        for m in models:
            m, metas = (m, []) if isinstance(m, str) else m
            vm = ET.SubElement(s, 'VARIANT_MESH', {'model': m})
            for t in metas:
                ET.SubElement(vm, 'META_DATA').text = t
    return ('<?xml version="1.0" ?>' + ET.tostring(root, encoding='unicode')).encode()


P = 'variantmeshes/_variantmodels/'
SPEAR = P + 'humanoid01s/weapons/phar_gen_egy_spear/phar_gen_egy_spear_01.wsmodel'
SPEAR2H = P + 'man/weapons/troy_spear/troy_spear_twohanded_02.rigid_model_v2'
SWORD = P + 'humanoid01s/weapons/phar_gen_hit_generic_sword_01/phar_gen_hit_generic_sword_01.wsmodel'
BOW = P + 'humanoid01s/weapons/phar_gen_egy_bow/phar_gen_egy_bow.wsmodel'
ARROW = P + 'man/weapons/troy_ach_bow/troy_ach_arrow.rigid_model_v2'
SHIELD = P + 'humanoid01s/shield/phar_hit_gen_shield_01/phar_hit_gen_shield_01.wsmodel'
HELMET = P + 'humanoid01s/helmets/phar_hit_gen_helmet_01/phar_hit_gen_helmet_01.wsmodel'
UNUSED = P + 'humanoid01s/weapons/phar_gen_egy_axe_unused/phar_gen_egy_axe_unused.wsmodel'
LORD = P + 'humanoid01s2/phar_egy_ram_ramesses/phar_egy_ram_ramesses_helmet.wsmodel'
SKIN = P + 'man/skin/phar_egy_gen_generic_body_01/phar_egy_gen_generic_body_decal_01.wsmodel'
BODY = SKIN
VDIR = 'variantmeshes/variantmeshdefinitions/'


def fake_world():
    defs = {
        VDIR + 'sws_unit.variantmeshdefinition': vmd(
            ('weapon_1', 'be_prop_0', []), ('weapon_2', 'be_prop_1', [(SWORD, ['audio_melee_weapon_type:sword'])]),
            ('shield', 'be_prop_2', [(SHIELD, ['audio_shield_type:metal'])]),
            ('Body', '', [BODY]), ('Helm', '', [HELMET]), ('quiver', '', [])),
        VDIR + 'spear_unit.variantmeshdefinition': vmd(
            ('weapon_2', 'be_prop_1', [(SPEAR, ['audio_melee_weapon_type:spear_'])]), ('Body', '', [BODY])),
        VDIR + 'pike_unit.variantmeshdefinition': vmd(
            ('weapon_1', 'be_prop_0', [(SPEAR2H, ['audio_melee_weapon_type:spear_'])]), ('helmet', '', [HELMET])),
        VDIR + 'bow_unit.variantmeshdefinition': vmd(
            ('weapon_3', 'be_prop_3', [BOW]), ('weapon_4', 'be_prop_4', [ARROW]), ('body', '', [BODY])),
    }
    listed = list(defs) + [SPEAR, SPEAR2H, SWORD, BOW, ARROW, SHIELD, HELMET, UNUSED, LORD, SKIN,
                           SPEAR.replace('.wsmodel', '.rigid_model_v2')]
    files = Files(listed, defs)
    cat = Cat({
        'sws': {'key': 'sws', 'name': 'Sword Men', 'anim': SWS, 'vmd': VDIR + 'sws_unit.variantmeshdefinition',
                'standin': '', 'slots': {}},
        'spear': {'key': 'spear', 'name': 'Spear Men', 'anim': 'hu1_basic_spear_and_shield',
                  'vmd': VDIR + 'spear_unit.variantmeshdefinition', 'standin': '', 'slots': {}},
    })
    return files, cat


# ---------------------------------------------------------------- the index

def t_classify():
    c = arm.classify
    k = lambda p: (c(p) or {}).get('kind')
    check('kinds from CA\'s names', k(KHOPESH) == 'khopesh' and k(SPEAR) == 'spear' and k(ARROW) == 'arrow'
          and k(BOW) == 'bow' and k(SHIELD) == 'shield' and k(HELMET) == 'helmet'
          and k(P + 'humanoid01s/armour/phar_gen_egy_bracelet/phar_gen_egy_bracelet_01.wsmodel') == 'bracelet'
          and k(P + 'man/hair/troy_gen_beard_01/troy_gen_beard_01.wsmodel') == 'beard'
          and k(P + 'humanoid01s/leg/phar_elit_pha_generic_leg_01/phar_elit_pha_generic_leg_01.wsmodel') == 'legs',
          ', '.join(f'{k(x)}' for x in (KHOPESH, SPEAR, ARROW, BOW, SHIELD, HELMET)))
    check('two-handed from the name, skeletons from the folder',
          c(SPEAR2H)['two_handed'] and not c(SPEAR)['two_handed'] and c(SPEAR2H)['skeleton'] == 'humanoid01'
          and c(SPEAR)['skeleton'] == 'humanoid01s')
    check('lords\' own parts (humanoid01s2) and bodies are not in the library', c(LORD) is None and c(SKIN) is None)
    check('cultures from CA\'s name tokens', c(SWORD)['culture'] == 'Hittite' and c(SPEAR)['culture'] == 'Egyptian'
          and c(KHOPESH)['culture'] == 'Egyptian' and c(ARROW)['culture'] == 'Achaean',
          f"{c(SWORD)['culture']}, {c(SPEAR)['culture']}, {c(ARROW)['culture']}")
    lst = arm.listing([SPEAR, SPEAR.replace('.wsmodel', '.rigid_model_v2'), SPEAR2H])
    check('a .wsmodel and its .rigid_model_v2 are one part; a bare model counts', sorted(lst) == sorted([SPEAR, SPEAR2H]))


def t_index_fakes():
    files, cat = fake_world()
    lib = arm.Library(files, cat)
    idx = lib.index()['parts']
    check('CA\'s attach points read from its definitions',
          idx[SPEAR2H]['attach'] == ['be_prop_0'] and idx[BOW]['attach'] == ['be_prop_3']
          and idx[ARROW]['attach'] == ['be_prop_4'] and idx[SHIELD]['attach'] == ['be_prop_2'],
          str({k.rsplit('/', 1)[-1]: v['attach'] for k, v in idx.items() if v['attach']}))
    check('worn parts: CA\'s slot names', sorted(idx[HELMET]['slots']) == ['helm', 'helmet'])
    check('units and their animation sets', idx[SWORD]['units'] == ['sws'] and idx[SWORD]['anims'] == [SWS]
          and idx[SPEAR]['anims'] == ['hu1_basic_spear_and_shield'])
    check('CA\'s VARIANT_MESH kept as written', 'audio_melee_weapon_type:spear_' in idx[SPEAR]['example']['xml'])
    o = arm.offer(lib, 'weapon_2', 'be_prop_1', SWS)
    got = {x['path']: x['fit'] for x in o['parts']}
    check('weapon_2 of a sword unit: one-handed weapons only, the sword fits, the spear is another style',
          got.get(SWORD) == 'fits' and got.get(SPEAR) == 'other style' and SPEAR2H not in got and BOW not in got
          and SHIELD not in got and got.get(UNUSED) == 'unused' and o['parts'][0]['path'] == SWORD, str(got))
    o1 = {x['path'] for x in arm.offer(lib, 'weapon_1', 'be_prop_0', SWS)['parts']}
    check('weapon_1 (both hands): the two-handed spear', o1 == {SPEAR2H}, str(o1))
    oh = {x['path']: x['fit'] for x in arm.offer(lib, 'Helm', '', SWS)['parts']}
    check('Helm takes helmets, not weapons', oh == {HELMET: 'fits'}, str(oh))
    oq = [x['path'] for x in arm.offer(lib, 'weapon_2', 'be_prop_1', SWS, q='hit sword')['parts']]
    check('search by name and culture words', oq == [SWORD], str(oq))
    ok = [x['path'] for x in arm.offer(lib, 'weapon_2', 'be_prop_1', SWS, kind='spear')['parts']]
    check('kind filter', ok == [SPEAR], str(ok))
    s = arm.summary(lib)
    check('summary counts', s['parts'] == 8 and s['kind'].get('spear') == 2 and s['worn_by_units'] == 4, str(s))


def unit_rows(key):
    return {'unit_variants': [{'unit': key, 'variant': 'x'}]}


def look_build(files, cat, u, art_files=None):
    g = G({'variants': [{'variant_name': 'v_sws', 'variant_filename': 'sws_unit', 'low_poly_filename': ''}],
           'unit_variants': [{'unit': 'sws', 'variant': 'v_sws'}]})
    rows = unit_rows(u['key'])
    if art_files:
        rows['variants'] = [{'variant_name': u['key'], 'variant_filename': u['key']}]
    log = {}
    out = ulook.build(g, files, cat, u, rows, dict(art_files or {}), log)
    return out, rows, log


def slot_of(xml, name):
    root = ET.fromstring(xml.decode())
    return next((s for s in root.findall('SLOT') if s.get('name', '').lower() == name.lower()), None)


def t_build_fakes():
    files, cat = fake_world()
    u = {'key': 'my_unit', 'clone_from': 'sws', 'look': {'slots': {'weapon_2': {'library': [SWORD, SPEAR]},
                                                                    'helm': {'library': [HELMET]}}}}
    out, rows, log = look_build(files, cat, u)
    own = VDIR + 'my_unit.variantmeshdefinition'
    s = slot_of(out[own], 'weapon_2')
    models = [vm.get('model') for vm in s.findall('VARIANT_MESH')]
    metas = [m.text for vm in s.findall('VARIANT_MESH') for m in vm.findall('META_DATA')]
    check('library parts become the slot\'s alternatives, as CA wrote them',
          models == [SWORD, SPEAR] and metas == ['audio_melee_weapon_type:sword', 'audio_melee_weapon_type:spear_']
          and s.get('attach_point') == 'be_prop_1', f'{models} {metas}')
    check('the spear of another fighting style is a warning', any('Spear' in w or 'spear' in w for w in log.get('look_warnings', []))
          and len(log['look_warnings']) == 1, str(log.get('look_warnings')))
    check('the build note names them', any('2 CA part(s) from the library' in n for n in log['notes']), str(log['notes']))
    check('the unit points at its own definition', rows['unit_variants'][0]['variant'] == 'my_unit')
    # a two-handed spear in the right hand: refused
    u2 = {'key': 'my_unit', 'clone_from': 'sws', 'look': {'slots': {'weapon_2': {'library': [SPEAR2H]}}}}
    try:
        look_build(files, cat, u2)
        check('a two-handed spear in the right-hand slot is refused', False)
    except uc.Problem as e:
        check('a two-handed spear in the right-hand slot is refused', 'both hands' in str(e), str(e))
    # a slot the copied unit does not have: made with CA's attach point
    u3 = {'key': 'my_unit', 'clone_from': 'sws', 'look': {'slots': {'weapon_3': {'library': [BOW]},
                                                                     'weapon_4': {'library': [ARROW]}}}}
    out3, _, log3 = look_build(files, cat, u3)
    s3, s4 = slot_of(out3[own], 'weapon_3'), slot_of(out3[own], 'weapon_4')
    check('a bow and arrows on a unit without those slots: slots made on CA\'s attach points',
          s3 is not None and s3.get('attach_point') == 'be_prop_3' and s4.get('attach_point') == 'be_prop_4'
          and s4.find('VARIANT_MESH').get('model') == ARROW, str(log3.get('look_warnings')))
    # an unknown path, too many parts, an empty pick
    for name, slots, word in (('an unknown part is refused', {'weapon_2': {'library': [P + 'man/weapons/x/y.wsmodel']}}, 'no part'),
                              ('more than 6 alternatives are refused', {'weapon_2': {'library': [SWORD] * 7}}, 'at most 6'),
                              ('an empty pick is refused', {'weapon_2': {'library': []}}, 'no CA part')):
        try:
            look_build(files, cat, {'key': 'my_unit', 'clone_from': 'sws', 'look': {'slots': slots}})
            check(name, False)
        except uc.Problem as e:
            check(name, word in str(e), str(e))
    # a CA helmet over a whole model of your own
    wsm = 'variantmeshes/_variantmodels/humanoid01s/mymod/my_unit/my_unit.wsmodel'
    text, _ = ua.make_definition(files.read(VDIR + 'sws_unit.variantmeshdefinition'), wsm, 'whole')
    art = {own: text.encode()}
    uw = {'key': 'my_unit', 'clone_from': 'sws', 'art': {'mode': 'whole', 'folder': 'x'},
          'look': {'slots': {'helm': {'library': [HELMET]}}}}
    outw, _, logw = look_build(files, cat, uw, art)
    hs, bs = slot_of(outw[own], 'Helm'), slot_of(outw[own], 'Body')
    check('a CA helmet over your whole model; Body stays yours',
          [x.get('model') for x in hs.findall('VARIANT_MESH')] == [HELMET]
          and [x.get('model') for x in bs.findall('VARIANT_MESH')] == [wsm], str(logw.get('notes')))
    for name, slots in (('your whole model\'s Body cannot take a library part', {'body': {'library': [HELMET]}}),
                        ('"like another unit" still cannot fill your model\'s Helm', {'helm': {'from': 'sws'}})):
        try:
            look_build(files, cat, dict(uw, look={'slots': slots}), art)
            check(name, False)
        except uc.Problem as e:
            check(name, 'holds your own model' in str(e) or 'does not go' in str(e), str(e))
    # parts mode: armour-only keeps its rule
    check('armour-only and parts modes keep section 8\'s rule',
          not arm.may_fill({'art': {'mode': 'armour'}}, 'armor', {'library': [HELMET]})
          and not arm.may_fill({'art': {'mode': 'parts'}}, 'helm', {'library': [HELMET]}))


def t_copy_fakes():
    """Copy for Blender over a made-up part: model, textures by kind, parts.json."""
    import rmv2
    d = tempfile.mkdtemp(prefix='armoury_copy_')
    try:
        if not EXTRACTED:
            skip('copy for Blender', 'no CA files to copy'); return
        files = Files([KHOPESH], roots=[EXTRACTED])
        lib = arm.Library(files)
        dirs, notes = arm.copy_for_blender(files, lib, [KHOPESH], d)
        m = json.load(open(os.path.join(dirs[0], 'parts.json'), encoding='utf-8'))
        model = m['models'][0]
        ok = os.path.isfile(os.path.join(dirs[0], model['file'])) and \
            os.path.isfile(os.path.join(dirs[0], model['textures'][0]['diffuse']))
        rmv2.read(open(os.path.join(dirs[0], model['file']), 'rb').read())
        check('Copy for Blender: CA\'s khopesh, its diffuse and a parts.json the add-on reads',
              ok and model['attach'] == 'be_prop_1' and model['slot'] == 'weapon_2' and m['part']['kind'] == 'khopesh'
              and m['skeleton'] == 'humanoid01s', json.dumps(model))
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- real files

def _pack_paths():
    with gzip.open(PACK_INDEX, 'rt', encoding='utf-8') as fh:
        return list(json.load(fh)['where'])


def t_real_index():
    if not PACK_INDEX:
        skip('real pack index', 'no pack_index.json.gz'); return
    paths = _pack_paths()
    lib = arm.Library(Files(paths))
    lib._idx = {'parts': arm.listing(paths)}
    s = arm.summary(lib)
    k = s['kind']
    check('the real pack index: soldier parts by kind', s['parts'] > 1500 and k.get('shield', 0) > 250
          and k.get('helmet', 0) > 400 and k.get('spear', 0) > 15 and k.get('bow', 0) > 10 and k.get('khopesh', 0) >= 3
          and k.get('axe', 0) > 10 and k.get('other weapon', 0) < 15,
          f"{s['parts']} parts; " + ', '.join(f'{a} {b}' for a, b in sorted(k.items(), key=lambda x: -x[1])))
    check('the real pack index: skeletons and cultures', set(s['skeleton']) == {'humanoid01', 'humanoid01s'}
          and s['culture'].get('Egyptian', 0) > 100 and s['culture'].get('Hittite', 0) > 50,
          str(s['skeleton']) + ' ' + ', '.join(f'{a} {b}' for a, b in sorted(s['culture'].items(), key=lambda x: -x[1])[:10]))
    other = sorted(e['name'] for e in lib.index()['parts'].values() if e['kind'] == 'other weapon')
    print('       weapons of no known kind:', ', '.join(other))


def t_real_definitions():
    vmds = sorted(glob.glob(os.path.join(REAL2, 'variantmeshes', 'variantmeshdefinitions', '*.variantmeshdefinition')))
    if not (PACK_INDEX and vmds):
        skip('CA\'s real definitions', 'no pack index or no definitions in ' + REAL2); return
    paths = _pack_paths()
    roots = [REAL2] + ([EXTRACTED] if EXTRACTED else [])
    listed = [p for p in paths if not p.startswith('variantmeshes/variantmeshdefinitions/')] + \
        ['variantmeshes/variantmeshdefinitions/' + os.path.basename(v).lower() for v in vmds] + ([GUARDS_VMD] if EXTRACTED else [])
    files = Files(listed, roots=roots)
    cat = Cat({'guards': {'key': 'guards', 'name': 'Royal Khopesh Guards', 'anim': SWS, 'vmd': GUARDS_VMD}}) if EXTRACTED else None
    lib = arm.Library(files, cat)
    idx = lib.index()
    used = [e for e in idx['parts'].values() if e['attach'] or e['slots']]
    held = [e for e in used if e['held']]
    bad = [(e['name'], e['attach']) for e in held if e['kind'] == 'shield' and e['attach'] != ['be_prop_2']]
    two = [(e['name'], e['attach']) for e in held if e['two_handed'] and 'be_prop_0' not in e['attach']]
    bows = sorted({a for e in held if e['kind'] == 'bow' for a in e['attach']})
    arrows = sorted({a for e in held if e['kind'] == 'arrow' for a in e['attach']})
    check(f"{idx['definitions']} real definitions: shields on be_prop_2, two-handed weapons on be_prop_0",
          len(used) > 100 and held and not bad and not two, f'{len(used)} parts used, {len(held)} held; {bad[:3]} {two[:3]}')
    check('real definitions: bows and arrows on the back props (be_prop_3 / be_prop_4)',
          bows and set(bows) <= {'be_prop_3', 'be_prop_4', 'be_prop_5'} and arrows, f'bows {bows}, arrows {arrows}')
    worn = [e for e in used if not e['held']]
    groups = {}
    for e in worn:
        for g in arm.part_groups(e):
            groups[g] = groups.get(g, 0) + 1
    check('real definitions: worn parts by slot group', groups.get('head', 0) > 50 and groups.get('armour', 0) > 20
          and groups.get('legs', 0) > 10, str(groups))
    if EXTRACTED:
        k = idx['parts'].get(KHOPESH) or {}
        o = arm.offer(lib, 'weapon_2', 'be_prop_1', SWS, q='khopesh')
        fits = [x['name'] for x in o['parts'] if x['fit'] == 'fits']
        check('the Royal Khopesh Guards\' khopesh: CA\'s sword meta, worn by the unit, fits a sword-and-shield unit',
              'audio_melee_weapon_type:sword' in (k.get('example') or {}).get('xml', '') and k.get('units') == ['guards']
              and any('khopesh guards sword 01' in n for n in fits), f"{fits[:4]}; {o['kinds']}")
        offered = arm.offer(lib, 'weapon_2', 'be_prop_1', SWS)['parts']
        check('nothing two-handed or on the back is offered for the right hand',
              not [x for x in offered if x['two_handed'] or x['kind'] in ('shield', 'arrow', 'helmet')],
              f"{len(offered)} offered: " + ', '.join(sorted({x['kind'] for x in offered})))


def t_real_thumbs():
    if not (EXTRACTED and os.path.isfile(BPY)):
        skip('pictures', 'no CA files or no Python with bpy'); return
    hair = 'variantmeshes/_variantmodels/humanoid01s/hair/phar_elit_pha_gen_generic_hair_01/phar_elit_pha_gen_generic_hair_01.rigid_model_v2'
    shield = 'variantmeshes/_variantmodels/humanoid01s/shield/phar_elit_pha_generic_shield_01/phar_elit_pha_generic_shield_01.rigid_model_v2'
    files = Files([KHOPESH, hair, shield], roots=[EXTRACTED])
    lib = arm.Library(files)
    job, blobs = arm.thumb_job(files, lib, [KHOPESH, hair, shield])
    d = tempfile.mkdtemp(prefix='armoury_thumbs_')
    try:
        env_ok = True
        try:
            done = arm.render_thumbs(job, blobs, BPY, os.path.join(d, 'thumbs'), os.path.join(d, 'jobs'), python=True)
        except uc.Problem as e:
            env_ok, done = False, []
            check('pictures rendered in Blender', False, str(e))
        if env_ok:
            import struct
            sizes, cover = [], []
            for i in done:
                b = open(os.path.join(d, 'thumbs', i + '.png'), 'rb').read()
                sizes.append(struct.unpack('>II', b[16:24]))
            check('pictures rendered in Blender (khopesh, hair, shield), 128x128',
                  len(done) == 3 and all(s == (128, 128) for s in sizes), f'{done} {sizes}')
            keep = os.environ.get('TW_ARMOURY_KEEP')
            if keep:
                os.makedirs(keep, exist_ok=True)
                for i in done:
                    shutil.copy(os.path.join(d, 'thumbs', i + '.png'), keep)
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- the whole game (TW_CA_REAL3)

class Loose:
    """packindex.GameFiles-like over a folder of files extracted from the game, plus the pack index's paths."""

    def __init__(self, root, listed=()):
        self.where = {}
        for dp, _dirs, names in os.walk(root):
            for n in names:
                rel = os.path.relpath(os.path.join(dp, n), root).replace('\\', '/').lower()
                self.where[rel] = ('loose', (os.path.join(dp, n),))
        self.listed = sorted(set(listed) | set(self.where))

    def exists(self, p):
        return norm(p) in self.where

    def read(self, p):
        return open(self.where[norm(p)][1][0], 'rb').read()

    def is_encrypted(self, p):
        return False

    def glob_prefix(self, prefix):
        return [k for k in self.listed if k.startswith(prefix.lower())]


def real3_world():
    import pickle
    import time
    import ron
    cache = os.path.join(tempfile.gettempdir(), 'test_armoury_schema.pkl')
    if os.path.isfile(cache) and os.path.getmtime(cache) > os.path.getmtime(SCHEMA):
        defs = pickle.load(open(cache, 'rb'))['definitions']
    else:
        sch = ron.load(SCHEMA)
        pickle.dump(sch, open(cache, 'wb'))
        defs = sch['definitions']
    listed = [p for p in _pack_paths() if not p.startswith('variantmeshes/variantmeshdefinitions/')] if PACK_INDEX else []
    files = Loose(REAL3, listed)
    g = uc.GameDB(files, defs)
    cat = ulook.Catalogue(files, g, lambda k, fb: fb)
    t0 = time.time()
    lib = arm.Library(files, cat)
    idx = lib.index()
    return files, g, cat, lib, idx, time.time() - t0


SAMPLES = ['humanoid01s/weapons/phar_gen_egy_generic_bow_01/phar_gen_egy_generic_bow_01.wsmodel',
           'man/weapons/troy_spear/troy_spear_onehanded_02.rigid_model_v2',
           'man/weapons/troy_spear/troy_spear_twohanded_03.rigid_model_v2',
           'humanoid01s/helmets/phar_egy_gen_crown_deshret/phar_egy_gen_crown_deshret.wsmodel',
           'humanoid01s/shield/phar_fac_irsu_maryanna_of_the_king_shield_01/phar_fac_irsu_maryanna_of_the_king_shield_01.wsmodel',
           'humanoid01s/armour/phar_sea_gen_armour_medium_bronze_01/phar_sea_gen_armour_medium_bronze_01.wsmodel']


def t_real3():
    if not (os.path.isdir(os.path.join(REAL3, 'variantmeshes', 'variantmeshdefinitions')) and SCHEMA and PACK_INDEX):
        skip('the whole game (TW_CA_REAL3)', f'no definitions in {REAL3}, no schema or no pack index'); return
    import collections
    files, g, cat, lib, idx, secs = real3_world()
    P, styles = idx['parts'], idx['styles']
    used = [e for e in P.values() if e.get('uses')]
    units = cat.units()
    check(f"the whole game: {idx['definitions']} definitions, {len(units)} foot units, index in {secs:.1f} s",
          idx['definitions'] > 4000 and len(units) > 400 and len(P) > 2000 and len(used) > 1600 and secs < 60,
          f"{len(P)} parts, {len(used)} used by CA's definitions, {sum(1 for e in P.values() if e['units'])} worn by foot units")
    held = [e for e in used if e['held']]
    wrong = [(e['name'], e['attach']) for e in held if
             (e['kind'] == 'shield' and e['attach'] != ['be_prop_2']) or (e['two_handed'] and 'be_prop_0' not in e['attach'])
             or (e['kind'] == 'bow' and e['attach'] != ['be_prop_3']) or (e['kind'] == 'arrow' and e['attach'] != ['be_prop_4'])
             or (e['kind'] == 'javelin' and e['attach'] != ['be_prop_5'])]
    check('every CA shield on be_prop_2, two-handed weapons on be_prop_0, bows 3, arrows 4, javelins 5 (the back)',
          not wrong and len(held) > 400, f'{len(held)} held parts; {wrong[:5]}')
    check('no worn part on a prop bone, no held part without one', not [e for e in used if bool(e['held']) != bool(e['attach'])])
    # every soldier part a definition names is in the library (CA's bare-model references included)
    missing = collections.Counter()
    for v in files.glob_prefix('variantmeshes/variantmeshdefinitions/'):
        for _s, _a, vm in arm.read_definition(files, v):
            m = norm(vm.get('model'))
            b = m.split('/')
            if m.startswith(arm.ROOT) and len(b) > 4 and b[2] in ('man', 'humanoid01s') and b[3] in arm.FOLDERS \
                    and m not in P:
                missing[m] += 1
    check('every soldier part CA\'s definitions name is in the library', not missing, str(missing.most_common(5)))
    marked = [e['name'] for e in P.values() if arm.NOT_PARTS.search(e['path'])]
    check('no skinned bow, ghost copy, cinematic or placeholder in the library', not marked, str(marked[:5]))
    # CA's own units: each part they wear or hold is offered in its own slot as "fits"
    n, bad = 0, collections.Counter()
    for u in units.values():
        for s, a, vm in arm.read_definition(files, u['vmd']):
            e = P.get(norm(vm.get('model')))
            if e is None:
                continue
            n += 1
            f = arm.fit(e, s, a, u['anim'], styles)
            if f != 'fits':
                bad[(s, a, e['kind'], f)] += 1
    check(f'all {n} parts of CA\'s {len(units)} foot units "fit" their own slots (their slot names included)', not bad and n > 5000,
          str(bad.most_common(6)))
    # offers for the common fighting styles
    def offered(anim, slot, attach):
        return arm.offer(lib, slot, attach, anim, limit=10000)['parts']
    sws = offered('hu1_basic_sword_and_shield', 'weapon_2', 'be_prop_1')
    fits = {x['kind'] for x in sws if x['fit'] == 'fits'}
    check('a sword-and-shield unit\'s right hand: swords, khopeshes and daggers fit; spears and axes do not',
          {'sword', 'khopesh'} <= fits and not fits & {'spear', 'axe', 'bow', 'shield'}, str(sorted(fits)))
    sps = {x['kind'] for x in offered('hu1_basic_spear_and_shield', 'weapon_2', 'be_prop_1') if x['fit'] == 'fits'}
    check('a spear-and-shield unit\'s right hand: spears fit', sps == {'spear'}, str(sorted(sps)))
    sh = collections.Counter(x['fit'] for x in offered('hu1_basic_sword_and_shield', 'shield', 'be_prop_2'))
    check('every shield CA hangs on be_prop_2 fits a shield unit', sh['fits'] > 250 and not sh['other style'], str(dict(sh)))
    two = {x['kind'] for x in offered('hu1_basic_2handed_spear', 'weapon_1', 'be_prop_0') if x['fit'] == 'fits'}
    bows = collections.Counter(x['fit'] for x in offered('hu1_basic_sword_and_longbow', 'weapon_3', 'be_prop_3'))
    check('two-handed spearmen: spears fit both hands; archers: every bow CA uses fits the bow prop',
          two == {'spear'} and bows['fits'] >= 10 and not bows['other style'], f'{sorted(two)} {dict(bows)}')
    head = collections.Counter(x['kind'] for x in arm.offer(lib, 'Helm', '', 'hu1_basic_sword_and_shield', limit=10000)['parts'])
    bracers = arm.offer(lib, 'Bracers', '', '', limit=10000)['parts']
    check('worn slots: Helm offers helmets and hair; CA\'s own slot names (Bracers) offer what CA put there',
          head['helmet'] > 300 and head['hair'] > 50 and not set(head) - {'helmet', 'hair', 'beard', 'armour'} and bracers,
          f"{dict(head.most_common(4))}; Bracers {len(bracers)}")
    # a real build: a CA sword-and-shield unit with a library khopesh and a spear of another style
    src = next((k for k, u in sorted(units.items()) if u['anim'] == 'hu1_basic_sword_and_shield'
                and 'weapon_2' in u['slots']), None)
    kh = next((x['path'] for x in sws if x['kind'] == 'khopesh' and x['fit'] == 'fits'), None)
    sp = next((x['path'] for x in sws if x['kind'] == 'spear'), None)
    if src and kh and sp:
        mu = next(r for r in g.table('main_units')['rows'] if r['unit'] == src)
        rows = {'unit_variants': [{'unit': 'my_unit', 'variant': 'x'}]}
        u = {'key': 'my_unit', 'clone_from': mu['unit'], 'look': {'slots': {'weapon_2': {'library': [kh, sp]}}}}
        log = {}
        out = ulook.build(g, files, cat, u, rows, {}, log)
        sl = slot_of(out[VDIR + 'my_unit.variantmeshdefinition'], 'weapon_2')
        ms = [norm(x.get('model')) for x in sl.findall('VARIANT_MESH')]
        check(f'a real build ({src}): CA\'s khopesh and a spear in weapon_2, the spear warned about',
              ms == [kh, sp] and sl.get('attach_point') == 'be_prop_1' and len(log.get('look_warnings', [])) == 1
              and any('meta' in ET.tostring(x, encoding='unicode').lower() for x in sl.findall('VARIANT_MESH')),
              f"{ms}; {log.get('look_warnings')}")
    else:
        skip('a real build', 'no sword-and-shield unit, khopesh or spear found')
    # pictures of the sample parts with their real textures
    if not os.path.isfile(BPY):
        skip('real pictures', 'no Python with bpy'); return
    paths = [arm.ROOT + p for p in SAMPLES if files.exists(arm.ROOT + p)]
    job, blobs = arm.thumb_job(files, lib, paths)
    d = tempfile.mkdtemp(prefix='armoury_thumbs3_')
    try:
        done = arm.render_thumbs(job, blobs, BPY, os.path.join(d, 'thumbs'), os.path.join(d, 'jobs'), python=True)
        stats = _png_stats([os.path.join(d, 'thumbs', i + '.png') for i in done])
        textured = [i for i, (cover, spread) in zip(done, stats) if cover > 0.02 and spread > 0.02]
        check(f'pictures of {len(paths)} real parts with their textures (bow, spears, crown, shield, armour)',
              len(paths) >= 5 and len(done) == len(paths) and all(t.get('textures') and t['textures'][0] for t in job['items'])
              and len(textured) == len(done), f'{len(done)} drawn; cover and colour spread {stats}')
        keep = os.environ.get('TW_ARMOURY_KEEP')
        if keep:
            os.makedirs(keep, exist_ok=True)
            for i in done:
                shutil.copy(os.path.join(d, 'thumbs', i + '.png'), keep)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _png_stats(paths):
    """(share of the picture covered, spread of its colours) per PNG, read with the Python that has bpy."""
    import subprocess
    code = ("import bpy, numpy as np, sys, json\nout = []\nfor p in sys.argv[1:]:\n"
            "    a = np.array(bpy.data.images.load(p).pixels[:], np.float32).reshape(-1, 4)\n"
            "    m = a[:, 3] > 0.5\n"
            "    out.append([round(float(m.mean()), 3), round(float(a[m, :3].std()) if m.any() else 0.0, 3)])\n"
            "print('STATS', json.dumps(out))\n")
    r = subprocess.run([BPY, '-I', '-c', code] + paths, capture_output=True, text=True, timeout=300)
    line = next((x for x in r.stdout.splitlines() if x.startswith('STATS ')), 'STATS []')
    return [tuple(x) for x in json.loads(line[6:])]


if __name__ == '__main__':
    for f in (t_classify, t_index_fakes, t_build_fakes, t_copy_fakes, t_real_index, t_real_definitions, t_real_thumbs,
              t_real3):
        f()
    print(f'\n{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
