"""Campaign recruitment: which buildings recruit a unit, and what each faction can recruit.

Pharaoh recruits through building levels (building_units_allowed), and a unit only shows up for a faction whose
military group allows it (units_to_groupings_military_permissions). Which buildings a faction can put up comes from
its building availability set (building_chain_availabilities -> building_chain_availability_sets). There are two
kinds of recruitment building:
  * local (native) buildings of an area such as the Western Desert: the area's local recruitment chains (type a in
    major towns, type b in minor ones) and its town centres. Whoever owns a region of the area can recruit them.
  * faction buildings: the military chains of a culture or of single factions.

Unit spec (inside a unit of a mod spec):
  "recruit": [{"chain": "<building chain>", "from": <level number>, "faction": "<faction key or ''>"}, ...]
Each entry recruits the unit from that level of the chain and every level above it; "faction" limits it to one
faction (the game's own faction-only rows). An empty list takes the unit out of the campaign.
"""
import collections, re
import unit_creator as uc

CAMPAIGN = 'phar_combi'
NATIVE_RE = re.compile(r'military_native_type_([ab])_(.+)$')
KIND_ORDER = {'local': 0, 'town': 1, 'garrison': 2, 'faction': 3}


def area_tokens(chain_keys):
    """Local (native) area tokens, such as western_desert, from the native recruitment chains."""
    return sorted({m.group(2) for k in chain_keys for m in [NATIVE_RE.search(k)] if m})


