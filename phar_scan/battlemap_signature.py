"""What makes one map its own: a signature, one marked feature a player remembers the map by.

A recipe gives the kind of country; many maps share a recipe. The signature is the one thing on top: a hill
standing alone, a ravine, a great wood, a marsh. The plan names it (the batch planner gives neighbouring places
different ones); the stages ask this module what it means for them: operations for the terrain stage, changed
shares for the ground and cover stages. A brief can say "signature": "none".
"""
import math

# name -> (in words, recipes it suits (None: all), what the climate must have (a material or plant kind), how likely)
SIGNATURES = {
    'lone_hill': ('a hill standing alone', ('plain', 'rolling', 'plateau_edge'), None, 3),
    'tell': ('a flat-topped mound', ('plain', 'rolling'), None, 2),
    'ravine': ('a ravine across the map', ('plain', 'rolling', 'plateau_edge'), None, 2),
    'basin': ('a wide hollow where water gathers', ('plain', 'rolling', 'ridge_and_valley'), None, 2),
    'crags': ('a cluster of rocky knolls', None, None, 2),
    'terraces': ('ground rising in steps', ('rolling', 'ridge_and_valley', 'plateau_edge'), None, 2),
    'spur': ('a spur running in from the edge', ('plain', 'rolling'), None, 2),
    'saddle': ('two hills and the saddle between', ('plain', 'rolling'), None, 2),
    'great_wood': ('one great wood', None, 'floor', 2),
    'bare': ('bare, stony country', None, 'stones', 1.5),
    'marsh': ('a marsh', ('plain', 'rolling', 'ridge_and_valley', 'pass'), 'mud', 2),
    'dunes': ('a field of dunes', ('plain', 'rolling'), 'soft_sand', 3),
}


def suits(name, recipe, has):
    words, recipes, need, weight = SIGNATURES[name]
    return (recipes is None or recipe in recipes) and (need is None or need in has)


def has_of(catalogue, climate):
    """What a climate offers a signature: its materials (those with a share CA painted, for sand) and its plant kinds."""
    mats = catalogue.materials(climate); out = {k for k, v in mats.items() if k != 'soft_sand' or v.get('ca_share')}
    return out | set(catalogue.climate(climate).get('plants', {}))


def choose(rng, recipe, has, nearby=()):
    """A signature for a map: one that suits its recipe and climate, steered away from those its neighbours have."""
    names = [n for n in SIGNATURES if suits(n, recipe, has)]
    weights = [SIGNATURES[n][3] * 0.2 ** sum(1 for x in nearby if x == n) for n in names]
    return rng.choices(names, weights)[0]


def _mid(rng, W, H, keep=0.28):
    return [round(rng.uniform(keep, 1 - keep) * W), round(rng.uniform(keep, 1 - keep) * H)]


