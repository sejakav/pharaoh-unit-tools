# Total War Unit Bridge 0.7.0

Get Mixamo characters and animations onto Total War (Pharaoh / Dynasties and Warhammer III `humanoid01`) rigs in Blender, then into
TheAssetEditor through its glTF importer.

## Quick start for beginners (added by a separate AI)

Everything starts in the **Start Here** panel (sidebar, tab **TW Bridge**, at the top).

1. **What does this unit fight with?** Pick sword or khopesh and shield, spear and shield, axe or mace, two-handed
   spear, or two-handed axe or hammer. That one choice sets the weapon grips, how your clip names are read, and which CA
   unit the unit editor should copy.
2. **Mixamo shopping list.** The panel lists the Mixamo clips to download for that weapon and the settings to choose on
   Mixamo (FBX Binary, Without Skin for clips and With Skin for the character, 30 frames per second, no keyframe
   reduction, In Place off for walks and runs). Put the clips in one folder (unzip packs) and set it as **Clips**. A tick
   appears next to each clip you already have. **Check Downloads** tells you which files to download again, and with
   which setting.
3. **Make Animations from Folder.** One press: it adds Pharaoh's skeleton if there is none, turns every clip into the
   game's animation file, finds where each blow lands, writes `clips.json` for the unit editor, and sums up what you
   have and what's still missing. It asks (one small window) only for what it can't work out: the clips folder, or the
   weapon type if you never picked one.
4. **Make Unit from Model.** Select your character (its armature or its meshes) and press it: it puts the model on the
   game's skeleton and fits it to the game's proportions (or copies weights from CA's body if you imported one), keeps it
   within CA's triangle budget, compares the look with CA's soldiers, exports it, and checks the detail levels. It asks
   only whether your model is the whole soldier or armour over CA's body, and only when CA's parts are in the scene.
5. The summary under the buttons (and in the Text Editor, "TW Summary") says what to do next in the unit editor:
   which CA unit to copy, and which folder to give section 10.

The numbered panels below hold every step on its own, for when you want to do one by hand.

## Workflow

1. In AssetEditor, export a unit to glTF and import that glTF into Blender. It brings the TW rig, the meshes
   and a `//skeleton//humanoid01` empty that tells AssetEditor which game skeleton to use later.
2. Import a Mixamo FBX (FBX Binary, With Skin, 30 FPS).
3. **1. Character -> TW Rig**: set **Game** and **Weapons** (see Weapon bones below), pick the Mixamo rig (or any other
   humanoid rig, see Other animation sources below) as Source and
3. **1. Mixamo -> TW Rig**: set **Game** and **Weapon** (see Weapons and Weapon bones below), pick the Mixamo rig as Source and
   the TW rig as Target, then press **Auto-Align**.
   - **Move Mesh Skin to TW Rig** bends the selected Mixamo mesh into the TW rest pose, moves its weights onto
     TW bones (Mixamo middle/pinky fingers go to the index/ring bones), and rebinds it. With **Fit to TW
     Proportions** (on by default) it also moves every joint onto the game skeleton's; see below.
   - **Bind Prop** binds a weapon, shield or helmet mesh to the weapon set's bone for that slot (Pharaoh:
     weapon `be_prop_1`, shield `be_prop_2`; helmet `head`). Model the weapon in the hand; see Weapon bones below.
4. **2. Animation**: **Retarget Active Mixamo Action** bakes the clip onto the TW rig at the
   game's frame rate: 20 FPS for Pharaoh (like CA's clips), 30 FPS for Warhammer III. **Batch
   Retarget Folder** does a whole folder and writes one `.glb` per clip to `<Output Folder>/anims`.
   **Include Mesh in Clip Files** (on by default) puts the unit's meshes in each clip file, because AssetEditor
   0.79's importer only imports animations from files that also contain a mesh.
5. **3. Export to AssetEditor**: check the triangle count against the budget (**Reduce to Budget** if it's over),
   then **Validate & Export .glb**, then import the file with AssetEditor's glTF importer.
   For Warhammer III, AssetEditor turns the embedded textures into game DDS files itself. For Pharaoh, see below.

## Notes

- The built-in bone map targets WH3 `humanoid01` (also used by Pharaoh). For other skeletons, press
  **Save Map JSON**, edit the file and load it in **Skeleton Map JSON**. If the core bones don't match, every
  step stops with a message listing what's missing instead of doing half a job.
- **Match TW Rest Pose** (on by default) measures motion from the TW rig's A-pose rather than Mixamo's
  T-pose. Without it the arms sit about 30 degrees low in every clip.
- Clips are sampled end to end: the last baked frame is the clip's last pose, so walk and run loops stay
  seamless. When the clip's length isn't a whole number of game frames it plays up to half a frame longer or
  shorter (a 1.033 s Mixamo walk becomes 1.05 s at 20 FPS).
- Exported clip files hold exactly the baked frames, even with other actions in the file (Blender's glTF
  exporter used to pull every armature action's frame range into the clip).
- Every exported `.glb` carries exactly one animation, named after the clip, plus the skeleton marker. When
  the scene has no marker, one is made from the **Game Skeleton** field. Leave that field blank to have
  AssetEditor build a new skeleton instead.

## One library folder, and installing with Setup.bat (added by a separate AI, roadmap A3 and A11)

**Save in Library** (under **Output Folder**, on by default) saves each unit and each set of clips in a folder of its
own in one library, where the unit editor lists them: sections 7 and 10 then offer a list instead of a typed path.

| Export | Goes to |
|---|---|
| Export Pharaoh Unit (whole, armour only or parts), Textures Only, Check Detail Levels | `library/<Export Name>/` |
| Export Pharaoh Animation, and Batch Retarget's `.anim` files and `clips.json` | `library/<Clip Set Name>/` |

The library is `<Output Folder>/library`, or the **Library Folder** in the add-on's preferences (Edit, Preferences,
Add-ons, Total War Unit Bridge). **Clip Set Name** (2. Animation) left empty uses the **Mixamo Clips Folder**'s name,
else `my_clips`. Batch Retarget's `.glb` files for AssetEditor stay in `<Output Folder>/anims`. With **Save in
Library** off everything goes where it did before: `<Output Folder>/textures` and `<Output Folder>/anims/pharaoh`.

Each export into the library is recorded in `phar_scan/out/library.json` (the newest library first, up to 8), which
is how the editor finds it. That needs the **Unit Editor Folder** preference (the `phar_scan` folder in the game
folder); `Setup.bat` fills it in. Without it the editor's "Library folder…" button sets the same thing by hand.

**Installing:** double-click `phar_scan\Setup.bat` (close Blender first). It finds Blender (its installer's
registry entries, the program that opens `.blend` files, Program Files, Steam), installs or updates this add-on in it
from `blender_addon\tw_unit_bridge` next to `phar_scan`, enables it and sets the Unit Editor Folder. Running it again
updates or reinstalls; it never changes the game's own files. Installing by hand (Install from Disk) still works.

Check 25 of the check kit covers it: a clip, a unit in parts and a Batch Retarget written into the library,
`library.json` written, and the old folders with Save in Library off. Checks 1 to 24 switch it off and test the
old folders.

## No AssetEditor rig needed, and the kilt moves (added by a separate AI, v0.7.0)

- **Add Pharaoh Rig** (panel 1, shown when no Target Rig is set) builds Pharaoh's soldier skeleton (humanoid01s)
  from data the add-on carries. It is the same rig AssetEditor exports: all 75 bones match it exactly. Retarget and
  Batch Retarget add it by themselves when the Target Rig is empty, so a fresh install needs only Blender and
  Mixamo files. The AssetEditor route still works.
- **Kilt and skirt motion.** Exported Pharaoh clips turn the back panel of the kilt (skirt_back_0 and _1) just far
  enough to clear the passing leg each frame, as CA's own clips do. Against CA's clips that halves the error
  (walk 10.0 to 2.8 degrees, run 14.3 to 7.5). It needs no setting; a panel the action keys itself is written as
  keyed. Loops stay clean. The front flaps follow the thighs as before; skirt_front_0/1/2 stay the game's cloth.
- **Deaths say which way they fall.** clips.json gets `fall` (back, forward, left or right) for death clips, so the
  unit editor can put each death in the right direction.
## Other animation sources (added by a separate AI)

The Source Rig doesn't have to come from Mixamo. Characters and clips from Unreal (mannequin names), Character
Creator / ActorCore, VRoid / VRM, HumanIK (`Character1_`), 3ds Max Biped, Blender's Rigify (metarig, or the
generated rig's DEF bones), CMU-style BVH mocap, or a rig with meaningless bone names all work with the same buttons.

- The add-on finds the bones itself: first from the skeleton's shape (feet, head, hips, chest, arms, legs, fingers
  from where the bones are), then from the names (thigh / upleg / upperleg, calf / shin, clavicle / shoulder ...).
  Control, IK, twist and face bones are ignored; loose bones of deform-only exports are hung back on the body.
  Mixamo rigs keep the built-in map exactly as before.
- A line under **Source Rig** says how the bones were matched, e.g. *Bones matched automatically (Unreal, 40
  bones)*. Only when it is unsure (unreadable names, names that contradict the body, a missing bone) it says
  *Matched by shape - please check* and asks in plain words, with three buttons: **Looks right**, **Swap left and
  right**, and **Show me the list** (each game bone with the bone of your rig that drives it; change any of them;
  unsure ones are marked). Your answer is kept with the scene for that rig and used by every step, Batch Retarget too.
