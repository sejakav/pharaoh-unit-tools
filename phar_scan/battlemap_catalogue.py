"""The catalogue: every fact about the game's battle map assets that the generator uses, read from the install.

No other battle map module names a CA asset. The catalogue has two separate keys:
  climate   the ground: project settings, textures, materials (a texture and a gameplay ground type together),
            plants, the height a map has at its edge. Learned from CA's map source for that climate.
  culture   what people built: houses, walls, gates, towers, props. Each culture has its own assets; a town is
            built only from its plan's culture (plus the shared pieces CA itself mixes in).
It also holds the game's ground types (what mud, sand or forest do to troops) and which ground type each texture
gives by default.

Built from three places: the game's tables and file list (the packs in data\\), CA's Terry sources (the Assembly
Kit's raw_data), and, when they have been extracted, the buildings' own files. 'py battlemap_catalogue.py' builds
battlemap_catalogue.json again. Standard library only.
"""
import glob, json, os, re, sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'battlemap_catalogue.json')
VERSION = 3

# A culture's own asset names start with these. 'seen' says how the link is known: 'source' = CA's own town
# source for that culture is built from them; 'name' = by the asset names only, not yet seen in a CA source.
CULTURES = {
    'kemet':        {'table': 'phar_main_clt_kemet',       'prefixes': ('phar_egy',),                       'seen': 'source'},
    'hatti':        {'table': 'phar_main_clt_hatti',       'prefixes': ('phar_hit',),                       'seen': 'source'},
    'canaan':       {'table': 'phar_main_clt_canaan',      'prefixes': ('phar_can',),                       'seen': 'name'},
    'mesopotamian': {'table': 'phar_map_clt_mesopotamian', 'prefixes': ('phar_bab',),                       'seen': 'name'},
    'aegean':       {'table': 'troy_main_clt_danaans',     'prefixes': ('phar_myc', 'troy_myc', 'troy_mycenae'), 'seen': 'name'},
    'trojan':       {'table': 'troy_main_clt_trojans',     'prefixes': ('phar_tro', 'troy_tro'),            'seen': 'name'},
}
# the word in CA's settlement map names that tells the culture (the other words are climates)
MAP_WORDS = (('_hit_', 'hatti'), ('_bab_', 'mesopotamian'), ('_myc_', 'aegean'), ('_achaean_', 'aegean'), ('_trojan_', 'trojan'), ('_can_', 'canaan'), ('_egy_', 'kemet'))
# what a building or prefab is for, by the words in its name (first match wins); walls, towers and gates come from the game's own category
ROLES = (('wall', ('wall',)), ('gate', ('gate',)), ('tower', ('tower', 'bastion')), ('temple', ('temple', 'shrine', 'sanctuary', 'ziggurat')),
         ('palace', ('palace', 'megaron', 'citadel')), ('military', ('military', 'barrack', 'garrison', 'camp')),
         ('market', ('market', 'stall', 'shop')), ('farm', ('farm', 'barn', 'granary', 'stable', 'haystack', 'field')),
         ('workshop', ('workshop', 'forge', 'kiln', 'pottery', 'smith', 'quarry', 'mill')), ('house', ('house', 'poor', 'rich', 'hut', 'home', 'dwelling', 'residential')),
         ('monument', ('statue', 'obelisk', 'monument', 'colossus', 'sphinx', 'stele', 'altar')), ('fence', ('fence', 'palisade', 'hedge')),
         ('prop', ('prop', 'cart', 'basket', 'table', 'pot', 'crate', 'barrel', 'sunshade', 'tent', 'well', 'ladder', 'scaffold')))
CATEGORY_ROLE = {'fort_wall': 'wall', 'unbreachable_fort_wall': 'wall', 'fort_tower': 'tower', 'gate': 'gate'}
# materials a map can be painted with: name -> (the climate part that gives its texture, or None; the ground type it sets, or None for the texture's own)
MATERIALS = {'rock': ('rock', None), 'scree': ('scree', None), 'floor': ('floor', None), 'sand': ('sand', None), 'grass': ('grass', None),
             'mud': ('mud', 'mud'), 'deep_mud': ('mud', 'mud_deep'), 'wet': (None, 'dynamic_grass_to_mud'), 'soft_sand': (None, 'dynamic_grass_to_sand'),
             'forest': (None, 'forest'), 'scrub_ground': (None, 'scrub'), 'road': (None, 'road'), 'shallows': (None, 'shallow_water')}
COVERS = ('trees', 'scrub', 'stones')
EXTRACTED = os.path.join(HERE, 'out', 'extracted')        # where the .bat files copy the game's files out to
GRASS_FILE = 'terrain/vegetation/battle/grass/grass_generation_spec.xml'
BARE = ('scree', 'sand', 'rock')                         # plain ground for a town's squares, first choice first


