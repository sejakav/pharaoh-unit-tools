"""Your own horses (roadmap D10 P3, part P0): a copied horseman or chariot unit's horses wear the user's horse model.

Written 8 Dec 2026 by a separate AI (Claude, builder "horse"), not by this toolkit's author. Design:
docs/designs/horse.md. Untested in game.

How a unit's horses get their look (Assembly Kit rows and the schema; the mounts rows are read from data.pack, as the
user allowed on 8 Dec 2026):
  land_units.mount -> mounts (key, animation, entity, audio_armour_type, variant, voiceover)
  mounts.variant   -> variants -> variantmeshdefinitions/<variant_filename>.variantmeshdefinition
  mounts.animation -> battle_animations_table.skeleton (horse01 for horses; camel01 camels, oxen01 oxen)
Horsemen have one horse per man, chariots 2 per chariot; both go through land_units.mount.

Spec field on a copied unit:  "horse": {"folder": <a folder the Unit Bridge add-on wrote>}
The folder holds a model bound to the horse01 skeleton (the add-on's "Add Rig from Skeleton File" with the
horse01.anim that copy_for_blender() copies), its texture sets, and maybe the add-on's far-away stand-in.
apply() adds, under the unit's own key only (no CA row or file changes):
  variantmeshes/_variantmodels/horse01/<mod>/<key>_horse/ (model, wsmodel, materials, textures, stand-in),
  variantmeshes/variantmeshdefinitions/<key>_horse.variantmeshdefinition (CA's horse look with the user's model
      as the whole horse: in CA's body or horse slot (round 7: the real slot names); trappings, Skin, reins and mane
      slots emptied),
  variants <key>_horse (copy of CA's horse look), mounts <key>_horse (copy of CA's mount row, variant -> ours),
  and points the unit's land_units.mount at <key>_horse. The animations (CA's hr1_warhorse / _draught clips),
  the entity (speed, mass) and sounds stay CA's.

Round 8 (a separate AI, Claude, builder "beasts"; docs/designs/beasts.md): the same for oxen (oxen01, the Sea Peoples'
oxen chariot) and camels (camel01, camel riders and pack camels). MOUNTS below lists each mount skeleton with its
words and suffix; horses build exactly as before (<key>_horse, the same paths and messages). Oxen and camels get
<key>_oxen / <key>_camel under variantmeshes/_variantmodels/<oxen01|camel01>/<mod>/. Untested in game.
"""
import json
import os

import unit_art as ua
import unit_creator as uc
from assets import Checker, norm

SKELETON = 'horse01'
WHOLE_TRIS = 15000        # a warning above this at full detail (CA's bare horse body file suggests far fewer)
SUFFIX = '_horse'         # our rows and files: <key>_horse
CA_LOOK = (None, '', 'ca')
BEASTS = {'camel01': 'camels', 'oxen01': 'oxen'}

# ---- round 8 (separate AI, builder "beasts"; docs/designs/beasts.md): every mount skeleton the tools know.
# skeleton: (one, many, suffix of our rows and files, the add-on carries this rig built in). Bone counts from the
# game's pack index (.bone_inv_trans_mats: 8 bytes + 48 per bone) and CA's skeleton files read on 8 Dec 2026: horse01
# 99, oxen01 110, camel01 53. The add-on carries all three (Add Pharaoh Horse / Ox / Camel Rig). CA's looks:
# phar_sea_pel_oxen [body (3 coats), Skin, trappings], phar_uga_camel [body (3 coats)] (the body slot holds the animal).
MOUNTS = {'horse01': ('horse', 'horses', '_horse', True),
          'oxen01': ('ox', 'oxen', '_oxen', True),
          'camel01': ('camel', 'camels', '_camel', True)}


def words(skel):
    """(one, many, suffix, built in) of a mount skeleton; a horse's when the skeleton is unknown."""
    return MOUNTS.get(skel) or MOUNTS[SKELETON]


def rig_hint(skel):
    """What to do in Blender to get this mount's rig (plain words)."""
    if words(skel)[3]:
        return (f"Add Pharaoh {words(skel)[0].capitalize()} Rig (or Add Rig from Skeleton File with the {skel}.anim "
                "that Copy CA's mount for Blender wrote)")
    return (f"Add Rig from Skeleton File with the {skel}.anim that Copy CA's mount for Blender wrote "
            "(the add-on carries no built-in " + words(skel)[0] + " rig yet)")


