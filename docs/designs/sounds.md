# Sounds and voices: choose whose voice and sounds your unit has (round 10)

Builder "sounds" (a separate AI, Claude), 8 Dec 2026. Written before the code. Untested in game.

## 1. The problem
A copied unit keeps every sound of the unit it was copied from, which is right until the unit changes: copy
Egyptian spearmen, give them an axe (your clips, or another table's attacks) and they still shout "spearmen!" when
clicked and their blows still sound like spears. A layperson also cannot give a unit another voice ("I want Hittite
voices on my Egyptian-looking unit") without knowing five tables and their keys.

## 2. How Pharaoh wires a unit's sounds (schema_ph_dyn.ron, the Assembly Kit tables, 6,516 CA .snd.meta files)
- **The clips only say *when*.** Every CA .snd.meta holds generic events (`SOUND_TRIGGER`, 69,476 entries): top ones
  Footstep_Walk_Humanoid 12,129, Foley_Human_Slow 8,067, Melee_Weapon_Hit_Primary 1,855, Melee_Weapon_Whoosh 1,780,
  Vocalisation_Humanoid_Melee_Short 1,921. *Which* sound plays is a switch the game sets from the unit's tables. The
  editor already copies and retimes the replaced CA clip's .snd.meta for your clips (unit_anim, anim_meta), so the
  *when* is done; this design is the *which*.
- **The tables** (every link below is a schema reference):
  | What you hear | Field | Points at |
  |---|---|---|
  | voice lines in battle and campaign | main_units.audio_voiceover_actor_group (+ `_leader`, `audio_voiceover_culture`, `_override`) | audio_vo_actor_groups (up to 15 actors) |
  | the line said when selected ("spearmen!") | land_units.selection_vo, selected_vo_secondary/tertiary | voice events |
  | footsteps, grunts, death cries (body) | battle_entities.audio_entity_type (via land_units.man_entity) | audio_entity_types |
  | weapon swings and hits | melee_weapons.audio_type (via land_units.primary_melee_weapon) | audio_melee_weapon_types |
  | bow / sling / javelin release | missile_weapons.audio_type | audio_missile_weapon_types |
  | armour clank | unit_armour_types.audio_type (via land_units.armour) | audio_armour_types |
  | shield knocks | unit_shield_types.audio_type (via land_units.shield) | audio_shield_types |
  | the mount's armour | mounts.audio_armour_type (via land_units.mount) | audio_armour_types |
- **CA's values (Assembly Kit, 410 regular Pharaoh units):** voice groups vo_actor_group_phar_egy/hit/can/sea/mes/nub/
  des_units, achaean_units, trojan_units, each with a culture (vo_culture_phar_egyptian, _hittite, _native for local
  troops...); bodies: phar_human_male_default on 2,062 of 2,076 Pharaoh unit rows. **The selection line follows the
  weapon:** battle_vo_order_sel_spears on 16 of 25 hu1_basic_spear_and_bodyshield units, _axes 20/25 axe-and-shield,
  _clubs, _swords, _bows, _slings, _javelins likewise; the rest say the generic battle_vo_order_sel_gen. CA's weapon
  records are named by kind (phar_spear_tier_3, phar_2h_axe_tier_4, phar_khopesh_tier_5...).
- **What the editor copies today:** clone_unit copies main_units and land_units whole and reuses the shared
  battle_entities / armour / shield / weapon records, so every sound above is the copied unit's. Stats edits already
  make own copies of those shared records (unit_creator._own_copy); nothing touches a sound field.

## 3. What I'll build (new module phar_scan/unit_sounds.py, one hook in editor.py, one section in editor.html)
- **Sounds and voices** section (after Animations, new units only). Eight rows, each a list in plain words made
  from CA's own units, with examples, and **Automatic** first:
  *Voice* ("Hittite soldiers, Hittite speech, e.g. Hittite Spearmen, ..."), *Selection line* ("says: spearmen"),
  *Body: footsteps and cries* ("man (Pharaoh)", "woman (Amazon)"), *Weapon swings and hits* ("spear, as CA's spear
  weapons, e.g. ..."), *Missile release* (missile units), *Armour* ("as CA's armour 20-45, e.g. ..."), *Shield*, and
  *Mount armour* (horse and chariot units). A line says which weapon the editor thinks the unit fights with and why.
- **Automatic** keeps the copied unit's sounds, except when the weapon kind changes: the kind comes from (1) your
  clips' "made for" weapon (clips.json unit_preset), (2) attack actions taken from another CA table, (3) a changed melee
  weapon record (e.g. the armoury's), else the copied unit's table and weapon. On a change, weapon sounds become the
  most common audio type of CA's weapons of the new kind, and a weapon-specific selection line becomes CA's most common
  line for that kind (a generic line stays). Every change is a build note.
- **How it is applied:** voice and selection line are fields of the unit's own main_units / land_units rows; the rest
  give the unit its own copy of the shared record (as stats edits do: same keys, `<key>` or `<key>_<table>`; a record
  the unit already owns, e.g. after a stats edit or the horse builder's `<key>_horse` mount, is changed in place).
  Nothing of CA's changes. Spec: `"sound": {"voice": "<CA unit key>", "line": "...", "body": "...", "weapon": "...",
  "missile": "...", "armour": "...", "shield": "...", "mount": "..."}` (empty or missing = automatic); keys not in the
  game are refused in plain words.
- **Warnings** (never block): weapon sounds of one kind on a unit fighting with another; a selection line for another
  weapon; a missile sound for another missile (bow sound on slingers); a woman's body with a man's voice or the
  reverse.
- API: `GET /api/sounds?unit=<copied unit>`: the lists, the copied unit's current sounds and weapon kind.

## 4. How it is checked
`py test_sounds.py`: the catalog, kinds, automatic choices and every apply path on the Assembly Kit's real main_units,
land_units and battle_entities rows, with schema-shaped stand-ins for the tables only data.pack holds (melee_weapons,
armour, shields, missile weapons, mounts, audio_*), named `test_*` so they can't be taken for CA's; plus the same run
over the real tables when `TW_SOUND_TABLES` points at them (skipped otherwise). Written rows read back through
dbcodec with the schema's latest layouts. In game: copy Upper Egyptian Spearmen, take the attacks from
hu1_basic_axe_and_shield; click the unit (it should say "axemen") and fight (axe swings); then pick Hittite voices.

## 5. Size and risks
M. Risks: the audio tables are only in data.pack (not read here: their values in the lists are unverified until the
PC run; the code reads whatever is there); the selection-line events are voice events not checked against Wwise
banks (only CA's own values are offered, so they exist); chariot crew and the general's own personality keep CA's
bodies (later); changed game units (kind "change") are not covered.

## Build notes (same AI, after building)
Built as designed: `phar_scan/unit_sounds.py`, the hook in `editor.py` (after the horse, clip and horse-clip builders,
before the checks) and `GET /api/sounds`, the section in `editor.html`, `test_sounds.py` (47 checks). Measured while
building: on 337 regular Pharaoh units whose weapon record and animation table both name a weapon, 322 agree; CA's
usual selection line per weapon read from the real land_units is "spears" for spears, "axes" for one- and two-handed
axes, "clubs", "swords". In the game's data.pack main_units has no `audio_voiceover_culture_override` (only the
Assembly Kit's copy has it); the voice copy sets the fields the rows have. Left for later: the chariot crew's and the
general's own bodies (battle_personalities.battle_entity), changed game units.
