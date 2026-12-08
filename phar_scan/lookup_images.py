"""Recolour the game's campaign lookup images (16-bit palette-indexed TGA, R16 DDS, 1/4 minimap)
for regions split off another region. Rows run from the top of the map; hex rows from the bottom.

    py lookup_images.py <game lookup folder> <out folder> <map.hex> <new region key> <r,g,b> [...]
"""
import os, struct, sys

TGA, DDS, MINI = 'phar_comb_lookup.tga', 'phar_comb_lookup.dds', 'phar_comb_lookup_minimap.tga'


def read_tga(data):
    idl, cmt, it, cmo, cml, cmd, xo, yo, w, h, bpp, desc = struct.unpack_from('<BBBHHBHHHHBB', data, 0)
    assert cmt == 1 and it == 1 and cmd == 32 and bpp == 16, 'unexpected lookup TGA format'
    pal_off = 18 + idl
    pal = [data[pal_off + 4 * i:pal_off + 4 * i + 4] for i in range(cml)]
    px_off = pal_off + 4 * cml
    return {'hdr': bytearray(data[:pal_off]), 'pal': pal, 'w': w, 'h': h,
            'px': bytearray(data[px_off:px_off + 2 * w * h]), 'rest': data[px_off + 2 * w * h:]}


def write_tga(t):
    hdr = t['hdr']; struct.pack_into('<H', hdr, 5, len(t['pal']))
    return bytes(hdr) + b''.join(t['pal']) + bytes(t['px']) + t['rest']


def palette_index(t, rgb):
    bgra = bytes((rgb[2], rgb[1], rgb[0], 255))
    if bgra in t['pal']:
        return t['pal'].index(bgra)
    t['pal'].append(bgra)
    return len(t['pal']) - 1


def apply(folder, out, m, splits, log=print):
    """splits: [(new key, (r,g,b), from rgb)]: pixels of the old colour on the new region's hexes."""
    changes = []
    for key, rgb, old_rgb in splits:
        new = m.regions.index(key)
        hexes = [(x, y) for y in range(m.height) for x in range(m.width) if m.region(x, y) == new]
        changes.append((key, hexes, rgb, old_rgb))
    apply_changes(folder, out, m, changes, log)


def apply_changes(folder, out, m, changes, log=print):
    """changes: [(label, hexes [(x, row from the bottom)], new (r,g,b), old (r,g,b))], applied in order: on those
    hexes, pixels of the old colour take the new one (lookup, its DDS copy and the 1/4 minimap)."""
    big = read_tga(open(os.path.join(folder, TGA), 'rb').read())
    mini = read_tga(open(os.path.join(folder, MINI), 'rb').read())
    W, H = big['w'], big['h']
    assert (W, H) == (m.width, m.height), 'lookup and map.hex sizes differ'
    mw, mh = mini['w'], mini['h']
    for label, hexes, rgb, old_rgb in changes:
        oi = palette_index(big, old_rgb); ni = palette_index(big, rgb)
        mo = palette_index(mini, old_rgb); mn = palette_index(mini, rgb)
        n = k = 0
        for x, row in hexes:
            yi = H - 1 - row
            o = 2 * (yi * W + x)
            if struct.unpack_from('<H', big['px'], o)[0] != oi:
                continue
            struct.pack_into('<H', big['px'], o, ni); n += 1
            if x % 4 == 0 and yi % 4 == 0 and x // 4 < mw and yi // 4 < mh:
                q = 2 * ((yi // 4) * mw + x // 4)
                if struct.unpack_from('<H', mini['px'], q)[0] == mo:
                    struct.pack_into('<H', mini['px'], q, mn); k += 1
        log(f'{label}: {n} lookup pixels, {k} minimap pixels, palette index {ni}')
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, TGA), 'wb').write(write_tga(big))
    open(os.path.join(out, MINI), 'wb').write(write_tga(mini))
    dds = bytearray(open(os.path.join(folder, DDS), 'rb').read())
    assert dds[:4] == b'DDS ' and dds[84:88] == b'DX10' and struct.unpack_from('<I', dds, 128)[0] == 56
    dds[148:148 + len(big['px'])] = big['px']                  # same R16 indices as the TGA
    open(os.path.join(out, DDS), 'wb').write(bytes(dds))


if __name__ == '__main__':
    from maphex import MapHex
    folder, out, hexp = sys.argv[1:4]
    m = MapHex(open(hexp, 'rb').read())
    args = sys.argv[4:]
    splits = [(args[i], tuple(map(int, args[i + 1].split(','))), tuple(map(int, args[i + 2].split(','))))
              for i in range(0, len(args), 3)]
    apply(folder, out, m, splits)
