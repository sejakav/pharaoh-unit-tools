"""Chariots (roadmap D10): M0 the crew read out from the game's tables; P0 the crew wear the user's model.

Written 8 Dec 2026 by a separate AI (Claude, builder "chariot"), not by this toolkit's author. Design:
docs/designs/d10-chariots-and-mounts.md, section "Build notes, round 4". Untested in game.

How Pharaoh puts a crew on a chariot (Assembly Kit rows and the schema; the personality rows themselves are read
from data.pack, as the user allowed on 8 Dec 2026):
  land_units.engine      -> battlefield_engines (the chariot: model, look, attach points), num_engines of them
  land_units.mount       -> mounts (the horses: animation table, look), num_mounts per chariot
  land_units.officers    -> land_units_officers.additional_personalities = a group key
  land_units_additional_personalities_groups_junctions (battle_personality, group): the group's crew roles
  battle_personalities   -> man_animations_table, variant (the role's look), battle_entity, rider_attachment_point
Crew per chariot = main_units.num_men / land_units.num_engines (2 for 121 of CA's 140 chariot units, 3 for 18, 4 for
the oxen chariot). Each role is one crew figure; crew left over (the oxen chariot: 4 crew, 2 roles) are taken to be
the unit's own figure (unit_variants look, land_units.man_animation). A general's chariot adds him as officer_1.

Spec field on a copied chariot unit (P0):
  "crew": {"<CA personality key>": "unit" | {"folder": ..., "mode": ..., "skin": [...], ...}}
"unit": the role wears the model of the unit's own art (section 7). A dict: the role wears that folder's model (the
same settings as section 7's "art"). A role not named keeps CA's look. The build adds, under the unit's own key only:
  variants <key>_<role> + <key>_<role>.variantmeshdefinition (from the ROLE's CA look, so he keeps what he holds),
  battle_personalities <key>_<role> (copy of CA's role, variant -> <key>_<role>),
  the group's junction rows under group <key> (unchanged roles stay CA's personality),
  land_units_officers <key> (copy, additional_personalities -> <key>), and land_units.officers -> <key>.
The chariot, the horses, the animation tables and clips stay CA's.

P1 (8 Dec 2026, a separate AI, Claude, builder "chariot2"; design: the same file, "Build notes, round 5"): a crew role
can also move with the user's own clips. Spec field
  "crew_anim": {"<CA personality key>": {"clips": <folder the Unit Bridge add-on wrote>, "slots": {slot: {own, mode,
                turn}}}}
(filled by unit_crew_anim.autofill). apply() then copies the role's personality under <key>_<role> (with or without a
look of its own) with man_animations_table -> <key>_<role>, and unit_crew_anim.build makes that table from the role's
CA table. Roles not named keep CA's animations.
"""
import re
import xml.etree.ElementTree as ET

import unit_creator as uc
import unit_art as ua
import unit_rider as urider   # D10 P2 cavalry (separate AI, builder "cavalry")
from assets import norm

JUNC = 'land_units_additional_personalities_groups_junctions'
CA_LOOK = (None, '', 'ca')
# the role in plain words, from the end of CA's personality key (variants are named <officers key>_<role>)
ROLE_WORDS = {'whip': 'Driver', 'driver': 'Driver', 'bow': 'Archer', 'archer': 'Archer', 'bowman': 'Archer',
              'spear': 'Spearman', 'spearman': 'Spearman', 'javelin': 'Javelin thrower', 'javelinman': 'Javelin thrower',
              'shield': 'Shield bearer', 'swordsman': 'Swordsman', 'sword': 'Swordsman'}
# what the crew table's name says he holds (hu1_wm_chariot01_<x>)
TABLE_WORDS = {'whip': 'whip', 'sword_and_bow': 'bow', 'sword_and_bow2': 'bow', 'spear': 'spear', 'javelin': 'javelins',
               'shield': 'shield'}
# Round 7 (separate AI, builder "realdata"; docs/designs/realdata.md), from the editor's read-out of the real tables:
# CA's own role names include 'wip' (the Mycenaean driver, a typo), 'spearmen', 'shieldbearer', numbered roles
# ('bowman_1', 'swordsman1'), and crewmen on a FOOT soldier's table (the oxen chariot's three swordsmen use
# hu1_basic_sword_and_shield). What a foot table's name says he holds:
ROLE_WORDS.update({'wip': 'Driver', 'spearmen': 'Spearman', 'shieldbearer': 'Shield bearer', 'swordsmen': 'Swordsman',
                   'bowmen': 'Archer', 'javelinmen': 'Javelin thrower'})
