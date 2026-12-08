# D4 Kilt and skirt motion: design

*Written by d4, a separate AI agent, for review. Nothing in the add-on has been changed.*

## 1. The problem
Kilts are common on Pharaoh soldiers, and clips written by the add-on leave every kilt bone at its bind pose. When
one of our walks, runs or attacks plays, the back of the kilt hangs straight down. The rear thigh, and then the shin
and heel of the leg that kicks up behind, go straight through it. A layperson sees a leg poking out of the back of
the kilt on every step and has no tool to fix it.

## 2. What I measured
**CA's clips** (hu1_sws stand/walk/run/charge/attack_01, read frame by frame):
- **Stand:** every kilt bone stays at bind.
- **Back panel:** `skirt_back_0` and `skirt_back_1` are hand-keyed in the moving clips. They only turn about the
  bone's own z axis (one hinge, always backwards). `skirt_back_2` stays at bind except in the attack.
- **What moves the panel:** contact, not thigh angle or angular velocity.
  - In the walk, `skirt_back_0` is about 4° behind whichever thigh is furthest back (it is at -29° while the thigh is
    at -25°), and stays at bind otherwise.
  - `skirt_back_1` peaks with the shin of the rear leg as it folds up behind. In the walk it reaches -42° while the
    shin is at -66°; in the run it reaches -96° during the heel kick.
  - The panel drops back within 1 frame once the leg has passed (up to 55° in one frame in the run). It has no lag
    and no spring.
- **Front flaps:** `skirt_front_left/right_0` are children of the thighs. In the walk they are at bind relative to
  the thighs, so they follow them exactly.
  - In the run, charge and attack CA adds hand-keyed flourishes: a fixed 17° on `left_0` in the run, and swings of
    up to 100° on the `_1` bones.
- **Game cloth:** `skirt_front_0/1/2` exist only in humanoid01s, and the game's cloth moves them. Our clips are
  humanoid01, so they cannot fight the cloth.

**Metric:** the angle between the predicted and CA's world orientation of each kilt bone, averaged over the frames.
The rest of the pose is CA's. The table gives the back panel (mean of `skirt_back_0` and `_1`), in degrees.

| rule | walk | run | charge | attack |
|---|---|---|---|---|
| bind (today) | 10.0 | 14.3 | 19.4 | 10.5 |
| follow thighs ×0.5 (the old rule) | 18.9 | 34.3 | 40.3 | 23.6 |
| **clear the legs (proposed)** | **2.8** | **7.5** | **12.5** | **9.1** |
| clear + spring 3 Hz | 4.4 | 12.9 | 17.3 | 9.1 |
| clear + spring 1.5 Hz | 6.3 | 19.9 | 24.0 | 9.6 |

- **Worst frame:** the worst `skirt_back_1` frame in the walk drops from 32° to 6°, and in the run from 84° to 34°.
- **Front flaps:** a gravity or shin rule for the `_1` flaps helped the run (39→34) but hurt the charge (11→20). The
  flaps stay as today.
- **Parameter sweep:** leg radii ×0.7–1.3, gap 0–4 cm and panel length below `skirt_back_2` (0, 10 or 20 cm) change
  the score by under 1°. The rule is not finely tuned.

**On the Leopard Guard** (renders in `renders/`): I counted leg vertices that come out through the back of the skirt.
Such a vertex has the skirt's back in front of it and nothing behind it. Counts are the mean per frame, with the
maximum in brackets. The rest pose gives 0.

| clip | today | rule | CA's own skirt keys |
|---|---|---|---|
| CA walk | 0.6 (5) | 0 | 0 |
| CA run | 10.7 (36) | 6.7 (25) | 10.7 |
| CA charge | 19.5 (50) | 13.8 (36) | 18.7 |
| our Mixamo run | 15.3 (50) | 13.2 (43) | n/a |
| our Mixamo walk, slash | about 0 | about 0 | n/a |

What is left is the shin folding into skirt faces weighted to the same leg's thigh. On this unit only a 16 cm strip
is weighted to `skirt_back_0`, and nothing to `skirt_back_1`. Bone motion cannot fix that. CA's own run has the same
problem on this unit. Moving the back of the skirt onto `skirt_back_0` only brought the Mixamo run from 13.1 to 11.5.

## 3. Proposed design
**The rule ("clear the legs").** For each frame, each panel bone is turned back about its own local z axis, from its
bind pose, by the smallest angle that keeps it clear of the legs:
- **Bones:** `skirt_back_0` first, then `skirt_back_1`, which hangs from it.
- **Legs:** thigh, shin and foot of both legs, as capsules of radius 7.5, 5.5 and 4.5 cm, plus a 2 cm gap. The
  clearance is tested side-on, in the hinge's plane.
- **Search:** 0 to 110° in 1° steps, numpy only. 148 frames take 0.06 s.
- **Loops:** the angle depends only on that frame's leg pose. A looping clip whose last frame equals its first gets
  matching kilt poses there, with no warm-up and no seam (measured seam: 0° on every clip). This is why I dropped the
  spring: it was also further from CA's clips.

