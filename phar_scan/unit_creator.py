"""Create a new unit by cloning a vanilla one, check it, and write a mod pack.

Usage:
  py unit_creator.py --spec my_units.json --game-data "<Pharaoh>/data" --rpfm-schema schema_ph_dyn.ron
                     --profile out/requirements_profile.json --out-pack "<Pharaoh>/data/my_mod.pack"

Spec (JSON):
  {"mod_name": "my_units",
   "units": [{"clone_from": "<vanilla main_units key>", "key": "<new key>", "name": "Display Name",
              "set": {"land_units.melee_attack": 45, "main_units.recruitment_cost": 600}}]}

Rows are cloned from the game's own tables (data packs), because the Assembly Kit's copies differ in places.
Tables copied = those the requirements profile marks 'always' or 'usually' for this kind of unit, where the
source unit has rows. Nothing is written unless every check passes.
"""
import argparse, json, os, re, sys, zlib, struct, pickle, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packindex, dbcodec, ron

KEY_RE = re.compile(r'^[a-z0-9_]{3,80}$')
# A BOB-written PFH6 mod pack header (loads in game); counts are patched in.
PFH6_HEADER = bytes.fromhex(
    '50464836' '03000000' '00000000' '00000000' '00000000' '00000000' '00000000'
    '78563412' '01000000' '00020002' 'e3410000') + b'CA-TOOL\0' + bytes(256)


class Problem(Exception):
    pass


class GameDB:
    """Vanilla DB tables decoded straight from the game's packs."""

    def __init__(self, files, defs):
        self.files, self.defs, self.cache = files, defs, {}
        self.by_table = collections.defaultdict(list)
        for path, (pack, entry) in files.where.items():
            if pack and path.startswith('db/') and path.count('/') == 2:
                t = path.split('/')[1]
                if t.endswith('_tables'):
                    self.by_table[t[:-7]].append(path)

    def table(self, t):
        if t not in self.cache:
            rows, meta = [], None
            for path in sorted(self.by_table.get(t, [])):
                obj = dbcodec.decode(self.files.read(path), self.defs, t)
                rows += obj['rows']; meta = meta or obj
            self.cache[t] = {'rows': rows, 'version': meta['version'] if meta else None,
                             'fields': meta['fields'] if meta else None}
        return self.cache[t]

    def keys_of(self, t, col):
        return {r.get(col) for r in self.table(t)['rows']}


def fresh_int(seed, used, lo=1_500_000_000, hi=2_100_000_000):
    """Deterministic id from a string, moved on until unused."""
    v = lo + zlib.crc32(seed.encode()) % (hi - lo)
    while v in used:
        v += 1
    used.add(v)
    return v


def table_keys(defs, t):
    d = max(defs[t + '_tables'], key=lambda v: v['version'])
    return [f['name'] for f in d['fields'] if f['is_key']], {f['name']: f for f in d['fields']}


