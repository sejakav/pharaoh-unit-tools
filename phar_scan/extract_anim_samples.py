"""Copy samples of the game's foot-soldier animations into one zip, for measuring new weapon grips and attack timing.

Written 8 Dec 2026 by a separate AI (Claude, from the Unit Bridge add-on chat), not by this toolkit's author.
Roadmap: depth items D1 (weapon grips), D2/D3 (charge, jumping and multi-blow attacks) and D6 (missile units).
Reads the game's packs only; writes out/anim_samples.zip and out/humanoid01_anim_index.tsv, nothing else.

    py extract_anim_samples.py
"""
import os, re, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import packindex

ROOT = 'animations/battle/humanoid01/'
KINDS = [('stand', r'_stand_\d'), ('walk', r'_walk_\d'), ('run', r'_run_\d'), ('charge', r'_charge_\d'),
         ('jump', r'jump\w*attack'), ('attack', r'_attack_\d'), ('missile', r'(fire|shoot|reload|aim|throw|release|loose)'),
         ('death', r'_death_(front|back)_0?1\b')]
PER_KIND = 4                     # clips of each kind per weapon folder
ANIM_BUDGET = 250 * 1024 * 1024  # bytes of .anim files at most


def main():
    data = os.path.join(os.path.dirname(HERE), 'data')
    files = packindex.GameFiles(data, cache=os.path.join(HERE, 'out', 'pack_index.json.gz'))
    mine = sorted((p, e[1]) for p, (_pack, e) in files.where.items() if p.startswith(ROOT))
    out = os.path.join(HERE, 'out')
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'humanoid01_anim_index.tsv'), 'w', encoding='utf-8') as fh:
        fh.write('path\tbytes\n')
        for p, size in mine:
            fh.write(f'{p}\t{size}\n')
    anims = [(p, s) for p, s in mine if p.endswith('.anim')]
    picked, used = [], 0
    groups = {}
    for p, s in anims:
        groups.setdefault(p[len(ROOT):].split('/', 1)[0], []).append((p, s))
    for g, items in sorted(groups.items()):
        for kind, rx in KINDS:
            hits = [x for x in items if re.search(rx, x[0].rsplit('/', 1)[-1])][:PER_KIND]
            for p, s in hits:
                if used + s <= ANIM_BUDGET and p not in picked:
                    picked.append(p); used += s
    stems = {p[:-5] for p in picked}
    metas = [p for p, _s in mine if p.endswith('.meta')]
    tables = ['animations/animation_tables/animation_tables.animpack']
    z = os.path.join(out, 'anim_samples.zip')
    n = 0
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for p in picked + metas + tables:
            try:
                zf.writestr(p, files.read(p)); n += 1
            except Exception as exc:
                print(f'{p}: not read ({exc})')
    print(f'{len(groups)} weapon folders, {len(anims)} clips in the game; {len(picked)} clips ({used // 1048576} MB) '
          f'and {len(metas)} timing files copied.')
    print(f'Done: {z} ({os.path.getsize(z) // 1048576} MB) and the full list in out\\humanoid01_anim_index.tsv')


if __name__ == '__main__':
    main()
