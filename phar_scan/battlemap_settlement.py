"""Stage 5, settlement: towns.

An unfortified town so far: the sites stage chose where it stands and claimed the ground, the conform stage eased
it; this stage lays the town out (battlemap_town), builds it from the map's culture's own houses and victory point
pieces (the catalogue names them and knows their footprints), paints its streets, and records the battle with all
its logic. Walls, gates and towers are not made yet.

Where the pattern library has clusters of the map's culture (CA's own blocks: houses packed with their fences,
props and plants, see battlemap_patterns), the town is built of those (battlemap_fit): each becomes a 'lot' area
carrying CA's ground under it, which the map's writer presses in, and CA's ground textures, which it paints in; its
pieces and plants keep their places and heights as CA had them. On sloping ground the blocks become level
platforms, and the steps between them and their streets are faced with CA's cliff pieces (battlemap_terrace); a
brief can put the town on a hill ("site": "hill" in its battle). Lanes cut the ground between the plan's roads into
blocks of CA's size first, and the clusters line roads and lanes from the middle of the town outward; the lanes
with nothing beside them are dropped. Each road and lane gets strips of CA's own street ground
(the dirt and scree along its streets), laid end to end along it, which the writer paints in. CA's yards (fields, pens, haystacks: clusters
without a house) fill the ground left between the house clusters. Without the library, single houses go along the
streets as before.

The ground under the squares and every house is levelled here. The squares are claimed bare (the ground stage lays a
texture there that grows no grass); the ground under a house only kept clear of plants, so grass comes up to its walls
as on CA's own town (grass under a house is hidden by it). Each building records its box and base (the height above its origin where it meets the
ground: see battlemap_catalogue.prefab_base), so the map's writer can stand it on the finished ground.
"""
import math

import battlemap_catalogue as bcat
import battlemap_fit as bfit
import battlemap_loose as bloose
import battlemap_patterns as bpat
import battlemap_terrace as bterr
import battlemap_town as btown

MIN_HOUSES = 4          # a culture needs this many kinds of measured whole house, or its town would be one house repeated
SQUARE_FEATHER = 20.0   # metres over which a levelled square blends into the ground around it
HOUSE_FEATHER = 10.0
LEVEL_PAST = 8.0        # the level ground reaches one grid step past a house or square: the map's images are drawn
                        # smoothly from the 8 m grid, so a step less would leave the edges of the footprint tilted
BARE_MARGIN = 3.0       # bare ground reaches this far past a square, so grass at the blend's soft edge stays off it
HOUSE_CLEAR = 1.0       # plants are kept this far off a house's footprint, so none grows through its walls
TREE_TURNS = 12         # turns tried for each of CA's trees borrowed with a cluster (CA's compiled maps keep no tree's turn)
TREE_DROP = 0.3         # share of a tree's crown (its model's shape) that may pass through solid pieces before it is left out
TREE_DROP_BOX = 0.2     # the same for a tree known only by its box, and only through other clusters' walls or the generator's own pieces
PREFAB_HIGH = 6.0       # metres a walled prefab (its box has no height) is taken to reach
CROWN_LOW = 1.5         # metres: a crown narrower than this beyond its trunk isn't turned (it can't lean into a wall)
SOLID_HIGH = 2.0        # metres: a piece that isn't a house or wall (a sunshade, a haystack, scaffolding, a shed) counts as
SOLID_WIDE = 1.2        # solid to a crown when this tall and at least this wide both ways (a fence or a ladder doesn't)
WALLED = ('house', 'wall', 'gate', 'tower', 'palace', 'temple', 'monument')