def clone_unit(gdb, defs, profile, spec, log):
    src, new = spec['clone_from'], spec['key']
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    lu = {r['key']: r for r in gdb.table('land_units')['rows']}
    if src not in mu:
        raise Problem(f"clone_from '{src}' is not a unit in the game's main_units table")
    if not KEY_RE.match(new):
        raise Problem(f"key '{new}' must be 3-80 characters of lowercase letters, digits and underscores")
    if new in mu or new in lu:
        raise Problem(f"key '{new}' is already used by a vanilla unit")
    if mu[src]['caste'] == 'hero':
        raise Problem(f"'{src}' is a hero unit. Pharaoh has no hero units of its own (every one in the database is "
                      f"a Troy leftover); copy a general or a regular unit instead.")
    is_general = mu[src]['caste'] == 'lord'   # set before 'wanted' below uses the group
    if is_general and 'campaign' in spec:
        raise Problem("Generals reach the campaign through characters and their equipment, not through buildings. "
                      "A copied general can be used in custom battles only (for now).")
    src_land = mu[src]['land_unit']
    out = collections.defaultdict(list)

    m = dict(mu[src]); m['unit'] = new; m['land_unit'] = new
    m['unique_index'] = fresh_int(new, gdb.keys_of('main_units', 'unique_index'))
    out['main_units'].append(m)
    l = dict(lu[src_land]); l['key'] = new
    out['land_units'].append(l)

    group = {'lord': 'lord_units', 'hero': 'hero_units'}.get(mu[src]['caste'], 'regular_units')
    wanted = [r for r in profile['unit']['groups'][group]['tables']
              if (r['class'] in ('always', 'usually') or (group == 'lord_units' and r['table'] == 'units_custom_battle_permissions'))
              and r['table'] not in ('main_units', 'land_units')]
    copied, skipped = [], []
    for r in wanted:
        t, f = r['table'], r['field']
        if t + '_tables' not in defs or not gdb.by_table.get(t):
            skipped.append((t, 'no data in the game')); continue
        pk, fields = table_keys(defs, t)
        ref = fields[f].get('is_reference')
        src_val = src_land if ref and ref[0] == 'land_units' else src
        rows = [x for x in gdb.table(t)['rows'] if x.get(f) == src_val]
        if not rows:
            skipped.append((t, f'source unit has no rows here')); continue
        if f not in pk and not (len(pk) == 1 and fields[pk[0]]['field_type'] in ('I32', 'I64')):
            skipped.append((t, f"the unit is only linked from this table's own records; not copied")); continue
        used = None
        for x in rows:
            y = dict(x); y[f] = new
            if t == 'unit_variants' and y.get('name') == src_val:
                y['name'] = new   # the record's own name; variant and unit_card stay, so the art is reused
            if f not in pk:
                used = used or gdb.keys_of(t, pk[0])
                y[pk[0]] = fresh_int(f'{t}:{new}:{len(out[t])}', used)
            out[t].append(y)
        copied.append((t, len(rows)))
    log['copied'] = copied
    log['skipped'] = skipped
    spec = dict(spec, _is_general=is_general)
    log['kind'] = 'general' if is_general else 'unit'
    assign_factions(gdb, defs, spec, src, new, out, log)
    apply_edits(gdb, defs, spec, new, out, log)
    apply_costs(gdb, defs, spec, new, out, log)
    loc_extra = apply_text(gdb, spec, new, out, log)
    log['copied'] = [(t, len(out[t])) for t, _ in copied if out.get(t)]
    loc = [(f'land_units_onscreen_name_{new}', spec['name'], False)] + loc_extra
    return out, loc


# Stats that live in records many units share. Editing one gives the new unit its own copy, so no
# vanilla unit changes. (table, parent table, parent field that points at it)
SHARED = {
    'battle_entities': ('land_units', 'man_entity'),
    'unit_armour_types': ('land_units', 'armour'),
    'unit_shield_types': ('land_units', 'shield'),
    'melee_weapons': ('land_units', 'primary_melee_weapon'),
    'missile_weapons': ('land_units', 'primary_missile_weapon'),
    'projectiles': ('missile_weapons', 'default_projectile'),
}
LABELS = {'battle_entities': 'body (speed, mass)', 'unit_armour_types': 'armour', 'unit_shield_types': 'shield',
          'melee_weapons': 'melee weapon', 'missile_weapons': 'missile weapon', 'projectiles': 'projectile'}


def _own_copy(gdb, out, table, new, log):
    """Make sure the new unit has its own record in `table`; return that row."""
    if out.get(table):
        return out[table][0]
    parent_t, parent_f = SHARED[table]
    parent = _own_copy(gdb, out, parent_t, new, log) if parent_t in SHARED else out[parent_t][0]
    src_key = parent.get(parent_f)
    if not src_key:
        raise Problem(f"this unit has no {LABELS[table]} to edit")
    src = next((r for r in gdb.table(table)['rows'] if r['key'] == src_key), None)
    if src is None:
        raise Problem(f"{table} '{src_key}' not found in the game")
    used = gdb.keys_of(table, 'key')
    nk = new if new not in used else f'{new}_{table}'
    row = dict(src); row['key'] = nk
    out[table].append(row)
    parent[parent_f] = nk
    if table == 'missile_weapons':   # alternate projectiles belong to the weapon
        for j in gdb.table('missile_weapons_to_projectiles')['rows'] if gdb.by_table.get('missile_weapons_to_projectiles') else []:
            if j['missile_weapon'] == src_key:
                out['missile_weapons_to_projectiles'].append(dict(j, missile_weapon=nk))
    log.setdefault('own_copies', []).append(f"own copy of its {LABELS[table]} ({src_key}, shared by vanilla units, is unchanged)")
    return row


