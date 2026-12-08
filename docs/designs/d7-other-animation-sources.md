# D7 - Other animation sources (design, round one)

*Written by a separate AI (helper d7). Prototype only; nothing in the add-on was changed.*

## 1. The problem
The add-on only understands Mixamo bone names. A layperson who downloads a clip from somewhere else (an Unreal
or Rokoko-style FBX, ActorCore/Character Creator, a VRoid/VRM avatar, a CMU BVH mocap file, a 3ds Max Biped
export, a Blender Rigify rig) presses Auto-Align and gets "Bone map doesn't fit: 0 of 20 core bones matched".
Today the only way forward is Save Map JSON and hand-editing ~40 bone names. Even with a correct hand-made map,
**Auto-Align still fails**, because `rig_aligner.py` looks up `mixamorig:LeftArm`/`LeftArm`, `Head` and
`LeftFoot` by name. So in practice nothing but Mixamo (and rigs that happen to use Mixamo's names) can be used.

## 2. What I measured
**Test rigs (10), all carrying the same Mixamo walk** so the end result can be compared with the Mixamo clip's
own result. Built with `rigs.py`: Blender's real Rigify human metarig, and its generated rig exported
"deform bones only" (98 loose roots, upper arms not under the shoulders); a CMU-named rig written to
.bvh by Blender's BVH exporter and imported again (about 30 units tall, plus a copy left lying on its back);
and Mixamo-based rigs renamed and reshaped to look like UE mannequin (A-pose 45 deg, centimetres, turned 90 deg,
IK and twist bones, root at the floor), ActorCore/CC (`CC_Base_`, Pelvis and NeckTwist02 in between, twist and
share bones, A-pose 30), VRoid/VRM (`J_Bip_`, hair, bust and eye bones, big head and short legs, turned 180),
HumanIK `Character1_` (Roll bones), 3ds Max Biped (`Bip01 L Thigh`, thighs hung on the spine, Finger0..4,
inches), and a rig with meaningless names (`b000..b051`). Bone rolls are randomised up to 180 deg.

| Rig | Today (built-in map) | Auto match (correct/total) | Confidence / asks? | Retarget: game limbs vs source (worst deg, 22 frames) | TW result vs Mixamo walk's TW result: limbs / hand-foot-head-pelvis turn |
|---|---|---|---|---|---|
| UE mannequin | 1 of 20 core | 52/52 | 1.00 / no | 0.000 | 1.43 / 4.60 |
| ActorCore/CC | 0 of 20 | 52/52 | 0.90 / no | 0.000 | 1.64 / 3.44 |
| VRoid/VRM | 0 of 20 | 52/52 | 1.00 / no | 0.000 | 1.33 / 1.62 |
| HumanIK prefix | 0 of 20 | 52/52 | 1.00 / no | 0.000 | 1.58 / 1.87 |
| 3ds Max Biped | 0 of 20 | 52/52 | 0.90 / no | 0.000 | 1.28 / 1.59 |
| CMU BVH | 19 of 20 (silently maps CMU `Spine` = the middle bone to spine_0) | 26/26 (no finger bones to find) | 1.00 / no | 0.000 | 0.12 / 0.11 |
| CMU BVH lying down | same | 26/26, tells user "rig is lying down" | 1.00 / no | - | - |
| Rigify metarig | 1 of 20 | 52/52 | 0.90 / no | 0.044 | 1.61 / 2.08 |
| Rigify DEF, deform-only | 0 of 20 | 52/52 (97 loose bones re-hung) | 0.90 / no | 0.115 | 17.7* / 2.37 |
| Meaningless names | 0 of 20 | 52/52 by shape only | 0.80 / **yes** | 0.000 | 1.40 / 4.22 |
| UE with L/R names swapped | - | 52/52 by body side | 0.50 / **yes** (names contradict) | - | - |

- Matcher accuracy on the test rigs: **520/520 slots (100%)**. With the names removed from every rig (shape
  only): **324/416 (77.9%)**. Clean skeletons (VRM, HumanIK, Mixamo-shaped) were 100% by shape alone. The misses
  are rigs full of helper bones: UE IK bones, Rigify face and palm bones, Biped's spine-hung thighs. So names do
  the work on busy rigs and the shape check catches wrong or missing names. Caveat: I tuned the rules on these rigs.
- Retarget, the kit's check-5 measure with limbs taken from the game skeleton: **0.000 to 0.115 deg** (target
  under 2 deg). The kit's own rule ("a bone with exactly one mapped direct child") gives 19.05 deg on CC, CMU and
  Biped and 15.5 on Rigify-DEF. That number is not motion error. Those rigs have an extra bone between pelvis and
  thighs, so the rule measures the pelvis-to-spine offset, a difference in body shape. Check 5 needs the same
  limb rule as the retargeter (below).
