"""Minimal reader for CA's ESF 'CAAB' (ABCA) files: node tree with offsets."""
import struct
FIXED = {0x01:1,0x02:1,0x03:2,0x04:4,0x05:8,0x06:1,0x07:2,0x08:4,0x09:8,0x0a:4,0x0b:8,0x0c:8,0x0d:12,0x0e:4,0x0f:4,0x10:2,
         0x21:4,0x25:4,0x23:1,0x24:2,0x12:0,0x13:0,0x14:0,0x15:0,0x16:1,0x17:2,0x18:3,0x19:0,0x1a:1,0x1b:2,0x1c:3,0x1d:0}
class Esf:
    def __init__(self, data):
        self.b = data
        off = struct.unpack_from('<I', data, 12)[0]
        n = struct.unpack_from('<H', data, off)[0]; p = off + 2; self.names = []
        for _ in range(n):
            l = struct.unpack_from('<H', data, p)[0]; p += 2; self.names.append(data[p:p+l].decode('latin1')); p += l
        self.end_nodes = off
    def size(self, p):
        r = 0
        while True:
            c = self.b[p]; p += 1; r = (r << 7) | (c & 0x7f)
            if not c & 0x80: return r, p
    def info(self, p, code, root=False):
        if root or code & 0x20:
            ni, ver = struct.unpack_from('<HB', self.b, p); return self.names[ni], ver, p + 3
        ni = ((code & 1) << 8) | self.b[p]; return self.names[ni], (code & 31) >> 1, p + 1
    def node(self, p, path, out, root=False):
        """Parse node at p; append (path, kind, start, end, extra) for records/blocks/values; return end."""
        start = p; code = self.b[p]; p += 1
        if code & 0x80 or root:
            name, ver, p = self.info(p, code, root)
            if code & 0x40 and not root:      # record block
                sz, p = self.size(p)
                cnt, p = self.size(p); end = p + sz
                out.append((path + '/' + name, 'block', start, end, cnt))
                for i in range(cnt):
                    esz, p = self.size(p); eend = p + esz
                    epath = f'{path}/{name}[{i}]'
                    out.append((epath, 'entry', p, eend, None))
                    k = 0
                    while p < eend:
                        p = self.node(p, epath + f'/{k}', out); k += 1
                return end
            sz, p = self.size(p); end = p + sz
            out.append((path + '/' + name, 'record', start, end, ver))
            k = 0
            while p < end:
                p = self.node(p, path + '/' + name + f'/{k}', out); k += 1
            return end
        if 0x41 <= code < 0x80:
            sz, p = self.size(p)
            out.append((path, f'array{code:02x}', start, p + sz, (p, sz)))
            return p + sz
        if code in FIXED:
            out.append((path, f'v{code:02x}', start, p + FIXED[code], p))
            return p + FIXED[code]
        raise ValueError(f'type {code:#x} at {start}')
    def tree(self):
        out = []
        self.node(16, '', out, root=True)
        return out

def strings(e):
    """(utf16 by id, ascii by id) from the tables after the node names."""
    b = e.b; off = struct.unpack_from('<I', b, 12)[0]
    n = struct.unpack_from('<H', b, off)[0]; p = off + 2
    for _ in range(n):
        l = struct.unpack_from('<H', b, p)[0]; p += 2 + l
    out = []
    for wide in (True, False):
        c = struct.unpack_from('<i', b, p)[0]; p += 4; d = {}
        for _ in range(c):
            l = struct.unpack_from('<H', b, p)[0]; p += 2
            s = b[p:p + l * (2 if wide else 1)].decode('utf-16-le' if wide else 'latin1'); p += l * (2 if wide else 1)
            d[struct.unpack_from('<i', b, p)[0]] = s; p += 4
        out.append(d)
    return out
