"""The armoury: CA's own weapons, shields, helmets and worn parts as a library to put on a unit (round 10).

Written 8 Dec 2026 by a separate AI (Claude, builder "armoury"), not the original author of phar_scan.
Design: docs/designs/armoury.md. Not yet seen in game.

What it does, on top of section 8 (unit_look.py, "like another unit"):
  - index(): every soldier part in the game's packs (variantmeshes/_variantmodels/{man,humanoid01s}/{weapons, shield,
    helmets, hair, armour, leg}), named, sorted into kinds (spear, khopesh, bow, shield, helmet...) and cultures from
    CA's file names, with CA's own use of it read from every variant mesh definition: the attach point it hangs on, the
    VARIANT_MESH exactly as CA wrote it (audio metas, cloth, decals) and the foot units that wear it with their
    animation sets. Kept in out/armoury/index.json, made again when the packs change.
  - offer(): the parts that fit one slot of a unit's look: a held slot (weapon_N, shield) takes only parts CA hangs on
    the same attach point (the model's origin sits where that grip expects it); a worn slot takes parts of its kind.
    'fits' when a CA unit with the same animation set holds it.
  - fill_slot(): the build. A look slot {"library": [model paths]} gets those parts as its alternatives, written as CA
    wrote them (unit_look.build calls it). Nothing of CA's changes: the mod's definition only points at CA's models.
  - copy_for_blender(): a part's model and textures, read-only, into out/armoury/parts/<name>/ with a parts.json the
    Unit Bridge add-on's Import CA Part (and Import CA Model) reads.
  - Thumbs: small pictures, rendered in a background Blender (card_render_blender.py, job kind "thumbs").
"""
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import xml.etree.ElementTree as ET

import unit_creator as uc
from assets import norm

INDEX_VERSION = 2       # 2 (full real data): CA's bare-model references, unknown slot names, styles
THUMB_RENDERER = 2      # 2: shields from the front, brighter. Raise when the thumbnails' look changes, so they are rendered again
THUMB_SIZE = 128
MAX_ALTERNATIVES = 6    # CA's slots hold at most 6 alternatives (unit_look.py's survey)
ROOT = 'variantmeshes/_variantmodels/'
SKELETONS = {'man': 'humanoid01', 'humanoid01': 'humanoid01', 'humanoid01s': 'humanoid01s'}
FOLDERS = ('weapons', 'shield', 'helmets', 'hair', 'armour', 'leg')

# CA's prop slots, measured on 437 of its definitions (ca_real2 and the khopesh guards): the attach point is what
# places the model, the slot name only labels it.
ATTACH_LABEL = {'be_prop_0': 'both hands (two-handed)', 'be_prop_1': 'right hand', 'be_prop_2': 'shield arm',
                'be_prop_3': 'back or belt (bows)', 'be_prop_4': 'back or belt (arrows)', 'be_prop_5': 'back or belt'}
SLOT_ATTACH = {'weapon_1': 'be_prop_0', 'weapon_2': 'be_prop_1', 'shield': 'be_prop_2', 'weapon_3': 'be_prop_3',
               'weapon_4': 'be_prop_4', 'weapon_5': 'be_prop_5'}

# worn slots: CA spells them many ways (Helm, helm, helmet, hair, head; Armor, armour, torso; Boots, legs...)
GROUPS = {'helm': 'head', 'helmet': 'head', 'hair': 'head', 'head': 'head', 'beard': 'beard', 'beards': 'beard',
          'armor': 'armour', 'armour': 'armour', 'torso': 'armour', 'boots': 'legs', 'legs': 'legs', 'leg': 'legs',
          'bracelet': 'bracelet', 'amulet': 'amulet', 'cape': 'cape', 'quiver': 'quiver', 'body': 'body',
          'skin': 'body', 'breads': 'beard', 'chest': 'armour', 'plate': 'armour'}
