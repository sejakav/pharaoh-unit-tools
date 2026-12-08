"""Pack a folder laid out like a pack (e.g. CAIME's output) into a mod pack in the game's data folder.

  py pack_folder.py <folder> <pack name>
  py pack_folder.py "out\\caime" caime_vanilla_test
  py pack_folder.py "out\\caime" caime_test_mapdata map_data.esf
Every file under <folder> goes in with its path relative to <folder> (campaign_maps/phar_combi/... and so on).
Extra arguments keep only files whose path contains one of them.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_creator as uc

DATA = os.path.join(os.path.dirname(HERE), 'data')


def main(folder, name, only=()):
    if not os.path.isabs(folder):
        folder = os.path.join(HERE, folder)
    if not uc.KEY_RE.match(name):
        sys.exit('Pack name: 3-80 lowercase letters, digits and underscores.')
    files = {}
    for root, _, names in os.walk(folder):
        for n in names:
            p = os.path.join(root, n)
            rel = os.path.relpath(p, folder).replace(os.sep, '/')
            if rel.lower() in ('readme.txt',) or rel.lower().endswith('.caime_original') or (only and not any(o.lower() in rel.lower() for o in only)):
                continue
            files[rel] = open(p, 'rb').read()
            print(f'  {rel}  ({len(files[rel]):,} bytes)')
    if not files:
        sys.exit(f'Nothing to pack in {folder}')
    out = os.path.join(DATA, name + '.pack')
    uc.write_pack(out, name, {}, [], None, None, files)
    print(f'Wrote {out} with {len(files)} file(s).')


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
