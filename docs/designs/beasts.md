# Oxen and camels: your own mount on any mount skeleton (addendum to horse.md)

Builder "beasts" (a separate AI, Claude), 8 Dec 2026, round 8. Follows horse.md and realdata.md. Written before the
code. Untested in game.

## 1. The problem
"Your own horses" works for horse01 only. A layperson who copies the Sea Peoples' oxen chariot
(phar_sea_fac_pel_oxen_chariots, mount on ox1_oxen_draught) or the Ahlamu camel riders / pack camels
(phar_map_nat_aber_ahlamu_camel_riders, ..._pack_camels; mount on camel01_warcamel) is told "only horses (horse01) can
wear your model for now". The rider on a camel already goes through cavalry's rider code; only the beast is refused.

## 2. What was measured (here, without the game's oxen01/camel01 files)
- **Skeletons (game pack index, file sizes):** oxen01.anim 7,959 bytes, .bone_inv_trans_mats 5,288 = **110 bones**;
  camel01.anim 3,477, .bone_inv_trans_mats 2,552 = **53 bones** (8 + 48 per bone, as horse01's 99). Names and bind
  pose are only in data.pack: **no built-in oxen/camel rig can be made here** (horse01_rig.json was measured on the
  real file). CA's models: camel01/phar_uga_camel/phar_uga_camel_01..03 (318 KB each, look phar_uga_camel, 599 B);
  oxen01/phar_sea_oxen_01 (180 KB, wsmodels _01.._03, look phar_sea_pel_oxen, 596 B). Slot names unread.
- **Animation tables (animation_tables.animpack):** ox1_oxen_draught (oxen01, 34 slots: stand, idles, walk 42, run 54,
  charge 128, steps/turns, deaths, attacks 505-507); camel01_warcamel (camel01, 92 slots, the horse's slot numbers:
  walk 42, trot 43, canter 53, gallop 54, charge 128, combat idles, attacks 505-512, deaths). Rider tables
  hu1_warcamel_spear_and_shield / _spear_and_bow: humanoid01s, mount camel01_warcamel, the horse's rider slots with
  hu1s_camel_rider_* clips (1, 1996, 1998 stand, 2001 walk ... 2015 charge, 2016-2023 steps/turns, 2112-2116 combat
  idles, 2127-2134 attacks, 2180-2184 idles, 2190-2220 deaths; no jumping attack 2152); slots 505-509 also hold CA's
  foot spear clips (not rider slots, left alone). (Corrected after the first test run: an early dump was cut short.)
- **Camel rider seat vs horse** (CA's two humanoid01 camel rider clips in ca_samples vs hu1_hr1_sps_rider1_walk_01):
  hips **2.15-2.16 m** above the animroot (horse 1.66 m), 0.13-0.14 m further back; feet only 0.26-0.30 m below the
  hips (horse 0.63 m): knees folded up at hip height; thigh and shin 33-47 degrees off the horse seat.
  **The editor's seating need not differ:** seat() already takes the animroot, hips and legs of the CA clip each slot
  replaces, so a camel rider clip is seated at the camel's height and leg pose. Only the add-on's "Clip is for: Rider"
  preview uses one fixed (horse) seat: in Blender a camel rider sits 0.5 m low with long legs; the build fixes it.

## 3. What will be built
**Editor (phar_scan/unit_horse.py, generalised; one module still).** A table of mount skeletons: horse01 (horse,
horses, `_horse`), oxen01 (ox, oxen, `_oxen`), camel01 (camel, camels, `_camel`). Everything horse-only becomes per
skeleton: the page's choice is **Mount: CA's / my ox (camel, horse) folder**, the check and the build expect the
mount's own skeleton, files go under `variantmeshes/_variantmodels/<skeleton>/<mod>/<key><suffix>/`, rows
`<key><suffix>` (variants + mounts copies, land_units.mount pointed). Horses build exactly as before (same keys,
paths and words). The whole-animal slot: body / horse / camel / ox / oxen / mount, or the look's only slot without an
attach point (CA's small oxen and camel looks are likely one slot); else a Body slot is added as before. Refusals as
before (foot unit, mount not in mounts, look missing, key taken, model on another skeleton: "bound to horse01, but
camels move on camel01"); a mount on a skeleton outside the table is refused in words. **Copy CA's mount for Blender**
copies the look's models and textures, `<skeleton>.anim` (oxen01.anim / camel01.anim) and parts.json (default folder
out\ca_parts\<unit>_<noun>). Spec field stays `horse: {folder}`. Riders: camel rider labels and notes say "camel"
("the camel's path"); Use my clips fills the camel rider slots as a horse rider's.

**Add-on.** No built-in oxen/camel rig (not measurable here). **Add Rig from Skeleton File** also takes the copied
folder's **parts.json** (reads its skeleton and the .anim beside it; for horse01 the built-in rig), so a layperson
picks one file the editor wrote. A model on oxen01/camel01 exports with CA's mount distances (horse's 15/30/45/1000 m,
until CA's camel/ox models are read); Import CA Model takes a camel/ox slot as the body for Weights from CA Body.
**Kit check 45:** a 53-bone test skeleton named camel01 (and a 110-bone oxen01) written as a skeleton .anim with a
parts.json, built through the parts.json path, a box exported (skeleton name, bone order, mount distances) and read
back; parts.json naming horse01 gives the built-in horse rig; with CA_REAL_DIR, any copied oxen/camel folder is built
from CA's own .anim and its models round-trip.

**Checks.** phar_scan/test_beasts.py with fakes shaped like the read-outs (oxen chariot 4 crew, 2 oxen per chariot,
ox1_oxen_draught; camel riders and pack camels on camel01_warcamel with hu1_warcamel_spear_and_shield); test_horse.py's
oxen refusals become a refusal of an unknown mount skeleton. In game: oxen pulling the chariot and camels under the
riders at walk, gallop and charge; a camel rider's own clip at the camel's height.

## 4. Risks
CA's oxen/camel slot names, attach blocks and LOD distances are unread (the next PC check reads them); one ox mount row
may pull with 2 oxen per chariot as horses do (num_mounts); a camel model much unlike CA's will stretch on CA's clips.