def design(model, plan, catalogue, rng):
    ops = []
    for aid, a in model.areas.items():
        if a['kind'] != 'site' or a.get('use') != 'unfortified':
            continue
        if model.culture is None:
            raise ValueError("a town needs a culture (each culture builds with its own pieces): set \"culture\" in the brief")
        houses = catalogue.houses(model.culture); boxes = {k: b for k, b, _ in houses}
        if len(houses) < MIN_HOUSES:
            raise ValueError(f"the {model.culture} culture has only {len(houses)} measured kinds of whole house; a town needs {MIN_HOUSES}")
        vps = catalogue.victory_points(model.culture)
        if not vps['fountain'] or not vps['second']:
            raise ValueError(f"the {model.culture} culture has no measured victory point pieces")
        f = model.fields; sl = f.slope()
        def slope_at(x, z):
            i = min(f.w - 1, max(0, int(round((x + 256.0) / f.cell)))); j = min(f.h - 1, max(0, int(round((z + 256.0) / f.cell))))
            return sl[j * f.w + i]
        cx, cz = a['centre']; town = None
        pinned = next((w.get('angle') for i, w in enumerate(plan.get('battles') or (), 1) if w.get('catchment', f'catchment_{i:02d}') == a['catchment']), None)      # a brief can fix the town's slant
        for _ in range(12):                                  # chance can give a town that breaks a rule: try again
            at = (cx + rng.uniform(-40, 40), cz + rng.uniform(-40, 40))
            town = btown.plan(rng, at, houses, slope_at, angle=pinned, limit=(cx, cz, btown.SQUARE / 2))
            if town:
                break
        if not town:
            raise ValueError(f"no town could be laid out at {cx:.0f}, {cz:.0f} (the ground there is too steep or broken)")
        cat = a['catchment']; mats = catalogue.roads(model.culture); pool = _street_pool(model.culture)
        clusters, yards = _library(model.culture); placed = []; roads = list(town['roads'])
        terr_ops = []
        if clusters:                                         # lanes cut the ground between the roads into blocks; the clusters line roads and lanes
            limit = (cx, cz, btown.SQUARE / 2); f = model.fields; g = bfit.Grid(*limit); hat = lambda x, z: f.at('height', x, z)
            cut, blocks = bfit.lanes(rng, town, limit)
            steps = bterr.bands(g, blocks, hat)                # a block on a steep slope steps down it in bands,
            levels = bterr.platforms(g, steps, hat)           # and each becomes a level platform (a terrace)
            placed = bfit.fit(rng, dict(town, roads=roads + cut), clusters, limit, bterr.ground_with(g, steps, levels, hat), yards, blocks)
            roads += bfit.trim_lanes(cut, placed)
            taken = set()
            every_ = clusters + yards
            for pl in placed:
                taken.update(bfit.mask_cells(g, every_[pl['cluster']], pl['at'], pl['turn']))
            steps, levels = bterr.under_houses(g, steps, levels, taken, hat)        # terraces only under the houses
            for b, (blk, lv) in enumerate(zip(steps, levels)):
                if lv is not None:
                    terr_ops.append({'op': 'area', 'kind': 'terrace', 'id': f'{cat}/terrace{b + 1:03d}', 'polygon': [list(q) for q in btown.hull([g.xy(k) for k in blk['cells']])],
                                     'level': lv, 'grid': [g.x0, g.z0, bfit.STEP, g.n], 'runs': bterr.runs(blk['cells'], g.n)})
            fb = catalogue.data['footprints']['buildings']
            for n, fc in enumerate(bterr.faces(rng, g, steps, levels, hat, _cliff_pool(model.culture), {k: v for k, v in fb.items() if 'cliff' in k})):
                terr_ops.append({'op': 'object', 'kind': 'building', 'key': fc['key'], 'at': fc['at'], 'turn': fc['turn'], 'scale': fc['scale'], 'borrowed': True,
                                 'face': {k: fc[k] for k in ('inside', 'outside', 'height', 'step', 'front', 'low')}, 'lot': f'{cat}/terraces'})
        ops += terr_ops
        for r in roads:
            op = {'op': 'path', 'kind': 'road', 'points': r['points'], 'width': r['width'], 'material': mats[r['kind']]}
            if pool:
                op['ground_strips'] = _strips_along(r['points'], pool, rng)
            ops.append(op)
        for s in town['streets']:
            ops.append({'op': 'path', 'kind': 'street', 'points': s['line'], 'width': 2 * s['half']})
        for n in town['nodes']:                              # the squares first: level, and bare
            if n.get('square'):
                w, h = n['size']; poly = [list(q) for q in btown.footprint([-w / 2, -h / 2, w / 2, h / 2], n['at'], n['turn'])]
                ops.append({'op': 'level', 'area': [list(q) for q in btown.grow(poly, LEVEL_PAST)], 'feather': SQUARE_FEATHER, 'note': f'levelled for square {n["id"]}'})
                ops.append({'op': 'claim', 'owner': f'battle:{cat}:square', 'polygon': [list(q) for q in btown.grow(poly, BARE_MARGIN)], 'needs': {'bare': True, 'clear': ['trees', 'scrub', 'stones']}})
        if clusters:
            every = clusters + yards
            for n, pl in enumerate(placed):
                ops += _lot_ops(every[pl['cluster']], pl, f'{cat}/lot{n + 1:03d}', cat, rng)
            pool_g, rate_g = _grove_pool(model.culture)              # CA's loose plants in and round the town (before the trees are turned:
            if pool_g:                                                # those reaching through a cluster's walls are turned or left out)
                fb, fp = catalogue.data['footprints']['buildings'], catalogue.data['footprints']['prefabs']
                homes = [tuple(o['at']) for o in ops if o.get('op') == 'object' and o.get('borrowed') and not o.get('face') and o['kind'] in ('building', 'prefab') and _whole_house(o, fb, fp)]
                squares = [btown.footprint([-n['size'][0] / 2, -n['size'][1] / 2, n['size'][0] / 2, n['size'][1] / 2], n['at'], n['turn']) for n in town['nodes'] if n.get('square')]
                for n, (gr, at, turn) in enumerate(bloose.groves(rng, pool_g, rate_g * len(homes), g, taken, roads, squares, homes)):
                    for q, x, z in bloose.grove_plants(gr, at, turn):
                        ops.append({'op': 'object', 'kind': 'plant', 'key': q['key'], 'at': [round(x, 3), round(z, 3)], 'turn': round(rng.uniform(0, 360), 1), 'scale': q['scale'],
                                    'lot': f'{cat}/grove{n + 1:03d}', 'loose': True})
            turned, dropped = turn_trees(rng, ops, catalogue)
            knots, rate = _loose_pool(model.culture)                  # CA's loose carts, tables, sunshades and fences in the gaps
            if knots:
                fb, fp = catalogue.data['footprints']['buildings'], catalogue.data['footprints']['prefabs']
                houses = [tuple(o['at']) for o in ops if o.get('op') == 'object' and o.get('borrowed') and not o.get('face') and not o.get('loose') and o['kind'] in ('building', 'prefab') and _whole_house(o, fb, fp)]
                trunks = [tuple(o['at']) for o in ops if o.get('op') == 'object' and o['kind'] == 'plant' and o.get('lot')]
                squares = [btown.footprint([-n['size'][0] / 2, -n['size'][1] / 2, n['size'][0] / 2, n['size'][1] / 2], n['at'], n['turn']) for n in town['nodes'] if n.get('square')]
                laid = bloose.scatter(rng, knots, rate * len(houses), g, taken, roads, squares, houses, bterr.ground_with(g, steps, levels, hat), trunks)
                for n, (kn, at, turn) in enumerate(laid):
                    lot = f'{cat}/loose{n + 1:03d}'
                    for q, x, z, t in bpat.place(kn, at, turn):
                        ops.append({'op': 'object', 'kind': q['kind'], 'key': q['key'], 'at': [round(x, 3), round(z, 3)], 'turn': round(t, 3), 'scale': q['scale'],
                                    'above': q['above'], 'follows': q['follows'], 'borrowed': True, 'lot': lot, 'loose': True})
        else:
            for b in town['buildings']:
                box = boxes[b['key']]; base = catalogue.base(b['key'], b['kind'])
                ops.append({'op': 'object', 'kind': b['kind'], 'key': b['key'], 'at': b['at'], 'turn': b['turn'], 'box': box, 'base': base})
                ops += _house_ground(b['at'], b['turn'], box, cat)
        turns = {n['id']: n['turn'] for n in town['nodes']}; captures = []
        for cap in town['captures']:
            turn = turns[cap['node']]; c, s_ = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            fits = [v for v in vps[cap['name']] if max(v[1][2] - v[1][0], v[1][3] - v[1][1]) <= 78.0] or [min(vps[cap['name']], key=lambda v: max(v[1][2] - v[1][0], v[1][3] - v[1][1]))]
            key, box = rng.choice(fits); mx, mz = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2      # the piece's middle goes on the square's middle
            ops.append({'op': 'object', 'kind': 'prefab', 'key': key, 'at': [round(cap['at'][0] - (mx * c + mz * s_), 2), round(cap['at'][1] - (-mx * s_ + mz * c), 2)], 'turn': round(turn % 360, 2),
                        'box': list(box), 'base': catalogue.base(key, 'prefab')})
            kind, building = bcat.CAPTURES[cap['name']]
            captures.append({**cap, 'type': kind, 'building': building})
        ops.append({'op': 'claim', 'owner': f'battle:{cat}:built', 'polygon': town['perimeter'], 'needs': {'clear': ['trees', 'scrub', 'stones'], 'dry': True}, 'id': f'{cat}/built'})
        ops.append({'op': 'battle', 'catchment': cat, 'kind': 'unfortified', 'centre': [cx, cz], 'size': btown.SQUARE, 'angle': town['angle'],
                    'sides': [{'alliance': 0, 'role': 'attacker', 'regions': town['zones']['attacker']}, {'alliance': 1, 'role': 'defender', 'regions': town['zones']['defender']}],
                    'town': {'perimeter': town['perimeter'], 'nodes': town['nodes'], 'streets': town['streets'], 'approaches': town['approaches'], 'captures': captures}})
    return ops


