"""Checks before building (roadmap A7): problems a layperson would otherwise only see in battle, as plain warnings
with what to do. They never block a build.

Written 8 Dec 2026 by a separate AI (Claude), not by this toolkit's author. Run by the editor's check (editor.py
Data.run) for every new unit that plays your own clips or has your own art:
  - feet sliding: a walk, run or charge made in place (the game moves the soldier, the feet stay put), one played much
    faster or slower than made to match CA's pace, and feet that slip while planted, against CA's clip in that action;
  - through the shield or kilt: the numbers the Unit Bridge add-on writes into clips.json at export ("checks");
  - blows: an attack without one, or a guessed one far from CA's blow in that action;
  - deaths: one that doesn't fall clearly one way, or doesn't end low;
  - the look and the detail levels: what the add-on's "Looks Like CA?" report and detail-level check found, from
    unit_checks.json in the art folder (written there since the add-on that has A7).
Clips are measured as the build puts them in the unit's table (after speed matching), read from the files the
build made (art_files), so what is checked is what the game plays.
"""
import hashlib
import json
import os
import re

import numpy as np

import anim_meta
import tw_anim
import unit_anim
import unit_missile   # D6 round 3 (separate AI, missile2)
import unit_rider     # D10 P2b (separate AI, builder "cavalry"): seated rider clips

# thresholds (see docs/designs/preview.md; measured on our Mixamo clips and CA's sword-and-shield clips)
IN_PLACE_MPS = 0.2         # a walk or run slower than this was made in place
PACE_RATIO = (0.67, 1.5)   # speed matching beyond this makes a walk look hurried or slow-motion
SLIP_CM = 8.0              # a planted foot slipping more than this per step...
SLIP_VS_CA = 2.0           # ...and more than twice CA's slips
SHIELD_SHARE, SHIELD_CM, SHIELD_DEEP_CM = 0.2, 10.0, 20.0
KILT_FRAMES, KILT_CM = 3, 3.0
BLOW_FAR_S, BLOW_FAR_RATIO = 0.5, 2.0
FALL_DROP_M = 0.35         # a death's hips end at least this much lower than they start
BRIGHT_WORDS = ('brighter', 'glossier', 'shine like varnish')
_CACHE = {}


# ---------------------------------------------------------------- clip measurements

def _q_mul(a, b):
    ax, ay, az, aw = np.moveaxis(a, -1, 0)
    bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def _q_rot(q, v):
    u, w = q[..., :3], q[..., 3:]
    t = 2 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def world_positions(data, names):
    """{bone: (F, 3) world positions in game axes (y up, +z forward)} for the bones asked, root motion included, and
    the clip's fps."""
    a = tw_anim.read(data)
    bones = a['bones']
    fr = list(tw_anim.frames(a))
    T = np.array([[f[i][0] for i in range(len(bones))] for f in fr], float)
    Q = np.array([[f[i][1] for i in range(len(bones))] for f in fr], float)
    Q /= np.maximum(np.linalg.norm(Q, axis=-1, keepdims=True), 1e-12)
    idx = {n: i for i, (n, _p) in enumerate(bones)}
    need = set()
    for n in names:
        i = idx.get(n)
        while i is not None and i >= 0 and i not in need:
            need.add(i)
            i = bones[i][1]
    RW, PW = {}, {}
    for i in sorted(need):
        p = bones[i][1]
        if p < 0:
            RW[i], PW[i] = Q[:, i], T[:, i]
        else:
            RW[i], PW[i] = _q_mul(RW[p], Q[:, i]), PW[p] + _q_rot(RW[p], T[:, i])
    return {n: PW[idx[n]] for n in names if n in idx}, a['fps']


def _key(data, what):
    return hashlib.sha1(data).hexdigest() + what


