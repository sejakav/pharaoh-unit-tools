"""New regions on the Dynasties campaign map (phar_combi): split a region in two.

Spec (inside a mod spec's "campaign"):
  "splits": [{"name": "Balat", "from": "<region key>", "province": "<province key or ''>",
              "paint": [[start, length], ...],     # painted cells of the editor's map (lookup / step), row-major
              "town": [x, y]}]                       # lookup pixel (origin top left) of the new town's centre
The editor's map shows the lookup image at 1/step size; a painted cell covers step x step hexes.

What a split needs, all made here:
  * map.hex: the hexes and the new town written straight into the file (CAIME's own save scrambles the
    region numbers of a Dynasties map once a region is added), then CAIME processes it (map data,
    pathfinding), fix_map_data puts map data in the game's region order, and lookup_images recolours
    the game's lookup images.
  * database rows (regions, campaign_map_regions, region_to_province_junctions, campaign_map_settlements)
    and names; the new region comes after every existing one (next campaign_map_regions index).
  * Assembly Kit start rows (start_pos_regions, _settlements, _region_slot_templates, _region_religions,
    copied from the region it comes from), so BOB converts them with the rest of the start tables.
  * the campaign start: the game builds it from BOB's tables, the new rows and the new map files
    (BOB's own run of the game can't: it gives the game only the start tables).
"""
import collections, hashlib, json, os, random, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_creator as uc
import campaign_creator as cc
import region_creator as rc
from maphex import MapHex, DIRS

CAMPAIGN = cc.CAMPAIGN
GAME = os.path.dirname(HERE)
DATA = os.path.join(GAME, 'data')
OUT = os.path.join(HERE, 'out')
PROJECT = os.path.join(HERE, 'caime_projects', CAMPAIGN)
BASE_MAPS = [os.path.join(PROJECT, 'backups', n) for n in ('map_original.hex', 'map_before_balat.hex')]
CAIME = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'CampaignMapToolkit', 'current', 'CAIME.exe')
CAIME_OUT = os.path.join(OUT, 'caime', 'campaign_maps', CAMPAIGN)
LOOKUP_SRC = os.path.join(OUT, 'extracted', 'campaign_maps', CAMPAIGN)
SUPPORT_PACK = os.path.join(DATA, 'caime_db_support.pack')
MAPBUILD = os.path.join(OUT, 'mapbuild')
MAP_FILES = ('map_data.esf', 'pathfinding.ppd', 'phar_comb_lookup.tga', 'phar_comb_lookup.dds', 'phar_comb_lookup_minimap.tga')
AK_TABLES = ('regions', 'campaign_map_regions', 'region_to_province_junctions', 'campaign_map_settlements',
             'start_pos_region_slot_templates', 'start_pos_region_religions')
MIN_HEXES = 150
KEY_PREFIX = 'phar_mod_'


def splits_hash(splits):
    return hashlib.sha1(json.dumps(splits or [], sort_keys=True).encode()).hexdigest()[:16]


def slug(name):
    s = re.sub(r'[^a-z0-9]+', '_', (name or '').lower()).strip('_')
    return s[:40]


def region_key(split, province):
    short = re.sub(r'^(phar_main_|phar_map_|phar_mod_)', '', province)
    return f"{KEY_PREFIX}{short}_{slug(split['name'])}"


def map_hash(splits, borders=None, keys=(), base_keys=()):
    """Hash of everything the map files depend on. Splits alone hash as before (when their region keys are what
    they were before provinces could change: base_keys); borders and changed keys join in otherwise."""
    if not borders and list(keys) == list(base_keys):
        return splits_hash(splits)
    return hashlib.sha1(json.dumps({'splits': splits or [], 'borders': borders or [], 'keys': list(keys)},
                                   sort_keys=True).encode()).hexdigest()[:16]


# --------------------------------------------------------------------------- the base map
_BASE = None


def base_map():
    global _BASE
    if _BASE is None:
        p = next((p for p in BASE_MAPS if os.path.exists(p)), None)
        if not p:
            raise uc.Problem('the untouched map.hex is missing (caime_projects/phar_combi/backups/map_original.hex)')
        _BASE = open(p, 'rb').read()
    return MapHex(_BASE)


def hex_ring(m, x, y):
    return [(nx, ny) for _, nx, ny in m.neighbours(x, y)]


def port_template(water):
    """The port a town gets on this water (as the game's own towns on it have)."""
    if 'nile' in water:
        return 'phar_main_port_nile'
    if 'tigris' in water or 'euphrates' in water:
        return 'phar_map_port_tigris'
    return 'phar_main_port_coast'


def find_port(m, painted, town):
    """Where a new town's port goes, as the game's ports are laid out: one land hex of the region next to the town,
    with the water hexes beside it (all marked as the town's slot 1). None if the town isn't by the water."""
    best = None
    centre = next((h for h in town if all(n in town for n in hex_ring(m, *h))), None)
    # a hex beside the town, or else one of the town's own outer hexes (then it is the port's, not the town's)
    for h in sorted(painted - town) + sorted(town - {centre}):
        if not any(n in town for n in hex_ring(m, *h) if n != h) or not m.passable(*h):
            continue
        if best and h in town and best[0] not in town:
            continue
        water = []
        for n in hex_ring(m, *h):
            r = m.region(*n)
            if 0 <= r < len(m.types) and m.types[r] == 2 and m.town_slot(*n) < 0 \
                    and not any(m.town_slot(*k) >= 0 and k not in town and k != h for k in hex_ring(m, *n)):
                water.append(n)
        if water and (best is None or (best[0] in town and h not in town) or len(water) > len(best[1])):
            best = (h, water)
    if not best:
        return None
    h, water = best
    water = water[:3]
    return {'hexes': {h} | set(water), 'water': m.regions[m.region(*water[0])]}


