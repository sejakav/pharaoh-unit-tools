"""Chariot body, round 9: the user's own break-up (the pieces that fly when the chariot is destroyed) in the build.

Written 8 Dec 2026 by a separate AI (Claude, builder "breakup"), not by this toolkit's author. Design:
docs/designs/breakup.md. Untested in game. Called from unit_chariot_body.apply.

Measured on CA's 49 chariot break-ups (read from the game on 8 Dec 2026): battlefield_engines.destruct_model names a
bone-less static model (header "building", material 68, vertex layout 0) with one part per flying piece whose material
matrix index is the piece's bone in destruct_anim's clip (-1: the piece stays); 13 clips are empty (nothing flies);
a break-up skeleton (tech/<model>_destruct.anim, equal to the clip's first frame) exists for 16 of 49. The Unit Bridge
add-on's Export Break-up writes <name>_destruct.rigid_model_v2 + <name>_destruct.json in that format, made against one
CA break-up (named in the json). The build uses it only when its pieces fit this engine's break-up: same CA break-up,
part kinds CA's break-up has, every bone under the clip's bone count, and a clip with frames. Then CA's clip (and
skeleton and .meta, where CA has them) are byte-copied under the unit key and the engine row points at ours.
Otherwise CA's break-up stays, with one plain warning.
"""
import json
import os

import unit_creator as uc
from assets import norm

MODEL_EXT = '.rigid_model_v2'
SUFFIX = '_destruct'


def _base(p):
    return (p or '').replace('\\', '/').rsplit('/', 1)[-1]


def _spelled(ca_value, ours, ext):
    """Our game path written the way CA's row writes its value (backslashes, with or without the ending)."""
    raw = (ca_value or '').replace('\\', '/')
    out = ours
    if raw and not raw.lower().endswith(ext):
        out = out[:-len(ext)]
    if '\\' in (ca_value or ''):
        out = out.replace('/', '\\')
    return out


def read_breakup(key, folder):
    """(break-up json, model bytes) of the add-on's Export Break-up output in the folder, or (None, None)."""
    mans = sorted(f for f in os.listdir(folder) if f.lower().endswith(SUFFIX + '.json'))
    if not mans:
        return None, None
    if len(mans) > 1:
        raise uc.Problem(f"{key}: {folder} holds {len(mans)} break-ups ({', '.join(mans)}); keep one per folder")
    with open(os.path.join(folder, mans[0]), encoding='utf-8') as f:
        man = json.load(f)
    p = os.path.join(folder, man.get('model') or mans[0][:-len('.json')] + MODEL_EXT)
    if not os.path.isfile(p):
        raise uc.Problem(f"{key}: {mans[0]} names the break-up {os.path.basename(p)}, which is not in {folder}")
    with open(p, 'rb') as f:
        data = f.read()
    import rmv2
    try:
        rmv2.read(data)
    except Exception as e:
        raise uc.Problem(f"{key}: your break-up {os.path.basename(p)} can't be read ({type(e).__name__}: {e}); export it "
                         "again with Export Break-up")
    return man, data


def ca_breakup(files, ca):
    """CA's break-up of the engine: {model, clip, tech: [(path, ext)], meta, bones, frames} or {'why': plain words}."""
    bu = ca.get('break_up') or ''
    if not norm((ca.get('row') or {}).get('destruct_model') or ''):
        return {'why': "CA's chariot names its break-up only by an animation record (destruction_animation), not by a "
                       "model file, so yours can't take its place"}
    if not bu.lower().endswith(MODEL_EXT) and files.exists(bu + MODEL_EXT):   # CA's row may leave the ending off
        bu = bu + MODEL_EXT
    if not bu.lower().endswith(MODEL_EXT):
        return {'why': f"CA's chariot names its break-up as {bu or '(nothing)'}, not a model file, so yours can't take its "
                       "place"}
    if not files.exists(bu):
        return {'why': f"CA's break-up {_base(bu)} is not in the game's packs, so yours can't be checked against it"}
    stem = bu[:-len(MODEL_EXT)]
    clip = norm(ca.get('break_up_anim') or '') or stem + '.anim'
    if not files.exists(clip):
        return {'why': f"CA's break-up clip {_base(clip)} is not in the game's packs: nothing to fly your pieces with"}
    import tw_anim
    try:
        a = tw_anim.read(files.read(clip))
    except Exception as e:
        return {'why': f"CA's break-up clip {_base(clip)} can't be read ({type(e).__name__}: {e})"}
    frames = len(a['parts'][0][1]) if a.get('parts') else 0
    if not a['bones'] or not frames:
        return {'why': f"CA's break-up clip {_base(clip)} is empty (nothing flies on this chariot)"}
    d, s = bu.rsplit('/', 1)[0], _base(stem)
    tech = [(f'{d}/tech/{s}{ext}', ext) for ext in ('.anim', '.bone_inv_trans_mats') if files.exists(f'{d}/tech/{s}{ext}')]
    meta = norm((ca.get('row') or {}).get('destruct_meta') or '') or stem + '.meta'
    return {'model': bu, 'clip': clip, 'tech': tech, 'meta': meta if files.exists(meta) else '',
            'bones': len(a['bones']), 'frames': frames}


