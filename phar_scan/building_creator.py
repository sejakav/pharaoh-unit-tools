"""Buildings: new building chains copied from a game chain, and changes to game buildings.

A building chain is a row of levels (building_levels); each level has names per culture (building_culture_variants),
a build time, a build cost (resource_costs and its pooled resources: wood, stone, gold, bronze, food), effects
(building_effects_junction) and the units it recruits (building_units_allowed). Chains that are versions of one
building for different factions share a superchain, which is what a settlement's slots allow; which version a faction
sees comes from its building availability set (building_chain_availability_sets).

A new chain keeps the old one's superchain, so it goes in the same slots, and is offered to the factions chosen
(their availability sets). Spec (mod spec "buildings" list):
  {"kind": "new", "clone_from": "<chain>", "key": "<new chain key>",
   "factions": ["<faction>", ...], "replace": true,           # replace: those factions no longer get the old chain
   "levels": [{"name": "...", "time": 3, "cost": {"troy_wood_buildings": 100}, "effects": [{"effect", "scope", "value"}],
               "units": ["<unit>", ...]}, ...]}                # one entry per level (ruins aside); leave fields out to keep
  {"kind": "change", "chain": "<chain>", "factions": [...], "levels": [...]}   # a game chain itself
"""
import collections, re
import unit_creator as uc
import area_creator as ac

COST_FACTORS = ('troy_wood_buildings', 'troy_stones_buildings', 'troy_gold_buildings', 'troy_bronze_buildings', 'troy_food_buildings')
JUNCS = [t for t in ac.JUNCTIONS]
EFFECT_VALUE_FIELDS = ('value', 'value_damaged', 'value_ruined', 'value_low_influence', 'value_medium_influence')


def levels_of(gdb, chain):
    lv = [r for r in gdb.table('building_levels')['rows'] if r['chain'] == chain]
    lv.sort(key=lambda r: (r['level'], r['level_name']))
    return lv


def is_ruin(l):
    return l['level_name'].endswith('_ruin')


def level_costs(gdb, cid):
    return {r['pooled_resource_factor']: -r['amount'] for r in gdb.table('resource_cost_pooled_resource_junctions')['rows']
            if cid and r['resource_cost'] == cid}


def building_sources(gdb):
    """Scope sources the game's building effects use (region, building, faction...)."""
    sc = {r['key']: r['source'] for r in gdb.table('campaign_effect_scopes')['rows']}
    return {sc.get(r['effect_scope']) for r in gdb.table('building_effects_junction')['rows']} - {None}


def chain_info(gdb, chain, ix):
    """A chain's levels as the editor shows them."""
    be = collections.defaultdict(list)
    for r in gdb.table('building_effects_junction')['rows']:
        be[r['building']].append(r)
    out = []
    for l in levels_of(gdb, chain):
        if is_ruin(l):
            continue
        k = l['level_name']
        out.append({'key': k, 'level': l['level'], 'name': ix.level_name(k), 'time': l['create_time'],
                    'cost': level_costs(gdb, l.get('create_resource_cost')),
                    'effects': [{'effect': r['effect'], 'scope': r['effect_scope'], 'value': r['value']} for r in be.get(k, [])],
                    'units': [r['unit'] for r in ix.bua.get(k, []) if not r['faction']]})
    return out


def _check_effect(know, sources, e, label, warn=None):
    eff, scope = e.get('effect'), e.get('scope')
    if eff not in know.effects:
        raise uc.Problem(f"{label}: effect '{eff}' does not exist")
    sr = know.scope_rows.get(scope)
    if not sr:
        raise uc.Problem(f"{label}: scope '{scope}' does not exist")
    if sr['source'] not in sources:
        raise uc.Problem(f"{label}: scope '{scope}' doesn't start from a building's settlement")
    try:
        v = float(e.get('value'))
    except (TypeError, ValueError):
        raise uc.Problem(f"{label}: '{eff}' needs a number")
    if warn is not None:
        know.advise(eff, scope, v, warn, label)
    return v


def _effect_row(level, e, value, old):
    """A building effect row; the damaged/ruined/influence values keep the old row's proportions."""
    r = {'building': level, 'effect': e['effect'], 'effect_scope': e['scope'], 'value': value}
    if old and old.get('value'):
        f = value / old['value']
        for k in EFFECT_VALUE_FIELDS[1:]:
            r[k] = round((old.get(k) or 0) * f, 4)
    else:
        r.update({'value_damaged': value, 'value_ruined': 0.0, 'value_low_influence': value, 'value_medium_influence': value})
    return r


