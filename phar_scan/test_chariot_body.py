"""Self-test of unit_chariot_body.py (roadmap D10 P3, part P0: your own chariot body on CA's chariot skeleton).

Written 8 Dec 2026 by a separate AI (Claude, builder "chariotbody"), not by this toolkit's author. Pure Python with a
fake game: the rows are shaped by schema_ph_dyn.ron (battlefield_engines v19, warscape_animated, warscape_animated_lod;
their real rows are only in data.pack), the files by the pack index (warmachines/chariot/<folder>/<model>.rigid_model_v2,
tech/<model>.anim + .bone_inv_trans_mats with 35 bones, _destroyed and _destruct models). The CA model and the "user's"
model are small weighted2 RMV2 files made here; the Blender side (Export Chariot Body) is kit check 38.

    py test_chariot_body.py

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
import tw_anim   # noqa: E402
import unit_creator as uc   # noqa: E402
import unit_chariot_body as cb   # noqa: E402
from assets import norm   # noqa: E402

RESULTS = []
SRC, GEN, FOOT = 'phar_main_nat_low_egyptian_chariots', 'phar_main_bodyguard_can_bay_chariot_bow_medium', 'phar_main_nat_royal_khopesh_guards'
ENG, WA = 'phar_main_egy_seneny_light_chariots', 'phar_main_egy_seneny_chariot_01'
FOLDER = 'warmachines/chariot/phar_main_egy_seneny_chariot'
MODEL = f'{FOLDER}/phar_main_egy_seneny_chariot_01.rigid_model_v2'
TECH = f'{FOLDER}/tech/phar_main_egy_seneny_chariot_01'
KEY, MOD = 'my_mod_sun_chariots', 'my_mod'
SKEL = 'tombchariot01'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


class G:
    def __init__(self, tables, broken=()):
        self.t, self.broken = tables, set(broken)

    def table(self, t):
        if t in self.broken:
            raise ValueError(f'{t}: unknown table version 20')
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


# ---------------------------------------------------------------- fake CA files

BONES = (['animroot', 'root', 'pivot_0', 'wheel_left_0', 'wheel_right_0'] + [f'ap_crewposition_{i}' for i in range(3)]
         + ['ap_draughtposition_0', 'ap_draughtposition_1'] + [f'chassis_{i}' for i in range(25)])


def skeleton_anim(bones=BONES, name=SKEL):
    """A skeleton file as CA's: version 7, two frames, every bone per frame (anim_export.write_anim's layout)."""
    def s(x):
        b = x.encode()
        return struct.pack('<h', len(b)) + b
    nb = len(bones)
    out = [struct.pack('<IIf', 7, 1, 20.0), s(name), struct.pack('<I', 0), struct.pack('<f', 0.05), struct.pack('<I', nb)]
    for i, b in enumerate(bones):
        out += [s(b), struct.pack('<i', -1 if i == 0 else (0 if i == 1 else 1))]
    out += [struct.pack(f'<{nb}i', *range(nb)), struct.pack(f'<{nb}i', *range(nb)), struct.pack('<II', 0, 0),
            struct.pack('<iii', nb, nb, 2)]
    for _ in range(2):
        out.append(struct.pack(f'<{3 * nb}f', *([0.0] * 3 * nb)))
        out.append(struct.pack(f'<{4 * nb}h', *([0, 0, 0, 32767] * nb)))
    return b''.join(out)


def bitm(n):
    return struct.pack('<II', 1, n) + b'\0' * 48 * n


def model(skeleton=SKEL, top_bone=4, lods=(30.0, 80.0, 250.0), scale=1.0, tris=12):
    m = rmv2.Model(version=7, skeleton=skeleton)
    for i, d in enumerate(lods):
        lod = rmv2.Lod(distance=d, level=i, quality=2 if i == 0 else 0, pad=b'\0\0\0')
        p = rmv2.Part(material_type=rmv2.MATERIAL_WEIGHTED, shader_name=b'default_dry\0')
        p.material = rmv2.Material(vertex_type=rmv2.VERTEX_WEIGHTED2, name='chariot_part1')
        p.material.textures = [(rmv2.TEX_DIFFUSE, f'{FOLDER}/tex/phar_main_egy_seneny_chariot_01_diffuse.dds'),
                               (rmv2.TEX_NORMAL, f'{FOLDER}/tex/phar_main_egy_seneny_chariot_01_normal.dds')]
        n = 3 * max(1, tris >> i)
        v = np.zeros(n, rmv2.VERTEX_DTYPES[rmv2.VERTEX_WEIGHTED2])
        v['pos'][:, 0] = (np.arange(n) * 0.01 * scale).astype(np.float16)
        v['bone'][:, 0] = np.arange(n) % (top_bone + 1)
        v['weight'][:, 0] = 255
        p.vertices, p.indices = v, np.arange(n, dtype='<u2')
        lod.parts.append(p)
        m.lods.append(lod)
    return rmv2.write(m)


def game_files(extra=None, drop=()):
    d = {MODEL: model(), TECH + '.anim': skeleton_anim(), TECH + '.bone_inv_trans_mats': bitm(len(BONES)),
         f'{FOLDER}/phar_main_egy_seneny_chariot_01_destroyed.rigid_model_v2': b'RMV2',
         f'{FOLDER}/phar_main_egy_seneny_chariot_01_destruct.rigid_model_v2': b'RMV2',
         f'{FOLDER}/phar_main_egy_seneny_chariot_01_destruct.anim': b'anim',
         f'{FOLDER}/tex/phar_main_egy_seneny_chariot_01_diffuse.dds': b'DDS diffuse'}
    d.update(extra or {})
    for k in drop:
        d.pop(k, None)
    return Files(d)


# ---------------------------------------------------------------- fake rows (every field of the schema's latest layout)

def engine(key=ENG, model_key=WA, **kw):
    r = {'destroyed_model': f'{FOLDER}/phar_main_egy_seneny_chariot_01_destroyed.rigid_model_v2',
         'destruction_animation': '', 'engine_type': 'Generic_No_Crew_Rotate', 'gun_animation_table': 'wm_tomb_chariot01',
         'key': key, 'missile_weapon': '', 'model': model_key, 'battle_entity': 'phar_chariot_medium',
         'asset_folder': FOLDER, 'variant': '', 'draught_attachment_point': 'ap_draughtposition', 'tech_folder': '',
         'rider_attachment_point': '', 'first_person': '',
         'destruct_model': f'{FOLDER}/phar_main_egy_seneny_chariot_01_destruct.rigid_model_v2',
         'destruct_anim': f'{FOLDER}/phar_main_egy_seneny_chariot_01_destruct.anim', 'destruct_meta': ''}
    r.update(kw)
    return r


def game(lod_rows=None, **over):
    t = {
        'main_units': [{'unit': SRC, 'land_unit': SRC, 'caste': 'chariot', 'num_men': 56},
                       {'unit': GEN, 'land_unit': GEN, 'caste': 'lord', 'num_men': 56},
                       {'unit': FOOT, 'land_unit': FOOT, 'caste': 'melee_infantry', 'num_men': 120}],
        'land_units': [{'key': SRC, 'engine': ENG, 'num_engines': 28, 'mount': 'phar_gen_egy_horse_medium',
                        'num_mounts': 2, 'articulated_record': 'phar_chariot_medium', 'officers': SRC},
                       {'key': GEN, 'engine': ENG, 'num_engines': 28, 'mount': 'phar_gen_egy_horse_medium',
                        'num_mounts': 2, 'articulated_record': 'phar_chariot_medium', 'officers': GEN},
                       {'key': FOOT, 'engine': '', 'num_engines': 0, 'mount': '', 'num_mounts': 0,
                        'articulated_record': '', 'officers': FOOT}],
        'battlefield_engines': [engine()],
        'warscape_animated': [{'key': WA, 'texture_filename_base': '', 'category': 'war_machine'}],
        'warscape_animated_lod': lod_rows if lod_rows is not None else [
            {'key': f'{WA}_lod0', 'filename': MODEL.replace('/', '\\'), 'range': 60.0, 'animated': WA},
            {'key': f'{WA}_lod1', 'filename': MODEL[:-len('.rigid_model_v2')], 'range': 1000.0, 'animated': WA}],
    }
    t.update(over)
    return G(t)


def unit_rows(g, src=SRC, key=KEY):
    m = dict(next(r for r in g.t['main_units'] if r['unit'] == src), unit=key, land_unit=key)
    return {'main_units': [m], 'land_units': [dict(next(r for r in g.t['land_units'] if r['key'] == src), key=key)]}


def user_folder(tmp, data=None, man=None, name='my_chariot'):
    d = os.path.join(tmp, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f'{name}.rigid_model_v2'), 'wb') as f:
        f.write(data if data is not None else model(scale=1.1, tris=16))
    m = {'model': f'{name}.rigid_model_v2', 'ca_model': MODEL, 'skeleton': SKEL, 'model_skeleton': SKEL,
         'bones': len(BONES), 'lods': []}
    m.update(man or {})
    with open(os.path.join(d, f'{name}_chariot.json'), 'w', encoding='utf-8') as f:
        json.dump(m, f)
    return d


def spec(folder, src=SRC, key=KEY):
    return {'clone_from': src, 'key': key, 'name': 'Sun Chariots', 'chariot_body': {'folder': folder}}


def run(g, s, rows, files=None):
    log, warns = {}, []
    out = cb.apply(g, files or game_files(), s, rows, MOD, log, warns)
    return out, log, warns


def problem(g, s, rows, files=None):
    try:
        run(g, s, rows, files)
    except uc.Problem as e:
        return str(e)
    return None


# ---------------------------------------------------------------- tests

def t_describe():
    d = cb.describe(game(), game_files(), SRC)
    check('read-out: engine, model row and file, both detail-level rows', d.get('engine') == ENG and d.get('model') == MODEL
          and len(d.get('models', [])) == 2 and all(m['found'] for m in d['models']), str({k: d.get(k) for k in ('engine', 'model', 'error')}))
    check('read-out: tech skeleton, 35 bones, crew and horse attach points', d['tech'] == TECH + '.anim' and d['bones'] == 35
          and d['skeleton'] == SKEL and d['attach'][:2] == ['ap_crewposition_0', 'ap_crewposition_1'] and len(d['attach']) == 5,
          f"{d['bones']} bones, attach {d['attach']}")
    check('read-out: model header (skeleton name, 3 detail levels), wreck and break-up', d['model_skeleton'] == SKEL
          and [l['distance'] for l in d['lods']] == [30.0, 80.0, 250.0] and d['wreck'].endswith('_destroyed.rigid_model_v2')
          and d['break_up'].endswith('_destruct.rigid_model_v2'), f"{d['lods']}, {d['wreck']}, {d['break_up']}")
    d2 = cb.describe(game(), game_files(), FOOT)
    check('read-out: a foot unit has no chariot (said, not a crash)', 'no chariot' in d2.get('error', ''), d2.get('error'))
    d3 = cb.describe(G(game().t, broken=('warscape_animated_lod',)), game_files(), SRC)
    check('read-out: an unreadable table is said, not a crash', 'could not be read' in d3.get('error', ''), d3.get('error'))
    d4 = cb.describe(game(), game_files(drop=(TECH + '.anim',)), SRC)
    check('read-out: a missing skeleton file is a warning', any('skeleton' in w for w in d4['warnings']), str(d4['warnings']))
    # the bone count from a .bone_inv_trans_mats size, as measured on CA's files
    check('bone counts from file sizes: 1,688 -> 35, 3,464 -> 72, 344 -> 7, 8 -> 0', [cb._bones_from_size(n) for n in
          (1688, 3464, 344, 8, 1736)] == [35, 72, 7, 0, 36])


def t_copy_for_blender(tmp):
    folder = os.path.join(tmp, 'copy')
    res = cb.copy_for_blender(game(), game_files(), SRC, folder)
    man = json.load(open(os.path.join(folder, 'chariot.json'), encoding='utf-8'))
    ok = (os.path.isfile(os.path.join(folder, man['file'])) and os.path.isfile(os.path.join(folder, man['tech']))
          and man['model'] == MODEL and man['bones'] == 35 and man['engine'] == ENG
          and list(man['textures'].values()) == ['tex/phar_main_egy_seneny_chariot_01_diffuse.dds'])
    check('Copy chariot for Blender: model, tech skeleton, found textures, chariot.json', ok,
          f"{res['files']} files, notes {res['notes']}")
    check('Copy chariot for Blender: a texture not in the packs is a note', any('normal.dds' in n for n in res['notes']),
          str(res['notes']))
    a = tw_anim.read(open(os.path.join(folder, man['tech']), 'rb').read())
    check('Copy chariot for Blender: the skeleton copy reads back (35 bones, 2 frames)', len(a['bones']) == 35
          and len(a['parts'][0][1]) == 2)


def t_build(tmp):
    g = game()
    before = copy.deepcopy(g.t)
    rows = unit_rows(g)
    out, log, warns = run(g, spec(user_folder(tmp)), rows)
    base = f'warmachines/chariot/{MOD}/{KEY}'
    check('build: your model and byte copies of CA\'s tech skeleton under the unit key',
          set(out) == {f'{base}/{KEY}.rigid_model_v2', f'{base}/tech/{KEY}.anim', f'{base}/tech/{KEY}.bone_inv_trans_mats'}
          and out[f'{base}/tech/{KEY}.anim'] == game_files().read(TECH + '.anim'), str(sorted(out)))
    e = rows['battlefield_engines'][0]
    ca = g.t['battlefield_engines'][0]
    same = {k for k in ca if k not in ('key', 'model', 'asset_folder')}
    check('build: engine row = CA\'s with model and asset folder ours; wreck, break-up, attach, table, entity kept',
          e['key'] == KEY and e['model'] == KEY and e['asset_folder'] == base and all(e[k] == ca[k] for k in same)
          and set(e) == set(ca), str({k: e[k] for k in ('key', 'model', 'asset_folder', 'destruct_model')}))
    lr = rows['warscape_animated_lod']
    check('build: model rows copied, filename -> ours in CA\'s own spelling (backslashes / no ending kept)',
          [r['key'] for r in lr] == [f'{KEY}_0', f'{KEY}_1'] and all(r['animated'] == KEY for r in lr)
          and lr[0]['filename'] == f'{base}/{KEY}.rigid_model_v2'.replace('/', '\\')
          and lr[1]['filename'] == f'{base}/{KEY}' and [r['range'] for r in lr] == [60.0, 1000.0]
          and rows['warscape_animated'] == [dict(g.t['warscape_animated'][0], key=KEY)], str(lr))
    check('build: the copied unit drives it (land_units.engine)', rows['land_units'][0]['engine'] == KEY)
    check('build: CA\'s rows unchanged', g.t == before)
    check('build: the note says what stays CA\'s', any('Chariot body' in n and 'phar_chariot_medium' in n for n in log['notes']),
          str(log.get('notes')))
    check('build: a bigger model (16 tris against 12) is fine; no warnings under 1.5x', not warns, str(warns))
    # tech_folder naming CA's tech folder moves with it
    g2 = game(battlefield_engines=[engine(tech_folder=FOLDER + '/tech/')])
    rows2 = unit_rows(g2)
    run(g2, spec(user_folder(tmp, name='b')), rows2)
    check('build: a tech_folder naming CA\'s folder is moved to ours', rows2['battlefield_engines'][0]['tech_folder']
          == f'{base}/tech')


def t_refusals(tmp):
    g = game()
    p = problem(g, spec(user_folder(tmp, model(skeleton='humanoid01s'), name='r1')), unit_rows(g))
    check('refused: a model on another skeleton', p and 'skeleton' in p and 'Copy chariot for Blender' in p, p)
    p = problem(g, spec(user_folder(tmp, model(top_bone=35), name='r2')), unit_rows(g))
    check('refused: a bone index past the 35 bones', p and 'bone 35' in p, p)
    p = problem(g, spec(user_folder(tmp, man={'bones': 30}, name='r3')), unit_rows(g))
    check('refused: made on a 30-bone skeleton', p and '30-bone' in p, p)
    p = problem(g, spec(user_folder(tmp, name='r4'), src=GEN), unit_rows(g, src=GEN))
    check("refused: a general's chariot (later)", p and "general's chariot" in p, p)
    p = problem(g, spec(user_folder(tmp, name='r5'), src=FOOT), unit_rows(g, src=FOOT))
    check('refused: a unit without a chariot', p and 'no chariot' in p, p)
    g2 = game(battlefield_engines=[engine(), engine(key=KEY)])
    p = problem(g2, spec(user_folder(tmp, name='r6')), unit_rows(g2))
    check('refused: the engine key is taken', p and 'battlefield engines record' in p, p)
    g3 = game(lod_rows=[{'key': 'a', 'filename': MODEL, 'range': 60.0, 'animated': WA},
                        {'key': 'b', 'filename': 'some_billboard.png', 'range': 900.0, 'animated': WA}])
    p = problem(g3, spec(user_folder(tmp, name='r7')), unit_rows(g3))
    check('refused: a model row that is not a model file (no guessing)', p and 'not a model file' in p, p)
    p = problem(game(warscape_animated=[]), spec(user_folder(tmp, name='r8')), unit_rows(g))
    check('refused: the engine\'s model key not in warscape_animated', p and 'warscape_animated' in p, p)
    empty = os.path.join(tmp, 'empty')
    os.makedirs(empty, exist_ok=True)
    p = problem(g, spec(empty), unit_rows(g))
    check('refused: a folder without Export Chariot Body\'s output', p and 'Export Chariot Body' in p, p)
    rows = unit_rows(g)
    w = run(g, spec(user_folder(tmp, model(tris=64), name='r9')), rows)[2]
    check('warned: over 1.5x CA\'s triangles up close', any('triangles' in x for x in w), str(w))


def t_off():
    g = game()
    rows = unit_rows(g)
    before = copy.deepcopy(rows)
    out = cb.apply(g, game_files(), {'clone_from': SRC, 'key': KEY, 'name': 'x'}, rows, MOD, {}, [])
    out2 = cb.apply(g, game_files(), {'clone_from': SRC, 'key': KEY, 'name': 'x', 'chariot_body': {'folder': ' '}}, rows,
                    MOD, {}, [])
    check('off: no chariot_body (or an empty folder) changes nothing', out == {} and out2 == {} and rows == before)


def t_pack_rows(tmp):
    """The new rows write and read back with the game's table layouts (schema_ph_dyn.ron, latest versions)."""
    path = next((p for p in (os.path.join(HERE, 'schema_ph_dyn.ron'),
                             '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/schema_ph_dyn.ron') if os.path.isfile(p)), None)
    if not path:
        print('[SKIP] pack rows: schema_ph_dyn.ron not found')
        return
    import ron
    import dbcodec
    defs = ron.load(path)['definitions']
    g = game()
    rows = unit_rows(g)
    run(g, spec(user_folder(tmp, name='pk')), rows)
    for t in ('battlefield_engines', 'warscape_animated', 'warscape_animated_lod'):
        d = max(defs[t + '_tables'], key=lambda v: v['version'])
        fields = [(f['name'], f['field_type']) for f in d['fields']]
        missing = [n for n, _ in fields if any(n not in r for r in rows[t])]
        back = dbcodec.decode(dbcodec.encode({'version': d['version'], 'fields': fields, 'rows': rows[t]}), defs, t)['rows']
        same = all(b.get(n) == r.get(n) for b, r in zip(back, rows[t]) for n, ft in fields if not ft.startswith('F'))
        check(f'pack rows: {t} (version {d["version"]}) has every field and reads back',
              not missing and same and len(back) == len(rows[t]), f'missing {missing}' if missing else '')


