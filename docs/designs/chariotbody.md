# Chariot body: the user's own chariot model (roadmap D10 P3, "chariot body")

Builder "chariotbody" (a separate AI, Claude), 8 Dec 2026. Design written before any code. Opt-in and additive:
units that do not ask for their own chariot body build exactly as before.

## 1. The problem
A user who has made "my own chariot archers" (crew looks P0, crew clips P1) still drives CA's chariot. To make the
chariot itself theirs they need a model the game accepts as a war machine: bound to the chariot's own skeleton (so the
wheels turn, the pole swings with the horses and the crew stand where the game puts them), with detail levels, and
with the wreck and break-up the game shows when it dies. Nobody without AssetEditor and a lot of trial can do that
today. The safe way in is to start from a CA chariot: keep its skeleton, wheels, attach points, wreck and break-up,
and let the user change only the shape and the paint.

## 2. What was measured (and how)
Sources: the pack index (417,407 file names and sizes, `phar_scan/out/pack_index.json.gz`), the Assembly Kit tables
on disk (land_units, battle_entities, battle_skeletons, battle_animations_table, variants), CA's animation tables
(`ca_samples/.../animation_tables.animpack`), schema_ph_dyn.ron, AssetEditor's Pharaoh skeleton files, and AssetEditor's
Rome II test chariot (`Data/Rome_Man_And_Shield_Pack/.../chariot_egyptian.rigid_model_v2`). No Pharaoh chariot model
or skeleton file is on this machine: they are all in the user's chariot.pack, so the bone **counts** below come from
file sizes (exact, see the formula) and bone **names** are partly inferred. Throwaway scripts: /tmp/cb (not in git).

**Bone counts from sizes (exact).** A `.bone_inv_trans_mats` is `u32 1, u32 bones` then 48 bytes per bone: checked on
humanoid01 (3,464 bytes = 72 bones) and humanoid01s (3,608 = 75). A skeleton `.anim` holds two frames, no static data:
size = 42 + len(skeleton name) + 54 x bones + total bone-name length (checked: humanoid01.anim 4,868 bytes exactly).

