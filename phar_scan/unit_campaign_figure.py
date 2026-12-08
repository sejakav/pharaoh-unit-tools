"""The general's figure on the campaign map wears the unit's own model (roadmap D9 P0).

Written 8 Dec 2026 by a separate AI (Claude, builder "d9"), not by this toolkit's author. Design: docs/designs/d9.md.
Untested in game. Not about map building (battlemap_*, map_creator, campaign_creator are another session's).

How Pharaoh picks the army's figure on the campaign map (from the RPFM schema; the rows are read on the user's PC):
  equipped_ancillaries_to_commanded_unit_junctions.art_set   (per general type and equipment: bodyguard unit + art set)
    -> campaign_character_art_sets (campaign_map_scale, main_unit)
    -> campaign_character_arts rows (per age/level/season): uniform -> agent_uniforms, land_animation = a campaign
       animation set (animations/campaign/database/bin/<set>.bin, version 3, on the battle skeleton humanoid01s)
    -> agent_uniforms.filename -> variants -> the .variantmeshdefinition the map figure wears.
Pharaoh has no separate campaign models (measured: no phar_*campaign* figure variants, no campaign meshes), and CA's
campaign clips are ordinary .anim v7 clips at 20 fps whose weapon bones follow the hands as in battle (be_prop_1 0.10 m
from hand_right, be_prop_2 0.05 m from hand_left in all 13 samples), so the user's model can walk with CA's map set.

Spec (inside a copied general unit's "art", next to D8's "wearer"):
  "art": {..., "wearer": "general" | "both", "campaign_figure": true}
Off (the default) changes nothing. On, after every unit and general type is built (apply_all), wherever a general
leads this unit in the campaign (override junction rows from bodyguard_for, rows of new general types that use it),
the junction's art set is swapped for a copy that differs from CA's only in the map figure:
  campaign_character_art_sets   <art set>_<key>   CA's row, main_unit -> the unit (CA's map scale)
  campaign_character_arts       fresh ids         CA's rows (ages, portraits, cards, CA's land animation set),
                                                  uniform -> <key>_map_<n>
  agent_uniforms                <key>_map_<n>     CA's row per uniform used, filename -> <key>_general (the variant
                                                  hero_creator made: CA's general scale, the user's model);
                                                  battle_filename / campaign_porthole_filename too where CA fills them
  campaign_character_art_set_campaign_junctions   CA's rows of the art set, for the copy
Sea and navy uniforms stay CA's (the army is a ship there). Nothing of CA's is changed.
"""
import struct

import hero_creator as hero
import unit_creator as uc
import general_art   # ArtSetCopies: one art set copy per (art set, unit), shared with D8 P3 (merge, separate AI "general2")
import general_elder   # round 6 (separate AI "polish"): old generals' looks wear the elder model when one is given

JUNC = 'equipped_ancillaries_to_commanded_unit_junctions'
SETS = 'campaign_character_art_sets'
ARTS = 'campaign_character_arts'
UNIF = 'agent_uniforms'
SET_CAMP = 'campaign_character_art_set_campaign_junctions'
BIN_DIR = 'animations/campaign/database/bin/'
SKELETONS_OK = ('humanoid01s', 'humanoid01')   # the user's model is made on humanoid01s (humanoid01 + 3 cloth bones)
EMPTY = (None, '', '.')                         # agent_uniforms.battle_filename's default is '.'


def wanted(u):
    """Does this unit spec ask for the general's campaign-map figure to wear the own model?"""
    return u.get('kind') != 'change' and bool((u.get('art') or {}).get('campaign_figure'))


# ---------------------------------------------------------------- campaign animation sets (.bin, version 3)
# Layout as AssetEditor reads and writes it (Shared/GameFiles/AnimationPack/CampaignAnimationBin.cs):
#   i32 version (3), i32 offset of the string table, i32 1 (skeleton string), i32 0 (own name string), i32 1,
#   i32 status count, statuses..., then at the offset: i32 count, strings (i16 byte length + UTF-8).
#   A status: i32 name; "global" has 3 lists, every other status 9. A list: i32 count, entries.
# Entry fields: s = i32 index into the string table, f = f32, i = i32, b = one byte.
ENTRY = {'persistent': 'ssssf', 'poses': 'ssssfi', 'docks': 'ssssfs',
         'idle': 'ssssff', 'porthole': 'ssssff', 'selection': 'ssssff', 'transitions': 'ssssfs',
         'actions': 'ssssfsib', 'unk1': '', 'unknown': 'ssssffi', 'unk3': '', 'locomotion': 'ssssffff'}
