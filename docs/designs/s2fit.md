# The general's bigger skeleton: your model and clips on humanoid01s2 (round 9, builder "s2fit")

Design, 8 Dec 2026, by a separate AI (Claude, builder "s2fit"), written before the code. Builds on d8.md (the general
wears the model), mountedgen.md (chariot generals), d9.md (map figure) and general2.md (his own clips). Untested in game.

## 1. The problem

Every chariot general in Pharaoh and every legendary lord moves on **humanoid01s2** (tables `hu1s2_wm_chariot01_*`,
`hu1s2_warlord_*`, the lords' `hu1s_<lord>_*`; 32 of the 178 animation tables). The editor lets the general wear the
user's model there, but the model is made on the soldier rig (humanoid01s, 75 bones), so the build only warns "may look
stretched" and tells the user to copy another general. For chariot generals there is no other general to copy.

## 2. What was measured (CA's real files in /home/claude/ca_real2, never committed)

- **Bones.** humanoid01 72, humanoid01s 75 (+ skirt_front_0/1/2), humanoid01s2 97. humanoid01s and humanoid01s2 share
  the first **68** bones in the same order (humanoid01 and humanoid01s2 the first 58); after that s2 has a longer kilt
  (skirt_front_0..4, skirt_front_left/right_0..3) and a 7-segment cape (cape_left/middle/right_0..6, _end).
- **Proportions are NOT bigger.** Rest poses (the skeleton .anim and .bone_inv_trans_mats) agree on every body bone to
  1e-8 m: legs, spine, arms, hands, head, props. Only **12 cloth bones** sit elsewhere: skirt_front_0/1/2 (0.10-0.17 m
  higher), skirt_front_left/right_1 (0.26 m), cape_1 (0.17 m), cape_left/middle/right_0 (0.23-0.33 m), _1 (0.46-0.58 m):
  s2 spreads more, shorter cape and kilt segments over the same cloth. So a whole bone-by-bone "refit" of the body
  (deforming the mesh by each bone's rest change) would move nothing; it would only tear capes upward. The real risks
  are (a) bone **numbers** 68+ (h01s) / 58+ (h01) mean other bones in s2 (cape_left_0 is s2's skirt_front_left_2), and
  (b) cloth bones whose rest differs, if the game binds by the model's own skeleton.
- **CA's own generals prove both ways work.** 138 of the 192 chariot-general looks wear only humanoid01s / man models
  on hu1s2 tables; the 54 legendary-lord looks wear humanoid01s2 bodies plus humanoid01s crowns and bows.
- **Clips.** All 32 s2 tables play humanoid01 (20,703 rows) or humanoid01s (1,211) clips; the only s2 file in them is
  the skeleton itself (slot 0). The 25 s2 campaign map sets also play humanoid01 clips. CA's clips key only rotations
  on the cape and kilt bones (no translations), so those bones keep s2's own lengths. The add-on's clips write a
  translation for every bone, so on s2 they would pull 9 cloth bones (skirt_front_left/right_1, cape_1, cape_*_0/_1)
  to humanoid01's places.

## 3. What gets built (editor only; most automatic: nothing for the user to do or re-export)

Considered: an add-on "Fit to humanoid01s2" step with a built-in s2 rig. Rejected for now: it needs the user to know
and re-export, and with identical body proportions it would only renumber bones, which the editor can do at build time
on the exported model, every time, for every model (parts, stand-in) and look. No add-on change, so no kit check 46.

**New `phar_scan/s2fit.py`** (pure Python):
- `skeleton(files, name)`: bones, parents and rest pose from the game's `animations/skeletons/<name>.anim`.
- `fit_model(rmv2 bytes, src, dst)`: every vertex's bone numbers (4- and 2-weight parts) and every attachment point's
  bone renumbered **by name** to s2's order, the header's skeleton set to humanoid01s2; positions, normals, weights and
  UVs untouched (body rest poses are equal; cloth vertices keep their bone by name, so at rest nothing moves). Refused
  (the old warning stays, with the reason) if a used bone is missing from s2 or a used body bone sits elsewhere.
- `needs_fit`: a model that uses only bones with the same number and rest pose in s2 (most models without cape or kilt
  weights) is worn as it is, as CA's own chariot generals wear humanoid01s models; otherwise a fitted copy is made.
- `fit_definition`: the general's look (.variantmeshdefinition) with each of the user's models that needs it swapped
  for a fitted copy (`<model>_s2.rigid_model_v2` + `<model>_s2.wsmodel`, same materials and textures); the far-away
  stand-in too.
- `fix_clip`: a v7 clip's translations of the 9 cloth bones set to s2's own (byte patch, rotations kept), so the
  user's clips leave those bones where CA's do.

**Hooks** (small, each replacing today's warning): `hero_creator.apply` (foot generals on s2; new optional `files`,
`art_files` arguments, returns the files; editor.py passes them), `general_mounted.apply` (chariot generals),
`unit_campaign_figure` (each map look whose set's skeleton differs from the model's gets a twin variant `<variant>_s2`,
or `<variant>_hu1s` back to the unfitted model; apply_all takes `art_files`), `general_anim` (the general's own clips
on an s2 table get `fix_clip`; the warning becomes a note). The page's hint "your clips may look stretched" says they
play as CA's do. Build notes say what was done ("the general moves on humanoid01s2: he wears a copy of your model
fitted to it (bones renumbered by name; 2 parts, cape and kilt bones kept)" or "your model fits it as it is").
Called without the new arguments (older callers, tests) everything behaves as before, warning included.

## 4. Checks

`phar_scan/test_s2fit.py`: fakes (synthetic 75/97-bone skeletons written as .anim, synthetic models with cape and
kilt weights, attach points, 2- and 4-weight parts): renumbering, header, untouched bytes, refusal cases, parts mode,
stand-in, definitions, the foot / chariot general rows and notes, map twins both ways, clip patch; real-file checks
(skip without /home/claude/ca_real2 or TW_CA_REAL2): the measured facts above, a fitted model's bones resolve to the
same names in s2, the clip patch on a real CA-shaped clip. Plus every `phar_scan/test_*.py` and the node check of
editor.html. In game (next PC check): a chariot general and a legendary lord wearing a model with a cape and a kilt,
standing, walking, fighting; the map figure on a lord's map set.

## 5. Risks

Untested in game. Whether the game numbers bones by the model's skeleton or the table's (the fitted copy is right
either way); capes pivot at s2's cape bones (s2's segments are shorter, so a cape swings from higher up); the user's
cape motion keys only cape_*_0/_1, as CA's.

## 6. Build notes (same builder, after the code)

Built as planned, editor only (no add-on change, so no kit check 46; the kit was not run). `phar_scan/s2fit.py`;
hooks: `hero_creator.apply(..., files=None, art_files=None)` now returns files (editor.py passes both and adds them),
`general_mounted.apply`, `unit_campaign_figure.apply_all(..., art_files=None)` (editor.py passes it; map uniforms are
keyed by (CA uniform, variant) only when a look wears a twin), `general_anim._skeleton_warning` (now a note and the
clip fix). editor.html: one hint. Two corrections to sections 2-3 found while testing:
- **What fix_clip changes** is the bones whose *local* translation differs on s2 (a child whose parent moved but which
  keeps its own offset is left alone): on the real skeletons that is exactly the 9 bones named above; an add-on clip
  gets those 9; CA's clips (no cloth translations) are left unchanged.
- The "body bone elsewhere" refusal only counts bones the model uses; a fitted copy is also made for a model that only
  uses skirt_front_0/1/2 (same numbers on s2, other rest), so the header names s2 whatever way the game binds bones.
Tests: `test_s2fit.py` 76 checks (real-file part: bone lists, body rest equal to 4.6e-9 m, 12 moved bones, 97 inverse
binds, the 32 s2 tables play only humanoid01/humanoid01s clips (21,882 rows besides the skeleton slot), the 25 s2 map
sets play humanoid01 clips, the real Hittite general look keeps every CA part, an add-on clip gets the 9 bones, CA
clips none). Every other phar_scan test unchanged and passing; test_general2's page check now expects the note.
