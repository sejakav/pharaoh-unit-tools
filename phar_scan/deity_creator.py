"""Pharaoh's deities (local deities): what each one gives, where it can be found, and the rules of favour.

The game's deity script (script/campaign/phar_local_deities.lua) holds a table, deities.gods, with each god's culture,
the realms it can be found in, its buildings, and per favour level the effect bundles it gives:
  shrine / dwelling / idol  - regions with its shrine (Mesopotamian dwellings, Sea Peoples' idols)
  devoted                   - an army devoted to it (from favour level II)
  prayer                    - a priest's prayer to it
and deities.config with the favour each level needs, the god slots, and how long prayers last.

What a mod changes:
  - effects inside the bundles: database rows (effect_bundles_to_effects_junctions, keyed by bundle and effect);
  - names and titles: text overrides;
  - realms, favour levels, god slots, prayer turns: a campaign script that edits the deities table before the
    campaign's first tick (script/campaign/mod/<mod>_deities.lua).

Spec:
  "deities": [{"deity": "amun", "name": "...", "epithet": "...", "realms": ["egyptian_upper_egypt_realm", ...],
               "bundles": {"<bundle key>": [{"effect": "...", "scope": "...", "value": 12}, ...]}}]
  "deity_rules": {"favour": [300, 800], "init_slots": 1, "max_slots": 3, "prayer_turns": {"<culture>": 4}}
"""
import collections, re
import script_common as sco
import unit_creator as uc
import lua_table as lt

SCRIPT = 'script/campaign/phar_local_deities.lua'
REALMS_SCRIPT = 'script/campaign/phar_combi/phar_realms.lua'
KINDS = {'shrine': 'Shrines', 'dwelling': 'Dwellings', 'idol': 'Idols', 'devoted': 'Devoted army', 'prayer': 'Prayer'}
KIND_HELP = {
    'shrine': "Regions with this deity's shrine.",
    'dwelling': "Regions with this deity's dwelling.",
    'idol': "Armies carrying this deity's idol.",
    'devoted': 'An army devoted to this deity.',
    'prayer': "A priest's prayer to this deity.",
}
JUNC = 'effect_bundles_to_effects_junctions'
TEXT = 'ui_text_replacements_localised_text_'
MAX_SLOTS = 3          # the deities screen has three god slots
# where the effects of a bundle aimed at each kind of holder usually start (campaign_effect_scopes.source)
TARGET_SOURCES = {'faction': ['faction'], 'character': ['character'], 'force': ['force', 'character', 'army'],
                  'region': ['region', 'building', 'province'], 'province': ['province', 'region']}
CULTURES = {'phar_main_clt_kemets': 'Egyptian', 'phar_main_clt_canaan': 'Canaanite', 'phar_main_clt_hatti': 'Hittite',
            'phar_main_clt_sea_peoples': 'Sea Peoples', 'phar_map_clt_mesopotamian': 'Mesopotamian', 'phar_map_clt_aegean': 'Aegean',
            'aten': 'Aten'}


def _clean(t):
    return re.sub(r'\[\[[^\]]*\]\]|\{\{[^}]*\}\}', '', t or '').strip()


def realm_name(k):
    m = re.match(r'(egyptian|canaanite|hittite|aegean|mesopotamia)_(.*)_realm$', k)
    if not m:
        return k.replace('_', ' ')
    return f"{m.group(2).replace('_', ' ').title()} ({m.group(1).replace('mesopotamia', 'mesopotamian').title()})"


