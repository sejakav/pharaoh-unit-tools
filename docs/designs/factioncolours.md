# Round 10 "factioncolours": faction colours on your own parts, marked for you

*Written by a separate AI (Claude, builder "factioncolours"), 8-9 Dec 2026. Opt-in and additive: a unit whose
materials are not marked builds exactly as before. Nothing seen in game yet.*

## The problem
CA's soldiers wear each faction's colours on their cloth bands, plumes and some shields: the same unit is red for one
faction and blue for another. A layperson's own model comes out the same colour for every faction, because nothing in
it says where the colours go. The add-on can already paint that by hand (Set Up Faction Paint, 0.5.8), but painting a
mask in Texture Paint is hard, and a mask painted over a coloured cloth comes out muddy in game (see below).

## What already existed (and stays)
- **How the game tints** (add-on 0.5.8 core/look.py, the editor's card renderer): a material's `_mask` texture says
  per pixel how much of faction colour 1/2/3 (red/green/blue) multiplies the diffuse. Preview node group, brushes,
  "Looks Like CA?" counts the share of faction colour per material.
- **Export** (core/pharaoh_textures.py): a "TW Mask" image node per material is written as `<set>_mask.dds`; without
  one the optional Faction Mask image, else black. **Editor** (phar_scan/unit_art.py): each texture set's material
  copies CA's khopesh-guard material, so the mask goes into the wsmodel material's `t_colour_mask_map` slot.
- **Faction colours in the data** (faction_creator.py): `faction_uniform_colours` (one row per faction, 98-100% of
  factions) and `unit_variants_colours` (per faction or subculture, per unit variant and soldier type, 67-72% of
  factions) hold primary/secondary/tertiary RGB.

## What I measured (CA's own files)
- **Where the tint is switched on: per material, in the wsmodel's material XML.** Slot `t_colour_mask_map`;
  `commontextures/default_black.dds` = no faction colour (the khopesh guards' shield, legs, hair, weapon). There is no
  tint flag in the variantmeshdefinition or the rigid model; shaders `weighted_standard_4`/`rigid_standard` read it.
- **Which channel is which colour:** R = primary, G = secondary, B = tertiary; alpha unused (mean 0.004). AssetEditor's
  shader (Tint.hlsli) does `c = lerp(c, c * linear(colour_k), mask_k)` for k = 1..3, in linear light, as the add-on.
- **Two real masks decoded** (1024x1024 DXT5): khopesh guards' armour: red on 1.3% (the bead collar), nothing else;
  Sherden leather armour: red 13.5% (the straps), green 1.5% (a plume), blue none. Channels never overlap (0.0% of
  pixels have two); edges soft (about 1/3 of the red-border pixels are 0.25-0.75).
- **Under the mask CA's diffuse is grey:** saturation median 0.02 (khopesh 0.02, Sherden 0.02, and the Hittite
  chariot's 2048x2048 mask, red 4.5%: 0.03; 90th percentile 0.02-0.12) at value 0.42-0.48 sRGB (about 0.17 linear); the unmasked rest has saturation 0.17-0.34. So the faction
  colour is the cloth's colour; a coloured cloth under the mask would multiply into mud (red cloth x blue faction =
  near black).
- **How often CA tints** (pack index, humanoid01s / man folders with a `*mask*.dds`): armour 268/316 and 189/320,
  helmets 96/168 and 56/241, shields 27/146 and 5/134, weapons 8/55, hair 22/65, legs 0/18, skin 0/3. Most masks
  1024x1024. Shields: mostly painted, not tinted. Chariot textures (ca_real2): "test_mask" or none.

## What I build
**Add-on, new module core/faction_colours.py + a small box "Faction colours" in the Pharaoh look panel:**
1. **Auto** (selected meshes): marks each material's TW Mask (made if missing, packed in the .blend):
   - *from CA's masks*: if CA reference parts are in the scene (Import CA Model / Start from CA Model, the copied
     unit), each texel of your part takes the mask value of the nearest point on CA's parts (within 4 cm), read from
     CA's `_mask.dds` next to its diffuse (parts.json from Copy parts for Blender); your kilt's border gets CA's band;
   - *from names*: else a material or object named like cloth (cloth, linen, fabric, tunic, kilt, skirt, sash, cape,
     cloak, robe, banner, flag) is primary, trim-like (trim, stripe, border, band, plume, feather, crest, tassel)
     secondary; metal (Metallic over 0.5) and skin (tw_skin) are left alone. Shields are not guessed (CA tints 1 in 5).
   - The report says per material what it did (share of the texture, and from where).
2. **Mark Selected Faces** Primary / Second / Third / Clear: in Edit Mode select faces (L picks a linked piece), press
   a button: those faces' UV area in the mask is filled with that channel only (as CA's: one channel per pixel), with
   2 pixels of bleed into empty texture so no seam shows. No Texture Paint needed; the old brushes stay for touch-ups.
