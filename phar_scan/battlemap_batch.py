"""Many maps at once: plans a batch from the campaign's battle places, makes every map, measures how alike they
are, and writes one contact sheet for review.

  py battlemap_batch.py plan <batch folder> [--limit N] [--seed N] [--size 14x10]   writes <folder>/batch.json
  py battlemap_batch.py run <batch folder> [--jobs N]                                makes the maps not yet made
  py battlemap_batch.py sheet <batch folder>                                         writes <folder>/sheet.html again

A batch is a folder: batch.json (one brief per map), one folder per map, and sheet.html. 'run' can be stopped and
started again: a map whose brief hasn't changed isn't made twice. A map that can't be made (its brief is refused,
or the validator finds a problem) doesn't stop the others; the sheet says why. Standard library only.
"""
import hashlib, html, json, math, os, random, re, sys, time, unicodedata

import battlemap_campaign as bcam
import battlemap_catalogue as bcat
import battlemap_settlement as bset
import battlemap_signature as bsig
import battlemap_terrain as bter

HERE = os.path.dirname(os.path.abspath(__file__))
NEAR = 150            # campaign map pixels: places closer than this count as neighbours
# how far apart two maps must be in each measure to count as one step different (see alike())
STEP = {'relief': 15.0, 'slope_mid': 1.5, 'slope_steep': 4.0, 'high_share': 0.12, 'forest': 0.02, 'scrub': 0.08, 'stones': 0.03, 'wet': 0.03, 'mud': 0.008,
        'soft_sand': 0.04, 'open': 0.15, 'battle_turn': 75.0, 'battle_rise': 8.0, 'battle_x': 0.4, 'battle_z': 0.4, 'hill': 1.0, 'grain_c': 0.2, 'grain_s': 0.2, 'battle_high': 0.15, 'town': 0.5}
# Maps closer than this many steps (all measures together) are flagged as too alike. Set by trial: six maps made from
# one brief with only the seed changed lay 1.4 to 2.8 steps apart (2.2 in the middle); twelve maps with different
# recipes and signatures lay 2.2 to 9.7 apart (4.9 in the middle). So: closer than same-brief maps usually are.
ALIKE = 2.2