def fits(key, files, ca, data, man):
    """(bytes to use, CA's break-up dict, notes) when your break-up can replace CA's; (None, None, warnings) when
    CA's break-up stays."""
    import rmv2
    try:
        mine = rmv2.read(data)
    except Exception as e:
        raise uc.Problem(f"{key}: your break-up can't be read ({e}); export it again with Export Break-up")
    cb = ca_breakup(files, ca)
    if cb.get('why'):
        return None, None, [cb['why'] + ": CA's break-up stays"]
    made_from = _base(man.get('ca_break_up') or man.get('ca_break_up_file') or '')
    if made_from and made_from.lower() != _base(cb['model']).lower():
        return None, None, [f"your break-up was cut by CA's pieces of {made_from}, but this unit's chariot breaks up as "
                            f"{_base(cb['model'])}: CA's break-up stays (import this unit's chariot and export again)"]
    try:
        theirs = rmv2.read(files.read(cb['model']))
    except Exception as e:
        return None, None, [f"CA's break-up {_base(cb['model'])} can't be read ({e}): CA's break-up stays"]
    kinds = lambda m: {(p.material_type, p.material.vertex_type) for l in m.lods for p in l.parts}
    if not kinds(mine) or not kinds(mine) <= kinds(theirs):
        return None, None, [f"your break-up's parts {sorted(kinds(mine))} are not the kind CA's break-up has "
                            f"{sorted(kinds(theirs))}: CA's break-up stays"]
    bones = sorted({p.material.matrix_index for l in mine.lods for p in l.parts})
    bad = [b for b in bones if not -1 <= b < cb['bones']]
    if bad:
        return None, None, [f"your break-up's piece {bad[0]} is not one of the {cb['bones']} pieces CA's clip flies: "
                            "CA's break-up stays"]
    notes = []
    da = (ca.get('row') or {}).get('destruction_animation') or ''
    if da:
        notes.append(f"CA's chariot also names the break-up record {da} (destruction_animation), kept as CA's: if the "
                     "game plays that one, CA's pieces show")
    if mine.skeleton != theirs.skeleton:
        mine.skeleton, mine.skeleton_raw = theirs.skeleton, theirs.skeleton_raw
        data = rmv2.write(mine)
        notes.append(f"your break-up takes CA's header name {theirs.skeleton!r}")
    cb['pieces'] = len([b for b in bones if b >= 0])
    return data, cb, notes


def apply_breakup(key, files, cb, data, base, eng, out):
    """Adds your break-up, byte copies of CA's clip (and break-up skeleton and .meta where CA has them) to `out`, and
    points the engine row's destruct_model / destruct_anim (/ destruct_meta) at them."""
    ours = f'{base}/{key}{SUFFIX}{MODEL_EXT}'
    clip = f'{base}/{key}{SUFFIX}.anim'
    add = {ours: data, clip: files.read(cb['clip'])}
    for path, ext in cb['tech']:
        add[f'{base}/tech/{key}{SUFFIX}{ext}'] = files.read(path)
    meta = ''
    if cb['meta']:
        meta = f'{base}/{key}{SUFFIX}.meta'
        add[meta] = files.read(cb['meta'])
    for p in add:
        if files.exists(p):
            raise uc.Problem(f"{key}: the game already has {p}; give the unit another key")
    out.update(add)
    eng['destruct_model'] = _spelled(eng.get('destruct_model'), ours, MODEL_EXT)
    if eng.get('destruct_anim') or 'destruct_anim' in eng:
        eng['destruct_anim'] = _spelled(eng.get('destruct_anim'), clip, '.anim')
    if meta and eng.get('destruct_meta'):
        eng['destruct_meta'] = _spelled(eng.get('destruct_meta'), meta, '.meta')
    return ours
