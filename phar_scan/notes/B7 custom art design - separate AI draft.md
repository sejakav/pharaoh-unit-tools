# B7: a unit with its own model, textures and animations (design draft)

**Written 7 Dec 2026 by a separate AI (Claude, in the chat about the "Total War Unit Bridge" Blender add-on), not by this toolkit's original author.** Agreed by the user on 7 Dec 2026. **Step A was built the same day** (see Progress at the end); nothing is tested in game yet.

## What was found

### How a unit reaches its animations (checked in the Assembly Kit tables and the RPFM schema)

- `land_units.man_animation` points at `battle_animations_table.key`. That table has just two fields: `key` and `skeleton`.
- The key, for example `hu1_basic_sword_and_shield`, is also the name of an entry in the game's animation tables, which live in `animations/animation_tables/animation_tables.animpack` (inside `data.pack`, about 30 MB). Pharaoh is built on the Troy engine, so the layout should be the older Troy/Warhammer II one: an `animation_tables.bin` lists each entry (name, skeleton, mount, fragment files), and each `.frg` fragment file maps animation slots (idle, walk, run, attack...) to `.anim` files. AssetEditor's source reads it that way. **Checked 7 Dec** on Pharaoh's own pack (copied out by `Extract unit art samples.bat`): 179 files, the table `.bin` (version 2, 178 entries, the same as the loose copy beside it) and one `.frg` per entry, named after the entry (`hu1_basic_sword_and_shield.frg`); the fragment names listed inside the `.bin` are not file names. Every file reads to its last byte with AssetEditor's layout (reader: `tw_animpack.py` in the AI's tests, to be moved into the toolkit with Step B).
- **Pharaoh's `humanoid01s` tables play `humanoid01` animations**: the entries in `hu1_basic_sword_and_shield.frg` name `skeleton humanoid01` and files under `animations/battle/humanoid01/`. So retargeted clips should target `humanoid01` (73 bones, the skirt is cloth-simulated).
- AssetEditor's Troy slot names fit Pharaoh only for the low numbers (1 STAND, 42 WALK_1, 53 RUN_1, 128 CHARGE). Above about 1,100 they disagree with the files (a slot called WALK_SHIELD_UP_2 holds a celebration). Step B should let the user swap animations by their vanilla file names (`hu1_sws_walk_01.anim`), not by slot names.
- The skeleton comes from that table, not from the model. Of 3,822 vanilla land units, 3,359 use a `humanoid01s` table (with skirt bones) and 431 use `humanoid01`. The Royal Khopesh Guards (`phar_main_pharaoh_elite_royal_khopesh_guards`) use `hu1_basic_sword_and_shield` on `humanoid01s`, which matches the model tested in AssetEditor.
- Pharaoh's `.anim` files are version 7, and AssetEditor's glTF importer writes version 7. They should be compatible; not yet tested in game.

### Pharaoh's textures (checked by decoding the Royal Khopesh Guards and a Troy armour)

Pharaoh uses the older **specular/gloss** layout, not Warhammer III's metal/roughness one. Each model part's `.material` file has four textures of its own:

| File | Format | Contents |
|---|---|---|
| `_diffuse.dds` | BC3 (DXT5), sRGB | RGB: colour, with metal parts dark. A: cut-out (holes, fringes) |
| `_specular.dds` | BC3 (DXT5), sRGB | RGB: shine colour (metal bright and tinted, cloth dark grey). A: gloss (shiny = white) |
| `_normal.dds` | DXT5 | The same "orange" layout as Warhammer III: R = 255, G = Y, B = 0, A = X |
| `_mask.dds` | DXT5 | R, G, B: where the faction colours go (A unused) |

The gloss-in-specular-alpha reading is inferred from the pictures (metal trim is bright there, cloth is dark), not from CA's documentation.

The material files use `shaders/system/weighted_standard_4.xml.shader` (LOD 0-1) and `weighted_standard_2.xml.shader` (LOD 2-3), and the `.wsmodel` lists one material per LOD. Pharaoh's own models are `RMV2` version 7 with the skeleton name in the header, the same as AssetEditor writes.

**AssetEditor's glTF importer builds Warhammer III materials and textures**, and its texture converter is broken in v0.79 anyway. So the Pharaoh textures and material files have to come from our tools.

## The plan, in three steps (each usable on its own)

### Step A: a unit with its own model, vanilla animations (M)

In the Blender add-on:
1. A new skeleton profile `pharaoh_humanoid01s.json` (same bone map as now, plus the skirt bones left to the original weights).
2. **Export Pharaoh textures**: from the model's Blender material (Principled BSDF), bake or read base colour, metallic, roughness, normal and alpha, then write the four Pharaoh DDS files:
   - diffuse = base colour x (1 - metallic); alpha = cut-out
   - specular = a mix from plain grey (4% reflectance) to the base colour by metallic; alpha = gloss = 1 - roughness
   - normal = the orange layout
   - mask = black unless the user paints a faction-colour mask (an optional image input)
3. Compression: a small BC3 encoder written with numpy, which Blender ships. That is slower than CA's tools (seconds a texture) but needs nothing installed.

In the unit editor (`phar_scan`):
1. A new **Custom art** box on a unit: pick a folder holding the `.rigid_model_v2` (from AssetEditor's import) and the four textures.
2. The editor writes, in the mod's own paths (never over CA's files):
   - `.material` files, copied from the cloned unit's vanilla material and with only the texture paths changed
   - a `.wsmodel` naming those materials for each LOD
   - a `.variantmeshdefinition`, copied from the cloned unit's. CA builds a soldier from slots (checked on the Royal Khopesh Guards): Body (skin, carrying the voice and sound tags), Helm (hair), Armor (with a skirt cloth simulation), Boots, Bracelet, and weapon and shield slots on `be_prop_*` bones. Two modes: **whole person** (the model goes in the Body slot with the Body's and Armor's tags; Helm, Armor, Boots and Bracelet are emptied; weapons, shields and quiver stay) and **armour only** (the model replaces the Armor slot)
   - a new `variants` row and the unit's `unit_variants` row pointing at it
3. All of these go into the pack through `write_pack(..., extra_files=...)`, which already supports extra files.
4. `assets.py`'s chain check runs on the mod's own files as well as the game's, so a broken path is a problem before anything is written, the same as the table checks.

### Step B: the unit's own animations (L)

1. The unit editor reads the cloned unit's `man_animation` entry and its fragment(s) from the vanilla animpack, through the scanner's pack index.
2. The user picks which slots to replace (for a start: idle, walk, run) and gives an `.anim` file for each, made by the add-on and AssetEditor.
3. The editor writes a mod animpack holding its own table `.bin` (one entry under a new key, copied from the vanilla one) and its own `.frg` (vanilla slots unchanged, chosen slots pointing at the new files), plus a `battle_animations_table` row (new key, `humanoid01s`) and the unit's `land_units.man_animation` set to it.

Before building this, the vanilla animpack needs reading once to confirm the format (see the open questions).

### Step C: the in-game test (S)

Make a test pack with Step A on one cloned unit, load a custom battle, and look. Then the same with Step B. Nothing on this page counts as working until that test passes.

## Open questions

1. **Does the game accept a model AssetEditor wrote with a Pharaoh skeleton?** It opens and animates in AssetEditor; the game itself is untested. Step C answers it.
2. **The animpack layout**: confirm by reading `animation_tables.animpack` once. The unit editor's own pack reader could copy it out of `data.pack` (about 30 MB) to `out/`, where the AI can read it.
3. **Does the game merge a mod's animation table with the vanilla one?** In Warhammer II, mods add their own table `.bin` beside CA's; in Pharaoh it is unchecked.
4. Is gloss really in the specular map's alpha? A test texture with gloss painted in stripes would show it in game.

## Progress (7 Dec 2026)

**Step A built, not tested in game.**
- Blender add-on 0.5.0: **Export Pharaoh Textures** (panel 3) writes the four DDS files (`core/pharaoh_textures.py`, `core/dds_bc3.py`, a numpy BC3 encoder: 42 dB on a CA texture, 0.3 s for 1024 px with mips). It reads the material's node graph (Image Texture, Mix, Math, Separate Color, Invert, RGB, Value), which covers glTF and FBX imports; anything else is named in a warning. Known-answer tests and the 8 add-on checks pass in Blender 4.2 and 5.3.
- Unit editor: section **7. Own model and textures** on a new unit (folder, mode, Check folder), built by `unit_art.py`. It writes the model, the four textures, a `.wsmodel` (one material line per LOD and part, read from the model's header), a `.material` (CA's Royal Khopesh Guards weighted4 material with only its name and textures changed), the `.variantmeshdefinition`, a `variants` row and the unit's `unit_variants` rows. The model chain is checked with the mod's files over the game's (`assets.Checker.walk`) before anything is written. Tested offline on CA's tables and files; the editor itself was not run here.
- **Several materials (add-on 0.5.1, same evening)**: a model may wear several texture sets. *Checked in AssetEditor's source:* its glTF importer writes one LOD, one part per glTF primitive, named after the Blender object (`<object>_partN` when an object has several materials, `_splitN` when a part is split for size). *Checked on Blender 4.2 and 5.3:* the glTF exporter makes an object's primitives in material slot order, skipping unused slots. So the add-on writes `<name>_parts.json` (object → texture sets), and `unit_art.py` reads each part's name from the model (at byte 82 of the part, a 32-byte field; checked on CA's Troy model, empty in CA's Pharaoh one) and gives it the matching set's `.material`.
- **Levels of detail (same evening)**: AssetEditor's glTF import writes 1 LOD; the user ruled that out. *Checked in AssetEditor's source:* the Kitbasher's save generates LODs (Lod Stategy "Default", Number of lods 4: triangles kept 100/65/30/10%, close to CA's Khopesh model at 100/55/27/15%); from the third LOD it switches parts to 2 bone weights ("Fast AnimVertex") and merges parts with equal materials ("Merge Alpha"). `unit_art.py` now refuses a model with under 2 LODs, gives each part CA's 4- or 2-weight material by its vertex type (as CA's models do), and refuses a far LOD that lost a texture set to merging, naming the boxes to untick.
- **New risk found**: CA's Pharaoh `.rigid_model_v2` files hold no texture paths (the `.material` gives them), but AssetEditor's importer writes Warhammer III-style materials with texture paths into the model. The game may ignore them, or not; the in-game test answers it.