FOOT_WORDS = (('sword_and_shield', 'sword and shield'), ('spear_and_shield', 'spear and shield'),
              ('2handed_sword', 'two-handed sword'), ('2handed_axe', 'two-handed axe'),
              ('2handed_hammer', 'two-handed hammer'), ('dual', 'two weapons'), ('javelin', 'javelins'), ('sling', 'sling'),
              ('bow', 'bow'), ('spear', 'spear'), ('axe', 'axe'), ('mace', 'mace'), ('hammer', 'hammer'), ('sword', 'sword'))
CREW_TABLE = 'chariot01_'   # CA's chariot crew tables: hu1_wm_chariot01_<x> (hu1_gen_wm_chariot01_<x> for generals)


def foot_table(table):
    """A crewman's animation table is a foot soldier's (not one of CA's chariot crew tables). Round 7 (realdata)."""
    t = (table or '').lower()
    return bool(t) and CREW_TABLE not in t


class Unreadable(Exception):
    """A game table the read-out needs could not be read."""


def _rows(gdb, t):
    try:
        return gdb.table(t)['rows']
    except Exception as e:   # a table layout the schema doesn't know: say it, don't crash the page
        raise Unreadable(f"the game's {t} table could not be read ({type(e).__name__}: {e})")


def _one(rows, col, val):
    return next((r for r in rows if r.get(col) == val), None) if val not in (None, '') else None


def _int(v, default=None):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _like(old, n):
    """n written the way the row holds its numbers (the Assembly Kit's text or the pack's integers)."""
    return str(n) if isinstance(old, str) else n


def definition_path(variant_row):
    return norm(f"variantmeshes/variantmeshdefinitions/{(variant_row or {}).get('variant_filename') or ''}.variantmeshdefinition")


def _slots(files, path):
    """(slots with models, slots held at an attach point) of a model definition, or None if not readable."""
    try:
        if not files.exists(path) or (hasattr(files, 'is_encrypted') and files.is_encrypted(path)):
            return None
        root = ET.fromstring(files.read(path).lstrip(b'\xef\xbb\xbf'))
    except (ET.ParseError, OSError, KeyError, ValueError):
        return None
    worn, held = [], []
    for s in root.findall('SLOT'):
        meshes = s.findall('VARIANT_MESH')
        if not meshes:
            continue
        name = s.get('name', '').lower().replace('armor', 'armour')
        if s.get('attach_point'):   # what he holds, in a word from CA's model name (..._bow_01.wsmodel -> bow)
            stem = re.sub(r'(_\d+)+$', '', (meshes[0].get('model') or '').replace('\\', '/').rsplit('/', 1)[-1].split('.')[0])
            name = stem.rsplit('_', 1)[-1] or name
            if name not in held:
                held.append(name)
        else:
            worn.append(name)
    return worn, held


def role_name(pers_key, group, table, taken=()):
    """(short role key for our own row names, plain label, what he holds)."""
    tail = pers_key[len(group) + 1:] if group and pers_key.startswith(group + '_') else pers_key.rsplit('_', 1)[-1]
    tail = tail or 'crew'
    short, n = tail, 2
    while short in taken:
        short, n = f'{tail}{n}', n + 1
    weapon = ''
    if table and 'chariot01_' in table:
        weapon = TABLE_WORDS.get(table.split('chariot01_', 1)[1], '')
    elif foot_table(table):   # round 7 (realdata): a crewman on a foot soldier's table
        weapon = next((w for k, w in FOOT_WORDS if k in table.lower()), '')
    # round 7 (realdata): a numbered role ('bowman_1', 'swordsman1') reads 'Archer 1', 'Swordsman 1'
    m = re.match(r'^(.*?)_?(\d+)$', tail)
    base, num = (m.group(1), m.group(2)) if m and m.group(1) else (tail, '')
    label = ROLE_WORDS.get(base) or ROLE_WORDS.get(base.rsplit('_', 1)[-1]) or base.replace('_', ' ').capitalize()
    return short, label + (f' {num}' if num else ''), weapon


