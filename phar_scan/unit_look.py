"""A new unit's look, mixed from the game's own parts: each slot of its variant mesh definition (Body, Helm, Armor,
Boots, shield, weapons...) can take the parts another game unit has in that slot, or be left empty.

Added by a separate AI (Claude), not the original author of phar_scan. 7 Dec 2026.

What the game does (surveyed on all 410 Pharaoh soldier units): a unit_variants row names a variants row, whose
variant_filename names variantmeshes/variantmeshdefinitions/<file>.variantmeshdefinition. That is a list of SLOTs, each
holding 0-6 VARIANT_MESH alternatives; the game picks one per soldier, so a unit is not made of clones. Weapons and
shields hang on be_prop bones (attach_point) and are held and swung by the unit's animation set (land_units.man_animation),
so they are only taken from units with the same set. Faction colours come from each part's mask, so nothing is set.

The build copies each chosen VARIANT_MESH element exactly as CA wrote it (face-paint decals, cloth simulation, sound tags
stay) into a definition of the unit's own, under its key, with its own variants row. The pack only points at CA's models.

Far away (past 500 m) the game draws the variants row's low_poly_filename, one of 14 generic stand-ins CA shares among
its 410 soldier units (then a flat billboard). 'auto' picks the stand-in of the units the parts come from, weighted by
how much each part shapes the silhouette; 'none' leaves it empty, so each part's own far LOD is drawn instead (as CA
does for 15 units; about 2,000 triangles a soldier instead of about 300); or one of the 14 by name.
"""
import collections
import copy
import re
import xml.etree.ElementTree as ET

import unit_creator as uc
from assets import norm

HUMAN = ('humanoid01', 'humanoid01s')
WEIGHTS = {'shield': 3, 'weapon_2': 3, 'weapon_1': 2, 'armor': 2, 'helm': 1, 'body': 1, 'boots': 1}   # silhouette share
ORDER = ['body', 'helm', 'armor', 'boots', 'bracelet', 'amulet', 'beard', 'beards', 'quiver', 'shield',
         'weapon_1', 'weapon_2', 'weapon_3', 'weapon_4', 'weapon_5']


def _xml(data):
    txt = data.decode('utf-8-sig', 'replace') if isinstance(data, (bytes, bytearray)) else data
    return ET.fromstring(txt.strip())


def label(model):
    """A readable name for a part from its file name."""
    stem = norm(model).rsplit('/', 1)[-1].rsplit('.', 1)[0]
    stem = re.sub(r'^(phar|troy)_', '', stem)
    return stem.replace('_', ' ')


def standin_label(path):
    stem = (path or '').replace('\\', '/').rsplit('/', 1)[-1]
    return re.sub(r'^(phar|troy)_imposter_', '', stem).replace('_', ' ') or 'none'


def is_held(slot_name, attach):
    n = slot_name.lower()
    return bool(attach) or n.startswith('weapon') or n == 'shield'