# ---------------------------------------------------------------- round 8 (separate AI, builder "chariottex"):
# your own textures (P0b), your own wreck (P1b), the wreck and break-up copied for Blender. Shapes as measured on CA's
# 48 wrecks: header "building", material 68, static 32-byte vertices; textures in slots 0/1/11/3 (+ gloss 12).
import unit_chariot_wreck as ucw   # noqa: E402

WRECK = f'{FOLDER}/phar_main_egy_seneny_chariot_01_destroyed.rigid_model_v2'
WTECH = f'{FOLDER}/tech/phar_main_egy_seneny_chariot_01_destroyed'
DESTRUCT = f'{FOLDER}/phar_main_egy_seneny_chariot_01_destruct'
REAL2 = '/home/claude/ca_real2/warmachines/chariot'


def static_model(skeleton='building', lods=(30.0, 1000.0), tex=None, mtype=68, vt=0):
    m = rmv2.Model(version=7, skeleton=skeleton)
    for i, d in enumerate(lods):
        lod = rmv2.Lod(distance=d, level=i, pad=b'\0\0\0')
        p = rmv2.Part(material_type=mtype, shader_name=b'default_dry\0')
        p.material = rmv2.Material(vertex_type=vt, name='wreck', texture_dir=f'{FOLDER}/tex/')
        p.material.textures = list(tex or [(0, f'{FOLDER}/tex/phar_main_egy_seneny_chariot_01_diffuse.dds')])
        p.raw_vertices, p.vertex_count = b'\0' * 32 * 3, 3
        p.indices = np.arange(3, dtype='<u2')
        lod.parts.append(p)
        m.lods.append(lod)
    return rmv2.write(m)


