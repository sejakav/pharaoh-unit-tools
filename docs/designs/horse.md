# Your own horses (D10 P3): your horse model on CA's horse skeleton and clips

Builder "horse" (a separate AI, Claude), 8 Dec 2026, round 6. Follows docs/designs/d10-chariots-and-mounts.md
(P3) and cavalry.md. Written before the code. Untested in game.

## 1. The problem
A layperson has a horse model (bought, made, or a CA horse reshaped) and wants their copied horsemen, or their copied
chariot's team, to be that horse. Today every horse is CA's: the add-on knows only the soldier skeleton, and the
editor has no way to point a unit's horses at a new look. Horses also cannot come from Mixamo.

## 2. What was measured (here, without the game's data.pack)
**The horse01 skeleton (animations/skeletons/horse01.anim, data.pack: 7,157 bytes; .bone_inv_trans_mats 4,760).**
- **99 bones, exactly.** A skeleton's .bone_inv_trans_mats is 8 bytes + 48 per bone: humanoid01 3,464 = 72 bones,
  humanoid01s 3,608 = 75 (both known), horse01 4,760 = 99. The .anim size agrees: a skeleton .anim is 2 frames of
  every bone; the size formula (header + per bone 2 + name + 4 + 8 + 2 x 20) gives humanoid01s' 5,070 bytes exactly,
  and for horse01 99 bones with names averaging 17.8 characters. (D10's "about 100" was close.) Others the same way:
  chariot01 7 bones, oxen01 110, camel01 53.
- **26 of the 99 names** are known from battle_skeletons (horse01: category mount, locomotion quadruped):
  animroot (written animRoot), root (hips), spine_0, spine_2 (flying pivot, so spine_1 too), neck_0, head; front legs use
  the arm names clav_left/right, upperarm_left/right, hand_left/right, finger_middle_left_0/right_0 (front hooves);
  hind legs leg_left_0/1, leg_right_0/1, foot_left/right, toe_left_0/right_0 (hind hooves); footsteps on the four hooves
  at 2 cm; projectiles ignore bones named wing_*, barding_*, tail_*; head tracking 45 degrees. So the rest are the
  spine/neck chain, the lower front legs, the tail chain, barding (armour flaps), ears, jaw and such. **The other 73
  names and the bind pose (where each bone sits) are only in data.pack** and were not measured.
- Horse entities: phar_chariot_horse_light/medium/heavy, height 1.8 m, radius 1.4 m, walk 1.6 m/s, run 9.2-12 m/s.

**Animation tables on horse01 (animation_tables.animpack).** hr1_warhorse (84 rows, 78 slots: stand 1 (+ the
sandstorm stand), persistent face/tail 2, idles 32-36, walk 42, trot 43, walk idles 48-50, canter 53, gallop 54,
run idles 59-61, steps and turns 64-73, refuse 114/115/132/133, charge 128, deaths 230-261, defends 413-416/515-518,
combat idles 482-486, attacks 505-511, jumping attack 530-532, a few 1263-2304), hr1_warhorse_draught (47 rows,
43 slots: chariot horses, no trot, one attack 505), fauna_hr1_horse, hr1_phar_cattle, fauna_hr1_cow_bull_donkey. Base
fragment hr1_warhorse_base is a text fragment in data.pack. **105 horse01 clips** in data.pack (4.5-79 KB), folders
stand, locomotion, movement, attacks, combat_idles, deaths, defends, refuses, persistent. Alternatives come in pairs
(walk 42 = hr1_walk_01 + hr1_sandstorm_walk_01), paired with the rider's 2001 rows (cavalry.md).

**How a horse's look is chosen.** land_units.mount -> mounts (key, animation, entity, audio_armour_type, variant,
voiceover) -> variants -> variantmeshdefinitions/<variant_filename>. Chariots: 2 horses each (num_mounts 2), mostly
hr1_warhorse_draught; horsemen: one per man (num_mounts = num_men), hr1_warhorse. 18 Pharaoh mount keys are used by
110 Pharaoh units (98 chariot units, 12 horsemen; chariots: phar_gen_egy_horse_medium ...; cavalry: phar_map_horse_medium_meso ...; camels
phar_map_camel_* on camel01; the sea peoples' oxen). Mount key and variant name differ for some (read from mounts).

**CA's horse models (pack index).** variantmeshes/_variantmodels/horse01/...: bare horses by coat (troy_gen_horse_black,
_white, _red, _palomino, _kambarbay: one rigid_model_v2 of about 206 KB, textures diffuse/normal/specular 1024x1024
BC3 + a small mask), manes as their own models (mane01/02, 215-234 KB), and barding, reins and regalia as their own
models (phar_gen_egy_generic_horse_armour_medium_01 340 KB, phar_elit_high_horse_armour 689 KB, ...), materials
weighted2/weighted4 (alpha on/off). The definitions are small (0.5-2 KB: a few slots picking coat, mane and armour).
**Far-away stand-in:** chariot horse looks use horse01\troy_gen_horse_imposter\troy_gen_horse_imposter_light or _dark
(9-10 KB models) as both low_poly and super_low_poly. Cavalry horse looks use a MAN imposter and man billboard, and the
cavalry riders' looks the horse imposter: swapped, reason unknown (cavalry.md risk 2).

