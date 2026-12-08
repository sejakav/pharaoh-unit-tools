"""Turns a painting (battlemap_paint) into a Terry map source: the files BOB builds a battle map from.

Writes two folders in the layout the Assembly Kit uses, under an output folder of your choice:
  terrain/tiles/battle/_assembly_kit/<name>/   the map itself: project, height and texture images, plants, battle logic
  terrain/battles/<name>/                      the battle that uses it: where the map sits among its surroundings
The file layout follows CA's shipped sources and the earlier code-made test map that went through BOB and loaded.
The surroundings (distant terrain, climate) are borrowed from one of CA's battles and need the Assembly Kit's
raw_data folder to copy from. Standard library only.
"""
import hashlib, math, os, random, shutil
from array import array
from collections import Counter
from xml.sax.saxutils import quoteattr

import base64, re, zlib

import battlemap_paint as bp
import battlemap_terrace as bterr
import battlemap_tiff as bt
import battlemap_town as btown

PX = 2.0                     # metres to a pixel of the map's images
QUIET_MARGIN = 4.0           # the small unevenness is left out this far round a house or a square...
QUIET_FADE = 8.0             # ...and comes back over this many metres beyond that
SINK = 0.05                  # a building's base goes this far below the ground under it, so no hairline gap shows
SEAT_PAST = 1.0              # the ground is made exactly level this far past a building's footprint...
SEAT_BLEND = 4.0             # ...and blends back into the ground around it over this many metres
CATCHMENT_TYPES = {'field': 'land_normal', 'ambush': 'land_ambush', 'unfortified': 'settlement_unfortified'}
REGION_TYPES = {'additive': 'DZRT_ADDITIVE', 'subtractive': 'DZRT_SUBTRACTIVE', 'vanguard_additive': 'DZRT_GUERRILLA_EXCLUSION_ADDITIVE', 'vanguard_subtractive': 'DZRT_GUERRILLA_EXCLUSION_SUBTRACTIVE'}
# Area nodes are SANT_AREA in CA's Memphis source. No CA source shows an entry node; the name follows the pattern of the
# compiled names (AIH_SIEGE_AREA_NODE / AIH_SIEGE_ENTRY_NODE, as SAET_STREET / AIH_SIEGE_STREET_EDGE). Not yet seen in Terry.
NODE_TYPES = {'area': 'SANT_AREA', 'entry': 'SANT_ENTRY', 'intersection': 'SANT_INTERSECTION'}


def _ids(name):
    """Entity ids for one map: 15 hex digits like CA's, different for every map name."""
    stem = '19' + hashlib.sha1(name.encode('utf-8')).hexdigest()[:5]; n = [0]
    def new():
        n[0] += 1; return f'{stem}{n[0]:08x}'
    return new


def tile_colour(name, taken=()):
    """The colour that stands for this map in a battle's tile map: from its name, unlike any colour given."""
    h = hashlib.sha1(name.encode('utf-8')).digest(); i = 0
    while True:
        c = (40 + h[i % 20] % 200, 40 + h[(i + 1) % 20] % 200, 40 + h[(i + 2) % 20] % 200)
        if all(max(abs(c[k] - t[k]) for k in range(3)) > 12 for t in taken):
            return c
        i += 1


# ---- the map's images ------------------------------------------------------------------------------------------
def heights_image(p, detail=0.35, seed=0, quiet=()):
    """The height image: the painting's heights at 2 m, with small natural unevenness added. detail: its size in metres.
    quiet: polygons (houses, squares) where the unevenness is left out, so the ground there is as level as the painting
    made it and a building stands on exactly the ground its height was worked out from."""
    W2 = (p.cols + 2) * 128; H2 = (p.rows + 2) * 128; f = p.cell / PX
    h = bp.resample(p.layers['height'], p.w, p.h, W2, H2, f, f)
    if detail:
        n = bp.fbm(W2, H2, PX, 44.0, 3, f'{seed}/detail')
        if quiet:
            q = quiet_mask(W2, H2, quiet)
            h = array('f', [a + detail * b * (1.0 - c) for a, b, c in zip(h, n, q)])
        else:
            h = array('f', [a + detail * b for a, b in zip(h, n)])
    return W2, H2, h


def quiet_mask(W2, H2, polys, margin=QUIET_MARGIN, fade=QUIET_FADE):
    """1 within 'margin' metres of any of the polygons, fading to 0 over 'fade' metres beyond (a pixel grid of the map's images)."""
    q = array('f', bytes(4 * W2 * H2)); reach = margin + fade
    for poly in polys:
        xs = [a for a, _ in poly]; zs = [b for _, b in poly]
        i0 = max(0, int((min(xs) - reach + bp.BORDER) / PX)); i1 = min(W2 - 1, int((max(xs) + reach + bp.BORDER) / PX) + 1)
        j0 = max(0, int((min(zs) - reach + bp.BORDER) / PX)); j1 = min(H2 - 1, int((max(zs) + reach + bp.BORDER) / PX) + 1)
        ring = list(poly) + [poly[0]]
        for j in range(j0, j1 + 1):
            z = j * PX - bp.BORDER; row = j * W2
            for i in range(i0, i1 + 1):
                k = row + i
                if q[k] >= 1.0:
                    continue
                x = i * PX - bp.BORDER
                if btown.inside((x, z), poly):
                    q[k] = 1.0; continue
                d = min(btown.seg_dist((x, z), ring[t], ring[t + 1]) for t in range(len(ring) - 1))
                if d <= margin:
                    v = 1.0
                elif d < reach:
                    v = 0.5 * (1.0 + math.cos(math.pi * (d - margin) / fade))
                else:
                    continue
                if v > q[k]:
                    q[k] = v
    return q


def ground_of(W2, H2, h):
    """A function (x, z) -> the height image's ground there, read between pixels."""
    def ground(x, z):
        u = (x + bp.BORDER) / PX; v = (z + bp.BORDER) / PX
        i = min(W2 - 2, max(0, int(u))); j = min(H2 - 2, max(0, int(v))); u -= i; v -= j; k = j * W2 + i
        return (h[k] * (1 - u) * (1 - v) + h[k + 1] * u * (1 - v) + h[k + W2] * (1 - u) * v + h[k + W2 + 1] * u * v)
    return ground


LOT_BLEND = 10.0             # metres over which a lot's pressed-in ground blends into the ground round it