def _house_ground(at, turn, box, cat):
    """A house's ground: levelled to one height under it (a circle over its footprint, at the map's 8 m grain), and
    claimed clear of plants."""
    poly = btown.footprint(box, at, turn)
    r = 0.5 * math.hypot(box[2] - box[0], box[3] - box[1])
    return [{'op': 'level', 'at': [round(at[0] + (box[0] + box[2]) / 2 * math.cos(math.radians(turn)) + (box[1] + box[3]) / 2 * math.sin(math.radians(turn)), 2),
                                   round(at[1] - (box[0] + box[2]) / 2 * math.sin(math.radians(turn)) + (box[1] + box[3]) / 2 * math.cos(math.radians(turn)), 2)],
             'radius': round(r + LEVEL_PAST, 2), 'feather': HOUSE_FEATHER, 'note': 'levelled for a house'},
            {'op': 'claim', 'owner': f'battle:{cat}:house', 'polygon': [list(q) for q in btown.grow(poly, HOUSE_CLEAR)], 'needs': {'clear': ['trees', 'scrub', 'stones']}}]


_LIB = {}


def _library(culture, path=None):
    """The pattern library's clusters of one culture, block-sized, as (house clusters, yards); ([], []) without a library."""
    path = path or bpat.FILE
    if path not in _LIB:
        try:
            _LIB[path] = bpat.load(path)
        except (OSError, ValueError):
            _LIB[path] = None
    lib = _LIB[path]
    if not lib:
        return [], []
    ok = [c for t in lib['towns'] if t['culture'] == culture for c in t['clusters'] if c['area'] <= bpat.BLOCK_AREA * 1.5 and c.get('profile')]
    return [c for c in ok if c.get('kind', 'houses') == 'houses' and c['roles'].get('house')], [c for c in ok if c.get('kind') == 'yard']


