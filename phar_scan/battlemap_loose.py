"""CA's loose pieces scattered through a generated town.

On CA's small towns about a fifth of the props standing among the houses belong to no house group or yard: a
cart with its baskets, a table, a sunshade, a ladder, a stretch of woven fence, a haystack, standing in the gaps
just past the house groups (2 m past the ground a group covers at the median, 6 to 19 m from the nearest house).
The pattern library cuts them into knots (battlemap_patterns.Town._knots): pieces standing within a couple of
metres of each other, each knot in a frame turned to its nearest AI street, with how far it stood from the nearest
house and from the ground a group covers.

scatter() lays knots of the town's culture in the free ground of a generated town: each at a spot about as far
from a house and from a group's ground as it stood on CA's map, turned to the nearest road or lane, off the roads,
squares and other knots, on ground that rises no more than FLAT metres across it, until the town holds CA's
number of knot props for each house (the median of the culture's towns).

CA's hand-placed plants in no cluster go the same way (groves(): a hedge, a stand of pines, a shrub on its own),
each grove at about the distance from a house it stood at on CA's map (up to 60 m: the town's outskirts), turned at
random, off the roads, squares and the ground the clusters cover, until the town holds CA's number for each house."""
import math

import battlemap_fit as bfit
import battlemap_patterns as bpat

LOOK_HOUSE = 3.0         # metres a spot's distance to the nearest house may differ from its knot's on CA's map
LOOK_EDGE = 1            # grid steps (2 m) a spot's distance to a group's ground may differ from its knot's
REACH = 15               # grid steps from a group's ground looked at (30 m)
FLAT = 0.6               # metres the ground may rise across a knot
CLEAR = 0.5              # metres kept round a knot's outline
ROAD_CLEAR = 1.0         # metres kept off a road's or lane's edge
TREE_CLEAR = 1.5         # metres kept off a borrowed tree's trunk
TRIES = 30               # spots tried for one knot
MISSES = 300             # knots in a row that find no spot end the scattering


