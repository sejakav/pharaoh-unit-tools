"""How much a generated town is like CA's own small towns of its culture, measured the same way on both.

Each town is measured over its settled ground: every 4 m cell within SETTLED metres of a house (so a farm far out
or an empty corner of the map counts for nothing on either side). On it:
  houses_per_ha   houses (whole houses: battlemap_catalogue roles, 2 to 45 m long) per hectare
  built_share     the share of the settled ground under a house's footprint
  props_per_ha    the other pieces (fences, yards, props, walls; not rocks, cliffs or the battle's own pieces) per hectare
  plants_per_ha   trees and bushes placed by hand (CA's; for a generated town the ones its clusters brought) per hectare
  street_m_per_ha metres of the AI's streets per hectare (CA's from its town's logic prefab)
  house_gap       metres from a house to the next, the median (how tightly the houses stand)
  settled_ha      the settled ground, hectares (how big the town is)
  fill            the share of the town's outline (the hull round its houses) that is settled ground: low where the
                  houses stand in groups with open ground between them, as a town reads from above
  houses_per_town_ha  houses per hectare of that outline
The ground (for a generated map, as written into its tile: the height and blend images beside the .map file):
  ridge_share     the share of the settled ground on a ridge: 1.5 m above the ground 8 m away both ways, along any of
                  four lines (a bank left standing between two levels)
  trench_share    the same, sunk below it (a ditch)
  steep_share     the share that is steep: rising 1.5 m over 4 m (20 degrees or more: a bank or a step)
  faced_share     the share of the steep ground with a rock, cliff or wall piece within 6 m, or a house standing on it
  steep_rock      how much of the steep ground's texture is rock (CA paints its banks with rock: ours are bare earth)
  bare_share      the share of the settled ground that isn't mostly grass (streets, yards, trodden ground)
  street_bare     the same along the AI's streets
The town's edge (its outskirts: 20 to 60 m from the nearest house):
  edge_props_per_ha, edge_plants_per_ha  pieces and plants placed by hand per hectare there (for a generated map
                  every plant written, the countryside's too)
CA's towns of the culture give each measure's usual range (10th to 90th centile). A town scores 100 on a measure
inside that range and loses points the further outside it falls (by how many of the range's widths, as ratios),
down to 0; its score is the mean. CA's own Hittite towns score 96 to 100 against their range (one odd one 66).
'py battlemap_likeness.py' measures CA's extracted towns and writes battlemap_likeness.json; 'py battlemap_likeness.py
<map file>' scores a generated map against it. The score can't see the variety of the layout, the countryside past
the town's edge, or how the AI fights in it."""
import json, math, os, sys

import battlemap_catalogue as bcat
import battlemap_compiled as bcm
import battlemap_patterns as bpat
import battlemap_town as btown
import battlemap_fit as bfit

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'battlemap_likeness.json')
SETTLED = 20.0          # metres round a house that count as the town's settled ground
CELL = 4.0              # metres to a cell of that ground
EDGE = 60.0             # metres round a house out to which the town's edge reaches (its outskirts: SETTLED to EDGE)
RIDGE_REACH = 8.0       # metres either way the ground is read for a ridge or trench...
RIDGE = 1.5             # ...which stands this much above (or sinks below) the ground both ways
STEEP_REACH = 2.0       # metres either way the ground is read for a steep spot...
STEEP = 1.5             # ...whose ground rises this much over twice that (a bank of 20 degrees or more)
FACED = 6.0             # metres from a steep spot within which a rock, cliff or wall piece faces it (or a house stands on it:
HOUSE_EDGE = 1.0        # its footprint grown by this many metres)
WILD = 15.0             # metres: a rise this sharp is a hole in CA's height file (ground it doesn't hold), not a bank
ROCKY = ('rock', 'cliff', 'stone')   # ground textures that read as rock
RATIO_LEAST = 1.25      # the narrowest a measure's range counts as when scoring (its top a quarter above its bottom)
GRASSY = 0.5            # a spot whose ground textures are more than this share grass is grassy (else bare: street, yard)
MEASURES = ('houses_per_ha', 'built_share', 'props_per_ha', 'plants_per_ha', 'street_m_per_ha', 'house_gap', 'settled_ha', 'fill', 'houses_per_town_ha',
            'ridge_share', 'trench_share', 'steep_share', 'faced_share', 'steep_rock', 'bare_share', 'street_bare', 'edge_props_per_ha', 'edge_plants_per_ha')
