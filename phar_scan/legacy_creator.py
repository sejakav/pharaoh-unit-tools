"""Pharaoh's ancient legacies: their settings, read from the game's legacy scripts, and changes to them.

Each legacy is a campaign script (script/campaign/ancient_legacies/) with a settings table: wonders and their stages
(Khufu), expeditions and trade (Hatshepsut), conquest actions and support units (Thutmose), princes (Tudhaliya),
gratitude (Muwatalli), quests (Perseus), the Wanax's offices (Atreus), laws (Hammurabi), scribes (Sargon)...
The editor shows that table as a tree. What a mod can change:
  - numbers and on/off switches, and which unit a setting names: a campaign script that sets them in the game's
    table when a campaign loads (script/campaign/mod/<mod>_legacies.lua);
  - effect bundles the settings name: their effects (database rows, as for deities);
  - resource costs the settings name: their amounts (resource_cost_pooled_resource_junctions);
  - texts the settings name, and the legacy's name: text overrides;
  - how much the AI likes each legacy (ancient_legacy_ai_list).

Spec "legacies": [{"legacy": "khufu", "name": "...", "ai_weight": 4,
                   "values": {"<path json>": 12, ...}, "texts": {"<text key>": "..."},
                   "bundles": {"<bundle>": [effects]}, "costs": {"<cost id>": {"<factor>": 500}}}]
A path is a JSON list of keys from the settings table's root, e.g. ["wonders", 1, "stages", 1, "construction_time"].
"""
import collections, json, re
import script_common as sco
import unit_creator as uc
import lua_table as lt
import deity_creator as dc

DIR = 'script/campaign/ancient_legacies/'
COMMON = DIR + 'phar_ancient_legacy_common.lua'
TEXT = 'ui_text_replacements_localised_text_'
# key, file, the table's literal in the file, the expression that reaches the same table while the campaign runs
LEGACIES = [
    ('khufu', 'phar_ancient_legacy_khufu.lua', [('khufu_config', 'khufu_config')]),
    ('akhenaten', 'phar_ancient_legacy_akhenaten.lua', [('ancient_legacies_akhenaten_config', 'ancient_legacies_akhenaten_config')]),
    ('hatshepsut', 'phar_ancient_legacy_hatshepsut.lua', [('hatshepsut_config', 'hatshepsut_config')]),
    ('thutmose', 'phar_ancient_legacy_thutmose.lua', [('ancient_legacy_thutmose.config', 'ancient_legacy_thutmose.config')]),
    ('tudhaliya', 'phar_ancient_legacy_tudhaliya.lua', [('tudhaliya_config', 'ancient_legacies_tudhaliya.config')]),
    ('muwatalli', 'phar_ancient_legacy_muwatalli_config.lua', [('muwatalli_config', 'muwatalli_config')]),
    ('perseus', 'phar_ancient_legacy_perseus.lua', [('perseus_config', 'perseus_config')]),
    ('atreus', 'phar_ancient_legacy_atreus_config.lua', [('ancient_legacy_atreus_config', 'ancient_legacy_atreus_config')]),
    ('hammurabi', 'phar_ancient_legacy_hammurabi_config.lua', [('ancient_legacy_hammurabi_config', 'ancient_legacy_hammurabi_config'),
                                                               ('ancient_legacy_hammurabi_config.categories', 'ancient_legacy_hammurabi_config.categories')]),
    ('sargon', 'phar_ancient_legacy_sargon.lua', [('sargon_config', 'ancient_legacies_sargon.config')]),
]
COURT_DIR = 'script/campaign/court/'
# key, file, tables (literal, runtime), name, group
COURT = [
    ('rules', 'phar_court.lua', [('court.config', 'court.config')], 'Court rules', 'All courts'),
    ('positions', 'phar_court_positions.lua', [('court.position_templates', 'court.position_templates')], 'Positions', 'All courts'),
    ('requests', 'phar_court_positions.lua', [('court.common_requests', 'court.common_requests'),
                                              ('court.common_abilities', 'court.common_abilities')], 'Requests and abilities', 'All courts'),
    ('intrigues', 'phar_court_intrigues.lua', [('court.intrigues', 'court.intrigues')], 'Intrigues', 'All courts'),
    ('plots', 'phar_court_plots.lua', [('court.plots', 'court.plots')], 'Plots', 'All courts'),
    ('ai', 'phar_court_ai.lua', [('court.dilemma_generation', 'court.dilemma_generation'), ('court.plot_generation', 'court.plot_generation'),
                                 ('court.ai_position_claims', 'court.ai_position_claims')], 'AI', 'All courts'),
    ('egyptian_court', 'phar_court.lua', [('court.egyptian_court', 'court.egyptian_court')], 'Egyptian court', 'Each court'),
    ('hittite_court', 'phar_court.lua', [('court.hittite_court', 'court.hittite_court')], 'Hittite court', 'Each court'),
    ('aegean_court', 'phar_court.lua', [('court.aegean_court', 'court.aegean_court')], 'Aegean court', 'Each court'),
    ('mesopotamian_court', 'phar_court.lua', [('court.mesopotamian_court', 'court.mesopotamian_court')], 'Mesopotamian court', 'Each court'),
]
GROUPS = {'egyptian_legacies': 'Pharaoh', 'hittite_legacies': 'Great King of Hatti', 'aegean_legacies': 'Wanax',
          'meso_legacies': 'King of the Universe'}
