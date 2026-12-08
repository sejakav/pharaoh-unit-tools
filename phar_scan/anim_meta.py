"""Pharaoh's animation timing files (.anm.meta, .meta, .snd.meta): read, retime, write.

Written 8 Dec 2026 by a separate AI (Claude, from the Unit Bridge add-on chat), not by this toolkit's author.
Step B2 of notes/B7 custom art design - separate AI draft.md.

Layout, checked against AssetEditor 0.79's Shared/GameFiles/AnimationMeta (MetaDataFileParser and Definitions):
  int version (2), int entry count; per entry: i16-length tag name (capitals), int tag version, then the tag's fields.
  Tag versions 2 and up start with float start time, float end time (seconds into the clip) and an i16-length filter
  string; version 10 and up then have an int id. Versions 0 and 1 have no times. Ints and floats are 4 bytes, vectors
  3 or 4 floats, strings an i16 length and the bytes.
  Entries are split the way AssetEditor splits them (the next tag name: 4 or more capitals, digits, '_' or ' '), and
  for the tags whose fields are known the split is checked against their size.
A start and end of 0 means 'the whole clip' for most tags (AssetEditor's WholeAnimationZeroRangeTags); those stay 0.
"""
import struct

# fields after the shared start (times, filter, id), for the tags CA's clips use; checked against the split
FIELDS = {
    ('IMPACT_POS', 10): 'v3', ('IMPACT_SPEED', 10): 'f', ('CAMERA_SHAKE_SCALE', 10): 'f',
    ('LHAND_POSE', 10): 'if', ('RHAND_POSE', 10): 'if', ('DISABLE_PERSISTENT', 10): '',
    ('DOCK_EQPT_RHAND', 10): 'iff', ('DOCK_EQPT_LHAND', 10): 'iff', ('DOCK_EQPT_BACK', 10): 'iff',
    # DOCK_EQPT_* version 11: AssetEditor gives 34 bytes, CA's files have 31 (2.8% of them, checked 8 Dec 2026), so the
    # size is not checked; retiming touches only the times at bytes 4 to 12.
    ('TRANSFORM', 10): 'iiv3v4ff', ('SOUND_TRIGGER', 10): 'siv3', ('SOUND_TRIGGER', 11): 'siv3s',
}


def _str(b, i):
    n = struct.unpack_from('<h', b, i)[0]
    if n < 0 or i + 2 + n > len(b):
        raise ValueError('bad string')
    return b[i + 2:i + 2 + n].decode('latin-1'), i + 2 + n


def _is_tag(b, i):
    try:
        s, _ = _str(b, i)
    except (ValueError, struct.error):
        return False
    return len(s) >= 4 and s.strip() != '' and all(c.isupper() or c.isdigit() or c in '_ ' for c in s)


def _size(b, i, fields):
    """Bytes the fields take from i."""
    j = i
    k = 0
    while k < len(fields):
        c = fields[k]
        if c == 'v':
            j += 4 * int(fields[k + 1]); k += 2; continue
        if c == 's':
            _, j = _str(b, j)
        else:
            j += 4
        k += 1
    return j - i


def read(b):
    """{'version', 'entries': [{'tag', 'ver', 'body': bytes (from the tag version on)}]}."""
    ver, count = struct.unpack_from('<iI', b, 0)
    if ver != 2:
        raise ValueError(f'timing file version {ver}, not 2')
    out, i = [], 8
    while i < len(b):
        tag, j = _str(b, i)
        k = j + 4
        while k < len(b) and not _is_tag(b, k):
            k += 1
        body = b[j:k]
        tver = struct.unpack_from('<i', body, 0)[0]
        known = FIELDS.get((tag, tver))
        if known is not None:
            start = _shared_end(body)
            if start + _size(body, start, known) != len(body):
                raise ValueError(f'{tag} version {tver}: {len(body)} bytes, its fields say {start + _size(body, start, known)}')
        out.append({'tag': tag, 'ver': tver, 'body': body})
        i = k
    if len(out) != count:
        raise ValueError(f'{count} entries announced, {len(out)} found')
    return {'version': ver, 'entries': out}


def _shared_end(body):
    """Where the tag's own fields start (after version, times, filter and id)."""
    tver = struct.unpack_from('<i', body, 0)[0]
    if tver < 2:
        return 4 + 4 * tver      # AssetEditor's _v0 / _v1 bases: one or two ints
    _, j = _str(body, 12)
    return j + (4 if tver >= 10 else 0)


def write(m):
    out = [struct.pack('<iI', m['version'], len(m['entries']))]
    for e in m['entries']:
        name = e['tag'].encode('latin-1')
        out += [struct.pack('<h', len(name)), name, e['body']]
    return b''.join(out)


def times(e):
    """(start, end) seconds, or None for a tag without times."""
    if e['ver'] < 2:
        return None
    return struct.unpack_from('<ff', e['body'], 4)


def set_times(e, start, end):
    body = bytearray(e['body'])
    struct.pack_into('<ff', body, 4, start, end)
    e['body'] = bytes(body)


def vector(e, n=3):
    """The first vector field of a tag (IMPACT_POS: where the blow lands)."""
    return struct.unpack_from(f'<{n}f', e['body'], _shared_end(e['body']))


def set_vector(e, v):
    body = bytearray(e['body'])
    struct.pack_into(f'<{len(v)}f', body, _shared_end(body), *v)
    e['body'] = bytes(body)


def impact(m):
    """The first IMPACT_POS: (seconds, position) or None."""
    e = next((e for e in m['entries'] if e['tag'] == 'IMPACT_POS' and e['ver'] >= 2), None)
    return (times(e)[0], vector(e)) if e else None


def retime(m, src_len, dst_len, src_hit=None, dst_hit=None):
    """Move every time from a clip of src_len seconds to one of dst_len. With an impact in both, times before it
    stretch to fit before the new impact and times after it to fit after; else everything stretches evenly.
    0/0 ('the whole clip') stays."""
    if src_hit is not None and dst_hit is not None and 0 < src_hit < src_len and 0 < dst_hit < dst_len:
        def f(t):
            if t <= src_hit:
                return t * dst_hit / src_hit
            return dst_hit + (min(t, src_len) - src_hit) * (dst_len - dst_hit) / (src_len - src_hit)
    else:
        def f(t):
            return min(t, src_len) * dst_len / src_len
    for e in m['entries']:
        t = times(e)
        if t is None or (abs(t[0]) < 1e-6 and abs(t[1]) < 1e-6):
            continue
        set_times(e, f(t[0]), f(t[1]))
    return m


def describe(m):
    rows = []
    for e in m['entries']:
        t = times(e)
        extra = ''
        if e['tag'] == 'IMPACT_POS':
            extra = ' at ' + ', '.join(f'{x:.2f}' for x in vector(e))
        rows.append(f"{e['tag']} v{e['ver']}" + (f' {t[0]:.3f}-{t[1]:.3f} s' if t else '') + extra)
    return rows
