# D6 round 5 ("missile3"): fire while moving, your own shooting-stance transitions, Join Clips, sling cords

*Written by a separate AI (Claude, builder "missile3"), 8 Dec 2026. Addendum to [d6-missile-units.md](d6-missile-units.md)
(approved), [missile.md](missile.md) (P0/P1) and [missile2.md](missile2.md) (presets, checks, prop clips). This is
part P3 of D6, plus Join Clips (P2) and the sling cords following your hand (left over from missile2).*

## The problem
Three of a missile unit's action groups still always play CA's clips, even when the user made their own: fire while
moving (slot 1898), and the moves into and out of the shooting stance (1801-1804, 1807, 1808). Today a fire clip whose
root travels faster than 0.5 m/s loses its role and Use my clips leaves it out, and an "aim start" clip counts as an aim
loop. Mixamo-style bows also come as separate draw, aim and release clips, while the game wants one fire clip.

## What was measured (CA's clips and tables, pure Python over /home/claude/ca_samples)
- **CA's fire-while-moving clips do not travel and do not walk.** hu1_hippo_bow_moving_fire_fwd_01 (1.30 s),
  sws_javelin_throw_moving_fwd_001 (2.40 s) and hu1_2hsp_moving_throw_stick_01 (1.50 s): the animroot stays at 0.00 m
  and both feet stay frozen (bow: the right foot stays raised 0.26 m, mid-stride, the whole clip). Only the spine, arms,
  head, props and cape move. So the game must lay the clip's upper body over the walk. A user's walking fire clip should
  therefore go in **with its root held in place**. Its legs are left as they are, on the assumption the game ignores
  them. Their timing files have the same FIRE_POS, WEAPON_ON and DOCK tags as a standing fire (bow 0.39 s of 1.30 s), so
  the standing fire's release retime applies unchanged.
- **Slot names** (AssetEditor's Troy list, offset +476 here), confirmed by CA's clip names in 6 missile tables:
  - 1801 STAND_TO_SHOOT_STAND, 1804 COMBAT_READY_TO_SHOOT_STAND, 1808 COMBAT_READY_TO_SHOOT_READY: **into** the stance.
  - 1802 SHOOT_STAND_TO_STAND, 1803 SHOOT_STAND_TO_COMBAT_READY, 1807 SHOOT_READY_TO_COMBAT_READY: **out of** it.
  - (In 19 javelin tables CA put a combat-idle-to-shoot-stand clip in 1807. The game's name for the slot is used.)
  - Their timing files hold the weapon swap (WEAPON_ON, DOCK keys), which the editor already retimes evenly.

## What is built
1. **Fire while moving.**
   - *Add-on* (core/missile.py, one line in anim_export.write_clips_list): a fire clip whose root travels forward
     faster than 0.5 m/s now gets the role **moving fire** instead of none. So does a clip named like "moving fire",
     "walking shoot" or "throw moving". Its release (marked or guessed), loop and shot-line checks are written as for a
     standing fire. A fire or aim clip that travels backwards or sideways still gets no role.
   - *Editor* (unit_missile.py): Use my clips puts moving fire clips into 1898. A clip placed in 1898 that travels gets
     its root held at its first frame (written as `<clip>_slot1898.anim`, with a note). Its timing files are fitted to
     the release exactly like the standing fire.
2. **Your transitions.** New roles **aim start** (aim_start, start_aim, stand_to_aim, idle_to_aim, to_shoot_stand,
   equip_bow ...) and **aim end** (aim_end, end_aim, aim_to_stand, aim_to_idle, shoot_stand_to, disarm_bow ...), checked
   before fire and aim. Use my clips puts aim start into 1801, 1804 and 1808 and aim end into 1802, 1803 and 1807. CA's
   1883 / 1886 (shoot ready <-> aim) stay as they are. In those clips the arrow or javelin is shown and hidden on CA's
   timing (D1 docks it in the hand only outside them), as for fire and aim. The editor's role chooser offers these
   clips in the Shooting actions.
3. **Join Clips** (add-on, new join_ui.py, in "2. Animation" under Mark Release):
   - Pick up to three actions on the TW rig: **Draw**, **Aim (hold)** and **Release** (Release is required; the others
     are optional), then press **Join into Fire Clip**.
   - The clips are put end to end with a 4-frame (0.2 s) cross-fade at each seam, as a new action `<release>_fire`.
   - The release clip's RELEASE marker is carried over to the joined clip. If it has none, the release is guessed on
     the release clip alone (a guess over the joined clip could pick the draw instead).
   - **Start at full draw** (on by default) turns the order into release, draw, aim. The clip then starts and ends at
     full draw, like CA's fire clips (released at 13-30%), so it loops after the aim action without a jump. Off: draw,
     aim, release, as picked.
   - The report gives the length, the release time and the loop gap (the missile2 loop check).
4. **Sling cords follow your hand** (editor, unit_missile.prop_clips). A prop clip in the soldier's own space
   (ANIMATED_PROP BoneId -1 or 0: CA's slings; bows hang on the bow bone, 4, and are left alone) is time-warped as
   before. Then each top-level prop bone is also moved by your right hand's offset from CA's right hand (both measured
   against the root) at the matching moment. The cords keep CA's swing around the hand but sit at your hand. Only the
   position is moved, not turned, because a Mixamo grip can turn the hand differently from CA's. The stone still leaves
   from CA's sling point moved with the root (exact on CA's own clips).

## What a layperson sees
- In Blender: walking fire clips listed as "moving fire" in the batch report (no longer "no role"), clips named aim
  start / aim end listed as such, and a small **Join Clips** box (Draw / Aim / Release, Start at full draw, Join into
  Fire Clip).
- In the editor: Use my clips filling "fire while moving" and the shooting-stance transitions, a note when a walking fire
  clip was held in place, and the sling cords at the soldier's own hand.

## How it is checked
- `phar_scan/test_anim_timing.py`:
  - 15: a CA standing fire with a 1.2 m/s root walk added goes into 1898 through `_own_rows`. The root is held, FIRE_POS
    lands on the release within 15 cm of the bow-hand rule, and there is a note.
  - 16: Use my clips on the bow, sling and javelin tables puts the moving fire, aim start and aim end clips in
    1898 / 1801, 1804, 1808 / 1802, 1803, 1807.
  - 17: the sling prop follows the hand, keeping CA's prop-to-hand offset at your release within 1 mm.
- Kit check 36 (Blender):
  - role_of on the new names, and a fire clip walking forward getting moving fire with a release;
  - Join Clips on three made-up actions: the length, the marker carried to the right frame, the seams continuous, and
    the start at full draw;
  - with CA_ANIMS_DIR, the release guess on CA's moving fire clip.
- In game (the user):
  - an archer unit marching with fire-at-will: your moving fire clip plays on the upper body over the walk, and the
    arrow leaves at your release;
  - entering and leaving the shooting stance plays your aim start / aim end;
  - a slinger's cords stay in the hand;
  - a joined fire clip loops after the aim without a jump.

## Risks / open questions
- That the game takes only the upper body of 1898 is inferred from CA's frozen legs. If it plays the whole body, the
  legs of a walking clip would move in place: better than CA's frozen stride, but worth a look.
- An "aim start" clip that ends at full draw goes into STAND_TO_SHOOT_STAND, after which the game plays CA's
  shoot-ready-to-aim (1886) from CA's pose, so a short blend may show. Putting aim start into 1886 as well is a one-line
  change if the user prefers it.
- The cord follow moves position only. A throw whose hand turns very differently from CA's could leave the cords
  angled oddly.
