"""Copy files out of the game's packs into out/extracted/, keeping their paths.

    py extract_files.py <path in the packs, or prefix*> [...]      (no paths: the campaign map overlays)
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import packindex

OVERLAYS = ['terrain/campaigns/phar_combi/' + f for f in (
    'colour_overlay.dds', 'colour_overlay_2.dds', 'border_mask.dds', 'attrition_overlay.dds', 'shroud_global.dds',
    'shroud_decals.bin', 'lf_height_map_lq.dds', 'campaign_markers.bin', 'environment_collection.xml')] + \
    ['campaign_maps/phar_combi/' + f for f in (
        'geographic_map.png', 'phar_comb_map.png', 'phar_comb_minimap.png', 'camera_heightmap.png', 'prebattle_map.png',
        'clickgen_map.jpg')]


def main(paths):
    data = os.path.join(os.path.dirname(HERE), 'data')
    files = packindex.GameFiles(data, cache=os.path.join(HERE, 'out', 'pack_index.json.gz'))
    out = os.path.join(HERE, 'out', 'extracted')
    expanded = []
    import fnmatch
    for p in paths:                      # wildcards: "folder/*.logic_heights"
        if '*' in p:
            expanded += sorted(f for f in files.where if fnmatch.fnmatchcase(f, p.lower()))
        else:
            expanded.append(p)
    for p in expanded:
        try:
            b = files.read(p)
        except Exception as e:
            print(f'{p}: not read ({e})'); continue
        dst = os.path.join(out, *p.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(b)
        print(f'{p}: {len(b) // 1024} KB')
    print('Done. The files are in', out)


if __name__ == '__main__':
    main(sys.argv[1:] or OVERLAYS)