- End to end, compared with retargeting the Mixamo walk directly: limbs agree within **1.3-1.6 deg** and hands,
  feet, head and pelvis within **1.6-4.6 deg**. The worst is hand twist on A-pose rigs: the rest-pose correction
  is a pure swing, so a 45 deg A-pose leaves a few degrees of forearm twist.
  *Rigify-DEF's 17.7 deg is in my test clip, not the retarget: the test builder could not aim the loose
  shoulder, so the clip's shoulder really is posed differently. Measured against its own source it is 0.115 deg.
- **Two retargeter bugs only show on non-Mixamo hierarchies.** Rest calibration decides "limb or branch" from
  the source's own tree. On Biped (thighs hung on the spine) the pelvis has one mapped child, so it got
  re-aimed and the whole body tilted: **16.6 deg spine, 19.1 deg pelvis** vs the Mixamo result. On the
  deform-only Rigify rig the chest was re-aimed: 15.6 deg. Deciding from the game skeleton fixes both
  (Biped: 1.28 / 1.59 deg).
- Units and facing already work: cm, inches and the ~30-unit BVH rig were rescaled by Auto-Align (scale
  0.0559x), and turns of 30/90/180 deg were corrected once the aligner could find the bones.

## 3. Proposed design
**New `core/bone_matcher.py`** (from `matcher.py`), no bpy needed except for reading the rig:
1. *Clean-up.* Keep only the deform bones when a rig has controls (`DEF-`/`ORG-`/`MCH-`, or `use_deform`).
   Drop IK, pole, helper and footstep bones. Hang loose roots back on the body: first where a bone ends
   (within 1% of height), then on the nearest body bone, with the spine tree as the trunk.
2. *Shape pass.* Feet are the two lowest leaves on opposite sides. Head is the top leaf. Hips is the common
   parent of both feet and the head. Forward is the direction the toes point; left = up x forward. Hands are
   the two leaves farthest out sideways. Chest is the common parent of both hands. Spine is the chain from hips
   to chest: first, middle and last bone (works for 1-5 spine bones). Upper arm and forearm (thigh and shin)
   are the pair of bones that splits shoulder-to-wrist (hip-to-ankle) into about equal halves, with a bonus
   for a bend. Mid-bone helpers (twist, roll, share, Rigify `.001`) never win, and thighs must start off the
   centre line. Hand is the first bone with 2+ children starting at its far end. Fingers: thumb is the chain
   starting nearest the wrist, then index to little by distance from the thumb, first 3 joints; a palm bone
   starting at the wrist is skipped. If the rig does not read as a person standing on Z, try the other 5 axes
   and report it as lying down.
3. *Name pass.* Strip namespaces and the shared prefix (`mixamorig`, `CC_Base`, `J_Bip`, `Character1`,
   `Bip01`, `DEF`). Split camelCase, `_`, `.` and spaces. Read the side (l/left/L/lf ...). Look the rest up in
   a synonym table (thigh/upleg/upperleg, calf/shin/leg, clavicle/shoulder/collar, little/pinky, Biped
   `Finger0..4`, Rigify `spine.004/.006`...). Twist/roll/IK/end/nub/palm/metacarpal/hair/face words mark
   helpers.
4. *Combine, with confidence.* Shape and name agree: 1.0. Name fits the shape (right side, on the right chain):
   0.9. Shape only: 0.8, or 0.6 if the split was a close call. Name contradicts the shape: the shape wins, 0.5,
   with a note. Overall = the lowest core slot. **Ask only if** it is under 0.75, a core bone is missing, or
   most names were unreadable. `Spine1`, `Neck` and the clavicles are optional; their game bone then follows
   its parent.
5. Output: the built-in Mixamo profile with every `mixamorig:X` key rewritten to the rig's bone for slot X.
   This covers direct_map, required, merge_weights and root_motion.source_hips. The rest of the pipeline is
   unchanged (weights of unmatched bones already fall to the nearest mapped parent).