def own_tex(name='my_chariot'):
    return [(0, f'{name}_diffuse.dds'), (1, f'{name}_normal.dds'), (11, f'{name}_specular.dds'), (3, f'{name}_mask.dds'),
            (12, f'{FOLDER}/tex/phar_main_egy_seneny_chariot_01_gloss_map.dds')]


def dds(px=2048):
    return b'DDS ' + struct.pack('<7I', 124, 0xa1007, px, px, px * px, 1, 12) + b'\0' * 200


def model_tex(tex):
    """model() with the given texture slots in every part of every detail level."""
    m = rmv2.read(model(scale=1.1, tris=16))
    for l in m.lods:
        for p in l.parts:
            p.material.textures = list(tex)
            p.material._raw_names = None
    return rmv2.write(m)


def tex_folder(tmp, name, files=None, model_bytes=None, wreck=None, px=2048):
    tnames = [f'my_chariot_{k}.dds' for k in ('diffuse', 'specular', 'normal', 'mask')]
    d = user_folder(tmp, model_bytes if model_bytes is not None else model_tex(own_tex()),
                    man={'textures': {'sets': {'Mat': 'my_chariot'}, 'files': tnames if files is None else files,
                                      'size': px}}, name=name)
    for f in tnames:
        with open(os.path.join(d, f), 'wb') as fh:
            fh.write(dds(px))
    if wreck is not None:
        with open(os.path.join(d, f'{name}_destroyed.rigid_model_v2'), 'wb') as fh:
            fh.write(wreck)
        with open(os.path.join(d, f'{name}_destroyed.json'), 'w', encoding='utf-8') as fh:
            json.dump({'model': f'{name}_destroyed.rigid_model_v2', 'format': 'measured'}, fh)
    return d


