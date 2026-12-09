"""Stats with a comparison: how a unit's stats compare with the CA unit it was copied from and with similar CA
units, what CA's own prices say its stats are worth, and plain warnings when something is far off.

Written by a separate AI (Claude, builder "stats", round 10), not the original author of phar_scan.
Design and measurements: docs/designs/stats.md. Tested by test_stats.py.

Reads only the tables the editor already reads through its GameDB (main_units, land_units, battle_entities,
unit_armour_types, unit_shield_types, melee_weapons, missile_weapons, projectiles and the campaign cost tables);
a table that isn't there is simply left out of the comparison. Nothing here changes a unit or blocks a build.

- `compare(gdb, unit, set_values, costs, fields, name_of)`: the read-out for section 3 of the editor.
- `warnings(gdb, spec_unit, fields, name_of)`: the same warnings, for the check list.
"""
import collections
import re
import statistics

import unit_creator as uc

# What the read-out calls a land_units.class
CLASS_WORDS = {'inf_mel': 'melee infantry', 'inf_spr': 'spear infantry', 'inf_shock': 'shock infantry',
               'inf_mis': 'missile infantry', 'inf_mis_shock': 'skirmishers', 'chariot_mel': 'melee chariots',
               'chariot_mis': 'missile chariots', 'cav_mel': 'melee cavalry', 'cav_mis': 'missile cavalry',
               'cav_shk': 'shock cavalry', 'spcl': 'special units', 'com': 'generals'}
TABLES = ('battle_entities', 'unit_armour_types', 'unit_shield_types', 'melee_weapons', 'missile_weapons', 'projectiles')
SIMILAR_MIN = 4      # fewest CA units a "similar" group may have before it is widened
POOL_MIN = 15        # fewest distinct priced CA units the price fit may use before it is widened
RIDGE = 0.1          # ridge strength per CA unit in the pool, on standardised stats: spreads the price over stats
                     # that go together (CA raises morale, hit points and attack together by tier); 0.1 keeps the error
SD_FLOOR = 0.1       # a stat is standardised on at least a tenth of its pool mean
CHEAP, DEAR = 0.65, 1.5   # cost / worth outside these is a warning (CA's own units: 9 in 10 within 0.76-1.24)
FAR = 0.5            # "far" = more than half the similar units' spread outside them
MIN_SPREAD = 0.25    # ... where the spread is at least a quarter of their largest value (all alike: 110 -> far past 137)
NO_POS = {'main_units.campaign_cap'}   # -1 means no limit: no high or low

_cache = {}          # id(gdb) -> (gdb, _Index)


def _num(v):
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fmt(v):
    """A number as the page shows it: 1,450 / 3.7 / 0.12."""
    if v is None:
        return '-'
    if abs(v - round(v)) < 1e-6:
        return f'{int(round(v)):,}'
    return f'{v:,.2f}'.rstrip('0').rstrip('.') if abs(v) < 100 else f'{v:,.0f}'


def rng(lo, hi, sep=' to '):
    """'34 to 38', or '110' when all alike."""
    return fmt(lo) if lo == hi else f'{fmt(lo)}{sep}{fmt(hi)}'


def weapon_kind(key):
    """'phar_khopesh_tier_4' -> 'khopesh', 'phar_bow_tier_3_fire' -> 'bow', 'phar_javelin_light' -> 'javelin_light'."""
    k = (key or '').split('_tier_')[0]
    return re.sub(r'^(phar|troy)_', '', k)


def kind_words(kind):
    return {'2h_axe': 'two-handed axe', '2h_club': 'two-handed club', '2h_spear': 'two-handed spear',
            'dirk_sword': 'dirk sword', 'chariot_melee': 'melee chariot', 'chariot_ranged': 'missile chariot'}.get(
        kind, kind.replace('_', ' '))


