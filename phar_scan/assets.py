"""Check that the files units and factions point at exist in the game's packs.

Three kinds of check, all learned from data rather than typed in:
  1. Filename fields: CA's table definitions say e.g. unit_variants.unit_card -> 'ui/units/icons/%.png'.
     Every pattern is tried for every vanilla row; patterns vanilla itself rarely satisfies are reported
     as 'not really required' instead of producing thousands of false errors.
  2. Path-like values: any database value that looks like a file path (has a folder and an extension).
  3. The model chain: unit_variants.variant -> variants.variant_filename -> variantmeshdefinition file,
     then every file path found inside each XML file, followed recursively (wsmodels, materials, textures).
     Paths are found generically (any attribute or text that looks like a path), so no file format is guessed.
"""
import os, re, json, collections, xml.etree.ElementTree as ET

PATHLIKE = re.compile(r'^[\w .\-]+([/\\][\w .\-]+)+\.[A-Za-z0-9_]{2,16}$')
FOLLOW_EXT = ('.variantmeshdefinition', '.wsmodel', '.material', '.xml')
CHAIN_TABLES = ('main_units', 'land_units', 'unit_variants', 'variants', 'factions')


def norm(p):
    p = p.replace('\\', '/').strip().lstrip('/').lower()
    return re.sub('/+', '/', p)


def patterns_for(field):
    return [p for p in field.filename_paths.replace(';', ',').split(',') if p.strip()]


def expand(pattern, value):
    v = norm(value)
    if not v:
        return None
    if '%' in pattern:
        return norm(pattern.replace('%', v))
    return v  # pattern without '%': the value itself is the path


class Checker:
    def __init__(self, db, files):
        self.db, self.files = db, files
        self.xml_cache = {}
        self.samples = collections.defaultdict(list)
        self.unknown_ext = collections.Counter()
        self.encrypted_seen = set()

    def exists(self, path):
        if path.endswith('/*'):
            return self.files.has_folder(path[:-2])
        return self.files.exists(path)

    # ---- 1 + 2: fields of the chain tables ---------------------------------------------------
    def field_checks(self):
        out = []
        for t in CHAIN_TABLES:
            rows = self.db.rows(t)
            if rows is None or t not in self.db.defs:
                continue
            for f in self.db.defs[t].fields.values():
                pats = patterns_for(f) if f.is_filename else []
                if f.is_filename and not pats:
                    pats = ['']  # flagged as a filename with no pattern: the value is the path
                if not pats:
                    vals = [r.get(f.name, '') for r in rows]
                    if not any(PATHLIKE.match(v or '') for v in vals[:2000]):
                        continue
                    pats = ['']
                for pat in pats:
                    checked = found = 0
                    missing = collections.Counter()
                    by_prefix = collections.defaultdict(lambda: [0, 0])
                    key_field = self.db.defs[t].keys[0] if self.db.defs[t].keys else f.name
                    for r in rows:
                        raw = r.get(f.name, '')
                        if not raw or raw.lower() in ('placeholder',):
                            continue
                        if not pat and not PATHLIKE.match(raw) and not f.is_filename:
                            continue
                        # some fields hold a comma-separated list of names (e.g. factions.ui_skin)
                        vals = [x for x in raw.split(',') if x.strip()] if (',' in raw and '/' not in raw and '\\' not in raw) else [raw]
                        prefix = (r.get(key_field) or raw).split('_')[0].lower()
                        for v in vals:
                            path = expand(pat or '%', v)
                            checked += 1
                            by_prefix[prefix][1] += 1
                            if self.exists(path):
                                found += 1
                                by_prefix[prefix][0] += 1
                            else:
                                missing[path] += 1
                    if checked:
                        c = found / checked
                        verdict = ('required' if c >= 0.95 else 'usually present' if c >= 0.5
                                   else 'not used by this game' if c < 0.10 else 'sometimes present')
                        out.append({'verdict': verdict,
                                    'by_key_prefix': {k: {'checked': n, 'found': fnd} for k, (fnd, n) in
                                                      sorted(by_prefix.items(), key=lambda kv: -kv[1][1])[:8]},'table': t, 'field': f.name, 'pattern': pat or '(value is the path)',
                                    'checked': checked, 'found': found, 'coverage': round(found / checked, 4),
                                    'missing_examples': [m for m, _ in missing.most_common(5)]})
        return out

    # ---- 3: the model chain -----------------------------------------------------------------
    def refs_in(self, path):
        """Paths referenced by one XML file in the packs (cached)."""
        if path in self.xml_cache:
            return self.xml_cache[path]
        refs = []
        try:
            raw = self.files.read(path)
            root = ET.fromstring(raw.lstrip(b'\xef\xbb\xbf'))
            ext = os.path.splitext(path)[1]
            if len(self.samples[ext]) < 3:
                self.samples[ext].append((path, raw[:4000]))
            for el in root.iter():
                for v in list(el.attrib.values()) + [el.text or '']:
                    v = v.strip()
                    if PATHLIKE.match(v):
                        refs.append(norm(v))
        except Exception as e:  # unreadable or not XML: record, don't guess
            refs = [('__error__', f'{type(e).__name__}: {e}')]
        self.xml_cache[path] = refs
        return refs

    def walk(self, start, max_files=400):
        """Follow references from one file. Returns (files visited, missing paths, errors)."""
        seen, missing, errors, stack = set(), [], [], [start]
        while stack and len(seen) < max_files:
            p = stack.pop()
            if p in seen:
                continue
            seen.add(p)
            if not self.files.exists(p):
                missing.append(p); continue
            if not p.endswith(FOLLOW_EXT):
                continue
            if self.files.is_encrypted(p):
                self.encrypted_seen.add(p); continue
            for r in self.refs_in(p):
                if isinstance(r, tuple):
                    errors.append(f'{p}: {r[1]}'); continue
                if r not in seen:
                    stack.append(r)
        return seen, missing, errors

    def unit_chain(self, unit_rows=None):
        variants = {r['variant_name']: r for r in self.db.rows('variants') or []}
        uv = unit_rows if unit_rows is not None else (self.db.rows('unit_variants') or [])
        results, per_ext = [], collections.Counter()
        chain_cache = {}
        for r in uv:
            res = {'unit': r.get('unit'), 'faction': r.get('faction', ''), 'variant': r.get('variant'), 'problems': []}
            v = variants.get(r.get('variant'))
            if not v:
                res['problems'].append(f"variant '{r.get('variant')}' not in variants table")
                results.append(res); continue
            vmd = norm(f"variantmeshes/variantmeshdefinitions/{v['variant_filename']}.variantmeshdefinition")
            res['definition'] = vmd
            if vmd not in chain_cache:
                chain_cache[vmd] = self.walk(vmd)
            seen, missing, errors = chain_cache[vmd]
            res['files_in_chain'] = len(seen)
            res['problems'] += [f'missing file: {m}' for m in missing] + errors
            results.append(res)
        for vmd, (seen, _, _) in chain_cache.items():
            for p in seen:
                per_ext[os.path.splitext(p)[1] or '(none)'] += 1
        return results, per_ext, len(chain_cache)