**Next**: the in-game test of Step A (one cloned unit, custom battle), then Step B.

## Measurements of CA's units (7 Dec 2026, same AI)

Taken from the Royal Khopesh Guards' files (copied out by `Extract unit measurement samples.bat`) and the humanoid01 skeleton. *Checked* means read from the files; the rest is inference.

**Budget for one soldier** (*checked*, triangles at LOD 0 → LOD 3; distance of each LOD in brackets):

| Part | Skeleton | Triangles | LOD distances | Texture |
|---|---|---|---|---|
| Body (12 cut versions: `_armsfeet`, `_torsolegs`… with the parts under armour removed) | humanoid01 | 4,700–6,800 → 600–800 | 10/20/30/500 | 2048×1024 |
| Khopesh armour | humanoid01s | 8,200 → 1,000 | 10/20/30/500 | 1024 |
| Hair | humanoid01s | 4,900 → 335 | 3/6/14/200 | 1024 |
| Legs | humanoid01s | 1,100 → 80 | 10/20/30/500 | 1024 |
| Bracelet | humanoid01s | 1,600 → 40 | 10/20/30/500 | 1024 |
| Sword, shield (not skinned: vertex type 0, they ride the `be_prop` bones) | – | 450–560 → 20–70 | 3–4/5–10/10–15/300–500 | 512×256, 1024 |

