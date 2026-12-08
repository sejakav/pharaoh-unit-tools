"""Chariot body, round 8: the user's own chariot textures (P0b) and own wreck (P1b) in the build, and the wreck and
break-up files "Copy chariot for Blender" now copies too.

Written 8 Dec 2026 by a separate AI (Claude, builder "chariottex"), not by this toolkit's author. Design:
docs/designs/chariotbody.md, round 8 addendum. Untested in game. Called from unit_chariot_body.py.

Measured on CA's files (read from the game on 8 Dec 2026):
- A chariot model names its textures inside the RMV2 (slots 0 diffuse, 1 normal, 11 specular, 3 mask, 12 gloss_map,
  texture_dir = the folder's tex/). With "My own textures" the Unit Bridge add-on's Export Chariot Body writes the four
  Pharaoh textures next to the model and the parts name them by bare file name; here they go into the mod under
  <base>/tex/ and every bare name gets that folder in front (in every part of every detail level, and in the wreck).
- All 49 CA chariot wrecks (<model>_destroyed.rigid_model_v2, battlefield_engines.destroyed_model) are bone-less
  static models: header skeleton "building" (48 of 49), every part material 68 with vertex layout 0. Where CA has a
  wreck skeleton (tech/<model>_destroyed.anim) it has 0 bones. The add-on's Export Wreck writes that format; the build
  uses the user's wreck only if CA's wreck of this chariot reads with the same part types (otherwise CA's wreck stays,
  with a warning), and gives it CA's header skeleton name.
- The break-up (<model>_destruct model + clip + tech skeleton, 0-65 bones, one static part per flying piece with its
  matrix index = bone) stays CA's; it is copied for Blender so a later version can make your own (design P1c).
"""
import json
import os
import struct

import unit_creator as uc
from assets import norm

MODEL_EXT = '.rigid_model_v2'
TEX_SLOTS = (0, 1, 11, 3)       # diffuse, normal, specular, mask: the slots the add-on points at your files
DDS_SIZE = 2048                 # CA's chariot textures


def _base(p):
    return p.replace('\\', '/').rsplit('/', 1)[-1]


def _bare(t):
    return t and '/' not in t and '\\' not in t


def _spelled_like(ca_value, ours):
    """Our game path written the way CA's row writes its value (backslashes, with or without the ending)."""
    raw = (ca_value or '').replace('\\', '/')
    out = ours
    if raw and not raw.lower().endswith(MODEL_EXT):
        out = out[:-len(MODEL_EXT)]
    if '\\' in (ca_value or ''):
        out = out.replace('/', '\\')
    return out


# ---------------------------------------------------------------- Copy chariot for Blender: wreck and break-up

def copy_extras(files, b, put):
    """CA's wreck (+ its 0-bone skeleton) and break-up (model, clip, skeleton, .meta) next to the copied chariot.
    `put(rel, data)` writes a file into the folder. Returns the chariot.json fields (relative paths, '' when none)."""
    model_dir = b['model'].rsplit('/', 1)[0]
    out = {'wreck_file': '', 'wreck_tech': '', 'break_up_file': '', 'break_up_anim_file': '', 'break_up_tech': '',
           'break_up_meta': ''}

    def copy(path, rel):
        if path and files.exists(path):
            put(rel, files.read(path))
            return rel
        return ''

    def tech(model_path, field):
        stem = _base(model_path)[:-len(MODEL_EXT)]
        d = model_path.rsplit('/', 1)[0] if '/' in model_path else model_dir
        got = copy(f'{d}/tech/{stem}.anim', f'tech/{stem}.anim')
        if got:
            copy(f'{d}/tech/{stem}.bone_inv_trans_mats', f'tech/{stem}.bone_inv_trans_mats')
        out[field] = got

    w = b.get('wreck') or ''
    if w.endswith(MODEL_EXT):
        out['wreck_file'] = copy(w, _base(w))
        if out['wreck_file']:
            tech(w, 'wreck_tech')
    bu = b.get('break_up') or ''
    if bu.endswith(MODEL_EXT):
        out['break_up_file'] = copy(bu, _base(bu))
        if out['break_up_file']:
            tech(bu, 'break_up_tech')
            stem = bu[:-len(MODEL_EXT)]
            clip = b.get('break_up_anim') or stem + '.anim'
            out['break_up_anim_file'] = copy(clip, _base(clip))
            meta = norm((b.get('row') or {}).get('destruct_meta') or '') or stem + '.meta'
            out['break_up_meta'] = copy(meta, _base(meta))
    return out


# ---------------------------------------------------------------- the build: your textures