# Any other worn slot name (CA's 4,154 definitions also use Bracers, kilt, Pouch, Sleeves, cloths...) is its own group:
# such a slot is offered the parts CA put in slots of that name.
# Weapon families for "fits": CA's units that fight with a sword also hold khopeshes and daggers in that hand.
FAMILY = {'khopesh': 'sword', 'dagger': 'sword', 'hammer': 'club or mace'}
KIND_GROUP = {'helmet': 'head', 'hair': 'head', 'beard': 'beard', 'armour': 'armour', 'bracelet': 'bracelet',
              'amulet': 'amulet', 'cape': 'cape', 'quiver': 'quiver', 'legs': 'legs'}

# kinds from CA's file names (first match wins; order matters: "arrow" before "bow", "khopesh" before "sword")
WEAPON_WORDS = [
    ('arrow', r'arrow'), ('bow', r'bow'), ('khopesh', r'kh?opesh|kopesh'), ('dagger', r'dagger|dirk'),
    ('scabbard', r'scabbard'), ('sword', r'sword|sica'), ('javelin', r'javelin'), ('spear', r'spear|harpoon|lance'),
    ('axe', r'axe|labrys'), ('hammer', r'hammer'), ('club or mace', r'club|mace|throwstick'), ('sling', r'sling'),
    ('standard', r'standard|banner'), ('torch', r'torch'), ('whip', r'whip'), ('scythe', r'scythe|sickle'),
    ('staff', r'staff'),
]
ARMOUR_WORDS = [('bracelet', r'bracelet'), ('amulet', r'amulet|necklace|collar'), ('cape', r'cape|cloak'),
                ('quiver', r'quiver'), ('legs', r'greave|boot|leg'), ('helmet', r'helmet|crown|headdress')]
# Not parts to wear or hold (none is in any of CA's 4,154 definitions): the skinned bows CA's animations draw
# (*_weighted, on a prop skeleton such as p_longbow01_hu1), Troy's ghost copies (*_ethereal), cinematic and proxy
# standards, placeholders and test files (matched on the part's folders and name).
NOT_PARTS = re.compile(r'_weighted|ethereal|cinematic|dynamic_proxy|placeholder|(^|[/_])test_')
TWO_HANDED = re.compile(r'two_?hand|2_?hand|twohanded|_2h(_|$)')
# CA's audio meta per kind, for a part no CA definition uses (CA's own values, from its definitions)
KIND_META = {'spear': 'audio_melee_weapon_type:spear_', 'javelin': 'audio_melee_weapon_type:spear_',
             'club or mace': 'audio_melee_weapon_type:club_', 'hammer': 'audio_melee_weapon_type:club_',
             'axe': 'audio_melee_weapon_type:axe_', 'sword': 'audio_melee_weapon_type:sword',
             'khopesh': 'audio_melee_weapon_type:sword', 'dagger': 'audio_melee_weapon_type:dagger'}
# Cultures from CA's name tokens (the search matches the raw names too)
CULTURES = [
    ('Assyrian', r'map_ash|_ash_'), ('Babylonian', r'map_bab|_bab_'), ('Elamite', r'elam'), ('Urartian', r'urar'),
    ('Aramean', r'map_aram|map_ara_|_aram_'), ('Cimmerian', r'_cim_|cimmer'), ('Mesopotamian', r'_mes_|meso'),
    ('Wilusan', r'_wil_'), ('Sea Peoples', r'_sea_|_shr_|_pel_|sherden|peleset'), ('Hittite', r'_hit_|hitt'),
    ('Canaanite', r'_can_'), ('Nubian', r'_nub_'), ('Libyan', r'_lib_|_wes_'), ('Ugaritic', r'_uga_'),
    ('Egyptian', r'_egy_|_pha_|_egt_|_ram_|pharaoh|khopesh'), ('Achaean', r'troy_ach|_ach_'),
    ('Trojan', r'troy_tro|_tro_'), ('Danaan', r'_dan_'), ('Amazon', r'_ama_|dlc1'), ('Thracian', r'_thr_'),
    ('Aethiopian', r'_eth_|_mem_'), ('Mythic', r'_mth_|myth|_mon_'),
]


# ---------------------------------------------------------------- naming

def label(path):
    stem = norm(path).rsplit('/', 1)[-1].rsplit('.', 1)[0]
    return re.sub(r'^(phar|troy)_', '', stem).replace('_', ' ')