# words in a 'house' building's name that mark a part of a house or a ruin, not a whole house
HOUSE_PARTS = re.compile(r'destroy|ruin|burn|damag|piece|roof|stairs|platform|floor|balcony|railing|door|window|entrance|column|terrace|porch|timber|plank|cloth|shade|shelter|canopy|arch|pot|group|pavilion|curtain|wall')
# capture point -> (the capture location's type, the game's logic building it is tied to), as on CA's own unfortified town
CAPTURES = {'fountain': ('victory_point_fountain', 'phar_global_victory_point_fountain'), 'second': ('victory_point_resource', 'phar_global_victory_point_palace')}


# Road materials (materials/<name>.xml.material) a culture's towns are drawn with: (main road, lane, border strip).
# Seen in CA's sources: the Trojan set on its Hittite town, the oasis set on Memphis. The others are chosen by name.
ROADS = {'hatti': ('troy_road_tro_large_01', 'troy_road_tro_small_path_01', 'troy_road_tro_border_01'),
         'trojan': ('troy_road_tro_large_01', 'troy_road_tro_small_path_01', 'troy_road_tro_border_01'),
         'aegean': ('troy_road_mycena_large_01', 'troy_road_mycena_01', 'troy_road_mycena_border_01'),
         'mesopotamian': ('phar_road_bab_01', 'phar_road_bab_dirt_01', 'phar_road_bab_border_01'),
         'canaan': ('phar_road_can_01', 'phar_road_can_01', 'phar_road_can_border_01'),
         'kemet': ('phar_road_oas_01', 'phar_road_oas_small_path_01', 'phar_road_oas_border_01')}


def role_of(key, category=None):
    """What a piece is for. A fort's wall, tower or gate is one only if the game's building table says so (category
    given): a house's wall or a garden gateway is a part of a building, not of a fort."""
    if category in CATEGORY_ROLE:
        return CATEGORY_ROLE[category]
    r = next((r for r, words in ROLES if any(w in key for w in words)), 'other')
    return 'part' if category is not None and r in ('wall', 'gate', 'tower') else r


def culture_of_asset(key):
    return next((c for c, d in CULTURES.items() if any(key.startswith(p + '_') for p in d['prefixes'])), None)


def culture_of_map(name):
    """The culture CA's map name states, or None when the name gives only a climate."""
    n = '_' + name.lower() + '_'
    return next((c for w, c in MAP_WORDS if w in n), None)


# ---- building --------------------------------------------------------------------------------------------------
def _ground_types(gdb):
    """The game's ground types in the order the ground type image numbers them (by name), with what they do."""
    rows = sorted(gdb.table('ground_types')['rows'], key=lambda r: r['type'])
    eff = defaultdict(lambda: defaultdict(list))
    for r in gdb.table('ground_type_to_stat_effects')['rows']:
        eff[r['ground_type']][r['affected_stat']].append(r['multiplier'])
    tire = defaultdict(list)
    for r in gdb.table('ground_type_to_fatigue_modifiers')['rows']:
        tire[r['ground_type']].append(r['modifier'])
    out = []
    for i, r in enumerate(rows):
        e = {s: [round(min(v), 2), round(max(v), 2)] for s, v in sorted(eff.get(r['type'], {}).items())}       # least and most, over troop kinds
        out.append({'id': i, 'name': r['type'], 'colour': [r['colour_red'], r['colour_green'], r['colour_blue']], 'becomes': r.get('dynamic_audio_type') or None,
                    'effects': e, 'tiring': round(max(tire[r['type']]), 2) if tire.get(r['type']) else None})
    return out


def _ca_ground_shares(raw_data, source, ground_types):
    """How much of CA's map each painted ground type covers: {name: share of the map}."""
    import battlemap_tiff as bt
    folder = os.path.join(raw_data, 'terrain', 'tiles', 'battle', *source.split('/')); name = source.split('/')[-1]
    p = next((os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.startswith(name + '.ground_type.') and f.endswith('.tif')), None)
    if not p:
        return {}, None
    im = bt.read_tiff(p); w, h = im.w, im.h; c = Counter()
    for y in range(128, h - 128, 4):
        c.update(im.data[y * w + 128:(y + 1) * w - 128:4])
    n = sum(c.values()); names = {g['id']: g['name'] for g in ground_types}
    ok = all((im.palette[v] if im.palette else None) == tuple(next(g['colour'] for g in ground_types if g['id'] == v)) for v in c if v != 255 and v in names) if im.palette else None
    return {names.get(v, f'#{v}'): round(k / n, 4) for v, k in c.most_common() if v != 255}, ok