A whole soldier is about 21,000–23,000 triangles at LOD 0 and about 2,500 at LOD 3. The X Bot test model is 55,000, about 2.5 times too many; the add-on should warn and reduce. CA's far LODs use 2 bone weights (vertex type 3) on armour, legs and bracelets, but the body keeps 4 at every LOD. Only the armour has a faction-colour mask (here its red channel only); body, hair, legs, bracelets, sword and shield have none. Beyond the model's own LODs the unit is drawn as `variants.low_poly_filename`: a shared 178-triangle stand-in (`troy_imposter_tunic_small_shield`), so a custom unit looks like a tunic soldier far away unless it gets its own stand-in.

**Unit cards** (*checked*): `ui/units/icons` 136×280, `icons_medium` 244×520, `icons_big` 544×1112, each a render on a transparent background, each with a `_mask1.png` (faction colour, alpha up to 192). The painted "alt" style has its own set under `alt/` and `alt/large/` (68×140 to 544×1112). Blender can render the main cards and masks; the painted alt style needs another answer (reuse the copied unit's, or a stylised render).

**Animations** (*checked* on hu1_sws stand, walk, run, charge, attack_01):
- **20 frames per second** (Warhammer III uses 30): the add-on must sample Pharaoh clips at 20.
- **Weapon bones for sword and shield:** `be_prop_1` stays 0.100 m from `hand_right` in every frame (the khopesh; its slot is `weapon_2` on `be_prop_1`), `be_prop_2` stays 0.053 m from `hand_left` (the shield, slot `shield` on `be_prop_2`), `be_prop_0` is not held. The add-on's current rule (be_prop_0 → right hand, be_prop_1 → left hand) is wrong for these units; it must follow the weapon set.
- **Speeds:** the clips travel 1.51 (walk), 3.57 (run) and 5.74 m/s (charge), while the unit's `battle_entities` row says 1.6, 2.9 and 4.2. So the game stretches clips to the unit's speed (inferred; to confirm in game); custom clips need sensible root motion, not exact speed.
- **Metadata:** each clip has `.anm.meta` / `.meta` (when the weapon is docked in the right or left hand, hand grip poses, for attacks the impact position, speed and time, camera shake, splices of other clips) and `.snd.meta` (footsteps, foley). The fragment names them per entry. Step B can keep the vanilla metadata of a slot and swap only the `.anim`, keeping grips, hit timing and sounds, as long as the new clip is about as long; AssetEditor's source has a reader for these (`Shared/GameFiles/AnimationMeta`).
- The body's skeleton is `humanoid01` and the clips are `humanoid01`; `humanoid01s` adds only the skirt bones.

**Proportions** (*checked*, scaled to the same height): Mixamo bodies differ from CA's `humanoid01` by up to about 20% (X Bot: forearms +18%, shoulders −19%; the Mixamo soldier: shoulders +18%). After the skin move, the X Bot's hand sits about 10 cm from the game's hand bone, so weapons float. The add-on needs a "fit to CA proportions" step before binding.

**What this asks of the tools, by priority:** (1) add-on: 20 fps for Pharaoh and weapon-bone rules per weapon set; (2) add-on: fit-to-proportions and a triangle budget warning with automatic reduction; (3) a direct RMV2 writer in the add-on with LODs from Blender, removing AssetEditor from the chain; (4) card rendering; (5) step B with the vanilla metadata kept; (6) own far-away stand-ins.

## In-game result of Step A (7 Dec 2026, evening)

**Worked.** `sun_guard_test.pack` (Mixamo's Y Bot, AssetEditor-written RMV2 v7 with 4 LODs, the editor's own `.wsmodel`, two materials, eight textures, "whole person" mode) loaded in a custom battle without a crash. The unit formed up, walked, ran and fought with CA's sword-and-shield animations, khopesh in the right hand and shield on the left. Both texture sets showed (the Y Bot's own plain teal and grey; it has no picture textures). So the risk about AssetEditor's Warhammer III texture paths inside the RMV2 did not matter.

**Seen:** no blood on the soldiers. CA's Pharaoh armour material has no blood slot at all (Warhammer II's has three `s_blood_map` slots); CA's body is the same RMV2 type (65, weighted) but wears `weighted_skin_decal_4`, with decal arrays, a mud normal, noise and a second-UV tile parameter, and the Body slot's mesh carries `decal_diffuse` / `decal_normal`. Likely, blood and mud on Pharaoh soldiers go through that skin material, which our model does not use. Proposed test: let a texture set be marked "skin" so its parts get CA's skin material (only diffuse, normal and specular swapped), keep the Body mesh's decal attributes, and look for blood in battle. Risk: decals use the second UV set, which AssetEditor's import may leave empty.

**Built for the second test (same evening):** a texture set can be marked "skin" in section 7 (after Check folder); its 4-weight parts then get CA's skin material (`phar_egy_gen_generic_body_01_decal.xml.material`, shader `weighted_skin_decal_4`, only diffuse, normal and specular swapped) and, in "whole person" mode, the Body mesh keeps CA's `decal_diffuse` / `decal_normal`. 2-weight parts of a skin set keep the standard 2-weight material (CA's bodies have no 2-weight skin material). Units with their own model now get an empty `low_poly_filename` (as 120 of CA's 2,170 unit variants have, Pharaoh's Sea People bodyguards among them), so they keep their own LODs until the picture card. `sun_guard_test.pack` was rebuilt with the robot's body set as skin. Not yet seen in game.

## Item 3: fit to CA's proportions and triangle budget (7 Dec 2026, late evening, same AI)

- **Add-on 0.5.3, Fit to TW Proportions** (on by default in Move Mesh Skin to TW Rig). *Checked:* after Auto-Align, Mixamo joints sit 2-6 cm from `humanoid01`'s (X Bot elbow 5.8 cm, shoulder 6.5 cm). The skin is now reshaped as it is bent: limb, spine, neck and finger segments stretch along their length so each next joint lands on CA's; the hips, chest and hands get one limited reshape (0.8x-1.25x); CA's collarbones start on the centre line (Mixamo's 4.5 cm out), so theirs stay put and the collarbone stretches. Result on Y Bot and X Bot: the skin at each checked joint sits on CA's joint within 0.6 cm of how it sat on Mixamo's; no face turned over.
- **Triangle budget.** *Checked, full-detail triangles of CA's Pharaoh models:* body 6,800, khopesh guards' armour 8,203, hair 4,888, legs 1,108, bracelet 1,608 (a whole soldier about 22,600), khopesh 452, shield 560; CA's farther LODs keep about 55%, 27%, 12%. `sun_guard_test` was 55,320 / 35,958 / 16,596 / 5,532. The add-on shows the count against a budget, Validate warns, and Reduce to Budget simplifies (Y Bot 55,320 -> 22,998, surface within 1.2 mm, weights re-limited to 4 bones).
- **unit_art.py** reads each LOD's triangle count and Section 7 warns when the first LOD is over 1.5x the budget (whole person 23,000, armour only 8,200).
- Not yet seen in game: a fitted, reduced model. To try it, rebuild `sun_guard_test` from a fitted and reduced Y Bot.