def classify(path):
    """{skeleton, folder, kind, two_handed, held, culture, game} of a part from its path, or None for a path that is
    not a soldier part (skins, lords' own humanoid01s2 parts, other skeletons)."""
    p = norm(path)
    if not p.startswith(ROOT):
        return None
    bits = p[len(ROOT):].split('/')
    if len(bits) < 3 or bits[0] not in SKELETONS or bits[1] not in FOLDERS:
        return None
    stem = bits[-1].rsplit('.', 1)[0]
    if NOT_PARTS.search('/'.join(bits[2:])):
        return None
    words = '_' + '_'.join(bits[2:-1] + [stem]) + '_'
    folder = bits[1]
    held = folder in ('weapons', 'shield')
    if folder == 'shield':
        kind = 'shield'
    elif folder == 'weapons':
        # the file's own name first (CA's troy_javelin folder holds maces and one-handed spears), then its folders
        kind = next((k for k, rx in WEAPON_WORDS if re.search(rx, stem)), None) or \
            next((k for k, rx in WEAPON_WORDS if re.search(rx, words)), 'other weapon')
    elif folder == 'helmets':
        kind = 'helmet'
    elif folder == 'hair':
        kind = 'beard' if 'beard' in words else 'hair'
    elif folder == 'leg':
        kind = 'legs'
    else:
        kind = next((k for k, rx in ARMOUR_WORDS if re.search(rx, stem)), 'armour')
    culture = next((c for c, rx in CULTURES if re.search(rx, words)), '')
    return {'skeleton': SKELETONS[bits[0]], 'folder': folder, 'kind': kind, 'held': held,
            'two_handed': bool(held and TWO_HANDED.search(stem)), 'culture': culture,
            'game': 'troy' if stem.startswith('troy') or '_troy' in words[:12] else 'pharaoh'}


def _all_paths(files):
    if hasattr(files, 'glob_prefix'):
        return files.glob_prefix(ROOT)
    return [k for k in getattr(files, 'where', {}) if k.startswith(ROOT)]


def listing(paths):
    """{model path: entry} of every soldier part among `paths` (the pack index). A part is its .wsmodel; a bare
    .rigid_model_v2 counts only when no .wsmodel of the same name sits beside it (CA's older Troy parts)."""
    paths = [norm(p) for p in paths]
    ws = {p.rsplit('.', 1)[0] for p in paths if p.endswith('.wsmodel')}
    out = {}
    for p in paths:
        if p.endswith('.wsmodel') or (p.endswith('.rigid_model_v2') and p.rsplit('.', 1)[0] not in ws):
            c = classify(p)
            if c:
                out[p] = dict(c, path=p, name=label(p), attach=[], slots=[], units=[], anims=[], example=None)
    return out


# ---------------------------------------------------------------- CA's use of each part

def _xml(data):
    txt = data.decode('utf-8-sig', 'replace') if isinstance(data, (bytes, bytearray)) else data
    return ET.fromstring(txt.lstrip('﻿').strip())


def read_definition(files, vmd, depth=0, memo=None):
    """[(slot name, attach point, VARIANT_MESH element)] of a definition, following nested definitions. memo: a dict
    keeping what was read (the index reads every definition once)."""
    if memo is not None and (vmd, depth) in memo:
        return memo[(vmd, depth)]
    if depth > 4 or not files.exists(vmd):
        return []
    try:
        root = _xml(files.read(vmd))
    except Exception:          # unreadable or encrypted: CA's own gaps, not this unit's problem
        return []
    out = []
    for s in root.iter('SLOT'):
        for vm in s.findall('VARIANT_MESH'):
            m = norm(vm.get('model') or '')
            if m.endswith('.variantmeshdefinition'):
                out += read_definition(files, m, depth + 1, memo)
            elif m:
                out.append((s.get('name') or '', s.get('attach_point') or '', vm))
    if memo is not None:
        memo[(vmd, depth)] = out
    return out