def connected(cells):
    """Is a set of (x, row) hexes one piece?"""
    if not cells:
        return True
    todo = [next(iter(cells))]; seen = {todo[0]}
    while todo:
        x, y = todo.pop()
        for dq, dr in DIRS[x & 1]:
            n = (x + dq, y + dr)
            if n in cells and n not in seen:
                seen.add(n); todo.append(n)
    return len(seen) == len(cells)


def pieces(cells):
    """The connected pieces of a set of hexes, largest first."""
    left, out = set(cells), []
    while left:
        todo = [left.pop()]; piece = set(todo)
        while todo:
            x, y = todo.pop()
            for dq, dr in DIRS[x & 1]:
                n = (x + dq, y + dr)
                if n in left:
                    left.discard(n); piece.add(n); todo.append(n)
        out.append(piece)
    return sorted(out, key=len, reverse=True)


SCRAP = 40          # leftover bits up to this size join the other part instead of failing the checks


def tidy(painted, rest, keep_in_rest=()):
    """Painting in cells leaves scraps along edges: small loose bits of either part join the other part."""
    keep = set(keep_in_rest)
    for _ in range(2):
        ps = pieces(painted)
        for p in ps[1:]:
            if len(p) <= SCRAP:
                painted -= p; rest |= p
        rs = pieces(rest)
        main = next((p for p in rs if p & keep), rs[0] if rs else set())
        for p in rs:
            if p is not main and len(p) <= SCRAP and not (p & keep):
                rest -= p; painted |= p
    return painted, rest


def region_hexes(m, idx, box):
    """Hexes of region idx inside box (x0, y0, x1, y1 in hex coordinates, rows from the bottom)."""
    x0, y0, x1, y1 = box
    out = set()
    for y in range(max(0, y0), min(m.height, y1 + 1)):
        for x in range(max(0, x0), min(m.width, x1 + 1)):
            if m.region(x, y) == idx:
                out.add((x, y))
    return out


def resolve(m, split, step, region_box, province_of):
    """The hexes and town of one split, with problems and warnings. region_box: (x0, y0, x1, y1) in lookup
    pixels (origin top left) around the source region."""
    probs, warns = [], []
    name, src = (split.get('name') or '').strip(), split.get('from')
    label = name or 'New region'
    if not name:
        probs.append('New region: give it a name.')
    if src not in m.regions:
        return {'problems': probs + [f'{label}: {src} is not on the map.'], 'warnings': warns}
    si = m.regions.index(src)
    if m.types[si] != 1:
        return {'problems': probs + [f'{label}: only land regions can be split.'], 'warnings': warns}
    if src == FILLER:
        return resolve_new_land(m, split, step, label, probs, warns, province_of)
    H = m.height
    x0, y0, x1, y1 = region_box
    box = (x0 - 4, H - 1 - (y1 + 4), x1 + 4, H - 1 - (y0 - 4))
    whole = region_hexes(m, si, box)
    painted = set()
    W = m.width // step
    for start, length in split.get('paint') or []:
        for i in range(start, start + length):
            ox, oy = i % W, i // W
            for dy in range(step):
                for dx in range(step):
                    x, y = ox * step + dx, H - 1 - (oy * step + dy)
                    if (x, y) in whole:
                        painted.add((x, y))
    town_old = {h for h in whole if m.town_slot(*h) == 0}
    painted, rest = tidy(painted, whole - painted, town_old)
    if town_old:
        ox = sum(x for x, _ in town_old) / len(town_old); oy = sum(y for _, y in town_old) / len(town_old)
        old_town = [round(ox), round(H - 1 - oy)]
    else:
        old_town = None
    res = {'problems': probs, 'warnings': warns, 'src': src, 'hexes': painted, 'rest': rest, 'town': set(), 'old_town': old_town}
    if len(painted) < MIN_HEXES:
        probs.append(f'{label}: paint more of the region ({len(painted)} hexes; at least {MIN_HEXES}).')
        return res
    if len(rest) < MIN_HEXES:
        probs.append(f'{label}: leave more of the old region ({len(rest)} hexes left; at least {MIN_HEXES}).')
    if not connected(painted):
        probs.append(f'{label}: the painted part is in more than one piece.')
    if rest and not connected(rest):
        probs.append(f'{label}: what is left of the old region would be in more than one piece.')
    if town_old & painted:
        probs.append(f"{label}: the painted part covers the old region's town. Leave the town out.")
    t = split.get('town')
    if not t:
        probs.append(f'{label}: click where its town should be.')
    else:
        cx, cy = int(t[0]), H - 1 - int(t[1])
        town = {(cx, cy)} | set(hex_ring(m, cx, cy))
        res['town'] = town
        near = set()
        for h in town:
            near |= set(hex_ring(m, *h))
        if not town <= painted:
            probs.append(f'{label}: the town must be inside the painted part.')
        elif not all(m.passable(*h) for h in town):
            probs.append(f'{label}: the town is on impassable ground. Move it.')
        elif not near <= painted:
            probs.append(f'{label}: the town is too close to the edge of the region. Move it inwards.')
        elif any(m.town_slot(*h) >= 0 for h in near):
            probs.append(f'{label}: the town is too close to another town.')
    if not split.get('province') and not province_of.get(src):
        probs.append(f'{label}: choose a province.')
    wet = any(m.region(nx, ny) != si and m.types[m.region(nx, ny)] == 2
              for h in painted for nx, ny in hex_ring(m, *h) if 0 <= m.region(nx, ny) < len(m.types))
    _port(m, split, res, painted, label, probs, warns, wet)
    return res


