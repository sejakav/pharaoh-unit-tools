# D6 Bows, slings and javelins (missile units): design

Agent d6 (a separate AI, Claude), 8 Dec 2026. This is design only. Prototypes are in /home/claude/agents/d6/ (listed at the end).

## 1. The problem
A layperson can already give a foot soldier their own melee clips. The editor copies the CA timing files and retimes them around one blow (IMPACT_POS). A shooter is harder, because the game reads three things from the firing clip. The first is the moment the projectile leaves (FIRE_POS time). The second is where it leaves from (the FIRE_POS position). The third is when the arrow, stone or javelin in the hand is shown, docked or hidden. The bow and the sling also carry an animated prop: a separate .anim for the bow string, or for the sling cords. That prop's timing is locked to CA's body clip. If someone drops in a Mixamo "shoot" clip with CA's timing left as it is, the arrow leaves at CA's moment from CA's spot, and the string snaps at the wrong time. With no timing at all, the soldier never shoots.

## 2. What was measured
**Tables** (unit_anim.Tables on animation_tables.animpack; 178 tables). Slot names come from AssetEditor's Troy list with local offsets (+56 near 450, +477 to +479 near 1800). Each name matches the CA clip names in that slot. The missile slots are new compared with hu1_basic_sword_and_shield:

| slot (inferred name) | bow: hu1_basic_sword_and_longbow (791 slots) | sling: hu1_basic_sword_and_sling (798) | javelin: hu1_basic_sword_and_shield_javelin (855) |
|---|---|---|---|
| 1880 AIM_LEVEL (loop) | aim, 1 clip | sling aim, 1 | missile aim, 1 |
| 1883 AIM_LEVEL_TO_SHOOT_READY | aim to stand, 1 | aim to sling, 1 | aim to stand, 1 |
| 1886 SHOOT_READY_TO_AIM_LEVEL | stand to aim, 1 | sling to sling aim, 1 | stand to aim, 1 |
| 1889 FIRE_LEVEL | aim fire stand, 1 | fire to sling, **2** | missile fire 03, 1 |
| 1898 MOVING_FIRE_FORWARD_LEVEL | moving fire fwd, 1 | none | moving, 1 |
| 1801-1804, 1807-1808 stand/shoot-stand/combat-ready transitions | 6 bow clips | jav clips | metas only |
| others | 479 DOCK_EQUIPMENT_LEFT_WAIST = bow aim pose; 1582/1583 multiple-shot abilities | 479 = sling dock pose | 1300 THROW_TORCH, 1839 step back |

- The LOW and HIGH variants (1879/1881, 1888/1890) appear only in hu1_giant_axe_and_bow and on the crocodile. **The game does not aim with separate elevation clips.** There are no aim-related turning tags either. The javelin aim loop adds one additive SPLICE pose (hu1_jav_missile_aim_pose_01, weight 1). Aim therefore comes from the animation alone, with the whole unit turning to face the target.
- The weapon-bone masks in the fragment rows differ by weapon: bow 18, sling 6, javelin 38 (melee 10/14/15). The editor already copies the template row's mask unchanged, so nothing new is needed there.

**Timing tags.** These were read with my anim_meta copy, which adds the layouts for FIRE_POS, ANIMATED_PROP (Pharaoh has 2 bools), SPLICE v12, WEAPON_ON v15 and DOCK_EQPT v15. DOCK_EQPT v15 is variable-length: it holds a list of 32-byte keys, each starting with a time. Times below are given as a share of the clip length.

| clip (length) | FIRE_POS | projectile in hand | other |
|---|---|---|---|
| bow stand fire, archer (2.00 s) | 0.260 s **13%** | WEAPON_ON prop 5 (arrow): 0-0.262, then 1.105-2.0 (the reload, 55%) | ANIMATED_PROP: bow model plus its own clip (longbow01/...); DOCK_EQPT_LHAND prop 4 (bow) and LWAIST prop 2 (sword) for the whole clip; snd Weapon_Bow_Release at 0.000 |
| bow moving fire (1.30 s) | 0.393 s **30%** | WEAPON_ON 0-0.373; DOCK_EQPT_RHAND prop 5 0-0.300 | RHAND_POSE opens at 0.68 s |
| sling fire 1 / 2 (3.60 / 3.30 s) | 1.604 / 1.380 s **45% / 42%** | none visible | ANIMATED_PROP: sling model with a 12-bone cord skeleton, BoneId -1, attach "bind pose" (model space); swing sounds at 0.41, 0.93 and 1.18 s |
| javelin fire 03 (about 2.2 s) | 0.648 s **about 29%** | WEAPON_ON prop 6 and DOCK_EQPT_RHAND 6: 0-0.64/0.66, then 1.458-2.2 | TRANSFORM rotates the javelin 0.596-0.647 s |
| stick throw, moving (1.50 s) | 0.739 s **49%** | WEAPON_ON and DOCK_RHAND 0.266-0.734/0.735 | DOCK_EQPT_LHAND with 6 time keys |

