"""Reads CA's compiled battle maps: the form every map ships in, inside the game's packs.

The Assembly Kit holds the editable sources of only three maps; the packs hold all of them compiled
(terrain/tiles/battle/<set>/<map>/). 'Extract CA towns.bat' copies the small towns out to out\\extracted. A map's
folder holds, among others:
  bmd_data.bin                      every building and prefab of the map, in the prefab format (FASTBIN0) that
                                    battlemap_catalogue.read_prefab reads; heights tagged BHM_ABSOLUTE (above sea
                                    level) or BHM_TERRAIN (on the ground)
  catchment_NN_layer_bmd_data.bin   the pieces of one battle's own layer (barricades, a quarry...)
  <climate>.tree_list.bin           plants: per model, its instances (x, y, z, scale, a flag, and in version 3 a
                                    marker). The marker 10010 marks the forest BOB grows from the ground textures;
                                    the rest are placed by hand. Version 2 (some Troy maps) has no marker: there
                                    the two can't be told apart (grown: None)
  hf_height_map.data                heights every 2 m over the map ('CHMF', version 5): 16-bit values between the
                                    map's lowest and highest point, in 16 x 16 blocks: most a 3-byte head (0x80 +
                                    bits per value - 1, the block's lowest value) then each value's rise above it;
                                    the rest a palette (a head byte n, then n + 1 16-bit values, then each value's
                                    index into them in as few bits as hold n); both packed least significant bit
                                    first, row by row
  prefabs/<map>_minor_logic.bmd     (outside the map's folder) a small town's battle logic: its AI's area and entry
                                    nodes and streets as 2D shapes about the prefab's origin; the map places the
                                    prefab (one of its pieces), which sets them in the map
  blend0.dds, blend1.dds            the ground textures: 4 weights a pixel each (DXT5), the map's 8 textures in the
                                    order red0 green0 blue0 alpha0 red1 green1 blue1 alpha1, adding up to about 255;
                                    a pixel every 2 m with a 256 m border round the map (the Terry source's own frame)
  _tile_database/tiles/<set>_<map>.xml  (outside the map's folder) names those 8 textures ('texture_set')
Checked against the one town whose source the kit also has (phar_anatolian_hit_low_360_01_14x10): 5,134 of its
5,658 pieces, all but 39 of the rest in a layer CA left out of the build; 9,015 of 9,067 hand-placed plants at the
same spot; heights within 9 cm (median). Not read: decals (their models are named in bmd_data.bin, their places
not yet decoded), roads (compiled into a 3D model), the last row and column of heights and a few rare kinds of
height block (filled from their neighbours). Standard library only.
"""
import glob, math, os, re, struct
from array import array

import battlemap_catalogue as bcat

GROWN = 10010.0          # the marker on plants BOB grows from the ground textures
CELL = 2.0               # metres between height values


def _yaw(m):
    """The turn (degrees) of a piece from its ground-plane matrix, as battlemap_town.footprint writes turns. Exact
    for an upright piece; only rough for a tilted one (CA tilts many rocks and cliff pieces)."""
    m00, m02, m20, m22 = m
    return math.degrees(math.atan2(-m02, m00)) % 360.0         # from the piece's own x axis alone: its stretch may differ along z


def read_pieces(folder):
    """Every building and prefab: [{kind, key, at [x, z], y, turn, scale, follows, file}]; file is the .bin it came
    from ('bmd_data' for the whole map, 'catchment_02' for one battle's layer...)."""
    out = []
    for p in sorted(glob.glob(os.path.join(folder, '*bmd_data.bin'))):
        name = os.path.basename(p)[:-len('.bin')]
        tag = 'bmd_data' if name == 'bmd_data' else name.replace('_layer_bmd_data', '').replace('_bmd_data', '')
        if tag == 'bmd_nogo_data':
            continue
        with open(p, 'rb') as f:
            for kind, key, m, (x, y, z), follows in bcat.read_prefab(f.read()):
                out.append({'kind': kind, 'key': key, 'at': [x, z], 'y': y, 'turn': round(_yaw(m), 3),
                            'scale': round(math.hypot(m[0], m[1]), 4), 'follows': follows, 'file': tag})
    return out


