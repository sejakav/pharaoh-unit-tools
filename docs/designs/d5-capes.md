# D5 Capes and loose cloth: design

*Written by d5, a separate AI agent, for review. Nothing in the add-on has been changed.*

## 1. The problem
humanoid01 has a cape chain under `spine_2`: `cape_0` → `cape_1` → three strands (`cape_left/middle/right_0` → `_1`),
reaching to about knee height, plus `shoulder_pad_left/right` under the clavicles. Clips written by the add-on leave
all of these at bind. A cape weighted to them then hangs like a board glued to the spine: it never trails behind in a
run, never sways in a walk, and in CA's run the heel of the back leg kicks straight through it (render
`renders_cape/ca_run_bind_f08_side.png`). Shoulder pads stay rigid while the arm swings under them. A layperson has no
tool to fix this. Also, weights copied from CA's bodies never reach the cape bones, so a hand-made cape is not even
weighted to them today.

## 2. What I measured
**CA's clips** (hu1_sws stand/walk/run/charge/attack_01; `analyse1.py`, `analyse2.py`):
- **Keys:** all 8 cape bones and both pads are keyed in every clip, rotation only. `cape_0` is a static key in the
  walk (12° off bind). First frame = last frame in every clip, so they all loop (seam 0°).
- **Axes:** each cape bone's local z is the soldier's side-to-side axis, so turning about z swings it fore/aft. Local
  y is roughly forward, so turning about y sways it sideways.
  - Walk: fore/aft −17..+8°, sideways ±13..23°.
  - Run: sideways ±11..21°.
  - Attack: up to 51° (`cape_right_0`), strand tips up to 48°.
- **Speed streams it back:** the strand tips' pitch behind vertical, in world space, is 11° stand, 24–30° walk
  (1.5 m/s), 44° run (3.6 m/s) and 58° charge (5.7 m/s). Bind is 7.5°. This fits tan(pitch) ≈ 0.19 + 0.245·v, the
  shape air drag gives.
- **Lag:** the sideways sway runs down the chain. The strands peak 2–4 frames (0.1–0.2 s) after `cape_0`/`cape_1`.
- **Pads:** they swing about their own near-vertical z by up to 25–45° in run, charge and attack, about half the upper
  arm's fore/aft swing. The walk adds a constant ~22° tilt.