- **Auto-Align** also stands up a rig that was imported lying down, and rescales centimetre, inch or BVH-unit rigs.
- **Batch Retarget Folder** also takes `.bvh` files (read at the file's own frame rate). Each clip's rig is matched
  on its own; clips matched by shape get a note in the report.
- Fingers: rigs without fingers (most BVH mocap) leave the TW fingers at rest. Middle and little fingers ride on
  the index and ring bones, as for Mixamo.
- **Save Map JSON** writes the match with your rig's own bone names, for editing by hand if ever needed.
- Rest-pose matching now decides what a limb is from the game skeleton, so rigs whose own tree differs from
  Mixamo's (Biped thighs on the spine, deform-only Rigify) no longer tilt the body. Mixamo results are unchanged.

## What the unit editor checks before a build (added by a separate AI, roadmap A7)

The unit editor (phar_scan) lists, before you build, problems you would otherwise only see in battle. The add-on now
writes the numbers it needs:

- **Through the shield or the kilt.** Every clip written by Export Pharaoh Animation or Batch Retarget gets
  `checks` in `clips.json`. `shield`: when the left hand holds a weapon bone all clip long (the shield's
  `be_prop_2` in the sword-and-shield sets), CA's shield outline (measured on CA's generic Egyptian shield, 57 x 86 cm)
  is put on it and the right arm and hand, both legs and the head are tested against it every frame: `frames` in
  which something goes into it, `through` (frames in which a part passes right through), `worst_cm` and `parts`.
  `kilt`: frames in which a leg is still inside the back panel (as written, after the kilt rule) or a front flap.
  Bone level only: a much bulkier mesh than CA's can still show through when these say 0. On our Mixamo
  sword-and-shield clips the kilt reads 0 (before the kilt rule: 5 to 8 cm in walks and runs); the forearm-strapped
  shield takes the left knee in the run (24 cm in 4 of 15 frames) and the slash, which the editor flags.
- **The look and the detail levels.** "Looks Like CA?" (with an Output Folder set) and the detail-level check of
  Export Pharaoh Unit write what they found into `unit_checks.json` in `<Output Folder>/textures`, the folder you
  give the editor as the unit's art. The editor shows too-bright or too-shiny parts and a detail-level WARN.
- The editor also flags, from the clips themselves: a walk or run made in place, one played much faster or slower
  to keep CA's pace, feet that slip while planted, an attack without a blow or with a guessed blow far from CA's, and
  a death that doesn't fall clearly or doesn't end on the ground. Warnings never stop a build.
- **Previews.** The editor's section 10 shows a short looping grey picture of the unit doing each action that plays
  your clip (and any CA action on demand), made in Blender in the background, with the blow framed red. It uses the
  Blender that renders unit cards (out/blender_path.txt, or the newest under Program Files).
- Check 26 tests the shield and kilt numbers (an exported walk, a hand pushed through a shield, a kilt panel turned
  into the legs, a shield held clear) and `unit_checks.json`.

## Charge attacks and several blows (added by a separate AI, v0.7, roadmap D2 and D3)

- **Leaping charge attacks.** An attack whose soldier ends 1 m or more forward (Mixamo's sword-and-shield attack
  leaps 3.3 m) is now written twice: `<name>_jump.anim` keeps the leap (role `jump attack`), and `<name>.anim` has
  the travel taken off as before (role `attack`). CA's jumping (charge) attacks all travel 2.5 to 4.4 m, and feet
  slide 0.3 m with the leap kept against 1.6 m with it taken off. The unit editor puts `_jump` clips in CA's
  jumping attacks (slots 530-533) and the in-place one in the standing attacks. A name with jump, leap, lunge or
  "charge attack" also makes a clip a `jump attack`; its travel is kept.
- **Several blows.** Every marker whose name starts with IMPACT is a blow: duplicate the IMPACT marker (Blender
  names the copy IMPACT.001) for a second swing. The one named IMPACT is the main blow. `clips.json` gets
  `impacts` (seconds), `impact_roots`, `main` and `travel_m`; `impact` stays the main blow for older editors. The
  unit editor fits CA's timing piecewise through every blow; a blow CA's clip has no partner for gets a copy of CA's
  damage point and swing sounds.
- **Guess Impacts** (the Guess button beside Mark Impact Here) puts the guessed blows on the timeline as IMPACT,
  IMPACT.001... markers, so you can see them, drag them or delete one. The guess now follows the weapon set's own
  weapon bone (be_prop_0 for two-handed and spear sets) and skips the first and last 0.1 s: on CA's 55 attacks the
  median error went from 0.056 s to 0.041 s, and 46 of 55 are within 0.1 s (36 before). A second blow counts when
  it swings at least 65% as fast as the main one, is at least 0.5 s from it, the weapon slows down in between, and
  it moves forward or down (a wind-up goes back and up). A kick is not found; mark it yourself.
- Check 23 tests the markers, the `_jump` copy and Guess Impacts. The unit editor's side has its own test,
  `py test_anim_timing.py` in phar_scan, run on the samples "Extract animation samples.bat" writes: every CA timing
  file reads and writes back byte for byte, and blows pair as described. Not yet tested in game: whether a second
  IMPACT_POS deals damage or only plays the hit.

## Capes and shoulder pads (added by a separate AI, v0.7.0)

- **The cape swings and trails.** Exported Pharaoh clips move the rig's cape bones (cape_0, cape_1 and the three
  strands down the back, cape_left/middle/right_0 and _1) as a light spring chain: it hangs from the upper back,
  streams back more the faster the soldier goes, sways in the walk, and is kept behind the buttocks and legs, so the
  heel that kicks up in a run no longer goes through it. Clips that loop (stand, walk, run, charge, or any clip that
  ends in the pose it starts in) loop with no jump. Against CA's own hand-keyed capes this cuts the mean error from
  19.9 to 14.8 degrees (walk 15.9 to 14.4, run 19.3 to 11.7, attack 26.1 to 16.2). The shoulder pads turn with half of
  the arm's swing, as CA's do (error 14.2 to 11.3 degrees). No setting; the export report says how far the cape swung.
  A cape or pad the action keys itself (by hand, or a CA clip loaded onto the rig) is written as keyed. A unit with
  nothing on these bones is not affected. Blender itself still shows the cape stiff: the motion is added when the clip
  is written (load the written clip back to see it).
