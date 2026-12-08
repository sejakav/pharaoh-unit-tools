# D6 missile units, parts P0 and P1: what this round builds

*Written by a separate AI (Claude, builder "missile"), 8 Dec 2026. The full design, approved by the user, is
[d6-missile-units.md](d6-missile-units.md); this note says which part of it is built now. P2 (the bow string and
sling cord prop clips, Join clips) and P3 (moving fire, the stand/aim transitions with your own clips) are not.*

## The problem, in short
A shooter's firing clip tells the game when the arrow, stone or javelin leaves (FIRE_POS time), where it leaves from
(FIRE_POS position) and when the one in the hand is hidden or docked. Today the editor reads those timing files but
does not move them onto your clip, and section 10 lists the aim and fire actions under "Standing" and "Everything else".

## P0: reading the timing files, and finding the shooting actions
- `phar_scan/anim_meta.py`: the field layouts of FIRE_POS, ANIMATED_PROP / PROP v12 (Pharaoh's two bools), SPLICE v12,
  WEAPON_ON v15 and DOCK_EQPT v11 ('iffb'); the DOCK_EQPT v15 layout already there is reused. A `decode()` for tests.
  Every one of CA's 16,418 timing files must still read and write back byte for byte (`test_anim_timing.py`).
- Section 10 gets a **Shooting** category: aim (1880, low/high 1879/1881), aim to ready (1883), ready to aim (1886),
  fire (1889, 1888/1890), fire while moving (1898), and the stand / combat-ready transitions of the shooting stance
  (1801-1808), with plain labels. They are no longer listed under Standing or Idles.
- Guidance in section 10: to make a missile unit, copy one of CA's missile units (archers, slingers, javelin men); its
  table already has every shooting action, so your walk, run and melee clips can be used and CA's shooting kept.

## P1: your own fire and aim clips
- **Add-on.** "Mark Release Here" beside Mark Impact puts a RELEASE marker. Without one, the export guesses the release:
  the right hand's fastest frame, nudged by weapon (bow -0.05 s, sling +0.04 s, javelin +0.06 s; within 0.02 s on CA's
  clips). Clips named fire / shoot / throw / recoil / release get the role `fire`, aim / overdraw / draw arrow `aim`.
  clips.json gets `release`, `release_how`, `missile` (bow, sling or javelin), `release_hand` and `release_point` (that
  hand against the root at release). Two weapon sets with the measured grips: **Bow** (bow be_prop_3 in the left hand,
  arrow be_prop_4 at the right-hand nock) and **Javelin + Shield** (javelin be_prop_5 in the right hand, shield as the
  Mixamo shield set). Existing sets are unchanged.
- **Editor.** When your clip replaces a CA clip whose timing file has a FIRE_POS, the timing files are retimed on the
  release (CA's FIRE_POS time to your `release`) instead of on a blow; WEAPON_ON, the dock windows and the keys inside
  DOCK_EQPT v15 move with it. FIRE_POS goes to your release moment and its place is recomputed: bows and javelins keep
  CA's offset from the launch hand (bow hand, throwing hand) at your hand; slings keep CA's point moved with the root.
  A clip with no release is stretched evenly, with a note. Use my clips puts `fire` clips in the fire actions and
  `aim` clips in the aim loop.

## What a layperson sees
In Blender: a Mark Release Here button and two more Weapon choices (Bow; Javelin + Shield); the export reports when the
arrow leaves. In the editor: a Shooting group in section 10, a hint to copy a CA missile unit, and Use my clips filling
the fire and aim actions; a note when a fire clip had no release.

## How it is checked
- Kit check 27 (add-on): Mark Release and the guess reach clips.json with role, missile kind and the hand point (the
  hand point equals Blender's own pose of the hand); the bow set puts the bow and arrow at the measured grips; with
  CA_ANIMS_DIR set, the guess on CA's bow fire clip lands within 0.05 s of CA's FIRE_POS.
- `phar_scan/test_anim_timing.py` (pure Python): all CA timing files round-trip with the new layouts; CA's bow fire
  timing file onto another bow clip (FIRE_POS on the release, WEAPON_ON ends within a frame of it, DOCK keys moved,
  FIRE_POS within 15 cm of CA's own on that clip); sling root rule exact; the Shooting category and Use my clips.
- In game (the user): a unit with a Mixamo bow clip shoots at the release frame from the bow.