def slug(text):
    t = unicodedata.normalize('NFKD', text.replace('[PH]', '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '_', t).strip('_') or 'place'


def plan(extracted, catalogue, seed=1, limit=None, size='14x10', kind='land_normal', prefix='gen'):
    """One brief per dry battle place: climate from the campaign's ground, culture from CA's own settlement map
    there (when its name says), and a terrain recipe drawn by how rugged the place is, steered away from the
    recipes its neighbours already have, so the country changes as an army marches."""
    camp = bcam.Campaign(extracted); rng = random.Random(f'{seed}/batch'); cols, rows = (int(v) for v in size.split('x'))
    towns = {q['name']: q['map'] for k in ('settlement_unfortified', 'settlement_standard') for q in camp.places(k)}
    briefs = []; skipped = []; used = {}; has = {}
    unwalled = {q['name'] for q in camp.places('settlement_unfortified')}                                  # places where CA's own map is a town without walls
    builders = {c for c in catalogue.cultures() if len(catalogue.houses(c)) >= bset.MIN_HOUSES and all(catalogue.victory_points(c).values())}
    for pl in sorted(camp.places(kind), key=lambda q: (q['at'][1] // 200, q['at'][0])):
        d = camp.describe(pl['at'][0], pl['at'][1], cols, rows)
        if d['water'] > 0.02:
            skipped.append((pl['name'], f"{d['water']:.0%} water")); continue
        if d['kit'] not in catalogue.climates():
            skipped.append((pl['name'], 'no climate kit')); continue
        r = bter.ruggedness(d); names = list(bter.RELIEF); w = []
        near = [b for b in briefs if abs(b['at'][0] - pl['at'][0]) < NEAR and abs(b['at'][1] - pl['at'][1]) < NEAR]
        for n in names:
            base = bter.RELIEF[n][2] * (1 - r) + bter.RELIEF[n][3] * r
            w.append(base * 0.25 ** sum(1 for b in near if b['recipe'] == n))
        name = f"{prefix}_{slug(pl['name'])}"; used[name] = used.get(name, 0) + 1; recipe = rng.choices(names, w)[0]
        culture = bcat.culture_of_map(towns.get(pl['name'], ''))
        town = pl['name'] in unwalled and culture in builders and min(cols, rows) >= 8 and max(cols, rows) >= 11      # a town where CA has one, if this culture's houses are measured and the map has room for it beside the field battle
        briefs.append({'name': f'{name}_{used[name]:02d}', 'place': pl['name'], 'at': list(pl['at']), 'size': size, 'seed': rng.randrange(1, 10 ** 6), 'climate': d['kit'],
                       'culture': culture, 'recipe': recipe,
                       'signature': bsig.choose(rng, recipe, has.setdefault(d['kit'], bsig.has_of(catalogue, d['kit'])), [b['signature'] for b in near]), 'battles': ([{'kind': 'unfortified'}] if town else []) + [{'kind': 'field'}]})
    if limit and limit < len(briefs):                        # a smaller batch is an even pick from the whole plan, so it spans the campaign and a later full batch keeps these maps as they are
        briefs = [briefs[round(i * (len(briefs) - 1) / max(1, limit - 1))] for i in range(limit)]
    return briefs, skipped


def measures(m):
    """What a map is like, in numbers the sameness check compares."""
    f = m.fields; w = f.w; hgt = f.layers['height']; sl = f.slope()
    inside = [j * w + i for j in range(0, f.h, 2) for i in range(0, w, 2) if 0 <= f.x_of(i) <= f.W and 0 <= f.z_of(j) <= f.H]
    hs = sorted(hgt[k] for k in inside); ss = sorted(sl[k] for k in inside); n = len(inside); lo, hi = hs[0], hs[-1]
    share = lambda name, t=0.5: (sum(1 for k in inside if f.layers[name][k] >= t) / n) if name in f.layers else 0.0
    out = {'relief': hi - lo, 'slope_mid': ss[n // 2], 'slope_steep': ss[int(0.95 * (n - 1))], 'high_share': sum(1 for v in hs if v > lo + 0.5 * (hi - lo)) / n,
           'forest': share('floor'), 'scrub': share('scrub'), 'stones': share('stones'), 'wet': share('wet'), 'mud': share('mud'), 'soft_sand': share('soft_sand'),
           'open': sum(1 for k in inside if sl[k] < 5.0 and ('floor' not in f.layers or f.layers['floor'][k] < 0.3)) / n}
    c2 = 2 * f.cell; jxx = jzz = jxz = 0.0                      # which way the ground's grain runs, and how strongly (ridges all one way, or no way)
    for k in inside:
        if w <= k < len(hgt) - w and 0 < k % w < w - 1:
            gx = (hgt[k + 1] - hgt[k - 1]) / c2; gz = (hgt[k + w] - hgt[k - w]) / c2; jxx += gx * gx; jzz += gz * gz; jxz += gx * gz
    if jxx + jzz > 0:
        out['grain_c'] = (jxx - jzz) / (jxx + jzz); out['grain_s'] = 2 * jxz / (jxx + jzz)
    out['town'] = 1.0 if any(x['kind'] == 'unfortified' for x in m.battles.values()) else 0.0
    b = next((x for x in m.battles.values() if x['kind'] == 'field'), None)
    if b:
        zh = [sum(f.at('height', x, z) for x, z in s['zone']) / len(s['zone']) for s in b['sides']]
        out.update({'battle_turn': b['angle'] % 180, 'battle_rise': abs(zh[0] - zh[1]) if len(zh) == 2 else 0.0, 'battle_high': (sum(zh) / len(zh) - hs[n // 2]) / max(1.0, hi - lo), 'battle_x': b['centre'][0] / f.W, 'battle_z': b['centre'][1] / f.H,
                    'hill': 1.0 if b.get('hills') else 0.0})
    return {k: round(v, 4) for k, v in out.items()}


def distance(a, b):
    """How many steps apart two maps are, all measures together. A battle's direction wraps round at 180 degrees."""
    t = 0.0
    for k, s in STEP.items():
        if k in a and k in b:
            d = abs(a[k] - b[k])
            if k == 'battle_turn':
                d = min(d, 180.0 - d)
            t += (d / s) ** 2
    return math.sqrt(t)


def _hash(brief):
    return hashlib.sha1(json.dumps(brief, sort_keys=True).encode()).hexdigest()[:16]


def _one(args):
    """Makes one map (in its own process). Never raises: a failure is a status."""
    folder, brief, extracted, raw_data = args; name = brief.get('name', '?'); out = os.path.join(folder, name); t = time.time()
    import battlemap_run as brun, battlemap_draw as bd
    status = {'name': name, 'place': brief.get('place'), 'hash': _hash(brief), 'made_by': brun.VERSION}
    try:
        r = brun.make(dict(brief), out, extracted, raw_data, log=lambda s: None)
        page, F = bd.review_page(r['result']['tile'], os.path.join(out, name + '_review.html'), thumb=os.path.join(out, name + '_thumb.svg'))
        n = {k: sum(1 for f in F if f.level == k) for k in ('problem', 'warning', 'note')}
        status.update({'ok': not n['problem'], 'findings': n, 'why': [str(f) for f in F if f.level != 'note'][:6], 'missing': r['result']['missing'], 'shares': r['shares'],
                       'measures': measures(r['model']), 'brief': r['brief'], 'plants': r['result']['plants']})
    except Exception as e:
        status.update({'ok': False, 'why': [f'{type(e).__name__}: {e}'], 'findings': {'problem': 1, 'warning': 0, 'note': 0}})
    status['seconds'] = round(time.time() - t, 1)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'status.json'), 'w', encoding='utf-8') as f:
        json.dump(status, f, indent=1)
    return status


def statuses(folder):
    with open(os.path.join(folder, 'batch.json'), encoding='utf-8') as f:
        briefs = json.load(f)
    out = []
    for b in briefs:
        p = os.path.join(folder, b['name'], 'status.json'); s = None
        if os.path.exists(p):
            with open(p, encoding='utf-8') as f:
                s = json.load(f)
        out.append((b, s))
    return out


def run(folder, jobs=None, extracted=None, raw_data=None, log=print):
    import battlemap_run as brun
    extracted = extracted or os.path.join(HERE, 'out', 'extracted'); raw_data = raw_data or os.path.normpath(os.path.join(HERE, '..', 'assembly_kit', 'raw_data'))
    todo = [(folder, b, extracted, raw_data) for b, s in statuses(folder) if not s or s.get('hash') != _hash(b) or s.get('made_by') != brun.VERSION]
    total = len(statuses(folder)); log(f'{total} maps in the batch; {len(todo)} to make')
    jobs = max(1, min(jobs or max(1, (os.cpu_count() or 2) - 1), len(todo) or 1)); t = time.time(); done = 0
    if jobs == 1:
        for a in todo:
            s = _one(a); done += 1; log(f"  {done}/{len(todo)} {s['name']}: {'made' if s['ok'] else 'NOT made: ' + s['why'][0]} ({s['seconds']:.0f} s)")
    elif todo:
        import multiprocessing
        with multiprocessing.Pool(jobs) as pool:
            for s in pool.imap_unordered(_one, todo):
                done += 1; log(f"  {done}/{len(todo)} {s['name']}: {'made' if s['ok'] else 'NOT made: ' + s['why'][0]} ({s['seconds']:.0f} s)")
    if todo:
        log(f'{len(todo)} maps in {time.time() - t:.0f} s with {jobs} at a time')
    return sheet(folder, log)


def alike(folder):
    """For each made map: its nearest other map and how far (in steps). [(name, nearest name, distance)]"""
    made = [(s['name'], s['measures']) for b, s in statuses(folder) if s and s.get('measures')]
    out = []
    for name, a in made:
        best = min(((distance(a, b), other) for other, b in made if other != name), default=(None, None))
        out.append((name, best[1], best[0]))
    return out


def sheet(folder, log=print):
    """The contact sheet: every map's picture, what it is, what the checks found, and which other map it is most like."""
    st = statuses(folder); near = {n: (o, d) for n, o, d in alike(folder)}; esc = html.escape
    cards = {'look': [], 'good': [], 'waiting': []}
    for b, s in st:
        name = b['name']
        if not s:
            cards['waiting'].append(f'<div class="c"><b>{esc(name)}</b><div class="s">not made yet</div></div>'); continue
        o, d = near.get(name, (None, None)); twin = d is not None and d < ALIKE
        fd = s.get('findings', {}); bad = not s.get('ok') or fd.get('warning') or twin or s.get('missing')
        br_ = s.get('brief') or b; sh = s.get('shares') or {}
        facts = f"{esc(str(br_.get('place', '')))} · {esc(str(br_.get('recipe', '?')).replace('_', ' '))}" + (f", {esc(bsig.SIGNATURES[br_['signature']][0])}" if br_.get('signature') in bsig.SIGNATURES else '') + f" · {esc(str(br_.get('climate', '?')))}" + (f" · {esc(br_['culture'])}" if br_.get('culture') else '')
        if any(x.get('kind') == 'unfortified' for x in br_.get('battles') or ()):
            facts += ' · a town'
        nums = ' · '.join(f"{k} {v:.0%}" for k, v in (('forest', sh.get('floor', 0)), ('mud', sh.get('mud', 0)), ('wet', sh.get('wet', 0)), ('soft sand', sh.get('soft_sand', 0))) if v)
        notes = []
        if not s.get('ok'):
            notes.append('<span class="p">Not made: ' + esc('; '.join(s.get('why') or ['?']))[:300] + '</span>')
        elif fd.get('warning'):
            notes.append('<span class="w">' + esc('; '.join(s.get('why') or []))[:300] + '</span>')
        if s.get('missing'):
            notes.append('<span class="w">Not written: ' + esc('; '.join(x.split(' (')[0] for x in s['missing'])) + '</span>')
        if o:
            notes.append(f'<span class="{"w" if twin else "s"}">{"Too alike: " if twin else "most like "}<a href="#{esc(o)}">{esc(o)}</a> ({d:.1f} steps)</span>')
        pic = f'<a href="{esc(name)}/{esc(name)}_review.html"><img loading="lazy" src="{esc(name)}/{esc(name)}_thumb.svg" alt=""></a>' if s.get('measures') else ''
        cards['look' if bad else 'good'].append(f'<div class="c" id="{esc(name)}">{pic}<b>{esc(name)}</b><div class="s">{facts}</div><div class="s">{nums}</div>' + ''.join(f'<div>{x}</div>' for x in notes) + '</div>')
    made = sum(1 for b, s in st if s and s.get('ok'))
    h = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Battle map batch</title><style>'
         'body{font:13px/1.4 system-ui,"Segoe UI",sans-serif;color:#22201c;background:#f6f3ec;margin:18px}h1{font-size:19px;margin:0 0 4px}h2{font-size:15px;margin:22px 0 8px}'
         '.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:14px}.c{background:#fff;border:1px solid #d9d3c4;padding:8px;border-radius:4px}'
         '.c img{width:100%;height:auto;display:block;margin-bottom:6px}.s{color:#6f6a60;font-size:12px}.p{color:#b3261e}.w{color:#9a6a00}a{color:#1f5fa8}'
         '</style></head><body>', f'<h1>Battle map batch: {esc(os.path.basename(os.path.abspath(folder)))}</h1>',
         f'<div>{len(st)} maps planned · {made} made · {len(cards["look"])} to look at · {len(cards["waiting"])} not made yet. Click a picture for its review page. '
         f'Two maps are "too alike" when all their measures together differ by fewer than {ALIKE:.1f} steps (relief, slopes, forest, mud, how open, where and which way the battle lies).</div>']
    for key, title in (('look', 'To look at'), ('good', 'Made, nothing found'), ('waiting', 'Not made yet')):
        if cards[key]:
            h.append(f'<h2>{title} ({len(cards[key])})</h2><div class="g">' + ''.join(cards[key]) + '</div>')
    h.append('</body></html>')
    p = os.path.join(folder, 'sheet.html')
    with open(p, 'w', encoding='utf-8') as f:
        f.write('\n'.join(h))
    log(f'contact sheet: {p}')
    return p


def main(argv):
    def opt(flag, default=None, cast=str):
        return cast(argv[argv.index(flag) + 1]) if flag in argv else default
    if len(argv) < 3 or argv[1] not in ('plan', 'run', 'sheet'):
        print(__doc__); return 1
    folder = argv[2]
    if argv[1] == 'plan':
        briefs, skipped = plan(os.path.join(HERE, 'out', 'extracted'), bcat.load(), opt('--seed', 1, int), opt('--limit', None, int), opt('--size', '14x10'))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, 'batch.json'), 'w', encoding='utf-8') as f:
            f.write('[\n' + ',\n'.join(' ' + json.dumps(b) for b in briefs) + '\n]\n')
        from collections import Counter
        print(f"{len(briefs)} maps planned in {os.path.join(folder, 'batch.json')}; {len(skipped)} places left out ({dict(Counter(w.split(' ', 1)[-1] if 'water' in w else w for _, w in skipped))})")
        cells = sum(int(b['size'].split('x')[0]) * int(b['size'].split('x')[1]) for b in briefs)
        print(f'  about {cells * 0.27 / 1024:.1f} GB on disk when all are made (a 14x10 map is about 38 MB), and about half a minute a map for each processor at work')
        print('  recipes:', dict(Counter(b['recipe'] for b in briefs)), ' signatures:', dict(Counter(b['signature'] for b in briefs)), ' climates:', dict(Counter(b['climate'] for b in briefs)), ' with a town:', sum(1 for b in briefs if len(b['battles']) > 1), ' cultures:', dict(Counter(str(b['culture']) for b in briefs)))
    elif argv[1] == 'run':
        run(folder, opt('--jobs', None, int))
    else:
        sheet(folder)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