- **Cape or Cloak** (Armour on CA's bodies box). CA's bodies carry no cape weights, so Weights from CA Body never
  reaches these bones. Select your cape and press it: the parts of the mesh that hang down the back (or, in Edit Mode,
  the vertices you selected) are weighted to the cape bones by height (cape_0 at the top, down to the strands' ends)
  and by side (left, middle, right strand, blended between), and the top and front edges blend into the body's
  weights. The body, kilt or pelt in the same mesh are left alone. **Shoulder Pads** next to it does the same for
  pads (a mesh that is the pads, or the pads' vertices selected in Edit Mode). Both bind the mesh to the rig if it is
  not yet.
- Tried and left out: a pull toward hanging straight down (measured against the pelvis's heading), meant to keep the
  cape from sticking out behind a strongly leaning run. It made CA's clips worse (mean 14.8 to 15.4, 17.4 and 19.0
  degrees at weights 0.1, 0.2 and 0.3; CA's capes follow the spine in the stand and in attacks rather than hanging
  straight) and did not lower the cape in our Mixamo run either (the cape then pressed into the buttocks and was
  pushed out). A version scaled by the travel speed gained only 0.2 degrees, so it is off (`hang` in
  core/cape_motion.py). Jump attacks with the legs folded high behind can still touch the cape.
- Scripts: `export_action(..., cloth=False)` writes the cape and pads as the action has them.

Check 24 checks it: a walk swings the cape and pads and loops with no jump, a proxy cape weighted with Cape or Cloak
keeps out of the legs at least as well as at bind (and, given CA's clips, clears CA's run where the cape at bind
does not), a hand-keyed cape is kept, and the weights sum to 1. Set `CA_ANIMS_DIR` to a folder with CA's
hu1_sws_walk_01, run_01 and attack_01 clips to also score the rule against CA's capes (limits 16, 13 and 18 degrees).
In the game: give a unit a cape (weighted with Cape or Cloak), use the written walk, run and charge, and watch from the
side at the slowest speed: the cape trails more as he speeds up and no heel comes through.
## Bows, slings and javelins (added by a separate AI, roadmap D6, parts P1 and P0)

A soldier who shoots needs the game to know when the arrow, stone or javelin leaves the hand and where from. The
replaced CA clip's timing file says that (FIRE_POS); the unit editor now moves it onto your clip.

- **Make a missile unit by copying one.** In the unit editor, copy one of the game's archers, slingers or javelin men.
  Its animations already have every shooting action; section 10 lists them under **Shooting** (aim, aim to stand,
  stand to aim, fire, fire while moving, and the moves into and out of the shooting stance). Your walks, runs and
  melee clips go in as before, and CA's shooting clips stay unless you give an action your own.
- **Mark Release Here** (panel 2, under Mark Impact Here) puts a marker named RELEASE on the action: the moment the
  projectile leaves. **Guess** beside it puts the marker where the export would guess it. Without a marker, a clip
  named fire, shoot, throw, recoil or release (role `fire`) gets a guessed release: where the right hand moves fastest,
  0.05 s earlier for a bow (the string hand flies back after letting go), 0.04 s later for a sling, 0.06 s later for
  a javelin. On CA's bow and sling fire clips that guess lands within 0.02 s of CA's own moment.
- Clips named aim, overdraw or draw arrow get the role `aim`. A fire or aim clip that walks (faster than 0.5 m/s) gets
  no role: moving fire is not built yet.
- **clips.json** gets `release` (seconds), `release_how` (marked or guessed), `missile` (bow, sling or javelin: from
  the clip's name, else the Weapon it was baked with, else bow), `release_hand` (the bow hand, or the throwing hand)
  and `release_point` (that hand against the soldier's root at the release, game axes).
- **Weapon: Bow** holds the bow in the left hand (be_prop_3) and the arrow at the right-hand nock (be_prop_4), at the
  grips measured from CA's archers (within 0.04 cm and 0.2 cm). **Weapon: Javelin + Shield** holds the javelin in the
  right hand (be_prop_5, CA's own grip varies 1.4 cm) and the shield on the forearm. Other choices are unchanged.
- **In the unit editor** a fire clip of yours replacing a CA fire clip gets CA's timing fitted around its release
  instead of a blow: the shot, the arrow in the hand vanishing, the hand-overs (also the keys inside CA's newer dock
  entries) and the sounds all move with it. The shot leaves from your bow hand (bows) or throwing hand (javelins)
  with CA's offset from that hand, and from CA's point moved with the root for slings (CA uses one fixed point for
  slings). Predicting one CA bow clip's launch point from the other's this way is 11.5 cm off. A fire clip with no
  release is stretched evenly, with a note. **Use my clips** puts `fire` clips in the fire actions and `aim` clips in
  the aim loop.
- Not yet (parts P2 and P3 of the design): the bow string and sling cords keep CA's timing (they are separate prop
  clips), moving fire and the stand/aim transitions keep CA's clips, and a custom bow mesh shows only outside the fire
  clip (CA's fire clip swaps in its own bow model).
- Check 27 tests Mark Release, the guess, the roles, the bow grips and, with CA_ANIMS_DIR, the guess and grips on
  CA's own clips. The editor's side: `py test_anim_timing.py` in phar_scan (checks 8 to 11: every missile tag reads,
  CA's bow, sling and javelin fire files retimed onto other CA clips, the Shooting actions and Use my clips).

### Missile weapon types and fire-clip checks (added by a separate AI, roadmap D6 round 3, "missile2")

- **Start Here: "What does this unit fight with?"** now also offers **Bow**, **Javelins and Shield** and **Sling
  (shield optional)**. Each sets the Weapon (a new **Sling (+ Shield)** choice holds the shield on the forearm; the
  sling has no bone in the hand, its cords are CA's own prop), gives a Mixamo shopping list (the fire clip is needed,
  the aim loop and melee are nice to have: CA's are kept) and names the CA unit to copy in the unit editor:
  Upper Egyptian archers (`hu1_basic_sword_and_longbow`), Kaskian javelin throwers
  (`hu1_basic_sword_and_shield_javelin`), Seafaring slingers (`hu1_basic_sling_and_shield`), each with alternatives
  (Royal Archers, Medjai archers with shields; Seafaring javelinmen, Phrygian skirmishers; Hittite slingers, Lower
  Egyptian militia slingers). These were checked in CA's animation tables (fire and aim actions from the bow,
  javelins and sling folders) and the Assembly Kit (ordinary Pharaoh missile foot units that play those tables).
  Mixamo has no named bow or sling pack that could be vouched for here, so the list says "e.g." (search "bow",
  "arrow" or "throw"). Clip names with bow, arrow, archer, javelin or sling pick the type.
- **Make Animations from Folder** lists fire and aim clips under their roles with the release, e.g.
  "bow_aim_recoil (the arrow leaves at 0.42 s, guessed)", and the warnings below.
- **The fire-loop check.** A fire or aim clip loops (CA's fire clip starts and ends at full draw), so each hand
  must end within 5 cm of where it starts, against the root. Otherwise the report and the unit editor warn: trim the
  clip to start and end in the same pose.
- **The shot-line check and Face the Shot Forward** (panel 2, under Mark Release Here; on by default). The game
  launches the shot straight ahead. For a bow, the line from the string hand to the bow hand at the release (over the
  whole clip for an aim loop) must be within 20 degrees of forward (CA's own archer: 13 degrees). A bow clip that
  shoots further off (a Mixamo archer standing side-on) is turned about the up axis at export, the whole body round
  the root, and clips.json records `turned_deg`. With the option off it is written as it is and warned. For a
  javelin the line from the throwing shoulder to the hand at the release is checked against 35 degrees (CA's throws:
  3 to 29 degrees) and only warned; slings are not checked (the pouch whips round).
- clips.json's `checks` gets `missile`: `loop` (`gap_cm`, `hand`, `off`) and `shot` (`deg`, positive to the soldier's
  right, `off`, `kind`).
- **The bow string and sling cords (part P2, in the unit editor).** CA's fire clip plays a second clip on the
  weapon's own model; it is now fitted to your release the same way as the timing file (written beside your clip as
  `<clip>_slot<N>_prop1.anim`). If the game's files don't have it, CA's is kept with a note. Still not done: the
  sling cords are not moved onto your hand, a custom bow mesh is swapped for CA's while firing, moving fire (P3).
  (Round 5 below adds the sling cords at your hand and moving fire.)
- Check 30 tests the three types, the turn and the warning, the loop warning, the batch report and, with
  CA_ANIMS_DIR, that CA's own bow and javelin fire clips pass both checks. The editor's side: tests 12 to 14 of
  `py test_anim_timing.py` in phar_scan.

### Chariot crew clips (added by a separate AI, roadmap D10 P1, "chariot2")

- **Who moves: Foot soldier / Chariot crew (stands on the chariot)**, in Start Here and in panel 2 under Mark
  Release Here. Foot soldier (the default) changes nothing. With Chariot crew every Pharaoh `.anim` export (Export
  Pharaoh Animation, Batch Retarget, Make Animations from Folder) pins the clip to the chariot (`core/crew_clip.py`):
  the root's first-frame facing and its height go into the bones hung on the root, its travel and later turning are
  taken off, and `animroot` stays at the origin with no rotation in every frame, as in CA's crew clips (measured on
  `hu1_wm_chariot01_bow2_stand_01`: root fixed in all 105 frames, hips 0.91 m). The game glues the crewman to the
  chariot's crew bone, so any travel would walk him off it. The pose is not changed; the built-in rig's hips come
  out about 0.92 m up.
- A walk or run exported this way loses its role (a crewman doesn't walk); attacks get no `_jump` copy; a bow's fire
  clip keeps its release (Mark Release Here or the guess), so the unit editor fits the shot to it as for foot archers.
- clips.json marks each such clip `"attached": {"travel_removed_m", "turn_removed_deg", "hips_m"}`; the export
  report says how much travel was taken off. Make Animations from Folder says the clips are for a chariot crewman,
  leaves walks and runs out of "Missing for a full unit", and points at the editor's **Chariot and crew** section,
  where each crewman can get his own animations from these clips (stand and idles, fire in the four directions,
  spear attacks, shield up; the editor turns one clip to each direction).
- Check 32 tests a walk as Foot soldier (still travels) and as Chariot crew (root fixed, no travel, hips 0.8-1.0 m),
  a bow fire clip keeping its release marker, Make Animations' summary, and with CA_ANIMS_DIR that CA's own crew
  stand clip is already pinned. The editor's side: `py test_chariot_anim.py` in phar_scan. Not yet tested in game.
### Fire while moving, your own shooting-stance moves, Join Clips (added by a separate AI, roadmap D6 round 5, "missile3")
Design: docs/designs/missile3.md.
- **Fire while moving.** A fire clip whose root walks forward faster than 0.5 m/s, or one named like "moving fire",
  "walking shoot" or "throw moving", gets the role `moving fire` (before, a walking fire clip got no role). It gets
  a release and the fire-clip checks like a standing fire. The unit editor's Use my clips puts it in "fire while
  moving" (slot 1898) and holds its root in place there (written as `<clip>_slot1898.anim`): CA's own clips for that
  action stay in place with their legs frozen, because the game lays their upper body over the walk. Its timing file
  is fitted to your release like the standing fire's.
- **Into and out of the shooting stance.** Clips named like aim start / start aim / stand to aim / equip bow get the
  role `aim start`. Clips named like aim end / aim to idle / shoot stand to / disarm bow get the role `aim end`. Use my
  clips puts aim start into the three "into the shooting stance" actions (1801, 1804, 1808) and aim end into the
  three "out of it" actions (1802, 1803, 1807). The arrow or javelin in the hand is shown and hidden on CA's timing
  there, as in the fire and aim clips.
- **Join Clips** (panel 2, under Mark Release Here). Pick a Draw clip (optional), an Aim (hold) clip (optional) and a
  Release clip, all actions on the TW rig, then press **Join into Fire Clip**.
  - It makes one new action, `<release>_fire`: the clips end to end, with a 4-frame cross-fade at each seam.
  - The release clip's RELEASE marker is carried over. Without one, the release is guessed on the release clip alone.
  - **Start at Full Draw** (on by default) joins them as release, draw, aim. The clip then starts and ends at full
    draw, as the game's own fire clips do, so it loops after the aim action without a jump. Turn it off to keep the
    order draw, aim, release.
  - Only the bones the chosen clips key are keyed, so the kilt and cape rules still apply.
  - The report gives the length, the release and how far the hands end from where they start. Export the new action
    with Export Pharaoh Animation.
- **Sling cords at your hand** (unit editor). The sling's own clip (its cords) is fitted to your release, as before.
  It is now also moved, frame by frame, by how far your right hand is from where CA's was, so the cords hang from
  your soldier's hand. Only the position is moved; the cords keep CA's swing. The stone still leaves from CA's sling
  point.
- Check 36 tests the names, the walking fire clip's role and release, Join Clips (length, marker, seams, keyed
  bones, Start at Full Draw, the operator) and, with CA_ANIMS_DIR, CA's own moving fire clip. The editor's side:
  tests 15 to 17 of `py test_anim_timing.py` in phar_scan.

## Pharaoh animations: the game's own files (added by a separate AI, v0.6.0)

Retargeted clips can now go straight into the game, with no AssetEditor step.

- **Export Pharaoh Animation** (panel 2, under Retarget) writes the TW rig's active action as a `.anim`, the game's own
  clip format (version 7, humanoid01, 20 FPS, every bone keyed), to `<Output Folder>/anims/pharaoh`.
- **Batch Retarget** with **Write Pharaoh .anim Files** on (the default for Pharaoh) does the same for every clip in the
  folder.
- Both keep `clips.json` beside the files: each clip's length, how fast and which way it travels (forward, backward,
  sideways, still) and a guessed role (stand, walk, run, charge, attack, death, celebrate) from its name or, failing
  that, its travel. A walk or run that goes backwards gets no role.
- The unit editor's section 10 reads that folder ("Your clips"): give a clip to an action and it replaces CA's clips
  there. It keeps the replaced clip's hand poses, weapon docking and sounds.
- Checked: a clip written and read back lands every bone where the Blender action put it (check 16). CA's own clips
  survive a read and rewrite through Blender within 0.003 degrees.
- The skirt bones keep their bind pose; making them follow the thighs measured further from CA's than leaving them.

**Attacks (v0.6.1).**
- **Mark Impact Here** puts a marker named IMPACT on the action at the current frame: the moment the blow lands.
  The game deals the damage there.
- Without a mark, a clip named as an attack gets a guessed impact: the middle of the step where the weapon moves
  fastest against the soldier's root. On CA's hu1_sws_attack_01 the guess is 0.825 s; CA's own mark is 0.828 s.
- The impact goes into `clips.json`. The unit editor uses it to move the replaced CA clip's damage, camera shake
  and swing sounds onto your clip.
- **Attacks Return** (on by default): CA's attacks step in and back, ending where they started. A clip named as an
  attack that travels has its travel taken off evenly over its length. That takes off 3.3 m for Mixamo's jumping
  attack, so its feet slide; the slash hardly travels.
- Check 17 tests the mark and the return.

**Shield hold.** Mixamo's sword-and-shield pack holds the shield strapped along the back of the forearm, fist upright.
CA's clips grip it with the knuckles pointing through the shield, so CA's measured grip turns the shield flat, like a
tray, in Mixamo's poses. The new default weapon set for Pharaoh, **One-Hand Weapon + Shield (Mixamo hold)**, lays
be_prop_2 along the forearm instead:

- the shield's face points out from the back of the hand;
- it sits 8 cm out from the bones and 12 cm lower;
- measured on the idle, walk and slash clips with CA's shield, no hand or forearm vertex comes through it.

The CA grip is still in the list for clips made with CA's hold.

## Horsemen: rider clips (added by a separate AI, builder "cavalry", roadmap D10 P2)

A copied CA horsemen unit can wear your model (section 7 of the unit editor; the horse stays CA's) and play your
own rider clips. A rider's clip is not a foot clip: in CA's rider clips the root carries the horse's whole path
(walk 1.3 m/s to gallop 9.6 m/s) and the hips sit 1.5-1.7 m up in the saddle with the legs in the stirrups.

- **Clip is for** (panel 2, above Export Pharaoh Animation): **Foot soldier** (the default, as before) or **Rider (sits
  on a horse)**. Rider writes the clip seated: no travel, the hips at 1.66 m and the thighs, shins, feet and kilt in
  the seat measured on CA's rider walk (core/rider.py, numbers only), your upper body upright as you made it, and
  every weapon bone kept where it was against the hand (or body part) holding it. `clips.json` marks it
  `"seat": "rider"` and keeps its role (walk, attack...) though it doesn't travel. Batch Retarget and Make
  Animations from Folder honour it too.
- The unit editor (section 10 of a horsemen unit) then seats every clip put in a rider action on the CA rider clip it
  replaces: CA's length and path (so rider and horse stay paired), CA's hips and legs frame by frame, your upper body
  stretched to fit. Use my clips fills the rider actions by role; deaths stay CA's.
- Check 33 tests the seated export (animroot still, hips at the saddle on every frame, legs in the seat, upper body
  and weapon bones unchanged against the body, clips.json). The editor's side: `py test_rider.py` in phar_scan.
- Not yet tested in game. Your own horses, and clips for the horse, are not part of this.

## Horse clips of your own (added by a separate AI, builder "horseanim", roadmap D10 P3 part P1)

Mixamo has no horses, so a horse clip starts from one of CA's (or from another four-legged rig). On the horse rig
(**Add Pharaoh Horse Rig**), panel 2 shows two more buttons under **Who moves**, which now also offers **Horse**:

- **Import CA Horse Clip**: one of CA's horse clips (the unit editor's **Copy CA's horse for Blender** now also copies
  one per role into its `clips` folder) becomes an action on the horse rig, the scene's frame range is set to it and
  Who moves becomes Horse. Edit it as any action: a prouder neck, a bigger rear.
- **Export Pharaoh Animation** with Who moves: Horse writes a horse01 clip (99 bones, 20 fps) and lists it in
  `clips.json` (`"skeleton": "horse01"`, its role: stand, idle, walk, trot, canter, gallop, charge, attack, jump
  attack). An imported CA clip keeps CA's length and its root path on every frame: riders and chariots are paired
  with it frame for frame (measured on the user's game: all 310 rider/horse clip pairs have the same frame count, and
  all but the deaths the same path). A changed frame range is refused in plain words; so are Horse on the soldier rig,
  another choice on the horse rig, and Batch Retarget with Horse.
- **Retarget Quadruped Clip** (a first pass): the Source Rig's active action, from another four-legged rig, onto the
  horse rig: the four legs are found by shape (front/hind, left/right), hips, back, neck, head and tail by shape and
  name, each bone turns from its rest pose as its source does, the travel is scaled by hip height. It exports as Horse
  without a CA clip behind it; the unit editor fits it to CA's length and path of each action it fills.
- Reads CA's older version 5 clips too (CA's own trot, `hr1_trot_01`, is one). Check 41 tests it (with CA_REAL_DIR
  pointing at CA's horse clips it round-trips up to 12 of them). The editor's side: `py test_horse_anim.py` in
  phar_scan. Design: `docs/designs/horseanim.md`. Not yet tested in game.

## Your own chariot body (added by a separate AI, builder "chariotbody", roadmap D10 P3)

Design: docs/designs/chariotbody.md. Panel 3, box **Your chariot body**. Untested in game.

- A Pharaoh chariot's model is skinned to the chariot's own skeleton (`warmachines/chariot/<folder>/tech/<model>.anim`,
  35 bones on 53 of CA's 54 chariot skeletons: wheels, pole pivot, crew and horse attach points). The rule here:
  **the skeleton is never written.** You start from a CA chariot and keep its skeleton, so wheels, pole and attach
  points stay exactly CA's and the crew and horses keep working.
- **Import CA Chariot**: pick the `chariot.json` the unit editor's "Copy chariot for Blender" wrote (or a chariot
  `.rigid_model_v2` with `tech/<name>.anim` next to it). You get the chariot rig (every bone where CA put it) and CA's
  chariot as meshes of yours on it, with CA's textures. The rig remembers CA's detail levels, attach points and texture
  paths (`core/chariot_body.py`).
- Reshape, add and repaint the meshes; **do not move the bones**. New pieces: parent them to a bone (Bone parent: a
  wheel piece to `wheel_left_0`, say), weight them yourself, or leave them: the export gives an unweighted vertex the
  bone of the nearest weighted vertex. A new piece takes the textures of CA's first part unless it uses one of the
  imported materials.
- **Export Chariot Body** (select the rig or one of its meshes) writes `<Output>/chariot/<name>.rigid_model_v2` and
  `<name>_chariot.json`: Pharaoh's model version 7 with CA's skeleton name and bone order, 2 bone weights per vertex
  (CA's chariot materials are "weighted2"), CA's number of detail levels at CA's distances, each cut to CA's share of
  triangles, CA's attach points and texture paths in every part. It refuses a moved bone (over 1 mm) or vertices on
  bones the chariot doesn't have, and warns when your chariot is more than 15 % longer, wider or higher than CA's
  (the crew stand and the horses pull at CA's places) or has over 1.5 x CA's triangles.
- Check 38 builds a CA-shaped chariot itself (no CA files needed) and tests the import, the export and the refusal.
  The unit editor's side (pointing a copied chariot unit at your body): `py test_chariot_body.py` in phar_scan.

### Your own chariot textures and wreck (added by a separate AI, builder "chariottex", round 8)

Design and measurements: docs/designs/chariotbody.md, round 8 addendum. Untested in game. CA's textures and CA's wreck
stay the default.

- **My own textures** (checkbox in the box, kept on the chariot rig; select the rig to see it). On, Export Chariot
  Body also writes the four Pharaoh textures of every material on the chariot meshes next to the model
  (`<name>[_<material>]_diffuse/specular/normal/mask.dds`, 2048 px, the same DDS formats as CA's chariot textures:
  diffuse and specular BC3 sRGB with a DX10 header, normal and mask DXT5, 12 mip levels), using the Export Pharaoh
  Textures code: a CA texture you did not touch is copied byte for byte, a repainted one is written from its pixels.
  The model's parts then name those files; the unit editor puts them into the mod (`core/chariot_tex.py`).
- **Export Wreck**: your chariot as the wreck left on the field, written as `<name>_destroyed.rigid_model_v2` (+ a
  `_destroyed.json`) next to the body. It takes the meshes **as they are posed now**: pose the chariot rig (tip the
  body, drop a wheel) first if you like. The model is written the way all 49 of CA's chariot wrecks are: no bones
  (header "building"), static vertices, each detail level stored around its own centre, the chariot's detail levels
  and textures (yours with My own textures on: run Export Chariot Body first). When "Copy chariot for Blender" copied
  CA's wreck, its header and detail levels are copied too (`core/chariot_wreck.py`). The unit editor uses your wreck
  only if CA's wreck of that chariot is the same kind of model; otherwise CA's stays.
- The break-up (the pieces flying when the chariot dies): see the next section (round 9).
- Check 42 tests both on a made-up chariot; with `CA_REAL_DIR` also on every real chariot there, comparing the wreck
  with CA's own wreck where one was copied.

### Your chariot's break-up (added by a separate AI, builder "breakup", round 9)

Design and measurements: docs/designs/breakup.md. Untested in game. CA's break-up stays the default. When a chariot is
destroyed the game flies a separate model apart with a clip (CA's `<model>_destruct`), then leaves the wreck. Two
buttons in the "Your chariot body" box (`core/chariot_breakup.py`):

- **Break-up Pieces**: cuts your chariot (as it is now, at rest) into the pieces CA's chariot flies apart into: each
  face goes to the CA piece whose surface is nearest; a loose part that is mostly one CA piece stays whole. One object
  per piece in the collection "Your break-up", with the number of CA's piece in its custom property `tw_breakup_bone`
  (-1 keeps a piece where it is). The pieces are keyed to fly as CA's do: play the timeline from frame 1. You may edit
  their faces, separate or join pieces, or change a piece's number.
- **Export Break-up**: writes `<name>_destruct.rigid_model_v2` (+ a `_destruct.json`) next to the body, in the format
  of CA's break-up (no bones, one static part per piece whose matrix index is its piece in CA's clip, CA's detail level),
  flying with CA's own clip, and wearing the body's textures (yours with My own textures). If you have not cut pieces,
  it cuts them first (kept, hidden), so after Export Chariot Body one click gives your chariot a break-up. It also
  writes the wreck **where your pieces land** (CA's wrecks are made that way), unless Export Wreck already wrote one.
- Needs CA's break-up copied with the chariot (the unit editor's Copy chariot for Blender does it): import the chariot
  from that chariot.json. 13 of CA's chariots have an empty break-up clip (nothing flies): refused in plain words.
- Measured on CA's 49 break-ups: the break-up and the wreck sit 0.6 m further forward than the chariot model itself.
  Export Break-up writes the same; Export Wreck now adds the 0.6 m too, so the wreck lies where the chariot stood.
- The unit editor uses your break-up only if it was cut by the break-up of the unit's own chariot and every piece is
  one CA's clip flies; otherwise CA's pieces fly, with a warning. Check 48 tests it on a made-up chariot; with
  `CA_REAL_DIR` also on every real chariot there (frame 0 on CA's chariot, the landing wreck against CA's wreck).

## Your own horse (added by a separate AI, builder "horse", roadmap D10 P3)

Horses move on the game's horse skeleton (horse01, 99 bones), not the soldier's. The add-on does not carry it (its
bone names and pose are only in the game's files), so it reads it from the game's own skeleton file:

1. In the unit editor, on a copied horsemen or chariot unit ("Rider and horse" / "Chariot and crew"), press
   **Copy CA's horse for Blender**: CA's horse (models, textures), `horse01.anim` and a `parts.json`.
2. Panel 1: **Add Pharaoh Horse Rig** (round 7, built in), or **Add Rig from Skeleton File** with that `horse01.anim`:
   the horse rig, bones where CA's horse has them, becomes the Target Rig.
3. **Import CA Model** with that `parts.json` (as reference), put your horse over CA's (move, scale), select it and
   **Weights from CA Body**: it bends like CA's horse.
4. **Export Pharaoh Unit**: the model on horse01 (4 LODs), textures and a far-away stand-in (a cut-down copy; the
   stand-in made of shapes is for soldiers).
5. In the editor, **Horses: my horse folder** with that folder. The unit's horses (both on each chariot) wear it and
   move with CA's horse animations. Not yet tested in game.

Any other game skeleton file works the same way (the rig keeps the file's bone order, which is how a model names its
bones). Retargeting Mixamo clips still needs the soldier rig; horse clips stay CA's.

## Checked on CA's real chariots and horses (added by a separate AI, builder "realdata", round 7)

Design and facts: docs/designs/realdata.md and the "Measured on CA's own files" sections of chariotbody.md and
horse.md. Six real chariots and twelve real horse models were read (facts only; no CA file ships with the add-on).

- **Add Pharaoh Horse Rig** (panel 1, under Add Rig from Skeleton File): the horse skeleton horse01 (99 bones) from
  numbers the add-on now carries (`profiles/skeletons/horse01_rig.json`), the same rig Add Rig from Skeleton File builds
  from CA's horse01.anim. Step 2 of "Your own horse" no longer needs the copied file.
- **Chariot weights.** CA's chariots use 2 bone weights per vertex but store only the first; the second is 255 minus it.
  Import CA Chariot and Import CA Model now read them so: the pole joint's blended vertices (about 1 %) keep their
  split. Before, they came in wholly on one bone (or split wrong on the Hittite chariot). All six chariots now go
  Import CA Chariot -> Export Chariot Body with every weight, bone, LOD distance and triangle count as CA's.
- **Horse export.** A model on horse01 gets CA's horse distances 15 / 30 / 45 / 1000 m and CA's horse attach points;
  CA's horse models round-trip on the built-in rig (bones and weights within 1/255). Weights from CA Body takes a
  cavalry horse's coat (CA's "horse" slot) as the body, not its reins.
- Check 40: always tests the one-byte blend rule and the built-in horse rig; with the new setting `CA_REAL_DIR` (the
  folder the unit editor's Copy chariot / Copy CA's horse for Blender wrote) it round-trips every chariot and horse
  found there (INFO when not set).

## Your own ox or camel (added by a separate AI, builder "beasts", round 8)

Design and facts: docs/designs/beasts.md. The Sea Peoples' oxen chariot pulls with oxen (skeleton oxen01) and the
Ahlamu camel riders and pack camels ride camels (camel01). They now work like "Your own horse":

1. Unit editor: copy the unit, then in "Chariot and crew" / "Rider and camel" press **Copy CA's mount for Blender**
   (CA's ox or camel models and textures, its skeleton file and a parts.json).
2. Panel 1: **Add Pharaoh Ox Rig** or **Add Pharaoh Camel Rig** (one row under Add Pharaoh Horse Rig): the skeleton
   from numbers the add-on carries (`profiles/skeletons/oxen01_rig.json`, 110 bones; `camel01_rig.json`, 53 bones;
   measured on CA's own files: the same rig Add Rig from Skeleton File builds from them, 0.000 mm).
3. Import CA Model (parts.json), fit your animal over CA's, Weights from CA Body, Export Pharaoh Unit. A model on
   oxen01 / camel01 gets CA's distances 15 / 30 / 45 / 1000 m and CA's attach block (the ox: root, spine_1, spine_2,
   head, clav_left, clav_right like a horse; CA's camels have none).
4. Unit editor: **Mount: my ox / camel folder**. Your animal goes in CA's body slot; CA's animations, speed and sounds stay.

Check 45 builds both rigs and exports and reads back a box on each; with `CA_REAL_DIR` it compares the built-in rigs
with CA's oxen01.anim / camel01.anim and round-trips CA's ox and camel models found there. Not yet tested in game.

## Ox and camel clips of your own (added by a separate AI, builder "beastclips", round 9)

Design and facts: docs/designs/beastclips.md. Horse clips of your own (above) now work on the ox and camel rigs too:

- **Who moves** reads **Horse, ox or camel (on its rig)** (the same choice as before; horse files are written exactly
  as before). On **Add Pharaoh Ox Rig** / **Add Pharaoh Camel Rig** the import button reads **Import CA Ox Clip** /
  **Import CA Camel Clip** (the unit editor's **Copy CA's mount for Blender** now copies one CA clip per role into the
  `clips` folder for oxen and camels too).
- **Export Pharaoh Animation** writes an oxen01 (110 bones) or camel01 (53 bones) clip, 20 fps, every bone, CA's length
  and root path kept, and lists it in `clips.json` with `"skeleton": "oxen01"` / `"camel01"` and its facts under
  `"mount"`. A changed frame range, another choice on the animal's rig, and a horse clip on the camel rig are refused.
  Measured on CA's real files: every ox and camel clip is version 7, 20 fps; the camel riders' clips pair with the
  camel's frame for frame (28 of 30 pairs, the others a death and a combat idle), and the oxen pull the chariot.
- **Retarget Quadruped** maps onto the ox's and camel's own legs, spine, neck and tail.

Check 47 tests both animals (with `CA_REAL_DIR` it round-trips up to 6 of CA's own ox and camel clips each). The
editor's side: `py test_beastclips.py` in phar_scan. Not yet tested in game.

## Detail levels: checked, and switched like CA's (added by a separate AI, D11)

A few metres away the game swaps each model for its cut-down copies (LOD1-3). **Export Pharaoh Unit** now checks
how they look where the game shows them, by itself, in about 5 to 20 seconds:
- each level is drawn (grey, front and three-quarter) at the size the game draws it on a 1080p screen where it
  switches in, and compared with full detail. The whole soldier must keep 98 / 95 / 92 % of its outline at
  10 / 20 / 30 m, each part 95 / 85 / 70 %, a weapon also 75 % of its area (a thin blade fades). CA's Royal Khopesh
  Guards keep 98.9 / 96.9 / 93.2 % as a soldier; only their khopesh is below (it becomes a straight stick);
- a part with more than 1.2 vertices per triangle is named: it is flat-shaded, so every triangle corner is its own
  vertex and its detail levels save little (CA's parts stay under 1.14);
- the report line ends with "Detail levels: PASS (...)" or "WARN: ..." (a warning, never an error), and
  `<name>_detail_check.png` is written next to the export (each level enlarged with hard pixels, pixels lost
  against full detail red, added blue; also shown in an open Image Editor as "TW Detail Check").

**Check Detail Levels** reruns it on the last export (same Output Folder, name and "The model is"). **Smooth Flat
Parts** shades the selected meshes smooth, keeping edges over 30 degrees sharp (with nothing selected: the meshes the
last check named); Ctrl+Z undoes it. It is never done by itself, since a faceted look may be wanted. If the check
cannot draw (no graphics), it says "not checked" and the export goes on.

**Switch distances per part**, as CA's own files: body, armour, legs and the like 10 / 20 / 30 / 500 m; helmets and
hair (TW Slot Helm, or a mesh on the head bone) 3 / 6 / 14 / 200 m; shields 4 / 10 / 15 / 500 m; weapons (meshes on a
be_prop bone) 3 / 5 / 10 / 300 m. A part model (The model is: Parts) gets its kind's distances. In a whole-soldier
model, which has one set (10 / 20 / 30 / 500 m), a helmet keeps 27 % and a weapon 12 % of its triangles from 10 m on,
as CA's would show there. The simplification itself is unchanged (weighting it to spare edges measured worse).

Checked by check 21 of the check script.

## Armour on CA's bodies (added by a separate AI, v0.5.5)

Make only what the soldier wears, on CA's own body, so it fits, shares the army's skin (blood, mud, faces) and plays every
animation. Section 3, box "Armour on CA's bodies":

1. In the unit editor, set up the unit (section 8 "Look" picks its body, helmet...) and click **Copy parts for Blender**.
   It copies the previewed soldier's models and textures, read-only, into a folder, with a `parts.json`.
2. **Import CA Model**: pick that `parts.json` (or single `.rigid_model_v2` files). The parts load onto the Target Rig (TW),
   skinned, textured, in the bind pose, into a "CA reference parts" collection. They are marked as reference: Export
   Pharaoh Unit never writes them. Props on be_prop bones (weapons, shields) are left out.
3. Model or bring in your armour over the body.
4. **Weights from CA Body** (with your armour selected): each vertex gets the bone weights of the CA skin straight under it
   (along its normal, up to 12 cm; else the nearest point), at most 4 bones, normalised, and is bound to the rig. Choose
   "All CA parts" to take weights from helmets and armour too.
   **Skirt or kilt** (v0.5.6), for a skirt or kilt in one closed piece: import CA's kilt too (the Armor part of a
   kilted unit) so yours follows its skirt bones. The weights come from every CA part, CA's side-flap bones are left out
   (CA's kilts are wrapped, and those bones swing the flaps outward in attacks, which would fold a closed kilt into a
   wedge and tear its front), and the weights are smoothed. Without the tick, the report warns when a mesh follows the
   side-flap bones. Paint details such as an apron onto the kilt rather than modelling them as a separate layer: a
   layer just over the kilt sinks into it when the skirt bones swing.
5. **Export Pharaoh Unit** with **The model is: Armour only**: reference parts are skipped, no far-away stand-in is written
   (the unit keeps CA's, since its body is CA's), and the armour budget (8,200 triangles) applies.
6. In the unit editor, section 7: own model, mode "armour only". The armour goes in the Armor slot; body, head and the rest
   come from section 8.

Checked by check 11 of the check script: CA's body imported and exported again matches CA's file (positions to
half-float precision, every vertex's bones and weight shares, triangle winding); weights copied onto a shell round the
body match the body's own (median difference 0.000 on a single-layer body).
Check 12 checks Skirt or kilt on a made-up kilt with CA's skirt bones: no weight on the side-flap bones, at most 4
bones per vertex summing to 1, and smaller weight jumps between neighbouring vertices than without the tick.

## CA's parts library: Import CA Part (added by a separate AI, builder "armoury", round 10)

Use CA's own spears, swords, khopeshes, bows, shields and helmets instead of modelling them.

1. In the unit editor, section 8 (*Look*), click **Change…** on a slot and open the tab **CA's parts library**: search
   (khopesh, hittite helmet, two-handed axe…), pick a kind, click pictures to put parts in the slot (up to 6; the game
   gives each soldier one). Only parts that fit the slot are listed. **Copy for Blender** copies the picked parts,
   read-only, into `phar_scan/out/armoury/parts/<part>/` (model, textures, `parts.json`, picture).
2. In Blender, box *Armour on CA's bodies*, **CA's parts library**: the copied parts as a picture grid with a search
   and a kind filter (the folder is found through the **Unit Editor Folder** preference; or set it). **Import CA Part**
   loads the picked one onto the Target Rig:
   - a helmet, armour or legs: skinned to the rig as reference, like Import CA Model (or, with **Starting Mesh**, as
     yours to change, in its slot);
   - a weapon or shield: as reference on its prop bone (be_prop_1 right hand, be_prop_0 both hands, be_prop_2 the
     shield arm…), parented to that bone. In the rest pose it lies where CA builds weapons (at the rig's feet, exactly
     where Import CA Model puts it); in any clip baked with **Weapon Bones Follow Hands** it is in the hand, so you can
     fit your soldier's hands, arms and armour around it.
3. Nothing imported this way is exported: in game the slot of the unit's look holds CA's part itself.

Checked by check 54 of the check script: the library is listed and searched, a weapon imported onto be_prop_1 lies
exactly where Import CA Model puts it at rest and follows the bone when posed (under 0.001 mm), a helmet is skinned to
the head as reference and as a starting mesh in Helm, a weapon is never a starting mesh, an empty library is a plain
error; with CA_REAL_DIR, CA's khopesh (if one is there) is imported onto be_prop_1.

## Far away: a stand-in built from the parts (added by a separate AI, v0.5.9)

Past 500 m the game draws each soldier as one small "stand-in" model instead of its parts. CA's (checked on
`troy_imposter_tunic_small_shield`) is one part with its own small textures, levels 4 and 5 (500 m and 10,000 m),
178 / 88 triangles, every vertex on one bone, and **the weapon and shield are in it** (on be_prop_1 and be_prop_2).

**Export Pharaoh Unit** (Whole soldier or Parts) now builds it that way (**Far Away: Built from the parts**, the
default): a convex hull per body segment (head, torso, hips with the kilt, upper and lower arms and legs), each on one
bone, plus the weapons and shields imported with **Import CA Model** (they now come in as reference, in their
be_prop bone's own frame, at the rig's origin), cut down; then a 256 x 256 texture baked from the real meshes in the
bind pose (colour, metal and faction mask; Cycles). It writes `<name>_standin.rigid_model_v2` and
`<name>_standin_*.dds`; the unit editor packs both. **Cut-down copy** is the old way (the model decimated). With parts,
the first version of each slot is used. If it cannot be built, the export falls back to the cut-down copy and says why.

Checked by check 15 of the check script.

## The Pharaoh look (added by a separate AI, v0.5.8)

Box "Pharaoh look", for art that should sit next to CA's soldiers:

- **Set Up Faction Paint** (active mesh): each material gets a "TW Mask" image (a new black one if it has none) and
  you are put in Texture Paint on it, in Material Preview. **Primary / Second / Third / Erase** set the brush to red,
  green, blue or black: where the mask is red the game tints with the faction's primary colour, and so on.
  **Preview On / Off** shows the selected meshes tinted in the three colours next to it (change them to see other
  factions). The preview is a node group the export reads straight through: it never changes the textures. Save or
  pack painted masks with the .blend (Image > Save, or File > External Data > Pack Resources).
- **Bake Normals**: select the detailed mesh(es) (a sculpt, a subdivided copy, the original bought or Mixamo mesh),
  then the game mesh last. Cycles bakes their surface into a normal map per material of the game mesh, packed in the
  .blend and wired in, so Export uses it. **Reach** is how far apart the two surfaces may be (2 cm by default).
- **Looks Like CA?** (selected meshes): measures each material's textures as Export would write them and compares
  them with CA's own soldiers (measured from eight of CA's Pharaoh textures: body, wig, legs, bracelet, two armours, a
  helmet, boots): brightness (CA's whitest linen is 0.28 linear; whites brighter than that look like plastic in
  battle), metal brightness, gloss, surface detail in the normal map, faction colour on armour, texture pixels per
  metre (CA's 625-2,920) and triangles per part. The full report goes to the Text Editor ("TW Look Report"), what is
  outside CA's range to the issues list. CA's own unchanged textures (from Start from CA Model) are left out.

Also in 0.5.8: metal keeps 30% of its colour in the exported diffuse, as CA's metal does (it was black).

Checked by check 14 of the check script.

## Faction colours, marked for you (added by a separate AI, round 10, builder "factioncolours")

CA's soldiers wear each faction's colours on their bands, plumes and cloth: the game multiplies a part's colour by the
faction's first, second or third colour where the part's mask texture is red, green or blue (CA's masks: one colour
per pixel, red and green only, on 1-17% of an armour; the cloth under them is grey, 0.42-0.57 sRGB). In the "Pharaoh look" box, under
the faction paint buttons:

- **Auto Faction Colours** (select your meshes): where CA's parts are in the scene (Import CA Model of the unit you
  copy; the parts.json from the unit editor's "Copy parts for Blender" says where CA's masks are), each pixel of your
  part takes CA's mask at the nearest point of CA's parts within 4 cm (Reach): your kilt gets CA's band where CA's
  kilt has it. Otherwise a material named like cloth (linen, tunic, kilt, cape, banner...) takes the first colour and
  one named like trim (stripe, border, band, plume...) the second; metal parts and skin are left alone, and a part
  that already wears CA's own mask keeps it. The notes go to the Text Editor ("TW Faction Colours").
- **Faces: 1st / 2nd / 3rd / Clear** (Edit Mode): the selected faces (L picks a linked piece) take that colour, over
  their whole area in the mask, one colour only. No painting needed; the brushes stay for touch-ups.
- **Grey Under Faction Colour** (on by default, in the redo panel): the marked material is exported with its colour
  made grey under the mask, at CA's brightness, so the faction colour comes out clean (a red cloth under a blue
  faction colour would be near black). Materials not marked by these buttons export as before.
- **Ramesses, Seti, Tausret, Hatti, Irsu, Bay, Peleset, Sherden** set the preview to that faction's army colours
  (from the game's faction_uniform_colours); the magnifier lists every game faction's own colours once
  the unit editor has been opened (it saves out/faction_colours.json; set the Unit Editor Folder in the preferences).

Masks are kept in the .blend. The unit editor puts each texture set's mask into the part's material
(t_colour_mask_map) as before, keeps the copied unit's own special colours, and says in its build notes when a unit
has no faction colour at all. Checked by check 51 of the check script. Untested in game.

## A character in parts (added by a separate AI, v0.5.7)

A soldier of your own made of parts, each with versions the game picks from per soldier, so a unit is not clones.

1. **Start from CA Model** (box "Armour on CA's bodies"): pick the `parts.json` of "Copy parts for Blender" (or single
   models). The parts load as **yours to change**, into a "Your parts (from CA)" collection: CA's weights, its slot
   (Body, Helm, Armor, Boots, Bracelet, Amulet, Beard) and CA's textures as **Pharaoh texture nodes** (Image Texture
   nodes named "TW Diffuse", "TW Specular", "TW Normal", "TW Mask"). Weapons and shields stay CA's and are left out.
2. Change them and add your own pieces. Each mesh gets a **TW Slot** and a **Version** (box "Pharaoh unit", with The
   model is: Parts; shown for the active mesh). Meshes with the same slot and version are written as one model.
3. **Export Pharaoh Unit** with **The model is: Parts** writes `<name>_<slot>_<version>.rigid_model_v2` per slot and
   version, one far-away stand-in built from the first version of each slot, the textures, and `<name>_parts.json`
   (the list of parts; Import CA Model and Start from CA Model read it back).
4. In the unit editor, section 7: "parts, with versions". Slots your parts don't fill are emptied (the game's weapons,
   shield and quiver stay), or kept with "keep the copied unit's parts"; section 8 can fill them with the game's parts.

**Pharaoh texture nodes** work in any material: a node named "TW Mask" is that material's own faction mask (instead
of the scene-wide Faction Mask image); "TW Diffuse"/"TW Specular"/"TW Normal" are used as they are instead of being
worked out from the Principled BSDF. An unchanged `.dds` on disk is copied byte for byte (CA's compression and size
kept); a painted image is written from its pixels. A material with the custom property `tw_skin` (Start from CA Model
sets it on CA's body) is listed as skin in the parts list, so the editor gives it CA's skin material.

Checked by check 13 of the check script.

## Variety inside a unit: slots from collections, How often, colour variants (added by a separate AI, round 10)

CA's men are not clones: each slot of a look holds alternatives and the game draws one per man; CA writes how often an
alternative shows by repeating it (a 2:1 mix lists one twice). In the box "Pharaoh unit (no AssetEditor)":

- **How often** (the "x" beside Version, 1-9): how often the game gives a man this version against the slot's other
  versions. Export Pharaoh Unit (Parts) writes it into `<name>_parts.json` as `weight`; the unit editor writes it CA's way.
- **Slots from Collections**: tags every mesh from where it sits, so you don't set TW Slot and Version by hand. Put the
  meshes in collections named after slots: **Body**, **Helm** (or Helmet, Head, Hair), **Armour** (Armor, Torso),
  **Boots** (Legs), **Bracelet**, **Amulet**, **Beard**. Each mesh directly in one is a version (1, 2... by name); a
  collection inside it is one version named after it, its meshes worn together (Helm > `wig` > wig + headband). A name
  ending in `x2` makes it twice as common (`wig x2`). Meshes in no such collection are tagged from their names
  (`Helm.2`, `helm_wig`, `Helm.001` = version 2). Sets The model is: Parts and says what it couldn't place.
- **Export Colour Variant** (asks for a name): after Export Pharaoh Unit, recolour materials (or swap their images) and
  press it. Only the textures that changed are written, under the export's own file names, into
  `<unit folder>/variants/<name>/`; nothing changed is refused. The unit editor makes every model wearing a changed
  texture a twin over the same mesh (no second model), another alternative of its slot. Works for whole soldiers too.

Weapons and shields of your own are not parts yet (the game's stay). Checked by check 50 of the check script. Not yet
seen in game. Design: `docs/designs/variety.md`.

## Export Pharaoh Unit: no AssetEditor (added by a separate AI, v0.5.4)

**3. Export to AssetEditor > Export Pharaoh Unit** writes everything Section 7 of the unit editor needs to
`<Output Folder>/textures`, in one click and without AssetEditor:
- the four textures per material and `<name>_parts.json` (as Textures Only does);
- `<name>.rigid_model_v2`: the game's model, laid out like CA's Pharaoh soldiers: 4 LODs at 10 / 20 / 30 / 500 m
  (helmets, shields and weapons switch earlier, see "Detail levels") keeping about 100 / 55 / 27 / 12 % of the triangles (each made by simplifying the mesh, symmetry and weights kept),
  4 bone weights per vertex, one part per material named as AssetEditor names them, CA's attachment points;
- `<name>_standin.rigid_model_v2`: the far-away stand-in, about 300 and 150 triangles, which the game draws past
  500 m (the variant's `low_poly_filename`). Its texture paths are filled in by the unit editor when it packs it.

The model writer was checked against AssetEditor's glTF import of the same mesh: positions within one step of the
format's 16-bit floats, the same UVs, normals, triangle facing and tangent directions, weights within 1/255; and
CA's own Pharaoh models read and write back byte for byte. The skeleton is the scene's `//skeleton//` marker
(humanoid01s for Pharaoh soldiers); both Pharaoh bone tables are in `profiles/skeletons/pharaoh_bone_tables.json`.

## Fit to TW Proportions (added by a separate AI, v0.5.3)

Mixamo bodies are built differently from CA's `humanoid01`: after Auto-Align the Mixamo joints still sit 2-6 cm
from the game's (the X Bot's elbow 5.8 cm, its shoulder 6.5 cm). The game bends the skin at its own joints, so
without fitting the elbows, knees and wrists fold a few centimetres off and a weapon sits off the hand.

With **Fit to TW Proportions**, Move Mesh Skin to TW Rig reshapes the mesh as it bends it:
- each limb, spine, neck and finger segment turns and stretches (or shortens) along its length so its next joint
  lands on the game's; thickness is kept, and the head, hands and feet keep their size;
- the hips, chest and hands, where several joints branch, get one smooth reshape that brings those joints as near
  as it can, squashing or stretching no more than 0.8x-1.25x in any direction; the next segment takes up the rest
  (CA's lower back starts only 8 cm above the hip joints, Mixamo's 17 cm);
- CA's collarbones start on the body's centre line, Mixamo's 4.5 cm out: their starts stay put and the collarbone
  stretches so the upper arm still lands on CA's shoulder (`fit_free_heads` in the bone map).

Measured on the Y Bot and X Bot: the skin around every checked joint sits on the game's joint within 0.6 cm of how
it sat on Mixamo's own; no face is turned over; 98% of triangles change area by 0.71x-1.53x.

## Triangle budget (added by a separate AI, v0.5.3)

A battle draws thousands of soldiers, so CA keeps them light. Full-detail triangles of CA's Pharaoh models: body
6,800, armour 8,203, hair 4,888, legs 1,108, bracelet 1,608 (a whole soldier about 22,600), khopesh 452, shield 560.
Mixamo's Y Bot is 55,320.

- Panel **3** shows the selected meshes' triangles against the **Triangle Budget** (Whole Soldier 23,000, Body,
  Armour, Hair or Helmet, Shield, Weapon, or Custom). **Validate** warns when it's over.
- **Reduce to Budget** simplifies the selected meshes until together they fit: UVs, skin weights (re-limited to
  4 bones, summing to 1) and left-right symmetry are kept, and pieces under 5% of the total are left alone. On
  the Y Bot: 55,320 -> 22,998 in under a second, the surface within 1.2 mm of the original. Ctrl+Z undoes it.
- AssetEditor's farther LODs are made from this (Default strategy: 65%, 30%, 10%), so they come out near CA's.

## Start Here: weapon types, Mixamo shopping lists, one button per job (added by a separate AI, roadmap A8, A9, A6)

**What does this unit fight with?** One choice sets four things:

| Weapon type | Panel 1's Weapon | Unit editor: copy (its animation table) | Mixamo clips |
| --- | --- | --- | --- |
| Sword or Khopesh and Shield | Sword or Khopesh + Shield | Royal Khopesh Guards (`hu1_basic_sword_and_shield`) | Sword And Shield pack |
| Spear and Shield | Spear + Shield | Upper Egyptian spearmen (`hu1_basic_spear_and_shield`) | Sword And Shield pack |
| Axe or Mace (with or without shield) | Axe, Mace or Club | Egyptian axemen, Tausret (`hu1_basic_axe_and_shield`) | Sword And Shield pack |
| Two-Handed Spear | Two-Handed Spear | Sabunagib spearmen (`hu1_basic_2handed_spear`) | clips holding one weapon in both hands, e.g. great sword clips |
| Two-Handed Axe or Hammer | Two-Handed Axe, Hammer or Mace | Levy axemen, Seti (`hu1_basic_2handed_axe`) | the same |

- The CA unit and table were chosen from CA's own animation tables: the table's attack actions play clips from that
  weapon's own folder (the spear table's attacks are spear-and-shield clips, the two-handed spear table's are two-handed
  spear clips, and so on), and the unit is an ordinary Pharaoh foot unit that uses it. CA's own axe-and-shield units
  play mostly sword-and-shield clips, which is why the Sword And Shield pack serves axemen too. Other units with the same
  table are listed as alternatives (big shields, clubs).
- Clip names are also read with the weapon's own words (a spear's "thrust" or "jab", an axe's "chop" or "smash" are
  attacks).
- `clips.json` gets `unit_preset`: the weapon type, the weapon set, and the CA unit and table to copy. The unit editor's
  section 10 shows it, and warns when the copied unit's table is made for another weapon (its other actions would
  hold that weapon).
- Panel 1's **Weapon** can still be changed by hand. The clips are then made for that weapon's type (or for none, with
  the older choices).
- Bows, slings and javelins are added to the same list later (roadmap D6).

**The Mixamo shopping list** names each clip to download, where it is (which pack), whether it must keep its travel,
and whether it's needed or nice to have. Exact Mixamo names are given only where real downloads show them (the Sword
And Shield pack); elsewhere the list says "e.g." and describes the motion. A clip in the **Clips** folder ticks its
line, by name or, failing that, by what the clip is (a walk ticks "walking").

**Wrong download settings are caught** when a clip is imported (Make Animations from Folder, Batch Retarget, Check
Downloads), each with what to choose on Mixamo instead:
- not 30 frames per second (60 doubles the file for nothing);
- Keyframe Reduction: a walk, run, attack or death keyed on under half of its frames (idles are not judged: the
  user's own pack idles are keyed on 31-52% of frames and work);
- In Place: a walk, run or charge whose hips travel under 25 cm (the unit editor matches the pace from the travel);
- a character without skin (an armature with no mesh), both in the clips folder and in Make Unit from Model;
- Collada (.dae), a text (ASCII) FBX, a zip not unzipped.
The character itself (a file whose skeleton doesn't move, like the pack's Y Bot) is left out of the clips instead of
becoming a frozen T-pose clip. Clips downloaded With Skin get a note only (fine, just bigger).

**Make Animations from Folder** runs Batch Retarget with **Write Pharaoh .anim Files** on, after adding Pharaoh's rig if
there is none and setting the Output Folder to `<clips folder>/tw_unit` if it is empty. **Make Unit from Model** runs Auto-Align and
Move Mesh Skin to TW Rig (or Weights from CA Body for meshes without a skeleton when CA's parts are imported), Reduce
to Budget when over, Looks Like CA?, and Export Pharaoh Unit (whole, armour or parts: parts when every mesh has a TW
Slot), which runs the detail-level check. Each summary goes under the buttons and into the Text Editor ("TW Summary").

Checked by check 28 of the check script: each weapon type sets its weapon set and role words; the shopping list ticks
your clips; six downloads with wrong settings, made from good ones, are each caught with their fix while the good ones
pass; Make Animations from Folder works from an empty scene and leaves the character out; Make Unit from Model makes
the unit from the Mixamo character; the popup asks only when it should. Not yet seen in game.

**Shopping lists by Who moves** (added by a separate AI, builder "polish", round 6). The list follows the **Who moves**
choice under the weapon type:
- *Foot soldier*: as above. The bow and javelin lists also have "nice to have" lines for fire while moving, aim start
  and aim end; the sling's only aim start and aim end (CA's sling units don't shoot while moving). Put "aim start",
  "aim end" or "moving fire" in a clip's file name and it is read as that.
- *Chariot crew*: standing on the chariot, an idle (a clip named with "idle"), a shield-up stand (named with "block"
  or "shield up"), and the shot (bow, javelin, sling) or an attack (only the spearman crewman attacks). No walk, run
  or death: the crewman keeps CA's.
- *Rider*: standing, walking, running and an attack (made forward or in place: the editor puts them on the horse's
  path); a charge and a charge attack are nice to have; deaths stay CA's.
Make Animations from Folder and Check Downloads use the same list: the "Missing for a full unit" line asks only for
what that kind of soldier needs, and the summary's last line names the next step for a rider (copy one of CA's
horsemen). Checked by check 39. Not yet seen in game.

**Horse archers and javelin riders** (added by a separate AI, builder "horsearcher", round 8). Two more weapon types,
**Horse archer (bow, on a horse)** and **Javelin rider (javelins, on a horse)**, set the bow or javelin weapon set and
Who moves = Rider. Their list (and Bow or Javelins with Who moves = Rider) asks for **one whole shot from the saddle
made facing forward** (e.g. a "Standing Draw Arrow" style clip: take an arrow, draw, loose) and, nice to have, a shot
back over the shoulder named "fire back". With Who moves = Rider:
- a draw or aim clip is a whole shot, so it gets the role *fire* (CA's rider has no aim loop of his own);
- the release (a RELEASE marker, or the guess) and Face the Shot Forward are worked out on the clip as you made it,
  before it is seated, so the marker keeps its time and a sideways shot is turned without turning the saddle seat.
In the unit editor copy the Assyrian (or Cimmerian) horse archers; Use my clips seats your shot on CA's rider and turns
it at the waist to his forward, left and right shots. Pharaoh has no javelin cavalry of its own: the Javelin rider
copies Troy's mounted skirmishers, which are still in the game's data. Checked by check 43. Not yet seen in game.

## Weapons: spears, axes and two-handed weapons (added by a separate AI, v0.7)

Panel **1**'s **Weapon** (it was "Weapon Set") says what the soldier holds. Each choice is measured from CA's own clips
of that weapon:

| Weapon | Right hand | Left hand | Measured from |
| --- | --- | --- | --- |
| Sword or Khopesh + Shield (default) | `be_prop_1` | shield `be_prop_2`, along the forearm | sword-and-shield clips |
| Spear + Shield | `be_prop_1`, tip at the bone's +X | shield `be_prop_2`, along the forearm | spear-and-shield clips (same grip as the sword) |
| Axe, Mace or Club (shield optional) | `be_prop_1` | shield `be_prop_2`, along the forearm | axe clips (same grip) |
| Two-Handed Spear | `be_prop_0`, 46 cm behind the bone's origin | on the shaft | two-handed spear clips |
| Two-Handed Axe, Hammer or Mace | `be_prop_0`, 47 cm toward the head | on the shaft | two-handed hammer and axe clips |

Every CA grip runs the shaft through the same point of the fist; the weapons differ in where along the shaft CA puts
the weapon model's origin, which the add-on keeps, so a reused CA spear or hammer model sits in the hands. How the
weapon is held is worked out from each clip, never asked:

- **Two hands.** A two-handed weapon is aimed from the right fist through the left fist in every frame, so both fists
  stay on the shaft (CA's own shafts pass within 1 to 3 cm of both fists; a grip fixed in the right hand misses the left
  by 12 to 31 cm). Where the left hand lets go (fists under 15 or over 110 cm apart, or the aim more than 60 degrees
  off the right hand's grip), it eases back to the right hand's grip over 0.15 s.
- **Which way it points.** A spear's tip goes past the fist that is ahead; an axe's or hammer's head past the fist
  that is higher at the start of the clip.
- **One-handed clips.** If the left hand never comes near the shaft (median over 20 cm), the weapon stays in the right
  hand and the report asks whether these are one-handed clips.
- **Overhand spear.** A spear whose tip points backward at the blow (an overhand thrust), or most of a clip that is
  not an attack, is turned about the fist to point the other way.

Each of these, when it changes something, leaves a one-line note in the Retarget report and in Batch Retarget's
report (`batch_report.json`, `hold_notes`), for example "attack: spear held overhand, tip turned toward the blow".
Batch Retarget and Export Pharaoh Animation also write the weapon into `clips.json` (bones, dock ids, hand poses) for
the unit editor's timing files.

Checked by check 22 of the check script: CA's two-handed spear and hammer carry clips run through the rule give back
CA's weapon bone within 1 cm and 1.5 degrees with both fists on the shaft, the one-handed grips give back CA's within
0.05 cm; on your Mixamo clip each weapon's shaft runs through the right fist. Not yet seen in game; Mixamo's own spear
and two-handed packs were not available, so the two-hand and overhand rules are tuned on CA's clips.

## Weapon bones (added by a separate AI, v0.5.2)

CA's clips hold each weapon bone at a fixed spot in a hand (it moves less than 0.15 cm over a whole clip), but
the skeleton's rest pose keeps all weapon bones at the feet, about 1.3 m from that spot. The add-on stores the
grips measured from CA's clips, per **Weapon** choice (older names below):

| Weapons | Right hand holds | Left hand holds | Measured from |
| --- | --- | --- | --- |
| Pharaoh: One-Hand Weapon + Shield | `be_prop_1`, 0.100 m from `hand_right` | `be_prop_2`, 0.054 m from `hand_left` | `hu1_sws_*` (sword and shield) |
| Warhammer III: Two-Handed Weapon | `be_prop_0`, 0.477 m from `hand_right` | - | `hu1_2hh_stand_idle_01` |
| Keep Rest Offset (old rule) | `be_prop_0` | `be_prop_1` | not measured: weapons stay about 1.3 m away |

- **Weapon Bones Follow Hands** keys those bones at the grip in every baked clip, so a weapon bound to them sits
  in the hand exactly where CA's own clips put it. Choosing a **Game** picks its set.
- **Bind Prop**: place the weapon in the hand (at the rest pose, or at any frame of a baked clip) and press it.
  The mesh is moved to the weapon bone's rest spot at the feet, which is where CA builds its weapon models
  (the khopesh and shield sit within 0.3 m of it), and bound there; when a clip plays it lands back in the hand
  where you put it. A mesh already near the rest spot (a CA weapon) is bound without moving.
- Before using a grip, the add-on compares the rig's rest pose with the skeleton the grip was measured on. If
  they differ (an unusual rig or bone axes), that bone keeps its rest offset and a warning says so.
- Spears, axes and two-handed weapons: see the section above (v0.7). Bows and other weapons are not measured yet;
  extract one of CA's clips for them to add a set to the bone map JSON (`weapon_sets`).

## Importing in AssetEditor 0.79

Right-click a **folder** in your project (not the project itself) and choose **Import > Advanced Import**. If texture
conversion fails with "DirectXTexNetImpl.dll could not be located", untick **Import Materials**.

## Pharaoh textures

Pharaoh uses an older specular/gloss texture layout, and AssetEditor's glTF importer only builds Warhammer III
materials. **3. Export to AssetEditor > Export Pharaoh Textures** writes each selected mesh's material as Pharaoh's
four textures, to `<Output Folder>/textures`, named after **Export Name**:

| File | Contents |
|---|---|
| `_diffuse.dds` (BC3, sRGB) | colour, with metal parts dark (base colour x (1 - 0.7 x metallic), as CA keeps ~30% of a metal's colour there); alpha = cut-out |
| `_specular.dds` (BC3, sRGB) | shine colour (4% grey for non-metal, the base colour for metal); alpha = gloss (1 - roughness) |
| `_normal.dds` (DXT5) | the normal map in CA's layout (R 255, G = Y, B 0, A = X) |
| `_mask.dds` (DXT5) | where faction colours go: red, green, blue of the optional **Faction Mask** image; black without one |

The layout was read from CA's own Pharaoh textures. The materials are read, not baked: each Principled BSDF input
may be a plain value or go through Image Texture, Mix, Math, Separate Color, Invert, RGB and Value nodes (what glTF
and FBX imports make). Anything else uses the input's plain value and is listed in the panel. One material gives
`<name>_diffuse.dds` and so on; several give `<name>_<material>_diffuse.dds`. It also writes `<name>_parts.json`,
which says which texture set each object's materials became: AssetEditor names the model's parts after the Blender
objects, so the unit editor can give every part its own textures. Export the textures and the `.glb` from the same
scene, without renaming objects in between. **Texture Size** Auto takes the
biggest image (256 to 4096). The unit editor's "Own model and textures" box takes these files and AssetEditor's
`.rigid_model_v2`. Not yet tested in game.
