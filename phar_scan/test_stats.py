"""Tests for unit_stats.py (stats with a comparison, round 10).

Written by a separate AI (Claude, builder "stats"), not the original author of phar_scan.
Run: py test_stats.py

Real values: the Assembly Kit's main_units, land_units and battle_entities (TW_AK_DB, default the uploads folder).
The game's weapon, armour, shield, projectile and campaign cost tables were not extracted here; until they are, those
rows are stand-ins made from the record keys (armour 'phar_main_bronze_good_80' -> 80, weapons by tier), marked so
below. With TW_STATS_DB set to a folder holding the game's db/<table>_tables/<file> files (and TW_SCHEMA the RPFM
schema), the real ones are decoded and used instead, and the stand-ins are not made.
"""
import os
import pickle
import re
import statistics
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import akdb
import dbcodec
import editor
import ron
import unit_creator as uc
import unit_stats as us

UP = '/mnt/user-data/uploads/Total War PHARAOH DYNASTIES'
AK = os.environ.get('TW_AK_DB', UP + '/assembly_kit/raw_data/db')
SCHEMA = os.environ.get('TW_SCHEMA', UP + '/phar_scan/schema_ph_dyn.ron')
REAL_DB = os.environ.get('TW_STATS_DB', '')
FIELDS = editor.STAT_FIELDS
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('[PASS] ' if ok else '[FAIL] ') + name + (f': {detail}' if detail and not ok else ''))


def conv(v):
    if not isinstance(v, str):
        return v
    for f in (int, float):
        try:
            return f(v)
        except ValueError:
            pass
    return v


class G:
    """GameDB-like over plain row lists (missing tables are empty, as in GameDB)."""

    def __init__(self, tables):
        self.t = {k: {'rows': v} for k, v in tables.items()}

    def table(self, t):
        return self.t.get(t, {'rows': []})


def defs():
    cache = os.path.join(tempfile.gettempdir(), 'test_stats_schema.pkl')
    if os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(SCHEMA):
        return pickle.load(open(cache, 'rb'))['definitions']
    s = ron.load(SCHEMA)
    pickle.dump(s, open(cache, 'wb'))
    return s['definitions']


class LooseFiles:
    """packindex.GameFiles-like over a folder of extracted files (db/<table>_tables/<file>)."""

    def __init__(self, root):
        self.root, self.where = root, {}
        for dp, _, names in os.walk(root):
            for n in names:
                rel = os.path.relpath(os.path.join(dp, n), root).replace('\\', '/').lower()
                self.where[rel] = ('loose', (rel, 0, False, 0))

    def read(self, path):
        return open(os.path.join(self.root, path), 'rb').read()


def ak_tables():
    cache = os.path.join(tempfile.gettempdir(), 'test_stats_ak.pkl')
    if os.path.exists(cache):
        return pickle.load(open(cache, 'rb'))
    t = {n: [{k: conv(v) for k, v in r.items()} for r in akdb.load_rows(os.path.join(AK, n + '.xml'))]
         for n in ('main_units', 'land_units', 'battle_entities')}
    pickle.dump(t, open(cache, 'wb'))
    return t


def _tail(k):
    m = re.search(r'_(\d+)(?:_[a-z]+)?$', k or '')
    return int(m.group(1)) if m else 0


def _tier_of(k):
    m = re.search(r'tier_(\d+)', k or '')
    return int(m.group(1)) if m else 2


def stand_ins(t):
    """STAND-INS, not CA's values: weapon, armour, shield, projectile and campaign cost rows made from the keys the
    real AK units name, so those parts of the comparison run. Replaced by the real tables when TW_STATS_DB is set."""
    lu = t['land_units']
    out = {'unit_armour_types': [{'key': k, 'armour_value': _tail(k)} for k in sorted({r['armour'] for r in lu if r['armour']})],
           'unit_shield_types': [{'key': k, 'shield_defence_value': _tail(k) // 3, 'shield_armour_value': _tail(k) // 2,
                                  'missile_block_chance': _tail(k)} for k in sorted({r['shield'] for r in lu if r['shield']})],
           'melee_weapons': [{'key': k, 'damage': 20 + 4 * _tier_of(k), 'ap_damage': 3 * _tier_of(k), 'bonus_v_infantry': 0,
                              'bonus_v_large': 0, 'melee_attack_interval': 4.0}
                             for k in sorted({r['primary_melee_weapon'] for r in lu if r['primary_melee_weapon']})],
           'missile_weapons': [{'key': k, 'default_projectile': k + '_p'}
                               for k in sorted({r['primary_missile_weapon'] for r in lu if r['primary_missile_weapon']})]}
    out['projectiles'] = [{'key': r['default_projectile'], 'damage': 20 + 3 * _tier_of(r['key']), 'ap_damage': 2 * _tier_of(r['key']),
                           'effective_range': 150 + 10 * _tier_of(r['key']), 'base_reload_time': 10.0, 'projectile_number': 1}
                          for r in out['missile_weapons']]
    jn = []
    for m in t['main_units']:
        for f, per in (('recruitment_resource_cost', 100), ('upkeep_resource_cost', 20)):
            k = m.get(f)
            if k and not any(j['resource_cost'] == k for j in jn[-4:]):
                jn.append({'resource_cost': k, 'pooled_resource_factor': 'troy_food_units', 'amount': -per * _tier_of(k)})
    seen, out['resource_cost_pooled_resource_junctions'] = set(), []
    for j in jn:
        if j['resource_cost'] not in seen:
            seen.add(j['resource_cost']); out['resource_cost_pooled_resource_junctions'].append(j)
    return out


