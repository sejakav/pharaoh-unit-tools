"""New provinces and regions moved between provinces on the Dynasties campaign map (phar_combi).

Spec (inside a mod spec's "campaign"):
  "provinces": [{"id": "p1", "name": "Wadi Hammamat", "like": "<province key>", "capital": "<region ref>"}]
  "moves":     {"<existing region key>": "<province ref>"}
  splits[i]["province"] may be a province ref too.
A province ref is an existing province key or "new:<id>"; a region ref is an existing region key or
"split:<id>" (a new region made by a split).

What a new province needs, all made here:
  * provinces row and name; copies of the "like" province's seasons, mercenary pool, edicts and resource pools.
  * its capital is a major settlement: the capital's primary and secondary building slots and its main
    building follow the "like" province's capital (Assembly Kit start rows).
Moving an existing region changes a row of region_to_province_junctions, whose key is (province, region):
a mod can't take a base-game row away, so the pack carries the whole table in place of the base game's.
A province's capital can't move (its province would lose its capital).
"""
import re

CAMPAIGN = 'phar_combi'
KEY_PREFIX = 'phar_mod_'
COPY_TABLES = ('season_province_effect_bundles', 'province_to_mercenary_set_junctions',
               'provincial_initiatives_to_subculture_junctions', 'pooled_resource_to_province_junctions')
JUNCTIONS = 'region_to_province_junctions'


def slug(name):
    return re.sub(r'[^a-z0-9]+', '_', (name or '').lower()).strip('_')[:40]


def province_key(name):
    return KEY_PREFIX + slug(name)


class Plan:
    """Province changes of a campaign spec, resolved against the base game's database."""

    def __init__(self, gdb, camp, tr=lambda k, f: f):
        self.gdb, self.tr = gdb, tr
        self.problems, self.warnings = [], []
        self.base_prov = {}                       # region -> province (base game)
        self.base_cap = {}                        # province -> capital region
        for r in gdb.table(JUNCTIONS)['rows']:
            self.base_prov[r['region']] = r['province']
            if r['is_capital']:
                self.base_cap[r['province']] = r['region']
        self.provinces = {r['key'] for r in gdb.table('provinces')['rows']}
        self.new = []                             # dicts: id, name, key, like, capital (ref)
        self.key_of = {}                          # 'new:<id>' -> key
        taken = set(self.provinces)
        names = {tr('provinces_onscreen_' + p, '').lower() for p in self.provinces}
        for p in camp.get('provinces') or []:
            name = (p.get('name') or '').strip()
            label = name or 'New province'
            key = province_key(name) if name else ''
            if not name:
                self.problems.append('New province: give it a name.')
            elif not slug(name):
                self.problems.append(f'{label}: use some letters or digits in the name.')
            elif key in taken:
                self.problems.append(f'{label}: another province already has the key {key}; change the name.')
            elif name.lower() in names:
                self.warnings.append(f'{label}: another province already has this name.')
            taken.add(key)
            q = dict(p, name=name, key=key, label=label)
            self.new.append(q)
            self.key_of['new:' + str(p.get('id'))] = key
        self.moves = {}
        for reg, ref in (camp.get('moves') or {}).items():
            if reg not in self.base_prov:
                self.problems.append(f'{reg}: not a region of the map.'); continue
            key = self.resolve(ref)
            if not key:
                self.problems.append(f"{self.rname(reg)}: its new province doesn't exist any more."); continue
            if key == self.base_prov[reg]:
                continue
            if self.base_cap.get(self.base_prov[reg]) == reg:
                self.problems.append(f'{self.rname(reg)} is the capital of {self.pname(self.base_prov[reg])}: '
                                     "a province's capital stays in its province."); continue
            self.moves[reg] = key

    # ---- names and refs
    def rname(self, reg):
        return getattr(self, 'new_names', {}).get(reg) or self.tr('regions_onscreen_' + reg, reg)

    def pname(self, key):
        for p in self.new:
            if p['key'] == key:
                return p['label']
        return self.tr('provinces_onscreen_' + key, key)

    def resolve(self, ref):
        """Province key of a province ref ('' when it names nothing)."""
        if not ref:
            return ''
        if ref.startswith('new:'):
            return self.key_of.get(ref, '')
        return ref if ref in self.provinces else ''

    def province_of(self, reg):
        """Province of an existing region after the moves."""
        return self.moves.get(reg) or self.base_prov.get(reg, '')

    # ---- checks that need the new regions
    def check(self, split_regions):
        """split_regions: {'split:<id>': (region key, province key, label)} for the splits of the spec."""
        members = {}
        for reg, key in self.moves.items():
            members.setdefault(key, []).append(reg)
        for ref, (rk, pk, _) in split_regions.items():
            members.setdefault(pk, []).append(rk)
        self.capitals = {}                         # new province key -> capital region key
        self.new_names = {rk: label for rk, _, label in split_regions.values()}
        for p in self.new:
            if not p['key']:
                continue
            mem = members.get(p['key'], [])
            if not mem:
                self.problems.append(f"{p['label']}: put at least one region in it (a region's Province, or a new region's)."); continue
            cap = p.get('capital') or ''
            if cap.startswith('split:'):
                capkey = split_regions.get(cap, ('',))[0]
            else:
                capkey = cap
            if not capkey or capkey not in mem:
                if len(mem) == 1:
                    capkey = mem[0]
                else:
                    self.problems.append(f"{p['label']}: choose its capital."); continue
            self.capitals[p['key']] = capkey
            like = p.get('like') or ''
            if like not in self.provinces:
                self.problems.append(f"{p['label']}: choose a province its seasons, buildings and edicts follow."); continue
            if like not in self.base_cap:
                self.problems.append(f"{p['label']}: {self.pname(like)} has no capital to copy."); continue
        for p in self.new:
            p['capital_key'] = self.capitals.get(p['key'], '')
        return self

    # ---- database rows
    def db_rows(self):
        """(rows by table, loc) for the new provinces (junction rows of new regions come with the regions)."""
        rows = {'provinces': []}
        loc = []
        for t in COPY_TABLES:
            rows[t] = []
        src = {t: self.gdb.table(t)['rows'] for t in COPY_TABLES}
        for p in self.new:
            if not p['key']:
                continue
            rows['provinces'].append({'key': p['key']})
            loc.append(('provinces_onscreen_' + p['key'], p['name'], False))
            for t in COPY_TABLES:
                for r in src[t]:
                    if r.get('province') == p.get('like'):
                        rows[t].append(dict(r, province=p['key']))
        return {t: v for t, v in rows.items() if v}, loc

    def needs_table(self):
        """Does region_to_province_junctions need replacing (existing regions moved or made a capital)?"""
        return bool(self.moves)

    def junction_table(self):
        """The base game's region_to_province_junctions rows with the moves made."""
        caps = set(self.capitals.values())
        out = []
        for r in self.gdb.table(JUNCTIONS)['rows']:
            if r['region'] in self.moves:
                r = dict(r, province=self.moves[r['region']], is_capital=r['region'] in caps)
            out.append(r)
        return out

    def summary(self):
        out = []
        for p in self.new:
            if p['key']:
                out.append(f"{p['name']} ({p['key']}): new province, capital {self.rname(p.get('capital_key', ''))}, "
                           f"seasons and buildings like {self.pname(p.get('like', ''))}")
        for reg, key in self.moves.items():
            out.append(f'{self.rname(reg)}: moved from {self.pname(self.base_prov[reg])} to {self.pname(key)}')
        return out


