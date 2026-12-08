# Cavalry (D10 P2): horsemen wearing your model, and riders with your own clips

Builder "cavalry" (a separate AI, Claude), 8 Dec 2026, round 5. Follows docs/designs/d10-chariots-and-mounts.md
(sections 2, 4 P2 and 6). Written before the code. Untested in game.

## 1. The problem
A layperson copies one of CA's horsemen units (say the Assyrian horsemen) and ticks "my own model" (section 7). Today
the build refuses: "Horsemen with your own model come after chariots". Next they want the rider to swing their own
Mixamo attack. A rider's clip is not a foot clip: it carries the horse's path (the root moves with the horse, step for
step) and the hips sit in the saddle. A foot clip played there would float beside the horse, stand up through it, or
lag behind it.

## 2. What was measured
**Units (Assembly Kit, 147 land_units with a mount and no engine; 12 Pharaoh).** The rider is the unit's own
unit_variants look (no personalities, officers A_blank_record), animations hu1_centa_hr1_warhorse_* on humanoid01s,
figure phar_charioteer, num_mounts = num_men (60). The rider's variants row: scale 1, mount_scale 1, scale_variation
0.05, like foot soldiers. One real difference: **the far-away stand-in**. All 12 Pharaoh riders (and 72 horse looks)
name a HORSE imposter (horse01\troy_gen_horse_imposter\..._light / _dark) as low_poly and super_low_poly; Troy's
riders name a MAN imposter (troy_imposter_sword_small_shield). The add-on's stand-in of your model is a man (on
humanoid01s), so it goes in as Troy does it; without one the slot is left empty (the unit keeps its own model until
the picture card), as for foot units. CA's billboard (super_low_poly) is kept. **What he holds**: the rider's
look keeps its attach-point slots (lance, sword, shield) as for foot units. **Unit card**: the rider table's stand
(slot 1, hu1_hr1_sps_rider1_stand_01) is a seated pose with the hips 1.66 m up and no horse under him, so a card
rendered in it shows a man sitting in the air.