def real_tables(root, d):
    g = uc.GameDB(LooseFiles(root), d)
    return {t: g.table(t)['rows'] for t in sorted(g.by_table)}


# ---------------------------------------------------------------------------------------------------------------
if not os.path.isdir(AK):
    print(f'[SKIP] no Assembly Kit tables at {AK}')
    sys.exit(0)
ak = ak_tables()
d = defs()

# 0. the stat fields the comparison reads exist in the game's schema
for p, _ in FIELDS:
    t, f = p.split('.', 1)
    v = max(d[t + '_tables'], key=lambda x: x['version'])
    if f not in [x['name'] for x in v['fields']]:
        check(f'schema has {p}', False, 'not in the schema')
check('every price feature reads a schema field', all(
    f in [x['name'] for x in max(d[t + '_tables'], key=lambda x: x['version'])['fields']]
    for t, f in [p.split('.', 1) for p in ('main_units.num_men', 'land_units.melee_attack', 'land_units.primary_ammo', 'land_units.accuracy',
                                            'land_units.bonus_hit_points', 'battle_entities.hit_points', 'battle_entities.run_speed',
                                            'unit_armour_types.armour_value', 'unit_shield_types.shield_defence_value',
                                            'unit_shield_types.shield_armour_value', 'unit_shield_types.missile_block_chance',
                                            'melee_weapons.damage', 'melee_weapons.ap_damage', 'melee_weapons.bonus_v_infantry',
                                            'melee_weapons.bonus_v_large', 'projectiles.damage', 'projectiles.ap_damage',
                                            'projectiles.effective_range', 'projectiles.base_reload_time', 'projectiles.projectile_number')]))

tables = dict(ak)
if REAL_DB:
    real = real_tables(REAL_DB, d)
    print(f'[INFO] real game tables from {REAL_DB}: {", ".join(sorted(real))}')
    tables.update(real)
else:
    print('[INFO] weapon, armour, shield, projectile and cost rows are STAND-INS made from keys (set TW_STATS_DB for the real ones)')
    tables.update(stand_ins(ak))
g = G(tables)
names = {m['unit']: m['unit'] for m in ak['main_units']}
RKG, MILITIA = 'phar_main_pharaoh_elite_royal_khopesh_guards', 'phar_main_nat_low_lower_egyptian_militia'

# 1. an unchanged copy: no warning, worth = its cost, every stat within its similar units' range or marked
sample = [m['unit'] for m in ak['main_units'] if m['unit'].startswith('phar_main') and m['caste'] not in ('hero',)][::9][:60]
bad, worth_off = [], []
for k in sample:
    r = us.compare(g, k, {}, None, FIELDS)
    if r['warnings']:
        bad.append((k, r['warnings'][0]))
    if r['price'] and abs(r['price']['worth'] - r['price']['cost']) > 1:
        worth_off.append((k, r['price']))
check(f'unchanged copies give no warning ({len(sample)} CA units)', not bad, str(bad[:2]))
check('unchanged copies are worth their cost', not worth_off, str(worth_off[:2]))
check('warnings() of an unchanged unit is empty', us.warnings(g, {'clone_from': RKG, 'key': 'x', 'name': 'X'}) == [])

# 2. CA's pricing is learnable: leave-one-out error on melee infantry
ix = us._index(g)
pool = us._base_pool(ix, RKG)
mpool, words = us.price_pool(ix, RKG, pool)
rows = sorted({(tuple(us.features(us.View(r))), float(r['main_units']['multiplayer_cost'])) for _, r in mpool})
errs = []
for i, (f, c) in enumerate(rows):
    m = us.PriceModel([(list(x), y) for x, y in rows[:i] + rows[i + 1:]])
    errs.append(abs(m.predict(list(f)) - c) / c)