def parts_dir_name(gdb, unit):
    """Copy CA's mount for Blender's default folder name under out\\ca_parts: <unit>_horse / _oxen / _camel."""
    try:
        mu = _one(_rows(gdb, 'main_units'), 'unit', unit) or {}
        land = _one(_rows(gdb, 'land_units'), 'key', mu.get('land_unit')) or {}
        skel = mount_chain(gdb, land.get('mount'))[3] if land.get('mount') else ''
    except Exception:
        skel = ''
    return f'{unit}{words(skel)[2]}'


def _rows(gdb, t):
    return gdb.table(t)['rows']


# ---- round 7 (separate AI, builder "realdata"; docs/designs/realdata.md): CA's real horse look slots
# Read on the user's PC (8 Dec 2026): chariot horses [body, trappings] (Pharaoh), [body, Skin, trappings] (Troy heavy:
# the mane-and-coat horse in body, the reins in "Skin"), [body, Skin] (Thracian); cavalry horses [reins, horse] and
# [horse, reins] (the coat in "horse", the reins or light trappings in "reins"). So the whole horse goes in the slot
# named body or horse (CA's own name and place kept); every other slot (trappings, Skin, reins, mane) is emptied.
BODY_SLOT_NAMES = ('body', 'horse')
# round 8 (beasts): CA's ox and camel looks (read 8 Dec 2026) hold the animal in "body" too: phar_sea_pel_oxen
# [body, Skin, trappings], phar_uga_camel [body]. The animal's own names are accepted as well, in case a mod's look
# uses them; anything else gets a Body slot added (unit_art's way), as for horses.
MOUNT_SLOT_NAMES = BODY_SLOT_NAMES + ('camel', 'ox', 'oxen', 'mount')


def body_slot(names, attach=None):
    """The slot of CA's horse look that holds the horse itself: 'body' or 'horse' (CA's spelling), '' if neither.
    Round 8 (beasts): also 'camel', 'ox', 'oxen' or 'mount'. attach ({slot: attach point}) is accepted for callers
    and not used: an attach-point slot is never the animal."""
    low = {str(n).lower(): n for n in names if not (attach or {}).get(n)}
    return next((low[k] for k in MOUNT_SLOT_NAMES if k in low), '')


