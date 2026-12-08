"""Missile units in a unit's own animation table (roadmap D6, parts P0 and P1): the shooting actions, and your fire
clip's timing fitted around its release.

Written 8 Dec 2026 by a separate AI (Claude, builder "missile"), not by this toolkit's author. Design:
docs/designs/d6-missile-units.md (approved by the user 8 Dec 2026) and docs/designs/missile.md.

What was measured (CA's tables and clips, see the design):
  * CA's missile tables have aim (slot 1880; 1879 / 1881 low and high on one giant), aim to stand (1883), stand to aim
    (1886), fire (1889; 1888 / 1890) and fire while moving (1898), plus the transitions in and out of the shooting
    stance (1801-1804, 1807, 1808). Their CA names read as 'stand to aim', 'aim fire stand' or 'stand to combat idle',
    so they used to be listed under Standing and Idles.
  * A fire clip's timing file has FIRE_POS: when the projectile leaves (its time) and where from (its position, in the
    clip's space like IMPACT_POS). The arrow or javelin in the hand is hidden (WEAPON_ON) or undocked (DOCK_EQPT_*)
    within 0.02 s of it in every CA clip, so retiming the file around the release moves all of that together.
  * FIRE_POS against the hands at release: bows 17-19 cm above the bow (left) hand; javelins and sticks ahead of the
    throwing (right) hand; slings at the pouch, 71-85 cm beyond the hand, at the same point in both CA sling clips. So
    bows and javelins keep CA's offset from the launch hand at your hand (predicting one CA bow clip from the other: 11 cm
    off, against 29 cm with the root rule), slings keep CA's point moved with the root (exact on CA's two sling clips).
"""
import json
import math
import os
import struct

import anim_meta

SHOOT = 'shoot'                       # the Shooting category of section 10
SHOOT_LABELS = {1879: 'aim low (loops)', 1880: 'aim (loops)', 1881: 'aim high (loops)',
                1882: 'aim low to stand', 1883: 'aim to stand', 1884: 'aim high to stand',
                1885: 'stand to aim low', 1886: 'stand to aim', 1887: 'stand to aim high',
                1888: 'fire low', 1889: 'fire', 1890: 'fire high', 1898: 'fire while moving'}
SHOOT_TRANSITIONS = (1801, 1802, 1803, 1804, 1807, 1808)   # into and out of the shooting stance
FIRE_SLOTS = (1888, 1889, 1890)       # Use my clips: a 'fire' clip goes here (moving fire 1898 is part P3)
AIM_SLOTS = (1879, 1880, 1881)        # ... an 'aim' clip here
LAUNCH_HAND = {'bow': 'hand_left', 'javelin': 'hand_right'}   # a sling: CA's point moved with the root
_BIND = None


def shooting(slot, clip, cat, label):
    """(category, label) of an action: the shooting ones get SHOOT and a plain label, the others stay as they are."""
    if slot in SHOOT_LABELS:
        return SHOOT, SHOOT_LABELS[slot]
    if slot in SHOOT_TRANSITIONS:
        words = clip.lower().split('_')
        k = next((i for i, w in enumerate(words[:5]) if w in ('shoot', 'stand', 'combat', 'aim', 'sling')), 2)
        return SHOOT, ' '.join(w for w in words[k:] if not w.isdigit()) or label
    return cat, label


def kind_of(name):
    """bow, sling or javelin (any throw) from a clip's name."""
    n = name.lower()
    if 'sling' in n or 'swsl' in n:
        return 'sling'
    if 'bow' in n or 'arrow' in n:
        return 'bow'
    return 'javelin'


# ---------------------------------------------------------------- the hands, from a clip (forward kinematics)

def _bind():
    global _BIND
    if _BIND is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'humanoid01_bind.json'), encoding='utf-8') as fh:
            _BIND = json.load(fh)['bind']
    return _BIND


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def _qrot(q, v):
    x, y, z, w = q
    tx, ty, tz = 2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])
    return (v[0] + w * tx + y * tz - z * ty, v[1] + w * ty + z * tx - x * tz, v[2] + w * tz + x * ty - y * tx)


