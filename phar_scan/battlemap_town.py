"""The plan of an unfortified town: its squares and streets, its houses, and the battle logic that follows from them.

Geometry only: no CA asset is named here (the settlement stage brings the culture's houses with their measured
footprints), and nothing is written. Sizes and distances follow CA's own unfortified towns (their logic prefabs,
measured: see the roadmap) and CA's settlement guide:

  the town         20 to 35 ha inside its perimeter (an equal-area radius of 250 to 335 m)
  area nodes       20 to 46, each 30 to 80 m a side; a capture point must fit inside one node
  streets          straight, 32 to 120 m (CA's own go shorter), each with a walkway line 15 to 25 m to either side
  entry nodes      4 to 6, 45 to 65 m outside the perimeter, joined to the town by a street
  fort approaches  one facing each entry, 60 to 100 m long, 250 to 270 m from the perimeter (about 200 m beyond the entry)
  zones            the defender deploys inside the perimeter; the attacker anywhere in the battle's square further
                   than 250 m from it; vanguard (guerrilla) limits at 200 m and 55 m

The town is laid out roads first, as CA's own small towns are: a square in the middle, a ring road round it (an
oval, sometimes open on one side) with a second square on it, roads in from outside, and roads from the ring to the
middle. Chance sets every size, bend and direction, so no two towns have the same plan. The battle's squares,
streets and entries follow the roads. Map metres throughout: x east, z as the map files have it.
"""
import math

PERIMETER_BAND = (34.0, 46.0)        # how far the perimeter stands outside the outermost squares (room for a row of houses)
ENTRY_OUT = 55.0                     # an entry node's centre beyond the perimeter
APPROACH_PAST = 14.0                 # a fort approach stands this far beyond the line the attacker must keep behind (CA's: 250 to 270 m from the perimeter)
ATTACKER_KEEP = 250.0                # the attacker deploys no nearer the perimeter than this
VANGUARD_ATTACKER = 200.0            # ...and its vanguard no nearer than this
VANGUARD_DEFENDER = 55.0             # the defender's vanguard may stand this far outside the perimeter
CAPTURE_RADIUS = 35.0
SQUARE = 1536.0                      # the battle's square (CA's 360-degree unfortified battles)


# ---- small geometry ----------------------------------------------------------------------------------------------
def hull(points):
    """The convex outline of some points, as a polygon."""
    pts = sorted(set((round(x, 3), round(z, 3)) for x, z in points))
    if len(pts) < 3:
        return pts
    def half(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(pts) + half(reversed(pts))


def grow(poly, d, steps=12, keep=6.0):
    """A convex polygon moved outward by d metres all round, with rounded corners. keep: the least distance between
    two of its points (so the outline stays a few dozen points)."""
    ring = [(x + d * math.cos(2 * math.pi * k / steps), z + d * math.sin(2 * math.pi * k / steps)) for x, z in poly for k in range(steps)]
    out = []
    for p in hull(ring):
        if not out or math.dist(p, out[-1]) >= keep:
            out.append(p)
    if len(out) > 3 and math.dist(out[0], out[-1]) < keep:
        out.pop()
    return out


def inside(p, poly):
    x, z = p; n = len(poly); hit = False
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
            hit = not hit
    return hit


def seg_dist(p, a, b):
    ax, az = a; bx, bz = b; dx, dz = bx - ax, bz - az; L = dx * dx + dz * dz
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - az) * dz) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - az - t * dz)


def outside_by(p, poly):
    """How far a point lies outside a polygon (negative: that far inside)."""
    d = min(seg_dist(p, poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly)))
    return -d if inside(p, poly) else d


def overlap(a, b):
    """Whether two convex polygons overlap (separating axes)."""
    for poly in (a, b):
        n = len(poly)
        for i in range(n):
            ex, ez = poly[(i + 1) % n][0] - poly[i][0], poly[(i + 1) % n][1] - poly[i][1]
            pa = [-ez * x + ex * z for x, z in a]; pb = [-ez * x + ex * z for x, z in b]
            if max(pa) <= min(pb) or max(pb) <= min(pa):
                return False
    return True


