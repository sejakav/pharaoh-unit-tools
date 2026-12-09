"""Variety inside a unit: how often each part shows, CA's parts kept beside yours, colour variants of your model.

Written 9 Dec 2026 by a separate AI (Claude, builder "variety", round 10), not by this toolkit's author.
Design and measurements: docs/designs/variety.md. Untested in game.

What CA's files do (measured on CA's 436 look files read from the game, and the Royal Khopesh Guards'): each SLOT of a
.variantmeshdefinition lists alternatives and the game draws one per man. There is no weight attribute: CA writes how
often an alternative shows by REPEATING it (Hittite bodies var1, var1, var2 = 2:1), and "sometimes nothing there" as an
empty <VARIANT_MESH/> (beards, helmets). Never more than 6 entries in a slot. A recolour is another .wsmodel over the same
.rigid_model_v2 (CA's body_01 / body_01_elder / body_decal_01 share one mesh).

This module runs after unit_art.build and unit_look.build, on the unit's own <key>.variantmeshdefinition:
  - every slot's alternatives get a number, how often (0 = left out), and "none" a number; written CA's way;
  - "keep_ca": the copied unit's own alternatives of a slot are added beside yours;
  - colour variants: <art folder>/variants/<name>/ holding repainted copies of the folder's textures (same file names)
    give each model of yours that wears a changed set a twin .wsmodel (same geometry, own materials, only the changed
    textures added), as another alternative;
  - the alternative with the highest number goes first in its slot, so the unit card (alternative 0) shows the most
    common man.
Spec: u['variety'] = {'slots': {'<slot lower>': {'weights': {'<id>': n}, 'none': n, 'keep_ca': bool}}}. Ids: 'mine' and
'mine:<slot>_<version>' for your models (stable when the mod is renamed), '<id>@<colour>' for colour twins, the model
path (lower case) for CA's, 'ref:<definition>' for CA's whole sub-looks. Without a spec and without colour folders
nothing is changed.
"""
import copy
import math
import os
import re
import xml.etree.ElementTree as ET

import unit_art as ua
import unit_creator as uc
from assets import Checker, norm

MAX_WEIGHT = 9         # the page's number boxes go 0-9
MAX_ENTRIES = 12       # CA never writes more than 6 entries in a slot (436 looks); above 12 the numbers are scaled down
VARIANTS_DIR = 'variants'
SUFFIXES = [s for s, _ in ua.TEXTURES]


def own_path(key):
    return f'variantmeshes/variantmeshdefinitions/{key}.variantmeshdefinition'


def _xml(data):
    return ua._look_xml(data)


def _text(root):
    ET.indent(root, '\t')
    return ('<?xml version="1.0" ?>' + ET.tostring(root, encoding='unicode') + '\n').encode('utf-8')


def colour_name(name):
    """A colour variant's folder name as used in file names and ids: lower case letters, digits, single underscores."""
    return re.sub(r'_+', '_', re.sub(r'[^a-z0-9]+', '_', str(name or '').lower())).strip('_')


def is_held(slot):
    n = (slot.get('name') or '').lower()
    return bool(slot.get('attach_point')) or n.startswith('weapon') or n == 'shield'


def sig(el):
    """What makes two alternatives the same: tag, attributes, text and children, not the whitespace after it."""
    return (el.tag, tuple(sorted(el.attrib.items())), (el.text or '').strip(), tuple(sig(c) for c in el))


def _model(el):
    return el.get('model') or el.get('definition') or ''


def alt_id(el, key):
    """The id of one alternative (see the module docstring)."""
    model = norm(_model(el))
    if el.tag == 'VARIANT_MESH_REFERENCE':
        return 'ref:' + model
    if not model:
        return 'none'
    stem = model.rsplit('/', 1)[-1]
    stem = stem[:-len('.wsmodel')] if stem.endswith('.wsmodel') else stem.rsplit('.', 1)[0]
    if f'/{key.lower()}/' in model and model.startswith('variantmeshes/_variantmodels/') and \
            (stem == key.lower() or stem.startswith(key.lower() + '_')):
        base, _, colour = stem[len(key):].partition('__')     # <key>[_<slot>_<version>][__<colour>]
        base = base.lstrip('_')
        out = 'mine' + (':' + base if base else '')
        return out + ('@' + colour if colour else '')
    return model