GLOBAL_LISTS = ('persistent', 'poses', 'docks')
STATUS_LISTS = ('idle', 'porthole', 'selection', 'transitions', 'actions', 'unk1', 'unknown', 'unk3', 'locomotion')
# Round 8 (separate AI "mountedgen"): the game's own sets are VERSION 4 (all 47 .bin files read from the user's game on
# 8 Dec 2026; AssetEditor reads only 3). Version 4 is version 3 with two more lists after the locomotion of every
# status but "global": the start (idle to run) and stop (run to idle) clips, entry (clip, type, .anm.meta, .snd.meta,
# blend, f32 1.0, f32 distance?, i32 0). They are empty in the generic generals' sets (cam_hu1s_warlord_axe_and_shield:
# 14 statuses: status_normal, status_stance_march, _ambush, _raid, _camp...) and filled in 12 legendary lords' ones
# (cam_hu1s_amen_axe_and_shield: cam_hu1s_amen_axs_idle_to_run_01 0.5 / 1.0 / 1.07, run_to_idle 0.0 / 1.0 / 3.21).
# All 47 files read and write back byte for byte with this layout.
ENTRY.update({'v4_1': 'ssssfffi', 'v4_2': 'ssssfffi'})
V4_LISTS = STATUS_LISTS + ('v4_1', 'v4_2')
VERSIONS = (3, 4)


def _status_lists(ver, name):
    return GLOBAL_LISTS if name == 'global' else (V4_LISTS if ver == 4 else STATUS_LISTS)


def read_cam_bin(b):
    """{'version', 'name', 'skeleton', 'statuses': [{'name', <list>: [[values...]]}], 'strings'} of a campaign set."""
    try:
        ver, str_at = struct.unpack_from('<ii', b, 0)
        if ver not in VERSIONS:   # 4: round 8 (separate AI "mountedgen")
            raise uc.Problem(f'campaign animation set: version {ver}, this editor knows versions 3 and 4')
        n, i, strings = struct.unpack_from('<i', b, str_at)[0], str_at + 4, []
        for _ in range(n):
            ln = struct.unpack_from('<h', b, i)[0]
            strings.append(b[i + 2:i + 2 + ln].decode('utf-8', 'replace')); i += 2 + ln
        skel_i, self_i, _one, count = struct.unpack_from('<iiii', b, 8)
        i, statuses = 24, []
        for _ in range(count):
            st = {'name': strings[struct.unpack_from('<i', b, i)[0]]}; i += 4
            for lst in _status_lists(ver, st['name']):
                k = struct.unpack_from('<i', b, i)[0]; i += 4
                if k and not ENTRY[lst]:
                    raise uc.Problem(f'campaign animation set: an entry kind ({lst}) this editor does not know')
                rows = []
                for _ in range(k):
                    row = []
                    for c in ENTRY[lst]:
                        if c == 'b':
                            row.append(bool(b[i])); i += 1
                        else:
                            v = struct.unpack_from('<' + ('i' if c in 'si' else 'f'), b, i)[0]; i += 4
                            row.append(strings[v] if c == 's' else v)
                    rows.append(row)
                st[lst] = rows
            statuses.append(st)
        if i != str_at:
            raise uc.Problem('campaign animation set: a layout this editor does not know')
        return {'version': ver, 'name': strings[self_i], 'skeleton': strings[skel_i], 'statuses': statuses,
                'strings': strings}
    except (struct.error, IndexError) as e:
        raise uc.Problem(f'campaign animation set: could not be read ({e})')