| file (chariot.pack / data.pack) | size | bones |
|---|---|---|
| `warmachines/chariot/<folder>/tech/<model>.anim` + `.bone_inv_trans_mats`, 53 of 54 chariot models | 2,593 / 1,688 | **35** |
| the same for phar_sea_pel_chariot_hamashhith | 2,664 / 1,736 | 36 (one more bone with a 17-letter name) |
| `tech/<model>_destroyed.anim` (the wreck), all 17 | 54 / 8 | 0 (a still model) |
| `tech/<model>_destruct.anim` (the break-up's own skeleton), 17 | 140-5,644 / 56-3,128 | 1-65 (one bone per flying piece) |
| animations/skeletons/chariot01.anim | 492 / 344 | 7 |
| animations/skeletons/tombchariot01.anim | 2,232 / 1,448 | 30 |
| horse01 / oxen01 / humanoid01s | 7,157 / 7,959 / 5,070 | 99 / 110 / 75 |

All 53 regular chariot skeletons are byte-for-byte the same size although their file names differ in length, so the
name inside is not the file name and the 35 bones are one shared layout. **The chariot's own animations are not on
chariot01**: every Pharaoh chariot engine uses gun_animation_table `wm_tomb_chariot01` (measured on the PC on
phar_main_egy_seneny_light_chariots; build brief round 5), whose animation-table row says skeleton **tombchariot01** (30
bones; animation_tables.bin) with 7 rows: skeleton (slot 0), stand (1), persistent metadata (2), steps forward/back/
left/right (64/65/68/69), clips under `animations/battle/engine/tombchariot01/` (3-7 KB). No table uses chariot01.
battle_skeletons for both: root `animRoot`, hips `root`, wheels `wheel_left_` / `wheel_right_` (name prefixes),
articulation node `pivot_0`, locomotion wheeled; the wheels are spun by the game, not by clips.
Inference (to confirm by reading the file on the PC): 35 = tombchariot01's 30 + 5 attach bones. If the name inside is
`tombchariot01`, the five extra names total 91 letters, which is exactly `ap_crewposition_0/1/2` (17 each) +
`ap_draughtposition_0/1` (20 each); hamashhith's 36th bone (17 letters) would be ap_crewposition_3. The rows name
`ap_crewposition_0` (driver), `ap_crewposition_1` (archer) and `ap_draughtposition` (the horses, 2 per chariot).

**Model parts per chariot (pack index, chariot.pack, 41 folders, 22 Pharaoh with 30 models).**
- `<model>.rigid_model_v2`: 56 (median 431 KB, largest 1.3 MB; one 140-byte stub). 54 have tech/<model>.anim next
  to them; the 2 without are Troy leftovers.
- `<model>_destroyed.rigid_model_v2` (55, the wreck left on the field; its tech skeleton has 0 bones).
- `<model>_destruct.rigid_model_v2` + `<model>_destruct.anim` (55; the break-up with its own animation: 11 clips are
  54-byte empties, 2 are 120 bytes, the rest 9-62 KB) + its own tech skeleton (1-65 bones). Troy ones add a
  `_destruct.meta`.
- Materials: 17 `materials/<model>_part1..3_weighted2.xml.material` (3 parts, **2 bone weights**), 6 `.wsmodel`
  (only the newer models, e.g. phar_main_egyptian_chariot_01 and phar_chariots_base_05/06); older models carry their
  texture paths inside the RMV2.
- Textures (tex/): diffuse, normal, specular per model, shared props and feather sheets (5.6 MB each, so 2048 px
  BC3); phar_main_egyptian_chariot_01 adds _ao and _metallic. Several folders hold 3-6 numbered models
  (`_01`..`_06`), so one engine probably shows several chariots at random (how is unread: section 7).
- Far-away stand-in: **none**. No file under warmachines/ (658) or elsewhere names a chariot imposter, while every
  horse look has one (variants low_poly_filename `horse01\troy_gen_horse_imposter\...`). So a chariot's far view is its
  own last detail level (warscape_animated_lod ranges, below).
- Rome II's chariot (AssetEditor test data, RMV2 v6, the closest CA chariot we can open): skeleton `chariot_generic`,
  3 LODs at 100/400/500 m keeping 100/84/71 % of 3,898 triangles, 2 parts, **every vertex 2-weight and rigid (255 on
  one bone)**: axle, pole, body and one bone per wheel (wheel radius 0.37 m, track 1.64 m, 3.3 m long with the pole).

**Rows (schema_ph_dyn.ron, battlefield_engines v19; land_unit_articulated_vehicles v4; warscape_animated(_lod)).**
- battlefield_engines: key, **model** -> warscape_animated, **destroyed_model** (text), **destruction_animation** ->
  warscape_animated, engine_type, gun_animation_table, battle_entity, **asset_folder**, **tech_folder**, variant ->
  variants (none of the 54 engine keys has a variants row in the Assembly Kit, and no variants row has a tech_folder,
  so chariot bodies are not "variants"), rider_attachment_point, draught_attachment_point, missile_weapon, first_person,
  and (v19) **destruct_model / destruct_anim / destruct_meta** ("model / animation / metadata to use while the engine
  gets destroyed": the `_destruct` model, clip and Troy's `_destruct.meta`), as plain paths.
- warscape_animated: key, texture_filename_base, category. warscape_animated_lod: key, **filename**, **range**,
  animated -> warscape_animated. This is the model and its detail levels; their rows are only in data.pack.
- land_units.articulated_record (77 units phar_chariot_medium, 41 light, 21 heavy, 1 phar_sea_chariot_oxen) ->
  land_unit_articulated_vehicles: articulated_entity and three articulation nodes (offset from the front, radius),
  max angle, head offset: the beam between horses and body. battle_entities: phar_chariot_medium radius 1.7, its
  articulation 2.5 (mass 150); light 1.6 / 2.5 (100); heavy 1.7 / 2.6 (300); oxen articulation 2.9 (800).
- 140 Pharaoh chariot units use 36 engines; the same engine serves up to 15 units.

## 3. P0: your chariot body on CA's skeleton
**Rule: the skeleton is never written.** Your model is bound to the copied chariot's own tech skeleton, which the mod
ships as an unchanged copy. So wheels, pole, pivot and attach points stay exactly CA's, and the crew, horses and the
game's wheel spin keep working.

**Editor, read-out (M0b, read-only, runs on the PC first).** "Chariot and crew" gets a "Chariot body" line: the
engine's model and detail levels (warscape_animated + _lod rows: files and ranges), wreck and break-up, asset/tech
folders, and from the files themselves: the tech skeleton's bones (names, attach points found), the RMV2 header's
skeleton name, its LOD distances and parts. Button **Copy chariot for Blender** writes CA's model, its tech skeleton
and textures into a folder with a `chariot.json` (as "Copy parts for Blender" does for soldiers).

**Blender, new module core/chariot_body.py + chariot_body_ui.py (panel 3, box "Your chariot body").**
- **Import CA Chariot**: pick the chariot.json (or a .rigid_model_v2 with tech/<name>.anim next to it). Builds a
  "chariot rig" from the tech skeleton's first frame (each bone where CA put it; game axes as the add-on's other
  importers), and the model's first detail level as **your meshes** on it (vertex groups = CA's bones, CA's UVs and
  textures). The rig remembers what it came from: skeleton name, bone order and bind pose, CA's detail-level distances
  and triangle counts, each part's attach-point block and texture paths.