def add_usage(parts, vmd, used):
    """Fold one definition's parts (read_definition) into the index. A soldier part CA names by its bare
    .rigid_model_v2 although a .wsmodel sits beside it (Troy's general helmets...) becomes a part of its own, as CA
    uses it."""
    for slot, attach, vm in used:
        p = norm(vm.get('model'))
        e = parts.get(p)
        if e is None and p.endswith('.rigid_model_v2'):
            c = classify(p)
            if c:
                e = parts[p] = dict(c, path=p, name=label(p), attach=[], slots=[], units=[], anims=[], example=None)
        if e is None:
            continue
        if attach and attach not in e['attach']:
            e['attach'].append(attach)
        if slot and slot.lower() not in e['slots']:
            e['slots'].append(slot.lower())
        if e['example'] is None:
            e['example'] = {'vmd': vmd, 'slot': slot, 'attach': attach,
                            'xml': ET.tostring(vm, encoding='unicode').strip()}
        e['uses'] = e.get('uses', 0) + 1


def family(kind):
    return FAMILY.get(kind, kind)


def add_units(parts, files, cat, memo=None):
    """The foot units (unit_look.Catalogue) that wear each part, and their animation sets. Returns the styles:
    {animation set: {attach point: [weapon families its units hold there]}}."""
    styles = {}
    if cat is None:
        return styles
    for u in cat.units().values():
        for _slot, attach, vm in read_definition(files, norm(u['vmd']), 0, memo):
            e = parts.get(norm(vm.get('model')))
            if e is None:
                continue
            if attach and e['held'] and u['anim']:
                fams = styles.setdefault(u['anim'], {}).setdefault(attach, [])
                if family(e['kind']) not in fams:
                    fams.append(family(e['kind']))
            if u['key'] not in e['units']:
                e['units'].append(u['key'])
            if u['anim'] and u['anim'] not in e['anims']:
                e['anims'].append(u['anim'])
    return styles


def build_index(files, cat=None):
    parts = listing(_all_paths(files))
    vmds = sorted(p for p in (files.glob_prefix('variantmeshes/variantmeshdefinitions/') if hasattr(files, 'glob_prefix')
                              else [k for k in getattr(files, 'where', {})
                                    if k.startswith('variantmeshes/variantmeshdefinitions/')])
                  if p.endswith('.variantmeshdefinition'))
    memo = {}
    for v in vmds:
        add_usage(parts, v, read_definition(files, v, 0, memo))
    styles = add_units(parts, files, cat, memo)
    return {'version': INDEX_VERSION, 'parts': parts, 'definitions': len(vmds), 'styles': styles}


def _signature(files):
    sig = getattr(files, '_signature', None)
    try:
        return json.dumps(sig()) if callable(sig) else None
    except OSError:
        return None


class Library:
    """The index, read once (out/armoury/index.json when the packs have not changed)."""

    def __init__(self, files, cat=None, out_dir=None):
        self.files, self.cat, self.out_dir = files, cat, out_dir
        self._idx = None

    def index(self):
        if self._idx is not None:
            return self._idx
        sig = _signature(self.files)
        path = os.path.join(self.out_dir, 'armoury', 'index.json') if self.out_dir else None
        if path and sig and os.path.isfile(path):
            try:
                with open(path, encoding='utf-8') as fh:
                    d = json.load(fh)
                if d.get('version') == INDEX_VERSION and d.get('sig') == sig:
                    self._idx = d
                    return d
            except (OSError, ValueError):
                pass
        d = build_index(self.files, self.cat)
        if path and sig:
            d['sig'] = sig
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + '.tmp', 'w', encoding='utf-8') as fh:
                json.dump(d, fh)
            os.replace(path + '.tmp', path)
        self._idx = d
        return d

    def part(self, path):
        e = self.index()['parts'].get(norm(path or ''))
        if e is None:
            raise uc.Problem(f"CA's parts library: the game has no part {path}")
        return e


# ---------------------------------------------------------------- what fits a slot

def slot_attach(slot_name, attach=''):
    return attach or SLOT_ATTACH.get((slot_name or '').lower(), '')


