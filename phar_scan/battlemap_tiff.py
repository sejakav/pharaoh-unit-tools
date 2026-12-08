"""Reads and writes the image files a battle map source uses, with the standard library only.

TIFF: strips, uncompressed or LZW (what CA's Terry sources use: float heights, 8-channel texture blends, 8-bit ground
types, 16-bit low-detail heights). PNG: 8-bit grey, RGB, RGBA or palette, not interlaced (tile maps, climate maps).
"""
import struct, zlib
from array import array

_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 11: 4, 12: 8}


# ---- LZW as TIFF uses it (most significant bit first, early change) ------------------------------------------
def lzw_encode(data):
    out = bytearray(); buf = 0; nbits = 0; width = 9; nxt = 258; d = {}
    buf = 256; nbits = 9                                   # every strip starts with a clear code
    it = iter(data)
    try:
        w = next(it)
    except StopIteration:
        w = None
    if w is not None:
        get = d.get
        for c in it:
            k = (w << 8) | c
            v = get(k)
            if v is not None:
                w = v; continue
            buf = (buf << width) | w; nbits += width
            while nbits >= 8:
                nbits -= 8; out.append((buf >> nbits) & 255)
            buf &= (1 << nbits) - 1
            d[k] = nxt; nxt += 1; w = c
            if nxt == 4094:                                # table full: clear and start again
                buf = (buf << width) | 256; nbits += width
                while nbits >= 8:
                    nbits -= 8; out.append((buf >> nbits) & 255)
                buf &= (1 << nbits) - 1
                d = {}; get = d.get; nxt = 258; width = 9
            elif nxt == (1 << width) and width < 12:       # the encoder widens after adding entry 511, 1023, 2047
                width += 1
        buf = (buf << width) | w; nbits += width
        if nxt + 1 == (1 << width) and width < 12:         # the decoder adds an entry for this last code too
            width += 1
    buf = (buf << width) | 257; nbits += width             # end of information
    while nbits >= 8:
        nbits -= 8; out.append((buf >> nbits) & 255)
    if nbits:
        out.append((buf << (8 - nbits)) & 255)
    return bytes(out)


def lzw_decode(data, expected=0):
    out = bytearray(); table = [bytes((i,)) for i in range(256)] + [b'', b'']
    width = 9; buf = 0; nbits = 0; prev = None; n = 258
    for byte in data:
        buf = (buf << 8) | byte; nbits += 8
        if nbits < width:
            continue
        nbits -= width; code = (buf >> nbits) & ((1 << width) - 1); buf &= (1 << nbits) - 1
        if code == 256:
            del table[258:]; n = 258; width = 9; prev = None; continue
        if code == 257:
            break
        if prev is None:
            s = table[code]
        elif code < n:
            s = table[code]; table.append(prev + s[:1]); n += 1
        else:
            s = prev + prev[:1]; table.append(s); n += 1
        out += s; prev = s
        if n + 1 == (1 << width) and width < 12:
            width += 1
        if expected and len(out) >= expected:
            break
    return bytes(out)


