"""New local (native) areas, copied from one of the game's areas such as the Western Desert.

An area is every building record named after it: its local recruitment chains (type a for major towns, type b for
minor ones), garrison chains, town centres (major, landmark and one per resource of minor towns), external slot
buildings (forts, outposts), the garrison unit groups, and the slot templates that let a region build them. A copy
gets all of these under the new area's key, with the same effects, upgrades, settlement models and availability,
so whoever could build the old area's buildings can build the new one's.

Spec (inside a mod spec's "areas" list):
  {"clone_from": "western_desert", "key": "midian", "name": "Midian",
   "units": {"<local unit of the old area>": "<unit that takes its place, or '' to drop it>"}}

Regions use an area through their slot templates. A region switched to the new area (campaign spec "areas":
{"<region>": "<area key>"}, or "area" on a new region) gets the copied templates and buildings in the campaign start.
"""
import collections, re
import unit_creator as uc

IDENT = {   # tables whose records are copied under new keys: table -> key field
    'building_superchains': 'key', 'building_chains': 'key', 'building_levels': 'level_name',
    'building_instances': 'key', 'armed_citizenry_unit_groups': 'unit_group', 'slot_templates': 'key'}
JUNCTIONS = [
    'building_culture_variants', 'building_effects_junction', 'building_units_allowed',
    'building_level_campaign_group_armed_citizenry_junctions', 'armed_citizenry_units_to_unit_groups_junctions',
    'building_upgrades_junction', 'building_downgrade_junctions', 'building_level_to_agent_actions_junctions',
    'building_chain_availability_sets', 'slot_template_to_building_superchain_junctions',
    'campaign_building_chain_slot_unlocks', 'campaign_settlement_display_building_ids', 'building_set_to_building_junctions',
    'building_level_required_buildings', 'building_level_required_technology_junctions',
    'building_level_corvee_labour_exclusions', 'building_levels_campaign_bmd_layer_group_junctions',
    'effect_bonus_value_building_chain_junctions', 'cai_construction_system_building_values',
    'cai_construction_system_superchain_hints', 'cai_construction_system_synergies',
    'cai_construction_system_unblocking_buildings']
UNIT_FIELDS = {'building_units_allowed': 'unit', 'armed_citizenry_units_to_unit_groups_junctions': 'unit'}
ONLY_OWN = {   # junction tables copied only for records of the new area itself (not for every row that mentions it)
    'slot_template_to_building_superchain_junctions': 'slot_template',
    'building_chain_availability_sets': 'building_chain'}
KEY_RE = re.compile(r'^[a-z][a-z0-9_]{2,30}$')


def _has(tok, s):
    return isinstance(s, str) and re.search(r'(^|_)' + re.escape(tok) + r'(_|$)', s) is not None


def _sub(tok, new, s):
    return re.sub(r'(^|_)' + re.escape(tok) + r'(?=_|$)', lambda m: m.group(1) + new, s)


def _defn(defs, t):
    return max(defs[t + '_tables'], key=lambda v: v['version'])


def _rows(gdb, t):
    return gdb.table(t)['rows'] if gdb.by_table.get(t) else []


class AreaSource:
    """What a game area is made of (cached per area token)."""

    def __init__(self, gdb, tok):
        self.tok = tok
        self.keys = {t: [r[f] for r in _rows(gdb, t) if _has(tok, r[f])] for t, f in IDENT.items() if t != 'slot_templates'}
        supers = set(self.keys['building_superchains'])
        tmpl = {r['slot_template'] for r in _rows(gdb, 'slot_template_to_building_superchain_junctions')
                if r['building_superchain'] in supers}
        tmpl |= {r['key'] for r in _rows(gdb, 'slot_templates') if _has(tok, r['key'])}
        self.keys['slot_templates'] = sorted(tmpl)
        self.chains = self.keys['building_chains']


def plan_keys(gdb, src, new):
    """old key -> new key for every record of the area (slot templates without the area's name get a suffix)."""
    m = {}
    for t, ks in src.keys.items():
        for k in ks:
            m[k] = _sub(src.tok, new, k) if _has(src.tok, k) else f'{k}_{new}'
    return m


def area_units(gdb, src, ix):
    """The old area's own units: where each is recruited and how many garrison places it fills."""
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    levels = set(src.keys['building_levels'])
    groups = set(src.keys['armed_citizenry_unit_groups'])
    out = collections.OrderedDict()
    for r in _rows(gdb, 'building_units_allowed'):
        if r['building'] in levels and (mu.get(r['unit']) or {}).get('caste') != 'lord':
            l = ix.levels[r['building']]
            e = out.setdefault(r['unit'], {'chains': collections.OrderedDict(), 'garrison': 0})
            c = e['chains'].setdefault(l['chain'], l['level'])
            e['chains'][l['chain']] = min(c, l['level'])
    for r in _rows(gdb, 'armed_citizenry_units_to_unit_groups_junctions'):
        if r['unit_group'] in groups and (mu.get(r['unit']) or {}).get('caste') != 'lord':
            out.setdefault(r['unit'], {'chains': collections.OrderedDict(), 'garrison': 0})['garrison'] += 1
    return out