def write_cam_bin(s):
    """Bytes of a campaign set (as AssetEditor writes it: strings in order of first use after name and skeleton).
    Used by the tests now and by part P2 (the user's own map clips) later."""
    strings = [s['name'], s['skeleton']]

    def idx(v):
        if v not in strings:
            strings.append(v)
        return strings.index(v)
    body = [struct.pack('<iiii', 1, 0, 1, len(s['statuses']))]
    for st in s['statuses']:
        body.append(struct.pack('<i', idx(st['name'])))
        for lst in _status_lists(s.get('version', 3), st['name']):
            rows = st.get(lst) or []
            body.append(struct.pack('<i', len(rows)))
            for row in rows:
                for c, v in zip(ENTRY[lst], row):
                    body.append(bytes([1 if v else 0]) if c == 'b' else
                                struct.pack('<i', idx(v)) if c == 's' else struct.pack('<' + c, v))
    data = b''.join(body)
    tail = [struct.pack('<i', len(strings))]
    for t in strings:
        e = t.encode('utf-8')
        tail.append(struct.pack('<h', len(e)) + e)
    return struct.pack('<ii', s.get('version', 3), len(data) + 8) + data + b''.join(tail)


def cam_clips(s):
    """Every clip path a campaign set names (first column of every entry), in order, once each."""
    out = []
    for st in s['statuses']:
        for lst, rows in st.items():
            if lst != 'name' and isinstance(rows, list):
                for row in rows:
                    if row and isinstance(row[0], str) and row[0] and row[0] not in out:
                        out.append(row[0])
    return out


def set_skeleton(files, name):
    """(skeleton or None, note) of a campaign animation set named in campaign_character_arts.land_animation."""
    path = name if name.endswith('.bin') else BIN_DIR + name + '.bin'
    if files is None or not files.exists(path):
        return None, f'its file {path} was not found in the game'
    try:
        s = read_cam_bin(files.read(path))
    except uc.Problem as e:
        return None, str(e)
    return s['skeleton'], f"skeleton {s['skeleton']}, {len(cam_clips(s))} clips"


# ---------------------------------------------------------------- the build

def _rows(gdb, all_rows, t):
    return list(gdb.table(t)['rows']) + list(all_rows.get(t) or [])


def _fresh(name, used):
    while name in used:
        name += '_x'
    used.add(name)
    return name


def apply_all(gdb, files, units, all_rows, ch_over, logs, warns, copies=None, art_files=None):
    """After every unit and general type is built: give each ticked general's map figure the own model.
    Adds rows to all_rows, re-points the unit's junction rows (in ch_over and all_rows). Returns the problems.
    copies: general_art.ArtSetCopies shared with the portrait and card (D8 P3), so a unit with both ticks gets one copy
    of each art set (merge with build/general2, separate AI "general2"); a fresh one when not given.
    art_files: the mod's own files so far (round 9, separate AI "s2fit"): a look whose map set is on another skeleton
    than the model (the legendary lords' humanoid01s2 sets) wears a twin of the general's variant fitted to it (added
    to art_files and all_rows); without it, the old warning."""
    probs = []
    todo = [u for u in units or [] if wanted(u)]
    if not todo:
        return probs
    copies = copies or general_art.ArtSetCopies(gdb, all_rows)
    try:   # the game's campaign tables, read only when a unit asks (agent_uniforms is new to this editor)
        copies.load()
        unif = {r['uniform_name']: r for r in _rows(gdb, all_rows, UNIF)}
    except Exception as e:   # a table this editor cannot decode: say so instead of stopping the whole build
        return [f"campaign map figure: the game's campaign art tables could not be read ({e}); untick "
                "'Also on the campaign map' to build without it"]
    used_unif = set(unif)
    for u in todo:
        key = u.get('key') or ''
        try:
            _one_unit(gdb, files, u, key, all_rows, ch_over, logs, warns, copies, unif, used_unif, art_files)
        except uc.Problem as e:
            probs.append(str(e))
    return probs


def _note_to(logs, key, lines):
    entry = next((l for l in logs if l.get('key') == key), None)
    if entry is None:
        logs.append({'key': f'Campaign map figure: {key}', 'copied': [], 'skipped': [], 'factions': [], 'own_copies': [],
                     'notes': list(lines)})
    else:
        entry.setdefault('notes', []).extend(lines)