**Changes in existing files**
- `profile_loader.py`: when no custom map is set, always run the matcher. Use the built-in map unchanged only if
  all 20 core bones resolve by name *and* the matcher agrees. That catches CMU, whose Mixamo-like names put
  `Spine` on the wrong bone. Otherwise use the matcher's profile, and keep it on the scene
  (`props.auto_map_json`) so the batch can reuse it.
- `rig_aligner.py`: find the arms, head, foot and hips through the map (game bone -> source bone), not by
  Mixamo names. Also stand a lying rig up (rotate about X/Y) before the yaw/scale/offset steps. (Prototyped.)
- `calibration.calibrated_world_matrices`: take a bone's "next bone" from the **game** skeleton (clav ->
  upperarm) and re-aim only if that game bone has exactly one mapped next bone. (Prototyped; fixes Biped and
  Rigify.) `fitted_world_matrices` should follow the same rule. `_shared_joint_targets` reads finger numbers
  with `(\d+)$`, which misses Rigify's `.02.L`; it should use the matcher's slot numbers.
- `batch_retargeter.py`: also accept `.bvh` (`bpy.ops.import_anim.bvh`, Y up), and run the matcher once per
  folder.
- Panel "1. Mixamo -> TW Rig" becomes "1. Character -> TW Rig". Source Rig is no longer labelled Mixamo. Under
  it is one status line: *"Bones matched automatically (Rigify, 52 bones)"* or *"Matched by shape - please
  check"*. Save Map JSON stays for experts.
- **Low-confidence check (shown only when asked):** a small dialog with a viewport overlay colouring the left
  limbs green and the right limbs blue, plus one sentence per doubt in plain words: *"The bone names say this
  arm is the left one, but it is on the character's right side. We used the side it is on."* Buttons:
  **Looks right**, **Swap left and right**, **Show me the list** (a two-column list of game bone <- your bone,
  with dropdowns, low ones in orange).

**Defaults:** on, automatic, no options. Mixamo rigs keep the built-in map, so behaviour for them is unchanged.

**How it is checked**
- Kit check 5: limbs = game bones with exactly one mapped next bone (helper bones skipped). The current
  direct-child rule reports 19 deg of false error on CC, CMU and Biped. New kit check "18 other sources": for
  each sample rig built in-kit (Rigify metarig + BVH round trip, both from Blender itself), slots right >= 95%,
  no question asked, check 5 < 2 deg, and the result within 3 deg of the same clip retargeted from Mixamo.
- In game: retarget a CMU or Rigify walk and a Biped attack, export with Export Pharaoh Anim, and swap them
  into the Royal Khopesh Guard. Check the feet don't slide or cross and the shield arm stays the left arm.

## 4. Size and risks
**Size: M.** Matcher about 450 lines plus tests; small edits to aligner, calibration, batch and UI.
- Test rigs are synthetic except Rigify and the BVH round trip. Real UE5 (metacarpals, spine_01-05), CC4 and
  Rokoko files should be tried before release; I had no real files to download.
- Shape alone is weak on busy rigs (78%). Those always ask; the dialog must be good.
- Hand twist from A-pose rigs (up to 4.6 deg) could be removed by calibrating the hand with its palm plane.
- Fingers: CMU or mitten hands have no fingers to copy, so TW fingers stay at bind. Middle and little merge
  into index and ring as for Mixamo.
- Facing comes from the feet. A clip whose rest pose is mid-stride or crouched may need the hands as a second cue.
- Root motion: Rigify/Biped/CC put it on a root or COM bone above the hips. Hips is chosen as the pelvis
  bone, so that motion comes through the hips translation. In-place clips that move only the floor root bone
  would lose it (open question).

## Files (all in /home/claude/agents/d7/)
- `matcher.py`: the matcher (shape pass, name pass, confidence, forest repair, axis check, `make_profile`).
- `rigs.py`: builds the 10 test rigs; `rigs/*.blend`, `*_truth.json`, `*_automap.json` (generated maps),
  `cmu_bvh.bvh`, `mixamo_tw_reference.json`.
- `eval_match.py` / `eval_match.log` / `match_results.json`: accuracy and the "today" errors.
- `eval_shape_only.py` / `.log`: names removed.
- `eval_retarget.py` / `eval_retarget_proto.log` / `retarget_results_proto.json`: check 5 + vs-Mixamo.
  `eval_retarget_today.log` / `retarget_results_today.json`: today's add-on, Auto-Align fails.
- `proto/tw_unit_bridge/`: add-on copy with the two prototype fixes; `proto/addon_changes.diff`.
  `retarget_ue_mannequin.blend`: the UE walk on the TW rig.
