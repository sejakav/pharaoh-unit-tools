"""The pattern library: CA's small towns cut into clusters the generator can reuse.

A cluster is what CA builds a town from: houses packed together with their fences and walls, and everything
standing in and around them (props, farm pieces, hand-placed plants). Found by closeness, not by closed fences:
on CA's Hittite town only 9 yards are fenced all round, while its houses stand in some 35 tight clusters. So every
house, fence, wall and gate is grown by GAP metres, and pieces whose grown shapes touch belong together. A cluster
that comes out bigger than a block (where blocks touch) is cut again with a smaller gap.

Each cluster is stored in its own frame, so it can be set down anywhere: the origin at its middle, the u axis
along its longest side; every piece as (u, w, turn, height above the ground under it, how it takes its height).
Its 'mask' is the ground it covers (its pieces grown by GAP), as cells of PROFILE metres in its frame: cells (i, j)
centred at (i * PROFILE, j * PROFILE), so clusters can be packed by what they cover, not by their outlines.
It also carries CA's ground under it ('profile': heights every 2 m relative to the ground at its middle), so a
generated map can press that ground in and every piece keeps its height above it: CA sinks some houses, raises
others, steps others down a slope. And CA's ground textures under it and GROUND_REACH metres round it ('ground':
the 8 weights every 2 m, zlib-packed, with the textures' names), where the town's blend files have been extracted: the dirt,
mud and trodden grass CA painted between its houses come with them.
Two kinds of cluster: 'houses' (a block with houses in it) and 'yard' (no house: a fenced field, a pen, haystacks
and the farm pieces round them, the ground CA leaves between its blocks).
Each town also gives the cliff pieces facing its terraces ('cliffs': [key, how many, their usual scale]), which
battlemap_terrace lays along the steps of a generated hill town. And its street ground ('street_ground'): CA's ground textures along its AI streets (which follow
its roads), cut into strips STRIP_LEN metres long and STRIP_HALF metres either side of the street, in the street's
own frame (along it, across it), so they can be laid end to end along a generated road and bend with it. Strips
stained by terraces or woods (rock or forest weights over STRIP_DIRTY on average), or grown over (more than
STRIP_GRASS grass along their middle), are left out.
Roads are a mesh in CA's compiled maps, so a cluster's road side comes from the town's AI streets (its logic
prefab), which follow the roads: 'street' gives the direction to the nearest street's centre line in the cluster's
frame (0 = +u, 90 = +w), how far that line is from the cluster's outline (on CA's Hittite town 15 m at the median:
a street is the lane between two blocks), and the street's own direction there. None where the logic prefab
hasn't been extracted.

  py battlemap_patterns.py              reads every town 'Extract CA towns.bat' copied out, writes
                                        battlemap_patterns.json and battlemap_patterns_review.html
Standard library only.
"""
import base64, html, json, math, os, sys, zlib
from collections import Counter, defaultdict

import battlemap_catalogue as bcat
import battlemap_compiled as bcm
import battlemap_town as btown

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'battlemap_patterns.json')
REVIEW = os.path.join(HERE, 'battlemap_patterns_review.html')
VERSION = 12
GAP = 3.0                # metres: pieces closer than twice this belong to one cluster
SPLIT_GAPS = (1.5, 0.5)  # smaller gaps tried on a cluster that is bigger than a block
BLOCK_AREA = 4000.0      # m2: a cluster bigger than this is cut again
BLOCK_HOUSES = 40        # ...or one with more house pieces than this
MAX_SIDE = 45.0          # a 'house' longer than this is a town wall or a mistake of the role words, not a house
MIN_SIDE = 2.0           # and one shorter than this is a house's detail (a pot, a door, a window, a brick), not a house
EDGE = ('house', 'fence', 'wall', 'gate')       # what a cluster is made of
LOOSE = ('prop', 'farm', 'market', 'workshop', 'monument', 'military', 'temple', 'other')   # what stands in it
NOT_IN_TOWN = ('cliff', 'rock', 'stone', 'mountain', 'quarry')                          # terrain pieces: terraces, not clusters
SKIP = ('victory_point', '_logic', 'capture_point')    # tied to CA's own capture points and battle logic: not part of a block
MARGIN = 80.0            # metres round the houses the town is looked for in
CELL = 1.0
PROFILE = 2.0            # metres between the ground heights a cluster carries with it (the height image's own grain)
GROUND_REACH = 14.0      # metres round a cluster's outline its ground textures are carried (the trodden ground and street edges round CA's blocks)
YARD_PIECES = 8          # a yard has at least this many pieces...
YARD_AREA = 150.0        # ...covers at least this many m2...
STRIP_LEN = 24.0         # metres: one strip of street ground, along the street...
STRIP_HALF = 10.0        # ...and either side of its centre line
STRIP_EVERY = 20.0       # metres between the starts of two strips cut from one street
STRIP_DIRTY = 30         # a strip whose rock and forest weights average more than this (of 255) is left out
STRIP_MID = 4.0          # metres either side of a strip's centre line...
STRIP_GRASS = 0.3        # ...where at most this share of the ground may be grass (a grown-over street is a poor one to copy)
MAX_STRIPS = 60          # strips kept from one town
STANDING = ('house', 'fence', 'wall', 'gate', 'farm')   # pieces that stand on the ground (the rest may stand on them)
LIFT = 2.0               # a cluster whose lowest standing pieces (the lowest tenth) are higher than this above the
HIGH = 8.0               # ground read under them, or more than HIGH_SHARE of whose standing pieces are more than HIGH
HIGH_SHARE = 0.2         # metres above it, stands on ground the height file doesn't hold: it is left out
SETTLED = 20.0           # metres round a house that are the town's settled ground (battlemap_likeness)
KNOT_GAP = 1.0           # metres: loose pieces whose footprints, grown by this, touch make one knot (a cart and its baskets)
KNOT_AREA = 400.0        # m2: a loose knot bigger than this (a field's fence, a camp) is left out
KNOT_UP = 1.0            # metres off the ground read under it that a loose piece may stand (else on something not in its knot)
GROVE_REACH = 60.0       # metres round a house within which CA's loose hand-placed plants are kept (the town and its outskirts)
GROVE_GAP = 3.0          # metres: loose plants within this of the next make one grove (CA's: 2.9 m to the nearest at the median)
GROVE_LONG = 40.0        # metres: a grove longer than this is split again
COUNTRY_NEAR = 60.0      # metres from the nearest house where the town's countryside starts...
COUNTRY_FAR = 400.0      # ...and ends, for its ground textures
COUNTRY_STEP = 8.0       # metres between the points read
COUNTRY_BINS = (0, 4, 8, 12, 18, 25, 35, 90)   # degrees: the steepness of the ground, in bands
KNOT_LOOK = 30           # metres looked round a knot for the ground a cluster covers
UP = 3.0                 # a piece higher than this above the ground needs a house or wall of its cluster...
SUPPORT = 8.0            # ...within this many metres to stand on
YARD_KINDS = ('farm', 'fence', 'gate', 'wall', 'prop')   # ...and is made of these (not a barracks or a monument)