IDENT = re.compile(r'^[A-Za-z_]\w*$')
LUA_WORDS = {'and', 'break', 'do', 'else', 'elseif', 'end', 'false', 'for', 'function', 'if', 'in', 'local', 'nil', 'not', 'or',
             'repeat', 'return', 'then', 'true', 'until', 'while'}


def lua_path(root, path):
    out = root
    for k in path:
        if isinstance(k, int):
            out += f'[{k}]'
        elif IDENT.match(k) and k not in LUA_WORDS:
            out += '.' + k
        else:
            out += '[' + json.dumps(k) + ']'
    return out


def _editable_path(path):
    return all(isinstance(k, int) or not k.startswith('[') for k in path)


class Legacies:
    def __init__(self, gdb, tr, read, court=False):
        """read(path) -> a game script's text, or None. court: the court's settings instead of the legacies'."""
        self.gdb, self.tr = gdb, tr
        self.junc = collections.defaultdict(list)
        for r in gdb.table(dc.JUNC)['rows']:
            self.junc[r['effect_bundle_key']].append(r)
        self.costs = collections.defaultdict(dict)
        for r in gdb.table('resource_cost_pooled_resource_junctions')['rows']:
            self.costs[r['resource_cost']][r['pooled_resource_factor']] = -r['amount']
        self.kinds = {
            'bundle': gdb.keys_of('effect_bundles', 'key'), 'unit': gdb.keys_of('main_units', 'unit'),
            'cost': gdb.keys_of('resource_costs', 'id'), 'item': gdb.keys_of('ancillaries', 'key'),
            'building': gdb.keys_of('building_levels', 'level_name'), 'region': gdb.keys_of('regions', 'key'),
            'faction': gdb.keys_of('factions', 'key'), 'resource': gdb.keys_of('pooled_resources', 'key'),
        }
        self.group_of, self.ai, names = {}, {}, {}
        if court:
            registry = [(k, COURT_DIR + f, parts, nm, g) for k, f, parts, nm, g in COURT]
        else:
            registry = [(k, DIR + f, parts, None, None) for k, f, parts in LEGACIES]
            common = read(COMMON) or ''
            try:   # the full list of legacies is the second assignment (the first is for a cut-down build)
                files = None
                for m in re.finditer(r'(?m)^\s*ancient_legacy_files\s*=\s*\{', common):
                    files = lt.parse(common, m.end() - 1)[0]
                for g, fs in (files or {}).items():
                    for f in fs:
                        self.group_of[f.replace('phar_ancient_legacy_', '')] = GROUPS.get(g, g)
            except lt.LuaError:
                pass
            try:
                ai = lt.find_table(common, 'ancient_legacy_ai_list')
                for g, lst in ai.items():
                    for i, x in enumerate(lst, 1):
                        if isinstance(x, dict) and isinstance(x.get('weight'), (int, float)):
                            self.ai[x['legacy'].replace('phar_ancient_legacy_', '')] = {'group': g, 'index': i, 'weight': x['weight']}
            except lt.LuaError:
                pass
            try:
                ui = lt.find_table(common, 'ancient_legacy_ui_data')
                names = {k.replace('phar_ancient_legacy_', ''): v.get('localised_name', '') for k, v in ui.items() if isinstance(v, dict)}
            except lt.LuaError:
                pass
        self.legacies = {}
        texts = {}
        for key, path, parts, nm, group in registry:
            if path not in texts:
                texts[path] = read(path)
            src = texts[path]
            if not src:
                continue
            tables = []
            for literal, root in parts:
                com = {}
                try:
                    t = lt.find_table(src, literal, com)
                except lt.LuaError:
                    continue
                tables.append({'literal': literal, 'root': root, 'table': t, 'comments': com})
            if not tables:
                continue
            nk = names.get(key, '')
            self.legacies[key] = {'key': key, 'name_key': nk, 'name': nm or _title(tr(nk, '')) or key.title(),
                                  'group': group or self.group_of.get(key, ''), 'tables': tables}

    def loc_key(self, v):
        """The text record a setting names (some name it in full, some without ui_text_replacements_localised_text_)."""
        for k in (TEXT + v, v):
            if self.tr(k, None) is not None:
                return k
        return None

    def kind_of(self, v):
        for k, s in self.kinds.items():
            if v in s:
                return k
        if self.loc_key(v):
            return 'text'
        return 'str'

    def tree(self, key, name_of):
        """The settings as nested nodes for the editor. name_of(kind, key) -> a readable name."""
        lg = self.legacies.get(key)
        if not lg:
            raise uc.Problem(f'unknown legacy {key}')
        roots = []
        targets = {r['key']: r['bundle_target'] for r in self.gdb.table('effect_bundles')['rows']}
        for ti, t in enumerate(lg['tables']):
            com = t['comments']

            def node(v, path, ti=ti, com=com):
                n = {'k': path[-1] if path else '', 'p': [ti] + list(path)}
                if path in com:
                    n['c'] = com[path]
                if isinstance(v, dict) and set(v) <= {'__fn__', '__ref__', '__expr__'}:
                    n['t'] = 'code'
                    n['v'] = v.get('__ref__') or v.get('__expr__') or 'function'
                    return n
                if isinstance(v, (dict, list)):
                    items = v.items() if isinstance(v, dict) else enumerate(v, 1)
                    n['t'] = 'table'
                    n['kids'] = [node(x, path + (k,)) for k, x in items
                                 if not (isinstance(x, dict) and x.get('__fn__'))]     # functions are the script's workings, not settings
                    lab = (v.get('display_name_key') or v.get('name_localization_key') or v.get('title_key') or v.get('localization_key')
                           or v.get('name') or v.get('request_name') or v.get('key')) if isinstance(v, dict) else None
                    if isinstance(lab, str):
                        kd = self.kind_of(lab)
                        n['label'] = (name_of(kd, lab) if kd in ('unit', 'item', 'building', 'region', 'faction', 'bundle')
                                      else _title(self.tr(self.loc_key(lab) or '', ''))) or lab
                    return n
                editable = _editable_path(path)
                if isinstance(v, bool):
                    n.update(t='bool', v=v)
                elif isinstance(v, (int, float)):
                    n.update(t='num', v=v)
                elif v is None:
                    n.update(t='nil', v=None)
                else:
                    kd = self.kind_of(v)
                    n.update(t=kd, v=v)
                    if kd == 'text':
                        n['lk'] = self.loc_key(v)
                        n['text'] = dc._clean(self.tr(n['lk'], ''))
                    elif kd == 'bundle':
                        n['effects'] = [{'effect': r['effect_key'], 'scope': r['effect_scope'], 'value': r['value']} for r in self.junc.get(v, [])]
                        n['target'] = targets.get(v, '')
                        n['name'] = name_of('bundle', v)
                    elif kd == 'cost':
                        n['cost'] = self.costs.get(v, {})
                    elif kd in ('unit', 'item', 'building', 'region', 'faction', 'resource'):
                        n['name'] = name_of(kd, v)
                if not editable:
                    n['ro'] = True
                return n
            r = node(t['table'], ())
            r['k'] = t['literal'].split('.')[-1] if ti else 'settings'
            roots.append(r)
        out = {k: v for k, v in lg.items() if k != 'tables'}
        out['tree'] = roots
        out['ai'] = self.ai.get(key)
        out['group_name'] = lg['group']
        return out

    def leaf(self, key, ti, path):
        t = self.legacies[key]['tables'][ti]['table']
        for k in path:
            if isinstance(t, list):
                if not isinstance(k, int) or not 1 <= k <= len(t):
                    raise KeyError
                t = t[k - 1]
            elif isinstance(t, dict):
                t = t[k]
            else:
                raise KeyError
        return t