def _climates(raw_data, ground_types, textures, log):
    import battlemap_kit as bk
    out = {}
    for name in bk.SOURCES:
        kit = bk.learn_one(raw_data, name)
        shares, palette_ok = _ca_ground_shares(raw_data, kit['source'], ground_types)
        kit['ca_ground_shares'] = shares
        mats = {}
        for m, (part, gtype) in MATERIALS.items():
            slot = kit['parts'].get(part) if part else None
            if part and slot is None:
                continue                                  # this climate has no texture for it
            tex = kit['settings'].get(f'texture_{slot}') if slot else None
            mats[m] = {'texture': slot, 'texture_name': tex, 'ground_type': gtype or (textures.get(tex) if tex else None), 'sets_ground_type': bool(gtype),
                       'ca_share': shares.get(gtype) if gtype else None}
        kit['materials'] = mats
        kit['texture_ground_types'] = {str(i): textures.get(kit['settings'].get(f'texture_{i}', '')) for i in range(1, 9)}
        out[name] = kit
        log(f"climate {name}: {len(mats)} materials; ground types CA painted on its map: {shares or 'none'}" + ('' if palette_ok in (True, None) else '  (palette differs from the table!)'))
    return out


def _wall_piece(key):
    m = re.search(r'_(\d+)m(?:_|$)', key)
    kind = next((k for k in ('gate', 'corner', 'tower', 'bastion', 'end', 'straight', 'ramp', 'stairs') if k in key), 'other')
    return {'length': int(m.group(1)) if m else None, 'kind': kind}


def _cultures(gdb, paths, raw_data, log):
    buildings = gdb.table('battlefield_buildings')['rows']
    prefabs = sorted(p[8:-4] for p in paths if p.startswith('prefabs/') and p.endswith('.bmd') and p.count('/') == 1)
    table_keys = {r['key'] for r in gdb.table('cultures')['rows']}
    out = {}
    for name, d in CULTURES.items():
        c = {'table': d['table'], 'in_game_tables': d['table'] in table_keys, 'prefixes': list(d['prefixes']), 'seen': d['seen'],
             'buildings': defaultdict(list), 'prefabs': defaultdict(list), 'walls': {}, 'shared': {}}
        for r in buildings:
            if culture_of_asset(r['key']) == name:
                role = role_of(r['key'], r['category'])
                c['buildings'][role].append(r['key'])
                if role in ('wall', 'gate', 'tower'):
                    c['walls'][r['key']] = dict(_wall_piece(r['key']), role=role, public=bool(r.get('visible_in_public_ted')))
        for k in prefabs:
            if culture_of_asset(k) == name:
                c['prefabs'][role_of(k)].append(k)
        c['buildings'] = {k: sorted(v) for k, v in sorted(c['buildings'].items())}; c['prefabs'] = {k: sorted(v) for k, v in sorted(c['prefabs'].items())}
        out[name] = c
    # what CA's own town of a culture is really built from: its own pieces, and the shared ones it mixes in
    import battlemap_read as br
    for src, cult in (('phar_major_settlement/phar_major_memphis', 'kemet'), ('phar_minor_settlement/phar_anatolian_hit_low_360_01_14x10', 'hatti')):
        folder = os.path.join(raw_data, 'terrain', 'tiles', 'battle', *src.split('/'))
        if not os.path.isdir(folder):
            continue
        m = br.BattleMap(folder, art=True); used = Counter(); shared = Counter()
        for kind in ('ECBuilding', 'ECPrefab'):
            for e in m.of(kind):
                k = e.attr(kind, 'key') or ''
                owner = culture_of_asset(k)
                if owner == cult:
                    used[(kind[2:].lower(), k)] += 1
                elif owner is None and role_of(k) not in ('other',) and not any(w in k for w in ('rock', 'cliff', 'stone')):
                    shared['_'.join(k.split('_')[:2])] += 1
        out[cult]['source'] = src
        out[cult]['used_by_ca'] = {f'{t}:{k}': n for (t, k), n in used.most_common()}
        out[cult]['shared'] = dict(shared.most_common(8))
    for name, c in out.items():
        nb = sum(len(v) for v in c['buildings'].values()); npf = sum(len(v) for v in c['prefabs'].values())
        log(f"culture {name}: {nb} buildings, {npf} prefabs, {len(c['walls'])} wall, gate and tower pieces"
            + (f"; CA's own town uses {len(c.get('used_by_ca', {}))} of them and mixes in {', '.join(c['shared']) or 'nothing'}" if c.get('source') else '; no CA town source to learn from'))
    return out