class _Index:
    """The game's unit records, each resolved to the records behind its stats (as editor.Data.resolve)."""

    def __init__(self, gdb):
        self.gdb = gdb
        self.mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
        self.lu = {r['key']: r for r in gdb.table('land_units')['rows']}
        self.by = {t: {r.get('key'): r for r in gdb.table(t)['rows']} for t in TABLES}
        self.models = {}
        self._costs = {}

    def resolve(self, unit):
        m = self.mu.get(unit)
        l = self.lu.get((m or {}).get('land_unit'))
        if m is None or l is None:
            return None
        rec = {'main_units': m, 'land_units': l,
               'battle_entities': self.by['battle_entities'].get(l.get('man_entity')),
               'unit_armour_types': self.by['unit_armour_types'].get(l.get('armour')),
               'unit_shield_types': self.by['unit_shield_types'].get(l.get('shield')),
               'melee_weapons': self.by['melee_weapons'].get(l.get('primary_melee_weapon')),
               'missile_weapons': self.by['missile_weapons'].get(l.get('primary_missile_weapon'))}
        rec['projectiles'] = self.by['projectiles'].get((rec['missile_weapons'] or {}).get('default_projectile'))
        return rec

    def campaign_costs(self, unit):
        """{'recruit': total, 'upkeep': total} of the unit's campaign costs (all resources together), or {}."""
        if unit not in self._costs:
            try:
                c = uc.unit_costs(self.gdb, unit) if self.gdb.table('resource_cost_pooled_resource_junctions')['rows'] else {}
            except Exception:
                c = {}
            self._costs[unit] = {k: float(sum(v.values())) for k, v in c.items() if v}
        return self._costs[unit]


def _index(gdb):
    got = _cache.get(id(gdb))
    if got is None or got[0] is not gdb:
        if len(_cache) > 4:
            _cache.clear()
        got = _cache[id(gdb)] = (gdb, _Index(gdb))
    return got[1]


class View:
    """A unit's stats: typed values (table.field -> number) over its resolved CA records."""

    def __init__(self, rec, set_values=None):
        self.rec, self.set = rec, {}
        for p, v in (set_values or {}).items():
            n = _num(v) if v != '' else None
            if n is not None and '.' in p:
                self.set[p] = n

    def get(self, path):
        if path in self.set:
            return self.set[path]
        t, _, f = path.partition('.')
        if path == 'derived.health':
            a, b = self.get('battle_entities.hit_points'), self.get('land_units.bonus_hit_points')
            return None if a is None and b is None else (a or 0) + (b or 0)
        r = self.rec.get(t)
        return _num(r.get(f)) if r else None

    def z(self, path):
        return self.get(path) or 0.0

    def has_missile(self):
        return bool(self.rec.get('projectiles')) and self.z('land_units.primary_ammo') > 0


def _feat_missile(path):
    return lambda v: v.z(path) if v.has_missile() else 0.0


# The stats CA's custom battle cost is fitted on (design: "Worth by CA's prices"): (name, value, sign of its price)
FEATURES = [
    ('men', lambda v: v.z('main_units.num_men'), 1),
    ('attack', lambda v: v.z('land_units.melee_attack'), 1),
    ('defence', lambda v: v.z('land_units.melee_defence'), 1),
    ('charge', lambda v: v.z('land_units.charge_bonus'), 1),
    ('morale', lambda v: v.z('land_units.morale'), 1),
    ('health', lambda v: v.z('derived.health'), 1),
    ('speed', lambda v: v.z('battle_entities.run_speed'), 1),
    ('armour', lambda v: v.z('unit_armour_types.armour_value'), 1),
    ('shield', lambda v: v.z('unit_shield_types.shield_defence_value'), 1),
    ('shield armour', lambda v: v.z('unit_shield_types.shield_armour_value'), 1),
    ('missile block', lambda v: v.z('unit_shield_types.missile_block_chance'), 1),
    ('damage', lambda v: v.z('melee_weapons.damage'), 1),
    ('ap damage', lambda v: v.z('melee_weapons.ap_damage'), 1),
    ('bonus v infantry', lambda v: v.z('melee_weapons.bonus_v_infantry'), 1),
    ('bonus v large', lambda v: v.z('melee_weapons.bonus_v_large'), 1),
    ('has missile', lambda v: 1.0 if v.has_missile() else 0.0, 0),
    ('ammo', _feat_missile('land_units.primary_ammo'), 1),
    ('accuracy', _feat_missile('land_units.accuracy'), 1),
    ('missile damage', lambda v: (v.z('projectiles.damage') + v.z('projectiles.ap_damage'))
     * max(1.0, v.z('projectiles.projectile_number')) if v.has_missile() else 0.0, 1),
    ('missile ap damage', _feat_missile('projectiles.ap_damage'), 1),
    ('range', _feat_missile('projectiles.effective_range'), 1),
    ('reload', _feat_missile('projectiles.base_reload_time'), -1),
]