class NoHouses(Exception):
    """A tile with no houses to cut clusters from: one of CA's building-slot parts that holds only fields or a work site."""


class Town:
    """One CA town's pieces with their footprints, its heights, and its clusters."""
    def __init__(self, folder, catalogue):
        self.map = bcm.CompiledMap(folder); self.name = self.map.name; self.cat = catalogue
        self.set = os.path.basename(os.path.dirname(os.path.normpath(folder)))
        fb = catalogue.data['footprints']['buildings']; fp = catalogue.data['footprints']['prefabs']
        self.pieces = []
        for i, p in enumerate(self.map.pieces):
            if p['file'] != 'bmd_data' or any(w in p['key'] for w in SKIP):
                continue                                   # one battle's own layer (barricades...), or CA's capture point art and logic
            box = (fb.get(p['key']) or [None])[:4] if p['kind'] == 'building' else (fp.get(p['key']) or {}).get('box')
            if box and None in box:
                box = None
            role = bcat.role_of(p['key'])
            if role == 'house' and box and not MIN_SIDE <= max(box[2] - box[0], box[3] - box[1]) <= MAX_SIDE:
                role = 'other'
            if any(w in p['key'] for w in NOT_IN_TOWN) and 'wall' not in p['key']:      # (a stone wall or its gate is a wall, not a rock)
                role = 'terrain'
            self.pieces.append(dict(p, i=len(self.pieces), role=role, box=box))
        houses = [p for p in self.pieces if p['role'] == 'house']
        cult = bcat.culture_of_map(self.name)
        if cult is None:
            c = Counter(bcat.culture_of_asset(p['key']) for p in houses); c.pop(None, None)
            cult = c.most_common(1)[0][0] if c else None
        self.culture = cult
        if not houses:
            raise NoHouses('no houses in it')
        xs = sorted(p['at'][0] for p in houses); zs = sorted(p['at'][1] for p in houses)
        q = lambda a, f: a[min(len(a) - 1, max(0, int(f * (len(a) - 1))))]
        self.x0 = q(xs, 0.01) - MARGIN; self.z0 = q(zs, 0.01) - MARGIN
        self.w = int((q(xs, 0.99) + MARGIN - self.x0) / CELL) + 1; self.h = int((q(zs, 0.99) + MARGIN - self.z0) / CELL) + 1
        self.streets = bcm.streets(self.map)
        self.clusters = self._cut()
        self.street_ground = self._strips()
        self.loose, self.loose_rate = self._knots()
        self.groves, self.grove_rate = self._groves()
        self.country = self._country()
        cl = defaultdict(list)                                  # the cliff pieces facing its terraces: how often, at what scale
        for p in self.pieces:
            if p['role'] == 'terrain' and 'cliff' in p['key'] and p['follows'] == 'absolute':
                cl[p['key']].append(p['scale'])
        self.cliffs = [[k, len(v), round(sorted(v)[len(v) // 2], 2)] for k, v in sorted(cl.items(), key=lambda kv: -len(kv[1]))]

    # ---- grids ----
    def _cells(self, box, at, turn, grow):
        """Grid cells under a footprint grown by 'grow' metres."""
        b = [box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow]
        poly = btown.footprint(b, at, turn); xs = [x for x, _ in poly]; zs = [z for _, z in poly]
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        i0 = max(0, int((min(xs) - self.x0) / CELL)); i1 = min(self.w - 1, int((max(xs) - self.x0) / CELL) + 1)
        j0 = max(0, int((min(zs) - self.z0) / CELL)); j1 = min(self.h - 1, int((max(zs) - self.z0) / CELL) + 1)
        out = []
        for j in range(j0, j1 + 1):
            dz = self.z0 + (j + 0.5) * CELL - at[1]
            for i in range(i0, i1 + 1):
                dx = self.x0 + (i + 0.5) * CELL - at[0]
                u = dx * c - dz * s; w = dx * s + dz * c                 # the inverse of battlemap_town.footprint's turn
                if b[0] <= u <= b[2] and b[1] <= w <= b[3]:
                    out.append(j * self.w + i)
        if not out and self._in(at):                     # a footprint smaller than a cell between cell middles
            out.append(self._cell(at))
        return out

    def _groups(self, members, gap):
        """Pieces (indices into self.pieces) whose footprints grown by gap touch, as lists, and each group's cells."""
        owner = {}; cells_of = {}
        for k in members:
            p = self.pieces[k]
            cells_of[k] = self._cells(p['box'] or (-1.0, -1.0, 1.0, 1.0), p['at'], p['turn'], gap)
        parent = {k: k for k in members}
        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]; a = parent[a]
            return a
        for k in members:
            for c in cells_of[k]:
                o = owner.get(c)
                if o is None:
                    owner[c] = k
                else:
                    ra, rb = find(o), find(k)
                    if ra != rb:
                        parent[ra] = rb
        groups = defaultdict(list); cells = defaultdict(set)
        for k in members:
            r = find(k); groups[r].append(k); cells[r].update(cells_of[k])
        return [(groups[r], cells[r]) for r in groups]

    def _big(self, ks, cells):
        return len(cells) * CELL * CELL > BLOCK_AREA or sum(1 for k in ks if self.pieces[k]['role'] == 'house') > BLOCK_HOUSES

    def _split(self, members):
        """Pieces grouped by closeness, groups bigger than a block cut again with smaller gaps: [(pieces, cells)]."""
        todo = [(g, c, 0) for g, c in self._groups(members, GAP)]; done = []
        while todo:
            ks, cells, level = todo.pop()
            if self._big(ks, cells) and level < len(SPLIT_GAPS):
                parts = self._groups(ks, SPLIT_GAPS[level])
                if len(parts) > 1:
                    todo += [(g, c, level + 1) for g, c in parts]; continue
                todo.append((ks, cells, level + 1)); continue
            done.append((ks, cells))
        return done

    def _cut(self):
        edge = [p['i'] for p in self.pieces if p['role'] in EDGE and p['box'] and self._in(p['at'])]
        done = [(ks, cells, 'houses') for ks, cells in self._split(edge) if any(self.pieces[k]['role'] == 'house' for k in ks)]
        cell_owner = {}
        for n, (ks, cells, _) in enumerate(done):
            for c in cells:
                cell_owner.setdefault(c, n)
        loose = defaultdict(list); taken = {k for ks, _, _ in done for k in ks}
        for p in self.pieces:
            if p['role'] in EDGE or p['role'] == 'terrain' or not self._in(p['at']):
                continue
            n = cell_owner.get(self._cell(p['at']))
            if n is not None:
                loose[n].append(p['i']); taken.add(p['i'])
        rest = [p['i'] for p in self.pieces if p['i'] not in taken and p['role'] != 'terrain' and self._in(p['at'])
                and p['role'] in YARD_KINDS]
        for ks, cells in self._split(rest):                       # what CA put between its blocks: fields, pens, haystacks
            roles = Counter(self.pieces[k]['role'] for k in ks)
            if len(ks) >= YARD_PIECES and len(cells) * CELL * CELL >= YARD_AREA and (roles['farm'] + roles['fence'] + roles['gate']) >= 4:
                n = len(done); done.append((ks, cells, 'yard'))
                for c in cells:
                    cell_owner.setdefault(c, n)
        plants = defaultdict(list)
        for p in self.map.plants:
            if p['grown'] is True or not self._in(p['at']):
                continue
            n = cell_owner.get(self._cell(p['at']))
            if n is not None:
                plants[n].append(p)
        made = [(ks + loose[n], kind) for n, (ks, cells, kind) in enumerate(done) if cells]
        out = [self._record(ks + loose[n], cells, plants[n], kind) for n, (ks, cells, kind) in enumerate(done) if cells]
        keep = [c for c in out if self._grounded(c)]; self.dropped = len(out) - len(keep)
        self.grouped = {k: (kind if self._grounded(c) else 'left out') for (ks, kind), c in zip(made, out) for k in ks}   # each piece cut into a cluster: its kind
        self.cell_owner = cell_owner
        for c in keep:
            self._unsupported(c)
        return keep

    def _knots(self):
        """CA's loose pieces: the props, carts, tables, sunshades, fences and farm pieces standing in the town (within
        SETTLED metres of a house) but in no cluster, in knots of pieces whose footprints come within 2 * KNOT_GAP
        metres of each other. Each knot carries its pieces in a frame turned to the nearest AI street ('u' along it),
        where it stood ('house': metres from its middle to the nearest house; 'edge': to the nearest ground a cluster
        covers), and its outline. Also the knots' props for each house of the town ([knots], rate; ([], None) without
        streets). A piece standing more than KNOT_UP metres off the ground read under it (on a roof, or on ground the
        height file doesn't hold) leaves its knot out."""
        if not self.streets:
            return [], None
        houses = [p['at'] for p in self.pieces if p['role'] == 'house' and p['box']]
        hgt = self.map.heights; ground = (lambda x, z: hgt.at(x, z)) if hgt else (lambda x, z: 0.0)
        near = lambda at: min(math.dist(at, h) for h in houses)
        ok = lambda p: p['role'] not in ('house', 'terrain') and not any(w in p['key'] for w in NOT_IN_TOWN) and self._in(p['at'])
        members = [p['i'] for p in self.pieces if p['i'] not in self.grouped and ok(p) and near(p['at']) <= SETTLED]
        out = []
        for ks, cells in self._groups(members, KNOT_GAP):
            if len(cells) * CELL * CELL > KNOT_AREA:
                continue                                        # a field or a camp left loose: not clutter to scatter
            pcs = [self.pieces[k] for k in ks]
            if any(p['follows'] == 'absolute' and abs(p['y'] - ground(*p['at'])) > KNOT_UP for p in pcs):
                continue
            pts = [(self.x0 + (c % self.w + 0.5) * CELL, self.z0 + (c // self.w + 0.5) * CELL) for c in cells]
            cx = sum(x for x, _ in pts) / len(pts); cz = sum(z for _, z in pts) / len(pts)
            best = min(((math.dist((cx, cz), _nearest((cx, cz), a, b)), a, b) for line in self.streets for a, b in zip(line, line[1:])), key=lambda q: q[0])
            _, a, b = best
            turn = (-math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))) % 360.0    # the street's way, as a frame's turn
            c, s_ = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            local = lambda x, z: ((x - cx) * c - (z - cz) * s_, (x - cx) * s_ + (z - cz) * c)
            pieces = []
            for p in pcs:
                u, w = local(*p['at'])
                pieces.append({'kind': p['kind'], 'key': p['key'], 'role': p['role'], 'u': round(u, 3), 'w': round(w, 3), 'turn': round((p['turn'] - turn) % 360.0, 3),
                               'scale': p['scale'], 'follows': p['follows'], 'above': round(p['y'] - ground(*p['at']), 3) if p['follows'] == 'absolute' else round(p['y'], 3)})
            k0 = self._cell((cx, cz)); x0, z0 = k0 % self.w, k0 // self.w; edge = None
            for r in range(0, KNOT_LOOK):
                ring = [(x0 + dx, z0 + dz) for dx in range(-r, r + 1) for dz in (-r, r)] + [(x0 + dx, z0 + dz) for dz in range(-r + 1, r) for dx in (-r, r)]
                if any(0 <= x < self.w and 0 <= z < self.h and self.cell_owner.get(z * self.w + x) is not None for x, z in ring):
                    edge = r * CELL; break
            out.append({'pieces': pieces, 'house': round(near((cx, cz)), 1), 'edge': edge if edge is not None else float(KNOT_LOOK),
                        'outline': [list(q) for q in _hull([tuple(round(v, 1) for v in local(x, z)) for x, z in pts])]})
        props = sum(1 for kn in out for p in kn['pieces'] if p['role'] != 'other')          # (a house's detail isn't a prop)
        homes = sum(1 for p in self.pieces if p['role'] == 'house' and p['box'] and MIN_SIDE <= max(p['box'][2] - p['box'][0], p['box'][3] - p['box'][1]) * p['scale'])
        return out, round(props / max(1, homes), 3)

    def _groves(self):
        """CA's hand-placed plants in no cluster, in and round the town (within GROVE_REACH metres of a house: on CA's
        Hittite towns half the hand-placed plants among the houses and nearly all round them), in groves: plants
        within GROVE_GAP metres of the next (a hedge, a stand of pines, a clump of shrubs; split again at half the gap
        while longer than GROVE_LONG). Each grove carries its plants about its middle ('u', 'w': map directions; a
        grove is turned at random when laid) and where it stood ('house': metres from its middle to the nearest house;
        'edge': to the nearest ground a cluster covers, at most KNOT_LOOK). Also the town's grove plants for each house
        ([groves], rate)."""
        houses = [p['at'] for p in self.pieces if p['role'] == 'house' and p['box']]
        homes = sum(1 for p in self.pieces if p['role'] == 'house' and p['box'] and MIN_SIDE <= max(p['box'][2] - p['box'][0], p['box'][3] - p['box'][1]) * p['scale'])
        if not houses or not homes:
            return [], None
        hash_ = defaultdict(list)
        for h in houses:
            hash_[(int(h[0] // 10), int(h[1] // 10))].append(h)
        r = int(GROVE_REACH // 10) + 1

        def near(at):
            i, j = int(at[0] // 10), int(at[1] // 10)
            return min((math.dist(at, h) for di in range(-r, r + 1) for dj in range(-r, r + 1) for h in hash_.get((i + di, j + dj), ())), default=1e9)
        loose = [p for p in self.map.plants if p['grown'] is not True and not (self._in(p['at']) and self.cell_owner.get(self._cell(p['at'])) is not None)
                 and near(p['at']) <= GROVE_REACH]

        def groups(pts, gap):
            cell = defaultdict(list)
            for n, p in enumerate(pts):
                cell[(int(p['at'][0] // gap), int(p['at'][1] // gap))].append(n)
            parent = list(range(len(pts)))
            def find(a):
                while parent[a] != a:
                    parent[a] = parent[parent[a]]; a = parent[a]
                return a
            for (i, j), ns in cell.items():
                for di in (-1, 0, 1):
                    for dj in (-1, 0, 1):
                        for a in ns:
                            for b in cell.get((i + di, j + dj), ()):
                                if a < b and math.dist(pts[a]['at'], pts[b]['at']) <= gap:
                                    parent[find(a)] = find(b)
            out = defaultdict(list)
            for n in range(len(pts)):
                out[find(n)].append(pts[n])
            return list(out.values())
        todo = [(g, GROVE_GAP) for g in groups(loose, GROVE_GAP)]; done = []
        while todo:
            g, gap = todo.pop()
            xs = [p['at'][0] for p in g]; zs = [p['at'][1] for p in g]
            if max(max(xs) - min(xs), max(zs) - min(zs)) > GROVE_LONG and gap > 0.5:
                todo += [(h, gap / 2) for h in groups(g, gap / 2)]; continue
            done.append(g)
        out = []
        for g in done:
            cx = sum(p['at'][0] for p in g) / len(g); cz = sum(p['at'][1] for p in g) / len(g)
            edge = None
            if self._in((cx, cz)):
                k0 = self._cell((cx, cz)); x0, z0 = k0 % self.w, k0 // self.w
                for rr in range(0, KNOT_LOOK):
                    ring = [(x0 + dx, z0 + dz) for dx in range(-rr, rr + 1) for dz in (-rr, rr)] + [(x0 + dx, z0 + dz) for dz in range(-rr + 1, rr) for dx in (-rr, rr)]
                    if any(0 <= x < self.w and 0 <= z < self.h and self.cell_owner.get(z * self.w + x) is not None for x, z in ring):
                        edge = rr * CELL; break
            out.append({'plants': [{'key': p['key'], 'u': round(p['at'][0] - cx, 2), 'w': round(p['at'][1] - cz, 2), 'scale': round(p['scale'], 3)} for p in g],
                        'house': round(near((cx, cz)), 1), 'edge': edge if edge is not None else float(KNOT_LOOK)})
        return out, round(sum(len(g['plants']) for g in out) / homes, 3)

    def _country(self):
        """CA's countryside round the town (COUNTRY_NEAR to COUNTRY_FAR metres from the nearest house): the mean
        weights of its 8 ground textures on ground of each steepness (COUNTRY_BINS, degrees), read every COUNTRY_STEP
        metres: {'names': the 8 textures, 'bins': [[from, to, points, [8 means, 0-1]]]}; None without its ground
        textures or heights."""
        tex = self.map.ground; hgt = self.map.heights
        houses = [p['at'] for p in self.pieces if p['role'] == 'house' and p['box']]
        if not tex or not hgt or not houses:
            return None
        hash_ = defaultdict(list)
        for h in houses:
            hash_[(int(h[0] // 50), int(h[1] // 50))].append(h)
        r = int(COUNTRY_FAR // 50) + 1
        def near(at):
            i, j = int(at[0] // 50), int(at[1] // 50)
            return min((math.dist(at, h) for di in range(-r, r + 1) for dj in range(-r, r + 1) for h in hash_.get((i + di, j + dj), ())), default=1e9)
        G = hgt.at; sums = [[0.0] * 8 for _ in COUNTRY_BINS[:-1]]; n = [0] * (len(COUNTRY_BINS) - 1)
        xs = [h[0] for h in houses]; zs = [h[1] for h in houses]; x = min(xs) - COUNTRY_FAR
        while x <= max(xs) + COUNTRY_FAR:
            z = min(zs) - COUNTRY_FAR
            while z <= max(zs) + COUNTRY_FAR:
                w = tex.weights(x, z)
                if w and sum(w) and COUNTRY_NEAR <= near((x, z)) <= COUNTRY_FAR:
                    sl = math.degrees(math.atan(math.hypot(G(x + 4, z) - G(x - 4, z), G(x, z + 4) - G(x, z - 4)) / 8.0))
                    if sl < COUNTRY_BINS[-1] and abs(G(x + 4, z) - G(x - 4, z)) < 15:      # (not across a hole in the height file)
                        b = max(i for i, v in enumerate(COUNTRY_BINS[:-1]) if sl >= v); t = sum(w)
                        for k in range(8):
                            sums[b][k] += w[k] / t
                        n[b] += 1
                z += COUNTRY_STEP
            x += COUNTRY_STEP
        if not sum(n):
            return None
        return {'names': list(tex.names), 'bins': [[COUNTRY_BINS[b], COUNTRY_BINS[b + 1], n[b], [round(v / n[b], 4) for v in sums[b]] if n[b] else None] for b in range(len(n))]}

    @staticmethod
    def _unsupported(c):
        """Leaves out a cluster's pieces that stood on something it doesn't hold: a piece more than UP metres above
        the ground (a basket on a roof, a sunshade on a terrace) with no house or wall of the cluster within
        SUPPORT metres (that house fell in another cluster, or in one left out)."""
        holds = [(p['u'], p['w']) for p in c['pieces'] if p['role'] in ('house', 'wall', 'gate', 'tower', 'palace', 'temple', 'monument')]
        before = len(c['pieces'])
        c['pieces'] = [p for p in c['pieces'] if not (p['follows'] == 'absolute' and p['above'] > UP
                       and not any(math.hypot(p['u'] - u, p['w'] - w) <= SUPPORT for u, w in holds))]
        if len(c['pieces']) != before:
            c['roles'] = dict(Counter(o['role'] for o in c['pieces']))

    @staticmethod
    def _grounded(c):
        """Whether a cluster's pieces stand on the ground read under them. Some of CA's smaller tiles hold, in
        places, only a flat placeholder at sea level in their height file while CA's pieces stand tens of metres
        higher (the ground there comes from elsewhere); a cluster cut there would float."""
        ups = sorted(p['above'] for p in c['pieces'] if p['follows'] == 'absolute' and p['role'] in STANDING)
        if not ups:
            return True
        return ups[len(ups) // 10] <= LIFT and sum(1 for v in ups if v > HIGH) <= HIGH_SHARE * len(ups)

    def _strips(self):
        """CA's street ground in strips (see the module's notes), or None without streets or ground textures."""
        tex = self.map.ground
        if not tex or not self.streets:
            return None
        dirty = [i for i, n in enumerate(tex.names) if any(w in n.lower() for w in ('rock', 'forest', 'cliff'))]
        grassy = [i for i, n in enumerate(tex.names) if 'grass' in n.lower()]
        na, nt = int(STRIP_LEN / PROFILE) + 1, int(2 * STRIP_HALF / PROFILE) + 1; out = []
        for line in self.streets:
            cum = [0.0]
            for a, b in zip(line, line[1:]):
                cum.append(cum[-1] + math.dist(a, b))
            def at(s):
                k = max(0, min(len(line) - 2, next((i for i in range(len(cum) - 1) if cum[i + 1] >= s), len(cum) - 2)))
                a, b = line[k], line[k + 1]; L = (cum[k + 1] - cum[k]) or 1.0; f = (s - cum[k]) / L
                return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f), ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            s0 = 0.0
            while s0 + STRIP_LEN <= cum[-1]:
                buf = bytearray(); stain = 0; ok = True; mid = [0, 0]
                for ia in range(na):
                    (x, z), (dx, dz) = at(s0 + ia * PROFILE); nx, nz = -dz, dx
                    for it in range(nt):
                        t = -STRIP_HALF + it * PROFILE; w = tex.weights(x + nx * t, z + nz * t)
                        if w is None:
                            ok = False; break
                        buf += bytes(w); stain += sum(w[i] for i in dirty)
                        if abs(t) <= STRIP_MID:
                            mid[0] += sum(w[i] for i in grassy); mid[1] += sum(w)
                    if not ok:
                        break
                if ok and stain / (na * nt) <= STRIP_DIRTY and mid[0] <= STRIP_GRASS * max(1, mid[1]):
                    out.append(base64.b64encode(zlib.compress(bytes(buf), 9)).decode('ascii'))
                s0 += STRIP_EVERY
        if len(out) > MAX_STRIPS:                                # an even spread over the town's streets
            out = [out[int(i * len(out) / MAX_STRIPS)] for i in range(MAX_STRIPS)]
        return {'names': tex.names, 'step': PROFILE, 'len': STRIP_LEN, 'half': STRIP_HALF, 'strips': out} if out else None

    def _in(self, at):
        return 0 <= at[0] - self.x0 < self.w * CELL and 0 <= at[1] - self.z0 < self.h * CELL

    def _cell(self, at):
        return int((at[1] - self.z0) / CELL) * self.w + int((at[0] - self.x0) / CELL)

    # ---- a cluster in its own frame ----
    def _record(self, ks, cells, plants, kind='houses'):
        pts = [(self.x0 + (c % self.w + 0.5) * CELL, self.z0 + (c // self.w + 0.5) * CELL) for c in cells]
        n = len(pts); cx = sum(x for x, _ in pts) / n; cz = sum(z for _, z in pts) / n
        sxx = sum((x - cx) ** 2 for x, _ in pts) / n; szz = sum((z - cz) ** 2 for _, z in pts) / n; sxz = sum((x - cx) * (z - cz) for x, z in pts) / n
        ang = 0.5 * math.atan2(2 * sxz, sxx - szz)                         # the long axis, as a map direction
        turn = (-math.degrees(ang)) % 360.0                                 # the frame's turn, as battlemap_town.footprint writes turns
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        def local(x, z):
            dx, dz = x - cx, z - cz
            return dx * c - dz * s, dx * s + dz * c
        hgt = self.map.heights
        ground = (lambda x, z: hgt.at(x, z)) if hgt else (lambda x, z: 0.0)
        g0 = ground(cx, cz)
        out = []
        for k in ks:
            p = self.pieces[k]; u, w = local(*p['at']); g = ground(*p['at'])
            out.append({'kind': p['kind'], 'key': p['key'], 'role': p['role'], 'u': round(u, 3), 'w': round(w, 3),
                        'turn': round((p['turn'] - turn) % 360.0, 3), 'scale': p['scale'], 'follows': p['follows'],
                        'above': round(p['y'] - g, 3) if p['follows'] == 'absolute' else round(p['y'], 3)})
        us = [local(x, z) for x, z in pts]
        flora = []
        for p in plants:
            u, w = local(*p['at'])
            flora.append({'key': p['key'], 'u': round(u, 3), 'w': round(w, 3), 'scale': round(p['scale'], 3)})
        ext = [min(a for a, _ in us), min(b for _, b in us), max(a for a, _ in us), max(b for _, b in us)]
        mask = sorted({(int(math.floor(a / PROFILE + 0.5)), int(math.floor(b / PROFILE + 0.5))) for a, b in us})   # the ground it covers, every 2 m
        gs = [ground(x, z) for x, z in pts[::max(1, n // 200)]]
        roles = Counter(o['role'] for o in out)
        street = None
        if self.streets:
            hull = _hull([(round(x, 1), round(y, 1)) for x, y in us])
            c2, s2 = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            ring = [(cx + u * c2 + w * s2, cz - u * s2 + w * c2) for u, w in hull]       # the outline in the map
            best = None
            for line in self.streets:
                for a, b in zip(line, line[1:] + line[:1]):
                    for h in ring:
                        q = _nearest(h, a, b); d = math.dist(q, h)
                        if best is None or d < best[0]:
                            best = (d, q, a, b)
            if best:
                d, q, a, b = best; qu, qw = local(*q); au, aw = local(*a); bu, bw = local(*b)
                street = {'toward': round(math.degrees(math.atan2(qw, qu)) % 360.0, 1), 'gap': round(0.0 if _inside((qu, qw), hull) else d, 1),
                          'along': round(math.degrees(math.atan2(bw - aw, bu - au)) % 180.0, 1)}
        prof = None
        if hgt:
            u0, w0 = math.floor(ext[0] / PROFILE) * PROFILE, math.floor(ext[1] / PROFILE) * PROFILE
            nu, nw = int((ext[2] - u0) / PROFILE) + 2, int((ext[3] - w0) / PROFILE) + 2; ci, si = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            vals = [round(ground(cx + (u0 + i * PROFILE) * ci + (w0 + j * PROFILE) * si, cz - (u0 + i * PROFILE) * si + (w0 + j * PROFILE) * ci) - g0, 2)
                    for j in range(nw) for i in range(nu)]
            prof = {'step': PROFILE, 'u0': u0, 'w0': w0, 'nu': nu, 'nw': nw, 'h': vals}
        gr = None; tex = self.map.ground
        if tex:                                                             # CA's ground textures under it and round it
            u0, w0 = math.floor((ext[0] - GROUND_REACH) / PROFILE) * PROFILE, math.floor((ext[1] - GROUND_REACH) / PROFILE) * PROFILE
            nu, nw = int((ext[2] + GROUND_REACH - u0) / PROFILE) + 2, int((ext[3] + GROUND_REACH - w0) / PROFILE) + 2
            ci, si = math.cos(math.radians(turn)), math.sin(math.radians(turn)); buf = bytearray()
            for j in range(nw):
                for i in range(nu):
                    u, w = u0 + i * PROFILE, w0 + j * PROFILE
                    buf += bytes(tex.weights(cx + u * ci + w * si, cz - u * si + w * ci) or (0,) * 8)
            gr = {'names': tex.names, 'step': PROFILE, 'u0': u0, 'w0': w0, 'nu': nu, 'nw': nw, 'w': base64.b64encode(zlib.compress(bytes(buf), 9)).decode('ascii')}
        return {'town': self.name, 'kind': kind, 'profile': prof, 'ground_textures': gr, 'street': street, 'centre': [round(cx, 2), round(cz, 2)], 'turn': round(turn, 3), 'area': round(n * CELL * CELL, 1),
                'extent': [round(v, 2) for v in ext], 'rise': round(max(gs) - min(gs), 2), 'ground': round(g0, 2),
                'roles': dict(roles), 'cultures': dict(Counter(bcat.culture_of_asset(o['key']) or 'shared' for o in out if o['role'] == 'house')),
                'pieces': out, 'plants': flora, 'outline': _hull([(round(a, 1), round(b, 1)) for a, b in us]), 'mask': [list(m) for m in mask]}


def _nearest(p, a, b):
    ax, az = a; bx, bz = b; dx, dz = bx - ax, bz - az; L = dx * dx + dz * dz
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - az) * dz) / L))
    return (ax + t * dx, az + t * dz)


def _inside(p, poly):
    x, z = p; hit = False; n = len(poly)
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
            hit = not hit
    return hit


def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return [list(p) for p in pts]
    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h
    lo = half(pts); up = half(reversed(pts))
    return [list(p) for p in lo[:-1] + up[:-1]]


def profile_at(prof, u, w):
    """CA's ground under a cluster at a point of its frame, relative to its middle (bilinear; clamped to the grid)."""
    step, nu, nw, vals = prof['step'], prof['nu'], prof['nw'], prof['h']
    fu = min(nu - 1.001, max(0.0, (u - prof['u0']) / step)); fw = min(nw - 1.001, max(0.0, (w - prof['w0']) / step))
    i, j = int(fu), int(fw); fu -= i; fw -= j; k = j * nu + i
    return vals[k] * (1 - fu) * (1 - fw) + vals[k + 1] * fu * (1 - fw) + vals[k + nu] * (1 - fu) * fw + vals[k + nu + 1] * fu * fw


def edge_points(cluster, n=2):
    """Points round a cluster's outline in its frame: its corners and n-1 between each two."""
    ring = cluster['outline']; out = []
    for a, b in zip(ring, ring[1:] + ring[:1]):
        for t in range(n):
            out.append((a[0] + (b[0] - a[0]) * t / n, a[1] + (b[1] - a[1]) * t / n))
    return out


def place(cluster, at, turn):
    """Where a cluster's pieces land when its frame is set at 'at', turned 'turn': [(piece, x, z, turn)]."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn)); x, z = at
    return [(p, x + p['u'] * c + p['w'] * s, z - p['u'] * s + p['w'] * c, (p['turn'] + turn) % 360.0) for p in cluster['pieces']]


# ---- the library ------------------------------------------------------------------------------------------
def mine(folders=None, catalogue=None, log=print):
    cat = catalogue or bcat.load(); towns = []
    for f in folders or bcm.towns():
        try:
            t = Town(f, cat)
        except NoHouses as e:
            log(f'{os.path.basename(f)}: skipped ({e})'); continue
        except Exception as e:                       # one unreadable town doesn't stop the rest
            log(f'{os.path.basename(f)}: not read ({type(e).__name__}: {e})'); continue
        towns.append({'name': t.name, 'set': t.set, 'culture': t.culture, 'size': [t.map.W, t.map.H], 'clusters': t.clusters, 'street_ground': t.street_ground,
                      'cliffs': t.cliffs, 'loose': t.loose, 'loose_rate': t.loose_rate, 'groves': t.groves, 'grove_rate': t.grove_rate, 'country': t.country})
        log(f"{t.name}: {t.culture or 'culture not known'}, {len(t.clusters)} clusters, {len(t.loose)} loose knots, {len(t.groves)} groves" + (f" ({t.dropped} left out: not on the ground read under them)" if t.dropped else ''))
    return {'version': VERSION, 'gap': GAP, 'towns': towns}


def save(lib, path=FILE):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(lib, f, separators=(',', ':'))


def load(path=FILE):
    with open(path, encoding='utf-8') as f:
        lib = json.load(f)
    if lib.get('version') != VERSION:
        raise ValueError(f"{path} was made by another version: run 'py battlemap_patterns.py' again")
    return lib


def review(lib, path=REVIEW, catalogue=None, per_town=None):
    """A page drawing every town's clusters (each piece's footprint, coloured by role) and a table of them."""
    cat = catalogue or bcat.load(); fb = cat.data['footprints']['buildings']; fp = cat.data['footprints']['prefabs']
    col = {'house': '#8a5a3c', 'fence': '#3b6db3', 'wall': '#333', 'gate': '#b3261e', 'prop': '#111', 'farm': '#c49a1d', 'other': '#888'}
    esc = html.escape; h = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>CA town clusters</title><style>'
                            'body{font:14px/1.4 system-ui,sans-serif;margin:20px;background:#f6f3ec;color:#222}h2{margin:28px 0 6px;font-size:17px}'
                            '.g{display:flex;flex-wrap:wrap;gap:8px}.c{background:#fff;border:1px solid #ccc;padding:4px;font-size:11px;width:180px}'
                            'svg{display:block}</style></head><body><h1>CA town clusters</h1>',
                            f'<p>{sum(len(t["clusters"]) for t in lib["towns"])} clusters from {len(lib["towns"])} towns. Each drawing is one cluster in its own frame '
                            '(long side across), 1 px = 0.5 m at most. Brown: houses; blue: fences; black: walls; red: gates; yellow: farm; dark dots: props; green: plants.</p>']
    for t in lib['towns']:
        cs = sorted(t['clusters'], key=lambda c: -c['area'])[:per_town] if per_town else sorted(t['clusters'], key=lambda c: -c['area'])
        h.append(f'<h2>{esc(t["name"])} · {esc(t["culture"] or "?")} · {len(t["clusters"])} clusters</h2><div class="g">')
        for c in cs:
            x0, z0, x1, z1 = c['extent']; m = 4.0; vb = f'{x0 - m:.1f} {z0 - m:.1f} {x1 - x0 + 2 * m:.1f} {z1 - z0 + 2 * m:.1f}'
            s = [f'<div class="c"><svg viewBox="{vb}" width="170" height="{170 * (z1 - z0 + 2 * m) / max(1, x1 - x0 + 2 * m):.0f}">',
                 f'<polygon points="{" ".join(f"{a},{b}" for a, b in c["outline"])}" fill="#eee8d8"/>']
            for p in c['pieces']:
                box = (fb.get(p['key']) or [None])[:4] if p['kind'] == 'building' else (fp.get(p['key']) or {}).get('box')
                if box and None not in box and p['role'] != 'prop':
                    poly = btown.footprint(box, (p['u'], p['w']), p['turn'])
                    s.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in poly)}" fill="{col.get(p["role"], "#888")}" opacity="0.8"/>')
                else:
                    s.append(f'<circle cx="{p["u"]:.1f}" cy="{p["w"]:.1f}" r="0.6" fill="{col.get(p["role"], "#888")}"/>')
            for p in c['plants']:
                s.append(f'<circle cx="{p["u"]:.1f}" cy="{p["w"]:.1f}" r="1" fill="#3a8a3a" opacity="0.7"/>')
            r = c['roles']
            s.append(f'</svg>{c["area"]:.0f} m², {r.get("house", 0)} house pieces, {r.get("fence", 0)} fence, {len(c["plants"])} plants, rise {c["rise"]:.1f} m</div>')
            h.append(''.join(s))
        h.append('</div>')
    h.append('</body></html>')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(h))
    return path


if __name__ == '__main__':
    lib = mine(sys.argv[1:] or None)
    save(lib); print(f'Written: {FILE}')
    print(f'Review page: {review(lib)}')
