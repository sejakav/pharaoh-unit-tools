"""Tests for blender_jobs.py (the add-on's one-button jobs run from the editor). py test_blender_jobs.py

The Blender side (blender_addon_job.py) needs Blender and the add-on: try it from the editor's unit page.
"""
import json, os, stat, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import blender_jobs as bj

N = [0, 0]


def check(what, ok, detail=''):
    N[0] += 1; N[1] += bool(ok)
    print(('[PASS] ' if ok else '[FAIL] ') + what + ('' if ok else ' ' + str(detail)))


def refused(fn):
    try:
        fn()
    except bj.JobError as exc:
        return str(exc)
    return ''


def main():
    tmp = tempfile.mkdtemp(prefix='bj_')
    out = os.path.join(tmp, 'out'); os.makedirs(out)
    model = os.path.join(tmp, 'My Soldier.fbx'); open(model, 'wb').close()
    clips = os.path.join(tmp, 'clips'); os.makedirs(clips)
    check('model: a missing file is refused', 'no file' in refused(lambda: bj.make_job('model', {'path': model + 'x'}, out)))
    txt = os.path.join(tmp, 'notes.txt'); open(txt, 'w').close()
    check('model: other file types are refused', 'Give a .fbx' in refused(lambda: bj.make_job('model', {'path': txt}, out)))
    j = bj.make_job('model', {'path': '"' + model + '"', 'name': ''}, out)
    check('model: path quotes stripped, name from the file, whole by default',
          j['model'] == model and j['name'] == 'my_soldier' and j['mode'] == 'WHOLE' and j['output_dir'].endswith('from_blender'), j)
    check('anims: a missing folder is refused', 'no folder' in refused(lambda: bj.make_job('anims', {'path': clips + 'x'}, out)))
    check('anims: unknown weapon refused', 'weapon' in refused(lambda: bj.make_job('anims', {'path': clips, 'weapon': 'LASER'}, out)))
    j = bj.make_job('anims', {'path': clips, 'weapon': 'SPEAR_SHIELD', 'set_name': 'my clips!'}, out)
    check('anims: weapon and a safe set name', j['weapon'] == 'SPEAR_SHIELD' and j['set_name'] == 'my_clips', j)
    jobs = bj.Jobs(out, find_blender=lambda o: (_ for _ in ()).throw(RuntimeError('unit card: Blender 4.2 or later was not found')))
    check('no Blender: a plain refusal', 'Blender 4.2' in refused(lambda: jobs.start('anims', {'path': clips})))
    if os.name != 'nt':   # a stand-in for Blender that writes the result the real job would
        lib = os.path.join(tmp, 'lib'); os.makedirs(lib)
        fake = os.path.join(tmp, 'fakeblender')
        with open(fake, 'w') as f:
            f.write('#!' + sys.executable + '\nimport sys, json\na = sys.argv[sys.argv.index("--") + 1:]\n'
                    f'json.dump({{"ok": True, "level": "INFO", "lines": ["Wrote 3 clip(s)"], "library": {lib!r}, "where": {lib!r}, "blend": ""}}, open(a[1], "w"))\n')
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        jobs = bj.Jobs(out, find_blender=lambda o: fake)
        st = jobs.start('anims', {'path': clips})
        check('a job starts and says what it works on', st['state'] == 'working' and st['what'] == 'clips', st)
        check('one job at a time', 'still working' in refused(lambda: jobs.start('anims', {'path': clips})) or jobs.status()['state'] != 'working')
        for _ in range(100):
            if jobs.status()['state'] != 'working':
                break
            time.sleep(0.1)
        st = jobs.status()
        check('the add-on\'s summary comes back', st['state'] == 'done' and st['lines'] == ['Wrote 3 clip(s)'], st)
        note = json.load(open(os.path.join(out, 'library.json')))
        # the real add-on writes the clips to <output>/anims/pharaoh: they are copied into <output>/library/<set>
        jd = os.path.join(tmp, 'jobdir'); os.makedirs(jd)
        base = os.path.join(tmp, 'fb'); ap = os.path.join(base, 'anims', 'pharaoh'); os.makedirs(ap)
        open(os.path.join(ap, 'clips.json'), 'w').write('{"clips": []}'); open(os.path.join(ap, 'a.anim'), 'wb').close()
        json.dump({'kind': 'anims', 'folder': clips, 'set_name': 'my_set', 'output_dir': base}, open(os.path.join(jd, 'job.json'), 'w'))
        r = bj.file_result({'ok': True, 'where': os.path.join(base, 'library', 'my_set'), 'library': ''}, jd)
        check('clips written outside the library are filed into it', r['library'] == os.path.join(base, 'library')
              and sorted(os.listdir(r['where'])) == ['a.anim', 'clips.json'], r)
        check('the library becomes the newest, so sections 7 and 10 list it', note['library'] == lib, note)
    else:
        print('[SKIP] the stand-in Blender run (not on Windows)')
    print(f'{N[1]} of {N[0]} passed')
    return 0 if N[0] == N[1] else 1


if __name__ == '__main__':
    sys.exit(main())
