"""The general's own clips on the campaign map (roadmap D9 P2): his idle, walk and run as a campaign animation set.

Written 8 Dec 2026 by a separate AI (Claude, builder "mountedgen"), not by this toolkit's author. Design:
docs/designs/mountedgen.md (gap 2), on top of docs/designs/d9.md (P0: the map figure wears the model). Untested in game.

What a campaign animation set is (d9.md; AssetEditor's CampaignAnimationBin.cs, read and written by
unit_campaign_figure.read_cam_bin / write_cam_bin): a small .bin under animations/campaign/database/bin/, version 3,
naming its skeleton and per status (global; status_normal, status_battle, stances...) lists of entries. Every entry
starts (clip, type = the status name, .anm.meta, .snd.meta, blend time); an idle entry adds a weight, a locomotion
entry a model scale (1.0 in CA's) and two distances. CA's map clips are ordinary battle-format clips (.anim v7, 20 fps,
humanoid01 bones), runs of 0.9-1.0 s.

Spec (inside a copied general's "art", next to D9's campaign_figure; nothing happens without both):
  "art": {..., "campaign_figure": true, "campaign_clips": "<a folder the Unit Bridge add-on wrote, with clips.json>"}
After the map figure (unit_campaign_figure.apply_all) made the unit's copies of CA's art sets (the shared
general_art.ArtSetCopies), every CA map set their looks name (land_animation) is copied once per unit as
<CA set>_<key>, and the copied looks point at the copy. In the copy, in every status:
  idle        -> the user's stand clips (those named idle if any; shield-up and crew/rider clips left out)
  locomotion  -> walk entries (CA's clip name says walk) the user's walk, run entries (run / jog / sprint) the user's run;
                 an entry whose name says neither is the run when it has the status's longest distance
Measured on CA's 13 campaign clips in ca_samples: every one stays in place (its animroot travels 0.0 m; runs of
0.9-1.0 s): the map moves the army, the clip only moves the body. So the user's walk and run are held in place at
their first frame's root (as unit_missile.held_in_place does for fire-while-moving), and the entry's first distance
(AssetEditor: "probably a root-motion distance for matching playback to movement speed", unconfirmed) is set to how far
the clip travelled as made, the second kept in CA's proportion to it. A clip that does not travel keeps CA's numbers.
CA's timing files of a replaced entry are retimed to the user's clip. Docks, poses, persistent metadata, porthole,
selection, actions and transitions stay CA's. Clips: animations/battle/humanoid01s/<key>/campaign/cam_<key>_<clip>.anim.
"""
import os
import re
import struct

import anim_meta
import unit_anim as uanim
import unit_campaign_figure as ucfig
import unit_creator as uc

ARTS = ucfig.ARTS
EMPTY = ucfig.EMPTY
TRAVELS = ('backward', 'sideways')
SHIELD_WORDS = ('shield_up', 'block', 'guard', 'brace')
WALK_WORDS = ('walk',)
RUN_WORDS = ('run', 'jog', 'sprint')
HOLD_M = 0.2   # a map clip that travels less than this is taken as in place already


def in_place(data):
    """The clip with its animroot held where it is on the first frame (every other bone as it was)."""
    import tw_anim
    import unit_missile
    a = tw_anim.read(data)
    bind = unit_missile._bind()
    fr = list(tw_anim.frames(a, [(tuple(bind[n][0]), tuple(bind[n][1])) if n in bind else
                                 ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)) for n, _p in a['bones']]))
    if len(fr) < 2 or a['bones'][0][0] != 'animroot':
        return data
    t0 = fr[0][0][0]
    held = [{b: ((t0 if b == 0 else x[b][0]), x[b][1]) for b in range(len(a['bones']))} for x in fr]
    return uanim._write_anim(a['skeleton'], a['bones'], held, a['fps'] or 20)


def folder(u):
    return str((u.get('art') or {}).get('campaign_clips') or '').strip().strip('"')