def _port(m, split, res, painted, label, probs, warns, wet):
    if not split.get('port'):
        if wet:
            warns.append(f'{label}: the new region touches water; tick "Port" to give its town one.')
        return
    if not res['town']:
        return
    p = find_port(m, painted, res['town'])
    if not p:
        probs.append(f'{label}: its town is not by the water, so it can\'t have a port. Put the town next to the coast or a river.')
        return
    res['port'] = p['hexes']
    res['port_template'] = port_template(p['water'])


def resolve_new_land(m, split, step, label, probs, warns, province_of):
    """A new region painted on the unplayable land: its land becomes passable (mountains stay impassable)."""
    H, W, fi = m.height, m.width // step, m.regions.index(FILLER)
    painted = set()
    for start, length in split.get('paint') or []:
        for i in range(start, start + length):
            ox, oy = i % W, i // W
            for dy in range(step):
                for dx in range(step):
                    x, y = ox * step + dx, H - 1 - (oy * step + dy)
                    if 0 <= x < m.width and 0 <= y < H and m.region(x, y) == fi:
                        painted.add((x, y))
    ps = pieces(painted)
    for p in ps[1:]:
        if len(p) <= SCRAP:
            painted -= p
    res = {'problems': probs, 'warnings': warns, 'src': FILLER, 'hexes': painted, 'rest': set(), 'town': set(),
           'old_town': None, 'new_land': True}
    if len(painted) < MIN_HEXES:
        probs.append(f'{label}: paint more of the unplayable land ({len(painted)} hexes; at least {MIN_HEXES}).')
        return res
    if not connected(painted):
        probs.append(f'{label}: the painted land is in more than one piece.')
    like = split.get('like') or ''
    if like not in m.regions or like == FILLER or m.types[m.regions.index(like)] != 1:
        probs.append(f'{label}: choose the region whose settlement it is like.')
    blocked = blocked_grounds(m)
    t = split.get('town')
    if not t:
        probs.append(f'{label}: click where its town should be.')
    else:
        cx, cy = int(t[0]), H - 1 - int(t[1])
        town = {(cx, cy)} | set(hex_ring(m, cx, cy))
        res['town'] = town
        near = set()
        for h in town:
            near |= set(hex_ring(m, *h))
        if not town <= painted:
            probs.append(f'{label}: the town must be inside the painted land.')
        elif any(m.hexes[m._o(*h) + 5] in blocked for h in town):
            probs.append(f'{label}: the town is on mountains. Move it.')
        elif not near <= painted:
            probs.append(f'{label}: the town is too close to the edge of the region. Move it inwards.')
        elif any(m.town_slot(*h) >= 0 for h in near):
            probs.append(f'{label}: the town is too close to another town.')
    if not split.get('province') and not province_of.get(FILLER):
        probs.append(f'{label}: choose a province.')
    touches = set()
    for h in painted:
        for n in hex_ring(m, *h):
            r = m.region(*n)
            if r != fi and 0 <= r < len(m.types) and n not in painted:
                touches.add(m.types[r])
    if not touches:
        warns.append(f'{label}: it touches no other region and no sea, so armies can\'t reach it '
                     '(unless another new region or a border change joins it up).')
    _port(m, split, res, painted, label, probs, warns, 2 in touches)
    hard = sum(1 for h in painted if m.hexes[m._o(*h) + 5] in blocked)
    if hard:
        warns.append(f'{label}: {hard} of its hexes are mountains and stay impassable.')
    return res


def apply_splits(m, splits, resolved, keys):
    """Write the splits into the map (new regions go last in the region list)."""
    for sp, r, key in zip(splits, resolved, keys):
        new = len(m.regions)
        m.regions.append(key); m.types.append(1)
        for x, y in r['hexes']:
            m.set_region(x, y, new)
            if r.get('new_land'):
                open_hex(m, x, y)
        for x, y in r['town']:
            m.set_town(x, y, 0)
            if r.get('new_land'):
                m.hexes[m._o(x, y) + 2] &= ~0x08 & 0xFF
        for x, y in r.get('port') or ():      # the port: slot 1 of the town, as the game's ports are
            m.set_town(x, y, 1)
        xs = [x for x, _ in r['hexes']]; ys = [y for _, y in r['hexes']]
        m.update_edge_masks(min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1)
    return m


