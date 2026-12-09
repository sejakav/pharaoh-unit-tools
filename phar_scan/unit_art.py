"""A new unit wearing its own model and textures (roadmap B7, step A).

Written 7 Dec 2026 by a separate AI (Claude, from the Unit Bridge add-on chat), not by this toolkit's author.
Design: notes/B7 custom art design - separate AI draft.md. Untested in game.
Parts mode (a character in parts, each slot with versions the game picks per soldier; the add-on 0.5.7's "Export
Pharaoh Unit" with "The model is: Parts") added 7 Dec 2026, night, by the same separate AI.
Triangle budget warning added 7 Dec 2026 by the same separate AI. Far-away stand-in (the add-on 0.5.4's
<name>_standin.rigid_model_v2, used as the variant's low_poly_filename) added the same night.

The user's art folder holds:
  - the model: one .rigid_model_v2 (saved from AssetEditor after its glTF import), loose or inside a .pack
    AssetEditor saved there;
  - one or more texture sets from the Blender add-on's "Export Pharaoh Textures": <set>_diffuse.dds,
    <set>_specular.dds, <set>_normal.dds, <set>_mask.dds;
  - with several sets, the add-on's <name>_parts.json, saying which set each Blender object's materials became.
    AssetEditor names each model part after its Blender object (<object>, <object>_partN for an object with
    several materials, in material slot order; _splitN for a part split for size), which is how parts are matched.
The mod gets, all under the unit's own key (never over CA's files):
  variantmeshes/_variantmodels/<skeleton>/<mod>/<key>/<key>.rigid_model_v2, <key>.wsmodel,
      materials/<key>[_<n>]_weighted4.xml.material, tex/<key>[_<n>]_<diffuse|specular|normal|mask>.dds
  variantmeshes/variantmeshdefinitions/<key>.variantmeshdefinition   (the copied unit's, with the model put in)
  a variants row named <key>, and the unit's unit_variants rows pointing at it.
"""
import json
import rmv2   # model files (written by the same separate AI)
import os
import re
import struct
import xml.etree.ElementTree as ET

import packindex
import unit_creator as uc
from assets import Checker, norm

# CA's materials for a skinned Pharaoh part, used as templates: only their names and four texture paths change.
# CA's models use the 4-weight one on their near LODs and the 2-weight one on their far LODs, matching each
# part's vertex type (4 = 4 bone weights, 3 = 2; checked on the Royal Khopesh Guards' model).
_CA = ('variantmeshes/_variantmodels/humanoid01s/armour/phar_elit_pha_royal_khopesh_guards_armour_01/'
       'materials/phar_elit_pha_royal_khopesh_guards_armour_01_part1_')
TEMPLATES = {4: ('weighted4', _CA + 'weighted4.xml.material'), 3: ('weighted2', _CA + 'weighted2.xml.material')}
TEMPLATE_MATERIAL = TEMPLATES[4][1]
# CA's skin material (the Egyptian body): shader weighted_skin_decal_4, with decal arrays, mud and noise, and
# only diffuse, normal and specular of its own (no faction mask). CA's bodies keep 4 bone weights at every LOD,
# so there is no 2-weight skin template: a skin set's 2-weight parts keep the standard 2-weight material.
SKIN_TEMPLATE = ('variantmeshes/_variantmodels/man/skin/phar_egy_gen_generic_body_01/materials/'
                 'phar_egy_gen_generic_body_01_decal.xml.material')
TEXTURES = (('diffuse', 't_diffuse_map'), ('specular', 't_specular_colour_map'),
            ('normal', 't_normal_map'), ('mask', 't_colour_mask_map'))
MODES = {
    'whole': 'Whole person: the model is the soldier. The game\'s weapons, shield and quiver stay; '
             'its body, head, armour, legs and bracelets go.',
    'armour': 'Armour only: the model replaces the armour; the game\'s body, head, legs and weapons stay.',
    'parts': 'Parts: each slot in the folder\'s parts list gets its versions (the game picks one per soldier). The '
             'game\'s weapons, shield and quiver stay; its other body slots are emptied unless kept.',
}
SKELETONS = ('humanoid01', 'humanoid01s')


# ---------------------------------------------------------------- reading the art folder

def rmv2_info(data):
    """Header facts of an RMV2 model: version, skeleton, parts per LOD (layout checked on CA's Pharaoh models)."""
    if len(data) < 140 or data[:4] != b'RMV2':
        raise uc.Problem('the model is not an RMV2 file (.rigid_model_v2)')
    version, lods = struct.unpack_from('<II', data, 4)
    skeleton = data[12:140].split(b'\0', 1)[0].decode('utf-8', 'replace')
    if version not in (6, 7, 8):
        raise uc.Problem(f'the model is RMV2 version {version}, which this editor does not know')
    size = 28 if version >= 7 else 20
    if lods < 1 or 140 + size * lods > len(data):
        raise uc.Problem('the model\'s header is damaged (LOD table)')
    parts, names, vtypes, tris = [], [], [], []
    for i in range(lods):
        count, _, _, offset = struct.unpack_from('<IIII', data, 140 + size * i)
        parts.append(count)
        lod_names, lod_vt, lod_tris, p = [], [], 0, offset
        for _ in range(count):     # each part: an 80-byte common header, then (weighted material) a type and a 32-byte name
            if p + 114 > len(data):
                raise uc.Problem('the model\'s header is damaged (part table)')
            section = struct.unpack_from('<I', data, p + 4)[0]
            lod_vt.append(struct.unpack_from('<H', data, p + 80)[0])
            lod_names.append(data[p + 82:p + 114].split(b'\0', 1)[0].decode('ascii', 'replace'))
            lod_tris += struct.unpack_from('<I', data, p + 20)[0] // 3     # the part's index count
            if section <= 0:
                raise uc.Problem('the model\'s header is damaged (part size)')
            p += section
        names.append(lod_names)
        vtypes.append(lod_vt)
        tris.append(lod_tris)
    return {'version': version, 'skeleton': skeleton, 'lods': lods, 'parts': parts, 'names': names, 'vtypes': vtypes,
            'tris': tris}