class Index:
    """The game's recruitment data, plus rows a mod adds (extra: table -> rows)."""

    def __init__(self, gdb, extra=None, campaign_factions=None, tr=None):
        extra = extra or {}
        rows = lambda t: (gdb.table(t)['rows'] if gdb.by_table.get(t) else []) + list(extra.get(t, []))
        self.tr = tr or (lambda k, d: d)
        self.levels = {r['level_name']: r for r in rows('building_levels')}
        self.chains = {r['key']: r for r in rows('building_chains')}
        self.chain_levels = collections.defaultdict(list)
        for r in self.levels.values():
            self.chain_levels[r['chain']].append(r)
        for c in self.chain_levels.values():
            c.sort(key=lambda r: (r['level'], r['level_name']))
        self.bua = collections.defaultdict(list)
        self.unit_bua = collections.defaultdict(list)
        for r in rows('building_units_allowed'):
            self.bua[r['building']].append(r)
            self.unit_bua[r['unit']].append(r)
        self.variants = collections.defaultdict(list)
        for r in rows('building_culture_variants'):
            self.variants[r['building']].append(r)
        self.groups_of_unit = collections.defaultdict(set)
        for r in rows('units_to_groupings_military_permissions'):
            self.groups_of_unit[r['unit']].add(r['military_group'])
        self.factions = {r['key']: r for r in gdb.table('factions')['rows']}
        self.culture_of = {r['subculture']: r['culture'] for r in gdb.table('cultures_subcultures')['rows']}
        # availability: which sets each campaign faction uses, which sets each chain is in
        av = [r for r in gdb.table('building_chain_availabilities')['rows'] if r['campaign'] in ('', CAMPAIGN)]
        by_fac, by_sub = collections.defaultdict(set), collections.defaultdict(set)
        for r in av:
            if r['faction']:
                by_fac[r['faction']].add(r['set_id'])
            elif r['sub_culture']:
                by_sub[r['sub_culture']].add(r['set_id'])
        self.chain_sets = collections.defaultdict(set)
        for r in rows('building_chain_availability_sets'):
            self.chain_sets[r['building_chain']].add(r['id'])
        if campaign_factions is None:
            campaign_factions = [k for k, f in self.factions.items() if not f.get('is_rebel')]
        self.campaign_factions = [f for f in campaign_factions if f in self.factions]
        self.faction_sets = {}
        for f in self.campaign_factions:
            sub = self.factions[f]['subculture']
            self.faction_sets[f] = by_fac.get(f) or by_sub.get(sub, set())
        self._builders = {}
        self.areas = area_tokens(self.chains)

    # ---- chains ------------------------------------------------------------------------------------------
    def builders(self, chain):
        """Campaign factions that can put up this chain."""
        if chain not in self._builders:
            sets = self.chain_sets.get(chain, set())
            self._builders[chain] = {f for f, s in self.faction_sets.items() if s & sets}
        return self._builders[chain]

    def area_of(self, chain):
        best = ''
        for t in self.areas:
            if re.search(r'(^|_)' + re.escape(t) + r'(_|$)', chain) and len(t) > len(best):
                best = t
        return best

    def kind(self, chain):
        a = self.area_of(chain)
        if NATIVE_RE.search(chain):
            return 'local'
        if a and 'main_building' in chain:
            return 'town'
        if a and 'garrison' in chain:
            return 'garrison'
        return 'faction'

    def area_name(self, tok):
        for k in ('realms_name_' + tok, 'ui_text_replacements_localised_text_phar_main_province_name_' + tok,
                  'ui_text_replacements_localised_text_phar_map_realm_' + tok):
            v = self.tr(k, '')
            if v and not v.startswith('{{'):
                return v
        return getattr(self, 'area_names', {}).get(tok) or tok.replace('_', ' ').title()

    def level_name(self, level):
        for v in self.variants.get(level, []):
            n = self.tr('building_culture_variants_name_' + v['building'] + (v['culture'] or '') + (v['subculture'] or '')
                        + (v['faction'] or ''), '')
            if n:
                return n.strip()
        old = getattr(self, 'alias', {}).get(level)   # a level a mod copied: the original's name
        return self.level_name(old) if old else ''

    def chain_label(self, chain):
        kind, a = self.kind(chain), self.area_of(chain)
        an = self.area_name(a) if a else ''
        if kind == 'local':
            return f"{an}: local recruitment ({'major' if NATIVE_RE.search(chain).group(1) == 'a' else 'minor'} towns)"
        if kind == 'town':
            size = 'major, landmark' if 'major_poc' in chain else 'major' if '_major_' in chain else 'minor'
            res = chain.split(a, 1)[1].strip('_').replace('_', ' ')
            return f"{an}: town centre ({size}{', ' + res if res else ''})"
        if kind == 'garrison':
            return f"{an}: garrison ({'major' if 'type_a' in chain else 'minor'} towns)"
        names = [self.level_name(l['level_name']) for l in self.chain_levels.get(chain, []) if not l['level_name'].endswith('_ruin')]
        names = [n for n in names if n]
        return (names[-1] if names else chain) + ''

    def recruit_levels(self, chain):
        return [l for l in self.chain_levels.get(chain, []) if not l['level_name'].endswith('_ruin')]

    def builders_label(self, fs):
        if not fs:
            return 'no faction in the Dynasties campaign'
        if len(fs) >= 0.8 * max(1, len(self.campaign_factions)):
            return 'every faction'
        subs = collections.defaultdict(set)
        for f in self.campaign_factions:
            subs[self.factions[f]['subculture']].add(f)
        parts, left = [], set(fs)
        for s, members in sorted(subs.items(), key=lambda kv: -len(kv[1])):
            if len(members) > 1 and members <= left:
                parts.append(self.tr('cultures_subcultures_name_' + s, s)); left -= members
        parts += sorted(self.tr('factions_screen_name_' + f, f) for f in left)
        return ', '.join(parts[:6]) + (f' and {len(parts) - 6} more' if len(parts) > 6 else '')

    def catalog(self, extra_chains=()):
        """Chains that recruit units (or come from a mod's new areas), for the recruitment picker."""
        out = []
        recruiting = {self.levels[b]['chain'] for b in self.bua if b in self.levels}
        for c in sorted(recruiting | set(extra_chains)):
            if c not in self.chains:
                continue
            lv = self.recruit_levels(c)
            if not lv:
                continue
            fs = self.builders(c)
            units = collections.Counter(r['unit'] for l in lv for r in self.bua.get(l['level_name'], []))
            out.append({'key': c, 'name': self.chain_label(c), 'kind': self.kind(c), 'area': self.area_of(c),
                        'builders': self.builders_label(fs), 'n_builders': len(fs),
                        'levels': [{'level': l['level'], 'key': l['level_name'], 'name': self.level_name(l['level_name'])}
                                   for l in lv],
                        'units': len(units)})
        out.sort(key=lambda x: (KIND_ORDER[x['kind']], x['name'].lower()))
        return out

    # ---- units -------------------------------------------------------------------------------------------
    def unit_sources(self, unit):
        """Where a unit is recruited: [{chain, from, faction}]."""
        best = {}
        for r in self.unit_bua.get(unit, []):
            l = self.levels.get(r['building'])
            if not l or l['level_name'].endswith('_ruin'):
                continue
            k = (l['chain'], r['faction'])
            best[k] = min(best.get(k, 1 << 30), l['level'])
        return [{'chain': c, 'from': lv, 'faction': f} for (c, f), lv in sorted(best.items())]

    def groups_for(self, sources):
        out = set()
        for s in sources:
            fs = [s['faction']] if s.get('faction') else self.builders(s['chain'])
            out |= {self.factions[f]['military_group'] for f in fs if f in self.factions}
        return out