def _apply_levels(gdb, defs, spec, chain, levels, lrows, rows, over, removals, loc, loc_over, know, sources, mod_units,
                  label, changing, log, warn=None):
    """Per-level edits. levels: the game levels (no ruins), in order; lrows: level key -> the row to edit (a copy for
    a new chain, the game's for a change); rows/over: new and override rows."""
    mu = gdb.keys_of('main_units', 'unit')
    rc = {r['id']: r for r in gdb.table('resource_costs')['rows']}
    ids = gdb.keys_of('resource_costs', 'id')
    be = collections.defaultdict(list)
    for r in gdb.table('building_effects_junction')['rows']:
        be[r['building']].append(r)
    bua = collections.defaultdict(list)
    for r in gdb.table('building_units_allowed')['rows']:
        bua[r['building']].append(r)
    used_bua = gdb.keys_of('building_units_allowed', 'key')
    specs = spec.get('levels') or []
    if len(specs) > len(levels):
        raise uc.Problem(f'{label}: {len(specs)} levels given, the building has {len(levels)}')
    bcv = collections.defaultdict(list)
    for r in gdb.table('building_culture_variants')['rows']:
        bcv[r['building']].append(r)
    touched = set()
    for i, (gl, ls) in enumerate(zip(levels, specs)):
        if not ls:
            continue
        old_key = gl['level_name']
        key = lrows[old_key]['level_name']
        row = lrows[old_key]
        tag = f'{label}, level {i + 1}'
        if (ls.get('name') or '').strip():
            nm = ls['name'].strip()
            for v in bcv.get(old_key, []):
                lk = 'building_culture_variants_name_' + key + (v['culture'] or '') + (v['subculture'] or '') + (v['faction'] or '')
                (loc_over if changing else loc).append((lk, nm, False))
            touched.add('names')
        if ls.get('time') not in (None, ''):
            try:
                t = int(ls['time'])
            except (TypeError, ValueError):
                raise uc.Problem(f'{tag}: build time must be a whole number of turns')
            if not 0 < t <= 30:
                raise uc.Problem(f'{tag}: build time {t} turns? 1 to 30')
            row['create_time'] = t
            touched.add('build times')
        if ls.get('cost') is not None:
            amounts = {}
            for f, v in ls['cost'].items():
                if f not in COST_FACTORS:
                    raise uc.Problem(f"{tag}: '{f}' is not a building resource")
                try:
                    v = int(round(float(v)))
                except (TypeError, ValueError):
                    raise uc.Problem(f'{tag}: costs must be numbers')
                if v < 0:
                    raise uc.Problem(f"{tag}: a cost can't be below 0")
                if v:
                    amounts[f] = v
            cid = f'{key}_cost'
            while cid in ids:
                cid += '_x'
            src = rc.get(gl.get('create_resource_cost')) or {'treasury_cost': 0, 'expenditure_type': 'CONSTRUCTION_BUILDING', 'income_type': 'OTHER'}
            rows['resource_costs'].append(dict(src, id=cid))
            for f, v in sorted(amounts.items()):
                rows['resource_cost_pooled_resource_junctions'].append({'amount': -v, 'pooled_resource_factor': f, 'resource_cost': cid})
            row['create_resource_cost'] = cid
            touched.add('costs')
        if ls.get('effects') is not None:
            olds = {(r['effect'], r['effect_scope']): r for r in be.get(old_key, [])}
            olde = {r['effect']: r for r in be.get(old_key, [])}
            want = []
            seen = set()
            for e in ls['effects']:
                v = _check_effect(know, sources, e, tag, warn)
                if e['effect'] in seen:
                    raise uc.Problem(f"{tag}: effect '{e['effect']}' is there twice")
                seen.add(e['effect'])
                want.append(_effect_row(key, e, v, olds.get((e['effect'], e['scope'])) or olde.get(e['effect'])))
            if changing:
                have = {r['effect']: r for r in be.get(old_key, [])}
                for w in want:
                    h = have.get(w['effect'])
                    if h is None:
                        rows['building_effects_junction'].append(w)
                    elif any(h.get(k) != w.get(k) for k in ('effect_scope',) + EFFECT_VALUE_FIELDS):
                        over['building_effects_junction'].append(dict(h, **w))
                gone = [(old_key, k) for k in have if k not in seen]
                if gone:
                    removals.setdefault('building_effects_junction', []).extend(gone)
            else:
                rows['building_effects_junction'] = [r for r in rows['building_effects_junction'] if r['building'] != key] + want
            touched.add('effects')
        if ls.get('units') is not None:
            want = list(dict.fromkeys(ls['units']))
            for u in want:
                if u not in mu and u not in mod_units:
                    raise uc.Problem(f"{tag}: '{u}' is not a unit")
            tmpl = next((r for r in bua.get(old_key, []) if not r['faction']), None) or \
                {'XP': 0, 'conditions': 0, 'faction': '', 'enabled': False, 'required_influence': 'low_influence', 'campaign': ''}
            if changing:
                have = {r['unit']: r for r in bua.get(old_key, []) if not r['faction']}
                for u in want:
                    if u not in have:
                        rows['building_units_allowed'].append(dict(tmpl, building=key, unit=u, faction='', enabled=False,
                                                                   key=uc.fresh_int(f'bua:{key}:{u}', used_bua)))
                gone = [(have[u]['key'],) for u in have if u not in want]
                if gone:
                    removals.setdefault('building_units_allowed', []).extend(gone)
            else:
                keep = [r for r in rows['building_units_allowed'] if r['building'] != key or r['faction']]
                for u in want:
                    keep.append(dict(tmpl, building=key, unit=u, faction='', enabled=False,
                                     key=uc.fresh_int(f'bua:{key}:{u}', used_bua)))
                rows['building_units_allowed'] = keep
            touched.add('units')
    if touched:
        log.setdefault('factions', []).append('changed: ' + ', '.join(sorted(touched)))


