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


def main():
    tmp = tempfile.mkdtemp(prefix='chariotbody_')
    try:
        t_describe()
        t_copy_for_blender(tmp)
        t_build(tmp)
        t_refusals(tmp)
        t_off()
        t_pack_rows(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'{sum(RESULTS)}/{len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == '__main__':
    main()
