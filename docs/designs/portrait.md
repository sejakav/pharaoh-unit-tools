# D8 P1: general portraits (copy CA's or render from your model)

Round 4 design, 8 Dec 2026, by a separate AI (Claude, builder "portrait"). Builds on docs/designs/d8.md (P1).

## Problem

A general's unit card in Pharaoh comes with a portrait, the "porthole" the battle UI shows for the general
(`ui/units/portholes/<card>.png`, `portholes/large/`, `minspec_portholes/`). Every one of the game's 62 general cards
has one; no regular unit's card does. When a copied general gets a card of its own (rendered from the model, or the
user's picture), the card has no portrait, and today the editor only warns that the portrait "may show empty". The
user wants to choose: copy the copied general's portrait, or render one from their own model.

## Measured (game file index, 417,407 files)

For the 5,224 general cards (`*_bodyguard_hero_*`): `portholes` 3,125 (500-786 KB), `minspec_portholes` 3,125
(20-443 KB), `portholes/large` 745 (2.3-3.0 MB). Masks sit in the same folders as `<card>_mask1.png` /
`<card>_mask2.png`: portholes 1,795 / 1,295, minspec 1,671 / 1,221, large 335 / 270. Pixel sizes cannot be read here
(only the index is local); the build reads them from the PNG headers on the PC (`hero_creator.portrait_sizes`).

## What gets built

- **Spec:** a copied general's unit may say `"portrait": {"mode": "copy" | "render"}`; none = `copy`.
- **New module `phar_scan/unit_portrait.py`** runs right after the unit card is settled (replaces the
  `hero_creator.portrait_check` call in editor.py; that function stays for its test):
  - not a general, or the unit's card already has a portrait in the game (the copied card, or one picked from CA's
    general cards): nothing to do, the note says which portrait is used.
  - **copy:** CA's files of the copied general's card (each of the three folders it has, with `_mask1`/`_mask2` where
    CA has them) go into the pack under the unit's card name. Read through the same game-files reader the card
    and model copies use, so nothing of CA's is changed and nothing goes into the repository.
  - **render:** a second Blender job beside the card (`unit_card_render.render_portrait`, job kind `portrait` in
    `card_render_blender.py`): the same models, textures and stand pose, a head-and-shoulders camera (from mid-chest
    to just above the head, centred on the head bone, slight three-quarter view, transparent background), rendered
    once at the largest of CA's sizes and scaled down to each. Sizes: the copied card's own portraits; if it has none,
    the first of the game's general portraits found. Same file set as the copy, without masks (a render has no
    faction-colour mask yet; 995 of CA's 3,125 portholes have none either). Cached like cards (hash of everything
    in), kept in `out/cards/<id>/`. Rendered on a build or with "Render portrait now"; a check only notes it.
  - If Blender is not found or the render fails, the build copies CA's portrait instead and says why (a warning).
  - The old warning remains only when neither works: no portrait to copy and no render.
- **Page (section 9, Unit card), general units only:** a "General's portrait" block under the card choices.
  Copied card: "It uses the portrait of the copied general's card" with the portrait shown. Other cards: two radio
  buttons, **Copy the game general's portrait** (default) / **Render from my model** (with Render portrait now), a
  preview of what will be used, and a hint that a card picked from the game's general cards uses its own portrait.
- **Steps strip (A10, unit_steps.step_card):** for a general with its own card, the line says which portrait it gets.

## How it is checked

`phar_scan/test_portrait.py` (pure Python, fakes): copy writes exactly the source's files (masks included, missing
folders left out) under the new card name; a copied/general game card needs nothing; render writes the render's three
files at CA's sizes, check-only runs give placeholders; Blender missing falls back to copy with a warning; no source
portrait and no render keeps the old warning; regular units untouched; the steps line. The Blender side is tested with
Blender as a module on CA's sample Royal Khopesh Guards models (PNG sizes, transparent corners, head inside the frame).
No add-on change, so no kit check 31. In game: build a copied general with "Render from my model", start a custom
battle, select the general: the portrait in the unit panel shows the render (then the same with Copy).

## Size and risks

S-M. Risks: CA's portrait framing (how much shoulder, round porthole crop) is not measured here, so the head-and-
shoulders framing is a first guess to check against CA's portrait on the PC; render sizes unknown until the first build
there (the build notes them).
