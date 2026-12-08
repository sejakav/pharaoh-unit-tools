"""A battle map as a painting: a few coarse layers, and the list of strokes that made them.

The layers are small pictures of the whole map, one value every 8 m: the ground's height, and masks from 0 to 1 for
what covers it (trees, scrub, stones, bare rock, scree, forest floor, mud, sand, no-go ground). Code brushes, an
AI's brief and a person's hand all paint into the same layers through strokes. A stroke is a small record
({"brush": "ridge", "path": [...], "height": 40, "width": 220}); a painting's strokes, replayed in order with its
seed, always give the same layers. battlemap_write turns the layers into a Terry map source.

Positions are map metres as the map's files use them: x to the east, z down the page, (0, 0) the map's corner. The
layers reach 256 m beyond the map on every side, as the map's own images do. Standard library only.
"""
import json, math, random, struct, zlib
from array import array

TILE = 256.0          # metres to a tile cell
BORDER = 256.0        # the images reach one cell beyond the map
MASKS = ('trees', 'scrub', 'stones', 'rock', 'scree', 'floor', 'mud', 'sand', 'nogo')


# ---- grids ---------------------------------------------------------------------------------------------------
def _taps(dn, scale, origin, sn):
    """For each of dn outputs: four source indices and Catmull-Rom weights; output p reads the source at origin + p / scale."""
    out = []
    for p in range(dn):
        u = origin + p / scale; i = math.floor(u); t = u - i; t2 = t * t; t3 = t2 * t
        w = (-0.5 * t3 + t2 - 0.5 * t, 1.5 * t3 - 2.5 * t2 + 1.0, -1.5 * t3 + 2.0 * t2 + 0.5 * t, 0.5 * t3 - 0.5 * t2)
        idx = [min(sn - 1, max(0, i + k)) for k in (-1, 0, 1, 2)]
        out.append((idx[0], idx[1], idx[2], idx[3], w[0], w[1], w[2], w[3]))
    return out


def resample(src, sw, sh, dw, dh, sx, sy, ox=0.0, oy=0.0):
    """A smooth (bicubic) resampling of a grid: output (p, q) reads the source at (ox + p / sx, oy + q / sy)."""
    xt = _taps(dw, sx, ox, sw); yt = _taps(dh, sy, oy, sh)
    out = array('f', bytes(4 * dw * dh)); rows = {}
    for q, (j0, j1, j2, j3, a, b, c, d) in enumerate(yt):
        for j in (j0, j1, j2, j3):
            if j not in rows:
                rows[j] = src[j * sw:(j + 1) * sw]
        for j in [k for k in rows if k < j0]:
            del rows[j]
        col = [a * p0 + b * p1 + c * p2 + d * p3 for p0, p1, p2, p3 in zip(rows[j0], rows[j1], rows[j2], rows[j3])]
        out[q * dw:(q + 1) * dw] = array('f', [col[i0] * e + col[i1] * f + col[i2] * g + col[i3] * h for i0, i1, i2, i3, e, f, g, h in xt])
    return out


def fbm(w, h, cell, wavelength, octaves, seed, gain=0.5, ridged=False):
    """Layered smooth noise over a w x h grid of the given cell size, about -1 to 1. wavelength: its largest features, in metres."""
    rng = random.Random(seed); out = array('f', bytes(4 * w * h)); amp = 1.0; total = 0.0
    for o in range(octaves):
        lam = wavelength / (2 ** o)
        if lam < 2 * cell:
            break
        step = lam / cell; gw = int(w / step) + 4; gh = int(h / step) + 4
        lat = array('f', [rng.uniform(-1.0, 1.0) for _ in range(gw * gh)])
        n = resample(lat, gw, gh, w, h, step, step, 1.0 + rng.random(), 1.0 + rng.random())
        if ridged:
            out = array('f', [v + amp * (1.0 - 2.0 * abs(x)) for v, x in zip(out, n)])
        else:
            out = array('f', [v + amp * x for v, x in zip(out, n)])
        total += amp; amp *= gain
    k = 1.0 / total if total else 1.0
    return array('f', [v * k for v in out])


def _inside(x, z, poly):
    r = False; n = len(poly); j = n - 1
    for i in range(n):
        xi, zi = poly[i]; xj, zj = poly[j]
        if (zi > z) != (zj > z) and x < (xj - xi) * (z - zi) / (zj - zi) + xi:
            r = not r
        j = i
    return r


