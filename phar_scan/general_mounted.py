"""Generals on chariots and horses wear the unit's own model and take clips of their own (round 8).

Written 8 Dec 2026 by a separate AI (Claude, builder "mountedgen"), not by this toolkit's author. Design:
docs/designs/mountedgen.md, on top of d8.md (P0, the general on foot), general2.md (his own clips) and realdata.md
(where the general rides). Untested in game.

Measured on the Assembly Kit's tables: 96 of CA's 1,666 generals' units are chariots (56 men on 28 chariots, 72 on 36,
48 on 16), each with its own officers row whose officer_1 is the general (..._chariot_bowman / _spearman) and whose
additional_personalities is a crew group shared by several generals. The general's battle personality is shaped like a
crewman's: a crew table (hu1_wm_chariot01_sword_and_bow / _spear, hu1s2_* for legendary lords), a crew place
(rider_attachment_point, e.g. ap_crewposition_2 on the Hittite general's chariot) and his own look. He rides ONE chariot
in a crewman's place (realdata). Pharaoh has no general on a horse; Troy's 72 mounted heroes in its data are one
figure each (officers A_blank_record): the rider IS the unit's figure. Both horse shapes are covered:

  kind 'chariot'     engine set, an officer_1: the general rides one chariot in a crew place
  kind 'rider'       mount set, no engine, an officer_1: the general is the unit's officer on a horse
  kind 'own_figure'  mount set, no engine, no officer_1: the general is the unit's own figure (unit_art dresses him)
  kind 'foot'        everything else (hero_creator.apply, as before)

apply() runs just before hero_creator.apply. For 'chariot' and 'rider' generals whose wearer is the general (or both)
it copies the officer chain under the unit's key, crew-shaped:
  land_units_officers  <key>          CA's officers row, officer_1 -> <key>_general, CA's crew group KEPT (the crew
                                      keep their looks; round 9: unit_chariot.apply dresses the crew roles the spec
                                      names, and points this row's crew group at its copy)
  battle_personalities <key>_general  CA's general: his crew table or rider table, his crew place, his entity;
                                      variant -> <key>_general
  variants             <key>_general  his CA variant row (his scale) wearing a definition made from HIS CA look with
                                      the user's model (unit_chariot's crew way: he keeps the bow, quiver or spear)
and points the unit's land_units.officers at <key>. The chariot, the horses and their animations stay CA's.
hero_creator.apply then sees log['mounted_general'] and leaves the unit alone.
"""
import hero_creator as hero
import unit_art as ua
import unit_chariot as uchar
import unit_creator as uc
from assets import norm

KINDS = ('foot', 'chariot', 'rider', 'own_figure')
CREW_TABLE = 'chariot01_'   # CA's chariot crew tables (hu1_wm_chariot01_<x>, hu1s2_wm_chariot01_<x>)


def _one(rows, col, val):
    return next((r for r in rows if r.get(col) == val), None)


def _rows(gdb, t):
    return gdb.table(t)['rows']


def source(gdb, unit):
    """(main_units row, land_units row) of a game unit."""
    m = _one(_rows(gdb, 'main_units'), 'unit', unit) or {}
    return m, _one(_rows(gdb, 'land_units'), 'key', m.get('land_unit')) or {}


def kind_of(gdb, land):
    """'foot', 'chariot', 'rider' or 'own_figure' for a general's land_units row (see the module's notes)."""
    if not land.get('engine') and not land.get('mount'):
        return 'foot'
    off = _one(_rows(gdb, 'land_units_officers'), 'key', land.get('officers') or '')
    has_general = bool((off or {}).get('officer_1'))
    if land.get('engine'):
        return 'chariot' if has_general else 'foot'   # a chariot without a general figure: hero's plain problem
    return 'rider' if has_general else 'own_figure'


def kind(gdb, u):
    """kind_of() for a copied unit spec ('foot' when it is not a copied general)."""
    m, land = source(gdb, u.get('clone_from'))
    if m.get('caste') != 'lord':
        return 'foot'
    return kind_of(gdb, land)


def crew_table(table):
    return CREW_TABLE in (table or '').lower()