def wreck_files(ca_wreck=None, **kw):
    extra = {WRECK: ca_wreck if ca_wreck is not None else static_model(lods=(30.0, 60.0, 120.0, 1000.0)),
             WTECH + '.anim': b'anim0', WTECH + '.bone_inv_trans_mats': struct.pack('<II', 1, 0),
             DESTRUCT + MODEL_EXT_: static_model(lods=(1000.0,)), DESTRUCT + '.anim': b'clip',
             f'{FOLDER}/tech/phar_main_egy_seneny_chariot_01_destruct.anim': b'skel26',
             f'{FOLDER}/tech/phar_main_egy_seneny_chariot_01_destruct.bone_inv_trans_mats': bitm(26)}
    extra.update(kw)
    return game_files(extra)


MODEL_EXT_ = '.rigid_model_v2'


def t_copy_extras(tmp):
    folder = os.path.join(tmp, 'copy8')
    cb.copy_for_blender(game(), wreck_files(), SRC, folder)
    man = json.load(open(os.path.join(folder, 'chariot.json'), encoding='utf-8'))
    want = {'wreck_file': 'phar_main_egy_seneny_chariot_01_destroyed.rigid_model_v2',
            'wreck_tech': 'tech/phar_main_egy_seneny_chariot_01_destroyed.anim',
            'break_up_file': 'phar_main_egy_seneny_chariot_01_destruct.rigid_model_v2',
            'break_up_anim_file': 'phar_main_egy_seneny_chariot_01_destruct.anim',
            'break_up_tech': 'tech/phar_main_egy_seneny_chariot_01_destruct.anim', 'break_up_meta': ''}
    got = {k: man.get(k) for k in want}
    ok = got == want and all(os.path.isfile(os.path.join(folder, v)) for v in want.values() if v) and os.path.isfile(
        os.path.join(folder, 'tech/phar_main_egy_seneny_chariot_01_destruct.bone_inv_trans_mats'))
    check('Copy chariot for Blender (round 8): CA\'s wreck, its skeleton, the break-up model, clip and skeleton too', ok,
          str(got))
    folder2 = os.path.join(tmp, 'copy8b')
    cb.copy_for_blender(game(), game_files(drop=(WRECK,)), SRC, folder2)
    man2 = json.load(open(os.path.join(folder2, 'chariot.json'), encoding='utf-8'))
    check('Copy chariot for Blender: a wreck not in the packs is left out (empty field), not a crash',
          man2['wreck_file'] == '' and man2['wreck_tech'] == '', str(man2.get('wreck_file')))


