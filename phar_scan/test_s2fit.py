"""Self-test of s2fit.py: the general's bigger skeleton (humanoid01s2), the user's model and clips fitted to it.

Written 8 Dec 2026 by a separate AI (Claude, builder "s2fit"), not by this toolkit's author. Design:
docs/designs/s2fit.md. Pure Python with fakes: skeleton files with the game's bone names and order (facts) and made-up
rest poses in which, as in CA's files, only the 12 cape and kilt bones sit elsewhere on humanoid01s2; models with cape
and kilt weights, 2- and 4-weight parts, attach points and a stand-in; the generals' rows of test_hero /
test_mountedgen / test_campaign_figure. Real-file checks use CA's skeletons, animation tables, campaign sets and
looks from the user's game (/home/claude/ca_real2, or TW_CA_REAL2) and are skipped without them; nothing of CA's is
shipped.

    py test_s2fit.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import collections
import copy
import glob
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rmv2   # noqa: E402
import s2fit   # noqa: E402
import tw_anim   # noqa: E402
import unit_anim as uanim   # noqa: E402
import unit_art as ua   # noqa: E402
import unit_creator as uc   # noqa: E402
import hero_creator as hc   # noqa: E402
import general_anim as ganim   # noqa: E402
import general_mounted as gm   # noqa: E402
import unit_campaign_figure as cf   # noqa: E402
import general_creator as gc   # noqa: E402
import test_hero as th   # noqa: E402
import test_chariot as tc   # noqa: E402
import test_mountedgen as tm   # noqa: E402
import test_campaign_figure as tcf   # noqa: E402
from assets import norm   # noqa: E402

RESULTS = []
REAL2 = os.environ.get('TW_CA_REAL2') or '/home/claude/ca_real2'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


def skip(name, why):
    print(f'[SKIP] {name}: {why}')


# ---------------------------------------------------------------- fake skeletons (the game's bone names and order)

H01 = ['animroot', 'be_prop_0', 'be_prop_1', 'be_prop_2', 'be_prop_3', 'be_prop_4', 'be_prop_5', 'root', 'spine_0',
       'upperleg_left', 'upperleg_right', 'lowerleg_left', 'lowerleg_right', 'spine_1', 'foot_left', 'foot_right',
       'spine_2', 'clav_left', 'clav_right', 'neck_0', 'toe_left_0', 'toe_right_0', 'head', 'upperarm_left',
       'upperarm_right', 'lowerarm_left', 'lowerarm_right', 'upperarm_roll_left_0', 'upperarm_roll_right_0', 'hand_left',
       'hand_right', 'lowerarm_roll_left_0', 'lowerarm_roll_right_0', 'finger_index_left_0', 'finger_index_right_0',
       'finger_ring_left_0', 'finger_ring_right_0', 'thumb_left_0', 'thumb_right_0', 'finger_index_left_1',
       'finger_index_right_1', 'finger_ring_left_1', 'finger_ring_right_1', 'thumb_left_1', 'thumb_right_1',
       'finger_index_left_2', 'finger_index_right_2', 'finger_ring_left_2', 'finger_ring_right_2', 'thumb_left_2',
       'thumb_right_2', 'eye_left', 'eye_right', 'eyebrow', 'jaw', 'shoulder_pad_left', 'shoulder_pad_right',
       'skirt_back_0', 'skirt_back_1', 'skirt_front_left_0', 'skirt_front_right_0', 'skirt_back_2', 'skirt_front_left_1',
       'skirt_front_right_1', 'cape_0', 'cape_1', 'cape_left_0', 'cape_middle_0', 'cape_right_0', 'cape_left_1',
       'cape_middle_1', 'cape_right_1']
H01_PARENTS = [-1, 0, 0, 0, 0, 0, 0, 0, 7, 7, 7, 9, 10, 8, 11, 12, 13, 16, 16, 16, 14, 15, 19, 17, 18, 23, 24, 23, 24, 25,
               26, 25, 26, 29, 30, 29, 30, 29, 30, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 22, 22, 22, 22, 17, 18,
               7, 57, 9, 10, 58, 59, 60, 16, 64, 65, 65, 65, 66, 67, 68]
BODY = list(zip(H01[:57], H01_PARENTS[:57]))
H1S_TAIL = [('skirt_back_0', 7), ('skirt_front_0', 7), ('skirt_back_1', 57), ('skirt_front_1', 58),
            ('skirt_front_left_0', 9), ('skirt_front_right_0', 10), ('skirt_back_2', 59), ('skirt_front_2', 60),
            ('skirt_front_left_1', 61), ('skirt_front_right_1', 62), ('cape_0', 16), ('cape_1', 67), ('cape_left_0', 68),
            ('cape_middle_0', 68), ('cape_right_0', 68), ('cape_left_1', 69), ('cape_middle_1', 70), ('cape_right_1', 71)]
S2_TAIL = [('skirt_back_0', 7), ('skirt_front_0', 7), ('skirt_back_1', 57), ('skirt_front_1', 58),
           ('skirt_front_left_0', 9), ('skirt_front_right_0', 10), ('skirt_back_2', 59), ('skirt_front_2', 60),
           ('skirt_front_left_1', 61), ('skirt_front_right_1', 62), ('cape_0', 16), ('skirt_front_3', 64),
           ('skirt_front_left_2', 65), ('skirt_front_right_2', 66), ('cape_1', 67), ('skirt_front_4', 68),
           ('skirt_front_left_3', 69), ('skirt_front_right_3', 70), ('cape_left_0', 71), ('cape_middle_0', 71),
           ('cape_right_0', 71), ('cape_left_1', 75), ('cape_middle_1', 76), ('cape_right_1', 77), ('cape_left_2', 78),
           ('cape_middle_2', 79), ('cape_right_2', 80), ('cape_left_3', 81), ('cape_middle_3', 82), ('cape_right_3', 83),
           ('cape_left_4', 84), ('cape_middle_4', 85), ('cape_right_4', 86), ('cape_left_5', 87), ('cape_middle_5', 88),
           ('cape_right_5', 89), ('cape_left_6', 90), ('cape_right_6', 92), ('cape_left_end', 93),
           ('cape_right_end', 94)]
BONES = {'humanoid01': list(zip(H01, H01_PARENTS)), 'humanoid01s': BODY + H1S_TAIL, 'humanoid01s2': BODY + S2_TAIL}
# on s2 these sit elsewhere (as measured: shorter cloth segments); their children follow
S2_SHIFT = {'skirt_front_0': (0.0, 0.10, 0.0), 'skirt_front_left_1': (0.0, 0.26, 0.0),
            'skirt_front_right_1': (0.0, 0.26, 0.0), 'cape_1': (0.0, 0.17, 0.02)}
MOVED_S = {'skirt_front_0', 'skirt_front_1', 'skirt_front_2', 'skirt_front_left_1', 'skirt_front_right_1', 'cape_1',
           'cape_left_0', 'cape_middle_0', 'cape_right_0', 'cape_left_1', 'cape_middle_1', 'cape_right_1'}


def local_t(name, skel):
    """A made-up rest pose, the same per bone name on every skeleton (but the shifted cloth bones on s2)."""
    t = ((sum(map(ord, name)) % 13 - 6) * 0.01, -0.05 - (len(name) % 5) * 0.01, 0.002 * (len(name) % 3))
    if skel == 'humanoid01s2' and name in S2_SHIFT:
        t = tuple(a + b for a, b in zip(t, S2_SHIFT[name]))
    return t


def skeleton_anim(skel, shift=None):
    bones = BONES[skel]
    frame = {i: (local_t(b, skel) if not (shift and b in shift) else shift[b], (0.0, 0.0, 0.0, 1.0))
             for i, (b, _p) in enumerate(bones)}
    return uanim._write_anim(skel, bones, [frame], 20)


def skeleton_files(extra=None, without=(), shift=None):
    d = {s2fit.SKEL.format(k): skeleton_anim(k, shift if k == s2fit.BIG else None) for k in BONES if k not in without}
    d.update(extra or {})
    return d


def SK(name):
    return s2fit.parse_skeleton(skeleton_anim(name), name)


# ---------------------------------------------------------------- fake models

def idx(skel, name):
    return [b for b, _ in BONES[skel]].index(name)


def part(skel, vt, verts, atts=()):
    """verts: [([bone names], [weight bytes])]."""
    dt = rmv2.VERTEX_DTYPES[vt]
    k = 4 if vt == rmv2.VERTEX_WEIGHTED4 else 2
    a = np.zeros(len(verts), dt)
    for i, (bs, ws) in enumerate(verts):
        a['pos'][i] = (0.1 * i, 1.0 + 0.01 * i, -0.2, 0.0)
        a['bone'][i] = [idx(skel, b) for b in bs] + [0] * (k - len(bs))
        a['weight'][i] = list(ws) + [0] * (k - len(ws))
        a['normal'][i] = (127, 200, 60, 0)
        a['uv'][i] = (0.25, 0.75)
        a['tangent'][i] = (10, 20, 30, 0)
    mat = rmv2.Material(vertex_type=vt, name='part', texture_dir='x', filters='',
                        attachments=[(n, b'\x01' * 48, idx(skel, b)) for n, b in atts])
    n = (len(verts) // 3) * 3 or 3
    return rmv2.Part(material=mat, vertices=a, indices=np.arange(n, dtype='<u2') % len(verts))


CAPE = [(['spine_2'], [255]), (['cape_0', 'cape_1'], [128, 127]), (['cape_left_1', 'cape_left_0', 'cape_middle_1'], [150, 80, 25]),
        (['cape_right_1'], [255]), (['skirt_front_1', 'skirt_front_0'], [200, 55]), (['skirt_back_1'], [255])]
PLAIN = [(['spine_2'], [255]), (['head', 'neck_0'], [200, 55]), (['hand_right'], [255])]


def model(skel='humanoid01s', verts=CAPE, atts=(('be_prop_1', 'hand_right'),), lods=2):
    ls = []
    for i in range(lods):
        vt = rmv2.VERTEX_WEIGHTED4 if i < lods - 1 else rmv2.VERTEX_WEIGHTED2
        vv = verts if vt == rmv2.VERTEX_WEIGHTED4 else [(b[:2], [w[0], 255 - w[0]] if len(b) > 1 else [255]) for b, w in verts]
        ls.append(rmv2.Lod(distance=15.0 * (i + 1), level=i, parts=[part(skel, vt, vv, atts if i == 0 else ())]))
    return rmv2.write(rmv2.Model(skeleton=skel, lods=ls))


def names_of(data):
    """[(bone name, weight)] per vertex per part, read back through the model's own header skeleton."""
    m = rmv2.read(data)
    bones = [b for b, _ in BONES[m.skeleton]]
    out = []
    for lod in m.lods:
        for p in lod.parts:
            w = rmv2.weights(p.vertices)
            out.append([[(bones[b], round(float(x), 4)) for b, x in zip(bs, ws) if x > 0]
                        for bs, ws in zip(p.vertices['bone'], w)])
    return out