def _qinv(q):
    return (-q[0], -q[1], -q[2], q[3])


def _unit(q):
    n = math.sqrt(sum(c * c for c in q)) or 1.0
    return tuple(c / n for c in q)


class Clip:
    """A clip's frames with bones its file leaves out at humanoid01's bind pose: where a bone is at a time."""

    def __init__(self, data):
        import tw_anim
        self.a = tw_anim.read(data)
        bind = _bind()
        b = [(tuple(bind[n][0]), tuple(bind[n][1])) if n in bind else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
             for n, _p in self.a['bones']]
        self.frames = list(tw_anim.frames(self.a, b))
        self.names = [n for n, _p in self.a['bones']]
        self.fps = self.a['fps']

    def _world(self, k, upto):
        """World (translation, rotation) of bone `upto` and its parents in frame k."""
        chain, i = [], upto
        while i >= 0:
            chain.append(i)
            i = self.a['bones'][i][1]
        t, q = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)
        for i in reversed(chain):
            lt, lq = self.frames[k][i]
            r = _qrot(q, lt)
            t, q = (t[0] + r[0], t[1] + r[1], t[2] + r[2]), _unit(_qmul(q, _unit(lq)))
        return t, q

    def at(self, bone, secs):
        """(position, rotation) of a bone in the clip's space at a time (positions interpolated between frames)."""
        i = self.names.index(bone)
        x = max(0.0, min(secs * self.fps, len(self.frames) - 1))
        k = int(math.floor(x))
        u, k1 = x - k, min(len(self.frames) - 1, k + 1)
        (p0, q0), (p1, _) = self._world(k, i), self._world(k1, i)
        return tuple(p0[j] + (p1[j] - p0[j]) * u for j in range(3)), q0


def launch_point(ca_pos, ca_clip, ca_t, our_clip, our_t, kind):
    """Where your clip's projectile leaves: (position, rule). Bows and javelins: CA's offset from its launch hand
    (turned with the root) at your launch hand; slings, or a clip without the hand: CA's point moved with the root."""
    hand = LAUNCH_HAND.get(kind)
    ca_root, ours_root = ca_clip.at('animroot', ca_t), our_clip.at('animroot', our_t)
    if hand and hand in ca_clip.names and hand in our_clip.names:
        ca_h, ours_h = ca_clip.at(hand, ca_t)[0], our_clip.at(hand, our_t)[0]
        off = _qrot(_qinv(ca_root[1]), tuple(ca_pos[j] - ca_h[j] for j in range(3)))
        turned = _qrot(ours_root[1], off)
        return tuple(ours_h[j] + turned[j] for j in range(3)), hand
    rel = _qrot(_qinv(ca_root[1]), tuple(ca_pos[j] - ca_root[0][j] for j in range(3)))
    turned = _qrot(ours_root[1], rel)
    return tuple(ours_root[0][j] + turned[j] for j in range(3)), 'root'


# ---------------------------------------------------------------- the timing files of a fire clip