**Files** (prototypes in `proposed/`):
- **New `core/skirt_clear.py`:** `skirt_clear(bones, frames, bind, keep=())`, about 120 lines.
- **`core/anim_export.py`:**
  - `SKIRT_FOLLOW`, `PELVIS`, `_swing` and the follow block in `sample_action` are removed.
  - `export_action(skirt=True)` calls `skirt_clear` after sampling.
  - Bones the action keys itself are left alone (new `keyed_bones(action)`). That covers a hand-animated kilt or a CA
    clip loaded with `apply_clip`.
  - `info["skirt"]` gives the largest turn per bone.
- `batch_retargeter` and the Export Pharaoh Anim operator get the rule through `export_action` with no change.
- **Tested end to end in Blender on a copy of the add-on:** the exported run/walk matches the stand-alone prototype
  within 0.9°, and a skirt that the action keys is written unchanged.

**UI:** none; the rule is on by default.
- The export report adds one line, for example "kilt: back panel turned up to 37°/86° to clear the legs".
- The rule is turned off by keying the skirt bones by hand, which the exporter respects.
- `skirt=False` stays available for scripts.

**Kit check 18 "kilt motion":**
1. If CA's sample clips are present, the rule on CA's walk and run (kilt reset to bind) must score at most 4° and 9°
   on the metric above (bind scores 10 and 14).
2. Through check 16's retarget-and-export flow, the exported walk must:
   - turn `skirt_back_1` in some frames and keep it at bind in a stand clip;
   - keep the panel clear of every leg capsule in every frame (independent geometry code, 1 cm tolerance);
   - give a first and last frame within 1° of each other when the legs' are;
   - write hand keys on the skirt unchanged.

**Existing bug found:** check 16 compares no bones. `b.name not in clip["bones"]` tests a name against
(name, parent) pairs, so it is always true and every bone is skipped. Fix it to use `dict(clip["bones"])`, and skip
`skirt_back_0/1`, which the rule now writes.

**In-game test:** use the Leopard Guard, or a kilted custom unit, with our walk, run and slash in a custom battle.
Watch from behind at the slowest speed and check that:
- the back panel swings back as the rear leg passes and drops after it;
- no leg comes out through the back panel;
- there is no jump at the loop;
- the front apron cloth still moves.

## 4. Size and risks
**Size: S** (one new module, about 25 changed lines in `anim_export.py`, kit check 18 and the check-16 fix).

**Risks and open questions:**
1. **Blender preview:** Blender shows the stiff kilt, while the game and Load Clip show the rule.
   - Option: also bake the rule into the action's skirt keys at retarget time, so what Blender shows matches the
     game. The exporter would then keep those keys.
   - The catch is that edits to the legs after retargeting leave the baked kilt stale.
   - I recommend export time only for v1.
2. **Leg radii:** they are fixed (CA's generic body). Bulky greaves could still touch the panel. Reading the radii
   off the unit's leg meshes is possible but not needed yet.
3. **Kilts weighted to the thighs or root** (like this unit's scale skirt) gain little. The rest is a weighting
   issue: the shin folds into thigh-weighted cloth. That would be a separate item, for example "Skirt or kilt" also
   moving the back of a closed kilt onto `skirt_back_0/1`.
4. **Gaps against CA's clips:**
   - The front flaps keep CA's walk behaviour (follow the thighs). The run and attack flourishes are not reproduced.
   - The attack gains little (10.5→9.1), because CA also swings the panel sideways there.
   - In the charge, `skirt_back_0` moves more than CA's (2.5→9.3) while `skirt_back_1` moves much less wrongly
     (36→15).

## Files (all in /home/claude/agents/d4/)
- **Library and analysis:**
  - `skirtlib.py`: reader/writer and world poses, using scipy.
  - `analyse1.py`, `analyse2.py`, `analyse3.py`: how CA moves the kilt, compared with the thighs, shins and feet.
- **Rule prototype and scoring:**
  - `skirt_rule.py`: the rule prototype, with spring, front-flap and gravity variants.
  - `evaluate.py`: the error table.
  - `sweep.py`: the parameter sweep.
- **Proposed code:**
  - `proposed/core/skirt_clear.py`, `proposed/core/anim_export.py`: the shipping code (numpy and mathutils).
  - `proposed_addon/`: a full add-on copy with them in place.
  - `e2e_test.py`: the end-to-end test in Blender.
- **Applying the rule:**
  - `apply_mixamo.py`, `apply_ca.py`: write the clips with the rule to `out/*.anim`. The Mixamo run turns the panel
    37°/86°, the walk 0°/39°, the slash 11°/37°.
- **Leopard Guard checks:**
  - `leopard_check.py`: the leg-through-skirt count and renders. Set `D4_REWEIGHT=1` for the weighting experiment.
  - `diag.py`: which skirt faces the legs come through.
  - `inspect_leopard.py`, `inspect_kilt.py`: the Leopard Guard's skirt weights.
- **Renders:**
  - `renders/*_compare.png`: side and back views.
  - `renders/hu1_sws_walk_01_f20_compare.png`: CA, today and the rule.
  - `renders/sword_and_shield_run_f13_compare.png`: our run.
  - `renders_reweight/`: the weighting experiment.
