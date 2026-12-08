"""Campaign generals: new general types, and copied general units as campaign bodyguards.

How Pharaoh does it: a faction's generals are drawn from the general types (agent_subtypes) it is allowed
(faction_agent_permitted_subtypes). A general's bodyguard unit and model follow its type and the equipment it wears:
equipped_ancillaries_to_commanded_unit_junctions maps (type, culture, weapon type, armour type, shield type, mount
type...) to the bodyguard unit and an art set (campaign_character_art_sets, whose pictures and models are in
campaign_character_arts). New equipment items of an existing type (a new heavy armour, say) work with no change here.

New general type (mod spec "generals" list):
  {"clone_from": "phar_main_general_libu", "key": "midian_chieftain", "name": "Chieftain", "description": "...",
   "names_group": "phar_map_names_ahlamu", "factions": ["<faction>", ...], "replace": true,
   "bodyguards": {"<bodyguard unit of the old type>": "<unit that takes its place>"}}
"replace" takes the old type away from those factions, so they only get the new one.

Copied general unit as a bodyguard (unit spec field):
  "bodyguard_for": ["<general type>", ...]   -- wherever those types used the copied unit, they use the copy instead.
"""
import collections, re
import unit_creator as uc

CAMPAIGN = 'phar_combi'
JUNC = 'equipped_ancillaries_to_commanded_unit_junctions'
EQUIP = (('equipped_weapon_type', 'weapon'), ('equipped_armor_type', 'armour'), ('equipped_shield_type', 'shield'),
         ('equipped_mount_type', 'mount'))


def equip_label(t):
    if not t:
        return ''
    m = re.match(r'phar_\w+?_(weapon|armour|shield|mount)_(\w+)$', t)
    if not m:
        return t
    kind, what = m.groups()
    what = what.replace('_', ' ')
    return {'weapon': what, 'armour': f'{what} armour', 'shield': f'{what} shield', 'mount': what}[kind]


def combo_label(r):
    parts = [equip_label(r.get(f)) for f, _ in EQUIP if r.get(f)]
    return ', '.join(parts) or 'no equipment'


def general_types(gdb):
    """Non-unique general types factions can get: {key: (general permissions, names group)}."""
    st = {r['key']: r for r in gdb.table('agent_subtypes')['rows']}
    cnt = collections.Counter(r['subtype'] for r in gdb.table('faction_agent_permitted_subtypes')['rows'] if r['agent'] == 'general')
    return {k: r for k, r in st.items() if k.startswith('phar') and '_general_' in k and cnt[k]}


def type_info(gdb, key):
    rows = [r for r in gdb.table(JUNC)['rows'] if r['agent_subtypes'] == key and r['campaign'] in ('', CAMPAIGN)]
    by_unit = collections.OrderedDict()
    for r in rows:
        by_unit.setdefault(r['commanded_unit'], []).append(combo_label(r))
    factions = sorted({r['faction'] for r in gdb.table('faction_agent_permitted_subtypes')['rows']
                       if r['subtype'] == key and r['agent'] == 'general'})
    return {'bodyguards': [{'unit': u, 'combos': sorted(set(c))} for u, c in by_unit.items()], 'factions': factions}


def bodyguard_of(gdb, unit):
    """General types that use this unit as a bodyguard in the campaign: {type: [equipment]}."""
    out = collections.defaultdict(list)
    for r in gdb.table(JUNC)['rows']:
        if r['commanded_unit'] == unit and r['campaign'] in ('', CAMPAIGN):
            out[r['agent_subtypes']].append(combo_label(r))
    return {k: sorted(set(v)) for k, v in out.items()}


def bodyguard_rows(gdb, spec, new, log):
    """Override rows that make the chosen general types use a copied general unit."""
    src = spec['clone_from']
    want = set(spec.get('bodyguard_for') or [])
    have = bodyguard_of(gdb, src)
    bad = want - set(have)
    if bad:
        raise uc.Problem(f"{new}: {', '.join(sorted(bad))} never use{'s' if len(bad) == 1 else ''} {src} as a bodyguard")
    over = []
    for r in gdb.table(JUNC)['rows']:
        if r['commanded_unit'] == src and r['agent_subtypes'] in want and r['campaign'] in ('', CAMPAIGN):
            over.append(dict(r, commanded_unit=new))
    if want:
        log.setdefault('factions', []).append(
            f"campaign: bodyguard of {', '.join(sorted(want))} generals wherever they had {src} ({len(over)} equipment combinations)")
    return over


