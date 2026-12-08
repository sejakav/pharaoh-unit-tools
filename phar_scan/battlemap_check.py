"""Checks a battle map's logic against CA's authoring guides (assembly_kit/Documentation/Terry) before BOB sees it.

The rules come from three places, and each finding says which:
  guide   CA's "Settlement Battles" and "Ambush battles" guides: sizes, counts and what must contain what;
  maps    what CA's own shipped map sources always do (Memphis, a Hittite minor settlement, an oasis river map);
  file    the map's files themselves: a missing layer, an id used twice, a shape with no area.

Levels: "problem" (CA's guide says must, and CA's own maps keep to it, or the map can't work), "warning" (likely
wrong, or outside anything CA ships) and "note" (the guide asks for it but CA's own maps often don't: for a look).
The levels were set by running every rule on CA's three maps: a rule CA's maps break is not a problem.

A map (tile) holds several battles, one per catchment layer (catchment_01, _02...): a settlement battle, a field
battle, an ambush... Each is checked by what it contains. Chokepoint hints (river edge, bridge crossing, covering
fire) are not checked yet: none of CA's shipped sources uses them, so their names in the files aren't known.

  python battlemap_check.py <map folder> [more folders]
Standard library only.
"""
import collections, math, os, sys
import battlemap_read as br

TILE = 256.0
# every value CA's shipped sources use, per component attribute; anything else is flagged, not guessed at
KNOWN = {
    ('ECAIHint', 'type'): {'AIH_FORT_PERIMETER', 'AIH_FORT_APPROACH', 'AIH_RESERVES_DEPLOYMENT_LINE', 'AIH_DEFAULT_DEPLOYMENT_LINE',
                           'AIH_AMBUSH_DEFENDER_INITIAL_PATH', 'AIH_AMBUSH_ASSAULT_AREA', 'AIH_AMBUSH_MISSILE_LINE',
                           'AIH_AMBUSH_CAVALRY_LINE', 'AIH_AMBUSH_MELEE_LINE', 'AIH_DEFENSIVE_HILL'},
    ('ECSiegeAINode', 'siege_ai_node_type'): {'SANT_AREA', 'SANT_ENTRY', 'SANT_INTERSECTION'},      # only SANT_AREA is in a CA source; the other two follow the compiled names' pattern
    ('ECSiegeAIEdge', 'siege_ai_edge_type'): {'SAET_STREET', 'SAET_AREA_CONNECTION', 'SAET_WALL'},
    ('ECAISeparator', 'type'): {'PALT_FORT'},
    ('ECCaptureLocation', 'importance'): {'CLIT_MINOR', 'CLIT_MAJOR'},
    ('ECCaptureLocation', 'type'): {'', 'capture_point_tower_only', 'capture_point_gate_and_towers', 'victory_point_marketplace',
                                    'victory_point_palace', 'victory_point_temple', 'victory_point_fountain', 'victory_point_resource'},
    ('ECDeploymentZoneRegion', 'region_type'): {'DZRT_ADDITIVE', 'DZRT_SUBTRACTIVE', 'DZRT_GUERRILLA_EXCLUSION_ADDITIVE',
                                                 'DZRT_GUERRILLA_EXCLUSION_SUBTRACTIVE'},
    ('ECDeploymentZone', 'deployment_category'): {'DZC_DEFAULT', 'DZC_AMBUSH'},
    ('ECDeploymentZone', 'deployment_type'): {'DZT_1V1'},
}
AMBUSH_LINES = ('AIH_AMBUSH_MELEE_LINE', 'AIH_AMBUSH_MISSILE_LINE', 'AIH_AMBUSH_CAVALRY_LINE')


# ---- geometry (x, z in metres) -----------------------------------------------------------------------------
def inside(p, poly):
    x, z = p; n = len(poly); hit = False
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / (z2 - z1) + x1:
            hit = not hit
    return hit


