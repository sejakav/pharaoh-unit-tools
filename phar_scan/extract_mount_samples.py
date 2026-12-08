"""Copy samples of the game's mounts, chariots, riders and campaign figures into one zip, for measuring the chariot,
horse, oxen and camel work (roadmap D6, D8, D9, D10).

Written 8 Dec 2026 by a separate AI (Claude, the unit tools' coordinator), not by this toolkit's author.
Reads the game's packs only; writes out/mount_samples.zip and out/mount_samples_index.tsv, nothing else.

    py extract_mount_samples.py
"""
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import packindex

SKELETONS = ('horse01', 'oxen01', 'camel01', 'chariot01', 'tombchariot01', 'humanoid01', 'humanoid01s',
             'humanoid01s2', 'humanoid01b')
CLIP_ROOTS = ('animations/battle/horse01/', 'animations/battle/oxen01/', 'animations/battle/camel01/',
              'animations/battle/tombchariot01/', 'animations/battle/chariot01/',
              'animations/battle/humanoid01/rider/', 'animations/campaign/')
MODEL_ROOTS = ('warmachines/chariot/', 'variantmeshes/_variantmodels/horse01/', 'variantmeshes/_variantmodels/oxen01/',
               'variantmeshes/_variantmodels/camel01/')
CLIP_BUDGET = 260 * 1024 * 1024      # bytes of .anim files at most
MODEL_BUDGET = 120 * 1024 * 1024     # bytes of models and their small files at most (textures left out)
TEXTURE_FOLDERS = ('warmachines/chariot/phar_chariots_base/tex/', 'warmachines/chariot/phar_can_maryannu_chariot/tex/', 'warmachines/chariot/phar_main_egyptian_chariot_01/tex/')
CAMPAIGN_CLIPS = 40                  # cam_*.anim clips from the battle folders (the campaign map's figures)


def main():
    data = os.path.join(os.path.dirname(HERE), 'data')
    files = packindex.GameFiles(data, cache=os.path.join(HERE, 'out', 'pack_index.json.gz'))
    allp = sorted((p, e[1]) for p, (_pack, e) in files.where.items())
    roots = CLIP_ROOTS + MODEL_ROOTS
    mine = [(p, s) for p, s in allp if p.startswith(roots) or p.startswith('animations/skeletons/')]
    out = os.path.join(HERE, 'out')
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'mount_samples_index.tsv'), 'w', encoding='utf-8') as fh:
        fh.write('path\tbytes\n')
        for p, s in mine:
            fh.write(f'{p}\t{s}\n')

    picked = []
    # skeletons
    for p, s in mine:
        if p.startswith('animations/skeletons/') and p.rsplit('/', 1)[-1].split('.')[0] in SKELETONS:
            picked.append(p)
    # clips under the mount, chariot, rider and campaign folders, spread over the folders, with every timing file
    groups = {}
    for p, s in mine:
        if p.startswith(CLIP_ROOTS) and p.endswith('.anim') and '/campaign_cinematic/' not in p:
            groups.setdefault(p.rsplit('/', 1)[0], []).append((p, s))
    used = 0
    rounds = max((len(v) for v in groups.values()), default=0)
    for i in range(rounds):                          # one clip from each folder per round, until the budget is used
        for g in sorted(groups):
            if i < len(groups[g]):
                p, s = groups[g][i]
                if used + s <= CLIP_BUDGET:
                    picked.append(p); used += s
    picked += [p for p, s in mine if p.startswith(CLIP_ROOTS) and not p.endswith('.anim')
               and '/campaign_cinematic/' not in p]   # timing files, .bin sets
    cam = [p for p, s in allp if re.search(r'/cam_[^/]*\.anim$', p) and p.startswith('animations/battle/')]
    picked += cam[:CAMPAIGN_CLIPS]
    picked += [p[:-5] + ext for p in cam[:CAMPAIGN_CLIPS] for ext in ('.anm.meta', '.snd.meta')
               if files.exists(p[:-5] + ext)]
    # models: every chariot, wreck, break-up and mount model with its definitions and materials, no textures
    mused = 0
    for p, s in mine:
        if p.startswith(MODEL_ROOTS) and not p.endswith('.dds') and mused + s <= MODEL_BUDGET:
            picked.append(p); mused += s
    # the look definitions of mounts (variantmeshdefinitions naming horse01/oxen01/camel01 models) are small: take them all
    picked += [p for p, s in allp if p.startswith('variantmeshes/variantmeshdefinitions/') and
               re.search(r'(horse|oxen|ox_|camel|chariot)', p)]
    picked.append('animations/animation_tables/animation_tables.animpack')
    picked = list(dict.fromkeys(picked))
    _write(files, out, 'mount_samples.zip', picked, used, mused)
    # the textures of three of CA's chariots, in their own zip, for the chariot texture work
    _write(files, out, 'mount_textures.zip', [p for p, s in mine if p.endswith('.dds') and p.startswith(TEXTURE_FOLDERS)], 0, 0)


def _write(files, out, name, picked, used, mused):
    z = os.path.join(out, name)
    n, skipped = 0, 0
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for p in picked:
            try:
                zf.writestr(p, files.read(p)); n += 1
            except Exception as exc:
                skipped += 1
                print(f'{p}: not read ({exc})')
    print(f'{n} files copied ({used // 1048576} MB of clips, {mused // 1048576} MB of models), {skipped} not read.')
    print(f'Done: {z} ({os.path.getsize(z) // 1048576} MB) and the full list in out\\mount_samples_index.tsv')


if __name__ == '__main__':
    main()
