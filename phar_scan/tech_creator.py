"""Add technologies to Pharaoh's tech trees, or change the base game's.

Spec entries (inside a mod spec's "techs" list):

New technology, copied from a game one and placed in one or more trees:
  {"kind": "new", "clone_from": "<game technology key>", "key": "<new key>", "name": "...", "description": "...",
   "icon": "<icon_name, optional>", "effects": [{"effect", "scope", "value"}] (optional: replaces the source's),
   "cost": 500, "position": [tier, indent], "after": [[tier, indent], ...], "trees": ["phar_main_kemet", ...]}
  Every Pharaoh tree uses the same 61 slots, so a position and its prerequisites are given as slots
  (tier = across, indent = down) and resolved in each tree to whatever technology sits there.

Change to a game technology (rows that replace the base game's, loaded ahead of them):
  {"kind": "change", "tech": "<game technology key>", "name": "...", "description": "...", "cost": 600,
   "effects": [...]}   # every base-game effect must stay (a mod can't delete rows); values and scopes may change, effects may be added
"""
import collections
import unit_creator as uc

GRID = 15            # vanilla slot spacing
NEAR = 10            # closer than this on both axes and two nodes overlap
SPAN = (0, 200, 0, 75)   # vanilla tier/indent extents
LINK_MAX = 30        # longest vanilla link on either axis


class TechData:
    def __init__(self, gdb):
        self.gdb = gdb
        self.techs = {r['key']: r for r in gdb.table('technologies')['rows']}
        self.nodes = {r['key']: r for r in gdb.table('technology_nodes')['rows']}
        self.sets = {r['key']: r for r in gdb.table('technology_node_sets')['rows']}
        self.links = gdb.table('technology_node_links')['rows']
        self.by_slot = collections.defaultdict(dict)     # tree -> (tier, indent) -> node row
        self.nodes_of_tech = collections.defaultdict(list)
        for r in self.nodes.values():
            self.by_slot[r['technology_node_set']][(r['tier'], r['indent'])] = r
            self.nodes_of_tech[r['technology_key']].append(r)
        self.trees = sorted(t for t in self.by_slot)            # sets that actually hold nodes
        self.effects_of = collections.defaultdict(list)
        for r in gdb.table('technology_effects_junction')['rows']:
            self.effects_of[r['technology']].append(r)
        costs = [r['research_points_required'] for r in self.nodes.values()]
        self.cost_range = (min(costs), max(costs))

    def tech_in_tree(self, tree):
        return {r['technology_key'] for r in self.by_slot[tree].values()}


def _slot(p, what):
    if p is None:
        raise uc.Problem(f"{what}: place it in the tree (click an empty slot)")
    try:
        t, i = int(p[0]), int(p[1])
    except (TypeError, ValueError, IndexError):
        raise uc.Problem(f"{what}: a position is two whole numbers (across, down)")
    return (t, i)


def _effects(spec_eff, tech, know, warn):
    rows, seen = [], set()
    for e in spec_eff:
        try:
            v = float(e.get('value'))
        except (TypeError, ValueError):
            raise uc.Problem(f"{tech}: effect '{e.get('effect')}' needs a number as its value")
        if e.get('effect') in seen:
            raise uc.Problem(f"{tech}: effect '{e.get('effect')}' is listed twice (a technology can have each effect once)")
        seen.add(e.get('effect'))
        know.check(e.get('effect'), e.get('scope'), v, warn, source='faction',
                   holder="a technology's effects start from the faction that researched it", where=f'Technology {_NAMES.get(tech, tech)}')
        rows.append({'technology': tech, 'effect': e['effect'], 'effect_scope': e['scope'], 'value': v})
    return rows


