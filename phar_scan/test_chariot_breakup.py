"""Self-test of round 9 (builder "breakup"): your own chariot break-up in the build (unit_chariot_breakup.py, called
from unit_chariot_body.apply) and dressing a general's chariot crew (unit_chariot.apply with general_mounted.apply).

Written 8 Dec 2026 by a separate AI (Claude, builder "breakup"), not by this toolkit's author. Design:
docs/designs/breakup.md. Pure Python with the fakes of test_chariot_body.py (rows shaped by the schema, a CA-shaped
break-up made here: static parts, matrix index = bone, a clip read by tw_anim) and test_mountedgen.py (the Hittite and
Egyptian generals' chariots as read on the user's PC). Real-file checks on CA's 49 break-ups run when ca_real2 is on
this machine (TW_CA_REAL2, default /home/claude/ca_real2) and are skipped otherwise; no CA file is in the repository.
The Blender side (Break-up Pieces, Export Break-up) is kit check 48.

    py test_chariot_breakup.py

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
import unit_chariot_breakup as ucbu   # noqa: E402
import test_chariot_body as tcb   # noqa: E402  (fakes; its tests run only as a script)
import test_mountedgen as tm   # noqa: E402

RESULTS = []
EXT = '.rigid_model_v2'
DESTRUCT = tcb.DESTRUCT
REAL2 = os.environ.get('TW_CA_REAL2') or '/home/claude/ca_real2'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


# ---------------------------------------------------------------- fakes: CA's break-up and yours

def breakup_model(bones=(0, 1, 2, 3), skeleton='building', tex=None, mtype=68, vt=0):
    """A break-up as CA's: one static part per piece, matrix index = its bone, positions around the pivot."""
    m = rmv2.Model(version=7, skeleton=skeleton)
    lod = rmv2.Lod(distance=1000.0, level=0, quality=2, pad=b'\0\0\0')
    for b in bones:
        p = rmv2.Part(material_type=mtype, shader_name=b'default_dry\0')
        p.material = rmv2.Material(vertex_type=vt, name='building_piece01_destruct01_ani',
                                   texture_dir=f'{tcb.FOLDER}/tex/')
        p.material.textures = list(tex or [(0, f'{tcb.FOLDER}/tex/phar_main_egy_seneny_chariot_01_diffuse.dds')])
        p.material.matrix_index = b
        if vt == 0:
            p.raw_vertices, p.vertex_count = b'\0' * 32 * 3, 3
        else:
            v = np.zeros(3, rmv2.VERTEX_DTYPES[vt])
            v['weight'][:, 0] = 255
            p.vertices = v
        p.indices = np.arange(3, dtype='<u2')
        lod.parts.append(p)
    m.lods.append(lod)
    return rmv2.write(m)


def clip(n=4, frames=True):
    """A break-up clip as CA's (bones building_piece01_destruct01_anim, no parents): 2 frames, or empty."""
    if frames:
        return tcb.skeleton_anim(['building_piece01_destruct01_anim'] * n, 'building')   # (its parents are unused here)

    def s(x):
        b = x.encode()
        return struct.pack('<h', len(b)) + b
    out = [struct.pack('<IIf', 7, 1, 20.0), s('building'), struct.pack('<I', 0), struct.pack('<f', 0.0),
           struct.pack('<I', n)]
    for _ in range(n):
        out += [s('building_piece01_destruct01_anim'), struct.pack('<i', -1)]
    out += [struct.pack(f'<{n}i', *([-1] * n)), struct.pack(f'<{n}i', *([-1] * n)), struct.pack('<II', 0, 0),
            struct.pack('<iii', 0, 0, 0)]
    return b''.join(out)


def ca_files(model=None, anim=None, meta=None, **kw):
    """test_chariot_body's game files with CA's break-up (4 pieces, a 2-frame clip, its skeleton)."""
    extra = {DESTRUCT + EXT: model if model is not None else breakup_model(),
             DESTRUCT + '.anim': anim if anim is not None else clip(4),
             f'{tcb.FOLDER}/tech/phar_main_egy_seneny_chariot_01_destruct.anim': b'skel4',
             f'{tcb.FOLDER}/tech/phar_main_egy_seneny_chariot_01_destruct.bone_inv_trans_mats': tcb.bitm(4)}
    if meta is not None:
        extra[DESTRUCT + '.meta'] = meta
    extra.update(kw)
    return tcb.game_files(extra)