def t_textures(tmp):
    g = game()
    rows = unit_rows(g)
    out, log, warns = run(g, spec(tex_folder(tmp, 'tx')), rows)
    base = f'warmachines/chariot/{MOD}/{KEY}'
    texs = sorted(k for k in out if '/tex/' in k)
    check('own textures: the four DDS files go into the mod under the unit\'s tex/ folder',
          texs == sorted(f'{base}/tex/my_chariot_{k}.dds' for k in ('diffuse', 'specular', 'normal', 'mask')), str(texs))
    m = rmv2.read(out[f'{base}/{KEY}.rigid_model_v2'])
    paths = [(s, rmv2._cstr(t) if isinstance(t, bytes) else t) for l in m.lods for p in l.parts for s, t in p.material.textures]
    ok = all(t.startswith(f'{base}/tex/my_chariot_') for s, t in paths if s in (0, 1, 11, 3)) and \
        all(t.endswith('_gloss_map.dds') and t.startswith(FOLDER) for s, t in paths if s == 12) and \
        all(p.material.texture_dir == f'{base}/tex/' for l in m.lods for p in l.parts) and len(m.lods) == 3
    check('own textures: every part of every detail level names them (slots 0/1/11/3), gloss kept CA\'s, tex dir ours',
          ok, str(paths[:5]))
    check('own textures: the note says so', any('your textures (4 files)' in n for n in log['notes']), str(log['notes']))
    # CA's textures (no textures in the json): the model's bytes are not touched
    rows2 = unit_rows(g)
    data = model(scale=1.1, tris=16)
    out2 = run(g, spec(user_folder(tmp, data, name='tx0')), rows2)[0]
    check('CA\'s textures (default): no texture files, the model\'s bytes unchanged',
          not [k for k in out2 if '/tex/' in k] and out2[f'{base}/{KEY}.rigid_model_v2'] == data)
    d = tex_folder(tmp, 'tx1')
    os.remove(os.path.join(d, 'my_chariot_mask.dds'))
    p = problem(g, spec(d), unit_rows(g))
    check('refused: a texture the json lists is missing', p and 'my_chariot_mask.dds' in p, p)
    d = tex_folder(tmp, 'tx2')
    with open(os.path.join(d, 'my_chariot_normal.dds'), 'wb') as fh:
        fh.write(b'PNG not a dds')
    p = problem(g, spec(d), unit_rows(g))
    check('refused: a texture that is not a DDS', p and 'not a DDS' in p, p)
    p = problem(g, spec(tex_folder(tmp, 'tx3', model_bytes=model_tex(own_tex('other')))), unit_rows(g))
    check('refused: the model names a bare texture Export Chariot Body did not write', p and 'other_diffuse.dds' in p, p)
    w = run(g, spec(tex_folder(tmp, 'tx4', px=512)), unit_rows(g))[2]
    check('warned: a 512 px texture (CA\'s are 2048)', any('512 x 512' in x for x in w), str(w))