def read_textures(key, folder, man, base):
    """Your texture files listed in the _chariot.json (Export Chariot Body with My own textures): ({pack path: bytes},
    {bare name lower: game path}, notes). Nothing when the chariot keeps CA's textures."""
    tex = man.get('textures') or None
    files = [f for f in ((tex or {}).get('files') or []) if f]
    if not files:
        return {}, {}, []
    out, names, notes = {}, {}, []
    for f in files:
        p = os.path.join(folder, f)
        if not _bare(f) or not os.path.isfile(p):
            raise uc.Problem(f"{key}: your chariot texture {f} is not in {folder}; export the chariot again with "
                             "Export Chariot Body (My own textures)")
        with open(p, 'rb') as fh:
            data = fh.read()
        if data[:4] != b'DDS ' or len(data) < 128:
            raise uc.Problem(f"{key}: {f} is not a DDS texture")
        h, w = struct.unpack_from('<II', data, 12)
        if (h, w) != (DDS_SIZE, DDS_SIZE):
            notes.append(f"{f} is {w} x {h} px; CA's chariot textures are {DDS_SIZE} x {DDS_SIZE}")
        gp = f'{base}/tex/{f}'
        if len(gp.encode('utf-8')) > 255:
            raise uc.Problem(f"{key}: the texture path {gp} is longer than the 255 letters a model can hold; give the "
                             "unit or the chariot a shorter name")
        out[gp] = data
        names[f.lower()] = gp
    return out, names, notes


def point_textures(key, data, names, base, what='chariot'):
    """The model bytes with every bare texture name that is one of your files given its game path (texture_dir too).
    A bare name that is not one of your files is refused. Unchanged bytes when the model names no bare file."""
    import rmv2
    m = rmv2.read(data)
    any_changed = False
    for lod in m.lods:
        for p in lod.parts:
            mat, changed = p.material, False
            new = []
            for slot, t in mat.textures:
                s = t if isinstance(t, str) else rmv2._cstr(t)
                if _bare(s):
                    gp = names.get(s.lower())
                    if gp is None:
                        raise uc.Problem(f"{key}: your {what} names the texture {s}, which Export Chariot Body did not "
                                         "write; export the chariot again")
                    new.append((slot, gp))
                    changed = True
                else:
                    new.append((slot, t))
            if changed:
                mat.textures = new
                mat.texture_dir = f'{base}/tex/'
                mat._raw_names = None
                any_changed = True
    return rmv2.write(m) if any_changed else data


# ---------------------------------------------------------------- the build: your wreck

def read_wreck(key, folder):
    """(wreck json, model bytes) of the add-on's Export Wreck output in the folder, or (None, None)."""
    mans = sorted(f for f in os.listdir(folder) if f.lower().endswith('_destroyed.json'))
    if not mans:
        return None, None
    if len(mans) > 1:
        raise uc.Problem(f"{key}: {folder} holds {len(mans)} wrecks ({', '.join(mans)}); keep one per folder")
    with open(os.path.join(folder, mans[0]), encoding='utf-8') as f:
        man = json.load(f)
    p = os.path.join(folder, man.get('model') or mans[0][:-len('.json')] + MODEL_EXT)
    if not os.path.isfile(p):
        raise uc.Problem(f"{key}: {mans[0]} names the wreck {os.path.basename(p)}, which is not in {folder}")
    with open(p, 'rb') as f:
        return man, f.read()


def wreck_fits(key, files, ca, data):
    """(bytes to use, notes) when your wreck can replace CA's: same part types as CA's wreck of this chariot (and CA's
    header skeleton name given to it); (None, warnings) when CA's wreck stays."""
    import rmv2
    try:
        mine = rmv2.read(data)
    except Exception as e:
        raise uc.Problem(f"{key}: your wreck can't be read ({e}); export it again with Export Wreck")
    w = ca.get('wreck') or ''
    if not w or not files.exists(w):
        return None, ["CA's wreck of this chariot is not in the game's packs, so yours can't be checked against it: "
                      "CA's wreck stays"]
    try:
        theirs = rmv2.read(files.read(w))
    except Exception as e:
        return None, [f"CA's wreck {_base(w)} can't be read ({e}): CA's wreck stays"]
    kinds = lambda m: {(p.material_type, p.material.vertex_type) for l in m.lods for p in l.parts}
    if not kinds(mine) or not kinds(mine) <= kinds(theirs):
        return None, [f"your wreck's parts {sorted(kinds(mine))} are not the kind CA's wreck has "
                      f"{sorted(kinds(theirs))}: CA's wreck stays"]
    notes = []
    if mine.skeleton != theirs.skeleton:
        mine.skeleton, mine.skeleton_raw = theirs.skeleton, theirs.skeleton_raw
        data = rmv2.write(mine)
        notes.append(f"your wreck takes CA's header name {theirs.skeleton!r}")
    return data, notes


def apply_wreck(key, files, ca, data, base, eng, out):
    """Adds your wreck (and byte copies of CA's 0-bone wreck skeleton, if it has one) to `out` and points the engine
    row's destroyed_model at it."""
    ours = f'{base}/{key}_destroyed{MODEL_EXT}'
    w = ca['wreck']
    stem, d = _base(w)[:-len(MODEL_EXT)], w.rsplit('/', 1)[0]
    add = {ours: data}
    for ext in ('.anim', '.bone_inv_trans_mats'):
        t = f'{d}/tech/{stem}{ext}'
        if files.exists(t):
            add[f'{base}/tech/{key}_destroyed{ext}'] = files.read(t)
    for p in add:
        if files.exists(p):
            raise uc.Problem(f"{key}: the game already has {p}; give the unit another key")
    out.update(add)
    eng['destroyed_model'] = _spelled_like(eng.get('destroyed_model'), ours)
    return ours
