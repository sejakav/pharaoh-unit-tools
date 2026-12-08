"""The general's own clips (roadmap D8, round 5): "Use my clips" for the general himself, not only his bodyguards.

Written 8 Dec 2026 by a separate AI (Claude, builder "general2"), not by this toolkit's author. Design:
docs/designs/general2.md (section 1), on top of docs/designs/d8.md. Untested in game.

A general's unit is his bodyguards plus the general as the unit's officer. The bodyguards play the unit's table
(land_units.man_animation, which unit_anim.build gives the user's clips); the general plays his battle personality's
table (battle_personalities.man_animations_table, reached through land_units.officers -> land_units_officers.officer_1).
So the general gets a table of his own here, built by unit_anim.build itself from his CA table:

  land_units_officers   <key>           copy of the copied unit's officers row, officer_1 -> <key>_general
  battle_personalities  <key>_general   copy of CA's general figure (or the one hero_creator.apply made), whose
                                        man_animations_table -> <key>_general
  battle_animations_table <key>_general and its .frg in the mod's animpack, the user's clips under
                                        animations/battle/humanoid01/<key>_general/

Spec, inside a copied general unit's "anim" (nothing here runs without it, so older specs build as before):
  "for": "bodyguards" | "general" | "both"      who "Use my clips" was for; none = "bodyguards"
  "general_slots": {slot: {"own": [...], "mode": "replace" | "add"}}   the general's actions that take the clips
When "for" asks for the general but general_slots is missing, the build fills them by role (unit_anim.autofill on the
general's own table). A one-figure hero (hero_creator.make_single) is the general alone: his clips become the unit's
own table.

Measured on CA's animation_tables.animpack: the generic generals' tables are on humanoid01s like the soldiers' (every
row names skeleton humanoid01, e.g. 823 of 823 in hu1_warlord_axe_and_shield), so the user's humanoid01 clips fit
them; the legendary lords' tables are on humanoid01s2 (a warning; round 9, separate AI "s2fit": a note, CA's s2 tables
play humanoid01 clips too, and his clips get s2's own cape and kilt lengths, see _skeleton_warning).
"""
import hero_creator as hero
import general_mounted as gm   # round 8 (separate AI "mountedgen"): generals on chariots and horses
import unit_anim as uanim
import unit_creator as uc

FOR = ('bodyguards', 'general', 'both')


def who(u):
    """Whom the user's clips are for: 'bodyguards' (the default), 'general' or 'both'."""
    return (u.get('anim') or {}).get('for') or 'bodyguards'


def wanted(u):
    """Does this unit spec give the general clips of his own?"""
    a = u.get('anim') or {}
    if a.get('general_slots') or who(u) not in FOR:   # an unknown choice: build() says so
        return True
    return who(u) in ('general', 'both') and bool(a.get('clips'))


def general_table(gdb, land_row):
    """(battle personality row, his animation table key) of the general inside a copied general's land_units row."""
    _off, pers = hero.officer_chain(gdb, land_row)
    return pers, (pers.get('man_animations_table') or '').lower()


def autofill(tables, table, folder, files=None):
    """The general's actions that take the user's clips, by role: (slots, lines). Same rules as the unit's; a chariot
    general's crew table the crewman's way (round 8, separate AI "mountedgen": general_mounted.autofill, needs files)."""
    own = uanim.own_clips(folder)
    return gm.autofill(tables, files, table, own['clips'])


def _one(rows, t, col, val):
    return next((r for r in rows.get(t, []) if r.get(col) == val), None)


def _chain(gdb, u, rows):
    """The general's battle personality row in `rows`: the one hero_creator.apply copied, or a copy made here (his CA
    look kept) with the unit's officers record pointing at it."""
    key = u['key']
    pers_key = f'{key}_general'
    mine = _one(rows, 'battle_personalities', 'key', pers_key)
    if mine is not None:
        return mine
    land = _one(rows, 'land_units', 'key', key)
    if land is None:
        raise uc.Problem(f"{key}: the copied unit's rows are missing")
    if any(land.get(f) for f in ('mount', 'engine', 'articulated_record')) and \
            gm.kind_of(gdb, land) not in ('chariot', 'rider'):   # round 8 (separate AI "mountedgen"): those are fine
        raise uc.Problem(f"{key}: {u.get('clone_from')} is a general on a chariot or a mount; only a general on foot "
                         "can get clips of his own for now (give them to his bodyguards)")
    off, pers = hero.officer_chain(gdb, land)
    if key in gdb.keys_of('land_units_officers', 'key'):
        raise uc.Problem(f"{key}: the game already has an officers record called {key}; give the unit another key")
    if pers_key in gdb.keys_of('battle_personalities', 'key'):
        raise uc.Problem(f"{key}: the game already has a battle personality called {pers_key}; give the unit another key")
    mine = dict(pers, key=pers_key)
    rows.setdefault('battle_personalities', []).append(mine)
    rows.setdefault('land_units_officers', []).append(dict(off, key=key, officer_1=pers_key))
    land['officers'] = key
    return mine