def read_plants(folder):
    """Plants: [{key, at [x, z], y, scale, grown}]; grown: made by BOB from the ground textures, not placed by hand
    (None where the file doesn't say)."""
    out = []
    for p in sorted(glob.glob(os.path.join(folder, '*.tree_list.bin'))):
        with open(p, 'rb') as f:
            d = f.read()
        if d[:8] != b'FASTBIN0':
            continue
        ver = struct.unpack_from('<H', d, 8)[0]; size = {2: 17, 3: 21}.get(ver)
        if size is None:
            continue
        n = struct.unpack_from('<I', d, 10)[0]; q = 14
        for _ in range(n):
            ln = struct.unpack_from('<H', d, q)[0]; key = d[q + 2:q + 2 + ln].decode('ascii', 'replace'); q += 2 + ln
            c = struct.unpack_from('<I', d, q)[0]; q += 4
            short = key[len('BattleTerrain/vegetation/'):] if key.lower().startswith('battleterrain/vegetation/') else key   # as the sources write it: trees/<family>/<model>
            for _ in range(c):
                x, y, z, s = struct.unpack_from('<4f', d, q)
                grown = abs(struct.unpack_from('<f', d, q + 17)[0] - GROWN) < 0.5 if size == 21 else None
                q += size
                out.append({'key': short, 'at': [x, z], 'y': y, 'scale': s, 'grown': grown})
    return out


LOGIC_NAMES = rb'(PALT_FORT|AIH_[A-Z_]+|DAC_[A-Z_]+|standard additive|standard subtractive|guerrilla exclusion additive|guerrilla exclusion subtractive)'


def read_logic(data):
    """The shapes in a compiled logic prefab: [{name, shape [(x, z)], sides}] about its own origin. Nodes and street
    edges carry their outline; a street edge also its two sides."""
    import re
    out = []

    def pts(o):
        if o + 4 > len(data):
            return None, o
        n = struct.unpack_from('<I', data, o)[0]
        if not 0 < n < 400 or o + 4 + 8 * n > len(data):
            return None, o
        v = struct.unpack_from(f'<{2 * n}f', data, o + 4)
        return [(v[i], v[i + 1]) for i in range(0, 2 * n, 2)], o + 4 + 8 * n
    for m in re.finditer(LOGIC_NAMES, data):
        name = m.group().decode()
        if m.start() < 2 or struct.unpack_from('<H', data, m.start() - 2)[0] != len(name):
            continue
        rec = {'name': name, 'shape': None, 'sides': None}; o = m.end()
        if name.endswith('_NODE'):
            rec['shape'], _ = pts(o + 4)
        elif name == 'AIH_SIEGE_STREET_EDGE':
            a, o2 = pts(o + 4); b, o3 = pts(o2); c, _ = pts(o3); rec['shape'] = a; rec['sides'] = [b, c]
        elif name == 'AIH_SIEGE_AREA_CONNECTION_EDGE':
            rec['shape'], _ = pts(o + 4)
        elif not name.startswith('DAC_'):
            rec['shape'], _ = pts(o)
        out.append(rec)
    return out


def streets(cmap, extracted=bcat.EXTRACTED):
    """A small town's AI streets in map metres: [[(x, z)...]], from its logic prefab (placed among its pieces), or
    None if the prefab hasn't been extracted."""
    inst = next((p for p in cmap.pieces if p['kind'] == 'prefab' and p['key'].endswith('_minor_logic')), None)
    if inst is None:
        return None
    path = os.path.join(extracted, 'prefabs', inst['key'] + '.bmd')
    if not os.path.exists(path):
        return None
    with open(path, 'rb') as f:
        recs = read_logic(f.read())
    c, s = math.cos(math.radians(inst['turn'])), math.sin(math.radians(inst['turn'])); x0, z0 = inst['at']
    return [[(x0 + u * c + w * s, z0 - u * s + w * c) for u, w in r['shape']] for r in recs if r['name'] == 'AIH_SIEGE_STREET_EDGE' and r['shape']]


class Heights:
    """The map's heights every 2 m from its corner: h.at(x, z) in metres."""
    def __init__(self, w, h, values, filled):
        self.w, self.h, self.values, self.filled = w, h, values, filled

    def at(self, x, z):
        u = min(self.w - 1.001, max(0.0, x / CELL)); v = min(self.h - 1.001, max(0.0, z / CELL))
        i, j = int(u), int(v); u -= i; v -= j; k = j * self.w + i; a = self.values
        return a[k] * (1 - u) * (1 - v) + a[k + 1] * u * (1 - v) + a[k + self.w] * (1 - u) * v + a[k + self.w + 1] * u * v


