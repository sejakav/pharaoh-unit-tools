"""The general's portrait and card in the campaign (roadmap D8 P3): a campaign general who leads a copied general unit
shows that unit's portrait and card instead of CA's.

Written 8 Dec 2026 by a separate AI (Claude, builder "general2"), not by this toolkit's author. Design:
docs/designs/general2.md (section 2), on top of docs/designs/d8.md (P3) and portrait.md (P1). Untested in game.

How the campaign picks a general's pictures (RPFM schema and general_creator.py): the general type and what he wears
pick a row of equipped_ancillaries_to_commanded_unit_junctions, which names his bodyguard unit (commanded_unit) and an
art set (art_set -> campaign_character_art_sets.art_set_id). The art set's rows in campaign_character_arts carry
`portrait` and `card` (free strings), `uniform` (the campaign-map figure) and more; `id` (I64) is that table's only key.
commanded_unit and art_set are not key fields of the junction table, so an override row may change both.

CA's campaign general pictures are per body and headgear (e.g. phar_main_bodyguard_hero_egy_gen_axe_medium_average_
body1_default), each name both in ui/units/icons* (the card) and ui/units/portholes* (the portrait): 3,125 portholes
against 62 battle unit cards (game file index). So `portrait` and `card` most likely hold that bare name; whether it is a
bare name or a path is read from CA's own row at build time and kept in the same form (and said in the build notes).

Spec, on a copied general unit:  "portrait": {"campaign": true}   (with or without "mode", see unit_portrait.py)
Where a campaign general gets the unit:
  - section 6 general types (bodyguard_for): their junction override rows get a new art set each;
  - a new general type (general_creator.clone_general) whose bodyguard swap names the unit: its copied art set is
    changed in place when only this unit uses it, else copied.
A new art set is CA's row under the id <CA set>_<unit key> with main_unit = the unit; its campaign_character_arts rows
are CA's with fresh ids and `portrait` / `card` = the unit's card name (whose card and portrait files unit_card.py and
unit_portrait.py already put in the pack). The campaign-map figure (uniform), animations and voice stay CA's (P4).
"""
import collections

import hero_creator as hero
import unit_card
import unit_creator as uc

JUNC = 'equipped_ancillaries_to_commanded_unit_junctions'
SETS = 'campaign_character_art_sets'
ARTS = 'campaign_character_arts'
# CA's general portrait sizes, measured on the user's PC on 8 Dec 2026 (9 files of
# phar_main_bodyguard_hero_egy_gen_axe_medium_average_body1_default, masks included)
CA_SIZES = {'portholes': (675, 1016), 'portholes/large': (1350, 2032), 'minspec_portholes': (568, 600)}
CARD_FOLDERS = tuple(unit_card.SIZES)   # icons, icons_medium, icons_big


def wanted(u):
    return bool((u.get('portrait') or {}).get('campaign'))


def unit_card_name(u, rows):
    mine = next((r for r in rows.get('unit_variants', []) if r.get('unit') == u.get('key')), None)
    return ((mine or {}).get('unit_card') or '').lower()


def value_for(ca_value, name):
    """Our portrait/card value in the same form as CA's: a bare name stays a bare name; a path keeps CA's folder and
    extension. CA's empty value stays empty."""
    v = (ca_value or '').strip()
    if not v:
        return ''
    v = v.replace('\\', '/')
    if '/' not in v:
        return name
    folder, base = v.rsplit('/', 1)
    ext = base[base.rfind('.'):] if '.' in base else ''
    return f'{folder}/{name}{ext}'


def _form(v):
    v = (v or '').strip()
    return 'empty' if not v else ('a path' if '/' in v or '\\' in v else 'a bare name')