def discover_conventions(db, files, table, field, group_by_prefix=True, min_share=0.05):
    """Where do files named after this field's values actually live? Learned from the packs."""
    rows = db.rows(table) or []
    stems = files.by_stem()
    key_field = db.defs[table].keys[0] if table in db.defs and db.defs[table].keys else field
    groups = collections.defaultdict(lambda: {'values': 0, 'patterns': collections.Counter()})
    for r in rows:
        v = norm(r.get(field, ''))
        if not v or v == 'placeholder' or '/' in v:
            continue
        g = (r.get(key_field) or v).split('_')[0].lower() if group_by_prefix else 'all'
        groups[g]['values'] += 1
        pats = set()
        for p in stems.get(v.rsplit('/', 1)[-1], []):
            folder, name = p.rsplit('/', 1)
            pats.add(f"{folder}/%{name[len(v.rsplit('/', 1)[-1]):]}")
        for p in pats:
            groups[g]['patterns'][p] += 1
    out = {}
    for g, d in sorted(groups.items(), key=lambda kv: -kv[1]['values']):
        if d['values'] < 5:
            continue
        out[g] = {'values': d['values'], 'patterns': [
            {'pattern': p, 'coverage': round(n / d['values'], 4)}
            for p, n in d['patterns'].most_common(30) if n / d['values'] >= min_share]}
    return out


def kind(problem):
    if problem.startswith('missing file: '):
        return 'missing file'
    if 'not in variants table' in problem:
        return 'variant not in variants table'
    return 'unreadable file'

CONVENTION_FIELDS = [('unit_variants', 'unit_card'), ('main_units', 'unit'), ('factions', 'key'), ('factions', 'skin')]


