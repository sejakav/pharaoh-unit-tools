# Armoury: CA's weapons, shields, helmets and worn parts as a library (design, round 10)

*Written by a separate AI (Claude, builder "armoury"), 8 Dec 2026, before building. Reviewed by the coordinator.*

## Problem
A layperson making a unit wants CA's spear, khopesh, bow, shield or helmet on their soldier instead of modelling one.
Today the editor's section 8 (*Look: the game's parts*) can only say "this slot like unit X" (search by unit name, unit
cards as pictures); you have to know which unit carries the spear you want, and weapons are offered only from units
with the same animation set. You cannot search "khopesh", "Hittite helmet" or "two-handed axe", cannot see the part
itself, cannot mix two units' spears in one slot, and a CA helmet cannot go on a whole model of your own (its Helm
slot counts as "your own model"). In Blender, CA's weapons come in only as part of a whole soldier (Copy parts for
Blender, Import CA Model) and lie at the rig's feet, not bound to the weapon bone.

## What exists (kept, built on)
- `unit_look.py` + section 8: per slot *the copied unit's* / *like unit X* (tick alternatives) / *Empty*; Preview and
  Another soldier; **Copy parts for Blender** (one soldier -> `parts.json`); far-away stand-in pick.
- `unit_art.py`: own model *whole* (body slots emptied, weapons/shield/quiver kept: "the game's weapons stay"),
  *armour*, *parts*; `unit_look.locked_slots`.
- Add-on: **Import CA Model** / **Start from CA Model** (`core/ca_import.py`; props come in as reference in their
  be_prop frame at the rig origin), **Weights from CA Body**, D1 weapon grips (Weapon Bones Follow Hands keys
  be_prop_0/1/2 in every baked clip), Bind Prop.
- Card renderer (`card_render_blender.py`, job kinds card / clip / portrait) and its background queue (`anim_preview`).

## Measured (CA's files)
- Pack index (`pack_index.json.gz`): 3,350 models under `_variantmodels`; for soldiers: `man/` (humanoid01) and
  `humanoid01s/`: weapons 99 + 75, shield 187 + 133, helmets 324 + 175, hair 91 + 65, armour 431 + 339, leg 42 + 20.
  `humanoid01s2/` holds the lords' own parts (bigger skeleton): left out.