def label(aid, el=None):
    """Plain words for an alternative on the page and in the build notes."""
    if aid == 'none':
        return 'none'
    if aid.startswith('mine'):
        base, _, colour = aid.partition('@')
        part = base.partition(':')[2].replace('_', ' ')
        return 'yours' + (f': {part}' if part else '') + (f', {colour.replace("_", " ")}' if colour else '')
    import unit_look
    aid, _, n = aid.partition('#')      # the same model again with other settings (CA's faction-colour masks)
    return (("CA's " if el is None or el.tag != 'VARIANT_MESH_REFERENCE' else "CA's set ") + unit_look.label(aid.replace('ref:', ''))
            + (f' ({n})' if n else ''))


def kind_of(aid):
    return 'none' if aid == 'none' else 'colour' if (aid.startswith('mine') and '@' in aid) else \
        'mine' if aid.startswith('mine') else 'ca'


# ---------------------------------------------------------------- colour variants in the art folder

def _main_sets(folder):
    """{set prefix: {suffix: file path}} of the art folder's own textures."""
    sets = {}
    for n in sorted(os.listdir(folder)):
        for s in SUFFIXES:
            if n.lower().endswith(f'_{s}.dds') and os.path.isfile(os.path.join(folder, n)):
                sets.setdefault(n[:-len(f'_{s}.dds')], {})[s] = os.path.join(folder, n)
    return sets


def colour_variants(folder):
    """The art folder's colour variants: ([{'name', 'folder', 'changed': {(set, suffix): bytes}}], warnings).
    A variant is a subfolder of variants/ holding repainted copies of the folder's textures under the same names; a
    copy identical to the original changes nothing; other files are left out with a warning."""
    folder = (folder or '').strip().strip('"')
    vdir = os.path.join(folder, VARIANTS_DIR)
    if not folder or not os.path.isdir(vdir):
        return [], []
    main = _main_sets(folder)
    lookup = {f'{p}_{s}.dds'.lower(): (p, s) for p, d in main.items() for s in d}
    out, warns, names = [], [], set()
    for sub in sorted(os.listdir(vdir)):
        path = os.path.join(vdir, sub)
        if not os.path.isdir(path):
            continue
        name = colour_name(sub)
        if not name or name in names:
            warns.append(f"colour variant folder {sub}: {'no usable name' if not name else 'the same name as another'}; left out")
            continue
        changed, odd = {}, []
        for n in sorted(os.listdir(path)):
            if not os.path.isfile(os.path.join(path, n)):
                continue
            hit = lookup.get(n.lower())
            if hit is None:
                odd.append(n); continue
            data = open(os.path.join(path, n), 'rb').read()
            if data[:4] != b'DDS ':
                warns.append(f'colour variant {sub}: {n} is not a DDS texture; left out'); continue
            if data != open(main[hit[0]][hit[1]], 'rb').read():
                changed[hit] = data
        if odd:
            warns.append(f"colour variant {sub}: {', '.join(odd[:4])} {'is' if len(odd) == 1 else 'are'} not named as "
                         "one of the folder's textures (copy a texture of the folder there and repaint it); left out")
        if not changed:
            warns.append(f'colour variant {sub}: no texture differs from the folder\'s own, so it adds nothing')
            continue
        names.add(name)
        out.append({'name': name, 'folder': sub, 'changed': changed})
    return out, warns


def _sources(text):
    """{texture slot name: source path} of a material file's text."""
    return {m.group(1): m.group(2) for m in re.finditer(r'<slot>\s*([^<\s]+)\s*</slot>\s*<source>([^<]*)</source>', text)}