## Item 4: the model written by the add-on, and a far-away stand-in (7 Dec 2026, late, same AI)

- **RMV2 v7, checked.** Layout from AssetEditor's RigidModel code; CA's Pharaoh body, armour, hair, legs, bracelet, khopesh and shield models (and AssetEditor's sun_guard) read and write back byte for byte (`rmv2.py`, in the add-on and in phar_scan).
- *Checked, CA's Pharaoh soldiers:* material type 65 with no name, folder or texture paths inside (the wsmodel gives them); 11 attachment points (spine_1, spine_2, both collarbones, head, be_prop_0..5) with identity matrices; LODs at 10 / 20 / 30 / 500 m keeping about 55 / 27 / 12 % of the triangles; LOD 0 at quality 2; 4 bone weights at LODs 1-2 and a 2-weight layout at 3-4 whose second weight byte doesn't behave like a weight (the add-on writes 4 weights throughout, as AssetEditor's models that worked in game).
- *Checked, the stand-in* (`troy_imposter_tunic_small_shield`): LOD levels 4 and 5 at 500 and 10,000 m, 178 / 88 triangles, five texture paths inside (diffuse, normal, specular, mask, gloss), 25 attachment points. `variants.low_poly_filename` names it relative to `variantmeshes/_variantmodels`, with backslashes and no extension.
- *Checked, bone tables:* a vertex names bones by their position in the game skeleton; humanoid01 (72 bones) and humanoid01s (75) differ from bone 58 on.
- **Add-on 0.5.4, Export Pharaoh Unit:** textures, `<name>.rigid_model_v2` (4 LODs as above) and `<name>_standin.rigid_model_v2` (about 300 / 150 triangles) in one click. Compared with AssetEditor's import of the same reduced Y Bot: positions within one 16-bit-float step, same UVs, normals, triangle facing and tangent directions, weights within 1/255.
- **unit_art.py:** a `*_standin.rigid_model_v2` in the art folder is packed under the unit's key with its texture paths pointed at the pack's textures (gloss slot: the specular texture, whose alpha is the gloss), and becomes the variant's `low_poly_filename`. Check folder shows the triangles per LOD and the stand-in.
- Not yet seen in game: the add-on's own model and the stand-in.

## In-game look at the fitted robots, and two follow-ups (7 Dec 2026, night, same AI)

- *Seen in game (screenshots from the user):* the fitted, reduced Sun Guard formed up, walked and fought; khopesh and shield in the hands; **blood shows on the robots' skin** (red wounds on chest and hip). CA's black face-paint marks landed in odd places (head, hip), as expected for a non-human body.
- **Face paint off by default.** *Checked:* `decal_diffuse` names a `.texture_array`: plain text, one texture per line (backslashes, no extension, CRLF), e.g. `phar_egy_gen_generic_facepaint` lists `_01`..`_05`; the face paint itself is 99.5% alpha 0 (it blends by alpha). Section 7 has a tickbox "keep CA's face paint and tattoos on the skin", off by default: the unit then gets its own one-line list pointing at a 4x4 fully transparent DXT5, so the skin keeps blood and mud without the marks. Built into sun_guard_test; not yet seen in game.
- **Hand grip, measured and left as it is.** In CA's grip pose the khopesh handle sits as close to the robot's palm as to a CA hand (nearest skin 0.6 cm from the handle's centre line in both); the robot's thick fingers curl the same angles into a ring about 1 cm wider, so its fist looks loose. Closing it would bend the rest-pose fingers for every animation; not done. CA's grip finger pose is fixed through stand, walk and attack clips (sword and shield).


**Unit cards (built 7 Dec 2026 by the same separate AI; `unit_card.py`, `unit_card_render.py`, `card_render_blender.py`, `tw_anim.py`):** section 8 of a new unit offers four cards. (1) *Rendered from the unit*, the default for a unit with its own model: the editor gathers the unit's variant mesh definition (each slot's first model, LOD 0, each part's diffuse), the skeleton's bind pose and the unit's stand clip (`man_animation` → `animation_tables.animpack` → `<table>.frg`, slot 1; slot 0 is the skeleton), and runs Blender (newest 4.2+ under Program Files, or the path in `out/blender_path.txt`) in the background. Skinned parts are posed by linear blend skinning, static props (32-byte vertices: pos, uv, uv2, normal, bitangent, tangent, colour) go on their slot's `be_prop` bone. Framing copies CA's card: mid-shin (0.17 of the figure's height, from the head bone / 0.86) to 1.35 of it, camera 12° to the shield side, 85 mm. Cached in `out/cards/<hash of all inputs>/`; rendered on Build pack or "Render card now" only, never on the automatic checks. About 6 s with Eevee on the user's PC. (2) *The copied unit's card* (the default otherwise). (3) *Any game card*: a searchable picker of the 4,777 cards with an `icons_big` file; only `unit_variants.unit_card` changes. (4) *Your own picture*: cropped in the page (canvas, no image library on the Python side) to 136×280, 244×520 and 544×1112, kept in `out/cards/<hash>/`. Cards of the mod's own go in as `ui/units/{icons,icons_medium,icons_big}/<unit key>.png` (`<key>_card` if the game has that name). No faction-colour mask or painted "alt" set yet (2,802 and 3,437 of CA's cards lack them too). First rendered card built into `sun_guard_test.pack`. Seen in game the same night: it shows in the army's card strip, and with the painted card style on, the game falls back to the normal card (so the alt set is optional for a mod's card too).