def foot_slip(data):
    """(cm a planted foot slips per step, steps) of a walk or run, worst foot; None if it can't be measured.
    A foot is planted while its toe is within 2.5 cm of its lowest point in the clip; its slip over a step is its
    median speed along the ground while planted (so lifting off and setting down don't count) times how long."""
    k = _key(data, 'slip')
    if k in _CACHE:
        return _CACHE[k]
    out = None
    try:
        pos, fps = world_positions(data, ['toe_left_0', 'toe_right_0'])
        for n in ('toe_left_0', 'toe_right_0'):
            p = pos.get(n)
            if p is None or len(p) < 4:
                continue
            speed = np.r_[np.hypot(np.diff(p[:, 0]), np.diff(p[:, 2])) * fps, 0.0]   # from each frame to the next
            down = p[:, 1] <= p[:, 1].min() + 0.025
            phases, cur = [], []
            for f in range(len(p) - 1):
                if down[f] and down[f + 1]:
                    cur.append(speed[f])
                elif cur:
                    phases.append(cur)
                    cur = []
            if cur:
                phases.append(cur)
            slips = [100.0 * float(np.median(ph)) * len(ph) / fps for ph in phases if len(ph) >= 2]
            if slips and (out is None or max(slips) > out[0]):
                out = (max(slips), len(slips))
    except (ValueError, IndexError, KeyError):
        out = None
    _CACHE[k] = out
    return out


def hips_drop(data):
    """Metres the hips end lower than they start (a death that falls: half a metre or more)."""
    k = _key(data, 'drop')
    if k not in _CACHE:
        try:
            pos, _fps = world_positions(data, ['root'])
            p = pos.get('root')
            _CACHE[k] = None if p is None or len(p) < 2 else float(p[0, 1] - p[-1, 1])
        except (ValueError, IndexError, KeyError):
            _CACHE[k] = None
    return _CACHE[k]


def travel_speed(data):
    m, s = unit_anim._travel(data)
    return m / s if s else 0.0


# ---------------------------------------------------------------- the checks

def _blows(files, row):
    """CA's blow times (seconds) in a table row's timing files."""
    for field in ('meta', 'snd'):
        p = row.get(field)
        if p and files.exists(p):
            try:
                hits = anim_meta.impacts(anim_meta.read(files.read(p)))
            except (ValueError, KeyError, IndexError):
                continue
            if hits:
                return [t for t, _e in hits]
    return []


def seated_scale(info, row, data):
    """Round 6 (separate AI, builder "polish"): how much longer (> 1) or shorter the clip plays as built than as made,
    when the build seated it on CA's rider clip (unit_rider.seat stretches it to CA's length); 1.0 otherwise. Blow
    times in clips.json are the clip's as made, so they are scaled by this before comparing with CA's. Chariot crew
    clips are only turned (unit_anim.turned keeps their length), so they need no scaling."""
    if not row or not data or row.get('anim') not in unit_rider.SEATED:
        return 1.0
    try:
        made = float(info.get('seconds') or 0.0)
        built = float(unit_anim.anim_head(data)[2])
    except (ValueError, TypeError, IndexError):
        return 1.0
    return built / made if made > 1e-6 and built > 1e-6 else 1.0


def _base_table(gdb, u):
    mu = next((r for r in gdb.table('main_units')['rows'] if r.get('unit') == u.get('clone_from')), None)
    if not mu:
        return None
    lu = next((r for r in gdb.table('land_units')['rows'] if r.get('key') == mu.get('land_unit')), {})
    return (lu.get('man_animation') or '').lower() or None