def copy_map(m):
    c = MapHex.__new__(MapHex)
    c.__dict__.update(m.__dict__)
    c.hexes = bytearray(m.hexes); c.regions = list(m.regions); c.types = list(m.types)
    return c


# --------------------------------------------------------------------------- reshaping borders
TOWN_GAP = 2        # rings of hexes around a town that stay with its region
STRAY = 8           # fewer painted hexes than this of a region are left alone
FILLER = 'phar_main_other'   # the impassable land around the playable map ("Other regions")
_BLOCKED = None


def blocked_grounds(m):
    """Ground types (hex byte 5) that are mostly impassable on the playable land: mountains and the like stay
    impassable when filler land is opened."""
    global _BLOCKED
    if _BLOCKED is None:
        fi = m.regions.index(FILLER) if FILLER in m.regions else -1
        tot, imp = collections.Counter(), collections.Counter()
        b = m.hexes
        for o in range(0, len(b), 16 * 3):          # every third hex is plenty
            r = ((b[o + 1] << 5) | (b[o] >> 3)) - 1
            if 0 <= r < len(m.types) and m.types[r] == 1 and r != fi:
                g = b[o + 5]
                tot[g] += 1
                if b[o + 2] & 0x08:
                    imp[g] += 1
        _BLOCKED = {g for g in tot if imp[g] > tot[g] / 2}
    return _BLOCKED


def open_hex(m, x, y):
    """Make a filler hex passable unless its ground is mountain-like."""
    o = m._o(x, y)
    if m.hexes[o + 5] not in blocked_grounds(m):
        m.hexes[o + 2] &= ~0x08 & 0xFF


def flood(m, start, idx):
    """Hexes of region idx connected to the hexes in start."""
    seen = {h for h in start if m.region(*h) == idx}
    todo = list(seen)
    while todo:
        x, y = todo.pop()
        for _, nx, ny in m.neighbours(x, y):
            if (nx, ny) not in seen and m.region(nx, ny) == idx:
                seen.add((nx, ny)); todo.append((nx, ny))
    return seen


def town_hexes(m, cells):
    return {h for h in cells if m.town_slot(*h) >= 0}


def resolve_border(m, border, step, name_of):
    """Land painted onto a region from its neighbours. m: the map with the splits (and earlier borders) made.
    border: {"to": region key, "paint": [[start, length], ...]} in cells of the editor's map.
    name_of(key) gives a region's name. Returns problems, warnings, moves [(donor key, hexes)], hexes taken."""
    probs, warns = [], []
    to = border.get('to')
    label = name_of(to)
    res = {'problems': probs, 'warnings': warns, 'moves': [], 'taken': 0, 'donors': {}}
    if to not in m.regions:
        probs.append(f'{label}: not on the map.'); return res
    ti = m.regions.index(to)
    H, W = m.height, m.width // step
    painted = collections.defaultdict(set)
    skipped = 0
    for start, length in border.get('paint') or []:
        for i in range(start, start + length):
            ox, oy = i % W, i // W
            for dy in range(step):
                for dx in range(step):
                    x, y = ox * step + dx, H - 1 - (oy * step + dy)
                    if not (0 <= x < m.width and 0 <= y < H):
                        continue
                    r = m.region(x, y)
                    if r == ti or not 0 <= r < len(m.types):
                        continue
                    if m.types[r] != 1:
                        skipped += 1; continue
                    painted[r].add((x, y))
    if not painted:
        probs.append(f'{label}: paint over the land of a neighbouring region that should become part of it.')
        return res
    near = region_cells_near(m, ti, painted)
    own = flood(m, near, ti)
    taken_all = set()
    for d, hexes in sorted(painted.items()):
        if len(hexes) < STRAY:      # edge bits of a region the paint only grazed
            continue
        dkey = m.regions[d]; dname = name_of(dkey)
        if dkey == FILLER:          # opening up the unplayable land: no town, no size to keep
            res['moves'].append((dkey, hexes))
            res['donors']['unplayable land'] = len(hexes)
            res['opened'] = len(hexes)
            taken_all |= hexes
            continue
        whole = flood(m, hexes, d)
        towns = town_hexes(m, whole)
        if not towns:
            warns.append(f'{label}: {dname} has no town; its land stays as it is.'); continue
        guard = set(towns)
        for _ in range(TOWN_GAP):
            guard |= {n for h in guard for n in hex_ring(m, *h)}
        if hexes & guard:
            probs.append(f"{label}: the painted land comes too close to {dname}'s town. Leave a gap around it.")
            continue
        rest = whole - hexes
        before = len(pieces(whole))
        rp = pieces(rest)
        for p in rp:            # loose scraps of the old region join the new owner
            if not (p & towns) and len(p) <= SCRAP:
                rest -= p; hexes = hexes | p
        if len(pieces(rest)) > before:
            probs.append(f'{label}: what is left of {dname} would be in more than one piece.')
        if len(rest) < MIN_HEXES:
            probs.append(f'{label}: leave {dname} at least {MIN_HEXES} hexes ({len(rest)} left).')
        res['moves'].append((dkey, hexes))
        res['donors'][dname] = len(hexes)
        taken_all |= hexes
    if skipped:
        warns.append(f'{label}: water is left as it is ({skipped} painted hexes of sea or river).')
    if taken_all and (not near or not connected(own | taken_all)):
        probs.append(f'{label}: the painted land must touch {label} and be in one piece with it.')
    res['taken'] = len(taken_all)
    return res


