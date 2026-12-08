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


def read_cam_bin(b):
    """{'version', 'name', 'skeleton', 'statuses': [{'name', <list>: [[values...]]}], 'strings'} of a campaign set."""
    try:
        ver, str_at = struct.unpack_from('<ii', b, 0)
        if ver != 3:
            raise uc.Problem(f'campaign animation set: version {ver}, this editor knows version 3')
        n, i, strings = struct.unpack_from('<i', b, str_at)[0], str_at + 4, []
        for _ in range(n):
            ln = struct.unpack_from('<h', b, i)[0]
            strings.append(b[i + 2:i + 2 + ln].decode('utf-8', 'replace')); i += 2 + ln
        skel_i, self_i, _one, count = struct.unpack_from('<iiii', b, 8)
        i, statuses = 24, []
        for _ in range(count):
            st = {'name': strings[struct.unpack_from('<i', b, i)[0]]}; i += 4
            for lst in (GLOBAL_LISTS if st['name'] == 'global' else STATUS_LISTS):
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
        for lst in (GLOBAL_LISTS if st['name'] == 'global' else STATUS_LISTS):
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


def apply_all(gdb, files, units, all_rows, ch_over, logs, warns):
    """After every unit and general type is built: give each ticked general's map figure the own model.
    Adds rows to all_rows, re-points the unit's junction rows (in ch_over and all_rows). Returns the problems."""
    probs = []
    todo = [u for u in units or [] if wanted(u)]
    if not todo:
        return probs
    try:   # the game's campaign tables, read only when a unit asks (agent_uniforms is new to this editor)
        sets = {r['art_set_id']: r for r in _rows(gdb, all_rows, SETS)}
        arts = _rows(gdb, all_rows, ARTS)
        unif = {r['uniform_name']: r for r in _rows(gdb, all_rows, UNIF)}
        set_camp = _rows(gdb, all_rows, SET_CAMP)
    except Exception as e:   # a table this editor cannot decode: say so instead of stopping the whole build
        return [f"campaign map figure: the game's campaign art tables could not be read ({e}); untick "
                "'Also on the campaign map' to build without it"]
    used_sets, used_unif = set(sets), set(unif)
    used_ids = {r.get('id') for r in arts}
    used_keys = {r.get('key') for r in set_camp}
    for u in todo:
        key = u.get('key') or ''
        try:
            _one_unit(gdb, files, u, key, all_rows, ch_over, logs, warns, sets, arts, unif, set_camp,
                      used_sets, used_unif, used_ids, used_keys)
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


def _one_unit(gdb, files, u, key, all_rows, ch_over, logs, warns, sets, arts, unif, set_camp,
              used_sets, used_unif, used_ids, used_keys):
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
    copies, uni_map, notes, anim_sets = {}, {}, [], {}
    for r in led:
        old = r.get('art_set') or ''
        if old not in copies:
            copies[old] = _copy_set(key, old, gen_variant, all_rows, warns, sets, arts, unif, set_camp, used_sets,
                                    used_unif, used_ids, used_keys, uni_map, anim_sets)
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
                 f"{len(uni_map)} map uniform{'s' if len(uni_map) != 1 else ''} -> {gen_variant})")
    for name, n in sorted(anim_sets.items()):
        skel, what = set_skeleton(files, name)
        notes.append(f"map animations: CA's set {name} ({what}) for {n} look{'s' if n != 1 else ''}")
        if (skel and skel not in SKELETONS_OK) or (not skel and 'hu1s2' in name):
            warns.append(f"{key}: on the campaign map the general moves with {name}"
                         f"{' on ' + skel if skel else ''}, made for the legendary lords' bigger skeleton; your model "
                         "is made on the normal one and may look stretched there. Copy a generic general instead.")
    notes.append("Old generals look like young ones on the map (your model has no elder version); portraits stay CA's. "
                 "Not yet seen in game.")
    _note_to(logs, key, notes)


def _copy_set(key, old, gen_variant, all_rows, warns, sets, arts, unif, set_camp, used_sets, used_unif, used_ids,
              used_keys, uni_map, anim_sets):
    """New art set id for the unit's copy of CA's art set `old`, with its arts, uniforms and campaign rows; None when
    CA's set gives nothing to dress (a warning says why)."""
    src = sets.get(old)
    if src is None:
        warns.append(f"{key}: art set '{old}' is not in the game's campaign_character_art_sets; its map figure stays CA's")
        return None
    looks = [r for r in arts if r.get('art_set_id') == old]
    if not looks:
        warns.append(f"{key}: art set {old} has no looks (campaign_character_arts); its map figure stays CA's")
        return None
    new = _fresh(f'{old}_{key}', used_sets)
    all_rows[SETS].append(dict(src, art_set_id=new, main_unit=key))
    bare = 0
    for r in looks:
        row = dict(r, art_set_id=new, id=uc.fresh_int(f"d9arts:{key}:{new}:{r.get('id')}", used_ids))
        ca_u = r.get('uniform') or ''
        if ca_u in EMPTY:
            bare += 1
        elif ca_u not in unif:
            warns.append(f"{key}: CA's map uniform {ca_u} is not in agent_uniforms; that look stays CA's")
        else:
            if ca_u not in uni_map:
                uni_map[ca_u] = _fresh(f'{key}_map_{len(uni_map) + 1}', used_unif)
                ur = dict(unif[ca_u], uniform_name=uni_map[ca_u], filename=gen_variant)
                for f in ('battle_filename', 'campaign_porthole_filename'):
                    if ur.get(f) not in EMPTY:
                        ur[f] = gen_variant
                all_rows[UNIF].append(ur)
            row['uniform'] = uni_map[ca_u]
        if r.get('land_animation') not in EMPTY:
            anim_sets[r['land_animation']] = anim_sets.get(r['land_animation'], 0) + 1
        all_rows[ARTS].append(row)
    if bare:
        warns.append(f"{key}: {bare} of art set {old}'s {len(looks)} looks have no map uniform in CA's data; those "
                     "stay as CA made them")
    for r in set_camp:
        if r.get('art_set_id') == old:
            all_rows[SET_CAMP].append(dict(r, art_set_id=new, key=uc.fresh_int(f"d9setcamp:{new}:{r.get('key')}", used_keys)))
    return new