def user_breakup(tmp, name, data=None, man=None, folder=None, tex=False):
    """A chariot body folder (test_chariot_body's) with Export Break-up's output in it."""
    d = folder or (tcb.tex_folder(tmp, name) if tex else tcb.user_folder(tmp, name=name))
    with open(os.path.join(d, f'{name}_destruct{EXT}'), 'wb') as f:
        f.write(data if data is not None else breakup_model((0, 1, 2)))
    m = {'model': f'{name}_destruct{EXT}', 'ca_break_up': DESTRUCT + EXT,
         'ca_break_up_file': 'phar_main_egy_seneny_chariot_01_destruct' + EXT, 'bones': 4}
    m.update(man or {})
    with open(os.path.join(d, f'{name}_destruct.json'), 'w', encoding='utf-8') as f:
        json.dump(m, f)
    return d


BASE = f'warmachines/chariot/{tcb.MOD}/{tcb.KEY}'
OURS = f'{BASE}/{tcb.KEY}_destruct{EXT}'


def build(g, folder, files):
    rows = tcb.unit_rows(g)
    out, log, warns = tcb.run(g, tcb.spec(folder), rows, files)
    return rows['battlefield_engines'][0], out, log, warns


# ---------------------------------------------------------------- A: the break-up in the build

def t_used(tmp):
    g = tcb.game(); before = copy.deepcopy(g.t)
    e, out, log, warns = build(g, user_breakup(tmp, 'b1'), ca_files())
    check('your break-up: written under the unit key, with byte copies of CA\'s clip and break-up skeleton',
          OURS in out and out.get(f'{BASE}/{tcb.KEY}_destruct.anim') == clip(4)
          and out.get(f'{BASE}/tech/{tcb.KEY}_destruct.anim') == b'skel4'
          and f'{BASE}/tech/{tcb.KEY}_destruct.bone_inv_trans_mats' in out, str(sorted(k for k in out if 'destruct' in k)))
    check('your break-up: engine destruct_model and destruct_anim point at it; the wreck and the rest stay CA\'s',
          e['destruct_model'] == OURS and e['destruct_anim'] == f'{BASE}/{tcb.KEY}_destruct.anim'
          and e['destroyed_model'] == tcb.engine()['destroyed_model'] and e['destruct_meta'] == '', str(e))
    notes = ' | '.join(log['notes'])
    check('your break-up: the note says it breaks up into your 3 pieces with CA\'s clip, no warning',
          'breaks up into your 3 pieces' in notes and not any('break-up' in w for w in warns), notes[-200:])
    check('your break-up: CA\'s rows unchanged', g.t == before)
    m = rmv2.read(out[OURS])
    check('your break-up: its bytes are yours (header kept as CA\'s "building")', m.skeleton == 'building'
          and sorted(p.material.matrix_index for p in m.lods[0].parts) == [0, 1, 2])


def t_spelling_meta(tmp):
    raw = DESTRUCT.replace('/', '\\')
    g = tcb.game(battlefield_engines=[tcb.engine(destruct_model=raw, destruct_anim=raw + '.anim',
                                                 destruct_meta=raw + '.meta')])
    e, out, _l, _w = build(g, user_breakup(tmp, 'b2'), ca_files(meta=b'meta'))
    ob = OURS[:-len(EXT)].replace('/', '\\')
    check('spelling: destruct_model / _anim / _meta written the way CA\'s row writes them (backslashes, no ending)',
          e['destruct_model'] == ob and e['destruct_anim'] == ob + '.anim' and e['destruct_meta'] == ob + '.meta'
          and out.get(f'{BASE}/{tcb.KEY}_destruct.meta') == b'meta', str({k: e[k] for k in e if k.startswith('destruct')}))
    g2 = tcb.game()
    e2, out2, _l, _w = build(g2, user_breakup(tmp, 'b2b'), ca_files(meta=b'troy meta'))
    check('a .meta next to CA\'s clip (Troy) is copied; an empty destruct_meta stays empty',
          out2.get(f'{BASE}/{tcb.KEY}_destruct.meta') == b'troy meta' and e2['destruct_meta'] == '')