# Triangles at full detail of CA's own Pharaoh soldiers (counted in their models, 7 Dec 2026): body 6,800, armour
# 8,203, hair 4,888, legs 1,108, bracelet 1,608; a whole soldier about 22,600. A battle draws thousands of them.
TRI_BUDGET = {'whole': (23000, "a whole CA soldier is about 22,600"), 'armour': (8200, "CA's khopesh guards' armour is 8,203")}


def _budget_warnings(info, mode):
    limit, ca = TRI_BUDGET.get(mode, TRI_BUDGET['whole'])
    first = info['tris'][0] if info.get('tris') else 0
    if first > 1.5 * limit:
        return [f"the model's first LOD has {first:,} triangles; {ca}. Thousands of soldiers share a battle, so it may "
                "slow the game: in Blender, Reduce to Budget (Unit Bridge add-on 0.5.3) before AssetEditor"]
    return []


def check_lods(info, wear):
    """Problems with the model's levels of detail (refuse rather than ship a model the game draws badly)."""
    if info['lods'] < 2:
        raise uc.Problem(f"custom art: the model has {info['lods']} level of detail; CA's soldiers have 4. Open it in "
                         "AssetEditor's Kitbasher and save it with Lod Stategy \"Default\" and Number of lods 4")
    for lod, row in enumerate(info['vtypes']):
        bad = sorted({v for v in row if v not in TEMPLATES})
        if bad:
            raise uc.Problem(f"custom art: LOD {lod + 1} has parts of vertex type {bad[0]}, not skinned "
                             "(4 or 2 bone weights); is the model bound to the skeleton?")
    first = set(wear[0])
    for lod, row in enumerate(wear[1:], start=2):
        lost = first - set(row)
        if lost:
            raise uc.Problem(f"custom art: at LOD {lod} no part wears {', '.join(sorted(lost))} any more. AssetEditor "
                             f"merged parts there (or reduced one away). In the Kitbasher's save dialog, untick "
                             f"\"Merge Alpha\" and \"Fast AnimVertex\" for LOD index {lod - 1} and save again")


def _model_from_pack(path):
    try:
        idx = packindex.read_index(path)
    except (packindex.PackError, OSError) as e:
        raise uc.Problem(f'{os.path.basename(path)}: {e}')
    models = [e for e in idx['files'] if e[0].endswith('.rigid_model_v2')]
    return [(f'{os.path.basename(path)} > {e[0]}', lambda e=e: packindex.read_file(path, e)) for e in models]


def scan_folder(folder):
    """What the art folder holds: {'model': (label, bytes), 'textures': {suffix: (name, bytes)}}.
    Raises Problem naming what is missing or doubled."""
    folder = (folder or '').strip().strip('"')
    if not folder:
        raise uc.Problem('custom art: give the folder that holds the model and its four textures')
    if not os.path.isdir(folder):
        raise uc.Problem(f'custom art: no folder at {folder}')
    names = sorted(os.listdir(folder))
    standins = [n for n in names if n.lower().endswith(STANDIN_SUFFIX)]
    if len(standins) > 1:
        raise uc.Problem('custom art: more than one far-away stand-in in the folder (' + ', '.join(standins) + '); keep one')
    models = [(n, lambda n=n: open(os.path.join(folder, n), 'rb').read()) for n in names
              if n.lower().endswith('.rigid_model_v2') and n not in standins]
    if not models:
        for n in names:
            if n.lower().endswith('.pack'):
                models += _model_from_pack(os.path.join(folder, n))
    if not models:
        raise uc.Problem('custom art: no model in the folder. Save the .rigid_model_v2 from AssetEditor there '
                         '(or save AssetEditor\'s pack there)')
    if len(models) > 1:
        if _parts_manifest(folder)[1]:
            raise uc.Problem('custom art: the folder holds a character in parts (' + ', '.join(m[0] for m in models[:4]) +
                             '…): pick "parts" as what the model is')
        raise uc.Problem('custom art: more than one model in the folder (' + ', '.join(m[0] for m in models[:4]) +
                         '); keep only the one for this unit')
    sets = {}
    for n in names:
        for suffix, _ in TEXTURES:
            if n.lower().endswith(f'_{suffix}.dds'):
                sets.setdefault(n[:-len(f'_{suffix}.dds')], {})[suffix] = n
    if not sets:
        raise uc.Problem('custom art: no textures in the folder. The Blender add-on\'s "Export Pharaoh Textures" '
                         'writes *_diffuse, *_specular, *_normal and *_mask .dds files')
    textures = {}
    for prefix, found in sorted(sets.items()):
        missing = [s for s, _ in TEXTURES if s not in found]
        if missing:
            raise uc.Problem(f'custom art: the texture set {prefix} has no ' + ', '.join(f'_{s}.dds' for s in missing))
        textures[prefix] = {}
        for s, _ in TEXTURES:
            data = open(os.path.join(folder, found[s]), 'rb').read()
            if data[:4] != b'DDS ':
                raise uc.Problem(f'custom art: {found[s]} is not a DDS texture')
            textures[prefix][s] = (found[s], data)
    manifests = [n for n in names if n.lower().endswith('_parts.json')]
    if len(manifests) > 1:
        raise uc.Problem('custom art: more than one *_parts.json in the folder (' + ', '.join(manifests) + '); keep one')
    parts_list = None
    if manifests:
        try:
            parts_list = json.load(open(os.path.join(folder, manifests[0]), encoding='utf-8'))
        except ValueError as e:
            raise uc.Problem(f'custom art: {manifests[0]} is not readable: {e}')
    label, read = models[0]
    try:
        model = read()
    except (packindex.PackError, OSError) as e:
        raise uc.Problem(f'custom art: {label}: {e}')
    standin = (standins[0], open(os.path.join(folder, standins[0]), 'rb').read()) if standins else None
    return {'model': (label, model), 'textures': textures, 'parts_list': parts_list, 'standin': standin}


def _parts_manifest(folder):
    """The add-on's parts list in an art folder ((name, data) or (None, None)): a *_parts.json with "models"."""
    folder = (folder or '').strip().strip('"')
    if not os.path.isdir(folder):
        return None, None
    for n in sorted(os.listdir(folder)):
        if n.lower().endswith('parts.json'):
            try:
                data = json.load(open(os.path.join(folder, n), encoding='utf-8'))
            except ValueError as e:
                raise uc.Problem(f'custom art: {n} is not readable: {e}')
            if isinstance(data, dict) and data.get('models'):
                return n, data
    return None, None