def anim_warnings(gdb, files, tables, u, art_files):
    """Warnings for the unit's own clips as built (run after unit_anim.build)."""
    spec = u.get('anim') or {}
    slots = {int(k): v for k, v in (spec.get('slots') or {}).items() if v.get('own')}
    key = (u.get('key') or '').lower()
    if not slots or key not in unit_anim.GENERATED:
        return []
    base = _base_table(gdb, u)
    try:
        infos = {c['file']: c for c in unit_anim.own_clips(spec.get('clips') or '')['clips']}
        ca_rows = tables.frg(base)['rows'] if base else []
    except Exception:
        return []
    built = unit_anim.read_frg(unit_anim.GENERATED[key])['rows']
    labels = {a['slot']: a['label'] for a in tables.actions(base)} if base else {}
    name = u.get('name') or u.get('key')
    warned, out = set(), []

    def warn(clip, kind, text):
        if (clip, kind) not in warned:
            warned.add((clip, kind))
            out.append(f'{name}: {text}')

    for slot, c in sorted(slots.items()):
        ca = next((r for r in ca_rows if r['slot'] == slot), None)
        label = labels.get(slot, f'slot {slot}')
        mine = [r for r in built if r['slot'] == slot and r['anim'] in art_files]
        for own in [c['own']] if isinstance(c['own'], str) else c['own']:
            info = infos.get(own) or {}
            clip = own[:-5] if own.endswith('.anim') else own
            role = info.get('role') or ''
            stem = re.sub(r'[^a-z0-9_.]', '_', own.lower())
            stem = stem[:-5] if stem.endswith('.anim') else stem
            row = next((r for r in mine if os.path.basename(r['anim']) in (f'{stem}.anim', f'{stem}_slot{slot}.anim')), None)
            data = art_files.get(row['anim']) if row else None
            # feet sliding
            if role in ('walk', 'run', 'charge') and data and row['anim'] not in unit_rider.SEATED:   # cavalry (separate AI): seated clips ride
                made = info.get('speed') or 0.0
                ca_v = travel_speed(files.read(ca['anim'])) if ca and files.exists(ca['anim']) else 0.0
                if made < IN_PLACE_MPS:
                    warn(clip, 'inplace', f"{clip} ({role}) was made in place: in battle the soldier moves on while the "
                         "feet step on the spot, so they slide all the way. Export it again from Blender with In Place "
                         "off (Batch Retarget or Export Pharaoh Animation)")
                elif ca_v > 0.2:
                    r = ca_v / made
                    if not PACE_RATIO[0] <= r <= PACE_RATIO[1]:
                        warn(clip, 'pace', f"{clip} travels {made:.2f} m/s as made and is played {r:.1f} times "
                             f"{'faster' if r > 1 else 'slower'} to keep CA's pace in the '{label}' action ({ca_v:.2f} m/s), so it "
                             f"will look {'hurried' if r > 1 else 'like slow motion'}. A {role} closer to "
                             f"{ca_v:.1f} m/s fits better")
                    slip = foot_slip(data)
                    ca_slip = foot_slip(files.read(ca['anim'])) if ca and files.exists(ca['anim']) else None
                    if slip and slip[0] > SLIP_CM and (ca_slip is None or slip[0] > SLIP_VS_CA * max(ca_slip[0], 1.0)):
                        warn(clip, 'slip', f"in {clip} a planted foot slides up to {slip[0]:.0f} cm per step"
                             + (f" (CA's in the '{label}' action {ca_slip[0]:.0f} cm)" if ca_slip else '') + ". Watch its preview "
                             "against the stripes; a clip made with root motion (not In Place) slides less")
            # through the shield or the kilt
            chk = info.get('checks') or {}
            sh, frames = chk.get('shield'), max(1, int(info.get('frames') or 1))
            if sh and sh.get('frames'):
                share = sh.get('through', 0) / frames
                if (share >= SHIELD_SHARE and sh['worst_cm'] >= SHIELD_CM) or (sh['worst_cm'] >= SHIELD_DEEP_CM and sh['frames'] >= 2):
                    what = ', '.join(sh.get('parts', [])[:2]) or 'something'
                    warn(clip, 'shield', f"in {clip} the {what} go{'es' if len(sh.get('parts', [])) == 1 else ''} "
                         f"through the shield in {sh['frames']} of {frames} frames (up to {sh['worst_cm']:.0f} cm). "
                         "Look at its preview; if it shows, use another clip here, or turn the shield arm out in "
                         "Blender before exporting")
            k = chk.get('kilt')
            if k and k.get('frames', 0) >= KILT_FRAMES and k.get('worst_cm', 0) >= KILT_CM:
                warn(clip, 'kilt', f"in {clip} the {', '.join(k.get('parts', [])[:2])} go through the kilt in "
                     f"{k['frames']} frames (up to {k['worst_cm']:.0f} cm). Export it again with the add-on that turns "
                     "the kilt out of the legs (0.7 or later), or key the kilt bones by hand in Blender")
            # D6 round 3 (separate AI, missile2): a fire or aim clip that doesn't loop, or shoots sideways
            if role in ('fire', 'aim', 'moving fire'):   # moving fire: D6 round 5 (separate AI, missile3)
                for kind, text in unit_missile.check_warnings(info, clip, label):
                    warn(clip, kind, text)
            # blows
            ca_hits = _blows(files, ca) if ca else []
            if ca_hits and role in ('attack', 'jump attack'):
                if info.get('impact') is None:
                    warn(clip, 'noblow', f"{clip} has no blow, so in the '{label}' action damage is dealt where CA's blow was, "
                         f"stretched to your clip. Mark the moment the weapon lands in Blender (Mark Impact Here) and "
                         "export it again")
                elif info.get('impact_how') == 'guessed':
                    ours, theirs = float(info['impact']), ca_hits[0]
                    ours *= seated_scale(info, row, data)   # round 6 (separate AI "polish"): a seated rider clip is stretched
                    if abs(ours - theirs) > BLOW_FAR_S and not (1 / BLOW_FAR_RATIO <= ours / max(theirs, 1e-3) <= BLOW_FAR_RATIO) \
                            or abs(ours - theirs) > 2 * BLOW_FAR_S:
                        warn(clip, 'farblow', f"the blow of {clip} was guessed at {ours:.2f} s; CA's in the '{label}' action lands "
                             f"at {theirs:.2f} s. Check the red frame in its preview; if the weapon isn't landing "
                             "there, mark the moment in Blender (Mark Impact Here) and export it again")
            # deaths
            if role == 'death':
                if info.get('fall') not in ('back', 'forward', 'left', 'right'):
                    warn(clip, 'fall', f"{clip} doesn't fall clearly one way, so the game may play it for a blow "
                         "from any side. A death that falls plainly backward, forward or sideways fits better")
                drop = hips_drop(data) if data else None
                if drop is not None and drop < FALL_DROP_M:
                    warn(clip, 'low', f"{clip} ends with the hips only {max(drop, 0) * 100:.0f} cm lower than they "
                         "start: the soldier doesn't end on the ground, and the body would stand or float. Use a death "
                         "that ends lying down")
    return out