class _Twin:
    """A colour twin of one of your .wsmodels: same geometry, the materials of changed sets copied with new textures."""
    def __init__(self, files, art_files, ws_path, colour, tex_by_set):
        self.files, self.art, self.ws, self.colour = files, art_files, ws_path, colour
        self.tex_by_set = tex_by_set      # {set prefix: {suffix: pack path}} from unit_art (log['art_textures'])
        self.path = ws_path[:-len('.wsmodel')] + f"__{colour['name']}.wsmodel"
        self.plan = self._plan()

    def _set_of(self, mtext):
        src = _sources(mtext)
        diffuse = norm(src.get('t_diffuse_map', ''))
        return next((p for p, d in self.tex_by_set.items() if norm(d.get('diffuse', '')) == diffuse), None)

    def _plan(self):
        """{material path: (set, [changed suffixes])} for the materials this twin replaces; empty: nothing changes."""
        out = {}
        root = _xml(self.art[self.ws])
        for m in root.iter('material'):
            mp = (m.text or '').strip()
            if mp in out or mp not in self.art:
                continue
            text = self.art[mp].decode('utf-8-sig')
            p = self._set_of(text)
            ch = [s for s in SUFFIXES if (p, s) in self.colour['changed']]
            if p is not None and ch:
                out[mp] = (p, ch)
        return out

    def make(self):
        """{pack path: bytes} of the twin: its .wsmodel, its materials, the changed textures."""
        c = self.colour['name']
        out, newmat = {}, {}
        for mp, (p, ch) in self.plan.items():
            text = self.art[mp].decode('utf-8-sig')
            nmp = mp[:-len('.xml.material')] + f'__{c}.xml.material' if mp.endswith('.xml.material') else mp + f'__{c}'
            for s in ch:
                old = self.tex_by_set[p][s]
                new = old[:-len(f'_{s}.dds')] + f'__{c}_{s}.dds'
                text = text.replace(old, new)
                out[new] = self.colour['changed'][(p, s)]
            text = re.sub(r'<name>([^<]*?)(\.xml)?</name>', lambda m: f'<name>{m.group(1)}__{c}{m.group(2) or ""}</name>',
                          text, count=1)
            out[nmp] = text.encode('utf-8')
            newmat[mp] = nmp
        ws = self.art[self.ws].decode('utf-8-sig')
        for old, new in newmat.items():
            ws = ws.replace(f'>{old}<', f'>{new}<')
        out[self.path] = ws.encode('utf-8')
        for path in out:
            if self.files.exists(path):
                raise uc.Problem(f'variety: the game already has {path}; give the unit another key')
        return out


# ---------------------------------------------------------------- the plan: every slot's alternatives and numbers

def _parts_weights(u):
    """{'mine:<slot>_<version>': weight} from the add-on's parts list (Export Pharaoh Unit as Parts, "How often")."""
    art = u.get('art') or {}
    if (art.get('mode') or 'whole') != 'parts':
        return {}
    try:
        _, data = ua._parts_manifest(art.get('folder'))
    except uc.Problem:
        return {}
    out = {}
    for m in (data or {}).get('models', []):
        try:
            w = int(m.get('weight', 1))
        except (TypeError, ValueError):
            continue
        out[f"mine:{str(m.get('slot', '')).lower()}_{m.get('version', '1')}"] = max(0, min(MAX_WEIGHT, w))
    return out


def _clamp(v):
    try:
        return max(0, min(MAX_WEIGHT, int(v)))
    except (TypeError, ValueError):
        return None