def rect(at, w, h, u):
    """A rectangle's corners: w metres along the unit direction u, h metres across it."""
    x, z = at; ux, uz = u; vx, vz = -uz, ux
    return [(x - ux * w / 2 - vx * h / 2, z - uz * w / 2 - vz * h / 2), (x + ux * w / 2 - vx * h / 2, z + uz * w / 2 - vz * h / 2),
            (x + ux * w / 2 + vx * h / 2, z + uz * w / 2 + vz * h / 2), (x - ux * w / 2 + vx * h / 2, z - uz * w / 2 + vz * h / 2)]


def turn_of(u):
    """The yaw (degrees) that turns a thing's own x axis to the map direction u, as the map's source writes turns."""
    return math.degrees(math.atan2(-u[1], u[0]))


def footprint(box, at, turn):
    """A building's footprint in the map: its box [x0, z0, x1, z1] about its own origin, placed and turned."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn)); x, z = at
    return [(x + a * c + b * s, z - a * s + b * c) for a, b in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]))]


def _edge(node, toward):
    """The point where the line from a node's centre toward a point leaves the node's rectangle."""
    (x, z), (ux, uz) = node['at'], node['u']; dx, dz = toward[0] - x, toward[1] - z
    L = math.hypot(dx, dz) or 1.0; a = (dx * ux + dz * uz) / L; b = (-dx * uz + dz * ux) / L
    t = min(node['size'][0] / 2 / abs(a) if abs(a) > 1e-9 else 1e9, node['size'][1] / 2 / abs(b) if abs(b) > 1e-9 else 1e9)
    return (x + dx / L * t, z + dz / L * t)


# ---- the plan ----------------------------------------------------------------------------------------------------
def _curve(a, b, mid=None, step=12.0):
    """Points from a to b along a smooth curve passing through mid (a straight line without it), about every step metres."""
    if mid is None:
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    c = (2 * mid[0] - (a[0] + b[0]) / 2, 2 * mid[1] - (a[1] + b[1]) / 2)          # the control point that makes the curve pass through mid
    n = max(2, int(round((math.dist(a, mid) + math.dist(mid, b)) / step)))
    return [((1 - t) ** 2 * a[0] + 2 * t * (1 - t) * c[0] + t * t * b[0], (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * c[1] + t * t * b[1]) for t in (k / n for k in range(n + 1))]


def _along(pts, s):
    """The point s metres along a line of points, and the line's direction there."""
    for p, q in zip(pts, pts[1:]):
        d = math.dist(p, q)
        if s <= d or q is pts[-1]:
            t = min(1.0, s / d) if d else 0.0; return (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t), ((q[0] - p[0]) / (d or 1.0), (q[1] - p[1]) / (d or 1.0))
        s -= d


def _length(pts):
    return sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))