**Look from the game's parts (roadmap item 7, built 7 Dec 2026 by the same separate AI; `unit_look.py`):** section 8 of a new unit. Survey of all 410 Pharaoh soldier units' definitions (4,520 copied read-only with `C:\TWTest\get_variant_definitions.py`): slots Body, Helm, Armor, Boots, Bracelet, Amulet, Beard(s), quiver, shield (be_prop_2), weapon_1–5 (be_prop_0–5); most hold 3–5 alternatives the game picks between per soldier; models come from both `man/` and `humanoid01s/` folders in one unit; 59 animation sets. Each slot can take another unit's alternatives (all, or ticked ones) or be emptied; weapons and shield only from units with the same `man_animation`. The build writes the unit's own `.variantmeshdefinition` (copied unit's, slots swapped, CA's VARIANT_MESH elements copied whole: decals, cloth, META_DATA) and variants row; with the unit's own model it mixes into that definition, the model's slots locked. Far away: `low_poly_filename` auto-picked from CA's 12 shared stand-ins of the human foot units (weighted by the slots the parts come from: shield and main weapon 3, armour and secondary weapon 2, helm, body and legs 1), or none (each part's own LOD 3 at 500 m), or one by name. Preview renders the mixed unit; "Another soldier" renders the next alternative of every slot. Renderer additions the same night: colour masks tinted with neutral red, cream and blue; specular colour maps read as metal (metallic from brightness 0.14–0.42 linear); gloss maps as roughness; older (Troy) models' embedded texture paths (slot 0 diffuse, 3 mask, 11 specular, 12 gloss). Test unit "Sherden Khopesh Guards" (Royal Khopesh Guards with Sherden Axemen helm, armour and legs, a Renowned Palastu Swordsmen shield) built into `sun_guard_test.pack`; not yet seen in game. Not covered: generals (humanoid01s2), mounts and chariots, changing a game unit's look.

**Armour on CA's bodies (built 7 Dec 2026 by the same separate AI; add-on 0.5.5 `core/ca_import.py`, editor "Copy parts for Blender"):** section 8's button writes the previewed soldier's models and textures (diffuse, normal, specular, gloss, mask), read-only, into `out\ca_parts\<unit key>\` (or a folder typed next to it) with a `parts.json` (slot, attach point, textures per part). The add-on's **Import CA Model** loads them onto the Target Rig: game (x, y, z) → armature (-x, -z, y), winding (a, c, b), v flipped, bone indices by the header's skeleton (humanoid01 or humanoid01s); props on be_prop bones left out; objects flagged `tw_ca_reference` (never exported) with `tw_ca_slot`. Round trip checked on CA's Egyptian body: positions exact to half-float, every vertex's bones and weight shares, all 6,800 triangles' facing. **Weights from CA Body** gives each armour vertex the weights of the skin straight under it (ray along -normal up to 12 cm, accepted when the hit faces the same way; else the nearest point), barycentric, top 4, normalised, and binds it to the rig. **Export Pharaoh Unit** "Armour only": reference parts skipped, no stand-in, armour budget 8,200. Editor: armour mode keeps the copied unit's stand-in (unit_art) and section 8 can still choose it; only the Armor slot is locked. Check script check 11 (no extra files: your unit's mesh exported, imported back, a 4 mm shell weighted from it, exported as armour): on the PC with `pharaoh_unit.glb` import within 0.10 mm, median weight difference 0.003, 1.3% of shell vertices off where the unit's layers overlap; 32 PASS in total. A Sherden Khopesh Guards soldier (body, Sherden bronze helmet, leather armour, boots, bracelet) imported onto the Pharaoh rig on the PC. Not yet: an armour unit built and seen in game.

**First armour piece (7 Dec 2026, same separate AI):** "scale corselet" in `C:\TWTest\armour1` (textures folder for section 7, `scale_corselet.blend` with the CA reference parts packed in). Bronze scale corselet with studded leather shoulder straps and edging, a leather belt with bronze plates, a pleated linen kilt with a faction-coloured hem (mask red, a green stripe), a front apron in the three faction colours with bronze bars. Shapes built on CA's Egyptian body by ray casting onto its torso (rings and strips, 1.2–2.6 cm off the skin); textures painted in UV space (1024²; colour, metallic, roughness, normal from a height field, mask); weights: corselet, straps and belt from CA's body, kilt and apron from CA's khopesh guards' kilt, so they ride the skirt bones (skirt_front_*, skirt_back_0) that CA's attack clips move. 6,208 / 3,414 / 1,676 / 744 triangles. Posed through hu1_sws_attack_01 before shipping: no tearing, the kilt swings like CA's. Unit "Bronze Scale Guards" (Royal Khopesh Guards, armour only, CA stand-in) in `sun_guard_test.pack`; not yet seen in game. Card renderer: metal is now read as specular bright against a dark diffuse (6 × (spec − 0.6 × diffuse)), drawn half metallic for lack of anything bright to reflect.

**Skirt or kilt (add-on 0.5.6, 7 Dec 2026, same separate AI):** the first armour piece's kilt folded into a wedge in game: it had copied CA's side-flap bones (`skirt_front_left/right_0/1`), which swing CA's wrapped kilt flaps outward. Weights from CA Body now has a "Skirt or kilt" tick: weights from every CA part, side-flap weight moved to the parent bone, weights smoothed; it warns either way when something looks wrong. Check 12 of the check script. The apron is now painted on the kilt (a separate layer 8-14 mm above the kilt sank into it at attack frames 12 and 22).

## Option 3: whole characters of your own (design draft, 7 Dec 2026, same separate AI; not built yet)