POCKET = 20        # cut-off bits of opened land smaller than this aren't worth a warning


def cut_off(m, groups):
    """Opened unplayable land that armies can't reach. m: the finished map (splits, borders and open land made).
    groups: [(label, hexes, town)] of land taken from the unplayable land (town: a new region's town hexes, or
    empty). The game's pathfinder treats land that no passable hex or sea joins to the playable map as an island
    of its own and refuses every move into it, so a new region must touch walkable land or the sea.
    Returns (problems, warnings)."""
    opened = set()
    for _, hexes, _ in groups:
        opened |= {h for h in hexes if m.passable(*h)}
    probs, warns = [], []
    stranded = set()
    for piece in pieces(opened):
        joined = False
        for x, y in piece:
            for _, nx, ny in m.neighbours(x, y):
                if (nx, ny) not in opened and m.passable(nx, ny):
                    joined = True; break
            if joined:
                break
        if not joined:
            stranded |= piece
    for label, hexes, town in groups:
        lost = stranded & hexes
        if not lost:
            continue
        if town and town & stranded:
            probs.append(f'{label}: armies can\'t reach it. Its land is walled off from the playable map by '
                         f'unplayable land or mountains; paint it so it meets land armies can walk on, or the sea.')
        elif len(lost) >= POCKET:
            warns.append(f'{label}: {len(lost)} hexes of the opened land are walled off by unplayable land or '
                         'mountains, so armies can\'t go there.')
    return probs, warns


def resolve_open(m, spec, step):
    """Impassable land of playable regions painted to become passable (a test of opening land; the unplayable
    land is opened with borders and new regions instead). Returns the hexes."""
    H, W = m.height, m.width // step
    fi = m.regions.index(FILLER) if FILLER in m.regions else -1
    out = set()
    for start, length in spec.get('paint') or []:
        for i in range(start, start + length):
            ox, oy = i % W, i // W
            for dy in range(step):
                for dx in range(step):
                    x, y = ox * step + dx, H - 1 - (oy * step + dy)
                    if 0 <= x < m.width and 0 <= y < H:
                        r = m.region(x, y)
                        if r != fi and 0 <= r < len(m.types) and m.types[r] == 1 and not m.passable(x, y):
                            out.add((x, y))
    return out


def apply_open(m, hexes):
    for x, y in hexes:
        m.hexes[m._o(x, y) + 2] &= ~0x08 & 0xFF


def region_cells_near(m, idx, painted):
    """Hexes of region idx next to the painted hexes (a start for flooding the region)."""
    out = set()
    for hexes in painted.values():
        for h in hexes:
            for n in hex_ring(m, *h):
                if m.region(*n) == idx:
                    out.add(n)
    return out


def apply_border(m, resolved, to):
    ti = m.regions.index(to)
    xs, ys = [], []
    for donor, hexes in resolved['moves']:
        for x, y in hexes:
            m.set_region(x, y, ti); xs.append(x); ys.append(y)
            if donor == FILLER:
                open_hex(m, x, y)
    if xs:
        m.update_edge_masks(min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1)
    return m


# --------------------------------------------------------------------------- database rows
def region_specs(gdb, splits, province_for=None):
    """RegionSpecs for the splits, in order (keys, provinces, colours and indices are fixed by the order).
    province_for(split) gives a split's province key (new provinces, moved regions); default: as chosen, or the
    province of the region it comes from."""
    rtp = {r['region']: r['province'] for r in gdb.table('region_to_province_junctions')['rows']}
    specs = []
    for s in splits:
        tpl = s.get('like') if s.get('from') == FILLER else s['from']
        prov = province_for(s) if province_for else (s.get('province') or rtp.get(tpl or '', ''))
        specs.append(rc.RegionSpec(region_key(s, prov), (s.get('name') or '').strip(), tpl or '', prov))
    return specs


def base_keys(gdb, splits):
    """Region keys the splits had before provinces could be made or changed (for map_hash)."""
    return [s.key for s in region_specs(gdb, splits)]


def db_rows(gdb, splits, warn, province_for=None):
    specs = region_specs(gdb, splits, province_for)
    rows, loc = rc.build(gdb, specs, warn)
    return specs, rows, loc