## 3. P0: your horse looks (this round)
**In Blender (add-on, new core/game_skeleton.py).** One new button in panel 1, **"Add Rig from Skeleton File"**: pick
a game skeleton .anim (the editor copies horse01.anim for you, below). It builds the armature from the file: every bone
at its bind pose (game axes to Blender as anim_export does), pointing at its child, the //skeleton//horse01 marker, and
the bone order kept on the armature. Then the existing tools work on it unchanged:
- Import CA Model (the CA horse the editor copied) as reference; put your horse over it (scale, move);
- Weights from CA Body: your horse takes CA's horse weights (nearest point of CA's surface, 4 bones);
- Export Pharaoh Unit: model with skeleton horse01 and horse01's bone order, 4 LODs, textures, a far-away stand-in.
Only `rmv2_export.bone_tables()` changes (it also lists the bone order of any rig made from a skeleton file); the
humanoid tables and everything humanoid stay as they were. No horse bone list ships with the add-on (its names are only
in data.pack); once read on the PC, the coordinator can add a built-in horse01_rig.json like humanoid01s_rig.json.

**In the editor (new phar_scan/unit_horse.py).** In "Chariot and crew" / "Rider and horse", **Horses: CA's / my horse
folder** (a folder the add-on wrote, or the library picker), with Check folder, and **Copy CA's horse for Blender**
(the copied unit's CA horse: its models, textures, horse01.anim and a parts.json, read-only, into a folder).
Spec field `horse: {folder, skin}`. The build, all under the unit's own key, nothing of CA's changed:
- files under variantmeshes/_variantmodels/horse01/<mod>/<key>_horse/ (model, wsmodel, materials, textures);
- `<key>_horse.variantmeshdefinition` from CA's horse definition, the body slot holding your model and its mane,
  armour and reins slots emptied (your model is the whole horse);
- variants `<key>_horse` (copy of CA's horse look: scale, mount_scale); far away: the add-on's stand-in if the folder
  has one, else CA's own stand-in fields are kept (a horse imposter stays a horse);
- mounts `<key>_horse` (copy of CA's mount row: same animations, entity (speed, mass), sounds; variant -> ours);
- land_units.mount -> `<key>_horse`. Works the same for a horseman unit and a chariot (both its horses).
Refused in plain words: no horses (foot units); camels or oxen ("not horses: only horses can take your model");
a model not bound to horse01 ("is bound to humanoid01s: in Blender, use Add Rig from Skeleton File with horse01.anim");
the unit's mount not in the game's mounts table; a key already taken; an empty folder (scan_folder's words).
Warnings: over 15,000 triangles at full detail (CA's bare horse is far smaller), fewer than 4 LODs.

**What a layperson sees.** Copy a horsemen unit; "Rider and horse" now says "Horse: CA's phar_map_horse_medium_meso"
with a Horses choice. Copy CA's horse for Blender, model on it in Blender, export, pick the folder: the build log says
"Horses: your model (my_horse), on CA's hr1_warhorse animations (mount my_mod_horsemen_horse)".

## 4. P1: horse clips (later; options)
Mixamo has no horses, and a horse clip is tied to more than a soldier's: the rider's clip carries the horse's path
and length (cavalry.md), a chariot's pole follows its team, and walk/gallop travel must match battle_entities speeds.
- **Keep CA's (P0, default).** A horse skinned to horse01 already walks, gallops, rears and dies with CA's 105 clips.
- **Adjust CA's (S).** Retime a slot (a quicker trot, a lazier idle) with its timing file (unit_anim.retimed exists),
  the root path scaled with it; for chariots and cavalry the rider/crew clips of the paired slot are retimed too.
- **Retarget from another quadruped rig (M-L).** Sources: a hand-keyed Rigify horse metarig in Blender, or a horse
  animation pack (FBX with its own rig). D7's bone matcher finds a biped's limbs; a quadruped pass would be new
  (spine and neck chain, two front and two hind leg chains by side, tail), mapped onto horse01's 26 named bones plus
  the 73 read on the PC. Export as "synchronized": length and animroot track taken from CA's clip of the slot (as the
  cavalry seat does), so riders and chariots stay in step; hooves checked against footstep height (2 cm).
Recommendation: P1 = adjust CA's; retarget only if the user has a horse clip source in mind.

## 5. How it is checked
- **Kit check 37** (add-on): a skeleton .anim written from humanoid01s' bind pose builds a rig whose heads match the
  built-in rig (< 0.1 mm); a 5-bone test quadruped skeleton ("testquad01") builds, a box weighted to it exports with
  Export Pharaoh Unit's model writer: header skeleton testquad01, bone indices in the file's order, LODs written, and
  reads back through Import CA Model onto the same bones; the humanoid tables are unchanged.
- **phar_scan/test_horse.py** (fakes as test_chariot.py): cavalry and chariot units get variants/mounts/definition
  rows and files, land_units.mount pointed, CA rows unchanged; stand-in kept or the add-on's used; refusals above;
  Copy CA's horse for Blender writes models, textures, horse01.anim and parts.json.
- **In game (first build on the PC):** your horses under the riders / pulling the chariot at walk, gallop and charge;
  far away a horse imposter; no CA unit's horses changed.

## 6. Size and risks
P0: M (editor S-M, add-on S). Risks and open questions:
1. The 73 unnamed bones and the bind pose: until read, the add-on depends on the user's copied horse01.anim.
2. CA's horse definitions' slot names (body/mane/armour?) are unread: "whole horse" puts the model in a Body slot
   and empties the others; if CA's horse has no Body slot one is added (as unit_art does).
3. Does the game accept a new mounts row (new key) for an existing unit's horses? mounts may be referenced elsewhere
   (encyclopedia, campaign mount ancillaries); untested.
4. The swapped stand-ins of cavalry (man imposter on the horse look) are kept as CA has them unless your folder has
   its own stand-in; whether that looks right far away is untested.
5. A horse model much bigger or smaller than CA's will stretch on CA's clips (bones are where CA's horse has them);
   P0 leaves fitting to the user (Import CA Model shows the shape to match).

## Build notes (same builder, after the code)
- **Editor (phar_scan/unit_horse.py), as designed.** `add_to` puts the Horses facts under the page's horse read-out
  (`/api/chariot`); `check_folder` (`GET /api/horse/check`), `apply` (one hook after unit_chariot.apply in the build)
  and `copy_for_blender` (`POST /api/horse/parts`, default folder out\ca_parts\<unit>_horse). The horse's materials
  use the same CA weighted templates as unit_art (horse materials have their own names but the same shader family;
  untested in game). phar_scan/test_horse.py: 32 checks with fakes (cavalry, chariot, rider + horse together, own
  stand-in, refusals, Copy CA's horse, rows written with the schema's mounts v10 / variants v6).
- **Found while wiring the page:** editor.html's spec() never sent `crew` / `crew_anim` (D10 P0/P1) to the editor, so
  crew looks and crew clips chosen on the page never reached a check or a build. spec() now sends them, and `horse`.
- **Add-on (core/game_skeleton.py, 0.10.0 + one operator).** "Add Rig from Skeleton File" builds the rig from a
  skeleton .anim; checked by building humanoid01s from a skeleton file written from its bind pose: heads within
  0.09 mm of the built-in rig (the 16-bit rotation rounding). Shared edits: `rmv2_export.bone_tables()` adds the bone
  order of any rig made from a file (humanoid tables win); `ca_import.import_model` refuses a model on a skeleton
  the scene has no table for (before, it silently read its bones as humanoid01s'); `_far_away` uses the cut-down
  copy for non-humanoid rigs (the shapes stand-in is a man's: it gave 24 triangles on a test quadruped).
- Not built: a built-in horse01 rig (needs the PC's horse01.anim once), "Fit to CA's horse", horse clips (P1).