def part_attach(e):
    """The attach point CA hangs a held part on: its own use, else a guess from its kind."""
    if e['attach']:
        return e['attach']
    if not e['held']:
        return []
    if e['kind'] == 'shield':
        return ['be_prop_2']
    if e['two_handed']:
        return ['be_prop_0']
    return {'bow': ['be_prop_3'], 'arrow': ['be_prop_4']}.get(e['kind'], ['be_prop_1'])


def part_groups(e):
    g = {GROUPS.get(s, s) for s in e['slots']} - {None, ''}
    return g or ({KIND_GROUP[e['kind']]} if e['kind'] in KIND_GROUP else set())


def fit(e, slot_name, attach, anim, styles=None):
    """('fits' | 'other style' | 'unused' | None) of part e in a slot. None: it does not go in that slot.
    fits: a CA unit with this animation set holds it, or holds a part of its family (swords, khopeshes and daggers;
    axes; spears; shields...) on this attach point (styles: the index's)."""
    a = slot_attach(slot_name, attach)
    if a:                              # a held slot: the part must hang on the same attach point as CA hangs it
        if not e['held'] or a not in part_attach(e):
            return None
        if not e['attach']:
            return 'unused'
        if anim and (anim in e['anims'] or family(e['kind']) in ((styles or {}).get(anim) or {}).get(a, ())):
            return 'fits'
        return 'other style'
    name = (slot_name or '').lower()
    group = GROUPS.get(name, name)
    if e['held'] or not group or group not in part_groups(e):
        return None
    return 'fits' if e['attach'] or e['slots'] else 'unused'


def _match(e, q):
    if not q:
        return True
    hay = ' '.join([e['name'], e['kind'], e['culture'], e['path'], 'two-handed' if e['two_handed'] else '']).lower()
    return all(w in hay for w in q.lower().split())


def offer(lib, slot_name, attach='', anim='', q='', kind='', troy=True, limit=120):
    """The parts for one slot of a look: [{path, name, kind, culture, fit, units, thumb}], those that fit first."""
    out, kinds = [], {}
    styles = lib.index().get('styles')
    for e in lib.index()['parts'].values():
        f = fit(e, slot_name, attach, anim, styles)
        if f is None or (not troy and e['game'] == 'troy'):
            continue
        kinds[e['kind']] = kinds.get(e['kind'], 0) + 1
        if (kind and e['kind'] != kind) or not _match(e, q):
            continue
        out.append({'path': e['path'], 'name': e['name'], 'kind': e['kind'], 'culture': e['culture'],
                    'two_handed': e['two_handed'], 'fit': f, 'units': len(e['units']), 'skeleton': e['skeleton'],
                    'thumb': thumb_id(e['path'])})
    rank = {'fits': 0, 'other style': 1, 'unused': 2}
    out.sort(key=lambda x: (rank[x['fit']], -x['units'], x['name']))
    return {'parts': out[:limit], 'more': max(0, len(out) - limit), 'kinds': dict(sorted(kinds.items())),
            'attach': slot_attach(slot_name, attach), 'where': ATTACH_LABEL.get(slot_attach(slot_name, attach), '')}


def summary(lib):
    """Counts for the page and the tests: parts per kind, culture and skeleton, and how many CA's units wear."""
    idx = lib.index()
    c = {'kind': {}, 'culture': {}, 'skeleton': {}}
    for e in idx['parts'].values():
        for k in c:
            c[k][e[k] or '(none)'] = c[k].get(e[k] or '(none)', 0) + 1
    worn = sum(1 for e in idx['parts'].values() if e['units'])
    return {'parts': len(idx['parts']), 'worn_by_units': worn, 'definitions': idx.get('definitions', 0), **c}


# ---------------------------------------------------------------- the build

def may_fill(u, slot_name, choice):
    """A whole model of your own empties the copied unit's body slots; a library part may go in them again (a CA
    helmet over your model). Body stays yours, and the other modes keep unit_look's rule."""
    art = u.get('art') or {}
    return bool(choice.get('library')) and (art.get('mode') or 'whole') == 'whole' and \
        GROUPS.get((slot_name or '').lower()) not in ('body', None)