def t_misfits(tmp):
    g = tcb.game()
    cases = [
        ('a piece on bone 5, CA\'s clip flies 4', user_breakup(tmp, 'm1', data=breakup_model((0, 5))), ca_files(),
         'not one of the 4 pieces'),
        ('CA\'s clip is empty (13 chariots)', user_breakup(tmp, 'm2'), ca_files(anim=clip(4, frames=False)), 'is empty'),
        ('cut by another CA break-up', user_breakup(tmp, 'm3', man={'ca_break_up': 'warmachines/chariot/x/other_destruct'
                                                                                   + EXT}), ca_files(), 'cut by CA\'s pieces of other_destruct'),
        ('CA\'s break-up not in the packs', user_breakup(tmp, 'm4'), tcb.game_files(drop=(DESTRUCT + EXT,)),
         'not in the game\'s packs'),
        ('CA\'s clip not in the packs', user_breakup(tmp, 'm5'), tcb.game_files({DESTRUCT + EXT: breakup_model()},
                                                                                drop=(DESTRUCT + '.anim',)), 'clip'),
        ('your parts are skinned, not static', user_breakup(tmp, 'm6', data=breakup_model((0, 1), mtype=65, vt=3)),
         ca_files(), 'not the kind'),
        ('CA\'s break-up unreadable', user_breakup(tmp, 'm7'), ca_files(model=b'RMV2'), "can't be read"),
    ]
    for what, folder, files, words in cases:
        e, out, log, warns = build(g, folder, files)
        ok = OURS not in out and e['destruct_model'] == tcb.engine()['destruct_model'] and \
            e['destruct_anim'] == tcb.engine()['destruct_anim'] and any(words in w and "CA's break-up stays" in w
                                                                         for w in warns) and \
            any("breaks up as CA's does" in n for n in log['notes'])
        check(f'CA\'s break-up stays, warned: {what}', ok, str([w for w in warns if 'break-up' in w]))
    g2 = tcb.game(battlefield_engines=[tcb.engine(destruct_model='', destruct_anim='',
                                                  destruction_animation='phar_main_egy_seneny_chariot_01_destruct')])
    e, out, _l, warns = build(g2, user_breakup(tmp, 'm8'), ca_files())
    check('CA\'s break-up stays, warned: an older row naming it only by destruction_animation', OURS not in out
          and e['destruction_animation'] == 'phar_main_egy_seneny_chariot_01_destruct'
          and any('destruction_animation' in w for w in warns), str(warns))
    g3 = tcb.game(battlefield_engines=[tcb.engine(destruction_animation='some_record')])
    e, out, log, warns = build(g3, user_breakup(tmp, 'm9'), ca_files())
    check('used, with a note, when CA\'s row also names a destruction_animation record (kept)', OURS in out
          and e['destruction_animation'] == 'some_record' and 'some_record' in ' '.join(log['notes']), str(log['notes'][-1:]))


def t_textures_refusals(tmp):
    g = tcb.game()
    d = user_breakup(tmp, 'tb', data=breakup_model((0, 1), tex=tcb.own_tex()), tex=True,
                     folder=tcb.tex_folder(tmp, 'tb'))
    e, out, _l, _w = build(g, d, ca_files())
    m = rmv2.read(out[OURS]) if OURS in out else None
    check('own textures: the break-up\'s bare texture names get the unit\'s tex/ folder (gloss kept CA\'s)',
          m is not None and all(p.material.texture(0) == f'{BASE}/tex/my_chariot_diffuse.dds'
                                and p.material.texture(12).startswith(tcb.FOLDER) for p in m.lods[0].parts))
    d2 = user_breakup(tmp, 'tc', data=breakup_model((0, 1), tex=tcb.own_tex()))
    p = tcb.problem(g, tcb.spec(d2), tcb.unit_rows(g), ca_files())
    check('refused: a break-up naming your textures when the chariot has none of yours', p and 'break-up' in p
          and 'my_chariot_diffuse.dds' in p, p)
    d3 = user_breakup(tmp, 'td')
    shutil.copy(os.path.join(d3, 'td_destruct.json'), os.path.join(d3, 'other_destruct.json'))
    p = tcb.problem(g, tcb.spec(d3), tcb.unit_rows(g), ca_files())
    check('refused: two break-ups in one folder', p and '2 break-ups' in p, p)
    d4 = user_breakup(tmp, 'te')
    os.remove(os.path.join(d4, f'te_destruct{EXT}'))
    p = tcb.problem(g, tcb.spec(d4), tcb.unit_rows(g), ca_files())
    check('refused: the json names a break-up that is not in the folder', p and 'not in' in p, p)
    d5 = user_breakup(tmp, 'tf', data=b'RMV2 broken')
    p = tcb.problem(g, tcb.spec(d5), tcb.unit_rows(g), ca_files())
    check('refused: your break-up can\'t be read', p and "can't be read" in p, p)
    g6 = tcb.game()
    files = ca_files(**{OURS: b'taken'})
    p = tcb.problem(g6, tcb.spec(user_breakup(tmp, 'tg')), tcb.unit_rows(g6), files)
    check('refused: the game already has the unit\'s break-up file', p and 'already has' in p, p)
    e7, out7, log7, w7 = build(tcb.game(), tcb.user_folder(tmp, name='th'), ca_files())
    check('no break-up in the folder: CA\'s, as before (rows and files)', not any('_destruct' in k for k in out7)
          and e7['destruct_model'] == tcb.engine()['destruct_model'] and not any('break-up' in w for w in w7)
          and any("breaks up as CA's does" in n for n in log7['notes']))