def _vanilla_range(gdb, table, field):
    vals = [r[field] for r in gdb.table(table)['rows'] if isinstance(r.get(field), (int, float)) and not isinstance(r.get(field), bool)]
    return (min(vals), max(vals)) if vals else None


def apply_edits(gdb, defs, spec, new, out, log):
    for path, value in (spec.get('set') or {}).items():
        t, _, f = path.partition('.')
        if t not in ('main_units', 'land_units') and t not in SHARED:
            raise Problem(f"'{path}': can't edit {t}")
        _, fields = table_keys(defs, t)
        if f not in fields:
            raise Problem(f"'{path}': {t} has no field '{f}'")
        if f in ('unit', 'key', 'land_unit') or fields[f]['is_reference'] and t in SHARED:
            raise Problem(f"'{path}' can't be set directly")
        ft = fields[f]['field_type']
        try:
            v = {'I32': int, 'I64': int, 'I16': int, 'F32': float, 'F64': float, 'Boolean': bool}.get(ft, str)(value)
        except (TypeError, ValueError):
            raise Problem(f"'{path}' must be a {ft}, got {value!r}")
        if fields[f]['is_reference']:
            rt, rc = fields[f]['is_reference']
            if v and v not in gdb.keys_of(rt, rc):
                raise Problem(f"'{path}' = {v!r} is not a {rt} in the game")
        row = _own_copy(gdb, out, t, new, log) if t in SHARED else out[t][0]
        row[f] = v
        rng = _vanilla_range(gdb, t, f) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        if rng and not (rng[0] <= v <= rng[1]):
            log.setdefault('notes', []).append(f"{path} = {v} is outside anything in the base game ({rng[0]:g} to {rng[1]:g})")
    lu = out['land_units'][0]
    if any(p.startswith('battle_entities.') for p in (spec.get('set') or {})) and (lu.get('mount') or lu.get('engine') or lu.get('articulated_record')):
        log.setdefault('notes', []).append("this unit rides a mount or vehicle, whose own body sets its speed; the edit changes the riders only")
    if 'attributes' in spec:
        known = gdb.keys_of('unit_attributes', 'key')
        bad = [a for a in spec['attributes'] if a not in known]
        if bad:
            raise Problem(f"unknown attribute(s): {', '.join(bad)}")
        group = f'{new}_attributes'
        out['unit_attributes_groups'] = [{'group_name': group}]
        out['unit_attributes_to_groups_junctions'] = [{'attribute': a, 'attribute_group': group} for a in sorted(set(spec['attributes']))]
        lu['attribute_group'] = group if spec['attributes'] else ''
        log.setdefault('own_copies', []).append(f"own trait group with {len(set(spec['attributes']))} trait(s)")
    if 'abilities' in spec:
        known = gdb.keys_of('unit_abilities', 'key')
        bad = [a for a in spec['abilities'] if a not in known]
        if bad:
            raise Problem(f"unknown abilit{'y' if len(bad) == 1 else 'ies'}: {', '.join(bad)}")
        out['land_units_to_unit_abilites_junctions'] = [{'ability': a, 'land_unit': new} for a in sorted(set(spec['abilities']))]
    w = (spec.get('set') or {}).get('main_units.weight')
    if w and 'bullet_points' not in spec:   # keep the card's weight line in step with the weight class
        rows = out.get('ui_unit_bullet_point_unit_overrides', [])
        if any(r['bullet_point'].startswith('weight_class_') for r in rows) and f'weight_class_{w}' in gdb.keys_of('ui_unit_bullet_point_enums', 'key'):
            for r in rows:
                if r['bullet_point'].startswith('weight_class_'):
                    r['bullet_point'] = f'weight_class_{w}'
            log.setdefault('notes', []).append(f"card line changed to weight class '{w}' to match")
    if 'bullet_points' in spec:
        known = gdb.keys_of('ui_unit_bullet_point_enums', 'key')
        bad = [b for b in spec['bullet_points'] if b not in known]
        if bad:
            raise Problem(f"unknown card line(s): {', '.join(bad)}")
        out['ui_unit_bullet_point_unit_overrides'] = [{'bullet_point': b, 'unit_key': new} for b in sorted(set(spec['bullet_points']))]


