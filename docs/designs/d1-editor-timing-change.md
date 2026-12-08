# D1: the unit editor's timing-file change (for the coordinator to merge)

*Written by a separate AI (d1), 8 Dec 2026, while building D1 "Grips for more melee weapons". Not applied: the
coordinator is editing `phar_scan/unit_anim.py` and `phar_scan/anim_meta.py` for Phase 1. The patch at the end applies
cleanly to both files as they are on `main` at a665568 (`git apply`); written against that, re-check if they moved.*

## What it does
Our clips keep their weapon bones keyed in the hands for the **whole** clip (the add-on's grips, D1). The timing file
copied from the CA clip a unit's clip replaces still docks CA's weapon the CA way: the 2h axe and hammer attacks hand the
weapon to the **left** hand for 0.3 to 1.9 s (DOCK_EQPT_LHAND windows), some clips dock it on the back, and a two-handed
clip replacing a sword-and-shield row keeps CA's shield docked in the left hand. In game the weapon could jump to the
other hand mid-swing. The change makes the copied timing file match our clip:

1. **Dock in the hand for the whole clip.** For each weapon bone our clip holds: CA's dockings of that bone anywhere
   (hand-over windows, back, waist) are dropped and one whole-clip (0/0) dock in its hand is written
   (`DOCK_EQPT_RHAND` prop id 2 for be_prop_1, 1 for be_prop_0, `DOCK_EQPT_LHAND` 3 for the shield; ids are 1-based).
   CA's dockings of *other* bones into a hand ours uses are dropped too (both hands for a two-handed weapon). When CA's
   file already has exactly that whole-clip dock it is kept as it is (version 15 and all). Dockings of other bones
   elsewhere (CA's `DOCK_EQPT_BACK 3`, `LWAIST 2` items) stay.
2. **Hand poses GRIP.** `RHAND_POSE` / `LHAND_POSE` keys that are not CA's custom blow poses (ids 6 to 9, e.g. 8 at
   the spear thrust) become GRIP (3), keeping their times; a whole-clip GRIP is added for a hand that has none. Which
   hands: both for shield and two-handed sets, the right hand alone otherwise (from clips.json).
3. **Weapon-bone mask.** The row's `weapon_bone` mask gets bit N for each be_prop_N our clip holds (CA's bits kept).
4. A plain note when something a player would see changed, e.g. "Animations: attack_01 holds its weapon in the hand for
   the whole clip; 2 of hu1_2hh_attack_01's weapon dockings (hand-overs, back) left out".

New entries are written as **version 10** (layout known: DOCK 'iff' 30 bytes, HAND_POSE 'if' 26 bytes; CA's Pharaoh
files use v10 for 35 RHAND, 34 LHAND, 29 BACK docks and every hand pose). CA's common v15 dock (66 bytes and more) is not
documented by AssetEditor, so it is not built from scratch.

## Where the editor gets the weapon
The add-on now writes it into **clips.json**, per clip (D1 branch: `weapon_sets.clip_weapon`, written by Batch Retarget
and Export Pharaoh Animation; the baked action remembers its set in the custom property `tw_weapon_set`):

```json
"weapon": {"set": "pharaoh_two_handed_spear", "bones": {"be_prop_0": "hand_right"},
           "dock": {"DOCK_EQPT_RHAND": 1}, "hand_poses": {"RHAND_POSE": 3, "LHAND_POSE": 3}, "two_handed": true}
```

Clips without a `weapon` entry (written before D1, or baked with "Weapon Bones Follow Hands" off, or with the old
rest-offset set) keep today's behaviour: CA's docking copied as is.

## Functions
- `anim_meta.first_int(e)`, `set_first_int(e, v)`: the tag's first own field (dock prop id, hand pose id).
- `anim_meta.new_entry(tag, fields, start, end, ver=10)`, `dock_entry(tag, prop_id, ...)`, `hand_pose_entry(tag, pose_id, ...)`.
- `unit_anim._whole(e, length)`, `unit_anim._dock_to_clip(m, weapon, length) -> changed count`,
  `unit_anim._weapon_mask(mask, weapon)`.
- `unit_anim._timing`: after retiming, for the `.anm.meta` (field `meta`) only, `_dock_to_clip(m, info['weapon'], our_len)`.
- `unit_anim._own_rows`: `row['weapon_bone'] = _weapon_mask(row['weapon_bone'], infos[name].get('weapon'))`.

