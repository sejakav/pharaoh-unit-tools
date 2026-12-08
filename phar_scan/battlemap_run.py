"""Makes a battle map from a brief by running the generator's stages on a map model.

  py battlemap_run.py <brief.json> [output folder]
  py battlemap_run.py --places [kind]            lists the campaign's battle places a brief can name

A brief needs only a name and a place:  {"name": "zeleia_field_01", "place": "Zeleia"}
Everything else is worked out and written back beside the map as <name>.brief.json, where it can be changed and the
map made again; the same brief always gives the same map. What a brief can say:
  size "14x10"; seed; climate (the ground's textures and plants); culture (whose buildings; each has its own)
  recipe (plain, rolling, ridge_and_valley, plateau_edge, pass); relief (metres from low to high ground)
  battles [{"kind": "field", "centre": [x, z], "angle": degrees}]   (leave centre and angle out to let code choose)
  ground {"mud": 0.01, "wet": 0.05}   cover {"forest": 0.04, "scrub": 0.15}      (shares of the map)
  hand {"terrain": [operations], "cover": [...]}     your own operations, applied after that stage's
  country false     the countryside painted by the generator's own rules, not as one of CA's towns of the culture
The stages, in order: terrain, water, sites, conform, settlement, ground, cover, logic (water and settlement make
nothing yet: maps are dry land with field battles). Standard library only.
"""
import json, os, random, sys

import battlemap_model as bm
import battlemap_campaign as bcam
import battlemap_catalogue as bcat
import battlemap_stages as bs
import battlemap_terrain as bter
import battlemap_signature as bsig
import battlemap_write as bw

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = 6                 # of the generator: a brief made by one version may give a different map under another


def complete(brief, catalogue, extracted):
    """A brief with everything filled in. Private entries (starting with _) carry the campaign's ground to the stages."""
    name = brief.get('name')
    if not name or not all(c.isalnum() or c == '_' for c in name) or name != name.lower():
        raise ValueError("a brief needs a 'name' of lower-case letters, digits and underscores (it becomes the map's file name)")
    if 'paint' in brief or 'dress' in brief:
        raise ValueError("this brief is in the first version's form (paint, dress). Start again from its name and place; your own operations now go under hand: {\"terrain\": [...]}")
    b = {k: v for k, v in brief.items() if not k.startswith('_')}
    if 'kit' in b:
        b.setdefault('climate', b.pop('kit'))
    b.setdefault('size', '14x10'); cols, rows = (int(v) for v in b['size'].lower().split('x'))
    if not (6 <= cols <= 16 and 6 <= rows <= 16):
        raise ValueError(f"size {b['size']}: a map is 6 to 16 tile cells each way (256 m a cell)")
    b.setdefault('seed', random.Random(name).randrange(1, 10 ** 6))
    camp = bcam.Campaign(extracted)
    if 'place' in b:
        pl = camp.find(b['place'], b.get('place_kind', 'land_normal')); b['at'] = list(pl['at']); b['place'] = pl['name']
    if 'at' not in b:
        raise ValueError("a brief needs a 'place' (a battle place's name; see --places) or 'at' (a campaign map position [x, y])")
    place = camp.describe(b['at'][0], b['at'][1], cols, rows)
    if place['water'] > 0.02:
        raise ValueError(f"{b.get('place', b['at'])}: {place['water']:.0%} of this place is water (sea or a river); coasts and rivers aren't made yet")
    b.setdefault('climate', place['kit'] or 'anatolian')
    if 'culture' not in b:                                           # the culture CA's own settlement map for this place states, if its name does
        town = next((q for k in ('settlement_standard', 'settlement_unfortified') for q in camp.places(k) if q['name'] == b.get('place')), None)
        b['culture'] = bcat.culture_of_map(town['map']) if town else None
    catalogue.climate(b['climate'])
    if b['culture'] is not None:
        catalogue.culture(b['culture'])
    rng = random.Random(f"{b['seed']}/plan")
    if 'recipe' not in b:
        b['recipe'] = bter.pick(place, rng)
    elif b['recipe'] not in bter.RECIPES:
        raise ValueError(f"no terrain recipe called '{b['recipe']}' (recipes: {', '.join(bter.RECIPES)})")
    if 'signature' not in b:
        b['signature'] = bsig.choose(rng, b['recipe'], bsig.has_of(catalogue, b['climate']))
    elif b['signature'] != 'none' and b['signature'] not in bsig.SIGNATURES:
        raise ValueError(f"no signature called '{b['signature']}' (signatures: none, {', '.join(bsig.SIGNATURES)})")
    b.setdefault('battles', [{'kind': 'field'}])
    for st in (b.get('hand') or {}):
        if st not in bm.STAGES:
            raise ValueError(f"hand: no stage called '{st}' (stages: {', '.join(bm.STAGES)})")
    b['made_by'] = VERSION
    grid, _ = camp.window(b['at'][0], b['at'][1], cols, rows)
    b['_place'] = place; b['_ground'] = [[round(v, 1) for v in r] for r in grid]
    return b


def build(plan, catalogue, log=print):
    """Runs the stages. Returns the finished map model."""
    cols, rows = (int(v) for v in plan['size'].lower().split('x'))
    m = bm.MapModel(cols, rows, plan['seed'], plan['climate'], plan.get('culture'), catalogue, name=plan['name'])
    hand = plan.get('hand') or {}
    for stage, design in bs.STAGES:
        ops = design(m, plan, catalogue, random.Random(f"{plan['seed']}/{stage}/design"))
        m.run(ops, stage)
        if hand.get(stage):
            m.run(hand[stage], 'hand:' + stage)
        if ops or hand.get(stage):
            log(f"{stage}: {len(ops)} operations" + (f", {len(hand[stage])} by hand" if hand.get(stage) else ''))
    return m