# --------------------------------------------------------------------------- Assembly Kit start rows
def ak_add(tab, sp_regions, specs, fresh):
    """Add new regions to the Assembly Kit tables (XmlTable objects by name). sp_regions: the start_pos_regions
    XmlTable (shared with campaign start edits). A new region's town gets a port slot only when it was given a
    port on the map (spec.port: the port template); it starts with nothing built there. Returns region key -> start region id."""
    ids = {}
    for s in specs:
        key, tpl = s.key, s.template
        t = tab['regions'].find(key=tpl)[0]
        tab['regions'].add_copy(t, key, key=key, onscreen=s.name, battle_name=s.battle_name,
                                r=s.colour[0], g=s.colour[1], b=s.colour[2])
        t = tab['campaign_map_regions'].find(campaign_map=CAMPAIGN, region=tpl)[0]
        tab['campaign_map_regions'].add_copy(t, CAMPAIGN + key, region=key, index=s.index)
        t = tab['region_to_province_junctions'].find(region=tpl)[0]
        tab['region_to_province_junctions'].add_copy(t, key + s.province, region=key, province=s.province, is_capital=0)
        t = tab['campaign_map_settlements'].find(settlement_id='settlement:' + tpl)[0]
        tab['campaign_map_settlements'].add_copy(t, 'settlement:' + key, settlement_id='settlement:' + key)
        t = sp_regions.find(region=tpl, campaign=CAMPAIGN)[0]
        trid, rid = t['fields']['id'], fresh()
        sp_regions.add_copy(t, key + CAMPAIGN, id=rid, region=key, faction_capital=0)
        ids[key] = rid
        port = getattr(s, 'port', None)
        primary_row = None
        for st in tab['start_pos_region_slot_templates'].find(campaign=CAMPAIGN, region=tpl):
            f = st['fields']
            if f['slot_type'] == 'primary':
                primary_row = st
            if f['slot_type'] == 'port':
                continue
            sid = fresh()
            tab['start_pos_region_slot_templates'].add_copy(st, sid + CAMPAIGN + key + f['slot_type'] + f['slot_template'],
                                                            id=sid, region=key)
        if port and primary_row:
            sid = fresh()
            tab['start_pos_region_slot_templates'].add_copy(primary_row, sid + CAMPAIGN + key + 'port' + port,
                                                            id=sid, region=key, slot_type='port', slot_template=port,
                                                            infrastructure_idx=-1)
        for rr in tab['start_pos_region_religions'].find(region=trid):
            tab['start_pos_region_religions'].add_copy(rr, rid + rr['fields']['religion'], region=rid)
        S = tab['start_pos_settlements']
        t = S.find(settlement_id='settlement:' + tpl, region=trid)[0]
        extra = {f: '' for f in ['port_building'] + [f'building{i}' for i in range(1, 6)]
                 + [f'infrastructure{i}' for i in range(1, 6)] if f in t['fields']}
        S.add_copy(t, 'settlement:' + key + rid, settlement_id='settlement:' + key, region=rid, id=fresh(),
                   onscreen_name='{{tr:regions_onscreen_%s}}' % key, **extra)
    return ids


def fresh_ids(*tables):
    used = set()
    for t in tables:
        for r in t.rows():
            used.add(str(r.get('id') or r.get('ID') or ''))

    def fresh():
        while True:
            i = str(random.randint(1_000_000_000, 2_100_000_000))
            if i not in used:
                used.add(i); return i
    return fresh


# --------------------------------------------------------------------------- map processing (CAIME)
class MapPlan:
    """What the map files of a mod are made from: the splits (resolved on the base map), their database rows,
    and the borders (resolved in order on the map with the splits made)."""

    def __init__(self, hash, base, splits=(), resolved=(), specs=(), rows=None, borders=(), opened=()):
        self.hash, self.base, self.splits, self.resolved = hash, base, list(splits), list(resolved)
        self.specs, self.rows, self.borders = list(specs), rows or {}, list(borders)   # borders: [(to key, resolved)]
        self.opened = set(opened)                                                     # hexes made passable

    def empty(self):
        return not self.splits and not self.borders


class MapJob:
    """Process the map for a mod's map edits in the background: map.hex, CAIME, fix, lookup images."""

    def __init__(self):
        self.state = {'status': 'idle'}
        self.thread = None

    def folder(self, mod):
        return os.path.join(MAPBUILD, mod)

    def built(self, mod, hash):
        try:
            meta = json.load(open(os.path.join(self.folder(mod), 'build.json')))
        except (OSError, ValueError):
            return False
        return meta.get('hash') == hash and all(os.path.exists(os.path.join(self.folder(mod), f)) for f in MAP_FILES)

    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, D, mod, plan):
        if self.running():
            raise uc.Problem('the map is already being processed')
        import threading
        self.state = {'status': 'running', 'mod': mod, 'step': 'starting', 'at': time.time()}
        self.thread = threading.Thread(target=self._run, args=(D, mod, plan), daemon=True)
        self.thread.start()

    def _step(self, s):
        self.state['step'] = s

    def _run(self, D, mod, plan):
        try:
            self._step('writing map.hex')
            m = copy_map(plan.base)
            apply_splits(m, plan.splits, plan.resolved, [s.key for s in plan.specs])
            for to, r in plan.borders:
                apply_border(m, r, to)
            apply_open(m, plan.opened)
            hp = os.path.join(PROJECT, 'map.hex')
            open(hp + '.tmp', 'wb').write(m.write()); os.replace(hp + '.tmp', hp)
            self._step('telling CAIME about the new regions')
            write_support_pack(D, plan.rows)
            self._step('CAIME: map data, pathfinding, lookup (a few minutes; a window opens)')
            if not os.path.exists(CAIME):
                raise uc.Problem(f'CAIME is not installed at {CAIME}')
            t0 = time.time()
            flags = getattr(subprocess, 'CREATE_NEW_CONSOLE', 0)
            code = subprocess.call([CAIME, 'process', '-m', hp, '--pathfinding', '--map-data', '--lookup'],
                                   cwd=HERE, creationflags=flags, timeout=3600)
            for f in ('map_data.esf', 'pathfinding.ppd'):
                p = os.path.join(CAIME_OUT, f)
                if not os.path.exists(p) or os.path.getmtime(p) < t0:
                    raise uc.Problem(f'CAIME did not write {f} (exit code {code}). Is RPFM open? '
                                     'CAIME reads the database through it.')
            self._step('putting the map data in the game\'s region order')
            import fix_map_data as fx
            order = fx.region_order(CAMPAIGN, [SUPPORT_PACK], gdb=D.gdb)
            dst = self.folder(mod)
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            os.makedirs(dst)
            data, changed, problems = fx.fix(open(os.path.join(CAIME_OUT, 'map_data.esf'), 'rb').read(), order)
            if problems:
                raise uc.Problem('map data: ' + '; '.join(problems))
            open(os.path.join(dst, 'map_data.esf'), 'wb').write(data)
            shutil.copy2(os.path.join(CAIME_OUT, 'pathfinding.ppd'), os.path.join(dst, 'pathfinding.ppd'))
            self._step('lookup images')
            import lookup_images as li
            if not os.path.exists(os.path.join(LOOKUP_SRC, li.TGA)):
                extract_lookups(D)
            li.apply_changes(LOOKUP_SRC, dst, m, lookup_changes(D.gdb, plan), log=lambda *a: None)
            json.dump({'hash': plan.hash, 'at': time.time(), 'regions': [s.key for s in plan.specs],
                       'borders': [to for to, _ in plan.borders]},
                      open(os.path.join(dst, 'build.json'), 'w'))
            self.state = {'status': 'done', 'mod': mod}
        except Exception as e:
            self.state = {'status': 'failed', 'mod': mod, 'error': str(e), 'step': self.state.get('step')}