# ---- footprints: from the buildings' own files ---------------------------------------------------------------
def read_building_box(data):
    """A building's box from its logic file (<key>_tech.cs2.parsed): (x0, y0, z0, x1, y1, z1) in metres about its own
    origin, y up, over all its pieces in their undamaged state. None if the file doesn't hold one."""
    import struct
    best = {}                                             # piece -> (destruct number, box)
    for m in re.finditer(rb'((?:[\x20-\x7e]\x00){3,64})', data):
        name = m.group(1).decode('utf-16-le')
        if m.start() < 2 or struct.unpack_from('<H', data, m.start() - 2)[0] != len(name):
            continue                                      # not a length-prefixed name
        mm = re.match(r'(.*?)_destruct(\d+)$', name); piece, num = (mm.group(1), int(mm.group(2))) if mm else (name, 0)
        at = data.find(b'\xff\xff\xff\xff', m.end(), m.end() + 96)
        if at < 0 and mm:                                 # a piece with collision outlines between its name and its box (many Trojan houses): the box follows them
            nxt = re.search(rb'_\x00d\x00e\x00s\x00t\x00r\x00u\x00c\x00t\x00\d\x00\d\x00(?!_\x00)', data[m.end():])
            at = data.find(b'\xff\xff\xff\xff', m.end(), m.end() + (nxt.start() if nxt else 8192))
        if at < 0 or at + 28 > len(data):
            continue
        v = struct.unpack_from('<6f', data, at + 4)
        if not all(abs(x) < 5000 and x == x for x in v) or v[3] - v[0] < 0.05 or v[5] - v[2] < 0.05 or v[4] < v[1]:
            continue
        if piece not in best or num < best[piece][0]:
            best[piece] = (num, v)
    if not best:                                          # a piece with collision outlines (a gate, a tower): its outlines' corners
        pts = []; top = 0.0
        for m in re.finditer(rb'((?:[\x20-\x7e]\x00){3,80})', data):
            name = m.group(1).decode('utf-16-le')
            if '_destruct01_outline' not in name or m.end() + 4 > len(data):
                continue
            n = struct.unpack_from('<I', data, m.end())[0]
            if not 3 <= n <= 64 or m.end() + 4 + 12 * n > len(data):
                continue
            v = struct.unpack_from(f'<{3 * n}f', data, m.end() + 4)
            if all(abs(x) < 5000 and x == x for x in v):
                pts += [(v[i], v[i + 2]) for i in range(0, 3 * n, 3)]; top = max(top, max(v[1::3]))
        if len(pts) < 3:
            return None
        return (min(p[0] for p in pts), 0.0, min(p[1] for p in pts), max(p[0] for p in pts), top, max(p[1] for p in pts))
    b = [x[1] for x in best.values()]
    return (min(x[0] for x in b), min(x[1] for x in b), min(x[2] for x in b), max(x[3] for x in b), max(x[4] for x in b), max(x[5] for x in b))


def read_model_box(data):
    """A model's box from its .rigid_model_v2 (version 7, as Pharaoh's tree models): (x0, y0, z0, x1, y1, z1) in metres
    about its own origin, y up, over the meshes of its most detailed level (each mesh's header holds its box). None if
    the file isn't one or doesn't read."""
    import struct
    if data[:4] != b'RMV2' or len(data) < 168:
        return None
    nlod = struct.unpack_from('<I', data, 8)[0]
    if not 1 <= nlod <= 16:
        return None
    nmesh, _, _, at = struct.unpack_from('<IIII', data, 140)    # the first level's header: its meshes and where they start
    boxes = []
    for _ in range(min(nmesh, 64)):
        if at + 48 > len(data):
            return None
        size = struct.unpack_from('<I', data, at + 4)[0]; v = struct.unpack_from('<6f', data, at + 24)
        if not all(abs(x) < 1000 and x == x for x in v) or v[3] < v[0] or v[4] < v[1] or v[5] < v[2]:
            return None
        boxes.append(v)
        if size <= 0:
            break
        at += size
    if not boxes:
        return None
    return tuple(min(b[i] for b in boxes) for i in range(3)) + tuple(max(b[i] for b in boxes) for i in range(3, 6))


CROWN_CELL = 1.0         # metres: the grain a tree model's shape is kept at, across and up


def read_tree_crown(data):
    """Where a tree model's own triangles are: [(band, i, j)], the CROWN_CELL cubes they pass through about its
    origin (band counts up from the ground, i along the model's x, j along its z). Each vertex of a version 7 tree
    model is 60 bytes holding its position twice, as half-floats: at byte 8 (at rest) and at byte 0 (as the wind
    leaves it), one or the other left at 0, 0, 0; the triangles follow the vertices as 16-bit indices. Checked: the
    vertices of 118 of Pharaoh's and Troy's tree and shrub models fill their boxes (the rest within 0.44 m: roots).
    None if the file isn't one or doesn't read."""
    import math, struct
    if data[:4] != b'RMV2' or len(data) < 168:
        return None
    nmesh, _, _, at = struct.unpack_from('<IIII', data, 140); cells = set()
    for _ in range(min(nmesh, 64)):
        if at + 24 > len(data):
            return None
        _, size, voff, vc, ioff, ic = struct.unpack_from('<IIIIII', data, at)
        stride = (ioff - voff) // max(1, vc)
        if size <= 0 or stride < 6 or at + ioff + 2 * ic > len(data):
            return None
        pts = []
        for i in range(vc):
            o = at + voff + i * stride
            q = struct.unpack_from('<3e', data, o + 8) if stride >= 14 else (0.0, 0.0, 0.0)
            pts.append(q if q != (0.0, 0.0, 0.0) else struct.unpack_from('<3e', data, o))
        idx = struct.unpack_from(f'<{ic}H', data, at + ioff)
        for t in range(0, ic - 2, 3):
            if max(idx[t:t + 3]) >= vc:
                continue
            a, b, c = pts[idx[t]], pts[idx[t + 1]], pts[idx[t + 2]]
            n = int(max(math.dist(a, b), math.dist(b, c), math.dist(a, c)) / (CROWN_CELL / 2)) + 1
            for u in range(n + 1):                        # points over the triangle, half a cell apart
                for v in range(n + 1 - u):
                    w = n - u - v
                    cells.add((math.floor((a[1] * u + b[1] * v + c[1] * w) / n / CROWN_CELL), math.floor((a[0] * u + b[0] * v + c[0] * w) / n / CROWN_CELL),
                               math.floor((a[2] * u + b[2] * v + c[2] * w) / n / CROWN_CELL)))
        at += size
    return sorted(cells) or None