VERSION = 2


def _box(catalogue, kind, key):
    fb = catalogue.data['footprints']['buildings']; fp = catalogue.data['footprints']['prefabs']
    box = (fb.get(key) or [None])[:4] if kind == 'building' else (fp.get(key) or {}).get('box')
    return None if not box or None in box else box


def measure(pieces, plants, streets, catalogue, ground=None, tex=None):
    """pieces: [(kind, key, (x, z), turn, scale)]; plants: [(x, z)]; streets: [[(x, z), ...]]; ground: (x, z) ->
    height, or None; tex: (x, z) -> the shares of grass and of rock in the ground textures there (0 to 1; None off the map), or
    None. The measures above (those needing the ground or its textures None without them)."""
    houses, props, faces, walls = [], [], [], []
    for kind, key, at, turn, sc in pieces:
        if any(w in key for w in bpat.SKIP):
            continue
        role = bcat.role_of(key); box = _box(catalogue, kind, key)
        if role in ('terrain', 'wall') or any(w in key for w in bpat.NOT_IN_TOWN):
            faces.append(at)                              # (rocks, cliffs and walls: what faces a bank)
        if role == 'house' and box and bpat.MIN_SIDE <= max(box[2] - box[0], box[3] - box[1]) * sc <= bpat.MAX_SIDE:
            houses.append((at, (box[2] - box[0]) * (box[3] - box[1]) * sc * sc))
            walls.append(btown.footprint([box[0] * sc - HOUSE_EDGE, box[1] * sc - HOUSE_EDGE, box[2] * sc + HOUSE_EDGE, box[3] * sc + HOUSE_EDGE], at, turn))
        elif role != 'terrain' and not any(w in key for w in bpat.NOT_IN_TOWN) and role not in ('other',):
            props.append(at)
    if len(houses) < 3:
        return None
    r = int(SETTLED / CELL); cells = set()
    for (x, z), _ in houses:
        i, j = int(x // CELL), int(z // CELL)
        for dj in range(-r, r + 1):
            for di in range(-r, r + 1):
                if di * di + dj * dj <= r * r:
                    cells.add((i + di, j + dj))
    ha = len(cells) * CELL * CELL / 10000.0
    inside = lambda p: (int(p[0] // CELL), int(p[1] // CELL)) in cells
    street = 0.0
    for line in streets:
        for a, b in zip(line, line[1:]):
            n = max(1, int(math.dist(a, b) // 2))
            for t in range(n):
                p = (a[0] + (b[0] - a[0]) * (t + 0.5) / n, a[1] + (b[1] - a[1]) * (t + 0.5) / n)
                if inside(p):
                    street += math.dist(a, b) / n
    pts = sorted(at for at, _ in houses); gaps = []
    for k, (x, z) in enumerate(pts):                      # nearest other house (sorted by x: look both ways until too far)
        best = 1e9
        for step in (-1, 1):
            q = k + step
            while 0 <= q < len(pts) and abs(pts[q][0] - x) < best:
                best = min(best, math.dist((x, z), pts[q])); q += step
        gaps.append(best)
    gaps.sort()
    hull = btown.hull([at for at, _ in houses]); xs = [x for x, _ in hull]; zs = [z for _, z in hull]; inn = cov = 0
    for i in range(int(min(xs) // CELL), int(max(xs) // CELL) + 1):
        for j in range(int(min(zs) // CELL), int(max(zs) // CELL) + 1):
            if bfit.inside(((i + 0.5) * CELL, (j + 0.5) * CELL), hull):
                inn += 1; cov += (i, j) in cells
    town_ha = max(inn, 1) * CELL * CELL / 10000.0
    out = _ground_measures(cells, houses, props, plants, faces, walls, streets, ground, tex, inside)
    return {**out, 'fill': round(cov / max(inn, 1), 2), 'houses_per_town_ha': round(len(houses) / town_ha, 2),'houses_per_ha': round(len(houses) / ha, 2), 'built_share': round(sum(a for _, a in houses) / (ha * 10000.0), 3),
            'props_per_ha': round(sum(1 for p in props if inside(p)) / ha, 1), 'plants_per_ha': round(sum(1 for p in plants if inside(p)) / ha, 1),
            'street_m_per_ha': round(street / ha, 1), 'house_gap': round(gaps[len(gaps) // 2], 1), 'settled_ha': round(ha, 1)}


def _ground_measures(cells, houses, props, plants, faces, walls, streets, ground, tex, inside):
    """The measures of the ground's shape and textures and of the town's outskirts (see measure)."""
    out = {}
    r = int(EDGE / CELL); ring = set()                    # the outskirts: SETTLED to EDGE metres from a house
    for (x, z), _ in houses:
        i, j = int(x // CELL), int(z // CELL)
        for dj in range(-r, r + 1):
            for di in range(-r, r + 1):
                if di * di + dj * dj <= r * r and (i + di, j + dj) not in cells:
                    ring.add((i + di, j + dj))
    ha = max(len(ring), 1) * CELL * CELL / 10000.0; inring = lambda p: (int(p[0] // CELL), int(p[1] // CELL)) in ring
    out['edge_props_per_ha'] = round(sum(1 for p in props if inring(p)) / ha, 1)
    out['edge_plants_per_ha'] = round(sum(1 for p in plants if inring(p)) / ha, 1)
    mids = [((i + 0.5) * CELL, (j + 0.5) * CELL) for i, j in cells]
    if ground is not None:
        ridge = trench = steep = faced = n = 0; rocky = []; axes = ((1.0, 0.0), (0.0, 1.0), (0.7071, 0.7071), (0.7071, -0.7071))
        near = {}; under = {}
        for x, z in faces:
            near.setdefault((int(x // FACED), int(z // FACED)), []).append((x, z))
        for poly in walls:                                # house footprints, by the 6 m squares they reach into
            xs = [q[0] for q in poly]; zs = [q[1] for q in poly]
            for gi in range(int(min(xs) // FACED), int(max(xs) // FACED) + 1):
                for gj in range(int(min(zs) // FACED), int(max(zs) // FACED) + 1):
                    under.setdefault((gi, gj), []).append(poly)
        for x, z in mids:
            h = ground(x, z); far = [(ground(x + a * RIDGE_REACH, z + b * RIDGE_REACH), ground(x - a * RIDGE_REACH, z - b * RIDGE_REACH)) for a, b in axes]
            close = [(ground(x + a * STEEP_REACH, z + b * STEEP_REACH), ground(x - a * STEEP_REACH, z - b * STEEP_REACH)) for a, b in axes]
            if any(abs(v - h) > WILD for pair in far for v in pair):
                continue                                  # a hole in the height file
            n += 1
            ridge += any(h - max(p) > RIDGE for p in far); trench += any(min(p) - h > RIDGE for p in far)
            if any(abs(p[0] - p[1]) > STEEP for p in close):
                steep += 1; gi, gj = int(x // FACED), int(z // FACED)
                t = tex(x, z) if tex is not None else None
                if t is not None:
                    rocky.append(t[1])
                faced += any(math.dist((x, z), q) <= FACED for di in (-1, 0, 1) for dj in (-1, 0, 1) for q in near.get((gi + di, gj + dj), ())) \
                    or any(bfit.inside((x, z), poly) for poly in under.get((gi, gj), ()))
        out.update({'ridge_share': round(ridge / max(n, 1), 4), 'trench_share': round(trench / max(n, 1), 4),
                    'steep_share': round(steep / max(n, 1), 3), 'faced_share': round(faced / steep, 2) if steep else 1.0,
                    'steep_rock': round(sum(rocky) / len(rocky), 3) if rocky else None})
    else:
        out.update({k: None for k in ('ridge_share', 'trench_share', 'steep_share', 'faced_share', 'steep_rock')})
    if tex is not None:
        g = [tex(x, z) for x, z in mids]; g = [v[0] for v in g if v is not None]
        out['bare_share'] = round(sum(1 for v in g if v <= GRASSY) / max(len(g), 1), 3)
        sv = []
        for line in streets:
            for a, b in zip(line, line[1:]):
                k = max(1, int(math.dist(a, b) // 2))
                for t in range(k):
                    p = (a[0] + (b[0] - a[0]) * (t + 0.5) / k, a[1] + (b[1] - a[1]) * (t + 0.5) / k)
                    if inside(p):
                        v = tex(*p)
                        if v is not None:
                            sv.append(v[0])
        out['street_bare'] = round(sum(1 for v in sv if v <= GRASSY) / len(sv), 3) if sv else None
    else:
        out.update({'bare_share': None, 'street_bare': None})
    return out


def _textures_of(names, weights):
    """(x, z) -> (the share of grass, the share of rock) in the ground textures there, from 8 texture names and
    weights(x, z); None off the map."""
    gi = [i for i, n in enumerate(names) if 'grass' in (n or '').lower()]
    ri = [i for i, n in enumerate(names) if any(w in (n or '').lower() for w in ROCKY)]

    def tex(x, z):
        w = weights(x, z)
        if w is None or not sum(w):
            return None
        t = sum(w)
        return sum(w[i] for i in gi) / t, sum(w[i] for i in ri) / t
    return tex


def measure_ca(folder, catalogue):
    """The measures of one of CA's compiled small towns (its own pieces, its hand-placed plants, its AI streets)."""
    m = bcm.CompiledMap(folder)
    pieces = [(p['kind'], p['key'], p['at'], p['turn'], p['scale']) for p in m.pieces if p['file'] == 'bmd_data']
    plants = [p['at'] for p in m.plants if p['grown'] is not True]
    hg = m.heights; tex = m.ground
    return measure(pieces, plants, bcm.streets(m) or [], catalogue, (lambda x, z: hg.at(x, z)) if hg else None,
                   _textures_of(tex.names, tex.weights) if tex else None)


def measure_model(model, catalogue, tile=None):
    """The measures of a generated town (a battlemap_model.MapModel): its pieces, the plants its clusters brought, its
    AI streets; with tile (its written tile folder) its ground and ground textures as written, and every plant
    written (the countryside's as well as the clusters')."""
    objs = list(model.objects.values())
    pieces = [(o['kind'], o['key'], o['at'], o.get('turn', 0.0), o.get('scale', 1.0)) for o in objs if o.get('kind') in ('building', 'prefab')]
    plants = [o['at'] for o in objs if o.get('kind') == 'plant']
    streets = [s['line'] for b in model.battles.values() if b.get('town') for s in b['town'].get('streets', ())]
    ground = tex = None
    if tile and os.path.isdir(tile):
        ground, tex = written_ground(tile)
        try:                                              # every plant written, the countryside's too (as CA's hand-placed ones)
            import battlemap_read as br
            plants = [(e.pos[0], e.pos[2]) for e in br.BattleMap(tile, art=True).entities.values() if e.kind == 'ECVegetation']
        except (OSError, ValueError):
            pass
    return measure(pieces, plants, streets, catalogue, ground, tex)


def written_ground(tile):
    """A written tile's ground and textures (see measure), read from its height and blend images; (None, None) where
    they aren't there."""
    import glob, re
    from array import array
    import battlemap_tiff as bt
    import battlemap_write as bw
    hf = glob.glob(os.path.join(tile, '*.height.*.tif')); bf_ = glob.glob(os.path.join(tile, '*.blend.*.tif')); tf = glob.glob(os.path.join(tile, '*.terry'))
    ground = tex = None
    if hf:
        r = bt.read_tiff(hf[0]); a = array('f'); a.frombytes(r.data); ground = bw.ground_of(r.w, r.h, a)
    if bf_ and tf:
        r = bt.read_tiff(bf_[0]); data = r.data; W, H = r.w, r.h; terry = open(tf[0], encoding='utf-8').read()
        names = [(re.search(f'texture_{i}="([^"]*)"', terry) or [None, ''])[1] for i in range(1, 9)]

        B = bw.bp.BORDER

        def weights(x, z):
            i = int((x + B) / bw.PX); j = int((z + B) / bw.PX)
            if not (0 <= i < W and 0 <= j < H):
                return None
            o = 8 * (j * W + i)
            return tuple(data[o:o + 8])
        tex = _textures_of(names, weights)
    return ground, tex



def reference(catalogue=None, folders=None, log=print):
    """Each culture's CA towns measured: {culture: {'towns': {name: measures}, 'range': {measure: [p10, median, p90]}}}."""
    catalogue = catalogue or bcat.load(); out = {}
    for f in folders or bcm.towns():
        if os.path.basename(os.path.dirname(os.path.normpath(f))).endswith('_parts'):
            continue                                      # building-slot parts: not towns
        name = os.path.basename(os.path.normpath(f)); cult = bcat.culture_of_map(name)
        try:
            st = measure_ca(f, catalogue)
        except Exception as e:
            log(f'{name}: not read ({type(e).__name__}: {e})'); continue
        if not st or not cult:
            continue
        out.setdefault(cult, {'towns': {}})['towns'][name] = st
        log(f'{name}: {cult}, ' + ', '.join(f'{k} {v}' for k, v in st.items()))
    for cult, c in out.items():
        rng = {}
        for k in MEASURES:
            vs = sorted(t[k] for t in c['towns'].values() if t.get(k) is not None)
            if not vs:
                rng[k] = None; continue
            q = lambda f: vs[min(len(vs) - 1, int(f * (len(vs) - 1) + 0.5))]
            rng[k] = [q(0.1), q(0.5), q(0.9)]
        c['range'] = rng
    return {'version': VERSION, 'cultures': out}


def score(stats, ref_range):
    """{measure: points 0-100} and the mean, against a culture's range: 100 inside its 10th-90th centile, then down by
    50 points for each of the range's widths outside it, counted as ratios (half the range's bottom is as far below
    it as twice its top is above it; the range at least RATIO_LEAST wide, so a narrow range doesn't punish a small
    miss). A range starting at 0 is counted in plain differences instead (its width at least a fifth of the median)."""
    pts = {}
    for k in MEASURES:
        if stats.get(k) is None or ref_range.get(k) is None:
            continue                                      # not measured on one side (no ground read, or no streets)
        lo, mid, hi = ref_range[k]; v = stats[k]
        if lo > 0:
            w = max(math.log(hi / lo), math.log(RATIO_LEAST))
            off = (math.log(lo / v) / w if v > 0 else 99.0) if v < lo else math.log(v / hi) / w if v > hi else 0.0
        else:
            w = max(hi - lo, 0.2 * abs(mid), 1e-6)
            off = (lo - v) / w if v < lo else (v - hi) / w if v > hi else 0.0
        pts[k] = round(max(0.0, 100.0 - 50.0 * off))
    return pts, round(sum(pts.values()) / len(pts))


def save(ref, path=FILE):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(ref, f, indent=1)


def load(path=FILE):
    with open(path, encoding='utf-8') as f:
        ref = json.load(f)
    if ref.get('version') != VERSION:
        raise ValueError(f"{path} was made by another version: run 'py battlemap_likeness.py' again")
    return ref


def report(map_path, ref=None, catalogue=None):
    """A generated map's score against CA's towns of its culture, as lines of text."""
    import battlemap_model as bm
    catalogue = catalogue or bcat.load(); ref = ref or load(); m = bm.MapModel.load(map_path, catalogue)
    c = ref['cultures'].get(m.culture)
    if not c:
        return [f'{m.name}: no CA towns of the {m.culture} culture measured']
    tile = os.path.join(os.path.dirname(os.path.abspath(map_path)), 'terrain', 'tiles', 'battle', '_assembly_kit', m.name)
    st = measure_model(m, catalogue, tile)
    if not st:
        return [f'{m.name}: no town to measure']
    pts, total = score(st, c['range'])
    out = [f"{m.name}: {total} of 100 against {len(c['towns'])} of CA's {m.culture} towns"]
    for k in MEASURES:
        r = c['range'].get(k)
        if k not in pts:
            out.append(f"  {k}: {st.get(k)} - not scored ({'not on the map' if st.get(k) is None else 'not measured on CA towns'})")
        else:
            out.append(f"  {k}: {st[k]} (CA: {r[0]} to {r[2]}, median {r[1]}) - {pts[k]}")
    if not os.path.isdir(tile):
        out.append('  (the map\'s tile folder is not beside it: the ground and its textures were not measured)')
    return out


if __name__ == '__main__':
    if len(sys.argv) > 1:                                 # py battlemap_likeness.py battle_maps\<name>\<name>.map ...
        for path in sys.argv[1:]:
            print('\n'.join(report(path)))
        sys.exit(0)
    ref = reference()
    save(ref)
    for cult, c in ref['cultures'].items():
        print(f"{cult}: {len(c['towns'])} towns; " + '; '.join(f'{k} {v[0]}-{v[2]} (median {v[1]})' if v else f'{k} not measured' for k, v in c['range'].items()))
    print('Written:', FILE)