- In every clip, FIRE_POS falls within 0.02 s of the moment the in-hand projectile is hidden or undocked.
- Across all 9,902 CA .anm.meta/.meta files there are 247 FIRE_POS entries. Medians (x, y up, z forward, in metres from animroot): bow 40 entries (0.26, 1.51, 0.78), javelins 33 entries (0.09, 1.74, 0.90), sling 7 entries (0.00, 1.37, 1.82).
- FIRE_POS against the hands at release (forward kinematics from the .anim with tw_anim, in measure.py):
  - Bow: 17 and 19 cm above the **bow (left) hand**, where the arrow rests.
  - Sling: 71-85 cm beyond the right hand, at the pouch. CA uses the same point (0, 1.37, 1.82) in both sling clips.
  - Stick: 33 cm ahead of and above the throwing hand.
- **Release can be guessed reliably.** The right hand's fastest frame lands 0.03-0.07 s from FIRE_POS on all 5 clips: just after release for bows, just before for throws. With a per-weapon nudge of -0.05, +0.04 or +0.06 s, the guess is within 0.02 s (under half a frame) on the 4 clips in proto.py. The nudge was tuned on these same clips and still needs checking on other clips.

**Weapon bones** (grips in the hand's frame, game axes; grips.py):
- **Bow = be_prop_3, fixed in the left hand.** t (0.0903, -0.0003, -0.0217), q (-0.501, -0.499, 0.499, 0.501). The spread is 0.04 cm across 3 clips.
- **Arrow = be_prop_4, nocked to the right hand.** t (0.1236, 0.0291, 0.0313), q (1, 0, 0, 0), spread 0.2 cm. After release the clip flies it about 15 m forward while WEAPON_ON hides it, then brings it back for the reload.
- **Javelin = be_prop_5** in the right hand: t (0.120, 0.213, 0.001), spread 1.4 cm / 5°.
- **Shield = be_prop_2**, with the same grip as the sword-and-shield clips.
- The sling has no bone in the hand. Its cords are the ANIMATED_PROP.
- The dock tags' prop id N matches be_prop_(N-1) in every case (bow 4, javelin and sling 6, shield 3, sword at the waist 2).
- The bow string is not on the humanoid skeleton. It lives in the bow prop's own clip.

**Side finding (a real bug today).** anim_meta's ('DOCK_EQPT_*', 11) layout 'ifff' makes **282 CA timing files unreadable**, so `unit_anim._timing` raises an error for those clips. Changing the layout to 'iffb' (AssetEditor's Troy layout) fixes it. With that fix and my additions, **all 16,418 CA timing files read and write back byte-identical**.

## 3. Proposed design
**Add-on** (core/anim_export.py, __init__.py, profiles):
- **"Mark Release Here"** button next to Mark Impact. It sets a pose marker RELEASE. Without a marker, the release is guessed from the right hand's fastest frame plus the weapon nudge.
- The export writes `release`, `release_how`, `weapon` (bow / sling / javelin) and the new roles `fire` / `aim` into clips.json. ROLES gains ("fire": fire, shoot, throw, recoil, release) and ("aim": aim, draw, overdraw), placed before "stand".
- **Weapon sets "Pharaoh: bow" and "Pharaoh: javelin + shield"** with the grips above:
  - bow on be_prop_3 in the left hand; arrow on be_prop_4 at the right-hand nock; sword resting at the waist;
  - javelin on be_prop_5.
  - The sling needs no hand bone, because the dock tags place it.
- **Checks on a fire clip:**
  - First and last frames within 5 cm at the hands. The fire clip loops with the aim clip.
  - The shot line (right hand to left hand at release) within 20° of +z. If not, a **"Face the shot forward"** option turns the root about y. Mixamo archers can stand side-on.
- Phase 2: **"Join clips"**, which builds one fire loop from Mixamo's recoil clip followed by its draw-arrow clip. CA's fire loop starts at full draw, releases at 13-30%, reloads, and ends at full draw.