def _element(e):
    """CA's VARIANT_MESH for the part (as CA wrote it), or a bare one with the kind's audio meta."""
    if e.get('example') and e['example'].get('xml'):
        return ET.fromstring(e['example']['xml'])
    vm = ET.Element('VARIANT_MESH', {'model': e['path']})
    if e['kind'] in KIND_META:
        ET.SubElement(vm, 'META_DATA').text = KIND_META[e['kind']]
    return vm


def fill_slot(lib, root, slots, name, choice, anim, key, warns):
    """Put the chosen library parts in slot `name` of the definition `root` (slots: {lower name: SLOT}). Returns
    the build note. Raises Problem for a part that cannot hang there."""
    paths = [p for p in (choice.get('library') or []) if p]
    if not paths:
        raise uc.Problem(f"{key}: no CA part picked for the {name} slot (pick one, or reset the slot)")
    if len(paths) > MAX_ALTERNATIVES:
        raise uc.Problem(f"{key}: {len(paths)} parts in the {name} slot; CA's slots hold at most {MAX_ALTERNATIVES}")
    target = slots.get(name.lower())
    attach = target.get('attach_point') if target is not None else ''
    entries = [lib.part(p) for p in paths]
    for e in entries:
        f = fit(e, name, attach or '', anim, lib.index().get('styles'))
        if f is None:
            where = ', '.join(ATTACH_LABEL.get(a, a) for a in part_attach(e)) if e['held'] else e['kind']
            raise uc.Problem(f"{key}: CA's {e['name']} does not go in the {name} slot (CA uses it for: {where})")
        if f == 'other style':
            warns.append(f"{key}: {e['name']} ({name}): no CA unit that fights with {anim} holds a {e['kind']} there "
                         f"(CA's units that hold it: {', '.join(e['anims'][:2]) or 'none'}); the grip may look off in "
                         "attacks; check the Preview")
        elif f == 'unused':
            warns.append(f"{key}: {e['name']} ({name}) is in the game's files but no CA definition uses it; "
                         "its sounds are guessed from its kind")
    if target is None:
        a = slot_attach(name) if entries[0]['held'] else ''
        target = ET.SubElement(root, 'SLOT', {'name': name, **({'attach_point': a} if a else {})})
        slots[name.lower()] = target
    for x in list(target):
        target.remove(x)
    target.text = None
    for e in entries:
        target.append(_element(e))
    return f"{target.get('name')}: {len(entries)} CA part(s) from the library ({', '.join(e['name'] for e in entries[:3])}" \
           f"{'…' if len(entries) > 3 else ''})"


# ---------------------------------------------------------------- Copy for Blender

def _textures(files, model):
    """(geometry path, {kind: {part index: texture path}}) of a part, CA's older models' inner textures included."""
    import rmv2
    import unit_card_render as ucr
    geo, found = ucr._wsmodel(files, model)
    if files.exists(geo):
        try:
            lod0 = rmv2.read(files.read(geo)).lods[0].parts
        except ValueError:
            lod0 = []
        for i, part in enumerate(lod0):
            for slot_no, path in getattr(part.material, 'textures', []) or []:
                path = norm(path.split(b'\0', 1)[0].decode('latin-1') if isinstance(path, bytes) else str(path))
                for kind, (_, no) in ucr.KINDS.items():
                    if slot_no == no and i not in found[kind] and files.exists(path):
                        found[kind][i] = path
    return geo, found


def folder_name(path):
    return re.sub(r'[^a-z0-9_]+', '_', norm(path).rsplit('/', 1)[-1].rsplit('.', 1)[0])[:80]