def crew_chain(gdb, land):
    """(officers row, group key, [battle_personalities rows in the group's order], [missing personality keys])."""
    off = _one(_rows(gdb, 'land_units_officers'), 'key', land.get('officers'))
    if off is None:
        return None, '', [], []
    group = off.get('additional_personalities') or ''
    keys = [r.get('battle_personality') for r in _rows(gdb, JUNC) if group and r.get('group') == group]
    pers = {r.get('key'): r for r in _rows(gdb, 'battle_personalities')}
    return off, group, [pers[k] for k in keys if k in pers], [k for k in keys if k not in pers]


# ---------------------------------------------------------------- M0: what the page shows (read-only)

def describe(gdb, files, unit):
    """The chariot, its horses and its crew (or a horseman unit's rider and horse) of a game unit, read-only."""
    out = {'unit': unit, 'kind': 'none', 'warnings': []}
    try:
        m = _one(_rows(gdb, 'main_units'), 'unit', unit)
        if m is None:
            raise uc.Problem(f'unknown unit {unit}')
        land = _one(_rows(gdb, 'land_units'), 'key', m.get('land_unit')) or {}
        variants = {r.get('variant_name'): r for r in _rows(gdb, 'variants')}
        skel = {r.get('key'): r.get('skeleton') for r in _rows(gdb, 'battle_animations_table')}
        uv = _one(_rows(gdb, 'unit_variants'), 'unit', m.get('land_unit'))
        own = {'animations': land.get('man_animation') or '', 'skeleton': skel.get(land.get('man_animation'), ''),
               'look': (uv or {}).get('variant', ''), 'figure': land.get('man_entity') or ''}
        men, engines, mounts = _int(m.get('num_men'), 0), _int(land.get('num_engines'), 0), _int(land.get('num_mounts'), 0)
        out.update(men=men, general=m.get('caste') == 'lord')
        if land.get('mount'):
            mt = _one(_rows(gdb, 'mounts'), 'key', land['mount'])
            out['horse'] = {'key': land['mount'], 'per': mounts, 'found': mt is not None,
                            'animations': (mt or {}).get('animation', ''), 'look': (mt or {}).get('variant', ''),
                            'figure': (mt or {}).get('entity', '')}
            if mt is None:
                out['warnings'].append(f"its mount {land['mount']} is not in the game's mounts table")
        if not land.get('engine'):
            if land.get('mount'):
                out.update(kind='cavalry', rider=own)
                urider.describe_rider(files, own, variants.get(own['look']))   # D10 P2a (separate AI "cavalry")
            return out
        out['kind'] = 'chariot'
        eng = _one(_rows(gdb, 'battlefield_engines'), 'key', land['engine'])
        out['chariot'] = {'key': land['engine'], 'count': engines, 'found': eng is not None,
                          'articulated': land.get('articulated_record') or ''}
        if eng is None:
            out['warnings'].append(f"its chariot {land['engine']} is not in the game's battlefield_engines table")
        else:
            out['chariot'].update({f: eng.get(f) or '' for f in (
                'model', 'variant', 'battle_entity', 'engine_type', 'rider_attachment_point', 'draught_attachment_point',
                'gun_animation_table', 'missile_weapon')})
        crew = men // engines if engines and men % engines == 0 else None
        out['crew'] = crew
        if crew is None:
            out['warnings'].append(f"{men} men do not share evenly over {engines} chariots")
        off, group, pers, missing = crew_chain(gdb, land)
        out['officers'] = (off or {}).get('key', '')
        out['group'] = group
        if off is None:
            out['warnings'].append(f"its officers record {land.get('officers')!r} is not in the game's land_units_officers table")
        if missing:
            out['warnings'].append('crew roles named in the group but not in battle_personalities: ' + ', '.join(missing))
        taken, roles = set(), []
        for p in pers:
            short, label, weapon = role_name(p['key'], group, p.get('man_animations_table'), taken)
            taken.add(short)
            v = variants.get(p.get('variant'))
            path = definition_path(v)
            sl = _slots(files, path) if v else None
            roles.append({'personality': p['key'], 'role': short, 'label': label, 'weapon': weapon,
                          'foot_table': foot_table(p.get('man_animations_table')),   # round 7 (realdata)
                          'animations': p.get('man_animations_table') or '',
                          'skeleton': skel.get(p.get('man_animations_table'), ''), 'look': p.get('variant') or '',
                          'look_found': v is not None, 'look_file': path if v else '',
                          'worn': sl[0] if sl else [], 'held': sl[1] if sl else [], 'look_read': sl is not None,
                          'figure': p.get('battle_entity') or '', 'attach': p.get('rider_attachment_point') or '',
                          'type': p.get('type') or ''})
            if v is None:
                out['warnings'].append(f"{label}: the look {p.get('variant')} is not in the game's variants table")
        out['roles'] = roles
        gen_key = (off or {}).get('officer_1') if out['general'] else ''
        gp = _one(_rows(gdb, 'battle_personalities'), 'key', gen_key) if gen_key else None
        out['general_figure'] = {'personality': gen_key, 'animations': (gp or {}).get('man_animations_table', ''),
                                 'look': (gp or {}).get('variant', '')} if gen_key else None
        if crew is not None:
            # Round 7 (separate AI, realdata): the general rides ONE chariot (his own), in a crewman's place; he is not
            # an extra man on every chariot. Measured: CA's Hittite general's chariots have 48 men on 16 chariots
            # (3 each) and a crew group of 3 roles plus the general as officer_1; counting him on every chariot gave
            # the false warning "3 crew roles and a general, more than the 3 men on each chariot".
            rest = crew - len(roles)
            if rest > 0:
                out['others'] = dict(own, count=rest)
            elif rest < 0:
                out['warnings'].append(f"the group has {len(roles)} crew roles, more than the {crew} men on each chariot")
            if gen_key:
                at = (gp or {}).get('rider_attachment_point') or ''
                seat = next((r['label'].lower() for r in roles if at and r['attach'] == at), '')
                out['general_figure']['attach'] = at
                out['general_figure']['rides'] = (
                    f"the general rides one of the {engines or ''} chariots".replace('  ', ' ')
                    + (f", in the {seat}'s place" if seat else ", in a crewman's place") + "; every other chariot "
                    f"carries the {crew} crew")
        if not roles and off is not None:
            out['warnings'].append(f"its officers record {off.get('key')} names no crew group, so the crew are the "
                                   "unit's own figure")
            if crew:
                out['others'] = dict(own, count=crew)
    except Unreadable as e:
        out['error'] = f"{e}; the crew can't be shown. Building is not affected unless the crew get your model."
    return out