COST_FIELDS = (('recruit', 'recruitment_resource_cost'), ('upkeep', 'upkeep_resource_cost'))
STANDARD_FACTORS = ('troy_food_units', 'troy_bronze_units', 'troy_gold_units', 'troy_wood_units')


def unit_costs(gdb, unit):
    """A unit's campaign costs: {'recruit': {factor: amount}, 'upkeep': {...}}, amounts as positive costs."""
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    out = {}
    for kind, field in COST_FIELDS:
        cid = mu[unit].get(field)
        out[kind] = {r['pooled_resource_factor']: -r['amount'] for r in gdb.table('resource_cost_pooled_resource_junctions')['rows']
                     if cid and r['resource_cost'] == cid}
    return out


def apply_costs(gdb, defs, spec, new, out, log):
    """Give the unit its own campaign cost records when the spec sets costs (the game's are shared by many units)."""
    costs = spec.get('costs') or {}
    if not costs:
        return
    m = out['main_units'][0]
    factors = gdb.keys_of('pooled_resource_factor_junctions', 'unique_id')
    ids = gdb.keys_of('resource_costs', 'id')
    rc = {r['id']: r for r in gdb.table('resource_costs')['rows']}
    lines = []
    for kind, field in COST_FIELDS:
        if kind not in costs:
            continue
        amounts = {}
        for f, v in (costs[kind] or {}).items():
            if f not in factors:
                raise Problem(f"campaign {kind} cost: '{f}' is not a resource")
            try:
                v = int(round(float(v)))
            except (TypeError, ValueError):
                raise Problem(f"campaign {kind} cost: {f} must be a number")
            if v < 0:
                raise Problem(f"campaign {kind} cost: {f} can't be below 0")
            if v:
                amounts[f] = v
        src = rc.get(m.get(field)) or {'treasury_cost': 0, 'expenditure_type': 'RECRUITMENT', 'income_type': 'OTHER'}
        cid = f'{new}_{kind}'
        while cid in ids:
            cid += '_x'
        out['resource_costs'].append(dict(src, id=cid))
        for f, v in sorted(amounts.items()):
            out['resource_cost_pooled_resource_junctions'].append({'amount': -v, 'pooled_resource_factor': f, 'resource_cost': cid})
        m[field] = cid
        lines.append(f"{'recruitment' if kind == 'recruit' else 'upkeep'}: " +
                     (', '.join(f"{v} {f.replace('troy_', '').replace('_units', '')}" for f, v in sorted(amounts.items())) or 'free'))
    log.setdefault('own_copies', []).append('own campaign costs (the game\'s cost records are shared by many units): ' + '; '.join(lines))


DESC_LOC = 'unit_description_short_texts_text_'


def apply_text(gdb, spec, key, out, log, changing=False):
    """The unit's own short description (the line on its card), when the spec gives one. Returns
    (new loc entries); for a changed game unit whose description record is its own, the caller overrides the
    loc instead (see unit_changer)."""
    d = spec.get('description')
    if d is None:
        return []
    d = str(d).strip()
    l = out['land_units'][0]
    cur = l.get('short_description_text') or ''
    shared = sum(1 for r in gdb.table('land_units')['rows'] if r.get('short_description_text') == cur) > (1 if changing else 0)
    if changing and cur and cur != 'placeholder' and not shared:
        return [('__override__', DESC_LOC + cur, d)]
    used = gdb.keys_of('unit_description_short_texts', 'key')
    k = key if key not in used else f'{key}_description'
    while k in used:
        k += '_x'
    out['unit_description_short_texts'].append({'key': k})
    l['short_description_text'] = k
    log.setdefault('own_copies', []).append('own description')
    return [(DESC_LOC + k, d, False)]


