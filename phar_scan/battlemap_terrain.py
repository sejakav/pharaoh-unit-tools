"""Stage 1, terrain: the shape of the ground.

Starts from the campaign map's ground at the place, then a recipe adds what makes this kind of country: a plain,
rolling ground, ridge and valley, a plateau's edge, a pass. A recipe is a function that returns operations; chance
decides every position, size and direction in it, so no recipe gives the same ground twice. Rain erosion follows,
and last the ground is brought down to the surroundings' level at the map's edge, as on CA's maps.
"""
import math

import battlemap_signature as bsig

TILE = 256.0
# recipe -> (relief in metres from low to high, how likely on flat country, how likely on rugged country)
RELIEF = {'plain': (12, 22, 5, 0.5), 'rolling': (28, 45, 4, 2), 'plateau_edge': (40, 70, 1.5, 3), 'ridge_and_valley': (45, 80, 1, 4), 'pass': (60, 100, 0.5, 3)}


def ruggedness(place):
    """0 (a plain) to 1 (hill country), from the campaign map's relief across the place."""
    return min(1.0, place['relief'] / 320.0)


def pick(place, rng):
    """A recipe for a place: flat country mostly gets plains and rolling ground, rugged country ridges and passes."""
    r = ruggedness(place); names = list(RELIEF)
    return rng.choices(names, [RELIEF[n][2] * (1 - r) + RELIEF[n][3] * r for n in names])[0]


def wander(rng, start, heading, length, turn=22.0, step=260.0):
    """A path that wanders: [[x, z]] from a start, heading in degrees (0 east, 90 down the page)."""
    x, z = start; a = heading; pts = [[round(x), round(z)]]
    for _ in range(max(1, int(length / step))):
        a += rng.uniform(-turn, turn); x += step * math.cos(math.radians(a)); z += step * math.sin(math.radians(a))
        pts.append([round(x), round(z)])
    return pts


def across(rng, W, H, heading=None, offset=0.0, reach=1.15, turn=14.0):
    """A wandering path right across the map: through a point near the middle (moved 'offset' metres sideways), from
    beyond one edge to beyond the other."""
    a = rng.uniform(0, 180) if heading is None else heading; r = math.radians(a)
    cx = W / 2 + rng.uniform(-0.12, 0.12) * W - offset * math.sin(r); cz = H / 2 + rng.uniform(-0.12, 0.12) * H + offset * math.cos(r)
    half = reach * 0.5 * (abs(W * math.cos(r)) + abs(H * math.sin(r)))
    return wander(rng, (cx - half * math.cos(r), cz - half * math.sin(r)), a, 2 * half, turn), a


def _spot(rng, W, H, keep=0.18):
    return [round(rng.uniform(keep, 1 - keep) * W), round(rng.uniform(keep, 1 - keep) * H)]


def r_plain(rng, W, H, rug):
    ops = [{'op': 'noise', 'amp': round(rng.uniform(3, 5), 1), 'scale': round(rng.uniform(600, 900)), 'octaves': 5, 'note': 'a plain: barely rolling'}]
    if rng.random() < 0.5:
        ops.append({'op': 'hill', 'at': _spot(rng, W, H), 'radius': round(rng.uniform(280, 450)), 'height': -round(rng.uniform(4, 8)), 'note': 'a hollow'})
    if rng.random() < 0.6:
        p, _ = across(rng, W, H, turn=20.0); ops.append({'op': 'gully', 'path': p, 'depth': round(rng.uniform(3, 5), 1), 'width': round(rng.uniform(40, 70)), 'note': 'a dry stream bed'})
    if rng.random() < 0.35:
        ops.append({'op': 'hill', 'at': _spot(rng, W, H), 'radius': round(rng.uniform(300, 450)), 'height': round(rng.uniform(6, 10)), 'note': 'a low rise'})
    return ops


def r_rolling(rng, W, H, rug):
    ops = [{'op': 'noise', 'amp': round(rng.uniform(7, 11), 1), 'scale': round(rng.uniform(550, 850)), 'octaves': 5, 'note': 'rolling ground'},
           {'op': 'noise', 'amp': round(rng.uniform(2, 3.5), 1), 'scale': round(rng.uniform(130, 190)), 'octaves': 3, 'ridged': True, 'note': 'small rises'}]
    for _ in range(rng.choice((1, 2, 2, 3))):
        ops.append({'op': 'hill', 'at': _spot(rng, W, H), 'radius': round(rng.uniform(200, 380)), 'height': round(rng.uniform(14, 26)), 'note': 'a hill'})
    if rng.random() < 0.5:
        p, _ = across(rng, W, H, turn=22.0); ops.append({'op': 'gully', 'path': p, 'depth': round(rng.uniform(4, 7), 1), 'width': round(rng.uniform(45, 80)), 'note': 'a dry stream bed'})
    return ops


