"""Read and write CAIME/Assembly Kit map.hex files (Pharaoh Dynasties layout), after CAIME's MapHexFile.

Plain Python (no numpy). Hexes are 16 bytes each, row-major, row 0 at the bottom of the map.
Flat-top hexes: a hex's neighbours depend on whether its column is even or odd.
"""
import struct, zlib

# (dq, dr) per direction 0..5, for even and odd columns
DIRS = (((0, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0)),
        ((0, 1), (1, 1), (1, 0), (0, -1), (-1, 0), (-1, 1)))


class MapHex:
    def __init__(self, data):
        self.raw = data
        self.crc_ok = zlib.crc32(data[:-4]) == struct.unpack_from('<I', data, len(data) - 4)[0]
        p = 0
        self.major, self.minor = struct.unpack_from('<ii', data, p); p += 8
        self.timestamp = data[p:p + 8]; p += 8
        self.game, p = self._str(data, p)
        self.name, p = self._str(data, p)
        n = struct.unpack_from('<i', data, p)[0]; p += 4
        self.types = list(struct.unpack_from('<%di' % n, data, p)); p += 4 * n
        self.regions, p = self._strs(data, p)
        self.head_end = p
        for _ in range(4):                       # land/sea ground types, climates, attritions
            _, p = self._strs(data, p)
        n = struct.unpack_from('<i', data, p)[0]; p += 4   # campaign mask names
        for _ in range(n):
            _, p = self._str(data, p); p += 4
        self.mid_end = p
        for _ in range(2):                       # land and sea colours
            n = struct.unpack_from('<i', data, p)[0]; p += 4 + 4 * n
        self.colours_end = p
        self.width, self.height = struct.unpack_from('<II', data, p); p += 8
        self.hex_start = p
        size = self.width * self.height * 16
        self.hexes = bytearray(data[p:p + size]); p += size
        self.tail = data[p:-4]

    @staticmethod
    def _str(d, p):
        n = struct.unpack_from('<i', d, p)[0]; p += 4
        return d[p:p + n].decode('ascii'), p + n

    def _strs(self, d, p):
        n = struct.unpack_from('<i', d, p)[0]; p += 4; out = []
        for _ in range(n):
            s, p = self._str(d, p); out.append(s)
        return out, p

    def _o(self, x, y):
        return (y * self.width + x) * 16

    def region(self, x, y):
        o = self._o(x, y)
        return ((self.hexes[o + 1] << 5) | (self.hexes[o] >> 3)) - 1

    def set_region(self, x, y, combined_index):
        o, v = self._o(x, y), combined_index + 1
        self.hexes[o] = (self.hexes[o] & 0x07) | ((v << 3) & 0xF8)
        self.hexes[o + 1] = (v >> 5) & 0xFF

    def town_slot(self, x, y):
        return (self.hexes[self._o(x, y) + 2] >> 4) - 1

    def passable(self, x, y):
        return not self.hexes[self._o(x, y) + 2] & 0x08

    def set_town(self, x, y, slot):
        o = self._o(x, y)
        self.hexes[o + 2] = (self.hexes[o + 2] & 0x0F) | (((slot + 1) & 0x0F) << 4)
        self.hexes[o + 3] |= 1                   # town sprawl

    def edge_mask(self, x, y):
        return self.hexes[self._o(x, y) + 15] >> 2

    def neighbours(self, x, y):
        for d, (dq, dr) in enumerate(DIRS[x & 1]):
            nx, ny = x + dq, y + dr
            if 0 <= nx < self.width and 0 <= ny < self.height:
                yield d, nx, ny

    def update_edge_masks(self, x0, y0, x1, y1):
        """Border edge masks (towards neighbours of another region) for hexes in the box."""
        changed = 0
        for y in range(max(0, y0), min(self.height, y1 + 1)):
            for x in range(max(0, x0), min(self.width, x1 + 1)):
                r, mask = self.region(x, y), 0
                for d, nx, ny in self.neighbours(x, y):
                    if self.region(nx, ny) != r:
                        mask |= 1 << d
                o = self._o(x, y) + 15
                new = (self.hexes[o] & 0x03) | (mask << 2)
                if new != self.hexes[o]:
                    self.hexes[o] = new; changed += 1
        return changed

    def write(self):
        out = bytearray(struct.pack('<ii', self.major, self.minor) + self.timestamp)
        for s in (self.game, self.name):
            out += struct.pack('<i', len(s)) + s.encode('ascii')
        out += struct.pack('<i', len(self.types)) + struct.pack('<%di' % len(self.types), *self.types)
        out += struct.pack('<i', len(self.regions))
        for s in self.regions:
            out += struct.pack('<i', len(s)) + s.encode('ascii')
        out += self.raw[self.head_end:self.hex_start]
        out += self.hexes + self.tail
        out += struct.pack('<I', zlib.crc32(bytes(out)))
        return bytes(out)
