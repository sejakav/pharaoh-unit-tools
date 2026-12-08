# D11: Detail-level quality (design, round one). Written by a separate AI (agent d11).

## 1. The problem
When a soldier is a few metres from the camera the game swaps the full model for cut-down copies (LOD1-3), then for
the far-away stand-in. The add-on makes those copies automatically. Until now nobody checked how they look at the
distances where the game shows them, or whether the swap pops. A layperson can't judge this: they would need a
modding tool and an eye for triangles. The add-on should measure it and show a pass or warn with a picture.

## 2. What I measured
**CA's structure** (Royal Khopesh Guards, `ca_parts/tmp_parts_only_khopesh`, read with `core/rmv2.py`; static
prop vertices are 32 bytes with the normal at byte 16, which `rmv2.py` leaves raw):

| part | LOD0 / 1 / 2 / 3 triangles | kept | LOD distances in the file (m) | vertices per triangle |
|---|---|---|---|---|
| body | 6800 / 3790 / 1926 / 806 | 56/28/12 % | 10 / 20 / 30 / 500 | 0.60 → 0.78 |
| armour_01 | 8203 / 4322 / 2110 / 976 | 53/26/12 % | 10 / 20 / 30 / 500 | 0.65 → 0.89 |
| hair_01 | 4888 / 2672 / 1070 / 335 | 55/22/7 % | **3 / 6 / 14 / 200** | 0.41 → 0.62 |
| leg_01 | 1108 / 688 / 170 / 80 | 62/15/7 % | 10 / 20 / 30 / 500 | 0.67 → 1.10 |
| bracelet_01 | 280 / 152 / 43 / 21 | 54/15/8 % | 10 / 20 / 30 / 500 | 0.63 → 1.14 |
| shield_01 | 560 / 274 / 132 / 66 | 49/24/12 % | **4 / 10 / 15 / 500** | 0.63 → 0.79 |
| khopesh_01 | 452 / 276 / 63 / 19 | 61/14/4 % | **3 / 5 / 10 / 300** | 0.71 → 1.11 |

The whole soldier has 22,291 triangles at LOD0. Shares of the whole are steady (body 31-35 %, armour 36-42 %,
hair 22 → 15 %); the small parts are cut harder (legs, bracelet and sword keep 4-8 % at LOD3). CA also drops from 4
to 2 bone weights per vertex at LOD2/3 (armour, legs, bracelet). Reading the distance as "the farthest this LOD is
used" (an inference: hair and sword stop at 200/300 m while the body goes on to 500 m), CA swaps small things early.
Its soldier is 22.3k triangles up to 3 m, 17.8k at 8 m, 10.2k at 12 m, 4.7k at 25 m and 2.3k at 40 m.
What CA keeps: the outline of armour, hair and shield (IoU 0.96-0.99 at LOD1-2). What it drops: body surface
hidden under the armour (body LOD1 IoU only 0.953: the hips and sides change), the khopesh's curve from LOD2
(it becomes a nearly straight stick; IoU 0.79, then 0.41 at LOD3) and the shape of the sandals at LOD3 (0.75).

**Metric** (`scripts/lodlib.py`): Workbench studio render, 1024 px, orthographic, three views (front, side, 3/4
from 25° up). Each render is box-filtered down to the size the game draws the part: 1080p, 45° vertical field of
view, so one pixel = 0.77 mm × distance. A soldier is 235 px tall at 10 m and 78 px at 30 m. Measures: **IoU**
of the LODn coverage against LOD0 at the same size (mean and worst view); **area** ratio, which shows a thin blade
or shaft disappearing; **pop** IoU against LOD n-1; **shade**, the mean brightness change inside the figure, which
picks up bad normals. A part is judged at the distance where its LOD switches in, the worst case.

**Ours vs CA on the same meshes.** The Leopard's body, legs and bracelet are CA's LOD0, and I also ran CA's sword
and shield through the exporter. That makes it a like-for-like test of the add-on's collapse against CA's hand-made LODs
(mean IoU at the switch-in distance, LOD1 / 2 / 3, similar triangle counts):