STRIP_EVERY = 20.0       # metres between the starts of two strips of CA's street ground laid along a road (each is
                         # battlemap_patterns.STRIP_LEN long, so they overlap)


def _whole_house(o, fb, fp):
    """Whether an object is a whole house (as battlemap_likeness counts one: a house 2 to 45 m long)."""
    box = (fb.get(o['key']) or [None])[:4] if o['kind'] == 'building' else (fp.get(o['key']) or {}).get('box')
    return bool(box) and None not in box and bcat.role_of(o['key']) == 'house' and bpat.MIN_SIDE <= max(box[2] - box[0], box[3] - box[1]) * o.get('scale', 1.0) <= bpat.MAX_SIDE


def _grove_pool(culture, path=None):
    """CA's loose groves of a culture and its grove plants per house (battlemap_loose.grove_pool); ([], 0.0) without them."""
    _library(culture, path)
    return bloose.grove_pool(_LIB.get(path or bpat.FILE), culture)


def _loose_pool(culture, path=None):
    """CA's loose knots of a culture and its knot props per house (battlemap_loose.pool); ([], 0.0) without them."""
    _library(culture, path)
    return bloose.pool(_LIB.get(path or bpat.FILE), culture)


def _cliff_pool(culture, path=None):
    """The cliff pieces CA faces its terraces with in the towns of one culture: [(key, how often, usual scale)]."""
    _library(culture, path); lib = _LIB.get(path or bpat.FILE)
    if not lib:
        return []
    count = {}; scale = {}
    for t in lib['towns']:
        if t['culture'] == culture:
            for k, n, sc in t.get('cliffs') or ():
                count[k] = count.get(k, 0) + n; scale[k] = sc
    return [(k, count[k], scale[k]) for k in sorted(count, key=lambda k: -count[k])]