- **Game cloth:** only `skirt_front_0/1/2` are simulated. A variant mesh opts in with `cloth_constraint_file` (the
  Royal Khopesh Guards' armour uses `VariantMeshes/cloth/phar_main_front_skirt_sim.xml`), and the definition has an
  empty `cape` slot. The cape and pad bones are in every humanoid01 clip, so the animation drives them. Writing them
  does not fight the game.

**Metric:** cape bones reset to bind, the rule run on CA's body motion, then the angle between the rule's and CA's
world orientation, averaged over frames and the 8 cape bones. "dir" ignores twist (bone axis only).
`cape_eval.py`; times are for all 5 clips (250 frames).

| rule | stand | walk | run | charge | attack | mean | dir | time |
|---|---|---|---|---|---|---|---|---|
| bind (today) | 7.0 | 15.9 | 19.3 | 31.3 | 26.1 | **19.9** | 16.7 | 0 |
| (c) fixed lean, 3° − 2°·v per bone | 5.2 | 15.8 | 13.1 | 31.0 | 21.6 | 17.3 | 14.3 | <0.01 s |
| **(a) spring chain (proposed)** | **3.7** | **14.4** | **11.7** | **27.9** | **16.2** | **14.8** | **11.5** | 5.1 s |

- **(a)'s settings:** 2.5 Hz, damping ratio 1.5, air drag 5/s, gravity, 4 substeps, 3 loop passes. The best region is
  flat: 14.6–15.2 for 2.5–3 Hz, drag 4–6, ratio 1–1.5.
  - Substeps 2/4/8 agree within 0.2° (implicit integration).
  - Without gravity it scores 19.1. Without drag, 24.
  - A "hang toward vertical" term hurt the stand and attack, because CA's stand faces sideways from `animroot`.
- **(b) Blender cloth** on the proxy (quality 10, pinned top, body collision; `cloth_bake.py`), middle strand only, dir
  error of `middle_0`/`middle_1`:

  | clip | cloth | spring | bind | bake time | loop seam (cloth) |
  |---|---|---|---|---|---|
  | walk | 31/28° | 10/13° | 12/20° | 2.5 s | 67° |
  | run | 40/58° | 12/14° | 21/25° | 1.9 s | 126° |

  The cloth crumples, does not loop, and would still need fitting back to bones. Dropped.
- **Shoulder pads** (`pads.py`): each pad turns with 0.5× the upper arm's swing about its own z. Error 14.2→11.3°
  (run 11.4→6.0, attack 9.6→4.5, charge 20.4→14.0). The walk gets slightly worse (26→29) because of CA's fixed tilt.
  The full 3-axis swing is worse at every share.

**Leopard Guard with a proxy cape** (`leopard_cape.py`):
- **The proxy:** a 5×13 strip weighted to the cape bones, set 8 cm behind the bones' line so the pelt and collar clear
  it at rest (rest count 0).
- **The count:** body, leg, kilt, pelt and collar vertices with cape in front of them along the soldier's forward
  axis, i.e. come through the back. Mean per frame, with the maximum in brackets.
- **Loop seam:** the largest cape-vertex jump between the last and first frame.

| clip | bind (today) | spring | CA's own keys |
|---|---|---|---|
| CA walk | 0 | 0 | 0 |
| CA run | 5.7 (51), heel through cape | **0** | 0 |
| Mixamo walk / run | 0 / 0 | 0 / 0 | n/a |
| Mixamo slash | 0 | 3.8 (12): cape drapes on the back leg in the lunge | n/a |
| Mixamo jump attack | 35.2 (369) | 32.5 (277) | n/a |

- **Loops:** the seam is 0 mm on every looping clip, and the rule's own seam is ≤0.06°.
- **CA run:** the spring's render is hard to tell from CA's own keys (`ca_run_rule_f09_side.png` vs
  `ca_run_ca_f09_side.png`).
- **Cost:** 0.3–0.7 s per clip (15–72 frames).

## 3. Proposed design
**Rule ("cape spring").** Each cape bone's tip is a damped spring particle, simulated at 80 Hz (4 substeps per
frame):
- It is pulled toward where the bone points at bind under its moving parent.
- It falls under gravity and loses world speed to air drag, so travel streams it back.
- It keeps its length.
- The strand bones are kept behind the buttocks and leg capsules. The radii shrink to whatever the bind pose clears.
  They push backward only, so a leg sweeping past never drags the cape through to the front.
- Rotations are written back as a swing from bind, with twist from the parent.

**Loops:** a clip loops if its role is stand/walk/run/charge, or if its first and last body poses match within 2°.
- A looping clip runs as 3 passes, with the root's travel carried on, and keeps the last pass. Its last frame is set
  equal to its first, so there is no jump.
- Other clips start from the cape settled for 1 s on frame 0.

**Pads:** 0.5× the arm's fore/aft swing.

**Files:**
- **New `core/cape_motion.py`:** `cape_dynamics()`, `pad_follow()`, `CAPE_BONES`, `PADS`. About 260 lines, numpy
  only, the prototype being `cape_sim.py`.
- **`core/anim_export.export_action(..., cloth=True)`:** about 12 lines, placed right after D4's `skirt_clear` call:
  ```
  keep = keyed_bones(action)                     # D4's helper
  info["cape"] = cape_dynamics(bones, frames, bind, keep=keep & set(CAPE_BONES), loop=<role/pose test>)
  info["pads"] = pad_follow(bones, frames, bind, keep=keep & {p for p, _a in PADS})
  ```
  The retargeter only keys mapped bones, so cape and pads are free on Mixamo clips. A hand-keyed cape, or a CA clip
  loaded with `apply_clip` (which keys every bone), is written unchanged.
- **Reached with no change:** `batch_retargeter` and the Export Pharaoh Anim operator.

**Compatible with D4:**
- **Disjoint bones:** D4 writes `skirt_back_0/1`, D5 writes `cape_*` and `shoulder_pad_*`.
- **Same plumbing:** same `keyed_bones` opt-out, same place in the pipeline, both numpy and per-export. The order
  does not matter.
- **D4 untouched:** its `skirt=False` does not affect the cape.
- **Leg capsules:** they could share one constant. D4 uses radii 7.5/5.5/4.5 cm, D5 8/6 cm.

**Defaults:**
- **Always on.** Clips are written per pack and used by any unit, CA keys the cape in every clip, and a unit with
  nothing on these bones is unaffected. No option to touch.
