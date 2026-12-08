"""Reads a battle map's Terry source (the Assembly Kit's raw_data/terrain/tiles/battle/<set>/<map>/ folder).

A map is a project file (<map>.terry) that lists its layers and terrain images, and one <map>.<id>.layer file per
layer. A layer holds entities: buildings, vegetation, prefabs and the battle logic (deployment zones, no-go regions,
capture locations, AI hints, the siege AI graph). Every entity has components (ECBuilding, ECAIHint...), usually a
transform, and for logic a 2D shape: a rectangle or a polyline. An entity can sit under a parent (the layer's
"Transform" associations); its transform is then relative to the parent's.

A shape is a rectangle, a circle or a polyline. Shapes are returned in map metres as (x, z) points: x to the east, z as the file has it. Standard library only.
"""
import math, os, re
import xml.etree.ElementTree as ET

LOGIC = ('ECPlayableArea', 'ECDeploymentZone', 'ECDeploymentZoneRegion', 'ECNoGoRegion', 'ECGoRegion', 'ECCaptureLocation',
         'ECAIHint', 'ECAISeparator', 'ECSiegeAINode', 'ECSiegeAIEdge', 'ECSiegeAIBoundary', 'ECBattlefieldZone')
ART = ('ECBuilding', 'ECVegetation', 'ECPrefab', 'ECPropMesh', 'ECDecal', 'ECCompositeScene', 'ECRiver', 'ECVFX', 'ECPointLight',
       'ECSoundMarker')


def _floats(s, n):
    v = [float(x) for x in (s or '').split()]
    return v + [0.0] * (n - len(v))


class Entity:
    __slots__ = ('id', 'name', 'kind', 'comps', 'pos', 'rot', 'scale', 'rect', 'circle', 'poly', 'closed', 'parent', 'layer', '_world')

    def __init__(self, el, layer):
        self.id, self.name, self.layer = el.get('id'), el.get('name') or '', layer
        self.comps = {c.tag: dict(c.attrib) for c in el}
        self.kind = next((c.tag for c in el if c.tag.startswith('EC')), '?')
        t = el.find('ECTransform')
        self.pos = _floats(t.get('position'), 3) if t is not None else None
        self.rot = _floats(t.get('rotation'), 3) if t is not None else [0.0, 0.0, 0.0]
        self.scale = _floats(t.get('scale'), 3) if t is not None else [1.0, 1.0, 1.0]
        r = el.find('ECRectangle')
        self.rect = (float(r.get('width')), float(r.get('height'))) if r is not None else None
        c = el.find('ECCircle')
        self.circle = float(c.get('radius')) if c is not None else None
        self.poly, self.closed = None, False
        pl = el.find('ECPolyline/polyline')
        if pl is not None:
            self.poly = [(float(p.get('x')), float(p.get('y'))) for p in pl.findall('point')]
            self.closed = pl.get('closed') == 'true'
        self.parent, self._world = None, None

    def attr(self, comp, name, default=None):
        return self.comps.get(comp, {}).get(name, default)

    # ---- placement in the map ----
    def _matrix(self):
        """(a, b, c, d, tx, tz): local (x, y) -> map (x, z), with the parents' transforms applied."""
        if self.pos is None:
            m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        else:
            a = math.radians(self.rot[1]); cs, sn = math.cos(a), math.sin(a)
            sx, sz = self.scale[0], self.scale[2]
            m = (cs * sx, sn * sz, -sn * sx, cs * sz, self.pos[0], self.pos[2])   # yaw about the vertical axis
        if self.parent is not None:
            p = self.parent._matrix()
            m = (p[0] * m[0] + p[1] * m[2], p[0] * m[1] + p[1] * m[3], p[2] * m[0] + p[3] * m[2], p[2] * m[1] + p[3] * m[3],
                 p[0] * m[4] + p[1] * m[5] + p[4], p[2] * m[4] + p[3] * m[5] + p[5])
        return m

    def at(self):
        """Its position in the map (x, z)."""
        m = self._matrix(); return (m[4], m[5])

    def shape(self):
        """Its 2D shape in the map as [(x, z)], or None. A rectangle is centred on the entity."""
        if self._world is None:
            if self.rect:
                w, h = self.rect; pts = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
            elif self.circle:
                pts = [(self.circle * math.cos(i * math.pi / 12), self.circle * math.sin(i * math.pi / 12)) for i in range(24)]
            elif self.poly:
                pts = self.poly
            else:
                return None
            m = self._matrix()
            self._world = [(m[0] * x + m[1] * y + m[4], m[2] * x + m[3] * y + m[5]) for x, y in pts]
        return self._world

    def is_area(self):
        return bool(self.rect or self.circle) or (self.closed and self.poly and len(self.poly) >= 3)


