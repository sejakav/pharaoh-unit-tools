"""Stage 3, sites: where each battle is fought, chosen on the ground the terrain stage made.

A field battle follows CA's own: a 1024 m playable square on the 256 m tile grid, two deployment zones facing each
other with a default deployment line behind each front. At angle 0 the layout is CA's Memphis field battle to the
metre; at other angles it turns, shrinking where it must to stay inside the square. The stage posts claims: each
zone must be gentle ground and clear of trees, and a battle's square can't be shared with another's.
"""
import math

import battlemap_paint as bp

PLAYABLE = 1024.0
ZONE_LONG, ZONE_DEEP, ZONE_GAP = 832.0, 288.0, 256.0
LINE_LONG, LINE_IN = 520.0, 12.0
MARGIN = 64.0
ZONE_SLOPE = 7.0


def rounded(cx, cz, long, deep, t, n, r=None):
    """A rectangle with rounded corners (24 points, like CA's zones): 'long' along the unit vector t, 'deep' along n."""
    r = min(deep, long) * 0.22 if r is None else r; pts = []
    for sx, sy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        ox, oy = sx * (long / 2 - r), sy * (deep / 2 - r)
        for k in range(6):
            a = math.radians(a0 + k * 18); u = ox + r * math.cos(a); v = oy + r * math.sin(a)
            pts.append((cx + u * t[0] + v * n[0], cz + u * t[1] + v * n[1]))
    return pts[::-1]            # the same way round as CA's zones


def field_layout(cx, cz, angle):
    """The two sides' zones and deployment lines for a field battle centred at (cx, cz). angle: the direction, in
    degrees, from side 0's zone towards side 1's (0 = east, 90 = down the page)."""
    a = math.radians(angle); n = (math.cos(a), math.sin(a)); t = (-n[1], n[0])
    whole = ZONE_GAP + 2 * ZONE_DEEP
    s = min(1.0, (PLAYABLE - 2 * MARGIN) / (whole * abs(n[0]) + ZONE_LONG * abs(t[0])), (PLAYABLE - 2 * MARGIN) / (whole * abs(n[1]) + ZONE_LONG * abs(t[1])))
    sides = []
    for alliance, sg in ((0, -1.0), (1, 1.0)):
        d = sg * (ZONE_GAP / 2 + ZONE_DEEP / 2) * s; zx, zz = cx + n[0] * d, cz + n[1] * d
        f = sg * (ZONE_GAP / 2 * s + LINE_IN); half = LINE_LONG * s / 2 * sg
        line = [(cx + n[0] * f - t[0] * half, cz + n[1] * f - t[1] * half), (cx + n[0] * f + t[0] * half, cz + n[1] * f + t[1] * half)]
        sides.append({'alliance': alliance, 'zone': rounded(zx, zz, ZONE_LONG * s, ZONE_DEEP * s, t, n), 'line': line, 'box': (zx, zz, ZONE_LONG * s, ZONE_DEEP * s)})
    return sides, s, n, t


def _samples(p, cx, cz, long, deep, t, n, nu=9, nv=4):
    sl = p.slope(); hs = []; ss = []
    for i in range(nu):
        u = (i / (nu - 1) - 0.5) * long * 0.94
        for j in range(nv):
            v = (j / (nv - 1) - 0.5) * deep * 0.9
            k = int(round((cz + u * t[1] + v * n[1] + bp.BORDER) / p.cell)) * p.w + int(round((cx + u * t[0] + v * n[0] + bp.BORDER) / p.cell))
            hs.append(p.layers['height'][k]); ss.append(sl[k])
    return hs, ss


def square(cx, cz, size=PLAYABLE):
    h = size / 2; return [[cx - h, cz - h], [cx + h, cz - h], [cx + h, cz + h], [cx - h, cz + h]]