def lookup_changes(gdb, plan):
    """Recolouring of the lookup images, in order: the splits, then each border's land per old owner."""
    rgb = {r['key']: (r['r'], r['g'], r['b']) for r in gdb.table('regions')['rows']}
    for r in plan.rows.get('regions', []):
        rgb[r['key']] = (r['r'], r['g'], r['b'])
    out = []
    for sp, s, r in zip(plan.splits, plan.specs, plan.resolved):
        out.append((s.key, r['hexes'], rgb[s.key], rgb[sp.get('from') or s.template]))
    for to, r in plan.borders:
        for donor, hexes in r['moves']:
            out.append((f'{to} from {donor}', hexes, rgb[to], rgb[donor]))
    return out


def write_support_pack(D, rows):
    """CAIME reads regions through RPFM from this pack: the campaigns table it needs plus the new regions."""
    import packindex as pi
    keep = {}
    if os.path.exists(SUPPORT_PACK):
        for e in pi.read_index(SUPPORT_PACK)['files']:
            if e[0].startswith('db/campaigns_tables/'):
                keep[e[0]] = pi.read_file(SUPPORT_PACK, e)
    if not keep:
        raise uc.Problem(f'{SUPPORT_PACK} is missing; it holds the campaigns table CAIME needs')
    uc.write_pack(SUPPORT_PACK, 'caime_db_support', rc.caime_rows(rows), [], D.defs, D.gdb, keep)


def extract_lookups(D):
    files = D.files
    os.makedirs(LOOKUP_SRC, exist_ok=True)
    for f in ('phar_comb_lookup.tga', 'phar_comb_lookup.dds', 'phar_comb_lookup_minimap.tga'):
        open(os.path.join(LOOKUP_SRC, f), 'wb').write(files.read(f'campaign_maps/{CAMPAIGN}/{f}'))


# --------------------------------------------------------------------------- building the start with the game
BOB_PACK = os.path.join(GAME, 'assembly_kit', 'raw_data', 'EmpireDesignData', 'campaigns', CAMPAIGN + '.pack')
WORK_PACK = 'zz_map_build'
SCRIPT = 'map_build_script.txt'
LOOSE_START = os.path.join(DATA, 'campaigns', CAMPAIGN, 'startpos.esf')


AI_FILES = ('hlp_data.esf', 'spd_data.esf')
LOOSE_MAP = os.path.join(DATA, 'campaign_maps', CAMPAIGN)


