# Your chariot's break-up, and dressing a general's chariot crew (round 9, builder "breakup")

Design addendum, 8 Dec 2026, by a separate AI (Claude, builder "breakup"), written before the code. Builds on
chariotbody.md (P0 body, round 8 P1b wreck and the P1c plan), d10-chariots-and-mounts.md (crew looks) and mountedgen.md
(generals on chariots). Opt-in and additive: a chariot exported and built as before builds exactly as before.

## 1. The problem
(A) A user with their own chariot body and wreck still sees CA's chariot fly apart when it dies: the break-up
(`<model>_destruct`) is CA's pieces. (B) On a general's chariot, "the general and his bodyguards" dresses only the
general; his crew keep CA's looks ("dressing a general's crew comes later"), and the crew's Look choice is hidden.

## 2. Measured (CA's 49 break-ups in ca_real2; throwaway scripts in /tmp/breakup, not in git)
- Every break-up model: header skeleton `building` (48; one ""), material 68 / static vertex layout 0 (32 bytes, normals
  x/z-swapped as the wreck's: face agreement 1.00 swapped, 0.69 not), shader `default_dry`, matrix index = the piece's
  bone, parent -1, no attach points, CA's live chariot textures (same five slots and int parameter), texture_dir the
  chariot's `tex/`. Positions stored around the pivot (the material transform's first 3 floats, bounding-box centre
  0); the part's bounding box = stored + pivot. 1 detail level at 1000 m (38) or 4 (11: the one-piece Troy ones).
- 35 clips with frames (39-69 frames, 20 fps); 13 empty (54/120 bytes; their models are 1 piece at -1 or 1 bone).
  Clip bones = parts on 33 of 35 (Pharaoh King 56 parts on 42 bones, High King 36 on 25: several parts share a bone).
  Bones `building_piece01_destruct01_anim`, no parents. A skeleton file on 16 of 49 (equal to the clip's first frame).
- **Placement** world = t + R (v + pivot) (round 8). **New: frame 0 is the live chariot moved 0.6 m forward (game +z).**
  On 26 of the 33 chariots with a clip and a live model, the pieces that are cut from the live mesh lie on it exactly
  (median distance under 1 mm) once moved back by (0, 0, 0.600) m (0.5999-0.6027 on all 26); the other 7 break-ups
  are remodelled (no piece lies on the live mesh). Some pieces of every chariot are extra debris (planks) not in the
  live model.
- **New: CA's wreck is the break-up's last frame.** On 32 of 33, the `_destroyed` model's vertices lie on the pieces
  where the clip lands them (median 0-19 mm; Lycian 0.23 m). So the wreck shares the break-up's frame (0.6 m ahead of
  the live model). Round 8's Export Wreck writes the posed chariot at the live model's place: in game it would lie
  0.6 m behind where the chariot stood. Fixed here (section 3, A4).

## 3. What gets built
**A. Break-up, add-on (new core/chariot_breakup.py + 2 buttons in the "Your chariot body" box).**
1. CA's break-up comes from the folder Import CA Chariot read (chariot.json next to the model: break_up_file,
   break_up_anim_file, written by Copy chariot for Blender since round 8). No change to Import CA Chariot.