def seat(gdb, land, pers):
    """Plain words for where the general rides: 'in the archer's place (ap_crewposition_2) on one of the 16
    chariots', from his crew place and the crew group's roles (as unit_chariot.describe says it)."""
    at = (pers or {}).get('rider_attachment_point') or ''
    label = ''
    try:
        _off, group, roles, _missing = uchar.crew_chain(gdb, land)
        taken = set()
        for p in roles:
            short, lab, _w = uchar.role_name(p['key'], group, p.get('man_animations_table'), taken)
            taken.add(short)
            if at and p.get('rider_attachment_point') == at and not label:
                label = lab.lower()
    except uchar.Unreadable:
        pass
    n = land.get('num_engines')
    where = f"in the {label}'s place" if label else "in a crewman's place"
    return f"{where}{' (' + at + ')' if at else ''} on one of the {n} chariots" if n else f"{where}{' (' + at + ')' if at else ''}"


def general_table(gdb, land):
    """(general's battle personality row or a stand-in {'key': ...}, his animation table) for the editor's
    /api/anim/general: an own-figure general (Troy's one-figure riders) plays the unit's own table."""
    if kind_of(gdb, land) == 'own_figure':
        return {'key': land.get('key') or ''}, (land.get('man_animation') or '').lower()
    _off, pers = hero.officer_chain(gdb, land)
    return pers, (pers.get('man_animations_table') or '').lower()


def autofill(tables, files, table, clips):
    """His actions that take the user's clips (clips.json entries), by role, on his own table: a crew table the
    crewman's way (unit_crew_anim: stand, idles, the four shooting directions turned to CA's), any other table
    (a rider table seats them via unit_rider) the unit's way. ({slot: spec}, lines)."""
    import unit_anim as uanim
    if crew_table(table) and files is not None:
        import unit_crew_anim as ucrew
        return ucrew.autofill(tables, files, table, clips)
    return uanim.autofill(tables, table, clips)


