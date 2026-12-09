# Stats with a comparison (design, round 10, builder "stats")

*Written by a separate AI (builder "stats"), 8 Dec 2026, before building. Reviewed by the coordinator.*

## Problem
Section 3 of a unit (Stats) lets a layperson type any number into ~40 boxes. Next to each box the page shows only the
copied CA unit's value and the base game's whole range (e.g. melee attack 4 to 90, every unit of every kind). Nothing
says whether 45 attack is a lot *for a tier-4 khopesh infantry*, and nothing notices a unit that costs 300 but has
the stats of a 1,400 royal guard. Such a unit builds fine and only shows up as nonsense in battle.

## What exists (read before designing)
- `editor.py` `STAT_GROUPS` / `STAT_FIELDS`: the stat boxes (main_units, land_units, battle_entities, armour, shield,
  melee weapon, projectile), `Data.resolve` (the record behind each), `Data.unit` (the copied unit's values),
  `init()['ranges']` (base-game min/max per stat, shown as "base game a-b").
- `unit_creator.apply_edits`: writes the values, gives the unit own copies of shared records, and logs a note when a
  value is outside the whole base game. `unit_creator.unit_costs` / `apply_costs`: campaign recruit and upkeep costs
  (pooled resources), edited in the "Campaign costs" table of section 3.
- Nothing compares a unit with *similar* CA units, and nothing relates stats to cost.

## What I measured (Assembly Kit main_units / land_units / battle_entities, 410 Pharaoh regular units)
- `main_units.melee_cp + missile_cp = multiplayer_cost` exactly: CA's "combat potential" is only a split of the custom
  battle cost, not an independent strength, so it can't be used as a yardstick.
- Weapon keys say kind and tier (`phar_khopesh_tier_4`, `phar_bow_tier_3_fire`): the kind is the part before
  `_tier_`. `main_units.tier` is 1-6 for regular units (all generals: 4). Classes: inf_mel 142, inf_mis 92,
  inf_shock 56, inf_spr 32, chariot_mis 24, chariot_mel 20, inf_mis_shock 20, spcl 12, cavalry 12.
- "Similar" = same class, same weapon kind, tier within 1: median 12 CA units; 57 of 410 units have fewer than 4
  and fall back to the class at tiers within 1 (then the whole class).
- **CA's pricing is learnable from the stats.** A ridge fit (standardised stats, lambda 1) of custom battle cost on
  attack, defence, charge, morale, hit points, men, speed, accuracy, ammo, armour and weapon tier, per class,
  predicts a left-out unit's cost within 5-10% (median) and 10-24% (9 in 10): inf_mel 6.5% / 16.5%, inf_mis 5.9% /
  18.3%, inf_shock 9.7% / 24%, inf_spr 5.4% / 15.9%, chariot_mel 6.2% / 11.3%, chariot_mis 5.7% / 10%. (Armour and
  weapon tier were read from key names here; the build uses the real armour, shield, weapon and projectile values.)

## What I'll build
- **phar_scan/unit_stats.py** (new, pure Python, reads only the tables the editor already reads through `gdb`):
  - `compare(gdb, unit, set, costs, fields, name_of)`: the unit's values (typed value, else the copied unit's) and,
    per stat, the **similar CA units** (low, middle, high, how many) and a position: *within*, *below*, *above*,
    *far below*, *far above* (far = more than half the similar units' spread outside it). Health = base + bonus hit
    points; campaign recruit and upkeep compared as totals.
  - **Worth by CA's prices**: the ridge fit above over the class's CA units (category, then all, when a class has
    under 20 priced units), with the real armour, shield, weapon damage, projectile damage, range, reload, ammo.
    It is calibrated on the copied unit (worth x its cost / its own worth), so an unchanged copy is worth exactly
    its cost and CA's own pricing quirks don't raise warnings.
  - Plain **warnings** only for what the user changed: a changed stat far outside similar units ("Melee attack 60 is
    far above similar CA units: 34 to 38 among 9 khopesh melee infantry, tiers 5 to 6"); a cost under 0.65 or over
    1.5 times the worth, naming CA units: "Costs 300, less than Lower Egyptian Militia (320), but by CA's own prices
    its stats are worth about 1,450, more than Royal Khopesh Guards (1,400)"; and the same for campaign recruit and
    upkeep against the worth (scaled from the copied unit's campaign costs).
- **editor.py**: `POST /api/stats/compare` (one block), and one line in the check loop for new and changed units
  adding the warnings to the check list (warnings never block a build).
- **editor.html** (small, in the existing style): in section 3 each stat label gets a muted "similar 30-38" (warning
  colour plus "high"/"very high"/"low"/"very low" when outside), and under the stat groups a short read-out: who the
  similar units are, the worth by CA's prices against the cost, campaign costs against similar units, and the
  warnings. Refreshed half a second after typing, without redrawing the page (the cursor stays).
- **What a layperson sees**: the boxes as before, plus "similar 30-38" beside each, and a few lines like
  "Compared with 9 khopesh melee infantry, tiers 5 to 6. By CA's own prices these stats are worth about 1,400
  (custom battle cost 1,400)." Red lines only when something is far off.

## How it's checked
`py test_stats.py`: with the real Assembly Kit tables (main_units, land_units, battle_entities) and, when given
(`TW_STATS_DB`), the game's own weapon, armour, shield, projectile and cost tables: an unchanged copy gives no
warning and worth = cost; the leave-one-out price error stays under 12% (median) for inf_mel; a Royal Khopesh Guards
copy priced 300 warns naming a cheaper militia and a dearer guard; attack 90 is "far above"; a weak unit priced
2,000 warns the other way; similar-group fallbacks; fakes for weapon/armour/projectile/cost rows when the real
ones are absent; plus all phar_scan tests and the node check of editor.html. No add-on change, so no kit check.

## Size, risks, open questions
Size M. The model is linear: units far outside CA's range (attack 200) get a very high worth, which is the right
direction. Generals all sit at tier 4 and differ mostly by equipment, so their "similar" group is all generals of
the weapon kind. Mounted units' speed is the mount's, not battle_entities' (left as is). Abilities and traits are
not priced. Needs from the PC for the real-value tests: the db tables listed in the report.

## Build notes (after building)
- The plain ridge put all of CA's price on morale (CA raises morale with every tier), leaving attack, defence and hit
  points at zero weight, so a militia given attack 90 was "worth" no more. Now: each stat's price is kept the right
  way round (more never costs less, a longer reload never costs more; coordinate descent), the ridge is 0.1 per CA
  unit in the pool (spreads the price over stats that rise together), and a stat CA hardly varies is standardised on
  at least a tenth of its mean. Left-out error on melee infantry: 5.5% median, 9 in 10 under 21% (stand-in weapon and
  armour rows; 8.8% / 29% with the Assembly Kit's own columns only).
- The user's example works as asked: militia given a royal guard's stats at 320 warns "costs 320, less than Levy
  Fighters (330), but ... worth about 1,570, more than Royal Khopesh Guards (1,400)".
- Warnings are compact: one line for every changed stat far above similar units, one for far below, one for the
  price, one for campaign recruitment and upkeep together. The read-out is kept outside the unit (no undo entries).
