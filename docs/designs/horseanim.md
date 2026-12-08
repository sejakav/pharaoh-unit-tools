# Horse clips of your own (D10 P3, part P1): design addendum

Builder "horseanim" (a separate AI, Claude), 8 Dec 2026, round 8. Follows horse.md section 4 ("P1: horse clips"),
cavalry.md (rider/horse pairing) and d10-chariots-and-mounts.md. Written before the code. Untested in game.

## 1. The problem
A layperson's horsemen (or chariot team) can wear their own horse model now, but every horse still moves with CA's
clips. They want a prouder walk, a bigger rear in the charge. Mixamo has no horses, and a horse clip is tied to more
than itself: the rider's clip carries the horse's path and length frame for frame (rider walk 2001 with horse walk 42,
gallop 2008 with 54, charge 2015 with 128 ...; alternatives pair in row order), and a chariot follows its team.
So a horse clip of ours must keep, per slot, CA's length and CA's root path (the animroot track); only the body moves.

## 2. What is measured here (and what is not)
- hr1_warhorse (84 rows) and hr1_warhorse_draught (47 rows) read from the animpack in ca_samples: slots, CA clip per
  row, alternatives (walk 42 = hr1_walk_01 + hr1_sandstorm_walk_01; trot 43; canter 53; gallop 54; charge 128 (the
  gallop clips); stand 1 (+5, 6, 8, 9, 1263, 1598, 2304 replay hr1_stand_01); idles 32-36; combat idles 482-486;
  attacks 505-511; jumping attack 530-532; deaths 230-261). Rows 0 and 2 name the skeleton file itself (2: the
  persistent tail/face metadata). The draught table has no trot and one attack (505, hr1_draught_attack_01).
- **No CA horse clip is on this machine** (ca_samples has only humanoid01, incl. 7 rider clips; ca_real has
  horse01.anim, the skeleton). CA's horse clip lengths are taken equal to the paired rider clips (walk 1.30 s, trot 0.80,
  canter/gallop/charge 0.70, jumping attack 1.90). Tests use synthetic clips built on the real horse01 bind pose.

## 3. What is built
**Add-on (new core/horse_clip.py + horse_anim_ui.py; one more "Who moves" choice).**
- **Import CA Horse Clip** (Animation panel, shown on the horse rig): pick a horse01 .anim (the editor's copies, or
  any horse01 clip). It becomes an action on Add Pharaoh Horse Rig's rig (every frame keyed, read with horse01's own
  bind pose), the scene's frame range is set to it, Who moves becomes **Horse**, and the action remembers where it
  came from: CA's clip name, frame count, and its animroot on every frame.
- Edit it as any action (keys on the neck, the hips, the legs).
- **Export Pharaoh Animation with Who moves: Horse** writes a horse01 clip (all 99 bones, every frame, 20 fps) to the
  clip set and clips.json (role walk/trot/canter/gallop/charge/attack/jump attack/stand/idle from the name or CA's
  source, `"skeleton": "horse01"`, `"horse": {source, seconds, frames, kept_path}`). For an action imported from CA's
  clip it keeps CA's length and animroot on every frame; **refused in plain words** if its frame range was changed
  ("riders and chariots are paired with it frame for frame"). Horse on the soldier rig, or Foot/Chariot/Rider on the
  horse rig, is refused too; Batch Retarget refuses Horse (Mixamo has no horses).
- **Retarget from another quadruped (designed, built as a first pass):** a quadruped name/shape pass in the spirit of
  D7's matcher maps a source rig's pelvis, spine/neck chain, head, tail and the four legs (front/hind by height along
  the body, left/right by side) onto horse01's named bones; **Retarget Quadruped Clip** copies each matched bone's
  rotation change from its rest pose (world space), the hips' travel scaled by hip height, onto the horse rig. The
  clip then exports as Horse without a CA source; the editor fits it to CA's slot (below).

**Editor (new phar_scan/unit_horse_anim.py; small hooks in editor.py/editor.html).** In "Rider and horse" / "Chariot
and crew": **Horse clips: CA's / my clips folder** with **Use my clips** (fills the horse's actions by role:
stand, idle, walk, trot, canter, gallop, charge, attack, jump attack). Spec `horse_anim: {clips, slots}`. The build:
- the unit's horse table `<key>_horse`: a copy of CA's (hr1_warhorse or hr1_warhorse_draught) with your clips in
  the chosen slots, its .frg and .bin entry in the mod's animpack, a battle_animations_table row;
- each of your clips is **fitted to the CA clip of each row it replaces**: CA's frame count (stretched in time, a loop
  stays a loop) and CA's animroot on every frame; CA's timing files kept as they are (the length is CA's). CA's count
  and order of alternatives is kept (one clip fills every alternative of a slot, or one clip per alternative);
- the mounts row `<key>_horse` (unit_horse's, or a new copy of CA's) names that table; land_units.mount points at it;
- horsemen: the rider's table must name its horse's table (the .bin mount column), so the unit's rider table (its own,
  or a plain copy of CA's under the unit's key, clips unchanged) names `<key>_horse`. Rider clips stay CA's or the
  user's, seated by cavalry.md's rules on CA's rider clip of the paired slot: both sides keep CA's length and path.
- **Refused in plain words:** foot units and camels/oxen; a clip that moves another skeleton; rows 0/2 (the skeleton
  itself) and deaths (the rider falls with CA's horse fall); a clip that would play more than 1.5 times faster or slower
  than CA's in its slot ("changing a clip's length on a paired slot can't work: the rider's clip ..."); a slot with
  n alternatives given neither 1 nor n clips; a key already taken.
- **Copy CA's horse for Blender** also copies, read-only, one CA horse clip per role (stand, idle, walk, trot, canter,
  gallop, charge, attack, jump attack) into `clips/` and lists them in parts.json, for Import CA Horse Clip.

## 4. How it is checked
- **phar_scan/test_horse_anim.py** (fakes over ca_samples' real tables + synthetic CA horse clips): table copied,
  slots replaced, lengths and animroot equal CA's per row (< 1 mm), alternatives kept, mounts/land/rider-table mount
  pointed, CA rows unchanged, every refusal, Copy CA's horse copies clips.
- **Kit check 41**: on the built-in horse rig a synthetic CA walk imports and exports unchanged (16-bit rounding);
  an edited neck exports with CA's length and animroot exactly; a changed frame range and Horse on the soldier rig are
  refused; clips.json says horse01; the quadruped matcher finds the legs of a test quadruped and a retargeted clip
  exports; a Foot export of a soldier clip is unchanged.
- **In game (next PC check):** see the report: real CA horse clips round-trip; horsemen and chariots with an edited
  walk/gallop/charge stay in step with riders and the chariot.

## 5. Size and risks
M. Risks: (1) the game might pair rider and horse by the rider table's mount name AND something else (kept: CA's
counts, order, lengths, paths); (2) CA's horse clips may store fewer bones or static tracks: our clips write all 99
every frame (as the add-on's soldier clips do); (3) no real CA horse clip has been read yet: bone tracks CA leaves
static, and its exact lengths, are assumptions until the PC check.