def fire_timing(parsed, ca_anim, data, ca_len, our_len, info, notes, stem, ca_name):
    """Retime the replaced CA fire clip's timing files (parsed: {field: (path, timing file)}, one with a FIRE_POS) on
    your clip's release (clips.json 'release', from Mark Release Here or the add-on's guess) and put each FIRE_POS at
    your launch hand. Without a release the files stretch evenly, with a note. Returns a report dict."""
    hold = next(fld for fld, (_p, m) in parsed.items() if anim_meta.fires(m))
    m = parsed[hold][1]
    other = next((mm for fld, (_p, mm) in parsed.items() if fld != hold), None)
    shots = anim_meta.fires(m)
    ca_t = shots[0][0]
    ours = info.get('release')
    marked = ours is not None and 0 < ours < our_len and 0 < ca_t < ca_len
    f = anim_meta.retime_release(m, ca_len, our_len, ca_t if marked else 0, ours if marked else 0, snd=other)
    kind = kind_of(ca_name)
    if not marked:
        notes.append(f"Animations: {stem} has no release moment (mark one in Blender with Mark Release Here, or name the "
                     f"clip fire / shoot / throw so the add-on guesses it); the shot of {ca_name} was stretched to "
                     f"{f(ca_t):.2f} s")
    try:
        ca_clip, our_clip = Clip(ca_anim), Clip(data)
    except Exception:   # an unreadable clip keeps CA's point; the timing is still fitted
        ca_clip = our_clip = None
    rule = ''
    for t, e in shots:
        if ca_clip is None:
            break
        pos, rule = launch_point(anim_meta.vector(e), ca_clip, t, our_clip, f(t), kind if marked else 'sling')
        anim_meta.set_vector(e, pos)
    mine = info.get('missile')
    if mine and mine != kind:
        notes.append(f"Animations: {stem} is a {mine} clip, but {ca_name} shoots a {kind}; it leaves from where a {kind} "
                     f"would")
    elif marked:
        notes.append(f"Animations: {stem} shoots at {ours:.2f} s ({info.get('release_how') or 'given'}; {ca_name} at "
                     f"{ca_t:.2f} s), from " + ({'hand_left': 'the bow hand', 'hand_right': 'the throwing hand'}.get(
                         rule, "CA's sling point moved with the root")))
    return {'ca_release': ca_t, 'release': f(ca_t), 'kind': kind, 'rule': rule, 'marked': marked, 'map': f,
            'clips': (ca_clip, our_clip)}   # clips: round 5 (missile3), for the sling cords following your hand


# ---------------------------------------------------------------- Use my clips

def autofill(acts, by_role, slots, lines):
    """Your 'fire' clips into the fire actions, 'aim' clips into the aim loop; round 5 (separate AI, missile3): 'moving
    fire' clips into fire while moving, 'aim start' / 'aim end' clips into the moves into and out of the shooting
    stance (ROUND5_FILL)."""
    for role, want, title in (('fire', FIRE_SLOTS, 'Shooting (fire)'), ('aim', AIM_SLOTS, 'Shooting (aim)'),
                              *ROUND5_FILL):
        mine = by_role.get(role, [])
        hit = [a for a in acts if a['slot'] in want]
        if not mine or not hit:
            continue
        for a in hit:
            slots[str(a['slot'])] = {'own': [c['file'] for c in mine], 'mode': 'replace'}
        lines.append(f"{title}: your {', '.join(c['name'] for c in mine)} instead of CA's clips in {len(hit)} "
                     f"action{'s' if len(hit) > 1 else ''}")
    if (any(by_role.get(r) for r in SHOT_FILL_ROLES)
            and not any(a['slot'] in FIRE_SLOTS + AIM_SLOTS for a in acts)):
        lines.append("Shooting: this unit has no aim or fire actions, so your fire and aim clips were left out; copy "
                     "one of CA's archers, slingers or javelin men to make a unit that shoots")


# ---------------------------------------------------------------- round 3 (separate AI, "missile2"): clip checks
# Added 8 Dec 2026 by a separate AI (Claude, builder "missile2"), not by this toolkit's author. Design:
# docs/designs/missile2.md. The Unit Bridge add-on measures a fire or aim clip at export (core/clip_checks.missile)
# and writes clips.json "checks": {"missile": {"loop": {gap_cm, hand, off}, "shot": {deg, off, kind}}} and, when it
# turned a bow clip to shoot forward, "turned_deg". These are the editor's warnings for them (unit_checks.anim_warnings).

HAND_WORDS = {'hand_left': 'left hand', 'hand_right': 'right hand'}