def wanted(u):
    """Does this unit spec ask for the general's own map clips? (needs D9's map figure tick too)"""
    return ucfig.wanted(u) and bool(folder(u))


def pick(clips):
    """The user's clips for the map: {'idle': [...], 'walk': [...], 'run': [...]} (clips.json entries)."""
    usable = [c for c in clips if not c.get('attached') and c.get('seat') != 'rider'
              and (c.get('direction') or 'forward') not in TRAVELS]
    stands = [c for c in usable if c.get('role') == 'stand'
              and not any(w in (c.get('name') or '').lower() for w in SHIELD_WORDS)]
    idles = [c for c in stands if 'idle' in (c.get('name') or '').lower()]
    return {'idle': idles or stands, 'walk': [c for c in usable if c.get('role') == 'walk'],
            'run': [c for c in usable if c.get('role') == 'run']}


def _named(row):
    name = uanim.clip_name(row[0] or '').lower()
    if any(w in name for w in WALK_WORDS):
        return 'walk'
    if any(w in name for w in RUN_WORDS):
        return 'run'
    return None


def loco_kind(row, rows):
    """'walk', 'run' or None for one locomotion entry of a status (rows: that status's locomotion entries): by CA's
    clip name; an entry whose name says neither is the run when the status has no named run and it has the longest
    distance."""
    k = _named(row)
    if k or any(_named(r) == 'run' for r in rows):
        return k
    longest = max(rows, key=lambda r: r[6] if len(r) > 6 else 0.0)
    return 'run' if row is longest else None


def _set_path(value):
    """The .bin path of a land_animation value (a bare set name or a path)."""
    return value if value.lower().endswith('.bin') else ucfig.BIN_DIR + value + '.bin'


def _new_value(value, new_name):
    """land_animation for the copy, in the same form as CA's value (bare stays bare, a path keeps its folder)."""
    if value.lower().endswith('.bin'):
        return (value.replace('\\', '/').rsplit('/', 1)[0] + '/' if '/' in value.replace('\\', '/') else '') + new_name + '.bin'
    return new_name


class _Made:
    """The unit's map clips for one build: one file per (clip, length); timing files per (CA file, clip, length)."""

    def __init__(self, files, key, src_dir, infos):
        self.files, self.key, self.src_dir, self.infos = files, key, src_dir, infos
        self.out, self.raw, self.notes = {}, {}, []
        self.dir = f"animations/battle/humanoid01s/{key.lower()}/campaign"

    def data(self, c):
        if c['file'] not in self.raw:
            path = os.path.join(self.src_dir, c['file'])
            if not os.path.isfile(path):
                raise uc.Problem(f"{self.key}: your map clip {c['file']} is not in {self.src_dir}")
            with open(path, 'rb') as fh:
                b = fh.read()
            try:
                ver, skel, _s = uanim.anim_head(b)
            except (ValueError, struct.error, UnicodeDecodeError):
                raise uc.Problem(f"{self.key}: {c['file']} is not an animation file")
            if ver != 7:
                raise uc.Problem(f"{self.key}: {c['file']} is a version {ver} animation file; Pharaoh's are version 7")
            if skel not in ucfig.SKELETONS_OK:
                raise uc.Problem(f"{self.key}: {c['file']} moves the {skel} skeleton; the general's map clips are on "
                                 f"{' / '.join(ucfig.SKELETONS_OK)}")
            self.raw[c['file']] = b
        return self.raw[c['file']]

    def clip(self, c, moving=False):
        """(game path, length in seconds, metres it travelled as made or None) of the user's clip c on the map; a
        walk or run (moving) is held in place like CA's map clips."""
        b = self.data(c)
        stem = re.sub(r'[^a-z0-9_]', '_', c['file'].lower()[:-5] if c['file'].lower().endswith('.anim') else c['file'].lower())
        travel = None
        if moving:
            ours_m, _s = uanim._travel(b)
            if ours_m > HOLD_M:
                travel = ours_m
                b = in_place(b)
                note = (f"your {c['name']} travels {ours_m:.2f} m a loop: held in place like CA's map clips (the map "
                        "moves the army), its distance set to that")
                if note not in self.notes:
                    self.notes.append(note)
        path = f"{self.dir}/cam_{self.key.lower()}_{stem}.anim"
        if self.files.exists(path) and path not in self.out:
            raise uc.Problem(f"{self.key}: the game already has {path}; give the unit another key")
        self.out[path] = b
        return path, uanim.anim_head(b)[2], travel

    def timing(self, ca_meta, ca_clip, our_path, our_len, ext):
        """CA's timing file of the replaced entry, retimed to the user's clip: its new path, or '' if there is none."""
        if not ca_meta or not self.files.exists(ca_meta):
            return ''
        try:
            ca_len = uanim.anim_head(self.files.read(ca_clip))[2] if ca_clip and self.files.exists(ca_clip) else None
            m = anim_meta.read(self.files.read(ca_meta))
        except (ValueError, struct.error, UnicodeDecodeError) as e:
            note = f"CA's timing file {ca_meta.rsplit('/', 1)[-1]} could not be read ({e}); your clip goes without it"
            if note not in self.notes:
                self.notes.append(note)
            return ''
        if ca_len:
            m = anim_meta.retime(m, ca_len, our_len)
        data, path, n = anim_meta.write(m), our_path[:-5] + ext, 2
        while path in self.out and self.out[path] != data:   # another CA timing file for the same clip
            path, n = f"{our_path[:-5]}_{n}{ext}", n + 1
        self.out[path] = data
        return path