def _one_unit(gdb, files, u, key, all_rows, ch_over, logs, warns, copies, unif, used_unif, art_files=None):
    if hero.wearer(u) not in ('general', 'both'):
        raise uc.Problem(f"{key}: the figure on the campaign map is the general; to put your model there, choose who "
                         "wears it: the general (or the general and his bodyguards)")
    if not any(r.get('unit') == key for r in all_rows.get('main_units') or []):
        return   # the unit itself did not build; its problem is already reported
    gen_variant = f'{key}_general'
    if not any(r.get('variant_name') == gen_variant for r in all_rows.get('variants') or []):
        raise uc.Problem(f"{key}: the general's own model was not made, so the campaign map figure cannot wear it")
    led = [r for pool in (ch_over, all_rows) for r in pool.get(JUNC) or [] if r.get('commanded_unit') == key]
    if not led:
        warns.append(f"{key}: no general leads this unit in the campaign, so there is no map figure to dress; tick a "
                     "general type in section 6 (Campaign) or give a new general type this unit as a bodyguard")
        return
    art_copies = copies   # the shared general_art.ArtSetCopies (merge with general2)
    copies, uni_map, notes, anim_sets = {}, {}, [], {}
    elder = {'variant': general_elder.built(all_rows, key), 'looks': 0}   # round 6 (separate AI "polish")
    fit = _fitter(files, art_files, all_rows, key, notes, warns)   # round 9 (separate AI "s2fit")
    for r in led:
        old = r.get('art_set') or ''
        if old not in copies:
            copies[old] = _copy_set(key, old, gen_variant, all_rows, warns, art_copies, unif, used_unif, uni_map, anim_sets,
                                    elder, fit)
        if copies[old]:
            r['art_set'] = copies[old]
        if r.get('equipped_mount_type'):
            warns.append(f"{key}: with {r['equipped_mount_type']} the general rides on the campaign map; the mount "
                         "and rider stay as CA made them (not yet covered)")
    made = [v for v in copies.values() if v]
    if not made:
        return
    notes.append(f"Campaign map figure: the general wears the own model on the map ({len(led)} equipment combinations, "
                 f"{len(made)} art set{'s' if len(made) != 1 else ''} copied: {', '.join(made)}; "
                 f"{len(uni_map)} map uniform{'s' if len(uni_map) != 1 else ''} -> {gen_variant}"
                 + (f", the elder ones -> {elder['variant']}" if elder['variant'] and elder['looks'] else '') + ")")
    for name, n in sorted(anim_sets.items()):
        skel, what = set_skeleton(files, name)
        notes.append(f"map animations: CA's set {name} ({what}) for {n} look{'s' if n != 1 else ''}")
        if fit is not None and fit.done(name):
            continue   # round 9 (separate AI "s2fit"): the looks on it wear a model fitted to its skeleton
        if (skel and skel not in SKELETONS_OK) or (not skel and 'hu1s2' in name):
            warns.append(f"{key}: on the campaign map the general moves with {name}"
                         f"{' on ' + skel if skel else ''}, made for the legendary lords' bigger skeleton; your model "
                         "is made on the normal one and may look stretched there. Copy a generic general instead.")
    # round 6 (separate AI "polish"): what old generals wear, in plain words
    if elder['variant'] and elder['looks']:
        age = (f"old generals ({elder['looks']} elder look{'s' if elder['looks'] != 1 else ''}) wear your elder model "
               f"({elder['variant']}); ")
    elif elder['variant']:
        age = "CA's looks for this general have no elder figure, so your elder model is not used; "
        warns.append(f"{key}: the elder model is not used: none of the general's campaign looks is an old one")
    elif elder['looks']:
        age = (f"old generals ({elder['looks']} elder look{'s' if elder['looks'] != 1 else ''}) wear the same model as "
               "young ones (to dress them older, give an elder model folder under 'Also on the campaign map'); ")
    else:
        age = "every look wears the same model; "
    notes.append(age[0].upper() + age[1:]
                 + ("portraits and cards: the unit's (D8 P3), the same at every age. " if general_art.wanted(u)
                    else "portraits stay CA's. ")
                 + "Not yet seen in game.")
    _note_to(logs, key, notes)