def plan(gdb, files, u, art_files, tex_by_set=None, warns=None):
    """Every slot of the unit's look with its alternatives and their numbers (spec over defaults).
    Returns {'root', 'made', 'src_row', 'slots': [...], 'colours': [...], 'warnings': [...]}."""
    key = u['key']
    spec = (u.get('variety') or {}).get('slots') or {}
    src_row, src_vmd = ua.source_variant(gdb, u['clone_from'])
    path = own_path(key)
    made = path not in art_files
    if made and not files.exists(src_vmd):
        raise uc.Problem(f"variety: {u['clone_from']}'s look {src_vmd} is not in the game's packs")
    root = _xml(files.read(src_vmd) if made else art_files[path])
    ca_slots = {}
    if files.exists(src_vmd):
        for s in _xml(files.read(src_vmd)).findall('SLOT'):
            ca_slots[(s.get('name') or '').lower()] = s
    notes = []
    colours, cw = colour_variants((u.get('art') or {}).get('folder')) if u.get('art') else ([], [])
    notes += cw
    if colours and not tex_by_set:
        notes.append('colour variants need the unit\'s own textures, which this build did not make; left out')
        colours = []
    parts_w = _parts_weights(u)
    slots, used_colours = [], set()
    for s in root.findall('SLOT'):
        sk = (s.get('name') or '').lower()
        want = spec.get(sk) or {}
        alts, none = [], 0
        for el in [e for e in s if e.tag in ('VARIANT_MESH', 'VARIANT_MESH_REFERENCE')]:
            aid = alt_id(el, key)
            if aid == 'none':
                none += 1; continue
            sg = sig(el)
            same = next((a for a in alts if a['sig'] == sg), None)
            if same:
                same['count'] += 1; continue
            if any(a['id'] == aid for a in alts):    # the same model twice with other settings: keep both apart
                aid = f'{aid}#{sum(1 for a in alts if a["id"].split("#")[0] == aid) + 1}'
            alts.append({'id': aid, 'el': el, 'sig': sg, 'count': 1, 'twin': None, 'extra': False})
        for a in list(alts):        # colour twins of your models, right after their model
            model = norm(_model(a['el']))
            if kind_of(a['id']) != 'mine' or not model.endswith('.wsmodel'):
                continue
            ws = next((p for p in art_files if norm(p) == model), None)
            if ws is None:
                continue
            for c in colours:
                t = _Twin(files, art_files, ws, c, tex_by_set)
                if not t.plan:
                    continue
                el = copy.deepcopy(a['el'])
                el.set('model', t.path)
                tid = a['id'].split('#')[0] + '@' + c['name']
                alts.insert(alts.index(a) + 1 + sum(1 for x in alts if x['id'].startswith(a['id'] + '@')),
                            {'id': tid, 'el': el, 'sig': sig(el), 'count': None, 'twin': t, 'extra': False,
                             'base': a['id']})
                used_colours.add(c['name'])
        extra, ca_none = [], 0
        ca = ca_slots.get(sk)
        if ca is not None:
            present = {a['id'] for a in alts}
            for el in [e for e in ca if e.tag in ('VARIANT_MESH', 'VARIANT_MESH_REFERENCE')]:
                aid = alt_id(el, key)
                if aid == 'none':
                    ca_none += 1
                    continue
                hit = next((x for x in extra if x['id'] == aid), None)
                if hit:
                    hit['count'] += 1
                elif aid not in present:
                    extra.append({'id': aid, 'el': el, 'sig': sig(el), 'count': 1, 'twin': None, 'extra': True})
        keep_ca = bool(want.get('keep_ca')) and bool(extra)
        pool = alts + (extra if keep_ca else [])
        weights = want.get('weights') or {}
        for a in pool:
            if a['twin'] is not None:
                base = next((x for x in pool if x['id'] == a['base']), None)
                a['default'] = base['default'] if base else 1
            else:
                a['default'] = parts_w.get(a['id'], a['count']) if kind_of(a['id']) == 'mine' else a['count']
            w = _clamp(weights.get(a['id'])) if a['id'] in weights else None
            a['weight'] = a['default'] if w is None else w
        if keep_ca and not none:      # CA's "sometimes nothing" comes with CA's parts (a beard on some men only)
            none = ca_none
        n = _clamp(want.get('none')) if 'none' in want else None
        slots.append({'slot': sk, 'name': s.get('name') or sk, 'el': s, 'held': is_held(s), 'pool': pool,
                      'none_default': none, 'none': none if n is None else n, 'keep_ca': keep_ca,
                      'ca_extra': len(extra), 'spec': bool(want)})
    return {'root': root, 'made': made, 'src_row': src_row, 'src_vmd': src_vmd, 'slots': slots,
            'colours': [{'name': c['name'], 'folder': c['folder'], 'files': len(c['changed']),
                         'sets': sorted({p for p, _ in c['changed']}), 'used': c['name'] in used_colours} for c in colours],
            'warnings': notes}