def _title(t):
    t = dc._clean(t)
    return t.title() if t.isupper() else t


def _lua_value(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return repr(v)
    return json.dumps(v)


def build(gdb, know, lg, specs, log, warn, describe=None, field='legacy', what='Ancient legacy'):
    """New rows, override rows, removed keys, loc overrides and the script lines for the legacy changes."""
    new, over, removals, loc_over = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(set), []
    lines = collections.defaultdict(list)          # legacy -> lua assignments
    factors = gdb.keys_of('pooled_resource_factor_junctions', 'unique_id')
    cost_rows = {(r['pooled_resource_factor'], r['resource_cost']): r for r in gdb.table('resource_cost_pooled_resource_junctions')['rows']}
    say = lambda eff, v: (describe(eff, v) if describe else '') or f'{eff} {v:+g}'
    seen = set()
    for s in specs:
        key = s.get(field)
        L = lg.legacies.get(key)
        if not L:
            raise uc.Problem(f"unknown {what.lower()} '{key}'")
        if key in seen:
            raise uc.Problem(f"{L['name']} is changed twice")
        seen.add(key)
        label = L['name']
        notes = []
        nm = (s.get('name') or '').strip()
        if nm and nm != L['name'] and L['name_key']:
            loc_over.append((L['name_key'], nm, False))
            notes.append(f'name: {nm}')
        if s.get('ai_weight') is not None:
            ai = lg.ai.get(key)
            if not ai:
                raise uc.Problem(f'{label}: the AI never picks this legacy, so it has no weight to change')
            try:
                w = int(s['ai_weight'])
            except (TypeError, ValueError):
                raise uc.Problem(f'{label}: the AI weight must be a whole number')
            if w < 0:
                raise uc.Problem(f'{label}: the AI weight must be 0 or more')
            if w != ai['weight']:
                lines[key].append(f"{lua_path('ancient_legacy_ai_list', [ai['group'], ai['index'], 'weight'])} = {w}")
                notes.append(f"AI weight {w} (game: {ai['weight']})")
        for pk, v in (s.get('values') or {}).items():
            try:
                p = json.loads(pk)
                ti, path = p[0], p[1:]
                t = L['tables'][ti]
                old = lg.leaf(key, ti, path)
            except (ValueError, IndexError, KeyError, TypeError):
                raise uc.Problem(f'{label}: no setting at {pk}')
            where = f"{label}: " + ' › '.join(f'#{x}' if isinstance(x, int) else str(x) for x in path)
            if not _editable_path(path):
                raise uc.Problem(f'{where} can\'t be changed by a script')
            if isinstance(old, bool):
                if not isinstance(v, bool):
                    raise uc.Problem(f'{where} is on or off')
            elif isinstance(old, (int, float)):
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    raise uc.Problem(f'{where} needs a number')
                if isinstance(old, int) and v.is_integer():
                    v = int(v)
            elif isinstance(old, str) and (old in lg.kinds['unit'] or old in lg.kinds['faction']):
                kd = 'unit' if old in lg.kinds['unit'] else 'faction'
                if v not in lg.kinds[kd]:
                    raise uc.Problem(f"{where}: '{v}' is not a {kd}")
            else:
                raise uc.Problem(f'{where} can\'t be changed here')
            if v == old:
                continue
            lines[key].append(f"{lua_path(t['root'], path)} = {_lua_value(v)}")
            notes.append(f'{where} = {v} (game: {old})')
        for tk, text in (s.get('texts') or {}).items():
            lk = lg.loc_key(tk)
            if not lk:
                raise uc.Problem(f'{label}: unknown text {tk}')
            text = (text or '').strip()
            if text:
                loc_over.append((lk, text, False))
                notes.append(f'text {tk}: {text[:60]}')
        known = {n for t in L['tables'] for n in _strings(t['table'])}
        for b, effects in (s.get('bundles') or {}).items():
            if b not in known or b not in lg.kinds['bundle']:
                raise uc.Problem(f"{label}: '{b}' is not one of its effect bundles")
            dc.bundle_change(lg.junc, know, b, effects, f'{label}, {b}', say, new, over, removals, notes, warn)
        for cid, amounts in (s.get('costs') or {}).items():
            if cid not in known or cid not in lg.kinds['cost']:
                raise uc.Problem(f"{label}: '{cid}' is not one of its costs")
            for f, a in (amounts or {}).items():
                if f not in factors:
                    raise uc.Problem(f"{label}, {cid}: unknown resource '{f}'")
                try:
                    a = float(a)
                except (TypeError, ValueError):
                    raise uc.Problem(f'{label}, {cid}: {f} needs a number')
                if a < 0:
                    raise uc.Problem(f'{label}, {cid}: a cost can\'t be below 0')
                o = cost_rows.get((f, cid))
                if o and abs(-o['amount'] - a) < 1e-9:
                    continue
                row = {'amount': -a, 'pooled_resource_factor': f, 'resource_cost': cid}
                (over if o else new)['resource_cost_pooled_resource_junctions'].append(row)
                notes.append(f'{label}, {cid}: {f} {a:g}' + (f" (game: {-o['amount']:g})" if o else ' (new)'))
        log.append({'key': f'{what}: {label}', 'copied': [], 'skipped': [], 'factions': notes or ['no changes yet'],
                    'own_copies': [], 'notes': []})
    return new, over, removals, loc_over, lines


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def script(mod, lines, what="the ancient legacies'"):
    if not any(lines.values()):
        return None
    L = sco.header(mod, f'changes to {what} settings.',
                   'They are set in the game\'s own tables when the campaign scripts load, and again before the first tick.')
    L.append('local function patch()')
    for key, ls in lines.items():
        if ls:
            L.append(f'\t-- {key}')
            L += [f'\ttry(function() {x} end, {sco.lua(key)})' for x in ls]
    L += ['end'] + sco.on_load_and_before_first_tick('patch', 'settings')
    return '\n'.join(L) + '\n'