def check_pictures(files, key, card, warns, notes):
    """Are the unit's card and portrait files there (in the pack being made or the game's)? Warnings when not."""
    if not card:
        warns.append(f"{key}: the unit has no card, so its general shows CA's pictures in the campaign")
        return
    if not any(files.exists(unit_card.card_path(f, card)) for f in CARD_FOLDERS):
        warns.append(f"{key}: its card {card} has no picture (ui/units/icons/{card}.png), so the general's card in the "
                     "campaign may show empty")
    have = [f for f in hero.PORTRAITS if files.exists(hero.portrait_path(f, card))]
    if not have:
        warns.append(f"{key}: its card {card} has no general's portrait (ui/units/portholes/{card}.png), so the general's "
                     "portrait in the campaign may show empty; choose a portrait in section 9")
        return
    odd = []
    for f in have:
        p = hero.portrait_path(f, card)
        if p not in (getattr(files, 'mine', None) or {}):
            continue   # one of the game's own portraits (a picked game card): CA's size, and up to 3 MB to read
        data = files.read(p)
        size = unit_card.png_size(data[:24]) if data else None   # b'': a check, the picture comes with the build
        if size and f in CA_SIZES and size != CA_SIZES[f]:
            odd.append(f'{f} {size[0]}x{size[1]} (CA {CA_SIZES[f][0]}x{CA_SIZES[f][1]})')
    if odd:
        notes.append(f"campaign portrait: {card} is not at CA's sizes: {', '.join(odd)}")


def _path_file(files, value, card, kind, out, notes):
    """A path value pointing outside the unit's own card and portrait files: put the unit's picture there too."""
    if '/' not in value:
        return
    target = value if value.lower().endswith('.png') else value + '.png'
    if files.exists(target) or target in out:
        return
    src = hero.portrait_path('portholes', card) if kind == 'portrait' else unit_card.card_path('icons', card)
    if files.exists(src):
        out[target] = files.read(src)
        notes.append(f"campaign {kind}: CA's art names a path, so {src} is also written as {target} (size not checked)")


def _repoint(gdb, files, key, card, jrows, all_jrows, own_sets, own_arts, used_sets, log, warns):
    """Point the junction rows `jrows` (all commanding `key`) at art sets that show the unit's card and portrait.
    own_sets / own_arts: art sets and arts this mod already makes (a new general type's), changed in place when only
    this unit uses them. Returns ({table: [new rows]}, {pack path: bytes})."""
    notes = log.setdefault('notes', [])
    ca_sets = {r['art_set_id']: r for r in gdb.table(SETS)['rows']}
    ca_arts = collections.defaultdict(list)
    for r in gdb.table(ARTS)['rows']:
        ca_arts[r['art_set_id']].append(r)
    mine_arts = collections.defaultdict(list)
    for r in own_arts:
        mine_arts[r['art_set_id']].append(r)
    used_ids = set(gdb.keys_of(ARTS, 'id')) | {r.get('id') for r in own_arts}
    new = collections.defaultdict(list)
    files_out = {}
    done, forms, missing = {}, collections.Counter(), []
    for j in jrows:
        a = j.get('art_set') or ''
        if a in done:
            j['art_set'] = done[a]
            continue
        others = [r for r in all_jrows if r.get('art_set') == a and r.get('commanded_unit') != key]
        if a in own_sets and not others:   # this mod's own art set, used by this unit only: change it in place
            own_sets[a]['main_unit'] = key
            arts = mine_arts.get(a, [])
            for r in arts:
                forms[_form(r.get('portrait'))] += 1
                r['portrait'], r['card'] = value_for(r.get('portrait'), card), value_for(r.get('card'), card)
                _path_file(files, r['portrait'], card, 'portrait', files_out, notes)
                _path_file(files, r['card'], card, 'card', files_out, notes)
            done[a] = a
            if not arts:
                missing.append(a)
            continue
        src = own_sets.get(a) or ca_sets.get(a)
        if src is None:
            missing.append(a)
            done[a] = a
            continue
        nid = f'{a}_{key}'
        while nid in used_sets:
            nid += '_x'
        used_sets.add(nid)
        new[SETS].append(dict(src, art_set_id=nid, main_unit=key))
        arts = mine_arts.get(a) if a in own_sets else ca_arts.get(a, [])
        for r in arts or []:
            forms[_form(r.get('portrait'))] += 1
            row = dict(r, art_set_id=nid, id=uc.fresh_int(f"camp_look:{key}:{nid}:{r.get('id')}", used_ids),
                       portrait=value_for(r.get('portrait'), card), card=value_for(r.get('card'), card))
            _path_file(files, row['portrait'], card, 'portrait', files_out, notes)
            _path_file(files, row['card'], card, 'card', files_out, notes)
            new[ARTS].append(row)
        if not arts:
            missing.append(a)
        done[a] = nid
        j['art_set'] = nid
    if missing:
        warns.append(f"{key}: the art set{'s' if len(missing) > 1 else ''} {', '.join(sorted(set(missing)))} "
                     "of the campaign general has no pictures to change, so he shows CA's there")
    if done:
        sample = next((r for r in list(new.get(ARTS, [])) + own_arts if r.get('art_set_id') in done.values()), None)
        notes.append(f"campaign portrait and card: {len(done)} art set{'s' if len(done) > 1 else ''} "
                     f"({', '.join(sorted(set(done.values())))}) show {card}"
                     + (f"; CA's art rows name their portrait as {', '.join(f'{k} ({n})' for k, n in forms.items())}"
                        if forms else '')
                     + (f", e.g. portrait '{sample.get('portrait')}', card '{sample.get('card')}'" if sample else '')
                     + "; the campaign-map figure stays CA's")
    return new, files_out


