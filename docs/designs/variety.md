# Variety inside a unit (round 10, builder "variety")

Design, 9 Dec 2026, by a separate AI (Claude, builder "variety"), written before the code. Opt-in and additive: a unit
without the new choices and without colour-variant folders builds byte for byte as before.

## 1. The problem
CA's men are not clones: each slot of a look (`.variantmeshdefinition`: Body, Helm, Armor, Boots, Beard, shield,
weapons...) holds alternatives and the game draws one per man. A modded unit today mostly repeats one model. Some of
the machinery exists, but a layperson cannot say *how often* each alternative shows, cannot keep CA's heads under
their own armour in the same slot as their own heads, cannot make a recoloured copy without exporting the mesh twice,
and in Blender must tag every mesh's slot and version by hand.

## 2. What exists (read before designing)
- **Editor, section 7, "parts, with versions"** (`unit_art.build_parts`): an add-on parts folder; each slot gets one
  `VARIANT_MESH` per version. Slots the parts don't fill are emptied or kept whole (`keep_others`).
- **Editor, section 8, Look** (`unit_look.py`): a slot can take another game unit's alternatives (a subset via `keep`)
  or be emptied. It replaces the slot; it never mixes yours with CA's in one slot.
- **Unit card** (`unit_card_render._slots`): draws alternative 0 of every slot; *Another soldier* draws alternative n
  (n modulo the slot's count, so repeats show the same man twice).
- **Add-on**: TW Slot + Version per mesh (`TWPartSettings`), Export Pharaoh Unit as Parts writes
  `<name>_<slot>_<version>.rigid_model_v2` and `<name>_parts.json` (`models`: file, slot, version, objects).
Nothing anywhere says how often an alternative shows, and none of it makes texture-only variants.

## 3. Measured (CA's 436 look files in ca_real2 + the Royal Khopesh Guards'; script /tmp/variety_survey*.py)
- Elements: `SLOT` (name, attach_point, use_different_attach_point_parts), `VARIANT_MESH` (model, tag, decal_diffuse,
  decal_normal, cloth_*, mask0-2), `VARIANT_MESH_REFERENCE` (definition: a whole sub-look as one alternative), `META_DATA`.
  **No weight or probability attribute appears in any of them** (AssetEditor knows a SLOT `probability` from older games;
  Pharaoh never writes it).
- **Weights are written by repetition.** 43 slots list one alternative 2 or 3 times (31 `VARIANT_MESH`, 12 references),
  e.g. Hittite bodies `var1, var1, var2` (2:1) and Elamite bodies `body_05, 02, 03, 04, body_05`. Repeats sit together
  (31) or apart (12).
- **"Sometimes none" is an empty `<VARIANT_MESH/>`**: 51 of them (Beard 5 alternatives with 1 or 2 empty, Helm 4-5
  with 1 empty, Bracelet...). Position: last 31, first 8, middle 12.
- Alternatives per slot: 0: 1,993, 1: 1,043, 2: 214, 3: 352, 4: 75, 5: 280, 6: 189; never more than 6 entries in a
  slot. 407 of 436 looks vary at least one body slot.
- **Colour variants of one model**: CA folders hold several `.wsmodel`s over one `.rigid_model_v2` (86 of 783
  humanoid model folders, e.g. `phar_egy_gen_generic_body_01`: plain, `_decal`, `_elder`), each naming other materials
  and textures. A `.wsmodel` is the unit of an alternative, so a recolour costs textures, not a second mesh.

## 4. What gets built
**A. Editor: `phar_scan/unit_variety.py` (new), one call in editor.py after the look, one endpoint, a block in section 8.**
1. **Alternatives and how often.** Every slot of the unit's own look lists its alternatives (yours, your colour
   variants, CA's) with a number *how often* (0-9; 0 = leave it out) and a *none* number (how often a man has nothing
   there). The build writes CA's way: each alternative repeated by its number, `none` as empty `<VARIANT_MESH/>`s
   (after dividing by the common factor; above 12 entries in a slot the numbers are scaled down, with a warning, since
   CA never writes more than 6). Defaults are today's counts, so untouched slots come out unchanged; your parts'
   defaults come from the parts list (`weight`, written by the add-on, below).
