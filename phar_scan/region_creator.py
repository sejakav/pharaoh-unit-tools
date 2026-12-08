"""New campaign-map regions: database rows for the game, for CAIME and for the Assembly Kit.

A new region is made from a template region (whose settlement settings it copies) and goes into a
province. Its campaign_map_regions index is the next free one on the campaign map, so the regions
already there keep their numbers and map_data stays in step (see fix_map_data.py).
"""
import hashlib

CAMPAIGN = 'phar_combi'


class RegionSpec:
    def __init__(self, key, name, template, province=None, colour=None, battle_name=None):
        self.key, self.name, self.template = key, name, template
        self.province, self.colour, self.battle_name = province, colour, battle_name or name


def used_colours(gdb):
    return {(r['r'], r['g'], r['b']) for r in gdb.table('regions')['rows']}


def pick_colour(gdb, key, taken=()):
    """A colour no region uses, at least 12 away (per channel sum) from every other."""
    used = used_colours(gdb) | set(taken)
    h = hashlib.sha1(key.encode()).digest()
    for i in range(0, 4000):
        c = tuple((h[j] + 37 * i * (j + 1)) % 224 + 16 for j in range(3))
        if all(abs(c[0] - u[0]) + abs(c[1] - u[1]) + abs(c[2] - u[2]) >= 12 for u in used):
            return c
    raise ValueError('no free colour')


def next_index(gdb, campaign=CAMPAIGN, extra=0):
    return max(r['index'] for r in gdb.table('campaign_map_regions')['rows'] if r['campaign_map'] == campaign) + 1 + extra


def build(gdb, specs, warn, campaign=CAMPAIGN):
    """(new_rows by table, loc) for the game, plus the index each region got."""
    regions = {r['key']: r for r in gdb.table('regions')['rows']}
    rtp = gdb.table('region_to_province_junctions')['rows']
    cms = {r['settlement_id']: r for r in gdb.table('campaign_map_settlements')['rows']}
    rel = gdb.table('region_religions')['rows']
    out = {t: [] for t in ('regions', 'campaign_map_regions', 'region_to_province_junctions',
                           'campaign_map_settlements', 'region_religions')}
    loc, taken = [], []
    for n, s in enumerate(specs):
        if s.key in regions:
            warn(f'{s.key}: a region with this key already exists'); continue
        t = regions.get(s.template)
        if not t:
            warn(f'{s.key}: template region {s.template} not found'); continue
        prov = s.province or next((r['province'] for r in rtp if r['region'] == s.template), None)
        if not prov:
            warn(f'{s.key}: no province given and the template has none'); continue
        colour = tuple(s.colour) if s.colour else pick_colour(gdb, s.key, taken)
        if colour in used_colours(gdb) or colour in taken:
            warn(f'{s.key}: colour {colour} is already used by another region'); continue
        taken.append(colour); s.colour = colour
        s.index = next_index(gdb, campaign, n)
        out['regions'].append(dict(t, key=s.key, r=colour[0], g=colour[1], b=colour[2]))
        out['campaign_map_regions'].append({'campaign_map': campaign, 'region': s.key, 'index': s.index})
        out['region_to_province_junctions'].append({'province': prov, 'region': s.key, 'is_capital': False})
        tc = cms.get('settlement:' + s.template)
        if tc:
            out['campaign_map_settlements'].append(dict(tc, settlement_id='settlement:' + s.key))
        for r in rel:
            if r['region'] == s.template:
                out['region_religions'].append(dict(r, region=s.key))
        loc.append(('regions_onscreen_' + s.key, s.name, False))
        loc.append(('regions_battle_name_' + s.key, s.battle_name, False))
        s.province = prov
    return {k: v for k, v in out.items() if v}, loc


def caime_rows(rows):
    """The tables CAIME reads to know the regions of a map."""
    return {t: rows[t] for t in ('regions', 'campaign_map_regions', 'region_to_province_junctions', 'provinces') if t in rows}
