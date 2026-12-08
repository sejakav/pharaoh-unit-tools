"""Fitting CA's clusters (battlemap_patterns) into a generated town's plan (battlemap_town).

Geometry only: names no asset. The town's roads, squares and perimeter come from the plan; the clusters from the
pattern library. Clusters go down along the roads first, each turned so the side that faced a street on CA's map
faces the road, its outline kept clear of the road; then the ground left between them is filled with clusters set
down anywhere they fit. Nothing overlaps: every road (with a margin), square and placed cluster is marked on a grid.
Each cluster is used at most USES times in one town, and the choice prefers clusters not used yet.
A cluster brings CA's ground with it (battlemap_patterns 'profile'), which the writer presses into the new ground,
levelled to it round the outline; so a cluster is only set where its own ground matches the new ground round its
edge within EDGE_STEP metres (a cluster from a hillside goes on a slope that falls the same way, a flat one on
flat ground), else it would stand on a mound or in a pit.
House clusters go down first, beside the roads and lanes from the middle of the town outward, until they cover
HOUSE_SHARE of the town; then yards (CA's fields, pens and haystacks between its blocks) beside the roads and lanes
left, up to YARD_SHARE of the houses' area; ground still free is filled last.
Lanes (lanes()) cut the ground between the plan's roads into blocks of CA's size before the clusters go down, so
every cluster stands on a street as CA's do; trim_lanes() then keeps only the parts of them with a cluster beside.
"""
import math
from collections import Counter

import battlemap_patterns as bpat

STATS = Counter()          # why tries failed in the last fit (for review and tuning)

STEP = 2.0               # metres to a cell of the grid that keeps track of the ground taken
ROAD_MARGIN = 2.0        # metres kept clear on each side of a road
CLEAR = 1.0              # metres kept between two clusters
SQUARE_MARGIN = 4.0
ALONG = 26.0             # metres between the spots tried along a road
TRIES = 8                # clusters tried at each spot
USES = 2
PAST_PERIMETER = 30.0    # a cluster may reach this far past the town's perimeter (CA's own do)
FILL_TRIES = 1500        # random spots tried to fill the ground left between the roads
EDGE_STEP = 2.0          # metres: the most a cluster's own ground may differ from the new ground round its edge
TURNS = 4                # turns tried for a cluster at a free spot
HOUSE_SHARE = 0.22       # house clusters stop at this share of the town (0.30 gave a town of 19.8 ha settled; CA's Hittite towns are 10.5 to 17)
YARD_SHARE = 0.35        # yards stop at this share of the house clusters' area (CA's low Hittite towns: 0.19 and 0.35)
SPOT_JITTER = 40.0       # metres of chance added to a roadside spot's distance from the town's middle, so the edge of the built-up part is ragged
BLOCK_MAX = 5000.0       # m2: ground between roads and lanes bigger than this is cut by a lane (CA's blocks hold 2 to 4 of
                         # its clusters, whose median is 715 m2, 42 x 26 m)
BLOCK_MIN = 400.0        # m2: smaller pieces left between lanes are not cut again
PACK_ROOM = 6.0          # metres of free ground round a spot for another cluster to be tried there
PACK_TRIES = 6           # clusters tried at each spot (each in four turns)
PACK_SPOTS = 6           # spots tried in one round
PACK_MISSES = 4          # rounds in a row with nothing placed end a block
PACK_LONG = 1.5          # a cluster tried at a spot is at most this many times as long (half its length) as the room round the spot
PACK_STEPS = 60          # spots tried in one block
MASK_STEP = 2.0          # metres to a cell of a cluster's mask (battlemap_patterns.PROFILE)
LANE_WIDTH = 8.0         # metres (CA's lanes, with its small path road, are about 8 to 10 m)
LANE_MIN = 20.0          # metres: a cut shorter than this isn't made
LANE_SKEW = 0.2          # radians a lane may lean off square across its block
LANE_OFF = 0.15          # how far off the middle of its block a lane may run, as a share of the block's length
LANE_BEND = 0.06         # how far a lane's middle bows out, as a share of its length


