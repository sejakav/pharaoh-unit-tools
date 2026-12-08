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
Where a campaign general leads the unit (after every unit and general type is built, apply_all): the junction rows
commanding it (section 6's bodyguard_for overrides, and new general types whose bodyguard swap names it) get the
unit's own copy of their art set: CA's row (or the new general type's copy) under the id <art set>_<unit key> with
main_unit = the unit, its campaign_character_arts rows with fresh ids and its campaign junction rows. The copied looks
get `portrait` / `card` = the unit's card name (whose card and portrait files unit_card.py and unit_portrait.py already
put in the pack). Animations and voice stay CA's; the map figure (uniform) too, unless D9's "Also on the campaign map"
(unit_campaign_figure.py) is ticked as well.

ArtSetCopies makes that copy once per (art set, unit) for the whole build and is shared with unit_campaign_figure.py
(merge of build/general2 with build/d9): with both ticks the same copied looks get the user's pictures and the map
uniform, and each tick alone builds as it did on its own.
"""
import collections

import hero_creator as hero
import unit_card
import unit_creator as uc

JUNC = 'equipped_ancillaries_to_commanded_unit_junctions'
SETS = 'campaign_character_art_sets'
ARTS = 'campaign_character_arts'
SET_CAMP = 'campaign_character_art_set_campaign_junctions'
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


class ArtSetCopies:
    """The units' own copies of campaign art sets for one build: one per (art set, unit), whoever asks first
    (unit_campaign_figure.py for the map uniform, apply_all here for the portrait and card). Ids and seeds are the ones
    unit_campaign_figure.py used before the merge, so a map-figure build alone gives the same rows as before."""

    def __init__(self, gdb, all_rows):
        self.gdb, self.all_rows = gdb, all_rows
        self.made = {}     # (unit key, art set) -> the copy's id
        self.owner = {}    # copy id -> unit key
        self.looks = {}    # copy id -> [(source look, copied look)]
        self.loaded = False

    def load(self):
        """Read the game's art tables (and this mod's new rows). May raise when a table cannot be decoded."""
        if self.loaded:
            return
        rows = lambda t: list(self.gdb.table(t)['rows']) + list(self.all_rows.get(t) or [])   # noqa: E731
        self.sets = {r['art_set_id']: r for r in rows(SETS)}
        self.arts = rows(ARTS)
        self.set_camp = rows(SET_CAMP)
        self.used_sets = set(self.sets)
        self.used_ids = {r.get('id') for r in self.arts}
        self.used_keys = {r.get('key') for r in self.set_camp}
        self.loaded = True

    def get(self, key, art_set):
        """(copy id, [(source look, copied look)]) of the unit's own copy of `art_set`, made on the first ask;
        (None, 'missing' | 'empty') when the set is not there or has no looks. A set that already is the unit's copy
        is returned as it is."""
        self.load()
        if self.owner.get(art_set) == key:
            return art_set, self.looks[art_set]
        if (key, art_set) in self.made:
            new = self.made[(key, art_set)]
            return new, self.looks[new]
        src = self.sets.get(art_set)
        if src is None:
            return None, 'missing'
        looks = [r for r in self.arts if r.get('art_set_id') == art_set]
        if not looks:
            return None, 'empty'
        new = f'{art_set}_{key}'
        while new in self.used_sets:
            new += '_x'
        self.used_sets.add(new)
        self.all_rows.setdefault(SETS, []).append(dict(src, art_set_id=new, main_unit=key))
        pairs = []
        for r in looks:
            row = dict(r, art_set_id=new, id=uc.fresh_int(f"d9arts:{key}:{new}:{r.get('id')}", self.used_ids))
            self.all_rows.setdefault(ARTS, []).append(row)
            pairs.append((r, row))
        for r in self.set_camp:
            if r.get('art_set_id') == art_set:
                self.all_rows.setdefault(SET_CAMP, []).append(
                    dict(r, art_set_id=new, key=uc.fresh_int(f"d9setcamp:{new}:{r.get('key')}", self.used_keys)))
        self.made[(key, art_set)] = new
        self.owner[new] = key
        self.looks[new] = pairs
        return new, pairs


def _note_to(logs, key, lines):
    entry = next((x for x in logs if x.get('key') == key), None)
    if entry is None:
        logs.append({'key': f'Campaign portrait and card: {key}', 'copied': [], 'skipped': [], 'factions': [],
                     'own_copies': [], 'notes': list(lines)})
    else:
        entry.setdefault('notes', []).extend(lines)


def apply_all(gdb, files, units, all_rows, ch_over, logs, warns, copies=None):
    """After every unit and general type is built (and D9's map figure, which shares `copies`): wherever a general
    leads a ticked unit, his art set becomes the unit's copy showing its card and portrait.
    Returns (problems, {pack path: bytes})."""
    todo = [u for u in units or [] if u.get('kind') != 'change' and wanted(u)]
    files_out = {}
    if not todo:
        return [], files_out
    copies = copies or ArtSetCopies(gdb, all_rows)
    try:
        copies.load()
    except Exception as e:   # a table this editor cannot decode: say so instead of stopping the whole build
        return [f"campaign portrait and card: the game's campaign art tables could not be read ({e}); untick "
                "'Show this unit's portrait and card for its general in the campaign' to build without it"], files_out
    for u in todo:
        key = u.get('key') or ''
        if not any(r.get('unit') == key for r in all_rows.get('main_units') or []):
            continue   # the unit itself did not build; its problem is already reported
        led = [r for pool in (ch_over, all_rows) for r in pool.get(JUNC) or [] if r.get('commanded_unit') == key]
        if not led:
            unused_warnings([u], set(), warns)
            continue
        notes = []
        card = unit_card_name(u, all_rows)
        check_pictures(files, key, card, warns, notes)
        if not card:
            _note_to(logs, key, notes)
            continue
        done, forms, missing, sample = [], collections.Counter(), [], None
        elder_looks = 0   # round 6 (separate AI "polish"): CA's old-general looks get the same pictures
        for j in led:
            new, pairs = copies.get(key, j.get('art_set') or '')
            if not new:
                missing.append(j.get('art_set') or '(none)')
                continue
            j['art_set'] = new
            if new in done:
                continue
            done.append(new)
            for src, row in pairs:
                forms[_form(src.get('portrait'))] += 1
                elder_looks += any('_elder' in (src.get(f) or '').lower() for f in ('uniform', 'card', 'portrait'))
                row['portrait'], row['card'] = value_for(src.get('portrait'), card), value_for(src.get('card'), card)
                _path_file(files, row['portrait'], card, 'portrait', files_out, notes)
                _path_file(files, row['card'], card, 'card', files_out, notes)
                sample = sample or row
        if missing:
            warns.append(f"{key}: the art set{'s' if len(set(missing)) > 1 else ''} {', '.join(sorted(set(missing)))} "
                         "of the campaign general has no pictures to change, so he shows CA's there")
        if done:
            notes.append(f"campaign portrait and card: {len(done)} art set{'s' if len(done) > 1 else ''} "
                         f"({', '.join(done)}) show {card}"
                         + (f"; CA's art rows name their portrait as {', '.join(f'{k} ({n})' for k, n in forms.items())}"
                            if forms else '')
                         + (f", e.g. portrait '{sample.get('portrait')}', card '{sample.get('card')}'" if sample else '')
                         + ('' if (u.get('art') or {}).get('campaign_figure') else "; the campaign-map figure stays CA's")
                         + (f"; old generals ({elder_looks} elder look{'s' if elder_looks != 1 else ''}) show the same "
                            "portrait and card as young ones" if elder_looks else ''))
        _note_to(logs, key, notes)
    return [], files_out


def unused_warnings(units, used, warns):
    """Units asking for their campaign look that no campaign general leads."""
    for u in units:
        if u.get('kind') != 'change' and wanted(u) and u.get('key') not in used:
            warns.append(f"{u.get('key')}: its portrait and card are for the campaign, but no campaign general leads it: "
                         "tick a general type in section 6, or make a new general type with this unit as a bodyguard")
