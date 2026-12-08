"""The shared library folder (roadmap A3), editor side.

Written 8 Dec 2026 by a separate AI (Claude, builder "ux"). The Total War Unit Bridge add-on saves each export into
<library>/<name>/: a unit (Export Pharaoh Unit: models, textures, far-away stand-in, *_parts.json) or a clip set
(Export Pharaoh Animation, Batch Retarget: .anim files and clips.json). When it does, it records the library in
phar_scan/out/library.json. The editor lists what is there, so sections 7 and 10 offer a list instead of a typed path.

library.json: {"library": "<newest library>", "known": ["<newest>", "<older>", ...], "by": "..."}. The editor's own
"Library folder" setting writes the same file. Typed paths keep working: nothing here is needed to build.
"""
import json
import os
import time

NOTE = 'library.json'
MAX_KNOWN = 8


def note_path(out_dir):
    return os.path.join(out_dir, NOTE)


def read_note(out_dir):
    try:
        with open(note_path(out_dir), encoding='utf-8') as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def folders(out_dir):
    """The libraries to list, newest first, only those that exist."""
    d = read_note(out_dir)
    seen, out = set(), []
    for f in [d.get('library')] + list(d.get('known') or []):
        if isinstance(f, str) and f.strip():
            k = os.path.normcase(os.path.normpath(f.strip()))
            if k not in seen and os.path.isdir(f.strip()):
                seen.add(k)
                out.append(f.strip())
    return out


def set_library(out_dir, folder, by='the unit editor'):
    """Make folder the newest library (the same thing the add-on does on each export)."""
    folder = (folder or '').strip().strip('"')
    if not folder:
        raise ValueError('give the library folder')
    if not os.path.isdir(folder):
        raise ValueError(f'there is no folder {folder}')
    d = read_note(out_dir)
    k = os.path.normcase(os.path.normpath(folder))
    known = [folder] + [f for f in (d.get('known') or []) if isinstance(f, str)
                        and os.path.normcase(os.path.normpath(f)) != k]
    os.makedirs(out_dir, exist_ok=True)
    tmp = note_path(out_dir) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump({'library': folder, 'known': known[:MAX_KNOWN], 'by': by, 'when': time.strftime('%Y-%m-%d %H:%M')},
                  fh, indent=1)
    os.replace(tmp, note_path(out_dir))
    return folder


def _unit_entry(path, name):
    files = os.listdir(path)
    low = [f.lower() for f in files]
    models = [f for f in files if f.lower().endswith('.rigid_model_v2') and not f.lower().endswith('_standin.rigid_model_v2')]
    manifests = [f for f in files if f.lower().endswith('_parts.json')]
    parts = []
    if manifests:
        try:
            with open(os.path.join(path, manifests[0]), encoding='utf-8') as fh:
                parts = json.load(fh).get('models') or []
        except (OSError, ValueError, AttributeError):
            parts = []
    textures = sum(1 for f in low if f.endswith('.dds'))
    if not models and not textures:
        return None
    mode = 'parts' if parts else 'whole'
    if parts:
        slots = {}
        for m in parts:
            slots.setdefault(m.get('slot', '?'), []).append(m.get('version', '?'))
        what = f"parts: {', '.join(f'{s} {len(v)}' for s, v in slots.items())}"
    elif models:
        what = 'one model' if len(models) == 1 else f'{len(models)} models'
    else:
        what = 'textures only, no model yet'
    return {'name': name, 'folder': path, 'mode': mode, 'ready': bool(models), 'what': what,
            'standin': any(f.endswith('_standin.rigid_model_v2') for f in low), 'textures': textures,
            'when': max(os.path.getmtime(os.path.join(path, f)) for f in files)}


def _clip_entry(path, name):
    try:
        with open(os.path.join(path, 'clips.json'), encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    clips = [c for c in data.get('clips', []) if isinstance(c, dict) and os.path.isfile(os.path.join(path, c.get('file', '')))]
    roles = {}
    for c in clips:
        roles[c.get('role') or 'other'] = roles.get(c.get('role') or 'other', 0) + 1
    return {'name': name, 'folder': path, 'clips': len(clips), 'roles': roles, 'skeleton': data.get('skeleton', ''),
            'when': os.path.getmtime(os.path.join(path, 'clips.json'))}


def listing(out_dir, extra=None):
    """{'library': newest, 'folders': [...], 'units': [...], 'clip_sets': [...]}: what the libraries hold, newest
    export first. extra: one more folder to list (the page's own setting), first."""
    libs = folders(out_dir)
    if extra and os.path.isdir(extra) and all(os.path.normcase(extra) != os.path.normcase(f) for f in libs):
        libs.insert(0, extra)
    units, sets = [], []
    for lib in libs:
        try:
            names = sorted(os.listdir(lib))
        except OSError:
            continue
        for n in names:
            p = os.path.join(lib, n)
            if not os.path.isdir(p):
                continue
            try:   # one folder may hold both, when a unit and a clip set share a name
                e = _clip_entry(p, n) if os.path.isfile(os.path.join(p, 'clips.json')) else None
                if e:
                    sets.append(e)
                e = _unit_entry(p, n)
                if e:
                    units.append(e)
            except OSError:
                continue
    units.sort(key=lambda e: -e['when'])
    sets.sort(key=lambda e: -e['when'])
    return {'library': libs[0] if libs else '', 'folders': libs, 'units': units, 'clip_sets': sets}