def copy_for_blender(files, lib, paths, parts_dir, thumbs=None):
    """Each part's model and textures into parts_dir/<name>/ with a parts.json (one model) the add-on's Import CA
    Part reads; its picture too when one was rendered. Returns ([folders], notes)."""
    import unit_card_render as ucr
    names = {'textures': 'diffuse', 'masks': 'mask', 'specs': 'specular', 'glosses': 'gloss', 'normals': 'normal'}
    done, notes = [], []
    for p in paths:
        e = lib.part(p)
        geo, found = _textures(files, e['path'])
        if not files.exists(geo):
            notes.append(f"{e['name']}: its model {geo} is not in the game's packs, left out")
            continue
        folder = os.path.join(parts_dir, folder_name(e['path']))
        os.makedirs(folder, exist_ok=True)
        written = {}

        def put(src):
            if src not in written:
                n = src.rsplit('/', 1)[-1]
                while n.lower() in {v.lower() for v in written.values()}:
                    n = '_' + n
                with open(os.path.join(folder, n), 'wb') as fh:
                    fh.write(files.read(src))
                written[src] = n
            return written[src]

        model = put(geo)
        n = max([len(found['textures'])] + [max(v) + 1 for v in found.values() if v])
        tex = [{names[k]: put(found[k][i]) for k in ucr.KINDS if i in found[k]} for i in range(n)]
        attach = (part_attach(e) or [None])[0] if e['held'] else None
        slot = (e['example'] or {}).get('slot') or next((s for s, a in SLOT_ATTACH.items() if a == attach), None) \
            or {'head': 'Helm', 'armour': 'Armor', 'legs': 'Boots', 'beard': 'Beard'}.get(
                next(iter(part_groups(e)), ''), e['kind'].title())
        thumb = None
        if thumbs is not None:
            t = thumbs.path(thumb_id(e['path']))
            if t:
                shutil.copyfile(t, os.path.join(folder, 'thumb.png'))
                thumb = 'thumb.png'
        manifest = {'part': {'name': e['name'], 'kind': e['kind'], 'culture': e['culture'], 'two_handed': e['two_handed'],
                             'held': e['held'], 'path': e['path'], 'skeleton': e['skeleton'],
                             'where': ATTACH_LABEL.get(attach, '') if attach else 'worn', 'units': e['units'][:8],
                             'thumb': thumb},
                    'skeleton': e['skeleton'],
                    'models': [{'file': model, 'slot': slot, 'attach': attach, 'textures': tex}],
                    'note': "Copied read-only from the game by the unit editor (CA's parts library, Copy for Blender). "
                            "Open with the Blender add-on's Import CA Part, or Import CA Model."}
        with open(os.path.join(folder, 'parts.json'), 'w', encoding='utf-8') as fh:
            json.dump(manifest, fh, indent=1)
        done.append(folder)
    return done, notes


# ---------------------------------------------------------------- pictures

def thumb_id(path):
    return hashlib.sha1(f'{norm(path)}|{THUMB_RENDERER}|{THUMB_SIZE}'.encode()).hexdigest()[:16]


def thumb_job(files, lib, paths):
    """(job dict, {job file: bytes}) for card_render_blender.py's "thumbs" kind: each part's LOD 0 and diffuse."""
    blobs, items, names = {}, [], {}
    for p in paths:
        e = lib.part(p)
        try:
            geo, found = _textures(files, e['path'])
            if not files.exists(geo):
                continue
            f = f'm{len(items)}.rigid_model_v2'
            blobs[f] = files.read(geo)
            tex = []
            for i in range(max([0] + [k + 1 for k in found['textures']])):
                t = found['textures'].get(i)
                if t:
                    if t not in names:      # parts sharing a texture (CA's spears) send it once
                        names[t] = f't{len(blobs)}.dds'
                        blobs[names[t]] = files.read(t)
                    tex.append(names[t])
                else:
                    tex.append(None)
            items.append({'id': thumb_id(e['path']), 'file': f, 'textures': tex, 'held': e['held'], 'kind': e['kind']})
        except Exception:     # a part the renderer cannot read gets no picture; the page shows its name
            continue
    return {'kind': 'thumbs', 'renderer': THUMB_RENDERER, 'size': THUMB_SIZE, 'items': items}, blobs


