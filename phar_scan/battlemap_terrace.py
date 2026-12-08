"""Terraces: a town on a hill, built as CA builds its high towns.

Geometry only: names no asset (the cliff pieces come from the pattern library, which read them off CA's towns).
Each block of the town (battlemap_fit.lanes) whose ground rises more than TERRACE_MIN across it becomes a level
platform at its mean height; its roads and lanes keep the hill's slope. Where a platform meets the street beside it
the ground steps: the map's writer cuts the step sharp (STEP_WIDTH metres) at the 2 m grain of its images, which
the painting's 8 m grid can't hold. Every step of more than FACE_MIN metres is faced with CA's own cliff pieces of
the town's culture, laid along it a little apart, each turned so its rock face looks at the lower side (on CA's
towns a cliff piece's face is its -w side, toward the lower ground, on about 3 placements in 4 for every kind), its
body under the higher side, sized to the step. The writer stands each one once the ground is final (stand_face):
its top a little above the higher ground, so its body reaches below the lower.

Measured on CA's Hittite towns: steps 4 m at the median, 10 to 11 m at the 90th centile; the short rock cliffs
(phar_lib_cliff_short_rockset01, 23 x 12 x 10 m) scaled 0.6 to 2.2, the big sandstone ones (58 x 32 x 24 m) for
the high steps, their tops within a metre of the higher ground.
"""
import math

TERRACE_MIN = 1.5        # metres a block's ground must rise across it to be made a platform
FACE_MIN = 1.5           # metres a step must be to be faced with cliff pieces
STEP_WIDTH = 2.0         # metres over which the writer drops a platform's edge to the street beside it
LIP = 0.3                # metres a cliff piece's top stands above the higher ground
SINK = 0.5               # metres a cliff piece's base reaches below the lower ground, at least
STEP_LEAST = 0.8         # metres of step on the finished ground under which a cliff piece is left out
OUT = 5.0                # metres outside a block's edge where the ground beyond it is read
SPACING = 0.75           # a cliff piece is laid this share of its length from the one before (they overlap a little)
BIG_STEP = 8.0           # a step higher than this takes the culture's tallest cliff pieces
FOOT = 0.15              # share of a step the ground may still stand above the lower side where a cliff piece's face is set
REACH = 6.0              # metres either way a cliff piece is moved at most to set its face at its step's foot
BAND_RISE = 12.0         # metres a platform may rise across it before its block is cut into bands along the slope (only the steepest: each band costs room for clusters, which can't straddle its step)
KEEP = 8.0               # metres round the ground a cluster covers that stays on its platform
KEEP_LEAST = 25          # grid cells (100 m2): a smaller piece of platform keeps the hill's slope
STREET_FULL = 10.0       # metres from both platforms within which the street between them takes its height from them fully
STREET_FADE = 6.0        # metres over which it slopes back to the hill's own ground past them, at least,
RAMP = 15.0              # and no steeper than this (degrees: the ramp lengthens with the height it climbs)
STREET_REACH = 34.0      # metres from a platform the streets are worked out to (STREET_FULL and a ramp of 6.4 m at RAMP)
LEVEL_ALIKE = 2.5        # metres two platforms' heights may differ for the street between them to be levelled
BAND_LEAST = 60          # grid cells (2 m: 240 m2): a piece of a band smaller than this joins the band beside it
LEAST_OF_USUAL = 1 / 3   # a cliff piece is used at no less than this share of the scale CA usually gives it: shrunk further, a
                         # rock CA uses as a 50 m cliff shows as a flat slab sticking out of the bank (seen in Terry on zeleia_hill_06)
PIECE_LONG = 30.0        # metres: a cliff piece longer than this at the scale it would take is not laid along a town's step
NEAR = 4                 # grid cells round an edge read for the way out of its block (a smooth direction, not the grid's)