def t_wreck(tmp):
    g = game()
    base = f'warmachines/chariot/{MOD}/{KEY}'
    rows = unit_rows(g)
    mine = static_model(skeleton='', lods=(30.0, 60.0, 120.0, 1000.0), tex=own_tex())
    out, log, warns = run(g, spec(tex_folder(tmp, 'w1', wreck=mine)), rows, wreck_files())
    e = rows['battlefield_engines'][0]
    ours = f'{base}/{KEY}_destroyed.rigid_model_v2'
    check('own wreck: written under the unit key with byte copies of CA\'s 0-bone wreck skeleton',
          ours in out and out.get(f'{base}/tech/{KEY}_destroyed.anim') == b'anim0'
          and f'{base}/tech/{KEY}_destroyed.bone_inv_trans_mats' in out, str(sorted(out)))
    check('own wreck: the engine\'s destroyed_model points at it; break-up and the rest stay CA\'s',
          e['destroyed_model'] == ours and e['destruct_model'] == engine()['destruct_model']
          and e['destruct_anim'] == engine()['destruct_anim'], e['destroyed_model'])
    wm = rmv2.read(out[ours]) if ours in out else None
    check('own wreck: CA\'s header name given to it, and it wears your textures',
          wm is not None and wm.skeleton == 'building'
          and all(p.material.texture(0) == f'{base}/tex/my_chariot_diffuse.dds' for l in wm.lods for p in l.parts))
    check('own wreck: the note says so', any('your wreck' in n and 'building' in n for n in log['notes']), str(log['notes']))
    # CA's spelling of destroyed_model kept (backslashes, no ending)
    g2 = game(battlefield_engines=[engine(destroyed_model=WRECK[:-len(MODEL_EXT_)].replace('/', '\\'))])
    rows2 = unit_rows(g2)
    run(g2, spec(tex_folder(tmp, 'w2', wreck=mine)), rows2, wreck_files())
    check('own wreck: destroyed_model written in CA\'s own spelling', rows2['battlefield_engines'][0]['destroyed_model']
          == ours[:-len(MODEL_EXT_)].replace('/', '\\'), rows2['battlefield_engines'][0]['destroyed_model'])
    # CA's wreck is another kind of model: CA's stays, with a warning
    rows3 = unit_rows(g)
    out3, _l, w3 = run(g, spec(tex_folder(tmp, 'w3', wreck=mine)), rows3, wreck_files(ca_wreck=model()))
    check('own wreck: CA\'s wreck of another kind -> CA\'s stays, warned', ours not in out3
          and rows3['battlefield_engines'][0]['destroyed_model'] == WRECK and any("CA's wreck stays" in x for x in w3), str(w3))
    rows4 = unit_rows(g)
    out4, _l, w4 = run(g, spec(tex_folder(tmp, 'w4', wreck=mine)), rows4, wreck_files(ca_wreck=b'RMV2'))
    check('own wreck: CA\'s wreck unreadable -> CA\'s stays, warned', ours not in out4
          and any("can't be read" in x for x in w4), str(w4))
    rows5 = unit_rows(g)
    out5, _l, w5 = run(g, spec(tex_folder(tmp, 'w5', wreck=mine)), rows5, game_files(drop=(WRECK,)))
    check('own wreck: CA\'s wreck not in the packs -> CA\'s stays, warned', ours not in out5
          and any('not in the game' in x for x in w5), str(w5))
    d = user_folder(tmp, name='w6')
    with open(os.path.join(d, 'w6_destroyed.rigid_model_v2'), 'wb') as fh:
        fh.write(mine)
    with open(os.path.join(d, 'w6_destroyed.json'), 'w', encoding='utf-8') as fh:
        json.dump({'model': 'w6_destroyed.rigid_model_v2'}, fh)
    p = problem(g, spec(d), unit_rows(g), wreck_files())
    check('refused: a wreck naming your textures when the chariot has none of yours', p and 'my_chariot_diffuse.dds' in p, p)
    rows7 = unit_rows(g)
    out7 = run(g, spec(user_folder(tmp, name='w7')), rows7, wreck_files())[0]
    check('no wreck in the folder: CA\'s wreck, as before', rows7['battlefield_engines'][0]['destroyed_model'] == WRECK
          and not any('_destroyed' in k for k in out7))


