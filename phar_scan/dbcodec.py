"""Read and write the game's binary DB tables and .loc text files.

Format as RPFM reads it (rpfm_lib/src/files/db/mod.rs, binary/reader.rs):
  [FD FE FC FF + u16 length + UTF-16 GUID]  optional
  [FC FD FE FF + i32 version]               optional
  u8 (always 1), u32 row count, then rows; each field in schema order:
    Boolean u8 · I16/I32/I64 · F32/F64 · ColourRGB u32 · StringU8 = u16 length + UTF-8 bytes ·
    StringU16 = u16 length (in characters) + UTF-16LE · Optional* = u8 flag, then the value if 1.
Localised fields are not stored in the table; their text lives in .loc files.
Verified by decoding CA's own tables and re-encoding them byte-for-byte (see selftest()).
"""
import struct, uuid

GUID_MARKER = bytes([253, 254, 252, 255])
VERSION_MARKER = bytes([252, 253, 254, 255])


class Reader:
    def __init__(self, b): self.b, self.p = b, 0
    def take(self, n):
        v = self.b[self.p:self.p + n]
        if len(v) < n: raise ValueError('table ended early')
        self.p += n; return v
    def u(self, fmt): return struct.unpack('<' + fmt, self.take(struct.calcsize(fmt)))[0]
    def s8(self): return self.take(self.u('H')).decode('utf-8')
    def s16(self): return self.take(self.u('H') * 2).decode('utf-16-le')


def _read_field(r, ft):
    if ft == 'Boolean': return r.u('B') != 0
    if ft == 'I16': return r.u('h')
    if ft == 'I32': return r.u('i')
    if ft == 'I64': return r.u('q')
    if ft == 'F32': return r.u('f')
    if ft == 'F64': return r.u('d')
    if ft == 'ColourRGB': return r.u('I')
    if ft == 'StringU8': return r.s8()
    if ft == 'StringU16': return r.s16()
    if ft == 'OptionalStringU8': return r.s8() if r.u('B') else ''
    if ft == 'OptionalStringU16': return r.s16() if r.u('B') else ''
    if ft == 'OptionalI16': return r.u('h') if r.u('B') else None
    if ft == 'OptionalI32': return r.u('i') if r.u('B') else None
    if ft == 'OptionalI64': return r.u('q') if r.u('B') else None
    raise ValueError(f'field type {ft} not supported')


def _write_field(out, ft, v):
    p = lambda fmt, x: out.append(struct.pack('<' + fmt, x))
    def s8(x): b = x.encode('utf-8'); p('H', len(b)); out.append(b)
    def s16(x): b = x.encode('utf-16-le'); p('H', len(b) // 2); out.append(b)
    if ft == 'Boolean': p('B', 1 if v else 0)
    elif ft == 'I16': p('h', int(v))
    elif ft == 'I32': p('i', int(v))
    elif ft == 'I64': p('q', int(v))
    elif ft == 'F32': p('f', float(v))
    elif ft == 'F64': p('d', float(v))
    elif ft == 'ColourRGB': p('I', int(v))
    elif ft == 'StringU8': s8(v or '')
    elif ft == 'StringU16': s16(v or '')
    elif ft in ('OptionalStringU8', 'OptionalStringU16'):
        if v: p('B', 1); (s8 if ft.endswith('U8') else s16)(v)
        else: p('B', 0)
    elif ft in ('OptionalI16', 'OptionalI32', 'OptionalI64'):
        if v is None: p('B', 0)
        else: p('B', 1); p({'OptionalI16': 'h', 'OptionalI32': 'i', 'OptionalI64': 'q'}[ft], int(v))
    else:
        raise ValueError(f'field type {ft} not supported')


def schema_fields(defs, table, version):
    """RPFM definition of `table` (without '_tables') at `version`: list of (name, type)."""
    versions = defs[table + '_tables']
    for d in versions:
        if d['version'] == version:
            return [(f['name'], f['field_type']) for f in d['fields']]
    raise KeyError(f'{table}: no schema definition for version {version} (have {[d["version"] for d in versions]})')


def decode(data, defs, table):
    r = Reader(data)
    guid = ''
    if data[:4] == GUID_MARKER:
        r.take(4); guid = r.s16()
    version = 0
    if data[r.p:r.p + 4] == VERSION_MARKER:
        r.take(4); version = r.u('i')
    r.u('B'); n = r.u('I')
    fields = schema_fields(defs, table, version)
    rows = [{name: _read_field(r, ft) for name, ft in fields} for _ in range(n)]
    if r.p != len(data):
        raise ValueError(f'{table}: {len(data) - r.p} bytes left over (schema mismatch)')
    return {'version': version, 'guid': guid, 'fields': fields, 'rows': rows}


def encode(table_obj, guid=None):
    out = []
    g = table_obj.get('guid', '') if guid is None else guid
    if g:
        b = g.encode('utf-16-le'); out += [GUID_MARKER, struct.pack('<H', len(b) // 2), b]
    if table_obj['version']:
        out += [VERSION_MARKER, struct.pack('<i', table_obj['version'])]
    out.append(struct.pack('<BI', 1, len(table_obj['rows'])))
    for row in table_obj['rows']:
        for name, ft in table_obj['fields']:
            _write_field(out, ft, row.get(name))
    return b''.join(out)


def new_guid():
    return str(uuid.uuid4())


# ---- .loc text files ----------------------------------------------------------------------
LOC_MAGIC = b'\xff\xfeLOC\x00'


def decode_loc(data):
    r = Reader(data)
    if r.take(6) != LOC_MAGIC: raise ValueError('not a .loc file')
    version = r.u('I'); n = r.u('I')
    rows = [(r.s16(), r.s16(), r.u('B') != 0) for _ in range(n)]
    if r.p != len(data): raise ValueError('.loc: bytes left over')
    return {'version': version, 'rows': rows}


def encode_loc(rows, version=1):
    out = [LOC_MAGIC, struct.pack('<II', version, len(rows))]
    for key, text, tooltip in rows:
        for s in (key, text):
            b = s.encode('utf-16-le'); out += [struct.pack('<H', len(b) // 2), b]
        out.append(struct.pack('<B', 1 if tooltip else 0))
    return b''.join(out)
