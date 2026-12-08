"""Split a region of a CAIME/Assembly Kit map.hex (Pharaoh Dynasties) without saving in CAIME.

CAIME's save scrambles region numbers on a Dynasties map once a region is added, so map edits
are written here and CAIME only reads the map to process it.

    py map_split.py <map.hex in> <map.hex out> <spec.json>

spec: {"region": new key, "from": old key, "hexes": [[x, y], ...], "town": [[x, y], ...]}
The new region goes last in the combined region list, so its campaign_map_regions index must be
the next free one. Town hexes get main slot 0 and town sprawl. Border edge masks are recomputed.
"""
import json, os, sys
from maphex import MapHex


def split(m, spec, log=print):
    key, frm = spec['region'], spec['from']
    if key in m.regions:
        raise SystemExit(f'{key} is already on the map')
    if frm not in m.regions:
        raise SystemExit(f'{frm} is not on the map')
    src = m.regions.index(frm)
    hexes = {tuple(h) for h in spec['hexes']}
    for x, y in hexes:
        if m.region(x, y) != src:
            raise SystemExit(f'hex {x},{y} is not in {frm}')
    town = {tuple(h) for h in spec.get('town', [])}
    for x, y in town:
        if (x, y) not in hexes:
            raise SystemExit(f'town hex {x},{y} is not in the new region')
        if not m.passable(x, y):
            raise SystemExit(f'town hex {x},{y} is impassable')
    new = len(m.regions)
    m.regions.append(key); m.types.append(1)            # 1 = land
    for x, y in hexes:
        m.set_region(x, y, new)
    for x, y in town:
        m.set_town(x, y, 0)
    xs = [x for x, _ in hexes]; ys = [y for _, y in hexes]
    changed = m.update_edge_masks(min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1)
    log(f'{key}: {len(hexes)} hexes taken from {frm}, town {len(town)} hexes, {changed} border hexes updated')
    return m


def main(argv):
    if len(argv) < 3:
        print(__doc__); return 2
    src, dst = argv[0], argv[1]
    m = MapHex(open(src, 'rb').read())
    if not m.crc_ok:
        print('Warning: the input map.hex fails its checksum')
    for spec in argv[2:]:
        split(m, json.load(open(spec)))
    data = m.write()
    tmp = dst + '.tmp'
    open(tmp, 'wb').write(data)
    os.replace(tmp, dst)
    print('Written', dst)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