class RealFiles:
    """The game's packs faked by CA's real chariot folders (ca_real2/warmachines/chariot/...)."""
    def __init__(self, root):
        self.root = root

    def _p(self, p):
        return os.path.join(self.root, *norm(p).split('/')[2:]) if norm(p).startswith('warmachines/chariot/') else ''

    def exists(self, p):
        return bool(self._p(p)) and os.path.isfile(self._p(p))

    def read(self, p):
        with open(self._p(p), 'rb') as f:
            return f.read()


def t_real(tmp):
    """CA's real chariots, wrecks and break-ups (skipped when the folder is missing; never in the repository)."""
    if not os.path.isdir(REAL2):
        print(f'[SKIP] real CA chariots: {REAL2} not found')
        return
    import tw_anim
    files = RealFiles(REAL2)
    n_rt, bad_rt, wrecks, kinds, fits, brk = 0, [], 0, set(), [], []
    for d in sorted(os.listdir(REAL2)):
        for f in sorted(os.listdir(os.path.join(REAL2, d))):
            if not f.endswith(MODEL_EXT_):
                continue
            path = os.path.join(REAL2, d, f)
            data = open(path, 'rb').read()
            try:
                m = rmv2.read(data)
            except Exception:
                continue
            n_rt += 1
            if rmv2.write(m) != data:
                bad_rt.append(f)
            if f.endswith('_destroyed' + MODEL_EXT_):
                wrecks += 1
                kinds |= {(p.material_type, p.material.vertex_type) for l in m.lods for p in l.parts}
                gp = f'warmachines/chariot/{d}/{f}'
                fit, notes = ucw.wreck_fits('k', files, {'wreck': gp}, data)
                fits.append(fit == data and not notes)
            if f.endswith('_destruct' + MODEL_EXT_):
                stem = f[:-len(MODEL_EXT_)]
                sk = os.path.join(REAL2, d, 'tech', stem + '.anim')
                if os.path.isfile(sk):
                    bones = len(tw_anim.read(open(sk, 'rb').read())['bones'])
                    mi = sorted({p.material.matrix_index for p in m.lods[0].parts})
                    brk.append((bones, [i for i in mi if i >= 0] == list(range(bones))))   # -1: a piece that stays
    check(f'real: every readable CA chariot model, wreck and break-up ({n_rt}) writes back byte for byte (the build '
          'rewrites texture paths through read/write)', n_rt > 0 and not bad_rt, str(bad_rt[:3]))
    check(f'real: all {wrecks} CA wrecks are static (material 68, layout 0) and each passes as "your wreck" against '
          'itself', wrecks > 0 and kinds == {(68, 0)} and all(fits), f'{kinds}, {fits.count(False)} refused')
    check(f'real: break-ups have a part per skeleton bone (matrix index 0..n-1; -1 stays put) on {sum(ok for _b, ok in brk)} of '
          f'{len(brk)} with a skeleton ({sorted({b for b, _ok in brk})} bones)', brk and all(ok for _b, ok in brk),
          str([b for b in brk if not b[1]][:3]))
    # textures pointed on a real wreck: only the texture paths change
    src = os.path.join(REAL2, 'phar_main_egy_seneny_chariot', 'phar_main_egy_seneny_chariot_01_destroyed.rigid_model_v2')
    if os.path.isfile(src):
        m = rmv2.read(open(src, 'rb').read())
        for l in m.lods:
            for p in l.parts:
                p.material.textures = [(s, t.rsplit('/', 1)[-1] if s in (0, 1, 11, 3) else t)
                                       for s, t in [(s, rmv2._cstr(t) if isinstance(t, bytes) else t)
                                                    for s, t in p.material.textures]]
                p.material._raw_names = None
        names = {t.lower(): f'warmachines/chariot/my_mod/k/tex/{t}' for l in m.lods for p in l.parts
                 for s, t in p.material.textures if s in (0, 1, 11, 3)}
        back = rmv2.read(ucw.point_textures('k', rmv2.write(m), names, 'warmachines/chariot/my_mod/k'))
        orig = rmv2.read(open(src, 'rb').read())
        same_v = all(a.raw_vertices == b.raw_vertices and a.material.transform == b.material.transform
                     for la, lb in zip(back.lods, orig.lods) for a, b in zip(la.parts, lb.parts))
        moved = all(p.material.texture(s).startswith('warmachines/chariot/my_mod/k/tex/') for l in back.lods
                    for p in l.parts for s in (0, 1, 11, 3))
        check('real: your texture names pointed on CA\'s Egyptian wreck: paths moved, vertices and pivots untouched',
              same_v and moved)
    # Copy chariot for Blender on a real chariot (rows faked, files real)
    if os.path.isdir(os.path.join(REAL2, 'phar_main_egy_seneny_chariot')):
        g = game()
        folder = os.path.join(tmp, 'real_copy')
        cb.copy_for_blender(g, files, SRC, folder)
        man = json.load(open(os.path.join(folder, 'chariot.json'), encoding='utf-8'))
        ok = all(man.get(k) and os.path.isfile(os.path.join(folder, man[k])) for k in
                 ('wreck_file', 'wreck_tech', 'break_up_file', 'break_up_anim_file', 'break_up_tech'))
        sk = tw_anim.read(open(os.path.join(folder, man['wreck_tech']), 'rb').read()) if ok else {}
        check('real: Copy chariot for Blender copies CA\'s Egyptian wreck (0-bone skeleton) and break-up', ok
              and len(sk.get('bones', [1])) == 0 and sk.get('skeleton') == 'building',
              str({k: man.get(k) for k in ('wreck_file', 'wreck_tech', 'break_up_file', 'break_up_anim_file')}))


def main():
    tmp = tempfile.mkdtemp(prefix='chariotbody_')
    try:
        t_describe()
        t_copy_for_blender(tmp)
        t_build(tmp)
        t_refusals(tmp)
        t_off()
        t_pack_rows(tmp)
        t_copy_extras(tmp)
        t_textures(tmp)
        t_wreck(tmp)
        t_real(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'{sum(RESULTS)}/{len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == '__main__':
    main()
