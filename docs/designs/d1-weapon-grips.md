# D1: Grips for more melee weapons (design, round 2)

*Written by a separate AI (d1), 8 Dec 2026. Design only: nothing in the add-on was changed.*

## 1. The problem
Today the add-on knows how CA holds a sword with a shield (and WH3's two-handed hammer). Someone making a spearman,
an axeman or a two-handed spearman from Mixamo clips has no matching weapon set. They would pick the sword set, which
works for one-handed weapons by luck. For two-handed weapons it puts the weapon bone on the wrong bone (be_prop_1
instead of be_prop_0) and at the wrong place along the shaft, so a reused CA spear mesh sits 46 cm off. A fixed
right-hand grip also misses the left hand by up to 30 cm. Our clips' timing files also copy CA's weapon docking without
checking it against the weapon, so in game the weapon could jump to the other hand in the middle of a swing.

## 2. What I measured (CA samples, 218 clips plus 9,902 timing files; scripts in `scripts/`)
**How I measured.** I posed each clip in pure Python (`gripmeasure.py`: tw_anim plus the bind pose). For every frame
where the clip's own timing file docks a weapon bone in a hand, I took that bone's transform in the hand's frame. The
spread is the largest distance from the mean, in cm and degrees. My check gives the existing sword grip again
(0.0933, 0.0001, 0.0354 / q -0.5,-0.5,0.5,0.5) to 0.01 cm.

**Dock ids are 1-based:** `DOCK_EQPT_* prop N` docks `be_prop_(N-1)`. This holds in every folder: the sword-and-shield
RHAND id 2 is be_prop_1 (0.01 cm in the right hand), and the 2-handed-axe RHAND/LHAND id 1 is be_prop_0. Docking
be_prop_N instead gives 25 to 240 cm spreads. AssetEditor's comment says 0-based, which is wrong for Pharaoh. The
animation tables' weapon-bone mask uses bit i for be_prop_i.

Grips are in game .anim axes, in the hand's frame. Weapon +X is the tip or head; this is confirmed by thrusts, where +X
points 0.95 to 0.97 forward. "Fist" is where the shaft crosses the fist.

| Weapon (CA folder) | Bone, hand | Grip t (m) | q_xyzw | Carry spread (stand/walk/run) | Attacks |
|---|---|---|---|---|---|
| sword + shield (reference) | be_prop_1, R | 0.09327, 0.00009, 0.03541 | -0.5, -0.5, 0.5, 0.5 | 5 clips, 285 frames: 0.03 cm, 0.0° | pivots in the fist: 1.3 cm, 51° (p95) |
| shield (all one-hand sets) | be_prop_2, L | 0.01425, -0.00001, 0.05162 | 0.705278, 0.050966, -0.053824, 0.705045 | 0.01 cm, 0.0° | 0.3 cm, 0.2° (sws); 4.8 cm, 3.6° (sps) |
| spear + shield | be_prop_1, R | **same as sword** | same | 7 docked clips, 352 frames: 5 at ≤ 0.2 cm, 0.1°; Achilles stand slides 9 cm, giant charge tilts 2.4° | Ajax: fixed 0.01 cm. Achilles flips overhand: 43 to 245 cm, 61 to 93° |
| one-hand spear, no shield (alt_sp) | be_prop_1, R | same as sword | same | 2 clips: 0.04 cm, 0.1° (p95) | (none sampled) |
| axe (one hand), shield optional | be_prop_1, R | same as sword | same | 10 clips, 218 frames: 0.05 cm, 7.5° max | head pivots in the fist: 0.4 cm, 39° (p95) |
| dual hammer | be_prop_1 R / be_prop_2 L | sword grip / shield grip | | | 1.1 cm, 0.7° / 0.5 cm, 0.4° |
| **two-handed spear** (2hsp) | be_prop_0, R | 0.09326, **0.46219**, 0.06300 | -0.487754, -0.511949, 0.487760, 0.511951 | 9 clips, 213 frames: 0.02 cm, 0.0° | right fist slides 32 to 37 cm along the shaft, left fist 77 to 111 cm |
| **two-handed axe/hammer** (2hh, 2hax basic) | be_prop_0, R | 0.07714, **-0.47026**, -0.02940 | -0.614346, -0.633246, 0.281732, 0.377102 | 6 clips: 0.02 cm, 0.0° (the same as wh3_two_handed) | handed to the **left** hand mid-swing; left grip ≈ (0.116, 0.092, -0.040), spread 6.5 cm, 58° (p95) |
| 2h axe, giant/cyclops variant | be_prop_0, R | 0.09327, -0.39352, 0.0354 | -0.5, -0.5, 0.5, 0.5 | 0.00 cm; a 35° tilt from the basic grip | |

All sets use the same 'rest' value: hand_right to be_prop_0 or be_prop_1, t (0.02579, -0.08052, 1.29447),
q (-0.184811, -0.948191, -0.053546, 0.252808). be_prop_2 to hand_left has the existing value.

**Every CA grip is the same fist.** Each weapon's shaft runs through the same point of the hand (right: 9.3, 0, 3.5 cm;
left: 9.0, -1.3, -3.4 cm in the hand's frame). The grips differ only by a **slide** along the shaft, which is where CA
puts the mesh origin: 0 for one-hand weapons, the bone origin 46.5 cm toward the tip for the 2h spear, and 46.7 cm
toward the butt for the 2h hammer. Some grips also add a tilt in the fist.

**Two-handed weapons.** In carry clips the hands are 57 cm apart (2hh: right fist +46.7 cm, left -10.7 cm along X,
with the head beyond the right fist) or 60 cm apart (2hsp: right fist -46.5 cm, left +13.4 cm, with the tip beyond
the left fist). In **every** frame, attacks included, CA's shaft passes within 1 to 2.8 cm of both fists. Meanwhile the
right fist slides up to 37 cm and the left up to 111 cm. A grip fixed in the right hand misses the left fist by
12 to 17 cm (median) and up to 31 cm in CA's own spear attacks.

**Spears.** The spear-and-shield grip does not slide in carry clips. The Ajax attack keeps the sword grip throughout
(underhand). The Achilles attacks re-grip the spear overhand: the bone jumps up to 2.45 m and turns 60 to 93° inside a
whole-clip RHAND dock.

**Docking (timing files)** and the animation tables' weapon-bone mask:

| Folder | DOCK_EQPT_RHAND | LHAND | BACK | LWAIST | Hand poses | Table mask |
|---|---|---|---|---|---|---|
| sword+shield | 2 (be_prop_1), 2,415 times | 3 (be_prop_2), 1,721 | 4, 1,225 | 2 (242) | GRIP (3) both | 6 / 14 / 15 |
| spear+shield | 2, 912 | 3, 766 | 4, 139 | (10) | GRIP both; RHAND 8 (custom 3) at blows | 6 / 14 |
| 2h spear | 1 (be_prop_0), 113, whole clip | 1 only in charge anticipation (11) | 3, 130 | | GRIP both; RHAND 8 at blows | 5 (be_prop_0, 2) |
| axe | 2, 167 | 3 (130) or 4 (64) | 4, 39 | | GRIP; giants CLENCH (2) | 15 / 14 |
| 2h axe / hammer | 1, whole clip in carry; **windows** in attacks | 1, **0.3 to 1.9 s windows, 0.1 s blends** | 3 | 2 | GRIP both | 7 |

Hand-pose ids come from AssetEditor's KnownPoseId: 0 RELAX, 1 FLAT, 2 CLENCH, 3 GRIP, 4 HALF_OPEN, 5 THUMB_GRIP,
6 to 9 CUSTOM.

**Bug found:** `anim_meta.FIELDS` gives DOCK_EQPT_* version 11 the layout 'ifff' (34 bytes, WH3). Pharaoh's v11 entries
are 31 bytes: prop id, blend in, blend out and **one byte** (AssetEditor's `_v11_Troy`). As a result, 282 of 9,902 CA
timing files fail `anim_meta.read`. Under step B2, a unit that replaces one of those clips stops with "could not read
the timing file" (for example spear/celebrate/hu1_sp_celebrate_02.anm.meta).

**Prototype (Mixamo to Leopard Guard).** I retargeted Mixamo's sword-and-shield idle, walk and slash FBX clips with the
new `pharaoh_spear_shield` set, using the unchanged add-on and my profile copy. On be_prop_1 I put a 2.2 m shaft with a
cone at +X. Across 9 frames the shaft passes **0.93 cm** (0.93 to 0.95) from the centroid of the Leopard Guard's
right-finger vertices. The tip stands up in idle and walk, as a resting spear should, and swings through the slash. CA's
own 2h-spear stand on the same unit passes 0.74 cm from the right fingers and 1.4 cm from the left ones. Its attack
measures about 7 cm, because the clip's own finger keys open; in game, RHAND_POSE GRIP closes them.
Renders: `renders/sheet.png`.

**Two-hand rule check (`twohand.py`), using CA's hands.** The rule aims +X through both fists, keeps CA's roll from the
right grip and CA's slide for the right fist. In CA carry clips it reproduces CA's bone to 0.7 to 0.9 cm and
0.6 to 1.0°. Both fists stay on the shaft in every frame, 0.0 cm by construction. In 2h-spear attacks the bone is within
8° (median) of CA's. For 2h axe/hammer attacks the roll differs by 33 to 58°, because CA rolls the head in the fist
while it changes hands. Averaging both fists' roll did not help.

**Hold detection, a Mixamo-like test.** I took the median distance of the left fist from the right-hand shaft, choosing
the better of the two weapon directions. It is ≤ 12 cm for all 6 CA two-handed clips tested and ≥ 25 cm for all 11 Mixamo
sword-and-shield clips and the 4 CA one-hand clips tested. A threshold of 20 cm separates them. The shield-face direction does
**not** separate CA from Mixamo holds: CA's own clips range from facing forward to facing down.

## 3. Proposed design
**Profile** (`profiles/skeletons/wh3_humanoid01.json`): the new sets are ready in `proposed/wh3_humanoid01.json`, each
with `measured_from` and a `docking` table:
`pharaoh_spear_shield`, `pharaoh_one_hand_axe` (axe, mace or club; shield optional), `pharaoh_two_handed_spear` and
`pharaoh_two_handed_axe` (axe, hammer or mace). The one-hand sets use the measured grip as is, plus the existing Mixamo
forearm shield rule (Mixamo's shield hold is the same whatever the right hand holds).

**core/weapon_sets.py** (new code about 150 lines; today's `resolve` ignores the new keys, so the sets already work as
fixed grips):
- `two_hand` rule (two-handed sets): every frame, aim the weapon's +X from the right fist through the left fist, keep
  CA's roll and slide, and put the origin at CA's slide. The rule has full weight when the fists are 15 to 110 cm apart
  and the aim is within 60° of the right fist's own axis. Otherwise it fades to the fixed right-hand grip, smoothed over
  0.15 s. So a hand that lets go never drags the weapon.
- Per-clip direction (no user choice). For spears, the tip goes beyond the fist that is ahead of the other over the
  clip. For axes and hammers, the head goes beyond the fist that is higher in the clip's first frames.
- `tip_flip` (spears): when the tip points backward at the clip's impact (forward < -0.3 and up < 0.3), or for most of a
  non-attack clip, turn the grip 180° about the fist. This covers Mixamo's overhand thrusts. CA does the same flip
  inside the Achilles clips.
- `resolve` returns these rules. `retargeter.retarget_action_to_tw_rig` calls `weapon_sets.pose_prop(pose_mats, rule)`
  in its weapon-bone loop instead of `pose_mats[hand] @ in_hand`.
- A batch note per clip in plain words. Examples: "walk: left hand off the spear 40% of the clip, spear kept in the right
  hand there"; "attack: spear held overhand, tip turned toward the blow"; "two-handed weapon chosen but the left hand
  never reaches it (median 45 cm): are these one-handed clips?"

**Unit editor timing files (`unit_anim._timing`, about 60 lines):**
- After copying and retiming the CA clip's timing file, make the docking match our clip, using the set's `docking`
  table. The main weapon gets DOCK_EQPT_RHAND for the whole clip, and the shield, if any, DOCK_EQPT_LHAND.
- Drop CA's LHAND hand-over windows, because our weapon follows the right hand.
- Set RHAND_POSE and LHAND_POSE to GRIP for the whole clip (two-handed and shield sets), keeping CA's custom pose at the
  blow.
- Set the row's weapon-bone mask from the set's bones.

**Fix:** in `anim_meta.FIELDS`, set DOCK_EQPT_RHAND/LHAND/BACK v11 to 'iff' plus a one-byte field (add a 'b' size).

**UI:** the retarget panel's "Weapon set" becomes **"Weapon"** with these plain choices: Sword or khopesh + shield
(default) / Spear + shield / Axe, mace or club / Two-handed spear / Two-handed axe, hammer or mace. Hold rules (two
hands, overhand, Mixamo shield) are picked from the clips and reported in the notes, never asked. The old set names stay
as hidden aliases.

**Checks:**
- Kit check "melee grips". For each new set on the bundled Mixamo clip, the shaft line stays within 2 cm of the right
  fist point in every frame. CA's 2hsp and 2hh carry clips run through `two_hand` reproduce CA's bone to within 1 cm and
  1.5°, with the left fist on the shaft (≤ 1 cm) whenever the weight is 1. Synthetic overhand frames trigger `tip_flip`.
  `anim_meta.read` reads all CA timing files.
- In game:
  - (a) **Docking test, run first.** Make a sword clip whose be_prop_1 is keyed 30 cm off the fist. Look at it with and
    without DOCK_EQPT_RHAND 2, to see whether docking overrides the clip's weapon track. CA animating spear flips inside
    whole-clip docks says it does not. If it does, the Mixamo-specific rules must be applied as dock-free clips.
  - (b) A Mixamo spearman (spear + shield): spear in the fist, tip toward the blow.
  - (c) A two-handed spear unit reusing a CA spear mesh: the mesh sits in both hands.

## 4. Size, risks, open questions
**Size M:** weapon_sets plus retargeter about 150 lines, unit_anim about 60, the anim_meta fix (S), the JSON, and one kit
check.

**Risks:**
- Whether docking overrides the weapon track (in-game test a).
- No Mixamo spear, great-sword or axe clips were available. The two-hand and overhand rules are tuned on CA clips and
  reasoning, not on Mixamo's two-hand packs.
- The 2h axe head's roll is not pinned down: CA itself varies 35 to 58° between clips.
- Giants and cyclopes use a different 2h grip (7 cm further down, no tilt). Not offered.
- A weapon mesh the user makes is placed by `grip_relocation`, so any grip works. Reusing a CA weapon mesh needs CA's
  slide, which the sets carry.

**Files** (in /home/claude/agents/d1/):
- design.md
- proposed/wh3_humanoid01.json
- pooled_grips.json, survey_spear_and_shield_spear.json
- scripts/:
  - gripmeasure.py, survey.py, pool.py, windows.py, windows_alt.py (grips)
  - metadump.py, clipmeta.py, tables.py (docking, masks)
  - shaft.py, twohand.py, twohand_roll.py (two-hand)
  - holdstats.py (detection)
  - proto_blender.py (prototype)
- renders/: sheet.png, zoom.png, 30 Workbench frames, proto_results.json
