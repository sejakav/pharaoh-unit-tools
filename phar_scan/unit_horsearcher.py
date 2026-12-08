"""Horse archers and javelin riders: a rider's own fire clips in a mounted table (2311 forward, 2314 left, 2317 right,
2320 back), seated and turned at the waist to shoot where CA's rider does.

Written 8 Dec 2026 by a separate AI (Claude, builder "horsearcher"), not by this toolkit's author. Design:
docs/designs/horsearcher.md. Untested in game.

What was measured (CA's animation tables and timing files; ca_samples):
  * Every bow and javelin rider table (hu1_centa_/hu1_hippo_/hu1_amazon_hr1_warhorse_sword_and_bow..., ..._javelin,
    hu1_warcamel_spear_and_bow) shoots in four slots, 2311 / 2314 / 2317 / 2320, fwd / left / right / bwd by CA's clip
    names; 2304/2305 shoot ready, 2306/2307 out of / into it, 1999/2000 combat idle <-> shoot stand. The horse's table
    has no fire slots, so a fire clip is not paired with a horse clip.
  * CA's FIRE_POS for the bow riders is 2.06-2.43 m up (seated) at 56-63% of the clip, for the javelin riders 2.75-2.99 m
    up at 38-43%: a whole shot (nock, draw, loose) from the shoot-ready pose. The camel rider's shooting-stance clips
    sit (hips 2.13-2.16 m) with the animroot fixed at the origin.
So seat_fire() turns your forward shot at the waist by the difference between where CA's launch hand is at CA's release
and where yours is at your release (both seen from the hips), then seats it on CA's clip with unit_rider.seat: CA's
hips, legs and animroot, your upper body. A CA fire clip that stays in place lends its seat resampled to your clip's
length; one that travels gives its own length and path (as the cavalry seat). The timing (FIRE_POS on your release,
the arrow shown and docked on CA's windows moved with it, the bow string clip) is then fitted by unit_anim._timing as
for a foot archer (D6).
"""
import math

import anim_meta
import tw_anim
import unit_missile
import unit_rider

FIRE_SLOTS = {2311: 'forward', 2314: 'left', 2317: 'right', 2320: 'back'}
SIDE_SLOTS = (2311, 2314, 2317)        # a forward-made shot goes here
BACK_SLOT = 2320                       # only a clip made for it (named BACK_WORDS) goes here
BACK_WORDS = ('back', 'behind', 'bwd', 'parthian', 'rear')
LABELS = {2311: 'rider fire forward (the horse keeps moving)', 2314: 'rider fire left', 2317: 'rider fire right',
          2320: 'rider fire back (over the shoulder)', 2304: 'rider shoot ready (loops)', 2305: 'rider shoot ready (loops)',
          2306: 'rider out of the shooting stance', 2307: 'rider into the shooting stance',
          1999: 'rider shoot stand to combat idle', 2000: 'rider combat idle to shoot stand'}
MAX_TWIST = 135.0       # degrees at the waist; CA's side shots leave 74-117 degrees off forward (FIRE_POS seen from
                        # the hips), their back shots about 160
STILL_M = 0.15          # CA's fire clip whose animroot moves less than this stays in place
HIPS = 'root'
THROW_DT = 0.05        # seconds either side of a throw's release for the hand's direction
REFINE, REFINE_DEG = 4, 1.0   # seat up to 4 times until the launch hand is within 1 degree of CA's


class KeepCA(Exception):
    """A slot this module can't fit: unit_anim._own_rows keeps CA's clip there and adds the message as a note."""


# ---------------------------------------------------------------- section 10: labels, Use my clips

def action(slot, label, cat, mount):
    """(label, category) of an action of a mounted table: the rider's shooting slots are Shooting, in plain words."""
    if mount and slot in LABELS:
        return LABELS[slot], unit_missile.SHOOT
    return label, cat


def table_kind(acts):
    """bow or javelin: what the rider table's fire actions shoot (CA's clip names), '' if it has none."""
    names = ' '.join(c for a in acts if a['slot'] in FIRE_SLOTS for c in a['clips']).lower()
    if not names:
        return ''
    return 'bow' if 'bow' in names else 'javelin'


def _is_back(c):
    n = (c.get('name') or c.get('file') or '').lower()
    return any(w in n for w in BACK_WORDS)