def pack_crown(cells):
    """A crown's cells as text for the catalogue: three bytes a cell (each number + 128), base64."""
    import base64
    return base64.b64encode(bytes(min(255, max(0, v + 128)) for c in cells for v in c)).decode('ascii')


def unpack_crown(text):
    import base64
    b = base64.b64decode(text); return [(b[k] - 128, b[k + 1] - 128, b[k + 2] - 128) for k in range(0, len(b) - 2, 3)]


def read_prefab(data):
    """What a prefab (.bmd) places: [(kind, key, (m00, m02, m20, m22), (x, y, z), follows)], kind 'building' or 'prefab'.
    The four numbers are the turn and stretch in the ground plane; y is up, from the prefab's origin. follows: how the
    piece takes its height, from the tag after it: 'parent' (BHM_PARENT: fixed to the prefab, as walls, roofs, stairs
    and fences are), 'terrain' (BHM_TERRAIN: CA's prefabs give it only to loose props such as baskets, stored at height
    0; inferred: it sits on the ground wherever it lands), 'absolute' (BHM_ABSOLUTE: in a compiled map, a height above
    sea level), or None if no tag was found."""
    import struct
    out = []
    if data[:8] != b'FASTBIN0':
        return out

    def name_before(end):
        """The length-prefixed text that ends at 'end'."""
        for n in range(1, 200):
            s = end - n
            if s < 2:
                return None
            if struct.unpack_from('<H', data, s - 2)[0] == n and all(32 <= c < 127 for c in data[s:end]):
                return data[s:end].decode('ascii')
        return None

    def placed(at, wide=False):
        """Where a thing is put: for a building 9 numbers of turn and stretch, then its position; for a prefab inside a
        prefab a 4 x 4 table with the position in its last row. A point (u, w) of the thing lands at
        (x + u * m00 + w * m20, z + u * m02 + w * m22)."""
        n = 16 if wide else 12
        if at + 4 * n > len(data):
            return None
        f = struct.unpack_from(f'<{n}f', data, at)
        if not all(abs(x) < 20000 and x == x for x in f):
            return None
        return ((f[0], f[2], f[8], f[10]), (f[12], f[13], f[14])) if wide else ((f[0], f[2], f[6], f[8]), (f[9], f[10], f[11]))
    recs = []
    for m in re.finditer(rb'BBPT_[A-Z_]+', data):                       # a building: its key, then how its height is taken, then where
        if m.start() < 2:
            continue
        end = m.start() + struct.unpack_from('<H', data, m.start() - 2)[0]  # the tag's own length: the bytes after it may happen to be letters
        if not m.start() + 5 <= end <= m.end():
            continue
        key = name_before(m.start() - 2); p = placed(end)
        if key and p:
            recs.append((m.start(), end + 48, 'building', key) + p)
    for m in re.finditer(rb'prefabs/([a-z0-9_]+)\.bmd', data):          # another prefab placed inside this one
        if m.start() >= 2 and struct.unpack_from('<H', data, m.start() - 2)[0] == m.end() - m.start():
            p = placed(m.end(), wide=True)
            if p:
                recs.append((m.start(), m.end() + 64, 'prefab', m.group(1).decode('ascii')) + p)
    recs.sort()
    for i, (a, b, kind, key, turn, pos) in enumerate(recs):
        nxt = recs[i + 1][0] if i + 1 < len(recs) else len(data)
        t = re.search(rb'BHM_(PARENT|TERRAIN|ABSOLUTE)', data[b:nxt])
        out.append((kind, key, turn, pos, t.group(1).decode('ascii').lower() if t else None))
    return out


def prefab_base(pieces):
    """The height above a prefab's origin at which it meets the ground: its lowest building piece that is fixed to the
    prefab (pieces that sit on the ground by themselves are left out), or 0 if that is below the origin. Pieces below
    the origin are foundations and walls meant to go into the ground. Measured against CA's own maps: on Memphis and
    the Hittite minor town CA puts the origin of almost every house prefab within a metre of the ground, and
    phar_hit_small_poor_10, whose lowest piece is 14.96 m above its origin, 15.1 to 15.9 m below it."""
    ys = [pos[1] for kind, key, turn, pos, follows in pieces if kind == 'building' and follows != 'terrain']
    if not ys:
        ys = [pos[1] for kind, key, turn, pos, follows in pieces if kind == 'prefab' and follows != 'terrain']
    return round(max(0.0, min(ys)), 2) if ys else 0.0