def clone_general(gdb, defs, spec, mod_units, campaign_factions, log, warn):
    """Rows, override rows, removals {table: [key tuples]}, loc for a new general type."""
    src, new = spec.get('clone_from'), (spec.get('key') or '').strip()
    types = general_types(gdb)
    st = {r['key']: r for r in gdb.table('agent_subtypes')['rows']}
    if src not in types:
        raise uc.Problem(f"'{src}' is not a general type factions can get")
    if not uc.KEY_RE.match(new):
        raise uc.Problem(f"general type key '{new}' must be 3-80 lowercase letters, digits and underscores")
    if new in st:
        raise uc.Problem(f"general type key '{new}' is already used in the game")
    name = (spec.get('name') or '').strip()
    if not name:
        raise uc.Problem(f'{new}: give the general type a name')
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    swaps = {}
    for old, rep in (spec.get('bodyguards') or {}).items():
        if rep not in mu and rep not in mod_units:
            raise uc.Problem(f"{name}: '{rep}' is not a unit")
        if rep in mu and mu[rep]['caste'] != 'lord':
            raise uc.Problem(f"{name}: {rep} is not a general's unit")
        swaps[old] = rep
    out = collections.defaultdict(list)
    row = dict(st[src], key=new)
    if spec.get('names_group'):
        if spec['names_group'] not in gdb.keys_of('names_groups', 'ID'):
            raise uc.Problem(f"{name}: unknown names group '{spec['names_group']}'")
        row['names_group'] = spec['names_group']
    if row.get('associated_unit_override') in swaps:
        row['associated_unit_override'] = swaps[row['associated_unit_override']]
    out['agent_subtypes'].append(row)
    # art: the old type's art sets under new ids (they reuse its pictures and models)
    art_map = {}
    used_sets = gdb.keys_of('campaign_character_art_sets', 'art_set_id')
    for r in gdb.table('campaign_character_art_sets')['rows']:
        if r['agent_subtype'] == src:
            nid = f"{r['art_set_id']}_{new}"
            while nid in used_sets:
                nid += '_x'
            art_map[r['art_set_id']] = nid
            out['campaign_character_art_sets'].append(dict(r, art_set_id=nid, agent_subtype=new,
                                                           main_unit=swaps.get(r['main_unit'], r['main_unit'])))
    used_ids = gdb.keys_of('campaign_character_arts', 'id')
    for r in gdb.table('campaign_character_arts')['rows']:
        if r['art_set_id'] in art_map:
            out['campaign_character_arts'].append(dict(r, art_set_id=art_map[r['art_set_id']],
                                                       id=uc.fresh_int(f"arts:{new}:{r['id']}", used_ids)))
    for r in gdb.table(JUNC)['rows']:
        if r['agent_subtypes'] == src:
            out[JUNC].append(dict(r, agent_subtypes=new, commanded_unit=swaps.get(r['commanded_unit'], r['commanded_unit']),
                                  art_set=art_map.get(r['art_set'], r['art_set'])))
    # factions
    fa = set(campaign_factions or ()) or gdb.keys_of('factions', 'key')
    perm = gdb.table('faction_agent_permitted_subtypes')['rows']
    agents = sorted({r['agent'] for r in perm if r['subtype'] == src}) or ['general']
    facs = spec.get('factions') or []
    bad = [f for f in facs if f not in fa]
    if bad:
        raise uc.Problem(f"{name}: {', '.join(bad)} {'is not a faction' if len(bad) == 1 else 'are not factions'} in the campaign")
    if not facs:
        warn.append(f'{name}: no faction gets this general type yet')
    for f in facs:
        for a in agents:
            out['faction_agent_permitted_subtypes'].append({'agent': a, 'faction': f, 'subtype': new, 'campaign': ''})
    removals = {}
    if spec.get('replace') and facs:
        gone = [(r['agent'], r['faction'], r['subtype'], r['campaign']) for r in perm if r['subtype'] == src and r['faction'] in facs]
        if gone:
            removals['faction_agent_permitted_subtypes'] = gone
        log.setdefault('notes', []).append(f"These factions no longer get {src} generals: {len(gone)} permission rows come out, "
                                           "so the pack carries the whole faction_agent_permitted_subtypes table.")
    loc = [(f'agent_subtypes_onscreen_name_override_{new}', name, False)]
    if (spec.get('description') or '').strip():
        loc.append((f'agent_subtypes_description_text_override_{new}', spec['description'].strip(), False))
    used_units = sorted({r['commanded_unit'] for r in out[JUNC]})
    log.setdefault('factions', []).append(f"copied from {src}: {len(out[JUNC])} equipment combinations, "
                                          f"{len(used_units)} bodyguard units, {len(out['campaign_character_art_sets'])} art sets")
    for old, rep in swaps.items():
        log['factions'].append(f'bodyguard {old} -> {rep}')
    log['factions'].append(f"factions: {len(facs)}" + (f" (in place of {src})" if spec.get('replace') and facs else ''))
    return out, removals, loc
