"""The map model: the one description of a battle map that every stage of the generator reads and writes.

  fields    rasters, one value every 8 m: height, water, wetness, a mask per cover (trees, scrub, stones) and per
            material (rock, mud, sand...; which ones depends on the climate, see the catalogue)
  paths     drawn lines: river, street, wall, cliff, ambush path
  objects   placed things: building, prefab, rock, landmark
  areas     polygons with a purpose: site, block, lot, zone, no-go, capture point
  battles   one per catchment
  claims    who owns which ground, and what the owner needs of it
  log       every change, in order

Nothing changes the model except apply(): a change is an operation, a small record like
{"op": "ridge", "path": [[400, 300], [1500, 700]], "height": 30, "width": 300}, applied under a stage's name and
written to the log. The same log, replayed, gives the same model: each stage draws its chance from its own stream
(seed / stage / how many operations that stage has applied), so a change in one stage doesn't reshuffle another.
A person's edits to a stage go under 'hand:<stage>' and have their own stream too.

Stages don't call each other. A stage that needs something of the ground posts a claim (a settlement site: level,
no trees; a deployment zone: no steeper than 7 degrees), and later stages read the claims.

A building or prefab can only be placed on a map of its own culture (or be one of the shared pieces CA's own town
of that culture mixes in): each culture has its own assets. The exception is a piece borrowed with one of CA's own
clusters of that culture (battlemap_patterns), which may hold what CA itself mixed in. Standard library only.
"""
import copy, json, random, struct, zlib
from array import array
from collections import Counter

import battlemap_paint as bp

VERSION = 1
STAGES = ('terrain', 'water', 'sites', 'conform', 'settlement', 'ground', 'cover', 'logic')
PATH_KINDS = ('river', 'stream', 'road', 'street', 'wall', 'cliff', 'ambush_path', 'track')
OBJECT_KINDS = ('building', 'prefab', 'rock', 'landmark', 'plant')
AREA_KINDS = ('site', 'block', 'lot', 'square', 'field', 'zone', 'nogo', 'capture', 'playable', 'reserved', 'terrace')
BATTLE_KINDS = ('field', 'ambush', 'settlement', 'unfortified', 'sally', 'relief')
# what a claim may ask of its ground
NEEDS = {'max_slope': 'no steeper than this many degrees', 'level': 'one height throughout (true), or a height in metres',
         'clear': 'covers kept off it (a list: trees, scrub, stones)', 'no_objects': 'no buildings or rocks on it', 'dry': 'no water or mud on it',
         'bare': 'laid with plain ground whose texture grows no grass (a town\'s squares)'}
DEFAULT_LAYERS = bp.MASKS


class OpError(ValueError):
    pass


def _pts(v, what):
    try:
        out = [[float(p[0]), float(p[1])] for p in v]
    except Exception:
        raise OpError(f'{what}: needs a list of [x, z] points')
    return out