def terrace(terraces, W2, H2, h):
    """Makes each terrace (battlemap_terrace) a level platform in the height image, at the 2 m grain the painting's
    8 m grid can't hold: its ground at its level, dropping (or rising) to the ground round it within
    battlemap_terrace.STEP_WIDTH metres, so the step is sharp enough for the cliff pieces laid along it."""
    reach = bterr.STEP_WIDTH
    if terraces:                                             # the streets between platforms of about one height take their height (battlemap_terrace.streets)
        x0, z0, step, n = terraces[0]['grid']
        class G:
            pass
        g = G(); g.x0, g.z0, g.n, g.step = x0, z0, n, step
        g.ij = lambda x, z: (int((x - x0) // step), int((z - z0) // step))
        g.xy = lambda k: (x0 + (k % n + 0.5) * step, z0 + (k // n + 0.5) * step)
        natural = ground_of(W2, H2, array('f', h))
        street = bterr.streets(g, [{'cells': bterr.cells_of(t['runs'], n)} for t in terraces], [t['level'] for t in terraces], natural)
        member = {k for t in terraces for k in bterr.cells_of(t['runs'], n)}
        xs = [x0 + (k % n + 0.5) * step for k in street] or [0.0]; zs = [z0 + (k // n + 0.5) * step for k in street] or [0.0]
        for j in range(max(0, int((min(zs) - step + bp.BORDER) / PX)), min(H2 - 1, int((max(zs) + step + bp.BORDER) / PX) + 1) + 1):
            z = j * PX - bp.BORDER; gj = int((z - z0) // step)
            for i in range(max(0, int((min(xs) - step + bp.BORDER) / PX)), min(W2 - 1, int((max(xs) + step + bp.BORDER) / PX) + 1) + 1):
                x = i * PX - bp.BORDER; k = gj * n + int((x - x0) // step)
                if k in street and k not in member:
                    h[j * W2 + i] = street[k]
    else:
        street = {}
    for t in terraces:
        x0, z0, step, n = t['grid']; member = set(bterr.cells_of(t['runs'], n)); lv = t['level']
        poly = t['polygon']; xs = [q[0] for q in poly]; zs = [q[1] for q in poly]
        i0 = max(0, int((min(xs) - reach - 2 + bp.BORDER) / PX)); i1 = min(W2 - 1, int((max(xs) + reach + 2 + bp.BORDER) / PX) + 1)
        j0 = max(0, int((min(zs) - reach - 2 + bp.BORDER) / PX)); j1 = min(H2 - 1, int((max(zs) + reach + 2 + bp.BORDER) / PX) + 1)
        for j in range(j0, j1 + 1):
            z = j * PX - bp.BORDER; gj = int((z - z0) // step)
            for i in range(i0, i1 + 1):
                x = i * PX - bp.BORDER; gi = int((x - x0) // step); k = j * W2 + i
                if gj * n + gi in member:
                    h[k] = lv; continue
                d = None                                            # how far outside the platform: to the nearest of its cells' edges
                for dj in (-2, -1, 0, 1, 2):
                    for di in (-2, -1, 0, 1, 2):
                        if (gj + dj) * n + gi + di in member:
                            cx = x0 + (gi + di + 0.5) * step; cz = z0 + (gj + dj + 0.5) * step
                            e = max(0.0, max(abs(x - cx), abs(z - cz)) - step / 2)
                            d = e if d is None else min(d, e)
                if d is None or d >= reach:
                    continue
                w = 0.5 * (1.0 + math.cos(math.pi * d / reach)); h[k] += (lv - h[k]) * w


def press(lots, W2, H2, h, terraces=()):
    """Presses each lot's ground (CA's ground under the cluster it came from, battlemap_patterns' 'profile') into
    the height image: the same rises and falls, turned with the cluster, set so that round its edge it meets the
    ground there on average. Every borrowed piece then stands where CA had it. (The fitting step set each cluster
    only where its edge matches the ground within battlemap_fit.EDGE_STEP.)
    The ground a cluster covers (its 'mask') is its own: there only its profile counts, so two clusters packed
    close don't bend each other's ground. Elsewhere inside its outline, and over LOT_BLEND metres round it, its
    profile blends into the ground, shared with any other lot reaching there."""
    ground = ground_of(W2, H2, h); todo = []
    for lot in lots:
        pr = lot.get('profile')
        if not pr:
            continue
        poly = [tuple(q) for q in lot['polygon']]; ring = poly + poly[:1]
        c, s_ = math.cos(math.radians(lot['turn'])), math.sin(math.radians(lot['turn'])); ax, az = lot['at']
        prof = (lambda pr: lambda u, w: bpat_profile(pr, u, w))(pr)
        edge = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(ring, ring[1:])] + poly
        base = sum(ground(x, z) - prof((x - ax) * c - (z - az) * s_, (x - ax) * s_ + (z - az) * c) for x, z in edge) / len(edge)
        todo.append((lot, poly, ring, c, s_, ax, az, prof, base, {tuple(m) for m in lot.get('mask') or ()}))
    owner = {}                                                          # pixel -> the lot whose covered ground it is
    for n, (lot, poly, ring, c, s_, ax, az, prof, base, mask) in enumerate(todo):
        if not mask:
            continue
        xs = [x for x, _ in poly]; zs = [z for _, z in poly]
        for j in range(max(0, int((min(zs) + bp.BORDER) / PX)), min(H2 - 1, int((max(zs) + bp.BORDER) / PX) + 1) + 1):
            z = j * PX - bp.BORDER
            for i in range(max(0, int((min(xs) + bp.BORDER) / PX)), min(W2 - 1, int((max(xs) + bp.BORDER) / PX) + 1) + 1):
                x = i * PX - bp.BORDER; dx, dz = x - ax, z - az; u = dx * c - dz * s_; w = dx * s_ + dz * c
                if (int(math.floor(u / PX + 0.5)), int(math.floor(w / PX + 0.5))) in mask:
                    owner.setdefault(j * W2 + i, n)
    plat = {}                                                           # grid cell -> the terrace (platform) it is on
    for t_i, t in enumerate(terraces):
        for k in bterr.cells_of(t['runs'], t['grid'][3]):
            plat[k] = t_i
    def on(x, z):
        if not terraces:
            return None
        x0, z0, step, n_ = terraces[0]['grid']; gi, gj = int((x - x0) // step), int((z - z0) // step)
        return plat.get(gj * n_ + gi) if 0 <= gi < n_ and 0 <= gj < n_ else None
    sums = {}                                                           # pixel -> [sum of weights, sum of weighted heights]
    for n, (lot, poly, ring, c, s_, ax, az, prof, base, mask) in enumerate(todo):
        home = on(ax, az)                                               # a lot blends into its own platform's ground only, not down its step
        xs = [x for x, _ in poly]; zs = [z for _, z in poly]
        i0 = max(0, int((min(xs) - LOT_BLEND + bp.BORDER) / PX)); i1 = min(W2 - 1, int((max(xs) + LOT_BLEND + bp.BORDER) / PX) + 1)
        j0 = max(0, int((min(zs) - LOT_BLEND + bp.BORDER) / PX)); j1 = min(H2 - 1, int((max(zs) + LOT_BLEND + bp.BORDER) / PX) + 1)
        for j in range(j0, j1 + 1):
            z = j * PX - bp.BORDER
            for i in range(i0, i1 + 1):
                k = j * W2 + i; o = owner.get(k)
                if o is not None and o != n:
                    continue                                            # another cluster's own ground
                x = i * PX - bp.BORDER
                if o == n or btown.inside((x, z), poly):
                    wgt = 1.0
                elif on(x, z) != home:
                    continue                                            # past its platform's edge: the step stays sharp for the cliff pieces
                else:
                    d = min(btown.seg_dist((x, z), ring[t], ring[t + 1]) for t in range(len(ring) - 1))
                    if d >= LOT_BLEND:
                        continue
                    wgt = 0.5 * (1.0 + math.cos(math.pi * d / LOT_BLEND))
                dx, dz = x - ax, z - az; target = base + prof(dx * c - dz * s_, dx * s_ + dz * c)
                if o == n:
                    sums[k] = None; h[k] = target; continue
                e = sums.get(k, [0.0, 0.0])
                if e is None:
                    continue
                e[0] += wgt; e[1] += wgt * target; sums[k] = e
    for k, e in sums.items():
        if e is None or k in owner:
            continue
        W = e[0]; keep = max(0.0, 1.0 - W)
        h[k] = (h[k] * keep + e[1]) / (keep + W)


def bpat_profile(pr, u, w):
    step, u0, w0, nu, nw, vals = pr['step'], pr['u0'], pr['w0'], pr['nu'], pr['nw'], pr['h']
    fu = min(nu - 1.001, max(0.0, (u - u0) / step)); fw = min(nw - 1.001, max(0.0, (w - w0) / step))
    i, j = int(fu), int(fw); fu -= i; fw -= j; k = j * nu + i
    return vals[k] * (1 - fu) * (1 - fw) + vals[k + 1] * fu * (1 - fw) + vals[k + nu] * (1 - fu) * fw + vals[k + nu + 1] * fu * fw


GROUND_REACH = 14.0          # metres round a lot that CA's ground textures reach (battlemap_patterns.GROUND_REACH)...
GROUND_FULL = 8.0            # ...fully as far as this, then fading into the map's own


def _family(name):
    """A texture's family: 'grass02_low' -> 'grass', 'oas_sand_03' -> 'oas_sand', 'rock01' -> 'rock'."""
    return re.sub(r'_?\d.*$', '', name.lower()) or name.lower()


def texture_map(theirs, ours):
    """For each of CA's 8 textures (by name), the slot (0-7) of the map's own texture it becomes: the same texture,
    else one of the same family (grass for grass), else one of the same last word (oas_sand for sand); None if none."""
    out = []
    for t in theirs:
        k = next((i for i, o in enumerate(ours) if o and o.lower() == t.lower()), None)
        if k is None and t:
            k = next((i for i, o in enumerate(ours) if o and _family(o) == _family(t)), None)
        if k is None and t:
            k = next((i for i, o in enumerate(ours) if o and _family(o).split('_')[-1] == _family(t).split('_')[-1]), None)
        if k is None and t:                                            # bare ground with no match: the nearest kind of bare ground the map has
            low = t.lower(); kin = next((g for g in BARE_KIN if any(w in low for w in g)), None)
            if kin:
                for group in (kin,) + tuple(g for g in BARE_KIN if g is not kin):
                    k = next((i for w in group for i, o in enumerate(ours) if o and w in o.lower()), None)
                    if k is not None:
                        break
        out.append(k)
    return out


BARE_KIN = (('scree', 'gravel', 'pebble', 'stone', 'cobble', 'rock'), ('mud', 'dirt', 'soil', 'earth', 'sand'))   # kinds of bare ground, nearest first:
# a CA street of stone01 on a map without stone becomes scree (left out, its weight went to the grass beside it)


def mask_owner(lots, W2, H2):
    """{pixel: index in lots} of the ground each lot's cluster covers (its 'mask', battlemap_patterns): the first
    lot covering a pixel owns it."""
    owner = {}
    for n, lot in enumerate(lots):
        mask = {tuple(m) for m in lot.get('mask') or ()}
        if not mask:
            continue
        poly = lot['polygon']; xs = [q[0] for q in poly]; zs = [q[1] for q in poly]
        c, s_ = math.cos(math.radians(lot['turn'])), math.sin(math.radians(lot['turn'])); ax, az = lot['at']
        for j in range(max(0, int((min(zs) + bp.BORDER) / PX)), min(H2 - 1, int((max(zs) + bp.BORDER) / PX) + 1) + 1):
            z = j * PX - bp.BORDER
            for i in range(max(0, int((min(xs) + bp.BORDER) / PX)), min(W2 - 1, int((max(xs) + bp.BORDER) / PX) + 1) + 1):
                x = i * PX - bp.BORDER; dx, dz = x - ax, z - az; u = dx * c - dz * s_; w = dx * s_ + dz * c
                if (int(math.floor(u / PX + 0.5)), int(math.floor(w / PX + 0.5))) in mask:
                    owner.setdefault(j * W2 + i, n)
    return owner


def paint_lots(lots, W2, H2, bl, ours, keep=()):
    """Paints CA's ground textures under each lot (battlemap_patterns' 'ground_textures', turned with it) into the
    blend image bl (8 bytes a pixel, adding up to 255): fully inside the lot's outline and GROUND_FULL metres round
    it, fading into the map's own ground by GROUND_REACH metres. CA's textures become the map's own by name (texture_map), bare ground with no
    match the nearest bare ground the map has; any other with no match is left out and the rest share its weight. Nothing is painted inside the polygons in keep,
    nor on the ground another lot's cluster covers (mask_owner: two clusters packed close keep their own ground).
    Returns (bl, how many lots were painted)."""
    bl = bl if isinstance(bl, bytearray) else bytearray(bl); n = 0; keep = _boxes(keep)
    owner = mask_owner(lots, W2, H2)
    for me, lot in enumerate(lots):
        gt = lot.get('ground_textures')
        if not gt:
            continue
        slots = texture_map(gt['names'], ours)
        if not any(k is not None for k in slots):
            continue
        raw = zlib.decompress(base64.b64decode(gt['w'])); step, u0, w0, nu, nw = gt['step'], gt['u0'], gt['w0'], gt['nu'], gt['nw']
        poly = [tuple(q) for q in lot['polygon']]; ring = poly + poly[:1]
        c, s_ = math.cos(math.radians(lot['turn'])), math.sin(math.radians(lot['turn'])); ax, az = lot['at']
        xs = [x for x, _ in poly]; zs = [z for _, z in poly]
        i0 = max(0, int((min(xs) - GROUND_REACH + bp.BORDER) / PX)); i1 = min(W2 - 1, int((max(xs) + GROUND_REACH + bp.BORDER) / PX) + 1)
        j0 = max(0, int((min(zs) - GROUND_REACH + bp.BORDER) / PX)); j1 = min(H2 - 1, int((max(zs) + GROUND_REACH + bp.BORDER) / PX) + 1)
        for j in range(j0, j1 + 1):
            z = j * PX - bp.BORDER
            for i in range(i0, i1 + 1):
                x = i * PX - bp.BORDER
                if keep and _kept(x, z, keep):
                    continue
                if owner.get(j * W2 + i, me) != me:
                    continue                                           # the ground another cluster covers: its own ground there
                if btown.inside((x, z), poly):
                    f = 1.0
                else:
                    d = min(btown.seg_dist((x, z), ring[t], ring[t + 1]) for t in range(len(ring) - 1))
                    if d >= GROUND_REACH:
                        continue
                    f = 1.0 if d <= GROUND_FULL else 0.5 * (1.0 + math.cos(math.pi * (d - GROUND_FULL) / (GROUND_REACH - GROUND_FULL)))
                dx, dz = x - ax, z - az; u = dx * c - dz * s_; w = dx * s_ + dz * c
                gi = int(round((u - u0) / step)); gj = int(round((w - w0) / step))
                if not (0 <= gi < nu and 0 <= gj < nw):
                    continue
                q = 8 * (gj * nu + gi); want = [0.0] * 8
                for t in range(8):
                    if slots[t] is not None:
                        want[slots[t]] += raw[q + t]
                tot = sum(want)
                if tot <= 0:
                    continue
                o = 8 * (j * W2 + i); new = [int(bl[o + t] * (1 - f) + want[t] * 255.0 / tot * f + 0.5) for t in range(8)]
                big = max(range(8), key=lambda t: new[t]); new[big] += 255 - sum(new)
                if new[big] < 0:
                    continue
                bl[o:o + 8] = bytes(new)
        n += 1
    return bl, n


ROAD_CORE = 8.0              # metres: CA's street ground is strongest this far either side of its street's centre
STRIP_FADE = 4.0             # metres over which a strip's edge, and the overlap of two strips, fade
STREET_FULL = 1.0            # metres past a road's or lane's edge its street ground is painted fully,
STREET_SOFT = STRIP_FADE     # and over which it then fades into the ground round it
ROAD_EVEN = 0.6             # how far each strip's ground leans to its road's own (all its strips together)
CA_CORE = 3.0                # metres either side of CA's street middle its street ground is taken from (CA's streets are 87% bare
                             # ground to 3 m out, 73% at 6 m, 56% at 9 m: past 3 m it is the ground beside the street, not the street)


def kept_bare(battles, margin=3.0):
    """The town squares (grown by margin metres), whose bare ground no borrowed texture may cover: a capture piece
    stands there, and grass must not grow through it."""
    out = []
    for b in battles:
        for n in (b.get('town') or {}).get('nodes', ()):
            if n.get('square'):
                w, h = n['size']; out.append(btown.footprint([-w / 2 - margin, -h / 2 - margin, w / 2 + margin, h / 2 + margin], n['at'], n['turn']))
    return out


def _kept(x, z, keep):
    for poly, (x0, z0, x1, z1) in keep:
        if x0 <= x <= x1 and z0 <= z <= z1 and btown.inside((x, z), poly):
            return True
    return False


def _boxes(polys):
    return [(p, (min(x for x, _ in p), min(z for _, z in p), max(x for x, _ in p), max(z for _, z in p))) for p in polys]


def paint_roads(paths, W2, H2, bl, ours, keep=()):
    """Paints the strips of CA's street ground each road carries ('ground_strips', see battlemap_settlement) into
    the blend image bl along the road: strip k covers k * every to k * every + len metres along it, bending with
    it; where two overlap the later fades in over STRIP_FADE metres. Across, the road gets a clean band of street
    ground: CA's ground from the middle CA_CORE metres of its street (evened out over the strip), over the road's width and
    STREET_FULL metres past each edge, fading into the ground round it over STREET_SOFT metres (CA's ground further
    from its street, its blocks' edges, would blur the street into them). Nothing is painted inside the polygons in
    keep (kept_bare). Returns (bl, how many roads were painted)."""
    bl = bl if isinstance(bl, bytearray) else bytearray(bl); n = 0; keep = _boxes(keep)
    for path in paths:
        g = path.get('ground_strips')
        if not g or len(path['points']) < 2:
            continue
        pts = [tuple(q) for q in path['points']]; every, slen, half, step = g['every'], g['len'], g['half'], g['step']
        core = (path.get('width') or 0) / 2 + STREET_FULL; reach = core + STREET_SOFT      # the street's own width, then a soft edge
        maps = [texture_map(nm, ours) for nm in g['names']]
        raws = [zlib.decompress(base64.b64decode(w)) for _, w in g['strips']]; which = [k for k, _ in g['strips']]
        na, nt = int(slen / step) + 1, int(2 * half / step) + 1
        best = {}; s0 = 0.0
        for a, b in zip(pts, pts[1:]):                                # each pixel's nearest point on the road: (distance, along, across)
            dx, dz = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dz)
            if L < 1e-6:
                continue
            ux, uz = dx / L, dz / L
            i0 = max(0, int((min(a[0], b[0]) - reach + bp.BORDER) / PX)); i1 = min(W2 - 1, int((max(a[0], b[0]) + reach + bp.BORDER) / PX) + 1)
            j0 = max(0, int((min(a[1], b[1]) - reach + bp.BORDER) / PX)); j1 = min(H2 - 1, int((max(a[1], b[1]) + reach + bp.BORDER) / PX) + 1)
            for j in range(j0, j1 + 1):
                z = j * PX - bp.BORDER
                for i in range(i0, i1 + 1):
                    x = i * PX - bp.BORDER; px, pz = x - a[0], z - a[1]
                    t = px * ux + pz * uz
                    if t < 0 or t > L:
                        continue
                    across = -px * uz + pz * ux; d = abs(across)
                    if d >= reach:
                        continue
                    k = j * W2 + i; old = best.get(k)
                    if old is None or d < old[0]:
                        best[k] = (d, s0 + t, across)
            s0 += L

        def sample(k, along, across):
            if not 0 <= k < len(raws):
                return None
            gi = int(round(along / step)); gj = int(round((across + half) / step))
            if not (0 <= gi < na and 0 <= gj < nt):
                return None
            raw = raws[k]; q = 8 * (gi * nt + gj); m = maps[which[k]]; want = [0.0] * 8
            for t in range(8):
                if m[t] is not None:
                    want[m[t]] += raw[q + t]
            tot = sum(want)
            return [v * 255.0 / tot for v in want] if tot > 0 else None

        means = {}

        def mean(k):
            """Strip k's ground averaged over the middle CA_CORE metres either side of CA's street, along its length (a
            street reads as one band, not CA's patches beside it nor its stripes along it)."""
            own = mean_of(k)
            if 'road' not in means:                                   # the road's own ground, all its strips together:
                every_ = [mean_of(j) for j in range(len(raws))]; every_ = [v for v in every_ if v]
                means['road'] = [sum(v[t] for v in every_) / len(every_) for t in range(8)] if every_ else None
            if own is None or means['road'] is None:
                return own
            return [ROAD_EVEN * r + (1 - ROAD_EVEN) * v for r, v in zip(means['road'], own)]   # each strip leans to it, so the street doesn't change colour every STRIP_EVERY m

        def mean_of(k):
            if k not in means:
                got = [sample(k, a * step, c * step) for a in range(na) for c in range(-int(CA_CORE / step), int(CA_CORE / step) + 1)]
                got = [v for v in got if v]
                means[k] = [sum(v[t] for v in got) / len(got) for t in range(8)] if got else None
            return means[k]

        for k, (d, along, across) in best.items():
            if keep and _kept((k % W2) * PX - bp.BORDER, (k // W2) * PX - bp.BORDER, keep):
                continue
            f = 1.0 if d <= core else 0.5 * (1.0 + math.cos(math.pi * (d - core) / STRIP_FADE)) if d < core + STRIP_FADE else 0.0
            si = int(along // every); a_in = along - si * every
            want = mean(si)                                          # CA's street ground, the middle of its street only, evened out
            if si > 0 and a_in < slen - every:                       # the overlap with the strip before
                prev = mean(si - 1); w = min(1.0, a_in / STRIP_FADE)
                if prev and want:
                    want = [p * (1 - w) + c * w for p, c in zip(prev, want)]
                elif prev:
                    want = prev
            if not want:
                continue
            o = 8 * k; new = [int(bl[o + t] * (1 - f) + want[t] * f + 0.5) for t in range(8)]
            big = max(range(8), key=lambda t: new[t]); new[big] += 255 - sum(new)
            if new[big] >= 0:
                bl[o:o + 8] = bytes(new)
        n += 1
    return bl, n


def seat(objects, W2, H2, h):
    """Makes the ground under each building the writer stands (see stands()) exactly level, at the 2 m grain of the
    map's images, and returns {index in objects: that level}. The painting levels the same ground at its 8 m grain
    first; between two houses a few metres apart, though, that grain can't hold two levels, so the last few
    centimetres to a metre are settled here. The biggest pieces go first; a pixel made level for one is never moved
    for another (so neighbours meet in the gap between them)."""
    ground = ground_of(W2, H2, h); locked = bytearray(W2 * H2); out = {}
    order = sorted((i for i, o in enumerate(objects) if stands(o)), key=lambda i: -(objects[i]['box'][2] - objects[i]['box'][0]) * (objects[i]['box'][3] - objects[i]['box'][1]))
    for i in order:
        o = objects[i]; b = o['box']; turn = o.get('turn', 0.0)
        inner = [b[0] - SEAT_PAST, b[1] - SEAT_PAST, b[2] + SEAT_PAST, b[3] + SEAT_PAST]
        poly = btown.footprint(inner, o['at'], turn)
        level = sum(ground(x, z) for x, z in _grid(inner, o['at'], turn, 5)) / 36.0
        xs = [a for a, _ in poly]; zs = [c for _, c in poly]; reach = SEAT_BLEND
        i0 = max(0, int((min(xs) - reach + bp.BORDER) / PX)); i1 = min(W2 - 1, int((max(xs) + reach + bp.BORDER) / PX) + 1)
        j0 = max(0, int((min(zs) - reach + bp.BORDER) / PX)); j1 = min(H2 - 1, int((max(zs) + reach + bp.BORDER) / PX) + 1)
        ring = poly + poly[:1]; mine = []
        for j in range(j0, j1 + 1):
            z = j * PX - bp.BORDER
            for ii in range(i0, i1 + 1):
                k = j * W2 + ii
                if locked[k]:
                    continue
                x = ii * PX - bp.BORDER
                if btown.inside((x, z), poly):
                    h[k] = level; mine.append(k); continue
                d = min(btown.seg_dist((x, z), ring[t], ring[t + 1]) for t in range(4))
                if d < reach:
                    wgt = 0.5 * (1.0 + math.cos(math.pi * d / reach))
                    h[k] += (level - h[k]) * wgt
        for k in mine:
            locked[k] = 1
        out[i] = level
    return out


def _grid(box, at, turn, n):
    c, s_ = math.cos(math.radians(turn)), math.sin(math.radians(turn)); x, z = at
    for a in range(n + 1):
        for b in range(n + 1):
            u = box[0] + (box[2] - box[0]) * a / n; w = box[1] + (box[3] - box[1]) * b / n
            yield x + u * c + w * s_, z - u * s_ + w * c


def under(box, at, turn, ground, n=6):
    """The ground under a building's footprint: (lowest, highest), from n x n points over its box and its corners."""
    vals = [ground(x, z) for x, z in _grid(box, at, turn, n)]
    return min(vals), max(vals)


def stands(o):
    """Whether an object is one the writer stands on the ground itself (a building or prefab whose box and base are known)."""
    return o['kind'] in ('building', 'prefab') and o.get('box') is not None and o.get('base') is not None


def quiet_areas(objects, battles, lots=()):
    """The polygons where the ground is kept as level as the painting made it: every house and capture piece, and the
    town's squares."""
    out = []
    for o in objects:
        if stands(o):
            out.append(btown.footprint(o['box'], o['at'], o.get('turn', 0.0)))
    for lot in lots:
        out.append([tuple(q) for q in lot['polygon']])
    for b in battles:
        for n in (b.get('town') or {}).get('nodes', ()):
            if n.get('square'):
                w, h = n['size']; out.append(btown.footprint([-w / 2, -h / 2, w / 2, h / 2], n['at'], n['turn']))
    return out


LAID = 0.98                  # a mask this full was laid outright (a dab), not by the slope
BLEND_ORDER = ('rock', 'scree', 'deep_mud', 'mud', 'floor', 'sand', 'grass')        # where two overlap, the earlier shows
TYPE_ORDER = ('shallows', 'deep_mud', 'mud', 'road', 'forest', 'scrub_ground', 'soft_sand', 'wet')


def blend_image(p, kit, seed=0, country=None, ground=None):
    """The texture blend image: 8 numbers a pixel (one per ground texture) that always add up to 255. With country
    (battlemap_country.mixes: a CA town's countryside, band by band of steepness) the open ground is that mix in
    patches, in place of the base texture, the second grass and the painting's rock and scree."""
    W2 = (p.cols + 2) * 128; H2 = (p.rows + 2) * 128; f = p.cell / PX; parts = kit['parts']; mats = kit.get('materials') or {}
    alt = None; mix = None
    if country:
        import battlemap_country as bco
        mix = [(k, bp.resample(v, p.w, p.h, W2, H2, f, f)) for k, v in bco.mix_layers(p, country, seed, ground).items()]
    if 'alt' in parts and not mix:                                  # everyday variety: broad soft patches of the second texture
        n = bp.fbm(p.w, p.h, p.cell, 320.0, 4, f'{seed}/alt')
        alt = array('f', [min(1.0, max(0.0, 0.5 + 2.2 * v)) * 0.85 for v in n])
    order = []                                                      # (texture slot, mask at 2 m), the first wins where they overlap
    for name in BLEND_ORDER:
        if mix and name == 'grass':
            continue                                                # (CA's mix holds the grass: scrub stands on it)
        slot = mats[name]['texture'] if name in mats else parts.get(name)
        layer = name if name in p.layers else ('scrub' if name == 'grass' else None)       # scrub stands on grass where the climate has a grass texture
        if slot and layer in p.layers and max(p.layers[layer]) > 0.01:
            src = p.layers[layer]
            if mix and name in ('rock', 'scree'):                   # CA's mix holds the rock and scree by steepness: only ground laid
                if max(src) < LAID:                                 # with them outright stays (a square's bare ground, a dab)
                    continue
                src = array('f', [v if v >= LAID else 0.0 for v in src])
            order.append((slot, bp.resample(src, p.w, p.h, W2, H2, f, f)))
    if alt is not None:
        order.append((parts['alt'], bp.resample(alt, p.w, p.h, W2, H2, f, f)))
    rough = bp.fbm(W2, H2, PX, 14.0, 2, f'{seed}/edge')              # breaks up the masks' soft edges
    out = bytearray(W2 * H2 * 8); base = parts['base'] - 1
    for y in range(H2):
        r0 = y * W2; rows = [(slot - 1, m[r0:r0 + W2]) for slot, m in order]; rr = rough[r0:r0 + W2]; o = r0 * 8
        mrows = [(k, m[r0:r0 + W2]) for k, m in mix] if mix else None
        for x in range(W2):
            left = 255; e = rr[x]
            for slot, row in rows:
                v = row[x]
                if v <= 0.004:
                    continue
                v += 1.2 * e * v * (1.0 - v)
                a = int(left * (1.0 if v > 1.0 else v) + 0.5)
                if a > 0:
                    out[o + slot] += a; left -= a
                    if left <= 0:
                        break
            if left > 0 and mrows:                                  # the open ground: CA's mix
                vs = [(k, row[x] if row[x] > 0.0 else 0.0) for k, row in mrows]; t = sum(v for _, v in vs)
                if t > 0:
                    rest = left
                    for k, v in vs:
                        a = int(left * v / t + 0.5)
                        if a > rest:
                            a = rest
                        out[o + k] += a; rest -= a
                    left = rest
            out[o + base] += left; o += 8
    return W2, H2, bytes(out)


def ground_type_image(p, kit, ground_types):
    """The ground type image: for each pixel the number of the gameplay ground type painted there (mud, ground that
    turns to mud, soft sand...), or 255 where the texture's own type stands. Returns (bytes, palette, {name: pixels})."""
    W2 = (p.cols + 2) * 128; H2 = (p.rows + 2) * 128; f = p.cell / PX; mats = kit.get('materials') or {}
    ids = {g['name']: g['id'] for g in ground_types}
    out = bytearray(b'\xff' * (W2 * H2)); counts = {}
    for name in reversed(TYPE_ORDER):                               # painted last wins, so go from the least to the most important
        m = mats.get(name)
        if not m or not m.get('sets_ground_type') or name not in p.layers or max(p.layers[name]) < 0.5:
            continue
        gid = ids[m['ground_type']]; up = bp.resample(p.layers[name], p.w, p.h, W2, H2, f, f); n = 0
        for y in range(H2):
            row = up[y * W2:(y + 1) * W2]
            if max(row) < 0.5:
                continue
            for x in [i for i, v in enumerate(row) if v >= 0.5]:
                out[y * W2 + x] = gid; n += 1
        counts[m['ground_type']] = n
    palette = [(0, 0, 0)] * 256
    for g in ground_types:
        palette[g['id']] = tuple(g['colour'])
    return bytes(out), palette, counts


# ---- layers ----------------------------------------------------------------------------------------------------
def _f(v):
    return f'{v:.3f}'.rstrip('0').rstrip('.') if abs(v) >= 0.0005 else '0'


class LayerFile:
    """Collects entities and their tree, then writes a .layer file."""
    def __init__(self, new_id):
        self.new_id = new_id; self.ents = []; self.logical = {}; self.transform = {}

    def add(self, body, parent=None, name=None):
        i = self.new_id()
        self.ents.append(f'    <entity id="{i}"' + (f' name={quoteattr(name)}' if name else '') + f'>\n{body}    </entity>\n')
        if parent:
            self.logical.setdefault(parent, []).append(i)
        return i

    def group(self, name, parent=None, export=''):
        return self.add(f'      <ECLayer export="true" bmd_export_type="{export}" draw_to_terrain_normalmap="true"/>\n', parent, name)

    def shape(self, comp, pts, y=0.0, closed=True, parent=None, name=None):
        """An entity with a polyline, placed at its first point."""
        x0, z0 = pts[0]
        body = (f'      {comp}\n      <ECTransform position="{_f(x0)} {_f(y)} {_f(z0)}" rotation="0 0 0" scale="1 1 1"/>\n      <ECTransform2D/>\n'
                f'      <ECPolyline>\n        <polyline closed="{"true" if closed else "false"}">\n'
                + ''.join(f'          <point x="{_f(x - x0)}" y="{_f(z - z0)}"/>\n' for x, z in pts) + '        </polyline>\n      </ECPolyline>\n')
        return self.add(body, parent, name)

    def write(self, path):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n<layer version="28">\n  <entities>\n'); f.writelines(self.ents); f.write('  </entities>\n  <associations>\n')
            for tag, d in (('Logical', self.logical), ('Transform', self.transform)):
                if not d:
                    f.write(f'    <{tag}/>\n'); continue
                f.write(f'    <{tag}>\n')
                for a, kids in d.items():
                    f.write(f'      <from id="{a}">\n' + ''.join(f'        <to id="{k}"/>\n' for k in kids) + '      </from>\n')
                f.write(f'    </{tag}>\n')
            f.write('  </associations>\n</layer>\n')


def logic_layer(p, battles, new_id):
    """The battle logic: a go region over the whole map, and one catchment layer per battle."""
    L = LayerFile(new_id); root = L.group('logic')
    L.shape('<ECGoRegion/>', [(0, 0), (p.W, 0), (p.W, p.H), (0, p.H)], parent=root, name='go region')
    cats = L.group('catchments', root)
    for b in battles:
        c = L.group(b['catchment'], cats, export=b['catchment'])
        cx, cz = b['centre']; y = p.at('height', cx, cz)
        if b['kind'] == 'unfortified':
            town_logic(L, c, b, p); continue
        L.add('      <ECPlayableArea/>\n      <ECPlayerDeploymentLocations deployment_locations="North,South,East,West"/>\n'
              f'      <ECTransform position="{_f(cx)} {_f(y)} {_f(cz)}" rotation="0 0 0" scale="1 1 1"/>\n      <ECTransform2D/>\n'
              f'      <ECRectangle width="{_f(b["size"])}" height="{_f(b["size"])}"/>\n', c)
        for side in b['sides']:
            z = L.add(f'      <ECDeploymentZone facing_direction="0" deployment_type="DZT_1V1" deployment_category="{b.get("category", "DZC_DEFAULT")}" '
                      f'deployment_zone_id="0" alliance_id="{side["alliance"]}" configuration="0"/>\n', c)
            L.shape('<ECDeploymentZoneRegion region_type="DZRT_ADDITIVE"/>', side['zone'], p.at('height', *side['zone'][0]), parent=z)
            if side.get('line'):
                L.shape('<ECAIHint type="AIH_DEFAULT_DEPLOYMENT_LINE"/>', side['line'], p.at('height', *side['line'][0]), closed=False, parent=c)
        for hill in b.get('hills', ()):
            L.shape('<ECAIHint type="AIH_DEFENSIVE_HILL"/>', hill, p.at('height', *hill[0]), parent=c)
    return L


def town_logic(L, c, b, p):
    """An unfortified town's battle logic, arranged as CA's Memphis source arranges a settlement's: the playable area and
    the two deployment zones with their regions; the siege AI graph (each node with its boundary under it, each street
    with its two walkway lines under it); the fort perimeter and the fort area link along it; the fort approaches; the
    capture locations, each tied to the game's logic building for it."""
    t = b['town']; cx, cz = b['centre']; h = lambda q: p.at('height', q[0], q[1])
    dz = L.group('deployment_zones', c)
    L.add('      <ECPlayableArea/>\n      <ECPlayerDeploymentLocations deployment_locations=""/>\n'
          f'      <ECTransform position="{_f(cx)} {_f(h((cx, cz)))} {_f(cz)}" rotation="0 0 0" scale="1 1 1"/>\n      <ECTransform2D/>\n'
          f'      <ECRectangle width="{_f(b["size"])}" height="{_f(b["size"])}"/>\n', dz)
    for side in b['sides']:
        z = L.add(f'      <ECDeploymentZone facing_direction="0" deployment_type="DZT_1V1" deployment_category="DZC_DEFAULT" deployment_zone_id="0" alliance_id="{side["alliance"]}" configuration="0"/>\n', dz)
        for r in side['regions']:
            L.shape(f'<ECDeploymentZoneRegion region_type="{REGION_TYPES[r["type"]]}"/>', r['polygon'], 0.0, parent=z)
    g = L.group('ai_graph', c)
    for n in t['nodes']:
        w, d = n['size']; x, z = n['at']; turn = n['turn']; U = (math.cos(math.radians(turn)), -math.sin(math.radians(turn)))      # each square lies along its road
        nid = L.add(f'      <ECSiegeAINode siege_ai_node_type="{NODE_TYPES[n["kind"]]}"/>\n      <ECTransform position="{_f(x)} 0 {_f(z)}" rotation="0 {_f(turn)} 0" scale="1 1 1"/>\n'
                    f'      <ECTransform2D/>\n      <ECRectangle width="{_f(w)}" height="{_f(d)}"/>\n', g, n['id'])
        V = (-U[1], U[0]); a, e = w / 2 + 1.0, d / 2 + 1.0
        L.shape('<ECSiegeAIBoundary/>', [(x + U[0] * i * a + V[0] * j * e, z + U[1] * i * a + V[1] * j * e) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], 0.0, parent=nid)
    for s in t['streets']:
        (ax, az), (bx, bz) = s['line']; ln = math.hypot(bx - ax, bz - az); d = ((bx - ax) / ln, (bz - az) / ln); n_ = (-d[1], d[0])
        sid = L.shape('<ECSiegeAIEdge siege_ai_edge_type="SAET_STREET"/>', s['line'], 0.0, closed=False, parent=g)
        for sg in (1, -1):                                   # the walkway lines reach 2 m into the squares at either end, so the boundaries overlap
            L.shape('<ECSiegeAIBoundary/>', [(ax - d[0] * 2 + n_[0] * sg * s['half'], az - d[1] * 2 + n_[1] * sg * s['half']), (bx + d[0] * 2 + n_[0] * sg * s['half'], bz + d[1] * 2 + n_[1] * sg * s['half'])],
                    0.0, closed=False, parent=sid)
    L.shape('<ECAIHint type="AIH_FORT_PERIMETER"/>', t['perimeter'], 0.0, parent=L.group('fort_perimeter', c))
    L.shape('<ECAISeparator type="PALT_FORT"/>', t['perimeter'], 0.0, parent=L.group('fort_area_link', c))
    ap = L.group('fort approach', c)
    for line in t['approaches']:
        L.shape('<ECAIHint type="AIH_FORT_APPROACH"/>', line, h(line[0]), closed=False, parent=ap)
    cg = L.group('capture locations', c)
    for cap in t['captures']:
        x, z = cap['at']; y = h(cap['at'])
        cid = L.add(f'      <ECCaptureLocation importance="CLIT_MAJOR" type="{cap["type"]}" flag_position="0 0" min_players="2" max_players="8" flag_facing_direction="0"/>\n'
                    f'      <ECTransform position="{_f(x)} {_f(y)} {_f(z)}" rotation="0 0 0" scale="1 1 1"/>\n      <ECTransform2D/>\n      <ECCircle radius="{_f(cap["radius"])}" is_semicircle="false"/>\n',
                    cg, f'capture_{cap["name"]}_{b["catchment"]}')
        L.add(building_xml(cap['building'], x, y, z, 0.0, capture=cid, clamp=False), cg)


def building_xml(key, x, y, z, turn, capture='', burn=False, clamp=True):
    """A building as CA's sources write one."""
    return (f'      <ECBuilding key="{key}" damage="0" indestructible="false" toggleable="false" capture_location="{capture}" export_as_prop="false" allow_in_outfield_as_prop="false"/>\n'
            '      <ECMeshRenderSettings cast_shadow="true" terrain_bent="false" camera_fade="false" brush_placed="false" terrain_blend="0.0500000007"/>\n'
            f'      <ECTransform position="{_f(x)} {_f(y)} {_f(z)}" rotation="0 {_f(turn)} 0" scale="1 1 1"/>\n'
            f'      <ECTerrainClamp active="{"true" if clamp else "false"}" clamp_to_sea_level="false" terrain_oriented="false" surface_includes_objects="false" surface_oriented="false"/>\n'
            + (f'      <ECBurn filename="{key}.burn.meta">\n        <burn filename="{key}.burn.meta"/>\n      </ECBurn>\n' if burn else '      <ECBurn filename=""/>\n'))


def roads_into(L, p, paths):
    """Roads from the map model, into the art layer, as CA's sources write a road: a spline of points about every
    12 m, each with its width, laid on the terrain, drawn with a road material. Returns how many were written."""
    g = None; n = 0
    for r in paths:
        if r['kind'] != 'road' or not r.get('material'):
            continue
        g = g or L.group('roads'); pts = r['points']; x0, z0 = pts[0]; w = _f(r['width']); rows = []
        for i, (x, z) in enumerate(pts):
            a, b = pts[max(0, i - 1)], pts[min(len(pts) - 1, i + 1)]; d = math.dist(a, b) or 1.0; k = 0.25 * d / (2 if 0 < i < len(pts) - 1 else 1)
            tx, tz = (b[0] - a[0]) / d * k, (b[1] - a[1]) / d * k; fade = 5 if i in (0, len(pts) - 1) else 50
            rows.append(f'          <point position="{_f(x - x0)},0,{_f(z - z0)}" tangent_in="{_f(-tx)},0,{_f(-tz)}" tangent_out="{_f(tx)},0,{_f(tz)}" width="{w}" terrain_offset="0" alpha_fade="{fade}" '
                        'flow_speed="0.5" foam_amount="0.100000001" length_tiling="1" width_tiling="1" normal_boost="0" caustics="1" color="40 58 66 255"/>\n')
        L.add(f'      <ECRiver/>\n      <ECTransform position="{_f(x0)} {_f(p.at("height", x0, z0))} {_f(z0)}" rotation="0 0 0" scale="1 1 1"/>\n'
              f'      <ECRiverSpline spline_step_size="4" terrain_relative="true" length_tiling="3" width_tiling="1" even_tiling="false" reverse_direction="false" '
              f'material_override="materials/{r["material"]}.xml.material" layer="0" water_type="0" current_speed="1">\n        <spline closed="false">\n' + ''.join(rows) + '        </spline>\n      </ECRiverSpline>\n', g)
        n += 1
    return n


def objects_into(L, p, objects, burns=None, ground=None, levels=None):
    """Buildings and prefabs from the map model, into the art layer. One whose box and base are known (see stands())
    is stood on the finished ground by the writer, as CA places its houses: not clamped, its origin set so its base
    (the height above its origin where it meets the ground) is a little below the ground under it: the level seat()
    made there, or else the lowest ground under its footprint. Others are clamped to the ground. Returns how many of
    each kind were written."""
    counts = Counter(); g = None; gp = None
    for n, o in enumerate(objects):
        if o['kind'] == 'plant':                               # a plant CA placed by hand in one of its clusters
            gp = gp or L.group('town plants'); x, z = o['at']; sc = _f(o.get('scale', 1.0))
            y = ground(x, z) if ground is not None else p.at('height', x, z)
            L.add(f'      <ECVegetation key="{o["key"]}" windlimit="1e+10"/>\n'
                  f'      <ECTransform position="{_f(x)} {_f(y)} {_f(z)}" rotation="0 {_f(o.get("turn", 0.0))} 0" scale="{sc} {sc} {sc}"/>\n'
                  '      <ECTerrainClamp active="true" clamp_to_sea_level="false" terrain_oriented="false" surface_includes_objects="false" surface_oriented="false"/>\n', gp, 'ca:' + str(o.get('lot', '')))
            counts['plant'] += 1; continue
        if o['kind'] not in ('building', 'prefab'):
            continue
        g = g or L.group('buildings'); x, z = o['at']; turn = o.get('turn', 0.0)
        if o.get('face') and ground is not None:              # a cliff piece facing a terrace's step: set at its foot, stood on the final ground
            t = bterr.foot(o['face'], ground)
            if t:
                lx, lz = o['face']['low']; x += lx * t; z += lz * t
            y = bterr.stand_face(o['face'], ground, o.get('scale', 1.0)); sc = _f(o.get('scale', 1.0))
            if y is None:
                counts['cliff left out'] += 1; continue
            L.add(building_xml(o['key'], x, y, z, turn, clamp=False).replace('scale="1 1 1"', f'scale="{sc} {sc} {sc}"'), g, 'ca:terrace'); counts['cliff'] += 1
            continue
        if 'above' in o:                                       # a piece of one of CA's clusters: its height above CA's ground, pressed in under it
            terrain = o.get('follows') == 'terrain' or ground is None
            y = (ground(x, z) if ground is not None else p.at('height', x, z)) + (0.0 if terrain else o['above'])
            sc = _f(o.get('scale', 1.0)); name = 'ca:' + str(o.get('lot', ''))
            if o['kind'] == 'building':
                body = building_xml(o['key'], x, y, z, turn, burn=bool(burns and burns(o['key'])), clamp=terrain).replace('scale="1 1 1"', f'scale="{sc} {sc} {sc}"')
            else:
                body = (f'      <ECPrefab key="{o["key"]}"/>\n      <ECTransform position="{_f(x)} {_f(y)} {_f(z)}" rotation="0 {_f(turn)} 0" scale="{sc} {sc} {sc}"/>\n'
                        f'      <ECTerrainClamp active="{"true" if terrain else "false"}" clamp_to_sea_level="false" terrain_oriented="false" surface_includes_objects="false" surface_oriented="false"/>\n')
            L.add(body, g, name); counts[o['kind']] += 1
            continue
        if ground is not None and stands(o):
            lo = levels[n] if levels and n in levels else under(o['box'], o['at'], turn, ground)[0]
            y = lo - SINK - o['base']; clamp = False
        else:
            y = p.at('height', x, z); clamp = True
        if o['kind'] == 'building':
            L.add(building_xml(o['key'], x, y, z, turn, burn=bool(burns and burns(o['key'])), clamp=clamp), g)
        else:
            L.add(f'      <ECPrefab key="{o["key"]}"/>\n      <ECTransform position="{_f(x)} {_f(y)} {_f(z)}" rotation="0 {_f(turn)} 0" scale="1 1 1"/>\n'
                  f'      <ECTerrainClamp active="{"true" if clamp else "false"}" clamp_to_sea_level="false" terrain_oriented="false" surface_includes_objects="false" surface_oriented="false"/>\n', g)
        counts[o['kind']] += 1
    return counts


def plants_layer(p, kit, new_id, seed=0, thin=1.0):
    """Every tree, bush and stone, scattered from the painting's cover layers with the kit's models and mix."""
    L = LayerFile(new_id); rng = random.Random(f'{seed}/plants'); counts = Counter()
    clamp = '      <ECTerrainClamp active="true" clamp_to_sea_level="false" terrain_oriented="false" surface_includes_objects="false" surface_oriented="false"/>\n'
    ha = p.cell * p.cell / 10000.0
    for cls in ('trees', 'scrub', 'stones'):
        spec = kit['plants'].get(cls); a = p.layers.get(cls)
        if not spec or a is None:
            continue
        g = L.group(cls); models = spec['models']; weights = [m[1] for m in models]; per = spec['per_ha'] * ha * thin
        for j in range(p.h):
            z0 = p.z_of(j)
            if not (-96 <= z0 <= p.H + 96):
                continue
            for i in range(p.w):
                d = a[j * p.w + i]
                if d < 0.03:
                    continue
                x0 = p.x_of(i)
                if not (-96 <= x0 <= p.W + 96):
                    continue
                e = d * per; n = int(e) + (1 if rng.random() < e - int(e) else 0)
                for _ in range(n):
                    x = x0 + (rng.random() - 0.5) * p.cell; z = z0 + (rng.random() - 0.5) * p.cell
                    m = rng.choices(models, weights)[0]; s = rng.uniform(m[2], m[3])
                    L.add(f'      <ECVegetation key="{m[0]}" windlimit="1e+10"/>\n'
                          f'      <ECTransform position="{_f(x)} {_f(p.at("height", x, z))} {_f(z)}" rotation="0 {_f(rng.uniform(0, 360))} 0" scale="{_f(s)} {_f(s)} {_f(s)}"/>\n' + clamp, g)
                    counts[cls] += 1
    return L, counts


# ---- project files ---------------------------------------------------------------------------------------------
def _attrs(d):
    return ' '.join(f'{k}={quoteattr(str(v))}' for k, v in d.items())


def tile_project(p, kit, colour, ids, seed):
    W2 = (p.cols + 2) * 128; H2 = (p.rows + 2) * 128; size = f'{W2}x{H2}'
    tdb = dict(kit['tile_database']); tdb['colour'] = f'{colour[0]} {colour[1]} {colour[2]} 255'
    r = random.Random(f'{seed}/project')
    maps = [('Height', size, [('height', 'height', '1', '1')]), ('Blend8', size, [('blend', 'base', '1', '1')]),
            ('GroundType', size, [('ground_type', 'Layer 1', '0', '0.203')]), ('ColorOverlay', size, [('color_overlay', 'notes', '0', '1')]),
            ('ShoreWaves', '2048x2048', [('shore_waves', 'base', '1', '1')]), ('ShoreFoam', '2048x2048', [('shore_foam', 'base', '1', '1')])]
    s = ['<?xml version="1.0" encoding="UTF-8"?>', f'<project version="20" id="{ids["project"]}">', '  <pc type="QTU::ProjectTile">',
         f'    <data database="battle" size="{p.cols}x{p.rows}" triangle_density="{kit.get("triangle_density") or "128"}">',
         f'      <data {_attrs(kit["settings"])}>', f'        <tile_database {_attrs(tdb)}/>',
         f'        <procedural vegetation_seed="{r.randrange(1, 2 ** 31)}" vfx_seed="{r.randrange(1, 2 ** 31)}" grass_seed="{r.randrange(1, 2 ** 31)}"/>',
         f'        <water_plane_parameters {_attrs(kit["water"])}/>', '      </data>', '      <cells version="1"/>', '    </data>', '  </pc>',
         '  <pc type="QTU::Scene">', '    <data version="28">']
    for key, label in (('logic', 'Default'), ('art', 'Art')):
        s += [f'      <entity id="{ids[key]}" name="{label}">', '        <ECFileLayer export="true" bmd_export_type="" draw_to_terrain_normalmap="true"/>', '      </entity>']
    s += ['    </data>', '  </pc>', '  <pc type="QTU::Terrain">']
    for kind, sz, layers in maps:
        s += ['    <pc type="QTU::TerrainMap">', f'      <data type="{kind}" size="{sz}" id="{ids["map_" + kind]}"/>']
        for key, label, vis, op in layers:
            s += ['      <pc type="QTU::TerrainMapLayer">', f'        <data id="{ids[key]}" name="{label}" visible="{vis}" opacity="{op}"/>', '      </pc>']
        s.append('    </pc>')
    s += ['  </pc>', '</project>', '']
    return '\n'.join(s)


def battle_project(name, kit):
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<project version="20" id="1513f2c37bebbe4">
  <pc type="QTU::ProjectTileMap">
    <data terrain_setup="terrain/battles/{name}/" world_width="0" global_lighting="" ambient_light_environments="">
      <water_plane_parameters {_attrs(kit["water"])}/>
    </data>
  </pc>
  <pc type="QTU::Scene">
    <data version="28">
      <entity id="1831806bb9e0a06" name="Default">
        <ECFileLayer export="true" bmd_export_type="" draw_to_terrain_normalmap="true"/>
      </entity>
    </data>
  </pc>
  <pc type="QTU::Terrain">
    <pc type="QTU::TerrainMap">
      <data type="LowFrequencyHeight" size="512x512" id="15351ee902aa4e5"/>
      <pc type="QTU::TerrainMapLayer">
        <data id="1513f2c37bdbbe1" name="base" visible="1" opacity="1" hack_skip_id="1"/>
      </pc>
    </pc>
    <pc type="QTU::TerrainMap">
      <data type="LowFrequencyHeightSea" size="128x128" id="15351ee902aa4e6"/>
      <pc type="QTU::TerrainMapLayer">
        <data id="1513f2c37bdbbe2" name="base" visible="1" opacity="1" hack_skip_id="1"/>
      </pc>
    </pc>
    <pc type="QTU::TerrainMap">
      <data type="ShoreWaves" size="2048x2048" id="183180337d909e5"/>
      <pc type="QTU::TerrainMapLayer">
        <data id="183180337d909e6" name="base" visible="1" opacity="1"/>
      </pc>
    </pc>
    <pc type="QTU::TerrainMap">
      <data type="ShoreFoam" size="2048x2048" id="183180337e509e7"/>
      <pc type="QTU::TerrainMapLayer">
        <data id="183180337e509e8" name="base" visible="1" opacity="1"/>
      </pc>
    </pc>
  </pc>
</project>
'''


def tile_cells(cols, rows):
    """Where a map of this size sits in a battle's 64 x 64 tile map (centred): (first column, first row), and the
    battle position of the map's corner. Tile map rows run against z: the bottom row is the lowest z."""
    cx0 = 32 - cols // 2; cy0 = 32 - rows // 2
    return cx0, cy0, ((cx0 - 32) * bp.TILE, (31 - (cy0 + rows - 1)) * bp.TILE)


def write_battle(folder, name, p, kit, battles, colour, raw_data, new_id):
    """The battle folder. Returns a list of what could not be written."""
    missing = []; os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name + '.terry'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(battle_project(name, kit))
    cx0, cy0, (ox, oz) = tile_cells(p.cols, p.rows)
    L = LayerFile(new_id)
    for b in battles:
        x, z = b['centre']; y = p.at('height', x, z); sz = _f(b['size'])
        c = L.add(f'      <ECBattleCatchmentArea type="{CATCHMENT_TYPES[b["kind"]]}" redirect_to="" ambient_light_environments="" culture="" procedural="false"/>\n'
                  '      <ECPlayerDeploymentLocations deployment_locations="North,South,East,West"/>\n'
                  f'      <ECTransform position="{_f(x + ox)} {_f(y)} {_f(z + oz)}" rotation="0 0 0" scale="1 1 1"/>\n      <ECTransform2D/>\n'
                  f'      <ECRectangle width="{sz}" height="{sz}"/>\n      <ECTileAlignment/>\n', name=b['catchment'])
        k = L.add('      <ECBattleCatchmentAreaBoundary/>\n      <ECTransform position="0 0 0" rotation="0 0 0" scale="1 1 1"/>\n      <ECTransform2D/>\n'
                  f'      <ECRectangle width="{sz}" height="{sz}"/>\n', c, 'Boundary')
        L.transform[c] = [k]
    L.write(os.path.join(folder, f'{name}.1831806bb9e0a06.layer'))
    blank = bytes([255]) * (2048 * 2048); grey = [(i, i, i) for i in range(256)]
    bt.write_tiff(os.path.join(folder, f'{name}.shore_waves.183180337d909e6.tif'), 2048, 2048, blank, palette=grey)
    bt.write_tiff(os.path.join(folder, f'{name}.shore_foam.183180337e509e8.tif'), 2048, 2048, blank, palette=grey)
    src = os.path.join(raw_data, 'terrain', 'battles', kit['battle']) if raw_data else None
    background = None
    if src and os.path.exists(os.path.join(src, 'tile_map.png')):
        w, h, rgb = bt.read_png(os.path.join(src, 'tile_map.png'))
        cells = [tuple(rgb[i:i + 3]) for i in range(0, len(rgb), 3)]
        if (w, h) == (64, 64):
            background = Counter(cells).most_common(1)[0][0]; own = cells[32 * 64 + 32]
            cells = [background if c == own else c for c in cells]         # take CA's own map out of its surroundings
            for y in range(cy0, cy0 + p.rows):
                for x in range(cx0, cx0 + p.cols):
                    cells[y * 64 + x] = colour
            bt.write_png(os.path.join(folder, 'tile_map.png'), 64, 64, b''.join(bytes(c) for c in cells))
    if background is None:
        missing.append(f"tile_map.png (needs {kit['battle']}/tile_map.png from the Assembly Kit's terrain/battles)")
    for fn in ('lf_heights.tif', 'lf_sea_heights.tif', 'climate_map.png'):
        if src and os.path.exists(os.path.join(src, fn)):
            shutil.copyfile(os.path.join(src, fn), os.path.join(folder, fn))
        elif not (src and os.path.isdir(src)):               # CA's own battle of this climate may lack the file (the oasis one has only lf_heights): then ours does too
            missing.append(f"{fn} (copied from {kit['battle']} in the Assembly Kit's terrain/battles)")
    return missing


def write_map(out, name, p, kit, battles, raw_data=None, seed=0, detail=0.35, thin=1.0, log=print, ground_types=None, objects=(), burns=None, paths=(), lots=(), terraces=(), country=None):
    """Writes the whole source for one map under 'out'. battles: [{kind, catchment, centre, size, sides: [{alliance,
    zone, line}], hills}] in map metres. Returns {'tile': folder, 'battle': folder, 'missing': [...], 'plants': counts}."""
    new_id = _ids(name)
    ids = {k: new_id() for k in ('project', 'logic', 'art', 'height', 'blend', 'ground_type', 'color_overlay', 'shore_waves', 'shore_foam',
                                 'map_Height', 'map_Blend8', 'map_GroundType', 'map_ColorOverlay', 'map_ShoreWaves', 'map_ShoreFoam')}
    tile = os.path.join(out, 'terrain', 'tiles', 'battle', '_assembly_kit', name); os.makedirs(tile, exist_ok=True)
    for f in os.listdir(tile):                                       # a rebuilt map replaces its old files (ids stay the same)
        if f.startswith(name + '.'):
            os.remove(os.path.join(tile, f))
    taken = []
    src = os.path.join(raw_data, 'terrain', 'battles', kit['battle'], 'tile_map.png') if raw_data else None
    if src and os.path.exists(src):
        w, h, rgb = bt.read_png(src); taken = list({tuple(rgb[i:i + 3]) for i in range(0, len(rgb), 3)})
    colour = tile_colour(name, taken)
    with open(os.path.join(tile, name + '.terry'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(tile_project(p, kit, colour, ids, seed))
    log('heights...'); W2, H2, h = heights_image(p, detail, seed, quiet_areas(objects, battles, lots))
    terrace(terraces, W2, H2, h)                                     # the town's platforms first, then each cluster's own ground on them
    press(lots, W2, H2, h, terraces)
    objects = list(objects); levels = seat(objects, W2, H2, h)
    bt.write_tiff(os.path.join(tile, f'{name}.height.{ids["height"]}.tif'), W2, H2, h, bits=32, fmt='f', strip_bytes=2 * W2 * 4)
    ours = [kit['settings'].get(f'texture_{i}', '') for i in range(1, 9)]
    bands = None
    if country:                                                      # a CA town's countryside, in the map's own textures
        import battlemap_country as bco
        bands = bco.mixes(country, ours, texture_map) or None
        log(f"ground textures (the countryside as CA's {country.get('town', 'town')})...")
    else:
        log('ground textures...')
    _, _, bl = blend_image(p, kit, seed, bands, ground_of(W2, H2, h) if bands else None)
    bare = kept_bare(battles)
    bl, _ = paint_lots(lots, W2, H2, bl, ours, bare)                 # each cluster's own ground (and CA's ground round it), then CA's street
    bl, _ = paint_roads(paths, W2, H2, bl, ours, bare)               # ground along the roads and lanes over it, so they run clear between the blocks
    bt.write_tiff(os.path.join(tile, f'{name}.blend.{ids["blend"]}.tif'), W2, H2, bl, spp=8, photometric=1)
    painted = {}
    if ground_types:                                                 # gameplay ground types, with the game's own colours as CA's files have them
        gt, pal, painted = ground_type_image(p, kit, ground_types)
        bt.write_tiff(os.path.join(tile, f'{name}.ground_type.{ids["ground_type"]}.tif'), W2, H2, gt, palette=pal)
    else:
        bt.write_tiff(os.path.join(tile, f'{name}.ground_type.{ids["ground_type"]}.tif'), W2, H2, bytes([255]) * (W2 * H2))    # 255: no ground type painted
    bt.write_tiff(os.path.join(tile, f'{name}.color_overlay.{ids["color_overlay"]}.tif'), W2, H2, bytes(W2 * H2 * 4), spp=4, lzw=False, strip_bytes=2 * W2 * 4)
    blank = bytes([255]) * (2048 * 2048); grey = [(i, i, i) for i in range(256)]
    bt.write_tiff(os.path.join(tile, f'{name}.shore_waves.{ids["shore_waves"]}.tif'), 2048, 2048, blank, palette=grey)
    bt.write_tiff(os.path.join(tile, f'{name}.shore_foam.{ids["shore_foam"]}.tif'), 2048, 2048, blank, palette=grey)
    log('battle logic and plants...')
    logic_layer(p, battles, new_id).write(os.path.join(tile, f'{name}.{ids["logic"]}.layer'))
    art, counts = plants_layer(p, kit, new_id, seed, thin)
    counts.update(objects_into(art, p, objects, burns, ground_of(W2, H2, h), levels))
    n_roads = roads_into(art, p, paths)
    if n_roads:
        counts['road'] = n_roads
    art.write(os.path.join(tile, f'{name}.{ids["art"]}.layer'))
    battle = os.path.join(out, 'terrain', 'battles', name)
    missing = write_battle(battle, name, p, kit, battles, colour, raw_data, new_id)
    return {'tile': tile, 'battle': battle, 'missing': missing, 'plants': dict(counts), 'colour': colour, 'ground_types': painted}