**CA's rider clips (7 horse01 rider clips in ca_samples, all humanoid01, 20 fps):**
| clip | length | animroot | hips above animroot |
|---|---|---|---|
| sps_rider1_walk_01 (+ sandstorm walk, same path) | 1.30 s | z 0.586 -> 2.292 m, 1.08-1.52 m/s, no turn, y 0 | 1.639-1.676 m |
| sandstorm trot | 0.80 s | z 0.531 -> 3.062 m, 3.16 m/s | 1.598-1.718 m |
| sandstorm canter | 0.70 s | z 0.531 -> 4.151 m, 5.17 m/s | 1.492-1.689 m |
| sandstorm gallop | 0.70 s | z 0.531 -> 7.227 m, 9.57 m/s | 1.492-1.689 m |
| lancer_rider1_charge_01 | 0.70 s | z 0.577 -> 7.282 m, 8.8-10.4 m/s | 1.499-1.651 m |
| lancer_rider1_jumping_attack_01 | 1.90 s | z 0.577 -> 11.70 m, up to 11.9 m/s | 1.608-2.650 m (the horse leaps) |
So the animroot starts 0.53-0.59 m ahead (where the saddle is over the horse's origin) and carries the horse's whole
path; the hips (bone "root") sit right over the animroot (x/z within 3 cm) and bob with the gait. The legs (thighs,
shins, feet, kilt bones) hold the stirrups; the thighs barely move in a walk (quaternion components within 0.06).
**Slots** (rider table hu1_centa_hr1_warhorse_lance_sword_shield, 466 rows, frg per table; the .bin entry keeps
mount hr1_warhorse): rider rows are those whose clip is a rider clip (stand 1/1996/1998, walk 2001, trot 2002,
canter 2007, gallop 2008, charge 2015, steps/turns 2016-2025, combat idles 2112-2116, attacks 2127-2130, moving
attack 2147, jumping attack 2152, stand idles 2180-2184, deaths 2190-2221, shield up 2323). The horse table
hr1_warhorse pairs them (42/43/53/54/128, 482-486, 505-511, 530, 230-261); alternatives pair in row order (2 in
2001 and 2 in 42). The rest of the 466 rows are the on-foot set (unused while mounted) and mount/dismount.

## 3. The design
**P2a: the rider wears your model (editor only).**
- `unit_chariot.apply`: section 7 on a horseman unit is no longer refused; crew looks still are (a horseman unit has
  no crew). unit_art.build already puts the model on the unit_variants look, which IS the rider. The horse, its
  look, table and clips stay CA's. A general on a horse: "his bodyguards" may wear it; "the general" stays refused
  (hero_creator, unchanged).
- Build notes say what happened: "the rider wears your model; the horse stays CA's (mount ...)"; the far-away
  stand-in line says it replaces CA's horse imposter.
- Unit card: for a rider (a stand clip that sits, hips over 1.2 m) the card is posed in CA's sword-and-shield stand
  instead, with a note ("the card shows the rider standing; the horse isn't drawn").
- The "Rider and horse" section says it in plain words (rider: your model / CA's look; what he holds; horse: CA's).

**P2b: the rider's own clips (new module phar_scan/unit_rider.py, a few marked lines in unit_anim/unit_checks).**
- "Seating" a clip, done by the editor at build time with CA's clip at hand (the add-on can't know which CA clip a
  clip will replace): for an own clip put into a slot of a mounted table whose CA clip sits on a horse (hips over
  1.2 m above its animroot), the written clip gets
  - CA's length and frame count, and CA's animroot on every frame (the horse's path, so rider and horse stay paired);
  - CA's hips (translation and rotation) and CA's legs and kilt bones (upperleg, lowerleg, foot, toe, skirt_*): the
    hips stay in the saddle and the feet in the stirrups;
  - your upper body (spine and everything above, arms, head, cape), stretched in time to CA's length, upright as you
    made it and rocking with CA's hips about their average (see the build notes);
  - your weapon bones (be_prop_*) re-attached to the hand that held them (clips.json weapon bones, else the nearer
    hand, else the hips), so the lance stays in the hand.
  - The timing file is CA's, retimed as today (B2): blows at your blow times scaled to CA's length. Speed matching (A1)
    is skipped: the path is CA's. Notes say when your clip was sped up or slowed down by more than 25%.
- Section 10 for a horseman unit: actions get plain rider labels ("rider: gallop (horse's gallop)"); other tables
  offered as sources are only tables on the same mount (today: none for mounted bases, as mounted tables are skipped);
  "Use my clips" fills rider actions by role: stand -> stand and stand idles, attack -> attacks 2127-2130, jump attack
  -> 2152, walk -> walk and trot, run -> canter and gallop, charge -> charge. Deaths stay CA's (the rider falls off
  the horse with it). A7 skips the foot-sliding checks for seated clips.
- **Add-on export mode "Clip is for: Foot soldier / Rider (sits on a horse)"** (Animation panel, default Foot
  soldier). Rider: the exported clip is seated with a fixed seat measured from CA's walk (animroot 0.586 m ahead,
  hips 1.66 m, CA's thigh/shin/foot pose; numbers only, in core/rider.py), no travel, upper body yours; clips.json
  marks it `"seat": "rider"` and keeps its role even though it doesn't travel. So the clip already looks right in
  Blender and in previews; the editor then swaps in the exact per-frame seat and path of the CA clip it replaces.
  Batch Retarget and Export Pharaoh Animation both honour it.

**What a layperson sees.** Copy a horsemen unit, tick section 7: it builds; "Rider and horse" says "Rider: your model
(section 7), keeps CA's lance and shield; Horse: CA's". In Blender, set "Clip is for: Rider" and export; in the
editor, Use my clips fills the rider actions; the build log says "seated on CA's gallop (0.70 s, the horse's path)".