def make_definition(vanilla_xml, wsmodel_path, noun='horse'):
    """CA's horse look with your model as the whole horse: (text, notes). Your model goes in CA's body or horse slot
    (a Body slot is added only if CA's look has neither); every other slot without an attach point is emptied."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(vanilla_xml.lstrip(b'\xef\xbb\xbf') if isinstance(vanilla_xml, bytes) else vanilla_xml)
    slots = root.findall('SLOT')
    name = body_slot([x.get('name', '') for x in slots], {x.get('name', ''): x.get('attach_point') for x in slots})
    if not name:   # unit_art's way: a Body slot is added
        return ua.make_definition(vanilla_xml, wsmodel_path, 'whole')
    target = next(x for x in slots if x.get('name', '') == name)
    first = target.find('VARIANT_MESH')
    metas = [m.text for m in first.findall('META_DATA') if m.text] if first is not None else []
    notes = []
    for x in slots:
        if x is target or x.get('attach_point'):
            continue
        if len(x):
            notes.append(f"emptied the {x.get('name')} slot ({len(x.findall('VARIANT_MESH'))} game models)")
        for c in list(x):
            x.remove(c)
        x.text = None
    for c in list(target):
        target.remove(c)
    target.text = None
    mesh = ET.SubElement(target, 'VARIANT_MESH', {'model': wsmodel_path})
    for m in dict.fromkeys(metas):
        ET.SubElement(mesh, 'META_DATA').text = m
    notes.insert(0, f"your {noun} in CA's {name} slot")
    ET.indent(root, '\t')
    return '<?xml version="1.0" ?>' + ET.tostring(root, encoding='unicode') + '\n', notes


def _one(rows, col, val):
    return next((r for r in rows if r.get(col) == val), None) if val not in (None, '') else None


def wanted(u):
    """The spec's horse folder settings, or None (the horses keep CA's look)."""
    h = u.get('horse')
    return h if isinstance(h, dict) and h not in CA_LOOK else None


def definition_path(variant_row):
    return norm(f"variantmeshes/variantmeshdefinitions/{(variant_row or {}).get('variant_filename') or ''}.variantmeshdefinition")


def mount_chain(gdb, mount_key):
    """(mounts row or None, variants row or None, definition path, skeleton of its animations)."""
    mt = _one(_rows(gdb, 'mounts'), 'key', mount_key)
    if mt is None:
        return None, None, '', ''
    v = _one(_rows(gdb, 'variants'), 'variant_name', mt.get('variant'))
    skel = (_one(_rows(gdb, 'battle_animations_table'), 'key', mt.get('animation')) or {}).get('skeleton', '')
    return mt, v, definition_path(v) if v else '', skel


# ---------------------------------------------------------------- the page (read-only)

def add_to(gdb, files, desc):
    """unit_chariot.describe()'s result with what the Horses choice needs under desc['horse']['own']."""
    h = desc.get('horse') if isinstance(desc, dict) else None
    if not h:
        return desc
    try:
        mt, v, vmd, skel = mount_chain(gdb, h.get('key'))
    except Exception as e:   # a table the schema doesn't know: the page says so, nothing breaks
        h['own'] = {'can': False, 'why': f"the game's mounts could not be read ({type(e).__name__}: {e})"}
        return desc
    one, many, suffix, builtin = words(skel)   # round 8 (beasts): the mount's own words, suffix and rig
    own = {'skeleton': skel, 'look_file': vmd, 'look_found': bool(vmd and files.exists(vmd)),
           'standin': (v or {}).get('low_poly_filename', ''), 'can': False, 'why': '',
           'noun': one, 'plural': many, 'suffix': suffix, 'builtin_rig': builtin}
    if mt is None:
        own['why'] = f"its mount {h.get('key')} is not in the game's mounts table"
    elif skel not in MOUNTS:
        own['why'] = (f"its {BEASTS.get(skel, 'animals')} move on the {skel or 'unknown'} skeleton; only horses, oxen "
                      f"and camels ({', '.join(MOUNTS)}) can wear your model for now")
    elif v is None:
        own['why'] = f"its {one} look {mt.get('variant')} is not in the game's variants table"
    else:
        own['can'] = True
    if own['look_found']:
        attach = {}
        try:
            import unit_card_render as ucr
            got = ucr._slots(files, vmd)
            own['slots'] = [s for s, _a, _m in got]
            attach = {s: a for s, a, _m in got}
        except Exception:
            own['slots'] = []
        # round 7 (realdata): where your horse goes, and what is emptied
        own['body_slot'] = body_slot(own['slots'], attach)
        own['emptied'] = [x for x in dict.fromkeys(own['slots']) if x != own['body_slot']]
    h['own'] = own
    return desc


def check_folder(folder, skeleton=SKELETON):
    """Check folder for the Horses choice: {model, lods, tris, texture_sets, standin, warnings} (Problem if unusable).
    Round 8 (beasts): skeleton = the mount's (horse01, oxen01 or camel01; the page sends it)."""
    skeleton = skeleton if skeleton in MOUNTS else SKELETON
    found = _scan(folder, skeleton)
    info = ua.rmv2_info(found['model'][1])
    return {'model': found['model'][0], 'lods': info['lods'], 'tris': info['tris'], 'skeleton': info['skeleton'],
            'texture_sets': sorted(found['textures']), 'standin': (found.get('standin') or (None,))[0],
            'warnings': _warnings(info, skeleton), 'expected': skeleton}


def _scan(folder, skel=SKELETON):
    one = words(skel)[0]
    try:
        return ua.scan_folder(folder)
    except uc.Problem as e:
        msg = str(e).replace('custom art: ', f'your {one}: ')
        if 'no model in the folder' in msg:
            msg = (f"your {one}: no model in the folder. In Blender, Export Pharaoh Unit with your {one} on the {one} "
                   "rig writes it there")
        elif 'character in parts' in msg:
            msg = f'your {one}: the folder holds a model in parts; a {one} comes as one model (export it whole)'
        raise uc.Problem(msg)


