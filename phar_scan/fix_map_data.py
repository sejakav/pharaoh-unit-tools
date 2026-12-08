"""Put the regions of a CAIME-built Pharaoh map_data.esf into the order the game expects.

CAIME writes land regions first and sea regions after. The game reads map_data in the order of
campaign_map_regions.index, which on phar_combi puts the 73 Mesopotamian land regions after the
seas. This rewrites the file in that order and remaps every region reference in it.

    py fix_map_data.py                      fixes out/caime/campaign_maps/phar_combi/map_data.esf in place
    py fix_map_data.py <in> <out> [campaign] [mod.pack ...]

Mod packs given last can add or override campaign_map_regions rows (for new regions).
With none given, data/caime_db_support.pack is used when it exists.
"""
import collections, os, re, struct, sys
from esf_read import Esf, strings

PACKED_SHIFT = 9          # area << 9 | region
NONE = 0xFFFF


def _game_db():
    """The game's database, read the way the editor reads it."""
    import pickle, packindex as pi, unit_creator as uc
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, 'out')
    cached = os.path.join(out, 'schema_ph_dyn.ron.raw.pkl')
    ron_path = os.path.join(here, 'schema_ph_dyn.ron')
    if os.path.exists(cached) and (not os.path.exists(ron_path) or os.path.getmtime(cached) >= os.path.getmtime(ron_path)):
        defs = pickle.load(open(cached, 'rb'))['definitions']
    elif os.path.exists(ron_path):
        import ron
        defs = ron.load(ron_path)['definitions']
    else:   # the development copy
        defs = pickle.load(open(os.path.join(here, 'schema_ph_dyn.pkl'), 'rb'))['definitions']
    cache = os.path.join(out, 'pack_index.json.gz')
    files = pi.GameFiles(os.path.join(os.path.dirname(here), 'data'), cache=cache if os.path.exists(cache) else None)
    return uc.GameDB(files, defs)


def region_order(campaign, mod_packs=(), gdb=None):
    """Region keys of a campaign map in campaign_map_regions.index order."""
    if gdb is None:
        gdb = _game_db()
    rows = {r['region']: r['index'] for r in gdb.table('campaign_map_regions')['rows']
            if r['campaign_map'] == campaign}
    for pack in mod_packs:
        import packindex as pi, dbcodec as dc
        for e in pi.read_index(pack)['files']:
            if e[0].startswith('db/campaign_map_regions_tables/'):
                for r in dc.decode(pi.read_file(pack, e), gdb.defs, 'campaign_map_regions')['rows']:
                    if r['campaign_map'] == campaign:
                        rows[r['region']] = r['index']
    return [k for k, _ in sorted(rows.items(), key=lambda kv: kv[1])]


def _u16(b, p): return struct.unpack_from('<H', b, p)[0]


def _varint(b, p):
    r = 0
    while True:
        c = b[p]; p += 1; r = (r << 7) | (c & 0x7f)
        if not c & 0x80: return r, p


def _block_chunks(b, node):
    """Byte ranges (with their size prefix) of a block's entries, in order."""
    start, end = node[2], node[3]
    p = start + 1
    p += 1 if not b[start] & 0x20 else 3     # name/version
    _, p = _varint(b, p)                    # size
    cnt, p = _varint(b, p)
    out = []
    for _ in range(cnt):
        s = p; sz, p = _varint(b, p); p += sz; out.append((s, p))
    assert p == end, 'block layout'
    return out