def art_report(folder):
    """The add-on's unit_checks.json in an art folder, or None."""
    p = os.path.join((folder or '').strip().strip('"'), 'unit_checks.json')
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def art_warnings(u):
    """Warnings from the add-on's look report and detail-level check for the unit's art folder."""
    art = u.get('art') or {}
    rep = art_report(art.get('folder'))
    if not rep:
        return []
    name = u.get('name') or u.get('key')
    out = []
    look = rep.get('look') or {}
    bright, other = [], 0
    for r in look.get('flagged', []):
        for f in r.get('flags', []):
            if any(w in f for w in BRIGHT_WORDS):
                bright.append(f"{r.get('object')}: {f}")
            else:
                other += 1
    for b in bright[:3]:
        out.append(f"{name}: too bright for the game ({b}). Darken it in Blender and export again; run Looks Like CA? "
                   "to check")
    if len(bright) > 3:
        out.append(f"{name}: {len(bright) - 3} more parts too bright or shiny (Blender's Looks Like CA? report)")
    if other:
        out.append(f"{name}: {other} other look note{'s' if other > 1 else ''} in Blender's Looks Like CA? report "
                   "(the TW Look Report text)")
    det = rep.get('detail') or {}
    if det.get('status') == 'WARN':
        out.append(f"{name}: {det.get('line') or 'the detail-level check warned'}. Its picture (_detail_check.png in "
                   "the art folder) shows where; Reduce to Budget or Smooth Flat Parts in Blender, then export again")
    return out


def check(gdb, files, tables, u, art_files):
    """Every warning for one new unit (never raises: a check that can't run says nothing)."""
    out = []
    try:
        if tables is not None:
            out += anim_warnings(gdb, files, tables, u, art_files)
    except Exception as exc:   # a check must never break the editor's check
        out.append(f"{u.get('name') or u.get('key')}: the animation checks could not run ({type(exc).__name__}: {exc})")
    try:
        out += art_warnings(u)
    except Exception:
        pass
    return out