def check_warnings(info, clip, label):
    """[(kind, text)] for one of your fire or aim clips put in the action `label`."""
    m = (info.get('checks') or {}).get('missile') or {}
    loop, shot, out = m.get('loop') or {}, m.get('shot') or {}, []
    if loop.get('off'):
        out.append(('loop', f"{clip} doesn't end where it starts (the {HAND_WORDS.get(loop.get('hand'), 'hand')} is "
                    f"{loop['gap_cm']:.0f} cm off), so the soldier jumps each time the '{label}' action loops. Trim it in "
                    "Blender to start and end in the same pose (full draw for a bow) and export it again"))
    if shot.get('off') and not info.get('turned_deg'):
        side = 'right' if shot['deg'] > 0 else 'left'   # game axes: +x is the soldier's right (the bind pose's right hand)
        fix = ("turn on Face the Shot Forward in the add-on and export it again" if shot.get('kind', 'bow') == 'bow'
               else "turn the soldier in Blender so the throw goes forward, and export it again")
        out.append(('shot', f"in {clip} the shot goes {abs(shot['deg']):.0f} degrees to the {side} of forward, but the "
                    f"game launches it straight ahead from the '{label}' action: the soldier would shoot past the "
                    f"target. {fix[0].upper() + fix[1:]}"))
    return out


# ---------------------------------------------------------------- D6 part P2 (separate AI, "missile2"): prop clips
# Added 8 Dec 2026 by a separate AI (Claude, builder "missile2"), not by this toolkit's author. Design:
# docs/designs/d6-missile-units.md section 3 ("ANIMATED_PROP: time-warp the prop's own .anim with the same release
# map") and docs/designs/missile2.md. A CA bow or sling fire clip's timing file plays a second clip on the weapon's own
# model (ANIMATED_PROP: the bow string, the sling cords), timed to CA's body clip. Your fire clip gets a copy of that
# clip warped with the same map as the timing file (CA's release lands on yours), and ANIMATED_PROP points at it.
PROP_TAG = 'ANIMATED_PROP'
PROP_ANIM_FIELD = 3          # in anim_meta.FIELDS ('ANIMATED_PROP', 12) 'bbsssv3v4iiiff': bool, bool, model, ANIMATION


def _field_span(e, index):
    """(start, end) bytes of the index-th field of a tag's own fields (anim_meta.FIELDS layout)."""
    known = anim_meta.FIELDS.get((e['tag'], e['ver']))
    b, j, k, n = e['body'], anim_meta._shared_end(e['body']), 0, 0
    while k < len(known):
        c = known[k]
        start = j
        if c == 'v':
            j += 4 * int(known[k + 1]); k += 2
        else:
            if c == 's':
                _v, j = anim_meta._str(b, j)
            elif c == 'b':
                j += 1
            else:
                j += 4
            k += 1
        if n == index:
            return start, j
        n += 1
    raise ValueError('no such field')


def set_text(e, index, value):
    """Put a string field of a timing entry (e.g. ANIMATED_PROP's animation path)."""
    s, t = _field_span(e, index)
    raw = value.encode('latin-1')
    e['body'] = e['body'][:s] + struct.pack('<h', len(raw)) + raw + e['body'][t:]


def _inverse(f, t, hi):
    """CA's time that the map f (CA time -> yours, rising) takes to t."""
    lo_, hi_ = 0.0, hi
    for _ in range(40):
        mid = (lo_ + hi_) / 2
        if f(mid) < t:
            lo_ = mid
        else:
            hi_ = mid
    return (lo_ + hi_) / 2