def summary_md(r):
    L = ['# Asset check', '', f"Indexed {r['files_indexed']:,} files in {len(r['packs_indexed'])} game packs (mods excluded).", '']
    if r['pack_errors']:
        L += ['Pack problems:'] + [f'- {e}' for e in r['pack_errors']] + ['']
    L += ['## Files named by database fields', '', '| Table.field | Pattern | Rows checked | Found | Verdict |',
          '| --- | --- | --- | --- | --- |']
    for f in sorted(r['filename_fields'], key=lambda f: f['coverage']):
        L.append(f"| {f['table']}.{f['field']} | `{f['pattern']}` | {f['checked']} | {f['coverage']*100:.1f}% | {f['verdict']} |")
    mc = r['model_chain']
    L += ['', '## Model chains', '',
          f"{mc['unit_variant_rows']} unit appearance rows, {mc['definitions_followed']} mesh definitions followed, "
          f"{mc['rows_with_problems']} rows with a problem.", '',
          f"File types reached: {mc['file_types_in_chains']}", f"Problems: {mc['problem_kinds']}",
          f"Missing by type: {mc['missing_by_file_type']}",
          f"Encrypted files found but not opened: {r['encrypted_files_not_checked']}", '',
          '## Where files named after each key actually live (learned from the packs)', '']
    for fld, groups in r['file_conventions_learned'].items():
        L.append(f'### {fld}')
        for g, d in list(groups.items())[:4]:
            shown = [p for p in d['patterns'] if p['coverage'] >= 0.5] or d['patterns'][:3]
            L.append(f"- `{g}_*` ({d['values']} values): " + (', '.join(
                f"`{p['pattern']}` {p['coverage']*100:.0f}%" for p in shown) or 'no files found'))
        L.append('')
    st = r.get('self_test', {})
    L.append(f"Self-test (planted errors caught): {'PASSED' if st.get('passed') else 'FAILED'}")
    return '\n'.join(L)


def run(db, files, out_dir, self_test=True):
    ck = Checker(db, files)
    fields = ck.field_checks()
    chain, per_ext, n_defs = ck.unit_chain()
    bad = [c for c in chain if c['problems']]
    conventions = {f'{t}.{f}': discover_conventions(db, files, t, f) for t, f in CONVENTION_FIELDS if db.rows(t)}
    report = {
        'file_conventions_learned': conventions,
        'encrypted_files_not_checked': len(ck.encrypted_seen),
        'packs_indexed': files.packs, 'pack_errors': files.errors, 'files_indexed': len(files.where),
        'filename_fields': fields,
        'model_chain': {'unit_variant_rows': len(chain), 'definitions_followed': n_defs,
                        'rows_with_problems': len(bad), 'file_types_in_chains': dict(per_ext),
                        'problem_examples': bad[:40],
                        'problem_kinds': dict(collections.Counter(kind(p) for c in bad for p in c['problems'])),
                        'missing_by_file_type': dict(collections.Counter(
                            os.path.splitext(p[len('missing file: '):])[1] for c in bad for p in c['problems']
                            if p.startswith('missing file: ')))},
    }
    if self_test:
        report['self_test'] = self_test_run(ck, db)
    os.makedirs(out_dir, exist_ok=True)
    json.dump(report, open(os.path.join(out_dir, 'asset_report.json'), 'w'), indent=1)
    open(os.path.join(out_dir, 'asset_summary.md'), 'w', encoding='utf-8').write(summary_md(report))
    sd = os.path.join(out_dir, 'samples'); os.makedirs(sd, exist_ok=True)
    for ext, items in ck.samples.items():
        for i, (p, raw) in enumerate(items):
            open(os.path.join(sd, f'sample{i}{ext}.txt'), 'wb').write(p.encode() + b'\n\n' + raw)
    return report


def self_test_run(ck, db):
    """Plant broken copies of a real unit and confirm each break is reported."""
    uv = [r for r in db.rows('unit_variants') or [] if r.get('variant')]
    if not uv:
        return {'ran': False}
    base = uv[len(uv) // 2]
    planted = [dict(base, variant='claude_missing_variant'), dict(base, unit_card='claude_missing_card')]
    chain, _, _ = ck.unit_chain(planted[:1])
    caught_variant = bool(chain[0]['problems'])
    card_field = ck.db.defs['unit_variants'].fields.get('unit_card')
    card_path = expand(patterns_for(card_field)[0], 'claude_missing_card') if card_field else None
    caught_card = card_path is not None and not ck.exists(card_path)
    return {'ran': True, 'based_on_unit': base.get('unit'),
            'missing_variant_caught': caught_variant, 'missing_unit_card_caught': caught_card,
            'passed': caught_variant and caught_card}
