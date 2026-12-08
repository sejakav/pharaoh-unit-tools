"""Create new items (titles, items, followers) by cloning a vanilla one.

Spec entry (inside a mod spec's "items" list):
  {"clone_from": "<vanilla ancillary key>", "key": "<new key>", "name": "Shown name", "description": "Flavour text",
   "icon": "<icon path, optional; default: the source item's icon>",
   "effects": [{"effect": "...", "scope": "...", "value": 5}],      # optional: replaces the source's effects
   "subcultures": ["..."],                                           # optional: who can hold it
   "drop": {"common": true, "rare_realms": ["egyptian_nubia_realm"]} # optional: post-battle drops
  }
Everything is cloned from the game's own tables; the checks run before anything is written.
"""
import collections, json, re
import script_common as sco
import unit_creator as uc

CATEGORIES = ('title', 'item', 'follower', 'weapon', 'armour', 'shield', 'mount')
TABLES = ('ancillary_info', 'ancillary_to_effects', 'ancillary_included_subcultures', 'ancillary_to_included_agents')
EFFECT_JUNCTIONS = [('ancillary_to_effects', 'effect', 'effect_scope', 'value'),
                    ('character_skill_level_to_effects_junctions', 'effect_key', 'effect_scope', 'value'),
                    ('technology_effects_junction', 'effect', 'effect_scope', 'value'),
                    ('effect_bundles_to_effects_junctions', 'effect_key', 'effect_scope', 'value'),
                    ('building_effects_junction', 'effect', 'effect_scope', 'value')]


class EffectKnowledge:
    """What the base game does with each effect: scopes it is used with, value range. Learned, not typed."""

    def __init__(self, gdb):
        self.scopes = collections.defaultdict(set)
        self.scope_counts = collections.defaultdict(collections.Counter)
        self.values = collections.defaultdict(list)
        self.item_effects = set()
        self.used_in = collections.defaultdict(set)   # table -> effects used there
        for t, ef, sc, val in EFFECT_JUNCTIONS:
            if not gdb.by_table.get(t):
                continue
            names = {n for n, _ in gdb.table(t)['fields']}
            if ef not in names or sc not in names:
                continue
            for r in gdb.table(t)['rows']:
                self.scopes[r[ef]].add(r[sc])
                self.scope_counts[r[ef]][r[sc]] += 1
                if isinstance(r.get(val), (int, float)):
                    self.values[r[ef]].append(r[val])
                self.used_in[t].add(r[ef])
                if t == 'ancillary_to_effects':
                    self.item_effects.add(r[ef])
        self.effects = {r['effect']: r for r in gdb.table('effects')['rows']}
        self.scope_rows = {r['key']: r for r in gdb.table('campaign_effect_scopes')['rows']}

    def check(self, effect, scope, value, warn, source='character', holder="an item's effects start from the character holding it", where=''):
        if effect not in self.effects:
            raise uc.Problem(f"effect '{effect}' does not exist")
        if scope not in self.scope_rows:
            raise uc.Problem(f"scope '{scope}' does not exist")
        if self.scope_rows[scope]['source'] != source:
            raise uc.Problem(f"scope '{scope}' starts from a {self.scope_rows[scope]['source']}; {holder}")
        self.advise(effect, scope, value, warn, where)

    def advise(self, effect, scope, value, warn, where=''):
        """Warnings, not errors, for every kind of holder: an effect with a scope the game never uses it with, or a value
        outside the game's own."""
        pre = f'{where}: ' if where else ''
        if scope not in self.scopes.get(effect, ()):
            warn.append(f"{pre}the base game never uses '{effect}' with scope '{scope}'; it may do nothing")
        vals = self.values.get(effect)
        if vals and not (min(vals) <= value <= max(vals)):
            warn.append(f"{pre}'{effect}' = {value:g} is outside the base game's values ({min(vals):g} to {max(vals):g})")


def realms(gdb, files):
    """Region drop lists, read from CA's own scripts (both campaigns)."""
    out = {}
    for path in ('script/campaign/phar_combi/phar_campaign_ancillaries.lua', 'script/campaign/phar_main/phar_campaign_ancillaries.lua'):
        if files.exists(path):
            try:
                s = files.read(path).decode('utf-8', 'replace')
            except Exception:
                continue
            i = s.find('realms_to_rare_and_unique_ancillaries_table = {')
            for r in re.findall(r'^\t(\w+) = \{', s[i:], re.M) if i >= 0 else []:
                out.setdefault(r, set()).add(path.split('/')[2])
    return {k: sorted(v) for k, v in out.items()}