| part | add-on (`export_model`) | CA's own |
|---|---|---|
| body | 0.996 / 0.985 / 0.962 | 0.953 / 0.923 / 0.874 |
| legs | 0.972 / 0.925 / 0.835 | 0.973 / 0.894 / 0.754 (fewer triangles at 2/3) |
| bracelet | 0.974 / 0.944 / 0.885 | 0.978 / 0.888 / 0.856 |
| shield (at CA's 4/10/15 m) | 0.991 / 0.967 / 0.931 | 0.957 / 0.936 / 0.890 |
| khopesh (at CA's 3/5/10 m) | 0.962 / 0.865 / 0.698 | 0.987 / 0.785 / 0.411 |
| whole soldier at 10 / 20 / 30 m | 0.996 / 0.987 / 0.972 | 0.988 / 0.969 / 0.939 |

**Findings.** (a) The automatic outlines already equal or beat CA's at every distance. Shading change is similar
(0.006-0.026 for ours, 0.009-0.041 for CA's). (b) **Vertex bloat.** `leopard_pelt` and `scale_and_collar` are 100 %
flat-shaded, so every triangle corner is its own vertex: 12,451 vertices for 6,420 triangles, and LOD1 keeps
10,560 (3.0 per triangle; CA's maximum is 1.14). The detail levels hardly reduce what the GPU skins. With "smooth
by angle 30°" the counts fall to 4,872 / 3,071 / 1,450 / 672 (−61 % to −72 %), and armor_2 falls from 15,686 to
5,749. (c) **The add-on uses one distance set for everything.** It switches at 10/20/30/500 m for weapons and
helmets too. With CA's per-slot distances our helmet, shield and weapon LODs still meet CA's quality (table
above) and the Leopard soldier saves about 2,400 triangles (13 %) at 8 m and 1,000 (10 %) at 12 m. (d) The
weakest LODs are small parts at LOD3: weapon 0.70 (worst view 0.57) and sandals 0.84.

**Prototype: protecting the silhouette (negative result).** In `proto/tw_unit_bridge/core/rmv2_export.py`
(`protect_group` + `_decimated`, env `D11_PROTECT`), a "TW keep" vertex group (open borders, rims and creases
over 50°, thin plates under 3 % of the part's size) drives the Decimate modifier's vertex-group factor. At equal
triangle counts it made things **worse**:

| factor | body L1 / L3 | weapon L1 / L3 | shield L3 | soldier @30 m |
|---|---|---|---|---|
| none | 0.996 / 0.962 | 0.964 / 0.702 | 0.932 | 0.972 |
| 5 | 0.967 / 0.925 | 0.812 / 0.692 | 0.749 | 0.948 |
| 20 | 0.957 / 0.895 | 0.620 / 0.503 | 0.730 | 0.940 |

The renders show the protected copies shifting whole hands, feet and blade sections. Turning off left-right
symmetry for props changed nothing. Blender's weighted collapse is not a safe lever: keep the plain collapse.

## 3. Proposed design
1. **New `core/lod_check.py`** (S-M): `check(model_paths, slots)` reuses `lodlib`'s idea. It renders each exported
   part and the whole soldier at 512 px in two views (front and 3/4), box-filters to the game size at each
   switch-in distance and returns rows (part, LOD, distance, IoU, worst view, area, vertices per triangle). It
   also writes `<stem>_detail_check.png`: per row LOD0..3 at the game size, enlarged with hard pixels, lost pixels
   red and added pixels blue, with a PASS/WARN badge. Thresholds are set so CA's khopesh-guard soldier passes:
   - whole soldier IoU ≥ 0.98 / 0.95 / 0.92 at LOD1/2/3 (CA 0.988/0.969/0.939; ours 0.996/0.987/0.972) → otherwise WARN;
   - each part ≥ 0.95 / 0.85 / 0.70, and area ≥ 0.75 for thin parts (weapon, spear) → WARN naming the part ("the
     sword loses its blade beyond 20 m"). CA's own khopesh would warn at LOD2/3, so this is never an error;
   - vertices per triangle ≤ 1.2 at every LOD → WARN "this part is flat-shaded: 3× the vertices CA uses".
2. **UI** (in the Pharaoh unit box): the check runs by itself at the end of **Export Pharaoh Unit** (about 20 s
   for a whole unit, with a progress bar). The report line gets "Detail levels: PASS" or "WARN: …", and the
   picture opens in an Image Editor. A **Check Detail Levels** button reruns it on an existing export. A
   **Smooth Flat Parts** button (shown only on that warning) applies Shade Smooth + sharp edges over 30° to the
   named meshes; Ctrl+Z undoes it. Nothing to set by default.
3. **`core/rmv2_export.py`**: `CA_LODS` becomes per slot: Weapon 3/5/10/300 (keep 61/14/4 → use 55/27/12, which
   measured better than CA's), Shield 4/10/15/500, Helm/Hair 3/6/14/200, all others 10/20/30/500. `export_model`
   gets a `slot` argument from `export_parts`. Optional, behind the check: 2-weight vertices at LOD2/3 like CA.
   No change to the collapse itself.
4. **`core/budget.py`**: the notes say the farther LODs follow CA's shares. No per-part re-weighting: the data
   shows the uniform share already beats CA's.

**Kit check idea**: export the Leopard into a temp folder, run `lod_check.check`, and assert that the whole
soldier passes, that every part's IoU is at least the numbers above minus 0.01 (regression guard), that the picture
exists, and that both flat-shaded armours raise the vertex warning. **In-game test**: export a debug copy where
LOD1/2/3 point at plain red/green/blue diffuse textures (each LOD has its own parts and materials). Place it next to
CA's khopesh guards, zoom from 2 m to 40 m and note where the colours change. That confirms how the distances
work (and any scaling from the graphics quality setting). Then compare screenshots of the real unit at 10, 20 and
30 m for popping.

## 4. Size, risks, open questions
Size **M** (check module + picture + UI S-M; per-slot distances S). Risks: (1) the distance meaning and any LOD
bias in the game's graphics settings are inferred, not observed, so the in-game colour test comes first; (2)
silhouettes are measured in the bind pose only (a posed check would need the D-series pose tools); (3) the
thresholds come from one CA unit; (4) the shift seen with weighted collapse was not explained; (5) smoothing
changes how a deliberately faceted part looks, so it stays a button and never runs automatically.

## Files (all in /home/claude/agents/d11/)
- `scripts/ca_lods.py` → `ca_lods.json` (CA's LOD table); `scripts/export_ours.py` (Leopard parts and CA props through `export_model`)
- `scripts/lodlib.py` (RMV2 → Blender, Workbench render, box-filter to game size, IoU/area/pop/shade)
- `scripts/run_compare.py` → `metrics_<tag>.json`, `images_<tag>.npz`; `scripts/table.py`; `scripts/sheet.py`
- `scripts/smooth_test.py` → `smooth/` (vertex counts with smooth by angle)
- `ours/`, `p0s0/`, `p5/`, `p20/`, `p5fix/`: exported .rigid_model_v2 per variant; `proto/tw_unit_bridge/` (prototype copy)
- `sheet_ca_vs_ours.png` (per part, CA vs ours at the game size), `sheet_whole_soldier.png` (whole soldier at 5/10/20/30 m)