class _Fitter:
    """Round 9 (separate AI "s2fit", s2fit.py): which variant a map look wears for its campaign set's skeleton. A set on
    humanoid01s2 (the legendary lords') gets a twin of the general's variant fitted to it; a set on the soldier skeleton,
    when the general's battle look is the fitted one (a chariot general), gets a twin back on the model as made."""

    def __init__(self, files, art_files, all_rows, key, notes, warns):
        self.files, self.art_files, self.all_rows, self.key = files, art_files, all_rows, key
        self.notes, self.warns = notes, warns
        self.skel, self.fitted = {}, set()

    def done(self, set_name):
        return set_name in self.fitted

    def __call__(self, wear, set_name):
        import s2fit
        if not set_name or set_name in EMPTY:
            return wear
        if set_name not in self.skel:
            self.skel[set_name] = set_skeleton(self.files, set_name)[0]
        skel = self.skel[set_name]
        if not skel and 'hu1s2' in set_name.lower():
            skel = s2fit.BIG
        try:
            name, note = s2fit.twin(self.files, self.art_files, self.all_rows, wear, skel)
        except s2fit.Unfit as e:
            self.warns.append(f"{self.key}: the map figure on {set_name} keeps the model as made ({e})")
            return wear
        if note:
            self.notes.append(note[0].upper() + note[1:])
        if skel == s2fit.BIG:
            self.fitted.add(set_name)
        return name


def _fitter(files, art_files, all_rows, key, notes, warns):
    return None if art_files is None else _Fitter(files, art_files, all_rows, key, notes, warns)


def _copy_set(key, old, gen_variant, all_rows, warns, art_copies, unif, used_unif, uni_map, anim_sets, elder=None,
              fit=None):
    """New art set id for the unit's copy of CA's art set `old`, with its arts, uniforms and campaign rows; None when
    CA's set gives nothing to dress (a warning says why). The copy itself (set row, looks under fresh ids, campaign
    rows) comes from the shared general_art.ArtSetCopies (merge with general2): if the portrait and card tick made it
    first, its looks get the map uniform here too."""
    new, looks = art_copies.get(key, old)
    if new is None:
        if looks == 'missing':
            warns.append(f"{key}: art set '{old}' is not in the game's campaign_character_art_sets; its map figure stays CA's")
        else:
            warns.append(f"{key}: art set {old} has no looks (campaign_character_arts); its map figure stays CA's")
        return None
    bare = 0
    for r, row in looks:
        ca_u = r.get('uniform') or ''
        if ca_u in EMPTY:
            bare += 1
        elif ca_u not in unif:
            warns.append(f"{key}: CA's map uniform {ca_u} is not in agent_uniforms; that look stays CA's")
        else:
            old_look = general_elder.is_elder(r, unif[ca_u])   # round 6 (separate AI "polish"): CA's elder look
            if elder is not None and old_look:
                elder['looks'] += 1
            wear = (elder or {}).get('variant') if old_look and (elder or {}).get('variant') else gen_variant
            if fit is not None:   # round 9 (separate AI "s2fit"): the model fitted to the look's map set skeleton
                wear = fit(wear, r.get('land_animation'))
            um = ca_u if wear in (gen_variant, (elder or {}).get('variant')) else (ca_u, wear)
            if um not in uni_map:
                uni_map[um] = _fresh(f'{key}_map_{len(uni_map) + 1}', used_unif)
                ur = dict(unif[ca_u], uniform_name=uni_map[um], filename=wear)
                for f in ('battle_filename', 'campaign_porthole_filename'):
                    if ur.get(f) not in EMPTY:
                        ur[f] = wear
                all_rows[UNIF].append(ur)
            row['uniform'] = uni_map[um]
        if r.get('land_animation') not in EMPTY:
            anim_sets[r['land_animation']] = anim_sets.get(r['land_animation'], 0) + 1
    if bare:
        warns.append(f"{key}: {bare} of art set {old}'s {len(looks)} looks have no map uniform in CA's data; those "
                     "stay as CA made them")
    return new
