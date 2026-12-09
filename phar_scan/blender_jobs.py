"""The unit editor runs the Blender add-on's one-button jobs in a background Blender (roadmap stage 2, 9 Dec 2026).

Make Unit from Model and Make Animations from Folder, as the add-on's Start here panel does them, without opening
Blender: blender_addon_job.py runs inside Blender and writes the add-on's own summary. One job at a time; each gets a
folder out/blender_jobs/<id>/ with job.json, result.json and Blender's log. The files go to out/from_blender/ (and
its library/ folder, unless the add-on's preferences name another library), and the library becomes the newest in
library.json, so sections 7 and 10 list the result.
"""
import json, os, shutil, subprocess, sys, threading, time

import unit_card_render as ucr, unit_library as ulib

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, 'blender_addon_job.py')
MODEL_EXT = ('.fbx', '.glb', '.gltf', '.blend')
WEAPONS = [('', 'Let the clip names decide'), ('SWORD_SHIELD', 'Sword or Khopesh and Shield'), ('SPEAR_SHIELD', 'Spear and Shield'),
           ('AXE', 'Axe or Mace (with or without shield)'), ('TWO_HANDED_SPEAR', 'Two-Handed Spear'),
           ('TWO_HANDED_AXE', 'Two-Handed Axe or Hammer'), ('BOW', 'Bow'), ('JAVELIN_SHIELD', 'Javelins and Shield'),
           ('SLING', 'Sling (shield optional)'), ('HORSE_ARCHER', 'Horse archer (bow, on a horse)'),
           ('JAVELIN_RIDER', 'Javelin rider (javelins, on a horse)')]


class JobError(Exception):
    pass


def safe(name, fallback):
    s = ''.join(c if c.isalnum() or c in '_-' else '_' for c in (name or '').strip()).strip('_')
    return s[:60] or fallback


def make_job(kind, body, out_dir):
    """The job.json for a request from the page, or JobError with what to fix."""
    path = (body.get('path') or '').strip().strip('"')
    base = os.path.join(out_dir, 'from_blender')
    if kind == 'model':
        if not os.path.isfile(path):
            raise JobError(f'There is no file {path or "(none given)"}.')
        if not path.lower().endswith(MODEL_EXT):
            raise JobError('Give a .fbx, .glb, .gltf or .blend file (from Mixamo, download it With Skin).')
        name = safe(body.get('name') or os.path.splitext(os.path.basename(path))[0], 'custom_unit').lower()
        mode = body.get('mode') if body.get('mode') in ('WHOLE', 'ARMOUR') else 'WHOLE'
        return {'kind': 'model', 'model': path, 'name': name, 'mode': mode, 'output_dir': base}
    if kind == 'anims':
        if not os.path.isdir(path):
            raise JobError(f'There is no folder {path or "(none given)"}.')
        weapon = body.get('weapon') or ''
        if weapon not in dict(WEAPONS):
            raise JobError('Unknown weapon type.')
        return {'kind': 'anims', 'folder': path, 'weapon': weapon, 'set_name': safe(body.get('set_name') or '', ''),
                'output_dir': base}
    raise JobError('Unknown job.')


def file_result(r, jd):
    """Put the result where the editor's library lists look: <output>/library/<name>/. Make Animations from Folder writes
    its clips to <output>/anims/pharaoh (and a model export may land in <output>/textures) whatever the library
    setting, so a result that isn't in the library yet is copied there."""
    try:
        with open(os.path.join(jd, 'job.json'), encoding='utf-8') as f:
            job = json.load(f)
    except (OSError, ValueError):
        return r
    if r.get('where') and os.path.isdir(r['where']) and os.listdir(r['where']):
        return r
    base = job['output_dir']
    if job['kind'] == 'anims':
        src = os.path.join(base, 'anims', 'pharaoh')
        name = job.get('set_name') or safe(os.path.basename(os.path.normpath(job['folder'])), 'my_clips')
        ok = os.path.isfile(os.path.join(src, 'clips.json'))
    else:
        src = os.path.join(base, 'textures')
        name = job.get('name') or 'custom_unit'
        ok = os.path.isdir(src) and any(f.lower().startswith(name.lower()) for f in os.listdir(src))
    if not ok:
        return r
    dest = os.path.join(base, 'library', name)
    os.makedirs(dest, exist_ok=True)
    for f in os.listdir(src):
        if job['kind'] == 'anims' or f.lower().startswith(name.lower()):
            sp = os.path.join(src, f)
            (shutil.copytree(sp, os.path.join(dest, f), dirs_exist_ok=True) if os.path.isdir(sp) else shutil.copy2(sp, dest))
    return dict(r, where=dest, library=os.path.join(base, 'library'))


