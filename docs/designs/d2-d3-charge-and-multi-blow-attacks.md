# D2 Charge and jumping attacks, D3 Several blows in one attack — design (helper d23, a separate AI, 8 Dec 2026)

## 1. The problem
Today every attack clip a layperson makes is treated like CA's standing attack: the add-on takes off any travel and
guesses one blow. Mixamo's "sword and shield attack" is really a leaping charge attack (3.3 m forward). With the travel
taken off evenly, the soldier's feet slide 1.6 m. It still can't fill the slots meant for it, because the editor labels
CA's jumping and moving attacks (slots 525-533) as plain "attack". And a clip that swings twice gets only one blow:
CA's timing file is fitted around one moment, so the second swing has no hit, no whoosh and no hit sound.

## 2. What I measured
Animation tables (42 humanoid01 foot tables). The slot numbers are the same in every table:
- 128 is a charge clip (34 tables).
- 525-527 are moving attacks (31/26/21 tables).
- 530-533 are jumping attacks (33/31/16/2 tables).
- The editor's `action_label` turns all of 525-533 into "attack" because "moving" and "jumping" are not action words.

Root travel (animroot, tw_anim, 218 sample clips; `travel.py`, `profile.py`):

| kind | length | animroot | impact / IMPACT_POS (all timing files) |
|---|---|---|---|
| charge (20 sample clips) | 0.5-0.8 s, 0.6 typical | loops straight forward: 3.44 m per 0.6 s = 5.74 m/s (sws run 3.57, walk 1.51 m/s) | none; only docking and hand poses, foot sounds |
| jumping attack (25) | 1.1-2.1 s, 1.9 typical | starts at charge speed (about 5.7 m/s), slows to 0, **never returns**; net 2.5-4.4 m straight forward (sws/sps family 3.6-4.4 m; 3 axe clips hop in place, 0-1.2 m); 70-75 % of the travel is done by the impact; animroot never rises (the jump is in the pelvis) | 116 files: impact 0.41/0.65/0.80 s (10 %/median/90 %), IMPACT_POS 2.75/4.38/5.61 m ahead of the start, 1.0-2.9 m ahead of the root at the blow; IMPACT_SPEED 17 (16 for attacks) |
| moving attack (3 paris samples; sws metas share their IMPACT_POS) | 1.8-1.9 s | steps up to 1.37 m and returns to the start, or does not move | 103 files: impact 0.73/0.89/1.40 s, 0.90/1.43/2.22 m ahead |
| standing attack | 2.8 s (sws_attack_01) | steps 1.38 m and returns | 607 files: 0.60/0.85/1.15 s, 1.0/2.25/3.0 m |

- Apart from IMPACT_SPEED 17, jumping attacks have no tags of their own. SPLASH_ATTACK, EFFECT and CAMERA_SHAKE_POS
  are only in hero and giant clips, and B2 copies the slot's own CA file, so whatever the slot needs comes along.
- **Mixamo source** (FBX hips): 2.33 s, 3.49 m straight forward (sideways 0.004 m), starts from standing (about
  1.6 m/s), hips 0.83 m up at 0.9 s, travel done by 1.5 s. On the rig: 3.296 m, blow at 1.125 s, root 2.45 m forward
  at the blow.
- Feet sliding on that clip (`slide.py`, planted feet, metres in all / worst):

  | travel handling | slide (m) | worst (m/s) |
  |---|---|---|
  | **travel kept** | **0.30** | **0.61** |
  | scaled to CA's 4.42 m | 0.41 | 1.20 |
  | taken off evenly (today) | 1.57 | 1.95 |
  | taken off after the blow | 2.31 | 2.96 |
  | taken off after landing | 3.12 | 4.19 |

- IMPACT_POS when Mixamo's clip replaces hu1_aeneas_jumping_attack_01 (CA: 4.48 m): **3.55 m with the travel kept
  (inside CA's range), 2.00 m in place (below CA's 10 %)**.

How many blows (all 9,620 readable .anm.meta/.meta; `impacts.py`, `tags.py`):
- 6,822 have no IMPACT_POS, 2,792 have one and **6 have two** (4 distinct clips). None of Pharaoh's files has
  IMPACT_DIRECTION_POS.