med, p90 = statistics.median(errs), sorted(errs)[int(0.9 * len(errs))]
print(f'[INFO] price fit on {len(rows)} distinct {words}: left-out error median {med:.3f}, 9 in 10 under {p90:.3f}')
check('price fit: left-out median error under 12%', med < 0.12, f'{med:.3f}')
check('price fit: 9 in 10 under 30%', p90 < 0.30, f'{p90:.3f}')

# 3. a royal guard priced like militia: cheap, naming a cheaper-tier unit it undercuts and a dear one it matches
r = us.compare(g, RKG, {'main_units.multiplayer_cost': 300}, None, FIELDS, names.get)
w = ' '.join(r['warnings'])
check('royal guards at 300: cheap warning', w.startswith('Cheap for its stats: costs 300'), w)
m = re.search(r'less than (\S+) \(([\d,]+)\).*more than (\S+) \(([\d,]+)\)', w)
check('... names a CA unit costing a little more and a dear CA unit it out-values', bool(m) and int(m.group(2).replace(',', '')) < 500
      and int(m.group(4).replace(',', '')) >= 1200, w)
check('... and says in the check list whose unit it is', us.warnings(g, {'clone_from': RKG, 'key': 'k', 'name': 'Cheap Guards',
                                                                      'set': {'main_units.multiplayer_cost': 300}})[0].startswith('Cheap Guards: Cheap'))
check('... worth stays the guards\' 1,400', r['price']['worth'] == 1400, str(r['price']))

# 3b. the user's own example: militia given a royal guard's stats at militia cost
elite = {'land_units.melee_attack': 38, 'land_units.melee_defence': 33, 'land_units.charge_bonus': 23, 'land_units.morale': 75,
         'land_units.bonus_hit_points': 110, 'unit_armour_types.armour_value': 70, 'melee_weapons.damage': 44, 'melee_weapons.ap_damage': 18}
r = us.compare(g, MILITIA, elite, None, FIELDS, names.get)
w = ' '.join(r['warnings'])
print('[INFO] militia with elite stats:', w)
check('militia with elite stats at 320: cheap, worth past the royal guards\' 1,400', w.startswith('Cheap for its stats: costs 320')
      and r['price']['worth'] > 1000 and RKG in w, w)

# 4. a militia priced 2,000 with attack 90: dear, and attack far above similar units
r = us.compare(g, MILITIA, {'main_units.multiplayer_cost': 2000, 'land_units.melee_attack': 90}, None, FIELDS, names.get)
check('militia at 2,000: dear warning', any(x.startswith('Dear for its stats: costs 2,000') for x in r['warnings']), str(r['warnings']))
check('attack 90 is far above similar units', r['stats']['land_units.melee_attack']['pos'] == 'far_above'
      and any(x.startswith('Far above similar CA units') and 'melee attack 90 (they have 13 to 30)' in x for x in r['warnings']), str(r['warnings']))
check('a stronger unit is worth more', r['price']['worth'] > us.compare(g, MILITIA, {}, None, FIELDS)['price']['worth'])

# 5. small changes stay quiet; the read-out marks them
r = us.compare(g, MILITIA, {'land_units.melee_attack': 27, 'main_units.multiplayer_cost': 340}, None, FIELDS)
check('small changes: no warning', not r['warnings'], str(r['warnings']))
check('read-out text', r['stats']['land_units.melee_attack']['text'].startswith('similar '), r['stats']['land_units.melee_attack'].get('text'))
check('campaign cap has no high/low', us.compare(g, MILITIA, {'main_units.campaign_cap': 4}, None, FIELDS)['stats']
      ['main_units.campaign_cap']['pos'] == '')

# 6. similar units: same class, weapon kind, tier within one; widened when fewer than 4
ix = us._index(g)
sim, wds = us.similar(ix, MILITIA, us._base_pool(ix, MILITIA))
check('militia: club melee infantry, tiers 1 to 2', wds == 'club melee infantry, tiers 1 to 2', wds)
check('... all of them club melee infantry', all(r['land_units']['class'] == 'inf_mel' and us._kind_of(r) == 'club' for _, r in sim))
sim, wds = us.similar(ix, RKG, us._base_pool(ix, RKG))
check('royal khopesh guards (3 khopesh units at tiers 5-7): widened to the class', wds == 'melee infantry, tiers 5 to 6', wds)
check('weapon kinds', [us.weapon_kind(k) for k in ('phar_khopesh_tier_4', 'phar_bow_tier_3_fire', 'phar_javelin_light', 'troy_sword_elite')]
      == ['khopesh', 'bow', 'javelin_light', 'sword_elite'])
gen = next(m['unit'] for m in ak['main_units'] if m['caste'] == 'lord' and m['unit'].startswith('phar_main_bodyguard'))
r = us.compare(g, gen, {}, None, FIELDS)
check('a general is compared with generals', 'generals' in r['similar']['words'] and not r['campaign'], r['similar']['words'])

