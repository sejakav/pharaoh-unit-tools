# Phase 1 design: A2 (built-in Pharaoh skeleton) and A1 (animations fill themselves)

Written 8 Dec 2026 by the coordinating Claude session (a separate AI, not the toolkit's author).

## A2: the Pharaoh skeleton built into the add-on

**Problem.** Before a layperson can retarget anything, the add-on needs a "Target Rig (TW)": today that is a
glTF exported from AssetEditor (`pharaoh_unit.glb`). That needs AssetEditor, a CA unit and an export, and an expert
to know which one.

**Measured.** The rig in `pharaoh_unit.glb` is an armature of 75 bones (humanoid01s) at the identity transform, plus
an empty named `//skeleton//humanoid01s` that marks the skeleton for exports. Stored as data (bone name, parent,
head, tail, roll) it is 16.6 KB. Rebuilt in Blender from that data, all 75 bones match the imported rig exactly:
0 mm and 0 degrees worst difference (prototype: `a2proto.py`, data: `humanoid01s_rig.json`).

**Design.**
- `profiles/skeletons/humanoid01s_rig.json` ships with the add-on (bone layout only; no mesh, no textures).
- New button **Add Pharaoh Rig** (panel 1), and automatic use: when the Target Rig is empty and the game is Pharaoh,
  Retarget and Batch Retarget add the rig themselves and say so in one line.
- The marker empty is created too, so every export works as with the AssetEditor rig.
- The AssetEditor route stays for experts (any rig still works as before).

**Check.** Kit check 19: the built rig matches the user's `TW_RIG_GLTF` rig bone for bone (< 0.01 mm, < 0.01 deg)
when that file is given; with no file, the rig retargets the Mixamo clip and passes check 5's limb test.

**Size.** S.

## A1: animations fill themselves

**Problem.** In section 10 a layperson must know that slots 505 to 512 are attacks, that a run lives in two slots,
and which of about 60 death slots suits a clip. A clip whose walk is slower than CA's slides its feet.

**Design.**
1. **One button in section 10: "Use my clips".** It reads the clips folder's `clips.json` and fills the copied
   unit's table by role. It replaces CA's clips in:

   | Role in clips.json | Slots (by CA's own clip names in the copied table) |
   | --- | --- |
   | stand | the "stand" action |
   | walk | every "walk" action (42 and 43 in sword and shield) |
   | run | "run" and "run slow" (53, 54) |
   | charge | "charge", only if a charge clip exists; otherwise CA's stays |
   | attack | every plain "attack" action (505 to 508, 512); not moving or jumping attacks (D2) |
   | death | death actions matching the clip's fall direction (below) |

   Several clips of one role share the slots as alternatives (the game picks between rows of one slot). The result
   shows as plain lines ("Walking: your walk instead of CA's 8 clips"), with the slot view one click deeper.
2. **Death direction.** The add-on measures which way the body falls (pelvis travel at the end, against the
   clip's start facing) and writes `fall: back / forward / left / right` into clips.json. A fall backwards goes to
   CA's "death front" actions, forwards to "death back", left to "death right", right to "death left". Evidence so
   far: the Mixamo death (falls backwards) in "death front" looked right in the B2 test. The others are the same
   reading and should be confirmed in the next test.
3. **Speed matching.** For walk and run, the editor compares your clip's travel speed with the CA clip it replaces
   (both read from the .anim root) and resamples your clip in time so the speeds match, if they differ by more than
   3%. Today that is 1.36 to 1.51 m/s for the walk (11%) and 3.76 to 3.57 m/s for the run (5%). The editor gets a
   small .anim writer (pure Python, the add-on's writer ported) for this.
4. **Weapon check.** If a clip's role needs a weapon the copied unit doesn't hold that way (for later presets, A8),
   the button says so instead of guessing.

**Check.** Kit check for the add-on's fall direction (the Mixamo death falls backwards); an editor self-test that
builds the Leopard Guard table from the 11 clips and expects the slot counts above; in game, the walk and run
without foot sliding and deaths falling away from the blow.

**Size.** M.

**Open questions.** Whether "death front" means hit from the front for all sides (left and right unconfirmed);
whether the game itself stretches walks to unit speed (if it does, speed matching is harmless but unneeded).