def entries(slot):
    """[(alternative or None for 'none', times)] in writing order: the most common man first, then the rest in their
    order, 'none' last; numbers divided by their common factor and scaled down above MAX_ENTRIES. Also returns a note
    when scaled."""
    alts = [a for a in slot['pool'] if a['weight'] > 0]
    ws = [a['weight'] for a in alts] + ([slot['none']] if slot['none'] > 0 else [])
    if not ws:
        return [], None
    g = 0
    for w in ws:
        g = math.gcd(g, w)
    out = [[a, a['weight'] // g] for a in alts]
    none = slot['none'] // g
    note = None
    total = sum(t for _, t in out) + none
    if total > MAX_ENTRIES:
        f = MAX_ENTRIES / total
        out = [[a, max(1, round(t * f))] for a, t in out]
        none = max(1, round(none * f)) if none else 0
        note = (f"{slot['name']}: the numbers make {total} entries; scaled down to {sum(t for _, t in out) + none} "
                "(CA never writes more than 6 in a slot)")
    rank = {'mine': 0, 'colour': 1, 'ca': 2}
    if out:
        first = max(out, key=lambda at: (at[1], -rank[kind_of(at[0]['id'])], -out.index(at)))
        out.remove(first)
        out.insert(0, first)
    return [(a, t) for a, t in out] + ([(None, none)] if none else []), note


def describe(p):
    """The page's view of a plan (POST /api/unit/variety)."""
    slots = []
    for s in p['slots']:
        if not s['pool'] and not s['ca_extra'] and not s['none']:
            continue
        ent, _ = entries(s)
        total = sum(t for _, t in ent)
        slots.append({'slot': s['slot'], 'name': s['name'], 'held': s['held'], 'keep_ca': s['keep_ca'],
                      'ca_extra': s['ca_extra'], 'none': s['none'], 'none_default': s['none_default'],
                      'alts': [{'id': a['id'], 'label': label(a['id'], a['el']), 'kind': kind_of(a['id']),
                                'weight': a['weight'], 'default': a['default']} for a in s['pool']],
                      'share': ', '.join(f"{label(a['id'], a['el']) if a else 'none'} {t}/{total}" for a, t in ent)
                      if total else 'empty'})
    return {'slots': slots, 'colours': p['colours'], 'warnings': p['warnings']}


# ---------------------------------------------------------------- the build

def wanted(u):
    if u.get('kind') == 'change':
        return False
    if ((u.get('variety') or {}).get('slots')):
        return True
    folder = ((u.get('art') or {}).get('folder') or '').strip().strip('"')
    return bool(folder) and os.path.isdir(os.path.join(folder, VARIANTS_DIR))


def apply(gdb, files, u, rows, art_files, log, warns, info=None):
    """After unit_art.build / unit_look.build: the unit's look with its numbers, CA's parts kept and colour twins.
    Returns {pack path: bytes}; changes `rows` when the unit had no look of its own. info: filled with describe()."""
    if not wanted(u) and info is None:
        return {}
    key = u['key']
    tex_by_set = ((log or {}).get('art_textures') or {}).get(key)
    if not wanted(u):          # only the page asked: never fail the unit for it
        try:
            info.update(describe(plan(gdb, files, u, art_files, tex_by_set)))
        except (uc.Problem, KeyError, ValueError) as e:
            info['error'] = str(e)
        return {}
    p = plan(gdb, files, u, art_files, tex_by_set)
    if info is not None:
        info.update(describe(p))
    for w in p['warnings']:
        warns.append(f'{key}: {w}')
    out, notes = {}, []
    changed = False
    for s in p['slots']:
        if not (s['spec'] or s['keep_ca'] or any(a['twin'] is not None for a in s['pool'])):
            continue          # a slot nobody touched stays exactly as written
        ent, note = entries(s)
        if note:
            warns.append(f'{key}: {note}')
        before = [sig(e) for e in s['el'] if e.tag in ('VARIANT_MESH', 'VARIANT_MESH_REFERENCE')]
        keep = [e for e in s['el'] if e.tag not in ('VARIANT_MESH', 'VARIANT_MESH_REFERENCE')]
        for e in list(s['el']):
            s['el'].remove(e)
        s['el'].text = None
        for e in keep:
            s['el'].append(e)
        for a, times in ent:
            for _ in range(times):
                s['el'].append(ET.Element('VARIANT_MESH') if a is None else copy.deepcopy(a['el']))
            if a is not None and a['twin'] is not None:
                out.update(a['twin'].make())
        after = [sig(e) for e in s['el'] if e.tag in ('VARIANT_MESH', 'VARIANT_MESH_REFERENCE')]
        if after != before:
            changed = True
        total = sum(t for _, t in ent)
        bare = next((t for a, t in ent if a is None), 0)
        notes.append(f"{s['name']}: " + (', '.join(f"{label(a['id'], a['el']) if a else 'none'} x{t}" for a, t in ent)
                                          or 'empty') + (f' ({bare} man in {total} without)' if bare and total else ''))
    if not changed and not out:
        if notes:
            log.setdefault('notes', []).append('Variety: ' + '; '.join(notes) + ' (as the look already had it)')
        return {}
    path = own_path(key)
    if p['made']:
        if files.exists(path):
            raise uc.Problem(f'variety: the game already has {path}; give the unit another key')
        if key in gdb.keys_of('variants', 'variant_name'):
            raise uc.Problem(f'variety: the game already has a variant called {key}; give the unit another key')
        mine = [r for r in rows.get('unit_variants', []) if r.get('unit') == key]
        if not mine:
            raise uc.Problem(f'{key}: no unit_variants row to give the varied look to')
        v = dict(p['src_row'])
        v['variant_name'] = v['variant_filename'] = key
        rows.setdefault('variants', []).append(v)
        for r in mine:
            r['variant'] = key
    out[path] = _text(p['root'])
    ck = Checker(None, ua._Overlay(files, {**art_files, **out}))
    for twin in [x for x in out if x.endswith('.wsmodel')]:
        _, missing, errors = ck.walk(norm(twin))
        if missing or errors:
            raise uc.Problem('variety: a colour variant\'s model does not resolve: ' + '; '.join(
                [f'missing {m}' for m in missing[:4]] + errors[:2]))
    used = [c['name'] for c in p['colours'] if c['used']]
    log.setdefault('notes', []).append('Variety: ' + '; '.join(notes) +
                                       (f"; colour variants {', '.join(used)}" if used else ''))
    return out