# ---------------------------------------------------------------- A: CA's real break-ups

class RealFiles:
    def __init__(self, root):
        self.root = root

    def _p(self, p):
        q = p.replace('\\', '/').lower()
        return os.path.join(self.root, *q.split('/')) if q.startswith('warmachines/') else ''

    def exists(self, p):
        return bool(self._p(p)) and os.path.isfile(self._p(p))

    def read(self, p):
        with open(self._p(p), 'rb') as f:
            return f.read()


def t_real():
    root = os.path.join(REAL2, 'warmachines', 'chariot')
    if not os.path.isdir(root):
        print(f'[SKIP] real CA break-ups: {root} not found (TW_CA_REAL2)')
        return
    files = RealFiles(REAL2)
    used, empty, other, self_fit, tech, over = [], [], [], [], 0, []
    for d in sorted(os.listdir(root)):
        for f in sorted(os.listdir(os.path.join(root, d))):
            if not f.endswith('_destruct' + EXT):
                continue
            gp = f'warmachines/chariot/{d}/{f}'
            ca = {'break_up': gp, 'break_up_anim': '', 'row': {'destruct_model': gp}}
            cb = ucbu.ca_breakup(files, ca)
            if cb.get('why'):
                (empty if 'empty' in cb['why'] else other).append(f)
                continue
            used.append(f)
            tech += bool(cb['tech'])
            data = files.read(gp)
            m = rmv2.read(data)
            top = max(p.material.matrix_index for p in m.lods[0].parts)
            if top >= cb['bones']:
                over.append(f)
            fit, cbx, notes = ucbu.fits('k', files, ca, data, {'ca_break_up': gp})
            self_fit.append(fit == data and not notes)
    check(f'real: {len(used)} of CA\'s break-ups have a clip with frames (35 measured), {len(empty)} empty (13), '
          f'{len(other)} without a clip', len(used) == 35 and len(empty) == 13, str(other))
    check(f'real: every flying piece\'s bone is under its clip\'s bone count ({len(used)} break-ups), and each CA '
          'break-up passes as "your break-up" against itself, unchanged', not over and all(self_fit),
          f'{over[:3]}, {self_fit.count(False)} refused')
    check(f'real: CA\'s break-up skeleton found for {tech} of the {len(used)} with a flight (copied when there)', tech >= 10,
          str(tech))


# ---------------------------------------------------------------- B: a general's chariot crew