def _groups_for_units(gdb, ix, units, builders, rows):
    """Military group permissions the builders need for the units (only the missing ones)."""
    have = {(r['unit'], r['military_group']) for r in gdb.table('units_to_groupings_military_permissions')['rows']}
    groups = {ix.factions[f]['military_group'] for f in builders if f in ix.factions}
    for u in sorted(units):
        for g in sorted(groups):
            if (u, g) not in have:
                have.add((u, g))
                rows['units_to_groupings_military_permissions'].append({'unit': u, 'military_group': g, 'can_be_used_by_fort_colonel': False})


def _sets_for(ix, factions, label):
    sets = set()
    for f in factions:
        if f not in ix.faction_sets:
            raise uc.Problem(f"{label}: '{f}' is not a faction in the Dynasties campaign")
        s = ix.faction_sets[f]
        if not s:
            raise uc.Problem(f"{label}: {f} has no building list in the Dynasties campaign")
        sets |= s
    return sets


def build(gdb, defs, text, spec, ix, know, mod_units, log, warn):
    """Rows, override rows, removals, loc, override loc for one building spec."""
    sources = building_sources(gdb)
    rows, over, removals = collections.defaultdict(list), collections.defaultdict(list), {}
    loc, loc_over = [], []
    chains = {r['key']: r for r in gdb.table('building_chains')['rows']}
    if spec.get('kind') == 'change':
        chain = spec.get('chain')
        if chain not in chains:
            raise uc.Problem(f"'{chain}' is not a building in the game")
        label = ix.chain_label(chain)
        levels = [l for l in levels_of(gdb, chain) if not is_ruin(l)]
        lrows = {l['level_name']: dict(l) for l in levels}
        _apply_levels(gdb, defs, spec, chain, levels, lrows, rows, over, removals, loc, loc_over, know, sources, mod_units,
                      label, True, log, warn)
        for l in levels:
            if lrows[l['level_name']] != l:
                over['building_levels'].append(lrows[l['level_name']])
        facs = spec.get('factions') or []
        if facs:
            have = ix.chain_sets.get(chain, set())
            for sid in sorted(_sets_for(ix, facs, label) - have):
                rows['building_chain_availability_sets'].append({'building_chain': chain, 'id': sid})
            log.setdefault('factions', []).append(f'also built by: {len(facs)} more faction(s)')
        builders = ix.builders(chain) | set(facs)
    else:
        src, new = spec.get('clone_from'), (spec.get('key') or '').strip()
        if src not in chains:
            raise uc.Problem(f"'{src}' is not a building in the game")
        if not uc.KEY_RE.match(new):
            raise uc.Problem(f"building key '{new}' must be 3-80 lowercase letters, digits and underscores")
        if new in chains:
            raise uc.Problem(f"building key '{new}' is already used in the game")
        label = (spec.get('name') or '').strip() or new
        all_levels = levels_of(gdb, src)
        levels = [l for l in all_levels if not is_ruin(l)]
        m = {src: new}
        for i, l in enumerate(levels):
            m[l['level_name']] = f'{new}_{i + 1}'
        for l in all_levels:
            if is_ruin(l):
                m[l['level_name']] = f'{new}_ruin'
        lvl_names = {l['level_name'] for l in all_levels}
        inst_users = collections.defaultdict(set)
        for r in gdb.table('building_levels')['rows']:
            if r['building_instance_key']:
                inst_users[r['building_instance_key']].add(r['level_name'])
        keys = {'building_chains': {src}, 'building_levels': set(lvl_names), 'building_instances': set()}
        for l in all_levels:
            ik = l['building_instance_key']
            if ik and inst_users[ik] <= lvl_names:   # an instance only this chain uses comes along
                m.setdefault(ik, new)
                keys['building_instances'].add(ik)
        groups = collections.defaultdict(set)
        for r in gdb.table('building_level_campaign_group_armed_citizenry_junctions')['rows']:
            groups[r['unit_group']].add(r['building_level'])
        keys['armed_citizenry_unit_groups'] = set()
        for g, users in groups.items():
            if users & lvl_names and users <= lvl_names:
                m[g] = f'{g}_{new}'
                keys['armed_citizenry_unit_groups'].add(g)
        for t, f in ac.IDENT.items():
            taken = gdb.keys_of(t, f) if gdb.by_table.get(t) else set()
            for k in keys.get(t, ()):
                if m[k] in taken:
                    raise uc.Problem(f"building key '{new}' would reuse {t} '{m[k]}'; choose another key")
        copied, cloc, _ = ac.copy_records(gdb, defs, text, m, keys, {}, warn, label, None, new)
        for t, rs in copied.items():
            rows[t] += rs
        loc += cloc
        lrows = {}
        for r in rows['building_levels']:
            old = next(k for k, v in m.items() if v == r['level_name'])
            lrows[old] = r
        _apply_levels(gdb, defs, spec, new, levels, lrows, rows, over, removals, loc, loc_over, know, sources, mod_units,
                      label, False, log, warn)
        # newer names replace copied ones
        seen = set()
        out_loc = []
        for e in reversed(loc):
            if e[0] not in seen:
                seen.add(e[0]); out_loc.append(e)
        loc = list(reversed(out_loc))
        facs = spec.get('factions') or []
        rows['building_chain_availability_sets'] = []
        if facs:
            sets = _sets_for(ix, facs, label)
            rows['building_chain_availability_sets'] = [{'building_chain': new, 'id': sid} for sid in sorted(sets)]
            extra = sorted({f for f, s in ix.faction_sets.items() if s & sets} - set(facs))
            if extra:
                warn.append(f"{label}: {len(extra)} more faction(s) share those factions' building lists and get it too "
                            f"({', '.join(ix.tr('factions_screen_name_' + f, f) for f in extra[:6])}{'…' if len(extra) > 6 else ''})")
            if spec.get('replace'):
                gone = [(src, sid) for sid in sorted(sets & ix.chain_sets.get(src, set()))]
                if gone:
                    removals['building_chain_availability_sets'] = gone
        else:
            warn.append(f'{label}: no faction can build it yet')
        builders = {f for f, s in ix.faction_sets.items() if s & {r['id'] for r in rows['building_chain_availability_sets']}}
        log.setdefault('factions', []).insert(0, f"copied from {ix.chain_label(src)}: {len(levels)} level(s); "
                                                 f"same slots; built by {len(builders)} faction(s)"
                                                 + (f' in place of {ix.chain_label(src)}' if spec.get('replace') and facs else ''))
    units = {r['unit'] for r in rows.get('building_units_allowed', [])}
    _groups_for_units(gdb, ix, units, builders, rows)
    return rows, over, removals, loc, loc_over