def apply_recruit(ix, gdb, defs, spec, new, out, log):
    """Replace a cloned unit's campaign recruitment rows with the spec's "recruit" list."""
    srcs = spec.get('recruit') or []
    out['building_units_allowed'] = []
    out['units_to_groupings_military_permissions'] = []
    used = gdb.keys_of('building_units_allowed', 'key')
    seen = set()
    lines = []
    for s in srcs:
        c = s.get('chain')
        if c not in ix.chains:
            raise uc.Problem(f"recruitment: '{c}' is not a building chain")
        f = s.get('faction') or ''
        if f and f not in ix.factions:
            raise uc.Problem(f"recruitment: faction '{f}' does not exist")
        try:
            frm = int(s.get('from', 0))
        except (TypeError, ValueError):
            raise uc.Problem(f"recruitment: {ix.chain_label(c)}: the level must be a number")
        lv = [l for l in ix.recruit_levels(c) if l['level'] >= frm]
        if not lv:
            raise uc.Problem(f"recruitment: {ix.chain_label(c)} has no level {frm} or higher")
        for l in lv:
            b = l['level_name']
            if (b, f) in seen:
                continue
            seen.add((b, f))
            tmpl = next((r for r in ix.bua.get(b, []) if bool(r['faction']) == bool(f)), None) or \
                next((r for r in ix.bua.get(b, [])), None)
            row = dict(tmpl) if tmpl else uc._template(gdb, defs, 'building_units_allowed', {'required_influence': 'low_influence'})
            row.update({'building': b, 'unit': new, 'faction': f, 'enabled': bool(f), 'campaign': row.get('campaign', '')})
            row['key'] = uc.fresh_int(f'building_units_allowed:{new}:{b}:{f}', used)
            out['building_units_allowed'].append(row)
        who = (ix.tr('factions_screen_name_' + f, f) + ' only') if f else ix.builders_label(ix.builders(c))
        names = [ix.level_name(l['level_name']) for l in lv]
        lines.append(f"campaign: {ix.chain_label(c)}, from {names[0] or 'level ' + str(lv[0]['level'])} up "
                     f"({len(lv)} level{'s' if len(lv) > 1 else ''}); built by {who}")
    groups = ix.groups_for(srcs)
    for g in sorted(groups):
        out['units_to_groupings_military_permissions'].append({'unit': new, 'military_group': g, 'can_be_used_by_fort_colonel': False})
    if any(ix.kind(s['chain']) in ('local', 'town', 'garrison') for s in srcs):
        ud = out.get('unit_ui_details') or []
        if ud:
            for r in ud:
                r['regular_recruitment_subpool'] = 'native'
        else:
            out['unit_ui_details'] = [{'unit': new, 'special_recruitment_subpool': '', 'regular_recruitment_subpool': 'native'}]
        lines.append('campaign: recruited as a local unit (the native recruitment pool)')
    if not srcs:
        lines.append('campaign: not recruited in the campaign')
    elif not groups:
        log.setdefault('notes', []).append('No campaign faction can build the chosen buildings, so no faction can recruit it.')
    else:
        lines.append(f'campaign: {len(groups)} military group{"s" if len(groups) > 1 else ""} may recruit it')
    log.setdefault('factions', []).extend(lines)