def atts_of(data):
    m = rmv2.read(data)
    bones = [b for b, _ in BONES[m.skeleton]]
    return [(rmv2._cstr(n) if isinstance(n, bytes) else n, bones[b]) for lod in m.lods for p in lod.parts
            for n, _mat, b in p.material.attachments]


# ---------------------------------------------------------------- 1. skeletons and one model

def t_skeletons():
    s, s2, h = SK('humanoid01s'), SK(s2fit.BIG), SK('humanoid01')
    check('fake skeletons: 72 / 75 / 97 bones; humanoid01s and s2 share their first 68 in order, humanoid01 and s2 58',
          (len(h['bones']), len(s['bones']), len(s2['bones'])) == (72, 75, 97)
          and s['bones'][:68] == s2['bones'][:68] and s['bones'][68] != s2['bones'][68]
          and h['bones'][:57] == s2['bones'][:57] and h['bones'][58] != s2['bones'][58])
    check('moved(): only the 12 cape and kilt bones sit elsewhere on s2', s2fit.moved(s, s2) == MOVED_S,
          str(sorted(s2fit.moved(s, s2) ^ MOVED_S)))
    check('moved(): from humanoid01, 9 (it has no skirt_front_0/1/2)',
          s2fit.moved(h, s2) == MOVED_S - {'skirt_front_0', 'skirt_front_1', 'skirt_front_2'})
    f = tc.Files(skeleton_files())
    check('skeleton(): read from the game files (animations/skeletons/<name>.anim), None when missing',
          s2fit.skeleton(f, s2fit.BIG)['bones'] == s2['bones'] and s2fit.skeleton(f, 'humanoid01b') is None
          and s2fit.skeleton(None, s2fit.BIG) is None)


