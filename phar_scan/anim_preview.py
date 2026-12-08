"""Clip previews in the unit editor (roadmap A4): a short looping grey picture of the unit playing one action.

Written 8 Dec 2026 by a separate AI (Claude), not by this toolkit's author. Design: docs/designs/preview.md.

gather() runs inside the editor's check (Data.run), at the unit, after its own animation table is built: it keeps the
unit's models (unit_card_render.plan, as for the card) and the rows of its table, own or the copied unit's, with
the files as the build made them (your clips after speed matching, their retimed timing files). make_job() picks one
action's clip from those rows, with its blows from the timing file, and names the job by a hash of everything that
goes in (and of the renderer), so a preview is made once and again only when something changes.
Previews.request() renders in the background, one Blender at a time, with card_render_blender.py's "clip" job kind:
the page asks for status until it is ready, then shows out/previews/<id>/preview.png (an animated PNG).
"""
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading

import anim_meta
import unit_anim
import unit_card_render as ucr
import unit_creator as uc

VERSION = 2                    # raise when the preview's look changes
FPS, SIZE = 10, (240, 320)
HERE = os.path.dirname(os.path.abspath(__file__))
WRITER = os.path.join(HERE, 'anim_png.py')


def gather(files, gdb, u, rows, art_files, tables):
    """What the unit's previews need, taken during the check: {'job', 'blobs', 'rows', 'files', 'own', 'notes'}.
    tables: a function giving the game's animation tables (read only when needed)."""
    job, blobs, _cid, notes = ucr.plan(files, gdb, u, rows, art_files)
    pose = job.pop('pose', None)
    blobs = {k: v for k, v in blobs.items() if k != pose}   # the card's stand pose: not needed here
    key = (u.get('key') or '').lower()
    if unit_anim.changes(u) and key in unit_anim.GENERATED:
        frg_rows = unit_anim.read_frg(unit_anim.GENERATED[key])['rows']
    else:
        land = next((r for r in rows.get('land_units', []) if r.get('key') == u.get('key')), {})
        table = (land.get('man_animation') or '').lower()
        if not table:
            raise uc.Problem(f'{key}: no animation table to preview')
        frg_rows = tables().frg(table)['rows']
    own = {p for p in art_files if p.endswith('.anim')}
    return {'job': job, 'blobs': blobs, 'rows': [dict(r) for r in frg_rows], 'files': files, 'own': own, 'notes': notes}


def blows(files, row):
    """The blows (seconds) in a table row's timing files, as the game reads them."""
    for field in ('meta', 'snd'):
        p = row.get(field)
        if p and files.exists(p):
            try:
                hits = anim_meta.impacts(anim_meta.read(files.read(p)))
            except (ValueError, KeyError, IndexError):
                continue
            if hits:
                return [round(t, 3) for t, _e in hits]
    return []


def make_job(g, slot, pick=0):
    """(job, blobs, preview id, info) for clip number `pick` of an action (slot)."""
    rows = [r for r in g['rows'] if r['slot'] == int(slot)]
    if not rows:
        raise uc.Problem(f'animations: the unit has no clip in slot {slot}')
    r = rows[int(pick) % len(rows)]
    files = g['files']
    if not files.exists(r['anim']):
        raise uc.Problem(f"animations: {r['anim']} is not in the game's packs or your clips")
    data = files.read(r['anim'])
    hits = blows(files, r)
    seconds = unit_anim.anim_head(data)[2]
    job = dict(g['job'], kind='clip', clip='clip.anim', impacts=hits, fps=FPS, size=list(SIZE))
    blobs = dict(g['blobs'], **{'clip.anim': data})
    h = hashlib.sha1(json.dumps(job, sort_keys=True).encode() + str(VERSION).encode())
    for p in (ucr.SCRIPT, WRITER):
        if os.path.isfile(p):
            h.update(open(p, 'rb').read())
    for n in sorted(blobs):
        h.update(n.encode()); h.update(blobs[n])
    info = {'clip': unit_anim.clip_name(r['anim']), 'own': r['anim'] in g['own'], 'count': len(rows),
            'pick': int(pick) % len(rows), 'seconds': round(seconds, 3), 'impacts': hits, 'slot': int(slot)}
    return job, blobs, h.hexdigest()[:16], info


