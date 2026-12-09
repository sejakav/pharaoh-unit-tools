"""Tests for outside_tools.py (New unit mode: the built pack in RPFM and AssetEditor). py test_outside_tools.py"""
import json, os, struct, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import outside_tools as ot

N = [0, 0]


def check(what, ok, detail=''):
    N[0] += 1; N[1] += bool(ok)
    print(('[PASS] ' if ok else '[FAIL] ') + what + ('' if ok else ' ' + str(detail)))


def make_pack(path, names):
    """A small PFH5 mod pack with these files (empty contents), as packindex reads it."""
    idx = b''.join(struct.pack('<I', 0) + b'\0' + n.encode() + b'\0' for n in names)
    head = b'PFH5' + struct.pack('<6I', 3, 0, 0, len(names), len(idx), 0)
    with open(path, 'wb') as f:
        f.write(head + idx)


def main():
    tmp = tempfile.mkdtemp(prefix='ot_')
    pack = os.path.join(tmp, 'my_mod.pack')
    check('no pack: nothing built', ot.pack_contents(pack) is None)
    make_pack(pack, ['variantmeshes/variantmeshdefinitions/my_mod_guard.variantmeshdefinition',
                     'variantmeshes/wh_variantmodels/hu1/other_thing.rigid_model_v2',
                     'animations/battle/humanoid01/my_mod_guard/attack_01.anim',
                     'animations/battle/humanoid01/aaa/idle.anim', 'db/land_units_tables/my_mod', 'tex/a.dds', 'tex/b.dds'])
    c = ot.pack_contents(pack, ['my_mod_guard'])
    check('models and clips listed, the unit\'s own first', c and c['models'][0].endswith('my_mod_guard.variantmeshdefinition')
          and len(c['models']) == 2 and c['anims'][0].endswith('my_mod_guard/attack_01.anim') and len(c['anims']) == 2, c)
    check('file and texture counts', c['files'] == 7 and c['textures'] == 2, c)
    bad = os.path.join(tmp, 'bad.pack'); open(bad, 'wb').write(b'nope')
    check('a broken pack is reported, not a crash', 'error' in ot.pack_contents(bad))
    st = ot.state(pack, ['my_mod_guard'])
    check('state names the pack and where the programs were looked for', st['pack'] == pack and st['rpfm_hint'] and st['assetedit_hint'])
    try:
        ot.open_rpfm(os.path.join(tmp, 'missing.pack')); ok = False
    except ot.ToolError:
        ok = True
    check('RPFM: refused without RPFM or without a built pack', ok)
    try:
        ot.open_assetedit(pack, ''); ok = False
    except ot.ToolError:
        ok = True
    check('AssetEditor: refused without a file', ok)
    print(f'{N[1]} of {N[0]} passed')
    return 0 if N[0] == N[1] else 1


if __name__ == '__main__':
    sys.exit(main())