class StartJob:
    """Run the game on BOB's start tables + new regions + new map files. It writes the new startpos.esf and,
    with AI map data on, hlp_data.esf and spd_data.esf (into data/campaign_maps/<map>/, which must exist)."""

    def __init__(self):
        self.state = {'status': 'idle'}
        self.thread = None

    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, D, mod, files, on_done, ai_folder=None):
        if self.running():
            raise uc.Problem('the game is already building a campaign start')
        import threading
        self.state = {'status': 'running', 'mod': mod, 'at': time.time(), 'ai': bool(ai_folder)}
        self.thread = threading.Thread(target=self._run, args=(D, mod, files, on_done, ai_folder), daemon=True)
        self.thread.start()

    def _run(self, D, mod, files, on_done, ai_folder):
        pack = os.path.join(DATA, WORK_PACK + '.pack')
        script = os.path.join(GAME, SCRIPT)
        moved, made_dir = [], False
        try:
            uc.write_pack(pack, WORK_PACK, {}, [], D.defs, None, files)
            outs = [LOOSE_START] + ([os.path.join(LOOSE_MAP, f) for f in AI_FILES] if ai_folder else [])
            for p in outs:                       # keep what is there: the game writes its results loose here
                if os.path.exists(p):
                    if os.path.exists(p + '.map_build_bak'):
                        os.remove(p + '.map_build_bak')
                    shutil.move(p, p + '.map_build_bak'); moved.append(p)
            if ai_folder and not os.path.isdir(LOOSE_MAP):
                os.makedirs(LOOSE_MAP); made_dir = True
            open(script, 'w').write(f'mod {WORK_PACK}.pack;\nprocess_campaign_startpos {CAMPAIGN} ;\n'
                                    + ('process_campaign_ai_map_data;\n' if ai_folder else '')
                                    + 'quit_after_campaign_processing;\n')
            t0 = time.time()
            subprocess.call([os.path.join(GAME, 'Pharaoh.exe'), SCRIPT + ';'], cwd=GAME, timeout=3 * 3600)
            if not os.path.exists(LOOSE_START) or os.path.getmtime(LOOSE_START) < t0:
                raise uc.Problem('the game did not write a campaign start. Its crash report is in '
                                 '%APPDATA%\\The Creative Assembly\\PharaohDynasties\\crash_report.')
            data = open(LOOSE_START, 'rb').read()
            os.remove(LOOSE_START)
            got = []
            if ai_folder:
                for f in AI_FILES:
                    p = os.path.join(LOOSE_MAP, f)
                    if os.path.exists(p) and os.path.getmtime(p) >= t0:
                        shutil.move(p, os.path.join(ai_folder, f)); got.append(f)
            on_done(data)
            self.state = {'status': 'done', 'mod': mod, 'ai': bool(ai_folder), 'ai_files': got,
                          'seconds': int(time.time() - t0)}
        except Exception as e:
            self.state = {'status': 'failed', 'mod': mod, 'error': str(e)}
        finally:
            for p in moved:
                if os.path.exists(p + '.map_build_bak'):
                    if os.path.exists(p):
                        os.remove(p)
                    shutil.move(p + '.map_build_bak', p)
            if made_dir and os.path.isdir(LOOSE_MAP) and not os.listdir(LOOSE_MAP):
                os.rmdir(LOOSE_MAP)
                parent = os.path.dirname(LOOSE_MAP)
                if os.path.isdir(parent) and not os.listdir(parent):
                    os.rmdir(parent)
            for p in (pack, script):
                if os.path.exists(p):
                    os.remove(p)


def ai_built(folder):
    return all(os.path.exists(os.path.join(folder, f)) for f in AI_FILES)


def start_files(D, mod, specs, rows, loc, map_folder, extra=None):
    """Files for the game's start build: BOB's binary start tables + the new regions' and provinces' rows (+ extra
    files, such as a replaced table) + the map files (none when only provinces change)."""
    import packindex as pi, dbcodec
    if not os.path.exists(BOB_PACK):
        raise uc.Problem('BOB has not converted the start tables yet (no campaigns/phar_combi.pack in the Assembly Kit)')
    files = {}
    regs = None
    for e in pi.read_index(BOB_PACK)['files']:
        n = e[0].replace('\\', '/')
        if '_tables/' in n:
            files[n] = pi.read_file(BOB_PACK, e)
            if n.startswith('db/start_pos_regions_tables/'):
                regs = dbcodec.decode(files[n], D.defs, 'start_pos_regions')['rows']
    have = {r['region'] for r in regs or []}
    missing = [s.key for s in specs if s.key not in have]
    if missing:
        raise uc.Problem('BOB\'s start tables are older than this preparation (missing ' + ', '.join(missing) + '). Run BOB again.')
    files.update(region_files(D, mod, rows, loc))
    files.update(extra or {})
    for f in MAP_FILES if map_folder else ():
        files[f'campaign_maps/{CAMPAIGN}/{f}'] = open(os.path.join(map_folder, f), 'rb').read()
    return files


def region_files(D, mod, rows, loc):
    """The new regions' database rows and names as pack files (named after the mod)."""
    import dbcodec
    gdb = D.gdb
    out = {}
    for t, r in rows.items():
        if not r:
            continue
        meta = gdb.table(t)
        out[f'db/{t}_tables/{mod}_regions'] = dbcodec.encode({'version': meta['version'], 'guid': dbcodec.new_guid(),
                                                               'fields': meta['fields'], 'rows': r})
    out[f'text/db/{mod}_regions.loc'] = dbcodec.encode_loc(loc)
    return out


def table_files(D, table, rows):
    """A whole table in place of the base game's: every base-game file of the table is replaced, the first with
    all the rows and any others empty."""
    import dbcodec
    meta = D.gdb.table(table)
    paths = sorted(p for p in D.files.where if p.startswith(f'db/{table}_tables/'))
    if not paths:
        raise uc.Problem(f'{table}: no base-game table file found')
    out = {}
    for i, p in enumerate(paths):
        out[p] = dbcodec.encode({'version': meta['version'], 'guid': dbcodec.new_guid(), 'fields': meta['fields'],
                                 'rows': rows if i == 0 else []})
    return out