def place_field(model, rng, centre=None, angle=None):
    """Chooses where and which way a field battle is fought: gentle ground for both sides to form up on, at about
    the same height, with the most interesting ground between and around them, on ground no other battle has claimed."""
    p = model.fields; best = None
    centres = [tuple(centre)] if centre else [(x * bp.TILE, z * bp.TILE) for x in range(3, p.cols - 2) for z in range(3, p.rows - 2)]
    angles = [angle] if angle is not None else list(range(0, 360, 15))
    sl = p.slope(); hgt = p.layers['height']; taken = model.claimed_cells()
    for cx, cz in centres:
        if not centre and taken and (set(model.cells(square(cx, cz))) & taken):
            continue
        area_h = []; steep = 0; cnt = 0
        for j in range(17):
            for i in range(17):
                k = int(round((cz - 512 + j * 64 + bp.BORDER) / p.cell)) * p.w + int(round((cx - 512 + i * 64 + bp.BORDER) / p.cell))
                area_h.append(hgt[k]); cnt += 1; steep += sl[k] > 20.0
        mean = sum(area_h) / cnt; spread = math.sqrt(sum((v - mean) ** 2 for v in area_h) / cnt)
        for ang in angles:
            sides, s, n, t = field_layout(cx, cz, ang); zh = []
            score = min(12.0, spread) + 0.35 * min(40.0, max(area_h) - min(area_h)) - 30.0 * steep / cnt
            for sd in sides:
                hs, ss = _samples(p, *sd['box'], t, n); ss.sort()
                score -= 1.6 * sum(ss) / len(ss) + 0.6 * max(0.0, ss[int(0.9 * (len(ss) - 1))] - 8.0)
                zh.append(sum(hs) / len(hs))
            score -= 0.25 * abs(zh[0] - zh[1]) + rng.random() * 0.6
            if best is None or score > best[0]:
                best = (score, cx, cz, ang, sides, zh)
    if best is None:
        raise ValueError('no room left on this map for another field battle')
    score, cx, cz, ang, sides, zh = best
    r = lambda pts: [[round(x, 1), round(z, 1)] for x, z in pts]
    out = {'kind': 'field', 'centre': [cx, cz], 'size': PLAYABLE, 'angle': ang, 'sides': [{'alliance': s['alliance'], 'zone': r(s['zone']), 'line': r(s['line'])} for s in sides], 'hills': []}
    top = None                                               # a hill worth holding: well above where the armies form up
    for j in range(-12, 13):
        for i in range(-12, 13):
            v = p.at('height', cx + i * 32, cz + j * 32)
            if top is None or v > top[0]:
                top = (v, cx + i * 32, cz + j * 32)
    if top[0] - max(zh) >= 12.0:
        ring = [(top[1] + 60 * math.cos(math.radians(a)), top[2] + 60 * math.sin(math.radians(a))) for a in range(0, 360, 45)]
        if all(abs(x - cx) < 500 and abs(z - cz) < 500 for x, z in ring):
            out['hills'] = [r(ring)]
    return out


TOWN_SITE = 340.0       # the radius of ground a town's site claims (CA's unfortified towns reach 250 to 335 m from their middle)
TOWN_SLOPE = 6.0
HILL_SLOPE = 12.0       # a hill town's site may be this steep (CA's high Hittite towns rise up to 45 m across)
HILL_HEIGHT = (24.0, 42.0)   # metres of the hill raised under a hill town...
HILL_RADIUS = (360.0, 460.0) # ...and its radius
HILL_OFF = 160.0        # the hilltop stands up to this far from the town's middle (a town on a hillside, not only on top)