def build(gdb, files, tables, u, rows, log, warns):
    """After hero_creator.apply/make_single and the unit's own table (unit_anim.build): the general's own table.
    Returns (bin entry, {.frg path: bytes}, {clip path: bytes}) like unit_anim.build, or (None, {}, {})."""
    if not wanted(u):
        return None, {}, {}
    key = u['key']
    a = u.get('anim') or {}
    if who(u) not in FOR:
        raise uc.Problem(f"{key}: the clips must be for one of {', '.join(FOR)}, not '{who(u)}'")
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    if (mu.get(u.get('clone_from')) or {}).get('caste') != 'lord':
        raise uc.Problem(f"{key}: only a copied general has a general to give clips to; {u.get('clone_from')} is not "
                         "a general's unit (give the clips to the unit)")
    if not a.get('clips'):
        raise uc.Problem(f"{key}: the general's clips need the folder of your clips (section 10, Your clips)")
    notes = log.setdefault('notes', [])

    own_figure = gm.kind(gdb, u) == 'own_figure'   # round 8 (separate AI "mountedgen"): the rider IS the general
    if own_figure and uanim.changes(u):
        notes.append("The general is the unit's own figure (one rider): your clips in section 10 are his")
        return None, {}, {}
    if hero.single_wanted(u) or own_figure:   # the one figure is the general: his clips are the unit's own table
        if uanim.changes(u):
            raise uc.Problem(f"{key}: a one-figure hero is the general alone, so his animations are the unit's: give "
                             "your clips to the general or to the bodyguards, not both")
        land = _one(rows, 'land_units', 'key', key)
        table = ((land or {}).get('man_animation') or '').lower()
        slots = a.get('general_slots') or autofill(tables, table, a['clips'], files)[0]
        if not slots:
            warns.append(f"{key}: none of your clips has a role the general's actions ({table}) take")
            return None, {}, {}
        entry, frgs, own = uanim.build(gdb, files, tables, dict(u, anim=dict(a, slots=slots)), rows, log)
        _skeleton_warning(tables, key, table, warns, files, own, notes)
        return entry, frgs, own

    pers = _chain(gdb, u, rows)
    table = (pers.get('man_animations_table') or '').lower()
    if table not in tables.entries:
        raise uc.Problem(f"{key}: the general's animations ({table or 'none'}) are not in the game's animation tables")
    slots = a.get('general_slots')
    if not slots:
        slots, _lines = autofill(tables, table, a['clips'], files)
    if not slots:
        warns.append(f"{key}: none of your clips has a role the general's actions ({table}) take, so he keeps CA's")
        return None, {}, {}
    tkey = f'{key}_general'
    sub_rows = {'land_units': [{'key': tkey, 'man_animation': table}]}   # unit_anim.build works on a land_units row
    sub_log = {}
    entry, frgs, own = uanim.build(gdb, files, tables, {'key': tkey, 'anim': {'clips': a['clips'], 'slots': slots}},
                                   sub_rows, sub_log)
    rows.setdefault('battle_animations_table', []).extend(sub_rows.get('battle_animations_table', []))
    pers['man_animations_table'] = tkey
    for n in sub_log.get('notes', []):
        if n.startswith('Animations: its own table'):
            n = n.replace('Animations: its own table', "The general's animations: his own table", 1)
        elif n.startswith('Animations: '):
            n = "The general's animations: " + n[len('Animations: '):]
        notes.append(n)
    _skeleton_warning(tables, key, table, warns, files, own, notes)
    if who(u) == 'general' and not uanim.changes(u):
        notes.append(f"his bodyguards keep {(_one(rows, 'land_units', 'key', key) or {}).get('man_animation')}'s clips")
    return entry, frgs, own


def _skeleton_warning(tables, key, table, warns, files=None, own=None, notes=None):
    """His table on the bigger general skeleton (humanoid01s2). Round 9 (separate AI "s2fit"): measured on CA's tables,
    all 32 on humanoid01s2 play humanoid01 / humanoid01s clips (21,914 rows; the only s2 file is the skeleton), so the
    user's clips fit them the same way; s2fit.fix_clips gives his own copies s2's own lengths on the cape and kilt
    bones (CA's clips leave those to the skeleton). Without files and his clips: the old warning."""
    skel = (tables.entries.get(table) or {}).get('skeleton')
    if skel != hero.BIG:
        return
    if files is not None and own is not None and notes is not None:
        import s2fit
        done = s2fit.fix_clips(files, own)
        if done is not None:
            n, bones = done
            notes.append(f"The general's animations: his table {table} is on the bigger general skeleton ({hero.BIG}); "
                         "CA's own clips there are made on the soldier skeleton, as yours are, so yours play on it the "
                         "same way" + (f" ({n} clip{'s' if n != 1 else ''}: the cape and kilt bones keep "
                                       f"{hero.BIG}'s own lengths)" if n else ''))
            return
    if skel == hero.BIG:
        warns.append(f"{key}: the general's animations ({table}) play on the legendary lords' bigger skeleton "
                     f"({hero.BIG}); clips made on the normal soldier skeleton may look stretched or float on it")
