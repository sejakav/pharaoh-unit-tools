"""New factions for custom battles, copied from a game faction.

Spec entry (inside a mod spec's "factions" list):
  {"clone_from": "phar_main_bay", "key": "<new key>", "name": "Shown name", "adjective": "Shown adjective",
   "flag": "ui\\flags\\phar_main_seti",                 # optional: any faction's flag folder
   "colours": {"army": [[r,g,b],[r,g,b],[r,g,b]],      # optional, each group: uniforms (unit colours)
               "banner": [[r,g,b],[r,g,b],[r,g,b]],    #   battle banners
               "ui": [[r,g,b],[r,g,b]]},               #   interface (primary, secondary)
   "group": "canaanites",                             # optional: where it sits in the faction list
   "roster": ["<unit>", ...]}                          # optional: units in its custom battle army (generals included)

Custom battles list the factions marked mp_available; a faction made here has no campaign start position,
so nothing campaign-only (start positions, campaign faction select, political parties) is copied.
"""
import collections, re
import unit_creator as uc

# faction-keyed tables a custom battle faction uses: (table, faction field)
COPY = [('faction_banners', 'key'), ('faction_uniform_colours', 'faction_name'), ('unit_variants_colours', 'faction'),
        ('unit_variants', 'faction'), ('units_custom_battle_permissions', 'faction'),
        ('battle_siege_vehicle_permissions', 'faction'), ('climbing_ladders_meshes_definitions', 'faction_key'),
        ('frontend_faction_groups_to_factions', 'faction_key')]
FLAG_FILES = ('mon_24.png', 'mon_32.png', 'mon_64.png', 'mon_128.png', 'mon_256.png')


def _rgb(c, what):
    try:
        r, g, b = (int(x) for x in c)
    except (TypeError, ValueError):
        raise uc.Problem(f"{what}: a colour is three whole numbers")
    if not all(0 <= x <= 255 for x in (r, g, b)):
        raise uc.Problem(f"{what}: colour values go from 0 to 255")
    return r, g, b


class FactionData:
    def __init__(self, gdb, files):
        self.gdb = gdb
        self.factions = {r['key']: r for r in gdb.table('factions')['rows']}
        self.cb = collections.defaultdict(list)          # faction -> permission rows
        self.cb_by_unit = collections.defaultdict(list)  # unit -> permission rows (any faction)
        for r in gdb.table('units_custom_battle_permissions')['rows']:
            self.cb[r['faction']].append(r)
            self.cb_by_unit[r['unit']].append(r)
        self.groups = gdb.keys_of('frontend_faction_groups', 'key')
        self.flags = {}
        folders = collections.defaultdict(set)
        for p in files.where:
            if p.startswith('ui/flags/') and p.count('/') == 3:
                folders[p.split('/')[2]].add(p.split('/')[3])
        for f, names in folders.items():
            if all(n in names for n in FLAG_FILES):
                self.flags['ui\\flags\\' + f] = f

    def sources(self, all_factions=False):
        """Factions that can be copied: their custom battle army has a general."""
        out = []
        for k, f in self.factions.items():
            gens = sum(1 for r in self.cb[k] if r['general_unit'])
            if gens and (all_factions or f['mp_available']):
                out.append(k)
        return out


def flag_key(path):
    return (path or '').replace('/', '\\').lower().rstrip('\\')