- **Report:** one line, for example "cape: swings up to 23°, loops cleanly; shoulder pads follow the arms".
- **Scripts:** `cloth=False` is kept for them.

**Second piece, a weighting helper:**
- **Button:** "Cape or cloak" in the "Armour on CA's bodies" box (next to D4's "Skirt or kilt"). It weights the
  selected mesh to the cape bones the way the proxy is weighted:
  - Top quarter → `cape_0`/`cape_1` by height.
  - Below that, the strands by side (left/middle/right, blended between).
  - Down each strand, `_0` then `_1`.
- **Shoulder pads:** a mesh whose vertices sit over a clavicle can be offered "shoulder pad" the same way.
- **Why it is needed:** without it, a layperson's cape is never weighted to the bones this rule moves.

**Kit check 19 "cape motion":**
1. **CA's clips** (if present), cape reset to bind, mean error must be:
   - ≤ 16° on walk and ≤ 13° on run (bind scores 15.9 and 19.3);
   - ≤ 18° on attack (bind 26.1).
2. **Our exported clips,** through check 16's retarget-and-export flow:
   - the walk turns some cape bone ≥ 2°;
   - the stand stays within 6° of bind;
   - the first and last frames agree within 1°;
   - every strand segment stays ≥ (fitted radius − 1 cm) from the leg capsules, tested by independent geometry code;
   - a hand-keyed cape is written unchanged;
   - the run turns the pads.
3. **The weighting helper:** on a test strip, every vertex gets ≥ 0.5 weight on a cape bone, and the weights sum
   to 1.

**In-game test:**
- **Setup:** the Leopard Guard with a cape (`proxy_cape` from `leopard_cape.py`, exported as a part) and our walk,
  run, slash and charge, at the slowest speed, from the side and from behind.
- **Check that:**
  - the cape trails more as he speeds up and sways in the walk;
  - no heel comes through in the run;
  - there is no jump at the loop;
  - the pads lift with the arm swing;
  - the front skirt cloth still moves.

## 4. Size and risks
**Size: M.** Rule module S, export hook XS, kit check S, weighting helper S.

**Risks and open questions:**
1. **Strong forward lean** (our Mixamo run): the cape follows the back line and sticks out nearly level behind,
   exactly as with bind (`mix_run_rule_f07_side.png`).
   - A pull toward vertical in the pelvis's heading would fix it. The `animroot`-heading version I tried hurt CA's
     stand and attack.
   - Next step: pull in the pelvis frame, weight about 0.3.
2. **Jump attacks** with the legs folded behind at cape height still clip (277 vertices at the worst frame). A
   capsule per thigh is too coarse there.
3. **Gaps against CA's keys:**
   - Twist is not modelled (about 3° of the error).
   - CA's charge holds `cape_0` 28° off bind by hand, so the charge stays at 28°.
   - CA's walk tip swings (11–52°) are larger than ours, which look stride-driven.
4. **The proxy sits 8 cm out** to clear this unit's pelt. A tighter real cape touches more.
5. **Blender preview:** Blender shows the stiff cape. The rule only shows in the game or via Load Clip. Same choice as
   D4: export time only for v1.
6. **Speed:** pure Python, about 20 ms per frame. It could be vectorised over the three strands if packs grow large.

## Files (all in /home/claude/agents/d5/)
- **The rule:**
  - `cape_sim.py`: the prototype of the shipping module (spring chain, collisions, loops, `pad_follow`).
- **Analysis and scoring:**
  - `analyse1.py`: CA's keys and their ranges.
  - `analyse2.py`: world pitch/roll against speed.
  - `cape_eval.py`: the error table and the lean rule.
  - `pads.py`: the shoulder-pad fit.
  - `dbg*.py`: per-frame diagnostics.
- **Candidate (b):**
  - `cloth_bake.py`: the Blender cloth bake. Results in `out/cloth_{walk,run}.json`.
- **Clips:**
  - `apply_clips.py`: writes `out/{ca,mix}_*_{ca,bind,rule}.anim` and `out/apply_log.json`.
- **Leopard Guard check:**
  - `leopard_cape.py`: the proxy cape, the through-count and loop-seam numbers, and renders. Counts are in
    `out/leopard_counts.json`, renders in `renders_cape/`.
  - `renders/`: early renders with the proxy at 1.5 cm, superseded.
