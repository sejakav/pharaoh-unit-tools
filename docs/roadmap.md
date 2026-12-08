# Pharaoh unit tools: roadmap

As of 8 Dec 2026. The live version is a Claude doc; this copy is kept in the repository. Each roadmap item is also a
GitHub issue.

## Goal and principles

A layperson should be able to turn a Mixamo character or a Blender model, plus Mixamo clips, into a working Pharaoh
unit without knowing Total War's file formats. The tools are the Total War Unit Bridge add-on for Blender and the
phar_scan unit editor.

- **One decision per screen.** The tools guess and fix what they safely can, and only ask when two answers are both reasonable.
- **Show, don't describe.** A preview in the editor replaces "build, launch, look" wherever it can.
- **No paths, slot numbers or game jargon in the normal path.** Expert detail stays available, one click deeper.
- **Every feature is proven in game.** Each phase ends with an in-game test on a real unit (so far, the Leopard Guard).
- **Nothing of CA's is overwritten.** All output goes into the mod's own pack, and Assembly Kit files are copied, never edited in place.
- **Two tracks.** *Automation* removes expert steps from what already works. *Depth* adds things the tools can't do yet.

## Where things stand

Units with their own models, looks and animations now work in game. Every step below was seen working in a custom
battle between 7 and 8 Dec 2026.

| Area | What works | Tool | Seen in game |
| --- | --- | --- | --- |
| Attacks and deaths | Your clips in attack and death slots; CA's timing and sound files retimed to your blow moment (B2) | Add-on 0.6.1 + editor | 8 Dec |
| Stand, walk, run | Mixamo clips written as the game's own .anim; shield held the Mixamo way (B1) | Add-on 0.6.0 + editor | 8 Dec |
| Animation tables | A unit gets its own table, with actions borrowed from other CA tables (B0) | Editor section 10 | 8 Dec |
| Far-away stand-in | Built from the unit's own parts, weapon and shield included | Add-on 0.5.9 | Built, not checked closely |
| Pharaoh look | Faction paint, preview, baked normals, "Looks Like CA?" report | Add-on 0.5.8 | 7 Dec |
| Characters in parts | Slots and versions, so soldiers in a unit vary | Add-on 0.5.7 + editor | 7 Dec |
| Armour on CA bodies | Weights copied from CA's body, kilts and skirts included | Add-on 0.5.5 to 0.5.6 | 7 Dec |
| Whole models | Fit to CA proportions, triangle budget, detail levels, no AssetEditor step | Add-on 0.5.3 to 0.5.4 | 7 Dec |

The check kit covers all of it: 17 of 17 checks pass.

## Automation track

Each item removes a step that today needs an expert. Sizes: S is about one working session, M two to three, L more.

| ID | Feature | What the user no longer does | Size | Needs |
| --- | --- | --- | --- | --- |
| A1 | Animations fill themselves | Pick slot numbers. Clips go to stand, walk, run, attack and death by role; deaths go to the right direction by how the body falls; walk and run speed is matched to CA's. | M | |
| A2 | Pharaoh skeleton built into the add-on | Export a rig from AssetEditor before starting | S | |
| A3 | Shared library folder | Type paths. The add-on saves units and clip sets where the editor lists them. | S | |
| A4 | Preview in the editor | Launch the game to see a clip. A looping grey preview per action, with the blow moment marked. | M | A3 |
| A5 | Safer building | Restart with a port number, or hit confusing errors. The editor refuses to build while the game runs and explains errors plainly. | S | |
| A6 | One button per job in Blender | Run the steps in order. "Make animations from this folder" and "Make unit from this model" check, fix and export, asking only when unsure. | M | A2 |
| A7 | Checks before building | Find problems in battle. Foot sliding, hands through shields and a too-bright look are flagged in the editor. | M | A4 |
| A8 | Weapon-type presets | Choose weapon sets, base tables and grips separately. Pick "sword and shield", "spear" and so on once. | S | D1 |
| A9 | Mixamo shopping lists | Guess which clips to download. Exact clip names and settings per weapon type; wrong download settings are caught on import. | S | A8 |
| A10 | Guided new-unit flow | Know the order of editor sections. One checklist from copy to art, look, animations, card and build. | M | A3, A4 |
| A11 | One-time setup | Install by hand. Installs the add-on, finds Blender and the game, makes a start shortcut. | S | |

