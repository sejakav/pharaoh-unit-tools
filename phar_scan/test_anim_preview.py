"""Self-test of the unit editor's clip previews (roadmap A4): the animated PNG writer and the Blender side on its own.

Written 8 Dec 2026 by a separate AI (Claude, builder "preview"), not by this toolkit's author.

    py test_anim_preview.py                                  (the PNG writer only)
    py test_anim_preview.py <parts folder> <skeleton.anim> <clip.anim> [blow seconds] [--blender <blender.exe>]

parts folder: a folder of .rigid_model_v2 parts on the game's skeleton (the Blender add-on's Export Pharaoh Unit as
Parts writes them, or the editor's Copy parts for Blender); skeleton.anim: animations/skeletons/humanoid01s.anim from
the game; clip.anim: any clip (yours from the add-on, or CA's); blow seconds: where to mark a blow (default: half way).
Without --blender it runs Blender here if this Python can `import bpy` (Blender as a Python module), else it looks
for Blender like the editor does. Prints PASS / FAIL lines and exits with 1 on a FAIL. What it checks:
  1. anim_png: frames written and read back the same, changed rectangles only after the first, delays kept;
  2. the clip job renders: one frame per 1/10 s of the clip, 240x320, a soldier in the middle, the blow frame (and
     only that one) framed red and held longer, the play strip moving, preview.json matching.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import anim_png    # noqa: E402
import tw_anim     # noqa: E402

FAILS = []


def report(ok, what, detail=''):
    print(f"[{'PASS' if ok else 'FAIL'}] {what}{': ' + detail if detail else ''}")
    if not ok:
        FAILS.append(what)


def test_writer(tmp):
    w, h = 31, 17
    pal = [(i, i, i) for i in range(250)] + [(220, 30, 30)]
    frames = []
    for k in range(5):
        rows = [bytearray([(x + y) % 250 for x in range(w)]) for y in range(h)]
        for y in range(3, 6):
            for x in range(2 + k * 4, 6 + k * 4):
                rows[y][x] = 250
        frames.append([bytes(r) for r in rows])
    delays = [100, 100, 400, 100, 100]
    path = os.path.join(tmp, 't.png')
    anim_png.write(path, frames, pal, delays)
    back = anim_png.read(path)
    same = all(f['rows'] == frames[k] for k, f in enumerate(back['frames']))
    rects = [f['rect'] for f in back['frames']]
    report(same and [round(f['delay_ms']) for f in back['frames']] == delays and back['loops'] == 0
           and rects[0] == (0, 0, w, h) and all(r[2] < w for r in rects[1:]),
           '1 animated PNG written and read back', f'{len(frames)} frames, rectangles {rects}')


def find_blender():
    try:
        import unit_card_render as ucr
        return ucr.find_blender(os.path.join(HERE, 'out'))
    except Exception as exc:
        return None if 'not found' in str(exc) else None


def test_render(tmp, parts, skeleton, clip, blow, blender):
    job_dir, out = os.path.join(tmp, 'job'), os.path.join(tmp, 'out')
    os.makedirs(job_dir)
    models = []
    for i, p in enumerate(sorted(glob.glob(os.path.join(parts, '*.rigid_model_v2')))):
        if 'standin' in os.path.basename(p).lower():
            continue
        shutil.copy(p, os.path.join(job_dir, f'f{i}.rigid_model_v2'))
        models.append({'name': os.path.basename(p), 'file': f'f{i}.rigid_model_v2', 'attach': None})
    shutil.copy(skeleton, os.path.join(job_dir, 'sk.anim'))
    shutil.copy(clip, os.path.join(job_dir, 'clip.anim'))
    a = tw_anim.read(clip)
    secs = (len(a['parts'][0][1]) - 1) / a['fps']
    blow = secs / 2 if blow is None else blow
    sk_name = os.path.basename(skeleton)[:-5]
    job = {'kind': 'clip', 'models': models, 'skeletons': {sk_name: 'sk.anim'}, 'skeleton': sk_name,
           'clip': 'clip.anim', 'impacts': [blow], 'fps': 10, 'size': [240, 320]}
    json.dump(job, open(os.path.join(job_dir, 'job.json'), 'w'), indent=1)
    script = os.path.join(HERE, 'card_render_blender.py')
    if blender == 'module':
        cmd = [sys.executable, '-c', f"import sys; sys.argv=['blender', '--', {job_dir!r}, {out!r}]; "
                                     f"exec(compile(open({script!r}).read(), {script!r}, 'exec'), "
                                     f"{{'__name__': '__main__', '__file__': {script!r}}})"]
    else:
        cmd = [blender, '-b', '--factory-startup', '--python', script, '--', job_dir, out]
    p = subprocess.run(cmd, capture_output=True, timeout=900)
    err = os.path.join(out, 'error.txt')
    if p.returncode or not os.path.isfile(os.path.join(out, 'preview.png')):
        why = open(err).read().strip().splitlines()[-1] if os.path.isfile(err) else (p.stderr or b'').decode()[-300:]
        return report(False, '2 clip preview rendered', why)
    info = json.load(open(os.path.join(out, 'preview.json')))
    png = anim_png.read(os.path.join(out, 'preview.png'))
    fr = png['frames']
    want = int(secs * 10 + 1e-6) + 1
    red = [k for k, f in enumerate(fr) if f['rows'][1][png['width'] // 2] == 248]
    held = [k for k, f in enumerate(fr) if f['delay_ms'] > 150]
    half = fr[len(fr) // 2]['rows']   # the soldier moves: pixels change between the first and the middle frame
    moved = sum(1 for y in range(20, png['height'] - 20) for a_, b_ in zip(fr[0]['rows'][y], half[y]) if abs(a_ - b_) > 8)
    strip = [sum(1 for v in f['rows'][png['height'] - 7] if v == 249) for f in fr if fr.index(f) not in red]
    ok = (len(fr) == want == info['frames'] and (png['width'], png['height']) == (240, 320) and red == held
          and len(red) == 1 and abs(red[0] / 10 - blow) <= 0.051 and moved > 300 and strip == sorted(strip) and strip[0] < strip[-1])
    report(ok, '2 clip preview rendered',
           f"{len(fr)} frames for {secs:.2f} s (want {want}), {png['width']}x{png['height']}, blow frame {red} held "
           f"{[round(fr[k]['delay_ms']) for k in held]} ms (blow at {blow:.2f} s), {moved} px changed between the "
           f"first and middle frames, play strip {strip[0]} -> {strip[-1]} px, "
           f"{os.path.getsize(os.path.join(out, 'preview.png')):,} bytes")
    shutil.copy(os.path.join(out, 'preview.png'), os.path.join(HERE, 'out', 'test_preview.png')) \
        if os.path.isdir(os.path.join(HERE, 'out')) else None


def main():
    args = sys.argv[1:]
    blender = None
    if '--blender' in args:
        i = args.index('--blender')
        blender = args[i + 1]
        args = args[:i] + args[i + 2:]
    tmp = tempfile.mkdtemp(prefix='anim_preview_test_')
    try:
        test_writer(tmp)
        if len(args) >= 3:
            if blender is None:
                try:
                    import bpy  # noqa: F401
                    blender = 'module'
                except ImportError:
                    blender = find_blender()
            if not blender:
                report(False, '2 clip preview rendered', 'no Blender found (give --blender <blender.exe>)')
            else:
                test_render(tmp, args[0], args[1], args[2], float(args[3]) if len(args) > 3 else None, blender)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('ALL PASS' if not FAILS else f'{len(FAILS)} FAILED')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