# ---------------------------------------------------------------- P0: the build

def wanted(u):
    """Roles the spec gives a look of the user's: {CA personality key: 'unit' | art dict}."""
    return {k: v for k, v in (u.get('crew') or {}).items() if v not in CA_LOOK}


def anim_wanted(u):
    """P1 (separate AI, chariot2): roles the spec gives the user's clips: {CA personality key: {clips, slots}}; a role
    whose slots are empty keeps CA's animations."""
    return {k: v for k, v in (u.get('crew_anim') or {}).items() if isinstance(v, dict) and v.get('slots')}


def role_keys(gdb, u):
    """P1 (separate AI, chariot2): [(CA personality row, short role key, our key <key>_<role>, plain label)] of the
    copied chariot unit's crew, in the group's order (the names apply() gives its copies)."""
    _src, src_land = _source(gdb, u)
    _off, group, pers, _missing = crew_chain(gdb, src_land)
    taken, out = set(), []
    for p in pers:
        short, label, _weapon = role_name(p['key'], group, p.get('man_animations_table'), taken)
        taken.add(short)
        out.append((p, short, f"{u['key']}_{short}", label))
    return out


def _source(gdb, u):
    mu = _one(gdb.table('main_units')['rows'], 'unit', u.get('clone_from')) or {}
    land = _one(gdb.table('land_units')['rows'], 'key', mu.get('land_unit')) or {}
    return mu, land


