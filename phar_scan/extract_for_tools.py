"""Copy the game files the unit tools' builders asked for into one zip: every database table (db/*_tables/*, about
56 MB) plus any path or folder listed in out/wanted_files.txt (one per line; a line ending in / takes the whole folder).

Written 8 Dec 2026 by a separate AI (Claude, the unit tools' coordinator), not by this toolkit's author.
Reads the game's packs only; writes out/tools_files.zip and out/tools_files_index.tsv, nothing else.

    py extract_for_tools.py
"""
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import packindex


def main():
    data = os.path.join(os.path.dirname(HERE), 'data')
    out = os.path.join(HERE, 'out')
    files = packindex.GameFiles(data, cache=os.path.join(out, 'pack_index.json.gz'))
    want = []
    lst = os.path.join(out, 'wanted_files.txt')
    if os.path.exists(lst):
        with open(lst, encoding='utf-8') as fh:
            want = [ln.strip().replace('\\', '/').lower() for ln in fh if ln.strip() and not ln.startswith('#')]
    picked = [p for p in files.where if p.startswith('db/')]
    for w in want:
        picked += [p for p in files.where if p.startswith(w)] if w.endswith('/') else [w]
    picked = sorted(dict.fromkeys(picked))
    z = os.path.join(out, 'tools_files.zip')
    n, skipped = 0, []
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf, \
            open(os.path.join(out, 'tools_files_index.tsv'), 'w', encoding='utf-8') as ix:
        ix.write('path\tpack\tbytes\n')
        for p in picked:
            try:
                b = files.read(p)
            except Exception as exc:
                skipped.append(f'{p}: {exc}')
                continue
            zf.writestr(p, b); n += 1
            ix.write(f'{p}\t{os.path.basename(str(files.where.get(p, ("?",))[0]))}\t{len(b)}\n')
    for s in skipped[:20]:
        print('not read:', s)
    print(f'{n} files copied, {len(skipped)} not read.')
    print(f'Done: {z} ({os.path.getsize(z) // 1048576} MB)')


if __name__ == '__main__':
    main()