class BattleMap:
    def __init__(self, folder, art=True):
        """art=False skips the art layers' entities (tens of thousands) unless they sit in a layer with logic."""
        self.folder = folder
        terry = [f for f in os.listdir(folder) if f.endswith('.terry')]
        if not terry:
            raise ValueError(f'no .terry project file in {folder}')
        self.name = terry[0][:-6]
        root = ET.parse(os.path.join(folder, terry[0])).getroot()
        d = root.find(".//pc[@type='QTU::ProjectTile']/data")
        self.is_tile = d is not None
        self.cols, self.rows = (int(x) for x in d.get('size').split('x')) if d is not None else (0, 0)
        self.settings = dict(d.find('data').attrib) if d is not None and d.find('data') is not None else {}
        self.layers = [(e.get('id'), e.get('name') or '') for e in root.findall(".//pc[@type='QTU::Scene']/data/entity")]
        self.images = {}       # kind -> [(layer id, layer name, size)]
        for tm in root.findall(".//pc[@type='QTU::TerrainMap']"):
            dd = tm.find('data')
            self.images[dd.get('type')] = {'size': dd.get('size'), 'layers': [(x.find('data').get('id'), x.find('data').get('name'))
                                                                            for x in tm.findall("pc[@type='QTU::TerrainMapLayer']")]}
        self.entities, self.problems, self.repeated_art_ids = {}, [], 0
        for lid, lname in self.layers:
            p = os.path.join(folder, f'{self.name}.{lid}.layer')
            if not os.path.exists(p):
                self.problems.append(f"layer '{lname}' ({lid}) is listed in the project but its file is missing")
                continue
            self._read_layer(p, lname, art)

    def _read_layer(self, path, lname, art):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError as e:
            self.problems.append(f"layer '{lname}': not valid XML ({e})"); return
        ents = {}
        for el in root.find('entities') if root.find('entities') is not None else []:
            kind = next((c.tag for c in el if c.tag.startswith('EC')), '?')
            if not art and kind in ART:
                continue
            e = Entity(el, lname)
            twin = self.entities.get(e.id) or ents.get(e.id)
            if twin is not None:
                if e.kind in LOGIC or twin.kind in LOGIC or e.kind == 'ECLayer' or twin.kind == 'ECLayer':
                    self.problems.append(f"layer '{lname}': the id {e.id} is used twice")
                else:
                    self.repeated_art_ids += 1     # CA's own Memphis has 23 of these among its buildings and plants
            ents[e.id] = e
        tr = root.find('associations/Transform')
        for fr in tr if tr is not None else []:
            par = ents.get(fr.get('id'))
            for to in fr:
                ch = ents.get(to.get('id'))
                if ch is not None and par is not None:
                    ch.parent = par
        lg = root.find('associations/Logical')
        self.logical = getattr(self, 'logical', {})
        for fr in lg if lg is not None else []:
            for to in fr:
                self.logical[to.get('id')] = fr.get('id')
        self.entities.update(ents)

    def of(self, kind, **attrs):
        """Entities of a kind, optionally with given attributes of that component."""
        return [e for e in self.entities.values() if e.kind == kind and all(e.comps[kind].get(k) == v for k, v in attrs.items())]

    def group_of(self, e):
        """The entity it sits under in the scene tree (a deployment zone for its regions, a layer...), or None."""
        return self.entities.get(self.logical.get(e.id))

    def size_m(self, tile=256.0):
        return (self.cols * tile, self.rows * tile)