class Grid:
    def __init__(self, cx, cz, half):
        self.x0, self.z0 = cx - half, cz - half; self.n = int(2 * half / STEP) + 1
        self.cells = bytearray(self.n * self.n)

    def ij(self, x, z):
        return int((x - self.x0) / STEP), int((z - self.z0) / STEP)

    def xy(self, k):
        j, i = divmod(k, self.n)
        return self.x0 + (i + 0.5) * STEP, self.z0 + (j + 0.5) * STEP

    def under(self, poly, grow=0.0):
        """Cells whose centres lie inside a polygon, or within 'grow' metres of it."""
        xs = [x for x, _ in poly]; zs = [z for _, z in poly]
        i0, j0 = self.ij(min(xs) - grow, min(zs) - grow); i1, j1 = self.ij(max(xs) + grow, max(zs) + grow)
        out = []; ring = list(poly) + [poly[0]]
        for j in range(max(0, j0), min(self.n - 1, j1) + 1):
            z = self.z0 + (j + 0.5) * STEP
            for i in range(max(0, i0), min(self.n - 1, i1) + 1):
                x = self.x0 + (i + 0.5) * STEP
                if inside((x, z), poly) or (grow and min(seg_dist((x, z), ring[k], ring[k + 1]) for k in range(len(ring) - 1)) <= grow):
                    out.append(j * self.n + i)
        return out

    def along(self, line, reach):
        """Cells within 'reach' metres of a polyline."""
        out = set()
        for a, b in zip(line, line[1:]):
            xs = (a[0], b[0]); zs = (a[1], b[1])
            i0, j0 = self.ij(min(xs) - reach, min(zs) - reach); i1, j1 = self.ij(max(xs) + reach, max(zs) + reach)
            for j in range(max(0, j0), min(self.n - 1, j1) + 1):
                z = self.z0 + (j + 0.5) * STEP
                for i in range(max(0, i0), min(self.n - 1, i1) + 1):
                    if seg_dist((self.x0 + (i + 0.5) * STEP, z), a, b) <= reach:
                        out.add(j * self.n + i)
        return out


def inside(p, poly):
    x, z = p; hit = False; n = len(poly)
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
            hit = not hit
    return hit


def seg_dist(p, a, b):
    ax, az = a; bx, bz = b; dx, dz = bx - ax, bz - az; L = dx * dx + dz * dz
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - az) * dz) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - az - t * dz)


def mask_cells(g, cluster, at, turn):
    """The Grid cells a cluster covers set at 'at', turned 'turn' (its 'mask'; its outline where it has none)."""
    m = cluster.get('mask')
    if not m:
        return g.under(outline(cluster, at, turn))
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn)); x, z = at; out = set()
    for i, j in m:
        u, w = i * MASK_STEP, j * MASK_STEP
        for du, dw in ((-0.5, -0.5), (0.5, -0.5), (-0.5, 0.5), (0.5, 0.5)):          # each 2 m cell's corners, so no gap falls between them when turned
            uu, ww = u + du * MASK_STEP, w + dw * MASK_STEP
            gi, gj = g.ij(x + uu * c + ww * s, z - uu * s + ww * c)
            if 0 <= gi < g.n and 0 <= gj < g.n:
                out.add(gj * g.n + gi)
    return list(out)