def r_ridge_and_valley(rng, W, H, rug):
    ops = [{'op': 'noise', 'amp': round(rng.uniform(5, 8), 1), 'scale': round(rng.uniform(500, 750)), 'octaves': 5, 'note': 'broken ground'}]
    side = rng.choice((-1, 1)) * rng.uniform(350, 650)
    p, a = across(rng, W, H, offset=side)
    ops.append({'op': 'ridge', 'path': p, 'height': round(rng.uniform(30, 55)), 'width': round(rng.uniform(400, 600)), 'note': 'the main ridge'})
    if rng.random() < 0.65:                                  # a second ridge the other side of the valley
        q, _ = across(rng, W, H, heading=a + rng.uniform(-12, 12), offset=-side * rng.uniform(1.0, 1.5))
        ops.append({'op': 'ridge', 'path': q, 'height': round(rng.uniform(22, 45)), 'width': round(rng.uniform(350, 550)), 'note': 'the far ridge'})
    v, _ = across(rng, W, H, heading=a + rng.uniform(-8, 8), offset=0.0, turn=18.0)
    ops.append({'op': 'gully', 'path': v, 'depth': round(rng.uniform(4, 8), 1), 'width': round(rng.uniform(60, 110)), 'note': "the valley's stream bed"})
    return ops


def r_plateau_edge(rng, W, H, rug):
    p, a = across(rng, W, H, turn=12.0)
    ops = [{'op': 'noise', 'amp': round(rng.uniform(4, 7), 1), 'scale': round(rng.uniform(550, 800)), 'octaves': 5, 'note': 'uneven ground'},
           {'op': 'scarp', 'path': p, 'height': round(rng.uniform(28, 50)), 'width': round(rng.uniform(80, 140)), 'back': round(rng.uniform(900, 1500)),
            'side': rng.choice(('left', 'right')), 'wander': round(rng.uniform(70, 130)), 'note': "the plateau's edge"}]
    for _ in range(rng.choice((1, 2, 2))):                    # ways up: stream beds cutting the edge
        g, _ = across(rng, W, H, heading=a + 90 + rng.uniform(-25, 25), reach=0.6, turn=20.0)
        ops.append({'op': 'gully', 'path': g, 'depth': round(rng.uniform(6, 11), 1), 'width': round(rng.uniform(70, 120)), 'note': 'a way up through the edge'})
    if rng.random() < 0.5:
        ops.append({'op': 'hill', 'at': _spot(rng, W, H), 'radius': round(rng.uniform(200, 320)), 'height': round(rng.uniform(10, 18)), 'note': 'an outlying hill'})
    return ops


def r_pass(rng, W, H, rug):
    a = rng.uniform(0, 180); gap = rng.uniform(380, 620); ops = [{'op': 'noise', 'amp': round(rng.uniform(5, 8), 1), 'scale': round(rng.uniform(450, 700)), 'octaves': 5, 'note': 'broken ground'}]
    for sgn in (-1, 1):                                       # high ground either side of a corridor
        off = sgn * (gap / 2 + rng.uniform(260, 380))
        p, _ = across(rng, W, H, heading=a + rng.uniform(-10, 10), offset=off, reach=rng.uniform(0.75, 1.1))
        ops.append({'op': 'ridge', 'path': p, 'height': round(rng.uniform(40, 70)), 'width': round(rng.uniform(520, 760)), 'rough': 0.5, 'note': "one side of the pass"})
    if rng.random() < 0.6:
        v, _ = across(rng, W, H, heading=a + rng.uniform(-6, 6), turn=16.0)
        ops.append({'op': 'gully', 'path': v, 'depth': round(rng.uniform(3, 6), 1), 'width': round(rng.uniform(50, 90)), 'note': 'the track bed through the pass'})
    return ops


RECIPES = {'plain': r_plain, 'rolling': r_rolling, 'ridge_and_valley': r_ridge_and_valley, 'plateau_edge': r_plateau_edge, 'pass': r_pass}


def design(model, plan, catalogue, rng):
    name = plan.get('recipe') or 'rolling'
    if name not in RECIPES:
        raise ValueError(f"no terrain recipe called '{name}' (recipes: {', '.join(RECIPES)})")
    place = plan.get('_place') or {'relief': 60.0}; rug = ruggedness(place); lo, hi = RELIEF[name][:2]
    want = plan.get('relief') or rng.uniform(lo, hi)
    ops = []
    if plan.get('_ground'):                                   # the campaign map's own ground here gives the broad shape, at a third of the relief
        ops.append({'op': 'base', 'grid': plan['_ground'], 'step': TILE, 'scale': round(0.33 * want / max(place['relief'], 1.0), 3), 'note': "the campaign map's ground at this place"})
    feats = RECIPES[name](rng, model.W, model.H, rug)
    k = want / ((lo + hi) / 2.0)                              # a brief's own relief stretches the recipe's features with it
    for o in feats:
        for key in ('amp', 'height', 'depth'):
            if key in o and plan.get('relief'):
                o[key] = round(o[key] * k, 1)
    ops += feats
    sig = plan.get('signature')
    if sig and sig != 'none':
        ops += bsig.terrain(sig, rng, model.W, model.H)
    ops += [{'op': 'erode', 'drops': int(14000 + 16000 * rug), 'strength': round(1.0 + 0.8 * rug, 2), 'note': 'rain'}, {'op': 'smooth', 'passes': 1},
            {'op': 'edge', 'level': max(0.6, catalogue.climate(model.climate).get('edge_level', 1.0)), **(plan.get('edge') or {}), 'note': "down to the surroundings' level at the map's edge"}]
    return ops