def runs(cells, n):
    """A set of Grid cells as row runs [[row, first column, last column]]: compact to save."""
    rows = {}
    for k in cells:
        j, i = divmod(k, n); rows.setdefault(j, []).append(i)
    out = []
    for j in sorted(rows):
        cs = sorted(rows[j]); a = b = cs[0]
        for c in cs[1:]:
            if c == b + 1:
                b = c
            else:
                out.append([j, a, b]); a = b = c
        out.append([j, a, b])
    return out


def cells_of(rs, n):
    return [j * n + i for j, a, b in rs for i in range(a, b + 1)]


def platforms(g, blocks, height_at):
    """For each block, its platform height, or None where its ground rises TERRACE_MIN or less across it (it keeps
    the hill's own shape). g: the battlemap_fit Grid the blocks' cells belong to; height_at(x, z): the ground."""
    out = []
    for blk in blocks:
        hs = [height_at(*g.xy(k)) for k in blk['cells']]
        out.append(round(sum(hs) / len(hs), 2) if max(hs) - min(hs) > TERRACE_MIN else None)
    return out


def bands(g, blocks, height_at):
    """Blocks whose ground rises more than BAND_RISE across them, cut along the slope into bands that each rise less
    (as CA steps its high towns down the hill: one platform rising up to 4 m at the median). A block made one platform
    sits at its mean height, so where its road or lane runs down the hill beside it the street ends up sunk below it
    at one end and standing above it at the other, as deep as half its rise: with bands, a step beside a street stays
    under BAND_RISE / 2. Each band is a contour strip: its cells' heights within its share of the rise; a piece of a
    band smaller than BAND_LEAST cells joins the band next to it it is closest in height to. Returns the new blocks
    [{'cells', 'centre', 'block': index of the block it came from}], each band its own block."""
    out = []
    for b, blk in enumerate(blocks):
        hs = {k: height_at(*g.xy(k)) for k in blk['cells']}
        lo, hi = min(hs.values()), max(hs.values()); n = math.ceil((hi - lo) / BAND_RISE) if hi - lo > BAND_RISE else 1
        if n <= 1:
            out.append(dict(blk, block=b)); continue
        step = (hi - lo) / n
        band = {k: min(n - 1, int((h - lo) / step)) for k, h in hs.items()}
        parts = []; seen = set()                          # each band's connected pieces
        for k in blk['cells']:
            if k in seen:
                continue
            todo = [k]; seen.add(k); part = []
            while todo:
                c = todo.pop(); part.append(c)
                for d in (-1, 1, -g.n, g.n):
                    q = c + d
                    if q in band and q not in seen and band[q] == band[k] and (d in (-g.n, g.n) or q // g.n == c // g.n):
                        seen.add(q); todo.append(q)
            parts.append(part)
        owner = {}
        for i, part in enumerate(parts):
            for c in part:
                owner[c] = i
        for i, part in sorted(enumerate(parts), key=lambda ip: len(ip[1])):     # small pieces join a neighbour
            if len(part) >= BAND_LEAST or not part:
                continue
            mean = sum(hs[c] for c in part) / len(part); best = None
            for c in part:
                for d in (-1, 1, -g.n, g.n):
                    j = owner.get(c + d)
                    if j is not None and j != i and parts[j]:
                        mj = sum(hs[q] for q in parts[j]) / len(parts[j])
                        if best is None or abs(mj - mean) < best[0]:
                            best = (abs(mj - mean), j)
            if best:
                j = best[1]
                for c in part:
                    owner[c] = j
                parts[j] = parts[j] + part; parts[i] = []
        for part in parts:
            if part:
                xs = [g.xy(c) for c in part]
                out.append({'cells': part, 'centre': (sum(x for x, _ in xs) / len(xs), sum(z for _, z in xs) / len(xs)), 'block': b})
    return out


def under_houses(g, blocks, levels, taken, height_at):
    """The platforms cut down to the ground the town's clusters stand on: each block's cells within KEEP metres of a
    cell a placed cluster covers (taken), in connected pieces, each piece level at its own mean height (or keeping the
    hill's shape if it rises TERRACE_MIN or less). The rest of each block keeps the hill's own slope: CA terraces the
    ground under its houses, not empty hillside (a platform the size of the whole block, with few houses on it, left
    long earth banks across bare slopes). Returns (blocks, levels) as platforms() gives them."""
    r = max(1, int(round(KEEP / 2.0))); near = set()
    for k in taken:
        j, i = divmod(k, g.n)
        for dj in range(-r, r + 1):
            for di in range(-r, r + 1):
                if di * di + dj * dj <= r * r and 0 <= i + di < g.n and 0 <= j + dj < g.n:
                    near.add((j + dj) * g.n + i + di)
    out_b, out_l = [], []
    for blk, lv in zip(blocks, levels):
        if lv is None:
            continue
        keep = set(blk['cells']) & near; seen = set()
        for k in sorted(keep):
            if k in seen:
                continue
            todo = [k]; seen.add(k); part = []
            while todo:
                c = todo.pop(); part.append(c)
                for d in (-1, 1, -g.n, g.n):
                    q = c + d
                    if q in keep and q not in seen and (d in (-g.n, g.n) or q // g.n == c // g.n):
                        seen.add(q); todo.append(q)
            if len(part) < KEEP_LEAST:
                continue
            hs = [height_at(*g.xy(c)) for c in part]
            if max(hs) - min(hs) <= TERRACE_MIN:
                continue
            xs = [g.xy(c) for c in part]
            out_b.append({'cells': part, 'centre': (sum(x for x, _ in xs) / len(xs), sum(z for _, z in xs) / len(xs))})
            out_l.append(round(sum(hs) / len(hs), 2))
    return out_b, out_l


def streets(g, blocks, levels, height_at):
    """The ground of the streets between platforms of about one height: {grid cell: height}. A street keeps the
    hill's slope where it runs along the hill between platforms of different heights (the steps either side are faced
    with cliffs), but where it runs down the hill between two platforms of about the same height (within LEVEL_ALIKE)
    it would sink into a trench at one end and stand up as a ridge at the other: there it takes their height (closer
    platforms weighing more). Between platforms of different heights it is kept between theirs (no lower than the
    lower, no higher than the higher). Past their ends it slopes back to the hill's own ground within STREET_REACH
    metres or more, no steeper than RAMP, as CA's streets ramp between its terraces."""
    owner = {}
    for b, (blk, lv) in enumerate(zip(blocks, levels)):
        if lv is not None:
            for k in blk['cells']:
                owner[k] = b
    r = int(STREET_REACH / g_step(g)) + 1; offs = [(di, dj, math.hypot(di, dj) * g_step(g)) for dj in range(-r, r + 1) for di in range(-r, r + 1)
                                                 if 0 < math.hypot(di, dj) * g_step(g) <= STREET_REACH]
    near = {}                                            # cell -> {platform: distance}
    for k, b in owner.items():
        if all(owner.get(k + d) == b for d in (-1, 1, -g.n, g.n)):
            continue                                     # inside its platform: not on its edge
        j, i = divmod(k, g.n)
        for di, dj, d in offs:
            ii, jj = i + di, j + dj
            if not (0 <= ii < g.n and 0 <= jj < g.n):
                continue
            c = jj * g.n + ii
            if c in owner:
                continue
            m = near.setdefault(c, {})
            if d < m.get(b, 1e9):
                m[b] = d
    out = {}
    for c, m in near.items():
        if len(m) < 2:
            continue
        ds = sorted((d, b) for b, d in m.items()); l1 = levels[ds[0][1]]; nat = height_at(*g.xy(c))
        alike = [(d, levels[b]) for d, b in ds if abs(levels[b] - l1) <= LEVEL_ALIKE]
        if len(alike) >= 2:                              # between platforms of about one height: their height
            target = sum(lv / (d + 1.0) for d, lv in alike) / sum(1.0 / (d + 1.0) for d, lv in alike); d2 = alike[1][0]
        else:                                            # between platforms of different heights: kept between them
            (d1, b1), (d2, b2) = ds[0], ds[1]; lo, hi = sorted((levels[b1], levels[b2]))
            target = min(hi, max(lo, nat))
        fade = max(STREET_FADE, abs(target - nat) / math.tan(math.radians(RAMP)))     # a ramp no steeper than RAMP
        s = 1.0 if d2 <= STREET_FULL else max(0.0, 1.0 - (d2 - STREET_FULL) / fade)
        if s <= 0.0 or abs(target - nat) < 0.01:
            continue
        out[c] = nat + (target - nat) * (0.5 - 0.5 * math.cos(math.pi * s))
    return out


def g_step(g):
    return getattr(g, 'step', None) or 2.0


def ground_with(g, blocks, levels, height_at, street=None):
    """The ground with the platforms and their streets (streets(): worked out here unless given): a function
    (x, z) -> height."""
    owner = {}
    for b, (blk, lv) in enumerate(zip(blocks, levels)):
        if lv is not None:
            for k in blk['cells']:
                owner[k] = lv
    street = streets(g, blocks, levels, height_at) if street is None else street

    def ground(x, z):
        i, j = g.ij(x, z)
        if not (0 <= i < g.n and 0 <= j < g.n):
            return height_at(x, z)
        k = j * g.n + i; lv = owner.get(k)
        if lv is not None:
            return lv
        return street.get(k, None) if k in street else height_at(x, z)
    return ground


def faces(rng, g, blocks, levels, height_at, cliffs, boxes):
    """Cliff pieces along every step of more than FACE_MIN metres between a platform and the ground beside it.
    cliffs: [(key, how often CA uses it, its usual scale)] of the town's culture; boxes: {key: [x0, z0, x1, z1, height]}.
    Returns [{'key', 'at', 'turn', 'scale', 'height' (the piece's, unscaled), 'inside': [x, z], 'outside': [x, z], 'step'}]: inside and outside are where the
    writer reads the ground on the platform's side and on the other (stand_face)."""
    usable = [(k, n, s) for k, n, s in cliffs if k in boxes and len(boxes[k]) >= 5 and boxes[k][4] > 1.0
              and (boxes[k][2] - boxes[k][0]) * s * LEAST_OF_USUAL <= PIECE_LONG]           # CA's great cliffs (30 m pieces at 5 times) stay out
    if not usable:
        return []
    short = [c for c in usable if boxes[c[0]][4] <= 15.0] or usable
    tall = sorted(usable, key=lambda c: -boxes[c[0]][4])[:max(1, len(usable) // 3)]
    ground = ground_with(g, blocks, levels, height_at); out = []
    for blk, lv in zip(blocks, levels):
        if lv is None:
            continue
        member = set(blk['cells']); edge = []
        for k in blk['cells']:
            if all(k + d in member for d in (-1, 1, -g.n, g.n)):
                continue
            j, i = divmod(k, g.n); sx = sz = 0.0; m = 0                # the way out of the block here: away from its cells near by
            for dj in range(-NEAR, NEAR + 1):
                for di in range(-NEAR, NEAR + 1):
                    if di * di + dj * dj <= NEAR * NEAR and (j + dj) * g.n + i + di in member:
                        sx += di; sz += dj; m += 1
            L = math.hypot(sx, sz)
            if L == 0:
                continue
            x, z = g.xy(k); n = (-sx / L, -sz / L)
            o = (x + n[0] * OUT, z + n[1] * OUT); step = lv - ground(*o)
            if abs(step) >= FACE_MIN:
                edge.append(((x, z), n, step, o))
        rng.shuffle(edge); laid = []
        edge.sort(key=lambda e: -abs(e[2]))                  # the highest steps first, so they are faced first
        for q, n, step, o in edge:
            pool = tall if abs(step) > BIG_STEP else short
            key, _, usual = rng.choices(pool, [c[1] for c in pool])[0]; b = boxes[key]
            sc = min(2.5, max(0.5, (abs(step) + 2.0) / b[4], usual * LEAST_OF_USUAL))   # never shrunk to a pebble of what CA made it
            if (b[2] - b[0]) * sc > PIECE_LONG:
                continue                                     # too big for a town's step at a size CA would use it
            length = (b[2] - b[0]) * sc
            if any(math.dist(q, p) < SPACING * max(length, ln) for p, ln in laid):
                continue
            low = n if step > 0 else (-n[0], -n[1])         # the way to the lower side: out of a raised platform, into a sunk one
            front = (q[0] + n[0] * 1.5, q[1] + n[1] * 1.5)    # the step's face, a metre and a half outside the block's edge
            back = abs(b[1]) * sc                              # the piece's -w side is its face: its origin sits that far behind it
            at = (front[0] - low[0] * back, front[1] - low[1] * back)
            turn = math.degrees(math.atan2(-low[0], -low[1]))  # so -w points to the lower side (battlemap_town.footprint's turns)
            inside = (q[0] - n[0] * 3.0, q[1] - n[1] * 3.0)
            out.append({'key': key, 'at': [round(at[0], 2), round(at[1], 2)], 'turn': round(turn % 360.0, 2), 'scale': round(sc, 3), 'height': b[4],
                        'inside': [round(inside[0], 2), round(inside[1], 2)], 'outside': [round(o[0], 2), round(o[1], 2)], 'step': round(step, 2),
                        'front': [round(front[0], 2), round(front[1], 2)], 'low': [round(low[0], 4), round(low[1], 4)]})
            laid.append((q, length))
    return out


def foot(face, ground):
    """How far (metres, along the way to the lower side) to move a cliff piece so its face stands at the foot of its
    step on the finished ground: where the bank has come down to within FOOT of the step's height above the lower
    ground. Its body then holds the whole bank and its face shows the whole step, as on CA's towns (laid at the
    platform's edge, a face looks out of the bank's top and most of it is buried). 0 for a piece laid before this
    was kept (no 'front' in its face) or where the bank isn't found within REACH metres."""
    if 'front' not in face:
        return 0.0
    a, b = ground(*face['inside']), ground(*face['outside']); hi, lo = max(a, b), min(a, b)
    if hi - lo < STEP_LEAST:
        return 0.0
    (fx, fz), (lx, lz) = face['front'], face['low']; mark = lo + FOOT * (hi - lo)
    at = lambda t: ground(fx + lx * t, fz + lz * t)
    if at(0.0) > mark:                                   # the face is up the bank: out to its foot
        t = 0.5
        while t <= REACH:
            if at(t) <= mark:
                return t
            t += 0.5
        return 0.0
    t = 0.0                                              # the face stands out on the lower ground: back to the foot
    while t - 0.5 >= -REACH and at(t - 0.5) <= mark:
        t -= 0.5
    return t if t > -REACH else 0.0


def stand_face(face, ground, scale=1.0):
    """The height to stand a cliff piece at, on the finished ground (ground(x, z)), or None where the finished
    ground barely steps there (under STEP_LEAST metres: the step was read off the painting's coarser grid). Its top
    LIP metres above the higher of the ground on the platform's side and the ground on the other, unless its body
    would then not reach SINK metres below the lower: then it goes down that far and its top stands proud (as CA's
    short rocks often do)."""
    a, b = ground(*face['inside']), ground(*face['outside']); hi, lo = max(a, b), min(a, b)
    if hi - lo < STEP_LEAST:
        return None
    return min(hi + LIP - face['height'] * scale, lo - SINK)
