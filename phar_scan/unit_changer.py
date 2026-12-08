"""Change a game unit in place: its stats, costs, traits, abilities, card lines, factions, recruitment, name and
description.

Spec (an entry of a mod spec's "units" list):
  {"kind": "change", "unit": "<main_units key>", "name": "...", "description": "...", "set": {...}, "costs": {...},
   "attributes": [...], "abilities": [...], "bullet_points": [...], "custom_battle_factions": [...], "recruit": [...]}
Everything but "unit" is optional and works as for a new unit.

The unit's own records (main_units, land_units, ...) are replaced through override rows, which load ahead of the
base game's. Records many units share (armour, weapons, costs) get a copy of their own, as for new units. Adding a
row to a list (an ability, a faction, a building) is a new row; taking one away is only possible by shipping the
whole table without it, which clashes with any other mod that changes that table, so the check warns about it.
"""
import collections
import unit_creator as uc

# list tables: table -> (field naming the unit, fields that tell its rows apart, the unit field holds the land unit?)
LISTS = {
    'land_units_to_unit_abilites_junctions': ('land_unit', ('ability',), True),
    'ui_unit_bullet_point_unit_overrides': ('unit_key', ('bullet_point',), False),
    'units_custom_battle_permissions': ('unit', ('faction',), False),
    'building_units_allowed': ('unit', ('building', 'faction'), False),
    'units_to_groupings_military_permissions': ('unit', ('military_group',), False),
    'unit_ui_details': ('unit', (), False),
}
OWN = ('battle_entities', 'unit_armour_types', 'unit_shield_types', 'melee_weapons', 'missile_weapons', 'projectiles',
       'missile_weapons_to_projectiles', 'resource_costs', 'resource_cost_pooled_resource_junctions',
       'unit_attributes_groups', 'unit_attributes_to_groups_junctions', 'unit_description_short_texts')


def _keys(defs, t):
    return uc.table_keys(defs, t)[0]


def _rows_of(gdb, t, field, value):
    return [r for r in gdb.table(t)['rows'] if r.get(field) == value] if gdb.by_table.get(t) else []


def change_unit(gdb, defs, spec, rix, log):
    """Returns new rows, override rows, removals {table: [key tuples]}, new loc, override loc."""
    unit = spec.get('unit')
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    if unit not in mu:
        raise uc.Problem(f"'{unit}' is not a unit in the game")
    m0 = mu[unit]
    if m0['caste'] == 'hero':
        raise uc.Problem(f"'{unit}' is a hero unit (a Troy leftover); Pharaoh doesn't use it")
    lu = {r['key']: r for r in gdb.table('land_units')['rows']}
    l0 = lu[m0['land_unit']]
    land = l0['key']
    out = collections.defaultdict(list)
    out['main_units'].append(dict(m0))
    out['land_units'].append(dict(l0))
    out['ui_unit_bullet_point_unit_overrides'] = [dict(r) for r in _rows_of(gdb, 'ui_unit_bullet_point_unit_overrides', 'unit_key', unit)]
    bullets0 = list(out['ui_unit_bullet_point_unit_overrides'])
    uc.apply_edits(gdb, defs, spec, unit, out, log)
    if 'bullet_points' not in spec and out['ui_unit_bullet_point_unit_overrides'] == bullets0:
        del out['ui_unit_bullet_point_unit_overrides']
    uc.apply_costs(gdb, defs, spec, unit, out, log)
    text = uc.apply_text(gdb, spec, unit, out, log, changing=True)
    if 'custom_battle_factions' in spec:
        fa = gdb.keys_of('factions', 'key')
        have = {r['faction']: r for r in _rows_of(gdb, 'units_custom_battle_permissions', 'unit', unit)}
        tmpl = next(iter(have.values()), None)
        rows = []
        for f in spec['custom_battle_factions']:
            if f not in fa:
                raise uc.Problem(f"custom battle faction '{f}' does not exist")
            r = dict(have.get(f) or tmpl or uc._template(gdb, defs, 'units_custom_battle_permissions',
                                                          {'siege_unit_attacker': True, 'siege_unit_defender': True}))
            r.update({'unit': unit, 'faction': f, 'general_unit': m0['caste'] == 'lord'})
            rows.append(r)
        out['units_custom_battle_permissions'] = rows
    if 'recruit' in spec:
        if m0['caste'] == 'lord':
            raise uc.Problem('Generals reach the campaign through characters, not buildings.')
        out['unit_ui_details'] = [dict(r) for r in _rows_of(gdb, 'unit_ui_details', 'unit', unit)]
        import recruit_creator as rcr
        rcr.apply_recruit(rix(), gdb, defs, spec, unit, out, log)
        if not out['unit_ui_details']:
            del out['unit_ui_details']
    new, over, removals = collections.defaultdict(list), collections.defaultdict(list), {}
    for t in ('main_units', 'land_units'):
        base = m0 if t == 'main_units' else l0
        if out[t][0] != base:
            over[t].append(out[t][0])
    for t in OWN:
        if out.get(t):
            new[t] += out[t]
    for t, (uf, nat, is_land) in LISTS.items():
        if t not in out:
            continue
        val = land if is_land else unit
        old = _rows_of(gdb, t, uf, val)
        nk = lambda r: tuple(r.get(f) for f in nat)
        oldm = {nk(r): r for r in old}
        pk = _keys(defs, t)
        seen = set()
        for d in out[t]:
            d = dict(d); d[uf] = val
            k = nk(d)
            seen.add(k)
            v = oldm.get(k)
            if v is None:
                new[t].append(d)
                continue
            for f in pk:          # the same record: keep its key (a surrogate id) so it overrides
                if f not in nat and f != uf:
                    d[f] = v[f]
            if d != v:
                over[t].append(d)
        if t == 'units_to_groupings_military_permissions':
            continue          # extra military groups are harmless; the buildings decide recruitment
        gone = [tuple(r[f] for f in pk) for k, r in oldm.items() if k not in seen]
        if gone:
            removals[t] = gone
    nm = (spec.get('name') or '').strip()
    loc_over = [(f'land_units_onscreen_name_{land}', nm, False)] if nm else []
    loc_new = []
    for e in text:
        if e[0] == '__override__':
            loc_over.append((e[1], e[2], False))
        else:
            loc_new.append(e)
    words = {'main_units': 'stats', 'land_units': 'stats', 'land_units_to_unit_abilites_junctions': 'abilities',
             'ui_unit_bullet_point_unit_overrides': 'card lines', 'units_custom_battle_permissions': 'custom battle factions',
             'building_units_allowed': 'campaign buildings', 'units_to_groupings_military_permissions': 'military groups',
             'unit_ui_details': 'recruitment pool', 'resource_costs': 'campaign costs', 'unit_attributes_groups': 'traits'}
    changed = list(dict.fromkeys(words[t] for t in sorted(set(over) | set(new) | set(removals)) if t in words))
    changed += ['name'] if nm else []
    changed += ['description'] if text else []
    log.setdefault('factions', []).append('changes: ' + (', '.join(changed) or 'nothing yet'))
    for t in sorted(removals):
        log['factions'].append(f"takes {len(removals[t])} row{'s' if len(removals[t]) > 1 else ''} out of {t}")
    return new, over, removals, loc_new, loc_over