def parts_slots(folder):
    """The slots (lower case) a parts folder fills, for the look (unit_look.locked_slots)."""
    try:
        _, data = _parts_manifest(folder)
    except uc.Problem:
        return set()
    return {str(m.get('slot', '')).lower() for m in (data or {}).get('models', []) if not m.get('attach')}


def scan_parts(folder):
    """A character in parts: {'models': [{'file', 'slot', 'version', 'data'}], 'textures', 'parts_list', 'standin',
    'skin'}. Raises Problem naming what is missing."""
    folder = (folder or '').strip().strip('"')
    if not folder:
        raise uc.Problem('custom art: give the folder that holds the parts')
    if not os.path.isdir(folder):
        raise uc.Problem(f'custom art: no folder at {folder}')
    name, data = _parts_manifest(folder)
    if not data:
        raise uc.Problem('custom art: no parts list in the folder. In Blender, Export Pharaoh Unit with "The model is: '
                         'Parts" (Unit Bridge add-on 0.5.7) writes one; or pick "the whole soldier"')
    models, seen = [], set()
    for m in data['models']:
        if m.get('attach'):
            continue
        f, slot, ver = m.get('file') or '', str(m.get('slot') or ''), str(m.get('version') or '1')
        if not slot or not re.fullmatch(r'[A-Za-z0-9_]+', slot) or not re.fullmatch(r'[a-z0-9_]+', ver):
            raise uc.Problem(f'custom art: {name}: the part {f} has no usable slot or version ({slot!r}, {ver!r})')
        if (slot.lower(), ver) in seen:
            raise uc.Problem(f'custom art: {name}: two parts are {slot} version {ver}')
        seen.add((slot.lower(), ver))
        path = os.path.join(folder, f)
        if not f.lower().endswith('.rigid_model_v2') or not os.path.isfile(path):
            raise uc.Problem(f'custom art: {name} lists {f}, which is not in the folder')
        models.append({'file': f, 'slot': slot, 'version': ver, 'data': open(path, 'rb').read(),
                       'objects': [str(o) for o in m.get('objects') or []]})
    if not models:
        raise uc.Problem(f'custom art: {name} lists no parts')
    names = sorted(os.listdir(folder))
    sets = {}
    for n in names:
        for suffix, _ in TEXTURES:
            if n.lower().endswith(f'_{suffix}.dds'):
                sets.setdefault(n[:-len(f'_{suffix}.dds')], {})[suffix] = n
    textures = {}
    for prefix, found in sorted(sets.items()):
        missing = [s_ for s_, _ in TEXTURES if s_ not in found]
        if missing:
            raise uc.Problem(f'custom art: the texture set {prefix} has no ' + ', '.join(f'_{x}.dds' for x in missing))
        textures[prefix] = {}
        for s_, _ in TEXTURES:
            b = open(os.path.join(folder, found[s_]), 'rb').read()
            if b[:4] != b'DDS ':
                raise uc.Problem(f'custom art: {found[s_]} is not a DDS texture')
            textures[prefix][s_] = (found[s_], b)
    st = data.get('standin')
    standin = None
    if st and os.path.isfile(os.path.join(folder, st)):
        standin = (st, open(os.path.join(folder, st), 'rb').read())
    return {'models': models, 'textures': textures, 'parts_list': data, 'standin': standin,
            'skin': [x for x in data.get('skin') or [] if x in textures], 'manifest': name}


STANDIN_SUFFIX = '_standin.rigid_model_v2'
STANDIN_SLOTS = {rmv2.TEX_DIFFUSE: 'diffuse', rmv2.TEX_NORMAL: 'normal', rmv2.TEX_SPECULAR: 'specular',
                 rmv2.TEX_MASK: 'mask', rmv2.TEX_GLOSS: 'specular'}


def standin_sets(found, textures):
    """Texture sets the far-away stand-in wears (the add-on 0.5.9 bakes its own, <name>_standin_*.dds)."""
    if not found.get('standin'):
        return set()
    try:
        m = rmv2.read(found['standin'][1])
    except ValueError:
        return set()
    out = set()
    for lod in m.lods:
        for part in lod.parts:
            first = part.material.texture(rmv2.TEX_DIFFUSE)
            prefix = first[:-len('_diffuse.dds')] if first.endswith('_diffuse.dds') else ''
            if prefix in textures:
                out.add(prefix)
    return out