def outline(cluster, at, turn):
    """A cluster's outline in the map when its frame is set at 'at', turned 'turn' (battlemap_town.footprint's turns)."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn)); x, z = at
    return [(x + u * c + w * s, z - u * s + w * c) for u, w in cluster['outline']]


def edge_step(cluster, at, turn, ground):
    """How far a cluster's own ground (its profile, levelled to the new ground on average round its edge) stands
    above or below the new ground at the worst point of its edge, in metres. 0 for a cluster without a profile."""
    prof = cluster.get('profile')
    if not prof:
        return 0.0
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn)); x, z = at; d = []
    for u, w in bpat.edge_points(cluster):
        d.append(ground(x + u * c + w * s, z - u * s + w * c) - bpat.profile_at(prof, u, w))
    m = sum(d) / len(d)
    return max(abs(v - m) for v in d)


def area(poly):
    return abs(sum(poly[i][0] * poly[i - 1][1] - poly[i - 1][0] * poly[i][1] for i in range(len(poly)))) / 2


def fit(rng, town, clusters, limit, ground=None, yards=(), blocks=None):
    """Places clusters into a town plan. town: battlemap_town.plan's record; clusters: the library's house clusters
    to choose from; yards: its yards; limit: (cx, cz, half), the battle's square; ground(x, z): the new ground's
    height (a cluster is set only where its own ground matches it round its edge), or None; blocks: lanes()'s blocks,
    filled one at a time from the middle of the town outward (each as full as it will go: CA's blocks are packed and
    its other ground left open), or None to spread the clusters along the roads from the middle out.
    Returns [{'cluster': index into clusters (yards: len(clusters) + index into yards), 'at': [x, z], 'turn': degrees,
    'outline': [(x, z)]}]."""
    STATS.clear()
    cx, cz, half = limit; g = Grid(cx, cz, half); taken = g.cells
    outlined = bytearray(len(taken))                                   # the ground inside some placed cluster's outline
    for r in town['roads']:
        for k in g.along(r['points'], r['width'] / 2 + ROAD_MARGIN):
            taken[k] = 1
    for n in town['nodes']:
        if n.get('square'):
            w, h = n['size']; c, s = math.cos(math.radians(n['turn'])), math.sin(math.radians(n['turn']))
            poly = [(n['at'][0] + a * c + b * s, n['at'][1] - a * s + b * c) for a, b in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
            for k in g.under(poly, SQUARE_MARGIN):
                taken[k] = 1
    zone = grow_ring(town['perimeter'], PAST_PERIMETER)
    every = list(clusters) + list(yards); nh = len(clusters)
    used = [0] * len(every); out = []; built = {'houses': 0.0, 'yard': 0.0}

    def pick(kind='houses', small=False):
        span = range(nh) if kind == 'houses' else range(nh, len(every))
        free = [i for i in span if used[i] < USES]
        if not free:
            return None
        least = min(used[i] for i in free); pool = [i for i in free if used[i] == least]
        return rng.choices(pool, [1.0 / max(50.0, every[i]['area']) if small else every[i]['area'] for i in pool])[0]   # bigger clusters first, as blocks are; small ones to fill gaps

    def try_place(i, at, turn):
        poly = outline(every[i], at, turn)
        if not all(inside(p, zone) for p in poly[::max(1, len(poly) // 12)]):
            STATS['outside'] += 1; return False
        if any(not (cx - half < x < cx + half and cz - half < z < cz + half) for x, z in poly):
            STATS['outside'] += 1; return False
        cells = mask_cells(g, every[i], at, turn)
        if not cells or any(taken[k] for k in cells):
            STATS['taken'] += 1; return False
        if ground is not None and edge_step(every[i], at, turn, ground) > EDGE_STEP:
            STATS['edge'] += 1; return False
        hull_cells = g.under(poly)
        if any(outlined[k] for k in hull_cells):                       # two outlines crossing: each cluster presses its own ground there
            STATS['outlines cross'] += 1; return False
        STATS['placed'] += 1
        for k in hull_cells:
            outlined[k] = 1
        for k in cells:
            taken[k] = 1
        built[every[i].get('kind', 'houses')] += area(poly)
        used[i] += 1; out.append({'cluster': i, 'at': [round(at[0], 2), round(at[1], 2)], 'turn': round(turn % 360.0, 2), 'outline': [(round(x, 2), round(z, 2)) for x, z in poly]})
        return True

    spots = []                                                         # every spot beside a road or lane, both sides
    for r in town['roads']:
        pts = r['points']; half_w = r['width'] / 2 + ROAD_MARGIN
        for a, b in zip(pts, pts[1:]):
            L = math.dist(a, b)
            if L < 1:
                continue
            ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            t = rng.uniform(0, ALONG)
            while t < L:
                p = (a[0] + ux * t, a[1] + uz * t)
                for side in (1, -1):
                    spots.append((p, (-uz * side, ux * side), half_w))           # (where, the way from the road to this side, the road's half width and margin)
                t += ALONG
    mx = sum(x for x, _ in town['perimeter']) / len(town['perimeter']); mz = sum(z for _, z in town['perimeter']) / len(town['perimeter'])
    spots.sort(key=lambda q: math.dist(q[0], (mx, mz)) + rng.uniform(0, SPOT_JITTER))    # the middle of the town first
    xs = [x for x, _ in town['perimeter']]; zs = [z for _, z in town['perimeter']]; whole = area(town['perimeter'])
    enough = {'houses': lambda: built['houses'] >= HOUSE_SHARE * whole, 'yard': lambda: built['yard'] >= YARD_SHARE * built['houses']}

    def beside(p, n, half_w, kind):
        nx, nz = n
        for _ in range(TRIES):
            i = pick(kind)
            if i is None:
                return False
            c = every[i]; toward = (c.get('street') or {}).get('toward', rng.uniform(0, 360))
            phi = math.degrees(math.atan2(-nz, -nx))                         # the map direction from the cluster to the road
            turn = toward - phi
            cs, sn = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            reach = max(((u * cs + w * sn) * -nx + (-u * sn + w * cs) * -nz) for u, w in c['outline'])
            at = (p[0] + nx * (half_w + CLEAR + reach), p[1] + nz * (half_w + CLEAR + reach))
            if try_place(i, at, turn):
                return True
        return False

    def pack(blk, kind):
        """Fills a block from the inside: again and again the free spot with the most room round it, and a cluster
        that fits that room, turned to the block's grain, until no spot has PACK_ROOM metres of room or nothing
        fits PACK_MISSES times in a row."""
        cells = blk['cells']; member = set(cells)
        pts = [(g.x0 + (k % g.n + 0.5) * STEP, g.z0 + (k // g.n + 0.5) * STEP) for k in cells]; m = len(pts)
        ax = sum(x for x, _ in pts) / m; az = sum(z for _, z in pts) / m
        sxx = sum((x - ax) ** 2 for x, _ in pts) / m; szz = sum((z - az) ** 2 for _, z in pts) / m; sxz = sum((x - ax) * (z - az) for x, z in pts) / m
        grain = -math.degrees(0.5 * math.atan2(2 * sxz, sxx - szz))     # the block's long way, as a turn
        misses = 0
        for _ in range(PACK_STEPS):
            if enough[kind]():
                return
            span = range(nh) if kind == 'houses' else range(nh, len(every))
            room = {}; todo = []                                        # metres of free ground round each free cell
            for k in cells:
                y, x = divmod(k, g.n)
                if taken[k] or any(nk not in member for nk in (k - 1, k + 1, k - g.n, k + g.n)):
                    room[k] = 0; todo.append(k)
            head = 0
            while head < len(todo):
                k = todo[head]; head += 1
                for nk in (k - 1, k + 1, k - g.n, k + g.n):
                    if nk in member and nk not in room:
                        room[nk] = room[k] + 1; todo.append(nk)
            free = [k for k in cells if room.get(k, 0) * STEP * 0.85 >= PACK_ROOM]
            if not free:
                return
            placed = False                                              # a few roomy spots, the roomiest likelier
            for k in rng.choices(free, [room[k] ** 2 for k in free], k=PACK_SPOTS):
                r = room[k] * STEP * 0.85; y, x = divmod(k, g.n)        # (the room is counted in steps along the grid: a little more than as the crow flies)
                at = (g.x0 + (x + 0.5) * STEP, g.z0 + (y + 0.5) * STEP)
                fits = [i for i in span if used[i] < USES and (every[i]['extent'][3] - every[i]['extent'][1]) / 2 <= r
                        and (every[i]['extent'][2] - every[i]['extent'][0]) / 2 <= PACK_LONG * r]   # its short way within the room, its long way not much more
                fits.sort(key=lambda i: (used[i], -every[i]['area'] * rng.uniform(0.6, 1.4)))
                for i in fits[:PACK_TRIES]:
                    for t in rng.sample((0.0, 90.0, 180.0, 270.0), 4):
                        if try_place(i, at, grain + t + rng.uniform(-8.0, 8.0)):
                            placed = True; break
                    if placed:
                        break
                if placed:
                    break
            if not placed:
                misses += 1
                if misses >= PACK_MISSES:
                    return

    if blocks:
        owner = {}
        for b, blk in enumerate(blocks):
            for k in blk['cells']:
                owner[k] = b
        mine = [[] for _ in blocks]
        for p, nrm, half_w in spots:                                   # each roadside spot belongs to the block it looks into
            q = (p[0] + nrm[0] * (half_w + 6.0), p[1] + nrm[1] * (half_w + 6.0)); i, j = g.ij(*q)
            b = owner.get(j * g.n + i) if 0 <= i < g.n and 0 <= j < g.n else None
            if b is not None:
                mine[b].append((p, nrm, half_w))
        order = sorted(range(len(blocks)), key=lambda b: math.dist(blocks[b]['centre'], (mx, mz)) + rng.uniform(0, SPOT_JITTER))
        done = set()
        for kind in ('houses', 'yard'):
            todo = order if kind == 'houses' else [b for b in order if b in done] + [b for b in order if b not in done]
            for b in todo:                                             # yards go first into the blocks the houses took, beside them (on CA's
                if enough[kind]():                                     # towns its yards and pens lie among the houses, not out beyond them)
                    break
                if kind == 'houses' and b in done:
                    continue
                before = len(out)
                for _ in range(2):                                     # round its sides twice (the second pass fills gaps with smaller clusters)
                    for p, nrm, half_w in mine[b]:
                        beside(p, nrm, half_w, kind)
                n0 = STATS['placed']; pack(blocks[b], kind); STATS['by packing'] += STATS['placed'] - n0
                if len(out) > before:
                    done.add(b)
    for kind in ('houses', 'yard'):                                    # houses along the roads and lanes from the middle out, then yards
        for p, n, half_w in spots:
            if enough[kind]():
                break
            beside(p, n, half_w, kind)
        for _ in range(FILL_TRIES):                                    # then any ground still free
            if enough[kind]():
                break
            at = (rng.uniform(min(xs), max(xs)), rng.uniform(min(zs), max(zs)))
            if not inside(at, town['perimeter']):
                continue
            k = g.ij(*at)
            if taken[k[1] * g.n + k[0]]:
                continue
            i = pick(kind)
            if i is None:
                break
            for _ in range(TURNS):
                if try_place(i, at, rng.uniform(0, 360)):
                    break
    return out


def lanes(rng, town, limit):
    """Lanes splitting the ground between a town's roads into blocks of CA's size: ([{'points', 'width', 'kind': 'lane'}],
    [blocks: {'cells': the Grid cells of the block (a Grid over limit), 'centre': (x, z)}]).
    The ground inside the perimeter that no road or square takes falls into pieces; a piece bigger than BLOCK_MAX
    is cut across its long way by a lane (from the road or lane on one side to the one on the other, bent a little,
    a little off its middle), and the halves again, until every block is small enough (or too narrow to cut)."""
    cx, cz, half = limit; g = Grid(cx, cz, half); taken = g.cells; n = g.n
    for r in town['roads']:
        for k in g.along(r['points'], r['width'] / 2):
            taken[k] = 1
    for nd in town['nodes']:
        if nd.get('square'):
            w, h = nd['size']; c, s = math.cos(math.radians(nd['turn'])), math.sin(math.radians(nd['turn']))
            poly = [(nd['at'][0] + a * c + b * s, nd['at'][1] - a * s + b * c) for a, b in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
            for k in g.under(poly):
                taken[k] = 1
    inside_ = bytearray(n * n)
    for k in g.under(town['perimeter']):
        inside_[k] = 1

    def pieces(cells):
        cells = set(cells); out = []
        while cells:
            k0 = cells.pop(); part = [k0]; todo = [k0]
            while todo:
                k = todo.pop(); y, x = divmod(k, n)
                for nk in ((k - 1) if x > 0 else -1, (k + 1) if x < n - 1 else -1, (k - n) if y > 0 else -1, (k + n) if y < n - 1 else -1):
                    if nk in cells:
                        cells.discard(nk); part.append(nk); todo.append(nk)
            out.append(part)
        return out

    def xy(k):
        y, x = divmod(k, n)
        return g.x0 + (x + 0.5) * STEP, g.z0 + (y + 0.5) * STEP

    todo = [p for p in pieces(k for k in range(n * n) if inside_[k] and not taken[k]) if len(p) * STEP * STEP >= BLOCK_MIN]
    out = []; blocks = []
    while todo:
        part = todo.pop()
        if len(part) * STEP * STEP <= BLOCK_MAX:
            blocks.append(part); continue
        pts = [xy(k) for k in part]; m = len(pts); ax = sum(x for x, _ in pts) / m; az = sum(z for _, z in pts) / m
        sxx = sum((x - ax) ** 2 for x, _ in pts) / m; szz = sum((z - az) ** 2 for _, z in pts) / m; sxz = sum((x - ax) * (z - az) for x, z in pts) / m
        long_ = 0.5 * math.atan2(2 * sxz, sxx - szz) + rng.uniform(-LANE_SKEW, LANE_SKEW)
        lx, lz = math.cos(long_), math.sin(long_); dx, dz = -lz, lx              # the lane runs across the long way
        spread = 2.0 * math.sqrt(max(sxx * lx * lx + 2 * sxz * lx * lz + szz * lz * lz, 1.0))
        o = (ax + lx * rng.uniform(-LANE_OFF, LANE_OFF) * spread, az + lz * rng.uniform(-LANE_OFF, LANE_OFF) * spread)
        member = set(part)

        def walk(sign):
            t = 0.0
            while True:
                q = (o[0] + dx * sign * (t + STEP), o[1] + dz * sign * (t + STEP)); i, j = g.ij(*q)
                if not (0 <= i < n and 0 <= j < n) or j * n + i not in member:
                    return (o[0] + dx * sign * (t + STEP), o[1] + dz * sign * (t + STEP))
                t += STEP
        i, j = g.ij(*o)
        if not (0 <= i < n and 0 <= j < n) or j * n + i not in member:
            blocks.append(part); continue
        a, b = walk(-1), walk(1); L = math.dist(a, b)
        if L < LANE_MIN:
            blocks.append(part); continue
        bend = rng.uniform(-LANE_BEND, LANE_BEND) * L; mid = ((a[0] + b[0]) / 2 + lx * bend, (a[1] + b[1]) / 2 + lz * bend)
        line = [a, mid, b]; cut = g.along(line, LANE_WIDTH / 2)
        for k in cut:
            taken[k] = 1
        out.append({'points': [(round(x, 2), round(z, 2)) for x, z in line], 'width': LANE_WIDTH, 'kind': 'lane'})
        todo += [p for p in pieces(k for k in part if k not in cut) if len(p) * STEP * STEP >= BLOCK_MIN]
    return out, [{'cells': b, 'centre': (sum(xy(k)[0] for k in b) / len(b), sum(xy(k)[1] for k in b) / len(b))} for b in blocks]


def trim_lanes(lanes_, placements, keep=12.0, step=4.0, shortest=24.0):
    """The parts of each lane with a placed cluster within keep metres of it (a lane with nothing beside it is no
    lane), each at least shortest metres long."""
    polys = [p['outline'] for p in placements]; boxes = [(min(x for x, _ in q) - keep, min(z for _, z in q) - keep, max(x for x, _ in q) + keep, max(z for _, z in q) + keep) for q in polys]

    def near(p):
        for q, (x0, z0, x1, z1) in zip(polys, boxes):
            if x0 <= p[0] <= x1 and z0 <= p[1] <= z1:
                if inside(p, q) or min(seg_dist(p, q[i], q[(i + 1) % len(q)]) for i in range(len(q))) <= keep:
                    return True
        return False
    out = []
    for ln in lanes_:
        pts = ln['points']; dense = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            L = math.dist(a, b); k = max(1, int(L // step))
            dense += [(a[0] + (b[0] - a[0]) * t / k, a[1] + (b[1] - a[1]) * t / k) for t in range(1, k + 1)]
        run = []
        for p in dense + [None]:
            if p is not None and near(p):
                run.append(p); continue
            if len(run) >= 2 and sum(math.dist(a, b) for a, b in zip(run, run[1:])) >= shortest:
                out.append(dict(ln, points=[(round(x, 2), round(z, 2)) for x, z in run[::2] + ([run[-1]] if len(run) % 2 == 0 else [])]))
            run = []
    return out


def grow_ring(poly, d):
    """A polygon pushed outward by d metres (each point moved away from the middle)."""
    cx = sum(x for x, _ in poly) / len(poly); cz = sum(z for _, z in poly) / len(poly); out = []
    for x, z in poly:
        r = math.hypot(x - cx, z - cz) or 1.0
        out.append((x + (x - cx) / r * d, z + (z - cz) / r * d))
    return out