def read_grass_rules(text):
    """Which ground textures grow grass, from the game's terrain/vegetation/battle/grass/grass_generation_spec.xml:
    {climate: {texture: the least share of the blend at which some grass grows}}. Two kinds count alike: grass models
    (grass_types: <texture val treshold> per climate) and the grass that moves as troops walk through it
    (interactive_grass: <climate name><terrain name threshold>)."""
    import xml.etree.ElementTree as ET
    out = defaultdict(dict)

    def put(climate, tex, th):
        if climate and tex and th is not None:
            v = float(th); old = out[climate].get(tex)
            out[climate][tex] = v if old is None else min(old, v)
    root = ET.fromstring(text)
    for kind in root.iter('grass_types'):
        for t in kind.findall('texture'):
            for cl in t.iter('climate'):
                for name in re.split(r'[,\s]+', cl.get('values') or ''):
                    put(name, t.get('val'), t.get('treshold') if t.get('treshold') is not None else t.get('threshold'))
    for kind in root.iter('interactive_grass'):
        for cl in kind.findall('climate'):
            for t in cl.iter('terrain'):
                put(cl.get('name'), t.get('name'), t.get('threshold'))
    return {k: dict(v) for k, v in out.items()}


def _hull(pts):
    pts = sorted(set((round(x, 2), round(z, 2)) for x, z in pts))
    if len(pts) < 3:
        return [list(p) for p in pts]
    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h
    lo = half(pts); up = half(reversed(pts))
    return [list(p) for p in lo[:-1] + up[:-1]]


def _footprints(extracted, log):
    """Footprints from the files 'Extract battle map assets.bat' copies out of the packs.
    buildings: {key: [x0, z0, x1, z1, height]} about the building's own origin; prefabs: {key: {'hull': outline,
    'box': [x0, z0, x1, z1], 'parts': how many buildings}} about the prefab's origin; trees: {key: [x0, z0, x1, z1,
    height]} about the trunk, from the tree models (key as a map's plants name it: 'trees/<kind>/<model>.rigid_model_v2'):
    how far each crown reaches, and which way it leans; crowns: {key: packed cells (pack_crown)}, its shape by height."""
    out = {'buildings': {}, 'prefabs': {}, 'trees': {}, 'crowns': {}, 'unread': {'buildings': 0, 'prefabs': 0, 'trees': 0}}
    troot = os.path.join(extracted, 'battleterrain', 'vegetation')
    for p in sorted(glob.glob(os.path.join(troot, 'trees', '*', '*.rigid_model_v2'))):
        with open(p, 'rb') as f:
            b = read_model_box(f.read())
            f.seek(0); cr = read_tree_crown(f.read())
        key = os.path.relpath(p, troot).replace(os.sep, '/')
        if b:
            out['trees'][key] = [round(b[0], 2), round(b[2], 2), round(b[3], 2), round(b[5], 2), round(b[4], 2)]
            if cr:
                out['crowns'][key] = pack_crown(cr)
        else:
            out['unread']['trees'] += 1
    root = os.path.join(extracted, 'rigidmodels', 'buildings')
    if not os.path.isdir(root):
        log("footprints: none (run 'Extract battle map assets.bat' to copy the buildings' files out of the packs)")
        return out
    for key in sorted(os.listdir(root)):
        p = os.path.join(root, key, key + '_tech.cs2.parsed')
        if os.path.exists(p):
            with open(p, 'rb') as f:
                b = read_building_box(f.read())
            if b:
                out['buildings'][key] = [round(b[0], 2), round(b[2], 2), round(b[3], 2), round(b[5], 2), round(b[4] - b[1], 2)]
            else:
                out['unread']['buildings'] += 1
    raw = {}; pdir = os.path.join(extracted, 'prefabs')
    for fn in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
        if fn.endswith('.bmd'):
            with open(os.path.join(pdir, fn), 'rb') as f:
                raw[fn[:-4]] = read_prefab(f.read())

    def corners(key, depth=0):
        """The ground-plane corner points of everything a prefab places, in the prefab's own frame, and how many buildings."""
        pts = []; n = 0
        for kind, k, (a, b, c, d), (x, y, z), _ in raw.get(key, ()):
            if kind == 'building':
                box = out['buildings'].get(k)
                if not box:
                    continue
                local = [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]; n += 1
            elif depth < 3:
                local, m = corners(k, depth + 1); n += m
            else:
                continue
            pts += [(x + a * u + c * w, z + b * u + d * w) for u, w in local]
        return pts, n
    for key in raw:
        pts, n = corners(key)
        if len(pts) >= 3:
            h = _hull(pts)
            out['prefabs'][key] = {'hull': h, 'box': [min(p[0] for p in h), min(p[1] for p in h), max(p[0] for p in h), max(p[1] for p in h)], 'parts': n,
                                   'base': prefab_base(raw[key])}
        else:
            out['unread']['prefabs'] += 1
    log(f"footprints: {len(out['buildings'])} buildings, {len(out['prefabs'])} prefabs and {len(out['trees'])} tree models measured; not read: {out['unread']['buildings']} buildings, {out['unread']['prefabs']} prefabs, {out['unread']['trees']} tree models"
        + ('' if out['trees'] else " (no tree models: run 'Extract battle map assets.bat' again; without them CA's trees in town keep a random turn)"))
    return out