def _template(gdb, defs, table, fields_override):
    _, fields = table_keys(defs, table)
    row = {}
    for n, f in fields.items():
        ft = f['field_type']
        row[n] = (False if ft == 'Boolean' else 0 if ft in ('I16', 'I32', 'I64') else 0.0 if ft in ('F32', 'F64')
                  else None if ft.startswith('OptionalI') else '')
    row.update(fields_override)
    return row


def unit_profile(gdb, unit):
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    lu = {r['key']: r for r in gdb.table('land_units')['rows']}
    m = mu[unit]; l = lu[m['land_unit']]
    return {'class': l.get('class'), 'category': l.get('category'), 'cost': m.get('multiplayer_cost', 0),
            'caste': m.get('caste')}


def suggest_recruit_like(gdb, src_unit, faction):
    """Vanilla unit this faction recruits that is most like src_unit (same class/category, nearest cost),
    among units with campaign buildings. Returns (unit key or None, reason)."""
    fa = {r['key']: r for r in gdb.table('factions')['rows']}
    if faction not in fa:
        return None, 'unknown faction'
    group = fa[faction]['military_group']
    allowed = {r['unit'] for r in gdb.table('units_to_groupings_military_permissions')['rows'] if r['military_group'] == group}
    built = collections.defaultdict(list)
    for r in gdb.table('building_units_allowed')['rows']:
        if r['unit'] in allowed and r['faction'] in ('', faction):
            built[r['unit']].append(r)
    if not built:
        return None, f"faction's military group '{group}' has no units with campaign buildings"
    sp = unit_profile(gdb, src_unit)
    n_groups = collections.Counter(r['unit'] for r in gdb.table('units_to_groupings_military_permissions')['rows'])
    def score(u):
        p = unit_profile(gdb, u)
        # same kind of unit first, then the faction's own troops (units few military groups share), then cost
        return ((p['class'] != sp['class']) * 2 + (p['category'] != sp['category']) * 4 + (p['caste'] != sp['caste']),
                n_groups[u] > 3, abs((p['cost'] or 0) - (sp['cost'] or 0)), u)
    best = min(built, key=score)
    return best, f"closest unit {faction} recruits in campaign (military group '{group}')"


def assign_factions(gdb, defs, spec, src, new, out, log):
    """Replace the copied faction rows when the spec chooses factions itself."""
    fa = {r['key']: r for r in gdb.table('factions')['rows']}
    if 'custom_battle_factions' in spec:
        tmpl = next((r for r in out.get('units_custom_battle_permissions', [])), None)
        out['units_custom_battle_permissions'] = []
        for f in spec['custom_battle_factions']:
            if f not in fa:
                raise Problem(f"custom battle faction '{f}' does not exist")
            base = dict(tmpl) if tmpl else _template(gdb, defs, 'units_custom_battle_permissions',
                                                     {'siege_unit_attacker': True, 'siege_unit_defender': True})
            base.update({'unit': new, 'faction': f,
                         'general_unit': bool(tmpl['general_unit']) if tmpl else spec.get('_is_general', False)})
            out['units_custom_battle_permissions'].append(base)
        log.setdefault('factions', []).append(f"custom battles: {', '.join(spec['custom_battle_factions']) or 'none'}")
    if 'campaign' in spec:
        out['units_to_groupings_military_permissions'] = []
        out['building_units_allowed'] = []
        used = gdb.keys_of('building_units_allowed', 'key')
        groups, seen_b = set(), set()
        for entry in spec['campaign']:
            f = entry['faction'] if isinstance(entry, dict) else entry
            if f not in fa:
                raise Problem(f"campaign faction '{f}' does not exist")
            like = entry.get('recruit_like') if isinstance(entry, dict) else None
            if not like:
                like, why = suggest_recruit_like(gdb, src, f)
                if not like:
                    raise Problem(f"campaign faction '{f}': {why}")
            g = fa[f]['military_group']
            if g not in groups:
                groups.add(g)
                out['units_to_groupings_military_permissions'].append(
                    {'unit': new, 'military_group': g, 'can_be_used_by_fort_colonel': False})
            rows = [r for r in gdb.table('building_units_allowed')['rows'] if r['unit'] == like and r['faction'] in ('', f)]
            if not rows:
                raise Problem(f"campaign faction '{f}': '{like}' is not recruited from any building")
            for r in rows:
                if (r['building'], r['faction']) in seen_b:
                    continue
                seen_b.add((r['building'], r['faction']))
                y = dict(r); y['unit'] = new
                y['key'] = fresh_int(f'building_units_allowed:{new}:{r["building"]}:{r["faction"]}', used)
                out['building_units_allowed'].append(y)
            log.setdefault('factions', []).append(f"campaign: {f} recruits it from the same {len(rows)} building(s) as {like}")