def apply(gdb, files, u, rows, art_files, log, warns):
    """Before hero_creator.apply: a chariot or horse general wears the unit's own model. Changes `rows`; returns
    {pack path: bytes} (his model definition). Nothing happens for a general on foot or a spec without a wearer."""
    if not hero.wanted(u) or not u.get('art'):
        return {}
    key = u['key']
    m, src_land = source(gdb, u.get('clone_from'))
    if m.get('caste') != 'lord':
        return {}   # hero_creator.apply says it in plain words
    k = kind_of(gdb, src_land)
    if k == 'foot':
        return {}
    who = hero.wearer(u)
    notes = log.setdefault('notes', [])
    land = _one(rows.get('land_units', []), 'key', key)
    mine = [r for r in rows.get('unit_variants', []) if r.get('unit') == key]
    own_v = _one(rows.get('variants', []), 'variant_name', key)
    if land is None or not mine or own_v is None:
        raise uc.Problem(f"{key}: the unit's own model was not made, so the general cannot wear it")
    horse = src_land.get('mount') or ''
    if k == 'own_figure':
        log['mounted_general'] = k
        notes.append(f"The general is the unit's own figure (one rider, as Troy's mounted heroes): he wears your model; "
                     f"his horse {horse} and his {src_land.get('man_animation')} animations stay CA's")
        return {}

    off, pers = hero.officer_chain(gdb, land)
    pers_key = f'{key}_general'
    if key in gdb.keys_of('land_units_officers', 'key') or _one(rows.get('land_units_officers', []), 'key', key):
        raise uc.Problem(f"{key}: the game already has an officers record called {key}; give the unit another key")
    for t, col in (('battle_personalities', 'key'), ('variants', 'variant_name')):
        if pers_key in gdb.keys_of(t, col) or _one(rows.get(t, []), col, pers_key):
            raise uc.Problem(f"{key}: the game already has a {t.replace('_', ' ')} record called {pers_key}; "
                             "give the unit another key")
    variants = {r.get('variant_name'): r for r in _rows(gdb, 'variants')}
    gen_v = variants.get(pers.get('variant'))
    if gen_v is None:
        raise uc.Problem(f"{key}: the general's look {pers.get('variant')} is not in the game's variants table")
    role = {'label': 'General', 'look': pers.get('variant'), '_variant': gen_v, '_vmd': uchar.definition_path(gen_v)}
    v, made, _n = uchar._wear_unit(files, u, rows, art_files, role, pers_key)
    for path in made:
        if files.exists(path):
            raise uc.Problem(f"{key}: the game already has {path}; give the unit another key")
    # his look must resolve with the mod's files on top of the game's (as unit_chariot checks a crewman's)
    ck = ua.Checker(None, ua._Overlay(files, {**art_files, **made}))
    path = norm(f'variantmeshes/variantmeshdefinitions/{pers_key}.variantmeshdefinition')
    _, miss, errors = ck.walk(path)
    ca_miss = set(ua.Checker(None, files).walk(role['_vmd'])[1]) if miss else set()
    ours = [x for x in miss if x not in ca_miss]
    if ours or errors:
        raise uc.Problem(f"{key}: the general's look does not resolve: " + '; '.join(
            [f'missing {x}' for x in ours[:5]] + errors[:3]))
    if miss:
        warns.append(f"{key}: CA's look {role['_vmd'].rsplit('/', 1)[-1]} names files the game doesn't have "
                     f"({', '.join(sorted(miss)[:3])}); the general's copy keeps them as CA's does")
    rows.setdefault('variants', []).append(v)
    rows.setdefault('battle_personalities', []).append(dict(pers, key=pers_key, variant=pers_key))
    rows.setdefault('land_units_officers', []).append(dict(off, key=key, officer_1=pers_key))
    land['officers'] = key
    log['mounted_general'] = k

    held = uchar._slots(files, role['_vmd'])
    weapon = uchar.role_name(pers['key'], '', pers.get('man_animations_table'))[2] if k == 'chariot' else ''
    # the crew table says it plainly (a real spearman's spear is CA's troy_spear_handed_chariot, read as "chariot")
    keeps = f"; he keeps CA's {weapon or ', '.join(held[1])}" if weapon or (held and held[1]) else ''
    if k == 'chariot':
        notes.append(f"The general wears your model on his chariot: he rides {seat(gdb, src_land, pers)} "
                     f"(figure {pers['key']} copied as {pers_key}, from his CA look {pers.get('variant')}{keeps}). "
                     f"The chariot {src_land.get('engine')}, its horses and his {pers.get('man_animations_table')} "
                     "animations stay CA's")
        if off.get('additional_personalities') and not uchar.wanted(u):   # round 9 (breakup): unless you dress them
            notes.append(f"his crew ({off['additional_personalities']}) keep CA's looks on every chariot")
    else:
        notes.append(f"The general wears your model in the saddle (figure {pers['key']} copied as {pers_key}, from his "
                     f"CA look {pers.get('variant')}{keeps}); his horse {horse} and his "
                     f"{pers.get('man_animations_table')} animations stay CA's")
    if who == 'general':
        src_v = next((r.get('variant') for r in _rows(gdb, 'unit_variants') if r.get('unit') == u['clone_from']), None)
        for r in mine:
            r['variant'] = src_v or r['variant']
        notes.append(f"the rest of the unit keeps {u['clone_from']}'s look")
    elif k == 'chariot' and not uchar.wanted(u):   # round 9 (separate AI, breakup): the crew can be dressed now
        warns.append(f"{key}: 'the general and his bodyguards' on a general's chariot: the general wears your model, but "
                     "his chariot crew keep CA's looks (each crewman is a role of his own: pick who wears it under "
                     "Chariot and crew)")
    if gen_v.get('scale') not in (None, '', own_v.get('scale')):
        try:
            notes.append(f"the general is drawn at CA's general scale {float(gen_v['scale']):.2f}")
        except (TypeError, ValueError):
            pass
    table = pers.get('man_animations_table') or ''
    skel = next((r.get('skeleton') for r in _rows(gdb, 'battle_animations_table') if r.get('key') == table), None)
    if skel == hero.BIG or table.lower().startswith('hu1s2_'):
        # every chariot general's table is a hu1s2_wm_chariot01_* one (found by the round 8 sweep on the PC). Round 9
        # (separate AI "s2fit", s2fit.py): his look wears a copy of the model fitted to that skeleton instead of a warning
        import s2fit
        try:
            path = f'variantmeshes/variantmeshdefinitions/{pers_key}.variantmeshdefinition'
            fitted, note = s2fit.general_look(files, art_files, v, pers_key, text=made[path],
                                              who=f"the general {pers['key']} (as every chariot general in the game)")
            made.update(fitted)
            notes.append(note)
        except s2fit.Unfit as e:
            warns.append(f"{key}: the general {pers['key']} moves on the bigger general skeleton ({hero.BIG}, animations "
                         f"{table}), as every chariot general in the game does; a model made on the normal soldier "
                         f"skeleton may look stretched on him ({e}). Let the bodyguards or a crewman wear it if it does.")
    return made