**Goal:** a soldier that is all yours (body, head, clothes, armour) and still looks and behaves like a Pharaoh unit: soldiers that differ from each other, faction colours, CA's skin with blood and face paint, a proper far-away look, a card, and every CA animation.

**What already works** (*checked*, in game): a whole model from Blender plays CA's animations (Fit to TW Proportions), keeps to the triangle budget, gets a far-away stand-in and a rendered card. What makes the Sun Guard a "mocap robot" is the art, and three gaps in the tools:
1. **One model for every soldier.** CA's definitions have a SLOT per part (Body, Helm, Armor, Legs, Bracelet...) with 0-6 alternatives the game picks per soldier (*checked* in the 410-unit survey); body and head are one model, hair is its own model in the Helm slot (*seen* in the khopesh guards' parts). Ours is one model in one slot, so the unit is clones.
2. **No faction colour painting.** The mask is either blank or made in code.
3. **The far-away stand-in is the model cut down to about 300 triangles,** which loses the look of anything unusual.

**The plan, in four steps (each usable on its own):**

**3A. Parts and variants (M).** *Blender:* a "TW Slot" field on each mesh object (Body, Helm, Armor, Legs, Bracelet, Amulet, Beard, plus the weapon and shield slots) and a variant name; objects with the same slot and variant export together as one model. Export Pharaoh Unit with "The model is: Parts" writes one `.rigid_model_v2` per slot+variant and a `parts.json` in the same layout "Copy parts for Blender" writes, so the two round-trip. *Editor, section 7:* a third mode "parts": each slot gets its own VARIANT_MESH alternatives from the folder, and slots the folder leaves out are filled from the copied unit (or from section 8, so a body of yours can wear CA's helmets and a CA body can wear several of your armours). Weights from CA Body and Skirt or kilt work per part. *Check:* round trip of a 3-slot, 2-variant character; in game, soldiers that differ.

**3B. Start from CA's soldier (S).** "Import CA Model" gets a second use: **as a starting mesh** (not reference): the imported parts keep their weights and slots but are editable and get exported as yours, with their textures copied so you can repaint them. This is the quickest way to the CA look: reshape CA's body and head, give it new hair and clothes, keep CA's proportions and skin weights exactly. A body marked "skin" keeps CA's skin material (blood, face paint, *checked* on the robots).

**3C. The look pass (M).** *Blender, a "Pharaoh look" box:*
- **Faction colours:** paint the mask as three paint layers (primary, secondary, tertiary) on the object's texture; the viewport shows them in a chosen faction's colours (the three of the card renders), and export writes the `_mask` texture.
- **Normal maps:** bake from a high-detail copy (sculpt or the original Mixamo/bought mesh) onto the game mesh, or use the material's normal map; no more flat Mixamo surfaces.
- **"Looks like CA" report:** compares each texture with CA's soldiers: diffuse brightness, how much is metal (CA's convention, dark diffuse with the colour in the specular), gloss range, texture size per part (body 2048×1024, the rest 1024), triangles per part. Numbers, not opinions: it flags what is outside CA's range.

**3D. Stand-in from the parts (M).** The far-away model built from simple shapes per part (a box per limb, a skirt cone, a helmet cap...) with a small texture baked from the real model, so a feathered crown or a big shield still shows at 500 m. Replaces the cut-down model for "whole" and "parts".

**Then a first real character to check in game,** as with the scale corselet.

**Not in this plan:** bodies that need other animations (giants, children, creatures, riders): that is Step B (own animations). Option 3 stays on CA's humanoid skeleton.

**Open questions for the user:** which character first (a soldier from a culture the game lacks, a new elite, an existing unit redone)? And the source: CA's soldier reshaped (3B), a Mixamo character, or models of your own (sculpted or bought)?

**Built (7-8 Dec 2026, night, same separate AI): steps 3A and 3B, and the first character.**
- *Add-on 0.5.7:* each mesh has a TW Slot (Body, Helm, Armor, Boots, Bracelet, Amulet, Beard) and a Version; Export Pharaoh Unit "Parts" writes `<name>_<slot>_<version>.rigid_model_v2` per slot and version, a stand-in from the first versions, and `<name>_parts.json` with a `models` list (Import CA Model reads it back). "Start from CA Model" imports CA's parts as yours (slot, weights, CA's textures as Pharaoh texture nodes "TW Diffuse/Specular/Normal/Mask"; an unchanged .dds is copied byte for byte, CA's body is marked skin). A "TW Mask" node is now a per-material faction mask. Check 13 (passes on the user's PC, 13 of 13 with the others).
- *Editor:* section 7 mode "parts, with versions" (`unit_art.scan_parts / describe_parts / build_parts / make_parts_definition`): each slot gets one VARIANT_MESH per version (CA's META_DATA of that slot kept, the body's decals when the body is skin); other body slots are emptied unless "keep the copied unit's parts"; section 8 may fill only the slots the parts leave (`unit_look.locked_slots`). Model part names are cut to 31 characters in RMV2, so a longer object name is matched by its start.
- *Leopard Guard* (`C:\TWTest\leopard_guard`, in `sun_guard_test`): CA's body (face paint kept), Helm 1 striped headcloth (faction stripes) / Helm 2 CA's wig with a bronze diadem, Armor 1 leopard pelt over the left shoulder with bead collar, belt, kilt and tail / Armor 2 collar over the scale corselet, CA's legs and bracelet. *Seen in the editor's card renders:* soldier 1 and soldier 2 differ as intended. Not yet seen in game.
- Not built yet: 3C (faction-colour painting in Blender, normal baking, "looks like CA" report), 3D (stand-in from the parts).

