# Real data: checking the chariot-body and horse work against CA's own files (round 7)

Builder "realdata" (a separate AI, Claude), 8 Dec 2026. Written before the code. Follows chariotbody.md, horse.md,
d10-chariots-and-mounts.md and cavalry.md, which were built without CA's chariot and horse files. The user has now let
us read real samples (6 chariots: model + tech skeleton; 6 horse looks: models + horse01.anim) and the editor's
read-outs of the real data.pack rows. Nothing of CA's goes into the repository: only facts (names, counts, distances).

## 1. The problem
The chariot body (Import CA Chariot -> Export Chariot Body), the horse rig (Add Rig from Skeleton File) and the editor's
crew read-out were written from file sizes, Rome II's chariot and guesses. A layperson would only find a wrong guess in
game (a chariot whose joints tear, a crew warning that isn't true, a crewman whose clips are left out). Before anyone
builds in game, every guess is checked against CA's real files and corrected.

## 2. First measurement (enough to plan; the full list goes into the docs' "measured" sections)
- **Chariot weights are one byte, not two.** CA's chariot vertices are weighted2 (vertex type 3, material 65). On the
  blended vertices (pole joint, about 1 % of them) the bytes read e.g. bones (2, 25), weights (127, 0): the second
  weight byte is 0 on five chariots and 255 on the Hittite one (also on its unblended vertices). So the game takes
  the second weight as 255 minus the first (0.50/0.50, 0.75/0.25, 0.90/0.10); the second byte is not read. Our
  import read both bytes: a blended vertex came in wholly on the first bone (5 chariots) or with the wrong split
  (Hittite). Export writes (w, 255 - w), right under either reading; kept.
- Chariot tech skeleton and model header: `tombchariot01`, 35 bones (oxen 36: `ap_crewposition_3` at 33, so the two
  draught bones move to 34/35). Bones used by the models: root (1), chassis_0 (2), axel_0 (3), wheel_left_0 (11),
  wheel_right_0 (12), pivot_0 (25). 4 LODs at 30/60/120/1000 m (troy_ach heavy: 10000).
- Horse models: weighted4 (vertex type 4), horse01 bones 0-44 only, LODs 15/30/45/1000 or 10000 m.

## 3. What will be built or changed
**Add-on (Blender).**
1. `core/rmv2.py`: one helper `weights(vertices)` that gives each vertex's bone weights as the game reads them
   (weighted2: first byte and 255 minus it; weighted4: the four bytes, made to sum to 1). Import CA Chariot and
   Import CA Model use it (a soldier's weighted2 part reads the same as before when its bytes summed to 255).
2. Built-in horse rig: `profiles/skeletons/horse01_rig.json` (99 bones: name, parent, head, tail, roll, and the bind
   pose as the file holds it, full precision; numbers only, no CA file), made from the real horse01.anim with
   game_skeleton.layout. New button **Add Pharaoh Horse Rig** (panel 1, next to Add Rig from Skeleton File): the same
   rig without needing the file. `game_skeleton.build_rig` gains a "from a skeleton dict" path; nothing else changes.
3. Chariot export checked on all 6 real chariots (Import CA Chariot -> Export Chariot Body, unchanged meshes):
   skeleton name, bone index per vertex, blended weights kept (within one step of 255), 4 LODs at CA's distances,
   triangles within the budget rule (later levels near CA's share). Fix whatever breaks.
4. Horse round trip on the real horse models: Add Pharaoh Horse Rig, Import CA Model (each CA horse model on its
   bones), Weights from CA Body on a new mesh, Export Pharaoh Unit: skeleton horse01, bone indices in horse01's order,
   bones within 0-44, weights summing to 255, same bones as CA's per vertex on a re-exported CA horse.
5. Kit check 40 "real CA chariots and horses": a new optional setting `CA_REAL_DIR` (the folder "Copy chariot for
   Blender" / "Copy CA's horse for Blender" filled); without it the check says INFO and skips. With it: points 3 and 4
   on every chariot and horse found there.

**Editor (phar_scan).**
6. Hittite general warning: CA's general chariot (48 men, 16 chariots, 3 roles + general as officer_1) shows "3 crew
   roles and a general, more than the 3 men on each chariot". The general rides one chariot (the officer's), not every
   one, so the per-chariot count is roles only; the warning goes, and the read-out says where the general rides.
7. Crew roles on foot tables: the oxen chariot's 3 swordsmen use hu1_basic_sword_and_shield. role_name gives them a
   plain label and weapon ("Swordsman", sword and shield; numbered keys swordsman1..3 read as Swordsman 1..3);
   unit_crew_anim handles a foot table: the crewman's own actions are its stand, idles and standing attacks (no walk,
   run, charge: he stands on the chariot), so Use my clips works for him too.
8. Horse look slots: CA's horse definitions use [body, trappings], [body, Skin, trappings], [body, Skin],
   [horse, reins] and [reins, horse] (and slot names are case-mixed). "Whole horse" puts your model in the body/horse
   slot, whichever exists, and empties the rest (trappings, Skin, reins, mane); the read-out names them.
9. Engine key vs model key: the engine row's model (warscape_animated key) differs from the engine key and the file's
   name for myc, meso and thr. Fakes cover that, and one lod row at range 0 holding a 4-LOD model (the real shape).
10. Tests: phar_scan fakes shaped exactly as the read-outs (bone list, 1 lod row range 0, oxen 4 crew with a foot
    table, the Hittite general group, the horse slot names, myc keys).

**Docs.** chariotbody.md, horse.md, d10-chariots-and-mounts.md, cavalry.md: a "Measured on CA's files (round 7)"
section each, with what was confirmed and what changed.

## 4. What a layperson sees
Nothing new except one button (Add Pharaoh Horse Rig) and fewer false warnings; chariots exported from CA's keep their
smooth pole joints; an oxen chariot's swordsmen can take the user's clips.

## 5. Risks
- The second-weight reading is inferred from the bytes (the only reading under which all six chariots are sane);
  AssetEditor reads both bytes. Our export is safe under both.
- Where the general rides is inferred from the numbers (48 = 16 x 3); untested in game.