def place_town(model, rng, centre=None):
    """Where a town stands: the gentlest ground far enough from the map's edge for the battle's square round it."""
    p = model.fields; sl = p.slope(); taken = model.claimed_cells(); best = None; half = 768.0
    centres = [tuple(centre)] if centre else [(x * bp.TILE, z * bp.TILE) for x in range(3, p.cols - 2) for z in range(3, p.rows - 2)]
    for cx, cz in centres:
        need = half if centre else half + bp.TILE              # chosen freely, the square keeps a cell clear of the map's edge, where the ground runs down to the surroundings
        if not (need <= cx <= p.W - need and need <= cz <= p.H - need):
            if centre:
                raise ValueError(f"a town at {cx:.0f}, {cz:.0f} leaves no room for its battle's square (1536 m) on this map")
            continue
        ks = [int(round((cz + dz + bp.BORDER) / p.cell)) * p.w + int(round((cx + dx + bp.BORDER) / p.cell)) for dx in range(-320, 321, 40) for dz in range(-320, 321, 40) if dx * dx + dz * dz <= 330 * 330]
        if not centre and taken and (set(ks) & taken):
            continue
        ss = sorted(sl[k] for k in ks); score = -(sum(ss) / len(ss)) - 0.5 * ss[int(0.9 * (len(ss) - 1))] + rng.random() * 0.8
        if best is None or score > best[0]:
            best = (score, cx, cz)
    if best is None:
        raise ValueError('no room on this map for a town (it needs 1024 m to every edge: a map of at least 8 by 8 cells)')
    return [best[1], best[2]]


def design(model, plan, catalogue, rng):
    """Battles are placed one at a time on a copy, because each must see the ground the ones before it claimed.
    Towns go first (they need the gentlest ground); the battles keep the catchment names the brief's order gives them."""
    ops = []; trial = model.copy()
    wants = list(enumerate(plan.get('battles') or [{'kind': 'field'}], 1))
    for i, want in sorted(wants, key=lambda w: w[1].get('kind', 'field') != 'unfortified'):
        kind = want.get('kind', 'field'); cat = want.get('catchment', f'catchment_{i:02d}')
        if kind == 'unfortified':
            c = place_town(trial, rng, want.get('centre')); hill = want.get('site') == 'hill'
            ring = [[round(c[0] + TOWN_SITE * math.cos(math.radians(a)), 1), round(c[1] + TOWN_SITE * math.sin(math.radians(a)), 1)] for a in range(0, 360, 15)]
            mine = []
            if hill:                                         # a town on a hill: the hill is raised under it (its top a little off the middle)
                a = rng.uniform(0, 2 * math.pi); d = rng.uniform(0, HILL_OFF)
                mine.append({'op': 'hill', 'at': [round(c[0] + d * math.cos(a), 1), round(c[1] + d * math.sin(a), 1)], 'radius': round(rng.uniform(*HILL_RADIUS)),
                             'height': round(rng.uniform(*HILL_HEIGHT), 1), 'rough': 0.2, 'bend': 0.2, 'note': 'the hill the town stands on'})
            mine += [{'op': 'area', 'kind': 'site', 'polygon': ring, 'use': 'unfortified', 'centre': c, 'catchment': cat, 'id': f'{cat}/site', **({'hill': True} if hill else {})},
                     {'op': 'claim', 'owner': f'battle:{cat}:town', 'polygon': ring, 'needs': {'max_slope': HILL_SLOPE if hill else TOWN_SLOPE}, 'id': f'{cat}/town'}]
        elif kind == 'field':
            b = place_field(trial, rng, want.get('centre'), want.get('angle'))
            mine = [{'op': 'battle', 'catchment': cat, **b},
                    {'op': 'claim', 'owner': f'battle:{cat}', 'polygon': square(*b['centre']), 'needs': {}, 'id': f'{cat}/playable'}]
            for s in b['sides']:
                mine.append({'op': 'claim', 'owner': f'battle:{cat}:side{s["alliance"]}', 'polygon': s['zone'], 'needs': {'max_slope': ZONE_SLOPE, 'clear': ['trees', 'stones']}, 'id': f'{cat}/zone{s["alliance"]}'})
        else:
            raise ValueError(f"battle {i}: field battles and unfortified towns are made so far (got '{kind}')")
        for o in mine:
            trial.apply(o, 'sites')
        ops += mine
    return ops