class Catalogue:
    """The game's foot soldiers on the human skeletons, with their definitions' slots."""
    def __init__(self, files, gdb, tr):
        self.files, self.gdb, self.tr = files, gdb, tr
        self._units = None

    def units(self):
        if self._units is not None:
            return self._units
        g = self.gdb
        land = {r['key']: r for r in g.table('land_units')['rows']}
        skel = {r['key']: r.get('skeleton') for r in g.table('battle_animations_table')['rows']}
        uv = {}
        for r in g.table('unit_variants')['rows']:
            uv.setdefault(r.get('unit'), r)
        variants = {r['variant_name']: r for r in g.table('variants')['rows']}
        out = {}
        for m in g.table('main_units')['rows']:
            if m.get('caste') in ('lord', 'hero'):
                continue
            lu = land.get(m['land_unit'])
            if not lu or lu.get('mount') or lu.get('engine') or lu.get('articulated_record'):
                continue
            anim = lu.get('man_animation') or ''
            if skel.get(anim) not in HUMAN:
                continue
            r = uv.get(m['land_unit']) or uv.get(m['unit'])
            v = variants.get((r or {}).get('variant'))
            if not v:
                continue
            vmd = norm(f"variantmeshes/variantmeshdefinitions/{v['variant_filename']}.variantmeshdefinition")
            if not self.files.exists(vmd):
                continue
            try:
                root = _xml(self.files.read(vmd))
            except (ET.ParseError, Exception):
                continue
            slots = {}
            for s in root.findall('SLOT'):
                ms = [x.get('model') or '' for x in s.findall('VARIANT_MESH')]
                slots[s.get('name', '').lower()] = {'name': s.get('name', ''), 'attach': s.get('attach_point') or '',
                                                    'parts': [label(x) for x in ms]}
            out[m['unit']] = {'key': m['unit'], 'name': self.tr('land_units_onscreen_name_' + m['land_unit'], m['unit']),
                              'prefix': m['unit'].split('_')[0], 'anim': anim, 'vmd': vmd,
                              'card': ((r or {}).get('unit_card') or '').lower(),
                              'standin': v.get('low_poly_filename') or '', 'slots': slots}
        self._units = out
        return out

    def standins(self):
        c = collections.Counter(u['standin'] for u in self.units().values() if u['standin'])
        return [{'path': p, 'label': standin_label(p), 'units': n} for p, n in c.most_common()]

    def summary(self):
        """For the page: every unit with its slots' part counts, and the stand-ins."""
        return {'units': [{'key': u['key'], 'name': u['name'], 'prefix': u['prefix'], 'anim': u['anim'], 'card': u['card'],
                           'slots': {k: len(s['parts']) for k, s in u['slots'].items()}}
                          for u in sorted(self.units().values(), key=lambda x: x['name'].lower())],
                'standins': self.standins()}

    def unit(self, key):
        u = self.units().get(key)
        if not u:
            raise uc.Problem(f'look: {key} is not one of the game\'s foot soldiers on the human skeleton')
        return u


def locked_slots(u, root):
    """Slots the unit's own model fills (unit_art.make_definition), so they cannot take game parts."""
    art = u.get('art') or {}
    if not art:
        return set()
    if (art.get('mode') or 'whole') == 'armour':
        return {'armor'}
    if art.get('mode') == 'parts':   # only the slots the parts fill (the rest can take the game's parts)
        import unit_art as ua
        return ua.parts_slots(art.get('folder'))
    return {s.get('name', '').lower() for s in root.findall('SLOT')
            if not s.get('attach_point') and s.get('name', '').lower() != 'quiver'} | {'body'}


def suggest_standin(cat, base, chosen):
    """The stand-in of the units the parts come from, weighted by WEIGHTS; ties keep the copied unit's."""
    score = collections.Counter()
    for slot, w in WEIGHTS.items():
        c = chosen.get(slot)
        if c is None:
            score[base['standin']] += w
        elif c.get('from') and not c.get('empty'):
            score[cat.unit(c['from'])['standin']] += w
    if not score:
        return base['standin']
    best = max(score.values())
    return base['standin'] if score[base['standin']] == best else next(p for p, s in score.most_common() if s == best)


def armoury_library(files, cat):
    """CA's parts library for the build (separate AI, builder "armoury"): the editor sets cat.armoury to its own
    (cached) one; otherwise one is made over the build's files."""
    lib = getattr(cat, 'armoury', None)
    if lib is None:
        import armoury
        lib = cat.armoury = armoury.Library(files, cat)
    return lib


def changes(u):
    look = u.get('look') or {}
    return bool(look.get('slots')) or (look.get('standin') not in (None, '', 'auto'))