def clone_faction(gdb, fd, spec, mod_units, text, log, warn):
    """mod_units: {new unit key: clone_from} for units made in the same mod. text: game loc, for names."""
    src, new = spec.get('clone_from'), spec.get('key')
    if src not in fd.factions:
        raise uc.Problem(f"'{src}' is not a faction in the game")
    if not uc.KEY_RE.match(new or ''):
        raise uc.Problem(f"faction key '{new}' must be 3-80 lowercase letters, digits and underscores")
    if new in fd.factions:
        raise uc.Problem(f"faction key '{new}' is already used in the game")
    name = (spec.get('name') or '').strip()
    if not name:
        raise uc.Problem(f"{new}: give the faction a name")
    adj = (spec.get('adjective') or '').strip() or name
    if not any(r['general_unit'] for r in fd.cb[src]):
        raise uc.Problem(f"{src} has no general in custom battles, so a copy couldn't start a battle")
    out = collections.defaultdict(list)
    used_index = {r['index'] for r in fd.factions.values()}
    row = dict(fd.factions[src], key=new, screen_name=name, screen_adjective=adj, mp_available=True, is_rebel=False,
               is_quest_faction=False, index=uc.fresh_int(new, used_index),
               attack_desc=f'You are attacking {name}', defend_desc=f'You are defending against {name}')
    if spec.get('flag'):
        fl = flag_key(spec['flag'])
        if fl not in fd.flags:
            raise uc.Problem(f"{name}: flag folder {spec['flag']} is missing some of {', '.join(FLAG_FILES)}")
        row['flags_path'] = fl
    elif flag_key(row['flags_path']) not in fd.flags:
        warn.append(f"{name}: {src}'s flag folder is incomplete in the game files")
    for t, col in COPY:
        if not gdb.by_table.get(t):
            continue
        for r in gdb.table(t)['rows']:
            if r.get(col) == src:
                out[t].append(dict(r, **{col: new}))
    # fresh ids
    used = {r['key'] for r in gdb.table('unit_variants_colours')['rows']}
    for r in out['unit_variants_colours']:
        r['key'] = uc.fresh_int(f"{new}:{r['unit_variant']}:{r['soldier_type']}", used); used.add(r['key'])
    renamed = {}
    for r in out['unit_variants']:
        renamed[r['name']] = f"{r['name']}_{new}"
        r['name'] = renamed[r['name']]
    for r in out['unit_variants_colours']:
        r['unit_variant'] = renamed.get(r['unit_variant'], r['unit_variant'])
    vnames = gdb.keys_of('unit_variants', 'name')
    for r in out['unit_variants']:
        if r['name'] in vnames:
            raise uc.Problem(f"{name}: unit variant name {r['name']} is already used")
    # colours
    col = spec.get('colours') or {}
    if col.get('army'):
        p, s, t3 = (_rgb(c, f"{name} army colours") for c in col['army'])
        for r in out['faction_uniform_colours'] + out['unit_variants_colours']:
            for pre, c in (('primary_colour_', p), ('secondary_colour_', s), ('tertiary_colour_', t3)):
                r[pre + 'r'], r[pre + 'g'], r[pre + 'b'] = c
        row['uniform_colour_r'], row['uniform_colour_g'], row['uniform_colour_b'] = p
    if col.get('banner'):
        p, s, t3 = (_rgb(c, f"{name} banner colours") for c in col['banner'])
        for r in out['faction_banners']:
            for pre, c in (('primary_', p), ('secondary_', s), ('tertiary_', t3)):
                r[pre + 'red'], r[pre + 'green'], r[pre + 'blue'] = c
    if col.get('ui'):
        p, s = (_rgb(c, f"{name} interface colours") for c in col['ui'][:2])
        row['primary_colour_r'], row['primary_colour_g'], row['primary_colour_b'] = p
        row['secondary_colour_r'], row['secondary_colour_g'], row['secondary_colour_b'] = s
    out['factions'] = [row]
    if spec.get('group'):
        if spec['group'] not in fd.groups:
            raise uc.Problem(f"{name}: unknown faction group {spec['group']}")
        if out['frontend_faction_groups_to_factions']:
            out['frontend_faction_groups_to_factions'][0]['faction_group'] = spec['group']
        else:
            out['frontend_faction_groups_to_factions'] = [{'faction_group': spec['group'], 'faction_key': new,
                                                           'is_major_faction': False, 'sort_order': 999, 'is_secondary_faction': False}]
    # roster
    if spec.get('roster') is not None:
        rows, seen = [], set()
        for u in spec['roster']:
            if u in seen:
                continue
            seen.add(u)
            tmpl = next((r for r in fd.cb[src] if r['unit'] == u), None) or (fd.cb_by_unit[u] or [None])[0]
            if tmpl is None and u in mod_units:
                base = mod_units[u]
                tmpl = next((r for r in fd.cb[src] if r['unit'] == base), None) or (fd.cb_by_unit[base] or [None])[0]
                if tmpl is None:
                    raise uc.Problem(f"{name}: your unit {u} is copied from a unit that is in no custom battle army, so its settings are unknown")
            if tmpl is None:
                raise uc.Problem(f"{name}: unit {u} is in no custom battle army in the game, so its settings are unknown")
            rows.append(dict(tmpl, faction=new, unit=u))
        out['units_custom_battle_permissions'] = rows
    roster = out['units_custom_battle_permissions']
    gens = [r for r in roster if r['general_unit']]
    if not gens:
        raise uc.Problem(f"{name}: the army needs at least one general")
    if len(gens) == len(roster):
        raise uc.Problem(f"{name}: the army needs at least one unit that isn't a general")
    # names
    loc = []
    old = (text.get('factions_screen_name_' + src) or fd.factions[src]['screen_name'] or src)
    old_adj = (text.get('factions_screen_adjective_' + src) or old)
    for k, v in text.items():
        if k.startswith('factions_') and k.endswith('_' + src):
            field = k[len('factions_'):-len(src) - 1]
            loc.append((f'factions_{field}_{new}', (v or '').replace(old, name).replace(old_adj, adj), False))
    fixed = {'screen_name': name, 'screen_adjective': adj, 'screen_name_when_rebels': name,
             'attack_desc': f'You are attacking {name}', 'defend_desc': f'You are defending against {name}'}
    loc = [x for x in loc if x[0][len('factions_'):-len(new) - 1] not in fixed]
    loc += [(f'factions_{k}_{new}', v, False) for k, v in fixed.items()]
    log['copied'] = [(t, len(out[t])) for t in ['factions'] + [t for t, _ in COPY] if out[t]]
    log['factions'] = [f"army: {len(gens)} general(s), {len(roster) - len(gens)} unit(s)"]
    notes = []
    if any(r['faction'] == src for r in gdb.table('army_special_abilities_groups')['rows']):
        notes.append(f"{src}'s army abilities are not copied")
    log['notes'] = notes
    return out, loc