def fix(data, order):
    b = bytearray(data)
    e = Esf(bytes(b)); t = e.tree(); _, ascii_ = strings(e)
    want = {k: i for i, k in enumerate(order)}

    def ref(node): return ascii_.get(struct.unpack_from('<i', b, node[4])[0])

    masks = [x for x in t if re.fullmatch(r'.*/MASKED_REGIONS_DATA\[\d+\]', x[0]) and x[1] == 'entry']
    problems, moves = [], []
    keys_first = None
    for m in masks:
        mp = m[0]
        inside = [x for x in t if x[0].startswith(mp + '/') and m[2] <= x[2] < m[3]]
        keys = {}
        for x in inside:
            g = re.fullmatch(re.escape(mp) + r'/4/REGIONS_BLOCK\[(\d+)\]/0/REGION_DATA/1', x[0])
            if g: keys[int(g.group(1))] = ref(x)
        old = [keys[i] for i in range(len(keys))]
        missing = [k for k in old if k not in want]
        if missing:
            raise SystemExit('Regions in map_data with no campaign_map_regions row: ' + ', '.join(missing))
        # the game's indices are dense over the regions present in this file
        present = sorted(old, key=lambda k: want[k])
        new_of = {i: present.index(k) for i, k in enumerate(old)}
        keys_first = keys_first or (old, present)

        def remap(v):
            if v == NONE: return v
            return new_of[v]

        def packed(v):
            return (v >> PACKED_SHIFT) << PACKED_SHIFT | new_of[v & ((1 << PACKED_SHIFT) - 1)]

        for x in inside:
            path = x[0]
            if re.search(r'/REGION_INDEX/0$', path) or re.search(r'/CONNECTIVITY_[A-Z_]+\[\d+\]/0$', path) \
                    or re.search(r'/REGIONS_BLOCK\[\d+\]/0/REGION_DATA/19$', path):
                struct.pack_into('<H', b, x[4], remap(_u16(b, x[4])))
            elif re.search(r'/REGION_AREA_DATA/(8|9)$', path) or path == mp + '/5':
                p, sz = x[4]
                for q in range(p, p + sz, 4 if path == mp + '/5' else 2):
                    struct.pack_into('<H', b, q, packed(_u16(b, q)))
        # area groups are numbered in region order, then area order
        by_region = collections.defaultdict(list)
        for x in inside:
            g = re.fullmatch(re.escape(mp) + r'/4/REGIONS_BLOCK\[(\d+)\]/0/REGION_DATA/15/REGION_AREAS\[\d+\]/0/REGION_AREA_DATA/3', x[0])
            if g: by_region[int(g.group(1))].append(x[4])
        renumber = {}
        for k in present:
            for p in by_region[old.index(k)]:
                renumber.setdefault(_u16(b, p), len(renumber))
        for ps in by_region.values():
            for p in ps:
                struct.pack_into('<H', b, p, renumber[_u16(b, p)])
        blk = next(x for x in inside if x[0] == mp + '/4/REGIONS_BLOCK')
        moves.append((_block_chunks(b, blk), [old.index(k) for k in present]))

    # region entries into the new order (after the edits inside them)
    for ch, perm in moves:
        parts = [bytes(b[s:q]) for s, q in ch]
        pos = ch[0][0]
        for i in perm: b[pos:pos + len(parts[i])] = parts[i]; pos += len(parts[i])

    old, present = keys_first
    # region colours (one u32 per region) and the UI theatre's region list
    col = next(x for x in t if x[0] == '/MAP_DATA/3/REGIONS_DATA/4')
    p, sz = col[4]
    if sz == 4 * len(old):
        vals = [b[p + 4 * i:p + 4 * i + 4] for i in range(len(old))]
        b[p:p + sz] = b''.join(vals[old.index(k)] for k in present)
    else:
        problems.append(f'region colour array has {sz // 4} values for {len(old)} regions; left as is')
    for x in t:
        if x[1] == 'block' and x[0].endswith('/REGION_KEYS'):
            ch = _block_chunks(b, x)
            parts = [bytes(b[s:q]) for s, q in ch]
            def key_of(c):
                _, p0 = _varint(c, 0)
                return ascii_.get(struct.unpack_from('<i', c, p0 + 1)[0])
            parts.sort(key=lambda c: want.get(key_of(c), 1 << 30))
            pos = ch[0][0]
            for c in parts: b[pos:pos + len(c)] = c; pos += len(c)
    changed = sum(1 for i, k in enumerate(old) if present[i] != k)
    return bytes(b), changed, problems


def main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    if not argv:
        src = dst = os.path.join(here, 'out', 'caime', 'campaign_maps', 'phar_combi', 'map_data.esf')
        if not os.path.exists(src):
            print('No CAIME map data at', src); return 1
    elif len(argv) < 2:
        print(__doc__); return 2
    else:
        src, dst = argv[0], argv[1]
    campaign = argv[2] if len(argv) > 2 else 'phar_combi'
    packs = argv[3:]
    if not packs:   # new regions are first added in CAIME's support pack
        support = os.path.join(os.path.dirname(here), 'data', 'caime_db_support.pack')
        packs = [support] if os.path.exists(support) else []
    order = region_order(campaign, packs)
    out, changed, problems = fix(open(src, 'rb').read(), order)
    for p in problems: print('Warning:', p)
    if changed == 0:
        print('Already in the game\'s order; nothing to do.'); return 0
    if os.path.abspath(src) == os.path.abspath(dst):
        open(src + '.caime_original', 'wb').write(open(src, 'rb').read())
    open(dst, 'wb').write(out)
    print(f'{changed} regions moved to the game\'s order. Written: {dst}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
