# Horse archers and javelin riders: riders that shoot (round 8, "horsearcher")

*Written by a separate AI (Claude, builder "horsearcher"), 8 Dec 2026, before the code. Builds on
[cavalry.md](cavalry.md) (riders seated on CA's clips), [missile.md](missile.md) / [missile2.md](missile2.md) /
[missile3.md](missile3.md) (fire timing on the release, bow string prop clip) and the chariot crew's four fire
directions (d10, round 5). Untested in game.*

## 1. The problem
A layperson copies CA's Assyrian or Cimmerian horse archers and wants their own rider to shoot. Today the shopping
list says "the rider tables take no shooting clips yet"; Use my clips leaves every fire clip out of a rider table, and a
fire clip put in by hand would go in unseated (standing up through the horse) and facing one way for all four
shooting directions.

## 2. What was measured (CA's tables, timing files and the clips in ca_samples)
- **Tables.** 12 mounted tables. The rider's shooting slots are **2311 forward, 2314 left, 2317 right, 2320 back** in
  every bow and javelin rider table (hu1_centa_hr1_warhorse_sword_and_bow(_elders, _hippotoxotai_toxoannases),
  hu1_hippo_/hu1_amazon_ ..._sword_and_bow, ..._sword_and_javelin, axe_and_shield, and the camel's
  hu1_warcamel_spear_and_bow), plus 2304/2305 shoot-ready, 2306/2307 out of / into it, 1999/2000 (bow) combat idle <->
  shoot stand. The horse's table hr1_warhorse has **no** fire slots (only 2304 = its stand): the rider shoots over
  whatever the horse is doing, so a fire clip is not paired with a horse clip.
- **Units** (Assembly Kit land_units, mounted, no engine, class cav_mis): Pharaoh's own are Assyrian horse archers
  (phar_map_fac_ash_assur_horse_archers) and Cimmerian horse archers, both on hu1_centa_hr1_warhorse_sword_and_bow_elders,
  and the Ahlamu heavy camelry (hu1_warcamel_spear_and_bow). **No Pharaoh unit throws javelins from a horse**; the
  javelin rider table is used by Troy's units still in the data (troy_dlc1_ama_pen_mounted_skirmishers,
  troy_dlc1_ama_gen_mounted_huntress, the centaurs).
- **Timing files (all present).** FIRE_POS of the bow riders: forward 2.35 s, left 1.45 s, right 1.69 s, back 2.29 s;
  2.06-2.43 m up (a seated man's shoulders; a foot archer's are ~1.5 m), bearing from the clip origin 4 / -62 / 62 /
  -134 degrees. Javelin riders: 0.92-1.03 s of 2.40 s, 2.75-2.99 m up, 24 / -35 / 54 / 168 degrees. The arrow is shown
  (WEAPON_ON) from about 0.5 s to the release and docked in the right hand over the same window; the bow string is an
  ANIMATED_PROP on bone 4 (the bow). So a rider fire clip is a **whole shot** (nock, draw, release, recover) from the
  shoot-ready pose, released at 56-63% (bows) or 38-43% (javelins), unlike a foot archer's loop at full draw.
- **Clips.** None of CA's horse rider fire clips are in ca_samples (the game has them: 4 bow, 4 javelin, under
  rider/horse01/bow/missile and spear_and_javelins/missile_actions). Present: the camel's four bow-string prop clips
  (fwd 3.70 s, left 2.40, right 3.00, back 3.80: so the body clips are that long, matching the timing files' last keys)
  and two of the camel rider's shooting-stance transitions, which **sit** (hips 2.13-2.16 m) with the **animroot
  fixed at the origin** (no travel), unlike the rider's walk/gallop clips that carry the horse's path. Since no horse
  clip is paired with a fire clip and FIRE_POS lies within 1.4 m of the origin, the fire clips are taken to be seated
  and in place; the editor checks CA's actual clip at build time (on the PC the game's files are there).

## 3. What is built
**Editor (new module phar_scan/unit_horsearcher.py, a few marked lines in unit_anim, unit_rider, editor.html).**
- Section 10 of a rider table: 2311-2320 are Shooting actions with plain labels ("rider fire forward (the horse keeps
  moving)", ... "rider fire back (over the shoulder)"); shoot ready and the moves into and out of it are Shooting too.
  The hint no longer says a horse archer "does not shoot".
- **Use my clips** on a rider table: your fire clips (and moving fire clips: a horse archer always shoots on the move)
  go into forward, left and right; a clip named back / behind / parthian goes into back. Without one, back keeps CA's
  with a plain line (a forward shot would have to turn too far at the waist). A bow clip is not put in a javelin
  rider's actions or the reverse (a plain line says so).
- **Seating a fire clip** (build time, in place of the cavalry seat for these four slots):
  1. CA's clip and its timing file are read; where CA's shot goes is measured as the launch hand (bow hand / throwing
     hand) at CA's FIRE_POS moment, seen from CA's hips.
  2. Your clip's launch hand at your release, seen from your hips, the same way; the difference is the **twist**.
     Your clip is turned by it (unit_anim.turned) and then seated (unit_rider.seat): CA's hips, legs, kilt and animroot,
     your upper body twisted at the waist to shoot where CA's does. Weapon bones stay in their hands.
  3. **Length**: if CA's fire clip stays in place (as measured on the camel), your clip keeps its own length and CA's
     seat is resampled to it (no slow motion); if CA's travels, CA's length and path are used, as the cavalry seat does.
  4. The timing is D6's: CA's FIRE_POS goes to your release, WEAPON_ON and the arrow's dock windows move with it (the
     arrow is left to CA's timing, not docked by D1), FIRE_POS is placed at your launch hand, and the bow string prop
     clip is warped to your release (missile2).
  5. **Plain refusals** (that slot keeps CA's clip, with a note; the build goes on): CA's clip or timing file isn't in
     the game's files; CA's clip doesn't sit; the twist would exceed 100 degrees (most a rider turns in CA's
     side shots); your clip has no hands.