def terrain(name, rng, W, H):
    """The terrain stage's operations for a signature (none for one that only changes the ground or what grows)."""
    if name == 'lone_hill':
        return [{'op': 'hill', 'at': _mid(rng, W, H), 'radius': round(rng.uniform(320, 460)), 'height': round(rng.uniform(28, 45)), 'rough': 0.5, 'note': 'signature: a hill standing alone'}]
    if name == 'tell':
        at = _mid(rng, W, H); r = round(rng.uniform(190, 270)); h = round(rng.uniform(14, 22))
        return [{'op': 'hill', 'at': at, 'radius': r, 'height': h, 'rough': 0.15, 'bend': 0.1, 'note': 'signature: a mound'},
                {'op': 'level', 'at': at, 'radius': round(0.6 * r), 'feather': round(0.3 * r), 'strength': 0.9, 'note': 'its flat top'}]
    if name == 'ravine':
        import battlemap_terrain as bter
        p, _ = bter.across(rng, W, H, turn=24.0)
        return [{'op': 'gully', 'path': p, 'depth': round(rng.uniform(12, 20), 1), 'width': round(rng.uniform(90, 150)), 'wander': 150.0, 'note': 'signature: a ravine'}]
    if name == 'basin':
        return [{'op': 'hill', 'at': _mid(rng, W, H, 0.3), 'radius': round(rng.uniform(600, 900)), 'height': -round(rng.uniform(14, 22)), 'rough': 0.3, 'note': 'signature: a wide hollow'}]
    if name == 'crags':
        cx, cz = _mid(rng, W, H, 0.22); ops = []
        for _ in range(rng.randint(5, 8)):
            a = rng.uniform(0, 2 * math.pi); d = rng.uniform(0, 480)
            ops.append({'op': 'hill', 'at': [round(cx + d * math.cos(a)), round(cz + d * math.sin(a))], 'radius': round(rng.uniform(60, 120)), 'height': round(rng.uniform(14, 26)), 'rough': 0.7,
                        'note': 'signature: a rocky knoll'})
        return ops
    if name == 'terraces':
        import battlemap_terrain as bter
        a = rng.uniform(0, 180); side = rng.choice(('left', 'right')); gap = rng.uniform(170, 260); n = rng.randint(3, 5); ops = []
        for i in range(n):
            p, _ = bter.across(rng, W, H, heading=a + rng.uniform(-5, 5), offset=(i - (n - 1) / 2) * gap, turn=9.0)
            ops.append({'op': 'scarp', 'path': p, 'height': round(rng.uniform(5, 8), 1), 'width': round(rng.uniform(28, 45)), 'back': round(gap * 4), 'side': side, 'wander': 40.0, 'rough': 0.3,
                        'note': 'signature: a step in the ground'})
        return ops
    if name == 'spur':
        import battlemap_terrain as bter
        a = rng.uniform(0, 360); r = math.radians(a); reach = 0.5 * (abs(W * math.cos(r)) + abs(H * math.sin(r)))
        start = (W / 2 - (reach + 300) * math.cos(r), H / 2 - (reach + 300) * math.sin(r))
        p = bter.wander(rng, start, a, reach + 300 + rng.uniform(-250, 150), turn=14.0)
        return [{'op': 'ridge', 'path': p, 'height': round(rng.uniform(24, 38)), 'width': round(rng.uniform(300, 420)), 'rough': 0.45, 'note': 'signature: a spur running in from the edge'}]
    if name == 'saddle':
        cx, cz = _mid(rng, W, H, 0.33); a = rng.uniform(0, math.pi); d = rng.uniform(280, 380)
        p1 = [round(cx - d * math.cos(a)), round(cz - d * math.sin(a))]; p2 = [round(cx + d * math.cos(a)), round(cz + d * math.sin(a))]; h = rng.uniform(24, 36)
        return [{'op': 'ridge', 'path': [p1, p2], 'height': round(0.45 * h), 'width': round(rng.uniform(240, 320)), 'rough': 0.2, 'bend': 0.1, 'note': 'signature: the saddle'},
                {'op': 'hill', 'at': p1, 'radius': round(rng.uniform(230, 300)), 'height': round(h), 'note': 'signature: one of two hills'},
                {'op': 'hill', 'at': p2, 'radius': round(rng.uniform(230, 300)), 'height': round(h * rng.uniform(0.7, 1.0)), 'note': 'signature: the other hill'}]
    if name == 'dunes':
        return [{'op': 'noise', 'amp': round(rng.uniform(4.5, 7.5), 1), 'scale': round(rng.uniform(260, 360)), 'octaves': 2, 'ridged': True, 'note': 'signature: dunes'}]
    return []


def tune(name, stage, rng):
    """Shares a signature sets for the ground or cover stage ({} when it leaves them alone). The brief's own win."""
    if stage == 'ground':
        if name == 'marsh':
            return {'wet': round(rng.uniform(0.07, 0.09), 3), 'mud': round(rng.uniform(0.018, 0.025), 4)}
        if name == 'basin':
            return {'wet': round(rng.uniform(0.05, 0.07), 3), 'mud': round(rng.uniform(0.012, 0.018), 4)}
        if name == 'dunes':
            return {'soft_sand': round(rng.uniform(0.14, 0.2), 3)}
    if stage == 'cover':
        if name == 'great_wood':
            return {'forest': round(rng.uniform(0.058, 0.068), 3), 'forest_patch': round(rng.uniform(260, 380)), 'forest_at': 'chance'}
        if name == 'bare':
            return {'forest': 0.004, 'scrub': 0.04, 'stones': round(rng.uniform(0.16, 0.22), 2), 'lone_trees': 0.004}
        if name == 'crags':
            return {'stones': round(rng.uniform(0.12, 0.16), 2)}
    return {}