class Jobs:
    def __init__(self, out_dir, find_blender=ucr.find_blender, timeout=3600):
        self.out, self.find, self.timeout = out_dir, find_blender, timeout
        self.lock, self.cur = threading.Lock(), None

    def start(self, kind, body):
        with self.lock:
            if self.cur and self.cur['state'] == 'working':
                raise JobError('Blender is still working on the last job. Wait for it to finish.')
            job = make_job(kind, body, self.out)
            try:
                exe = self.find(self.out)
            except Exception as exc:
                raise JobError(str(exc).replace('unit card: ', ''))
            jid = time.strftime('%Y%m%d-%H%M%S') + '_' + kind
            jd = os.path.join(self.out, 'blender_jobs', jid)
            os.makedirs(jd, exist_ok=True)
            os.makedirs(job['output_dir'], exist_ok=True)
            with open(os.path.join(jd, 'job.json'), 'w', encoding='utf-8') as f:
                json.dump(job, f, indent=1)
            self.cur = {'id': jid, 'kind': kind, 'state': 'working', 'started': time.time(), 'lines': [],
                        'what': os.path.basename(job.get('model') or job.get('folder'))}
            threading.Thread(target=self._run, args=(exe, jd, self.cur), daemon=True).start()
            return self.status()

    def _run(self, exe, jd, cur):
        res_path = os.path.join(jd, 'result.json')
        flags = 0x08000000 if sys.platform == 'win32' else 0   # no console window
        try:
            with open(os.path.join(jd, 'blender_log.txt'), 'wb') as log:
                p = subprocess.run([exe, '-b', '--python-exit-code', '3', '-P', SCRIPT, '--',
                                    os.path.join(jd, 'job.json'), res_path],
                                   stdout=log, stderr=subprocess.STDOUT, timeout=self.timeout, creationflags=flags)
            try:
                with open(res_path, encoding='utf-8') as f:
                    r = json.load(f)
            except (OSError, ValueError):
                r = {'ok': False, 'lines': [f'Blender stopped without a result (exit code {p.returncode}). '
                                            f'Its log: {os.path.join(jd, "blender_log.txt")}']}
        except subprocess.TimeoutExpired:
            r = {'ok': False, 'lines': [f'Blender took over {self.timeout // 60} minutes and was stopped.']}
        except OSError as exc:
            r = {'ok': False, 'lines': [f'Blender could not start: {exc}']}
        if r.get('ok'):
            r = file_result(r, jd)
        if r.get('ok') and r.get('library') and os.path.isdir(r['library']):
            try:
                ulib.set_library(self.out, r['library'], by='the unit editor (Blender job)')
            except (OSError, ValueError):
                pass
        with self.lock:
            cur.update(state='done' if r.get('ok') else 'error', lines=r.get('lines') or [], level=r.get('level', ''),
                       where=r.get('where', ''), blend=r.get('blend', ''), ended=time.time())

    def status(self):
        c = self.cur
        if not c:
            return {'state': 'none'}
        d = {k: v for k, v in c.items()}
        d['seconds'] = int((c.get('ended') or time.time()) - c['started'])
        return d


def pick(kind, title=''):
    """A Windows file or folder dialog on this PC (the page can't see full paths). '' when cancelled."""
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    try:
        if kind == 'folder':
            p = filedialog.askdirectory(parent=root, title=title or 'Choose a folder', mustexist=True)
        else:
            p = filedialog.askopenfilename(parent=root, title=title or 'Choose a file',
                                           filetypes=[('Models', '*.fbx *.glb *.gltf *.blend'), ('All files', '*.*')])
    finally:
        root.destroy()
    return os.path.normpath(p) if p else ''