- You reshape, add, repaint. New pieces: parent them to a bone (wheel pieces to the wheel bone, the body to root) with
  the add-on's usual weighting, or let **Export Chariot Body** give every unweighted vertex the bone of the nearest CA
  vertex.
- **Export Chariot Body**: writes `<name>.rigid_model_v2` (version 7) and `<name>_chariot.json`. Same skeleton name as
  CA's, bone indices in the tech skeleton's order, 2 bone weights per vertex (CA's chariot materials are weighted2),
  CA's number of detail levels at CA's distances, each later level cut to CA's share of triangles, CA's attach-point
  block copied into every part. Refused in plain words: a rig bone moved from CA's place (more than 1 mm: the game
  would play CA's skeleton, not yours), a vertex weighted to a bone the chariot doesn't have, more than 65,535
  vertices in a part, no rig. Warned: overall length or width more than 15 % off CA's (the crew stand at CA's
  attach points; the beam and collision are CA's), triangles more than 1.5x CA's first level.
- Textures: P0a keeps CA's textures (the paths stay in the parts, so a reshaped chariot works with no texture step);
  P0b uses the add-on's Export Pharaoh Textures sets per material, the editor making the materials from CA's chariot
  weighted2 material as template (the same code path as soldiers, unit_art.make_material).

**Editor, the build (new module phar_scan/unit_chariot_body.py; spec field `chariot_body`: {"folder": ...}).**
On a copied chariot unit, after the crew: read the folder's chariot.json and model, check it against the CA chariot it
was made from (same skeleton name, bones within the tech skeleton, detail levels), then add, all under the unit key:
- files: `warmachines/chariot/<mod>/<key>/<key>.rigid_model_v2` and `tech/<key>.anim` + `.bone_inv_trans_mats`
  (byte copies of CA's tech files under the new name, in case the game finds the skeleton by the model's name);
- rows: warscape_animated `<key>` (copy of CA's), its warscape_animated_lod rows copied with **filename** pointing at
  our model (refused if CA's filename is not the CA model we started from: then the link is not what we think),
  battlefield_engines `<key>` (copy of CA's engine row, model -> `<key>`, asset/tech folder moved only if they named
  CA's folder; wreck, break-up, attach points, animation table, entity unchanged), land_units.engine -> `<key>`.
  articulated_record stays CA's.
- No new variants row (chariot bodies have none). CA's rows and files are never changed.

## 4. P1: wreck and break-up
P1a (with P0, nothing to do): keep CA's `_destroyed` and `_destruct` models and break-up clip; the copied engine row
still names them. A wreck that looks like CA's chariot is the visible cost. P1b: **Export Wreck** = your model, all
LODs, on no bones (the wreck's tech skeleton has 0 bones), written as `<name>_destroyed`; destroyed_model -> it.
P1c (later, its own design): your break-up: your model cut into pieces, one bone each (CA's break-up skeletons have
1-65), flying with CA's break-up clip (retarget by piece order) or a simple generated scatter clip; the engine row's
destruct_model / destruct_anim / destruct_meta point at them (plain paths, so no further rows).

## 5. Checks
- Kit check 38 "chariot body" (no CA files needed: it builds a CA-shaped chariot itself, 35 bones written with
  anim_export.write_anim, a weighted2 RMV2 with two parts, attach points and 3 LODs): Import CA Chariot makes the rig
  with every bone at its bind place (under 0.1 mm) and the meshes on the right bones; a widened body and a new piece
  export; the file reads back with the same skeleton name, LOD count and distances, attach block, weighted2 vertices,
  weights summing to 255, bone indices inside the skeleton, wheel vertices still on the wheel bones; a moved bone is
  refused.
- phar_scan/test_chariot_body.py (fakes shaped like the rows above): read-out, build rows and files, refusals (unknown
  skeleton name, bone index out of range, CA's lod filename not the model, a general's chariot, key clashes), CA rows
  unchanged, units without `chariot_body` build as before.
- In game (the user, later): the chariot shows your body at every distance, wheels turn, the crew stand on it, the
  horses pull at the pole, it breaks up as CA's did and leaves CA's wreck.

## 6. Risks and open questions
1. Unread on this machine: battlefield_engines / warscape_animated(_lod) rows and the tech skeleton bone names. The
   read-out (M0b) shows them on the PC; the build refuses rather than guesses if they do not look as section 3
   expects. First thing to do on the PC: open a chariot unit's page and read the "Chariot body" line.
2. How the game finds the tech skeleton (the RMV2 header's name, battlefield_engines.tech_folder, or tech/<model>.anim
   by name): P0 covers all three (same header name, CA's tech_folder, a copy under our name).
3. Numbered models (`_01`..`_06`): the engine may pick among them via warscape_animated_lod rows or by name. P0 makes
   one model; if CA's engine lists several, ours lists only ours.
4. A body much longer, wider or higher than CA's: crew float or sink (attach points are CA's), the beam and collision
   are CA's. P0 warns at 15 %; moving attach points means writing a skeleton (later, with its own design).
5. Wreck and break-up stay CA's in P0: a different-looking chariot leaves CA's wreck.
6. Size: M (add-on import/export S-M, editor read-out S, editor build M).

## Measured on CA's own files (round 7, builder "realdata", a separate AI)
Six real chariots read from the user's game on 8 Dec 2026 (model + tech skeleton each: Egyptian seneny_chariot_01,
Canaanite maryannu, Hittite skirmish, Hittite general's chariot, Mycenaean troy_ach_generic_chariot_heavy, oxen
hamashhith), and the editor's read-out of 10 chariot units' rows. Facts only; no CA file is in the repository.
**Confirmed.**
- Skeleton name `tombchariot01` in the tech .anim **and** in the model header (as P0 assumed: same header name).
- 35 bones, the same names and order in 5 chariots: animroot, root, chassis_0, axel_0, flag_pole_0, the flag banner
  chain (20 bones), wheel_left_0 (11), wheel_right_0 (12), pivot_0 (25), arkhan_horse_left/outer_left/outer_right/
  right_0 (26-29), ap_crewposition_0..2 (30-32), ap_draughtposition_0/1 (33-34). The inferred 30 + 5 split was right
  in count, wrong in detail: the extra bones include the flag chain, not only attach points. The oxen chariot has 36:
  `ap_crewposition_3` at 33, so its draught bones are 34/35 (the export takes the order from the file, so nothing
  shifts wrongly; the editor refuses a 35-bone body on the oxen chariot).
- Bind places shared by all six: wheels at x = +-1.21 m, 0.64 m up (wheel radius about 0.64 m), pivot_0 0.59 m up and
  1.9 m along the pole, horses (draught) 3.59 m out (oxen 4.2 m). Only the crew attach points move between chariots
  (up to 0.22 m; oxen 4 crew places over 1.8 m).
- 4 LODs at 30 / 60 / 120 / 1000 m (Mycenaean 10000), one part (Egyptian two: body and quivers). Triangles at LOD0:
  4,946 (Hittite) to 10,910 (Egyptian); later LODs 38-66 / 17-37 / 7-13 % of the first.
- Model rows: one warscape_animated_lod row per engine, range 0, naming the one model that holds all 4 LODs. The
  engine's model key differs from the engine key and from the file's name on some (Mycenaean engine
  phar_map_fac_myc_heavy_reinforced_chariots, model key troy_ach_heavy_chariot, file troy_ach_generic_chariot_heavy;
  also Mesopotamian and Thracian): the editor follows engine.model -> warscape_animated_lod.filename, as built.
**Wrong and fixed.**
- **Weights.** Every vertex is weighted2 (vertex type 3, material 65), using root, chassis_0, axel_0, the wheels and
  pivot_0. About 1 % are blended (pole joint: chassis_0 + pivot_0, splits 127/128, 191/64, 229/26 of 255), and the
  second weight byte is NOT the second weight: it is 0 on every vertex of five chariots, and 255 (or 85 on 150
  vertices) on every vertex of the Hittite one.
  So the game reads weight 2 = 255 - weight 1. Import CA Chariot read both bytes: the blended vertices came in wholly
  on one bone (5 chariots) or split wrong (Hittite: 0.43/0.57 for 0.75/0.25); the exported chariot lost its smooth
  pole joint. Now `rmv2.weights()` reads them as the game does (also Import CA Model); export writes (w, 255 - w),
  correct under either reading. Round trip on all six (Import CA Chariot -> Export Chariot Body, unchanged): skeleton
  name, bone count, every vertex's bones and weights exact (0/255 off; 34-113 blended vertices each), LODs at CA's
  distances, triangles within 0.5 % of CA's per LOD. Before the fix: up to 128/255 off on every blended vertex.
- The Rome II note "every vertex rigid (255 on one bone)" does not hold for Pharaoh's chariots (above).
Kit check 40 does this round trip when CA_REAL_DIR points at the copied chariots (INFO without it); its always-on part
checks the one-byte blend rule on a made-up chariot.

## Round 8 addendum: your own textures, your own wreck, the break-up (builder "chariottex", a separate AI)
Written 8 Dec 2026 before the code. Opt-in and additive: a chariot exported as before builds exactly as before (CA's
textures, CA's wreck, CA's break-up stay the default).

**Measured (6 real chariots in ca_real; the pack index's 658 chariot.pack names; CA's Pharaoh shield model).**
- Material, all 6 chariots, every part, all 4 LODs alike: type 65 (weighted), vertex type 3 (weighted2), shader
  `default_dry`, one attach entry (`root`), texture_dir = the model folder's `tex/`, one int parameter, and five texture
  slots: 0 diffuse, 1 normal, 11 specular, 3 mask, 12 gloss_map. The mask is `<folder>/tex/test_mask.dds` on 5 of 6
  and the gloss_map always names a file that is in **no pack** (chariot.pack holds no gloss_map and no test_mask file):
  the game copes with a missing mask/gloss. Real masks exist for 10 models (e.g. the Hittite chariot's `_substance_mask`).
  Textures are 2048 x 2048 BC3 (DX10 header, 12 mips, 5.6 MB). tex/ suffixes in chariot.pack: diffuse 59, normal 54,
  specular 54, ao 16, metallic 16, mask 10. Texture paths live inside the RMV2 (no .wsmodel on these 6).
- Wreck: 49 `<model>_destroyed.rigid_model_v2` (0.9-3.2x the live model's bytes: seneny_01 750 KB vs 508 KB). 17 tech
  wreck skeletons (`tech/<model>_destroyed.anim` 54/59 bytes, `.bone_inv_trans_mats` 8 bytes = 0 bones); the others
  (Hittite, Mesopotamian, egyptian_chariot_01, all Troy) have no wreck skeleton at all. So the wreck is drawn without
  bones. The only bone-less Pharaoh model on this machine (CA's phar_elit_pha_generic_shield_01) is material 68
  (default), vertex type 0 (static, 32 bytes: half4 position with w 0, half2 uv, half2 uv2, byte4 normal with x and z
  swapped against the weighted layout (face/normal agreement 0.80 swapped, 0.50 not), tangent, bitangent, rgba 255),
  empty header skeleton, 4 LODs. **CA's wreck files are not on this machine**: their layout is still a guess.
- Break-up: 48 `<model>_destruct.anim` clips next to the models (13 are empty, 54-120 bytes), 17 break-up skeletons
  (`tech/<model>_destruct.*`, 0-65 bones: 12-35 typical, one per flying piece), 6 Troy `_destruct.meta`.

**P0b, your own textures.** Blender: the "Your chariot body" box gets a checkbox **My own textures** (kept on the
chariot rig, off by default). On: Export Chariot Body also writes, for each material of the chariot meshes, the four
Pharaoh textures (diffuse / specular+gloss / normal / mask, 2048 px) with the add-on's Export Pharaoh Textures code
(`pharaoh_textures.export_pharaoh_textures`: a "tw diffuse" etc. node wins, so CA's unchanged .dds are copied byte for
byte and a repainted one is written from its pixels; a new material's Principled BSDF is converted). Files
`<name>[_<material>]_<suffix>.dds` next to the model; the model's parts name them by bare file name in slots 0, 1, 11
and 3 (slot 12, gloss, stays CA's path: CA's is never a real file either); the `_chariot.json` lists them.
Editor: copies those .dds to `warmachines/chariot/<mod>/<key>/tex/` and rewrites, in every part of every detail level
(and in the wreck), each texture path whose bare name is one of the user's files to that folder (texture_dir too).
Refused: a named texture missing from the folder, a file that is not a DDS, a path over the RMV2's 255 letters.
Warned: a texture that is not 2048 px square (CA's size). Off: nothing changes (CA's texture paths, nothing copied).

**P1b, your own wreck.** Copy chariot for Blender (read-only) now also copies CA's wreck and its skeleton (if any), the
break-up model, clip, skeleton and .meta, and lists them in chariot.json, so the next PC run brings them here.
Import CA Chariot remembers the wreck's format when it was copied (header skeleton, detail levels, each part's
material type, vertex type and material block). New button **Export Wreck**: the chariot meshes **as they are posed
now** (pose the rig to tip the body or drop a wheel, or leave it standing), baked without bones, written next to the
body as `<name>_destroyed.rigid_model_v2` + `<name>_destroyed.json`, in CA's wreck's format when it was copied (static
or weighted2 on bone 0; any other layout is refused in plain words), otherwise as the static default above (marked
"format guessed"). Detail levels: CA's wreck's (else the chariot's), cut to the same shares. Textures: the body's
(CA's or yours, P0b). Editor: when the folder holds a wreck, CA's wreck is read from the packs and ours is used only
if its format matches (RMV2 7, same header skeleton name, every part's material and vertex type one CA's wreck uses);
otherwise a warning and CA's wreck stays. Used: `<base>/<key>_destroyed.rigid_model_v2`, byte copies of CA's wreck
skeleton under `<base>/tech/<key>_destroyed.*` when CA has one, engine.destroyed_model -> ours (CA's spelling).
So a guessed format never reaches the game unless CA's real wreck has it.
Visible cost: CA's break-up still plays CA's pieces before your wreck appears (P1c).

**P1c, your own break-up (design only; the files are now copied, nothing written yet).** Plan: your chariot is cut at
its loose parts (mesh islands; the user may separate more), each piece bound wholly to one of CA's break-up bones (the
bone nearest the piece's centre at the break-up skeleton's bind pose, each bone used once where possible), written in
CA's `_destruct` model's format; CA's break-up clip and skeleton copied under the unit key; engine destruct_model /
destruct_anim (/ destruct_meta) -> ours. Needs from the PC first: one `_destruct` model, its clip and skeleton read
(vertex type, header skeleton name, whether bone 0 is a root, where the pieces sit at frame 0 and how far they fly),
and whether chariots without a break-up skeleton (Hittite, Mesopotamian) take their pieces from the model alone.
Risks: pieces much bigger or smaller than CA's fly oddly; 13 clips are empty (those chariots have no break-up to
reuse). Size M.

**Checks.** Kit check 42: the CA-shaped chariot of check 38 plus a made-up static wreck in its folder; My own textures
writes 4 DDS per material (BC3, the size asked) and the model names them by bare name in slots 0/1/11/3 with gloss
kept; off keeps CA's paths; Export Wreck as posed (a tipped body) writes a bone-less wreck in the copied wreck's format
(static, 0 bones, its detail levels, the body's textures, positions moved by the pose), and without a copied wreck the
guessed static default; a template with an unknown vertex layout is refused. phar_scan/test_chariot_body.py: copy
for Blender lists the wreck and break-up files; the build copies textures and rewrites paths in every LOD and the
wreck, refuses a missing texture / not-a-DDS, uses a matching wreck (destroyed_model, tech copies), keeps CA's wreck
with a warning on a format mismatch or an unreadable CA wreck; without textures or wreck the build is as before.
In game (the user, later): the chariot shows your paint at all four distances; when destroyed, CA's pieces fly and
your wreck stays on the field.

**Measured after the addendum (round 8; CA's 41 chariot folders with wrecks and break-ups arrived mid-round).** The
code follows these facts, not the guesses above.
- Wrecks (all 49 `_destroyed` models read): bone-less static models, **header skeleton "building"** (48 of 49; one ""),
  every part material 68 / vertex layout 0 (32 bytes), shader default_dry, flags 0, matrix index -1, no attach points,
  the chariot's own five texture slots and int parameter, 1-4 parts per level (one per chariot material), 4 levels at
  the chariot's 30/60/120/1000 (or 10000) m on 45. Vertex: position w **1**, uv2 0, colour 0, all w bytes 0; normal,
  tangent and bitangent x/z-swapped against the weighted layout (agreement 0.78 / 0.96 swapped, 0.30 / 0.57 not).
  **Each level's positions are stored around that level's bounding-box centre**, the centre being the pivot in the
  material transform's first three floats (then three identity 3x4 matrices); the part's bounding box is in model
  space. With the pivot added the wreck lies on the ground, wider than the chariot (debris). Wreck skeletons
  (17): `building`, 0 bones. Export Wreck writes exactly this; kit check 42 found every real chariot's exported wreck
  equal to CA's own in header, part kinds, shader, matrix index, attach points, levels and texture slots.
- Textures: diffuse and specular BC3 sRGB with a DX10 header (DXGI 78), normal and mask DXT5, 2048 px, 12 mips; a small
  feather sheet is DXT1 256 px. The add-on's writer already makes the same headers (checked byte fields and sizes).
- Every readable CA chariot RMV2 (165) writes back byte for byte through our reader/writer, so the editor's texture
  path rewrite touches nothing else.
- Break-up (49 `_destruct` models): also static, header "building", material 68 / layout 0, 1 level (38) or 4 (11);
  one part per flying piece whose **material matrix index is the bone** of the break-up skeleton (0..n-1; -1 = a
  piece that stays); the skeleton (`tech/<model>_destruct.anim`, 16 of 49 have one; all bones named
  `building_piece01_destruct01_anim`, no parents) equals the clip's first frame (14 of 14). Clips: 35 with data,
  1.9-3.4 s at 20 fps. Frame-0 rotations vary (180 degrees about y on 400 bones, identity on 235, others). Placement,
  checked on the Egyptian chariot's two wheels (they land at x = -1.316 and +1.316): **world = t + R (vertex + pivot)**
  with (t, R) the bone's frame.

**P1c, refined from the measurements (still a design; nothing written).** "Export Break-up": the chariot's loose parts
(mesh islands, or pieces the user separates) are each given one of CA's break-up bones (the CA piece whose rest place
t + R pivot is nearest, every bone used once where possible; extra islands share the nearest bone, bones left over get
no part), each written as one static part with that matrix index, pivot p = the piece's centre expressed in the bone's
frame (R^-1 (centre - t)) and vertices R^-1 (x - t) - p, one level at 1000 m like most of CA's; CA's clip and (where it
has one) break-up skeleton byte-copied under the unit key; engine destruct_model / destruct_anim -> ours. Needs: the
clip's first frame per bone (the add-on reads .anim already), the copied files (Copy chariot for Blender now copies
them), and an in-game look at one chariot. Risks: pieces much larger than CA's fly oddly; 13 chariots have empty
clips (no flight to reuse); where the break-up has no skeleton file the game must take the bones from the clip.
Size M.