def check(gdb, defs, new_rows, files, profile, specs, warnings=None):
    """Everything must resolve before anything is written. Returns list of problems.
    A broken reference copied unchanged from the vanilla source is a warning (CA ships it that way)."""
    probs = []
    warnings = [] if warnings is None else warnings
    vanilla_vals = collections.defaultdict(set)
    for t in new_rows:
        if gdb.by_table.get(t):
            for r in gdb.table(t)['rows']:
                for k, v in r.items():
                    vanilla_vals[(t, k)].add(v)
    # 1. references
    for t, rows in new_rows.items():
        _, fields = table_keys(defs, t)
        for name, f in fields.items():
            ref = f.get('is_reference')
            if not ref:
                continue
            rt, rc = ref
            have = None
            for r in rows:
                v = r.get(name)
                if v in ('', None):
                    continue
                if have is None:
                    have = (gdb.keys_of(rt, rc) if gdb.by_table.get(rt) else None)
                    if have is not None:
                        have |= {x.get(rc) for x in new_rows.get(rt, [])}
                if have is not None and v not in have:
                    msg = f'{t}.{name} = {v!r} points at no {rt}.{rc}'
                    (warnings if v in vanilla_vals[(t, name)] else probs).append(msg)
    # 2. always-tables present
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    for s in specs:
        group = {'lord': 'lord_units', 'hero': 'hero_units'}.get(mu[s['clone_from']]['caste'], 'regular_units')
        for r in profile['unit']['groups'][group]['tables']:
            if r['class'] == 'always' and not any(x.get(r['field']) == s['key'] for x in new_rows.get(r['table'], [])):
                probs.append(f"{s['key']}: no row in '{r['table']}', which every vanilla {group.replace('_', ' ')[:-1]} has")
    # 2b. a copied general is only reachable through a custom battle general entry
    for s in specs:
        if mu[s['clone_from']]['caste'] == 'lord' and not s.get('bodyguard_for') and not any(
                x.get('unit') == s['key'] and x.get('general_unit') for x in new_rows.get('units_custom_battle_permissions', [])):
            probs.append(f"{s['key']}: a copied general needs a custom battle faction or a campaign general type, or it appears nowhere")
    # 3. art the unit card needs (folders every vanilla Pharaoh card uses)
    for r in new_rows.get('unit_variants', []):
        card = (r.get('unit_card') or '').lower()
        for folder in ('icons', 'icons_medium', 'icons_big'):
            p = f'ui/units/{folder}/{card}.png'
            if card and not files.exists(p):
                probs.append(f"unit card art missing: {p}")
    return probs