def warp_clip(data, f, ca_len, our_len, shift=None):
    """A prop clip played on your clip's clock: at your time t it shows CA's frame at f's inverse of t. Same skeleton,
    bones and frame rate; every bone written in every frame. shift (round 5, missile3): a function (your time, CA's
    time) -> (x, y, z) added to the top-level bones' places (the sling cords following your hand)."""
    import tw_anim
    from unit_anim import _nlerp, _write_anim
    a = tw_anim.read(data)
    fr = list(tw_anim.frames(a))
    fps = a['fps'] or 20
    n_new = max(2, int(round(our_len * fps)) + 1)
    nb, last = len(a['bones']), len(fr) - 1
    out = []
    for k in range(n_new):
        ut = _inverse(f, k / fps, ca_len)          # CA's time (the body clip's clock)
        x = min(max(ut * fps, 0.0), last)
        i = min(int(x), max(last - 1, 0))
        u = x - i
        j = min(i + 1, last)
        out.append({b: (tuple(p + (q - p) * u for p, q in zip(fr[i][b][0], fr[j][b][0])),
                        _nlerp(fr[i][b][1], fr[j][b][1], u)) for b in range(nb)})
        if shift is not None:
            d = shift(k / fps, ut)
            for b, (_n, parent) in enumerate(a['bones']):
                if parent < 0:
                    t, q = out[-1][b]
                    out[-1][b] = ((t[0] + d[0], t[1] + d[1], t[2] + d[2]), q)
    return _write_anim(a['skeleton'], a['bones'], out, fps)


def prop_clips(parsed, files, f, ca_len, our_len, game_dir, stem, slot, notes, follow=None):
    """The ANIMATED_PROP clips of the replaced CA fire clip's timing files, warped to your clip with the map f (CA
    time -> yours, from fire_timing) and renamed into your unit's folder: {game path: bytes}. The timing entries are
    changed in place to point at them. A prop clip that isn't in the game's files keeps CA's (with a note).
    follow (round 5, missile3): fire_timing's report; a prop hung in the soldier's own space (BoneId -1 or 0: CA's
    sling cords) then also follows your right hand (see hand_shift)."""
    out, kept, followed = {}, [], []
    shift = hand_shift(*follow['clips']) if follow and all(follow.get('clips') or (None,)) else None
    for _field, (_path, m) in parsed.items():
        for e in m['entries']:
            if e['tag'] != PROP_TAG or (e['tag'], e['ver']) not in anim_meta.FIELDS:
                continue
            src = anim_meta.decode(e)[PROP_ANIM_FIELD]
            if not src:
                continue
            if not files.exists(src):
                kept.append(src.replace('\\', '/').split('/')[-1])
                continue
            follows = shift is not None and anim_meta.decode(e)[PROP_BONE_FIELD] in FOLLOW_BONES
            new = f'{game_dir}/{stem}_slot{slot}_prop{len(out) + 1}.anim'
            if new not in out:
                out[new] = warp_clip(files.read(src), f, ca_len, our_len, shift if follows else None)
                if follows:
                    followed.append(new)
            set_text(e, PROP_ANIM_FIELD, new)
    if out:
        notes.append(f"Animations: {stem}: the weapon's own clip (bow string or sling cords) fitted to your release too"
                     + (", and the sling cords moved to your hand" if followed else ''))
    if kept:
        notes.append(f"Animations: {stem}: the weapon's own clip {', '.join(sorted(set(kept)))} is not in the game's "
                     "files here, so it keeps CA's timing")
    return out


# ---------------------------------------------------------------- round 5 (separate AI, "missile3"): D6 part P3
# Added 8 Dec 2026 by a separate AI (Claude, builder "missile3"), not by this toolkit's author. Design:
# docs/designs/missile3.md. Fire while moving (1898) and the moves into and out of the shooting stance with your own
# clips (the Unit Bridge add-on's roles 'moving fire', 'aim start', 'aim end'), and the sling cords at your hand.
# Measured: CA's moving fire clips (bow 1.30 s, javelin 2.40 s, stick 1.50 s) keep the animroot at 0 m and both feet
# frozen (the bow's right foot raised 0.26 m the whole clip): the game lays their upper body over the walk. Slot names
# (AssetEditor's Troy list): 1801 STAND_TO_SHOOT_STAND, 1804 COMBAT_READY_TO_SHOOT_STAND, 1808
# COMBAT_READY_TO_SHOOT_READY (into the stance); 1802 SHOOT_STAND_TO_STAND, 1803 SHOOT_STAND_TO_COMBAT_READY, 1807
# SHOOT_READY_TO_COMBAT_READY (out of it).
MOVING_SLOTS = (1898,)
START_SLOTS = (1801, 1804, 1808)
END_SLOTS = (1802, 1803, 1807)
ROUND5_FILL = (('moving fire', MOVING_SLOTS, 'Shooting (fire while moving)'),
               ('aim start', START_SLOTS, 'Shooting (into the shooting stance)'),
               ('aim end', END_SLOTS, 'Shooting (out of the shooting stance)'))