## How it was checked (scratch copies, not the editor)
- Run over every CA `.anm.meta` sample (8,349 files) for a shield set and a two-handed set: 16,698 rewrites, each reads
  back with `anim_meta.read`, and each has exactly the expected hand docks (0 wrong).
- 2h hammer attack 01 with the two-handed axe set: the `DOCK_EQPT_LHAND 1` hand-over window (0 to 1.5 s) and the
  `RHAND 1` window (0.96 to 1.45 s) go; one whole-clip `RHAND 1` v10; its HALF_OPEN (4) right-hand keys become GRIP;
  BACK 3 and LWAIST 2 stay.
- Sword-and-shield attack (aeneas 06) with the spear-and-shield set: unchanged (CA's v15 whole-clip RHAND 2 and LHAND 3
  kept, custom pose 8 at the blows kept), note count 0.
- The same file with the two-handed spear set: RHAND 2 and the shield's LHAND 3 dropped, RHAND 1 whole clip added.
- Row mask: 6 (sword and shield) becomes 7 for a two-handed clip.

## In-game test (before relying on it)
Design test (a): does a dock override the clip's weapon track? Make a clip whose be_prop_1 is keyed 30 cm off the fist,
and look at it with and without the whole-clip `DOCK_EQPT_RHAND 2`. Then (b) a 2h hammer unit with our attack clip in
place of hu1_2hh_attack_01: the hammer must stay in the right hand through the swing.

## The patch