def features(view):
    return [f(view) for _, f, _ in FEATURES]


class PriceModel:
    """Ridge fit of CA's custom battle cost on standardised stats, over a pool of CA units. Each stat's price may only
    go the way its sign says (more attack never costs less; a longer reload never costs more), so a value past every
    CA unit's moves the worth the right way. A stat CA hardly varies in the pool is standardised on at least
    SD_FLOOR of its mean, so it can't swing the worth wildly. Solved by coordinate descent on the Gram matrix."""

    def __init__(self, rows, ridge=None, signs=None):
        """rows: [(feature list, cost)]; signs: per feature +1, -1 or 0 (free); default FEATURES' signs."""
        xs = [r[0] for r in rows]
        ys = [r[1] for r in rows]
        k = len(xs[0])
        signs = signs or [f[2] for f in FEATURES]
        ridge = max(1.0, RIDGE * len(rows)) if ridge is None else ridge
        self.mean = [statistics.fmean(c) for c in zip(*xs)]
        self.sd = [max(sd, SD_FLOOR * abs(m)) if sd > 1e-9 else 0.0
                   for sd, m in zip((statistics.pstdev(c) for c in zip(*xs)), self.mean)]
        self.y0 = statistics.fmean(ys)
        zs = [self._z(x) for x in xs]
        a = [[sum(z[i] * z[j] for z in zs) for j in range(k)] for i in range(k)]
        b = [sum(z[i] * (y - self.y0) for z, y in zip(zs, ys)) for i in range(k)]
        w = [0.0] * k
        for _ in range(400):
            moved = 0.0
            for j in range(k):
                if not a[j][j]:
                    continue
                v = (b[j] - sum(a[j][i] * w[i] for i in range(k) if i != j)) / (a[j][j] + ridge)
                if signs[j] > 0:
                    v = max(v, 0.0)
                elif signs[j] < 0:
                    v = min(v, 0.0)
                moved = max(moved, abs(v - w[j]))
                w[j] = v
            if moved < 1e-6:
                break
        self.w = w
        self.n = len(rows)

    def _z(self, x):
        return [(v - m) / s if s else 0.0 for v, m, s in zip(x, self.mean, self.sd)]

    def predict(self, x):
        return self.y0 + sum(w * z for w, z in zip(self.w, self._z(x)))


def _group(m):
    return 'lord' if m.get('caste') == 'lord' else 'regular'


def _prefix(key):
    return (key or '').split('_')[0]


def _base_pool(ix, src):
    """CA units of the copied unit's kind (regular units or generals; Pharaoh's own or Troy's), resolved."""
    m0 = ix.mu[src]
    out = []
    for key, m in ix.mu.items():
        if m.get('caste') == 'hero' or _group(m) != _group(m0):
            continue
        rec = ix.resolve(key)
        if rec is not None:
            out.append((key, rec))
    same = [x for x in out if _prefix(x[0]) == _prefix(src)]
    return same if len(same) >= POOL_MIN else out


def _kind_of(rec):
    l = rec['land_units']
    if 'mis' in (l.get('class') or '') and l.get('primary_missile_weapon') and (_num(l.get('primary_ammo')) or 0) > 0:
        return weapon_kind(l.get('primary_missile_weapon'))
    return weapon_kind(l.get('primary_melee_weapon'))


def _tier(rec):
    return int(_num(rec['main_units'].get('tier')) or 0)


def similar(ix, src, pool):
    """(the similar CA units [(key, rec)], words for who they are)."""
    r0 = ix.resolve(src)
    cls, cat, kind, tier = r0['land_units'].get('class'), r0['land_units'].get('category'), _kind_of(r0), _tier(r0)
    cw = CLASS_WORDS.get(cls, (cls or 'units').replace('_', ' '))
    near = lambda r: abs(_tier(r) - tier) <= 1
    tiers = lambda xs: sorted({_tier(r) for _, r in xs})
    tw = lambda xs: (f', tier {tiers(xs)[0]}' if len(tiers(xs)) == 1 else f', tiers {tiers(xs)[0]} to {tiers(xs)[-1]}')
    steps = [
        (lambda r: r['land_units'].get('class') == cls and _kind_of(r) == kind and near(r), lambda xs: f'{kind_words(kind)} {cw}' + tw(xs)),
        (lambda r: r['land_units'].get('class') == cls and near(r), lambda xs: cw + tw(xs)),
        (lambda r: r['land_units'].get('class') == cls, lambda xs: cw),
        (lambda r: r['land_units'].get('category') == cat, lambda xs: (cat or 'units').replace('_', ' ')),
    ]
    for test, words in steps:
        xs = [x for x in pool if test(x[1])]
        if len(xs) >= SIMILAR_MIN:
            return xs, words(xs)
    return pool, 'units of this kind'