def _grass(extracted, log):
    p = os.path.join(extracted, *GRASS_FILE.split('/'))
    if not os.path.exists(p):
        log("grass rules: none (run 'Extract terrain rules.bat' to copy them out of the packs)")
        return None
    with open(p, encoding='utf-8', errors='replace') as f:
        return read_grass_rules(f.read())


def build(gdb, paths, raw_data, extracted=None, out=FILE, log=print):
    """gdb: the game's tables (unit_creator.GameDB); paths: every file path in the game's packs; raw_data: the Assembly Kit's."""
    ground = _ground_types(gdb)
    textures = {r['texture_group']: r['ground_type'] for r in gdb.table('ground_type_to_texture_groups')['rows']}
    cat = {'version': VERSION, 'ground_types': ground, 'textures': textures,
           'climates': _climates(raw_data, ground, textures, log), 'cultures': _cultures(gdb, paths, raw_data, log),
           'game_climates': sorted(r['climate_type'] for r in gdb.table('climates')['rows']),
           'footprints': _footprints(extracted, log) if extracted else {'buildings': {}, 'prefabs': {}, 'unread': {'buildings': 0, 'prefabs': 0}},
           'burns': sorted(p.rsplit('/', 1)[-1][:-len('.burn.meta')] for p in paths if p.startswith('rigidmodels/burning/') and p.endswith('.burn.meta')),
           'grass': _grass(extracted, log) if extracted else None}
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(cat, f, indent=1)
    return Catalogue(cat)