**Built (8 Dec 2026, same separate AI): step 3C, the look pass (add-on 0.5.8, `core/look.py`).**
- *Measured* (8 of CA's Pharaoh soldier textures, over the pixels each model's UVs use; BC3/BC1 sRGB decoded): diffuse is dark, median linear luminance 0.009 (wig) to 0.075 (skin), whitest linen 0.28 at the 90th percentile; non-metal specular 0.039-0.053 (the 4% grey); metal specular 0.11-0.22 with diffuse at 23-32% of it; gloss (specular alpha) at most 0.63; normal tilt median 0.09-0.33; faction mask on 2-17% of an armour, none on bodies, hair, legs; 625-2,920 texture pixels per metre (body 914, armour 680-840).
- *Add-on:* Set Up Faction Paint (TW Mask per material, Texture Paint, brush buttons), Faction Preview (node group the export reads through; check 14 confirms byte-identical textures), Bake Normals (Cycles, selected to active, packed, wired in), "Looks Like CA?" report (Text Editor + issues list; CA's unchanged textures skipped). Export change: metal keeps 30% of its colour in the diffuse, as CA's does (was black).
- *Leopard Guard:* the first report flagged whites 2.3x brighter than CA's linen and gold metal 1.6x brighter; colours now pass through a soft tone curve (non-metal at most 0.30, metal 0.20 linear) and the report shows nothing outside CA's range. Rebuilt into `sun_guard_test.pack`. The user's PC: 14 of 14 checks pass.
- Next in this plan: 3D, the stand-in built from the parts.

**Built (8 Dec 2026, same separate AI): step 3D, the far-away stand-in from the parts (add-on 0.5.9, `core/standin.py`).**
- *Checked, CA's stand-in* (`troy_imposter_tunic_small_shield`): one part, levels 4 and 5 (500 / 10,000 m), 178 / 88 triangles, each vertex on exactly one bone, **weapon and shield included** (be_prop_1 and be_prop_2, in the props' own coordinates; the be_prop bones are at the origin in humanoid01's bind pose). So the earlier cut-down stand-ins carried no weapon or shield past 500 m.
- *Add-on:* Import CA Model now brings weapons and shields in as reference (static props, custom property `tw_ca_attach`); Export Pharaoh Unit (whole or parts) builds a convex hull per body segment on one bone plus the reference props cut down, bakes a 256 x 256 colour / metal / faction-mask texture from the real meshes in the bind pose (Cycles, emission bake), and writes `<name>_standin.rigid_model_v2` with `<name>_standin_*.dds`; the cut-down copy stays as an option and a fallback. Check 15.
- *Editor:* `unit_art.standin_sets()`: the stand-in's own texture set is packed with the unit's (whole and parts modes).
- *Leopard Guard:* stand-in 262 / 130 triangles with the khopesh and shield. Pelt opened under the left arm the same night (the arm passed through it; 370 points up to 7 cm deep in the stand pose, none after). Neither yet seen in game.

## Step B revisited: the unit's own animations (design draft, 8 Dec 2026, same separate AI; not built yet)

**Checked today** (Pharaoh's `animation_tables.animpack`, copied read-only to `out/extracted`, and the Royal Khopesh Guards' clips):
- The animpack holds one `animation_tables.bin` (version 2, 178 entries: name, skeleton, mount, a list of fragment names, a short) and **one `.frg` per entry**, named after it (177 files). `hu1_basic_sword_and_shield` (skeleton `humanoid01s`) has **881 rows in 807 slots**: rows that share a slot are alternatives the game picks from (stand has 28 clips, walk 19, run 18, attacks 29, deaths 93, celebrations 17). Each row: slot, `.anim`, `.anm.meta`, `.snd.meta`, skeleton, blend 0.3, weight 3.0, two flags (one is the weapon-bone mask: 7, 15, 6, 0). Both formats parse to the last byte with AssetEditor's layout.
- The clips are `.anim` **version 7, 20 frames per second, skeleton `humanoid01`** (72 bones, **including the skirt bones**, which CA keys by hand; the clip does not leave the kilt to cloth). Version 7 is plain: per-bone translation (3 floats) and rotation (4 shorts), static or per frame. The existing reader (`tw_anim.py`) reads CA's clips to the last byte, so a writer is straightforward.
- `.anm.meta` is a list of tagged records (IMPACT_POS, LHAND_POSE, DOCK_EQPT_RHAND / LHAND...), each with a version, start and end time and values; AssetEditor has a parser and definitions for all of them.

**The plan, in four steps (each usable on its own):**

**B0. A table of our own, with CA's clips (S).** Editor, new section "Animations": the unit gets its own table entry (copied from the copied unit's, same skeleton) and its own `.frg` (copied, rows changed), in a mod animpack `animations/animation_tables/<mod>_tables.animpack` holding `<mod>_tables.bin` and the `.frg`; plus a `battle_animations_table` row and the unit's `land_units.man_animation`. Never over CA's files. The page lists the slots by what CA's files are called (stand, idles, walk, run, charge, attacks, deaths, celebrations), and each can keep CA's clips, take clips from another CA unit with the same skeleton, or (B1) take yours. **This answers the open question first: does Pharaoh read a mod's own animation table?** One in-game test with an obvious swap (for example the stand pose taken from a spearman) settles it before anything else is built. It is also useful on its own: a unit's look plus another unit's way of moving.

