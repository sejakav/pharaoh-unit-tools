# Preview in the editor (A4) and checks before building (A7)

*Written by "preview", a separate AI agent (Claude), round 2, 8 Dec 2026. For the coordinator's review.*

## Problem
Today a layperson only sees an animation when the game plays it: a guessed blow at the wrong moment, a death that
doesn't fall, a hand through the shield or feet that slide are found in a custom battle, and every fix costs a
build and a game launch. Problems the tools already measure (Blender's look report, the detail-level check) sit in
Blender's panel, where nobody looks again once the parts are exported.

## What I'll build
**A4, a preview per action.** In section 10, each action that plays one of your clips gets a **Preview** button
(and any CA action one on demand). The editor makes the unit's models play that clip exactly as the build puts it
in the unit's table (your clip after speed matching, its retimed timing file), renders it in Blender's grey
Workbench at 240x320, 10 frames per second, and shows a looping animated PNG. Frames at the blow (the game's
IMPACT moment from the timing file) get a red border, and a strip under the picture marks each blow and its time.
- Reuses the card renderer: `unit_card_render.plan()` gathers the models and skeleton, `card_render_blender.py`
  gets a second job kind (`"kind": "clip"`) that poses the models every frame on the CPU (as the card does), cancels
  the root's travel so the soldier stays in view, and moves a ground of stripes with the travel instead, so sliding
  feet show against the stripes.
- New `phar_scan/anim_png.py`: a pure-Python animated PNG writer (zlib only, palette of greys plus red).
- New `phar_scan/anim_preview.py`: the job (models, skeleton, clip, impacts), a content hash as its name (made
  once, and again only when the unit's models, the clip or the renderer change), a background thread per preview
  so the page stays responsive, kept in `out/previews/`.
- The page shows a spinner and polls; then the loop. Blender missing: a plain line saying how to point to it.

**A7, checks before building.** A new `phar_scan/unit_checks.py` adds plain warnings to the check (never problems,
so they never block a build), each with what to do:
1. **Feet sliding:** for each walk or run of yours, the feet's slip while planted, measured from the clip as played
   (after speed matching), against CA's clip in that action; and a clip played much faster or slower than made.
2. **Through the shield or kilt:** new numbers the add-on writes into clips.json at export (`checks`): frames in
   which a hand, arm or leg passes through the shield (CA's shield plate on the left-hand weapon bone) and in which
   a leg is still inside the kilt's back panel or front flaps, with the depth.
3. **Blows:** an attack without a blow; a guessed blow far from CA's blow in that action.
4. **Deaths:** a death that doesn't fall clearly one way, or doesn't end low.
5. **Look and detail levels:** the add-on writes `unit_checks.json` into the art folder when it runs "Looks Like CA?"
   and the detail-level check; the editor shows too-bright or too-shiny flags and a detail-level WARN.

## What a layperson sees
Section 10: a Preview button per changed action, a spinner, then the soldier looping in grey with the blow's
frames framed red and "blow at 0.85 s" under it. The check list gains lines like "sword_and_shield_run: the right
foot slides 9 cm per step (CA's run 2 cm). Try another run, or re-export with In Place off".

## How it's checked
- Kit check 26 (add-on): clip_checks finds a hand pushed through a shield and a leg in the kilt in a made-up pose,
  passes CA-like poses, and Export Pharaoh Animation writes `checks` into clips.json; unit_checks.json is written
  by the detail-level check.
- Blender side on its own: a clip preview job from local files (the Leopard Guard parts the add-on exported, the
  humanoid01s skeleton, our slash) renders an animated PNG with red blow frames; tested here.
- Editor logic in pure Python with the test harness's fakes (CA samples): previews planned and cached, warnings
  produced on our clips and none on CA's own.
- In game (user): a unit whose preview showed the blow right lands its blow at that moment in battle.