def _street_pool(culture, path=None):
    """CA's street ground strips from the towns of one culture: [(texture names, packed strip)]; [] without any."""
    _library(culture, path); lib = _LIB.get(path or bpat.FILE)
    if not lib:
        return []
    return [(t['street_ground']['names'], w) for t in lib['towns'] if t['culture'] == culture and t.get('street_ground') for w in t['street_ground']['strips']]


def _strips_along(points, pool, rng):
    """Strips of CA's street ground for one road, end to end every STRIP_EVERY metres (the writer paints them,
    bending with the road): {'every', 'len', 'half', 'step', 'names': [texture name lists], 'strips': [[names index, packed]]}."""
    L = sum(math.dist(a, b) for a, b in zip(points, points[1:])); n = int(L // STRIP_EVERY) + 1
    names = []; strips = []
    for _ in range(n):
        nm, w = rng.choice(pool)
        if nm not in names:
            names.append(nm)
        strips.append([names.index(nm), w])
    return {'every': STRIP_EVERY, 'len': bpat.STRIP_LEN, 'half': bpat.STRIP_HALF, 'step': bpat.PROFILE, 'names': names, 'strips': strips}


def _walls(ops, catalogue):
    """The footprints of the solid pieces among object ops (houses, walls, gates, towers..., and any other piece
    SOLID_HIGH tall and SOLID_WIDE wide: sunshades on roofs, haystacks, sheds, scaffolding): [(x, z, turn, box, lot,
    top)], lot the cluster's lot it came with (None for the generator's own pieces), top how high the piece reaches
    above the ground it stands on (its height above the ground, as CA had it, and the height of its box; PREFAB_HIGH
    for a prefab, whose box has no height)."""
    fb = catalogue.data['footprints']['buildings']; fp = catalogue.data['footprints']['prefabs']; out = []
    for o in ops:
        if o.get('op') != 'object' or o.get('kind') not in ('building', 'prefab') or o.get('face'):
            continue
        role = bcat.role_of(o['key']); full = fb.get(o['key']) if o['kind'] == 'building' else None
        box = (full or [None])[:4] if o['kind'] == 'building' else (fp.get(o['key']) or {}).get('box')
        if not box or None in box:
            continue
        if role in WALLED:
            if max(box[2] - box[0], box[3] - box[1]) < bpat.MIN_SIDE:
                continue
        elif not (role not in ('fence', 'terrain') and full and len(full) >= 5 and full[4] >= SOLID_HIGH
                  and min(box[2] - box[0], box[3] - box[1]) >= SOLID_WIDE):
            continue                                     # a fence, a pot, a ladder: a crown may reach over it
        sc = o.get('scale', 1.0)
        lift = o.get('above', 0.0) if o.get('follows') == 'absolute' else 0.0
        top = lift + (full[4] * sc if full and len(full) >= 5 else PREFAB_HIGH)
        out.append((o['at'][0], o['at'][1], o.get('turn', 0.0), [v * sc for v in box[:4]], o.get('lot'), top))
    return out


def crown_clash(crown, at, turn, scale, walls, cells=None):
    """How much of a tree's crown would pass through solid pieces, set at 'at' turned 'turn' (0 to 1). With the
    model's shape (cells, from catalogue.read_tree_crown): the share of the cells it fills above the ground that lie
    inside a solid piece's footprint below that piece's top, or, for a tree standing inside a footprint (a courtyard),
    outside it below its top. Without: the share of 25 points over its box (crown: [x0, z0, x1, z1]) inside a footprint,
    or outside the one it stands in, at any height. The worse of the model and its mirror image: which way a model's
    x runs against the map's could not be told from CA's own trees (their turns fit both alike)."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn)); x, z = at
    if cells:
        reach = scale * bcat.CROWN_CELL * (1 + max(max(abs(i), abs(j)) for _, i, j in cells))
    else:
        reach = scale * max(abs(v) for v in crown[:4])
    near = []
    for wx, wz, wt, box, _, top in walls:
        if abs(wx - x) <= reach + 60.0 and abs(wz - z) <= reach + 60.0:
            near.append((wx, wz, math.cos(math.radians(wt)), math.sin(math.radians(wt)), box, top))
    if not near:
        return 0.0
    def inbox(px, pz, w):
        wx, wz, cw, sw, box, _ = w; dx, dz = px - wx, pz - wz; u = dx * cw - dz * sw; v = dx * sw + dz * cw
        return box[0] <= u <= box[2] and box[1] <= v <= box[3]
    held = [inbox(x, z, w) for w in near]
    if cells:
        k = scale * bcat.CROWN_CELL; high = max(w[5] for w in near)
        pts = [((i + 0.5) * k, (j + 0.5) * k, (b + 0.5) * k) for b, i, j in cells if b >= 0]
        total = len(pts); pts = [q for q in pts if q[2] < high]
    else:
        pts = [(crown[0] + (crown[2] - crown[0]) * i / 4, crown[1] + (crown[3] - crown[1]) * j / 4, 0.0) for i in range(5) for j in range(5)]
        total = len(pts)
    if not total:
        return 0.0
    worst = 0
    for flip in (1.0, -1.0):
        n = 0
        for a, b, y in pts:
            a *= flip
            if not cells:
                a, b = a * scale, b * scale
            px, pz = x + a * c + b * s, z - a * s + b * c
            for w, h in zip(near, held):
                if (not cells or y < w[5]) and inbox(px, pz, w) != h:
                    n += 1; break
        worst = max(worst, n)
    return worst / total


def turn_trees(rng, ops, catalogue):
    """CA's trees borrowed with the clusters, kept out of the solid pieces round them (crown_clash). CA's compiled
    maps keep where a tree stands but not which way it was turned, and a tree turned at random can lean through the
    wall it leant away from: each takes, of TREE_TURNS turns, one of those whose crown passes least through solid
    pieces, at random (one already clear keeps its turn). Then a tree whose crown still passes more than TREE_DROP of
    itself (TREE_DROP_BOX where only its box is known) through the pieces of other clusters or the generator's own is
    left out: those are the generator's doing. A tree reaching into a piece of its own cluster at every turn stays: so
    CA had it (CA plants bushes against its houses' walls: on the hill town, all 39 trees reaching more than 0.3 into a
    piece at their best turn reached into their own cluster's, most of them junipers, chenopods and low pines).
    Trees whose shape isn't known at all (catalogue footprints 'trees' and 'crowns', from the tree models)
    keep their random turn. Returns (how many were turned, how many left out); ops loses the trees left out."""
    boxes = catalogue.data['footprints'].get('trees') or {}; packed = catalogue.data['footprints'].get('crowns') or {}
    if not boxes:
        return 0, 0
    walls = _walls(ops, catalogue); moved = 0; drop = set(); shapes = {}
    for n, o in enumerate(ops):
        if o.get('op') != 'object' or o.get('kind') != 'plant':
            continue
        cr = boxes.get(o['key'])
        if not cr or max(abs(v) for v in cr[:4]) * o.get('scale', 1.0) < CROWN_LOW:
            continue
        if o['key'] not in shapes:
            shapes[o['key']] = bcat.unpack_crown(packed[o['key']]) if o['key'] in packed else None
        cells = shapes[o['key']]; sc = o.get('scale', 1.0)
        now = crown_clash(cr, o['at'], o['turn'], sc, walls, cells)
        if now > 0.0:
            tries = [(crown_clash(cr, o['at'], t, sc, walls, cells), t) for t in (o['turn'] + k * 360.0 / TREE_TURNS for k in range(1, TREE_TURNS))]
            least = min(v for v, _ in tries)
            if least < now:
                o['turn'] = round(rng.choice([t for v, t in tries if v == least]) % 360.0, 1); moved += 1; now = least
        others = [w for w in walls if w[4] is None or w[4] != o.get('lot')]
        if now > 0.0 and crown_clash(cr, o['at'], o['turn'], sc, others, cells) > (TREE_DROP if cells else TREE_DROP_BOX):
            drop.add(n)
    if drop:
        ops[:] = [o for n, o in enumerate(ops) if n not in drop]
    return moved, len(drop)


def _lot_ops(c, pl, lot, cat, rng):
    """One placed cluster: its lot (outline, frame, CA's ground under it), a claim keeping the countryside's plants
    off it, and its pieces and plants where CA had them."""
    ops = [{'op': 'area', 'kind': 'lot', 'id': lot, 'polygon': [list(p) for p in pl['outline']], 'at': pl['at'], 'turn': pl['turn'],
            'source': c['town'], 'yard': c.get('kind') == 'yard', 'profile': c['profile'], 'ground_textures': c.get('ground_textures'), 'mask': c.get('mask')},
           {'op': 'claim', 'owner': f'battle:{cat}:lot', 'polygon': [list(p) for p in pl['outline']], 'needs': {'clear': ['trees', 'scrub', 'stones']}}]
    for q, x, z, turn in bpat.place(c, pl['at'], pl['turn']):
        ops.append({'op': 'object', 'kind': q['kind'], 'key': q['key'], 'at': [round(x, 3), round(z, 3)], 'turn': round(turn, 3), 'scale': q['scale'],
                    'above': q['above'], 'follows': q['follows'], 'borrowed': True, 'lot': lot})
    ct, st = math.cos(math.radians(pl['turn'])), math.sin(math.radians(pl['turn']))
    for q in c['plants']:
        x = pl['at'][0] + q['u'] * ct + q['w'] * st; z = pl['at'][1] - q['u'] * st + q['w'] * ct
        ops.append({'op': 'object', 'kind': 'plant', 'key': q['key'], 'at': [round(x, 3), round(z, 3)], 'turn': round(rng.uniform(0, 360), 1), 'scale': q['scale'], 'lot': lot})
    return ops