def price_pool(ix, src, pool):
    """(CA units the price fit uses [(key, rec)], words): the class, else the category, else every unit of the kind."""
    r0 = ix.resolve(src)
    cls, cat = r0['land_units'].get('class'), r0['land_units'].get('category')
    priced = [x for x in pool if (_num(x[1]['main_units'].get('multiplayer_cost')) or 0) > 0]
    for test, words in ((lambda r: r['land_units'].get('class') == cls, CLASS_WORDS.get(cls, cls or '')),
                        (lambda r: r['land_units'].get('category') == cat, (cat or '').replace('_', ' ')),
                        (lambda r: True, 'all units of this kind')):
        xs = [x for x in priced if test(x[1])]
        if len({(tuple(features(View(r))), _num(r['main_units']['multiplayer_cost'])) for _, r in xs}) >= POOL_MIN:
            return xs, words
    return priced, 'all units of this kind'


def model_for(ix, src, pool):
    """(PriceModel, its pool [(key, rec)], words) for the copied unit, cached per pool."""
    xs, words = price_pool(ix, src, pool)
    ck = (words, _group(ix.mu[src]), _prefix(src) if all(_prefix(k) == _prefix(src) for k, _ in xs) else '*')
    if ck not in ix.models:
        rows = sorted({(tuple(features(View(r))), _num(r['main_units']['multiplayer_cost'])) for _, r in xs})
        ix.models[ck] = PriceModel([(list(f), c) for f, c in rows]) if len(rows) >= 3 else None
    return ix.models[ck], xs, words


def _pos(v, lo, hi):
    if v is None or lo is None:
        return ''
    spread = max(hi - lo, MIN_SPREAD * max(abs(lo), abs(hi)), 1e-6)
    if v < lo - FAR * spread:
        return 'far_below'
    if v < lo - 1e-9:
        return 'below'
    if v > hi + FAR * spread:
        return 'far_above'
    if v > hi + 1e-9:
        return 'above'
    return 'within'


POS_WORDS = {'far_below': 'very low', 'below': 'low', 'above': 'high', 'far_above': 'very high', 'within': ''}


def _span(vals):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None
    return {'lo': vals[0], 'mid': statistics.median(vals), 'hi': vals[-1], 'n': len(vals)}


def _changed(a, b):
    if a is None or b is None:
        return a is not b
    return abs(a - b) > 1e-6 * max(1.0, abs(b))


def _costs_total(costs):
    return {k: float(sum(_num(x) or 0 for x in (v or {}).values())) for k, v in (costs or {}).items()}


