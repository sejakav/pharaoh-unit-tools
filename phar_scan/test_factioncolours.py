"""Self-test of faction colours (round 10, unit_colours.py; the add-on's core/faction_colours.py decoder).

Written 9 Dec 2026 by a separate AI (Claude, builder "factioncolours"), not by this toolkit's author. Pure Python with a
fake game database; no CA file is needed or kept. When CA's own masks are found (TW_CA_PARTS, default the toolkit's
out/ca_parts, copied by "Copy parts for Blender") they are decoded too, and CA's khopesh-guard material template (out/
extracted) is used to show the mask reaching t_colour_mask_map.

    py test_factioncolours.py
Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import importlib.util
import json
import os
import sys
import tempfile
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_art as uart        # noqa: E402
import unit_colours as ucol    # noqa: E402

RESULTS = []
SRC, NEW = 'phar_main_nat_royal_khopesh_guards', 'my_mod_leopard_guard'
ADDON_CORE = os.path.join(os.path.dirname(HERE), 'blender_addon', 'tw_unit_bridge', 'core')
OUT = os.path.join(HERE, 'out')
CA_PARTS = os.environ.get('TW_CA_PARTS') or os.path.join(OUT, 'ca_parts')
for extra in ('/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/out',):
    if not os.path.isdir(CA_PARTS) and os.path.isdir(os.path.join(extra, 'ca_parts')):
        CA_PARTS, OUT = os.path.join(extra, 'ca_parts'), extra


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


class G:
    def __init__(self, colours=True):
        self.t = {
            'main_units': [{'unit': SRC, 'land_unit': SRC}],
            'unit_variants': [{'faction': 'phar_main_ramesses', 'name': SRC, 'unit': SRC, 'variant': 'v1'},
                              {'faction': 'phar_main_seti', 'name': 'khopesh_seti', 'unit': SRC, 'variant': 'v2'}],
            'unit_variants_colours': ([{'key': 7, 'faction': 'phar_main_ramesses', 'subculture': '', 'unit_variant': SRC,
                                        'soldier_type': 'default', 'primary_colour_r': 200, 'primary_colour_g': 160,
                                        'primary_colour_b': 20, 'secondary_colour_r': 1, 'secondary_colour_g': 2,
                                        'secondary_colour_b': 3, 'tertiary_colour_r': 4, 'tertiary_colour_g': 5,
                                        'tertiary_colour_b': 6},
                                       {'key': 8, 'faction': '', 'subculture': 'phar_sc_egy', 'unit_variant': 'other_unit',
                                        'soldier_type': 'default'}] if colours else []),
            'factions': [{'key': 'phar_main_ramesses'}, {'key': 'phar_main_seti'}],
            'faction_uniform_colours': [
                {'faction_name': 'phar_main_seti', 'primary_colour_r': 30, 'primary_colour_g': 60, 'primary_colour_b': 140,
                 'secondary_colour_r': 230, 'secondary_colour_g': 220, 'secondary_colour_b': 200,
                 'tertiary_colour_r': 200, 'tertiary_colour_g': 150, 'tertiary_colour_b': 40},
                {'faction_name': 'phar_main_ramesses', 'primary_colour_r': 170, 'primary_colour_g': 40,
                 'primary_colour_b': 36, 'secondary_colour_r': 220, 'secondary_colour_g': 204, 'secondary_colour_b': 160,
                 'tertiary_colour_r': 30, 'tertiary_colour_g': 60, 'tertiary_colour_b': 124},
                {'faction_name': 'gone_faction'}]}

    def table(self, t):
        return {'rows': self.t.get(t, [])}

    def keys_of(self, t, col):
        return {r.get(col) for r in self.t.get(t, [])}


def new_rows():
    """What clone_unit makes: the record named after the land unit renamed to the new key, the others kept."""
    return {'unit_variants': [{'faction': 'phar_main_ramesses', 'name': NEW, 'unit': NEW, 'variant': 'v1'},
                              {'faction': 'phar_main_seti', 'name': 'khopesh_seti', 'unit': NEW, 'variant': 'v2'}]}


def load_addon_dds():
    """The add-on's dds_bc3 (encoder) and faction_colours (decoder): plain numpy, loaded without Blender."""
    pkg = types.ModuleType('twb_core'); pkg.__path__ = [ADDON_CORE]
    sys.modules['twb_core'] = pkg
    mods = {}
    for name in ('dds_bc3', 'faction_colours'):
        spec = importlib.util.spec_from_file_location(f'twb_core.{name}', os.path.join(ADDON_CORE, name + '.py'))
        m = importlib.util.module_from_spec(spec); sys.modules[spec.name] = m
        spec.loader.exec_module(m)
        mods[name] = m
    return mods['dds_bc3'], mods['faction_colours']