def overview(ix, faction, region_areas=None, mod_units=(), mod_chains=(), owned=None):
    """Everything a faction can recruit in the campaign, and from where.
    region_areas: area token -> number of regions; owned: area token -> the faction's starting regions there."""
    if faction not in ix.factions:
        raise uc.Problem(f"unknown faction '{faction}'")
    g = ix.factions[faction]['military_group']
    blocks = collections.OrderedDict()
    blocked = collections.defaultdict(set)
    shared_cut = 0.8 * max(1, len(ix.campaign_factions))
    for c in sorted({l['chain'] for l in ix.levels.values()}):
        if faction not in ix.builders(c):
            continue
        units = collections.OrderedDict()
        for l in ix.recruit_levels(c):
            for r in ix.bua.get(l['level_name'], []):
                if r['faction'] not in ('', faction):
                    continue
                if g not in ix.groups_of_unit.get(r['unit'], set()):
                    blocked[r['unit']].add(c)
                    continue
                units.setdefault(r['unit'], l)
        if not units:
            continue
        kind, area = ix.kind(c), ix.area_of(c)
        if kind in ('local', 'town', 'garrison') and area:
            head = ('area', area)
        else:
            head = ('shared', '') if len(ix.builders(c)) >= shared_cut else ('faction', '')
        name = ix.chain_label(c)
        if kind == 'town':   # one entry for all of an area's town centres
            name = f'{ix.area_name(area)}: town centres'
        b = blocks.setdefault(head, collections.OrderedDict())
        e = b.setdefault(name, {'chain': c, 'name': name, 'kind': kind, 'mod': c in mod_chains, 'units': collections.OrderedDict()})
        for u, l in units.items():
            if u not in e['units']:
                e['units'][u] = {'key': u, 'level': l['level'], 'level_name': ix.level_name(l['level_name']), 'mod': u in mod_units}
    out = []
    titles = {'faction': 'Its own buildings', 'shared': 'Buildings every faction can put up'}
    for (what, area), chains in blocks.items():
        seen, cl = set(), []
        for e in sorted(chains.values(), key=lambda x: (KIND_ORDER[x['kind']], x['name'].lower())):
            sig = (e['name'], tuple(e['units']))
            if sig in seen:      # a faction and a province version of the same building
                continue
            seen.add(sig)
            e['units'] = list(e['units'].values())
            cl.append(e)
        out.append({'kind': what, 'area': area,
                    'title': f'Local units: {ix.area_name(area)}' if what == 'area' else titles[what],
                    'regions': (region_areas or {}).get(area), 'owned': (owned or {}).get(area, 0),
                    'mod': any(e['mod'] for e in cl), 'units': len({u['key'] for e in cl for u in e['units']}), 'chains': cl})
    order = {'faction': 0, 'shared': 2, 'area': 1}
    out.sort(key=lambda b: (order[b['kind']], -b['owned'], not b['mod'], b['title']))
    notes = [{'unit': u, 'chains': sorted(cs)} for u, cs in sorted(blocked.items()) if u in mod_units]
    return {'faction': faction, 'group': g, 'blocks': out, 'blocked': notes}