def t_fit_model():
    s, s2, h = SK('humanoid01s'), SK(s2fit.BIG), SK('humanoid01')
    data = model()
    new, facts = s2fit.fit_model(data, s, s2)
    check('a model with cape and kilt weights is fitted: header humanoid01s2, same size',
          new is not None and s2fit.header_skeleton(new) == s2fit.BIG and len(new) == len(data), str(facts))
    check('every vertex keeps its bones BY NAME and its weights (4- and 2-weight parts)',
          names_of(new) == names_of(data), f'{names_of(data)[0][2]} -> {names_of(new)[0][2]}')
    a, b = rmv2.read(data), rmv2.read(new)
    same = all((pa.vertices[f] == pb.vertices[f]).all() for la, lb in zip(a.lods, b.lods)
               for pa, pb in zip(la.parts, lb.parts) for f in ('pos', 'normal', 'uv', 'tangent', 'bitangent', 'weight'))
    check('positions, normals, UVs, tangents and weights untouched (body rest poses are equal; cloth keeps its bone)', same)
    check('cape bones renumbered (cape_left_1 72 -> 78), the shared ones kept (skirt_front_1 60 -> 60)',
          idx('humanoid01s', 'cape_left_1') == 72 and idx(s2fit.BIG, 'cape_left_1') == 78
          and int(b.lods[0].parts[0].vertices['bone'][2][0]) == 78 and int(b.lods[0].parts[0].vertices['bone'][4][0]) == 60)
    check('facts: the cloth bones whose rest differs, how many bones were renumbered',
          facts['cloth'] == sorted({'cape_1', 'cape_left_1', 'cape_left_0', 'cape_middle_1', 'cape_right_1',
                                    'skirt_front_1', 'skirt_front_0'}) and facts['renumbered'] == 5
          and facts['parts'] == 2, str(facts))
    check('attach points keep their bone by name', atts_of(new) == atts_of(data) == [('be_prop_1', 'hand_right')],
          str(atts_of(new)))
    atts = (('cape_pin', 'cape_left_0'),)
    new2, _ = s2fit.fit_model(model(atts=atts), s, s2)
    check('an attach point on a cape bone is renumbered too', atts_of(new2) == [('cape_pin', 'cape_left_0')])
    plain = model(verts=PLAIN)
    n, f = s2fit.fit_model(plain, s, s2)
    check('a model on body bones only fits as it is (None: worn unchanged, as CA\'s chariot generals wear theirs)',
          n is None and not f['cloth'] and not f['renumbered'], str(f))
    kilt_only = model(verts=[(['skirt_back_1'], [255]), (['skirt_back_0', 'root'], [128, 127]), (['spine_0'], [255])])
    n, f = s2fit.fit_model(kilt_only, s, s2)
    check('the back kilt (same number, same rest on s2): as it is', n is None, str(f))
    sf = model(verts=[(['skirt_front_1'], [255]), (['spine_0'], [255]), (['root'], [255])])
    n, f = s2fit.fit_model(sf, s, s2)
    check('a kilt front bone with the same number but another rest on s2 (skirt_front_1): fitted (header s2)',
          n is not None and f['renumbered'] == 0 and f['cloth'] == ['skirt_front_1'], str(f))
    h01 = model('humanoid01', verts=[(['skirt_back_1'], [255]), (['cape_middle_1'], [255]), (['hand_left'], [255])],
                atts=(('be_prop_2', 'hand_left'),))
    n, f = s2fit.fit_model(h01, h, s2)
    check('a humanoid01 model (72 bones): skirt_back_1 58 -> 59, cape bones renumbered, names kept',
          n is not None and int(rmv2.read(n).lods[0].parts[0].vertices['bone'][0][0]) == 59
          and names_of(n) == names_of(h01), str(f))
    n, f = s2fit.fit_model(model(s2fit.BIG, verts=[(['cape_left_6'], [255]), (['spine_0'], [255]), (['root'], [255])],
                                 atts=()), s, s2)
    check('a model already on humanoid01s2: as it is', n is None)
    for why, fn in (
            ('another skeleton (humanoid01b)', lambda: s2fit.fit_model(model(), dict(s, name='humanoid01b'), s2)),
            ('not a model', lambda: s2fit.fit_model(b'RMV2junk', s, s2)),
            ('a body bone elsewhere on s2', lambda: s2fit.fit_model(model(), s, s2fit.parse_skeleton(
                skeleton_anim(s2fit.BIG, shift={'spine_2': (0, 0.3, 0)}), s2fit.BIG))),
            ('a bone s2 lacks', lambda: s2fit.fit_model(model(), s, dict(s2, index={k: v for k, v in s2['index'].items()
                                                                                 if k != 'cape_middle_1'})))):
        try:
            fn()
            check(f'refused, in words: {why}', False)
        except s2fit.Unfit as e:
            check(f'refused, in words: {why}', str(e), str(e))
    body_moved = s2fit.parse_skeleton(skeleton_anim(s2fit.BIG, shift={'head': (0, 0.3, 0)}), s2fit.BIG)
    n, _ = s2fit.fit_model(model(verts=[(['cape_left_1'], [255]), (['spine_0'], [255]), (['root'], [255])]), s, body_moved)
    check('a body bone elsewhere that the model does not use is no reason to refuse', n is not None)
    # a weightless slot pointing past the skeleton is set to bone 0, not refused
    m = rmv2.read(model())
    m.lods[0].parts[0].vertices['bone'][0][3] = 250
    n, _ = s2fit.fit_model(rmv2.write(m), s, s2)
    check('a weightless slot past the skeleton: bone 0 (no refusal)', n is not None and
          int(rmv2.read(n).lods[0].parts[0].vertices['bone'][0][3]) == 0)