def unit_size(gdb, u, rows, log):
    """Men = crew per chariot x chariots: the number of chariots follows Men; a mismatch typed by hand is refused."""
    key = u['key']
    src, src_land = _source(gdb, u)
    men0, eng0 = _int(src.get('num_men')), _int(src_land.get('num_engines'))
    if not men0 or not eng0 or men0 % eng0:
        return
    crew = men0 // eng0
    main = _one(rows.get('main_units', []), 'unit', key)
    land = _one(rows.get('land_units', []), 'key', key)
    if main is None or land is None:
        return
    men, eng = _int(main.get('num_men'), men0), _int(land.get('num_engines'), eng0)
    typed = (u.get('set') or {}).get('land_units.num_engines') not in (None, '')
    if men % crew:
        lo, hi = men // crew * crew, (men // crew + 1) * crew
        raise uc.Problem(f"{key}: Men must be a multiple of {crew}, as each chariot carries {crew} crew "
                         f"({src.get('unit')}: {men0} men on {eng0} chariots); {men} is not. Use {lo or crew} or {hi}.")
    if eng != men // crew:
        if typed:
            raise uc.Problem(f"{key}: {men} men are {men // crew} chariots of {crew} crew, but the number of chariots "
                             f"is set to {eng}. Leave the chariots empty and they follow Men.")
        land['num_engines'] = _like(land.get('num_engines'), men // crew)
        log.setdefault('notes', []).append(f"{men} men: {men // crew} chariots of {crew} crew (was {eng0} chariots)")


def _wear_unit(files, u, rows, art_files, role, rk):
    """The role wears section 7's model: its own definition from the role's CA look, reusing section 7's files."""
    key, art = u['key'], u.get('art') or {}
    if not art:
        raise uc.Problem(f"{key}: the {role['label'].lower()} is to wear the unit's own model, but the unit has none "
                         "(section 7 is off)")
    own_vmd = norm(f'variantmeshes/variantmeshdefinitions/{key}.variantmeshdefinition')
    mine = {norm(k): v for k, v in art_files.items()}
    if own_vmd not in mine:
        raise uc.Problem(f"{key}: the unit's own model was not made, so the crew cannot wear it")
    root = ET.fromstring(mine[own_vmd].lstrip(b'\xef\xbb\xbf'))
    slots_ws, decals = {}, False
    for s in root.findall('SLOT'):
        ws = [m.get('model') for m in s.findall('VARIANT_MESH') if norm(m.get('model') or '') in mine]
        if ws:
            slots_ws[s.get('name')] = ws
            decals = decals or any(k.startswith('decal_') for m in s.findall('VARIANT_MESH') for k in m.attrib)
    if not slots_ws:
        raise uc.Problem(f"{key}: the unit's own model definition holds none of its own models")
    first = next(iter(slots_ws.values()))[0]
    blank = f"{first.rsplit('/', 1)[0]}/tex/{key}_no_decal"
    blank = blank if norm(blank + '_01.dds') in mine else None
    keep_decals = bool(art.get('skin')) or decals or blank is not None
    template = role['_vmd']
    if not files.exists(template):
        raise uc.Problem(f"{key}: the {role['label'].lower()}'s look {template} is not in the game's packs")
    mode = art.get('mode') or 'whole'
    if mode == 'parts':
        text, notes = ua.make_parts_definition(files.read(template), slots_ws, keep_others=bool(art.get('keep_others')),
                                               keep_decals=keep_decals, blank_decal=blank)
    else:
        text, notes = ua.make_definition(files.read(template), first, mode, keep_decals=keep_decals, blank_decal=blank)
    v = dict(role['_variant'], variant_name=rk, variant_filename=rk)
    if mode != 'armour':   # armour only: the body is CA's, so the role's own CA stand-in still fits
        own_v = _one(rows.get('variants', []), 'variant_name', key) or {}
        v['low_poly_filename'] = own_v.get('low_poly_filename', '')
    return v, {f'variantmeshes/variantmeshdefinitions/{rk}.variantmeshdefinition': text.encode('utf-8')}, notes


def _wear_folder(gdb, files, u, role, rk, art, mod, warns, log):
    """The role wears its own folder's model: unit_art.build under <key>_<role>, from the role's CA look."""
    if not isinstance(art, dict) or not art.get('folder'):
        raise uc.Problem(f"{u['key']}: give the {role['label'].lower()}'s art folder")
    ru = {'key': rk, 'clone_from': u['clone_from'], 'art': art, 'variant_from': role['look']}
    tmp = {'unit_variants': [{'unit': rk, 'variant': role['look']}]}   # unit_art.build points it; thrown away
    made = ua.build(gdb, files, ru, tmp, mod, warns, log)
    v = _one(tmp.get('variants', []), 'variant_name', rk)
    if v is None:
        raise uc.Problem(f"{u['key']}: the {role['label'].lower()}'s model was not made")
    return v, made, []


def apply(gdb, files, u, rows, art_files, mod, log, warns):
    """After unit_art.build / hero_creator.apply, for every copied unit: chariot unit size, refusals, and the crew's
    looks. Changes `rows`; returns {pack path: bytes} to add."""
    key = u['key']
    src, src_land = _source(gdb, u)
    crew = wanted(u)
    anims = anim_wanted(u)   # P1 (separate AI, chariot2)
    if not src_land.get('engine'):
        if src_land.get('mount') and not crew and not anims:   # D10 P2a (separate AI, builder "cavalry"): the rider wears it
            if u.get('art'):
                urider.look_notes(gdb, u, rows, src_land, log)
            return {}
        if src_land.get('mount'):   # merged by the coordinator (chariot2 + cavalry)
            raise uc.Problem(f"{key}: {u.get('clone_from')} rides horses: it has no chariot crew to dress or animate. Its "
                             "rider is the unit's own figure: he wears your model of section 7 and takes clips in section 10.")
        if crew or anims:
            raise uc.Problem(f"{key}: {u.get('clone_from')} has no chariot, so it has no chariot crew to dress "
                             "or animate")
        return {}
    unit_size(gdb, u, rows, log)
    notes = log.setdefault('notes', [])
    if u.get('look') and (u['look'].get('slots') or {}):
        warns.append(f"{key}: section 8's parts go on the unit's own figure, not on the chariot crew; the crew keep "
                     "their looks (CA's, or your model where you chose it)")
    if (u.get('anim') or {}).get('slots'):
        warns.append(f"{key}: section 10 changes the unit's own animation table; the chariot crew move with their "
                     "own tables, so your clips may not show on the chariot (give a crewman your clips under Chariot "
                     "and crew: Animations)")
    if not crew and not anims:
        if u.get('art') and not log.get('mounted_general'):   # round 8 (separate AI "mountedgen"): the general wears it
            warns.append(f"{key}: no chariot crew wears your model (Chariot and crew: pick who wears it); the crew "
                         "keep CA's look")
        return {}
    general = src.get('caste') == 'lord'
    if general and anims:   # round 9 (separate AI, breakup): a general's crew can be dressed; their clips come later
        raise uc.Problem(f"{key}: {u.get('clone_from')} is a general's chariot; animating its crew comes later. Keep the "
                         "crew's CA animations (their looks can be yours).")
    land = _one(rows.get('land_units', []), 'key', key)
    if land is None:
        raise uc.Problem(f"{key}: the copied unit's rows are missing")
    try:
        off, group, pers, missing = crew_chain(gdb, src_land)
    except Unreadable as e:
        raise uc.Problem(f"{key}: {e}, so the crew cannot be dressed")
    if off is None or not pers:
        raise uc.Problem(f"{key}: {u.get('clone_from')}'s crew roles were not found in the game's tables "
                         f"(officers {src_land.get('officers')!r}, group {group!r}), so they cannot be dressed")
    if missing:
        raise uc.Problem(f"{key}: the crew group {group} names roles that are not in battle_personalities: "
                         + ', '.join(missing))
    unknown = sorted((set(crew) | set(anims)) - {p['key'] for p in pers})
    if unknown:
        raise uc.Problem(f"{key}: {', '.join(unknown)} is not one of {u.get('clone_from')}'s crew roles "
                         f"({', '.join(p['key'] for p in pers)})")
    # round 9 (separate AI, breakup): on a general's chariot whose general wears the model, general_mounted.apply
    # already copied the officers row under the key (officer_1 -> <key>_general); the crew group goes into that row
    own_off = _one(rows.get('land_units_officers', []), 'key', key) if general and log.get('mounted_general') else None
    if key in gdb.keys_of('land_units_officers', 'key') or (own_off is None and _one(rows.get('land_units_officers', []),
                                                                                       'key', key)):
        raise uc.Problem(f"{key}: the game already has an officers record called {key}; give the unit another key")
    if key in gdb.keys_of(JUNC, 'group'):
        raise uc.Problem(f"{key}: the game already has a crew group called {key}; give the unit another key")
    variants = {r.get('variant_name'): r for r in gdb.table('variants')['rows']}
    out, taken, dressed, kept, looks = {}, set(), [], [], []
    for p in pers:
        short, label, weapon = role_name(p['key'], group, p.get('man_animations_table'), taken)
        taken.add(short)
        role = {'label': label, 'look': p.get('variant'), '_variant': variants.get(p.get('variant')) or {}}
        role['_vmd'] = definition_path(role['_variant'])
        said = f"{label.lower()}{' (' + weapon + ')' if weapon else ''}"
        choice = crew.get(p['key'])
        anim = p['key'] in anims   # P1 (separate AI, chariot2): the role moves with your clips
        if choice in CA_LOOK and not anim:
            rows.setdefault(JUNC, []).append({'battle_personality': p['key'], 'group': key})
            kept.append(said)
            continue
        rk = f'{key}_{short}'
        if choice in CA_LOOK:   # P1: CA's look, your animations: only the personality is copied
            if rk in gdb.keys_of('battle_personalities', 'key') or _one(rows.get('battle_personalities', []), 'key', rk):
                raise uc.Problem(f"{key}: the game already has a battle personalities record called {rk}; "
                                 "give the unit another key")
            rows.setdefault('battle_personalities', []).append(dict(p, key=rk, man_animations_table=rk.lower()))
            rows.setdefault(JUNC, []).append({'battle_personality': rk, 'group': key})
            dressed.append(f"the {said} keeps CA's look and moves with your clips ({rk})")
            continue
        if not role['_variant']:
            raise uc.Problem(f"{key}: the {said}'s look {p.get('variant')} is not in the game's variants table")
        for t, col in (('battle_personalities', 'key'), ('variants', 'variant_name')):
            if rk in gdb.keys_of(t, col) or _one(rows.get(t, []), col, rk):
                raise uc.Problem(f"{key}: the game already has a {t.replace('_', ' ')} record called {rk}; "
                                 "give the unit another key")
        if choice == 'unit':
            v, made, _ = _wear_unit(files, u, rows, {**art_files, **out}, role, rk)
            where = "your model (section 7)"
        elif isinstance(choice, dict):
            v, made, _ = _wear_folder(gdb, files, u, role, rk, choice, mod, warns, log)
            where = f"the model in {choice.get('folder')}"
        else:
            raise uc.Problem(f"{key}: the {said}'s look must be CA's, the unit's own model or a folder, not {choice!r}")
        for path in made:
            if files.exists(path):
                raise uc.Problem(f"{key}: the game already has {path}; give the unit another key")
        out.update(made)
        looks.append((norm(f'variantmeshes/variantmeshdefinitions/{rk}.variantmeshdefinition'), role['_vmd']))
        rows.setdefault('variants', []).append(v)
        rows.setdefault('battle_personalities', []).append(dict(p, key=rk, variant=rk, **(
            {'man_animations_table': rk.lower()} if anim else {})))   # P1: and your clips
        rows.setdefault(JUNC, []).append({'battle_personality': rk, 'group': key})
        dressed.append(f"the {said} wears {where}{' and moves with your clips' if anim else ''} ({rk})")
    # every new look must resolve with the mod's files on top of the game's; a file CA's own role look already
    # misses (CA ships some that way) is only a warning
    ck = ua.Checker(None, ua._Overlay(files, {**art_files, **out}))
    for path, template in looks:
        _, miss, errors = ck.walk(norm(path))
        ca_miss = set(ua.Checker(None, files).walk(template)[1]) if miss else set()
        ours = [x for x in miss if x not in ca_miss]
        if ours or errors:
            raise uc.Problem(f"{key}: a crew look does not resolve: " + '; '.join(
                [f'missing {x}' for x in ours[:5]] + errors[:3]))
        if miss:
            warns.append(f"{key}: CA's look {template.rsplit('/', 1)[-1]} names files the game doesn't have "
                         f"({', '.join(sorted(miss)[:3])}); the crew copy keeps them as CA's does")
    if own_off is not None:   # round 9 (separate AI, breakup): the general's own copy (he keeps wearing your model)
        own_off['additional_personalities'] = key
    else:
        rows.setdefault('land_units_officers', []).append(dict(off, key=key, additional_personalities=key))
    land['officers'] = key
    notes.append("Chariot crew: " + '; '.join(dressed) + (f"; the {', the '.join(kept)} keep{'s' if len(kept) == 1 else ''} "
                 "CA's look" if kept else '') + f". Crew group {group} copied as {key}; the chariot, its horses and "
                 + ("the other crew's animations stay CA's" if anims else "the crew's animations stay CA's")
                 + (f"; the general ({(own_off or off).get('officer_1')}) rides with them in his own place" if general
                    and off.get('officer_1') else ''))   # round 9 (separate AI, breakup): a general's chariot crew
    return out
