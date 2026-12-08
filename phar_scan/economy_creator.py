"""Region economy: a town's resource and its starting buildings, for game regions and new ones.

How Pharaoh sets a town up (Assembly Kit, built into the campaign start by BOB):
  start_pos_region_slot_templates   a region's slots: primary (the main building), secondary (the town's building
                                    slots), port, infrastructure (outside the walls); each names a slot template
  slot_template_to_building_superchain_junctions   what each slot template can hold (database too)
  start_pos_settlements             the buildings a town starts with: primary_building, building1-5, port_building
  campaign_map_settlements          production_type: the resource icon of the town
A minor town's resource is its primary slot template (phar_main_minor_primary_<area>_<resource>): its main building
makes that resource. Changing it swaps the template for the same area's template of the new resource, the main
building for the same level of the new chain, and the icon; the town's own secondary template gets the new resource's
buildings (as other towns of the area with that resource have them), and starting buildings of the old resource are
replaced by the new resource's.

Spec (campaign spec "economy"): {"<region>": {"resource": "gold", "primary": "<building level>",
                                              "secondary": ["<building level>", ...], "port": "<building level or ''>",
                                              "public_order": 0}}
(Population and wealth are left alone: every region has the same default values, which Pharaoh doesn't use.)
"""
import collections, re
import unit_creator as uc

CAMPAIGN = 'phar_combi'
RESOURCES = ('food', 'stone', 'gold', 'bronze', 'wood')
TOKENS = {'food': 'food', 'farm': 'food', 'stone': 'stone', 'gold': 'gold', 'bronze': 'bronze', 'wood': 'wood', 'forest': 'wood'}
# words in building names that tie a building to a resource
WORDS = {'food': {'food', 'farm', 'cattle', 'fishery', 'fruit'}, 'wood': {'wood', 'lumber', 'forest'},
         'stone': {'stone'}, 'gold': {'gold'}, 'bronze': {'bronze'}}
RES_RE = re.compile(r'_(food|farm|stone|gold|bronze|wood|forest)(?=(_sea)?(_primary|_secondary)?$)')
SECONDARY = [f'building{i}' for i in range(1, 6)]
JUNC = 'slot_template_to_building_superchain_junctions'


def resource_of_template(t):
    m = RES_RE.search(t or '')
    return TOKENS[m.group(1)] if m else None


def template_for(t, res):
    """The same template for another resource ('farm' style names keep their style), or None."""
    m = RES_RE.search(t or '')
    if not m:
        return None
    word = m.group(1)
    if word in ('farm', 'forest') or (word in ('stone', 'gold', 'bronze') and t.startswith('troy_')):
        new = {'food': 'farm', 'wood': 'forest'}.get(res, res)
    else:
        new = res
    return t[:m.start(1)] + new + t[m.end(1):]


def resources_of(name):
    toks = set(name.split('_'))
    return {r for r, ws in WORDS.items() if toks & ws}