- Notes: "your bow_shot in the rider fire left action: seated on CA's clip, turned 88 degrees at the waist to shoot
  where CA's does; the arrow leaves at 1.12 s".

**Add-on (new core/horse_archer.py, marked lines in anim_export.export_action, presets, one_button).**
- **Who moves: Rider + a fire clip**: the release (a RELEASE marker, or the guess) and Face the Shot Forward are worked
  out on the clip **before** it is seated, so the release is yours (not a guess from the seated pose) and the turn
  never turns the seat; the hand point, loop and shot checks are measured after seating.
- **Presets**: two new weapon types, **Horse archer** (Bow; copy Assyrian horse archers, alternatives Cimmerian horse
  archers and Ahlamu heavy camelry) and **Javelin rider** (Javelin + Shield; copy Troy's mounted skirmishers left in
  Pharaoh's data, said plainly). Choosing one sets Who moves to Rider. Their rider shopping lists add a needed whole
  shot from the saddle ("e.g. a 'Standing Draw Arrow' style clip: nock, draw and loose, ending where it began") and a
  nice-to-have back shot; Bow / Javelins + Rider get the same lines, and the "take no shooting clips" note is gone.

## 4. What a layperson sees
Start Here offers Horse archer and Javelin rider; the list asks for a shot from the saddle. In the editor, copy the
Assyrian horse archers, Use my clips fills "rider fire forward / left / right" (and back with a back clip), and the
build notes say how far each shot was turned at the waist and when the arrow leaves.

## 5. How it is checked
- phar_scan/test_horsearcher.py (pure Python, fakes over ca_samples; CA's missing horse fire clips are faked from CA's
  seated walk, held in place, with CA's foot bow / javelin shot as the upper body, timed to CA's real FIRE_POS):
  labels and Shooting category on all bow / javelin rider tables; Use my clips (fwd/left/right, back only with a back
  clip, a bow clip not in a javelin table); the seated fire clip: animroot, hips and feet CA's, length yours, weapon in
  the hand, launch hand within 10 degrees of CA's bearing in each direction, FIRE_POS on your release and within 25 cm
  of where it would leave from your hand, WEAPON_ON ends at the release, the camel's real bow-string prop clip warped
  to the release; refusals (missing clip, too much twist) keep CA's row with a note; foot units and the cavalry seat
  unchanged.
- Kit check 43: a Mixamo clip exported as a Rider fire clip with a RELEASE marker keeps the marker's time; the guess
  equals the unseated guess; a sideways bow shot turned by Face the Shot Forward still has the seat (hips, legs) of
  core/rider.SEAT; the two weapon types resolve (weapon set, Who moves Rider, a needed fire line, CA unit named).
- In game (the user, next PC check): see the report.

## 6. Risks
The fire clips' being in place is measured on the camel and inferred for the horse (the editor checks CA's clip at
build time and falls back to CA's length and path if it travels). A rigid twist at the waist of ~90 degrees for side
shots may look stiff next to CA's (which also lean). The javelin rider copies a Troy unit whose art may be missing in
Pharaoh; if the editor can't read it, copy a Pharaoh horseman and take 2311-2320 from the javelin table instead.

## Build notes (same builder, after the code; CA's real rider clips arrived mid-build in ca_real2)
- **Measured on CA's real clips** (931 rider files read from the game, not committed): every horse and camel rider fire
  clip **sits** (horse hips 1.54-1.64 m, 0.58 m ahead of the origin; camel 2.16 m) with the **animroot fixed** in all
  frames; bow 3.70 / 2.40 / 3.00 / 3.80 s released at 63 / 60 / 56 / 60%, javelin 2.30 s at 40-45%. So the "in place"
  branch is the real one: your shot keeps its own length and CA's seat is resampled to it (no slow motion).
- **Where a shot goes.** Bows: the bow hand seen from the hips (on CA's clips within 6 degrees of FIRE_POS seen from
  the hips: 3 / -85 / 105 / -167). Throws: the way the throwing hand moves over the release (the hand itself is out to
  the side of a forward throw, 81 degrees on CA's forward javelin rider). The seat moves the hand against the hips, so
  the turn is corrected after seating (up to 4 passes, to within 1 degree).
- **Twist limit 135 degrees**, not 100: against a standing CA archer's shot the real side shots need 108 (left) and 121
  (right); the back shots (about 160-180) are refused, as designed.
- **Fix found on the real files:** 15 of CA's rider clips (e.g. the horse archer's fire left) are .anim **version 5**,
  whose length unit_anim.anim_head misread (no string list before the length); a fire clip on one was "not marked"
  and stretched evenly. anim_head now reads it (checked on all 562 clips here).
- A draw / aim clip exported as Rider gets the role fire (CA's rider has no aim loop); the shoot-ready and stance
  transitions (2304-2307, 1999/2000) are labelled Shooting but keep CA's clips (not filled by Use my clips).