def agreement(ix, gdb, spec, new, over, removals, unit_label, problems, warnings):
    """Where a mod's unit recruitment and its building unit lists disagree. Recruitment is a building level listing a
    unit, and two parts of a mod can speak about one level: a changed unit's own recruitment ("recruited from exactly
    these buildings") and a changed building's units ("this level recruits exactly these units"). Adding from either
    side is fine: both editors show it. But when one side takes a game unit out of a level and the other explicitly
    keeps it there, the build would follow whichever removes it, silently; that is reported.
    Also warned about: a unit set to not be recruited that another part recruits, and a unit recruited from a
    building that a new building of the mod replaces for some factions, where the new one doesn't list it."""
    import building_creator as bc
    game_at = collections.defaultdict(set)            # level -> units the game recruits there (any faction)
    for r in gdb.table('building_units_allowed')['rows']:
        if not r['faction']:
            game_at[r['building']].add(r['unit'])
    lv_label = lambda k: f"{ix.chain_label(ix.levels[k]['chain'])}, {ix.level_name(k) or 'level ' + str(ix.levels[k]['level'])}" if k in ix.levels else k
    # what each changed building says about its levels
    said_by_building = {}                              # level -> (units it lists, label)
    for b in spec.get('buildings') or []:
        if b.get('kind') != 'change' or b.get('chain') not in ix.chains:
            continue
        lvls = [l for l in bc.levels_of(gdb, b['chain']) if not bc.is_ruin(l)]
        for l, ls in zip(lvls, b.get('levels') or []):
            if (ls or {}).get('units') is not None:
                said_by_building[l['level_name']] = (set(ls['units']), f"Changed building {ix.chain_label(b['chain'])}")
    # what each changed unit with its own recruitment list says
    for u in spec.get('units') or []:
        if u.get('kind') != 'change' or 'recruit' not in u:
            continue
        key, covered = u.get('unit'), set()
        for s in u.get('recruit') or []:
            if not s.get('faction') and s.get('chain') in ix.chains:
                try:
                    frm = int(s.get('from', 0))
                except (TypeError, ValueError):
                    continue
                covered |= {l['level_name'] for l in ix.recruit_levels(s['chain']) if l['level'] >= frm}
        for lv, (listed, blabel) in said_by_building.items():
            if key not in game_at.get(lv, ()):
                continue                               # not the game's: adding it from either side is fine
            if (lv in covered) != (key in listed):
                ulabel = unit_label(u)
                problems.append(f"{ulabel} and {blabel} disagree about {lv_label(lv)}: "
                                + (f"the unit's recruitment keeps it there, but the building's units take it out."
                                   if lv in covered else f"the unit's recruitment takes it out, but the building's units keep it.")
                                + " Make them agree (change one of the two).")
    # final recruitment rows: the game's, less what the mod takes out, with its changes and new rows
    t = 'building_units_allowed'
    final = {r['key']: r for r in gdb.table(t)['rows'] if (r['key'],) not in removals.get(t, set())}
    for r in over.get(t, []):
        final[r['key']] = r
    rows = list(final.values()) + list(new.get(t, []))
    by_unit = collections.defaultdict(list)
    for r in rows:
        by_unit[r['unit']].append(r)
    # a unit set to not be recruited, that another part still recruits
    for u in spec.get('units') or []:
        if u.get('recruit') == [] and u.get('kind') != 'change':
            at = sorted({lv_label(r['building']) for r in by_unit.get(u.get('key'), [])})
            if at:
                warnings.append(f"{unit_label(u)} is set to not be recruited in the campaign, but other parts of this mod recruit it "
                                f"({'; '.join(at[:3])}{'…' if len(at) > 3 else ''}).")
    # a building replaced by a new one for some factions: units recruited from the old one only through this mod
    new_levels = collections.defaultdict(list)          # chain -> its level keys (new chains of this mod)
    for r in new.get('building_levels', []):
        new_levels[r['chain']].append(r['level_name'])
    for b in spec.get('buildings') or []:
        if b.get('kind') == 'change' or not b.get('replace') or not b.get('factions') or b.get('clone_from') not in ix.chains:
            continue
        old = {l['level_name'] for l in ix.recruit_levels(b['clone_from'])}
        mine = set(new_levels.get(b.get('key'), []))
        listed = {r['unit'] for r in rows if r['building'] in mine}
        for u in spec.get('units') or []:
            key = u.get('unit') if u.get('kind') == 'change' else u.get('key')
            if key in listed:
                continue
            if any(r['building'] in old and (not r['faction'] or r['faction'] in b['factions']) for r in by_unit.get(key, [])):
                warnings.append(f"{unit_label(u)} is recruited from {ix.chain_label(b['clone_from'])}, which Building {b.get('name') or b.get('key')} "
                                f"replaces for {len(b['factions'])} faction{'s' if len(b['factions']) > 1 else ''}: those factions can't recruit it "
                                f"unless it is added to the new building's levels.")