def autofill(acts, by_role, slots, lines):
    """Your fire clips (and moving fire clips: a horse archer shoots on the move) into the rider's fire actions:
    forward, left and right for a shot made forward (turned at build time), back for a clip named back / behind /
    parthian. A bow clip doesn't go to a javelin rider or the reverse. Adds to slots and lines."""
    have = {a['slot'] for a in acts}
    fire_slots = [s for s in FIRE_SLOTS if s in have]
    mine = by_role.get('fire', []) + by_role.get('moving fire', [])
    if not mine:
        return
    if not fire_slots:
        lines.append("Shooting: this rider doesn't shoot (his table has no fire actions), so your fire clips were left "
                     "out; copy CA's Assyrian or Cimmerian horse archers to make riders that shoot")
        return
    kind = table_kind(acts)
    wrong = [c for c in mine if c.get('missile') and kind and c['missile'] != kind]
    if wrong:
        lines.append(f"Shooting: {', '.join(c['name'] for c in wrong)} {'is a' if len(wrong) == 1 else 'are'} "
                     f"{wrong[0]['missile']} clip{'s' if len(wrong) > 1 else ''}, but this rider shoots a {kind}: left out")
    mine = [c for c in mine if c not in wrong]
    back = [c for c in mine if _is_back(c)]
    ahead = [c for c in mine if c not in back]
    hit = [s for s in SIDE_SLOTS if s in have]
    if ahead and hit:
        for s in hit:
            slots[str(s)] = {'own': [c['file'] for c in ahead], 'mode': 'replace'}
        lines.append(f"Shooting from the saddle: your {', '.join(c['name'] for c in ahead)} in "
                     f"{', '.join(FIRE_SLOTS[s] for s in hit)}, each seated on CA's rider and turned at the waist to shoot "
                     "where CA's does")
    if BACK_SLOT in have:
        if back:
            slots[str(BACK_SLOT)] = {'own': [c['file'] for c in back], 'mode': 'replace'}
            lines.append(f"Shooting back over the shoulder: your {', '.join(c['name'] for c in back)}")
        elif ahead:
            lines.append("Shooting back: CA's clip kept (a shot made forward would have to turn about 160 degrees at the "
                         "waist); a clip of yours named 'fire back' would go there")


# ---------------------------------------------------------------- where a shot goes

def _bearing(clip, bone, secs):
    """Degrees (+ = the soldier's right, 0 = forward +z) of a bone seen from the hips, in the animroot's frame."""
    p = clip.at(bone, secs)[0]
    h = clip.at(HIPS, secs)[0]
    r = clip.at('animroot', secs)[1]
    v = unit_missile._qrot(unit_missile._qinv(r), tuple(p[j] - h[j] for j in range(3)))
    return math.degrees(math.atan2(v[0], v[2]))


def _norm(deg):
    return (deg + 180.0) % 360.0 - 180.0


def shot_bearing(data, secs, kind):
    """Where a clip's shot goes at a time (degrees, + = the soldier's right, in the animroot's frame). A bow: the bow
    hand seen from the hips (on CA's real rider clips within 6 degrees of FIRE_POS seen from the hips: 3 / -85 / 105 /
    -167 against 8 / -90 / 106 / -161). A throw: the way the throwing hand moves over the release (+-THROW_DT; the hand
    itself is out to the side of a forward throw: 81 degrees on CA's forward javelin rider). None without the bones."""
    hand = unit_missile.LAUNCH_HAND.get(kind, 'hand_right')
    try:
        c = unit_missile.Clip(data)
    except Exception:
        return None
    if not {hand, HIPS, 'animroot'} <= set(c.names):
        return None
    if kind == 'bow':
        return _bearing(c, hand, secs)
    last = (len(c.frames) - 1) / c.fps
    a, b = unit_missile._in_root(c, hand, max(secs - THROW_DT, 0.0)), unit_missile._in_root(c, hand, min(secs + THROW_DT, last))
    if math.hypot(b[0] - a[0], b[2] - a[2]) < 1e-4:
        return None
    return math.degrees(math.atan2(b[0] - a[0], b[2] - a[2]))


def ca_shot(files, template):
    """(CA's release seconds, kind, bearing) for a CA rider fire row; raises KeepCA when it can't be measured."""
    ca_name = template['anim'].replace('\\', '/').rsplit('/', 1)[-1]
    if not files.exists(template['anim']):
        raise KeepCA(f"CA's clip {ca_name} isn't in the game's files here, so yours can't be seated on it")
    meta = template.get('meta')
    m = None
    if meta and files.exists(meta):
        try:
            m = anim_meta.read(files.read(meta))
        except Exception:
            m = None
    shots = anim_meta.fires(m) if m else []
    if not shots:
        raise KeepCA(f"CA's timing file for {ca_name} can't be read, so where and when its shot leaves isn't known")
    kind = unit_missile.kind_of(ca_name)
    bearing = shot_bearing(files.read(template['anim']), shots[0][0], kind)
    if bearing is None:
        raise KeepCA(f"CA's clip {ca_name} has no hands or hips to measure its shot")
    return shots[0][0], kind, bearing


def _travels(data):
    a = tw_anim.read(data)
    fr = list(tw_anim.frames(a))
    if not fr or a['bones'][0][0] != 'animroot':
        return False
    return max(math.dist(fr[0][0][0], f[0][0]) for f in fr) >= STILL_M


def _resampled(data, n):
    """A CA clip squeezed or stretched to n frames (every bone written; for its seat under a clip of n frames)."""
    import unit_anim
    a, _names, _parents, T, Q = unit_rider._tracks(data)
    T2, Q2 = unit_rider._resample(T, Q, n)
    frames = [{i: (tuple(T2[k, i]), tuple(Q2[k, i])) for i in range(T2.shape[1])} for k in range(n)]
    return unit_anim._write_anim(a['skeleton'], a['bones'], frames, a['fps'])