# ---------------------------------------------------------------- 2. looks

KEY, MOD = 'my_mod_lion_general', 'my_mod'
BASE = f'variantmeshes/_variantmodels/humanoid01s/{MOD}/{KEY}'
BOW = 'VariantMeshes/_VariantModels/humanoid01s/weapons/phar_hit_gen_bow_regalia/phar_hit_gen_bow_regalia.rigid_model_v2'


def own_files(geo_bytes=None, parts=None, standin=True):
    """The files unit_art.build writes (whole model or parts): definition, wsmodels, models, a material, a stand-in."""
    out = {}
    parts = parts or {'Body': ('body', geo_bytes if geo_bytes is not None else model())}
    lines = ['<?xml version="1.0" ?><VARIANT_MESH>']
    for slot, (stem, data) in parts.items():
        geo, wsm = f'{BASE}/{KEY}_{stem}.rigid_model_v2', f'{BASE}/{KEY}_{stem}.wsmodel'
        out[geo] = data
        out[wsm] = ua.make_wsmodel(geo, [[f'{BASE}/materials/{KEY}_weighted4.xml.material']] * 2).encode()
        lines.append(f'\t<SLOT name="{slot}">\n\t\t<VARIANT_MESH model="{wsm}">\n\t\t\t<META_DATA>a</META_DATA>'
                     '</VARIANT_MESH>\n\t</SLOT>')
    lines.append(f'\t<SLOT name="weapon_3" attach_point="be_prop_3">\n\t\t<VARIANT_MESH model="{BOW}" tag="default"/>'
                 '\n\t</SLOT>\n</VARIANT_MESH>\n')
    out[f'variantmeshes/variantmeshdefinitions/{KEY}.variantmeshdefinition'] = '\n'.join(lines).encode()
    out[f'{BASE}/materials/{KEY}_weighted4.xml.material'] = b'<material/>'
    if standin:
        out[f'{BASE}/{KEY}_standin.rigid_model_v2'] = model(lods=1)
    return out


STANDIN = f'humanoid01s\\{MOD}\\{KEY}\\{KEY}_standin'


def t_looks():
    f = tc.Files(skeleton_files({BOW: b'RMV2'}))
    art = own_files()
    vmd = art[f'variantmeshes/variantmeshdefinitions/{KEY}.variantmeshdefinition']
    r = s2fit.fit_look(f, art, vmd, STANDIN)
    text = r['text'] or ''
    geo2, ws2 = f'{BASE}/{KEY}_body_s2.rigid_model_v2', f'{BASE}/{KEY}_body_s2.wsmodel'
    check('a look: the user\'s wsmodel swapped for a fitted copy, CA\'s bow kept as it is',
          f'model="{ws2}"' in text and BOW in text and f'{KEY}_body.wsmodel"' not in text, text[:300])
    check('the fitted copy: model + wsmodel next to the original, same materials, geometry -> the copy',
          set(r['made']) == {geo2, ws2, f'{BASE}/{KEY}_standin_s2.rigid_model_v2'}
          and f'{KEY}_body_s2.rigid_model_v2' in r['made'][ws2].decode()
          and r['made'][ws2].decode().replace('_s2', '') == art[f'{BASE}/{KEY}_body.wsmodel'].decode()
          and s2fit.header_skeleton(r['made'][geo2]) == s2fit.BIG, str(sorted(r['made'])))
    check('the far-away stand-in is fitted too (low_poly_filename + _s2)', r['standin'] == STANDIN + '_s2', str(r['standin']))
    check('the user\'s files are not changed', art == own_files())
    back, lp = s2fit.unfit_look({**art, **r['made']}, text, r['standin'])
    check('unfit_look(): the fitted look back on the model as made (map sets on the soldier skeleton)',
          back.encode() == vmd and lp == STANDIN, str(lp))
    check('look_skeleton(): the skeleton of the user\'s own models in a look',
          s2fit.look_skeleton(f, art, vmd) == 'humanoid01s'
          and s2fit.look_skeleton(f, {**art, **r['made']}, text) == s2fit.BIG)
    # parts: a body with a cape (fitted) and a helmet on body bones only (worn as it is)
    pa = own_files(parts={'Body': ('body', model()), 'Helm': ('helm', model(verts=PLAIN))}, standin=False)
    r = s2fit.fit_look(f, pa, pa[f'variantmeshes/variantmeshdefinitions/{KEY}.variantmeshdefinition'])
    check('parts: only the parts that need it are fitted (the cape body), the helmet is worn as it is',
          r['fitted'] == [f'{BASE}/{KEY}_body.rigid_model_v2'] and r['as_is'] == [f'{BASE}/{KEY}_helm.rigid_model_v2']
          and f'{KEY}_helm.wsmodel"' in r['text'] and f'{KEY}_body_s2.wsmodel"' in r['text'], str(r['fitted']))
    pl = own_files(model(verts=PLAIN), standin=False)
    r = s2fit.fit_look(f, pl, pl[f'variantmeshes/variantmeshdefinitions/{KEY}.variantmeshdefinition'])
    check('a look whose models need nothing: no new text, no files', r['text'] is None and not r['made'])
    try:
        s2fit.fit_look(tc.Files(skeleton_files(without=(s2fit.BIG,))), art, vmd)
        check('no s2 skeleton in the game files: refused in words', False)
    except s2fit.Unfit as e:
        check('no s2 skeleton in the game files: refused in words', 'humanoid01s2' in str(e), str(e))
    taken = tc.Files(skeleton_files({geo2: b'RMV2'}))
    try:
        s2fit.fit_look(taken, art, vmd)
        check('a fitted copy\'s path the game already has: a plain problem', False)
    except uc.Problem as e:
        check('a fitted copy\'s path the game already has: a plain problem', 'another key' in str(e), str(e))