- The two-blow clips:

  | clip | blows (s) | apart | where the two land |
  |---|---|---|---|
  | alt/switch sws_jumping_attack_03 | 0.694 / 1.726 | 1.03 s | the second 1.34 m nearer |
  | alt_sp_jumping_attack_02 | 0.43 / 1.70 | 1.27 s | same point |
  | sarpe_axe_attack_07 (a kick, then the axe) | 0.892 / 1.319 | 0.43 s | same point |
  | 2hh knockdown | both 0/0 | n/a | not blows |

- SPLASH_ATTACK appears twice in one file (giant_sps_jumping_attack_11: 1.285 / 2.044 s, beside a single IMPACT_POS).
- CA times each blow's sounds just before it: on sws_attack_01, Melee_Weapon_Whoosh is 0.13 s before the blow and
  Melee_Weapon_Hit_Primary 0.02 s before.

Blow guessing on the 55 sample attacks with CA impacts (`guess.py`, `guess_all.txt`):

| rule | median error | within 0.1 s | off by more than 0.25 s |
|---|---|---|---|
| today's (be_prop_1, first 80 %) | 0.056 s | 36/55 | 13 |
| the weapon's own prop bone (2-handed and spear clips carry it on be_prop_0, ajax on be_prop_2), first and last 0.1 s skipped | 0.041 s | 46/55 | 5 |

- The multi-blow guess (`sweep.py`) finds both blows of the two-blow clip: **0.375 / 1.575 s against CA's
  0.43 / 1.70 s**. It adds a false second blow on 1 of 54 one-blow clips (the flag "attack" 02).
- On Mixamo it finds 1 blow on the attack (1.125 s; its 0.425 s wind-up is rejected because the sword moves up and
  back) and 1 blow on the slash (0.575 s).

Side finding: 282 of 9,902 timing files fail `anim_meta.read`'s size check (DOCK_EQPT_* version 11 with 31-byte
bodies where 34 are expected), and `_timing` then stops the build. Retiming only touches bytes 4-12, so those entries
could be kept as they are instead of refused.

## 3. Design
**Add-on, `core/anim_export.py`**
- `impact_frames(action, bones, frames, start, weapon_bone)` replaces `impact_frame`. It returns a list:
  - Every pose marker whose name starts with IMPACT (Blender names copies IMPACT.001 and so on) is a blow. "IMPACT"
    is the main one, or the first if no marker has that exact name.
  - Without markers the blows are guessed (prototype `multi_guess`). The main blow is the fastest swing of the weapon
    set's own prop bone in the first 80 %, skipping the first and last 0.1 s.
  - Another fast swing counts as an extra blow when all of these hold: it is at least 65 % as fast as the main one,
    at least 0.5 s away from any other blow, the weapon slows below 30 % between the two, and it moves forward or
    down ((forward - up) / speed of at least 0.25).
- `export_action`: an attack whose root ends **at least 1.0 m forward** (at least 70 % along +z) is written twice:
  - `<name>_jump.anim`, travel kept, role `jump attack`;
  - `<name>.anim`, travel taken off as now, role `attack`. This keeps today's file and its B2 setups.
  - Travel is never scaled.
- A file name with jump, leap, lunge or charge attack also gives the role `jump attack`.
- `clips.json` keeps `impact` and `impact_root` (the main blow) for old editors and adds:
  - `impacts`: a list of seconds;
  - `impact_roots`: the root at each blow, for IMPACT_POS;
  - `main`: the main blow's index;
  - `travel_m`: the forward travel.
- New button **Guess Impacts** next to Mark Impact Here. It puts the guessed IMPACT and IMPACT.001 markers on the
  timeline so the user can see, drag or delete them.

**Editor, `unit_anim.py` and `anim_meta.py`**
- `Tables.actions`: a slot whose CA clip name holds "jumping" gets the category `jump attack` (new CATEGORIES entry
  "Charge attacks (jumping)"). One holding "moving" is labelled "moving attack" and stays in Attacks.
