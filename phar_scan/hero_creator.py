"""Heroes and generals (roadmap D8): P0 the general himself wears the unit's own model; P1 groundwork (portrait
check); P2 one hero figure without bodyguards (custom battles, experimental; make_single at the end).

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


def apply(gdb, u, rows, log, warns, files=None, art_files=None):
    """After unit_art.build(): give the general the unit's own model. Changes `rows` (the unit's new table rows).
    Returns {pack path: bytes} to add: the general's look fitted to the bigger general skeleton when his table is on it
    (round 9, separate AI "s2fit"; needs `files` and `art_files`, else the old warning)."""
    who = wearer(u)
    key = u['key']
    if who not in WEARERS:
        raise uc.Problem(f"{key}: who wears the model must be one of {', '.join(WEARERS)}, not '{who}'")
    if who == 'bodyguards':
        return {}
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
        if log.get('mounted_general'):   # round 8 (separate AI "mountedgen"): general_mounted.apply dressed him
            return {}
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
        # round 9 (separate AI "s2fit", s2fit.py): his look gets a copy of the model fitted to the bigger skeleton
        if files is not None and art_files is not None:
            import s2fit
            try:
                made, note = s2fit.general_look(files, art_files, v, pers_key, who=f"the general {pers['key']}")
                notes.append(note)
                return made
            except s2fit.Unfit as e:
                why = f" ({e})"
        else:
            why = ''
        warns.append(f"{key}: the general {pers['key']} moves on the legendary lords' bigger skeleton ({BIG}, "
                     f"animations {anim}); a model made on the normal soldier skeleton may look stretched{why}. "
                     "Copy a generic general instead, or let the bodyguards wear it.")
    return {}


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
    # The editor now calls unit_portrait.build() instead (D8 P1, separate AI "portrait"), which copies or renders the
    # portrait and warns only when neither works; this check stays for test_hero.py and older callers.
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


# ---------------------------------------------------------------- one figure (D8 P2, experimental)
# Pharaoh ships no playable one-figure unit. Troy's 204 heroes still in its database are one figure (main_units.num_men
# 1, land_units.officers 'A_blank_record'), and so is CA's own Pharaoh test unit phar_mer_hero_egy_setnakhte_test:
# one figure with 15 + 9,940 hit points, where Setnakhte's 90-man general unit has 90 x (10 + 100) = 9,900. So the
# rule here: the one figure gets the copied unit's hit points all together.
BLANK_OFFICERS = 'A_blank_record'


def _int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def single_wanted(u):
    return bool((u.get('hero') or {}).get('single'))


def make_single(gdb, u, rows, log, warns):
    """The copied general as one figure: the general alone, no bodyguards (custom battles). After apply()."""
    if not single_wanted(u):
        return
    key = u['key']
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    src = mu.get(u.get('clone_from')) or {}
    if src.get('caste') != 'lord':
        raise uc.Problem(f"{key}: only a copied general can become one hero figure; {u.get('clone_from')} is not a general's unit")
    if u.get('bodyguard_for'):
        raise uc.Problem(f"{key}: a one-figure hero is for custom battles only for now; untick it as a campaign bodyguard")
    lands = {r['key']: r for r in gdb.table('land_units')['rows']}
    src_land = lands.get(src.get('land_unit')) or {}
    if any(src_land.get(f) for f in ('mount', 'engine', 'articulated_record')):
        raise uc.Problem(f"{key}: {u['clone_from']} is a general on a chariot or a mount; only a general on foot can "
                         "become one hero figure for now")
    off, pers = officer_chain(gdb, src_land)
    if BLANK_OFFICERS not in gdb.keys_of('land_units_officers', 'key'):
        raise uc.Problem(f"{key}: the game has no '{BLANK_OFFICERS}' officers record to leave the hero without officers")
    ents = {r['key']: r for r in gdb.table('battle_entities')['rows']}
    entity = pers.get('battle_entity') or ''
    if entity not in ents:
        raise uc.Problem(f"{key}: the general's figure entity '{entity}' is not in the game's battle_entities table")
    main = _one(rows, 'main_units', 'unit', key)
    land = _one(rows, 'land_units', 'key', key)
    if main is None or land is None:
        raise uc.Problem(f"{key}: the copied unit's rows are missing")
    if land.get('man_entity') != src_land.get('man_entity'):
        warns.append(f"{key}: the soldiers' own stat changes (speed, mass...) don't carry over to the one hero figure, "
                     "who uses the general's own figure")
    men = _int(src.get('num_men'))
    total = men * (_int((ents.get(src_land.get('man_entity')) or {}).get('hit_points')) + _int(src_land.get('bonus_hit_points')))
    own_hp = _int(ents[entity].get('hit_points'))
    bonus = max(0, total - own_hp)
    asked = _int((u.get('set') or {}).get('land_units.bonus_hit_points'), None)
    if asked is not None:
        bonus = asked   # the user's own number wins

    own_general = _one(rows, 'variants', 'variant_name', f'{key}_general')
    variant = own_general['variant_name'] if own_general else pers.get('variant')
    main['num_men'] = '1' if isinstance(main.get('num_men'), str) else 1
    land['officers'] = BLANK_OFFICERS
    land['man_entity'] = entity
    if pers.get('man_animations_table'):
        land['man_animation'] = pers['man_animations_table']
    land['bonus_hit_points'] = str(bonus) if isinstance(land.get('bonus_hit_points'), str) else bonus
    for r in rows.get('unit_variants', []):
        if r.get('unit') == key:
            r['variant'] = variant
    # the general's own copied officer chain (apply()) is not needed by a unit without officers
    for t, col, k in (('land_units_officers', 'key', key), ('battle_personalities', 'key', f'{key}_general')):
        if rows.get(t):
            rows[t] = [r for r in rows[t] if r.get(col) != k]
            if not rows[t]:
                del rows[t]
    if (u.get('set') or {}).get('main_units.num_men') not in (None, 1, '1'):
        warns.append(f"{key}: Men is 1 for a one-figure hero; the number given was not used")
    log.setdefault('notes', []).append(
        f"One hero figure, no bodyguards (custom battles, experimental): {pers['key']}'s figure {entity}, "
        f"{own_hp + bonus} hit points ({own_hp} + {bonus}; the copied {men} men had {total} together), "
        f"animations {land.get('man_animation')}, look {variant}")
    warns.append(f"{key}: a one-figure hero is how Troy made its heroes; Pharaoh only has a test one of CA's. "
                 "Not yet seen in game: check it in a custom battle before relying on it.")