class Previews:
    """Previews made in the background, one Blender at a time, kept in out/previews/<id>/."""

    def __init__(self, out_dir, previews_dir, jobs_dir):
        self.out_dir, self.dir, self.jobs = out_dir, previews_dir, jobs_dir
        self.state, self.lock, self.q, self.worker = {}, threading.Lock(), queue.Queue(), None

    def _done(self, pid):
        return os.path.isfile(os.path.join(self.dir, pid, 'preview.png'))

    def _info(self, pid):
        try:
            with open(os.path.join(self.dir, pid, 'preview.json'), encoding='utf-8') as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def request(self, job, blobs, pid, info):
        """{'id', 'state' (ready, working, error), 'info', 'error'}; starts the render if needed."""
        with self.lock:
            if self._done(pid):
                return {'id': pid, 'state': 'ready', 'info': dict(info, **self._info(pid))}
            st = self.state.get(pid)
            if st and st['state'] == 'working':
                return dict(st, id=pid)
            try:
                exe = ucr.find_blender(self.out_dir)
            except uc.Problem as exc:
                return {'id': pid, 'state': 'error', 'info': info, 'error': str(exc).replace('unit card: ', 'preview: ')}
            self.state[pid] = {'state': 'working', 'info': info}
            self.q.put((pid, job, blobs, exe))
            if self.worker is None or not self.worker.is_alive():
                self.worker = threading.Thread(target=self._work, daemon=True)
                self.worker.start()
            return {'id': pid, 'state': 'working', 'info': info}

    def status(self, pid):
        with self.lock:
            if self._done(pid):
                st = self.state.get(pid) or {}
                return {'id': pid, 'state': 'ready', 'info': dict(st.get('info') or {}, **self._info(pid))}
            st = self.state.get(pid)
            return dict(st, id=pid) if st else {'id': pid, 'state': 'unknown'}

    def image(self, pid):
        if not all(c in '0123456789abcdef' for c in pid) or not self._done(pid):
            raise uc.Problem('no such preview')
        with open(os.path.join(self.dir, pid, 'preview.png'), 'rb') as fh:
            return fh.read()

    def _work(self):
        while True:
            try:
                pid, job, blobs, exe = self.q.get(timeout=5)
            except queue.Empty:
                return
            try:
                render(job, blobs, pid, exe, self.dir, self.jobs)
                with self.lock:
                    self.state[pid]['state'] = 'ready'
            except Exception as exc:   # shown on the page; the editor carries on
                with self.lock:
                    self.state[pid].update(state='error', error=f'preview: {exc}')


def render(job, blobs, pid, exe, previews_dir, jobs_dir, timeout=600):
    """Run Blender on one preview job; the result goes to previews_dir/pid/. Raises with Blender's last line."""
    jd = os.path.join(jobs_dir, 'preview_' + pid)
    shutil.rmtree(jd, ignore_errors=True)
    os.makedirs(jd)
    for n, b in blobs.items():
        with open(os.path.join(jd, n), 'wb') as f:
            f.write(b)
    with open(os.path.join(jd, 'job.json'), 'w', encoding='utf-8') as f:
        json.dump(job, f, indent=1)
    final = os.path.join(previews_dir, pid)
    tmp = final + '_tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    flags = 0x08000000 if sys.platform == 'win32' else 0   # no console window
    try:
        p = subprocess.run([exe, '-b', '--factory-startup', '--python', ucr.SCRIPT, '--', jd, tmp],
                           capture_output=True, timeout=timeout, creationflags=flags)
    except subprocess.TimeoutExpired:
        raise uc.Problem(f'Blender took over {timeout // 60} minutes and was stopped')
    err = os.path.join(tmp, 'error.txt')
    if p.returncode != 0 or not os.path.isfile(os.path.join(tmp, 'preview.png')):
        why = open(err, encoding='utf-8').read().strip().splitlines()[-1:] if os.path.isfile(err) else \
            (p.stderr or p.stdout or b'').decode('utf-8', 'replace').strip().splitlines()[-1:]
        raise uc.Problem(f"Blender could not render it: {(why or ['no output'])[0]}")
    shutil.rmtree(final, ignore_errors=True)
    os.makedirs(previews_dir, exist_ok=True)
    os.replace(tmp, final)
    shutil.rmtree(jd, ignore_errors=True)
    return final