def write_pack(path, mod_name, new_rows, loc, defs, gdb, extra_files=None, override_rows=None, override_loc=None):
    """override_rows replace base-game rows with the same keys: they go in table files named '!<mod>_overrides',
    which sort ahead of the base game's 'data__' files."""
    files = dict(extra_files or {})
    tables = [(t, rows, mod_name) for t, rows in new_rows.items() if rows]
    tables += [(t, rows, f'!{mod_name}_overrides') for t, rows in (override_rows or {}).items() if rows]
    for t, rows, fname in tables:
        meta = gdb.table(t)
        obj = {'version': meta['version'], 'guid': dbcodec.new_guid(), 'fields': meta['fields'], 'rows': rows}
        data = dbcodec.encode(obj)
        back = dbcodec.decode(data, defs, t)['rows']
        if len(back) != len(rows) or any(b.get(k) != r.get(k) for b, r in zip(back, rows) for k, ft in meta['fields']
                                         if not ft.startswith('F')):
            raise Problem(f'{t}: written table does not read back identically')
        files[f'db/{t}_tables/{fname}'] = data
    files[f'text/db/{mod_name}.loc'] = dbcodec.encode_loc(loc)
    if override_loc:
        files[f'text/db/!{mod_name}_overrides.loc'] = dbcodec.encode_loc(override_loc)
    items = sorted(files.items(), key=lambda kv: kv[0].lower())
    idx = b''.join(struct.pack('<I', len(d)) + b'\0' + n.replace('/', '\\').encode() + b'\0' for n, d in items)
    hdr = bytearray(PFH6_HEADER)
    struct.pack_into('<4I', hdr, 8, 0, 0, len(items), len(idx))
    with open(path, 'wb') as f:
        f.write(bytes(hdr) + idx + b''.join(d for _, d in items))
    return [n for n, _ in items]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--spec', required=True)
    ap.add_argument('--game-data', required=True)
    ap.add_argument('--rpfm-schema', required=True)
    ap.add_argument('--profile', required=True)
    ap.add_argument('--out-pack', required=True)
    ap.add_argument('--cache', default=None, help='pack index cache (default: next to the profile)')
    a = ap.parse_args(argv)
    spec = json.load(open(a.spec, encoding='utf-8'))
    mod = spec.get('mod_name', '')
    if not KEY_RE.match(mod):
        raise SystemExit(f"mod_name '{mod}' must be lowercase letters, digits and underscores")
    sp = os.path.join(os.path.dirname(a.profile), os.path.basename(a.rpfm_schema) + '.raw.pkl')
    if not os.path.exists(sp) or os.path.getmtime(sp) < os.path.getmtime(a.rpfm_schema):
        pickle.dump(ron.load(a.rpfm_schema), open(sp, 'wb'))
    defs = pickle.load(open(sp, 'rb'))['definitions']
    profile = json.load(open(a.profile))
    files = packindex.GameFiles(a.game_data, cache=a.cache or os.path.join(os.path.dirname(a.profile), 'pack_index.json.gz'))
    gdb = GameDB(files, defs)
    all_rows, all_loc, report = collections.defaultdict(list), [], []
    try:
        for u in spec['units']:
            log = {}
            rows, loc = clone_unit(gdb, defs, profile, u, log)
            for t, rs in rows.items():
                all_rows[t] += rs
            all_loc += loc
            report.append((u['key'], log))
        warns = []
        probs = check(gdb, defs, all_rows, files, profile, spec['units'], warns)
    except Problem as e:
        probs, warns = [str(e)], []
    for key, log in report:
        print(f"\n{key}:")
        for t, n in log['copied']:
            print(f'  copied {n} row(s) into {t}')
        for t, why in log['skipped']:
            print(f'  skipped {t}: {why}')
    for w in sorted(set(warns)):
        print('  warning (same in vanilla): ' + w)
    if probs:
        print('\nNOT WRITTEN. Fix these first:')
        for p in probs:
            print('  - ' + p)
        sys.exit(1)
    try:
        names = write_pack(a.out_pack, mod, all_rows, all_loc, defs, gdb)
    except Problem as e:
        print(f'\nNOT WRITTEN: {e}'); sys.exit(1)
    print(f'\nAll checks passed. Wrote {a.out_pack} with {len(names)} files:')
    for n in names:
        print('  ' + n)


if __name__ == '__main__':
    main()