def compare(gdb, unit, set_values=None, costs=None, fields=(), name_of=None):
    """The read-out for one unit. unit: the CA unit it was copied from (or the game unit being changed);
    set_values: {table.field: value} as typed; costs: the spec's campaign costs {'recruit'|'upkeep': {factor: amount}};
    fields: [(table.field, label)] to compare (the editor's STAT_FIELDS); name_of(key) -> display name."""
    name_of = name_of or (lambda k: k)
    ix = _index(gdb)
    if unit not in ix.mu or ix.resolve(unit) is None:
        raise uc.Problem(f'unknown unit {unit}')
    rec = ix.resolve(unit)
    src, new = View(rec), View(rec, set_values)
    pool = _base_pool(ix, unit)
    sim, sim_words = similar(ix, unit, pool)
    sim_views = [View(r) for _, r in sim]
    stats, warns = {}, []
    for p, label in list(fields) + [('derived.health', 'Hit points per man (base + bonus)')]:
        v, s = new.get(p), src.get(p)
        if v is None and s is None:
            continue
        sp = _span(x.get(p) for x in sim_views)
        row = {'value': v, 'source': s, 'changed': _changed(v, s), 'label': label}
        if sp:
            row.update(sp, pos='' if p in NO_POS else _pos(v, sp['lo'], sp['hi']))
            row['text'] = f"similar {rng(sp['lo'], sp['hi'], '-')}" + (f" ({POS_WORDS[row['pos']]})" if POS_WORDS.get(row['pos']) else '')
        stats[p] = row
    # changed stats far outside similar units: one line each way (cost: the price check below; health only when its
    # parts aren't already named)
    far = {'far_above': [], 'far_below': []}
    for p, row in stats.items():
        if row['changed'] and row.get('pos', '').startswith('far_') and p != 'main_units.multiplayer_cost':
            if p == 'derived.health' and any(stats.get(q, {}).get('pos') == row['pos'] and stats[q]['changed']
                                             for q in ('land_units.bonus_hit_points', 'battle_entities.hit_points')):
                continue
            far[row['pos']].append(f"{row['label'][0].lower() + row['label'][1:]} {fmt(row['value'])} (they have {rng(row['lo'], row['hi'])})")
    for pos, items in far.items():
        if items:
            warns.append(f"Far {'above' if pos == 'far_above' else 'below'} similar CA units ({len(sim)} {sim_words}): "
                         + '; '.join(items) + '.')
    lines = [f"Compared with {len(sim)} similar CA unit{'s' if len(sim) != 1 else ''}: {sim_words}"
             f" (the copied unit, {name_of(unit)}, is one of them)." if any(k == unit for k, _ in sim) else
             f"Compared with {len(sim)} similar CA units: {sim_words}."]
    h = stats.get('derived.health')
    if h and h.get('n'):
        lines.append(f"Hit points per man {fmt(h['value'])} (base {fmt(new.get('battle_entities.hit_points'))} + bonus "
                     f"{fmt(new.get('land_units.bonus_hit_points'))}); similar CA units {rng(h['lo'], h['hi'])}.")
    changed = any(_changed(v, src.get(p)) for p, v in new.set.items()) or bool(costs and _costs_total(costs) != ix.campaign_costs(unit))

    # worth by CA's prices, calibrated on the copied unit
    price = None
    model, mpool, mwords = model_for(ix, unit, pool)
    cost_src = src.get('main_units.multiplayer_cost') or 0
    cost_new = new.get('main_units.multiplayer_cost') or 0
    if model and cost_src > 0:
        w_src, w_new = model.predict(features(src)), model.predict(features(new))
        floor = 0.1 * min(_num(r['main_units']['multiplayer_cost']) for _, r in mpool)
        if w_src > 0.2 * cost_src:
            worth = w_new * cost_src / w_src
        else:
            worth = w_new + (cost_src - w_src)
        worth = max(worth, floor)
        ratio = cost_new / worth if worth > 0 else None
        price = {'cost': cost_new, 'worth': round(worth), 'source_cost': cost_src, 'ratio': ratio,
                 'fitted_on': len(mpool), 'fitted_words': mwords}
        lines.append(f"By CA's own prices (fitted on {len(mpool)} CA {mwords}) these stats are worth about {fmt(round(worth, -1))}; "
                     f"custom battle cost {fmt(cost_new)}" + ('.' if not _changed(cost_new, cost_src)
                                                             else f" ({name_of(unit)}: {fmt(cost_src)})."))
        if changed and ratio is not None and (ratio < CHEAP or ratio > DEAR):
            warns.insert(0, _price_warning(cost_new, worth, ratio, mpool, name_of))
    # campaign costs (regular units): all resources together, against similar units and against the worth
    camp = {}
    src_c = ix.campaign_costs(unit) if _group(rec['main_units']) == 'regular' else {}
    if src_c:
        new_c = dict(src_c)
        new_c.update(_costs_total(costs))
        say, ask, off = [], [], []
        rnd = lambda x: fmt(round(x, -1) if x >= 100 else round(x))
        for kind, word in (('recruit', 'recruitment'), ('upkeep', 'upkeep')):
            if kind not in src_c:
                continue
            sp = _span(ix.campaign_costs(k).get(kind) for k, _ in sim)
            row = {'value': new_c.get(kind, 0.0), 'source': src_c[kind], 'label': f'Campaign {word} (all resources)'}
            row['changed'] = _changed(row['value'], row['source'])
            if sp:
                row.update(sp, pos=_pos(row['value'], sp['lo'], sp['hi']))
                row['text'] = f"similar {rng(sp['lo'], sp['hi'], '-')}" + (f" ({POS_WORDS[row['pos']]})" if POS_WORDS.get(row['pos']) else '')
            camp[kind] = row
            say.append(f"{word} {fmt(row['value'])}" + (f" (similar CA units {rng(sp['lo'], sp['hi'])})" if sp else ''))
            if price and cost_src > 0:
                row['expected'] = expect = src_c[kind] * price['worth'] / cost_src
                if abs(expect - row['value']) > 0.05 * max(expect, 1):
                    ask.append(f"{rnd(expect)} {word}")
                if changed and expect > 0 and not (CHEAP <= row['value'] / expect <= DEAR):
                    off.append((word, row['value'], expect, src_c[kind]))
        if say:
            lines.append('Campaign costs, all resources together: ' + ', '.join(say)
                         + (f"; for these stats CA would ask about {' and '.join(ask)}." if ask else '.'))
        if off:
            warns.append(f"Campaign {' and '.join(o[0] for o in off)} {'cost' if len(off) > 1 else 'costs'} "
                         + ' and '.join(fmt(o[1]) for o in off) + ' in all, but for these stats CA would ask about '
                         + ' and '.join(rnd(o[2]) for o in off) + f" ({name_of(unit)} asks "
                         + ' and '.join(fmt(o[3]) for o in off) + f" at a custom battle cost of {fmt(cost_src)}).")
    return {'unit': unit, 'similar': {'n': len(sim), 'words': sim_words, 'units': sorted(k for k, _ in sim)[:60]},
            'stats': stats, 'campaign': camp, 'price': price, 'lines': lines, 'warnings': warns, 'changed': changed}