# 7. armour, damage and campaign costs (stand-ins unless TW_STATS_DB): compared and priced
r = us.compare(g, MILITIA, {'unit_armour_types.armour_value': 140}, None, FIELDS)
check('armour 140 on militia: far above, priced higher', r['stats']['unit_armour_types.armour_value']['pos'] == 'far_above'
      and r['price']['worth'] > 320, str(r['stats'].get('unit_armour_types.armour_value')))
check('melee damage compared', 'melee_weapons.damage' in r['stats'] and r['stats']['melee_weapons.damage'].get('n', 0) >= 4)
src_c = ix.campaign_costs(MILITIA)
check('campaign costs read', set(src_c) == {'recruit', 'upkeep'}, str(src_c))
r = us.compare(g, RKG, {}, {'recruit': {'troy_food_units': 10}}, FIELDS, names.get)
check('campaign recruitment of 10 for royal guards: warning', any(x.startswith('Campaign recruitment costs 10 in all') for x in r['warnings']),
      str(r['warnings']))
check('... upkeep unchanged: no upkeep warning', not any('upkeep' in x for x in r['warnings']))
check('militia with elite stats: one line for every stat far above, one for campaign costs', len(us.compare(g, MILITIA, elite, None, FIELDS)['warnings']) == 3)
r = us.compare(g, RKG, {'land_units.melee_attack': 38}, {'recruit': {'troy_food_units': src_c['recruit'] * 0 + ix.campaign_costs(RKG)['recruit']}}, FIELDS)
check('same campaign cost as the copy: quiet', not r['warnings'], str(r['warnings']))

# 8. the real-table loader works on files the way the game stores them (encoded here with the real schema)
with tempfile.TemporaryDirectory() as tmp:
    for t in ('melee_weapons', 'unit_armour_types'):
        v = max(d[t + '_tables'], key=lambda x: x['version'])
        fields = [(f['name'], f['field_type']) for f in v['fields']]
        rows = [dict({n: (False if ft == 'Boolean' else 0 if ft.startswith('I') else 0.0 if ft.startswith('F') else
                          None if ft.startswith('Optional') else '') for n, ft in fields}, **x) for x in tables[t][:5]]
        os.makedirs(os.path.join(tmp, 'db', t + '_tables'))
        open(os.path.join(tmp, 'db', t + '_tables', 'data__'), 'wb').write(
            dbcodec.encode({'version': v['version'], 'fields': fields, 'rows': rows}))
    got = real_tables(tmp, d)
    check('loader decodes db/<table>_tables files', len(got.get('melee_weapons', [])) == 5 and
          got['unit_armour_types'][0]['armour_value'] == tables['unit_armour_types'][0]['armour_value'])

# 9. names and changed game units (the check list's hook in editor.run)
nm = us.unit_namer(g, lambda key, fb: {'land_units_onscreen_name_' + RKG: 'Royal Khopesh Guards'}.get(key, fb))
check('unit names through the loc text', nm(RKG) == 'Royal Khopesh Guards' and nm('nope') == 'nope')
ws = us.warnings(g, {'kind': 'change', 'unit': RKG, 'set': {'main_units.multiplayer_cost': 300}}, FIELDS, nm)
check('a changed game unit is checked too', len(ws) == 1 and ws[0].startswith(RKG + ': Cheap'), str(ws))

# 10. an unknown unit is a plain problem; the editor's endpoint names it
try:
    us.compare(g, 'no_such_unit', {}, None, FIELDS)
    check('unknown unit', False, 'no error')
except uc.Problem as e:
    check('unknown unit is a plain problem', 'unknown unit' in str(e))
# 11. the editor's endpoint, served as the page calls it
import json, threading, urllib.request
from http.server import ThreadingHTTPServer


class FakeData:
    gdb = g

    @staticmethod
    def tr(key, fb):
        return fb


editor.DATA_OBJ = FakeData()
srv = ThreadingHTTPServer(('127.0.0.1', 0), editor.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
req = urllib.request.Request(f'http://127.0.0.1:{srv.server_address[1]}/api/stats/compare', method='POST',
                             data=json.dumps({'unit': RKG, 'set': {'main_units.multiplayer_cost': 300}, 'costs': None}).encode(),
                             headers={'Content-Type': 'application/json'})
got = json.loads(urllib.request.urlopen(req, timeout=30).read())
srv.shutdown()
check('POST /api/stats/compare answers the page', got['warnings'][0].startswith('Cheap') and
      got['stats']['land_units.melee_attack']['text'].startswith('similar'), str(got)[:200])

check('formatting', [us.fmt(x) for x in (1450.0, 3.7000000476, 0.12, -1.0)] == ['1,450', '3.7', '0.12', '-1'])

print(f'{sum(results)}/{len(results)} passed')
sys.exit(0 if all(results) else 1)
