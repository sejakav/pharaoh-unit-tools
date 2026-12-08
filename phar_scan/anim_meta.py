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
# DOCK_EQPT_* version 15 (D3, separate AI, layout found by the D6 design): int, float, float, then an int count of
# 32-byte keys, each starting with a float time in seconds from the entry's start ('N'). Checked on all 20,388
# version 15 entries of CA's 16,418 timing files: the size matches, every key lies within its entry.
DOCK_V15 = ('DOCK_EQPT_RHAND', 'DOCK_EQPT_LHAND', 'DOCK_EQPT_BACK', 'DOCK_EQPT_LWAIST', 'DOCK_EQPT_RWAIST')
FIELDS.update({(t, 15): 'iffN' for t in DOCK_V15})
KEY_BYTES = 32
# D6 missile units (separate AI, builder "missile", 8 Dec 2026; design docs/designs/d6-missile-units.md): the tags of
# CA's bow, sling and javelin clips, layouts from AssetEditor's Definitions, checked on all 16,418 CA timing files
# (every entry of these tags has exactly this size; 'b' one byte). ANIMATED_PROP / PROP version 12 start with two bools
# in Pharaoh (AssetEditor's v12 has one). DOCK_EQPT version 11 ends with one byte (AssetEditor's Troy layout), so its
# size is checked now too.
FIELDS.update({
    ('FIRE_POS', 10): 'v3', ('FACE_POSE', 10): 'if',
    ('ANIMATED_PROP', 12): 'bbsssv3v4iiiff', ('PROP', 12): 'bbsssv3v4iiiff',
    ('SPLICE', 12): 'ssiiffffffffsssss',
    ('WEAPON_ON', 15): 'ifff', ('DISABLE_PERSISTENT_ID', 15): 'ifff',
    ('DOCK_EQPT_RHAND', 11): 'iffb', ('DOCK_EQPT_LHAND', 11): 'iffb', ('DOCK_EQPT_BACK', 11): 'iffb',
})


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
        elif c == 'N':   # an int count, then that many 32-byte keys (DOCK_EQPT_* version 15)
            j += 4 + KEY_BYTES * struct.unpack_from('<i', b, j)[0]
        elif c == 'b':   # D6 (separate AI): one byte (a bool)
            j += 1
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
    0/0 ('the whole clip') stays. Since D3 the keys inside DOCK_EQPT version 15 entries move too."""
    if src_hit is not None and dst_hit is not None and 0 < src_hit < src_len and 0 < dst_hit < dst_len:
        f = warp([(src_hit, dst_hit)], src_len, dst_len)
    else:
        def f(t):
            return min(t, src_len) * dst_len / src_len
    return retime_map(m, f)


def describe(m):
    rows = []
    for e in m['entries']:
        t = times(e)
        extra = ''
        if e['tag'] == 'IMPACT_POS':
            extra = ' at ' + ', '.join(f'{x:.2f}' for x in vector(e))
        rows.append(f"{e['tag']} v{e['ver']}" + (f' {t[0]:.3f}-{t[1]:.3f} s' if t else '') + extra)
    return rows


# ---------------------------------------------------------------- several blows in one attack (roadmap D3)
# Added 8 Dec 2026 by a separate AI (Claude, builder d23), design notes in the d23 design (approved 8 Dec 2026).
# Of CA's 9,620 readable attack timing files 2,792 have one IMPACT_POS and 6 have two. Your clip's blows (the Unit
# Bridge add-on's clips.json 'impacts') are paired with CA's: the same count k-th with k-th; one CA impact with your
# main blow; else an order-keeping match by place in the clip. Times stretch piecewise between the pairs. A CA impact
# with no partner is dropped; a blow of yours with no partner gets a copy of the nearest paired IMPACT_POS and of the
# whoosh / hit sounds CA times just before that blow (on hu1_sws_attack_01: 0.13 s and 0.02 s before), shifted to it.
import copy

IMPACT_TAGS = ('IMPACT_POS',)          # Pharaoh's files have no IMPACT_DIRECTION_POS (0 of 9,620 timing files)
BLOW_SOUNDS = ('Melee_Weapon_Whoosh', 'Melee_Weapon_Hit')   # sound names copied with an extra blow
SOUND_LEAD = 0.35                      # a blow's sounds start at most this long before it


def dock_keys(e):
    """(offset of the key count, key count) of a DOCK_EQPT version 15 entry, or None."""
    if (e['tag'], e['ver']) not in FIELDS or FIELDS[(e['tag'], e['ver'])] != 'iffN':
        return None
    j = _shared_end(e['body']) + 12
    return j, struct.unpack_from('<i', e['body'], j)[0]


def key_times(e):
    """The key times (seconds from the entry's start) of a DOCK_EQPT version 15 entry; [] for other tags."""
    k = dock_keys(e)
    if not k:
        return []
    return [struct.unpack_from('<f', e['body'], k[0] + 4 + KEY_BYTES * i)[0] for i in range(k[1])]


def impacts(m):
    """Every IMPACT_POS with a time: [(seconds, entry)] in time order (0/0 'whole clip' ones left out)."""
    out = [(times(e)[0], e) for e in m['entries'] if e['tag'] in IMPACT_TAGS and e['ver'] >= 2 and times(e)[0] > 1e-6]
    return sorted(out, key=lambda x: x[0])


def pair_blows(ca, ca_len, ours, our_len, main=None):
    """Which of CA's impacts (seconds) goes with which of your clip's blows: [(ca index, our index)], in time order.
    Same count: k-th with k-th. CA has one: it goes with your main blow (default the first). Else an order-keeping
    match of as many pairs as the smaller count, closest by place in the clip (seconds / length)."""
    m, n = len(ca), len(ours)
    if not m or not n:
        return []
    if m == n:
        return list(zip(range(m), range(n)))
    if m == 1:
        return [(0, main if main is not None and 0 <= main < n else 0)]
    fa = [t / ca_len for t in ca]
    fo = [t / our_len for t in ours]
    best = {}

    def go(i, j, left):   # cheapest order-keeping match of `left` pairs from CA's i-th and your j-th on
        if left == 0:
            return 0.0, []
        if m - i < left or n - j < left:
            return float('inf'), []
        key = (i, j, left)
        if key not in best:
            c, rest = go(i + 1, j + 1, left - 1)
            best[key] = min((c + abs(fa[i] - fo[j]), [(i, j)] + rest), go(i + 1, j, left), go(i, j + 1, left),
                            key=lambda x: x[0])
        return best[key]
    return go(0, 0, min(m, n))[1]


def warp(anchors, src_len, dst_len):
    """Piecewise-linear time map through (0, 0), the paired (CA, yours) times and (src_len, dst_len)."""
    pts = [(0.0, 0.0)] + sorted(anchors) + [(src_len, dst_len)]

    def f(t):
        t = min(max(t, 0.0), src_len)
        for (a0, b0), (a1, b1) in zip(pts, pts[1:]):
            if t <= a1:
                return b0 if a1 - a0 < 1e-9 else b0 + (t - a0) * (b1 - b0) / (a1 - a0)
        return dst_len
    return f


def retime_map(m, f):
    """Move every time of a timing file through the map f; 0/0 ('the whole clip') stays. The keys of a DOCK_EQPT
    version 15 entry (seconds from its start) move with it: new key = f(start + key) - f(start)."""
    for e in m['entries']:
        t = times(e)
        if t is None:
            continue
        whole = abs(t[0]) < 1e-6 and abs(t[1]) < 1e-6
        s0, s1 = (0.0, 0.0) if whole else (f(t[0]), f(t[1]))
        k = dock_keys(e)
        if k and k[1]:
            body = bytearray(e['body'])
            for i in range(k[1]):
                at = k[0] + 4 + KEY_BYTES * i
                old = struct.unpack_from('<f', body, at)[0]
                if whole and abs(old) < 1e-6:
                    continue
                new = f(t[0] + old) - s0
                struct.pack_into('<f', body, at, max(0.0, new if whole else min(new, s1 - s0)))
            e['body'] = bytes(body)
        if not whole:
            set_times(e, s0, s1)
    return m


def sound_name(e):
    """The sound event of a SOUND_TRIGGER entry ('' for other tags)."""
    if e['tag'] != 'SOUND_TRIGGER' or e['ver'] < 10:
        return ''
    return _str(e['body'], _shared_end(e['body']))[0]


def retime_blows(m, src_len, dst_len, our_hits, main=None, extra_land=True, snd=None):
    """Retime a timing file holding CA's impacts (m) and its sound file (snd, optional) to a clip of dst_len seconds
    with blows at our_hits (seconds). Returns (time map, pairs, report {'moved': [(CA t, your t, entry)], 'added':
    [(CA t, your t, entry)], 'dropped': n, 'sounds': n}); the caller moves each IMPACT_POS's place to its new root."""
    imp = impacts(m)
    ca_hits = [t for t, _e in imp]
    pairs = pair_blows(ca_hits, src_len, our_hits, dst_len, main)
    f = warp([(ca_hits[i], our_hits[j]) for i, j in pairs], src_len, dst_len)
    paired_ca = {i for i, _j in pairs}
    report = {'moved': [], 'added': [], 'dropped': 0, 'sounds': 0}
    for k, (_t, e) in enumerate(imp):
        if k not in paired_ca:
            m['entries'].remove(e)
            report['dropped'] += 1
    retime_map(m, f)
    if snd is not None and snd is not m:
        retime_map(snd, f)
    for i, j in pairs:
        report['moved'].append((ca_hits[i], our_hits[j], imp[i][1]))
    if extra_land and pairs:
        done = {j for _i, j in pairs}
        for j, t_our in enumerate(our_hits):
            if j in done:
                continue
            i, jj = min(pairs, key=lambda p: abs(our_hits[p[1]] - t_our))      # the nearest paired blow
            shift = t_our - our_hits[jj]
            c = copy.deepcopy(imp[i][1])
            set_times(c, t_our, t_our)
            m['entries'].append(c)
            report['added'].append((ca_hits[i], t_our, c))
            for sm in [x for x in (m, snd) if x is not None]:
                for e in list(sm['entries']):
                    t = times(e)
                    if (t and our_hits[jj] - SOUND_LEAD <= t[0] <= our_hits[jj] + 0.05
                            and sound_name(e).startswith(BLOW_SOUNDS)):
                        c = copy.deepcopy(e)
                        set_times(c, min(dst_len, t[0] + shift), min(dst_len, t[1] + shift))
                        sm['entries'].append(c)
                        report['sounds'] += 1
    return f, pairs, report


# ---------------------------------------------------------------- D1 (weapon grips, separate AI): new entries

def first_int(e):
    """The tag's first own field (DOCK_EQPT_*: the prop id, 1-based, be_prop_N is N + 1; RHAND_POSE / LHAND_POSE:
    the pose id, AssetEditor's KnownPoseId 0 RELAX, 1 FLAT, 2 CLENCH, 3 GRIP, 4 HALF_OPEN, 5 THUMB_GRIP, 6-9 CUSTOM)."""
    return struct.unpack_from('<i', e['body'], _shared_end(e['body']))[0]


def set_first_int(e, v):
    body = bytearray(e['body'])
    struct.pack_into('<i', body, _shared_end(body), v)
    e['body'] = bytes(body)


def new_entry(tag, fields, start=0.0, end=0.0, ver=10):
    """A version-10 entry: times (0/0 = the whole clip), an empty filter, id 0, then the tag's own field bytes. CA's
    Pharaoh files use version 10 for DOCK_EQPT_* ('iff', 30 bytes) and *HAND_POSE ('if', 26 bytes)."""
    return {'tag': tag, 'ver': ver, 'body': struct.pack('<iffhi', ver, start, end, 0, 0) + fields}


def dock_entry(tag, prop_id, start=0.0, end=0.0, blend_in=0.0, blend_out=0.0):
    return new_entry(tag, struct.pack('<iff', prop_id, blend_in, blend_out), start, end)


def hand_pose_entry(tag, pose_id, start=0.0, end=0.0, weight=1.0):
    return new_entry(tag, struct.pack('<if', pose_id, weight), start, end)
# ---------------------------------------------------------------- missile units (roadmap D6, parts P0 and P1)
# Added 8 Dec 2026 by a separate AI (Claude, builder "missile"); design docs/designs/d6-missile-units.md. A fire clip's
# timing file says when the projectile leaves (FIRE_POS time), where from (FIRE_POS position, metres in the clip's
# space, as IMPACT_POS) and when the arrow / javelin in the hand is shown (WEAPON_ON) or docked (DOCK_EQPT_*). In every
# CA fire clip the in-hand projectile is hidden or undocked within 0.02 s of FIRE_POS.
FIRE_TAGS = ('FIRE_POS',)


def decode(e):
    """The tag's own fields as a list (for tests and reports), for tags in FIELDS; None otherwise. A DOCK_EQPT
    version 15 key list comes as [(time, 4 bytes as hex, 6 floats)]."""
    known = FIELDS.get((e['tag'], e['ver']))
    if known is None:
        return None
    b = e['body']
    j, out, k = _shared_end(b), [], 0
    while k < len(known):
        c = known[k]
        if c == 'v':
            n = int(known[k + 1])
            out.append(struct.unpack_from(f'<{n}f', b, j)); j += 4 * n; k += 2
            continue
        if c == 's':
            v, j = _str(b, j); out.append(v)
        elif c == 'b':
            out.append(b[j]); j += 1
        elif c == 'N':
            n = struct.unpack_from('<i', b, j)[0]; j += 4
            keys = []
            for _ in range(n):
                keys.append((struct.unpack_from('<f', b, j)[0], b[j + 4:j + 8].hex()) + struct.unpack_from('<6f', b, j + 8))
                j += KEY_BYTES
            out.append(keys)
        elif c == 'i':
            out.append(struct.unpack_from('<i', b, j)[0]); j += 4
        else:
            out.append(struct.unpack_from('<f', b, j)[0]); j += 4
        k += 1
    return out


def fires(m):
    """Every FIRE_POS with a time: [(seconds, entry)] in time order."""
    out = [(times(e)[0], e) for e in m['entries'] if e['tag'] in FIRE_TAGS and e['ver'] >= 10]
    return sorted(out, key=lambda x: x[0])


def fire(m):
    """The first FIRE_POS: (seconds, position) or None."""
    f = fires(m)
    return (f[0][0], vector(f[0][1])) if f else None


def retime_release(m, src_len, dst_len, src_release, dst_release, snd=None):
    """Retime a fire clip's timing file (and its sound file) from CA's clip (src_len seconds, projectile leaving at
    src_release, its FIRE_POS time) to yours (dst_len, leaving at dst_release): times before the release stretch to fit
    before yours, times after it after yours; the keys inside DOCK_EQPT version 15 entries move with them. Every
    FIRE_POS lands on its mapped time (the first on dst_release). Returns the time map."""
    if not (0 < src_release < src_len and 0 < dst_release < dst_len):
        def f(t):
            return min(max(t, 0.0), src_len) * dst_len / src_len
    else:
        f = warp([(src_release, dst_release)], src_len, dst_len)
    retime_map(m, f)
    if snd is not None and snd is not m:
        retime_map(snd, f)
    return f