# ---------------------------------------------------------------- 3. the general on foot (hero_creator)

def hero_build(g, s, rows, files=None, art=None):
    log, warns = {}, []
    made = hc.apply(g, s, rows, log, warns, files=files, art_files=art)
    return made, log, warns


def hero_rows(g, art):
    rows = th.unit_rows(g)
    rows['variants'][0]['variant_filename'] = th.KEY
    rows['variants'][0]['low_poly_filename'] = STANDIN.replace(KEY, th.KEY)
    return rows


def hero_art(geo=None):
    """own_files() under test_hero's key."""
    out = {}
    for k, v in own_files(geo).items():
        k2 = k.replace(KEY, th.KEY)
        out[k2] = v.replace(KEY.encode(), th.KEY.encode()) if k2.endswith(('.wsmodel', '.variantmeshdefinition')) else v
    return out


def t_hero():
    g = th.game('humanoid01s2'); before = copy.deepcopy(g.t)
    art = hero_art()
    f = tc.Files(skeleton_files({BOW: b'RMV2'}))
    rows = hero_rows(g, art)
    made, log, warns = hero_build(g, th.spec('general'), rows, f, art)
    gv = next(r for r in rows['variants'] if r['variant_name'] == th.KEY + '_general')
    vmd = made.get(f'variantmeshes/variantmeshdefinitions/{th.KEY}_general.variantmeshdefinition', b'').decode()
    notes = ' | '.join(log.get('notes', []))
    check('a legendary lord on foot (hu1s2 table): no warning, his look is a fitted copy of the unit\'s',
          not warns and gv['variant_filename'] == th.KEY + '_general' and '_body_s2.wsmodel' in vmd, str(warns))
    check('his stand-in fitted too, his scale kept (CA\'s general\'s)',
          gv['low_poly_filename'].endswith('_standin_s2') and gv['scale'] == '1.0499999523162842', str(gv))
    check('the files: his look, the fitted model and wsmodel, the fitted stand-in',
          len(made) == 4 and all(s2fit.header_skeleton(v) == s2fit.BIG for p, v in made.items()
                                 if p.endswith('.rigid_model_v2')), str(sorted(made)))
    check('the note says it in plain words (bigger general skeleton, copy fitted, bones by name, cape and kilt)',
          'bigger general skeleton' in notes and 'fitted' in notes and 'by name' in notes and 'cape' in notes, notes)
    check('the bodyguards keep the copied unit\'s look; the unit\'s own look is unchanged; nothing of CA\'s changed',
          rows['unit_variants'][0]['variant'] == th.SRC and g.t == before
          and next(r for r in rows['variants'] if r['variant_name'] == th.KEY)['variant_filename'] == th.KEY)
    rows = hero_rows(g, art)
    made, log, warns = hero_build(g, th.spec('both'), rows, f, art)
    check('"both": the bodyguards wear the model as made, the general the fitted copy',
          rows['unit_variants'][0]['variant'] == th.KEY and not warns
          and next(r for r in rows['variants'] if r['variant_name'] == th.KEY + '_general')['variant_filename']
          == th.KEY + '_general')
    plain = hero_art(model(verts=PLAIN))
    plain[f"{BASE.replace(KEY, th.KEY)}/{th.KEY}_standin.rigid_model_v2"] = model(verts=PLAIN, lods=1)
    rows = hero_rows(g, plain)
    made, log, warns = hero_build(g, th.spec('general'), rows, f, plain)
    gv = next(r for r in rows['variants'] if r['variant_name'] == th.KEY + '_general')
    check('a model on body bones only: worn as it is, a note, no files, no warning',
          made == {} and not warns and gv['variant_filename'] == th.KEY
          and any('fits it as it is' in n for n in log.get('notes', [])), str(log.get('notes')))
    rows = hero_rows(g, art)
    made, log, warns = hero_build(g, th.spec('general'), rows)
    check('called as before (no files): the old warning, nothing made', made == {} and len(warns) == 1
          and 'stretched' in warns[0], str(warns))
    rows = hero_rows(g, art)
    made, log, warns = hero_build(g, th.spec('general'), rows, tc.Files(skeleton_files(without=(s2fit.BIG,))), art)
    check('the game\'s s2 skeleton unreadable: the old warning with the reason', made == {} and len(warns) == 1
          and 'could not be read' in warns[0], str(warns))
    g1 = th.game('humanoid01s'); rows = hero_rows(g1, art)
    made, log, warns = hero_build(g1, th.spec('general'), rows, f, art)
    check('a generic general (humanoid01s table): exactly as before (no files, his variant on the unit\'s look)',
          made == {} and not warns and next(r for r in rows['variants'] if r['variant_name'] == th.KEY + '_general')
          ['variant_filename'] == th.KEY)


# ---------------------------------------------------------------- 4. the chariot general (general_mounted)