SHOT_FILL_ROLES = ('fire', 'aim', 'moving fire', 'aim start', 'aim end')
# clips in which CA's copied timing shows, docks and hides the arrow or javelin (D1 leaves the projectile undocked)
PROJECTILE_ROLES = SHOT_FILL_ROLES
HOLD_M = 0.15                  # a clip whose root ends further than this from its start travels
PROP_BONE_FIELD = 7            # ANIMATED_PROP v12 'bbsssv3v4iiiff': ..., BoneId (then AttachMethod, OverrideProp)
FOLLOW_BONES = (-1, 0)         # hung in the soldier's own space (CA's slings); a bow's string hangs on the bow (4)
FOLLOW_HAND = 'hand_right'


def held_in_place(data, game_path, slot, name, log):
    """Your clip for fire while moving with its root held at its first frame, when it travels (CA's stay in place:
    the game moves the soldier and lays the clip's upper body over the walk). Returns (data, game path); a held clip
    is written as <clip>_slot<N>.anim, with a note."""
    import tw_anim
    from unit_anim import _write_anim
    a = tw_anim.read(data)
    bind = _bind()   # bones a clip's file leaves out are at the bind pose (as in Clip)
    fr = list(tw_anim.frames(a, [(tuple(bind[n][0]), tuple(bind[n][1])) if n in bind else
                                 ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)) for n, _p in a['bones']]))
    if len(fr) < 2 or a['bones'][0][0] != 'animroot':
        return data, game_path
    t0 = fr[0][0][0]
    moved = max(math.dist(t0, x[0][0]) for x in fr)
    if moved < HOLD_M:
        return data, game_path
    held = [{b: ((t0 if b == 0 else x[b][0]), x[b][1]) for b in range(len(a['bones']))} for x in fr]
    path = (game_path[:-5] if game_path.lower().endswith('.anim') else game_path) + f'_slot{slot}.anim'
    log.setdefault('notes', []).append(
        f"Animations: {name[:-5] if name.lower().endswith('.anim') else name} in slot {slot} (fire while moving) held in "
        f"place: its root travelled {moved:.1f} m, but the game moves the soldier itself and plays this clip's upper "
        "body over the walk, as with CA's own")
    return _write_anim(a['skeleton'], a['bones'], held, a['fps'] or 20), path


def _in_root(clip, bone, secs):
    """A bone's place against the clip's root (animroot) at a time."""
    p = clip.at(bone, secs)[0]
    r = clip.at('animroot', secs)
    return _qrot(_qinv(r[1]), tuple(p[j] - r[0][j] for j in range(3)))


def hand_shift(ca_clip, our_clip):
    """(your time, CA's time) -> how far your right hand is from where CA's was (both against the root): added to a
    sling prop's top-level bones, its cords keep CA's swing around the hand but hang from yours. Position only (a
    Mixamo grip can turn the hand differently from CA's). None without hands."""
    if ca_clip is None or our_clip is None or FOLLOW_HAND not in ca_clip.names or FOLLOW_HAND not in our_clip.names:
        return None

    def shift(t, u):
        a, b = _in_root(our_clip, FOLLOW_HAND, t), _in_root(ca_clip, FOLLOW_HAND, u)
        return tuple(a[j] - b[j] for j in range(3))
    return shift