def length(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def seg_dist(p, a, b):
    ax, az = a; bx, bz = b; px, pz = p
    dx, dz = bx - ax, bz - az
    t = 0 if dx == dz == 0 else max(0, min(1, ((px - ax) * dx + (pz - az) * dz) / (dx * dx + dz * dz)))
    return math.hypot(px - ax - t * dx, pz - az - t * dz)


def path_dist(p, pts):
    return min(seg_dist(p, pts[i], pts[i + 1]) for i in range(len(pts) - 1)) if len(pts) > 1 else math.dist(p, pts[0])


def poly_dist(p, poly):
    """0 inside a closed polygon, else the distance to its edge."""
    return 0.0 if inside(p, poly) else path_dist(p, poly + poly[:1])


def bbox(polys):
    xs = [p[0] for q in polys for p in q]; zs = [p[1] for q in polys for p in q]
    return min(xs), min(zs), max(xs), max(zs)


def centre(poly):
    return (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))


def along(pts, step):
    """Points every `step` metres along a path."""
    out = [pts[0]]
    for i in range(len(pts) - 1):
        d = math.dist(pts[i], pts[i + 1]); n = max(1, int(d // step))
        out += [(pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k / n, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k / n) for k in range(1, n + 1)]
    return out


class Area:
    """Additive shapes less subtractive ones, measured by sampling a grid (no polygon clipping needed)."""

    def __init__(self, add, sub=(), step=16.0):
        self.add, self.sub, self.step = [a for a in add if a], [s for s in sub if s], step
        self.pts = []
        if self.add:
            x0, z0, x1, z1 = bbox(self.add)
            z = z0 + step / 2
            while z < z1:
                x = x0 + step / 2
                while x < x1:
                    if self.has((x, z)):
                        self.pts.append((x, z))
                    x += step
                z += step

    def has(self, p):
        return any(inside(p, a) for a in self.add) and not any(inside(p, s) for s in self.sub)

    @property
    def m2(self):
        return len(self.pts) * self.step * self.step

    def share_in(self, test):
        return sum(1 for p in self.pts if test(p)) / len(self.pts) if self.pts else 0.0


# ---- the checks --------------------------------------------------------------------------------------------
class Finding:
    def __init__(self, level, rule, where, text, at=None, source='guide'):
        self.level, self.rule, self.where, self.text, self.at, self.source = level, rule, where, text, at, source

    def __str__(self):
        return f"{self.level.upper():8} [{self.where}] {self.text}"


def catchments(m):
    """catchment name -> its entities (everything under a layer exported as that catchment); '' holds the shared ones."""
    cat_of = {}
    for e in m.of('ECLayer'):
        t = e.attr('ECLayer', 'bmd_export_type') or ''
        if t.startswith('catchment'):
            cat_of[e.id] = t
    out = collections.defaultdict(list)
    for e in m.entities.values():
        if e.kind not in br.LOGIC:
            continue
        g, name = m.group_of(e), ''
        while g is not None:
            if g.id in cat_of:
                name = cat_of[g.id]; break
            g = m.group_of(g)
        out[name].append(e)
    return out


def kind_of(ents):
    k = {e.kind for e in ents}; hints = {e.attr('ECAIHint', 'type') for e in ents if e.kind == 'ECAIHint'}
    if 'ECSiegeAINode' in k or 'AIH_FORT_PERIMETER' in hints:
        return 'settlement'
    if hints & {'AIH_AMBUSH_DEFENDER_INITIAL_PATH', *AMBUSH_LINES} or any(e.attr('ECDeploymentZone', 'deployment_category') == 'DZC_AMBUSH' for e in ents):
        return 'ambush'
    if 'ECDeploymentZone' in k:
        return 'field'
    return 'extras'


def edge_heights(m):
    """Heights along the map's own edge, read from its height image (a sample), or None if the image can't be read.
    A map's images reach 256 m beyond it; the map's edge is 128 pixels in."""
    try:
        import battlemap_tiff as bt
        ids = [i for i, _ in m.images.get('Height', {}).get('layers', [])]
        path = next((p for p in (os.path.join(m.folder, f'{m.name}.height.{i}.tif') for i in ids) if os.path.exists(p)), None)
        if not path:
            return None
        w, h = bt.tiff_info(path)[:2]
        if (w, h) != ((m.cols + 2) * 128, (m.rows + 2) * 128):
            return None
        v = bt.read_tiff(path, every=8).values(); rows = [v[r * w:(r + 1) * w] for r in range(len(v) // w)]      # rows 0, 8, 16...
        top, bottom = rows[16], rows[len(rows) - 17]                                                                 # pixel rows 128 and h - 136
        return list(top[128:w - 128:8]) + list(bottom[128:w - 128:8]) + [r[128] for r in rows[16:len(rows) - 16]] + [r[w - 129] for r in rows[16:len(rows) - 16]]
    except Exception:
        return None


def check(m):
    """All findings for a BattleMap, and a summary of each catchment (used by the drawing)."""
    F, info = [], {}
    add = lambda *a, **k: F.append(Finding(*a, **k))
    for p in m.problems:
        add('problem', 'file', 'map', p, source='file')
    if m.repeated_art_ids:
        add('note', 'file', 'map', f"{m.repeated_art_ids} ids are used twice among buildings and plants (CA's own Memphis has 23)", source='file')
    W, H = m.size_m(TILE)
    if not W:
        add('problem', 'size', 'map', "the project file has no tile size", source='file')
    edge = edge_heights(m)
    if edge:
        mean = sum(edge) / len(edge); far = sum(1 for v in edge if abs(v) > 10.0) / len(edge)
        if abs(mean) > 5.0 or far > 0.05:
            add('warning', 'edge', 'map', f"the ground along the map's edge is {mean:.0f} m on average ({min(edge):.0f} to {max(edge):.0f}); on CA's maps it comes "
                "down to about 0 there, where the map joins its surroundings", source='maps')
    cats = catchments(m)
    shared_nogo = [e.shape() for e in cats.get('', []) if e.kind == 'ECNoGoRegion' and e.shape()]
    # shapes and values, everywhere
    for e in m.entities.values():
        if e.kind not in br.LOGIC:
            continue
        s = e.shape()
        if e.kind != 'ECDeploymentZone' and s is None:
            add('problem', 'shape', e.layer, f"a {e.kind[2:]} has no shape", e.at() if e.pos else None, source='file')
        if e.rect and min(e.rect) <= 0 or (e.poly is not None and len(e.poly) < (3 if e.closed else 2)):
            add('problem', 'shape', e.layer, f"a {e.kind[2:]} has no size (too few points or a zero side)", e.at(), source='file')
        if s and W:
            x0, z0, x1, z1 = bbox([s])
            if x0 < -100 or z0 < -100 or x1 > W + 100 or z1 > H + 100:
                add('warning', 'bounds', e.layer, f"a {e.kind[2:]} reaches outside the map ({W:.0f} x {H:.0f} m)", centre(s), source='maps')
        for (comp, a), known in KNOWN.items():
            if e.kind == comp and e.attr(comp, a) is not None and e.attr(comp, a) not in known:
                add('warning', 'value', e.layer, f"{comp[2:]} {a} '{e.attr(comp, a)}' is not used by any of CA's shipped map sources",
                    e.at() if e.pos else None, source='maps')
    stray = collections.Counter(e.kind[2:] for e in cats.get('', []) if e.kind not in ('ECNoGoRegion', 'ECGoRegion', 'ECCaptureLocation'))
    for k, n in stray.items():     # CA's campaign maps keep only no-go, go and marker capture locations outside the catchments
        zone = k in ('PlayableArea', 'DeploymentZone', 'DeploymentZoneRegion')
        add('note' if zone else 'warning', 'catchment', 'map', f"{n} {k} outside every catchment layer: a campaign battle uses only what its catchment "
            f"layer holds" + (" (CA's campaign maps have none here; it may be meant for custom battles)" if zone else ''), source='maps')
    if not m.of('ECGoRegion'):
        add('warning', 'go', 'map', "no go region (each of CA's maps has one, covering the whole map)", source='maps')
    if not [c for c in cats if c]:
        add('problem', 'catchment', 'map', "no catchment layer (a layer exported as catchment_01...): the game finds a map's battles by catchment", source='maps')
    for name in sorted(c for c in cats if c):
        ents = cats[name]; kd = kind_of(ents); I = info[name] = {'kind': kd, 'entities': ents}
        of = lambda kind, **at: [e for e in ents if e.kind == kind and all(e.attr(kind, k) == v for k, v in at.items())]
        hints = lambda t: of('ECAIHint', type=t)
        nogo = shared_nogo + [e.shape() for e in of('ECNoGoRegion') if e.shape()]
        in_nogo = lambda p: any(inside(p, s) for s in nogo)
        play = [e.shape() for e in of('ECPlayableArea') if e.shape()]
        I['playable'] = play[0] if play else None
        # ---- deployment zones ----
        zones = of('ECDeploymentZone'); side = {}
        if kd != 'extras':
            by = collections.Counter(z.attr('ECDeploymentZone', 'alliance_id') for z in zones)
            if set(by) != {'0', '1'} or any(v != 1 for v in by.values()):
                add('problem', 'zones', name, f"needs one deployment zone for each side (alliance 0 and 1); has {dict(by) or 'none'}", source='maps')
            if len({z.attr('ECDeploymentZone', 'deployment_category') for z in zones}) > 1:
                add('warning', 'zones', name, "its two deployment zones are of different categories (default and ambush)", source='maps')
        for z in zones:
            regs = [r for r in of('ECDeploymentZoneRegion') if m.group_of(r) is z]
            a = [r.shape() for r in regs if r.attr('ECDeploymentZoneRegion', 'region_type') == 'DZRT_ADDITIVE']
            s = [r.shape() for r in regs if r.attr('ECDeploymentZoneRegion', 'region_type') == 'DZRT_SUBTRACTIVE']
            al = z.attr('ECDeploymentZone', 'alliance_id')
            if not a:
                add('problem', 'zones', name, f"side {al}'s deployment zone has no additive region: that army can't deploy", source='guide')
                continue
            ar = Area(a, s); side[al] = {'area': ar, 'add': a, 'sub': s, 'zone': z}
            if ar.m2 < 20000:      # CA's smallest: about 33,000 m2 (an ambush column)
                add('warning', 'zones', name, f"side {al} can deploy on only {ar.m2:,.0f} m2 (CA's smallest zone is about 33,000)", centre(a[0]), source='maps')
            blocked = ar.share_in(in_nogo)
            if blocked > (0.7 if kd == 'settlement' else 0.35):     # CA's worst: 0.45 inside Memphis's walls, 0.22 in the field
                add('warning', 'zones', name, f"{blocked:.0%} of side {al}'s deployment zone is no-go ground", centre(a[0]), source='maps')
            if play and ar.share_in(lambda p: inside(p, play[0])) < 0.9 and kd != 'settlement':
                add('warning', 'zones', name, f"side {al}'s deployment zone reaches outside the playable area", centre(a[0]), source='maps')
        I['sides'] = side
        if len(side) == 2:
            a0, a1 = side['0']['area'], side['1']['area']
            both = sum(1 for p in a0.pts if a1.has(p)) * a0.step ** 2
            if both > 0.02 * min(a0.m2, a1.m2):
                add('problem', 'zones', name, f"the two sides' deployment zones overlap ({both:,.0f} m2): armies would deploy on top of each other", source='maps')
        # ---- ambush ----
        if kd == 'ambush':
            path = hints('AIH_AMBUSH_DEFENDER_INITIAL_PATH')
            if len(path) != 1:
                add('problem', 'ambush', name, f"needs one ambush defender initial path; has {len(path)}", source='guide')
            for p in path:
                if len(p.poly) <= 3:
                    add('problem', 'ambush', name, f"the ambush path has {len(p.poly)} points; the guide asks for more than 3", p.at(), source='guide')
            n = len(hints('AIH_AMBUSH_ASSAULT_AREA'))
            if not 1 <= n <= 2:
                add('problem', 'ambush', name, f"needs 1 or 2 ambush assault areas; has {n}", source='guide')
            for t in AMBUSH_LINES:
                hs = hints(t); word = t[11:-5].lower()
                if not hs:
                    add('warning', 'ambush', name, f"no ambush {word} lines for the attacking AI", source='guide')
                for h in hs:
                    L = length(h.shape())
                    if not 49.5 <= L <= 70.5:
                        add('warning', 'ambush', name, f"an ambush {word} line is {L:.0f} m long; the guide asks for 50 to 70", centre(h.shape()), source='guide')
            if path:
                pts = path[0].shape()
                for h in hints('AIH_AMBUSH_MISSILE_LINE'):
                    d = path_dist(centre(h.shape()), pts)
                    if d > 150:       # the guide says 120; CA's own reach about 140
                        add('warning', 'ambush', name, f"an ambush missile line is {d:.0f} m from the path; the guide asks for no more than 120", centre(h.shape()), source='guide')
                walkers = [s for s in side.values() if not s['sub']]   # the ambushed army: an additive zone only, along the path
                if len(walkers) == 1:
                    on = [p for p in along(pts, 20) if any(inside(p, a) for a in walkers[0]['add'])]
                    if len(on) < 0.5 * len(along(pts, 20)):
                        add('warning', 'ambush', name, "the ambushed army's deployment zone doesn't follow the ambush path", pts[0], source='guide')
                elif len(side) == 2:
                    add('warning', 'ambush', name, "one side needs a subtractive region (the ambushers, kept clear of the column) and the other none", source='guide')
        # ---- settlement ----
        if kd == 'settlement':
            nodes = of('ECSiegeAINode'); streets = of('ECSiegeAIEdge', siege_ai_edge_type='SAET_STREET')
            links = of('ECSiegeAIEdge', siege_ai_edge_type='SAET_AREA_CONNECTION')
            for nd in nodes:
                if nd.rect and max(nd.rect) > 80.5:
                    add('problem', 'node', name, f"an area node is {nd.rect[0]:.0f} x {nd.rect[1]:.0f} m; the most allowed is 80 x 80", nd.at(), source='guide')
                if nd.rect and min(nd.rect) < 23.5:    # the guide says 30; CA's Memphis goes down to 24
                    add('warning', 'node', name, f"an area node is {nd.rect[0]:.0f} x {nd.rect[1]:.0f} m; the guide's least is 30 x 30", nd.at(), source='guide')
            shapes = [(nd, nd.shape()) for nd in nodes if nd.shape()]
            near = lambda p, tol: [nd for nd, s in shapes if poly_dist(p, s) <= tol]
            graph = collections.defaultdict(set); short = 0
            for st in streets:
                s = st.shape(); L = length(s)
                if len(s) != 2:
                    add('problem', 'street', name, f"a street has {len(s)} points; streets must be straight (use an intersection node to turn)", s[0], source='guide')
                if L > 120.5:
                    add('problem', 'street', name, f"a street is {L:.0f} m long; the most allowed is 120", centre(s), source='guide')
                short += L < 31.5
                ends = [near(s[0], 8), near(s[-1], 8)]
                if not ends[0] or not ends[1]:
                    add('warning', 'street', name, "a street end doesn't reach an area node", s[0] if not ends[0] else s[-1], source='guide')
                for a in ends[0]:
                    for b in ends[1]:
                        if a is not b:
                            graph[a.id].add(b.id); graph[b.id].add(a.id)
            if short:
                add('note', 'street', name, f"{short} of {len(streets)} streets are shorter than the guide's 32 m (CA's own Memphis has many)", source='guide')
            for ln in links:
                s = ln.shape(); touch = {nd.id for p in along(s, 2) for nd in near(p, 3)}
                if len(touch) < 2:
                    add('warning', 'link', name, "an area connection doesn't join two area nodes", centre(s), source='guide')
                if len(touch) > 6:
                    add('problem', 'link', name, f"an area connection joins {len(touch)} area nodes; the most allowed is 6", centre(s), source='guide')
                for a in touch:
                    graph[a] |= touch - {a}
            if nodes:      # one graph: the AI can't reach a part that isn't joined
                seen, todo = set(), [nodes[0].id]
                while todo:
                    x = todo.pop()
                    if x not in seen:
                        seen.add(x); todo += graph[x] - seen
                lost = [nd for nd in nodes if nd.id not in seen]
                if lost:
                    add('problem', 'graph', name, f"{len(lost)} of {len(nodes)} area nodes aren't joined to the rest by streets or area connections", lost[0].at(), source='guide')
                I['graph'] = graph
            bounds = [b.shape() for b in of('ECSiegeAIBoundary') if b.closed and b.shape()]
            bare = [nd for nd, s in shapes if not any(inside(centre(s), b) for b in bounds)]
            if bare:
                add('warning', 'boundary', name, f"{len(bare)} area nodes have no siege AI boundary around them", bare[0].at(), source='guide')
            want = {'capture_point_tower_only': ((30, 30), 'CLIT_MINOR'), 'capture_point_gate_and_towers': ((40, 30), 'CLIT_MINOR')}
            vps = loose = caps = 0
            for c in of('ECCaptureLocation'):
                t, imp, s = c.attr('ECCaptureLocation', 'type'), c.attr('ECCaptureLocation', 'importance'), c.shape()
                if t in want:
                    (w, h), wi = want[t]
                    if c.rect is None or abs(c.rect[0] - w) > 0.6 or abs(c.rect[1] - h) > 0.6:
                        add('problem', 'capture', name, f"a {t.replace('_', ' ')} is {c.rect and '%.0f x %.0f' % c.rect} m; it must be {w} x {h}", c.at(), source='guide')
                    if imp != wi:
                        add('problem', 'capture', name, f"a {t.replace('_', ' ')} must be of minor importance", c.at(), source='guide')
                elif t.startswith('victory_point'):
                    vps += 1
                    if imp != 'CLIT_MAJOR':
                        add('problem', 'capture', name, "a victory point must be of major importance", c.at(), source='guide')
                if t and s and nodes:
                    caps += 1; loose += not any(all(poly_dist(p, ns) <= 6 for p in s) for _, ns in shapes)
            if loose:
                add('note', 'capture', name, f"{loose} of {caps} capture locations don't fit inside one area node (the guide asks for it; most of CA's Memphis's don't)", source='guide')
            if not vps:
                add('problem', 'capture', name, "no victory point: the attacker has nothing to take", source='guide')
            per = hints('AIH_FORT_PERIMETER')
            if len(per) != 1 or not per[0].closed:
                add('problem', 'fort', name, f"needs one closed fort perimeter around the settlement; has {len(per)}", source='guide')
            ap = hints('AIH_FORT_APPROACH')
            if len(ap) > 6:
                add('problem', 'fort', name, f"{len(ap)} fort approaches; the most allowed is 6", source='guide')
            if not ap:
                add('warning', 'fort', name, "no fort approach: the attacking AI has nowhere to form up", source='guide')
            if per and per[0].closed:
                for h in ap:
                    if inside(centre(h.shape()), per[0].shape()):
                        add('warning', 'fort', name, "a fort approach is inside the fort perimeter; it belongs outside, in the attacker's deployment zone", centre(h.shape()), source='guide')
            # ---- a town without walls: entry nodes, and where the attacker stands (CA's guide; distances as on CA's own towns) ----
            walls = of('ECSiegeAIEdge', siege_ai_edge_type='SAET_WALL'); entries = of('ECSiegeAINode', siege_ai_node_type='SANT_ENTRY')
            if not walls:
                if not entries:
                    add('warning', 'entry', name, "a town without walls has no entry node: the attacking AI has no way in marked", source='guide')
                if per and per[0].closed:
                    ring = per[0].shape()
                    for nd in entries:
                        if inside(centre(nd.shape()), ring):
                            add('problem', 'entry', name, "an entry node is inside the fort perimeter; it belongs outside it", nd.at(), source='guide')
                    att = [sd for sd in side.values() if sd['sub']]; dfn = [sd for sd in side.values() if not sd['sub']]
                    if len(att) == 1 and len(dfn) == 1:
                        gap = min(poly_dist(p, dfn[0]['add'][0]) for p in att[0]['sub'][0])
                        if gap < 195.0:      # the guide: 200 to 250 m; CA's own: 235 to 285
                            add('warning', 'zones', name, f"the attacker may deploy within {gap:.0f} m of the defender's zone; the guide asks for 200 to 250 m", source='guide')
                        for h in ap:
                            q = centre(h.shape())
                            if not any(inside(q, g) for g in att[0]['add']) or any(inside(q, g) for g in att[0]['sub']):
                                add('warning', 'fort', name, "a fort approach is outside the attacker's deployment zone", centre(h.shape()), source='guide')
                    for h in ap:
                        if entries and min(math.dist(centre(h.shape()), centre(nd.shape())) for nd in entries) > 300.0:      # CA's own: 184 to 251 m
                            add('warning', 'fort', name, "a fort approach has no entry node within 300 m to face", centre(h.shape()), source='maps')
            if len(of('ECAISeparator', type='PALT_FORT')) != 1:
                add('warning', 'fort', name, f"needs one fort area link (an AI separator along the walls or the perimeter); has {len(of('ECAISeparator', type='PALT_FORT'))}", source='guide')
            if of('ECSiegeAIEdge', siege_ai_edge_type='SAET_WALL') and not of('ECBattlefieldZone'):
                add('warning', 'walls', name, "walls without battlefield zones: defenders can't stand on them in formation", source='guide')
    return F, info


# ---- buildings against the ground (needs the art layers and the catalogue) ------------------------------------
FLOAT = 0.3          # a gap this high under a building's low side shows
BURIED = 1.0         # ground this far above a building's base swallows its doorways


def _height_image(m):
    import battlemap_tiff as bt
    ids = [i for i, _ in m.images.get('Height', {}).get('layers', [])]
    path = next((p for p in (os.path.join(m.folder, f'{m.name}.height.{i}.tif') for i in ids) if os.path.exists(p)), None)
    if not path:
        return None
    t = bt.read_tiff(path)
    return t.w, t.h, t.values()


def _blend_image(m):
    """The blend image as (w, h, bytes, 8 samples a pixel), if the map has exactly one blend layer (several are
    combined by Terry in ways not known here)."""
    import battlemap_tiff as bt
    ids = [i for i, _ in m.images.get('Blend8', {}).get('layers', [])]
    paths = [p for p in (os.path.join(m.folder, f'{m.name}.blend.{i}.tif') for i in ids) if os.path.exists(p)]
    if len(paths) != 1:
        return None
    t = bt.read_tiff(paths[0])
    return (t.w, t.h, t.data) if t.spp == 8 and t.bits == 8 else None


def check_ground(m, catalogue):
    """Findings for buildings and prefabs that are not clamped to the ground (the writer stands them itself, and CA
    places its houses so): one whose base is above the lowest ground under it floats; one with ground far above its
    base is buried. A building's base is where it meets the ground: its origin, or for a prefab the lowest piece fixed
    to it (catalogue.base). Also: a victory point piece standing on ground whose texture grows grass, which then shows
    through its paving. Needs BattleMap(art=True) and the catalogue; pieces the catalogue hasn't measured are skipped.
    For generated maps only: on CA's own Hittite minor town many houses stand 0.4 to 3 m above the ground under them,
    on platforms and terraces built of other pieces, which this check can't see."""
    import battlemap_write as bw
    F = []
    hi = _height_image(m)
    if not hi:
        return F
    w, h, v = hi; ground = bw.ground_of(w, h, v)
    floats, buried = [], []
    for e in m.entities.values():
        if e.kind not in ('ECBuilding', 'ECPrefab') or e.pos is None or e.attr('ECTerrainClamp', 'active') != 'false' or e.name.startswith('ca:'):
            continue                                       # 'ca:': a piece of one of CA's clusters, standing on CA's own ground as CA placed it
        kind = 'building' if e.kind == 'ECBuilding' else 'prefab'; key = e.attr(e.kind, 'key')
        fp = catalogue.footprint(key, kind)
        if not fp:
            continue
        box = fp[:4] if kind == 'building' else fp['box']
        base = e.pos[1] + catalogue.base(key, kind); at = e.at()
        lo, top = bw.under(box, at, e.rot[1], ground)
        if base - lo > FLOAT:
            floats.append((base - lo, key, at))
        if top - base > BURIED:
            buried.append((top - base, key, at))
    for got, level, word, limit in ((floats, 'warning', 'stand above the ground (a gap shows under their low side)', FLOAT), (buried, 'warning', 'are buried (the ground rises above their base)', BURIED)):
        if got:
            got.sort(reverse=True)
            F.append(Finding(level, 'ground', 'map', f"{len(got)} building(s) {word} by more than {limit:g} m; the most: {got[0][1]} by {got[0][0]:.1f} m", got[0][2], source='maps'))
    rules = catalogue.grass_by_mask(m.settings.get('climate_mask')) if hasattr(catalogue, 'grass_by_mask') else None
    bl = _blend_image(m) if rules else None
    if bl:
        bw_, bh_, data = bl
        slots = [(i - 1, rules[t]) for i in range(1, 9) for t in [m.settings.get(f'texture_{i}', '')] if t in rules]
        for e in m.entities.values():
            if e.kind not in ('ECBuilding', 'ECPrefab') or e.pos is None:
                continue
            key = e.attr(e.kind, 'key') or ''
            if 'victory_point' not in key:
                continue
            kind = 'building' if e.kind == 'ECBuilding' else 'prefab'; fp = catalogue.footprint(key, kind)
            if not fp:
                continue
            box = fp[:4] if kind == 'building' else fp['box']; x, z = e.at()
            c, s_ = math.cos(math.radians(e.rot[1])), math.sin(math.radians(e.rot[1])); n = 0; grassy = 0
            for a in range(1, 12):
                for b in range(1, 12):
                    u = box[0] + (box[2] - box[0]) * a / 12; ww = box[1] + (box[3] - box[1]) * b / 12
                    i = int((x + u * c + ww * s_ + TILE) / 2.0); j = int((z - u * s_ + ww * c + TILE) / 2.0)
                    if 0 <= i < bw_ and 0 <= j < bh_:
                        px = data[(j * bw_ + i) * 8:(j * bw_ + i) * 8 + 8]; n += 1
                        grassy += any(px[k] >= 255 * th for k, th in slots)
            if n and grassy / n > 0.05:
                F.append(Finding('warning', 'ground', 'map', f"grass will grow through {key}: {grassy / n:.0%} of the ground under it is a texture that grows grass "
                                 "in this climate (the game's grass rules); lay plain ground under it", (x, z), source='file'))
    return F


def report(m, F):
    n = collections.Counter(f.level for f in F)
    out = [f"{m.name} ({m.cols} x {m.rows} tiles, {m.cols * TILE:.0f} x {m.rows * TILE:.0f} m): "
           f"{n['problem']} problem(s), {n['warning']} warning(s), {n['note']} note(s)"]
    return '\n'.join(out + ['  ' + str(f) for f in sorted(F, key=lambda f: ('problem', 'warning', 'note').index(f.level))])


if __name__ == '__main__':
    bad = 0
    for folder in sys.argv[1:]:
        m = br.BattleMap(folder, art=False); F, _ = check(m)
        print(report(m, F)); bad += any(f.level == 'problem' for f in F)
    sys.exit(1 if bad else 0)