## Depth track

Each item is something the tools can't do yet. The biggest unknowns are missile units and anything that isn't a
foot soldier.

| ID | Feature | What it opens up | Size | Main risk |
| --- | --- | --- | --- | --- |
| D1 | Grips for more melee weapons: spear with shield, two-handed spear, axe, mace | Most of Pharaoh's other infantry types | S each | Each needs CA clips to measure from |
| D2 | Charge and jumping attacks | Charges that look like Mixamo's jump strike; uses the charge and jumping-attack slots | S | How far CA's jumping attacks travel is unchecked |
| D3 | Several blows in one attack | Combo attacks with a damage moment per hit | S | Whether the game reads more than one blow per clip |
| D4 | Kilt and skirt motion | Skirt bones swing with the legs instead of staying still | M | A simple follow rule measured worse than none; may need a cloth bake |
| D5 | Capes and loose cloth | Cape bones animated from a Blender cloth bake | M | Bake time; clips must loop cleanly |
| D6 | Bows, slings and javelins | Missile units: aiming, release moment, reload | L | New timing tags and the release position |
| D7 | Other animation sources | Clips from rigs other than Mixamo through a guided bone-map step | M | Rigs with very different proportions |
| D8 | Heroes and generals | Single characters with their own model, card and portrait | M | Campaign-side records and portrait formats |
| D9 | Campaign map | The unit's model and animations on the campaign map | L | Separate skeleton and animation sets |
| D10 | Chariots and mounts | Horses, chariot crews and rider timing | L | Other skeletons and paired rider animation |
| D11 | Detail-level quality | Hand-checked silhouettes at middle distance, better automatic reduction | M | Judging quality without a battle view |

Two things are out of reach: new actions the game doesn't already have (action slots are fixed by the game), and
paired kill animations, which stay CA's.

## Phases

Each phase ends at a gate: an in-game test it must pass.

1. **No expert steps:** A2, A3, A1, A5. Gate: a new unit's clips filled in one click, seen working in battle.
2. **See before you build:** A4, A7, A10. Gate: a bad clip is found in the preview, not in battle.
3. **More infantry:** D1, D2, D3, A8, A9. Gate: a spear unit made from Mixamo clips works in battle.
4. **One button:** A6, A11, D7, D4. Gate: someone new makes a unit start to finish from the guide alone.
5. **Beyond foot soldiers:** D6, D8, D5, D11; later D9, D10. Gate: each item tested in battle on its own unit.

## Open questions and risks

- **Walk speed.** Does the game stretch a walk or run to the unit's speed, or play it as made? A1's speed matching assumes it plays as made.
- **Death directions.** Does "death front" mean hit from the front? A1's automatic death sorting depends on the answer.
- **Several blows per clip.** Does the game deal damage at every blow in a clip, or only the first? D3 depends on it.
- **Inherited hand settings.** A clip keeps the hand poses and weapon docking of the CA clip it replaces, so a clip held differently from its slot's weapon grips wrongly until each weapon type has its own measured grip (D1).
- **Mixamo downloads stay manual.** They need the user's own Adobe account, so the tools can guide the download (A9) but not do it.
- **Game updates.** A patch could change the animation table or timing-file versions. The editor refuses files it can't read back byte for byte; that check should stay.
- **Tool versions.** The add-on is tested on Blender 5.3. Older Blender versions are not checked.
- **One test unit.** Everything so far was proven on the Leopard Guard in custom battles. Campaign play and multiplayer are untested.
