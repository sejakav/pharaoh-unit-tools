"""Climate kits for generated battle maps, counted from CA's own map sources rather than written by hand.

A kit is what a painting needs to become a map of one region: the project settings and ground textures CA's map of
that region uses, which texture plays which part (rock, scree, forest floor...), and its plants: which models, in
what mix, how big, how thick where they stand thickly and on what slopes.

battlemap_kits.json (next to this file) holds the kits already learned. 'python battlemap_kit.py <raw_data folder>'
learns them again from the Assembly Kit's sources. Standard library only.
"""
import json, math, os, sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

import battlemap_read as br
import battlemap_tiff as bt

HERE = os.path.dirname(os.path.abspath(__file__))
KITS_FILE = os.path.join(HERE, 'battlemap_kits.json')
# kit name -> (the tile source it is learned from, the battle source whose surroundings a map of this kit borrows)
SOURCES = {'anatolian': ('phar_minor_settlement/phar_anatolian_hit_low_360_01_14x10', 'phar_anatolian_hit_high_360_01_14x10'),
           'oasis': ('phar_oas/phar_oas_river_16x16_choke', 'phar_oas_river_16x16_choke')}
# plant families by the word in their model's folder name; anything else counts as scrub
TREES = ('pine', 'pinus', 'poplar', 'palm', 'juniper', 'olive', 'tamarisk', 'laurus', 'pomegr', 'cypress', 'oak', 'acacia', 'sycam', 'fig', 'tree')
STONES = ('stone', 'rock')
SCRUB = ('chenopod', 'lavender', 'shrub', 'bush', 'reed', 'papyrus')
# the part a ground texture plays, by the word in its name (first match wins)
PARTS = (('rock', 'rock'), ('scree', 'scree'), ('mud', 'mud'), ('forest', 'floor'), ('road', None), ('city', None), ('sand', 'sand'), ('grass', 'grass'))


def plant_class(key):
    fam = key.split('/')[1] if key.count('/') >= 2 else key
    if any(w in fam for w in STONES): return 'stones'
    if any(w in fam for w in SCRUB): return 'scrub'
    if any(w in fam for w in TREES): return 'trees'
    return 'scrub'


def _slopes(folder, name):
    """A coarse slope grid (degrees, one value per 8 m) from a source's height image, or None."""
    hp = next((os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.startswith(name + '.height.') and f.endswith('.tif')), None)
    if not hp:
        return None
    im = bt.read_tiff(hp); v = im.values(); w, h = im.w, im.h; step = 4; c = 2.0 * step
    gw, gh = w // step, h // step; g = [v[(j * step) * w + i * step] for j in range(gh) for i in range(gw)]
    out = [0.0] * (gw * gh)
    for j in range(1, gh - 1):
        for i in range(1, gw - 1):
            k = j * gw + i
            out[k] = math.degrees(math.atan(math.hypot((g[k + 1] - g[k - 1]) / (2 * c), (g[k + gw] - g[k - gw]) / (2 * c))))
    return gw, gh, out


def learn_one(raw_data, kit):
    tile, battle = SOURCES[kit]; folder = os.path.join(raw_data, 'terrain', 'tiles', 'battle', *tile.split('/'))
    m = br.BattleMap(folder, art=True)
    root = ET.parse(os.path.join(folder, m.name + '.terry')).getroot()
    d = root.find(".//pc[@type='QTU::ProjectTile']/data"); dd = d.find('data')
    out = {'source': tile, 'battle': battle, 'triangle_density': d.get('triangle_density'), 'settings': dict(dd.attrib),
           'tile_database': dict(dd.find('tile_database').attrib), 'water': dict(dd.find('water_plane_parameters').attrib)}
    names = {i: dd.get(f'texture_{i}', '') for i in range(1, 9)}
    family = lambda t: ''.join(ch for ch in t.replace('_low', '') if not ch.isdigit()).strip('_')
    parts = {'base': 1}
    for i in range(2, 9):
        part = next((p for w, p in PARTS if w in names[i]), None)
        if 'alt' not in parts and family(names[i]) == family(names[1]):
            parts['alt'] = i                       # a second everyday texture to break up the first
        elif part and part not in parts:
            parts[part] = i
    out['parts'] = parts
    import battlemap_check as bc
    edge = bc.edge_heights(m)
    out['edge_level'] = round(sorted(edge)[len(edge) // 2], 1) if edge else 1.0      # the height the map comes down to at its edge
    sl = _slopes(folder, m.name)
    by = defaultdict(lambda: {'models': Counter(), 'scales': defaultdict(list), 'cells': Counter(), 'slopes': []})
    for e in m.of('ECVegetation'):
        if e.parent is not None or e.pos is None:
            continue
        key = e.attr('ECVegetation', 'key'); c = by[plant_class(key)]
        c['models'][key] += 1; c['scales'][key].append(e.scale[0]); c['cells'][(int(e.pos[0] // 32), int(e.pos[2] // 32))] += 1
        if sl:
            i = int((e.pos[0] + 256) / 8); j = int((e.pos[2] + 256) / 8)
            if 0 <= i < sl[0] and 0 <= j < sl[1]:
                c['slopes'].append(sl[2][j * sl[0] + i])
    plants = {}
    for cls, c in by.items():
        counts = sorted(c['cells'].values()); full = counts[int(0.9 * (len(counts) - 1))] / 0.1024      # per hectare where it stands thickly
        models = []
        for key, n in c['models'].most_common():
            s = sorted(c['scales'][key])
            models.append([key, n, round(s[len(s) // 10], 2), round(s[9 * len(s) // 10], 2)])
        sp = sorted(c['slopes'])
        plants[cls] = {'per_ha': round(full, 1), 'count': sum(c['models'].values()), 'max_slope': round(sp[int(0.95 * (len(sp) - 1))], 1) if sp else None,
                       'models': models}
    out['plants'] = plants
    return out


def learn(raw_data):
    kits = {}
    for kit in SOURCES:
        kits[kit] = learn_one(raw_data, kit)
    with open(KITS_FILE, 'w', encoding='utf-8') as f:
        json.dump(kits, f, indent=1)
    return kits


def load():
    if not os.path.exists(KITS_FILE):
        raise FileNotFoundError(f"{KITS_FILE} is missing: run 'python battlemap_kit.py <assembly_kit raw_data folder>' to learn the kits again")
    with open(KITS_FILE, encoding='utf-8') as f:
        return json.load(f)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('usage: python battlemap_kit.py <assembly_kit raw_data folder>'); sys.exit(1)
    for name, k in learn(sys.argv[1]).items():
        print(f"{name}: from {k['source']}; textures {k['parts']}")
        for cls, p in sorted(k['plants'].items()):
            print(f"   {cls}: {p['count']} placed in {len(p['models'])} models, {p['per_ha']:.0f} per hectare where thick, on slopes up to {p['max_slope']} degrees")
