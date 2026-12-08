"""Chariot body (roadmap D10 P3, part P0): read out CA's chariot model, copy it for Blender, and point a copied chariot
unit at the user's own chariot body.

Written 8 Dec 2026 by a separate AI (Claude, builder "chariotbody"), not by this toolkit's author. Design:
docs/designs/chariotbody.md. Untested in game.

How a Pharaoh chariot finds its model (schema_ph_dyn.ron; the rows themselves are only in data.pack):
  land_units.engine -> battlefield_engines: model -> warscape_animated (key, texture_filename_base, category),
      whose warscape_animated_lod rows (key, filename, range, animated) are the model files and their ranges;
      destroyed_model (the wreck), destruction_animation -> warscape_animated (the break-up), asset_folder, tech_folder,
      rider_attachment_point / draught_attachment_point, gun_animation_table (wm_tomb_chariot01 on skeleton
      tombchariot01), battle_entity.
  Files (pack index): warmachines/chariot/<folder>/<model>.rigid_model_v2 with tech/<model>.anim +
  .bone_inv_trans_mats (35 bones on 53 of 54 skeletons), <model>_destroyed and <model>_destruct models.

The rule: the skeleton is never written. The user's model (the Unit Bridge add-on's Export Chariot Body, which keeps
CA's skeleton name, bone order and detail levels) goes in under the unit's own key, with byte copies of CA's tech
skeleton files, and copies of CA's rows pointing at it. CA's rows and files are never changed.

Spec field on a copied chariot unit: "chariot_body": {"folder": <folder with <name>.rigid_model_v2 and
<name>_chariot.json>}. The build adds, under the unit key only:
  warmachines/chariot/<mod>/<key>/<key>.rigid_model_v2, tech/<key>.anim, tech/<key>.bone_inv_trans_mats;
  warscape_animated <key> (copy of CA's), its warscape_animated_lod rows <key>_<n> with filename -> ours;
  battlefield_engines <key> (copy of CA's engine, model -> <key>; asset/tech folder moved only where they named CA's
  folder; wreck, break-up, attach points, animation table and entity unchanged); land_units.engine -> <key>.
"""
import json
import os
import re
import struct

import unit_creator as uc
import unit_chariot as uchar
import unit_chariot_breakup as ucbu   # round 9 (separate AI, breakup): your break-up
import unit_chariot_wreck as ucw   # round 8 (separate AI, chariottex): your textures and wreck; wreck/break-up copies
from assets import norm

MODEL_EXT = '.rigid_model_v2'
SPEC = 'chariot_body'


def _rows(gdb, t):
    return uchar._rows(gdb, t)


def _one(rows, col, val):
    return uchar._one(rows, col, val)


def _model_path(name):
    """A model name as a game path with the .rigid_model_v2 ending (a warscape_animated_lod filename may lack it)."""
    p = norm(name or '')
    if not p:
        return ''
    if p.endswith('.wsmodel'):
        p = p[:-len('.wsmodel')]
    return p if p.endswith(MODEL_EXT) else p + MODEL_EXT


def _bones_from_size(n):
    """A .bone_inv_trans_mats of n bytes: u32 1, u32 bones, 48 bytes per bone (checked on humanoid01: 3,464 = 72)."""
    return (n - 8) // 48 if n and n >= 8 and (n - 8) % 48 == 0 else None


def _skeleton(files, path):
    """(skeleton name, [bone names]) of a skeleton .anim in the packs, or None if unreadable."""
    try:
        import tw_anim
        a = tw_anim.read(files.read(path))
        return a['skeleton'], [b for b, _p in a['bones']]
    except Exception:   # an unreadable file is reported, not fatal
        return None