class Deities:
    def __init__(self, gdb, tr, script, realms_script=None):
        """script: the text of phar_local_deities.lua; realms_script: phar_realms.lua (for region counts)."""
        if not script:
            raise uc.Problem("the game's deity script (phar_local_deities.lua) could not be read")
        self.gdb, self.tr = gdb, tr
        self.config = lt.find_table(script, 'deities.config')
        gods = lt.find_table(script, 'deities.gods')
        self.junc = collections.defaultdict(list)
        for r in gdb.table(JUNC)['rows']:
            self.junc[r['effect_bundle_key']].append(r)
        self.bundles = {r['key']: r for r in gdb.table('effect_bundles')['rows']}
        self.realms = {}
        if realms_script:
            try:
                for r in lt.find_table(realms_script, 'phar_realms.realms'):
                    self.realms[r['name']] = list(r.get('regions') or [])
            except lt.LuaError:
                pass
        self.gods = {}
        for g in gods:
            key = g['key']
            tiers = []
            for i, t in enumerate(g.get('tiers') or [], 1):
                kinds = {}
                for kd in KINDS:
                    v = (t or {}).get(kd + '_effect_bundles')
                    v = list(v.values()) if isinstance(v, dict) else (v or [])
                    bs = [x['bundle'] for x in v if isinstance(x, dict) and x.get('bundle') in self.bundles]
                    if bs:
                        kinds[kd] = bs
                tiers.append({'tier': i, 'kinds': kinds})
            for r in g.get('realms') or []:
                self.realms.setdefault(r, [])
            self.gods[key] = {
                'key': key, 'culture': g.get('culture', ''), 'realms': list(g.get('realms') or []),
                'name_key': TEXT + g.get('localised_name', ''), 'epithet_key': TEXT + g.get('epithet', ''),
                'name': _clean(tr(TEXT + g.get('localised_name', ''), '')) or key.title(),
                'epithet': _clean(tr(TEXT + g.get('epithet', ''), '')),
                'flavour': _clean(tr(TEXT + g.get('localised_flavour', ''), '')),
                'portrait': (g.get('round_portrait') or '').replace('\\', '/').lower(),
                'cult_centre': g.get('cult_centre_region_key', ''),
                'tiers': tiers,
            }

    def favour(self):
        return list(self.config.get('favour_tiers') or [0, 300, 800])

    def bundle_effects(self, b):
        return [{'effect': r['effect_key'], 'scope': r['effect_scope'], 'value': r['value'], 'stage': r['advancement_stage']}
                for r in self.junc.get(b, [])]

    def info(self, god):
        g = self.gods.get(god)
        if not g:
            raise uc.Problem(f'unknown deity {god}')
        out = {k: v for k, v in g.items() if k != 'tiers'}
        out['culture_name'] = CULTURES.get(g['culture'], g['culture'])
        out['tiers'] = [{'tier': t['tier'], 'kinds': [{'kind': kd, 'name': KINDS[kd], 'help': KIND_HELP[kd],
                                                       'bundles': [{'key': b, 'target': self.bundles[b]['bundle_target'],
                                                                    'effects': self.bundle_effects(b)} for b in t['kinds'][kd]]}
                                                      for kd in KINDS if kd in t['kinds']]}
                        for t in g['tiers']]
        return out

    def rules(self):
        c = self.config
        return {'favour': self.favour()[1:3], 'init_slots': c.get('init_god_slots', 1), 'max_slots': c.get('max_god_slots', 3),
                'max_slots_limit': MAX_SLOTS, 'devoted_from': (c.get('unlock_tiers') or {}).get('devoted_generals', 2),
                'prayer_turns': [{'culture': k, 'name': CULTURES.get(k, k), 'turns': v} for k, v in (c.get('prayer_effect_turns') or {}).items()]}


def _int(v, what, lo, hi=None):
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise uc.Problem(f'{what} must be a whole number')
    if v < lo or (hi is not None and v > hi):
        raise uc.Problem(f'{what} must be {lo}' + (f' to {hi}' if hi is not None else ' or more'))
    return v


def build(gdb, know, dd, specs, rules, log, warn, describe=None):
    """New rows, override rows, removed keys, loc overrides and the script's changes (for script())."""
    new, over, removals, loc_over = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(set), []
    patch = {'realms': {}, 'rules': {}}
    seen = set()
    for s in specs:
        god = s.get('deity')
        g = dd.gods.get(god)
        if not g:
            raise uc.Problem(f"unknown deity '{god}'")
        if god in seen:
            raise uc.Problem(f"{g['name']} is changed twice")
        seen.add(god)
        label = g['name']
        notes = []
        say = lambda eff, v: (describe(eff, v) if describe else '') or f'{eff} {v:+g}'
        for field in ('name', 'epithet'):
            v = (s.get(field) or '').strip()
            if v and v != g[field]:
                loc_over.append((g[field + '_key'], v, False))
                notes.append(f"{'name' if field == 'name' else 'title'}: {v}")
        if s.get('realms') is not None:
            rs = list(dict.fromkeys(s['realms']))
            bad = [r for r in rs if r not in dd.realms]
            if bad:
                raise uc.Problem(f"{label}: unknown realm(s) {', '.join(bad)}")
            if set(rs) != set(g['realms']):
                if not rs:
                    warn.append(f'{label}: found in no realm, so no faction can discover it (only Aten and scripts can bring it)')
                patch['realms'][god] = rs
                notes.append('found in: ' + (', '.join(realm_name(r) for r in rs) or 'nowhere'))
        where_of = {b: (t['tier'], kd) for t in g['tiers'] for kd, bs in t['kinds'].items() for b in bs}
        for b, effects in (s.get('bundles') or {}).items():
            if b not in where_of:
                raise uc.Problem(f"{label}: '{b}' is not one of its bonuses")
            tier, kd = where_of[b]
            where = f"{label}, favour level {tier}, {KINDS[kd].lower()}"
            bundle_change(dd.junc, know, b, effects, where, say, new, over, removals, notes, warn)
        log.append({'key': f"Deity: {label}", 'copied': [], 'skipped': [], 'factions': notes or ['no changes yet'],
                    'own_copies': [], 'notes': []})
    if rules:
        notes, r = [], {}
        base = dd.rules()
        fav = rules.get('favour')
        if fav is not None:
            f2 = _int(fav[0], 'Favour for level II', 1)
            f3 = _int(fav[1], 'Favour for level III', 2)
            if f3 <= f2:
                raise uc.Problem('Favour for level III must be more than for level II')
            if [f2, f3] != base['favour']:
                r['favour'] = [f2, f3]
                notes.append(f'favour needed: level II {f2}, level III {f3} (game: {base["favour"][0]}, {base["favour"][1]})')
        mx = _int(rules.get('max_slots', base['max_slots']), 'Most god slots', 1, MAX_SLOTS)
        ini = _int(rules.get('init_slots', base['init_slots']), 'God slots at the start', 1, mx)
        if mx != base['max_slots']:
            r['max_slots'] = mx
            notes.append(f'most god slots: {mx}')
        if ini != base['init_slots']:
            r['init_slots'] = ini
            notes.append(f'god slots at the start: {ini}')
        pt = {}
        known = {x['culture']: x['turns'] for x in base['prayer_turns']}
        for c, n in (rules.get('prayer_turns') or {}).items():
            if c not in known:
                raise uc.Problem(f"unknown culture '{c}' for prayer turns")
            n = _int(n, f'Prayer turns ({CULTURES.get(c, c)})', 1, 30)
            if n != known[c]:
                pt[c] = n
                notes.append(f'{CULTURES.get(c, c)} prayers last {n} turns')
        if pt:
            r['prayer_turns'] = pt
        patch['rules'] = r
        if notes:
            log.append({'key': 'Deity rules', 'copied': [], 'skipped': [], 'factions': notes, 'own_copies': [], 'notes': []})
    return new, over, removals, loc_over, patch