def clone_item(gdb, spec, know, log, warn):
    an = {r['key']: r for r in gdb.table('ancillaries')['rows']}
    src, new = spec.get('clone_from'), spec.get('key')
    if src not in an:
        raise uc.Problem(f"clone_from '{src}' is not an item in the game")
    if an[src]['category'] not in CATEGORIES:
        raise uc.Problem(f"'{src}' is a {an[src]['category']}; it can't be copied")
    if not uc.KEY_RE.match(new or ''):
        raise uc.Problem(f"item key '{new}' must be 3-80 lowercase letters, digits and underscores")
    if new in an:
        raise uc.Problem(f"item key '{new}' is already used in the game")
    if not (spec.get('name') or '').strip():
        raise uc.Problem(f"{new}: give it a name")
    out = collections.defaultdict(list)
    row = dict(an[src]); row['key'] = new
    if spec.get('icon'):
        row['character_panel_icon_override'] = spec['icon']
    out['ancillaries'].append(row)
    for t in TABLES:
        rows = [dict(r, ancillary=new) for r in gdb.table(t)['rows'] if r.get('ancillary') == src]
        out[t] = rows
    if not out['ancillary_info']:
        out['ancillary_info'] = [{'ancillary': new}]
    if 'effects' in spec:
        out['ancillary_to_effects'] = []
        for e in spec['effects']:
            try:
                v = float(e.get('value'))
            except (TypeError, ValueError):
                raise uc.Problem(f"{new}: effect '{e.get('effect')}' needs a number as its value")
            know.check(e.get('effect'), e.get('scope'), v, warn, where=f"Item {spec.get('name') or new}")
            out['ancillary_to_effects'].append({'ancillary': new, 'effect': e['effect'], 'effect_scope': e['scope'], 'value': v})
    if 'subcultures' in spec:
        known = gdb.keys_of('cultures_subcultures', 'subculture')
        bad = [x for x in spec['subcultures'] if x not in known]
        if bad:
            raise uc.Problem(f"unknown subculture(s): {', '.join(bad)}")
        out['ancillary_included_subcultures'] = [{'ancillary': new, 'subculture': x, 'faction': ''} for x in sorted(set(spec['subcultures']))]
    if not out['ancillary_to_effects']:
        warn.append(f"{new}: has no effects")
    if not out['ancillary_included_subcultures']:
        warn.append(f"{new}: no subculture can hold it")
    log['copied'] = [(t, len(out[t])) for t in ('ancillaries',) + TABLES]
    loc = [(f'ancillaries_onscreen_name_{new}', spec['name'], False),
           (f'ancillaries_colour_text_{new}', spec.get('description') or '', False)]
    return out, loc


def drop_script(mod, items, realm_keys):
    """Lua that adds the items to CA's post-battle drop lists once all scripts have loaded."""
    common = [i['key'] for i in items if (i.get('drop') or {}).get('common')]
    rare = collections.defaultdict(list)
    for i in items:
        for r in (i.get('drop') or {}).get('rare_realms', []):
            if r not in realm_keys:
                raise uc.Problem(f"{i['key']}: unknown region '{r}'")
            rare[r].append(i['key'])
    gifts = [i['key'] for i in items if (i.get('drop') or {}).get('start_gift')]
    if not common and not rare and not gifts:
        return None
    L = sco.header(mod, 'its items in the post-battle drop lists (phar_campaign_ancillaries.lua) and starting gifts.',
                   'The lists are added to on the first tick, after CA\'s scripts have defined them.')
    L += ['cm:add_first_tick_callback(function() try(function()']
    for k in common:
        L.append(f'\tif phar_common_ancillaries then table.insert(phar_common_ancillaries, "{k}") end')
    for r, ks in sorted(rare.items()):
        for k in ks:
            L.append(f'\tif realms_to_rare_and_unique_ancillaries_table and realms_to_rare_and_unique_ancillaries_table["{r}"] then '
                     f'table.insert(realms_to_rare_and_unique_ancillaries_table["{r}"].rare, "{k}") end')
    L.append('end, "drop lists") end)')
    if gifts:
        L += ['-- New single-player campaigns only: give the items to the player\'s faction leader.',
              'cm:add_first_tick_callback_sp_new(function() try(function()',
              '\tlocal faction = cm:get_local_faction(true)',
              '\tif not faction or faction:is_null_interface() then return end',
              '\tlocal leader = faction:faction_leader()',
              '\tif not leader or leader:is_null_interface() then return end']
        L += [f'\tcm:force_add_ancillary(cm:char_lookup_str(leader), "{k}", false)' for k in gifts]
        L.append('end, "starting gift") end)')
    return '\n'.join(L) + '\n'