def read_heights(folder):
    """The heights (Heights), or None if the map has no height file or it is not the known kind."""
    p = os.path.join(folder, 'hf_height_map.data')
    if not os.path.exists(p):
        return None
    with open(p, 'rb') as f:
        d = f.read()
    if d[:4] != b'CHMF' or struct.unpack_from('<I', d, 4)[0] != 5:
        return None
    w, h = struct.unpack_from('<2I', d, 8); lo, hi = struct.unpack_from('<2f', d, 24)
    bw, bh = (w + 15) // 16, (h + 15) // 16; n = bw * bh
    if struct.unpack_from('<I', d, 60)[0] != n:
        return None
    offs = list(struct.unpack_from(f'<{n}I', d, 68)); base = 68 + 4 * n; offs.append(len(d) - base)
    W = bw * 16; q = array('H', bytes(2 * W * bh * 16)); known = bytearray(n)
    for b in range(n):
        s = d[base + offs[b]:base + offs[b + 1]]
        if len(s) < 3:
            continue                                   # an empty block: filled below
        by, bx = divmod(b, bw); r0 = by * 16 * W + bx * 16
        if s[0] == 143:                                # every value as it is (the block modes as decoded by MrJox's
            if len(s) < 1 + 512:                       # warscape_community_editor, docs/formats/tile_binary.md, GPL-3)
                continue
            vals = struct.unpack_from('<256H', s, 1)
            for i in range(256):
                q[r0 + (i >> 4) * W + (i & 15)] = vals[i]
        elif s[0] >> 4 == 8:                           # the lowest value and each value's rise above it
            bits = (s[0] & 0xF) + 1; v0 = s[1] | (s[2] << 8)
            if len(s) < 3 + 32 * bits:
                continue
            raw = int.from_bytes(s[3:3 + 32 * bits], 'little'); mask = (1 << bits) - 1
            for i in range(256):
                q[r0 + (i >> 4) * W + (i & 15)] = min(65535, v0 + ((raw >> (i * bits)) & mask))
        elif s[0] < 0x80:                              # a palette: head + 1 values, then each value's index into them
            P = s[0] + 1; bits = (P - 1).bit_length()
            if len(s) < 1 + 2 * P + (256 * bits + 7) // 8:
                continue
            pal = struct.unpack_from(f'<{P}H', s, 1); raw = int.from_bytes(s[1 + 2 * P:], 'little'); mask = (1 << bits) - 1
            for i in range(256):
                q[r0 + (i >> 4) * W + (i & 15)] = pal[min(P - 1, (raw >> (i * bits)) & mask)]
        else:
            continue                                   # a kind not seen yet: filled below
        known[b] = 1
    filled = n - sum(known)
    for b in range(n):                                 # a block not read takes the nearest read block's edge values
        if known[b]:
            continue
        by, bx = divmod(b, bw)
        for dx, dy in ((-1, 0), (0, -1), (1, 0), (0, 1), (-1, -1)):
            x2, y2 = bx + dx, by + dy
            if 0 <= x2 < bw and 0 <= y2 < bh and known[y2 * bw + x2]:
                for r in range(16):
                    for c in range(16):
                        sr = 15 if dy == -1 else 0 if dy == 1 else r; sc = 15 if dx == -1 else 0 if dx == 1 else c
                        q[(by * 16 + r) * W + bx * 16 + c] = q[(y2 * 16 + sr) * W + x2 * 16 + sc]
                break
    k = (hi - lo) / 65535.0
    vals = array('f', [lo + k * q[j * W + i] for j in range(h) for i in range(w)])
    return Heights(w, h, vals, filled)


BORDER = 256.0           # metres of the ground images outside the map, on every side