def bundle_change(junc, know, b, effects, where, say, new, over, removals, notes, warn=None):
    """Rows for one effect bundle's new effect list (effect_bundles_to_effects_junctions): overrides for changed
    effects, new rows for added ones, removals for the rest."""
    old = {r['effect_key']: r for r in junc.get(b, [])}
    stage = collections.Counter(r['advancement_stage'] for r in old.values()).most_common(1)
    stage = stage[0][0] if stage else 'start_turn_completed'
    keep = set()
    for e in effects:
        eff, scope = e.get('effect'), e.get('scope')
        if eff not in know.effects:
            raise uc.Problem(f"{where}: effect '{eff}' does not exist")
        if scope not in know.scope_rows:
            raise uc.Problem(f"{where}: scope '{scope}' does not exist")
        if eff in keep:
            raise uc.Problem(f"{where}: '{eff}' is in the list twice (a bundle holds each effect once)")
        keep.add(eff)
        try:
            v = float(e.get('value'))
        except (TypeError, ValueError):
            raise uc.Problem(f"{where}: '{eff}' needs a number")
        o = old.get(eff)
        if o and o['effect_scope'] == scope and abs(o['value'] - v) < 1e-9:
            continue
        if warn is not None:
            know.advise(eff, scope, v, warn, where)
        row = {'effect_bundle_key': b, 'effect_key': eff, 'effect_scope': scope, 'value': v,
               'advancement_stage': o['advancement_stage'] if o else stage}
        (over if o else new)[JUNC].append(row)
        notes.append(f"{where}: {'now' if o else 'added'} {say(eff, v)}")
    for eff in old:
        if eff not in keep:
            removals[JUNC].add((b, eff))
            notes.append(f"{where}: removed {say(eff, old[eff]['value'])}")


def _lua(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def script(mod, patch):
    """The campaign script that applies realm and rule changes to the game's deities table, or None."""
    realms, r = patch.get('realms') or {}, patch.get('rules') or {}
    if not realms and not r:
        return None
    L = sco.header(mod, 'changes to Pharaoh\'s deities (phar_local_deities.lua).',
                   'It edits the game\'s deities table when the scripts load and again before the first tick, each time a campaign loads.')
    L += ['local function patch()',
         '\tif not deities or not deities.config or not deities.gods then return end',
         '\tlocal c = deities.config']
    if r.get('favour'):
        L += [f'\tc.favour_tiers[2] = {r["favour"][0]}', f'\tc.favour_tiers[3] = {r["favour"][1]}',
              '\tfor i = 4, #c.favour_tiers do',          # the later levels (Aten's) stay above these
              '\t\tif c.favour_tiers[i] <= c.favour_tiers[i - 1] then c.favour_tiers[i] = c.favour_tiers[i - 1] + 1 end',
              '\tend']
    if 'max_slots' in r:
        L.append(f'\tc.max_god_slots = {r["max_slots"]}')
    if 'init_slots' in r:
        L.append(f'\tc.init_god_slots = {r["init_slots"]}')
    for cu, n in (r.get('prayer_turns') or {}).items():
        L.append(f'\tc.prayer_effect_turns[{_lua(cu)}] = {n}')
    if realms:
        L.append('\tlocal realms = {')
        for g, rs in realms.items():
            L.append(f'\t\t[{_lua(g)}] = {{' + ', '.join(_lua(x) for x in rs) + '},')
        L += ['\t}',
              '\tfor _, g in ipairs(deities.gods) do',
              '\t\tif realms[g.key] then g.realms = realms[g.key] end',
              '\tend']
    L += ['end'] + sco.on_load_and_before_first_tick('patch', 'deities')
    return '\n'.join(L) + '\n'
