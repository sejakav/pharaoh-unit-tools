"""A small animated PNG (APNG) writer and reader, pure Python (zlib only).

Written by a separate AI (Claude), not the original author of phar_scan. 8 Dec 2026 (roadmap A4: the unit editor's
clip previews, made by card_render_blender.py). Browsers play APNG in a plain <img>, looping.

write(path, frames, palette, delays) takes frames as lists of rows of palette indices (bytes or bytearray per row,
all frames the same size), a palette of up to 256 (r, g, b), and per frame a delay in milliseconds. Frames after the
first are stored as the rectangle that changed, so a still background costs nothing.
"""
import struct
import zlib

SIGNATURE = b'\x89PNG\r\n\x1a\n'


def _chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)


def _changed(prev, cur):
    """(x0, y0, x1, y1) of the rectangle where cur differs from prev (x1, y1 exclusive), or None."""
    rows = [y for y in range(len(cur)) if cur[y] != prev[y]]
    if not rows:
        return None
    y0, y1 = rows[0], rows[-1] + 1
    x0, x1 = len(cur[0]), 0
    for y in range(y0, y1):
        a, b = prev[y], cur[y]
        if a == b:
            continue
        lo = next(i for i in range(len(b)) if a[i] != b[i])
        hi = next(i for i in range(len(b) - 1, -1, -1) if a[i] != b[i]) + 1
        x0, x1 = min(x0, lo), max(x1, hi)
    return x0, y0, x1, y1


def _idat(rows, x0, y0, x1, y1):
    raw = b''.join(b'\x00' + bytes(rows[y][x0:x1]) for y in range(y0, y1))
    return zlib.compress(raw, 9)


def write(path, frames, palette, delays, loops=0):
    """An APNG of palette-indexed frames. Returns the number of bytes written."""
    if not frames:
        raise ValueError('no frames')
    h, w = len(frames[0]), len(frames[0][0])
    if any(len(f) != h or any(len(r) != w for r in f) for f in frames):
        raise ValueError('frames differ in size')
    if len(delays) != len(frames):
        raise ValueError('one delay per frame')
    plte = b''.join(struct.pack('BBB', *[max(0, min(255, int(c))) for c in rgb]) for rgb in palette[:256])
    out = [SIGNATURE, _chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 3, 0, 0, 0)), _chunk(b'PLTE', plte),
           _chunk(b'acTL', struct.pack('>II', len(frames), loops))]
    seq = 0
    prev = None
    for k, (rows, ms) in enumerate(zip(frames, delays)):
        rect = (0, 0, w, h) if prev is None else (_changed(prev, rows) or (0, 0, 1, 1))
        x0, y0, x1, y1 = rect
        out.append(_chunk(b'fcTL', struct.pack('>IIIIIHHBB', seq, x1 - x0, y1 - y0, x0, y0,
                                               max(1, int(round(ms))), 1000, 0, 0)))
        seq += 1
        data = _idat(rows, x0, y0, x1, y1)
        if k == 0:
            out.append(_chunk(b'IDAT', data))
        else:
            out.append(_chunk(b'fdAT', struct.pack('>I', seq) + data))
            seq += 1
        prev = rows
    out.append(_chunk(b'IEND', b''))
    blob = b''.join(out)
    with open(path, 'wb') as fh:
        fh.write(blob)
    return len(blob)


def read(path_or_bytes):
    """{'width', 'height', 'palette', 'frames': [{'rows', 'delay_ms', 'rect'}], 'loops'}: the frames composed (each a
    full picture of palette indices). Only what write() makes: 8-bit palette, filter 0, dispose/blend 0."""
    b = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else open(path_or_bytes, 'rb').read()
    if b[:8] != SIGNATURE:
        raise ValueError('not a PNG')
    i, frames, pal, loops, cur, w, h = 8, [], [], 0, None, 0, 0
    pending = None
    canvas = None
    while i < len(b):
        n = struct.unpack_from('>I', b, i)[0]
        kind, data = b[i + 4:i + 8], b[i + 8:i + 8 + n]
        if zlib.crc32(kind + data) & 0xffffffff != struct.unpack_from('>I', b, i + 8 + n)[0]:
            raise ValueError(f'bad CRC in {kind!r}')
        i += 12 + n
        if kind == b'IHDR':
            w, h, depth, ctype = struct.unpack_from('>IIBB', data)
            if depth != 8 or ctype != 3:
                raise ValueError('only 8-bit palette pictures')
            canvas = [bytearray(w) for _ in range(h)]
        elif kind == b'PLTE':
            pal = [tuple(data[k:k + 3]) for k in range(0, len(data), 3)]
        elif kind == b'acTL':
            loops = struct.unpack_from('>II', data)[1]
        elif kind == b'fcTL':
            _s, fw, fh, fx, fy, dn, dd = struct.unpack_from('>IIIIIHH', data)
            pending = (fw, fh, fx, fy, 1000.0 * dn / (dd or 100))
        elif kind in (b'IDAT', b'fdAT') and pending:
            raw = zlib.decompress(data if kind == b'IDAT' else data[4:])
            fw, fh, fx, fy, ms = pending
            for y in range(fh):
                row = raw[y * (fw + 1):(y + 1) * (fw + 1)]
                if row[0] != 0:
                    raise ValueError('only filter 0')
                canvas[fy + y][fx:fx + fw] = row[1:]
            frames.append({'rows': [bytes(r) for r in canvas], 'delay_ms': ms, 'rect': (fx, fy, fw, fh)})
            pending = None
    return {'width': w, 'height': h, 'palette': pal, 'frames': frames, 'loops': loops}