class Thumbs:
    """Pictures made in the background, one Blender at a time, kept in <dir>/<id>.png."""

    def __init__(self, out_dir, thumbs_dir, jobs_dir, find_blender=None):
        self.out_dir, self.dir, self.jobs = out_dir, thumbs_dir, jobs_dir
        self.find_blender = find_blender
        self.lock, self.q, self.worker = threading.Lock(), queue.Queue(), None
        self.waiting, self.failed, self.error = set(), set(), None

    def path(self, tid):
        if not re.fullmatch(r'[0-9a-f]{16}', tid or ''):
            return None
        p = os.path.join(self.dir, tid + '.png')
        return p if os.path.isfile(p) else None

    def image(self, tid):
        p = self.path(tid)
        if not p:
            raise uc.Problem('no such picture yet')
        with open(p, 'rb') as fh:
            return fh.read()

    def state(self, ids):
        with self.lock:
            return {i: 'ready' if self.path(i) else 'failed' if i in self.failed else
                    'working' if i in self.waiting else 'none' for i in ids}

    def request(self, files, lib, paths, batch=24):
        """Queue the parts that have no picture yet; returns {'state': {id: ...}, 'error': why none can be made}."""
        want = [p for p in paths if not self.path(thumb_id(p))]
        with self.lock:
            want = [p for p in want if thumb_id(p) not in self.waiting and thumb_id(p) not in self.failed]
            if want and self.error is None:
                try:
                    exe = (self.find_blender or _find_blender)(self.out_dir)
                except uc.Problem as exc:
                    self.error = str(exc).replace('unit card: ', 'pictures: ')
                    exe = None
                if exe:
                    for i in range(0, len(want), batch):
                        chunk = want[i:i + batch]
                        self.waiting |= {thumb_id(p) for p in chunk}
                        self.q.put((files, lib, chunk, exe))
                    if self.worker is None or not self.worker.is_alive():
                        self.worker = threading.Thread(target=self._work, daemon=True)
                        self.worker.start()
        return {'state': self.state([thumb_id(p) for p in paths]), 'error': self.error}

    def _work(self):
        while True:
            try:
                files, lib, chunk, exe = self.q.get(timeout=5)
            except queue.Empty:
                return
            ids = {thumb_id(p) for p in chunk}
            try:
                job, blobs = thumb_job(files, lib, chunk)
                render_thumbs(job, blobs, exe, self.dir, self.jobs)
            except Exception:
                pass
            with self.lock:
                self.waiting -= ids
                self.failed |= {i for i in ids if not self.path(i)}


def _find_blender(out_dir):
    import unit_card_render as ucr
    return ucr.find_blender(out_dir)


def render_thumbs(job, blobs, exe, thumbs_dir, jobs_dir, timeout=600, python=False):
    """Run Blender on one thumbs job; each picture goes to thumbs_dir/<id>.png. python: exe is a Python with the bpy
    module (the tests), not blender.exe."""
    import unit_card_render as ucr
    jd = os.path.join(jobs_dir, 'thumbs_' + hashlib.sha1(json.dumps(job, sort_keys=True).encode()).hexdigest()[:12])
    shutil.rmtree(jd, ignore_errors=True)
    os.makedirs(jd)
    for n, b in blobs.items():
        with open(os.path.join(jd, n), 'wb') as f:
            f.write(b)
    with open(os.path.join(jd, 'job.json'), 'w', encoding='utf-8') as f:
        json.dump(job, f, indent=1)
    os.makedirs(thumbs_dir, exist_ok=True)
    flags = 0x08000000 if sys.platform == 'win32' else 0   # no console window
    cmd = [exe, '-I', ucr.SCRIPT, '--', jd, thumbs_dir] if python else \
        [exe, '-b', '--factory-startup', '--python', ucr.SCRIPT, '--', jd, thumbs_dir]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=flags)
    except subprocess.TimeoutExpired:
        raise uc.Problem(f'pictures: Blender took over {timeout // 60} minutes and was stopped')
    finally:
        shutil.rmtree(jd, ignore_errors=True)
    err = os.path.join(thumbs_dir, 'error.txt')
    if p.returncode != 0:
        why = open(err, encoding='utf-8').read().strip().splitlines()[-1] if os.path.isfile(err) else \
            ((p.stderr or b'').decode('utf-8', 'replace').strip().splitlines() or ['no output'])[-1]
        if os.path.isfile(err):
            os.remove(err)
        raise uc.Problem(f'pictures: Blender stopped: {why}')
    return [i['id'] for i in job['items'] if os.path.isfile(os.path.join(thumbs_dir, i['id'] + '.png'))]