- Weapons and shields are static props (no skeleton in the RMV2 header); helmets, armour, legs, hair are skinned on
  humanoid01s or humanoid01 (both worn by CA's soldiers).
- 437 of CA's variant mesh definitions read (ca_real2 + the khopesh guards): props hang by **attach point**, not slot
  name: weapon_1 = be_prop_0 (two-handed weapons, 163 uses), weapon_2 = be_prop_1 (one hand), shield = be_prop_2,
  weapon_3/4/5 = be_prop_3/4/5 (bows on 3, arrows on 4). Worn slot names vary (Helm/helm/helmet/hair/head,
  Armor/armour/torso, Boots/boots/legs, Beard/Beards). CA writes per part: META_DATA audio types
  (`audio_melee_weapon_type:spear_|club_|sword|dagger|axe_`, `audio_shield_type`, `audio_armour_type`), and
  attributes `cloth_constraint_file`, `cloth_collision`, `decal_*`, `mask0-2`, `tag`. Some props are bare
  `.rigid_model_v2` (the arrow), most `.wsmodel`.

## What I'll build
**Editor (`phar_scan/armoury.py`, new; small hooks in unit_look.py, editor.py, editor.html, card_render_blender.py)**
- **The library index**: every soldier part from the pack index (paths only, instant), each with *kind* (spear, sword,
  khopesh, axe, club/mace, hammer, bow, arrow, javelin, sling, dagger, standard, torch, other weapon; shield; helmet;
  hair/beard; armour, bracelet, amulet, cape; legs), *two-handed*, *faction/culture* (from CA's name prefixes:
  Egyptian, Hittite, Canaanite, Sea Peoples, Assyrian, Babylonian, Mesopotamian, Nubian, Achaean, Trojan, ...),
  *skeleton* (folder). Then CA's use, read once from every variant mesh definition and cached
  (`out/armoury/index.json`, keyed by the packs' signature): which attach point / slot CA puts it in, CA's exact
  VARIANT_MESH (metas, cloth, decals), and the foot units (and their animation sets) that wear it.
- **Section 8, per slot**: *Change…* opens two tabs: *Like another unit* (as now) and **CA's parts library**: search
  (name, kind, culture words), kind chips, a grid of small rendered pictures; click adds the part to the slot's
  alternatives (the game picks one per soldier; up to 6), x removes. Only parts that fit the slot are listed: a held
  slot gets the parts CA hangs on the **same attach point** (so the model's origin sits in the grip CA made it for),
  a worn slot the parts of its kind. Badge **fits** when a CA unit with this unit's animation set holds it, else
  *other fighting style* (allowed, with a warning at build: the grip may look off in attacks). On a whole own model
  the emptied Helm/Armor/... slots may take library parts too (a CA helmet over your model; Body stays yours).
- **Spec**: `look.slots[<slot>] = {"library": [<model path>, ...]}`. The build (one hook in `unit_look.build`) writes
  each part as CA wrote it in its first definition (else a bare model with the kind's audio meta), creates a missing
  slot with CA's attach point, refuses a prop on another attach point or an unknown path, and warns for *other
  fighting style*. Nothing of CA's changes; the pack only points at CA's models (as section 8 does now).
- **Pictures**: a new job kind `thumbs` in `card_render_blender.py`: many parts in one background Blender run,
  128x128 each (Workbench, CA's diffuse, three-quarter view, long weapons laid diagonally), kept in
  `out/armoury/thumbs/` and made again only when the renderer changes; the page asks for the visible ones. Without
  Blender the grid shows names only.
- **Copy for Blender** (per picked part, or all picks of a slot): the part's model and textures, read-only, into
  `out/armoury/parts/<part>/` with a `parts.json` (slot, attach point, kind, culture, picture). 

**Add-on (`armoury_ui.py` + `core/armoury.py`, new; one draw line, one CLASSES line in `__init__.py`)**
- Box **CA's parts library** under *Armour on CA's bodies*: the library folder (default `<Unit Editor
  Folder>/out/armoury/parts`), search and kind filter, a picture grid of the copied parts, and **Import CA Part**:
  worn parts load skinned on the Target Rig as reference (or *as a starting mesh*); weapons and shields load bound to
  their be_prop bone (bone parent), so in the rest pose they sit where CA builds them and in any baked clip (Weapon
  Bones Follow Hands) they are in the hand. They stay reference: Export never writes them, the editor's slot holds
  CA's part.

## What a layperson sees
Section 8 -> Weapon 2 -> Change… -> CA's parts library -> types "khopesh" -> pictures of CA's khopeshes, those that fit
marked -> clicks two -> the slot reads "2 CA parts: royal khopesh guards sword 01, gen egy sword 02". Preview shows the
soldier with them. Copy for Blender -> in Blender the khopesh is in the grid, Import CA Part, play a clip: it is in
the hand.

## How it is checked
- `phar_scan/test_armoury.py`: the index over the real pack index (counts per kind/culture/skeleton) and the 437 real
  definitions (attach points, metas); building a look with library parts over fakes (CA's VARIANT_MESH kept, slot
  created with its attach point, wrong attach point refused, other-style warning, whole-model helmet); Copy for
  Blender with CA's real khopesh guard files; the `thumbs` job rendered in the Blender module when present.
- Kit check **54**: a library folder with a made-up prop and a worn part (and CA's khopesh if found): listing and
  search, Import CA Part puts the prop on be_prop_1 (at rest exactly as Import CA Model; posed, it follows the bone),
  the worn part skinned with its weights, pictures loaded.
- In game (next PC check): a sword unit with a library khopesh and a library helmet on a whole own model.

## Size and risks
M. Risks: reading ~4,500 definitions once on the PC (a few seconds; cached); Workbench in background Blender on the
user's PC (falls back to names); parts CA never puts in a definition get a guessed audio meta; grips of *other
fighting style* parts are not checked beyond the attach point.

## Build notes (same AI, after building)
- Built as designed. Measured on the real pack index: 2,182 soldier parts (armour 722, helmets 504, shields 329,
  hair 245, beards 73, legs 68, spears 32, axes 32, bows 30, capes 29, clubs/maces 29, swords 16, quivers 15,
  standards 13, javelins 8, khopeshes 6, ...; no weapon left without a kind); humanoid01 1,306, humanoid01s 876.
  On 436 real definitions: every shield on be_prop_2, every two-handed weapon on be_prop_0, bows on be_prop_3, arrows
  on be_prop_4. Index of 2,182 parts with 436 definitions: about 1 s here; cached as `out/armoury/index.json`.
- Pictures: 128 x 128, Workbench with CA's diffuse, long weapons laid along the diagonal (drawn twice the size and
  averaged down); one background Blender per 24 parts. Checked on CA's khopesh, hair and shield.
- "fits" compares with the copied unit's animation set. A unit that plays your own clips (Use my clips) is not
  compared with your clips' weapon (D1 Weapon choice) yet: the attach point is what keeps the grip right.
- The Blender grid lists only parts copied with Copy for Blender (Blender cannot read the game's packs).
- Real files that would make the next test complete (paths from the pack index, for the coordinator to extract):
  `variantmeshes/variantmeshdefinitions/*.variantmeshdefinition` (4,520 files, 19 MB: every CA definition, for the
  usage index and "fits" on all units), and for pictures a few parts with their `.wsmodel`, `materials/*.material`
  and `tex/*_diffuse.dds` (e.g. `humanoid01s/weapons/phar_gen_egy_generic_bow_01/`, `man/weapons/troy_spear/`,
  `humanoid01s/helmets/` one Hittite and one Egyptian helmet).

## Build notes, part 2: the whole game (same AI, with the coordinator's extract /home/claude/ca_real3)
- All 4,154 of CA's look definitions and the game's tables (531 foot units on the human skeletons): index built in
  about 1-2 s here; 2,123 parts, 1,771 used by CA's definitions, 1,510 worn by foot units. Every soldier part a
  definition names is in the library; every shield is on be_prop_2, every two-handed weapon on be_prop_0, bows on
  be_prop_3, arrows on be_prop_4, javelins on be_prop_5 (on the back); no worn part on a prop bone. All 8,383 parts
  of CA's 531 foot units are offered as "fits" in their own slots.
- Fixed from what the full data showed:
  - CA names some Troy helmets and armours by their bare .rigid_model_v2 although a .wsmodel sits beside them; those
    references are now parts of their own (before, their use was lost).
  - CA's worn slots also have names like Bracers, kilt, Pouch, Sleeves, Plate, Chest, cloths and the typo Breads: a
    slot with an unknown name is offered what CA put in slots of that name (Chest and Plate count as armour, Breads as
    beard); a quiver in a Body slot is offered there too.
  - Kinds come from the file's own name first: CA's troy_javelin folder holds one-handed spears and a two-handed
    mace, which were all called javelins.
  - Left out of the library (none is in any CA definition): the skinned bows CA's animations draw (*_weighted, on a
    prop skeleton such as p_longbow01_hu1), Troy's ghost copies (*_ethereal), cinematic and proxy standards,
    placeholders and test files.
  - "fits" was too strict: exact animation set only, so 185 of 279 shields were "other style" for a sword-and-shield
    unit. Now a part fits when CA's units with this animation set hold it, or a part of its family (swords,
    khopeshes and daggers; clubs, maces and hammers) on that attach point (`styles` in the index). Sword-and-shield
    right hand: swords, khopeshes, daggers fit, spears and axes do not; spear-and-shield: spears; every shield fits a
    shield unit; every bow CA uses fits an archer's bow prop.
- Pictures checked on the extract's bow, two spears, the red crown, a tinted shield and an armour, with their real
  textures: shields are now drawn from their face (away from the handle), the picture is a little brighter (CA's
  diffuse maps are dark), a texture shared by parts is sent once. Faction-tinted areas show untinted (Workbench draws
  the diffuse only).