def _price_warning(cost, worth, ratio, mpool, name_of):
    """'Costs 300, less than Militia (320), but by CA's own prices its stats are worth about 1,450, more than Guards (1,400).'"""
    priced = sorted(((_num(r['main_units']['multiplayer_cost']), k) for k, r in mpool), key=lambda x: (x[0], x[1]))
    if ratio < CHEAP:
        dearer = next(((c, k) for c, k in priced if c > cost), None)          # the cheapest CA unit that still costs more
        weaker = next(((c, k) for c, k in reversed(priced) if c < worth), None)   # the dearest CA unit whose stats are worth less
        s = f"Cheap for its stats: costs {fmt(cost)}"
        if dearer and weaker and weaker[0] > dearer[0]:
            s += f", less than {name_of(dearer[1])} ({fmt(dearer[0])})"
        s += f", but by CA's own prices its stats are worth about {fmt(round(worth, -1))}"
        if weaker and (not dearer or weaker[0] > dearer[0]):
            s += f", more than {name_of(weaker[1])} ({fmt(weaker[0])})"
        return s + ". Raise its cost or lower its stats."
    cheaper = next(((c, k) for c, k in reversed(priced) if c < cost), None)     # the dearest CA unit that still costs less
    stronger = next(((c, k) for c, k in priced if c > worth), None)            # the cheapest CA unit whose stats are worth more
    s = f"Dear for its stats: costs {fmt(cost)}"
    if cheaper and stronger and cheaper[0] > stronger[0]:
        s += f", more than {name_of(cheaper[1])} ({fmt(cheaper[0])})"
    s += f", but by CA's own prices its stats are worth only about {fmt(round(worth, -1))}"
    if stronger and (not cheaper or cheaper[0] > stronger[0]):
        s += f", less than {name_of(stronger[1])} ({fmt(stronger[0])})"
    return s + ". Lower its cost or raise its stats."


def unit_namer(gdb, tr):
    """name_of for compare(): a unit key -> its display name, through tr(loc key, fallback) (editor.Data.tr)."""
    ix = _index(gdb)
    return lambda k: tr('land_units_onscreen_name_' + ((ix.mu.get(k) or {}).get('land_unit') or k), k)


def warnings(gdb, u, fields=(), name_of=None):
    """The read-out's warnings for one unit of the spec (new or changed), each starting with the unit's name; []
    when nothing was changed or the unit can't be compared."""
    unit = u.get('unit') if u.get('kind') == 'change' else u.get('clone_from')
    if not unit or not (u.get('set') or u.get('costs')):
        return []
    try:
        res = compare(gdb, unit, u.get('set'), u.get('costs'), fields, name_of)
    except Exception:
        return []   # the comparison is advice only; never stop a check over it
    who = (u.get('name') or '').strip() or u.get('key') or unit
    return [f'{who}: {w}' for w in res['warnings']]