class Economy:
    def __init__(self, gdb, tables, tr):
        """tables: XmlTable objects for start_pos_regions, start_pos_settlements, start_pos_region_slot_templates,
        campaign_map_settlements (and slot_template_to_building_superchain_junctions when the Assembly Kit has it)."""
        self.gdb, self.t, self.tr = gdb, tables, tr
        self.ST = collections.defaultdict(set)
        for r in gdb.table(JUNC)['rows']:
            self.ST[r['slot_template']].add(r['building_superchain'])
        self.extra = collections.defaultdict(set)     # what this mod lets a template hold
        self.templates = gdb.keys_of('slot_templates', 'key')
        self.chains = {r['key']: r for r in gdb.table('building_chains')['rows']}
        self.sup_chains = collections.defaultdict(list)
        for k, r in self.chains.items():
            self.sup_chains[r['building_superchain']].append(k)
        self.levels = {r['level_name']: r for r in gdb.table('building_levels')['rows']}
        self.chain_levels = collections.defaultdict(list)
        for r in self.levels.values():
            if not r['level_name'].endswith('_ruin'):
                self.chain_levels[r['chain']].append(r)
        for v in self.chain_levels.values():
            v.sort(key=lambda r: r['level'])
        self.unlocks = {(r['building_chain'], r['level']): r['active_slot_count'] for r in gdb.table('campaign_building_chain_slot_unlocks')['rows']}
        self.prod_types = {r['type'] for r in gdb.table('settlement_production_types')['rows']}
        self.refresh()

    def refresh(self):
        self.region_id = {r['region']: r['id'] for r in self.t['start_pos_regions'].rows() if r.get('campaign') == CAMPAIGN}
        self.slots = collections.defaultdict(lambda: collections.defaultdict(list))
        for r in self.t['start_pos_region_slot_templates'].rows():
            if r.get('campaign') == CAMPAIGN:
                self.slots[r['region']][r['slot_type']].append(r['slot_template'])
        self.settle = {r['region']: r for r in self.t['start_pos_settlements'].rows()}
        self.prod = {r['settlement_id'][len('settlement:'):]: r.get('production_type', '') for r in self.t['campaign_map_settlements'].rows()}

    # ---- reading
    def sup_of(self, level):
        l = self.levels.get(level)
        return self.chains[l['chain']]['building_superchain'] if l and l['chain'] in self.chains else None

    def resource(self, region):
        p = (self.slots[region].get('primary') or [''])[0]
        return resource_of_template(p)

    def area_prefix(self, template):
        m = RES_RE.search(template or '')
        return template[:m.start()] if m else None

    def choices(self, region):
        """Resources this town can switch to: its area has a primary template for them."""
        p = (self.slots[region].get('primary') or [''])[0]
        if not resource_of_template(p):
            return []
        return [r for r in RESOURCES if template_for(p, r) in self.templates]

    def holds(self, template):
        return self.ST.get(template, set()) | self.extra.get(template, set())

    def allowed_levels(self, template):
        out = []
        for sc in sorted(self.holds(template)):
            for c in self.sup_chains.get(sc, []):
                out += [l['level_name'] for l in self.chain_levels.get(c, [])]
        return out

    def slots_open(self, primary_level):
        l = self.levels.get(primary_level)
        return self.unlocks.get((l['chain'], l['level'])) if l else None

    def info(self, region):
        if region not in self.region_id:
            raise uc.Problem(f"'{region}' is not a region of this campaign")
        sl = self.slots[region]
        s = self.settle.get(self.region_id[region], {})
        reg = next((r for r in self.t['start_pos_regions'].rows() if r.get('region') == region and r.get('campaign') == CAMPAIGN), {})
        p, sec, port = (sl.get('primary') or [''])[0], (sl.get('secondary') or [''])[0], (sl.get('port') or [''])[0]
        return {
            'region': region, 'resource': self.resource(region), 'choices': self.choices(region),
            'production_type': self.prod.get(region, ''),
            'templates': {'primary': p, 'secondary': sec, 'port': port, 'infrastructure': list(sl.get('infrastructure') or [])},
            'primary': s.get('primary_building', ''), 'secondary': [s[f] for f in SECONDARY if s.get(f)],
            'port': s.get('port_building', ''), 'infrastructure': [s[f] for f in (f'infrastructure{i}' for i in range(1, 6)) if s.get(f)],
            'allowed': {'primary': self.allowed_levels(p), 'secondary': self.allowed_levels(sec), 'port': self.allowed_levels(port) if port else []},
            'open_slots': self.slots_open(s.get('primary_building', '')),
            'public_order': int(float(reg.get('public_order') or 0)),
        }

    # ---- what a resource brings, learnt from the area's towns of that resource
    def donors(self, region, res):
        p = (self.slots[region].get('primary') or [''])[0]
        area = self.area_prefix(p)
        tpl = template_for(p, res)
        same = [r for r, sl in self.slots.items() if (sl.get('primary') or [''])[0] == tpl and r != region]
        if same:
            return same
        return [r for r, sl in self.slots.items() if self.resource(r) == res and r != region
                and self.area_prefix((sl.get('primary') or [''])[0]) == area]

    def resource_superchains(self, region, res):
        """Secondary-slot buildings of the new resource that the area's towns of that resource can build."""
        count = collections.Counter()
        ds = self.donors(region, res)
        for d in ds:
            for sc in self.ST.get((self.slots[d].get('secondary') or [''])[0], ()):
                if res in resources_of(sc) and 'landmark' not in sc and any(
                        self.chains[c]['chain_category'] == 'money' for c in self.sup_chains.get(sc, [])):
                    count[sc] += 1
        return {sc for sc, n in count.items() if n >= max(1, len(ds) // 3)}, ds

    def starting_resource_building(self, donors, res, allowed_sc):
        c = collections.Counter()
        for d in donors:
            s = self.settle.get(self.region_id.get(d), {})
            for f in SECONDARY:
                b = s.get(f)
                if b and self.sup_of(b) in allowed_sc and res in resources_of(self.sup_of(b)):
                    c[b] += 1
        return c.most_common(1)[0][0] if c else None


def _rekey_slot(table, rec):
    f = rec['fields']   # the key is id, campaign, region, slot type and template run together
    if hasattr(table, 'rekey'):
        table.rekey(rec, f['id'] + f['campaign'] + f['region'] + f['slot_type'] + f['slot_template'])


def apply(econ, spec, gdb, fresh, warn, rname=lambda k: k):
    """Apply the economy spec to the Assembly Kit tables (econ.t). Returns (database rows, override rows, log)."""
    T = econ.t
    new_rows, over_rows, log = collections.defaultdict(list), collections.defaultdict(list), []
    cms_db = {r['settlement_id']: r for r in gdb.table('campaign_map_settlements')['rows']}
    junc_ids = {int(x) for x in gdb.keys_of(JUNC, 'id') | ({r.get('id') for r in T[JUNC].rows()} if T.get(JUNC) else set())
                if str(x).isdigit()}
    for region, ch in (spec or {}).items():
        if region not in econ.region_id:
            raise uc.Problem(f"Region economy: '{region}' is not a region of this campaign")
        name = rname(region)
        notes = []
        rid = econ.region_id[region]
        srec = T['start_pos_settlements'].find(region=rid)
        if not srec:
            raise uc.Problem(f'{name}: it has no town in the campaign start')
        srec = srec[0]
        S = lambda f: srec['fields'].get(f, '')
        res = ch.get('resource')
        cur = econ.resource(region)
        if res and res != cur:
            if res not in econ.choices(region):
                raise uc.Problem(f"{name}: its area has no {res} towns" if cur else f'{name}: a major town has no single resource')
            sl = econ.slots[region]
            p_old = sl['primary'][0]
            p_new = template_for(p_old, res)
            prec = T['start_pos_region_slot_templates'].find(campaign=CAMPAIGN, region=region, slot_type='primary')[0]
            T['start_pos_region_slot_templates'].set(prec, 'slot_template', p_new)
            _rekey_slot(T['start_pos_region_slot_templates'], prec)
            # the main building: the same level of the new resource's chain
            old_main = S('primary_building')
            ol = econ.levels.get(old_main)
            new_chains = [c for sc in econ.ST.get(p_new, ()) for c in econ.sup_chains.get(sc, [])]
            want = (ol['chain'] if ol else '').replace(f'_{cur}', f'_{res}')
            chain = want if want in new_chains else (new_chains[0] if new_chains else None)
            if not chain:
                raise uc.Problem(f'{name}: no main building for {res} in its area')
            lvls = econ.chain_levels[chain]
            new_main = next((l['level_name'] for l in lvls if ol and l['level'] == ol['level']), lvls[0]['level_name'] if lvls else '')
            T['start_pos_settlements'].set(srec, 'primary_building', new_main)
            # the secondary slots: the new resource's buildings
            sec = (sl.get('secondary') or [''])[0]
            add, donors = econ.resource_superchains(region, res)
            sib = template_for(sec, res)
            if sib and sib in econ.templates:          # resource-named secondary template (Troy style): swap it
                srec2 = T['start_pos_region_slot_templates'].find(campaign=CAMPAIGN, region=region, slot_type='secondary')[0]
                T['start_pos_region_slot_templates'].set(srec2, 'slot_template', sib)
                _rekey_slot(T['start_pos_region_slot_templates'], srec2)
                allowed = econ.ST.get(sib, set())
            else:
                missing = sorted(add - econ.ST.get(sec, set()))
                for sc in missing:
                    jid = str(uc.fresh_int(f'{JUNC}:{sec}:{sc}', junc_ids))
                    econ.extra[sec].add(sc)
                    new_rows[JUNC].append({'building_superchain': sc, 'id': jid, 'slot_template': sec})
                    if T.get(JUNC):
                        tpl = T[JUNC].records[0]
                        T[JUNC].add_copy(tpl, jid, building_superchain=sc, id=jid, slot_template=sec)
                allowed = econ.ST.get(sec, set()) | add
                old_specific = [sc for sc in econ.ST.get(sec, set()) if cur and cur in resources_of(sc) and res not in resources_of(sc)]
                if old_specific:
                    warn.append(f'{name}: {cur} buildings can still be built there too')
            # starting buildings of the old resource give way to the new resource's
            starts = [S(f) for f in SECONDARY if S(f)]
            kept = [b for b in starts if not (cur and cur in resources_of(econ.sup_of(b) or '') and res not in resources_of(econ.sup_of(b) or ''))]
            if len(kept) != len(starts) and 'secondary' not in ch:
                nb = econ.starting_resource_building(donors, res, allowed)
                if nb:
                    kept.append(nb)
                ch = dict(ch, secondary=kept)
            # the resource icon
            pt = collections.Counter(econ.prod.get(d) for d in donors if econ.prod.get(d)).most_common(1)
            pt = pt[0][0] if pt else ''
            sid = 'settlement:' + region
            if pt and pt in econ.prod_types:
                for r in T['campaign_map_settlements'].find(settlement_id=sid):
                    T['campaign_map_settlements'].set(r, 'production_type', pt)
                if sid in cms_db:
                    over_rows['campaign_map_settlements'].append(dict(cms_db[sid], production_type=pt))
            econ.refresh()
            notes.append(f'resource: {res} (was {cur}); main building {new_main}')
        info = econ.info(region)
        if 'primary' in ch and ch['primary'] and ch['primary'] != S('primary_building'):
            if ch['primary'] not in info['allowed']['primary']:
                raise uc.Problem(f"{name}: '{ch['primary']}' doesn't go in its main building slot")
            T['start_pos_settlements'].set(srec, 'primary_building', ch['primary'])
            notes.append(f"main building: {ch['primary']}")
        if 'secondary' in ch:
            lst = [b for b in ch['secondary'] if b]
            allowed = set(info['allowed']['secondary'])
            bad = [b for b in lst if b not in allowed]
            if bad:
                raise uc.Problem(f"{name}: {', '.join(bad)} can't go in its building slots")
            if len(lst) > 5:
                raise uc.Problem(f'{name}: a town starts with at most 5 buildings in its slots')
            n_open = econ.slots_open(S('primary_building'))
            if n_open is not None and len(lst) > n_open:
                raise uc.Problem(f"{name}: its main building opens {n_open} building slot(s); it has {len(lst)} buildings")
            supers = [econ.sup_of(b) for b in lst]
            if len(set(supers)) != len(supers):
                warn.append(f'{name}: two of its starting buildings are the same kind')
            old = [S(f) for f in SECONDARY]
            for f, b in zip(SECONDARY, lst + [''] * (5 - len(lst))):
                T['start_pos_settlements'].set(srec, f, b)
            if [b for b in old if b] != lst:
                notes.append('buildings: ' + (', '.join(lst) or 'none'))
        if 'port' in ch:
            pb = ch['port'] or ''
            if pb and not info['templates']['port']:
                raise uc.Problem(f'{name}: it has no port')
            if pb and pb not in info['allowed']['port']:
                raise uc.Problem(f"{name}: '{pb}' doesn't go in its port")
            if pb != S('port_building') and 'port_building' in srec['fields']:
                T['start_pos_settlements'].set(srec, 'port_building', pb)
                notes.append(f'port: {pb or "empty"}')
        if 'public_order' in ch:
            try:
                po = int(ch['public_order'])
            except (TypeError, ValueError):
                raise uc.Problem(f'{name}: public order must be a whole number')
            if not -100 <= po <= 100:
                raise uc.Problem(f'{name}: public order goes from -100 to 100')
            rrec = T['start_pos_regions'].find(region=region, campaign=CAMPAIGN)[0]
            if str(po) != rrec['fields'].get('public_order'):
                T['start_pos_regions'].set(rrec, 'public_order', po)
                notes.append(f'starting public order {po}')
        econ.refresh()
        if notes:
            log.append(f'{name}: ' + '; '.join(notes))
    return new_rows, over_rows, log