def _warnings(info, skel=SKELETON):
    w = []
    one = words(skel)[0]
    if info['skeleton'] != skel and skel == SKELETON:   # a horse: as before (round 6/7 words)
        w.append(f"the model is bound to {info['skeleton'] or 'no skeleton'}, not to the horse skeleton (horse01): in "
                 "Blender, use Add Pharaoh Horse Rig (or Add Rig from Skeleton File with the horse01.anim that Copy "
                 "CA's mount for Blender wrote), and bind your horse to that rig")
    elif info['skeleton'] != skel:   # round 8 (beasts): an ox or a camel
        w.append(f"the model is bound to {info['skeleton'] or 'no skeleton'}, not to the {one} skeleton ({skel}): in "
                 f"Blender, use {rig_hint(skel)}, and bind your {one} to that rig")
    first = info['tris'][0] if info.get('tris') else 0
    if first > WHOLE_TRIS:
        w.append(f"{first:,} triangles at full detail; a whole {one} should stay under about {WHOLE_TRIS:,} "
                 "(a battle draws hundreds of them): Reduce to Budget in Blender")
    if info['lods'] < 4:
        w.append(f"{info['lods']} levels of detail; CA's models have 4")
    return w


# ---------------------------------------------------------------- the build

def _source(gdb, u):
    mu = _one(_rows(gdb, 'main_units'), 'unit', u.get('clone_from')) or {}
    return mu, _one(_rows(gdb, 'land_units'), 'key', mu.get('land_unit')) or {}