def t_chariot():
    g = tm.game()
    f = tc.Files({**tm.files().d, **{norm(k): v for k, v in skeleton_files().items()}})
    s = tm.spec(tm.RAMG)
    rows = tc.unit_rows(g, s['clone_from'], tm.KEY)
    art = tc.own_art(rows, tm.KEY)
    geo = next(k for k in art if k.endswith('.rigid_model_v2'))
    art[geo] = model()
    log, warns = {}, []
    made = gm.apply(g, f, s, rows, art, log, warns)
    hc.apply(g, s, rows, log, warns, files=f, art_files=art)
    path = f'variantmeshes/variantmeshdefinitions/{tm.KEY}_general.variantmeshdefinition'
    vmd = made.get(path, b'').decode()
    notes = ' | '.join(log.get('notes', []))
    gv = next(r for r in rows['variants'] if r['variant_name'] == tm.KEY + '_general')
    check('a chariot general on hu1s2_wm_chariot01_spear: no warning, his look holds the fitted copy, his spear kept',
          not [w for w in warns if 'humanoid01s2' in w] and '_s2.wsmodel' in vmd and tc.SPEAR in vmd, str(warns))
    check('his files: look, fitted model and wsmodel (the stand-in is CA-less here: kept as it is)',
          any(p.endswith('_s2.rigid_model_v2') for p in made) and any(p.endswith('_s2.wsmodel') for p in made)
          and gv['variant_filename'] == tm.KEY + '_general', str(sorted(made)))
    check('the note: where he rides, and the fitted copy "as every chariot general in the game does"',
          'bigger general skeleton' in notes and 'every chariot general' in notes and "spearman's place" in notes, notes)
    log, warns = {}, []
    rows = tc.unit_rows(g, s['clone_from'], tm.KEY)
    art = tc.own_art(rows, tm.KEY)
    art[geo] = model()
    made = gm.apply(g, tc.Files({**tm.files().d}), s, rows, art, log, warns)
    check('no skeleton files: the round 8 warning, with the reason', any('stretched' in w and 'could not be read' in w
                                                                         for w in warns), str(warns))
    for src in (tm.HITG, tm.EGYG):   # their fake tables are on humanoid01s: unchanged
        log, warns = {}, []
        rows = tc.unit_rows(g, src, tm.KEY)
        art = tc.own_art(rows, tm.KEY)
        art[geo] = model()
        made = gm.apply(g, f, tm.spec(src), rows, art, log, warns)
        check(f'{src} (a humanoid01s table in the fakes): as before, nothing fitted',
              not any('_s2' in p for p in made) and not any('bigger general' in n for n in log.get('notes', [])))


# ---------------------------------------------------------------- 5. the campaign map figure

def map_build(g, s, fs, art, fit=True):
    rows = th.unit_rows(g)
    rows['variants'][0]['variant_filename'] = th.KEY
    rows['variants'][0]['low_poly_filename'] = ''
    log, warns = {}, []
    hc.apply(g, s, rows, log, warns, files=fs, art_files=art)
    all_rows, ch_over = collections.defaultdict(list), collections.defaultdict(list)
    for t, rs in rows.items():
        all_rows[t] += rs
    ch_over[gc.JUNC] += gc.bodyguard_rows(g, s, s['key'], log)
    logs = [{'key': s['key'], 'copied': [], 'skipped': [], 'factions': [], 'own_copies': [], 'notes': log.get('notes', [])}]
    kw = {'art_files': art} if fit else {}
    probs = cf.apply_all(g, fs, [s], all_rows, ch_over, logs, warns, **kw)
    return all_rows, logs, warns, probs


def t_map():
    s2set = 'cam_hu1s2_warlord_axe_and_shield'
    g = tcf.game(land_animation=s2set)
    bins = tcf.files('humanoid01s2', s2set).f
    fs = tc.Files({**bins, **{norm(k): v for k, v in skeleton_files({BOW: b'RMV2'}).items()}})
    art = hero_art()
    art.pop(f'{BASE.replace(KEY, th.KEY)}/{th.KEY}_standin.rigid_model_v2')
    a, logs, warns, probs = map_build(g, tcf.spec(), fs, art)
    unif = [r for r in a[cf.UNIF] if r['uniform_name'].startswith(th.KEY)]
    twin = next((r for r in a['variants'] if r['variant_name'] == th.KEY + '_general_s2'), None)
    notes = ' | '.join(logs[0]['notes'])
    check('a generic general led on a legendary lord\'s map set (humanoid01s2): his map uniforms wear a fitted twin',
          not probs and twin and unif and all(r['filename'] == th.KEY + '_general_s2' for r in unif), str(unif))
    check('the twin: CA\'s general scale, its own look with the fitted model, added to the mod\'s files',
          twin and twin['scale'] == '1.0499999523162842'
          and b'_body_s2.wsmodel' in art.get(f'variantmeshes/variantmeshdefinitions/{th.KEY}_general_s2.variantmeshdefinition', b'')
          and any(p.endswith('_body_s2.rigid_model_v2') for p in art), str(twin))
    check('no "stretched" warning for that set; the note says the map figure wears a fitted copy',
          not [w for w in warns if 'stretched' in w] and 'On the map' in notes and 'fitted' in notes, str(warns))
    art2 = hero_art()
    a, logs, warns, probs = map_build(g, tcf.spec(), fs, art2, fit=False)
    check('called as before (no art_files): the old warning', any('stretched' in w for w in warns), str(warns))
    g = tcf.game()   # CA's normal set (humanoid01s): nothing changes
    fs1 = tc.Files({**tcf.files().f, **{norm(k): v for k, v in skeleton_files().items()}})
    art3 = hero_art()
    a, logs, warns, probs = map_build(g, tcf.spec(), fs1, art3)
    unif = [r for r in a[cf.UNIF] if r['uniform_name'].startswith(th.KEY)]
    check('a normal map set: the uniforms wear <key>_general as before, no twin, no new files',
          unif and all(r['filename'] == th.KEY + '_general' for r in unif)
          and not any(r['variant_name'].endswith(('_s2', '_hu1s')) for r in a['variants']) and art3 == hero_art())