def standin_model(data, tex_paths, tex_dir):
    """The add-on's stand-in with its texture paths pointed at the pack's copies. Its parts name their texture set
    as <set>_<suffix>.dds; the gloss slot gets the specular texture (its alpha is the gloss)."""
    try:
        m = rmv2.read(data)
    except ValueError as e:
        raise uc.Problem(f'custom art: the far-away stand-in is not readable: {e}')
    for lod in m.lods:
        for part in lod.parts:
            mat = part.material
            first = mat.texture(rmv2.TEX_DIFFUSE)
            prefix = first[:-len('_diffuse.dds')] if first.endswith('_diffuse.dds') else ''
            if prefix not in tex_paths:
                raise uc.Problem(f"custom art: the far-away stand-in's part {mat.name} wears the texture set "
                                 f"'{prefix or first}', which the model doesn't use; export the unit again from Blender")
            mat.textures = [(slot, tex_paths[prefix][STANDIN_SLOTS[slot]]) for slot, _ in mat.textures if slot in STANDIN_SLOTS]
            mat.texture_dir = tex_dir
    return rmv2.write(m), [sum(len(p.indices) // 3 for p in lod.parts) for lod in m.lods]


# ---------------------------------------------------------------- the copied unit's look

def unit_skeleton(gdb, land_unit):
    """The skeleton the unit's animations play on (land_units.man_animation -> battle_animations_table)."""
    lu = next((r for r in gdb.table('land_units')['rows'] if r['key'] == land_unit), None)
    anim = (lu or {}).get('man_animation')
    row = next((r for r in gdb.table('battle_animations_table')['rows'] if r['key'] == anim), None)
    return (row or {}).get('skeleton'), anim


def source_variant(gdb, src_unit, variant=None):
    """(variants row, definition path) of the unit being copied.
    variant: start from this variants row instead of the unit's unit_variants look (a chariot crew role's look;
    added by a separate AI, builder "chariot", see unit_chariot.py)."""
    uv = [{'variant': variant}] if variant else [r for r in gdb.table('unit_variants')['rows'] if r.get('unit') == src_unit]
    if not uv:
        raise uc.Problem(f'{src_unit} has no unit_variants row, so there is no model to start from')
    variants = {r['variant_name']: r for r in gdb.table('variants')['rows']}
    v = variants.get(uv[0]['variant'])
    if not v:
        raise uc.Problem(f"{src_unit}'s variant {uv[0]['variant']} is not in the variants table")
    return v, norm(f"variantmeshes/variantmeshdefinitions/{v['variant_filename']}.variantmeshdefinition")


def _metas(mesh):
    return [m.text for m in mesh.findall('META_DATA') if m.text] if mesh is not None else []


def blank_decal_dds():
    """A 4x4 DXT5 texture that is fully transparent: the skin material's decal slot filled with nothing."""
    head = struct.pack('<4sIIIIIII44sIIIIIIIIIIIII', b'DDS ', 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000, 4, 4, 16, 0, 1,
                       b'\0' * 44, 32, 0x4, 0x35545844, 0, 0, 0, 0, 0, 0x1000, 0, 0, 0, 0)
    return head + b'\0' * 16           # one BC3 block: alpha 0 everywhere, colour black


def _look_xml(data):
    """CA's look file (.variantmeshdefinition) as XML. Added by the coordinator (separate AI) after the unit sweep of
    8 Dec: some of CA's look files are not plain UTF-8 XML; read UTF-8 with or without a BOM and UTF-16, and say plainly
    what the file starts with when it still isn't XML, instead of crashing the check."""
    if isinstance(data, str):
        txt = data
    else:
        b = bytes(data or b'')
        if b[:2] in (b'\xff\xfe', b'\xfe\xff'):
            txt = b.decode('utf-16')
        else:
            txt = b.decode('utf-8-sig', 'replace')
    txt = txt.lstrip('\ufeff').strip()
    try:
        return ET.fromstring(txt)
    except ET.ParseError as e:
        head = (data[:24] if isinstance(data, (bytes, bytearray)) else data[:24].encode('utf-8', 'replace'))
        raise uc.Problem(f"custom art: the copied unit's look file can't be read ({e}); it starts with {head!r}. "
                         "Copy another unit, or tell the tool's author which unit this was") from None


def make_definition(vanilla_xml, wsmodel_path, mode, keep_decals=False, blank_decal=None):
    """The copied unit's variantmeshdefinition with the new model put in. Returns (text, notes).
    blank_decal: a texture path put in decal_diffuse instead of CA's face paint (the skin keeps blood and mud)."""
    root = _look_xml(vanilla_xml)
    slots = {s.get('name', '').lower(): s for s in root.findall('SLOT')}
    first = lambda name: (slots[name].find('VARIANT_MESH') if name in slots else None)
    notes = []
    if mode == 'whole':
        target = slots.get('body')
        metas = _metas(first('body')) + _metas(first('armor'))
        body = first('body')
        decals = {k: v for k, v in (body.attrib.items() if body is not None else []) if k.startswith('decal_')}
        if target is None:
            target = ET.SubElement(root, 'SLOT', {'name': 'Body'})
        for s in root.findall('SLOT'):
            name = s.get('name', '').lower()
            if s is target or s.get('attach_point') or name == 'quiver':
                continue
            if len(s):
                notes.append(f"emptied the {s.get('name')} slot ({len(s.findall('VARIANT_MESH'))} game models)")
            for c in list(s):
                s.remove(c)
            s.text = None
    elif mode == 'armour':
        decals = {}
        target = slots.get('armor')
        if target is None:
            raise uc.Problem('custom art: the copied unit has no Armor slot to replace; use "whole person"')
        metas = _metas(first('armor'))
    else:
        raise uc.Problem(f'custom art: unknown mode {mode!r}')
    for c in list(target):
        target.remove(c)
    target.text = None
    attrs = {'model': wsmodel_path}
    if keep_decals and decals:
        attrs.update(decals)
        if blank_decal and 'decal_diffuse' in attrs:
            attrs['decal_diffuse'] = blank_decal
            notes.append('the skin material gets no face paint or tattoos (a transparent decal texture)')
        else:
            notes.append('kept the body\'s decal settings (' + ', '.join(sorted(decals)) + ') for the skin material')
    mesh = ET.SubElement(target, 'VARIANT_MESH', attrs)
    seen = set()
    for m in metas:
        if m not in seen:
            seen.add(m)
            ET.SubElement(mesh, 'META_DATA').text = m
    ET.indent(root, '\t')
    return '<?xml version="1.0" ?>' + ET.tostring(root, encoding='unicode') + '\n', notes


def make_parts_definition(vanilla_xml, slots_ws, keep_others=False, keep_decals=False, blank_decal=None):
    """The copied unit's definition with each of the art's slots holding one VARIANT_MESH per version.
    slots_ws: {slot name: [wsmodel path per version]}. Returns (text, notes)."""
    root = _look_xml(vanilla_xml)
    slots = {s.get('name', '').lower(): s for s in root.findall('SLOT')}
    first = lambda name: (slots[name].find('VARIANT_MESH') if name in slots else None)
    body = first('body')
    decals = {k: v for k, v in (body.attrib.items() if body is not None else []) if k.startswith('decal_')}
    notes = []
    mine = {n.lower() for n in slots_ws}
    if not keep_others:
        for s in root.findall('SLOT'):
            name = s.get('name', '').lower()
            if name in mine or s.get('attach_point') or name == 'quiver':
                continue
            if len(s):
                notes.append(f"emptied the {s.get('name')} slot ({len(s.findall('VARIANT_MESH'))} game models)")
            for c in list(s):
                s.remove(c)
            s.text = None
    for name, paths in slots_ws.items():
        target = slots.get(name.lower())
        metas = _metas(first(name.lower()))
        if target is None:
            target = ET.SubElement(root, 'SLOT', {'name': name})
        for c in list(target):
            target.remove(c)
        target.text = None
        for path in paths:
            attrs = {'model': path}
            if name.lower() == 'body' and keep_decals and decals:
                attrs.update(decals)
                if blank_decal and 'decal_diffuse' in attrs:
                    attrs['decal_diffuse'] = blank_decal
            mesh = ET.SubElement(target, 'VARIANT_MESH', attrs)
            for m in dict.fromkeys(metas):
                ET.SubElement(mesh, 'META_DATA').text = m
        notes.append(f"{target.get('name')}: {len(paths)} version(s) of yours")
    if keep_decals and decals and 'body' in mine:
        notes.append('the skin material gets no face paint or tattoos (a transparent decal texture)' if blank_decal
                     else 'kept the body\'s decal settings for the skin material')
    ET.indent(root, '\t')
    return '<?xml version="1.0" ?>' + ET.tostring(root, encoding='unicode') + '\n', notes


def make_material(template, name, tex_paths):
    text = template.decode('utf-8-sig') if isinstance(template, bytes) else template
    text, n = re.subn(r'<name>[^<]*</name>', f'<name>{name}</name>', text, count=1)
    if n != 1:
        raise uc.Problem('custom art: CA\'s template material has no <name>; the game files may have changed')
    for suffix, slot in TEXTURES:
        text, n = re.subn(rf'(<slot>{slot}</slot>\s*<source>)[^<]*(</source>)',
                          lambda m: m.group(1) + tex_paths[suffix] + m.group(2), text)
        if n != 1 and suffix != 'mask':     # CA's skin material has no faction mask slot
            raise uc.Problem(f'custom art: CA\'s template material has no {slot}; the game files may have changed')
    return text


def match_parts(info, textures, parts_list):
    """The texture set each model part wears: [[set prefix per part] per LOD]."""
    prefixes = sorted(textures)
    by_object = {}
    for entry in (parts_list or {}).get('parts', []):
        by_object[str(entry.get('object', '')).lower()] = entry.get('sets') or []
    out = []
    for lod_names in info['names']:
        row = []
        for name in lod_names:
            if len(prefixes) == 1:
                row.append(prefixes[0]); continue
            if not parts_list:
                raise uc.Problem('custom art: the folder has several texture sets but no *_parts.json saying which part '
                                 'wears which. Export the textures again with the Blender add-on 0.5.1 or later')
            base = re.sub(r'(_split\d+)?(_instance\d+)?$', '', name)
            m = re.match(r'^(.*)_part(\d+)$', base)
            obj, k = (m.group(1), int(m.group(2)) - 1) if m and m.group(1).lower() in by_object else (base, 0)
            if obj.lower() not in by_object and len(name) >= 31:
                # a model part's name holds 31 characters: a longer object name comes back cut (separate AI, parts mode)
                cut = [o for o in by_object if o.startswith(base.lower())]
                if len(cut) == 1:
                    obj, k = cut[0], 0
            sets = by_object.get(obj.lower())
            if not sets or k >= len(sets):
                raise uc.Problem(f"custom art: the model part '{name}' matches no object in the *_parts.json "
                                 f"({', '.join(sorted(by_object)) or 'none listed'}). Export the textures and the .glb "
                                 "from the same Blender scene")
            if sets[k] not in textures:
                raise uc.Problem(f"custom art: the part '{name}' wears the texture set {sets[k]}, which is not in the folder")
            row.append(sets[k])
        out.append(row)
    return out


def make_wsmodel(geometry, materials):
    """materials: [[material path per part] per LOD]."""
    lines = ['<model version="1">', f" <geometry>{geometry.replace('/', chr(92))}</geometry>", ' <materials>']
    for lod, row in enumerate(materials):
        for part, material in enumerate(row):
            lines.append(f'  <material lod_index="{lod}" part_index="{part}">{material}</material>')
    lines += [' </materials>', '</model>', '']
    return '\n'.join(lines)


class _Overlay:
    """The game's files with the mod's own on top, for the model-chain check."""
    def __init__(self, files, mine):
        self.files, self.mine = files, {norm(k): v for k, v in mine.items()}

    def exists(self, p):
        return norm(p) in self.mine or self.files.exists(p)

    def read(self, p):
        return self.mine[norm(p)] if norm(p) in self.mine else self.files.read(p)

    def is_encrypted(self, p):
        return norm(p) not in self.mine and self.files.is_encrypted(p)


# ---------------------------------------------------------------- the build

PART_BUDGET = {'body': 6800, 'helm': 4900, 'armor': 8200, 'boots': 1100, 'bracelet': 1600, 'amulet': 1600, 'beard': 1600}


def _part_warnings(m, info):
    limit = PART_BUDGET.get(m['slot'].lower())
    first = info['tris'][0] if info.get('tris') else 0
    if limit and first > 1.5 * limit:
        return [f"{m['slot']} {m['version']}: {first:,} triangles at full detail; CA's are about {limit:,}"]
    return []


def _parts_art(gdb, art, src_unit):
    found = scan_parts(art.get('folder'))
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    skel, anim = unit_skeleton(gdb, (mu.get(src_unit) or {}).get('land_unit', src_unit)) if src_unit else (None, None)
    infos, warnings = [], []
    for m in found['models']:
        info = rmv2_info(m['data'])
        warnings += [f"{m['file']}: {w}" for w in _skeleton_warnings(info, skel, anim)] + _part_warnings(m, info)
        own = {'parts': [e for e in found['parts_list'].get('parts', []) if e.get('object') in m['objects']]}
        infos.append((m, info, match_parts(info, found['textures'], own if m['objects'] else found['parts_list'])))
    return found, infos, skel, anim, warnings


def describe_parts(gdb, files, art, src_unit):
    found, infos, skel, anim, warnings = _parts_art(gdb, art, src_unit)
    for m, info, wear in infos:
        try:
            check_lods(info, wear)
        except uc.Problem as e:
            warnings.append(f"{m['file']}: " + str(e).replace('custom art: ', '') + ' (Build will refuse this)')
    worn = {x for _, _, wear in infos for row in wear for x in row}
    unused = sorted(set(found['textures']) - worn - standin_sets(found, found['textures']))
    if unused:
        warnings.append('texture sets no part wears (left out of the pack): ' + ', '.join(unused))
    standin = None
    if found.get('standin'):
        try:
            sm = rmv2.read(found['standin'][1])
            standin = f"{found['standin'][0]} ({' / '.join(str(sum(len(p.indices) // 3 for p in l.parts)) for l in sm.lods)} triangles)"
        except ValueError as e:
            warnings.append(f"the far-away stand-in {found['standin'][0]} is not readable: {e} (Build will refuse this)")
    return {'parts_mode': True, 'manifest': found['manifest'], 'standin': standin,
            'models': [{'file': m['file'], 'slot': m['slot'], 'version': m['version'], 'skeleton': info['skeleton'],
                        'lods': info['lods'], 'tris': info['tris'],
                        'wear': sorted(set(wear[0]))} for m, info, wear in infos],
            'texture_sets': sorted(found['textures']), 'skin_default': found['skin'],
            'unit_skeleton': skel, 'unit_animations': anim, 'warnings': warnings}


def describe(gdb, files, art, src_unit):
    """What the page shows after "Check folder": the files found and anything that won't work."""
    if (art.get('mode') or 'whole') == 'parts':
        return describe_parts(gdb, files, art, src_unit)
    found = scan_folder(art.get('folder'))
    info = rmv2_info(found['model'][1])
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    skel, anim = unit_skeleton(gdb, (mu.get(src_unit) or {}).get('land_unit', src_unit)) if src_unit else (None, None)
    warnings = _skeleton_warnings(info, skel, anim) + _budget_warnings(info, art.get('mode'))
    wear = match_parts(info, found['textures'], found['parts_list'])
    try:
        check_lods(info, wear)
    except uc.Problem as e:
        warnings.append(str(e).replace('custom art: ', '') + ' (Build will refuse this)')
    unused = sorted(set(found['textures']) - {s for row in wear for s in row} - standin_sets(found, found['textures']))
    if unused:
        warnings.append('texture sets no model part wears (left out of the pack): ' + ', '.join(unused))
    standin = None
    if found.get('standin'):
        try:
            sm = rmv2.read(found['standin'][1])
            standin = f"{found['standin'][0]} ({' / '.join(str(sum(len(p.indices) // 3 for p in l.parts)) for l in sm.lods)} triangles)"
        except ValueError as e:
            warnings.append(f"the far-away stand-in {found['standin'][0]} is not readable: {e} (Build will refuse this)")
    return {'model': found['model'][0], 'model_bytes': len(found['model'][1]), 'version': info['version'],
            'standin': standin,
            'skeleton': info['skeleton'], 'lods': info['lods'], 'parts': info['parts'], 'tris': info['tris'],
            'texture_sets': sorted(found['textures']),
            'wear': [{'part': n or f'part {i + 1}', 'set': s} for i, (n, s) in enumerate(zip(info['names'][0], wear[0]))],
            'unit_skeleton': skel, 'unit_animations': anim, 'warnings': warnings}


def _skeleton_warnings(info, skel, anim):
    w = []
    if info['skeleton'] not in SKELETONS:
        w.append(f"the model is bound to '{info['skeleton'] or 'no skeleton'}'; Pharaoh's soldiers use humanoid01s "
                 "(set AssetEditor's game to Pharaoh and keep the //skeleton// marker from the Blender add-on)")
    elif skel and info['skeleton'] != skel and {info['skeleton'], skel} != {'humanoid01', 'humanoid01s'}:   # either way round
        # (coordinator, unit sweep 8 Dec: CA's own humanoid01s soldiers play humanoid01 tables, e.g. the switch tables)
        w.append(f"the model is bound to {info['skeleton']} but the unit's animations ({anim}) play on {skel}")
    if info['version'] != 7:
        w.append(f"the model is RMV2 version {info['version']}; Pharaoh's own models are version 7")
    return w


def _not_ca_gaps(files, src_vmd, missing, u, warns):
    """The files missing from the new look that CA's own look of the copied unit does not miss as well. Added by the
    coordinator (separate AI) after the unit sweep of 8 Dec: 21 of 186 units with an own model were refused because a
    part kept from CA's look (a torch) names a texture CA never shipped (testdata/textures/wh_torch_gloss_map.dds). The
    game lives with that gap in its own units, so it becomes a warning; a gap only the new look has stays a problem."""
    if not missing:
        return missing
    try:
        _, ca_missing, _ = Checker(None, files).walk(norm(src_vmd))
    except Exception:
        return missing
    ca_missing = set(ca_missing)
    theirs = [m for m in missing if m in ca_missing]
    if theirs:
        warns.append(f"{u.get('key')}: a part kept from {u.get('clone_from')}'s look names files the game itself doesn't "
                     f"have ({', '.join(theirs[:3])}); CA's own unit has the same gap, so it is left as it is")
    return [m for m in missing if m not in ca_missing]


def build_parts(gdb, files, u, rows, mod, warns, log):
    """A character in parts: one model per slot and version, each slot of the definition holding its versions."""
    art = u.get('art') or {}
    key = u['key']
    found, infos, skel, anim, warnings = _parts_art(gdb, art, u['clone_from'])
    for w in warnings:
        warns.append(f'{key}: {w}')
    for m, info, wear in infos:
        try:
            check_lods(info, wear)
        except uc.Problem as e:
            raise uc.Problem(f"{str(e).replace('custom art: ', 'custom art: ' + m['file'] + ': ', 1)}")
    sk = next((i['skeleton'] for _, i, _ in infos if i['skeleton'] in SKELETONS), 'humanoid01s')
    base = f'variantmeshes/_variantmodels/{sk}/{mod}/{key}'
    used = sorted({x for _, _, wear in infos for row in wear for x in row} | standin_sets(found, found['textures']))
    label = {p: f'{key}_{i + 1}' for i, p in enumerate(used)}
    skin = set(art['skin'] if 'skin' in art else found['skin'])
    unknown = sorted(skin - set(found['textures']))
    if unknown:
        raise uc.Problem(f"custom art: the skin texture set {unknown[0]} is not in the folder (Check folder again)")
    kinds = sorted({(x, v) for _, info, wear in infos for row_s, row_v in zip(wear, info['vtypes'])
                    for x, v in zip(row_s, row_v)})
    kind_name = lambda p, v: 'skin4' if (p in skin and v == 4) else TEMPLATES[v][0]
    material = {(p, v): f'{base}/materials/{label[p]}_{kind_name(p, v)}.xml.material' for p, v in kinds}
    tex_paths = {p: {x: f'{base}/tex/{label[p]}_{x}.dds' for x, _ in TEXTURES} for p in used}
    log.setdefault('art_textures', {})[key] = tex_paths   # for colour variants (separate AI, builder "variety", unit_variety.py)
    vmd = f'variantmeshes/variantmeshdefinitions/{key}.variantmeshdefinition'
    out, slots_ws = {}, {}
    for m, info, wear in infos:
        mk = f"{key}_{m['slot'].lower()}_{m['version']}"
        geometry, wsmodel = f'{base}/{mk}.rigid_model_v2', f'{base}/{mk}.wsmodel'
        for p in (geometry, wsmodel):
            if files.exists(p):
                raise uc.Problem(f'custom art: the game already has {p}; give the unit another key')
        out[geometry] = m['data']
        out[wsmodel] = make_wsmodel(geometry, [[material[(p, v)] for p, v in zip(rs, rv)]
                                               for rs, rv in zip(wear, info['vtypes'])]).encode('utf-8')
        slots_ws.setdefault(m['slot'], []).append(wsmodel)
    if files.exists(vmd):
        raise uc.Problem(f'custom art: the game already has {vmd}; give the unit another key')
    src_row, src_vmd = source_variant(gdb, u['clone_from'], u.get('variant_from'))   # variant_from: unit_chariot.py
    if not files.exists(src_vmd):
        raise uc.Problem(f"custom art: {u['clone_from']}'s model definition {src_vmd} is not in the game's packs")
    blank = None if art.get('decals') else f'{base}/tex/{key}_no_decal'
    definition, notes = make_parts_definition(files.read(src_vmd), slots_ws, keep_others=bool(art.get('keep_others')),
                                              keep_decals=bool(skin), blank_decal=blank)
    out[vmd] = definition.encode('utf-8')
    templates = {v: files.read(TEMPLATES[v][1]) for v in {v for _, v in kinds}}
    if skin:
        if not files.exists(SKIN_TEMPLATE):
            raise uc.Problem(f'custom art: CA\'s skin material {SKIN_TEMPLATE} is not in the game\'s packs')
        templates['skin4'] = files.read(SKIN_TEMPLATE)
    for p, v in kinds:
        k = kind_name(p, v)
        out[material[(p, v)]] = make_material(templates['skin4' if k == 'skin4' else v], f'{label[p]}_{k}.xml',
                                              tex_paths[p]).encode('utf-8')
    for p in used:
        for x, _ in TEXTURES:
            out[tex_paths[p][x]] = found['textures'][p][x][1]
    if blank and skin:
        out[blank + '.texture_array'] = (blank + '_01').replace('/', '\\').encode('ascii') + b'\r\n'
        out[blank + '_01.dds'] = blank_decal_dds()
    ck = Checker(None, _Overlay(files, out))
    _, missing, errors = ck.walk(norm(vmd))
    missing = _not_ca_gaps(files, src_vmd, missing, u, warns)
    if missing or errors:
        raise uc.Problem(f'custom art: the model chain does not resolve: ' + '; '.join(
            [f'missing {m}' for m in missing[:5]] + errors[:3]))
    if key in gdb.keys_of('variants', 'variant_name'):
        raise uc.Problem(f'custom art: the game already has a variant called {key}; give the unit another key')
    v = dict(src_row); v['variant_name'] = key; v['variant_filename'] = key
    if found.get('standin'):
        stand_path = f'{base}/{key}_standin.rigid_model_v2'
        out[stand_path], stand_tris = standin_model(found['standin'][1], tex_paths, f'{base}/tex/')
        v['low_poly_filename'] = stand_path[len('variantmeshes/_variantmodels/'):-len('.rigid_model_v2')].replace('/', '\\')
        notes.append(f"far-away stand-in {found['standin'][0]} ({' / '.join(str(t) for t in stand_tris)} triangles)")
    elif v.get('low_poly_filename') and not art.get('keep_others'):
        notes.append(f"no far-away stand-in (was {v['low_poly_filename']}): the unit keeps its own model until the picture card")
        v['low_poly_filename'] = ''
    rows.setdefault('variants', []).append(v)
    mine = [r for r in rows.get('unit_variants', []) if r.get('unit') == key]
    if not mine:
        raise uc.Problem(f'custom art: {key} has no unit_variants row to point at the new model')
    for r in mine:
        r['variant'] = key
    log.setdefault('notes', []).append(
        f"Own parts: {found['manifest']} ({len(infos)} part model(s), {len(used)} texture set(s)"
        f"{', skin: ' + ', '.join(sorted(skin)) if skin else ''}); " + '; '.join(notes))
    return out


def build(gdb, files, u, rows, mod, warns, log):
    """Add the unit's own art: returns {pack path: bytes}, and changes `rows` (the unit's new table rows)."""
    art = u.get('art') or {}
    key, mode = u['key'], art.get('mode') or 'whole'
    if mode == 'parts':
        return build_parts(gdb, files, u, rows, mod, warns, log)
    found = scan_folder(art.get('folder'))
    info = rmv2_info(found['model'][1])
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    skel, anim = unit_skeleton(gdb, mu[u['clone_from']]['land_unit'])
    for w in _skeleton_warnings(info, skel, anim) + _budget_warnings(info, mode):
        warns.append(f'{key}: {w}')

    folder = info['skeleton'] if info['skeleton'] in SKELETONS else 'humanoid01s'
    base = f'variantmeshes/_variantmodels/{folder}/{mod}/{key}'
    geometry = f'{base}/{key}.rigid_model_v2'
    wsmodel = f'{base}/{key}.wsmodel'
    wear = match_parts(info, found['textures'], found['parts_list'])
    check_lods(info, wear)
    used = [p for p in sorted(found['textures']) if any(p in row for row in wear)
            or p in standin_sets(found, found['textures'])]   # the stand-in's own textures (add-on 0.5.9)
    label = {p: key if len(used) == 1 else f'{key}_{i + 1}' for i, p in enumerate(used)}
    skin = set(art.get('skin') or [])
    unknown = sorted(skin - set(found['textures']))
    if unknown:
        raise uc.Problem(f"custom art: the skin texture set {unknown[0]} is not in the folder (Check folder again)")
    kinds = sorted({(s, v) for row_s, row_v in zip(wear, info['vtypes']) for s, v in zip(row_s, row_v)})
    kind_name = lambda p, v: 'skin4' if (p in skin and v == 4) else TEMPLATES[v][0]
    material = {(p, v): f'{base}/materials/{label[p]}_{kind_name(p, v)}.xml.material' for p, v in kinds}
    tex_paths = {p: {s: f'{base}/tex/{label[p]}_{s}.dds' for s, _ in TEXTURES} for p in used}
    log.setdefault('art_textures', {})[key] = tex_paths   # for colour variants (separate AI, builder "variety", unit_variety.py)
    vmd = f'variantmeshes/variantmeshdefinitions/{key}.variantmeshdefinition'
    for p in (vmd, wsmodel, geometry):
        if files.exists(p):
            raise uc.Problem(f'custom art: the game already has {p}; give the unit another key')

    src_row, src_vmd = source_variant(gdb, u['clone_from'], u.get('variant_from'))   # variant_from: unit_chariot.py
    if not files.exists(src_vmd):
        raise uc.Problem(f"custom art: {u['clone_from']}'s model definition {src_vmd} is not in the game's packs")
    blank = None if art.get('decals') else f'{base}/tex/{key}_no_decal'     # CA writes decal paths without .dds
    definition, notes = make_definition(files.read(src_vmd), wsmodel, mode, keep_decals=bool(art.get('skin')),
                                        blank_decal=blank)
    templates = {v: files.read(TEMPLATES[v][1]) for v in {v for _, v in kinds}}
    if skin:
        if not files.exists(SKIN_TEMPLATE):
            raise uc.Problem(f'custom art: CA\'s skin material {SKIN_TEMPLATE} is not in the game\'s packs')
        templates['skin4'] = files.read(SKIN_TEMPLATE)
    out = {
        geometry: found['model'][1],
        wsmodel: make_wsmodel(geometry, [[material[(p, v)] for p, v in zip(rs, rv)]
                                         for rs, rv in zip(wear, info['vtypes'])]).encode('utf-8'),
        vmd: definition.encode('utf-8'),
    }
    for p, v in kinds:
        k = kind_name(p, v)
        out[material[(p, v)]] = make_material(templates['skin4' if k == 'skin4' else v], f'{label[p]}_{k}.xml',
                                              tex_paths[p]).encode('utf-8')
    for p in used:
        for s, _ in TEXTURES:
            out[tex_paths[p][s]] = found['textures'][p][s][1]
    if blank and art.get('skin'):
        # CA's decal_diffuse names a .texture_array: text, one texture per line, backslashes, no extension, CRLF
        # (checked on phar_egy_gen_generic_facepaint.texture_array). Its face paint is 99.5% alpha 0: a fully
        # transparent texture paints nothing and leaves the skin's blood and mud alone.
        out[blank + '.texture_array'] = (blank + '_01').replace('/', '\\').encode('ascii') + b'\r\n'
        out[blank + '_01.dds'] = blank_decal_dds()

    # the model chain must resolve with the mod's files on top of the game's
    ck = Checker(None, _Overlay(files, out))
    _, missing, errors = ck.walk(norm(vmd))
    missing = _not_ca_gaps(files, src_vmd, missing, u, warns)
    if missing or errors:
        raise uc.Problem(f'custom art: the model chain does not resolve: ' + '; '.join(
            [f'missing {m}' for m in missing[:5]] + errors[:3]))

    if key in gdb.keys_of('variants', 'variant_name'):
        raise uc.Problem(f'custom art: the game already has a variant called {key}; give the unit another key')
    v = dict(src_row); v['variant_name'] = key; v['variant_filename'] = key
    if mode == 'armour':
        # Added by the same separate AI (v0.5.5 armour workflow): the body is CA's, so the copied unit's far-away
        # stand-in still fits (unit_look.py can pick another); the add-on writes no stand-in for armour only.
        notes.append(f"far away: CA's stand-in {v.get('low_poly_filename') or '(none)'} (the body is CA's)")
    elif found.get('standin'):
        # The add-on's low-poly copy of this model: what the game draws past 500 m, before the flat picture card.
        stand_path = f'{base}/{key}_standin.rigid_model_v2'
        out[stand_path], stand_tris = standin_model(found['standin'][1], tex_paths, f'{base}/tex/')
        v['low_poly_filename'] = stand_path[len('variantmeshes/_variantmodels/'):-len('.rigid_model_v2')].replace('/', '\\')
        notes.append(f"far-away stand-in {found['standin'][0]} ({' / '.join(str(t) for t in stand_tris)} triangles)")
    elif v.get('low_poly_filename'):
        # The copied unit's far-away stand-in is CA's generic soldier, so the unit would turn into it at a distance.
        # Left empty (as in 120 of CA's own unit variants), the unit keeps its own LODs until the flat picture card.
        notes.append(f"no far-away stand-in (was {v['low_poly_filename']}): the unit keeps its own model until the picture card")
        v['low_poly_filename'] = ''
    rows.setdefault('variants', []).append(v)
    mine = [r for r in rows.get('unit_variants', []) if r.get('unit') == key]
    if not mine:
        raise uc.Problem(f'custom art: {key} has no unit_variants row to point at the new model')
    for r in mine:
        r['variant'] = key
    log.setdefault('notes', []).append(
        f"Own model: {found['model'][0]} ({info['lods']} LOD(s), {info['parts'][0]} part(s), {len(used)} texture set(s), "
        f"skeleton {info['skeleton']}), "
        f"{MODES[mode].split(':')[0].lower()}; " + ('; '.join(notes) if notes else 'no game models removed'))
    return out