def plan(rng, centre, houses, slope_at=None, angle=None, radius=None, entries=None, limit=None):
    """Lays out a town about a centre, roads first, as CA's own small towns are: a square in the middle, a ring road
    round it with a second square on it, roads in from outside meeting the ring, and some of them running on to the
    middle. The battle's squares, streets and entries follow the roads.
    houses: [(key, [x0, z0, x1, z1], kind)], kind 'building' or 'prefab'; slope_at(x, z) -> degrees (ground too steep
    is left unbuilt); angle: the direction (degrees) of the first road in; limit: (cx, cz, half): everything of the
    battle must lie inside this square. Returns None when chance gave a town that breaks a rule (the caller tries
    again), else a record:
      angle, perimeter, roads [{points, width, kind: main|lane}], nodes [{id, kind: area|entry, at, size [w, h], turn,
      capture, square: a real square (the middle one and the second on the ring), not a crossing or a stretch of road}], streets [{a, b, line, half}], approaches [line], captures [{name, at, node}],
      buildings [{key, kind, at, turn}], zones {attacker, defender}."""
    cx, cz = centre; base = rng.uniform(0, 360); base = round(base if angle is None else angle, 2)
    k = rng.choice((5, 6, 6, 7)); ring_r = radius or rng.uniform(165.0, 205.0); second = rng.randrange(k)
    squash = rng.uniform(0.62, 1.0); ra, rb = ring_r / math.sqrt(squash), ring_r * math.sqrt(squash); t0 = math.radians(base)      # the ring is an oval, turned any way
    def oval(t, grow_=1.0):
        x, z = ra * grow_ * math.cos(t), rb * grow_ * math.sin(t)
        return (cx + x * math.cos(t0) - z * math.sin(t0), cz + x * math.sin(t0) + z * math.cos(t0))
    ts = [(i + rng.uniform(-0.2, 0.2)) * 2 * math.pi / k for i in range(k)]; wob = [1.0 if i == second else rng.uniform(0.85, 1.15) for i in range(k)]
    off = rng.uniform(0.0, 0.3) * rb; oa = rng.uniform(0, 2 * math.pi); mid = (cx + off * math.cos(oa), cz + off * math.sin(oa))      # the middle square is off-centre
    nodes = {}; roads = []; streets = []
    def node(key, at, u, size, kind='area', capture=None, square=False):
        nodes[key] = {'id': f'{"e" if kind == "entry" else "n"}{len(nodes) + 1:02d}', 'kind': kind, 'at': at, 'u': u, 'size': size, 'capture': capture, 'square': square}; return nodes[key]
    ring = [oval(ts[i], wob[i]) for i in range(k)]
    if math.dist(ring[second], mid) < 170.0:                   # the two squares keep their distance
        return None
    if slope_at is not None and any(slope_at(*p) > 14.0 for p in ring):
        return None
    outward = [((p[0] - cx) / math.dist(p, (cx, cz)), (p[1] - cz) / math.dist(p, (cx, cz))) for p in ring]
    node('mid', mid, outward[second], [80.0, 80.0], capture='fountain', square=True)
    for i in range(k):
        node(('ring', i), ring[i], outward[i], [80.0, 80.0] if i == second else [float(rng.randint(44, 54))] * 2, capture='second' if i == second else None,
             square=i == second)                               # (another crossing on the ring is a crossing, not a square: 45 to 55 m of bare ground at every one read as empty lots)
    def road(a, b, pts, width, kind):
        """A road between two nodes: drawn as given, and walked by the AI as straight streets from square to square, with
        squares added along it wherever a street would be too long."""
        roads.append({'points': pts, 'width': width, 'kind': kind})
        A, B = nodes[a], nodes[b]; total = _length(pts)
        lo = max(A['size']) / 2; hi = total - max(B['size']) / 2; more = max(0, int(math.ceil((hi - lo) / 105.0)) - 1); chain = [A]
        for m in range(1, more + 1):
            at, u = _along(pts, lo + (hi - lo) * m / (more + 1))
            chain.append(node((a, b, m), at, u, [float(rng.randint(32, 40)), float(min(60, max(34, round(width + 14))))]))
        chain.append(B)
        for p, q in zip(chain, chain[1:]):
            p1, p2 = _edge(p, q['at']), _edge(q, p['at'])
            streets.append({'a': p['id'], 'b': q['id'], 'line': [p1, p2], 'half': round(min(max(15.0, width / 2 + 7.0), min(p['size'] + q['size']) / 2.0), 1)})
    main = lambda: round(rng.uniform(16.0, 20.0), 1); lane = lambda: round(rng.uniform(10.0, 12.0), 1)
    gap = rng.randrange(k) if rng.random() < 0.45 else None     # the ring is sometimes left open on one side
    for i in range(k):                                         # the ring road, following the oval between its squares
        if i == gap:
            continue
        j = (i + 1) % k; tm = (ts[i] + ts[j] + (2 * math.pi if j == 0 else 0.0)) / 2
        w, kind = (main(), 'main') if rng.random() < 0.4 else (lane(), 'lane')
        road(('ring', i), ('ring', j), _curve(ring[i], ring[j], oval(tm, (wob[i] + wob[j]) / 2 * rng.uniform(0.97, 1.08))), w, kind)
    inward = {second} | set(rng.sample(range(k), rng.randint(2, 4)))
    for i in sorted(inward):                                   # roads from the ring to the middle square, each with a slight bend
        a = ring[i]; L = math.dist(a, mid); n = (-(mid[1] - a[1]) / L, (mid[0] - a[0]) / L); bow = rng.uniform(-0.12, 0.12) * L
        road(('ring', i), 'mid', _curve(a, mid, ((a[0] + mid[0]) / 2 + n[0] * bow, (a[1] + mid[1]) / 2 + n[1] * bow)), main() if i == second else lane(), 'main' if i == second else 'lane')
    corners = [p for n in nodes.values() for p in rect(n['at'], n['size'][0], n['size'][1], n['u'])]
    perimeter = grow(hull(corners), rng.uniform(85.0, 110.0))
    approaches = []; order = list(range(k)); rng.shuffle(order); want = entries or rng.choice((4, 4, 5))
    for i in order:                                            # roads in from outside: an entry beyond the perimeter, a fort approach beyond that
        if len(approaches) >= want:
            break
        dev = rng.uniform(-0.45, 0.45); o = outward[i]; D = (o[0] * math.cos(dev) - o[1] * math.sin(dev), o[0] * math.sin(dev) + o[1] * math.cos(dev)); a = ring[i]; s = 0.0
        while outside_by((a[0] + D[0] * s, a[1] + D[1] * s), perimeter) < ENTRY_OUT and s < 500:
            s += 2.0
        e_at = (a[0] + D[0] * s, a[1] + D[1] * s); far = 150.0
        while outside_by((e_at[0] + D[0] * far, e_at[1] + D[1] * far), perimeter) < ATTACKER_KEEP + APPROACH_PAST and far < 400:
            far += 2.0
        ap = (e_at[0] + D[0] * far, e_at[1] + D[1] * far); L = rng.choice((60.0, 70.0, 100.0)); t = (-D[1], D[0])
        line = [(ap[0] - t[0] * L / 2, ap[1] - t[1] * L / 2), (ap[0] + t[0] * L / 2, ap[1] + t[1] * L / 2)]      # drawn so that its left side faces the town, as CA's are
        if limit and any(abs(p[0] - limit[0]) > limit[2] - 12 or abs(p[1] - limit[1]) > limit[2] - 12 for p in line):
            continue
        if slope_at is not None and slope_at(*e_at) > 14.0:
            continue
        if any(n['kind'] == 'entry' and math.dist(n['at'], e_at) < 190.0 for n in nodes.values()) or any(math.dist(ap, ((q[0][0] + q[1][0]) / 2, (q[0][1] + q[1][1]) / 2)) < 240.0 for q in approaches):
            continue                                          # two roads in keep apart
        w = main(); node(('entry', i), e_at, D, [40.0, 50.0], kind='entry'); approaches.append(line)
        road(('ring', i), ('entry', i), _curve(a, e_at), w, 'main')
        n = (-D[1], D[0]); bow = rng.uniform(-60.0, 60.0); end = (e_at[0] + D[0] * 380.0 + n[0] * bow, e_at[1] + D[1] * 380.0 + n[1] * bow)      # and on toward the map's edge, for the eye only
        roads.append({'points': _curve(e_at, end, (e_at[0] + D[0] * 190.0 + n[0] * bow * 0.8, e_at[1] + D[1] * 190.0 + n[1] * bow * 0.8)), 'width': w, 'kind': 'main'})
    if sum(1 for n in nodes.values() if n['kind'] == 'entry') < 3 or not 14 <= len(nodes) <= 46:
        return None
    if any(not 24.0 <= math.dist(*s['line']) <= 119.0 for s in streets):
        return None
    U = None
    # houses along the streets, clear of the squares and of every street's walkway
    node_boxes = [rect(n['at'], n['size'][0] + 4, n['size'][1] + 4, n['u']) for n in nodes.values()]
    lanes = []
    for s in streets:
        (ax, az), (bx, bz) = s['line']; L = math.dist(*s['line']); d = ((bx - ax) / L, (bz - az) / L)
        lanes.append(rect(((ax + bx) / 2, (az + bz) / 2), L + 2.0, 2 * s['half'], d))
    placed = []; buildings = []; grid = {}
    def clear(poly):
        if not all(inside(p, perimeter) for p in poly):
            return False
        if any(overlap(poly, b) for b in node_boxes) or any(overlap(poly, b) for b in lanes):
            return False
        gx, gz = int(poly[0][0] // 40), int(poly[0][1] // 40)
        return not any(overlap(poly, placed[i]) for a in (-1, 0, 1) for b in (-1, 0, 1) for i in grid.get((gx + a, gz + b), ()))
    for s in streets:
        (ax, az), (bx, bz) = s['line']; L = math.dist(*s['line']); d = ((bx - ax) / L, (bz - az) / L)
        for side in (1, -1):
            n = (-d[1] * side, d[0] * side); back = s['half'] + 1.5
            for row in (0, 1):
                if row and rng.random() < 0.45:
                    break
                t = rng.uniform(0.0, 5.0); deepest = 0.0
                while t < L - 4.0:
                    key, box, kind = rng.choice(houses); w, dp = box[2] - box[0], box[3] - box[1]
                    quarter = rng.choice((0, 180) if (w >= dp) == (rng.random() < 0.75) else (90, 270))      # mostly long side to the street
                    turn = turn_of(d) + quarter
                    fp = footprint(box, (0.0, 0.0), turn)
                    lo_t = min(p[0] * d[0] + p[1] * d[1] for p in fp); hi_t = max(p[0] * d[0] + p[1] * d[1] for p in fp)
                    lo_n = min(p[0] * n[0] + p[1] * n[1] for p in fp); hi_n = max(p[0] * n[0] + p[1] * n[1] for p in fp)
                    at = (ax + d[0] * (t - lo_t) + n[0] * (back - lo_n), az + d[1] * (t - lo_t) + n[1] * (back - lo_n))
                    poly = footprint([box[0] - 0.6, box[1] - 0.6, box[2] + 0.6, box[3] + 0.6], at, turn)
                    if t + (hi_t - lo_t) <= L and clear(poly) and (slope_at is None or slope_at(*at) < 11.0):
                        placed.append(poly); grid.setdefault((int(poly[0][0] // 40), int(poly[0][1] // 40)), []).append(len(placed) - 1)
                        buildings.append({'key': key, 'kind': kind, 'at': [round(at[0], 2), round(at[1], 2)], 'turn': round(turn % 360.0, 2)})
                        deepest = max(deepest, hi_n - lo_n)
                    t += (hi_t - lo_t) + (rng.uniform(8.0, 16.0) if rng.random() < (0.3 if row else 0.15) else rng.uniform(0.8, 3.5))
                back += deepest + rng.uniform(4.0, 9.0)
                if deepest == 0.0:
                    break
    if len(buildings) < 40:
        return None
    half = SQUARE / 2.0; sq = lambda inset: [(limit[0] - half + inset, limit[1] - half + inset), (limit[0] + half - inset, limit[1] - half + inset),
                                             (limit[0] + half - inset, limit[1] + half - inset), (limit[0] - half + inset, limit[1] + half - inset)] if limit else None
    r2 = lambda pts: [[round(x, 1), round(z, 1)] for x, z in pts]
    zones = {'attacker': [{'type': 'additive', 'polygon': r2(sq(4.0))}, {'type': 'subtractive', 'polygon': r2(grow(perimeter, ATTACKER_KEEP, keep=40.0))},
                          {'type': 'vanguard_additive', 'polygon': r2(sq(2.0))}, {'type': 'vanguard_subtractive', 'polygon': r2(grow(perimeter, VANGUARD_ATTACKER, keep=40.0))}],
             'defender': [{'type': 'additive', 'polygon': r2(grow(perimeter, -0.0, keep=6.0))}, {'type': 'vanguard_additive', 'polygon': r2(grow(perimeter, VANGUARD_DEFENDER, keep=20.0))}]} if limit else {}
    out_nodes = [{'id': n['id'], 'kind': n['kind'], 'at': [round(n['at'][0], 2), round(n['at'][1], 2)], 'size': n['size'], 'turn': round(turn_of(n['u']), 2), 'capture': n['capture'], 'square': n['square']} for n in nodes.values()]
    return {'angle': base, 'radius': round(ring_r, 1), 'perimeter': r2(perimeter), 'nodes': out_nodes,
            'roads': [{'points': r2(r['points']), 'width': r['width'], 'kind': r['kind']} for r in roads],
            'streets': [{'a': s['a'], 'b': s['b'], 'line': r2(s['line']), 'half': s['half']} for s in streets], 'approaches': [r2(a) for a in approaches],
            'captures': sorted(({'name': n['capture'], 'at': [round(n['at'][0], 2), round(n['at'][1], 2)], 'node': n['id'], 'radius': CAPTURE_RADIUS} for n in nodes.values() if n['capture']), key=lambda c: c['name']),
            'buildings': buildings, 'zones': zones}