def dds_bytes(enc, img, folder, name='x.dds'):
    p = os.path.join(folder, name)
    enc.write_dds_bc3(p, img.astype(np.float32), srgb=False)
    return open(p, 'rb').read()


def main():
    # 1. the copied unit's own colours
    g, rows, log = G(), new_rows(), {}
    n = ucol.copy_variant_colours(g, SRC, NEW, rows, log)
    got = rows.get('unit_variants_colours', [])
    check('own colours: the renamed variant\'s unit_variants_colours row copied for the new name', n == 1 and len(got) == 1
          and got[0]['unit_variant'] == NEW and got[0]['primary_colour_r'] == 200 and got[0]['key'] not in (7, 8)
          and got[0]['faction'] == 'phar_main_ramesses', str(got))
    check('own colours: CA\'s rows unchanged, a note says so', g.t['unit_variants_colours'][0]['unit_variant'] == SRC
          and any('own colours kept' in x for x in log.get('notes', [])), str(log))
    rows2, log2 = new_rows(), {}
    n2 = ucol.copy_variant_colours(G(colours=False), SRC, NEW, rows2, log2)
    check('own colours: nothing added when CA has no special colours', n2 == 0 and 'unit_variants_colours' not in rows2
          and not log2, str(rows2))
    rows3 = {'unit_variants': [dict(r, name=r['name'] if r['name'] != NEW else SRC) for r in new_rows()['unit_variants']]}
    check('own colours: nothing added when no record was renamed', ucol.copy_variant_colours(G(), SRC, NEW, rows3, {}) == 0)

    # 2. the decoder against the add-on's encoder and decoder
    enc, fc = load_addon_dds()
    tmp = tempfile.mkdtemp(prefix='fc_test_')
    img = np.zeros((64, 48, 4), np.float32)
    img[..., 0] = np.linspace(0, 1, 48)[None]
    img[..., 3] = np.linspace(0, 1, 64)[:, None]
    img[8:24, 8:24, 1] = 1.0
    data = dds_bytes(enc, img, tmp)
    dec = ucol.decode_dds(data)
    check('decoder: the add-on\'s BC3 file decodes back (64 x 48)', dec.shape == (64, 48, 4)
          and float(np.abs(dec - img).max()) < 0.07, f'{float(np.abs(dec - img).max()):.3f}')
    check('decoder: the same as the add-on\'s', np.array_equal(dec, fc.decode_dds(data)))

    # 3. mask notes on the files going into the pack
    black = dds_bytes(enc, np.dstack([np.zeros((32, 32, 3)), np.ones((32, 32))]), tmp, 'b.dds')
    band = np.dstack([np.zeros((32, 32, 3)), np.ones((32, 32))]); band[4:8, :, 0] = 1
    marked = dds_bytes(enc, band, tmp, 'm.dds')
    full = np.dstack([np.ones((32, 32, 1)), np.zeros((32, 32, 2)), np.ones((32, 32))])
    whole = dds_bytes(enc, full, tmp, 'w.dds')
    base = f'variantmeshes/_variantmodels/humanoid01s/my_mod/{NEW}/tex/'
    log = {}
    sh = ucol.mask_notes(NEW, {base + f'{NEW}_mask.dds': black, base + f'{NEW}_diffuse.dds': b'x',
                               f'variantmeshes/_variantmodels/humanoid01s/my_mod/other/tex/other_mask.dds': marked}, log)
    check('mask notes: all black = "no faction colours", other units\' files ignored', list(sh) == [f'{NEW}_mask.dds']
          and any('none (every mask is black)' in x for x in log['notes']), str(log))
    log = {}
    ucol.mask_notes(NEW, {base + f'{NEW}_cloth_mask.dds': marked, base + f'{NEW}_wrap_mask.dds': whole}, log)
    check('mask notes: the marked share named, a whole-part mask flagged', any('faction colours on' in x and '12%' in x
          for x in log['notes']) and any('over 60%' in x and 'wrap' in x for x in log['notes']), str(log))
    log = {}
    ucol.apply(G(), {'key': NEW, 'clone_from': SRC}, new_rows(), {base + f'{NEW}_mask.dds': marked}, log)
    check('apply: colours kept and masks checked in one call', len(log.get('notes', [])) == 2, str(log))

    # 4. the faction list for Blender
    fl = ucol.faction_list(G(), lambda k, f: {'factions_screen_name_phar_main_seti': 'Seti'}.get(k, f))
    check('faction list: every faction\'s army colours, by name, unknown factions left out',
          [x['key'] for x in fl] == ['phar_main_ramesses', 'phar_main_seti'] and fl[1]['name'] == 'Seti'
          and fl[1]['army'] == [[30, 60, 140], [230, 220, 200], [200, 150, 40]], str(fl))
    p = ucol.save_for_blender(G(), tmp)
    data = json.load(open(p, encoding='utf-8'))
    m1 = os.path.getmtime(p)
    p2 = ucol.save_for_blender(G(), tmp)
    check('faction list: written once to faction_colours.json (unchanged: not rewritten)', len(data['factions']) == 2
          and p == p2 and os.path.getmtime(p2) == m1)
    check('faction list: no table, nothing written, no error', ucol.save_for_blender(types.SimpleNamespace(
        table=lambda t: {'rows': []}), os.path.join(tmp, 'nowhere')) == '')

    # 5. the mask reaches the wsmodel material's t_colour_mask_map (unit_art, unchanged)
    tpl_path = os.path.join(OUT, 'extracted', uart.TEMPLATES[4][1].replace('/', os.sep))
    if not os.path.isfile(tpl_path):   # another of CA's weighted4 materials the toolkit extracted
        for root, _d, files in os.walk(os.path.join(OUT, 'extracted')):
            tpl_path = next((os.path.join(root, f) for f in files if f.endswith('weighted4.xml.material')), tpl_path)
    if os.path.isfile(tpl_path):
        tpl = open(tpl_path, 'rb').read()
        note = f"CA's {os.path.basename(tpl_path)}"
    else:
        tpl = (b'<material><name>x</name><textures>' + b''.join(
            f'<texture><slot>{s}</slot><source>a</source></texture>'.encode() for _k, s in uart.TEXTURES) + b'</textures></material>')
        note = 'a stand-in template (CA\'s not found here)'
    paths = {k: f'variantmeshes/x/tex/{NEW}_{k}.dds' for k, _s in uart.TEXTURES}
    mat = uart.make_material(tpl, NEW, paths)
    check(f'material: the mask is the t_colour_mask_map ({note})',
          f'<slot>t_colour_mask_map</slot>' in mat and f'{NEW}_mask.dds' in mat.split('t_colour_mask_map')[1][:200], '')

    # 6. CA's own masks, when found
    found = []
    for root, _d, files in os.walk(CA_PARTS) if os.path.isdir(CA_PARTS) else []:
        found += [os.path.join(root, f) for f in files if f.endswith('_mask.dds')]
    if found:
        lines, ok = [], True
        for f in sorted(found):
            m = ucol.decode_dds(open(f, 'rb').read())
            s = [float((m[..., k] > 0.5).mean()) for k in range(3)]
            ov = float(((m[..., :3] > 0.5).sum(-1) > 1).mean())
            ok &= ov == 0 and float(m[..., 3].mean()) < 0.05 and sum(s) < 0.3
            lines.append(f"{os.path.basename(f)}: R {s[0]:.1%} G {s[1]:.1%} B {s[2]:.1%}, overlap {ov:.1%}")
        check('CA\'s masks: one channel per pixel, alpha unused, under 30% marked', ok, '; '.join(lines))
    else:
        print(f'[INFO] no CA masks under {CA_PARTS} (set TW_CA_PARTS): not decoded')
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    return 0 if all(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())