2. **Keep CA's too.** A slot your model fills (or emptied for your whole soldier) can tick *also the copied unit's
   (N)*: CA's alternatives of that slot from the copied unit are added beside yours, as CA wrote them (decals, cloth,
   sounds kept), each with its own number (so "CA's heads with your body", or a few of CA's helmets among yours).
3. **Colour variants, automatic.** A subfolder `variants/<name>/` of the art folder holding any of the folder's
   textures repainted (same file names, e.g. `variants/red/leopard_diffuse.dds`) makes, for every model of yours that
   wears a changed set, a twin `.wsmodel` over the same geometry, with its own materials and only the changed
   textures added; the twin is another alternative of the slot (number 1 by default). Works for whole, armour and parts.
   Files not matching a texture of the folder are left out with a warning.
4. **The unit card shows one representative man**: the build puts in each slot first the alternative with the highest
   number (yours before CA's on a tie, never an empty one), so the card (alternative 0) and *Copy parts for Blender*
   show the most common mix. *Another soldier* now steps through distinct alternatives (repeats skipped: one line in
   `unit_card_render._slots`).
5. **Where**: right after `unit_look.build` (it edits the unit's own `<key>.variantmeshdefinition`; with no own model
   and no look, it makes one from the copied unit's as `unit_look` does). The model chain is checked with the new files
   on top. Spec: `"variety": {"slots": {"helm": {"weights": {"<id>": 2}, "none": 1, "keep_ca": true}}}`, ids being
   `mine` / `mine:<slot>_<version>` for yours (stable when the mod is renamed), `<id>@<colour>` for colour twins and
   the model path for CA's. Endpoint `POST /api/unit/variety` (spec, key) answers the slots, alternatives and numbers.
6. Page: in section 8, **Variety: how often each part shows** (opened on request), one row per slot with the
   alternatives' number boxes, *none*, and the *also CA's* tick; a line naming the colour variants found.
   Build notes: "Helm: yours 1 x2, yours wig x1, none x1 (1 man in 4 bare-headed)".

**B. Add-on: new `variety_ui.py`, a `weight` on TWPartSettings, one line in export_parts, two buttons.**
1. **How often** beside Version (1-9, default 1), written as `weight` into `<name>_parts.json`.
2. **Slots from Collections**: tags meshes from where they sit. A collection named after a slot (Body, Helm/Helmet/
   Head/Hair, Armor/Armour/Torso, Boots/Legs, Bracelet, Amulet, Beard) makes each mesh in it a version (1, 2... by
   name); a sub-collection in it is one version named after it, its meshes worn together; meshes outside such
   collections are tagged from their name (`Helm.2`, `helm_wig`). A trailing `x2` (`wig x2`) sets How often.
   Sets The model is: Parts. Reports what it tagged and what it couldn't place.
3. **Export Colour Variant** (name): with the unit exported once, recolour materials (or swap images), press it:
   writes only the textures that differ from the export into `<unit folder>/variants/<name>/` under the export's own
   file names (matched by object and material slot), which the editor picks up by itself.

## 5. Checks
- `py test_variety.py`: fakes (weights by repetition, none, gcd and cap, keep CA's, colour twins and their files,
  representative first, ids, unchanged without a spec), plus a real build of a CA model as "yours" through
  `unit_art.build` + variety (skips without out/extracted) and a round trip of CA's 436 looks (skips without
  `TW_CA_REAL2`): reading and writing with default numbers keeps every slot's alternatives and counts.
- Kit check 50: Slots from Collections on a scene with Helm/1, Helm/`wig x2` and Body collections; Export Pharaoh Unit
  (Parts) writes the weights; Export Colour Variant after a recolour writes only the changed files, under the main names.
- In game (next PC check): a unit with 2 heads at 2:1, a none on Beard, one colour variant and CA's helmets kept:
  look along the ranks for the mix (about 2 in 3 with the first head), the card showing the first head.

## 6. Size, risks, later
M. Risks: the game's pick per man is assumed uniform over entries (CA's own 2:1 repeats only make sense that way, not
tested here); more than 6 entries per slot is unseen in CA's files (capped at 12, to confirm in game); a general wearing
the model through s2fit's fitted copy gets no colour twins (bodyguards do). Later: **sets** (`VARIANT_MESH_REFERENCE`,
"helm 2 only with armour 2"), own shields and weapons (builder "armoury"; their slots get numbers here like any other),
a faction-colour-only variant via `mask0-2` (seen only on Troy horses and capes).

## Build notes (9 Dec 2026, same AI)
Built as designed, with three small changes found while building: *also the copied unit's* brings CA's "none" count
with CA's parts when the slot had none of its own (CA's beards come with their bare chins); the Helm collection's own
meshes are numbered round versions that meshes elsewhere already take by name (a mesh named `helm_2` keeps version 2);
the unit card now also draws CA's whole sub-looks (`VARIANT_MESH_REFERENCE`), which it skipped before (Hittite
charioteers' armour). Alternatives that are the same model with other settings (CA's faction-colour masks on Troy
horses) stay apart, labelled (2). The add-on's output (kit check 50) was taken through `unit_art.build` and this
module in `test_variety.py` (t_addon_output): the wig twice, Helm 1 once, each with its red twin as often.