def for_bodyguard(gdb, files, u, rows, jrows, log, warns):
    """Section 6 (bodyguard_for): after general_creator.bodyguard_rows. Points those override rows at new art sets
    showing the unit's pictures; the new art rows go into `rows`. Returns {pack path: bytes}."""
    if not wanted(u) or not jrows:
        return {}
    key = u['key']
    card = unit_card_name(u, rows)
    notes = log.setdefault('notes', [])
    check_pictures(files, key, card, warns, notes)
    if not card:
        return {}
    used_sets = set(gdb.keys_of(SETS, 'art_set_id')) | {r.get('art_set_id') for r in rows.get(SETS, [])}
    new, out = _repoint(gdb, files, key, card, jrows, jrows, {}, [], used_sets, log, warns)
    for t, rs in new.items():
        rows.setdefault(t, []).extend(rs)
    return out


def for_general_type(gdb, files, out_rows, looks, log, warns):
    """A new general type (general_creator.clone_general's rows, changed here): where its bodyguard is one of this
    mod's units asking for its campaign look, its general shows that unit's pictures. looks: {unit key: card name}.
    Returns ({unit key, ...} that got it, {pack path: bytes})."""
    jall = out_rows.get(JUNC) or []
    got, files_out = set(), {}
    by_unit = collections.defaultdict(list)
    for j in jall:
        if j.get('commanded_unit') in looks:
            by_unit[j['commanded_unit']].append(j)
    if not by_unit:
        return got, files_out
    own_sets = {r['art_set_id']: r for r in out_rows.get(SETS, [])}
    used_sets = set(gdb.keys_of(SETS, 'art_set_id')) | set(own_sets)
    for key, jrows in by_unit.items():
        card = looks[key]
        check_pictures(files, key, card, warns, log.setdefault('notes', []))
        if not card:
            continue
        new, out = _repoint(gdb, files, key, card, jrows, jall, own_sets, list(out_rows.get(ARTS, [])), used_sets,
                            log, warns)
        for t, rs in new.items():
            out_rows[t] = list(out_rows.get(t, [])) + rs
        files_out.update(out)
        got.add(key)
    return got, files_out


def unused_warnings(units, used, warns):
    """Units asking for their campaign look that no campaign general leads."""
    for u in units:
        if u.get('kind') != 'change' and wanted(u) and u.get('key') not in used:
            warns.append(f"{u.get('key')}: its portrait and card are for the campaign, but no campaign general leads it: "
                         "tick a general type in section 6, or make a new general type with this unit as a bodyguard")