**Editor** (anim_meta.py, unit_anim.py):
- FIELDS: the v11 fix plus the missile layouts and `decode()`, taken from my copy.
- In `_timing`: if the CA timing file has a FIRE_POS, anchor the retime on **CA's FIRE_POS time and your `release`** instead of the impact (missile_retime.py). The WEAPON_ON and DOCK ends then land on the release automatically.
- **Also move the key times inside DOCK_EQPT v15.** Today's retime skips them for melee clips too.
- FIRE_POS position:
  - **bow and javelin:** your launch hand at release plus CA's offset from its launch hand;
  - **sling:** CA's point, moved with the root (the current `_move_impact` rule), because CA uses a constant there.
- Clips with no release get an even stretch and a note telling the user to use Mark Release.
- Phase 2, **ANIMATED_PROP:** time-warp the prop's own .anim with the same release map (prop_warp.py), store it under the unit's folder and point AnimationName at it. The sling cords also need re-parenting onto your right hand, because the prop is in model space.
- UI: CATEGORY_ORDER gets fire, aim and throw before stand, and a new "Shooting" category. Today "aim to stand" would be listed under Standing. The default is to keep CA's missile clips unless the user picks their own fire clip.

**Defaults and Mixamo.** A layperson starts from a CA missile unit's table: basic_sword_and_longbow, _and_sling, or _and_shield_javelin. This already works today through B0/B1, with Mixamo clips used only for walking and melee.
- For their own bow clips, Mixamo's longbow set is the source (draw arrow, aim/overdraw, aim recoil, aim walk; names from memory, not checked). It holds the bow in the left hand like CA and aims level, which matches AIM_LEVEL and FIRE_LEVEL.
- Javelins can use Mixamo's overhand throw clips.
- Mixamo has no sling clip, so slingers should keep CA's clips.

**Checks.**
- Kit check A: retime CA's bow fire timing file onto another clip. Every time should map as expected, WEAPON_ON should end within 1 frame of FIRE_POS, FIRE_POS should sit within 15 cm of the launch hand plus offset, and the bytes should round-trip.
- Kit check B: all CA timing files read and round-trip.
- In game: a Mixamo-archer unit. The arrow should leave from the bow at the release frame, the arrow in the hand should vanish then and reappear at the reload, and the loop should show no pop between aim and fire. Then a javelin unit.

## 4. Size, phases, risks
**L overall**, in phases:
- **P0 (S):** the anim_meta v11 fix, the Shooting category, and the "use a CA missile table" guidance.
- **P1 (M):** Mark Release, guess and roles; the editor's FIRE_POS and DOCK-key retime; bow and javelin weapon sets; fire-loop and shot-line checks. The bow string stays on CA's timing.
- **P2 (M):** the prop-clip time-warp and sling cord re-parenting; Join clips.
- **P3 (S):** moving fire and the transitions.

**Prototype numbers:**
- Predicting one CA bow clip's FIRE_POS from the other bow clip: **11 cm off with the hand rule, 29 cm off with the root rule.** For the sling the root rule is exact (0 cm) and the hand rule is 22 cm off.
- The round trip of CA's bow file onto the 1.30 s clip: every time is as mapped. FIRE_POS moves from 0.260 s to 0.375 s and from (0.05, 1.74, 0.39) to (0.18, 1.70, 0.51).
- The sling prop clip warps 2.3 s to 3.0 s with its release frame landing to within 0.00 mm.

**Risks / open questions:**
- **ANIMATED_PROP overrides the unit's bow model during firing** (OverrideProp) with CA's bow model. A custom bow mesh would show only outside the fire clips unless it is rigged to CA's bow skeleton. That skeleton is not in the samples.
- Phase 1 leaves the string and cords out of sync with the body.
- The slot names are inferred, and the meanings of OverrideProp and the weapon-bone mask are unresolved.
- CA's bow release sound sits at 0.000 s. Whether the game triggers the release sound and the reload from the clip, or from the unit's reload stat, can only be learned in game.
- Mixamo clip names and stances were not verified, because no downloads were allowed.

**Files** (/home/claude/agents/d6/):
- Scripts: anim_meta.py (my copy: v11 fix, missile layouts, decode), missile_retime.py, proto.py, prop_warp.py, measure.py, grips.py, scan.py, slots2-4.py, tables.py, fk.py, traj.py, props.py, dump2.py.
- Outputs: out_bow_retimed.meta, out_sling_prop_warped.anim.
- unit_creator.py is a stub used only so unit_anim can be imported.