# ---- TIFF ----------------------------------------------------------------------------------------------------
class Tiff:
    """A read image: width, height, samples per pixel, bits per sample, format ('u', 'i' or 'f'), data (bytes, rows from the top)."""
    def __init__(self, w, h, spp, bits, fmt, data, palette=None):
        self.w, self.h, self.spp, self.bits, self.fmt, self.data, self.palette = w, h, spp, bits, fmt, data, palette

    def values(self):
        """All samples as an array (floats for float images, ints otherwise), row by row."""
        code = {('f', 32): 'f', ('u', 8): 'B', ('u', 16): 'H', ('u', 32): 'I', ('i', 16): 'h', ('i', 32): 'i'}[(self.fmt, self.bits)]
        a = array(code); a.frombytes(self.data[:self.w * self.h * self.spp * self.bits // 8]); return a


def _tags(f):
    """The short and long tags of a TIFF's first image: {tag: [values]}, and the byte order."""
    d = f.read(8); bo = '<' if d[:2] == b'II' else '>'
    if d[2:4] not in (b'*\0', b'\0*'):
        raise ValueError('not a TIFF file')
    f.seek(struct.unpack(bo + 'I', d[4:8])[0]); n = struct.unpack(bo + 'H', f.read(2))[0]; raw = f.read(n * 12); t = {}
    for i in range(n):
        tag, ty, c, v = struct.unpack(bo + 'HHI4s', raw[i * 12:i * 12 + 12])
        if ty not in (3, 4):
            continue
        size = _SIZES[ty] * c
        if size > 4:
            f.seek(struct.unpack(bo + 'I', v)[0]); v = f.read(size)
        t[tag] = list(struct.unpack(bo + ('H' if ty == 3 else 'I') * c, v[:size]))
    return t, bo


def tiff_info(path):
    """(width, height, samples, bits, format, compression) without reading the pixels."""
    with open(path, 'rb') as f:
        t, _ = _tags(f)
    return t[256][0], t[257][0], t.get(277, [1])[0], t.get(258, [1])[0], {1: 'u', 2: 'i', 3: 'f'}[t.get(339, [1])[0]], t.get(259, [1])[0]


def read_tiff(path, rows=None, every=1):
    """Reads a strip TIFF. rows=(first, last) reads only those rows; every=n keeps only each nth row (strips
    without a wanted row aren't unpacked). The result's data and height then cover just the rows kept."""
    with open(path, 'rb') as f:
        try:
            t, bo = _tags(f)
        except ValueError as e:
            raise ValueError(f'{path}: {e}')
        f.seek(0); d = f.read()
    w, h = t[256][0], t[257][0]; spp = t.get(277, [1])[0]; bits = t.get(258, [1])[0]
    comp = t.get(259, [1])[0]; fmt = {1: 'u', 2: 'i', 3: 'f'}[t.get(339, [1])[0]]
    if comp not in (1, 5):
        raise ValueError(f'{path}: compression {comp} is not supported (only none and LZW)')
    if t.get(317, [1])[0] != 1 or t.get(284, [1])[0] != 1 or 322 in t:
        raise ValueError(f'{path}: predictor, planar or tiled TIFFs are not supported')
    rps = t.get(278, [h])[0]; row_bytes = w * spp * bits // 8
    first, last = rows if rows else (0, h - 1)
    out = bytearray()
    for i, (o, nb) in enumerate(zip(t[273], t[279])):
        r0 = i * rps; r1 = min(h, r0 + rps) - 1
        if r1 < first or r0 > last:
            continue
        keep = [r for r in range(max(first, r0), min(last, r1) + 1) if (r - first) % every == 0]
        if not keep:
            continue
        want = (r1 - r0 + 1) * row_bytes
        s = d[o:o + nb] if comp == 1 else lzw_decode(d[o:o + nb], want)
        if len(s) < want:
            raise ValueError(f'{path}: strip {i} is short')
        if every == 1:
            out += s[(keep[0] - r0) * row_bytes:(keep[-1] - r0 + 1) * row_bytes]
        else:
            for r in keep:
                out += s[(r - r0) * row_bytes:(r - r0 + 1) * row_bytes]
    data = bytes(out)
    if bo == '>' and bits > 8:                              # give the caller native little-endian samples
        a = array({16: 'H', 32: 'I'}[bits]); a.frombytes(data); a.byteswap(); data = a.tobytes()
    pal = None
    if 320 in t:
        m = t[320]; k = len(m) // 3; pal = [(m[i] >> 8, m[k + i] >> 8, m[2 * k + i] >> 8) for i in range(k)]
    return Tiff(w, len(data) // row_bytes, spp, bits, fmt, data, pal)


def write_tiff(path, w, h, data, spp=1, bits=8, fmt='u', lzw=True, photometric=None, strip_bytes=32768, palette=None):
    """Writes little-endian strips. data: bytes or an array, rows from the top, samples interleaved.
    palette: 256 (r, g, b) colours makes an 8-bit image a palette image, as CA's ground type and shore images are."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        data = data.tobytes()
    row_bytes = w * spp * bits // 8
    if len(data) != row_bytes * h:
        raise ValueError(f'{path}: {len(data)} bytes of pixels for a {w} x {h} image of {row_bytes} bytes a row')
    rps = max(1, min(h, strip_bytes // row_bytes))
    strips = []
    for r in range(0, h, rps):
        s = data[r * row_bytes:min(h, r + rps) * row_bytes]
        strips.append(lzw_encode(s) if lzw else bytes(s))
    if photometric is None:
        photometric = 3 if palette else 2 if (spp in (3, 4) and bits == 8) else 1
    body = bytearray(b'II*\0\0\0\0\0'); offs = []
    for s in strips:
        offs.append(len(body)); body += s
        if len(body) & 1:
            body += b'\0'
    extra = bytearray(); tags = []

    def tag(num, ty, vals):
        code = {3: 'H', 4: 'I'}[ty]; raw = struct.pack('<' + code * len(vals), *vals)
        if len(raw) <= 4:
            tags.append((num, ty, len(vals), raw.ljust(4, b'\0')))
        else:
            tags.append((num, ty, len(vals), None, bytes(raw)))
    tag(256, 4, [w]); tag(257, 4, [h]); tag(258, 3, [bits] * spp); tag(259, 3, [5 if lzw else 1]); tag(262, 3, [photometric])
    tag(273, 4, offs); tag(277, 3, [spp]); tag(278, 4, [rps]); tag(279, 4, [len(s) for s in strips]); tag(284, 3, [1])
    if spp == 4 and photometric == 2:
        tag(338, 3, [2])                                   # the fourth sample is alpha
    if palette:
        tag(320, 3, [c[k] * 257 for k in range(3) for c in palette])
    tag(339, 3, [{'u': 1, 'i': 2, 'f': 3}[fmt]] * spp)
    ifd_at = len(body); extra_at = ifd_at + 2 + 12 * len(tags) + 4
    ifd = bytearray(struct.pack('<H', len(tags)))
    for tg in sorted(tags):
        if tg[3] is not None:
            ifd += struct.pack('<HHI4s', tg[0], tg[1], tg[2], tg[3])
        else:
            ifd += struct.pack('<HHII', tg[0], tg[1], tg[2], extra_at + len(extra)); extra += tg[4]
            if len(extra) & 1:
                extra += b'\0'
    ifd += struct.pack('<I', 0)
    body[4:8] = struct.pack('<I', ifd_at)
    with open(path, 'wb') as f:
        f.write(body); f.write(ifd); f.write(extra)


# ---- PNG -----------------------------------------------------------------------------------------------------
def write_png(path, w, h, rows, channels=3):
    """rows: bytes of w*h*channels samples (1 grey, 3 RGB, 4 RGBA), rows from the top. Returns the file's bytes if path is None."""
    raw = bytearray(); rb = w * channels
    for y in range(h):
        raw.append(0); raw += rows[y * rb:(y + 1) * rb]

    def chunk(k, d):
        return struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d) & 0xffffffff)
    out = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, {1: 0, 3: 2, 4: 6}[channels], 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b''))
    if path is None:
        return out
    with open(path, 'wb') as f:
        f.write(out)


