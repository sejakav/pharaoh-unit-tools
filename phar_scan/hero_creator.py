"""Heroes and generals (roadmap D8), part P0: the general himself wears the unit's own model.

Written 8 Dec 2026 by a separate AI (Claude, builder "d8"), not by this toolkit's author. Design: docs/designs/d8.md.
Untested in game.

How Pharaoh draws a general (measured on the Assembly Kit's tables): a general's unit is his bodyguard unit
(main_units.caste 'lord', 90 men in 1,470 of 1,666 cases). The general is the unit's officer:
  land_units.officers -> land_units_officers.key, whose officer_1 -> battle_personalities.key,
  whose `variant` -> variants.variant_name -> the .variantmeshdefinition he wears (CA's `*_bodyguard_hero_*`).
The bodyguards wear the unit's unit_variants variant. unit_art.build() puts the user's model on that one, so without
this module the bodyguards get the model and the general stays CA's.

Spec field on a copied general unit, inside its "art":
  "art": {"folder": ..., "mode": ..., "wearer": "general" | "bodyguards" | "both"}
"general": the general wears the model; the bodyguards keep the copied unit's look.
"both": everyone wears it. "bodyguards", or no wearer: as before this module (nothing changes here), so packs
made from older specs build the same. The page sets "general" when a general's unit gets its own model.

The build adds, all under the unit's own key (nothing of CA's is changed):
  land_units_officers  <key>          copy of the copied unit's officers row, officer_1 -> <key>_general
  battle_personalities <key>_general  copy of CA's officer_1 personality, variant -> <key>_general
  variants             <key>_general  the general's CA variants row (his scale, 1.05 for 3,500 of 3,714) wearing
                                      the unit's own .variantmeshdefinition (from unit_art)
and points the unit's land_units.officers at <key>.
"""
import unit_creator as uc

WEARERS = ('general', 'bodyguards', 'both')
# Legendary lords' bigger skeleton: a model rigged on humanoid01s would be stretched on it (design section 2).
BIG = 'humanoid01s2'


def wearer(u):
    """Who wears the unit's own model: 'general', 'bodyguards' or 'both' ('bodyguards' when not said)."""
    return ((u.get('art') or {}).get('wearer') or 'bodyguards') if u.get('art') else 'bodyguards'


def wanted(u):
    """Does this unit spec ask for the general to wear the model?"""
    return wearer(u) in ('general', 'both')


def _one(rows, t, col, val):
    return next((r for r in rows.get(t, []) if r.get(col) == val), None)


def officer_chain(gdb, land_row):
    """(officers row, battle_personalities row) of the general inside a copied general's land_units row."""
    off_key = land_row.get('officers') or ''
    off = next((r for r in gdb.table('land_units_officers')['rows'] if r.get('key') == off_key), None)
    if off is None or not off.get('officer_1'):
        raise uc.Problem(f"{land_row.get('key')}: the copied unit has no general figure (officers '{off_key}'), "
                         "so there is nobody to wear the model; choose who wears it: the bodyguards")
    pers = next((r for r in gdb.table('battle_personalities')['rows'] if r.get('key') == off['officer_1']), None)
    if pers is None:
        raise uc.Problem(f"{land_row.get('key')}: the general figure {off['officer_1']} is not in the game's "
                         "battle_personalities table")
    return off, pers