# --------------------------------------------------------------------------- Assembly Kit start rows
def start_level(gdb, like, current):
    """The main building of a new major settlement: the like-capital's chain at level 1, or its ruin (level 0)
    when the settlement starts as a ruin."""
    bl = {r['level_name']: r for r in gdb.table('building_levels')['rows']}
    r = bl.get(like)
    if not r:
        return like
    want = 0 if (bl.get(current) or {}).get('level') == 0 else 1
    same = [x for x in bl.values() if x['chain'] == r['chain'] and x['level'] == want]
    return same[0]['level_name'] if same else like


def allowed_superchains(gdb, templates):
    out = set()
    for r in gdb.table('slot_template_to_building_superchain_junctions')['rows']:
        if r['slot_template'] in templates:
            out.add(r['building_superchain'])
    return out


def superchain_of(gdb):
    bl = {r['level_name']: r['chain'] for r in gdb.table('building_levels')['rows']}
    bc = {r['key']: r['building_superchain'] for r in gdb.table('building_chains')['rows']}
    return lambda b: bc.get(bl.get(b, ''), '')


def ak_apply(plan, tab, sp_regions, fresh, region_ids):  # noqa: C901
    """Province changes in the Assembly Kit tables (XmlTable objects by name; they already hold the new regions).
    region_ids: region key -> start_pos_regions id (phar_combi)."""
    gdb = plan.gdb
    J = tab[JUNCTIONS]
    for p in plan.new:
        if not p['key'] or not p.get('capital_key'):
            continue
        t = tab['provinces'].find(key=p['like'])[0]
        tab['provinces'].add_copy(t, p['key'], key=p['key'], onscreen=p['name'])
    for reg, key in plan.moves.items():
        for r in J.find(region=reg):
            J.set(r, 'province', key)
            J.set(r, 'is_capital', 0)
    ST, S = tab['start_pos_region_slot_templates'], tab['start_pos_settlements']
    sc = superchain_of(gdb)
    for p in plan.new:
        cap = p.get('capital_key')
        if not p['key'] or not cap:
            continue
        for r in J.find(region=cap):
            J.set(r, 'province', p['key'])
            J.set(r, 'is_capital', 1)
        like_cap = plan.base_cap[p['like']]
        # building slots: primary and secondary as the like-capital's, the rest (infrastructure, port) kept
        for r in ST.find(campaign=CAMPAIGN, region=cap):
            if r['fields']['slot_type'] in ('primary', 'secondary'):
                ST.delete(r)
        new_templates = []
        for r in ST.find(campaign=CAMPAIGN, region=like_cap):
            f = r['fields']
            if f['slot_type'] in ('primary', 'secondary'):
                sid = fresh()
                ST.add_copy(r, sid + CAMPAIGN + cap + f['slot_type'] + f['slot_template'], id=sid, region=cap)
                new_templates.append(f['slot_template'])
        ok = allowed_superchains(gdb, new_templates)
        rid = region_ids.get(cap)
        lt = S.find(settlement_id='settlement:' + like_cap, region=region_ids.get(like_cap))
        for s in S.find(settlement_id='settlement:' + cap, region=rid):
            if lt and lt[0]['fields'].get('primary_building'):
                S.set(s, 'primary_building', start_level(gdb, lt[0]['fields']['primary_building'],
                                                         s['fields'].get('primary_building')))
            for i in range(1, 6):
                b = s['fields'].get(f'building{i}')
                if b and sc(b) not in ok:
                    S.set(s, f'building{i}', '')