def t_twin():
    f = tc.Files(skeleton_files({BOW: b'RMV2'}))
    art = own_files()
    rows = {'variants': [{'variant_name': KEY + '_general', 'variant_filename': KEY, 'scale': '1.05',
                          'low_poly_filename': STANDIN}]}
    name, note = s2fit.twin(f, art, rows, KEY + '_general', s2fit.BIG)
    check('twin(): to an s2 set, <variant>_s2 with the fitted look and stand-in, a note',
          name == KEY + '_general_s2' and note and rows['variants'][-1]['low_poly_filename'] == STANDIN + '_s2'
          and s2fit.definition_path(name) in art, str(rows['variants'][-1]))
    n = len(rows['variants'])
    check('twin(): asked again, the same twin (made once)', s2fit.twin(f, art, rows, KEY + '_general', s2fit.BIG)[0] == name
          and len(rows['variants']) == n)
    check('twin(): to a soldier-skeleton set, the variant itself', s2fit.twin(f, art, rows, KEY + '_general', 'humanoid01s')
          == (KEY + '_general', None))
    # a general whose battle look is the fitted one (a chariot general) on a soldier-skeleton map set: back to as made
    name2, note2 = s2fit.twin(f, art, rows, name, 'humanoid01s')
    back = art.get(s2fit.definition_path(name2), b'')
    check('twin(): a fitted look on a humanoid01s set -> <variant>_hu1s on the model as made',
          name2 == name + '_hu1s' and b'_body.wsmodel' in back and b'_s2' not in back
          and rows['variants'][-1]['low_poly_filename'] == STANDIN, str(note2))
    check('twin(): no art files or no skeleton: the variant itself', s2fit.twin(f, None, rows, name, 'humanoid01s')[0] == name
          and s2fit.twin(f, art, rows, name, None)[0] == name)


# ---------------------------------------------------------------- 6. the general's clips

def clip(skel='humanoid01', frames=3, drop_cloth_t=False):
    bones = BONES[skel]
    fr = [{i: ((local_t(b, skel)[0], local_t(b, skel)[1] + 0.01 * k, local_t(b, skel)[2]),
               (0.0, 0.0, 0.1 * k, 1.0)) for i, (b, _p) in enumerate(bones)} for k in range(frames)]
    data = bytearray(uanim._write_anim(skel, bones, fr, 20))
    if drop_cloth_t:   # CA's way: no translation for the cloth bones (the game takes the skeleton's)
        lay = s2fit._clip_layout(bytes(data))
        for i, (b, _p) in enumerate(bones):
            if b.startswith(('cape_', 'skirt_')):
                struct.pack_into('<i', data, lay[2] + 4 * i, -1)
    return bytes(data)


def t_clips():
    h, s2 = SK('humanoid01'), SK(s2fit.BIG)
    data = clip()
    new, changed = s2fit.fix_clip(data, h, s2)
    want = sorted(b for b in h['bones'] if np.abs(np.array(h['local'][h['index'][b]][0])
                                                  - np.array(s2['local'][s2['index'][b]][0])).max() > 1e-6)
    check('fix_clip(): a humanoid01 clip (every bone keyed, as the add-on writes): the cloth bones whose own '
          'translation differs on s2 (in the fakes skirt_front_left/right_1 and cape_1; 9 on the real skeletons)',
          sorted(changed) == want == ['cape_1', 'skirt_front_left_1', 'skirt_front_right_1'] and len(new) == len(data),
          str(changed))
    a, b = tw_anim.read(data), tw_anim.read(new)
    fa, fb = list(tw_anim.frames(a)), list(tw_anim.frames(b))
    ok_cloth = all(np.allclose(fb[k][i][0], s2['local'][s2['index'][n]][0], atol=1e-6)
                   for k in range(len(fb)) for i, (n, _p) in enumerate(BONES['humanoid01']) if n in want)
    ok_rest = all(fa[k][i] == fb[k][i] for k in range(len(fa)) for i, (n, _p) in enumerate(BONES['humanoid01'])
                  if n not in want)
    ok_rot = all(fa[k][i][1] == fb[k][i][1] for k in range(len(fa)) for i in range(len(BONES['humanoid01'])))
    check('their translations become s2\'s own in every frame; every other bone, and every turn, untouched',
          ok_cloth and ok_rest and ok_rot)
    check('fix_clip(): a clip without cloth translations (CA\'s way): unchanged',
          s2fit.fix_clip(clip(drop_cloth_t=True), h, s2) == (None, []))
    f = tc.Files(skeleton_files())
    own = {'animations/battle/humanoid01/k_general/k_general_walk.anim': data,
           'animations/battle/humanoid01/k_general/k_general_walk.anm.meta': b'meta',
           'animations/battle/humanoid01/k_general/k_general_stand.anim': clip(drop_cloth_t=True)}
    keep = dict(own)
    check('fix_clips(): his own clips: 1 changed, the timing file and a CA-like clip untouched',
          s2fit.fix_clips(f, own) == (1, want) and own['animations/battle/humanoid01/k_general/k_general_walk.anim'] != data
          and all(own[k] == keep[k] for k in keep if not k.endswith('walk.anim')))
    check('fix_clips(): no s2 skeleton: None (the caller keeps the warning)',
          s2fit.fix_clips(tc.Files(skeleton_files(without=(s2fit.BIG,))), dict(keep)) is None)

    class T:
        entries = {'hu1s2_warlord_axe_and_shield': {'skeleton': 'humanoid01s2'}, 'hu1_gen': {'skeleton': 'humanoid01s'}}
    own, notes, warns = dict(keep), [], []
    ganim._skeleton_warning(T, 'k', 'hu1s2_warlord_axe_and_shield', warns, f, own, notes)
    check('general_anim on an s2 table: a note (CA\'s s2 tables play soldier clips too), no warning, his clips fixed',
          not warns and notes and 'bigger general skeleton' in notes[0] and 'same way' in notes[0]
          and own != keep, str(notes))
    own, notes, warns = dict(keep), [], []
    ganim._skeleton_warning(T, 'k', 'hu1s2_warlord_axe_and_shield', warns)
    check('general_anim called as before: the old warning', warns and 'stretched' in warns[0])
    own, notes, warns = dict(keep), [], []
    ganim._skeleton_warning(T, 'k', 'hu1_gen', warns, f, own, notes)
    check('general_anim on a soldier table: nothing', not warns and not notes and own == keep)


# ---------------------------------------------------------------- 7. CA's real files

def real_files():
    root = REAL2

    class F:
        def exists(self, p):
            return os.path.isfile(os.path.join(root, norm(p)))

        def read(self, p):
            return open(os.path.join(root, norm(p)), 'rb').read()
    return F()


