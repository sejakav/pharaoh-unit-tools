# D8 addendum (round 5): the general's own clips, and his portrait and card in the campaign

Round 5 design addendum, 8 Dec 2026, by a separate AI (Claude, builder "general2"). Builds on `d8.md` (P0-P3) and
`portrait.md` (P1). Opt-in and additive: a spec without the new fields builds exactly as before.

## 1. The general's own clips

**Problem.** "Use my clips" (section 10) gives the user's clips to the unit's animation table
(`land_units.man_animation`), which only the **bodyguards** play. The general is the unit's officer; he plays the
table of his battle personality (`battle_personalities.man_animations_table`), so he keeps CA's moves.

**Measured** (CA's `animation_tables.animpack`): generic generals' tables (`hu1_warlord_axe_and_shield`,
`hu1_archer_general_sword_and_longbow`...) are on `humanoid01s` like the soldiers' `hu1_basic_*`, and every row of
every table names skeleton `humanoid01` (823 of 823 for the warlord's), so the user's humanoid01 clips pass the same
skeleton check. Legendary lords' `hu1s2_*` / `hu1s_*` tables are on `humanoid01s2` (32 tables): a warning, as in P0.
A general's table has its own action list (823 rows for the warlord, 858 for the axe soldiers'), so his actions are
filled by role on **his** table, not copied from the bodyguards' slots.

**Built** (new `phar_scan/general_anim.py`; `unit_anim.build` reused unchanged):
- Spec, inside the unit's `anim`: `"for": "bodyguards" | "general" | "both"` (none = bodyguards, as before) and
  `"general_slots": {slot: {"own": [...], "mode": ...}}` (what Use my clips filled for the general; when missing but
  `for` asks for the general, the build fills them by role itself).
- Build: the general's officer chain is copied under the unit's key if P0 did not already (`land_units_officers`
  `<key>`, `battle_personalities` `<key>_general`, CA's variant kept when the bodyguards wear the model); his own
  table `<key>_general` is built from his CA table by `unit_anim.build` (own clips under
  `animations/battle/humanoid01/<key>_general/`, timing files retimed, walk/run at his CA clip's pace) and goes in the
  mod's animpack beside the unit's; the copied personality's `man_animations_table` points at it.
- One hero figure (P2): he is the whole unit, so his clips become the unit's table (refused together with bodyguard
  clips: choose one). Generals on chariots or horses are refused, as in P0.
- **Page** (section 10, general's unit, clips loaded): **Animations for: his bodyguards / the general / both**
  next to Use my clips. The general's line says which table he plays and how many of his actions take the clips, with
  a Remove button. Editor API `GET /api/anim/general?key=&dir=` (his table, its actions filled by role).

## 2. The general's portrait and card in the campaign (P3)

**Row shapes** (RPFM schema, newest versions): `campaign_character_arts` v10: art_set_id, level, age, **portrait**,
season, **uniform**, **card**, info, sea/navy uniform, land/sea/navy animation, **id** (I64, the only key), religion,
3 vfx filters, vo_actor_group, porthole_composite_scene, weight; portrait and card are free strings (no reference).
`campaign_character_art_sets` v7: agent_type, **art_set_id** (key), culture, subculture, faction, is_custom, is_male,
agent_subtype, campaign_map_scale, **main_unit**. `equipped_ancillaries_to_commanded_unit_junctions` v5: the key is
type + campaign + culture + equipment + factions + skins; `commanded_unit` and **`art_set`** are not key fields, so an
override row can change both. The game's files: CA's campaign general pictures are per body and headgear
(`phar_main_bodyguard_hero_egy_gen_axe_medium_average_body1_default`), each name in **both** `ui/units/icons*` (card)
and `ui/units/portholes*` (portrait): 3,125 portholes against 62 battle cards. So `portrait` and `card` most likely
hold that bare name (to confirm on the PC).

**Built** (new `phar_scan/general_art.py`):
- Spec: `"portrait": {"campaign": true}` on a copied general (with or without `mode`).
- Where a campaign general gets this unit, after every unit and general type is built: (a) **section 6** general
  types (`bodyguard_for` override rows); (b) a **new general type** whose bodyguard swap names this unit. Each art set
  those junction rows use is copied once for the unit as `<art set>_<unit key>`: its row with main_unit = the unit, its
  arts rows with fresh ids, its campaign junction rows; `portrait` and `card` = the unit's card name (in the same form
  as CA's value: a bare name stays bare, a path keeps CA's folder); uniform, animations, voice kept.
- **Shared with D9** (merge with build/d9): `general_art.ArtSetCopies` makes that copy once per (art set, unit) for
  the whole build; D9's "Also on the campaign map" (`unit_campaign_figure.py`) asks it for the same copy, so with both
  ticks the same looks get the map uniform and the pictures (no second copy), and each tick alone builds as before.
- Files: the unit's card (`icons`, `icons_medium`, `icons_big`) and portrait (`portholes` 675x1016, `portholes/large`
  1350x2032, `minspec_portholes` 568x600, CA's sizes measured on the PC) are already in the pack (unit_card,
  unit_portrait), so nothing new is rendered. If CA's value is a path to another folder, the unit's picture is copied
  there. The notes list what was pointed where and warn when a picture is missing or not at CA's size.
- A unit asking for it that no campaign general leads (no section 6 type, no new type) gets a warning.
- **Page:** section 6 of a general's unit: tick **Show this unit's portrait and card for its general in the
  campaign** with a hint (the campaign-map figure stays CA's).

## 3. Checks and what to confirm on the PC

`phar_scan/test_general2.py` (fakes in the test_hero / test_portrait style): no new field = identical rows; the
general's chain and own table (his slots, his CA table, skeleton warnings, single-figure case, bodyguards unchanged);
campaign art for section 6 and for a new general type (ids fresh, CA rows untouched, in-place vs copy, bare vs path
values, warnings). All existing self-tests stay green; `node` syntax check of editor.html. No add-on change, so no kit
check 34. **On the PC:** (1) read one CA `campaign_character_arts` row of a generic general (bare name or path?) - the
build note says what it found; (2) does a new art set with the same agent_subtype get picked for generals who do not
lead this unit (is_custom kept as CA's); (3) in a custom battle, select the general: he plays the clips; (4) in the
campaign, recruit a general of a ticked type with the matching equipment: his portrait and card are the unit's.