**B1. Clips of your own, walking and standing (M).** Add-on: **Export Pharaoh Animations** writes each retargeted action as a version 7 `.anim` on `humanoid01` at 20 fps, with no AssetEditor step, plus `<name>_clips.json` (each clip's role, length, travel speed). The skirt bones follow the thighs (a share of each thigh's swing, as CA's clips do), so a kilt does not tear on your clips. Weapon bones follow the hands as the add-on already does (be_prop_1 0.10 m from hand_right, be_prop_2 0.053 m from hand_left). *Check:* CA's own clips read, posed in Blender and written back give the same poses (round trip), and a written clip reads back to the last byte. Editor: section "Animations" takes the clips folder; a slot can be replaced by your clips or get them as extra alternatives. CA's `.anm.meta` of the replaced row stays (weapon docking, hand poses); for stand, walk and run that is safe.

**B2. Attacks (M).** In Blender, timeline markers on an attack action: "impact" (when the blow lands), optionally "dock_right" / "dock_left". The editor writes the attack's `.anm.meta` from CA's for that slot with its times moved to your markers (IMPACT_POS at the impact, the rest scaled to the clip's length). Deaths and celebrations work like B1 (no impact).

**B3. In-game test with the Leopard Guard (S):** Mixamo's sword-and-shield idle, walk, run and an attack in their slots.

**Not in this plan:** new skeletons (giants, creatures); slots CA's tables do not have; matched combat (the paired kills of `hu1_basic_qmc_*`), which stays CA's.

**Open questions:** (1) does the game load a mod's animpack beside CA's (B0 answers); (2) does the game stretch a walk clip to the unit's speed or play it as made (CA's walk travels 1.51 m/s against the unit's 1.6: B1's in-game test shows foot sliding or not); (3) do mod `.anim` files need to sit under `animations/battle/humanoid01/` (they will, in a folder of the mod's own).

**B0 built and seen in game (8 Dec 2026, same separate AI; `unit_anim.py`, editor section "10. Animations").** The Leopard Guard's standing action (slot 1) took the four standing clips of `hu1_basic_2handed_spear`; in a custom battle the soldiers stood in the spearmen's braced stance, shields forward (screenshot from the user). **So Pharaoh reads a mod's own animpack** (`animations/animation_tables/<mod>_tables.animpack` with `<mod>_tables.bin` and `<key>.frg`) beside CA's, and a unit can point its `man_animation` at a table only the mod has. Open question 1 is answered. CA's `.bin` and `.frg` read and write back byte for byte. Still to fix: the editor's card render used CA's stand pose for that unit (its plan reads the copied unit's table).


**B1 built (8 Dec 2026, same separate AI; Unit Bridge add-on 0.6.0, `unit_anim.py`, editor section 10). Not yet seen in game.**

*Add-on.*
- **Export Pharaoh Animation** writes the retargeted action as a version 7 `.anim` (humanoid01, 20 FPS, every bone keyed). **Batch Retarget** can do the same for a whole folder. Both keep a `clips.json` with each clip's length, its speed and direction of travel, and a guessed role.
- Checks:
  - A clip written and read back puts every bone where Blender had it (kit check 16).
  - CA's stand and attack survive a read and rewrite within 0.003 degrees.
- The Mixamo sword-and-shield pack holds its shield along the back of the forearm, fist upright. CA's measured grip has the knuckles through the shield, so the shield turned flat like a tray. The new default weapon set for Pharaoh, "Mixamo hold", lays the shield along the forearm instead:
  - face outward;
  - 8 cm out from the bones, 12 cm down;
  - no hand or forearm vertex comes through it over the idle, walk and slash.

*Editor.*
- Section 10 takes a "Your clips" folder. Any action can take one of your clips instead of CA's, or as an extra choice.
- Your clip keeps the replaced CA row's meta, sound and blend settings. The `.anm.meta` holds the hand poses and weapon docking, for example LHAND_POSE, RHAND_POSE and DOCK_EQPT_RHAND in the stand.
- The `.anim` goes into the mod's pack as `animations/battle/<skeleton>/<unit key>/<file>`.
- The card render now uses the unit's own table when it has one (the fix noted under B0).

*Test unit.* The Leopard Guard (sun_guard_test) has the 11 retargeted Mixamo clips in `C:\TWTest\leopard_guard\anims`. Five slots take them:

| Slot | Action | Clip | Length or speed | CA's |
|---|---|---|---|---|
| 1 | stand | sword_and_shield_idle | 3.55 s | |
| 42, 43 | walk | sword_and_shield_walk | 1.36 m/s | 1.51 m/s |
| 53, 54 | run | sword_and_shield_run | 3.76 m/s | 3.57 m/s |

*What the in-game test shows:* foot sliding (open question 2), the shield hold, and whether CA's hand-pose metas suit the new clips.

**B1 seen in game (8 Dec 2026):** the user's verdict was "Looks good!" (stand, walk and run with the Mixamo hold).

**B2 built (8 Dec 2026, same separate AI; add-on 0.6.1, `anim_meta.py`, `unit_anim.py`). Not yet seen in game.**

*Timing files.*
- `.anm.meta`, `.meta` and `.snd.meta` are read and written per AssetEditor 0.79's definitions. Every entry starts with its tag name and tag version. From tag version 2 on, the entry has start and end seconds and a filter string; from version 10 on it also has an id.
- All 10 of CA's sample files write back byte for byte. Known layouts (IMPACT_POS, hand poses, docking, TRANSFORM, SOUND_TRIGGER) are checked against their size.
- In CA's hu1_sws_attack_01, IMPACT_POS sits at 0.828 s (.anm.meta) or 0.874 s (.meta). Its position (−0.06, 0.70, 1.95 m) is where the blow lands, in the clip's space.
- CA's attacks step in and back, so the root ends where it started.

*Add-on.*
- **Mark Impact Here** places an IMPACT marker on the action.
- Without a mark, an attack gets the middle of the step where the weapon moves fastest against the root. That guess gives 0.825 s on CA's clip, against CA's 0.828.
- **Attacks Return** takes an attack's travel off evenly over its length.
- `clips.json` records the impact and the root at that moment. Kit check 17 tests the mark and the return.

*Editor.*
- An own clip copies the replaced CA row's timing files and retimes them. Times before CA's impact stretch to fit before yours, and times after it to fit after; clips without an impact stretch evenly.
- IMPACT_POS keeps its place relative to the root at the blow.
- The files go into the pack as `<clip>_slot<n>.<ext>` beside the clip. This now applies to stand, walk and run too (an even stretch).

*Test.* The Leopard Guard's attack slots (505–508, 512) take the Mixamo slash. Its blow is guessed at 0.575 s of 1.5 s, at head height. Death slots 239 and 240 (`hu1_sws_death_front_01/02`) take the Mixamo death, which falls backwards; whether "front" means hit from the front is a guess the test answers.

*Left out:* Mixamo's "attack" is a jumping attack that travels 3.3 m. It probably belongs in the jumping-attack slots (530–533), whose travel was not checked.