def t_real():
    sk = os.path.join(REAL2, 'animations', 'skeletons', 'humanoid01s2.anim')
    if not os.path.isfile(sk):
        skip('real files', f'{REAL2} not found (set TW_CA_REAL2)')
        return
    f = real_files()
    h, s, s2 = (s2fit.skeleton(f, n) for n in ('humanoid01', 'humanoid01s', s2fit.BIG))
    check('real: 72 / 75 / 97 bones with the game\'s names and order (as the fakes)',
          [h['bones'], s['bones'], s2['bones']] == [[b for b, _ in BONES[k]] for k in ('humanoid01', 'humanoid01s', s2fit.BIG)]
          and [h['parents'], s['parents'], s2['parents']] == [[p for _, p in BONES[k]] for k in ('humanoid01', 'humanoid01s', s2fit.BIG)])
    body = [b for b in s['bones'] if not s2fit.cloth(b)]
    d = max(np.abs(s['world'][s['index'][b]] - s2['world'][s2['index'][b]]).max() for b in body)
    check('real: s2 is NOT bigger: every body bone\'s rest pose equals the soldier\'s (largest difference in m)',
          d < 1e-5, f'{d:.2e}')
    check('real: only the 12 cape and kilt bones sit elsewhere', s2fit.moved(s, s2) == MOVED_S,
          str(sorted(s2fit.moved(s, s2))))
    inv = open(os.path.join(REAL2, 'animations/skeletons/humanoid01s2.bone_inv_trans_mats'), 'rb').read()
    check('real: its .bone_inv_trans_mats has 97 bones too', struct.unpack_from('<ii', inv, 0)[1] == 97)
    new, facts = s2fit.fit_model(model(), s, s2)
    check('real skeletons: a cape-and-kilt model fitted with its bones kept by name', names_of(new) == names_of(model()),
          str(facts))
    # CA's animation tables: every s2 table plays soldier clips
    ap = os.path.join(REAL2, 'animations/animation_tables/animation_tables.animpack')
    if os.path.isfile(ap):
        pack = uanim.read_animpack(open(ap, 'rb').read())
        _v, entries = uanim.read_bin(pack['animations/animation_tables/animation_tables.bin'])
        big = [e for e in entries if e['skeleton'] == s2fit.BIG]
        c = collections.Counter()
        for e in big:
            fr = uanim.read_frg(pack[f"animations/animation_tables/{e['name']}.frg"])
            c.update(r['skeleton'] for r in fr['rows'] if r['slot'] != 0)
        check('real: CA\'s s2 tables (32, incl. hu1s2_wm_chariot01_spear / _sword_and_bow) play only humanoid01 / '
              'humanoid01s clips', len(big) == 32 and set(c) <= {'humanoid01', 'humanoid01s'}
              and {'hu1s2_wm_chariot01_spear', 'hu1s2_wm_chariot01_sword_and_bow'} <= {e['name'] for e in big}, str(c))
    else:
        skip('real tables', 'animation_tables.animpack not found')
    bins = glob.glob(os.path.join(REAL2, 'animations/campaign/database/bin/*.bin'))
    if bins:
        n, other = 0, set()
        for b in bins:
            st = cf.read_cam_bin(open(b, 'rb').read())
            if st['skeleton'] == s2fit.BIG:
                n += 1
                other |= {c.split('/')[2] for c in cf.cam_clips(st) if c.startswith('animations/battle/')}
        check('real: CA\'s s2 campaign map sets play soldier clips too (battle/humanoid01/...)',
              n >= 1 and other <= {'humanoid01', 'humanoid01s'}, f'{n} sets, {sorted(other)}')
    # a real chariot general's look with the user's model in it: only the user's model is swapped
    look = os.path.join(REAL2, 'variantmeshes/variantmeshdefinitions/phar_main_bodyguard_hero_hitt_gen_chariot_bowman.variantmeshdefinition')
    if os.path.isfile(look):
        art = own_files(standin=False)
        wsm = f'{BASE}/{KEY}_body.wsmodel'
        text, _ = ua.make_definition(open(look, 'rb').read(), wsm, 'whole', keep_decals=True)
        r = s2fit.fit_look(f, art, text)
        ca_models = lambda t: sorted(m for m in __import__('re').findall(r'model="([^"]+)"', t) if KEY not in m)
        check('real Hittite general look: your model swapped for the fitted copy, every CA part (bows, arrow) kept',
              r['text'] and f'{KEY}_body_s2.wsmodel' in r['text'] and ca_models(r['text']) == ca_models(text)
              and ca_models(text), str(ca_models(text))[:200])
    # an add-on clip (every bone keyed) and a CA clip
    mine = sorted(glob.glob('/home/claude/mixsws/out/anims/pharaoh/*.anim'))[:1]
    if mine:
        data = open(mine[0], 'rb').read()
        new, changed = s2fit.fix_clip(data, h, s2)
        check('real skeletons, an add-on clip: the 9 cloth bones get s2\'s own lengths',
              sorted(changed) == sorted(MOVED_S - {'skirt_front_0', 'skirt_front_1', 'skirt_front_2'}), str(changed))
    cas = sorted(glob.glob('/home/claude/ca_samples/animations/battle/humanoid01/sword_and_shield/**/*.anim', recursive=True))[:3]
    if cas:
        ok = all(s2fit.fix_clip(open(p, 'rb').read(), h, s2)[1] == [] for p in cas)
        check('real CA clips: no cloth translations, so nothing to change (CA leaves those to the skeleton)', ok)


if __name__ == '__main__':
    for fn in (t_skeletons, t_fit_model, t_looks, t_hero, t_chariot, t_map, t_twin, t_clips, t_real):
        try:
            fn()
        except Exception as e:   # a crash is a FAIL with its reason, the other parts still run
            import traceback
            traceback.print_exc()
            check(f'{fn.__name__} ran without an error', False, repr(e))
    print(f'{sum(RESULTS)} of {len(RESULTS)} checks passed')
    sys.exit(0 if all(RESULTS) else 1)
