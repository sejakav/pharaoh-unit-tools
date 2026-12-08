"""Self-test of unit_horse.py (roadmap D10 P3, P0: your own horses).

Written 8 Dec 2026 by a separate AI (Claude, builder "horse"), not by this toolkit's author. Pure Python with the
fake game database of test_chariot.py (rows shaped as measured in the Assembly Kit; mounts shaped by
schema_ph_dyn.ron), extended with horse looks, and fake game files. The user's horse model is a CA model from
out/extracted (Extract unit art samples) with its skeleton name set to horse01; the build parts are skipped without it.

    py test_horse.py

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
import test_chariot as tc   # noqa: E402  (its fakes; its tests run only as a script)
from assets import norm   # noqa: E402

RESULTS = []
SRC, HORSE, OXEN, FOOT, MOD = tc.SRC, tc.HORSE, tc.OXEN, tc.FOOT, tc.MOD
HV = 'variantmeshes/_variantmodels/horse01'
CAV_MOUNT, CAV_LOOK = 'phar_map_horse_medium_meso', 'phar_map_horse_medium_meso'
CH_MOUNT, CH_LOOK = 'phar_gen_egy_horse_medium', 'phar_gen_egy_horse_medium'
IMP = 'horse01\\troy_gen_horse_imposter\\troy_gen_horse_imposter_light'
MAN_IMP = 'man\\skin\\troy_imposters\\phar_imposter_white_skirt'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


def horse_look(coat='black'):
    """A small CA-like horse look: a coat body, a mane and an armour slot (CA's slot names are not measured)."""
    return (f'<?xml version="1.0" ?><VARIANT_MESH><SLOT name="Body"><VARIANT_MESH model="{HV}/troy_gen_horse_{coat}/'
            f'troy_gen_horse_{coat}.wsmodel"/></SLOT><SLOT name="Mane"><VARIANT_MESH model="{HV}/troy_gen_horse_{coat}/'
            f'troy_gen_horse_mane01_{coat}.wsmodel"/></SLOT><SLOT name="Armour"><VARIANT_MESH model="{HV}/'
            'phar_gen_egy_generic_horse_armour_medium_01/phar_gen_egy_generic_horse_armour_medium_01.wsmodel"/>'
            '</SLOT></VARIANT_MESH>').encode()


def horse_files():
    """Game files: test_chariot's plus the two horse looks, their models, materials and textures, horse01.anim."""
    extra = {f'variantmeshes/variantmeshdefinitions/{CAV_LOOK}.variantmeshdefinition': horse_look('black'),
             f'variantmeshes/variantmeshdefinitions/{CH_LOOK}.variantmeshdefinition': horse_look('white'),
             'animations/skeletons/horse01.anim': b'ANIM-horse01'}
    for coat in ('black', 'white'):
        for stem in (f'troy_gen_horse_{coat}', f'troy_gen_horse_mane01_{coat}'):
            base = f'{HV}/troy_gen_horse_{coat}/{stem}'
            mat = f'{HV}/materials/{stem}_weighted4_alpha_off.xml.material'
            extra[base + '.wsmodel'] = (f'<model version="1"><geometry>{base}.rigid_model_v2</geometry><materials>'
                                        f'<material lod_index="0" part_index="0">{mat}</material></materials></model>').encode()
            extra[base + '.rigid_model_v2'] = f'RMV2-{stem}'.encode()
            extra[mat] = (f'<material><name>{stem}</name>' + ''.join(
                f'<texture><slot>{slot}</slot><source>{HV}/troy_gen_horse_{coat}/tex/{stem}_{s}.dds</source></texture>'
                for s, slot in ua.TEXTURES) + '</material>').encode()
            for s, _ in ua.TEXTURES:
                extra[f'{HV}/troy_gen_horse_{coat}/tex/{stem}_{s}.dds'] = b'DDS ' + stem.encode()
    arm = f'{HV}/phar_gen_egy_generic_horse_armour_medium_01/phar_gen_egy_generic_horse_armour_medium_01'
    extra[arm + '.wsmodel'] = (f'<model version="1"><geometry>{arm}.rigid_model_v2</geometry><materials></materials>'
                               '</model>').encode()
    extra[arm + '.rigid_model_v2'] = b'RMV2-armour'
    return tc.game_files(extra)


def game():
    g = tc.game()
    g.t['mounts'] += [{'key': 'phar_sea_pel_oxen', 'animation': 'ox1_oxen_draught', 'entity': 'phar_oxen',
                       'variant': 'phar_sea_pel_oxen', 'voiceover': '', 'audio_armour_type': ''}]
    g.t['variants'] += [tc.var(CAV_LOOK, low=MAN_IMP), tc.var(CH_LOOK, low=IMP), tc.var('phar_sea_pel_oxen', low=IMP)]
    g.t['battle_animations_table'] += [{'key': 'hr1_warhorse', 'skeleton': 'horse01'},
                                       {'key': 'ox1_oxen_draught', 'skeleton': 'oxen01'},
                                       {'key': 'hu1_centa_hr1_warhorse_lance_sword_shield', 'skeleton': 'humanoid01s'}]
    return g


def unknown_beast():
    """Round 8 (separate AI, builder "beasts"): oxen and camels are allowed now (test_beasts.py); a mount on a skeleton
    the tools don't know (here the oxen's table moved to a made-up dragon01) is still refused."""
    g = game()
    for r in g.t['battle_animations_table']:
        if r['key'] == 'ox1_oxen_draught':
            r['skeleton'] = 'dragon01'
    return g


def sample_model(skeleton='horse01'):
    """A CA model standing in for the user's horse, with its header's skeleton set (the header holds 128 bytes)."""
    p = tc._sample_model()
    if not p:
        return None
    b = bytearray(open(p, 'rb').read())
    b[12:140] = skeleton.encode().ljust(128, b'\0')
    return bytes(b)


def folder_with(model, standin=False):
    d = tempfile.mkdtemp(prefix='horse_test_')
    open(os.path.join(d, 'my_horse.rigid_model_v2'), 'wb').write(model)
    for s, _ in ua.TEXTURES:
        open(os.path.join(d, f'my_horse_{s}.dds'), 'wb').write(b'DDS ' + s.encode())
    if standin:   # the add-on's stand-in: a model whose parts name their texture set <set>_diffuse.dds
        import rmv2
        m = rmv2.read(model)
        m.lods = m.lods[:1]
        for part in m.lods[0].parts:
            part.material.textures = [(rmv2.TEX_DIFFUSE, 'my_horse_diffuse.dds'), (rmv2.TEX_NORMAL, 'my_horse_normal.dds')]
        open(os.path.join(d, 'my_horse_standin.rigid_model_v2'), 'wb').write(rmv2.write(m))
    return d


def spec(src=HORSE, key='my_mod_horsemen', folder=None, **kw):
    s = {'clone_from': src, 'key': key, 'name': 'My Horsemen'}
    if folder is not None:
        s['horse'] = {'folder': folder}
    s.update(kw)
    return s


def run(g, s, files=None, rows=None):
    rows = rows or tc.unit_rows(g, s['clone_from'], s['key'])
    log, warns = {}, []
    out = uh.apply(g, files or horse_files(), s, rows, {}, MOD, log, warns)
    return out, rows, log, warns


def problem(g, s, files=None):
    try:
        run(g, s, files)
    except uc.Problem as e:
        return str(e)
    return None


# ---------------------------------------------------------------- the page

def t_describe():
    g, f = game(), horse_files()
    d = uh.add_to(g, f, ch.describe(g, f, HORSE))
    own = d['horse'].get('own') or {}
    check('page: a horsemen unit can take your horse', own.get('can') and own.get('skeleton') == 'horse01'
          and own.get('look_found') and own.get('slots') == ['Body', 'Mane', 'Armour'], str(own))
    d = uh.add_to(g, f, ch.describe(g, f, SRC))
    check('page: a chariot unit\'s horses too', (d['horse'].get('own') or {}).get('can'), str(d['horse']))
    g4 = unknown_beast()   # changed in round 8 (beasts): oxen can wear your model now
    d = uh.add_to(g4, f, ch.describe(g4, f, OXEN))
    why = (d['horse'].get('own') or {}).get('why', '')
    check('page: a mount on a skeleton the tools don\'t know, said in words', not d['horse']['own']['can']
          and 'dragon01' in why and 'horses, oxen and camels' in why, why)
    d = uh.add_to(g, f, ch.describe(g, f, FOOT))
    check('page: a foot unit is left alone', 'horse' not in d, str(d)[:120])
    g2 = game(); g2.t['mounts'] = [m for m in g2.t['mounts'] if m['key'] != CAV_MOUNT]
    d = uh.add_to(g2, f, ch.describe(g2, f, HORSE))
    check('page: a mount missing from the game\'s table is said', not d['horse']['own']['can']
          and 'mounts table' in d['horse']['own']['why'], d['horse']['own']['why'])


def t_build():
    model = sample_model()
    if not model:
        print('[SKIP] build: no CA sample model to stand in for the user\'s horse (Extract unit art samples)')
        return
    d = folder_with(model)
    try:
        g = game(); before = copy.deepcopy(g.t)
        out, rows, log, warns = run(g, spec(folder=d))
        hk, base = 'my_mod_horsemen_horse', f'{HV}/{MOD}/my_mod_horsemen_horse'
        vmd = out.get(f'variantmeshes/variantmeshdefinitions/{hk}.variantmeshdefinition', b'').decode()
        check('build: model, wsmodel, materials and textures under horse01/<mod>/<key>_horse',
              f'{base}/{hk}.rigid_model_v2' in out and f'{base}/{hk}.wsmodel' in out
              and f'{base}/tex/{hk}_diffuse.dds' in out and any(p.startswith(f'{base}/materials/') for p in out),
              str(sorted(out))[:300])
        check('build: the definition is CA\'s horse look with your model as the whole horse (mane, armour emptied)',
              f'{base}/{hk}.wsmodel' in vmd and 'mane01' not in vmd and 'armour_medium' not in vmd
              and 'troy_gen_horse_black.wsmodel' not in vmd, vmd[:300])
        mounts = {m['key']: m for m in rows.get('mounts', [])}
        variants = {v['variant_name']: v for v in rows.get('variants', [])}
        check('build: a mounts row of its own, a copy of CA\'s (animations, entity) with the look pointed',
              mounts.get(hk, {}).get('variant') == hk and mounts[hk]['animation'] == 'hr1_warhorse'
              and mounts[hk]['entity'] == 'phar_horse_medium', str(mounts))
        check('build: a variants row of its own; CA\'s far-away stand-in kept without one of yours',
              variants.get(hk, {}).get('variant_filename') == hk and variants[hk]['low_poly_filename'] == MAN_IMP,
              str(variants.get(hk)))
        check('build: the unit\'s horses are pointed at it', rows['land_units'][0]['mount'] == hk, str(rows['land_units']))
        check('build: the unit\'s own look (the rider) is left alone',
              [r['variant'] for r in rows['unit_variants']] == ['phar_map_assur_rider'], str(rows['unit_variants']))
        check('build: the log says it', any('Horses: your model' in n and 'hr1_warhorse' in n for n in log['notes']),
              str(log['notes']))
        check('build: nothing of CA\'s changed', g.t == before)
        # chariots: both horses through the same land_units.mount
        g = game()
        out, rows, log, warns = run(g, spec(src=SRC, key='my_mod_chariots', folder=d))
        check('build: a chariot\'s horses (2 per chariot, CA\'s draught table)',
              rows['land_units'][0]['mount'] == 'my_mod_chariots_horse' and rows['land_units'][0]['num_mounts'] == 2
              and rows['mounts'][0]['animation'] == 'hr1_warhorse_draught'
              and rows['variants'][0]['low_poly_filename'] == IMP
              and any('2 pull each chariot' in n for n in log['notes']), str(rows['mounts']))
        # the rider wears section 7 and the horse its folder: both, in the editor's order
        g = game(); rows = tc.unit_rows(g, HORSE, 'my_mod_horsemen'); log, warns = {}, []
        s = spec(folder=d, art={'folder': 'x', 'mode': 'whole'})
        ch.apply(g, horse_files(), s, rows, {}, MOD, log, warns)
        out = uh.apply(g, horse_files(), s, rows, {}, MOD, log, warns)
        check('build: rider (section 7) and horse (Horses) together', bool(out) and rows['land_units'][0]['mount']
              == 'my_mod_horsemen_horse', str(log.get('notes')))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    d = folder_with(model, standin=True)
    try:
        out, rows, log, warns = run(game(), spec(folder=d))
        v = rows['variants'][0]
        check('build: the add-on\'s stand-in in the folder is used far away',
              v['low_poly_filename'] == f'{MOD}\\my_mod_horsemen_horse\\my_mod_horsemen_horse_standin'.replace(
                  f'{MOD}\\', f'horse01\\{MOD}\\') and f'{HV}/{MOD}/my_mod_horsemen_horse/my_mod_horsemen_horse_standin.rigid_model_v2' in out,
              v['low_poly_filename'])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_refusals():
    model = sample_model()
    d = folder_with(model) if model else tempfile.mkdtemp(prefix='horse_test_')
    try:
        g = game()
        p = problem(g, spec(src=FOOT, folder=d))
        check('refused: a foot unit has no horses', p and 'has no horses' in p, p)
        p = problem(unknown_beast(), spec(src=OXEN, folder=d))   # changed in round 8 (beasts)
        check('refused: a mount on a skeleton the tools don\'t know', p and "don't know" in p and 'dragon01' in p, p)
        g2 = game(); g2.t['mounts'] = [m for m in g2.t['mounts'] if m['key'] != CAV_MOUNT]
        p = problem(g2, spec(folder=d))
        check('refused: the mount is not in the game\'s mounts table', p and 'mounts table' in p, p)
        g3 = game(); g3.t['variants'].append(tc.var('my_mod_horsemen_horse'))
        p = problem(g3, spec(folder=d))
        check('refused: the key is taken', p and 'another key' in p, p)
        p = problem(g, spec(folder=''))
        check('refused: no folder given', p and 'give the folder' in p, p)
        empty = tempfile.mkdtemp(prefix='horse_empty_')
        p = problem(g, spec(folder=empty))
        shutil.rmtree(empty, ignore_errors=True)
        check('refused: an empty folder, in plain words', p and p.startswith('your horse: no model'), p)
        if model:
            d2 = folder_with(sample_model('humanoid01s'))
            p = problem(g, spec(folder=d2))
            shutil.rmtree(d2, ignore_errors=True)
            check('refused: a model bound to the soldier skeleton', p and 'bound to humanoid01s' in p
                  and 'Add Rig from Skeleton File' in p, p)
            i = uh.check_folder(d)
            check('Check folder: model, skeleton, LODs, textures', i['skeleton'] == 'horse01' and i['lods'] >= 2
                  and i['texture_sets'] == ['my_horse'], str(i))
        check('a spec without "horse" changes nothing', run(g, spec())[0] == {})
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_copy_for_blender():
    g, f = game(), horse_files()
    d = tempfile.mkdtemp(prefix='horse_copy_')
    try:
        r = uh.copy_for_blender(g, f, HORSE, d)
        man = json.load(open(os.path.join(d, 'parts.json'), encoding='utf-8'))
        names = sorted(os.listdir(d))
        check('Copy CA\'s horse: models, textures, horse01.anim and parts.json',
              'horse01.anim' in names and 'troy_gen_horse_black.rigid_model_v2' in names
              and 'troy_gen_horse_black_diffuse.dds' in names and man['skeleton'] == 'horse01'
              and r['skeleton'] == 'horse01.anim', str(names))
        check('Copy CA\'s horse: parts.json lists each slot with its textures, as Import CA Model reads it',
              [m['slot'] for m in man['models']] == ['Body', 'Mane', 'Armour']
              and man['models'][0]['textures'][0].get('diffuse') == 'troy_gen_horse_black_diffuse.dds'
              and man['models'][2]['textures'] == [], json.dumps(man['models'])[:300])
        for unit, word in ((FOOT, 'no horses'), (OXEN, "don't know")):   # changed in round 8 (beasts)
            try:
                uh.copy_for_blender(unknown_beast() if unit == OXEN else g, f, unit, d)
                check(f'Copy CA\'s horse refuses {unit}', False)
            except uc.Problem as e:
                check(f'Copy CA\'s horse refuses {unit}', word in str(e), str(e))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def t_pack_rows():
    """The new rows write and read back with the game's table layouts (schema_ph_dyn.ron, latest versions)."""
    path = next((p for p in (os.path.join(HERE, 'schema_ph_dyn.ron'),
                             '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/schema_ph_dyn.ron') if os.path.isfile(p)), None)
    model = sample_model()
    if not path or not model:
        print('[SKIP] pack rows: schema_ph_dyn.ron or the sample model not found')
        return
    import ron
    import dbcodec
    defs = ron.load(path)['definitions']
    d = folder_with(model)
    try:
        _out, rows, _log, _w = run(game(), spec(folder=d))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    for t in ('mounts', 'variants', 'land_units'):
        dd = max(defs[t + '_tables'], key=lambda v: v['version'])
        fields = [(f['name'], f['field_type']) for f in dd['fields']]
        missing = [n for n, _ in fields if any(n not in r for r in rows[t])]
        if t == 'land_units':   # the fake land_units rows carry only the columns the chariot code reads
            check('pack rows: land_units.mount names our mount', rows[t][0]['mount'] == 'my_mod_horsemen_horse')
            continue
        back = dbcodec.decode(dbcodec.encode({'version': dd['version'], 'fields': fields, 'rows': rows[t]}), defs, t)['rows']
        same = all(str(b.get(n)) == str(r.get(n) if r.get(n) is not None else '') for b, r in zip(back, rows[t])
                   for n, ft in fields if ft not in ('F32', 'F64'))
        check(f'pack rows: {t} (version {dd["version"]}) has every field and reads back', not missing and same
              and len(back) == len(rows[t]), f'missing {missing}' if missing else str(back)[:200])


if __name__ == '__main__':
    for t in (t_describe, t_build, t_refusals, t_copy_for_blender, t_pack_rows):
        t()
    print(f'{sum(RESULTS)} of {len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