def t_general_crew():
    g = tm.game(); before = copy.deepcopy(g.t)
    roles = [f'{tm.HITG_GRP}_{r}' for r in ('bowman', 'shieldbearer', 'whip')]
    rows, made, log, warns = tm.built(g, tm.spec(tm.HITG, 'both', crew={r: 'unit' for r in roles}))
    offs = rows.get('land_units_officers', [])
    junc = sorted(r['battle_personality'] for r in rows.get(ch.JUNC, []) if r['group'] == tm.KEY)
    pers = {r['key']: r for r in rows.get('battle_personalities', [])}
    check('"the general and his bodyguards", crew dressed: one officers row, the general\'s, its crew group -> <key>',
          len(offs) == 1 and offs[0]['officer_1'] == tm.KEY + '_general' and offs[0]['additional_personalities'] == tm.KEY
          and one_land(rows)['officers'] == tm.KEY, str(offs))
    check('... the three crew roles wear your model, each a copy under the key with his CA place and table',
          junc == sorted(f'{tm.KEY}_{r}' for r in ('bowman', 'shieldbearer', 'whip'))
          and all(pers[k]['variant'] == k for k in junc)
          and pers[f'{tm.KEY}_bowman']['rider_attachment_point'] == tm.AP + '2'
          and pers[f'{tm.KEY}_whip']['man_animations_table'] == 'hu1_wm_chariot01_whip', str(junc))
    vmd = made.get(f'variantmeshes/variantmeshdefinitions/{tm.KEY}_general.variantmeshdefinition')
    check('... the general still wears your model in his own place (his variant and personality)',
          vmd and pers.get(tm.KEY + '_general', {}).get('rider_attachment_point') == tm.AP + '2')
    check('... no "crew keep CA\'s looks" warning, and the crew note names the general',
          not any('crew keep CA' in w for w in warns) and any('Chariot crew:' in n and 'the general' in n
                                                               for n in log['notes']), str(warns))
    check('... nothing of CA\'s changed', g.t == before)
    # the general alone wears it, one crewman dressed by hand
    rows, made, log, warns = tm.built(g, tm.spec(tm.HITG, 'general', crew={roles[0]: 'unit'}))
    junc = {r['battle_personality'] for r in rows.get(ch.JUNC, []) if r['group'] == tm.KEY}
    check('"the general" plus one crewman picked: his copy, the other two roles stay CA\'s in the group',
          junc == {f'{tm.KEY}_bowman', roles[1], roles[2]} and len(rows['land_units_officers']) == 1
          and rows['land_units_officers'][0]['officer_1'] == tm.KEY + '_general', str(junc))
    # "his bodyguards": the general keeps CA's look, the crew wear it
    rows, made, log, warns = tm.built(g, tm.spec(tm.EGYG, 'bodyguards',
                                                 crew={f'{tm.EGYG_GRP}_bow': 'unit', f'{tm.EGYG_GRP}_whip': 'unit'}))
    offs = rows.get('land_units_officers', [])
    check('"his bodyguards" on a general\'s chariot: the crew wear it; the officers copy keeps CA\'s general',
          len(offs) == 1 and offs[0]['officer_1'] == tm.EGYG_GEN and offs[0]['additional_personalities'] == tm.KEY
          and not made and len([r for r in rows.get(ch.JUNC, []) if r['group'] == tm.KEY]) == 2, str(offs))
    # still the warning when nobody dresses the crew; their clips still refused
    rows, made, log, warns = tm.built(g, tm.spec(tm.EGYG, 'both'))
    check('"both" without dressing the crew: the warning stays and says where to pick',
          any('crew keep CA' in w and 'Chariot and crew' in w for w in warns) and not rows.get(ch.JUNC), str(warns))
    try:
        tm.built(g, tm.spec(tm.HITG, 'both', crew_anim={roles[0]: {'clips': 'x', 'slots': {'1': {'own': 'a.anim'}}}}))
        p = None
    except uc.Problem as e:
        p = str(e)
    check('a general\'s crew clips: still refused in plain words (their own design later)',
          p and 'animating its crew comes later' in p, p)
    g2 = tm.game(); g2.t[ch.JUNC].append({'battle_personality': 'x', 'group': tm.KEY})
    try:
        tm.built(g2, tm.spec(tm.HITG, 'both', crew={roles[0]: 'unit'}))
        p = None
    except uc.Problem as e:
        p = str(e)
    check('refused: a crew group with the unit\'s key already in the game', p and 'crew group called' in p, p)


def one_land(rows):
    return next(r for r in rows['land_units'] if r['key'] == tm.KEY)


def main():
    tmp = tempfile.mkdtemp(prefix='breakup_')
    try:
        t_used(tmp)
        t_spelling_meta(tmp)
        t_misfits(tmp)
        t_textures_refusals(tmp)
        t_real()
        t_general_crew()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'{sum(RESULTS)} of {len(RESULTS)} checks passed')
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == '__main__':
    main()