def build(gdb, files, cat, u, rows, art_files, log):
    """Apply the unit's look. Returns {pack path: bytes} (its own definition) and changes `rows`."""
    import unit_art as ua
    look = u.get('look') or {}
    chosen = {k.lower(): v for k, v in (look.get('slots') or {}).items()}
    standin = look.get('standin') or 'auto'
    if not changes(u):
        return {}
    key = u['key']
    base = cat.unit(u['clone_from'])
    own = f'variantmeshes/variantmeshdefinitions/{key}.variantmeshdefinition'
    mine = [r for r in rows.get('unit_variants', []) if r.get('unit') == key]
    if not mine:
        raise uc.Problem(f'{key}: no unit_variants row to give the new look to')
    if own in art_files:                      # the unit's own model made the definition: mix into that
        root = _xml(art_files[own])
        v = next((r for r in rows.get('variants', []) if r.get('variant_name') == key), None)
    else:
        if files.exists(own):
            raise uc.Problem(f'look: the game already has {own}; give the unit another key')
        if key in gdb.keys_of('variants', 'variant_name'):
            raise uc.Problem(f'look: the game already has a variant called {key}; give the unit another key')
        src_row, src_vmd = ua.source_variant(gdb, u['clone_from'])
        root = _xml(files.read(src_vmd))
        v = dict(src_row)
        v['variant_name'] = v['variant_filename'] = key
        rows.setdefault('variants', []).append(v)
        for r in mine:
            r['variant'] = key
    slots = {s.get('name', '').lower(): s for s in root.findall('SLOT')}
    locked = locked_slots(u, root)
    notes = []
    for name, c in sorted(chosen.items(), key=lambda kv: ORDER.index(kv[0]) if kv[0] in ORDER else 99):
        if c.get('library') is not None:   # CA's parts library (separate AI, builder "armoury", armoury.py)
            import armoury
            if name in locked and not armoury.may_fill(u, name, c):
                raise uc.Problem(f"{key}: the {name} slot holds your own model, so it cannot take the game's parts")
            notes.append(armoury.fill_slot(armoury_library(files, cat), root, slots, name, c, base['anim'], key,
                                           log.setdefault('look_warnings', [])))
            continue
        if name in locked:
            raise uc.Problem(f"{key}: the {name} slot holds your own model, so it cannot take the game's parts")
        target = slots.get(name)
        if c.get('empty'):
            if target is not None:
                for x in list(target):
                    target.remove(x)
                target.text = None
                notes.append(f'{target.get("name")}: empty')
            continue
        src = cat.unit(c.get('from') or '')
        held = is_held(name, (src['slots'].get(name) or {}).get('attach'))
        if held and src['anim'] != base['anim']:
            raise uc.Problem(f"{key}: {src['name']} fights with other animations ({src['anim']}), so its {name} "
                             f"would not fit this unit's grip ({base['anim']})")
        src_slot = next((s for s in _xml(files.read(src['vmd'])).findall('SLOT') if s.get('name', '').lower() == name), None)
        if src_slot is None:
            raise uc.Problem(f"{key}: {src['name']} has no {name} slot")
        meshes = src_slot.findall('VARIANT_MESH')
        keep = c.get('keep')
        if keep is not None:
            meshes = [m for i, m in enumerate(meshes) if i in set(keep)]
        if not meshes:
            raise uc.Problem(f"{key}: no parts left in the {name} slot (tick at least one, or leave it empty)")
        if target is None:
            target = ET.SubElement(root, 'SLOT', dict(src_slot.attrib))
            slots[name] = target
        for x in list(target):
            target.remove(x)
        target.text = None
        for m in meshes:
            target.append(copy.deepcopy(m))
        notes.append(f'{target.get("name")}: {len(meshes)} part(s) like {src["name"]}')
    if u.get('art') and (u['art'].get('mode') or 'whole') != 'armour':
        notes.append('far-away stand-in: as your own model sets it')
    elif v is not None:
        if standin == 'none':
            v['low_poly_filename'] = ''
            notes.append('no far-away stand-in: each part draws its own far LOD')
        else:
            if standin == 'auto':
                path = suggest_standin(cat, base, chosen)
            else:
                path = next((s['path'] for s in cat.standins() if s['path'] == standin), None)
                if path is None:
                    raise uc.Problem(f"{key}: the game has no far-away stand-in {standin}")
            v['low_poly_filename'] = path
            notes.append(f"far-away stand-in: {standin_label(path)}{' (picked from the parts)' if standin == 'auto' else ''}")
    ET.indent(root, '\t')
    log.setdefault('notes', []).append('Look: ' + '; '.join(notes))
    return {own: ('<?xml version="1.0" ?>' + ET.tostring(root, encoding='unicode') + '\n').encode('utf-8')}