def copy_set(s, made, mine, new_name):
    """The CA set s with the user's idle / walk / run (mine: pick()); returns (new set, {what: count})."""
    out = {'version': s.get('version', 3), 'name': new_name, 'skeleton': s['skeleton'], 'statuses': []}
    done = {'idle': 0, 'walk': 0, 'run': 0}
    for st in s['statuses']:
        st = {k: (list(v) if isinstance(v, list) else v) for k, v in st.items()}
        if st['name'] != 'global':
            if mine['idle'] and st.get('idle'):
                first = st['idle'][0]
                rows = []
                for c in mine['idle']:
                    path, secs, _f = made.clip(c)
                    rows.append([path, first[1], made.timing(first[2], first[0], path, secs, '.anm.meta'),
                                 made.timing(first[3], first[0], path, secs, '.snd.meta'), first[4],
                                 first[5] if len(first) > 5 else 1.0])
                st['idle'] = rows
                done['idle'] += len(rows)
            loco = st.get('locomotion') or []
            new = []
            for r in loco:
                k = loco_kind(r, loco)
                if not k or not mine[k]:
                    new.append(list(r))
                    continue
                path, secs, travel = made.clip(mine[k][0], moving=True)
                dist, dmin = r[6], r[7]
                if travel:
                    dist, dmin = travel, (r[7] * travel / r[6] if r[6] else r[7])
                row = [path, r[1], made.timing(r[2], r[0], path, secs, '.anm.meta'),
                       made.timing(r[3], r[0], path, secs, '.snd.meta'), r[4], r[5], dist, dmin]
                new.append(row)
                done[k] += 1
            st['locomotion'] = new
        out['statuses'].append(st)
    return out, done


def apply_all(gdb, files, units, all_rows, logs, warns, copies=None):
    """After unit_campaign_figure.apply_all: the general's own map clips for every unit that asks. Returns
    (problems, {pack path: bytes})."""
    probs, out = [], {}
    todo = [u for u in units or [] if wanted(u)]
    if not todo or copies is None:
        return probs, out
    for u in todo:
        try:
            out.update(_one_unit(gdb, files, u, all_rows, logs, warns, copies))
        except uc.Problem as e:
            probs.append(str(e))
    return probs, out