- Own clips are listed role-first as now, so `_jump` clips head slots 530-533 and in-place clips head the others.
- Notes the editor adds to the build log:
  - when a `jump attack` clip goes into a standing attack slot: "travels 3.3 m; use its in-place copy";
  - when an in-place clip goes into a jumping slot: "the soldier will not leap; the blow lands 2.0 m ahead where CA's
    lands 4.5 m".
- `anim_meta`, prototype in `d23/anim_meta.py`:
  - `impacts(m)`, `pair_blows`, `warp`, `retime_map` and `retime_blows` replace the one-impact `retime`.
  - Pairing when CA has m impacts and the clip has n blows:
    - m = n: the k-th impact goes with the k-th blow;
    - m = 1: CA's impact goes with the main blow;
    - otherwise an order-keeping match by place in the clip (seconds / length).
  - Times stretch **piecewise** through (0, 0), every paired (CA, yours) and the two lengths. 0/0 entries stay.
  - CA impacts with no partner are dropped.
  - A blow with no partner gets a copy of the nearest paired IMPACT_POS, and in the .snd.meta copies of that blow's
    Whoosh/Hit sounds from up to 0.35 s before it, shifted to it. Default on.
- `unit_anim._timing` moves every IMPACT_POS with `_move_impact`, each with its own pair of roots (CA's at CA's time,
  yours at your blow).

The defaults need no input. A layperson only drags or deletes markers if a guess looks wrong.

**Checks.**
- Kit check D2: retarget Mixamo's attack. Expect:
  - `_jump.anim` ends 3.3 m forward, role `jump attack`;
  - `.anim` ends at the start;
  - built against hu1_sws_jumping_attack_01, IMPACT_POS is between 2.75 and 5.61 m ahead.
- Kit check D3: give an action IMPACT and IMPACT.001 markers. Expect:
  - `clips.json` has 2 impacts;
  - retimed against hu1_sws_attack_01, the file has 2 IMPACT_POS and 2 whoosh/hit pairs;
  - retimed against alt_sp_jumping_attack_02 with 1 blow, it has 1 IMPACT_POS;
  - every file reads back byte-identical (prototype `retime_proto.py` does all of this; output in `out/`).
- In-game, a unit with the `_jump` clip in 530-531:
  - charge a line and watch the leap, whether it reaches the enemy, and the sound at the blow;
  - put a two-marker clip in a standing attack slot and see whether the enemy reacts and takes damage twice.

## 4. Size, risks, open questions
- Size: D2 **S-M** (add-on about 60 lines, editor about 30), D3 **M** (guess about 60 lines, anim_meta about 120,
  `_timing` about 20, button).
- Open questions:
  - Does the game deal damage at a second IMPACT_POS, or only play the hit? CA uses two only 6 times, so
    "every blow lands" may be cosmetic.
  - Does the jumping attack's root travel move the soldier the way CA's does? It should, since all of CA's jumping
    attacks travel.
- Risks:
  - Mixamo's leap starts from standing, while CA's start at charge speed, so there may be a stop before the leap (the
    table blends 0.2 s).
  - Its blow at 1.125 s is later than CA's 90 % (0.80 s).
  - The extra-blow guess was tuned on one real two-blow clip. A kick (sarpedon) isn't detected, so the user marks it.
  - Charge (slot 128) needs no new code (the role exists). A Mixamo run at 3.76 m/s used as a charge (CA 5.74 m/s)
    may slide; that belongs to the walk/run speed item.

Files (all in /home/claude/agents/d23/): travel.py, profile.py (root travel of CA's clips), slots.py and slots_all.py
(table slots), impacts.py + impacts.json, impact_kinds.txt, tags.py, impact_speed.py, show_meta.py,
mixamo_travel.py, slide.py + slide.txt, guess.py + guess_all.txt + guess_stats.txt + guess_results.json, sweep.py +
sweep.txt, peakdir.py, bones_speed.py, anim_meta.py (copy with the multi-blow functions), retime_proto.py +
retime_proto.txt, out/*.meta (round-tripped files).