# ---------------------------------------------------------------- seating a fire clip

def seat_fire(files, key, name, data, template, slot, info, log):
    """unit_rider.seat_for_slot for the four rider fire slots: (data, info, True) with your clip turned at the waist
    and seated on CA's; raises KeepCA (CA's clip kept in that slot, with a note) when it can't be fitted."""
    import unit_anim
    info = dict(info or {})
    ca_t, kind, ca_deg = ca_shot(files, template)
    ca = files.read(template['anim'])
    ca_name = unit_anim.clip_name(template['anim'])
    if not unit_rider.sits(ca):
        raise KeepCA(f"CA's {ca_name} doesn't sit on the mount, so there is no saddle to seat yours in")
    ours_len = unit_anim.anim_head(data)[2]
    rel = info.get('release')
    guessed_at = None
    if not (isinstance(rel, (int, float)) and 0 < rel < ours_len):
        ca_len = unit_anim.anim_head(ca)[2]
        rel = guessed_at = ca_t / ca_len * ours_len if ca_len else ours_len / 2
    our_deg = shot_bearing(data, rel, info.get('missile') or kind)
    if our_deg is None:
        raise KeepCA(f"{name} has no hands or hips, so it can't be turned to shoot {FIRE_SLOTS[slot]}")
    twist = _norm(ca_deg - our_deg)
    stem = name[:-5] if name.endswith('.anim') else name
    if abs(twist) > MAX_TWIST:
        raise KeepCA(f"{stem} would have to turn {abs(twist):.0f} degrees at the waist to shoot {FIRE_SLOTS[slot]} like "
                     f"CA's {ca_name} (a rider turns at most about {MAX_TWIST:.0f}); make a clip that shoots that way"
                     + (" and name it 'fire back'" if slot == BACK_SLOT else ''))
    moves = _travels(ca)
    seat_on = ca if moves else _resampled(ca, len(list(tw_anim.frames(tw_anim.read(data)))))
    after = None
    for _round in range(REFINE):   # CA's hips rock and sit elsewhere than yours: measure again and correct
        turned = unit_anim.turned(data, twist) if abs(twist) >= 0.5 else data
        try:
            out, rep = unit_rider.seat(turned, seat_on, info.get('weapon'))
        except (ValueError, IndexError, KeyError) as exc:
            raise KeepCA(f"{stem} could not be seated on {ca_name} ({exc})")
        after = shot_bearing(out, rel / (rep['factor'] or 1.0), info.get('missile') or kind)
        if after is None or abs(_norm(ca_deg - after)) < REFINE_DEG:
            break
        twist = _norm(twist + _norm(ca_deg - after))
    if abs(twist) > MAX_TWIST:
        raise KeepCA(f"{stem} would have to turn {abs(twist):.0f} degrees at the waist to shoot {FIRE_SLOTS[slot]} like "
                     f"CA's {ca_name} (a rider turns at most about {MAX_TWIST:.0f}); make a clip that shoots that way")
    info = unit_rider.scaled_info(info, rep['factor'])
    info['rider_fire'] = {'slot': slot, 'twist_deg': round(twist, 1), 'ca_deg': round(ca_deg, 1),
                          'seated_deg': None if after is None else round(after, 1), 'kept_length': not moves}
    note = (f"Animations: {stem} in the {LABELS[slot].split(' (')[0]} action seated on CA's clip ({ca_name}"
            + (f", {rep['ca_seconds']:.2f} s, the horse's path" if moves else ", which stays in place; yours keeps its "
               f"{ours_len:.2f} s") + ")"
            + (f", turned {abs(twist):.0f} degrees {'right' if twist > 0 else 'left'} at the waist to shoot where CA's "
               f"does" if abs(twist) >= 0.5 else '')
            + (f"; it shoots at {info['release']:.2f} s" if isinstance(info.get('release'), (int, float)) and guessed_at is None
               else '; it has no release moment, so its shot was measured at CA\'s share of the clip'))
    f = rep['factor']
    if moves and f and abs(f - 1) > unit_rider.STRETCH_NOTE:
        note += (f"; it plays {f:.1f} times faster to keep with the horse" if f > 1 else
                 f"; it plays {1 / f:.1f} times slower to keep with the horse")
    log.setdefault('notes', []).append(note)
    if info.get('role') not in ('fire', 'moving fire'):
        info['role'] = 'fire'
    return out, info, True


def keep_note(log, name, slot, why):
    """The note when a rider fire slot keeps CA's clip."""
    stem = name[:-5] if name.endswith('.anim') else name
    log.setdefault('notes', []).append(f"Animations: the {LABELS.get(slot, f'slot {slot}').split(' (')[0]} action keeps "
                                       f"CA's clip instead of {stem}: {why}")
