"""Self-test of unit_variety.py (variety inside a unit: how often each part shows, CA's parts kept beside yours,
colour variants) and of the unit card's choice of alternatives.

Written 9 Dec 2026 by a separate AI (Claude, builder "variety"), not by this toolkit's author. Pure Python: a fake game
database and fake game files, art folders made in a temporary folder. Two parts read real files and are skipped
without them: CA's 436 looks (TW_CA_REAL2, or /home/claude/ca_real2) for a round trip of every slot, and CA's models
from out/extracted ("Extract unit art samples") standing in for the user's parts through unit_art.build.

    py test_variety.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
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
import unit_art as ua   # noqa: E402
import unit_card_render as ucr   # noqa: E402
import unit_creator as uc   # noqa: E402
import unit_variety as uv   # noqa: E402
from assets import Checker, norm   # noqa: E402

RESULTS = []
REAL2 = os.environ.get('TW_CA_REAL2') or '/home/claude/ca_real2'
EXTRACTED = [os.path.join(HERE, 'out', 'extracted'),
             '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/out/extracted']
SRC, KEY, MOD = 'phar_main_src_guards', 'my_guard', 'my_mod'
VM = 'variantmeshes/_variantmodels/humanoid01s'
BASE = f'{VM}/{MOD}/{KEY}'
HAIR1, HAIR2 = f'{VM}/hair/hair_01/hair_01.wsmodel', f'{VM}/hair/hair_02/hair_02.wsmodel'
BODY1, BODY2 = f'{VM}/skin/body_01.wsmodel', f'{VM}/skin/body_02.wsmodel'
BEARD, SHIELD, SWORD = f'{VM}/beard/beard_01.wsmodel', f'{VM}/shield/shield_01.wsmodel', f'{VM}/weapons/sword_01.wsmodel'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail and not ok else ''))


class G:
    def __init__(self, tables):
        self.t = tables

    def table(self, t):
        return {'rows': self.t.get(t, [])}

    def keys_of(self, t, col):
        return {r.get(col) for r in self.t.get(t, [])}


class Files:
    def __init__(self, d):
        self.d = {norm(k): v for k, v in d.items()}

    def exists(self, p):
        return norm(p) in self.d

    def read(self, p):
        return self.d[norm(p)]

    def is_encrypted(self, p):
        return False


def ca_look():
    """A CA-like look: two bodies with face paint, hair_01 twice and hair_02 (2:1), a beard or none, an Elamite-style
    repeat kept apart in Armor, a shield and a sword on attach points."""
    return (f'<?xml version="1.0" ?><VARIANT_MESH>'
            f'<SLOT name="weapon_1" attach_point="be_prop_0"><VARIANT_MESH model="{SWORD}"/></SLOT>'
            f'<SLOT name="shield" attach_point="be_prop_2"><VARIANT_MESH model="{SHIELD}"/></SLOT>'
            f'<SLOT name="Body"><VARIANT_MESH model="{BODY1}" decal_diffuse="{VM}/tex/facepaint"><META_DATA>audio_entity_type:'
            f'phar_human_male_egyptian</META_DATA></VARIANT_MESH><VARIANT_MESH model="{BODY2}" decal_diffuse="{VM}/tex/facepaint"/></SLOT>'
            f'<SLOT name="Helm"><VARIANT_MESH model="{HAIR1}"/><VARIANT_MESH model="{HAIR1}"/><VARIANT_MESH model="{HAIR2}"/></SLOT>'
            f'<SLOT name="Armor"><VARIANT_MESH model="{VM}/a/a5.wsmodel"/><VARIANT_MESH model="{VM}/a/a2.wsmodel"/>'
            f'<VARIANT_MESH model="{VM}/a/a5.wsmodel"/></SLOT>'
            f'<SLOT name="Beard"><VARIANT_MESH model="{BEARD}"/><VARIANT_MESH/></SLOT>'
            f'<SLOT name="quiver"/></VARIANT_MESH>').encode()


TEMPLATE = ('<material><name>ca</name>' + ''.join(f'<texture><slot>{slot}</slot><source>{VM}/tex/ca_{s}.dds</source></texture>'
                                                    for s, slot in ua.TEXTURES) + '</material>')


def game():
    return G({'main_units': [{'unit': SRC, 'land_unit': SRC}],
              'unit_variants': [{'unit': SRC, 'variant': SRC}],
              'variants': [{'variant_name': SRC, 'variant_filename': SRC, 'low_poly_filename': 'x', 'scale_variation': '0'}]})


def game_files():
    d = {f'variantmeshes/variantmeshdefinitions/{SRC}.variantmeshdefinition': ca_look()}
    for p in (HAIR1, HAIR2, BODY1, BODY2, BEARD, SHIELD, SWORD):
        d[p] = b'<model/>'
    return Files(d)


def dds(tag):
    return b'DDS ' + tag.encode() * 8


def art_folder(tmp, colours=True):
    """The add-on's parts output: sets guard_a (Body 1, Helm 1) and guard_b (Helm wig), the parts list with How often
    (Helm 1 twice as often as the wig), and colour variants: red (guard_a's diffuse repainted, plus a stray file),
    same (an unchanged copy: adds nothing)."""
    for p in ('guard_a', 'guard_b'):
        for s in uv.SUFFIXES:
            open(os.path.join(tmp, f'{p}_{s}.dds'), 'wb').write(dds(p + s))
    json.dump({'models': [{'file': 'guard_body_1.rigid_model_v2', 'slot': 'Body', 'version': '1', 'weight': 1},
                          {'file': 'guard_helm_1.rigid_model_v2', 'slot': 'Helm', 'version': '1', 'weight': 2},
                          {'file': 'guard_helm_wig.rigid_model_v2', 'slot': 'Helm', 'version': 'wig', 'weight': 1}],
               'parts': []}, open(os.path.join(tmp, 'guard_parts.json'), 'w'))
    if colours:
        os.makedirs(os.path.join(tmp, 'variants', 'Red'), exist_ok=True)
        open(os.path.join(tmp, 'variants', 'Red', 'guard_a_diffuse.dds'), 'wb').write(dds('red'))
        open(os.path.join(tmp, 'variants', 'Red', 'notes.txt'), 'w').write('x')
        os.makedirs(os.path.join(tmp, 'variants', 'same'), exist_ok=True)
        shutil.copy(os.path.join(tmp, 'guard_b_normal.dds'), os.path.join(tmp, 'variants', 'same'))
    return tmp


def own_art(rows, log):
    """What unit_art.build_parts makes for the folder above, made by its own functions (no models needed)."""
    tex = {p: {s: f'{BASE}/tex/{KEY}_{i + 1}_{s}.dds' for s in uv.SUFFIXES} for i, p in enumerate(('guard_a', 'guard_b'))}
    log.setdefault('art_textures', {})[KEY] = tex
    out = {}
    mat = {p: f'{BASE}/materials/{KEY}_{i + 1}_weighted4.xml.material' for i, p in enumerate(('guard_a', 'guard_b'))}
    for i, p in enumerate(('guard_a', 'guard_b')):
        out[mat[p]] = ua.make_material(TEMPLATE, f'{KEY}_{i + 1}_weighted4.xml', tex[p]).encode()
        for s in uv.SUFFIXES:
            out[tex[p][s]] = dds(p + s)
    slots = {}
    for slot, ver, p in (('Body', '1', 'guard_a'), ('Helm', '1', 'guard_a'), ('Helm', 'wig', 'guard_b')):
        mk = f'{KEY}_{slot.lower()}_{ver}'
        out[f'{BASE}/{mk}.rigid_model_v2'] = b'RMV2'
        out[f'{BASE}/{mk}.wsmodel'] = ua.make_wsmodel(f'{BASE}/{mk}.rigid_model_v2', [[mat[p], mat[p]], [mat[p]]]).encode()
        slots.setdefault(slot, []).append(f'{BASE}/{mk}.wsmodel')
    text, _ = ua.make_parts_definition(ca_look(), slots, keep_others=True, keep_decals=True)
    out[uv.own_path(KEY)] = text.encode()
    v = {'variant_name': KEY, 'variant_filename': KEY}
    rows.setdefault('variants', []).append(v)
    rows['unit_variants'][0]['variant'] = KEY
    return out


def unit(folder, variety=None):
    u = {'key': KEY, 'clone_from': SRC, 'art': {'folder': folder, 'mode': 'parts'}}
    if variety is not None:
        u['variety'] = variety
    return u


def setup(tmp, colours=True):
    art_folder(tmp, colours)
    rows, log = {'unit_variants': [{'unit': KEY, 'variant': SRC}]}, {}
    return rows, log, own_art(rows, log)


def slot_models(text, name):
    root = ET.fromstring(text.decode() if isinstance(text, bytes) else text)
    s = next(x for x in root.findall('SLOT') if (x.get('name') or '').lower() == name)
    return [norm(x.get('model') or '') or 'none' for x in s if x.tag == 'VARIANT_MESH']


def short(m):
    return m.rsplit('/', 1)[-1].replace('.wsmodel', '') if m != 'none' else 'none'


def apply(u, rows, log, art, warns=None, info=None):
    w = [] if warns is None else warns
    return uv.apply(game(), game_files(), u, rows, art, log, w, info=info)


# ---------------------------------------------------------------- fakes

def t_unchanged():
    tmp = tempfile.mkdtemp(prefix='variety_')
    try:
        rows, log, art = setup(tmp, colours=False)
        before = dict(art)
        out = apply(unit(tmp), rows, log, art)
        check('no numbers and no colour folder: nothing is changed (older units build as before)', out == {} and art == before)
        info = {}
        out = apply(unit(tmp), rows, log, art, info=info)
        helm = next(s for s in info['slots'] if s['slot'] == 'helm')
        check('the page asks: nothing is built, the slots are described', out == {} and
              [a['id'] for a in helm['alts']] == ['mine:helm_1', 'mine:helm_wig'], str(helm))
        check('your parts\' numbers come from the parts list (How often)', [a['weight'] for a in helm['alts']] == [2, 1]
              and helm['ca_extra'] == 2, str(helm))
        beard = next(s for s in info['slots'] if s['slot'] == 'beard')
        check('CA\'s empty alternative is the slot\'s "none" (as CA writes "sometimes no beard")', beard['none'] == 1
              and [a['weight'] for a in beard['alts']] == [1] and 'none 1/2' in beard['share'], str(beard))
        out = apply(unit(tmp, {'slots': {'helm': {'weights': {}}}}), rows, log, art)
        check('a slot asked about with today\'s numbers: your Helm 1 written twice (its How often), the wig once',
              [short(m) for m in slot_models(out[uv.own_path(KEY)], 'helm')] ==
              [f'{KEY}_helm_1', f'{KEY}_helm_1', f'{KEY}_helm_wig'], str(out.keys()))
        armor_before = slot_models(art[uv.own_path(KEY)], 'armor')
        check('a slot nobody touched stays exactly as written (CA\'s repeat kept apart)',
              slot_models(out[uv.own_path(KEY)], 'armor') == armor_before == [f'{VM}/a/a5.wsmodel', f'{VM}/a/a2.wsmodel',
                                                                                  f'{VM}/a/a5.wsmodel'], str(armor_before))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_weights():
    tmp = tempfile.mkdtemp(prefix='variety_')
    try:
        rows, log, art = setup(tmp, colours=False)
        out = apply(unit(tmp, {'slots': {'helm': {'weights': {'mine:helm_1': 4, 'mine:helm_wig': 2}, 'none': 2}}}), rows, log, art)
        got = [short(m) for m in slot_models(out[uv.own_path(KEY)], 'helm')]
        check('numbers 4 / 2 / none 2 are written as 2 : 1 : 1 by repetition, empty last',
              got == [f'{KEY}_helm_1', f'{KEY}_helm_1', f'{KEY}_helm_wig', 'none'], str(got))
        check('the build notes say it in plain words', any('Helm: yours: helm 1 x2, yours: helm wig x1, none x1 (1 man in 4 without)'
                                                           in n for n in log['notes']), str(log.get('notes')))
        rows, log, art = setup(tmp, colours=False)
        out = apply(unit(tmp, {'slots': {'helm': {'weights': {'mine:helm_1': 1, 'mine:helm_wig': 3}}}}), rows, log, art)
        got = [short(m) for m in slot_models(out[uv.own_path(KEY)], 'helm')]
        check('the commonest alternative goes first, so the unit card shows it', got[0] == f'{KEY}_helm_wig'
              and got.count(f'{KEY}_helm_wig') == 3, str(got))
        rows, log, art = setup(tmp, colours=False)
        out = apply(unit(tmp, {'slots': {'helm': {'weights': {'mine:helm_1': 0}}}}), rows, log, art)
        check('0 leaves an alternative out', [short(m) for m in slot_models(out[uv.own_path(KEY)], 'helm')] ==
              [f'{KEY}_helm_wig'])
        rows, log, art = setup(tmp, colours=False); warns = []
        out = apply(unit(tmp, {'slots': {'helm': {'weights': {'mine:helm_1': 9, 'mine:helm_wig': 8, HAIR1: 7, HAIR2: 5},
                                                  'none': 3, 'keep_ca': True}}}), rows, log, art, warns)
        n = len(slot_models(out[uv.own_path(KEY)], 'helm'))
        check('more than 12 entries are scaled down, with a warning (CA never writes more than 6)',
              n <= 12 and any('scaled down' in w for w in warns), f'{n} {warns}')
        rows, log, art = setup(tmp, colours=False)
        out = apply(unit(tmp, {'slots': {'helm': {'weights': {'mine:helm_1': 1, 'mine:helm_wig': 0, HAIR1: 1, HAIR2: 0},
                                                  'keep_ca': True}}}),
                    rows, log, art)
        got = [short(m) for m in slot_models(out[uv.own_path(KEY)], 'helm')]
        check('a tie goes to yours for the card', got[0] == f'{KEY}_helm_1', str(got))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_keep_ca():
    tmp = tempfile.mkdtemp(prefix='variety_')
    try:
        rows, log, art = setup(tmp, colours=False)
        out = apply(unit(tmp, {'slots': {'helm': {'keep_ca': True}}}), rows, log, art)
        got = [short(m) for m in slot_models(out[uv.own_path(KEY)], 'helm')]
        check('also CA\'s: the copied unit\'s heads join yours with CA\'s own counts (hair 1 twice, hair 2 once)',
              sorted(got) == sorted([f'{KEY}_helm_1'] * 2 + [f'{KEY}_helm_wig', 'hair_01', 'hair_01', 'hair_02']), str(got))
        rows, log, art = setup(tmp, colours=False)
        out = apply(unit(tmp, {'slots': {'helm': {'keep_ca': True, 'weights': {HAIR2: 0}}}}), rows, log, art)
        check('some of CA\'s: 0 leaves one of CA\'s out', 'hair_02' not in
              [short(m) for m in slot_models(out[uv.own_path(KEY)], 'helm')])
        rows, log, art = setup(tmp, colours=False)
        out = apply(unit(tmp, {'slots': {'body': {'keep_ca': True}}}), rows, log, art)
        t = out[uv.own_path(KEY)].decode()
        check('CA\'s parts come as CA wrote them (face paint and sounds kept)', f'model="{BODY1}" decal_diffuse="{VM}/tex/facepaint"'
              in t and 'audio_entity_type:phar_human_male_egyptian' in t, t[:300])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_colours():
    tmp = tempfile.mkdtemp(prefix='variety_')
    try:
        rows, log, art = setup(tmp)
        warns, info = [], {}
        out = apply(unit(tmp), rows, log, art, warns, info)
        tw = f'{BASE}/{KEY}_helm_1__red.wsmodel'
        check('a colour folder is used by itself: a twin of each model wearing the repainted set (Body 1, Helm 1, not the wig)',
              tw in out and f'{BASE}/{KEY}_body_1__red.wsmodel' in out and f'{BASE}/{KEY}_helm_wig__red.wsmodel' not in out,
              str(sorted(out)))
        ws = out.get(tw, b'').decode()
        newmat = f'{BASE}/materials/{KEY}_1_weighted4__red.xml.material'
        check('the twin keeps the geometry and wears its own material', f'{BASE}/{KEY}_helm_1.rigid_model_v2'.replace('/', '\\')
              in ws and newmat in ws and f'{KEY}_1_weighted4.xml.material' not in ws, ws)
        m = out.get(newmat, b'').decode()
        check('only the repainted texture is new; the others stay the model\'s', f'{BASE}/tex/{KEY}_1__red_diffuse.dds' in m
              and f'{BASE}/tex/{KEY}_1_normal.dds' in m and out.get(f'{BASE}/tex/{KEY}_1__red_diffuse.dds') == dds('red')
              and not any(p.endswith('__red_normal.dds') for p in out) and '<name>my_guard_1_weighted4__red.xml</name>' in m, m)
        helm = [short(x) for x in slot_models(out[uv.own_path(KEY)], 'helm')]
        check('the twin is another alternative, as common as its model by default',
              helm.count(f'{KEY}_helm_1__red') == 2 and helm.count(f'{KEY}_helm_1') == 2, str(helm))
        check('ids of twins: mine:<slot>_<version>@<colour>', any(a['id'] == 'mine:helm_1@red' for s in info['slots'] for a in s['alts']))
        check('a stray file and an unchanged copy are warned about', any('notes.txt' in w for w in warns)
              and any('same' in w and 'adds nothing' in w for w in warns), str(warns))
        check('the build notes name the colour variant', any('colour variants red' in n for n in log['notes']), str(log['notes']))
        ck = Checker(None, ua._Overlay(game_files(), {**art, **out}))
        _, missing, errors = ck.walk(norm(tw))
        check('the twin\'s model chain resolves', not missing and not errors, f'{missing} {errors}')
        rows, log, art = setup(tmp)
        out = apply(unit(tmp, {'slots': {'helm': {'weights': {'mine:helm_1@red': 0}},
                                         'body': {'weights': {'mine:body_1@red': 0}}}}), rows, log, art)
        check('a twin at 0 makes no files', not any('__red' in p for p in out), str(sorted(out)))
        rows, log, art = setup(tmp)
        log.pop('art_textures')
        warns = []
        out = apply(unit(tmp), rows, log, art, warns)
        check('without the unit\'s own textures the colours are left out with a warning', not any('__red' in p for p in out)
              and any('colour variants need' in w for w in warns), str(warns))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_ca_only():
    rows = {'unit_variants': [{'unit': KEY, 'variant': SRC}]}
    log = {}
    u = {'key': KEY, 'clone_from': SRC, 'variety': {'slots': {'helm': {'weights': {HAIR1: 1, HAIR2: 1}, 'none': 1}}}}
    out = uv.apply(game(), game_files(), u, rows, {}, log, [])
    check('no own model: CA\'s look gets the numbers in a look of the unit\'s own',
          [short(m) for m in slot_models(out.get(uv.own_path(KEY), b'<VARIANT_MESH><SLOT name="Helm"/></VARIANT_MESH>'), 'helm')]
          == ['hair_01', 'hair_02', 'none'], str(out.keys()))
    check('... with its own variants row, the unit pointing at it', rows['unit_variants'][0]['variant'] == KEY and
          rows['variants'][0]['variant_filename'] == KEY and rows['variants'][0]['low_poly_filename'] == 'x', str(rows))
    rows = {'unit_variants': [{'unit': KEY, 'variant': SRC}]}
    u['variety'] = {'slots': {'helm': {'weights': {}}}}
    out = uv.apply(game(), game_files(), u, rows, {}, {}, [])
    check('... and nothing at all when the numbers are CA\'s own', out == {} and 'variants' not in rows, str(out.keys()))


def t_ids_and_card():
    el = lambda m: ET.fromstring(f'<VARIANT_MESH model="{m}"/>')
    check('ids: whole model, part, twin, CA', [uv.alt_id(el(f'{BASE}/{KEY}.wsmodel'), KEY), uv.alt_id(el(f'{BASE}/{KEY}__red.wsmodel'), KEY),
                                              uv.alt_id(el(f'{BASE}/{KEY}_helm_wig.wsmodel'), KEY),
                                              uv.alt_id(el('VariantMeshes/_VariantModels/X/Hair.wsmodel'), KEY)]
          == ['mine', 'mine@red', 'mine:helm_wig', 'variantmeshes/_variantmodels/x/hair.wsmodel'])
    check('ids do not depend on the mod name', uv.alt_id(el(f'{VM}/other_mod/{KEY}/{KEY}_helm_1.wsmodel'), KEY) == 'mine:helm_1')
    check('labels in plain words', uv.label('mine:helm_1@red') == 'yours: helm 1, red' and uv.label('mine') == 'yours'
          and uv.label(HAIR1).startswith("CA's "))
    f = game_files()
    f.d[norm('variantmeshes/variantmeshdefinitions/sub.variantmeshdefinition')] = \
        f'<VARIANT_MESH><SLOT name="Armor"><VARIANT_MESH model="{VM}/a/inner.wsmodel"/></SLOT></VARIANT_MESH>'.encode()
    f.d['card.variantmeshdefinition'] = (f'<VARIANT_MESH><SLOT name="Helm"><VARIANT_MESH model="{HAIR1}"/><VARIANT_MESH model="{HAIR1}"/>'
                                         f'<VARIANT_MESH model="{HAIR2}"/></SLOT><SLOT name="Body"><VARIANT_MESH_REFERENCE '
                                         'definition="VariantMeshes/VariantMeshDefinitions/sub.VariantMeshDefinition"/></SLOT></VARIANT_MESH>').encode()
    s0 = [m for _, _, m in ucr._slots(f, 'card.variantmeshdefinition', soldier=0)]
    s1 = [m for _, _, m in ucr._slots(f, 'card.variantmeshdefinition', soldier=1)]
    check('the card: the first alternative; "Another soldier" skips repeats', s0[0] == HAIR1 and s1[0] == HAIR2, f'{s0} {s1}')
    check('the card: CA\'s whole sub-looks (VARIANT_MESH_REFERENCE) are drawn', f'{VM}/a/inner.wsmodel' in s0, str(s0))


# ---------------------------------------------------------------- real files

def t_real_round_trip():
    d = os.path.join(REAL2, 'variantmeshes', 'variantmeshdefinitions')
    if not os.path.isdir(d):
        print(f'[SKIP] CA\'s looks: {d} not found (set TW_CA_REAL2)')
        return
    names = sorted(n for n in os.listdir(d) if n.endswith('.variantmeshdefinition'))
    bad, slots, reps, nones = [], 0, 0, 0
    for n in names:
        stem = n[:-len('.variantmeshdefinition')]
        data = open(os.path.join(d, n), 'rb').read()
        g = G({'unit_variants': [{'unit': stem, 'variant': stem}],
               'variants': [{'variant_name': stem, 'variant_filename': stem}]})
        f = Files({f'variantmeshes/variantmeshdefinitions/{stem}.variantmeshdefinition': data})
        root = ua._look_xml(data)
        want = {(s.get('name') or '').lower(): {'weights': {}} for s in root.findall('SLOT')}
        u = {'key': 'new_unit', 'clone_from': stem, 'variety': {'slots': want}}
        p = uv.plan(g, f, u, {})
        for s in p['slots']:
            before = sorted(uv.sig(e) for e in s['el'] if e.tag in ('VARIANT_MESH', 'VARIANT_MESH_REFERENCE'))
            ent, _ = uv.entries(s)
            after = sorted(uv.sig(ET.Element('VARIANT_MESH')) if a is None else uv.sig(a['el'])
                           for a, t in ent for _ in range(t))
            slots += 1
            reps += any(a['count'] > 1 for a in s['pool'])
            nones += s['none_default'] > 0
            if before != after and not _reducible(s):
                bad.append(f"{stem} {s['name']}")
    check(f'CA\'s {len(names)} looks: every slot\'s alternatives and repeats read back the same with today\'s numbers '
          f'({slots} slots, {reps} with repeats, {nones} with "none")', not bad, str(bad[:5]))


def _reducible(s):
    """A slot whose counts share a factor (none in CA's looks) is written smaller on purpose."""
    import math
    ws = [a['weight'] for a in s['pool'] if a['weight']] + ([s['none']] if s['none'] else [])
    g = 0
    for w in ws:
        g = math.gcd(g, w)
    return g > 1


def _sample(rel):
    for root in EXTRACTED:
        p = os.path.join(root, rel)
        if os.path.isfile(p):
            return p
    return None


def t_real_build():
    """CA's hair and legs stand in for the user's parts (Helm 1, Helm 2, Boots 1); unit_art.build makes the unit's
    look, then variety: How often from the parts list, a colour variant, CA's heads kept."""
    hair = _sample('variantmeshes/_variantmodels/humanoid01s/hair/phar_elit_pha_gen_generic_hair_01/phar_elit_pha_gen_generic_hair_01.rigid_model_v2')
    leg = _sample('variantmeshes/_variantmodels/humanoid01s/leg/phar_elit_pha_generic_leg_01/phar_elit_pha_generic_leg_01.rigid_model_v2')
    if not hair or not leg:
        print('[SKIP] real build: CA\'s sample models not found (Extract unit art samples)')
        return
    tmp = tempfile.mkdtemp(prefix='variety_real_')
    try:
        for f, src in (('guard_helm_1.rigid_model_v2', hair), ('guard_helm_2.rigid_model_v2', hair),
                       ('guard_boots_1.rigid_model_v2', leg)):
            shutil.copy(src, os.path.join(tmp, f))
        for s in uv.SUFFIXES:
            open(os.path.join(tmp, f'guard_{s}.dds'), 'wb').write(dds('g' + s))
        json.dump({'models': [{'file': 'guard_helm_1.rigid_model_v2', 'slot': 'Helm', 'version': '1', 'weight': 3},
                              {'file': 'guard_helm_2.rigid_model_v2', 'slot': 'Helm', 'version': '2'},
                              {'file': 'guard_boots_1.rigid_model_v2', 'slot': 'Boots', 'version': '1'}], 'parts': []},
                  open(os.path.join(tmp, 'guard_parts.json'), 'w'))
        os.makedirs(os.path.join(tmp, 'variants', 'blue'))
        open(os.path.join(tmp, 'variants', 'blue', 'guard_diffuse.dds'), 'wb').write(dds('blue'))
        g = game()
        g.t['land_units'] = [{'key': SRC, 'man_animation': 'hu1_x'}]
        g.t['battle_animations_table'] = [{'key': 'hu1_x', 'skeleton': 'humanoid01s'}]
        files = game_files()
        for _, path in ua.TEMPLATES.values():
            files.d[norm(path)] = TEMPLATE.encode()
        u = {'key': KEY, 'clone_from': SRC, 'art': {'folder': tmp, 'mode': 'parts', 'keep_others': True},
             'variety': {'slots': {'helm': {'keep_ca': True, 'weights': {HAIR2: 0}}}}}
        rows, log, warns = {'unit_variants': [{'unit': KEY, 'variant': SRC}]}, {}, []
        art = ua.build(g, files, u, rows, MOD, warns, log)
        out = uv.apply(g, files, u, rows, art, log, warns)
        helm = [short(m) for m in slot_models(out[uv.own_path(KEY)], 'helm')]
        check('real build: Helm 1 three times (How often 3), Helm 2 once, their blue twins as often, CA\'s hair 1 kept',
              helm.count(f'{KEY}_helm_1') == 3 and helm.count(f'{KEY}_helm_1__blue') == 3 and helm.count(f'{KEY}_helm_2') == 1
              and helm.count('hair_01') == 2 and 'hair_02' not in helm and helm[0] == f'{KEY}_helm_1', str(helm))
        boots = [short(m) for m in slot_models(out[uv.own_path(KEY)], 'boots')]
        check('real build: Boots gets its blue twin too', sorted(boots) == [f'{KEY}_boots_1', f'{KEY}_boots_1__blue'], str(boots))
        ck = Checker(None, ua._Overlay(files, {**art, **out}))
        _, missing, errors = ck.walk(norm(f'{BASE}/{KEY}_helm_1__blue.wsmodel'))
        check('real build: the twin resolves to the user\'s model and the new texture', not missing and not errors
              and f'{BASE}/tex/{KEY}_1__blue_diffuse.dds' in out, f'{missing} {errors}')
        job, blobs, cid, notes = None, None, None, None
        sl = ucr._slots(ua._Overlay(files, {**art, **out}), uv.own_path(KEY), soldier=0)
        check('real build: the unit card draws your Helm 1', any(m.endswith(f'{KEY}_helm_1.wsmodel') for _, _, m in sl), str(sl))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def t_addon_output():
    """The Blender add-on's own output (kit check 50 writes it: Body 1/2, Helm 1, Helm wig at How often 2, colour variant
    red_paint on the helmets) through unit_art.build and variety. Skipped without it (TW_VARIETY_ADDON_OUT)."""
    f = os.environ.get('TW_VARIETY_ADDON_OUT') or '/tmp/kit_variety/check_variety/textures'
    if not os.path.isfile(os.path.join(f, 'check_variety_parts.json')):
        print(f'[SKIP] add-on output: {f} not found (run kit check 50, or set TW_VARIETY_ADDON_OUT)')
        return
    g = game()
    g.t['land_units'] = [{'key': SRC, 'man_animation': 'hu1_x'}]
    g.t['battle_animations_table'] = [{'key': 'hu1_x', 'skeleton': 'humanoid01s'}]
    files = game_files()
    for path in [p for _, p in ua.TEMPLATES.values()] + [ua.SKIN_TEMPLATE]:
        files.d[norm(path)] = TEMPLATE.encode()
    u = {'key': KEY, 'clone_from': SRC, 'art': {'folder': f, 'mode': 'parts', 'keep_others': True}}
    rows, log, warns = {'unit_variants': [{'unit': KEY, 'variant': SRC}]}, {}, []
    art = ua.build(g, files, u, rows, MOD, warns, log)
    out = uv.apply(g, files, u, rows, art, log, warns)
    helm = [short(m) for m in slot_models(out[uv.own_path(KEY)], 'helm')]
    check('add-on output: the wig twice (How often 2), Helm 1 once, each with its red_paint twin as often, the wig first',
          helm == [f'{KEY}_helm_wig', f'{KEY}_helm_wig', f'{KEY}_helm_1', f'{KEY}_helm_1__red_paint',
                   f'{KEY}_helm_wig__red_paint', f'{KEY}_helm_wig__red_paint'], str(helm))
    ck = Checker(None, ua._Overlay(files, {**art, **out}))
    bad = [p for p in out if p.endswith('.wsmodel') and any(ck.walk(norm(p))[1:])]
    check('add-on output: the twins resolve; the bodies (not repainted) get none', not bad and
          not any('body' in p and '__red' in p for p in out), str(bad))


if __name__ == '__main__':
    for t in (t_unchanged, t_weights, t_keep_ca, t_colours, t_ca_only, t_ids_and_card, t_real_round_trip, t_real_build,
              t_addon_output):
        try:
            t()
        except Exception as e:   # a crash is a FAIL with its reason
            import traceback
            traceback.print_exc()
            check(f'{t.__name__} crashed', False, f'{type(e).__name__}: {e}')
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