def pool(lib, culture):
    """The knots of a culture's towns in a pattern library, and the median of the towns' knot props per house:
    ([knot], rate); ([], 0.0) if the library holds none (one made before knots were recorded)."""
    towns = [t for t in (lib or {}).get('towns', ()) if t.get('culture') == culture and t.get('loose')]
    rates = sorted(t['loose_rate'] for t in towns if t.get('loose_rate') is not None)
    return [k for t in towns for k in t['loose']], (rates[len(rates) // 2] if rates else 0.0)


def props_in(knot):
    return sum(1 for p in knot['pieces'] if p['role'] != 'other')


def scatter(rng, knots, target, g, covered, roads, squares, houses, ground, trunks=()):
    """Knots laid in a town: [(knot, at, turn)].
    knots: the culture's knots (pool); target: how many props to lay; g: the fitting step's Grid; covered: the grid
    cells the house groups and yards cover (their masks); roads: [{'points', 'width'}], roads and lanes; squares:
    [polygon]; houses: [(x, z)] of the town's houses; ground: (x, z) -> metres, the town's ground as built;
    trunks: [(x, z)] of the trees borrowed with the groups."""
    if not knots or target <= 0 or not houses:
        return []
    blocked = set()
    for r in roads:
        blocked.update(g.along(r['points'], r['width'] / 2 + ROAD_CLEAR))
    for poly in squares:
        blocked.update(g.under(poly, bfit.SQUARE_MARGIN))
    for x, z in trunks:
        blocked.update(g.under([(x - TREE_CLEAR, z - TREE_CLEAR), (x + TREE_CLEAR, z - TREE_CLEAR), (x + TREE_CLEAR, z + TREE_CLEAR), (x - TREE_CLEAR, z + TREE_CLEAR)]))
    n = g.n; edge = {k: 0 for k in covered}; todo = list(covered); head = 0     # grid steps to the nearest covered cell
    while head < len(todo):
        k = todo[head]; head += 1
        if edge[k] >= REACH:
            continue
        y, x = divmod(k, n)
        for nk in ((k - 1) if x > 0 else -1, (k + 1) if x < n - 1 else -1, (k - n) if y > 0 else -1, (k + n) if y < n - 1 else -1):
            if nk >= 0 and nk not in edge:
                edge[nk] = edge[k] + 1; todo.append(nk)
    hash_ = {}                                                         # houses by 10 m square, for the nearest one
    for h in houses:
        hash_.setdefault((int(h[0] // 10), int(h[1] // 10)), []).append(h)

    def house_gap(p):
        i, j = int(p[0] // 10), int(p[1] // 10)
        best = min((math.dist(p, h) for di in (-2, -1, 0, 1, 2) for dj in (-2, -1, 0, 1, 2) for h in hash_.get((i + di, j + dj), ())), default=None)
        return best if best is not None else 99.0

    by_edge = {}
    for k, d in edge.items():
        if d > 0 and k not in blocked:
            by_edge.setdefault(d, []).append(k)
    segs = [(a, b) for r in roads for a, b in zip(r['points'], r['points'][1:]) if math.dist(a, b) > 0.5]

    def road_turn(p):                                                  # the nearest road's way, as a frame's turn
        a, b = min(segs, key=lambda s: bfit.seg_dist(p, s[0], s[1]))
        return (-math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))) % 360.0

    used = set(); out = []; laid = 0; misses = 0
    while laid < target and misses < MISSES:
        kn = rng.choice(knots); want = max(1, round(kn['edge'] / bfit.STEP))
        spots = [k for d in range(want - LOOK_EDGE, want + LOOK_EDGE + 1) for k in by_edge.get(d, ())]
        placed = False
        for k in rng.sample(spots, min(TRIES, len(spots))):
            if k in used:
                continue
            at = g.xy(k); at = (at[0] + rng.uniform(-0.9, 0.9), at[1] + rng.uniform(-0.9, 0.9))
            if abs(house_gap(at) - kn['house']) > LOOK_HOUSE:
                continue
            turn = (road_turn(at) + rng.choice((0.0, 180.0))) % 360.0 if segs else rng.uniform(0, 360)
            c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            poly = [(at[0] + u * c + w * s, at[1] - u * s + w * c) for u, w in kn['outline']] if len(kn['outline']) >= 3 else None
            cells = set(g.under(poly, CLEAR + bfit.STEP / 2)) if poly else set()   # (grown half a cell more: a cell is taken whole)
            for _, x, z, _t in bpat.place(kn, at, turn) + [(None, at[0], at[1], 0.0)]:
                i, j = g.ij(x, z); cells.add(j * n + i)
            if any(q in covered or q in blocked or q in used for q in cells):
                continue
            hs = [ground(x, z) for x, z in (poly or [])] + [ground(*at)]
            if max(hs) - min(hs) > FLAT:
                continue
            used.update(cells); out.append((kn, at, turn)); laid += props_in(kn); placed = True
            break
        misses = 0 if placed else misses + 1
    return out


GROVE_LOOK = 3.0         # metres a spot's distance to the nearest house may differ from its grove's on CA's map
GROVE_REACH = 62.0       # metres round a house a grove may be laid


def grove_pool(lib, culture):
    """The groves of a culture's towns in a pattern library, and the median of the towns' grove plants per house:
    ([grove], rate); ([], 0.0) if the library holds none."""
    towns = [t for t in (lib or {}).get('towns', ()) if t.get('culture') == culture and t.get('groves')]
    rates = sorted(t['grove_rate'] for t in towns if t.get('grove_rate') is not None)
    return [k for t in towns for k in t['groves']], (rates[len(rates) // 2] if rates else 0.0)


def groves(rng, pool, target, g, covered, roads, squares, houses):
    """Groves laid in and round a town: [(grove, at, turn)], until about target plants. Arguments as scatter's."""
    if not pool or target <= 0 or not houses:
        return []
    blocked = set()
    for r in roads:
        blocked.update(g.along(r['points'], r['width'] / 2 + ROAD_CLEAR))
    for poly in squares:
        blocked.update(g.under(poly, bfit.SQUARE_MARGIN))
    n = g.n; step = bfit.STEP; reach = int(GROVE_REACH / step) + 1; gap = {}           # grid cell -> metres to the nearest house
    for hx, hz in houses:
        i0, j0 = g.ij(hx, hz)
        for dj in range(-reach, reach + 1):
            for di in range(-reach, reach + 1):
                i, j = i0 + di, j0 + dj
                if not (0 <= i < n and 0 <= j < n):
                    continue
                k = j * n + i; x, z = g.xy(k); d = math.hypot(x - hx, z - hz)
                if d <= GROVE_REACH and d < gap.get(k, 1e9):
                    gap[k] = d
    by_gap = {}
    for k, d in gap.items():
        if k not in covered and k not in blocked:
            by_gap.setdefault(int(d // step), []).append(k)
    used = set(); out = []; laid = 0; misses = 0
    while laid < target and misses < MISSES:
        gr = rng.choice(pool); want = gr['house']
        spots = [k for b in range(int((want - GROVE_LOOK) // step), int((want + GROVE_LOOK) // step) + 1) for k in by_gap.get(b, ())]
        placed = False
        for k in rng.sample(spots, min(TRIES, len(spots))):
            at = g.xy(k); at = (at[0] + rng.uniform(-0.9, 0.9), at[1] + rng.uniform(-0.9, 0.9)); turn = rng.uniform(0, 360)
            c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            cells = set()
            for p in gr['plants']:
                x, z = at[0] + p['u'] * c + p['w'] * s, at[1] - p['u'] * s + p['w'] * c
                i, j = g.ij(x, z)
                if not (0 <= i < n and 0 <= j < n):
                    cells = None; break
                cells.add(j * n + i)
            if not cells or any(q in covered or q in blocked or q in used for q in cells):
                continue
            used.update(cells); out.append((gr, at, turn)); laid += len(gr['plants']); placed = True
            break
        misses = 0 if placed else misses + 1
    return out


def grove_plants(grove, at, turn):
    """Where a grove's plants land: [(plant, x, z)]."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return [(p, at[0] + p['u'] * c + p['w'] * s, at[1] - p['u'] * s + p['w'] * c) for p in grove['plants']]