def read_dds(data):
    """The top image of a DDS file: (width, height, channels, pixels), pixels a bytes of width x height x channels
    with rows from the top. DXT1 and DXT5 give 4 channels (RGBA); 8-bit luminance gives 1."""
    if data[:4] != b'DDS ':
        raise ValueError('not a DDS file')
    h, w = struct.unpack_from('<2I', data, 12)
    pf_flags, four = struct.unpack_from('<I4s', data, 80)
    bits = struct.unpack_from('<I', data, 88)[0]
    off = 128
    if four in (b'DXT1', b'DXT5'):
        dxt5 = four == b'DXT5'; size = 16 if dxt5 else 8
        bw, bh = (w + 3) // 4, (h + 3) // 4
        out = bytearray(w * h * 4)
        five = [c * 255 // 31 for c in range(32)]; six = [c * 255 // 63 for c in range(64)]
        for by in range(bh):
            for bx in range(bw):
                p = off + (by * bw + bx) * size
                if dxt5:
                    a0, a1 = data[p], data[p + 1]; ab = int.from_bytes(data[p + 2:p + 8], 'little')
                    al = ([a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]) if a0 > a1 else \
                         ([a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255])
                    p += 8
                c0, c1, cb = struct.unpack_from('<HHI', data, p)
                r0, g0, b0 = five[c0 >> 11], six[(c0 >> 5) & 63], five[c0 & 31]
                r1, g1, b1 = five[c1 >> 11], six[(c1 >> 5) & 63], five[c1 & 31]
                if c0 > c1 or dxt5:
                    pal = ((r0, g0, b0, 255), (r1, g1, b1, 255), ((2 * r0 + r1) // 3, (2 * g0 + g1) // 3, (2 * b0 + b1) // 3, 255),
                           ((r0 + 2 * r1) // 3, (g0 + 2 * g1) // 3, (b0 + 2 * b1) // 3, 255))
                else:
                    pal = ((r0, g0, b0, 255), (r1, g1, b1, 255), ((r0 + r1) // 2, (g0 + g1) // 2, (b0 + b1) // 2, 255), (0, 0, 0, 0))
                for k in range(16):
                    y = by * 4 + (k >> 2); x = bx * 4 + (k & 3)
                    if x >= w or y >= h:
                        continue
                    c = pal[(cb >> (2 * k)) & 3]; q = (y * w + x) * 4
                    out[q] = c[0]; out[q + 1] = c[1]; out[q + 2] = c[2]
                    out[q + 3] = al[(ab >> (3 * k)) & 7] if dxt5 else c[3]
        return w, h, 4, bytes(out)
    if pf_flags & 0x20000 and bits == 8:
        return w, h, 1, data[off:off + w * h]
    raise ValueError(f'a kind of DDS not read here: {four!r}, flags {pf_flags:#x}, {bits} bits')


def texture_names(tile_set, name, extracted=bcat.EXTRACTED):
    """The 8 ground textures of a compiled map, in blend order, from its tile database entry; None if not extracted."""
    p = os.path.join(extracted, 'terrain', 'tiles', 'battle', '_tile_database', 'tiles', f'{tile_set}_{name}.xml')
    try:
        text = open(p, encoding='utf-8', errors='replace').read()
    except OSError:
        return None
    m = re.search(r'<texture_set\b[^>]*>', text)
    if not m:
        return None
    a = dict(re.findall(r"(\w+)='([^']*)'", m.group(0)))
    names = [a.get(f'{c}{i}', '') for i in (0, 1) for c in ('red', 'green', 'blue', 'alpha')]
    return names if any(names) else None


class Ground:
    """A compiled map's ground textures: names (8) and weights(x, z) -> 8 numbers 0-255 at a map point."""
    def __init__(self, names, w, h, b0, b1):
        self.names = names; self.w, self.h = w, h; self.b0, self.b1 = b0, b1

    def weights(self, x, z):
        i = int((x + BORDER) / CELL); j = int((z + BORDER) / CELL)
        if not (0 <= i < self.w and 0 <= j < self.h):
            return None
        k = 4 * (j * self.w + i); a, b = self.b0, self.b1
        return (a[k], a[k + 1], a[k + 2], a[k + 3], b[k], b[k + 1], b[k + 2], b[k + 3])


def read_ground(folder, extracted=bcat.EXTRACTED):
    """A compiled map's Ground, or None where its blend files or texture names haven't been extracted."""
    name = os.path.basename(os.path.normpath(folder)); tile_set = os.path.basename(os.path.dirname(os.path.normpath(folder)))
    names = texture_names(tile_set, name, extracted)
    try:
        d0 = open(os.path.join(folder, 'blend0.dds'), 'rb').read(); d1 = open(os.path.join(folder, 'blend1.dds'), 'rb').read()
    except OSError:
        return None
    if not names:
        return None
    w, h, _, b0 = read_dds(d0); w1, h1, _, b1 = read_dds(d1)
    if (w, h) != (w1, h1):
        return None
    return Ground(names, w, h, b0, b1)


class CompiledMap:
    """One of CA's compiled maps: name, folder, pieces, plants, heights; W, H its size in metres; ground (its
    textures, read when first asked for; None where not extracted)."""
    def __init__(self, folder, heights=True):
        self.folder = folder; self.name = os.path.basename(os.path.normpath(folder)); self._ground = False
        self.pieces = read_pieces(folder); self.plants = read_plants(folder)
        self.heights = read_heights(folder) if heights else None
        self.W = (self.heights.w - 1) * CELL if self.heights else None
        self.H = (self.heights.h - 1) * CELL if self.heights else None

    @property
    def ground(self):
        if self._ground is False:
            self._ground = read_ground(self.folder)
        return self._ground

    def summary(self):
        hand = sum(1 for p in self.plants if p['grown'] is False); grown = sum(1 for p in self.plants if p['grown'])
        unknown = len(self.plants) - hand - grown
        return (f"{self.name}: {len(self.pieces)} pieces ({sum(1 for p in self.pieces if p['kind'] == 'prefab')} prefabs), "
                f"{hand} plants placed by hand, {grown} grown" + (f", {unknown} not marked either way" if unknown else '')
                + (f", {self.W:.0f} x {self.H:.0f} m" if self.W else ''))


def towns(extracted=bcat.EXTRACTED):
    """The compiled small towns extracted so far: [folder]."""
    root = os.path.join(extracted, 'terrain', 'tiles', 'battle')
    return sorted(os.path.dirname(p) for p in glob.glob(os.path.join(root, '*minor_settlement*', '*', 'bmd_data.bin')))


if __name__ == '__main__':
    import sys
    for f in sys.argv[1:] or towns():
        print(CompiledMap(f, heights=False).summary())
