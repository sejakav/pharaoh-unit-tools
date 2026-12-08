# Map expansion: notes for later

## Where things stand (6 Dec 2026)
- **Working in the editor:** new regions, provinces, border changes, opening impassable land inside the map, and opening the unplayable land ("phar_main_other").
- **The "can't move into the new land" problem is solved.** The land_test region was walled off from the strip by a 6-hex band of unopened land, so CAIME made it an island with no route distances. The editor now refuses a new region that armies can't reach, and warns about opened land cut off by mountains.
- `units/land_test.json` is fixed (the region now meets the strip). It still needs a rebuild and an in-game test: march from the strip into the new region.
- **Still to test:** provinces and border reshaping.

## The unplayable land
- About 1.73 million hexes (the playable land is about 958,000). About 2% is mountain ground, which stays impassable when opened.
- It already has 3D terrain in the game; opening it needs no terrain work.
- Map extent: about 20°E to 49.5°E, 15.4°N to 42.5°N.
  - Hex ≈ (lon × 69.17 − 1373.4, lat × 60.58 − 930.0), with row 0 at the bottom.
  - Half of 70 known sites fall within 12 hexes of this; CA moved some places (Siwa is about 1.5° off).
- Picture: `Unplayable land geography.png`.

| Area | Hexes | Real geography |
|---|---|---|
| 1. Libyan Desert | 552k | Cyrenaica, Great Sand Sea, Kufra, Gilf Kebir, Uweinat (the Libu and Meshwesh homeland) |
| 2. Arabia | 760k | Edom, Midian, Tayma, Dedan, Hejaz, Asir, Najran, Nejd, Gulf coast, Syrian Desert |
| 3. Zagros, Armenia, Caucasus | 239k | Zagros (Lullubi, Kassites), Lake Urmia, Nairi lands, Lake Sevan, Colchis |
| 4. Upper Nubia, Red Sea Hills | 124k | Bayuda, Meroë area, Red Sea Hills, Eritrean coast |
| 5. Balkans | 57k | Pelagonia, Paeonia, Thrace |

## Scale
- Median region today: about 2,600 hexes. Desert oasis regions: about 5,600.
- Opening everything means about 300 new regions (desert-sized) to 650 (normal-sized).
- The data limits are fine. Region index: 13 bits. Pathfinding tile groups: 12 bits (4,096 max; 760 today).
- The real costs are battle maps, AI turn time and content (names, provinces, resources, owners).

## Plan
1. **Area carver for the editor.** Pick an area and a region size. It places towns on good ground, draws borders that follow mountains and coasts, makes provinces, and names regions from a list of real places. Everything stays editable in the existing panels.
2. **Battle maps for new towns.** Add battle_locations_map entries and catchment overrides that reuse similar existing settlement maps. The unplayable land's catchment points at a placeholder, phar_oas_oasis_test.
3. **Factions to own the new land.** Likely Libu and Meshwesh, Nubian polities, Midian, Zagros peoples, Nairi, Thracians.
4. Start with Libya: it fits Pharaoh's story best.
5. Every new region must touch walkable land or the sea. The editor checks this.

## Rules learned
- The game refuses every move into land that CAIME marks as an island (no route distances).
- Opened land works the same as in-map impassable land once it is joined up.
- Keep caime_db_support.pack disabled, enable one map pack at a time, and never save the map in the CAIME editor.