class MapModel:
    def __init__(self, cols, rows, seed, climate, culture=None, catalogue=None, cell=8.0, name=''):
        self.name, self.climate, self.culture, self.catalogue = name, climate, culture, catalogue
        self.fields = bp.Painting(cols, rows, cell, seed)
        if catalogue is not None:
            self.fields.allowed = tuple(n for n in catalogue.layers(climate) if n != 'height')
            if culture is not None:
                catalogue.culture(culture)                      # a culture the catalogue doesn't know is refused here
        self.cols, self.rows, self.seed, self.W, self.H = self.fields.cols, self.fields.rows, self.fields.seed, self.fields.W, self.fields.H
        self.paths, self.objects, self.areas, self.claims, self.battles = {}, {}, {}, {}, {}
        self.log = []
        self._count = Counter(); self._ids = Counter()

    # ---- changing ----
    def apply(self, op, stage='hand'):
        """Applies one operation under a stage's name and logs it. Returns the id of what it made, if it made a thing."""
        if not isinstance(op, dict) or 'op' not in op:
            raise OpError(f'an operation is a record with an "op" (got {op!r})')
        if stage not in STAGES and not (stage.startswith('hand') and (stage == 'hand' or stage[5:] in STAGES)):
            raise OpError(f"no stage called '{stage}' (stages: {', '.join(STAGES)}; a person's edits: hand:<stage>)")
        try:
            op = json.loads(json.dumps(op))                     # a plain record: lists and numbers only, as it will be saved
        except (TypeError, ValueError):
            raise OpError(f"operation '{op.get('op')}': holds something that can't be saved (use numbers, text and lists)")
        name = op['op']
        rng = random.Random(f"{self.seed}/{stage}/{self._count[stage]}/{op.get('seed', 0)}")
        args = {k: v for k, v in op.items() if k not in ('op', 'seed', 'note')}
        made = None
        try:
            if name in bp.Painting.brushes():
                self.fields.brush(name, rng, **args)
            else:
                fn = getattr(self, '_op_' + str(name), None)
                if fn is None:
                    raise OpError(f"no operation called '{name}' (operations: {', '.join(self.operations())})")
                try:
                    made = fn(stage, **args)
                except TypeError as e:
                    raise OpError(f"operation '{name}': {e}")
        except ValueError as e:
            raise OpError(str(e)) if not isinstance(e, OpError) else e
        if made is not None:
            op['id'] = made                                      # the log names what was made, so a replay makes the same ids
        self._count[stage] += 1; self.log.append({'stage': stage, 'op': op})
        return made

    def run(self, ops, stage):
        return [self.apply(o, stage) for o in ops]

    @classmethod
    def operations(cls):
        return sorted(bp.Painting.brushes() + [n[4:] for n in dir(cls) if n.startswith('_op_')])

    def _new_id(self, stage, kind, given, store):
        if given is not None:
            if given in store:
                raise OpError(f"there is already a {kind} with the id '{given}'")
            return str(given)
        while True:
            self._ids[(stage, kind)] += 1; i = f'{stage}/{kind}{self._ids[(stage, kind)]}'
            if i not in store:
                return i

    def _op_path(self, stage, kind, points, width=None, id=None, **attrs):
        if kind not in PATH_KINDS:
            raise OpError(f"no kind of path called '{kind}' (kinds: {', '.join(PATH_KINDS)})")
        pts = _pts(points, f'path {kind}')
        if len(pts) < 2:
            raise OpError(f'path {kind}: needs at least two points')
        i = self._new_id(stage, kind, id, self.paths)
        self.paths[i] = dict(attrs, kind=kind, points=pts, width=width, by=stage); return i

    def _op_area(self, stage, kind, polygon, id=None, **attrs):
        if kind not in AREA_KINDS:
            raise OpError(f"no kind of area called '{kind}' (kinds: {', '.join(AREA_KINDS)})")
        poly = _pts(polygon, f'area {kind}')
        if len(poly) < 3:
            raise OpError(f'area {kind}: needs at least three points')
        i = self._new_id(stage, kind, id, self.areas)
        self.areas[i] = dict(attrs, kind=kind, polygon=poly, by=stage); return i

    def _op_object(self, stage, kind, key, at, turn=0.0, scale=1.0, id=None, **attrs):
        if kind not in OBJECT_KINDS:
            raise OpError(f"no kind of object called '{kind}' (kinds: {', '.join(OBJECT_KINDS)})")
        if kind in ('building', 'prefab') and self.catalogue is not None and not attrs.get('borrowed'):   # borrowed: part of a cluster CA itself built, with what CA mixed into it
            if self.culture is None:
                raise OpError(f"{key}: this map has no culture, so nothing can be built on it")
            if not self.catalogue.owns(self.culture, key):
                import battlemap_catalogue as bcat
                whose = bcat.culture_of_asset(key)
                raise OpError(f"{key} is not one of the {self.culture} culture's pieces" + (f" (it is {whose}'s)" if whose else '') + ': each culture builds with its own')
        i = self._new_id(stage, kind, id, self.objects)
        self.objects[i] = dict(attrs, kind=kind, key=str(key), at=[float(at[0]), float(at[1])], turn=float(turn), scale=float(scale), by=stage); return i

    def _op_claim(self, stage, owner, polygon, needs=None, id=None):
        poly = _pts(polygon, f'claim by {owner}')
        if len(poly) < 3:
            raise OpError(f'claim by {owner}: needs at least three points')
        needs = dict(needs or {})
        for k in needs:
            if k not in NEEDS:
                raise OpError(f"a claim can't ask for '{k}' (it can ask for: {', '.join(NEEDS)})")
        i = self._new_id(stage, 'claim', id, self.claims)
        self.claims[i] = {'owner': str(owner), 'polygon': poly, 'needs': needs, 'by': stage}; return i

    def _op_battle(self, stage, catchment, kind, centre, size=1024.0, sides=(), hills=(), id=None, **attrs):
        if kind not in BATTLE_KINDS:
            raise OpError(f"no kind of battle called '{kind}' (kinds: {', '.join(BATTLE_KINDS)})")
        if catchment in self.battles:
            raise OpError(f"there is already a battle in '{catchment}'")
        self.battles[catchment] = dict(attrs, kind=kind, catchment=catchment, centre=[float(centre[0]), float(centre[1])], size=float(size),
                                       sides=copy.deepcopy(list(sides)), hills=copy.deepcopy(list(hills)), by=stage)
        return catchment

    def _op_remove(self, stage, what, id):
        store = {'path': self.paths, 'area': self.areas, 'object': self.objects, 'claim': self.claims, 'battle': self.battles}.get(what)
        if store is None:
            raise OpError(f"remove: no kind of thing called '{what}' (path, area, object, claim, battle)")
        if id not in store:
            raise OpError(f"remove: no {what} with the id '{id}'")
        del store[id]

    # ---- asking ----
    def cells(self, polygon):
        return self.fields.cells_in(polygon)

    def claims_at(self, x, z):
        """The claims covering a point: [(id, claim)]."""
        return [(i, c) for i, c in self.claims.items() if bp._inside(x, z, c['polygon'])]

    def claimed_cells(self, need=None, value=None, ignore=()):
        """Grid indices under claims: all of them, or only those asking for a need (and, for 'clear', a given cover)."""
        out = set()
        for i, c in self.claims.items():
            if i in ignore or c['owner'] in ignore:
                continue
            if need is not None:
                if need not in c['needs'] or (value is not None and value not in (c['needs'][need] if isinstance(c['needs'][need], (list, tuple)) else [c['needs'][need]])):
                    continue
            out.update(self.cells(c['polygon']))
        return out

    def free(self, polygon, ignore=()):
        """Whether no claim (other than those ignored, by id or owner) covers any of a polygon."""
        want = set(self.cells(polygon))
        return not (want & self.claimed_cells(ignore=ignore))

    def of(self, store, kind):
        """The things of one kind in paths, objects or areas: [(id, record)]."""
        return [(i, r) for i, r in getattr(self, store).items() if r['kind'] == kind]

    def summary(self):
        return (f"{self.name or 'map'}: {self.cols} x {self.rows}, {self.climate}" + (f", {self.culture}" if self.culture else '') + f"; {len(self.log)} operations; "
                f"{len(self.paths)} paths, {len(self.objects)} objects, {len(self.areas)} areas, {len(self.claims)} claims, {len(self.battles)} battles")

    # ---- copying, saving ----
    def copy(self):
        m = MapModel.__new__(MapModel)
        m.__dict__.update({k: copy.deepcopy(v) for k, v in self.__dict__.items() if k not in ('fields', 'catalogue')})
        m.catalogue = self.catalogue
        f = bp.Painting(self.cols, self.rows, self.fields.cell, self.seed); f.allowed = self.fields.allowed
        f.layers = {k: array('f', v) for k, v in self.fields.layers.items()}; m.fields = f
        return m

    def _head(self):
        return {'version': VERSION, 'name': self.name, 'cols': self.cols, 'rows': self.rows, 'cell': self.fields.cell, 'seed': self.seed, 'climate': self.climate,
                'culture': self.culture, 'paths': self.paths, 'objects': self.objects, 'areas': self.areas, 'claims': self.claims, 'battles': self.battles,
                'log': self.log, 'count': dict(self._count), 'ids': [[k[0], k[1], v] for k, v in self._ids.items()], 'layers': sorted(self.fields.layers)}

    def save(self, path):
        hb = json.dumps(self._head()).encode('utf-8')
        body = b''.join(self.fields.layers[n].tobytes() for n in sorted(self.fields.layers))
        with open(path, 'wb') as f:
            f.write(b'PHMAP001' + struct.pack('<I', len(hb)) + hb + zlib.compress(body, 6))

    @classmethod
    def load(cls, path, catalogue=None):
        with open(path, 'rb') as f:
            d = f.read()
        if d[:8] != b'PHMAP001':
            raise ValueError(f'{path}: not a saved map model')
        n = struct.unpack('<I', d[8:12])[0]; h = json.loads(d[12:12 + n]); body = zlib.decompress(d[12 + n:])
        if h['version'] != VERSION:
            raise ValueError(f"{path}: saved by version {h['version']} of the model; this is version {VERSION}")
        m = cls(h['cols'], h['rows'], h['seed'], h['climate'], h['culture'], catalogue, h['cell'], h['name']); size = 4 * m.fields.w * m.fields.h
        for i, name in enumerate(h['layers']):
            a = array('f'); a.frombytes(body[i * size:(i + 1) * size]); m.fields.layers[name] = a
        m.paths, m.objects, m.areas, m.claims, m.battles, m.log = h['paths'], h['objects'], h['areas'], h['claims'], h['battles'], h['log']
        m._count = Counter(h['count']); m._ids = Counter({(a, b): v for a, b, v in h['ids']})
        return m

    @classmethod
    def replay(cls, cols, rows, seed, climate, culture, log, catalogue=None, cell=8.0, name=''):
        """The model a log gives."""
        m = cls(cols, rows, seed, climate, culture, catalogue, cell, name)
        for e in log:
            m.apply(e['op'], e['stage'])
        return m

    def same_as(self, other):
        """Whether two models hold the same map (used by tests and by the runner to skip unchanged work)."""
        a, b = self._head(), other._head()
        a.pop('ids'); b.pop('ids')                               # counters for naming new things; a replay is told the names
        return a == b and all(self.fields.layers[n] == other.fields.layers[n] for n in self.fields.layers)