def apply(gdb, u, rows, log, warns):
    """After unit_art.build(): give the general the unit's own model. Changes `rows` (the unit's new table rows)."""
    who = wearer(u)
    key = u['key']
    if who not in WEARERS:
        raise uc.Problem(f"{key}: who wears the model must be one of {', '.join(WEARERS)}, not '{who}'")
    if who == 'bodyguards':
        return
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    src = mu.get(u.get('clone_from')) or {}
    if src.get('caste') != 'lord':
        raise uc.Problem(f"{key}: only a copied general has a general figure to wear the model; "
                         f"{u.get('clone_from')} is not a general's unit")
    land = _one(rows, 'land_units', 'key', key)
    mine = [r for r in rows.get('unit_variants', []) if r.get('unit') == key]
    own_v = _one(rows, 'variants', 'variant_name', key)
    if land is None or not mine or own_v is None:
        raise uc.Problem(f"{key}: the unit's own model was not made, so the general cannot wear it")
    if any(land.get(f) for f in ('mount', 'engine', 'articulated_record')):
        raise uc.Problem(f"{key}: {u.get('clone_from')} is a general on a chariot or a mount; only a general on foot "
                         "can wear the own model for now (or let the bodyguards wear it)")
    off, pers = officer_chain(gdb, land)

    off_key, pers_key = key, f'{key}_general'
    if off_key in gdb.keys_of('land_units_officers', 'key'):
        raise uc.Problem(f"{key}: the game already has an officers record called {off_key}; give the unit another key")
    if pers_key in gdb.keys_of('battle_personalities', 'key'):
        raise uc.Problem(f"{key}: the game already has a battle personality called {pers_key}; give the unit another key")
    if pers_key in gdb.keys_of('variants', 'variant_name') or _one(rows, 'variants', 'variant_name', pers_key):
        raise uc.Problem(f"{key}: the game already has a variant called {pers_key}; give the unit another key")

    variants = {r['variant_name']: r for r in gdb.table('variants')['rows']}
    gen_v = variants.get(pers.get('variant'))
    v = dict(gen_v or own_v)   # the general's own scale; the user's model and far-away stand-in
    v.update(variant_name=pers_key, variant_filename=own_v['variant_filename'],
             low_poly_filename=own_v.get('low_poly_filename', ''))
    if 'super_low_poly_filename' in own_v:
        v['super_low_poly_filename'] = own_v.get('super_low_poly_filename', '')
    rows.setdefault('variants', []).append(v)
    rows.setdefault('battle_personalities', []).append(dict(pers, key=pers_key, variant=pers_key))
    rows.setdefault('land_units_officers', []).append(dict(off, key=off_key, officer_1=pers_key))
    land['officers'] = off_key

    notes = log.setdefault('notes', [])
    if who == 'general':
        src_v = next((r.get('variant') for r in gdb.table('unit_variants')['rows'] if r.get('unit') == u['clone_from']), None)
        for r in mine:
            r['variant'] = src_v or r['variant']
        notes.append(f"The general wears the own model (figure {pers['key']} copied as {pers_key}); "
                     f"his bodyguards keep {u['clone_from']}'s look")
    else:
        notes.append(f"The general and his bodyguards wear the own model (figure {pers['key']} copied as {pers_key})")
    if gen_v is not None and gen_v.get('scale') not in (None, '', own_v.get('scale')):
        notes.append(f"the general is drawn at CA's general scale {float(gen_v['scale']):.2f}")

    anim = pers.get('man_animations_table') or ''
    skel = next((r.get('skeleton') for r in gdb.table('battle_animations_table')['rows'] if r.get('key') == anim), None)
    if skel == BIG:
        warns.append(f"{key}: the general {pers['key']} moves on the legendary lords' bigger skeleton ({BIG}, "
                     f"animations {anim}); a model made on the normal soldier skeleton may look stretched. "
                     "Copy a generic general instead, or let the bodyguards wear it.")


# ---------------------------------------------------------------- portraits (D8 P1 groundwork)
# Every one of the game's 62 general cards has ui/units/portholes/<card>.png and minspec_portholes/<card>.png
# (48 also portholes/large/); no regular unit's card has any (measured on the game's file index). The pixel sizes
# could not be read where this was written, so the build reads them from CA's files on the user's PC and says them.
PORTRAITS = ('portholes', 'portholes/large', 'minspec_portholes')


def portrait_path(folder, card):
    return f'ui/units/{folder}/{card}.png'


_SIZES = {}   # card -> sizes; the editor checks on every edit, and CA's portraits are up to 3 MB each


def portrait_sizes(files, card):
    """{folder: (width, height)} of the game's portrait files for a card (folders it has no file in are left out)."""
    import unit_card
    if card in _SIZES:
        return _SIZES[card]
    out = _SIZES[card] = {}
    for folder in PORTRAITS:
        p = portrait_path(folder, card)
        if card and files.exists(p):
            size = unit_card.png_size(files.read(p)[:24])
            if size:
                out[folder] = size
    return out


def portrait_check(gdb, files, u, rows, log, warns):
    """After the unit card is settled (unit_card.build): a general whose card has no portrait gets a warning, and
    the note says CA's portrait sizes for the copied general's card (what part P1 will render). Never blocks."""
    import unit_card
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    src = mu.get(u.get('clone_from')) or {}
    if src.get('caste') != 'lord':
        return
    mine = next((r for r in rows.get('unit_variants', []) if r.get('unit') == u['key']), None)
    card = ((mine or {}).get('unit_card') or '').lower()
    src_card = unit_card.source_card(gdb, u['clone_from'], src.get('land_unit'))
    sizes = portrait_sizes(files, src_card)
    if sizes:
        log.setdefault('notes', []).append(f"portraits of {src_card}: " + ', '.join(
            f'{f} {w}x{h}' for f, (w, h) in sizes.items()))
    if card and not any(files.exists(portrait_path(f, card)) for f in PORTRAITS):
        warns.append(f"{u['key']}: its card {card} has no general's portrait (ui/units/portholes/{card}.png); every "
                     "general card of the game has one, so the general's portrait may show empty. Portraits for "
                     "own cards come in a later part; a card picked from the game's general cards has them.")