def read_png(path):
    """(width, height, RGB bytes) of an 8-bit, non-interlaced PNG."""
    with open(path, 'rb') as f:
        d = f.read()
    if d[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError(f'{path}: not a PNG file')
    p = 8; idat = bytearray(); pal = None
    while p < len(d):
        n, k = struct.unpack('>I4s', d[p:p + 8]); c = d[p + 8:p + 8 + n]; p += 12 + n
        if k == b'IHDR':
            w, h, depth, ctype, _, _, lace = struct.unpack('>IIBBBBB', c)
            if depth != 8 or lace:
                raise ValueError(f'{path}: only 8-bit, non-interlaced PNGs are supported')
        elif k == b'PLTE':
            pal = c
        elif k == b'IDAT':
            idat += c
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]; rb = w * ch; raw = zlib.decompress(bytes(idat)); out = bytearray(); prev = bytearray(rb)
    for y in range(h):
        ft = raw[y * (rb + 1)]; row = bytearray(raw[y * (rb + 1) + 1:(y + 1) * (rb + 1)])
        for i in range(rb):
            a = row[i - ch] if i >= ch else 0; b = prev[i]; c2 = prev[i - ch] if i >= ch else 0
            if ft == 1:
                row[i] = (row[i] + a) & 255
            elif ft == 2:
                row[i] = (row[i] + b) & 255
            elif ft == 3:
                row[i] = (row[i] + ((a + b) >> 1)) & 255
            elif ft == 4:
                pa, pb, pc = abs(b - c2), abs(a - c2), abs(a + b - 2 * c2)
                row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c2)) & 255
        out += row; prev = row
    rgb = bytearray()
    for i in range(0, len(out), ch):
        if ctype == 3:
            rgb += pal[out[i] * 3:out[i] * 3 + 3]
        elif ctype in (0, 4):
            rgb += bytes((out[i],)) * 3
        else:
            rgb += out[i:i + 3]
    return w, h, bytes(rgb)
