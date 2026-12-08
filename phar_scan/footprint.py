"""Mine what a 'complete' unit / faction looks like from CA's own data.

For every vanilla record of an entity type we count which other tables hold rows that
reference it. Coverage across a group of records (e.g. all regular units) tells us how
the game's own content is put together:

  >= 95%  "always"   - every CA record of this kind has it; a new one should too
  50-95%  "usually"  - most do; missing it is worth a warning
  < 50%   "sometimes"- feature-specific (mercenaries, rebels, quest battles...)

Nothing here is hand-written knowledge: change the data, rerun, get a new profile.
"""
import collections

ALWAYS, USUALLY = 0.95, 0.50


def classify(p):
    return 'always' if p >= ALWAYS else 'usually' if p >= USUALLY else 'sometimes'


def _incoming_index(db, target):
    idx = {}
    for t, f, is_key in db.incoming(target):
        rows = db.rows(t)
        if rows is None:
            continue
        c = collections.Counter(r.get(f) for r in rows if r.get(f))
        idx[(t, f)] = c
    return idx


def outgoing_requirements(db, table):
    """Fields of `table` that must point at existing rows / files / text."""
    d = db.defs[table]
    out = []
    for f in d.fields.values():
        if f.ref or f.is_filename or f.localised:
            out.append({
                'field': f.name,
                'references': f'{f.ref[0]}.{f.ref[1]}' if f.ref else None,
                'required': f.required,
                'files': [p for p in f.filename_paths.replace(';', ',').split(',') if p] if f.is_filename else [],
                'localised': f.localised,
                'definition_source': f.source,
            })
    return out


def _coverage(groups, lookups):
    """groups: {name: [record ids]}; lookups: [(table, field, Counter, id->lookup key)]"""
    result = {}
    for g, ids in groups.items():
        rows = []
        for t, f, counter, keyfn in lookups:
            present = [i for i in ids if counter.get(keyfn(i))]
            if not present:
                continue
            p = len(present) / len(ids)
            rows.append({
                'table': t, 'field': f, 'coverage': round(p, 4), 'class': classify(p),
                'records_with_rows': len(present),
                'avg_rows_per_record': round(sum(counter[keyfn(i)] for i in present) / len(present), 2),
                'example': present[0],
            })
        rows.sort(key=lambda r: (-r['coverage'], r['table']))
        result[g] = {'count': len(ids), 'tables': rows}
    return result


def unit_footprint(db):
    units = {r['unit']: r for r in db.rows('main_units')}
    def grp(r):
        return {'lord': 'lord_units', 'hero': 'hero_units'}.get(r['caste'], 'regular_units')
    groups = collections.defaultdict(list)
    for u, r in units.items():
        groups[grp(r)].append(u)
    lookups = [(t, f, c, (lambda u: u)) for (t, f), c in _incoming_index(db, 'main_units').items()]
    lookups += [(t, f, c, (lambda u: units[u]['land_unit'])) for (t, f), c in _incoming_index(db, 'land_units').items()
                if t != 'main_units']
    return {
        'entity': 'unit',
        'root_tables': ['main_units', 'land_units'],
        'groups': _coverage(dict(groups), lookups),
        'own_fields': {'main_units': outgoing_requirements(db, 'main_units'),
                       'land_units': outgoing_requirements(db, 'land_units'),
                       'unit_variants': outgoing_requirements(db, 'unit_variants')},
    }


def faction_footprint(db):
    fa = {r['key']: r for r in db.rows('factions')}
    playable = {r['faction'] for r in (db.rows('frontend_factions') or [])}
    def grp(k):
        r = fa[k]
        if r.get('is_rebel') == '1':
            return 'rebel_factions'
        if k in playable:
            return 'playable_factions'
        if r.get('is_quest_faction') == '1':
            return 'quest_factions'
        return 'ai_factions'
    groups = collections.defaultdict(list)
    for k in fa:
        groups[grp(k)].append(k)
    lookups = [(t, f, c, (lambda k: k)) for (t, f), c in _incoming_index(db, 'factions').items()]
    return {
        'entity': 'faction',
        'root_tables': ['factions'],
        'groups': _coverage(dict(groups), lookups),
        'own_fields': {'factions': outgoing_requirements(db, 'factions')},
    }