def apply(gdb, files, u, rows, art_files, mod, log, warns):
    """After unit_chariot.apply, for every copied unit with a "horse" folder: its horses wear the user's model.
    Changes `rows`; returns {pack path: bytes} to add."""
    h = wanted(u)
    if not h:
        return {}
    key, src_key = u['key'], u.get('clone_from')
    _src, src_land = _source(gdb, u)
    mkey = src_land.get('mount')
    if not mkey:
        raise uc.Problem(f"{key}: {src_key} has no horses, so there is no horse to give your model (copy a horsemen "
                         "or chariot unit)")
    mt, v, vmd_src, skel = mount_chain(gdb, mkey)
    if mt is None:
        raise uc.Problem(f"{key}: {src_key}'s mount {mkey} is not in the game's mounts table, so its horses can't be "
                         "changed")
    if skel not in MOUNTS:   # round 8 (beasts): horses, oxen and camels; anything else refused in words
        raise uc.Problem(f"{key}: {src_key}'s {BEASTS.get(skel, 'animals')} ({mkey}) move on the {skel or 'unknown'} "
                         f"skeleton, which the tools don't know. Only horses, oxen and camels can wear your model for now")
    one, many, suffix, _builtin = words(skel)
    if v is None:
        raise uc.Problem(f"{key}: the {one} look {mt.get('variant')} is not in the game's variants table")
    if not files.exists(vmd_src):
        raise uc.Problem(f"{key}: CA's {one} look {vmd_src} is not in the game's packs")
    land = _one(rows.get('land_units', []), 'key', key)
    if land is None:
        raise uc.Problem(f"{key}: the copied unit's rows are missing")
    if not h.get('folder'):
        raise uc.Problem(f"{key}: give the folder with your {one} (Mount: my {one} folder)")
    hk = f'{key}{suffix}'
    for t, col in (('variants', 'variant_name'), ('mounts', 'key')):
        if hk in gdb.keys_of(t, col) or _one(rows.get(t, []), col, hk):
            raise uc.Problem(f"{key}: the game already has a {t} record called {hk}; give the unit another key")

    found = _scan(h['folder'], skel)
    info = ua.rmv2_info(found['model'][1])
    if info['skeleton'] != skel and skel == SKELETON:
        raise uc.Problem(f"{key}: your horse model is bound to {info['skeleton'] or 'no skeleton'}, but horses move "
                         f"on horse01. In Blender, use Add Pharaoh Horse Rig (or Add Rig from Skeleton File with "
                         "horse01.anim, which Copy CA's mount for Blender copies), bind your horse to that rig and export "
                         "it again")
    if info['skeleton'] != skel:   # round 8 (beasts)
        raise uc.Problem(f"{key}: your {one} model is bound to {info['skeleton'] or 'no skeleton'}, but {many} move on "
                         f"{skel}. In Blender, use {rig_hint(skel)}, bind your {one} to that rig and export it again")
    for w in _warnings(info, skel):
        warns.append(f'{key}: your {one}: {w}')
    base = f'variantmeshes/_variantmodels/{skel}/{mod}/{hk}'
    geometry, wsmodel = f'{base}/{hk}.rigid_model_v2', f'{base}/{hk}.wsmodel'
    vmd = f'variantmeshes/variantmeshdefinitions/{hk}.variantmeshdefinition'
    for p in (vmd, wsmodel, geometry):
        if files.exists(p) or norm(p) in {norm(k) for k in art_files}:
            raise uc.Problem(f"{key}: the game already has {p}; give the unit another key")
    wear = ua.match_parts(info, found['textures'], found['parts_list'])
    try:
        ua.check_lods(info, wear)
    except uc.Problem as e:
        raise uc.Problem(str(e).replace('custom art:', f'{key}: your {one}:').replace("CA's soldiers", "CA's models"))
    used = [p for p in sorted(found['textures']) if any(p in row for row in wear)
            or p in ua.standin_sets(found, found['textures'])]
    label = {p: hk if len(used) == 1 else f'{hk}_{i + 1}' for i, p in enumerate(used)}
    kinds = sorted({(s, vt) for rs, rv in zip(wear, info['vtypes']) for s, vt in zip(rs, rv)})
    material = {(p, vt): f'{base}/materials/{label[p]}_{ua.TEMPLATES[vt][0]}.xml.material' for p, vt in kinds}
    tex_paths = {p: {s: f'{base}/tex/{label[p]}_{s}.dds' for s, _ in ua.TEXTURES} for p in used}
    definition, notes = make_definition(files.read(vmd_src), wsmodel, one)   # round 7 (realdata): CA's body/horse slot
    out = {geometry: found['model'][1],
           wsmodel: ua.make_wsmodel(geometry, [[material[(p, vt)] for p, vt in zip(rs, rv)]
                                               for rs, rv in zip(wear, info['vtypes'])]).encode('utf-8'),
           vmd: definition.encode('utf-8')}
    for p, vt in kinds:
        tpl = ua.TEMPLATES[vt][1]
        if not files.exists(tpl):
            raise uc.Problem(f"{key}: CA's material {tpl} is not in the game's packs")
        out[material[(p, vt)]] = ua.make_material(files.read(tpl), f'{label[p]}_{ua.TEMPLATES[vt][0]}.xml',
                                                  tex_paths[p]).encode('utf-8')
    for p in used:
        for s, _ in ua.TEXTURES:
            out[tex_paths[p][s]] = found['textures'][p][s][1]

    nv = dict(v, variant_name=hk, variant_filename=hk)
    if found.get('standin'):
        stand_path = f'{base}/{hk}_standin.rigid_model_v2'
        out[stand_path], stand_tris = ua.standin_model(found['standin'][1], tex_paths, f'{base}/tex/')
        nv['low_poly_filename'] = stand_path[len('variantmeshes/_variantmodels/'):-len('.rigid_model_v2')].replace('/', '\\')
        notes.append(f"far away: your stand-in {found['standin'][0]} ({' / '.join(str(t) for t in stand_tris)} triangles)")
    else:
        notes.append(f"far away: CA's stand-in {v.get('low_poly_filename') or '(none)'} as CA's {one} has it")

    ck = Checker(None, ua._Overlay(files, {**art_files, **out}))
    _, missing, errors = ck.walk(norm(vmd))
    if missing or errors:
        raise uc.Problem(f"{key}: your {one}'s model chain does not resolve: " + '; '.join(
            [f'missing {m}' for m in missing[:5]] + errors[:3]))

    rows.setdefault('variants', []).append(nv)
    rows.setdefault('mounts', []).append(dict(mt, key=hk, variant=hk))
    land['mount'] = hk
    per = 'each man rides one' if not src_land.get('engine') else f"{src_land.get('num_mounts') or 2} pull each chariot"
    log.setdefault('notes', []).append(
        f"{many.capitalize()}: your model {found['model'][0]} ({info['lods']} LODs, {info['tris'][0] if info['tris'] else 0:,} "
        f"triangles; {per}), on CA's {mt.get('animation')} animations (mount {hk}, a copy of {mkey}; look {hk}). "
        + '; '.join(notes))
    return out


# ---------------------------------------------------------------- Copy CA's horse for Blender