def build(gdb, specs, know, warn, logs):
    """Returns (new_rows, override_rows, loc, override_loc)."""
    td = TechData(gdb)
    new = collections.defaultdict(list)
    over = collections.defaultdict(list)
    loc, over_loc = [], []
    news = [s for s in specs if s.get('kind', 'new') == 'new']
    changes = [s for s in specs if s.get('kind') == 'change']
    used_ints = {r['unique_index'] for r in td.techs.values()}
    keys = set()
    # where each new tech sits, per tree, so new techs can follow each other
    placed = collections.defaultdict(dict)    # tree -> slot -> (node key, tech key)
    for s in news:
        k = s.get('key')
        if not uc.KEY_RE.match(k or ''):
            raise uc.Problem(f"technology key '{k}' must be 3-80 lowercase letters, digits and underscores")
        if k in td.techs or k in keys:
            raise uc.Problem(f"technology key '{k}' is already used")
        keys.add(k)
        if s.get('clone_from') not in td.techs:
            raise uc.Problem(f"{k}: '{s.get('clone_from')}' is not a technology in the game")
        if not (s.get('name') or '').strip():
            raise uc.Problem(f"{k}: give it a name")
        trees = s.get('trees') or []
        if not trees:
            raise uc.Problem(f"{s['name']}: pick at least one tech tree")
        bad = [t for t in trees if t not in td.by_slot]
        if bad:
            raise uc.Problem(f"{s['name']}: unknown tech tree(s) {', '.join(bad)}")
        pos = _slot(s.get('position'), s['name'])
        for t in trees:
            for (a, b), r in list(td.by_slot[t].items()) + [(sl, None) for sl in placed[t]]:
                if abs(a - pos[0]) < NEAR and abs(b - pos[1]) < NEAR:
                    who = gdb_name(r['technology_key']) if r else placed[t][(a, b)][2]
                    raise uc.Problem(f"{s['name']}: position {pos[0]}, {pos[1]} overlaps {who} in {tree_name(t)}")
            placed[t][pos] = (f"{k}_{t}", k, s['name'])
        if not (SPAN[0] <= pos[0] <= SPAN[1] and SPAN[2] <= pos[1] <= SPAN[3]):
            warn.append(f"{s['name']}: position {pos[0]}, {pos[1]} is outside the area the base game uses "
                        f"(across {SPAN[0]}-{SPAN[1]}, down {SPAN[2]}-{SPAN[3]}); it may be off screen")
        elif pos[0] % 5 or pos[1] % 5:
            warn.append(f"{s['name']}: the base game places technologies in steps of 5")
    # rows
    for s in news:
        k, src = s['key'], s['clone_from']
        pos = _slot(s['position'], s['name'])
        row = dict(td.techs[src]); row['key'] = k
        row['unique_index'] = uc.fresh_int(k, used_ints); used_ints.add(row['unique_index'])
        if s.get('icon'):
            row['icon_name'] = s['icon']
        new['technologies'].append(row)
        if 'effects' in s:
            eff = _effects(s['effects'], k, know, warn)
        else:
            eff = [dict(r, technology=k) for r in td.effects_of[src]]
        if not eff:
            warn.append(f"{s['name']}: has no effects")
        new['technology_effects_junction'] += eff
        cost = s.get('cost')
        try:
            cost = int(cost)
        except (TypeError, ValueError):
            raise uc.Problem(f"{s['name']}: research cost must be a whole number")
        if cost <= 0:
            raise uc.Problem(f"{s['name']}: research cost must be above 0")
        lo, hi = td.cost_range
        if not lo <= cost <= hi:
            warn.append(f"{s['name']}: research cost {cost} is outside the base game's ({lo} to {hi})")
        after = [_slot(p, s['name']) for p in s.get('after') or []]
        if not after:
            warn.append(f"{s['name']}: no prerequisite, so it can be researched from the first turn")
        if pos in after:
            raise uc.Problem(f"{s['name']}: it can't come after itself")
        for t in s['trees']:
            tmpl = next((r for r in td.nodes_of_tech[src] if r['technology_node_set'] == t), None)
            node = dict(tmpl or td.nodes_of_tech[src][0] if td.nodes_of_tech[src] else next(iter(td.by_slot[t].values())))
            node.update(key=f"{k}_{t}", technology_key=k, technology_node_set=t, tier=pos[0], indent=pos[1],
                        research_points_required=cost, campaign_key='', faction_key='', optional_ui_group='', resource_cost='')
            if not tmpl:
                node['optional_frame_image_override'] = ''
            if node['key'] in td.nodes:
                raise uc.Problem(f"{s['name']}: node key {node['key']} is already used")
            new['technology_nodes'].append(node)
            for p in after:
                if p in td.by_slot[t]:
                    parent = td.by_slot[t][p]['key']
                elif p in placed[t]:
                    parent = placed[t][p][0]
                else:
                    raise uc.Problem(f"{s['name']}: in {tree_name(t)} nothing sits at {p[0]}, {p[1]} to come after")
                if abs(p[0] - pos[0]) > LINK_MAX or abs(p[1] - pos[1]) > LINK_MAX:
                    warn.append(f"{s['name']}: the line from {p[0]}, {p[1]} is longer than any in the base game and may cross other technologies")
                new['technology_node_links'].append({'child_key': node['key'], 'initial_descent_tiers': 0, 'parent_key': parent,
                    'parent_link_position': 0, 'child_link_position': 0, 'parent_link_position_offset': 0.0,
                    'child_link_position_offset': 0.0, 'child_is_unlockable_by_any_of_his_parents': True})
        new['campaign_ai_technology_path_junctions'] += [dict(r, technology_key=k) for r in
            gdb.table('campaign_ai_technology_path_junctions')['rows'] if r['technology_key'] == src]
        builds = [r['building_level_key'] for r in gdb.table('building_level_required_technology_junctions')['rows'] if r['technology_key'] == src]
        notes = []
        if builds:
            notes.append(f"{gdb_name(src)} unlocks {len(builds)} building level(s); the copy doesn't (a building needing two technologies would need both)")
        loc += [(f'technologies_onscreen_name_{k}', s['name'], False),
                (f'technologies_short_description_{k}', s.get('description') or '', False),
                (f'technologies_long_description_{k}', s.get('description') or '', False)]
        logs.append({'key': k, 'copied': [('technologies', 1), ('technology_effects_junction', len(eff)),
                     ('technology_nodes', len(s['trees'])), ('technology_node_links', len(after) * len(s['trees']))],
                     'skipped': [], 'factions': [f"in {len(s['trees'])} tech tree(s), after {len(after)} technology(ies)"],
                     'own_copies': [], 'notes': notes})
    # loops among new techs (game techs never point at new ones)
    graph = {(t, sl): [] for t in placed for sl in placed[t]}
    for s in news:
        pos = _slot(s['position'], s['name'])
        for t in s['trees']:
            graph[(t, pos)] = [(t, _slot(p, '')) for p in s.get('after') or [] if _slot(p, '') in placed[t]]
    state = {}
    def visit(n, path):
        if state.get(n) == 1:
            raise uc.Problem('these technologies require each other in a loop: ' + ' -> '.join(placed[x[0]][x[1]][2] for x in path + [n]))
        if state.get(n) == 2:
            return
        state[n] = 1
        for m in graph.get(n, []):
            visit(m, path + [n])
        state[n] = 2
    for n in graph:
        visit(n, [])
    # changes to game techs
    seen = set()
    for s in changes:
        k = s.get('tech')
        if k not in td.techs:
            raise uc.Problem(f"'{k}' is not a technology in the game")
        if k in seen:
            raise uc.Problem(f"{gdb_name(k)} is changed twice")
        seen.add(k)
        what = []
        if s.get('name') is not None:
            if not s['name'].strip():
                raise uc.Problem(f"{gdb_name(k)}: the name can't be empty")
            over_loc.append((f'technologies_onscreen_name_{k}', s['name'], False)); what.append('name')
        if s.get('description') is not None:
            over_loc.append((f'technologies_short_description_{k}', s['description'], False)); what.append('description')
        if s.get('cost') is not None:
            try:
                cost = int(s['cost'])
            except (TypeError, ValueError):
                raise uc.Problem(f"{gdb_name(k)}: research cost must be a whole number")
            if cost <= 0:
                raise uc.Problem(f"{gdb_name(k)}: research cost must be above 0")
            lo, hi = td.cost_range
            if not lo <= cost <= hi:
                warn.append(f"{gdb_name(k)}: research cost {cost} is outside the base game's ({lo} to {hi})")
            for r in td.nodes_of_tech[k]:
                over['technology_nodes'].append(dict(r, research_points_required=cost))
            what.append(f'cost in {len(td.nodes_of_tech[k])} tree(s)')
        if s.get('effects') is not None:
            rows = _effects(s['effects'], k, know, warn)
            van = {r['effect']: r for r in td.effects_of[k]}
            gone = [e for e in van if e not in {r['effect'] for r in rows}]
            if gone:
                raise uc.Problem(f"{gdb_name(k)}: a mod can't remove a base-game effect ({', '.join(gone)}); change its value instead")
            changed = [r for r in rows if r['effect'] not in van or van[r['effect']]['effect_scope'] != r['effect_scope']
                       or abs(van[r['effect']]['value'] - r['value']) > 1e-6]
            over['technology_effects_junction'] += changed
            if changed:
                what.append(f'{len(changed)} effect(s)')
        if not what:
            warn.append(f"{gdb_name(k)}: nothing is changed")
        logs.append({'key': k, 'copied': [], 'skipped': [], 'factions': ['changed: ' + (', '.join(what) or 'nothing')],
                     'own_copies': [], 'notes': []})
    return new, over, loc, over_loc


_NAMES = {}


def gdb_name(k):
    return _NAMES.get(k, k)


def tree_name(t):
    return _NAMES.get('tree:' + t, t)