def clone_area(gdb, defs, text, spec, existing_tokens, log, warn):
    """Rows and loc for one new area. Returns rows, loc, key map (old -> new)."""
    tok, new = spec.get('clone_from'), (spec.get('key') or '').strip()
    if tok not in existing_tokens:
        raise uc.Problem(f"local area '{tok}' is not one of the game's areas")
    if not KEY_RE.match(new):
        raise uc.Problem(f"area key '{new}': 3-31 lowercase letters, digits and underscores, starting with a letter")
    name = (spec.get('name') or '').strip()
    if not name:
        raise uc.Problem(f'{new}: give the area a name')
    src = AreaSource(gdb, tok)
    m = plan_keys(gdb, src, new)
    for t, f in IDENT.items():
        taken = gdb.keys_of(t, f) if gdb.by_table.get(t) else set()
        clash = [m[k] for k in src.keys[t] if m[k] in taken]
        if clash:
            raise uc.Problem(f"area key '{new}' is already used by the game's buildings ({clash[0]}); choose another")
    mu = gdb.keys_of('main_units', 'unit')
    swaps = {}
    for old, rep in (spec.get('units') or {}).items():
        if rep and rep not in mu and rep not in spec.get('_mod_units', ()):
            raise uc.Problem(f"{name}: '{rep}' is not a unit")
        swaps[old] = rep
    keys = {t: set(src.keys[t]) for t in IDENT}
    rows, loc, swapped = copy_records(gdb, defs, text, m, keys, swaps, warn, name, tok, new)
    n_ch = len(src.keys['building_chains'])
    log.setdefault('factions', []).append(
        f"copied from {spec.get('_from_name') or tok}: {n_ch} building chains, {len(src.keys['building_levels'])} levels, "
        f"{len(src.keys['slot_templates'])} slot templates, {len(src.keys['armed_citizenry_unit_groups'])} garrison groups")
    for old, rep in swaps.items():
        if swapped[old]:
            log['factions'].append(f"{old} {'dropped' if not rep else '-> ' + rep} ({swapped[old]} place{'s' if swapped[old] > 1 else ''})")
    return rows, loc, m


def switch_region(ST, S, region, region_id, m, campaign):
    """Give a region of the Assembly Kit's start tables (XmlTable objects) the new area's slots and buildings."""
    n = 0
    for r in ST.find(campaign=campaign, region=region):
        t = r['fields'].get('slot_template')
        if t in m:
            ST.set(r, 'slot_template', m[t]); n += 1
    for s in S.find(settlement_id='settlement:' + region, region=region_id):
        for f, v in list(s['fields'].items()):
            if (f == 'primary_building' or f == 'port_building' or re.match(r'(building|infrastructure)\d+$', f)) and v in m:
                S.set(s, f, m[v]); n += 1
    return n


def patch_start_tables(files, defs, region_maps, campaign):
    """Switch regions to new areas in the start tables BOB made (pack files: path -> bytes), for the game's start
    build. region_maps: region key -> old -> new key map. Returns the number of values changed."""
    import dbcodec
    if not region_maps:
        return 0
    dec = {}
    for p, data in files.items():
        for t in ('start_pos_region_slot_templates', 'start_pos_settlements', 'start_pos_regions'):
            if p.startswith(f'db/{t}_tables/'):
                dec[p] = (t, dbcodec.decode(data, defs, t))
    ids = {}
    for p, (t, o) in dec.items():
        if t == 'start_pos_regions':
            for r in o['rows']:
                if r.get('campaign') == campaign:
                    ids[str(r['id'])] = r['region']
    n = 0
    for p, (t, o) in dec.items():
        changed = 0
        for r in o['rows']:
            if t == 'start_pos_region_slot_templates':
                if r.get('campaign') != campaign or r.get('region') not in region_maps:
                    continue
                m = region_maps[r['region']]
                if r.get('slot_template') in m:
                    r['slot_template'] = m[r['slot_template']]; changed += 1
            elif t == 'start_pos_settlements':
                reg = ids.get(str(r.get('region')))
                if reg not in region_maps or r.get('settlement_id') != 'settlement:' + reg:
                    continue
                m = region_maps[reg]
                for f, v in list(r.items()):
                    if isinstance(v, str) and v in m:
                        r[f] = m[v]; changed += 1
        if changed:
            files[p] = dbcodec.encode(o)
            n += changed
    return n