def copy_for_blender(gdb, files, unit, folder):
    """The game unit's CA horse, read-only, into `folder`: its models and textures, the horse01 skeleton
    (horse01.anim, for the add-on's Add Rig from Skeleton File) and a parts.json Import CA Model reads.
    Returns {'folder', 'files', 'skeleton', 'notes'}.
    Round 8 (beasts): "Copy CA's mount for Blender": the same for oxen and camels (oxen01.anim / camel01.anim; the
    add-on's Add Rig from Skeleton File reads parts.json or the .anim). The result also names the mount ('noun',
    'skeleton_name', 'builtin_rig')."""
    import unit_card_render as ucr
    mu = _one(_rows(gdb, 'main_units'), 'unit', unit)
    if mu is None:
        raise uc.Problem(f'no game unit {unit}')
    land = _one(_rows(gdb, 'land_units'), 'key', mu.get('land_unit')) or {}
    if not land.get('mount'):
        raise uc.Problem(f'{unit} has no horses to copy')
    mt, v, vmd, skel = mount_chain(gdb, land['mount'])
    if mt is None or v is None:
        raise uc.Problem(f"{unit}'s horse {land['mount']} is not in the game's mounts or variants tables")
    if skel not in MOUNTS:   # round 8 (beasts): horses, oxen and camels
        raise uc.Problem(f"{unit}'s {BEASTS.get(skel, 'animals')} move on the {skel or 'unknown'} skeleton, which the "
                         "tools don't know (only horses, oxen and camels)")
    one, _many, _suffix, builtin = words(skel)
    if not files.exists(vmd):
        raise uc.Problem(f"{unit}'s {one} look {vmd} is not in the game's packs")
    sk_path = f'animations/skeletons/{skel}.anim'
    if not files.exists(sk_path):
        raise uc.Problem(f"the {one} skeleton {sk_path} is not in the game's packs")
    os.makedirs(folder, exist_ok=True)
    written, names, models, notes = 0, {}, [], []

    def put(path):
        nonlocal written
        if path not in names:
            name = path.rsplit('/', 1)[-1]
            stem, ext = name.rsplit('.', 1) if '.' in name else (name, '')
            k = 1
            while name.lower() in {n.lower() for n in names.values()}:
                k += 1
                name = f'{stem}_{k}.{ext}'
            names[path] = name
            with open(os.path.join(folder, name), 'wb') as fh:
                fh.write(files.read(path))
            written += 1
        return names[path]

    kinds = {'textures': 'diffuse', 'masks': 'mask', 'specs': 'specular', 'glosses': 'gloss', 'normals': 'normal'}
    for slot, attach, model in ucr._slots(files, vmd):
        try:
            geo, found = ucr._wsmodel(files, model)
        except Exception as e:
            notes.append(f'{slot}: could not be read ({e}), left out')
            continue
        if not files.exists(geo):
            notes.append(f'{slot}: {geo} not found, left out')
            continue
        n = max([i + 1 for got in found.values() for i in got] + [0])   # parts with textures
        models.append({'file': put(geo), 'slot': slot, 'attach': attach or None,
                       'textures': [{kinds[k]: put(found[k][i]) for k in kinds if i in found[k]} for i in range(n)]})
    if not models:
        raise uc.Problem(f"{unit}'s horse look {vmd} names no model that could be read")
    skel_name = put(sk_path)
    with open(os.path.join(folder, 'parts.json'), 'w', encoding='utf-8') as fh:
        json.dump({'unit': unit, 'mount': land['mount'], 'skeleton': skel, 'skeleton_file': skel_name,
                   'animal': one, 'models': models,
                   'note': ("Copied read-only from the game by the unit editor (Copy CA's mount for Blender). In "
                            f"Blender: Add Pharaoh {one.capitalize()} Rig (or Add Rig from Skeleton File with the .anim "
                            "here), then Import CA Model with this parts.json.") if builtin else
                           ("Copied read-only from the game by the unit editor (Copy CA's mount for Blender). In "
                            "Blender: Add Rig from Skeleton File with the .anim here, then Import CA Model with this "
                            "parts.json.")}, fh, indent=1)
    return {'folder': folder, 'files': written + 1, 'skeleton': skel_name, 'notes': notes,
            'noun': one, 'skeleton_name': skel, 'builtin_rig': builtin}
