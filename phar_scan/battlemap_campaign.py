"""Reads the campaign map where a battle is fought, so a battle map can start from the real place.

Needs the files 'Extract campaign terrain meshes.bat' and 'Extract battle map data.bat' put in out/extracted:
the campaign's height image (4096 x 3297, one number per map pixel), its ground texture image, and the battle
location table (which map each place's battles use). Standard library only.

The campaign's heights are plain numbers from 0 to about 65,500. Water (sea, and the big rivers) is everything up to
SEA; open sea is 0. Nothing in the files says how many metres one step is: M_PER_STEP is a working value (the
map's highest peaks then stand about 4,600 m above the sea), so treat heights in metres as rough. A battle map uses
only the ground's shape, stretched or flattened by its brief.
"""
import os, re
from array import array
from collections import Counter

M_PER_STEP = 0.08
SEA = 7640              # the height number at and below which the campaign map is water (read off its height image)
KINDS = ('land_normal', 'land_ambush', 'settlement_standard', 'settlement_unfortified', 'settlement_sally', 'settlement_relief',
         'fort_standard', 'fort_sally', 'fort_relief')
# which of the kits (battlemap_kit) suits each family of campaign ground textures; only two kits exist so far
KIT_OF = (('phar_anatolian', 'anatolian'), ('troy_', 'anatolian'), ('phar_stp', 'anatolian'), ('phar_mou', 'anatolian'), ('phar_llo', 'anatolian'),
          ('phar_oas', 'oasis'), ('phar_est', 'oasis'), ('phar_wsh', 'oasis'), ('phar_wno', 'oasis'), ('phar_lvs', 'oasis'))


class Campaign:
    def __init__(self, extracted, campaign='phar_combi'):
        self.dir_c = os.path.join(extracted, 'terrain', 'campaigns', campaign)
        self.dir_b = os.path.join(extracted, 'terrain', 'battles', campaign)
        self._h = self._g = self._names = self._places = None
        hp = os.path.join(self.dir_c, 'lf_height_map_lq.dds')
        if not os.path.exists(hp):
            raise FileNotFoundError(f"the campaign's height image isn't extracted yet ({hp}): run 'Extract campaign terrain meshes.bat'")
        with open(hp, 'rb') as f:
            head = f.read(128)
        if head[:4] != b'DDS ' or int.from_bytes(head[88:92], 'little') != 16:
            raise ValueError(f'{hp}: not the 16-bit height image expected')
        self.H, self.W = int.from_bytes(head[12:16], 'little'), int.from_bytes(head[16:20], 'little')

    # ---- images ----
    def _heights(self):
        if self._h is None:
            a = array('H')
            with open(os.path.join(self.dir_c, 'lf_height_map_lq.dds'), 'rb') as f:
                f.seek(128); a.frombytes(f.read(self.W * self.H * 2))
            self._h = a
        return self._h

    def _ground(self):
        if self._g is None:
            p = os.path.join(self.dir_c, 'global_map', 'global_blend_low.dds'); t = os.path.join(self.dir_c, 'global_map', 'texture_arrays.xml')
            if not (os.path.exists(p) and os.path.exists(t)):
                self._g, self._names = b'', []
            else:
                with open(p, 'rb') as f:
                    f.seek(128); self._g = f.read(self.W * self.H)
                with open(t, encoding='utf-8') as f:
                    self._names = re.findall(r'<group>([^<]*)</group>', f.read())
        return self._g

    def height(self, x, y):
        """Metres above the sea (rough: see the note above) at a campaign map pixel; water is 0 or less."""
        x = min(self.W - 1, max(0, int(x))); y = min(self.H - 1, max(0, int(y)))
        return (self._heights()[y * self.W + x] - SEA) * M_PER_STEP

    def window(self, cx, cy, cols, rows, pad=3):
        """The ground around a place as a grid of metres (rows from the north), one value per campaign pixel.
        One pixel stands for one 256 m tile cell of the battle map; the grid is the map's cols x rows, plus one cell of
        border and 'pad' more on every side. Returns (grid, cells of margin before the map's corner)."""
        m = 1 + pad; x0 = int(round(cx - cols / 2.0)) - m; y0 = int(round(cy - rows / 2.0)) - m
        return [[self.height(x, y) for x in range(x0, x0 + cols + 2 * m + 1)] for y in range(y0, y0 + rows + 2 * m + 1)], m

    def ground_at(self, cx, cy, r=8):
        """What the campaign map's ground is painted with around a place: [(texture group, share)], most first."""
        g = self._ground()
        if not g:
            return []
        c = Counter()
        for y in range(max(0, int(cy) - r), min(self.H, int(cy) + r + 1)):
            c.update(g[y * self.W + max(0, int(cx) - r):y * self.W + min(self.W, int(cx) + r + 1)])
        n = sum(c.values())
        return [(self._names[i] if i < len(self._names) else f'#{i}', k / n) for i, k in c.most_common()]

    def describe(self, cx, cy, cols=14, rows=10):
        """Facts about a place a brief can be drafted from."""
        grid, m = self.window(cx, cy, cols, rows, pad=0)
        flat = [v for r in grid for v in r]
        water = sum(1 for v in flat if v <= 0) / len(flat)
        ground = self.ground_at(cx, cy)
        fam = Counter()
        for name, share in ground:
            fam[next((k for p, k in KIT_OF if name.startswith(p)), None)] += share
        fam.pop(None, None)
        return {'at': [int(cx), int(cy)], 'low': min(flat), 'high': max(flat), 'relief': max(flat) - min(flat), 'water': water,
                'ground': [(n, round(s, 3)) for n, s in ground[:4]], 'kit': fam.most_common(1)[0][0] if fam else None}

    # ---- battle locations ----
    def places(self, kind='land_normal'):
        """The campaign's battle places of one kind: [{name, map, catchment, box (x0, y0, x1, y1), at (x, y)}]."""
        if self._places is None:
            p = os.path.join(self.dir_b, 'battle_locations_map.xml')
            if not os.path.exists(p):
                raise FileNotFoundError(f"the battle location table isn't extracted yet ({p}): run 'Extract battle map data.bat'")
            with open(p, encoding='utf-8', errors='replace') as f:
                x = f.read()
            self._places = {}
            for key, body in re.findall(r"<CATCHMENT_AREA_LIST key='([^']*)'>(.*?)</CATCHMENT_AREA_LIST>", x, re.S):
                out = []
                for m in re.finditer(r"<CATCHMENT_AREA [^>]*?battle_redirection='([^']*)'[^>]*?name='([^']*)'[^>]*?redirection_catchment='([^']*)'[^>]*>\s*"
                                     r"<aabb min_x='(-?\d+)' min_y='(-?\d+)' max_x='(-?\d+)' max_y='(-?\d+)'/>\s*<infield_centre x='(-?\d+)' y='(-?\d+)'", body):
                    g = m.groups()
                    out.append({'name': g[1], 'map': g[0], 'catchment': g[2], 'box': tuple(int(v) for v in g[3:7]), 'at': (int(g[7]), int(g[8]))})
                self._places[key] = out
        return self._places.get(kind, [])

    def find(self, name, kind='land_normal'):
        """A place by name (as the table spells it; case and a leading '[PH] ' don't matter)."""
        want = name.lower().replace('[ph] ', '').strip()
        hits = [p for p in self.places(kind) if p['name'].lower().replace('[ph] ', '').strip() == want]
        if not hits:
            hits = [p for p in self.places(kind) if want in p['name'].lower()]
        if not hits:
            raise KeyError(f"no {kind} battle place called '{name}'")
        return hits[0]
