"""Tests for the fixes found by the unit sweep and build check on the user's PC (8 Dec 2026).

Written by the coordinator (a separate AI, Claude), not the original author of phar_scan.
Run: py test_sweepfix.py  [CA sample clip folder, default /home/claude/ca_samples]
"""
import glob
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import packindex
import tw_anim
import unit_art
import unit_creator as uc
import unit_crew_anim

results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('[PASS] ' if ok else '[FAIL] ') + name + (f': {detail}' if detail and not ok else ''))


# 1. Mixamo's sword_and_shield names are not shield-up clips; real shield-up names are
check('sword_and_shield_idle is not shield up', not unit_crew_anim._shield_up('sword_and_shield_idle'))
check('sword_and_shield_block_idle is shield up', unit_crew_anim._shield_up('sword_and_shield_block_idle'))
check('spear_and_shield_walk is not shield up', not unit_crew_anim._shield_up('spear_and_shield_walk'))
check('shield_up_01 is shield up', unit_crew_anim._shield_up('crew_shield_up_01'))

# 2. look files: UTF-8 with BOM, UTF-16, and a plain problem for bytes that are not XML
xml = '<VARIANT_MESH_DEFINITION><VARIANT_MESH_SET><SLOT name="Body"/></VARIANT_MESH_SET></VARIANT_MESH_DEFINITION>'
check('look file UTF-8 BOM', unit_art._look_xml(b'\xef\xbb\xbf' + xml.encode()).tag == 'VARIANT_MESH_DEFINITION')
check('look file UTF-16', unit_art._look_xml(xml.encode('utf-16')).tag == 'VARIANT_MESH_DEFINITION')
try:
    unit_art._look_xml(b'\xceR!\xd2\xf4\xf5b\x15')
    check('unreadable look file is a plain problem', False, 'no error')
except uc.Problem as e:
    check('unreadable look file is a plain problem', 'starts with' in str(e))

# 3. .anim versions 4 and 5 read like 6
samples = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/ca_samples'
v6 = None
for f in glob.glob(os.path.join(samples, '**', '*.anim'), recursive=True):
    d = open(f, 'rb').read()
    if struct.unpack_from('<I', d)[0] == 6:
        v6 = d
        break
if v6 is None:
    print('[INFO] no version 6 clip among the samples; version 5 not tested')
else:
    a6 = tw_anim.read(v6)
    for ver in (4, 5):
        a = tw_anim.read(struct.pack('<I', ver) + v6[4:])
        check(f'version {ver} reads like 6', a['bones'] == a6['bones'] and len(a['parts'][0][1]) == len(a6['parts'][0][1]))

# 4. a file in an encrypted pack is a plain problem
gf = packindex.GameFiles.__new__(packindex.GameFiles)
gf.where = {'x/look.variantmeshdefinition': ('E:/data/data_special.pack', ('x/look.variantmeshdefinition', 10, 0, 0))}
gf.encrypted_packs = {'E:/data/data_special.pack'}
try:
    gf.read('x/look.variantmeshdefinition')
    check('encrypted pack read is a plain problem', False, 'no error')
except uc.Problem as e:
    check('encrypted pack read is a plain problem', 'encrypted' in str(e) and isinstance(e, packindex.PackError))


# 5. files CA's own look misses as well are a warning, not a problem
class FakeChecker:
    def __init__(self, missing):
        self.missing = missing

    def walk(self, path):
        return None, list(self.missing), []


orig = unit_art.Checker
unit_art.Checker = lambda db, files: FakeChecker(['testdata/textures/wh_torch_gloss_map.dds'])
try:
    warns = []
    left = unit_art._not_ca_gaps(None, 'ca.variantmeshdefinition',
                                 ['testdata/textures/wh_torch_gloss_map.dds', 'mine/missing.dds'],
                                 {'key': 'k', 'clone_from': 'ca_unit'}, warns)
    check("CA's own gap is a warning", left == ['mine/missing.dds'] and len(warns) == 1 and 'wh_torch' in warns[0],
          (left, warns))
finally:
    unit_art.Checker = orig

print(f'{sum(results)} of {len(results)} passed')
sys.exit(0 if all(results) else 1)