2. **Break-up Pieces** (one click): your chariot meshes, at rest, are cut by CA's pieces: each face goes to the CA
   bone whose piece surface (at frame 0, moved back 0.6 m) is nearest its centre; a loose part whose faces mostly (80 %) pick
   one bone goes whole to it. One object per bone in the collection "Your break-up", named `piece 07`, with the
   custom property `tw_breakup_bone` = 7 (type -1 to keep a piece still). Each piece is keyed to fly as CA's clip
   (frame 1 = your chariot, then CA's flight): play the timeline to watch. You may edit faces, separate (P) or join
   (Ctrl J) pieces, or change a piece's bone number; the object's own place is only the preview.
3. **Export Break-up**: writes `<name>_destruct.rigid_model_v2` + `<name>_destruct.json` next to Export Chariot Body's
   files, in CA's break-up format (CA's header, detail level, part kind, shader and part name; the body's material
   blocks, so CA's textures or yours with My own textures): one static part per piece and material, matrix index = its
   bone, stored v = R0^-1 (x + s - t0) - p with s = (0, 0, 0.6) m, p = the piece's centre. No pieces yet: it makes them
   first (kept, hidden), so a chariot body exported once gets a break-up with this one click. Refused in plain words:
   CA's break-up was not copied, CA's clip is empty (13 chariots: nothing flies), a bone number outside CA's clip, a
   part over 65,535 vertices.
4. **The wreck where your pieces land** (option on Export Break-up, on): also writes `<name>_destroyed` from the
   pieces at the clip's last frame, as CA's wreck is; it never overwrites a wreck written by Export Wreck. Export
   Wreck (round 8, posed chariot) now adds the 0.6 m (smallest change: one argument, default the measured shift).

**A. Break-up, editor (new phar_scan/unit_chariot_breakup.py; 6 lines in unit_chariot_body.apply).** With your chariot
body, when the folder holds one `*_destruct.json`: CA's break-up of this engine is read from the packs, and yours is
used only if it fits: it reads, its parts are kinds CA's break-up has (68/0), its header is CA's (else given CA's), every
bone number is under the bone count of CA's clip, CA's clip has frames, and it was made from this engine's break-up
(same file name). Then: `<base>/<key>_destruct.rigid_model_v2` (texture paths pointed as the body's), byte copies of
CA's clip `<base>/<key>_destruct.anim`, of CA's break-up skeleton `tech/<key>_destruct.*` and .meta when CA has them;
engine destruct_model / destruct_anim (/ destruct_meta) -> ours, spelled as CA's row. Otherwise CA's break-up stays
with one plain warning. A row naming the break-up only by destruction_animation (older rows) keeps CA's.

**B. A general's chariot crew (unit_chariot.apply, general_mounted.py, editor.html).** The crew Look choice shows on
a general's chariot too, and the build dresses the roles exactly as on an ordinary chariot (`crew: {personality:
'unit' | folder}`). Officers row: when general_mounted already copied it (the general wears the model), its
additional_personalities -> `<key>` (no second row); otherwise a copy of CA's with officer_1 kept. The page fills the
choice as for ordinary chariots: section 7 on and "the general and his bodyguards" or "his bodyguards": every role
wears your model; "the general" alone: the crew keep CA's (the user can still pick per role). The old warning stays
only when nobody dresses the crew. Animating a general's crew stays refused (not asked; its own design later).

## 4. Checks
- Kit check 48: the CA-shaped chariot of check 38 plus a made-up break-up (static parts on 4 bones, a 3-frame clip with
  a rotation) in chariot.json: Break-up Pieces gives each bone its region (wheels to the wheel pieces), keyed to the
  clip; Export Break-up reads back in CA's format (header, 68/0, matrix = bone, parent -1, no attach points, CA's part
  name and level), and every vertex at frame 0 (t + R (v + p)) lies on the chariot moved 0.6 m (under 2 mm); the
  wreck = the pieces at the last frame; one click without pieces works; an empty clip and a bad bone number are
  refused. With CA_REAL_DIR: every copied chariot with a break-up: pieces made from CA's own chariot cover CA's bones
  and the exported break-up's frame-0 places match CA's (median under 1 cm on the matching chariots).
- phar_scan/test_chariot_breakup.py: fakes (rows as test_chariot_body.py) plus real-file tests on ca_real2 (skipped
  without TW_CA_REAL2): used when fitting (files, rows, spelling, tech copies, meta), CA's kept with a warning on each
  misfit, own textures pointed, CA rows unchanged, without a break-up as before. Crew of a general's chariot: dressed
  with and without the general wearing it, one officers row, anims still refused, the warning only when undressed.
- In game (the user, later): your chariot breaks into your pieces along CA's flight and leaves the wreck where they
  land; on a general's chariot the crew wear your model.

## 5. Risks
The 0.6 m shift is measured, not read from a row: if the game places the break-up elsewhere, every chariot's pieces
start 0.6 m off (the first in-game look shows it at once). Pieces much bigger than CA's fly as CA's smaller ones do.
Several CA parts per bone are fine (they move together). 13 chariots have no flight to reuse. Size M.