def _header(files, path):
    """{version, skeleton, lods: [{distance, triangles}], parts} of an RMV2 model in the packs, or None."""
    try:
        import rmv2
        m = rmv2.read(files.read(path))
    except Exception:
        try:
            data = files.read(path)
            if data[:4] != b'RMV2':
                return None
            ver, n = struct.unpack_from('<II', data, 4)
            return {'version': ver, 'skeleton': data[12:140].split(b'\0', 1)[0].decode('utf-8', 'replace'),
                    'lods': [None] * n, 'parts': []}
        except Exception:
            return None
    return {'version': m.version, 'skeleton': m.skeleton,
            'lods': [{'distance': l.distance, 'triangles': sum(len(p.indices) // 3 for p in l.parts)} for l in m.lods],
            'parts': [p.material.name for p in m.lods[0].parts] if m.lods else [],
            'textures': sorted({(t if isinstance(t, str) else t.split(b'\0', 1)[0].decode('utf-8', 'replace'))
                                for l in m.lods[:1] for p in l.parts for _s, t in p.material.textures} - {''})}


def tech_paths(model_path, eng=None):
    """Candidate (anim, bone_inv_trans_mats) of a chariot model: tech/<stem> next to it, or in the engine's
    tech_folder."""
    folder, stem = model_path.rsplit('/', 1) if '/' in model_path else ('', model_path)
    stem = stem[:-len(MODEL_EXT)] if stem.endswith(MODEL_EXT) else stem
    out = [f'{folder}/tech/{stem}']
    tf = norm((eng or {}).get('tech_folder') or '')
    if tf:
        out.append(f'{tf.rstrip("/")}/{stem}')
    return [(p + '.anim', p + '.bone_inv_trans_mats') for p in out]


def body_of(gdb, files, engine_key):
    """CA's chariot body behind an engine, from the rows and the files: a dict; raises uc.Problem if the engine or
    its model rows can't be found."""
    try:
        eng = _one(_rows(gdb, 'battlefield_engines'), 'key', engine_key)
    except uchar.Unreadable as e:
        raise uc.Problem(str(e))
    if eng is None:
        raise uc.Problem(f"the chariot {engine_key} is not in the game's battlefield_engines table")
    out = {'engine': engine_key, 'row': eng, 'model_key': eng.get('model') or '', 'warnings': []}
    try:
        wa = _one(_rows(gdb, 'warscape_animated'), 'key', out['model_key'])
        lods = [r for r in _rows(gdb, 'warscape_animated_lod') if r.get('animated') == out['model_key']]
    except uchar.Unreadable as e:
        raise uc.Problem(f"{e}; the chariot's model can't be found")
    if wa is None:
        raise uc.Problem(f"the chariot's model {out['model_key'] or '(none)'} is not in the game's warscape_animated "
                         "table")
    if not lods:
        raise uc.Problem(f"the game's warscape_animated_lod table has no model file for {out['model_key']}")
    lods.sort(key=lambda r: float(r.get('range') or 0))
    out['animated'], out['lod_rows'] = wa, lods
    models = []
    for r in lods:
        p = _model_path(r.get('filename'))
        models.append({'file': p, 'range': float(r.get('range') or 0), 'found': files.exists(p) if p else False})
    out['models'] = models
    first = next((m['file'] for m in models if m['found']), '')
    out['model'] = first
    if not first:
        out['warnings'].append("none of the model files the game names for this chariot is in its packs: "
                               + ', '.join(m['file'] or '(empty)' for m in models))
        return out
    distinct = sorted({m['file'] for m in models})
    if len(distinct) > 1:
        out['warnings'].append(f"the game lists {len(distinct)} model files for this chariot; your body replaces them all")
    out['header'] = _header(files, first)
    for anim, bitm in tech_paths(first, eng):
        if files.exists(anim):
            out['tech'], out['tech_bitm'] = anim, bitm if files.exists(bitm) else ''
            break
    else:
        out['tech'], out['tech_bitm'] = '', ''
        out['warnings'].append(f"the chariot's skeleton (tech/{first.rsplit('/', 1)[-1][:-len(MODEL_EXT)]}.anim) is "
                               "not in the game's packs")
    sk = _skeleton(files, out['tech']) if out['tech'] else None
    out['skeleton'], out['bones'] = (sk if sk else ('', []))
    if out['tech'] and out['tech_bitm'] and not out['bones']:
        n = _bones_from_size(len(files.read(out['tech_bitm'])))
        out['bone_count'] = n
    else:
        out['bone_count'] = len(out['bones'])
    out['attach'] = [b for b in out['bones'] if b.lower().startswith('ap_')]
    stem = first[:-len(MODEL_EXT)]
    out['wreck'] = _model_path(eng.get('destroyed_model')) or (stem + '_destroyed' + MODEL_EXT if files.exists(   # round 8: CA may leave the ending off
        stem + '_destroyed' + MODEL_EXT) else '')
    # the break-up: battlefield_engines v19 names its model, clip and metadata (destruct_*); older rows a
    # warscape_animated key (destruction_animation)
    out['break_up'] = norm(eng.get('destruct_model') or '') or eng.get('destruction_animation') or ''
    out['break_up_anim'] = norm(eng.get('destruct_anim') or '')
    return out


# ---------------------------------------------------------------- read-out (the page)

def describe(gdb, files, unit):
    """The chariot body of a game unit, read-only, for "Chariot and crew"."""
    out = {'unit': unit, 'warnings': []}
    try:
        m = _one(_rows(gdb, 'main_units'), 'unit', unit)
        land = _one(_rows(gdb, 'land_units'), 'key', (m or {}).get('land_unit')) or {}
        if not land.get('engine'):
            out['error'] = f'{unit} has no chariot'
            return out
        b = body_of(gdb, files, land['engine'])
    except (uc.Problem, uchar.Unreadable) as e:
        out['error'] = f"{e}. Your own chariot body can't be used with this unit yet."
        return out
    h = b.get('header') or {}
    out.update({'engine': b['engine'], 'model_key': b['model_key'], 'model': b['model'], 'models': b['models'],
                'tech': b['tech'], 'skeleton': b['skeleton'], 'bones': b['bone_count'], 'attach': b['attach'],
                'model_skeleton': h.get('skeleton', ''), 'lods': h.get('lods') or [], 'parts': h.get('parts') or [],
                'wreck': b['wreck'], 'break_up': b['break_up'], 'articulated': land.get('articulated_record') or '',
                'crew_attach': b['row'].get('rider_attachment_point') or '',
                'horse_attach': b['row'].get('draught_attachment_point') or '',
                'animations': b['row'].get('gun_animation_table') or '', 'warnings': b['warnings']})
    return out


def copy_for_blender(gdb, files, unit, folder):
    """Copy CA's chariot model, its tech skeleton and its textures into `folder` with a chariot.json for the Unit
    Bridge add-on's Import CA Chariot. Read-only on the game. Returns {folder, files, notes}."""
    m = _one(gdb.table('main_units')['rows'], 'unit', unit)
    land = _one(gdb.table('land_units')['rows'], 'key', (m or {}).get('land_unit')) or {}
    if not land.get('engine'):
        raise uc.Problem(f'{unit} has no chariot')
    b = body_of(gdb, files, land['engine'])
    if not b['model'] or not b['tech']:
        raise uc.Problem('; '.join(b['warnings']) or "the chariot's model files were not found")
    os.makedirs(os.path.join(folder, 'tech'), exist_ok=True)
    stem = b['model'].rsplit('/', 1)[-1][:-len(MODEL_EXT)]
    written, notes, tex = [], [], {}

    def put(rel, data):
        p = os.path.join(folder, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(data)
        written.append(rel)
    put(f'{stem}{MODEL_EXT}', files.read(b['model']))
    put(f'tech/{stem}.anim', files.read(b['tech']))
    if b['tech_bitm']:
        put(f'tech/{stem}.bone_inv_trans_mats', files.read(b['tech_bitm']))
    for t in (b.get('header') or {}).get('textures', []):
        p = norm(t)
        if files.exists(p):
            rel = 'tex/' + p.rsplit('/', 1)[-1]
            put(rel, files.read(p))
            tex[p] = rel
        else:
            notes.append(f'texture {p} is not in the game\'s packs')
    man = {'made_by': 'phar_scan unit editor, chariot body (separate AI)', 'unit': unit, 'engine': b['engine'],
           'model': b['model'], 'file': f'{stem}{MODEL_EXT}', 'tech': f'tech/{stem}.anim', 'tech_path': b['tech'],
           'skeleton': b['skeleton'], 'bones': b['bone_count'], 'attach': b['attach'], 'textures': tex,
           'wreck': b['wreck'], 'break_up': b['break_up'], 'break_up_anim': b.get('break_up_anim') or ''}
    man.update(ucw.copy_extras(files, b, put))   # round 8 (chariottex): CA's wreck and break-up, read-only copies
    put('chariot.json', json.dumps(man, indent=1).encode('utf-8'))
    return {'folder': folder, 'files': len(written), 'notes': notes + b['warnings']}


# ---------------------------------------------------------------- the build

def wanted(u):
    b = u.get(SPEC)
    return b if isinstance(b, dict) and (b.get('folder') or '').strip() else None


def read_folder(folder):
    """(manifest dict, model bytes, model file name) of the add-on's Export Chariot Body output in `folder`."""
    folder = (folder or '').strip().strip('"')
    if not os.path.isdir(folder):
        raise uc.Problem(f'the chariot body folder {folder} does not exist')
    mans = sorted(f for f in os.listdir(folder) if f.lower().endswith('_chariot.json'))
    if not mans:
        raise uc.Problem(f"no <name>_chariot.json in {folder}: export your chariot with the Unit Bridge add-on's "
                         "Export Chariot Body")
    if len(mans) > 1:
        raise uc.Problem(f"{folder} holds {len(mans)} chariot bodies ({', '.join(mans)}); keep one per folder")
    with open(os.path.join(folder, mans[0]), encoding='utf-8') as f:
        man = json.load(f)
    name = man.get('model') or mans[0][:-len('_chariot.json')] + MODEL_EXT
    p = os.path.join(folder, name)
    if not os.path.isfile(p):
        raise uc.Problem(f'{mans[0]} names the model {name}, which is not in {folder}')
    with open(p, 'rb') as f:
        return man, f.read(), name


def _check_model(key, data, man, ca):
    """The user's model against CA's chariot it must fit: notes list, or uc.Problem."""
    import rmv2
    try:
        m = rmv2.read(data)
    except Exception as e:
        raise uc.Problem(f"{key}: your chariot model can't be read ({e}); export it again with Export Chariot Body")
    h = ca.get('header') or {}
    if m.version != 7:
        raise uc.Problem(f"{key}: your chariot model is RMV2 version {m.version}; Pharaoh's are 7")
    if h.get('skeleton') is not None and m.skeleton != h.get('skeleton'):
        raise uc.Problem(f"{key}: your chariot is on the skeleton {m.skeleton!r}, CA's {ca['engine']} on "
                         f"{h.get('skeleton')!r}: import this unit's chariot (Copy chariot for Blender) and start from it")
    n = ca.get('bone_count') or 0
    top = max((int(p.vertices['bone'].max()) for l in m.lods for p in l.parts
               if p.vertices is not None and len(p.vertices)), default=-1)
    if n and top >= n:
        raise uc.Problem(f"{key}: your chariot uses bone {top}, but CA's chariot skeleton has {n} bones")
    if man.get('bones') and n and int(man['bones']) != n:
        raise uc.Problem(f"{key}: your chariot was made on a {man['bones']}-bone skeleton, CA's {ca['engine']} has {n}")
    notes = []
    if h.get('lods') and len(h['lods']) != len(m.lods):
        notes.append(f"your chariot has {len(m.lods)} detail levels, CA's {len(h['lods'])}")
    tris = sum(len(p.indices) // 3 for p in m.lods[0].parts) if m.lods else 0
    ca_tris = (h.get('lods') or [{}])[0] or {}
    if ca_tris.get('triangles') and tris > 1.5 * ca_tris['triangles']:
        notes.append(f"your chariot has {tris:,} triangles up close, CA's {ca_tris['triangles']:,}")
    if man.get('ca_model') and norm(man['ca_model']) not in (ca['model'], ca['model'].rsplit('/', 1)[-1]):
        notes.append(f"your chariot was made from {man['ca_model']}, this unit drives {ca['model']} (same skeleton)")
    return notes


def apply(gdb, files, u, rows, mod, log, warns):
    """After unit_chariot.apply, for every copied unit: the user's own chariot body. Changes `rows`; returns
    {pack path: bytes} to add."""
    body = wanted(u)
    if not body:
        return {}
    key = u['key']
    src, src_land = uchar._source(gdb, u)
    if not src_land.get('engine'):
        raise uc.Problem(f"{key}: {u.get('clone_from')} has no chariot, so it can't get your chariot body")
    if src.get('caste') == 'lord':
        raise uc.Problem(f"{key}: {u.get('clone_from')} is a general's chariot; your own chariot body comes later "
                         "for generals. Copy a regular chariot unit")
    land = _one(rows.get('land_units', []), 'key', key)
    if land is None:
        raise uc.Problem(f"{key}: the copied unit's rows are missing")
    try:
        ca = body_of(gdb, files, src_land['engine'])
    except uc.Problem as e:
        raise uc.Problem(f"{key}: {e}")
    if not ca['model'] or not ca['tech']:
        raise uc.Problem(f"{key}: " + ('; '.join(ca['warnings']) or "CA's chariot files were not found"))
    man, data, _name = read_folder(body['folder'])
    notes = _check_model(key, data, man, ca)
    for t, col, k in (('battlefield_engines', 'key', key), ('warscape_animated', 'key', key)):
        if k in gdb.keys_of(t, col) or _one(rows.get(t, []), col, k):
            raise uc.Problem(f"{key}: the game already has a {t.replace('_', ' ')} record called {k}; give the unit "
                             "another key")
    lod_keys = gdb.keys_of('warscape_animated_lod', 'key')
    safe_mod = re.sub(r'[^a-z0-9_]+', '_', (mod or 'mod').lower()).strip('_') or 'mod'
    base = f'warmachines/chariot/{safe_mod}/{key}'
    ours = f'{base}/{key}{MODEL_EXT}'
    # round 8 (separate AI, chariottex): your own textures (named by bare file name in the model) and your own wreck
    folder = (body['folder'] or '').strip().strip('"')
    tex_out, tex_names, tex_notes = ucw.read_textures(key, folder, man, base)
    data = ucw.point_textures(key, data, tex_names, base)
    wman, wdata = ucw.read_wreck(key, folder)
    wreck_fit, wreck_notes = (None, [])
    if wdata is not None:
        wreck_fit, wreck_notes = ucw.wreck_fits(key, files, ca, ucw.point_textures(key, wdata, tex_names, base, 'wreck'))
    # round 9 (separate AI, breakup): your break-up, used only if its pieces fit CA's break-up of this engine
    bman, bdata = ucbu.read_breakup(key, folder)
    bu_fit, bu_ca, bu_notes = None, None, []
    if bdata is not None:
        bu_fit, bu_ca, bu_notes = ucbu.fits(key, files, ca, ucw.point_textures(key, bdata, tex_names, base, 'break-up'),
                                            bman)
    out = {ours: data, f'{base}/tech/{key}.anim': files.read(ca['tech'])}
    if ca['tech_bitm']:
        out[f'{base}/tech/{key}.bone_inv_trans_mats'] = files.read(ca['tech_bitm'])
    out.update(tex_out)
    for p in out:
        if files.exists(p):
            raise uc.Problem(f"{key}: the game already has {p}; give the unit another key")
    # warscape_animated + its lod rows, filename -> ours (written the way CA's row writes it)
    rows.setdefault('warscape_animated', []).append(dict(ca['animated'], key=key))
    ca_models = {m['file'] for m in ca['models'] if m['found']}
    for i, r in enumerate(ca['lod_rows']):
        fn = r.get('filename') or ''
        if _model_path(fn) not in ca_models:
            raise uc.Problem(f"{key}: CA's model row {r.get('key')} names {fn!r}, which is not a model file in the "
                             "game's packs; the chariot can't be pointed at yours")
        raw = fn.replace('\\', '/')
        mine = ours
        if not raw.lower().endswith(MODEL_EXT):
            mine = mine[:-len(MODEL_EXT)]
        if '\\' in fn:
            mine = mine.replace('/', '\\')
        lk = f'{key}_{i}'
        if lk in lod_keys:
            raise uc.Problem(f"{key}: the game already has a warscape animated lod record called {lk}")
        rows.setdefault('warscape_animated_lod', []).append(dict(r, key=lk, filename=mine, animated=key))
    # the engine: a copy of CA's, model -> ours; folders moved only where they named CA's folder
    eng = dict(ca['row'], key=key, model=key)
    ca_dir = ca['model'].rsplit('/', 1)[0]
    for col in ('asset_folder', 'tech_folder'):
        v = norm(eng.get(col) or '').rstrip('/')
        if v == ca_dir:
            eng[col] = base
        elif v == ca_dir + '/tech':
            eng[col] = f'{base}/tech'
    wreck_ours = ucw.apply_wreck(key, files, ca, wreck_fit, base, eng, out) if wreck_fit is not None else None
    bu_ours = ucbu.apply_breakup(key, files, bu_ca, bu_fit, base, eng, out) if bu_fit is not None else None   # round 9
    rows.setdefault('battlefield_engines', []).append(eng)
    land['engine'] = key
    for n in notes + tex_notes + ([] if wreck_fit is not None else wreck_notes) + ([] if bu_fit is not None else bu_notes):
        warns.append(f'{key}: {n}')
    wreck = "CA's wreck" + (f" ({ca['wreck'].rsplit('/', 1)[-1]})" if ca['wreck'] else '')
    if wreck_ours:
        wreck = f"your wreck ({wreck_ours.rsplit('/', 1)[-1]}{'; ' + '; '.join(wreck_notes) if wreck_notes else ''})"
    beam = src_land.get('articulated_record') or "CA's"
    log.setdefault('notes', []).append(
        f"Chariot body: your {man.get('model') or 'model'} on CA's {ca['engine']} skeleton ({ca['bone_count']} bones), "
        f"as {key} (engine, model rows and files under {base}); "
        + (f"your textures ({len(tex_out)} files); " if tex_out else "CA's textures; ")
        + (f"it breaks up into your {bu_ca['pieces']} pieces ({bu_ours.rsplit('/', 1)[-1]}, flying with CA's clip"
           + ('; ' + '; '.join(bu_notes) if bu_notes else '') + ") "
           if bu_ours else "it breaks up as CA's does ")   # round 9 (separate AI, breakup)
        + f"and leaves {wreck}; the horses, beam ({beam}) and crew places stay CA's")
    return out
