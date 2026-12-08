"""phar_scan: map what CA's own data says a complete unit / faction needs.

Usage:
  python scan.py --ak-db "<Pharaoh>/assembly_kit/raw_data/db" --rpfm-schema schema_ph_dyn.ron --out out/

Writes out/requirements_profile.json (for checkers/editors) and out/summary.md (for people).
Reads only the user's own Assembly Kit and the public RPFM schema; ships no game data.
"""
import argparse, json, os, pickle, sys, collections, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ron
from akdb import AKDB
from footprint import unit_footprint, faction_footprint


def schema_pickle(ron_path, cache_dir):
    p = os.path.join(cache_dir, os.path.basename(ron_path) + '.pkl')
    if not os.path.exists(p) or os.path.getmtime(p) < os.path.getmtime(ron_path):
        pickle.dump(ron.load(ron_path), open(p, 'wb'))
    return p


def integrity(db, tables):
    """Dangling references inside loaded tables (value points at a key that doesn't exist)."""
    keysets, out = {}, []
    def keys(t, col):
        if (t, col) not in keysets:
            rows = db.rows(t)
            keysets[(t, col)] = None if rows is None else {r.get(col) for r in rows}
        return keysets[(t, col)]
    for t in tables:
        rows = db.rows(t)
        if rows is None or t not in db.defs:
            continue
        for f in db.defs[t].fields.values():
            if not f.ref:
                continue
            ks = keys(*f.ref)
            if ks is None:
                continue
            bad = collections.Counter(r.get(f.name) for r in rows if r.get(f.name) and r.get(f.name) not in ks)
            if bad:
                out.append({'table': t, 'field': f.name, 'target': '%s.%s' % f.ref,
                            'dangling_rows': sum(bad.values()), 'examples': list(bad)[:5]})
    return out


def outliers(db, fp, root_lookup):
    """Records missing a table that >=95% of their group has: CA special cases or CA bugs."""
    res = {}
    for g, info in fp['groups'].items():
        miss = collections.Counter()
        for row in info['tables']:
            if row['class'] != 'always' or row['coverage'] >= 1:
                continue
            miss[f"{row['table']}.{row['field']}"] = info['count'] - row['records_with_rows']
        if miss:
            res[g] = dict(miss)
    return res


def summary_md(profile):
    L = [f"# Pharaoh Dynasties data requirements profile",
         f"Generated {profile['generated']} from the Assembly Kit at `{profile['ak_db']}`.", ""]
    for ent in ('unit', 'faction'):
        fp = profile[ent]
        L.append(f"## {ent.title()}s")
        for g, info in fp['groups'].items():
            L.append(f"### {g} ({info['count']} in vanilla)")
            for cls in ('always', 'usually', 'sometimes'):
                rows = [r for r in info['tables'] if r['class'] == cls]
                if rows:
                    dup = {t for t in (r['table'] for r in info['tables']) if sum(x['table'] == t for x in info['tables']) > 1}
                    name = lambda r: f"{r['table']}.{r['field']}" if r['table'] in dup else r['table']
                    pct = lambda c: '<1%' if c < 0.01 else f"{c*100:.0f}%"
                    L.append(f"**{cls}**: " + ', '.join(f"`{name(r)}` ({pct(r['coverage'])})" for r in rows))
            L.append('')
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--ak-db', required=True)
    ap.add_argument('--rpfm-schema', required=True)
    ap.add_argument('--out', default='out')
    ap.add_argument('--game-data', help="the game's data folder; also checks that referenced files exist in its packs")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    db = AKDB(a.ak_db, schema_pickle(a.rpfm_schema, a.out))
    uf, ff = unit_footprint(db), faction_footprint(db)
    touched = sorted({r['table'] for fp in (uf, ff) for g in fp['groups'].values() for r in g['tables']}
                     | {'main_units', 'land_units', 'factions', 'unit_variants'})
    profile = {
        'tool': 'phar_scan 0.1', 'generated': datetime.date.today().isoformat(), 'ak_db': a.ak_db,
        'definitions': {'ca_twad_tables': sorted(db.twad_tables), 'note': 'other tables use the RPFM schema'},
        'unit': uf, 'faction': ff,
        'vanilla_outliers': {'unit': outliers(db, uf, None), 'faction': outliers(db, ff, None)},
        'vanilla_dangling_references': integrity(db, touched),
        'tables_without_data_in_ak': sorted({t for t, f, k in db.incoming('main_units') + db.incoming('factions')
                                            + db.incoming('land_units') if not db.has_data(t)}),
    }
    json.dump(profile, open(os.path.join(a.out, 'requirements_profile.json'), 'w'), indent=1)
    open(os.path.join(a.out, 'summary.md'), 'w').write(summary_md(profile))
    if a.game_data:
        import packindex, assets
        print('Reading pack file lists (first run takes a minute; later runs use a cache)...')
        files = packindex.GameFiles(a.game_data, cache=os.path.join(a.out, 'pack_index.json.gz'))
        print(f'{len(files.where):,} files indexed. Following unit model chains...')
        rep = assets.run(db, files, a.out)
        print(f"Model chains: {rep['model_chain']['rows_with_problems']} of {rep['model_chain']['unit_variant_rows']} "
              f"unit appearance rows have a problem. Self-test: {'passed' if rep['self_test'].get('passed') else 'FAILED'}.")
    return profile


if __name__ == '__main__':
    main()
    print('Done. Results are in the out folder.')