def _one_unit(gdb, files, u, all_rows, logs, warns, copies):
    key = u.get('key') or ''
    if not any(r.get('unit') == key for r in all_rows.get('main_units') or []):
        return {}   # the unit itself did not build; its problem is already reported
    mine_sets = [new for (k, _old), new in getattr(copies, 'made', {}).items() if k == key]
    looks = [row for new in mine_sets for _r, row in copies.looks.get(new, [])]
    if not looks:
        return {}   # no map figure was made (unit_campaign_figure already said why)
    src = folder(u)
    own = uanim.own_clips(src)
    mine = pick(own['clips'])
    if not any(mine.values()):
        warns.append(f"{key}: none of the clips in {src} is a stand, walk or run clip, so the general keeps CA's map "
                     "animations")
        return {}
    made = _Made(files, key, src, {c['file']: c for c in own['clips']})
    sets, notes = {}, []
    for row in looks:
        value = row.get('land_animation') or ''
        if value in EMPTY:
            continue
        if value not in sets:
            sets[value] = _copy_one(files, key, value, made, mine, notes, warns)
        if sets[value]:
            row['land_animation'] = sets[value]
    if not any(sets.values()):
        return {}
    gm_kind = None
    try:
        import general_mounted
        gm_kind = general_mounted.kind(gdb, u)
    except Exception:   # the note below is only a hint
        gm_kind = None
    lines = ["Campaign map clips: " + '; '.join(notes)]
    lines += made.notes
    left = [w for w in ('idle', 'walk', 'run') if not mine[w]]
    if left:
        lines.append(f"no {' or '.join(left)} clip of yours, so CA's {' and '.join(left)} stay{'s' if len(left) == 1 else ''}")
    if gm_kind in ('chariot', 'rider'):
        warns.append(f"{key}: on the campaign map this general may ride (a chariot or a horse); your map clips are "
                     "made for a figure on foot. Not yet covered: check him on the map.")
    lines.append("Not yet seen in game.")
    ucfig._note_to(logs, key, lines)
    return made.out


def _copy_one(files, key, value, made, mine, notes, warns):
    """The unit's copy of CA's map set `value` with the user's clips: its land_animation value, or None (warned)."""
    path = _set_path(value)
    if not files.exists(path):
        warns.append(f"{key}: CA's map animations {value} were not found ({path}); the general keeps them as CA's")
        return None
    try:
        s = ucfig.read_cam_bin(files.read(path))
    except uc.Problem as e:
        warns.append(f"{key}: CA's map animations {value}: {e}; the general keeps them as CA's")
        return None
    if s['skeleton'] not in ucfig.SKELETONS_OK:
        warns.append(f"{key}: CA's map animations {value} play on {s['skeleton']}, not the soldier skeleton; your "
                     "map clips were not used for them")
        return None
    base = path.replace('\\', '/').rsplit('/', 1)[-1][:-4]
    new_name = f'{base}_{key}'.lower()
    new_value = _new_value(value, new_name)
    new_path = _set_path(new_value)
    if files.exists(new_path):
        raise uc.Problem(f"{key}: the game already has {new_path}; give the unit another key")
    copy, done = copy_set(s, made, mine, new_name)
    data = ucfig.write_cam_bin(copy)
    back = ucfig.read_cam_bin(data)
    if ucfig.write_cam_bin(back) != data or len(ucfig.cam_clips(back)) != len(ucfig.cam_clips(copy)):
        raise uc.Problem(f"{key}: the map animation set {new_name} does not read back the same")
    made.out[new_path] = data
    did = ', '.join(f"{n} {w}" for w, n in done.items() if n)
    notes.append(f"CA's set {value} copied as {new_value} with your clips ({did or 'nothing to swap'}; docks, "
                 "poses and CA's other actions kept)")
    return new_value