def _country(plan):
    """The countryside's ground textures as one of CA's towns of the brief's culture (battlemap_country.pick); None
    without a culture, with "country": false in the brief, or with no countryside in the pattern library."""
    if not plan.get('culture') or plan.get('country') is False:
        return None
    import battlemap_country as bco, battlemap_patterns as bpat, battlemap_settlement as bset
    bset._library(plan['culture'])
    return bco.pick(bset._LIB.get(bpat.FILE), plan['culture'], plan['seed'])


def shares(m):
    """How much of the map each cover and material takes (mask at half strength or more)."""
    f = m.fields; inside = [j * f.w + i for j in range(f.h) for i in range(f.w) if 0 <= f.x_of(i) <= f.W and 0 <= f.z_of(j) <= f.H]
    return {n: round(sum(1 for k in inside if a[k] >= 0.5) / len(inside), 4) for n, a in f.layers.items() if n not in ('height', 'wetness')}


def make(brief, out=None, extracted=None, raw_data=None, log=print):
    extracted = extracted or os.path.join(HERE, 'out', 'extracted')
    raw_data = raw_data or os.path.normpath(os.path.join(HERE, '..', 'assembly_kit', 'raw_data'))
    cat = bcat.load()
    plan = complete(brief, cat, extracted); name = plan['name']
    out = out or os.path.join(HERE, 'battle_maps', name)
    log(f"{name}: {plan.get('place', plan['at'])}, {plan['climate']}" + (f", {plan['culture']}" if plan.get('culture') else '') + f", {plan['recipe'].replace('_', ' ')}")
    m = build(plan, cat, log)
    for i, want in enumerate(plan['battles'], 1):                     # the brief records where the battles went, so the next run keeps them
        b = m.battles[want.get('catchment', f'catchment_{i:02d}')]
        want.update({'kind': b['kind'], 'centre': b['centre'], 'angle': b['angle'], 'catchment': b['catchment']})
    os.makedirs(out, exist_ok=True)
    res = bw.write_map(out, name, m.fields, cat.climate(plan['climate']), list(m.battles.values()), raw_data if os.path.isdir(raw_data) else None,
                       plan['seed'], plan.get('detail', 0.35), plan.get('plants', 1.0), log, ground_types=cat.data['ground_types'], objects=list(m.objects.values()), burns=cat.burns, paths=list(m.paths.values()), lots=[a for a in m.areas.values() if a['kind'] == 'lot'], terraces=[a for a in m.areas.values() if a['kind'] == 'terrace'],
                       country=_country(plan))
    m.save(os.path.join(out, name + '.map'))
    saved = {k: v for k, v in plan.items() if not k.startswith('_')}
    with open(os.path.join(out, name + '.brief.json'), 'w', encoding='utf-8') as f:
        f.write(brief_text(saved))
    return {'brief': saved, 'result': res, 'model': m, 'out': out, 'shares': shares(m)}


def brief_text(b):
    """The brief as JSON a person can read: one battle or operation to a line."""
    lines = ['{']; keys = list(b)
    for i, k in enumerate(keys):
        v = b[k]; end = ',' if i < len(keys) - 1 else ''
        if k == 'battles' and v:
            lines.append(f' {json.dumps(k)}: [')
            lines += ['  ' + json.dumps(s) + (',' if j < len(v) - 1 else '') for j, s in enumerate(v)]
            lines.append(' ]' + end)
        elif k == 'hand' and v:
            lines.append(f' {json.dumps(k)}: {{'); st = list(v)
            for a, s in enumerate(st):
                lines.append(f'  {json.dumps(s)}: [')
                lines += ['   ' + json.dumps(o) + (',' if j < len(v[s]) - 1 else '') for j, o in enumerate(v[s])]
                lines.append('  ]' + (',' if a < len(st) - 1 else ''))
            lines.append(' }' + end)
        else:
            lines.append(f' {json.dumps(k)}: {json.dumps(v)}{end}')
    return '\n'.join(lines + ['}', ''])


def main(argv):
    if len(argv) >= 2 and argv[1] == '--places':
        kind = argv[2] if len(argv) > 2 else 'land_normal'
        camp = bcam.Campaign(os.path.join(HERE, 'out', 'extracted'))
        for pl in sorted(camp.places(kind), key=lambda q: q['name']):
            d = camp.describe(*pl['at'])
            print(f"{pl['name']:28s} at {pl['at'][0]:4d},{pl['at'][1]:4d}  relief {d['relief']:4.0f} m  water {d['water']:3.0%}  climate {d['kit']}  (now uses {pl['map']})")
        return 0
    if len(argv) < 2:
        print(__doc__); return 1
    with open(argv[1], encoding='utf-8') as f:
        brief = json.load(f)
    r = make(brief, argv[2] if len(argv) > 2 else None)
    import battlemap_draw as bd
    page, F = bd.review_page(r['result']['tile'], os.path.join(r['out'], brief['name'] + '_review.html'))
    n = {k: sum(1 for f in F if f.level == k) for k in ('problem', 'warning', 'note')}
    print(f"\nWritten to {r['out']}")
    print(f"  shares of the map: {', '.join(f'{k} {v:.1%}' for k, v in sorted(r['shares'].items()) if v)}")
    print(f"  plants placed one by one: {r['result']['plants']}")
    print(f"  checks: {n['problem']} problem(s), {n['warning']} warning(s), {n['note']} note(s)")
    for f in F:
        if f.level != 'note':
            print(f'    {f}')
    for x in r['result']['missing']:
        print(f'  NOT written: {x}')
    print(f'  review page: {page}')
    return 1 if n['problem'] else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