class Painting:
    def __init__(self, cols, rows, cell=8.0, seed=0):
        self.cols, self.rows, self.cell, self.seed = int(cols), int(rows), float(cell), int(seed)
        self.W, self.H = self.cols * TILE, self.rows * TILE                   # the map, in metres
        self.w = int(round((self.W + 2 * BORDER) / self.cell)); self.h = int(round((self.H + 2 * BORDER) / self.cell))
        self.layers = {'height': array('f', bytes(4 * self.w * self.h))}
        self.strokes = []
        self._slope = None
        self.allowed = None                 # layer names allowed besides height (None: the standard masks)

    # ---- reading ----
    def layer(self, name):
        if name not in self.layers:
            names = MASKS if self.allowed is None else self.allowed
            if name != 'height' and name not in names:
                raise ValueError(f"no layer called '{name}' (layers: height, {', '.join(names)})")
            self.layers[name] = array('f', bytes(4 * self.w * self.h))
        return self.layers[name]

    def x_of(self, i): return i * self.cell - BORDER
    def z_of(self, j): return j * self.cell - BORDER

    def at(self, name, x, z):
        """A layer's value at a map position (between the grid's points)."""
        a = self.layers.get(name)
        if a is None:
            return 0.0
        u = min(self.w - 1.001, max(0.0, (x + BORDER) / self.cell)); v = min(self.h - 1.001, max(0.0, (z + BORDER) / self.cell))
        i = int(u); j = int(v); u -= i; v -= j; k = j * self.w + i
        return (a[k] * (1 - u) + a[k + 1] * u) * (1 - v) + (a[k + self.w] * (1 - u) + a[k + self.w + 1] * u) * v

    def slope(self):
        """The ground's slope in degrees, as a grid like the layers."""
        if self._slope is None:
            a = self.layers['height']; w, h = self.w, self.h; c = self.cell; out = array('f', bytes(4 * w * h))
            deg = math.degrees; atan = math.atan; hyp = math.hypot
            for j in range(h):
                row = a[j * w:(j + 1) * w]; up = a[max(0, j - 1) * w:max(0, j - 1) * w + w]; dn = a[min(h - 1, j + 1) * w:min(h - 1, j + 1) * w + w]
                ky = c * (2 if 0 < j < h - 1 else 1)
                lf = row[:1] + row[:-1]; rt = row[1:] + row[-1:]
                out[j * w:(j + 1) * w] = array('f', [deg(atan(hyp((r - l) / (2 * c), (d - u) / ky))) for l, r, u, d in zip(lf, rt, up, dn)])
            self._slope = out
        return self._slope

    def cells_in(self, poly):
        """Grid indices of the points inside a polygon [(x, z)]."""
        xs = [p[0] for p in poly]; zs = [p[1] for p in poly]; c = self.cell
        i0 = max(0, int(math.floor((min(xs) + BORDER) / c))); i1 = min(self.w - 1, int(math.ceil((max(xs) + BORDER) / c)))
        j0 = max(0, int(math.floor((min(zs) + BORDER) / c))); j1 = min(self.h - 1, int(math.ceil((max(zs) + BORDER) / c)))
        return [j * self.w + i for j in range(j0, j1 + 1) for i in range(i0, i1 + 1) if _inside(self.x_of(i), self.z_of(j), poly)]

    def stats(self, poly):
        """Height and slope figures of the ground inside a polygon."""
        k = self.cells_in(poly)
        if not k:
            return None
        a = self.layers['height']; s = self.slope(); hs = sorted(a[i] for i in k); ss = sorted(s[i] for i in k); n = len(k)
        return {'n': n, 'low': hs[0], 'high': hs[-1], 'mean': sum(hs) / n, 'slope_mean': sum(ss) / n, 'slope_p90': ss[int(0.9 * (n - 1))], 'slope_max': ss[-1]}

    # ---- strokes ----
    def do(self, stroke=None, **kw):
        """Paints one stroke and records it. p.do(brush='hill', at=[900, 600], radius=150, height=20)"""
        s = dict(stroke or {}); s.update(kw)
        rng = random.Random(f"{self.seed}/{len(self.strokes)}/{s.get('seed', 0)}")
        self.brush(s.get('brush'), rng, **{k: v for k, v in s.items() if k not in ('brush', 'seed', 'note')})
        self.strokes.append(s)
        return self

    def brush(self, name, rng, **args):
        """Paints with one brush, drawing its chance only from the rng given (the map model calls this)."""
        fn = getattr(self, '_b_' + str(name), None)
        if fn is None:
            raise ValueError(f"no brush called '{name}' (brushes: {', '.join(self.brushes())})")
        try:
            fn(rng, **args)
        except TypeError as e:
            raise ValueError(f"brush '{name}': {e}")

    @classmethod
    def brushes(cls):
        return sorted(n[3:] for n in dir(cls) if n.startswith('_b_'))

    def _touch(self):
        self._slope = None

    def _warp(self, rng, size, amount):
        """Two noise grids that bend a brush's shape so its outline isn't geometric. size: the bends' size in metres."""
        if not amount:
            return None
        return (fbm(self.w, self.h, self.cell, size, 3, rng.random()), fbm(self.w, self.h, self.cell, size, 3, rng.random()), float(amount))

    def _near(self, path, reach, warp=None):
        """{grid index: (distance to the path, distance along it)} for the points within reach of a path [(x, z)].
        With a warp, distances are measured from bent positions, which makes the outline irregular."""
        c = self.cell; w = self.w; best = {}; s0 = 0.0
        pts = [(float(p[0]), float(p[1])) for p in path]
        if len(pts) == 1:
            pts = pts * 2
        wx, wz, wa = warp if warp else (None, None, 0.0)
        grow = reach + 1.2 * wa
        for (ax, az), (bx, bz) in zip(pts, pts[1:]):
            dx, dz = bx - ax, bz - az; L2 = dx * dx + dz * dz; L = math.sqrt(L2)
            i0 = max(0, int((min(ax, bx) - grow + BORDER) / c)); i1 = min(self.w - 1, int((max(ax, bx) + grow + BORDER) / c) + 1)
            j0 = max(0, int((min(az, bz) - grow + BORDER) / c)); j1 = min(self.h - 1, int((max(az, bz) + grow + BORDER) / c) + 1)
            for j in range(j0, j1 + 1):
                z0 = j * c - BORDER; row = j * w
                for i in range(i0, i1 + 1):
                    x = i * c - BORDER; z = z0
                    if wa:
                        x += wa * wx[row + i]; z += wa * wz[row + i]
                    t = ((x - ax) * dx + (z - az) * dz) / L2 if L2 else 0.0
                    t = 0.0 if t < 0 else 1.0 if t > 1 else t
                    d = math.hypot(x - ax - t * dx, z - az - t * dz)
                    if d <= reach:
                        o = best.get(row + i)
                        if o is None or d < o[0]:
                            best[row + i] = (d, s0 + t * L)
            s0 += L
        return best

    # ---- brushes: the ground's shape ----
    def _b_base(self, rng, grid, step, x0=None, z0=None, scale=1.0, lift=0.0):
        """Sets the heights from a coarse grid of heights (rows from the top), such as a window of the campaign map.
        step: metres between its values; (x0, z0): where its first value sits (default: centred on the map);
        scale: stretches its relief; lift: how far above 0 its lowest point is put (the edge brush sets the final level)."""
        gh = len(grid); gw = len(grid[0]); flat = array('f', [float(v) for r in grid for v in r])
        zero = min(flat)
        flat = array('f', [(v - zero) * scale + lift for v in flat])
        if x0 is None: x0 = self.W / 2 - (gw - 1) * step / 2
        if z0 is None: z0 = self.H / 2 - (gh - 1) * step / 2
        k = step / self.cell
        self.layers['height'] = resample(flat, gw, gh, self.w, self.h, k, k, (-BORDER - x0) / step, (-BORDER - z0) / step)
        self._touch()

    def _b_noise(self, rng, amp, scale, octaves=4, ridged=False, layer='height', gain=0.5):
        """Adds rolling noise. amp: metres up and down (or mask amount); scale: size of its largest features in metres."""
        n = fbm(self.w, self.h, self.cell, scale, octaves, rng.random(), gain, ridged); a = self.layer(layer)
        if layer == 'height':
            self.layers[layer] = array('f', [v + amp * x for v, x in zip(a, n)]); self._touch()
        else:
            self.layers[layer] = array('f', [min(1.0, max(0.0, v + amp * x)) for v, x in zip(a, n)])

    def _b_ridge(self, rng, path, height, width, rough=0.4, bend=0.3):
        """Raises a ridge along a path. height: metres at its crest (negative digs a trough); width: its whole width
        at the foot; rough: how broken its crest and flanks are (0 smooth to 1); bend: how far its outline wanders
        from the path, as a share of the width."""
        a = self.layers['height']; half = width / 2.0
        total = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(path, path[1:]))
        lam = max(80.0, width * 1.1); knots = [rng.uniform(-1, 1) for _ in range(int(total / lam) + 3)]
        spur = fbm(self.w, self.h, self.cell, max(48.0, width * 0.45), 3, rng.random(), ridged=True) if rough else None
        for k, (d, s) in self._near(path, half * 1.3, self._warp(rng, width * 1.4, bend * width)).items():
            u = s / lam; i = int(u); t = u - i; t = t * t * (3 - 2 * t)
            wob = knots[i] * (1 - t) + knots[i + 1] * t                       # the crest rises, falls and swells along its length
            hw = half * (1.0 + 0.3 * rough * wob)
            if d >= hw:
                continue
            f = 0.5 * (1.0 + math.cos(math.pi * d / hw))
            a[k] += height * f * (1.0 + 0.45 * rough * wob) * (1.0 + 0.5 * rough * spur[k] if rough else 1.0)
        self._touch()

    def _b_scarp(self, rng, path, height, width=60.0, back=500.0, rough=0.5, wander=90.0, side='left'):
        """An escarpment: ground rises steeply across the path (over 'width' metres) and falls away gently behind it
        (over 'back' metres). side: which side of the path, walking from its first point, is the high one; wander:
        how far its edge strays from the path, in metres; rough: how much its height and face vary."""
        a = self.layers['height']; sgn = 1.0 if side == 'left' else -1.0
        warp = self._warp(rng, max(240.0, wander * 4.0), wander); reach = width + back
        lam = max(150.0, back * 0.5); knots = [rng.uniform(-1, 1) for _ in range(int(sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(path, path[1:])) / lam) + 3)]
        pts = [(float(p[0]), float(p[1])) for p in path]
        spur = fbm(self.w, self.h, self.cell, max(60.0, back * 0.3), 3, rng.random(), ridged=True)
        total = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:]))
        for k, (d, s) in self._near(path, reach, warp).items():
            x = self.x_of(k % self.w); z = self.z_of(k // self.w)
            if warp:
                x += warp[2] * warp[0][k]; z += warp[2] * warp[1][k]
            best = None
            for (ax, az), (bx, bz) in zip(pts, pts[1:]):                      # which side of the nearest stretch
                dx, dz = bx - ax, bz - az; L2 = dx * dx + dz * dz or 1.0
                t = min(1.0, max(0.0, ((x - ax) * dx + (z - az) * dz) / L2)); dd = math.hypot(x - ax - t * dx, z - az - t * dz)
                if best is None or dd < best[0]:
                    best = (dd, (dx * (z - az) - dz * (x - ax)) * sgn, t, (ax, az, bx, bz))
            if best[1] > 0:                                                   # x east, z down: positive is to the right
                continue
            ends = min(1.0, s / (0.15 * reach + 1.0), (total - s) / (0.15 * reach + 1.0))
            ends = max(0.0, ends); ends = ends * ends * (3 - 2 * ends)
            u = s / lam; i = int(u); t = u - i; t = t * t * (3 - 2 * t); wob = knots[i] * (1 - t) + knots[i + 1] * t
            wd = width * (1.0 + 0.6 * rough * wob)
            if d < wd:
                f = d / wd; f = f * f * (3 - 2 * f)
            else:
                f = 1.0 - (d - wd) / back; f = max(0.0, f) ** 1.3
            a[k] += height * f * ends * (1.0 + 0.5 * rough * wob) * (1.0 + 0.4 * rough * spur[k])
        self._touch()

    def _b_gully(self, rng, path, depth, width, floor=0.25, wander=110.0):
        """Cuts a dry stream bed along a path: depth in metres, width at the top, floor: the flat bottom's share of
        the width; wander: how far it winds to either side of the path, in metres."""
        a = self.layers['height']; half = width / 2.0
        total = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(path, path[1:]))
        lam = max(60.0, width * 2.0); knots = [rng.uniform(-1, 1) for _ in range(int(total / lam) + 3)]
        for k, (d, s) in self._near(path, half * 1.5, self._warp(rng, max(260.0, wander * 4.0), wander)).items():
            u = s / lam; i = int(u); t = u - i; t = t * t * (3 - 2 * t); wob = knots[i] * (1 - t) + knots[i + 1] * t
            hw = half * (1.0 + 0.4 * wob); flat = hw * floor
            if d >= hw:
                continue
            f = 1.0 if d <= flat else 0.5 * (1.0 + math.cos(math.pi * (d - flat) / (hw - flat)))
            a[k] -= depth * (1.0 + 0.3 * wob) * f
        self._touch()

    def _b_hill(self, rng, at, radius, height, rough=0.4, bend=0.35):
        """A hill (negative height: a hollow) around a point, with an irregular outline. bend: how irregular, as a
        share of the radius; rough: how broken its flanks are."""
        a = self.layers['height']
        spur = fbm(self.w, self.h, self.cell, max(48.0, radius * 0.6), 3, rng.random(), ridged=True) if rough else None
        for k, (d, s) in self._near([at], radius, self._warp(rng, radius * 1.3, bend * radius)).items():
            f = 0.5 * (1.0 + math.cos(math.pi * d / radius))
            a[k] += height * f * (1.0 + 0.5 * rough * spur[k] if rough else 1.0)
        self._touch()

    def _b_level(self, rng, area=None, at=None, radius=None, strength=1.0, feather=60.0, to=None):
        """Flattens ground towards one height (its own average unless 'to' is given), inside a polygon or a circle,
        fading out over 'feather' metres beyond it."""
        a = self.layers['height']
        if area:
            inner = set(self.cells_in(area)); near = self._near(list(area) + [area[0]], feather)
        else:
            inner = set(self._near([at], radius)); near = {k: (max(0.0, d - radius), s) for k, (d, s) in self._near([at], radius + feather).items()}
        if not inner:
            return
        if to is None:
            to = sum(a[k] for k in inner) / len(inner)
        for k in inner:
            a[k] += (to - a[k]) * strength
        for k, (d, s) in near.items():
            if k not in inner:
                a[k] += (to - a[k]) * strength * 0.5 * (1.0 + math.cos(math.pi * min(1.0, d / feather)))
        self._touch()

    def _b_relief(self, rng, factor, about=None):
        """Stretches (factor above 1) or flattens (below 1) the whole map's heights about one level (default: the lowest)."""
        a = self.layers['height']; z = min(a) if about is None else about
        self.layers['height'] = array('f', [z + (v - z) * factor for v in a]); self._touch()

    def _b_edge(self, rng, width=380.0, level=1.0, wander=0.35):
        """Brings the ground down to one level along the map's edge and beyond it, as CA's maps do (a map joins its
        surroundings there). The whole map is first moved so its lowest point is at that level. width: how far
        inside the edge the ground takes to reach its full height; wander: how much that distance varies."""
        a = self.layers['height']; w = self.w; W, H = self.W, self.H
        inside = [a[j * w + i] for j in range(self.h) for i in range(w) if 0 <= self.x_of(i) <= W and 0 <= self.z_of(j) <= H]
        shift = min(inside) - level
        n = fbm(w, self.h, self.cell, 520.0, 3, rng.random()) if wander else None
        for j in range(self.h):
            z = self.z_of(j); dz = min(z, H - z); r = j * w
            for i in range(w):
                x = self.x_of(i); dx = min(x, W - x); k = r + i
                if dx <= 0 or dz <= 0:
                    a[k] = level; continue
                lo_, hi_ = (dx, dz) if dx < dz else (dz, dx)
                d = lo_ if hi_ > 3.0 * lo_ else (lo_ ** -4 + hi_ ** -4) ** -0.25       # near a corner the two edges' distances blend, so no crease runs in from the corner
                t = d / (width * (1.0 + wander * n[k]) if wander else width)
                a[k] = level + (max(level, a[k] - shift) - level) * (t * t * (3 - 2 * t) if t < 1 else 1.0)
        self._touch()

    def _b_smooth(self, rng, passes=1, area=None):
        """Blurs the heights: over the whole map, or only inside a polygon."""
        w, h = self.w, self.h
        for _ in range(int(passes)):
            a = self.layers['height']
            if area:
                for k in self.cells_in(area):
                    i = k % w; j = k // w
                    if 0 < i < w - 1 and 0 < j < h - 1:
                        a[k] = (4 * a[k] + 2 * (a[k - 1] + a[k + 1] + a[k - w] + a[k + w]) + a[k - w - 1] + a[k - w + 1] + a[k + w - 1] + a[k + w + 1]) / 16.0
            else:
                out = array('f', a)
                for j in range(1, h - 1):
                    r = j * w; m = a[r:r + w]; u = a[r - w:r]; d = a[r + w:r + 2 * w]
                    out[r + 1:r + w - 1] = array('f', [(4 * m[i] + 2 * (m[i - 1] + m[i + 1] + u[i] + d[i]) + u[i - 1] + u[i + 1] + d[i - 1] + d[i + 1]) / 16.0 for i in range(1, w - 1)])
                self.layers['height'] = out
        self._touch()

    def _b_soften(self, rng, area, max_slope=8.0, passes=40):
        """Eases the ground inside a polygon until nothing in it is steeper than max_slope degrees (or the passes run out)."""
        w, h = self.w, self.h; cells = [k for k in self.cells_in(area) if 0 < k % w < w - 1 and 0 < k // w < h - 1]
        a = self.layers['height']; lim = math.tan(math.radians(max_slope)); c = self.cell
        for _ in range(int(passes)):
            steep = [k for k in cells if math.hypot((a[k + 1] - a[k - 1]) / (2 * c), (a[k + w] - a[k - w]) / (2 * c)) > lim]
            if not steep:
                break
            new = {}
            for k in steep:
                for q in (k, k - 1, k + 1, k - w, k + w):
                    if q not in new and 0 < q % w < w - 1 and 0 < q // w < h - 1:
                        new[q] = (2 * a[q] + a[q - 1] + a[q + 1] + a[q - w] + a[q + w]) / 6.0
            for q, v in new.items():
                a[q] = v
        self._touch()

    def _b_erode(self, rng, drops=12000, strength=1.0, steps=48):
        """Lets rain run downhill and cut the ground: gullies on slopes, silt on the flats. drops: how many raindrops."""
        a = self.layers['height']; w, h = self.w, self.h; c = self.cell
        inertia, capacity, min_cap, take, give, dry, gravity = 0.08, 3.0, 0.01, 0.25 * strength, 0.3, 0.02, 4.0
        for _ in range(int(drops)):
            x = rng.uniform(1, w - 2.001); y = rng.uniform(1, h - 2.001); dx = dy = 0.0; speed = 1.0; water = 1.0; sed = 0.0
            for _ in range(steps):
                i = int(x); j = int(y); u = x - i; v = y - j; k = j * w + i
                h00 = a[k]; h10 = a[k + 1]; h01 = a[k + w]; h11 = a[k + w + 1]
                gx = ((h10 - h00) * (1 - v) + (h11 - h01) * v) / c; gy = ((h01 - h00) * (1 - u) + (h11 - h10) * u) / c
                dx = dx * inertia - gx * (1 - inertia); dy = dy * inertia - gy * (1 - inertia)
                L = math.hypot(dx, dy)
                if L < 1e-9:
                    break
                dx /= L; dy /= L; nx = x + dx; ny = y + dy
                if not (1 <= nx < w - 2 and 1 <= ny < h - 2):
                    break
                old = (h00 * (1 - u) + h10 * u) * (1 - v) + (h01 * (1 - u) + h11 * u) * v
                i2 = int(nx); j2 = int(ny); u2 = nx - i2; v2 = ny - j2; k2 = j2 * w + i2
                new = (a[k2] * (1 - u2) + a[k2 + 1] * u2) * (1 - v2) + (a[k2 + w] * (1 - u2) + a[k2 + w + 1] * u2) * v2
                dh = (new - old) / c
                cap = max(-dh, min_cap) * speed * water * capacity
                if sed > cap or dh > 0:
                    amt = min(dh, sed) if dh > 0 else (sed - cap) * give
                    sed -= amt; amt *= c
                    a[k] += amt * (1 - u) * (1 - v); a[k + 1] += amt * u * (1 - v); a[k + w] += amt * (1 - u) * v; a[k + w + 1] += amt * u * v
                else:
                    amt = min((cap - sed) * take, -dh)
                    sed += amt; amt *= c
                    a[k] -= amt * (1 - u) * (1 - v); a[k + 1] -= amt * u * (1 - v); a[k + w] -= amt * (1 - u) * v; a[k + w + 1] -= amt * u * v
                speed = math.sqrt(max(0.0, speed * speed - dh * gravity)); water *= 1 - dry; x, y = nx, ny
        self._touch()

    # ---- brushes: what covers the ground ----
    def _b_dab(self, rng, layer, value=1.0, path=None, at=None, radius=40.0, area=None, feather=0.5, mode='set'):
        """The plain paintbrush. Paints a layer along a path, at a point, or inside a polygon. radius: the brush's
        reach in metres; feather: how much of the reach fades out (0 hard, 1 all soft); mode: set, add or erase.
        On the height layer 'value' is metres and mode add raises or lowers the ground."""
        a = self.layer(layer); is_h = layer == 'height'
        if area:
            hits = {k: 1.0 for k in self.cells_in(area)}
        else:
            soft = max(1e-6, radius * feather)
            hits = {k: (1.0 if d <= radius - soft else 0.5 * (1.0 + math.cos(math.pi * (d - (radius - soft)) / soft))) for k, (d, s) in self._near(path or [at], radius).items()}
        for k, f in hits.items():
            if mode == 'add':
                v = a[k] + value * f
            elif mode == 'erase':
                v = a[k] * (1.0 - f) if not is_h else a[k] - value * f
            else:
                v = a[k] + (value - a[k]) * f
            a[k] = v if is_h else min(1.0, max(0.0, v))
        if is_h:
            self._touch()

    def _b_cover(self, rng, layer, cover=0.2, patch=250.0, max_slope=20.0, min_slope=0.0, low=None, high=None, dense=1.0, avoid=()):
        """Grows a covering (trees, scrub, stones...) in natural patches. cover: about what share of the suitable ground
        gets it; patch: the patches' size in metres; max_slope / min_slope: where it can stand; low / high: height
        limits; avoid: layers it stays out of."""
        n = fbm(self.w, self.h, self.cell, patch, 5, rng.random(), gain=0.6); fine = fbm(self.w, self.h, self.cell, max(24.0, patch / 6.0), 2, rng.random())
        s = self.slope(); hgt = self.layers['height']; a = self.layer(layer)
        srt = sorted(n); thr = srt[int((1.0 - min(0.999, max(0.001, cover))) * (len(srt) - 1))]
        blocks = [self.layers[x] for x in avoid if x in self.layers]
        soft = 0.09 * (srt[-1] - srt[0])
        for k in range(len(a)):
            v = (n[k] - thr) / soft
            if v <= 0:
                continue
            sl = s[k]
            if sl > max_slope or sl < min_slope or (low is not None and hgt[k] < low) or (high is not None and hgt[k] > high):
                continue
            v = min(1.0, v); v = v * v * (3 - 2 * v) * dense * (0.8 + 0.4 * fine[k]) * min(1.0, (max_slope - sl) / 4.0 + 0.25)
            for b in blocks:
                v *= 1.0 - b[k]
            if v > a[k]:
                a[k] = min(1.0, max(0.0, v))

    def _b_ground(self, rng, rock_from=28.0, rock_full=45.0, scree_from=9.0, scree_full=26.0, floor=0.0, mud=0.0, mud_slope=2.5):
        """Paints the ground by slope: bare rock on steep ground, scree on slopes. A climate without a scree or rock
        texture gets the one it has. (floor and mud are the first version's settings: forest floor under the trees
        layer, and mud in the lowest flat ground; the ground and cover stages now do both with 'spread'.)"""
        s = self.slope(); hgt = self.layers['height']; n = fbm(self.w, self.h, self.cell, 90.0, 3, rng.random())
        can = lambda name: self.allowed is None or name in self.allowed
        rock = self.layer('rock') if can('rock') else None
        scree = self.layer('scree') if can('scree') else rock
        fl = self.layer('floor') if floor and can('floor') else None; md = self.layer('mud') if mud and can('mud') else None; trees = self.layers.get('trees')
        lo = min(hgt); span = (max(hgt) - lo) or 1.0
        for k in range(len(s)):
            sl = s[k] + 5.0 * n[k]
            if rock is not None and sl > rock_from:
                r = min(1.0, (sl - rock_from) / (rock_full - rock_from))
                if r > rock[k]: rock[k] = r
            if scree is not None and sl > scree_from:
                c = min(1.0, (sl - scree_from) / (scree_full - scree_from)) * (1.0 if scree is not rock else 0.6)
                if c > scree[k]: scree[k] = c
            if fl is not None and trees is not None and trees[k] * floor > fl[k]:
                fl[k] = trees[k] * floor
            if md is not None and s[k] < mud_slope and (hgt[k] - lo) / span < mud:
                v = min(1.0, (mud - (hgt[k] - lo) / span) / (0.3 * mud)) * (0.7 + 0.3 * n[k])
                if v > md[k]: md[k] = min(1.0, max(0.0, v))

    def _b_wetness(self, rng, blur=3):
        """Works out where water would collect: every point passes its rain to its lowest neighbour, and the 'wetness'
        layer becomes how much has passed through, weighed against how flat the ground is (0 a dry ridge or a slope
        that sheds its water ... 1 valley floors and hollows)."""
        w, h = self.w, self.h; n = w * h
        wob = fbm(w, h, self.cell, 70.0, 3, rng.random())                   # small unevenness, so streams wind instead of running dead straight down an even slope
        a = [v + 0.35 * x for v, x in zip(self.layers['height'], wob)]
        acc = [1.0] * n
        order = sorted(range(n), key=a.__getitem__, reverse=True)
        for k in order:
            i = k % w; j = k // w
            if i == 0 or j == 0 or i == w - 1 or j == h - 1:
                continue
            hk = a[k]; best = k; drop = 0.0
            for q, dist in ((k - 1, 1.0), (k + 1, 1.0), (k - w, 1.0), (k + w, 1.0), (k - w - 1, 1.414), (k - w + 1, 1.414), (k + w - 1, 1.414), (k + w + 1, 1.414)):
                d = (hk - a[q]) / dist
                if d > drop:
                    drop = d; best = q
            if best != k:
                acc[best] += acc[k]
            else:
                acc[k] *= 3.0                               # a hollow with no way out: water stands in it
        s = self.slope(); tan = math.tan; rad = math.radians                 # water gathers where much drains through and the ground is flat
        idx = [math.log(acc[k] / (tan(rad(s[k])) + 0.03)) for k in range(n)]
        srt = sorted(idx); lo = srt[n // 2]; top = srt[int(0.997 * (n - 1))] - lo or 1.0
        wet = array('f', [min(1.0, max(0.0, (v - lo) / top)) for v in idx])
        self.layers['wetness'] = wet
        for _ in range(int(blur)):
            wet = self.layers['wetness']; out = array('f', wet)
            for j in range(1, h - 1):
                r = j * w; m = wet[r:r + w]; u = wet[r - w:r]; d = wet[r + w:r + 2 * w]
                out[r + 1:r + w - 1] = array('f', [max(m[i] * 0.6, (2 * m[i] + m[i - 1] + m[i + 1] + u[i] + d[i]) / 6.0) for i in range(1, w - 1)])
            self.layers['wetness'] = out

    def _b_spread(self, rng, layer, share, source=None, max_slope=None, min_slope=None, patch=160.0, rough=0.25, soft=0.3, amount=1.0, margin=0.0, at=None, reach=900.0):
        """Paints a layer over a set share of the map (0.03 = 3% of it), where another layer is highest: mud where
        'wetness' is highest, say. With no source it makes natural patches. rough: how much chance bends the choice;
        soft: how gradual the edge is; max_slope / min_slope: only on such ground; margin: not within this many
        metres of the map's edge (the level rim there collects every stream, and no battle is fought on it); at: gather
        it round this point [x, z] as one patch with a wandering edge (reach: how far from the point it may spread)."""
        w = self.w; a = self.layer(layer); s = self.slope(); src = self.layers.get(source) if source else None
        if source and src is None:
            raise ValueError(f"spread: the layer '{source}' has nothing in it yet")
        n = fbm(self.w, self.h, self.cell, patch, 4, rng.random())
        if src is not None:
            lo = min(src); span = (max(src) - lo) or 1.0
            val = [(src[k] - lo) / span + rough * n[k] for k in range(len(src))]
        else:
            val = list(n)
        if at is not None:
            hi_ = max(val); lo_ = min(val); sp = (hi_ - lo_) or 1.0
            for j in range(self.h):
                dz = self.z_of(j) - at[1]
                for i in range(w):
                    k = j * w + i; val[k] = 0.3 * (val[k] - lo_) / sp + max(-1.0, 1.0 - math.hypot(self.x_of(i) - at[0], dz) / reach)
        inside = [j * w + i for j in range(self.h) for i in range(w) if 0 <= self.x_of(i) <= self.W and 0 <= self.z_of(j) <= self.H]
        ok = [k for k in inside if (max_slope is None or s[k] <= max_slope) and (min_slope is None or s[k] >= min_slope)]
        if margin:
            ok = [k for k in ok if margin <= self.x_of(k % w) <= self.W - margin and margin <= self.z_of(k // w) <= self.H - margin]
        want = int(share * len(inside))
        if want <= 0 or not ok:
            return
        ranked = sorted((val[k] for k in ok), reverse=True)
        thr = ranked[min(len(ranked) - 1, want)]; band = soft * ((ranked[0] - thr) or 1.0)
        for k in ok:
            v = (val[k] - thr) / band + 0.5                  # half strength exactly at the share's edge
            if v > 0:
                v = min(1.0, v) * amount
                if v > a[k]:
                    a[k] = v

    def _b_clear(self, rng, area, layers=('trees', 'stones'), feather=24.0):
        """Removes coverings inside a polygon (and thins them just outside it)."""
        inner = self.cells_in(area); edge = self._near(list(area) + [area[0]], feather); inn = set(inner)
        for name in layers:
            a = self.layers.get(name)
            if a is None:
                continue
            for k in inner:
                a[k] = 0.0
            for k, (d, s) in edge.items():
                if k not in inn:                                   # nothing within a grid step of the edge: plants are scattered up to half a step from their cell
                    a[k] *= max(0.0, d - self.cell) / max(1e-6, feather - self.cell)

    # ---- saving ----
    def save(self, path):
        head = {'cols': self.cols, 'rows': self.rows, 'cell': self.cell, 'seed': self.seed, 'w': self.w, 'h': self.h,
                'layers': sorted(self.layers), 'strokes': self.strokes}
        hb = json.dumps(head).encode('utf-8')
        body = b''.join(self.layers[n].tobytes() for n in sorted(self.layers))
        with open(path, 'wb') as f:
            f.write(b'PHPAINT1' + struct.pack('<I', len(hb)) + hb + zlib.compress(body, 6))

    @classmethod
    def load(cls, path):
        with open(path, 'rb') as f:
            d = f.read()
        if d[:8] != b'PHPAINT1':
            raise ValueError(f'{path}: not a saved painting')
        n = struct.unpack('<I', d[8:12])[0]; head = json.loads(d[12:12 + n]); body = zlib.decompress(d[12 + n:])
        p = cls(head['cols'], head['rows'], head['cell'], head['seed']); size = 4 * p.w * p.h
        for i, name in enumerate(head['layers']):
            a = array('f'); a.frombytes(body[i * size:(i + 1) * size]); p.layers[name] = a
        p.strokes = head['strokes']
        return p

    @classmethod
    def replay(cls, cols, rows, seed, strokes, cell=8.0):
        """The painting a list of strokes gives."""
        p = cls(cols, rows, cell, seed)
        for s in strokes:
            p.do(s)
        return p
