# Round 6 "polish": five small gaps left by earlier builders

*Written by a separate AI (Claude, builder "polish"), 8 Dec 2026. Each fix is small; where one changes what is built,
it is opt-in or only corrects a wrong warning or wording. Nothing seen in game yet.*

## 1. Shopping lists know missile transitions, chariot crews and riders (add-on: core/presets.py, one_button.py)
- **Problem.** The bow, javelin and sling lists don't mention the clips round 5 taught the add-on to use (fire while
  moving, aim start, aim end), and with Who moves = Chariot crew or Rider the list still asks for a foot soldier's walk,
  run and death; Make Animations' "missing" line and its "Next, in the unit editor" line only know foot and chariot.
- **Build.** Missile lists get "nice to have" e.g. lines: *aim start* and *aim end* (bow, javelin, sling) and *fire
  while moving* (bow and javelin only: CA's sling tables have no slot 1898, measured on hu1_basic_sling_and_shield and
  hu1_basic_sword_and_sling). `presets.shopping(key, body)` gives the list for Who moves:
  - Chariot crew: the character, standing (needed), an idle and a shield-up stand (named with idle / shield or block,
    as the editor's crew autofill reads them), the fire (missile types, needed) or an attack (others; only a spearman
    crewman attacks); no walk, run or death (CA's are kept).
  - Rider: the character, stand, walk, run, attack (needed), charge and charge attack (nice to have); deaths stay
    CA's (he falls with the horse); missile types say the editor's rider tables take no shooting yet.
  - Foot soldier: as before (plus the missile lines above).
  `checklist`, `missing_roles` and `plain_list` take the body (default foot, so callers and kit check 28 are unchanged).
  Make Animations, Check Downloads and the Start Here panel pass Who moves; the summary's last line names the right
  next step for a rider (copy one of CA's horsemen).
- **Checked.** Kit check 39 (pure Python, no clips needed): the three lists, the ticks of crew idle / shield-up clips,
  missing roles per body, and the summary of Make Animations with Who moves = Rider on MIXAMO_CLIPS_DIR.

## 2. Rider blow warning scaled by the stretch (editor: phar_scan/unit_checks.py)
- **Problem.** A rider clip is stretched to CA's rider clip length when seated; the "blow guessed far from CA's"
  warning compared the clip's unstretched blow time with CA's, so it misfires on a seated clip that is much longer or
  shorter than CA's. **Build.** For a seated clip (unit_rider.SEATED) the blow time is scaled by the built clip's length
  over the clip as made (the same factor unit_rider.scaled_info uses for the timing files). Chariot crew turned clips:
  turning does not change time, and crew clips are not run through these checks, so nothing to change there.
  **Checked.** A new test in phar_scan/test_rider.py.

## 3. Rider build notes in plain words (editor: unit_anim.py, unit_rider.py)
- **Problem.** "sps rider1 walk: your ... instead of its 3 clip(s)": a rider table's slot is named from CA's file name.
  **Build.** The build notes name a rider slot by unit_rider's plain label ("rider walk (with the horse's walk)"), as the
  page already does; the seat note says "the rider walk slot" with CA's file in brackets. **Checked.** test_rider.py.

## 4. Unit cards no longer render dark in Cycles (editor: card_render_blender.py, unit_card_render.py)
- **Problem.** The game-to-Blender axis change is a mirror, so 98.8% of a card's faces point inwards; Cycles then
  shades the cards dark (the portrait builder measured mean 0.03 against 0.80). **Build.** The card job winds the
  triangles back like the portrait job (`np.ascontiguousarray(tri[:, ::-1])`), and `RENDERER` goes 2 -> 3 so cached
  cards render again. **Checked.** A real render of a card job with Blender 5.3 as a module (Workbench and Eevee,
  before and after; Cycles after), comparing brightness, plus the face-orientation share.

## 5. Old generals can wear an elder model (editor: general_elder.py new, unit_campaign_figure.py, general_art.py, editor.html)
- **Problem.** CA's campaign art sets have elder looks (arts rows with a higher age whose map figure is CA's `_elder`
  variant). With "Also on the campaign map" every age wears the user's one model, so old generals look young.
- **Build.** An optional field next to that tick: **Elder model folder** (`"art": {"elder_folder": ...}`), exported
  from Blender like the unit's own art folder. When given, the elder model is built like the unit's own art
  (unit_art.build under `<key>_elder`) and a variant `<key>_general_elder` (the general's scale, as `<key>_general`)
  is added; the copied map uniforms of CA's elder looks (uniform or figure named `_elder`) wear it. Empty (the
  default): as today, the same model at every age, and the build note says so in plain words and how to change it.
  Portraits and cards are unchanged (the unit's at every age; said in the note).
- **Checked.** New tests in phar_scan/test_campaign_figure.py (with and without the folder; elder looks only; nothing
  of CA's changed); node syntax check on editor.html.

Every editor self-test (phar_scan/test_*.py) and the whole kit (installed in the kit's own Blender, profile
/tmp/blender_polish) are run at the end.

## Build notes (8 Dec 2026)
- All five parts built as above. Measured card render (one card job, Blender 5.3, figure's mean brightness old -> new):
  Workbench 0.19 -> 0.33, Eevee 0.50 -> 0.69, Cycles 0.16 -> 0.68; faces against their shading normals 99.5% -> 0.5%.
  Cycles now matches Eevee; nothing got darker. The clip previews (main_clip, grey Workbench, no custom normals) build
  their meshes the same mirrored way and were left as they are (not asked for; a one-line follow-up).
- Kit check 39 added; the whole kit passes (checks 1-28, 30, 32, 33, 36, 37, 39) after merging integrate/round1.
  Editor self-tests all pass (test_rider.py 41, test_campaign_figure.py 48, test_horse.py 32 ...).