3. **Grey under faction colour** (on by default, stored on the material as `tw_faction_grey` by Auto / Mark):
   Export makes the diffuse grey under the mask, as CA's is: saturation to 0 by the mask's amount, and the masked
   area's middle brightness moved to CA's 0.17 linear (factor clamped 0.5-4, detail kept). The preview shows the
   greying. Materials not marked by these tools (and CA's own unchanged diffuse) are written as before.
4. **Colour sets** for the preview: four buttons named by colour (Red = the card renderer's red/cream/blue, Blue,
   Green, Purple), plus the three colour fields there already; and a search list of every game faction's own army
   colours by name, read from `<Unit Editor Folder>/out/faction_colours.json` (item 7).

**Editor, new module phar_scan/unit_colours.py (one call each from existing code):**
5. **The copied unit's own colours kept**: `unit_variants_colours` rows of the unit variants the new unit renames are
   copied for its new variant name (fresh keys), so a unit copied from one with special colours keeps them per
   faction; without such rows the game uses `faction_uniform_colours` as for any unit.
6. **A check**: each of the unit's `_mask.dds` files going into the pack is decoded (numpy BC1/BC3); a unit whose masks are
   all black gets a note "no faction colours: every faction's unit looks the same (Blender: Faction colours > Auto)";
   shares over 60% of a set get a note too (CA's armour 1-17%).
7. **Faction colours for Blender**: the editor writes `out/faction_colours.json` (faction key, name, three army
   colours from `faction_uniform_colours`) when the page opens (only if it changed), for item 4.

## What a layperson sees
Select the unit's parts, press **Auto**: the bands and cloth take faction colour where CA's unit had it (or the cloth
by its name). Pick a faction preset: the viewport shows them in that faction's colours. Fix with Mark Selected Faces.
Export as usual. In game every faction's copy shows its own colours on those parts.

## How it is checked
- Kit check 51: a test part with two materials (cloth by name, metal); Auto by names marks the cloth only; Mark
  Selected Faces fills only the selected faces' UV area and only one channel; a CA-like reference with a real
  (made) mask transfers its band to a copy of the mesh; export writes a `_mask.dds` whose red share matches, and the
  diffuse under it is grey (saturation < 0.05) while the rest is unchanged byte-for-value; an unmarked material
  exports exactly as before. Decoder checked on the two real CA masks when CA_REAL_DIR holds them.
- phar_scan/test_factioncolours.py: colour rows copied with fresh keys; mask check notes; BC3 decoder against the
  add-on's encoder; faction_colours.json.
- **In game (next PC check):** build one unit marked by Auto from a copied CA unit; in custom battle take it for two
  factions with different colours (e.g. an Egyptian and a Hittite faction): the marked parts must differ, the rest not.

## Size and risks
M. Risks: the tint formula is AssetEditor's reading of the shaders (Pharaoh not seen); nearest-surface transfer only
works where the user's part sits on CA's; unit_variants_colours rows not seen here (no data.pack tables locally), so
item 5 copies whatever rows exist and changes nothing when there are none.

## Built (9 Dec 2026)
As above. Add-on: core/faction_colours.py, faction_colours_ui.py; shared code touched: pharaoh_textures.py (2 lines:
the grey hook), __init__.py (import, one draw line, CLASSES line, one line in Faction Preview to set the greying).
Editor: unit_colours.py; editor.py (import, one line in init, one line in the build loop). Real check: CA's Sherden
leather armour imported as reference and again as "your" part without its mask: Auto gave back CA's mask with
IoU 0.98 (red) and 0.996 (green) in 1.9 s.

## Addendum, 9 Dec 2026: checked on the game's own files (the coordinator's extract, ca_real3)
- **Masks.** Three more of CA's masks with their materials: Sea Peoples' bronze armour (red 7.9%, green 5.5%), the
  Sherden leather armour (red 13.4%, green 1.5%) and the maryannu-of-the-king shield (red 3.2%, shader
  rigid_standard_alpha_test). Each material's `t_colour_mask_map` names its mask. Blue is used in none of the six
  masks seen (nor alpha); one pixel never has two colours. One horse coat's mask is all black.
- **Grey under the mask** confirmed: saturation median 0.012-0.016 at 0.19-0.29 linear. Over the five masks with
  colour the medians are 0.16-0.29 linear, middle 0.19: the add-on's target moved from 0.17 to 0.19.
- **unit_variants_colours** (table version 2, no subculture column): 1,171 rows, all naming a `unit_variants.name`
  (which is the unit's own key in 2,344 of 3,099 records), and **every one has soldier_type `mount`**: they give 84
  chariot and cavalry units' mounts each faction's colours (e.g. 90 rows, 89 factions, for the Hittite royal
  chariots), while the soldiers take `faction_uniform_colours`. clone_unit renames the copied unit's record
  (name = unit key) to the new key, so before this round a copied chariot or horse unit lost its mount colours. The
  copy needed no fix: run with clone_unit on two real chariot units it adds 90 rows each (fresh keys, no clash,
  references resolve); a foot unit gets none. The build note now says it is the chariot's or horse's colours.
- **Colour sets** are now the playable leaders' army colours from `faction_uniform_colours`: Ramesses, Seti,
  Tausret, Hatti, Irsu, Bay, Peleset, Sherden (the magnifier still lists all 302 factions via the editor).
- Tests: test_factioncolours.py checks all of this with TW_CA_REAL3 (or TW_STATS_DB) set, and skips it without.