# ---- using -----------------------------------------------------------------------------------------------------
class Catalogue:
    def __init__(self, data):
        self.data = data
        self._gt = {g['name']: g for g in data['ground_types']}
        self._burns = set(data.get('burns', ()))

    def climates(self): return sorted(self.data['climates'])
    def cultures(self): return sorted(self.data['cultures'])

    def climate(self, name):
        if name not in self.data['climates']:
            raise KeyError(f"no climate called '{name}' (climates: {', '.join(self.climates())})")
        return self.data['climates'][name]

    def culture(self, name):
        if name not in self.data['cultures']:
            raise KeyError(f"no culture called '{name}' (cultures: {', '.join(self.cultures())})")
        return self.data['cultures'][name]

    def ground_type(self, name):
        if name not in self._gt:
            raise KeyError(f"no ground type called '{name}'")
        return self._gt[name]

    def materials(self, climate):
        """What a map of this climate can be painted with: {name: {texture, ground_type, sets_ground_type, ca_share}}."""
        return self.climate(climate)['materials']

    def layers(self, climate):
        """Every raster layer a map of this climate may have."""
        return ('height', 'water', 'wetness') + COVERS + tuple(self.materials(climate))

    def assets(self, culture, role, kind='buildings', own_only=True):
        """A culture's pieces for one role (house, wall, gate, tower, temple...)."""
        return list(self.culture(culture)[kind].get(role, ()))

    def footprint(self, key, kind='building'):
        """A building's box [x0, z0, x1, z1, height] or a prefab's {'hull', 'box', 'parts'}, about its own origin; None if not measured."""
        return self.data['footprints']['buildings' if kind == 'building' else 'prefabs'].get(key)

    def base(self, key, kind='prefab'):
        """How far above its origin a building or prefab meets the ground (see prefab_base): 0 for a building. Read
        from the catalogue, or from the prefab's own file in out/extracted if the catalogue was built before it kept this."""
        if kind != 'prefab':
            return 0.0
        v = self.data['footprints']['prefabs'].get(key) or {}
        if 'base' in v:
            return v['base']
        cache = self.__dict__.setdefault('_bases', {})
        if key not in cache:
            p = os.path.join(EXTRACTED, 'prefabs', key + '.bmd')
            if os.path.exists(p):
                with open(p, 'rb') as f:
                    cache[key] = prefab_base(read_prefab(f.read()))
            else:
                cache[key] = None
        return cache[key] if cache[key] is not None else 0.0

    def _grass_all(self):
        g = self.data.get('grass')
        if g is None:
            cache = self.__dict__
            if '_grass' not in cache:
                p = os.path.join(EXTRACTED, *GRASS_FILE.split('/'))
                cache['_grass'] = read_grass_rules(open(p, encoding='utf-8', errors='replace').read()) if os.path.exists(p) else None
            g = cache['_grass']
        return g

    def grass_by_mask(self, mask):
        """The grass rules for a game climate (a tile's climate_mask, such as troy_anatolian_aegean), or None if not known."""
        g = self._grass_all()
        return None if g is None or not mask else g.get(mask, {})

    def grass_rules(self, climate):
        """{texture name: the least share of the blend that grows grass} for a climate's textures, or None if the game's
        grass rules haven't been extracted (then nothing is known about grass)."""
        return self.grass_by_mask(self.climate(climate)['settings'].get('climate_mask'))

    def bare_material(self, climate):
        """The material to lay where nothing should grow (a town's squares): plain ground whose texture grows
        no grass in this climate and slows nobody. (name, sure): sure is False if the grass rules weren't known, and the
        choice was made by its part alone."""
        mats = self.materials(climate); rules = self.grass_rules(climate)
        for name in BARE:
            m = mats.get(name)
            if not m or not m.get('texture') or m.get('sets_ground_type') or m.get('ground_type') in ('mud', 'mud_deep', 'forest'):
                continue
            if rules is None:
                return name, False
            if m.get('texture_name') not in rules:
                return name, True
        return None, rules is not None

    def houses(self, culture):
        """A culture's whole houses that have been measured: [(key, [x0, z0, x1, z1], kind)], kind 'building' or
        'prefab' (a house dressed with its roof, shades and pots: Egyptian, Canaanite and Mesopotamian houses mostly
        come this way). Parts of houses (doors, balconies, roofs, stairs...), groups and ruins are left out by name
        and by size. A prefab is measured from the pieces in it that have a box; a Mesopotamian house's own body has
        none (no logic file), so its footprint is that of its roof and trimmings and may be a little small."""
        fb = self.data['footprints']['buildings']; fp = self.data['footprints']['prefabs']; out = []; c = self.culture(culture)
        fits = lambda b: 5.0 <= max(b[2] - b[0], b[3] - b[1]) <= 26.0 and min(b[2] - b[0], b[3] - b[1]) >= 3.5
        for k in c['buildings'].get('house', ()):
            b = fb.get(k)
            if b and not HOUSE_PARTS.search(k) and fits(b) and b[4] >= 2.5:
                out.append((k, b[:4], 'building'))
        for k in c['prefabs'].get('house', ()):
            v = fp.get(k)
            if v and '.' not in k and not HOUSE_PARTS.search(k) and fits(v['box']) and v['parts'] >= 2:
                out.append((k, [round(x, 2) for x in v['box']], 'prefab'))
        return out

    def victory_points(self, culture):
        """The culture's own victory point prefabs (the art that stands on a capture point), measured ones only:
        {'fountain': [(key, box)], 'second': [(key, box)]}; 'second' is a palace, temple, market or smithy."""
        fp = self.data['footprints']['prefabs']; out = {'fountain': [], 'second': []}
        for keys in self.culture(culture)['prefabs'].values():
            for k in keys:
                m = re.search(r'_victory_point_(fountain|palace|temple|minor_temple|market|marketplace|smithy)', k)
                if m and k in fp and '.' not in k:
                    out['fountain' if m.group(1) == 'fountain' else 'second'].append((k, fp[k]['box']))
        return out

    def roads(self, culture):
        """The road materials a culture's town is drawn with: {'main', 'lane', 'border'} -> material name."""
        return dict(zip(('main', 'lane', 'border'), ROADS[culture]))

    def burns(self, key):
        """Whether the game has a burn file for a building (houses do; the source names it)."""
        return key in self._burns

    def owns(self, culture, key):
        """Whether a culture may use an asset: its own, or one of the shared families CA's own town of it mixes in."""
        c = self.culture(culture); own = culture_of_asset(key)
        return own == culture or (own is None and '_'.join(key.split('_')[:2]) in c.get('shared', {}))


def load(path=FILE):
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} is missing: run 'py battlemap_catalogue.py' to build the catalogue from your install")
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    if d.get('version') != VERSION:
        raise ValueError(f"{path} was built by another version of the tool: run 'py battlemap_catalogue.py' to build it again")
    return Catalogue(d)


def main():
    import pickle
    import packindex, unit_creator as uc, ron
    out = os.path.join(HERE, 'out'); schema = os.path.join(HERE, 'schema_ph_dyn.ron'); sp = os.path.join(out, 'schema_ph_dyn.ron.raw.pkl')
    if not os.path.exists(sp) or os.path.getmtime(sp) < os.path.getmtime(schema):
        with open(sp, 'wb') as f:
            pickle.dump(ron.load(schema), f)
    with open(sp, 'rb') as f:
        defs = pickle.load(f)['definitions']
    print('Reading the game packs...')
    files = packindex.GameFiles(os.path.join(os.path.dirname(HERE), 'data'), cache=os.path.join(out, 'pack_index.json.gz'))
    cat = build(uc.GameDB(files, defs), files.where, os.path.normpath(os.path.join(HERE, '..', 'assembly_kit', 'raw_data')), os.path.join(out, 'extracted'))
    print(f"Written: {FILE} ({len(cat.data['ground_types'])} ground types, {len(cat.climates())} climates, {len(cat.cultures())} cultures)")


if __name__ == '__main__':
    main()