**Checks.** phar_scan/test_rider.py with fakes (table shapes from test_chariot.py) and, when present, CA's rider
clips in ca_samples: the seated clip's length and animroot equal CA's on every frame (< 1 mm), hips within 1 cm of
CA's, legs CA's, upper-body world rotation relative to the hips yours, a held prop stays within 1 cm of the hand;
P2a builds a horseman with section 7 (no CA row changed, crew still refused, card posed standing). Kit check 33
(add-on): a Mixamo walk exported as Rider: animroot fixed at the seat, hips at 1.66 m +- 0.02, thighs equal the
seat pose, clips.json has seat rider and role walk; a Foot export of the same clip is unchanged.
**In game:** the horsemen show your model on CA's horses at walk/trot/canter/gallop/charge; the lance and shield in
the hands; at a distance (past 500 m) they still look like horsemen; a rider attack of yours plays with the horse's
attack and the rider stays seated.

## 4. Size and risks
M. Risks: (1) the game might pair rider and horse by something other than slot and row order (kept: CA's count and
order of alternatives in every rider slot, own clips replace all alternatives only when the user chooses so);
(2) whether the game drew CA's horse imposter for the rider on purpose (a combined far-away figure) is unknown: if
far-away horsemen look wrong with our man stand-in, keep CA's (a one-line change); (3) a model made for standing may
poke through the horse at the thighs (CA's seat spreads the legs): look in game; (4) only 7 of CA's rider clips
were measured here (no horse clips; horse lengths taken to equal the paired rider clips, as AssetEditor does).

## Build notes (same builder, after the code)
- **Upper body rule changed while building.** Keeping the torso's lean against CA's hips (the first idea) tilts it
  with CA's seated pelvis, which CA's own spine compensates for: the rider leaned back. Now spine_0 under CA's hips is
  CA_mean^-1 x your hips x your spine_0, so the torso keeps your clip's lean against the ground and rocks with CA's
  hips about their average (measured: the head turns at most 7 deg from yours in the walk, 16 deg in the charge,
  26 deg in the leaping attack). The add-on's fixed seat uses the same rule with no rocking.
- CA's clips leave many translations out (spine, arms, upper kilt bones); the seat reads them with humanoid01's bind
  pose (humanoid01_bind.json) so the copied kilt bones keep their length.
- Seating happens only where the replaced CA clip sits (hips 1.2 m or more above its animroot), so a rider table's
  on-foot rows and mount/dismount clips are filled as before. Own clips in rider slots get `_slot<N>` file names (one
  clip seated on two CA clips makes two files).
- The far-away stand-in follows section 7 as for foot units (yours, or none); see risk 2.
- Not built: a saddle marker in Blender's preview; the editor's clip previews (A4) show the seated rider without a horse.

## Measured on CA's own rows and files (round 7, builder "realdata", a separate AI)
- Read-out of the Assyrian horsemen (phar_map_fac_ash_assur_horsemen): rider table hu1_centa_hr1_warhorse_lance_sword_shield,
  figure phar_charioteer, horse phar_map_horse_medium_meso on hr1_warhorse; Cimmerian horse archers rider
  hu1_centa_hr1_warhorse_sword_and_bow_elders. Camel riders (camel01_warcamel, rider hu1_warcamel_spear_and_shield)
  stay refused for your own horse.
- The swapped stand-ins (risk 2) are confirmed as CA has them: the cavalry horse look's low-poly is the man imposter
  phar_imposter_white_skirt, the rider's the horse imposter.
- Cavalry horse looks have the slots [reins, horse] or [horse, reins] (the coat in "horse"; the Cimmerian "reins" slot
  holds light trappings). Your horse now goes in the "horse" slot (horse.md), and Weights from CA Body takes the coat
  only (the "horse" slot counts as the body).
- horse01 (99 bones) is now built in (Add Pharaoh Horse Rig; horse.md), so a rider's horse can be modelled without
  copying horse01.anim.
