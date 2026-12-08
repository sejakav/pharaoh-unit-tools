"""Copy files out of the game's packs into a folder, by path fragment.

  py extract.py ancill crown/phar_ancillary
writes every .lua file whose path contains any fragment to out/extracted/, keeping its folders.
  py extract.py --any campaign_maps/phar_combi/map_data
does the same for files of any type.
Reads only file lists and the matching files; never unpacks whole packs.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import packindex

DATA = os.path.join(os.path.dirname(HERE), 'data')
OUT = os.path.join(HERE, 'out')


def main(frags, exts=('.lua',)):
    files = packindex.GameFiles(DATA, cache=os.path.join(OUT, 'pack_index.json.gz'))
    dest = os.path.join(OUT, 'extracted')
    n = 0
    for path in sorted(files.where):
        if exts and not path.endswith(exts):
            continue
        if any(f.lower() in path for f in frags):
            target = os.path.join(dest, *path.split('/'))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            try:
                open(target, 'wb').write(files.read(path))
                n += 1; print('  ' + path)
            except Exception as e:
                print(f'  skipped {path}: {e}')
    print(f'{n} file(s) written to {dest}')


if __name__ == '__main__':
    args = sys.argv[1:]
    if args and args[0] == '--any':
        main(args[1:], exts=None)
    else:
        main(args or ['ancill', 'phar_ancillary', 'loot', 'item'])