def copy_records(gdb, defs, text, m, keys, swaps, warn, name, tok=None, new=None, only_keyed=None, junctions=None):
    """Copy records under new keys. m: old -> new key for every record copied; keys: {IDENT table: old keys to copy}.
    Rows of the junction tables that belong to the copied records come along, with fresh ids where needed; swaps
    replaces units in recruitment and garrison rows ('' drops them). tok/new: an area's name, for text keys named
    after it. Returns rows, loc, swap counts."""
    new = new or 'copy'
    rows = collections.defaultdict(list)

    def movable(t):
        """Fields of a table that may take a new key: its own key fields and links to the copied kinds of record."""
        d = _defn(defs, t)
        return {x['name'] for x in d['fields'] if x['is_key'] or ((x.get('is_reference') or [None])[0] in IDENT)}

    def subst(t, r, fields):
        return {k: (m.get(v, v) if isinstance(v, str) and k in fields else v) for k, v in r.items()}

    for t, f in IDENT.items():
        mine = keys.get(t) or set()
        if not mine:
            continue
        mv = movable(t)
        for r in _rows(gdb, t):
            if r[f] in mine:
                rows[t].append(subst(t, r, mv))
    swapped = collections.Counter()
    for t in (junctions or JUNCTIONS):
        if t + '_tables' not in defs or not gdb.by_table.get(t):
            continue
        d = _defn(defs, t)
        keyf = [x for x in d['fields'] if x['is_key']]
        only = ONLY_OWN.get(t)
        used = None
        mv = movable(t)
        for r in _rows(gdb, t):
            if only:
                if r.get(only) not in m:
                    continue
            else:
                # a row belongs to the area if one of its key fields is the area's; rows keyed by a bare id belong to
                # it through any link (a garrison group's members); other rows only use the area's records
                if not any(isinstance(r[x['name']], str) and r[x['name']] in m for x in keyf):
                    surrogate = len(keyf) == 1 and (keyf[0]['field_type'] in ('I32', 'I64') or str(r[keyf[0]['name']]).isdigit())
                    named = [x['name'] for x in keyf if tok and _has(tok, r[x['name']])]   # a text key named after the area
                    if not (surrogate or named) or not any(isinstance(v, str) and v in m for k, v in r.items() if k in mv):
                        continue
                    if surrogate and only_keyed:   # bare-id rows count only when their link is the copy's own
                        if not any(isinstance(r.get(k), str) and r.get(k) in m for k in only_keyed.get(t, ())):
                            continue
                    if named:
                        y = subst(t, r, mv)
                        for k in named:
                            y[k] = _sub(tok, new, y[k])
                        rows[t].append(y)
                        continue
            y = subst(t, r, mv)
            uf = UNIT_FIELDS.get(t)
            if uf and y.get(uf) in swaps:
                if not swaps[y[uf]]:
                    swapped[y[uf]] += 1
                    continue
                swapped[y[uf]] += 1
                y[uf] = swaps[y[uf]]
            if all(y[x['name']] == r[x['name']] for x in keyf):   # key untouched: give the copy a fresh id
                kf = next((x for x in keyf if x['field_type'] in ('I32', 'I64')
                           or (x['field_type'] == 'StringU8' and str(r[x['name']]).isdigit())), None)
                if kf is None:   # a text key: name the copy after the new area
                    sk = next((x for x in keyf if x['field_type'] in ('StringU8', 'OptionalStringU8') and y[x['name']]), None)
                    if sk is None:
                        warn.append(f'{name}: a {t} record could not be copied (no free key)')
                        continue
                    y[sk['name']] = f"{y[sk['name']]}_{new}"
                    rows[t].append(y)
                    continue
                used = used if used is not None else {str(v) for v in gdb.keys_of(t, kf['name'])}
                v = uc.fresh_int(f'{t}:{new}:{len(rows[t])}', used) if kf['field_type'] != 'StringU8' else \
                    str(uc.fresh_int(f'{t}:{new}:{len(rows[t])}', {int(x) for x in used if x.isdigit()}))
                used.add(str(v))
                y[kf['name']] = v
            rows[t].append(y)
    # unit rows a swap leaves twice in one level or group
    for t, k1 in (('building_units_allowed', 'building'), ('armed_citizenry_units_to_unit_groups_junctions', None)):
        if k1:
            seen, keep = set(), []
            for y in rows.get(t, []):
                k = (y[k1], y['unit'], y['faction'])
                if k not in seen:
                    seen.add(k); keep.append(y)
            rows[t] = keep
    loc = []
    for t in list(IDENT) + list(junctions or JUNCTIONS):
        if t + '_tables' not in defs or not rows.get(t):
            continue
        d = _defn(defs, t)
        lf, order = d.get('localised_fields') or [], d.get('localised_key_order') or []
        if not lf:
            continue
        names = [x['name'] for x in d['fields']]
        inv = {v: k for k, v in m.items()}
        for y in rows[t]:
            newk = ''.join(str(y[names[i]] or '') for i in order)
            oldk = ''.join(str(inv.get(y[names[i]], y[names[i]]) or '') for i in order)
            for f in lf:
                v = text.get(f"{t}_{f['name']}_{oldk}")
                if v is not None:
                    loc.append((f"{t}_{f['name']}_{newk}", v, False))
    return rows, loc, swapped