```diff
--- a/phar_scan/anim_meta.py
+++ b/phar_scan/anim_meta.py
@@ -157,3 +157,31 @@
             extra = ' at ' + ', '.join(f'{x:.2f}' for x in vector(e))
         rows.append(f"{e['tag']} v{e['ver']}" + (f' {t[0]:.3f}-{t[1]:.3f} s' if t else '') + extra)
     return rows
+
+
+# ---------------------------------------------------------------- D1 (weapon grips, separate AI): new entries
+
+def first_int(e):
+    """The tag's first own field (DOCK_EQPT_*: the prop id, 1-based, be_prop_N is N + 1; RHAND_POSE / LHAND_POSE:
+    the pose id, AssetEditor's KnownPoseId 0 RELAX, 1 FLAT, 2 CLENCH, 3 GRIP, 4 HALF_OPEN, 5 THUMB_GRIP, 6-9 CUSTOM)."""
+    return struct.unpack_from('<i', e['body'], _shared_end(e['body']))[0]
+
+
+def set_first_int(e, v):
+    body = bytearray(e['body'])
+    struct.pack_into('<i', body, _shared_end(body), v)
+    e['body'] = bytes(body)
+
+
+def new_entry(tag, fields, start=0.0, end=0.0, ver=10):
+    """A version-10 entry: times (0/0 = the whole clip), an empty filter, id 0, then the tag's own field bytes. CA's
+    Pharaoh files use version 10 for DOCK_EQPT_* ('iff', 30 bytes) and *HAND_POSE ('if', 26 bytes)."""
+    return {'tag': tag, 'ver': ver, 'body': struct.pack('<iffhi', ver, start, end, 0, 0) + fields}
+
+
+def dock_entry(tag, prop_id, start=0.0, end=0.0, blend_in=0.0, blend_out=0.0):
+    return new_entry(tag, struct.pack('<iff', prop_id, blend_in, blend_out), start, end)
+
+
+def hand_pose_entry(tag, pose_id, start=0.0, end=0.0, weight=1.0):
+    return new_entry(tag, struct.pack('<if', pose_id, weight), start, end)
--- a/phar_scan/unit_anim.py
+++ b/phar_scan/unit_anim.py
@@ -257,6 +257,65 @@
     return tuple(ot[i] + turned[i] for i in range(3))
 
 
+# ---------------------------------------------------------------- D1 (weapon grips, separate AI): docking our clips
+
+CUSTOM_POSES = range(6, 10)      # CA's blow poses (RHAND_POSE 8 at the thrust); kept
+
+
+def _whole(e, length=None):
+    """0/0 (the whole clip), or a window covering it (within 5% at each end) when the clip's length is given."""
+    t = anim_meta.times(e)
+    if t is None:
+        return False
+    if abs(t[0]) < 1e-6 and abs(t[1]) < 1e-6:
+        return True
+    return bool(length) and t[0] <= 0.05 * length and t[1] >= 0.95 * length
+
+
+def _dock_to_clip(m, weapon, length=None):
+    """Make a copied timing file dock what your clip holds. The Unit Bridge add-on keys your clip's weapon bones in
+    the hands for the whole clip (clips.json 'weapon': bones, dock ids, hand poses), so: CA's dockings of those bones
+    anywhere (hand-over windows to the other hand, back, waist) and CA's dockings of other bones into the hands yours
+    use (both hands for a two-handed weapon) are dropped; each of your bones gets a whole-clip dock in its hand; the
+    hand poses become GRIP for the whole clip, CA's custom poses at the blow kept. Returns how many of CA's dockings
+    were dropped that did not already say the same thing (0: nothing a player would see changed)."""
+    dock = (weapon or {}).get('dock') or {}
+    if not dock:
+        return 0
+    ours = set(dock.values())
+    hands = set(dock) | ({'DOCK_EQPT_LHAND'} if weapon.get('two_handed') else set())
+    kept, changed, same = [], 0, set()
+    for e in m['entries']:
+        if e['tag'].startswith('DOCK_EQPT') and e['ver'] >= 2 and (anim_meta.first_int(e) in ours or e['tag'] in hands):
+            if _whole(e) and dock.get(e['tag']) == anim_meta.first_int(e) and e['tag'] not in same:
+                same.add(e['tag'])        # CA's own whole-clip dock already says it: kept as it is
+                kept.append(e)
+            elif not (_whole(e, length) and dock.get(e['tag']) == anim_meta.first_int(e)):
+                changed += 1
+            continue
+        kept.append(e)
+    kept += [anim_meta.dock_entry(tag, pid) for tag, pid in sorted(dock.items()) if tag not in same]
+    for tag, pose in sorted(((weapon or {}).get('hand_poses') or {}).items()):
+        have = [e for e in kept if e['tag'] == tag and e['ver'] >= 10]
+        for e in have:
+            if anim_meta.first_int(e) not in CUSTOM_POSES and anim_meta.first_int(e) != pose:
+                anim_meta.set_first_int(e, pose)
+        if not any(_whole(e) for e in have):
+            kept.append(anim_meta.hand_pose_entry(tag, pose))
+    m['entries'] = kept
+    return changed
+
+
+def _weapon_mask(row_mask, weapon):
+    """The row's weapon-bone mask (bit N for be_prop_N) with your clip's weapon bones added; CA's bits are kept."""
+    for b in ((weapon or {}).get('bones') or {}):
+        try:
+            row_mask |= 1 << int(b.rsplit('_', 1)[1])
+        except ValueError:
+            pass
+    return row_mask
+
+
 def _timing(files, key, template, slot, game_dir, stem, data, info, log):
     """The replaced CA clip's timing files, retimed to your clip: {row field: new path}, {path: bytes}."""
     ca_anim = files.read(template['anim'])
@@ -287,6 +346,12 @@
                     if ca_root is None:
                         ca_root, our_root = _root_at(ca_anim, ca_hit), _root_at(data, our_hit)
                     anim_meta.set_vector(e, _move_impact(anim_meta.vector(e), ca_root, our_root))
+        if field == 'meta' and info.get('weapon'):   # D1: dock what your clip holds, for the whole clip
+            dropped = _dock_to_clip(m, info['weapon'], our_len)
+            if dropped:
+                log.setdefault('notes', []).append(
+                    f"Animations: {stem} holds its weapon in the hand for the whole clip; {dropped} of "
+                    f"{clip_name(template['anim'])}'s weapon dockings (hand-overs, back) left out")
         ext = next(x for x in ('.anm.meta', '.snd.meta', '.meta') if path.lower().endswith(x))
         new = f'{game_dir}/{stem}_slot{slot}{ext}'
         out[new] = anim_meta.write(m)
@@ -322,6 +387,7 @@
             stem = re.sub(r'[^a-z0-9_]', '_', name.lower()[:-5] if name.lower().endswith('.anim') else name.lower())
             fields, got = _timing(files, key, template, slot, game_dir, stem, data, infos.get(name, {}), log if log is not None else {})
             row.update(fields)
+            row['weapon_bone'] = _weapon_mask(row['weapon_bone'], infos.get(name, {}).get('weapon'))   # D1
             out.update(got)
         rows.append(row)
     return rows, out
```
