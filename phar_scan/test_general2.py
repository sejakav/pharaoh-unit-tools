"""Self-test of the general's own clips (general_anim.py) and his campaign portrait and card (general_art.py).

Written 8 Dec 2026 by a separate AI (Claude, builder "general2"), not by this toolkit's author. Roadmap D8, round 5;
design docs/designs/general2.md. Pure Python with fakes shaped like CA's records (test_hero.py / test_portrait.py
style): a small animation-tables pack with a soldiers' table and a general's table, synthetic .anim clips and a
clips.json like the Unit Bridge add-on writes, and fake campaign art tables. No game files needed.

    py test_general2.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import collections
import copy
import json
import os
import shutil
import struct
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_creator as uc    # noqa: E402
import unit_anim as uanim    # noqa: E402
import hero_creator as hc    # noqa: E402
import general_anim as ganim   # noqa: E402
import general_art as gart   # noqa: E402
import general_creator as gc   # noqa: E402
import unit_campaign_figure as ucfig   # noqa: E402  (D9, sharing the art set copies)

RESULTS = []
SRC = 'phar_main_bodyguard_can_bay_axe_heavy_average'
GEN = 'phar_main_bodyguard_hero_can_bay_axe_heavy_average'
KEY = 'my_mod_leopard_general'
SOLDIERS = 'hu1_basic_axe_and_shield'
GTABLE = 'hu1_warlord_axe_and_shield'
BIGTABLE = 'hu1s2_warlord_axe_and_shield'
H = 'animations/battle/humanoid01/'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


class G:
    """Fake GameDB: table(t) -> {'rows': [...]}, keys_of(t, col)."""
    def __init__(self, tables):
        self.t = tables

    def table(self, t):
        return {'rows': self.t.get(t, [])}

    def keys_of(self, t, col):
        return {r.get(col) for r in self.t.get(t, [])}


class Files:
    def __init__(self, d):
        self.d = d

    def exists(self, p):
        return p in self.d

    def read(self, p):
        return self.d[p]


# ---------------------------------------------------------------- fake clips and tables

BONES = [('animroot', -1), ('pelvis', 0)]


def clip(seconds=1.0, metres=0.0):
    """A humanoid01 .anim: the root travels `metres` forward over `seconds`."""
    n = int(round(seconds * 20)) + 1
    frames = [[((0.0, 0.0, metres * k / (n - 1)), (0, 0, 0, 1)), ((0.0, 1.0, 0.0), (0, 0, 0, 1))] for k in range(n)]
    return uanim._write_anim('humanoid01', BONES, frames, 20)


def frg(skel, rows):
    rs = [{'id': i, 'slot': s, 'anim': a, 'meta': '', 'snd': '', 'skeleton': 'humanoid01', 'blend': 0.2, 'weight': 1.0,
           'a': 0, 'weapon_bone': 0, 'comment': '', 'ignore': 0} for i, (s, a) in enumerate(rows)]
    return uanim.write_frg({'skeletons': [skel, skel], 'min': 0, 'max': max(s for s, _a in rows), 'rows': rs})


def game_files():
    tables = {
        SOLDIERS: ('humanoid01s', [(1, H + 'ax/hu1_ax_stand_01.anim'), (10, H + 'ax/hu1_ax_walk_01.anim'),
                                   (21, H + 'ax/hu1_ax_attack_01.anim')]),
        GTABLE: ('humanoid01s', [(1, H + 'gen/hu1_gen_stand_01.anim'), (1, H + 'gen/hu1_gen_stand_02.anim'),
                                 (10, H + 'gen/hu1_gen_walk_01.anim'), (20, H + 'gen/hu1_gen_attack_01.anim'),
                                 (30, H + 'gen/hu1_gen_celebrate_01.anim')]),
        BIGTABLE: ('humanoid01s2', [(1, H + 'gen/hu1_gen_stand_01.anim'), (10, H + 'gen/hu1_gen_walk_01.anim')]),
    }
    pack = {}
    entries = []
    d = {}
    for name, (skel, rows) in tables.items():
        pack[f'animations/animation_tables/{name}.frg'] = frg(skel, rows)
        entries.append({'name': name, 'skeleton': skel, 'mount': '', 'fragments': [(name, 0)], 'tail': 0})
        for _s, a in rows:
            d[a] = clip(1.0, 1.5 if 'walk' in a else 0.0)   # CA's walks: 1.5 m/s
    pack['animations/animation_tables/animation_tables.bin'] = uanim.write_bin(2, entries)
    d[uanim.TABLES] = uanim.write_animpack(pack)
    return Files(d)


def clips_folder(tmp, roles=(('my_stand', 'stand', 1.0, 0.0), ('my_walk', 'walk', 1.0, 1.2), ('my_attack', 'attack', 1.0, 0.0))):
    d = tempfile.mkdtemp(dir=tmp)
    cl = []
    for name, role, secs, metres in roles:
        with open(os.path.join(d, name + '.anim'), 'wb') as f:
            f.write(clip(secs, metres))
        cl.append({'file': name + '.anim', 'name': name, 'role': role, 'seconds': secs})
    with open(os.path.join(d, 'clips.json'), 'w') as f:
        json.dump({'skeleton': 'humanoid01', 'fps': 20, 'clips': cl}, f)
    return d


def game(gen_table=GTABLE, mount=''):
    return G({
        'main_units': [{'unit': SRC, 'land_unit': SRC, 'caste': 'lord', 'num_men': '90'},
                       {'unit': 'phar_main_nat_royal_khopesh_guards', 'land_unit': 'phar_main_nat_royal_khopesh_guards',
                        'caste': 'melee_infantry', 'num_men': '120'}],
        'land_units': [{'key': SRC, 'officers': GEN, 'man_entity': 'phar_infantry_heavy_med_shield',
                        'man_animation': SOLDIERS, 'bonus_hit_points': 100, 'mount': mount}],
        'battle_entities': [{'key': 'phar_infantry_heavy_med_shield', 'hit_points': 10},
                            {'key': 'phar_infantry_hero_heavy_med_shield', 'hit_points': 150}],
        'land_units_officers': [{'key': GEN, 'officer_1': GEN, 'officer_2': '', 'personality_location': 'front'},
                                {'key': 'A_blank_record', 'officer_1': ''}],
        'battle_personalities': [{'key': GEN, 'man_animations_table': gen_table, 'type': 'general', 'variant': GEN,
                                  'battle_entity': 'phar_infantry_hero_heavy_med_shield', 'rider_attachment_point': '',
                                  'battle_entity_stats': GEN, 'autonomous_rider_hero': False}],
        'unit_variants': [{'name': SRC, 'faction': '', 'unit': SRC, 'variant': SRC,
                           'unit_card': 'phar_main_bodyguard_hero_can_bay_axe_average_default'}],
        'variants': [{'variant_name': SRC, 'variant_filename': SRC, 'scale': '1', 'low_poly_filename': ''},
                     {'variant_name': GEN, 'variant_filename': 'phar_main_bodyguard_hero_can_bay_axe_average',
                      'scale': '1.0499999523162842', 'low_poly_filename': ''}],
        'battle_animations_table': [{'key': SOLDIERS, 'skeleton': 'humanoid01s'}, {'key': GTABLE, 'skeleton': 'humanoid01s'},
                                    {'key': BIGTABLE, 'skeleton': 'humanoid01s2'}],
    })


def unit_rows(g, key=KEY):
    """The rows clone_unit (+ unit_art.build) would have made for a copied general."""
    land = dict(next(r for r in g.t['land_units'] if r['key'] == SRC), key=key)
    uv = dict(g.t['unit_variants'][0], name=key, unit=key, variant=key)
    own = dict(g.t['variants'][0], variant_name=key, variant_filename=key)
    return {'main_units': [{'unit': key, 'land_unit': key, 'caste': 'lord', 'num_men': 90}], 'land_units': [land],
            'unit_variants': [uv], 'variants': [own]}


def spec(folder, **anim):
    a = {'clips': folder, 'slots': {}}
    a.update(anim)
    return {'clone_from': SRC, 'key': KEY, 'name': 'Leopard General', 'anim': a}


def build(g, files, tables, u, rows):
    log, warns = {}, []
    out = ganim.build(g, files, tables, u, rows, log, warns)
    return out, log, warns


def problem(fn):
    try:
        fn()
    except uc.Problem as e:
        return str(e)
    return ''


# ---------------------------------------------------------------- the general's own clips

def t_anim(tmp):
    files = game_files()
    tables = uanim.Tables(files)
    folder = clips_folder(tmp)
    ca_frg = copy.deepcopy(tables.frg(GTABLE))

    # older specs: nothing happens
    g = game(); rows = unit_rows(g); ref = copy.deepcopy(rows)
    for s in (spec(folder), spec(folder, slots={'1': {'own': ['my_stand.anim']}}), spec(folder, **{'for': 'bodyguards'}),
              dict(spec(folder), anim=None)):
        (e, f, o), log, warns = build(g, files, tables, s, rows)
        check('no "for" or "for: bodyguards": the general gets nothing, rows as before',
              e is None and not f and not o and rows == ref and not warns and not ganim.wanted(s), str(s.get('anim')))

    # the general alone, his CA look kept
    g = game(); before = copy.deepcopy(g.t); rows = unit_rows(g)
    (entry, frgs, own), log, warns = build(g, files, tables, spec(folder, **{'for': 'general'}), rows)
    pers = rows.get('battle_personalities', [])
    off = rows.get('land_units_officers', [])
    tk = KEY + '_general'
    check('general: his officer chain copied under the unit key, his CA look kept',
          len(pers) == 1 and pers[0]['key'] == tk and pers[0]['variant'] == GEN and len(off) == 1
          and off[0]['key'] == KEY and off[0]['officer_1'] == tk and rows['land_units'][0]['officers'] == KEY, str(pers))
    check('general: his personality plays his own table <key>_general', pers and pers[0]['man_animations_table'] == tk)
    bat = rows.get('battle_animations_table', [])
    check('general: battle_animations_table row for his table, copied from his CA one',
          len(bat) == 1 and bat[0]['key'] == tk and bat[0]['skeleton'] == 'humanoid01s', str(bat))
    check('general: the bin entry is his table, on his skeleton', entry and entry['name'] == tk and entry['skeleton'] == 'humanoid01s')
    f = uanim.read_frg(frgs.get(f'animations/animation_tables/{tk}.frg', b'\0' * 4 + b'\0' * 12)) if frgs else {'rows': []}
    by = collections.defaultdict(list)
    for r in f['rows']:
        by[r['slot']].append(r['anim'])
    check('general: his stand, walk and attack take your clips (his CA table\'s actions, by role)',
          by[1] == [f'{H}{tk}/my_stand.anim'] and len(by[10]) == 1 and by[10][0].startswith(f'{H}{tk}/my_walk')
          and by[20] == [f'{H}{tk}/my_attack.anim'], dict(by))
    check('general: his other actions keep CA\'s clips', by[30] == [H + 'gen/hu1_gen_celebrate_01.anim'])
    check('general: his walk is played at his CA walk\'s pace', any('my_walk' in p and '_slot10' in p for p in own), list(own))
    check('general: the clips go under animations/battle/humanoid01/<key>_general/',
          own and all(p.startswith(f'{H}{tk}/') for p in own), list(own))
    check('general: the bodyguards\' table is not touched', rows['land_units'][0]['man_animation'] == SOLDIERS)
    check('general: nothing of CA\'s changed (tables and records)', g.t == before and tables.frg(GTABLE) == ca_frg)
    notes = log.get('notes', [])
    check('general: the notes say it in plain words', any(n.startswith("The general's animations: his own table") for n in notes)
          and any('bodyguards keep' in n for n in notes), str(notes))
    check('general: no warning on a generic general', warns == [], str(warns))
    pk = uanim.pack('mymod', tables.ver, [entry, {'name': KEY, 'skeleton': 'humanoid01s', 'mount': '', 'fragments': [], 'tail': 0}],
                    frgs)
    names = [e['name'] for e in uanim.read_bin(uanim.read_animpack(next(iter(pk.values())))['animations/animation_tables/mymod_tables.bin'])[1]]
    check('general: the mod\'s animpack lists his table beside the unit\'s', names == [tk, KEY], str(names))

    # both: P0 already copied his personality (he wears the model); that row gets the table, no second one
    g = game(); rows = unit_rows(g)
    hc.apply(g, {'clone_from': SRC, 'key': KEY, 'art': {'wearer': 'general'}}, rows, {}, [])
    (entry, frgs, own), log, warns = build(g, files, tables, spec(folder, **{'for': 'both'}), rows)
    pers = rows.get('battle_personalities', [])
    check('both + he wears the model: the copied figure (his model) plays his own table, one personality row',
          len(pers) == 1 and pers[0]['variant'] == tk and pers[0]['man_animations_table'] == tk
          and len(rows['land_units_officers']) == 1, str(pers))

    # the page's own choice of his actions
    g = game(); rows = unit_rows(g)
    (entry, frgs, own), log, warns = build(g, files, tables, spec(folder, general_slots={'20': {'own': ['my_attack.anim'], 'mode': 'add'}}), rows)
    f = uanim.read_frg(frgs[f'animations/animation_tables/{tk}.frg'])
    by = collections.defaultdict(list)
    for r in f['rows']:
        by[r['slot']].append(r['anim'])
    check('general_slots from the page: only those actions change ("add" keeps CA\'s too)',
          by[20] == [H + 'gen/hu1_gen_attack_01.anim', f'{H}{tk}/my_attack.anim'] and by[1] == [H + 'gen/hu1_gen_stand_01.anim', H + 'gen/hu1_gen_stand_02.anim'],
          dict(by))

    # problems and warnings
    g = game(); rows = unit_rows(g)
    s = dict(spec(folder, **{'for': 'general'}), clone_from='phar_main_nat_royal_khopesh_guards')
    check('a regular unit: plain problem', 'not a general' in problem(lambda: build(g, files, tables, s, rows)))
    g = game(mount='phar_gen_egy_horse_medium'); rows = unit_rows(g)
    # round 8 (separate AI "mountedgen", general_mounted.py): a general riding as the unit's officer now gets his own
    # table (test_mountedgen.py covers chariot and horse generals); only a mount with no officer chain is refused
    (e, _f, _o), _log, _w = build(g, files, tables, spec(folder, **{'for': 'general'}), rows)
    check('a general riding as the unit\'s officer: his own table (round 8, was refused)',
          e is not None and any(r['key'] == KEY + '_general' for r in rows.get('battle_personalities', [])))
    g = game(gen_table=BIGTABLE); rows = unit_rows(g)
    (_e, _f, _o), log, warns = build(g, files, tables, spec(folder, **{'for': 'general'}), rows)
    check('a legendary lord\'s bigger skeleton: a warning', any('humanoid01s2' in w for w in warns), str(warns))
    g = game(); rows = unit_rows(g)
    nofit = clips_folder(tmp, roles=(('wave', '', 1.0, 0.0),))
    (e, _f, _o), log, warns = build(g, files, tables, spec(nofit, **{'for': 'general'}), rows)
    check('clips without a role he has: a warning, he keeps CA\'s', e is None and any('keeps CA' in w for w in warns), str(warns))
    g = game(); g.t['battle_animations_table'].append({'key': KEY + '_general', 'skeleton': 'humanoid01s'}); rows = unit_rows(g)
    check('his table name already in the game: plain problem',
          'already has an animation table' in problem(lambda: build(g, files, tables, spec(folder, **{'for': 'general'}), rows)))
    g = game(); rows = unit_rows(g)
    check('"for" must be a known choice', 'one of' in problem(lambda: build(g, files, tables, spec(folder, **{'for': 'horse'}), rows)))
    s = spec('', **{'for': 'general'}); s['anim']['general_slots'] = {'1': {'own': ['my_stand.anim']}}
    check('general clips without a clips folder: plain problem', 'folder of your clips' in problem(lambda: build(g, files, tables, s, rows)))

    # one hero figure: he is the unit, so his clips are the unit's table
    g = game(); rows = unit_rows(g)
    single = dict(spec(folder, **{'for': 'general'}), hero={'single': True})
    hc.make_single(g, single, rows, {}, [])
    (entry, frgs, own), log, warns = build(g, files, tables, single, rows)
    f = uanim.read_frg(frgs[f'animations/animation_tables/{KEY}.frg'])
    check('one hero figure: his clips become the unit\'s own table, built on his CA table',
          rows['land_units'][0]['man_animation'] == KEY and entry['name'] == KEY
          and any(r['anim'] == H + 'gen/hu1_gen_celebrate_01.anim' for r in f['rows'])
          and not rows.get('battle_personalities'), str(rows['land_units'][0].get('man_animation')))
    g = game(); rows = unit_rows(g)
    both = dict(spec(folder, **{'for': 'both'}, slots={'1': {'own': ['my_stand.anim']}}), hero={'single': True})
    hc.make_single(g, both, rows, {}, [])
    check('one hero figure with clips for the bodyguards too: choose one',
          'not both' in problem(lambda: build(g, files, tables, both, rows)))


# ---------------------------------------------------------------- the editor's endpoint and wiring

def t_editor(tmp):
    import editor
    obj = editor.Data.__new__(editor.Data)
    obj.lock = threading.Lock()
    obj.gdb = game()
    obj._animtab = uanim.Tables(game_files())
    folder = clips_folder(tmp)
    r = obj.anim_general(SRC, folder)
    check('/api/anim/general: his figure, his table and its actions filled by role',
          r['general'] == GEN and r['table'] == GTABLE and r['skeleton'] == 'humanoid01s' and r['actions'] == 4
          and sorted(r['slots']) == ['1', '10', '20'] and r['lines'], str(r))
    check('/api/anim/general without a folder: just his table', obj.anim_general(SRC, '')['slots'] == {})
    check('/api/anim/general on a regular unit: plain problem',
          'not a general' in problem(lambda: obj.anim_general('phar_main_nat_royal_khopesh_guards', folder)))
    src = open(os.path.join(HERE, 'editor.py'), encoding='utf-8').read()
    check('editor: builds the general\'s table into the mod\'s animpack',
          'ganim.build(self.gdb, self.files, self._anim_tables(), u, rows, log, warns)' in src and "'/api/anim/general'" in src)
    check('editor: one ArtSetCopies shared by the map figure (D9) and the portrait and card, after the general types',
          'camp_copies = gart.ArtSetCopies(self.gdb, all_rows)' in src and 'copies=camp_copies)' in src
          and src.index("for gspec in spec.get('generals')") < src.index('camp_copies = gart.ArtSetCopies')
          < src.index('ucfig.apply_all(') < src.index('gart.apply_all('))
    html = open(os.path.join(HERE, 'editor.html'), encoding='utf-8').read()
    check('page: "Animations for" and the campaign tick, saved in the spec',
          'id="afor"' in html and 'id="camplook"' in html and 'o.anim.for = u.anim.for' in html
          and 'o.anim.general_slots' in html and '{ campaign: true }' in html)


# ---------------------------------------------------------------- campaign portrait and card

SET = 'phar_main_art_set_egy_gen_axe_medium'
SET2 = 'phar_main_art_set_egy_gen_spear_light'
TYPE = 'phar_main_general_egy'
CARD = 'my_mod_leopard_general'
OTHER = 'phar_main_bodyguard_egy_spear_light_average'


def camp_game(portrait='phar_main_bodyguard_hero_egy_gen_axe_medium_average_body1_default', card=None):
    card = portrait if card is None else card
    return G({
        'main_units': [{'unit': SRC, 'caste': 'lord', 'land_unit': SRC}, {'unit': OTHER, 'caste': 'lord', 'land_unit': OTHER}],
        'agent_subtypes': [{'key': TYPE, 'names_group': '', 'associated_unit_override': ''}],
        'faction_agent_permitted_subtypes': [{'agent': 'general', 'faction': 'phar_main_ramesses', 'subtype': TYPE, 'campaign': ''}],
        'factions': [{'key': 'phar_main_ramesses'}],
        'names_groups': [],
        'campaign_character_art_sets': [
            {'agent_type': 'general', 'art_set_id': SET, 'culture': 'phar_main_clt_kemet', 'subculture': '', 'faction': '',
             'is_custom': False, 'is_male': True, 'agent_subtype': TYPE, 'campaign_map_scale': 1.0, 'main_unit': SRC},
            {'agent_type': 'general', 'art_set_id': SET2, 'culture': 'phar_main_clt_kemet', 'subculture': '', 'faction': '',
             'is_custom': False, 'is_male': True, 'agent_subtype': TYPE, 'campaign_map_scale': 1.0, 'main_unit': OTHER}],
        'campaign_character_arts': [
            {'art_set_id': SET, 'level': 0, 'age': 0, 'portrait': portrait, 'season': '', 'uniform': 'phar_gen_axe_uniform',
             'card': card, 'id': 1001, 'land_animation': 'phar_general', 'vo_actor_group': 'egy', 'weight': 1},
            {'art_set_id': SET, 'level': 0, 'age': 50, 'portrait': portrait, 'season': '', 'uniform': 'phar_gen_axe_uniform_old',
             'card': card, 'id': 1002, 'land_animation': 'phar_general', 'vo_actor_group': 'egy', 'weight': 1},
            {'art_set_id': SET2, 'level': 0, 'age': 0, 'portrait': 'spear_body1', 'season': '', 'uniform': 'u2',
             'card': 'spear_body1', 'id': 1003, 'land_animation': 'phar_general', 'vo_actor_group': 'egy', 'weight': 1}],
        gc.JUNC: [
            {'agent_subtypes': TYPE, 'campaign': '', 'commanded_unit': SRC, 'culture': '', 'equipped_weapon_type': 'phar_main_weapon_axe',
             'equipped_armor_type': 'phar_main_armour_medium', 'equipped_shield_type': '', 'equipped_mount_type': '', 'factions': '', 'art_set': SET},
            {'agent_subtypes': TYPE, 'campaign': '', 'commanded_unit': SRC, 'culture': '', 'equipped_weapon_type': 'phar_main_weapon_axe',
             'equipped_armor_type': 'phar_main_armour_heavy', 'equipped_shield_type': '', 'equipped_mount_type': '', 'factions': '', 'art_set': SET},
            {'agent_subtypes': TYPE, 'campaign': '', 'commanded_unit': OTHER, 'culture': '', 'equipped_weapon_type': 'phar_main_weapon_spear',
             'equipped_armor_type': '', 'equipped_shield_type': '', 'equipped_mount_type': '', 'factions': '', 'art_set': SET2}],
    })


def png(w, h):
    return b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + b'IHDR' + struct.pack('>II', w, h) + b'\x08\x06\0\0\0'


class Overlay:
    """unit_art._Overlay's shape: the pack's own files (mine) over the game's."""
    def __init__(self, game, mine):
        self.files, self.mine = game, mine

    def exists(self, p):
        return p in self.mine or self.files.exists(p)

    def read(self, p):
        return self.mine[p] if p in self.mine else self.files.read(p)


def our_pictures(card=CARD, sizes=None):
    sizes = sizes or gart.CA_SIZES
    out = {f'ui/units/{f}/{card}.png': png(w, h) for f, (w, h) in __import__('unit_card').SIZES.items()}
    out.update({f'ui/units/{f}/{card}.png': png(w, h) for f, (w, h) in sizes.items()})
    return out


def camp_unit(key=KEY, bodyguard_for=(TYPE,), **portrait):
    u = {'clone_from': SRC, 'key': key, 'name': 'Leopard General', 'portrait': dict({'campaign': True}, **portrait)}
    if bodyguard_for:
        u['bodyguard_for'] = list(bodyguard_for)
    return u


def camp_run(g, units, files, gspecs=(), order=('figure', 'portrait'), unit_rows=None):
    """What the editor does: each unit's rows and section 6 overrides, new general types, then (after both loops) the
    map figure (D9) and the portrait and card, sharing one ArtSetCopies."""
    all_rows, ch_over = collections.defaultdict(list), collections.defaultdict(list)
    logs, warns = [], []
    for u in units:
        rows = unit_rows(u) if unit_rows else {'main_units': [{'unit': u['key'], 'caste': 'lord'}],
                                                'unit_variants': [{'unit': u['key'], 'variant': u['key'], 'unit_card': CARD}]}
        for t, rs in rows.items():
            all_rows[t] += rs
        logs.append({'key': u['key'], 'copied': [], 'skipped': [], 'factions': [], 'own_copies': [], 'notes': []})
        if u.get('bodyguard_for'):
            ch_over[gc.JUNC] += gc.bodyguard_rows(g, u, u['key'], {})
    for gs in gspecs:
        out, _rem, _loc = gc.clone_general(g, None, gs, {u['key'] for u in units}, ['phar_main_ramesses'], {}, warns)
        for t, rs in out.items():
            all_rows[t] += rs
    copies = gart.ArtSetCopies(g, all_rows)
    probs, files_out = [], {}
    for step in order:
        if step == 'figure':
            probs += ucfig.apply_all(g, Files({}), units, all_rows, ch_over, logs, warns, copies=copies)
        else:
            p, f = gart.apply_all(g, files, units, all_rows, ch_over, logs, warns, copies=copies)
            probs += p
            files_out.update(f)
    return all_rows, ch_over, logs, warns, probs, files_out


def notes_of(logs, key=KEY):
    return next((x['notes'] for x in logs if x['key'] == key), [])


def t_campaign():
    check('value_for: a bare name stays bare, a path keeps CA\'s folder and extension, empty stays empty',
          gart.value_for('phar_x_body1_default', 'mine') == 'mine'
          and gart.value_for('ui/units/portholes/phar_x.png', 'mine') == 'ui/units/portholes/mine.png'
          and gart.value_for('ui\\portraits\\phar_x', 'mine') == 'ui/portraits/mine' and gart.value_for('', 'mine') == '')

    # not asked: nothing
    g = camp_game(); u = camp_unit(); del u['portrait']['campaign']
    a, o, logs, warns, probs, out = camp_run(g, [u], Overlay(Files({}), our_pictures()))
    check('no campaign tick: no art rows, section 6 overrides keep CA\'s art set',
          not out and not probs and not warns and not a.get(gart.SETS) and not a.get(gart.ARTS)
          and all(j['art_set'] == SET for j in o[gc.JUNC]))
    check('wanted(): only "campaign" asks for it', not gart.wanted({'portrait': {'mode': 'render'}}) and gart.wanted(camp_unit()))

    # section 6 (bodyguard_for), CA's bare names
    g = camp_game(); before = copy.deepcopy(g.t)
    a, o, logs, warns, probs, out = camp_run(g, [camp_unit()], Overlay(Files({}), our_pictures()))
    sets, arts = a.get(gart.SETS, []), a.get(gart.ARTS, [])
    nid = f'{SET}_{KEY}'
    check('section 6: one new art set per CA art set, main_unit = the unit',
          not probs and len(sets) == 1 and sets[0]['art_set_id'] == nid and sets[0]['main_unit'] == KEY
          and sets[0]['agent_subtype'] == TYPE and sets[0]['is_custom'] is False, str(sets))
    check('section 6: both of its looks copied (ages), portrait and card = the unit\'s card, uniform kept',
          len(arts) == 2 and all(x['art_set_id'] == nid and x['portrait'] == CARD and x['card'] == CARD for x in arts)
          and [x['uniform'] for x in arts] == ['phar_gen_axe_uniform', 'phar_gen_axe_uniform_old'], str(arts))
    ids = [x['id'] for x in arts]
    check('section 6: fresh art ids, none of CA\'s', len(set(ids)) == 2 and not set(ids) & {1001, 1002, 1003}, str(ids))
    check('section 6: both junction overrides point at the new art set, still commanding the unit',
          len(o[gc.JUNC]) == 2 and all(j['art_set'] == nid and j['commanded_unit'] == KEY for j in o[gc.JUNC]), str(o[gc.JUNC]))
    check('section 6: no extra files when the names are bare (card and portrait are in the pack already)', out == {})
    check('section 6: nothing of CA\'s changed', g.t == before)
    n = notes_of(logs)
    check('section 6: the note says what CA\'s rows hold (to confirm on the PC) and what was pointed where',
          any('a bare name' in x and CARD in x and "stays CA's" in x for x in n) and warns == [], str(n) + str(warns))

    # CA's values as paths
    g = camp_game(portrait='ui/units/portholes/phar_x_body1.png', card='ui/portraits/cards/phar_x_body1.png')
    files = Overlay(Files({}), our_pictures())
    a, o, logs, warns, probs, out = camp_run(g, [camp_unit()], files)
    x = a[gart.ARTS][0]
    check('paths: kept in CA\'s form, CA\'s folder',
          x['portrait'] == f'ui/units/portholes/{CARD}.png' and x['card'] == f'ui/portraits/cards/{CARD}.png', str(x))
    check('paths: a folder the pack has no picture in gets the unit\'s card picture; the portrait one is there already',
          list(out) == [f'ui/portraits/cards/{CARD}.png'] and out[f'ui/portraits/cards/{CARD}.png'] == files.read(f'ui/units/icons/{CARD}.png'),
          str(list(out)))
    check('paths: the note says so', any('a path' in x for x in notes_of(logs)), str(notes_of(logs)))

    # empty values, missing pictures, odd sizes
    g = camp_game(portrait='', card='')
    a, *_ = camp_run(g, [camp_unit()], Overlay(Files({}), our_pictures()))
    check('CA\'s empty portrait and card stay empty', all(x['portrait'] == '' and x['card'] == '' for x in a[gart.ARTS]))
    a, o, logs, warns, probs, out = camp_run(camp_game(), [camp_unit()], Overlay(Files({}), {}))
    check('no card or portrait pictures: plain warnings, the rows still made',
          any('card' in w and 'may show empty' in w for w in warns) and any('section 9' in w for w in warns)
          and len(a[gart.ARTS]) == 2, str(warns))
    a, o, logs, warns, probs, out = camp_run(camp_game(), [camp_unit()], Overlay(Files({}), our_pictures(sizes={'portholes': (512, 512)})))
    check('a portrait not at CA\'s size: a note with CA\'s', any('512x512 (CA 675x1016)' in x for x in notes_of(logs)), str(notes_of(logs)))
    ca_portrait = Files({f'ui/units/portholes/{CARD}.png': png(10, 10)})   # a picked game card: CA's own portrait
    a, o, logs, warns, probs, out = camp_run(camp_game(), [camp_unit()], Overlay(ca_portrait, our_pictures()))
    check('the game\'s own portrait files are not size-checked (nor read)', not any('CA 675' in x for x in notes_of(logs)))

    # a new general type whose bodyguard is the unit
    for shared in (False, True):
        g = camp_game()
        if shared:   # CA's art set also used by another unit's combination
            g.t[gc.JUNC][2]['art_set'] = SET
        before = copy.deepcopy(g.t)
        gs = {'clone_from': TYPE, 'key': 'leopard_lords', 'name': 'Leopard lords', 'factions': ['phar_main_ramesses'],
              'bodyguards': {SRC: KEY}}
        a, o, logs, warns, probs, out = camp_run(g, [camp_unit(bodyguard_for=())], Overlay(Files({}), our_pictures()), gspecs=[gs])
        typed = f'{SET}_leopard_lords'
        mine = [j for j in a[gc.JUNC] if j['commanded_unit'] == KEY]
        other = [j for j in a[gc.JUNC] if j['commanded_unit'] == OTHER]
        looks = collections.defaultdict(list)
        for x in a[gart.ARTS]:
            looks[x['art_set_id']].append(x)
        check(f"new general type ({'shared' if shared else 'own'} art set): the unit's combinations use its copy of the "
              "type's art set, showing its pictures",
              not probs and mine and all(j['art_set'] == f'{typed}_{KEY}' for j in mine)
              and all(x['portrait'] == CARD and x['card'] == CARD for x in looks[f'{typed}_{KEY}'])
              and len(looks[f'{typed}_{KEY}']) == 2, str([j['art_set'] for j in a[gc.JUNC]]))
        check(f"new general type ({'shared' if shared else 'own'} art set): the type's own copy and the other bodyguard "
              "keep CA's pictures",
              all(x['portrait'] != CARD for k, v in looks.items() if not k.endswith(KEY) for x in v)
              and other and all(not j['art_set'].endswith(KEY) for j in other))
        ids = [x['id'] for x in a[gart.ARTS]]
        set_ids = [x['art_set_id'] for x in a[gart.SETS]]
        check(f"new general type ({'shared' if shared else 'own'} art set): every art id and art set id unique, "
              "nothing of CA's changed",
              len(ids) == len(set(ids)) and len(set_ids) == len(set(set_ids)) and g.t == before, f'{ids} {set_ids}')

    # nobody leads it
    a, o, logs, warns, probs, out = camp_run(camp_game(), [camp_unit(bodyguard_for=())], Overlay(Files({}), our_pictures()))
    check('a ticked unit no campaign general leads: one warning, no rows',
          len(warns) == 1 and 'no campaign general leads it' in warns[0] and not a.get(gart.SETS), str(warns))
    warns = []
    gart.unused_warnings([camp_unit(), dict(camp_unit(), key='b'), {'kind': 'change', 'portrait': {'campaign': True}},
                          {'key': 'c', 'portrait': {'mode': 'render'}}], {KEY}, warns)
    check('unused_warnings: only the ticked new unit not led', len(warns) == 1 and warns[0].startswith('b:'), str(warns))


# ---------------------------------------------------------------- both ticks: D9's map figure and the pictures

def t_both_ticks():
    """D9 "Also on the campaign map" (unit_campaign_figure.py) and the portrait and card tick together: one copy of
    each art set, whose looks carry both the map uniform and the unit's pictures. Uses D9's own fake game."""
    import test_campaign_figure as tcf
    CA_CARD = 'phar_main_bodyguard_hero_can_bay_axe_average_default'   # test_hero's unit card
    pics = Overlay(Files({}), our_pictures(CA_CARD))
    PORT = 'ui/portraits/' + CA_CARD   # D9's fake looks name portraits as paths (ui/portraits/x): kept in that form

    def unit(figure=True, campaign=True):
        u = tcf.spec(figure=figure)
        if campaign:
            u['portrait'] = {'campaign': True}
        return u

    def rows_of(u):
        g0 = tcf.game()
        rows = tcf.th.unit_rows(g0, u['key'])
        hc.apply(g0, u, rows, {}, [])
        return rows

    def run(u, order=('figure', 'portrait'), gspecs=()):
        g = tcf.game()
        before = copy.deepcopy(g.t)
        a, o, logs, warns, probs, out = camp_run(g, [u], pics, gspecs=gspecs, order=order, unit_rows=rows_of)
        return g, before, a, o, logs, warns, probs

    _g, _b, fig, fig_o, *_ = run(unit(campaign=False))
    _g, _b, pic, pic_o, *_ = run(unit(figure=False))
    for order in (('figure', 'portrait'), ('portrait', 'figure')):
        g, before, a, o, logs, warns, probs = run(unit(), order)
        new = f'{tcf.SET}_{KEY}'
        sets = [x['art_set_id'] for x in a[gart.SETS]]
        arts = a[gart.ARTS]
        tag = ' then '.join(order)
        check(f'both ticks ({tag}): one art set copy, no duplicate keys',
              not probs and sets == [new] and len({x['id'] for x in arts}) == len(arts) == 2
              and len(a[tcf.cf.SET_CAMP]) == 1 and len({x['uniform_name'] for x in a[tcf.cf.UNIF]}) == len(a[tcf.cf.UNIF]) == 2,
              f'{probs} {sets} {[x["id"] for x in arts]}')
        check(f'both ticks ({tag}): every look has the map uniform (D9) and the unit\'s portrait and card',
              all(x['uniform'].startswith(f'{KEY}_map_') and x['portrait'] == PORT and x['card'] == CA_CARD
                  and x['art_set_id'] == new for x in arts), str(arts))
        check(f'both ticks ({tag}): every junction row of the unit uses the one copy',
              o[gc.JUNC] and all(j['art_set'] == new for j in o[gc.JUNC]))
        strip = lambda rs: [{k: v for k, v in r.items() if k not in ('portrait', 'card', 'uniform')} for r in rs]   # noqa: E731
        check(f'both ticks ({tag}): the same rows as each tick alone, with the fields of both',
              strip(arts) == strip(fig[gart.ARTS]) == strip(pic[gart.ARTS])
              and [x['uniform'] for x in arts] == [x['uniform'] for x in fig[gart.ARTS]]
              and [(x['portrait'], x['card']) for x in arts] == [(x['portrait'], x['card']) for x in pic[gart.ARTS]]
              and a[tcf.cf.UNIF] == fig[tcf.cf.UNIF] and a[gart.SETS] == fig[gart.SETS] == pic[gart.SETS])
        check(f'both ticks ({tag}): nothing of CA\'s changed, the notes no longer say portraits stay CA\'s',
              g.t == before and not any("portraits stay CA's" in x for x in notes_of(logs))
              and not any("map figure stays CA's" in x for x in notes_of(logs)), str(notes_of(logs)))
    check('map figure tick alone: CA\'s portrait and card kept, D9\'s uniforms',
          all(x['portrait'].startswith('ui/portraits/') and x['uniform'].startswith(f'{KEY}_map_') for x in fig[gart.ARTS]))
    check('portrait tick alone: CA\'s map uniform kept, the unit\'s pictures, no agent_uniforms rows',
          all(x['uniform'].startswith('phar_uniform_') and x['portrait'] == PORT for x in pic[gart.ARTS])
          and not pic.get(tcf.cf.UNIF))
    # a new general type with both ticks: one copy of the type's art set
    gs = {'clone_from': tcf.TYPE, 'key': 'my_mod_chieftain', 'name': 'Chieftain', 'factions': ['f1'], 'bodyguards': {SRC: KEY}}

    def run_type(u):
        g = tcf.game()
        g.t['agent_subtypes'] = [{'key': tcf.TYPE, 'associated_unit_override': ''}]
        g.t['faction_agent_permitted_subtypes'] = [{'agent': 'general', 'faction': 'f1', 'subtype': tcf.TYPE, 'campaign': ''}]
        g.t['factions'] = [{'key': 'f1'}, {'key': 'phar_main_ramesses'}]
        g.t['names_groups'] = []
        all_rows, ch_over = collections.defaultdict(list), collections.defaultdict(list)
        rows = rows_of(u)
        for t, rs in rows.items():
            all_rows[t] += rs
        warns = []
        out, _r, _l = gc.clone_general(g, None, dict(gs, factions=['f1']), {KEY}, ['f1'], {}, warns)
        for t, rs in out.items():
            all_rows[t] += rs
        copies = gart.ArtSetCopies(g, all_rows)
        logs = [{'key': KEY, 'notes': []}]
        probs = ucfig.apply_all(g, tcf.files(), [u], all_rows, ch_over, logs, warns, copies=copies)
        probs += gart.apply_all(g, pics, [u], all_rows, ch_over, logs, warns, copies=copies)[0]
        return all_rows, probs
    u = unit()
    u.pop('bodyguard_for', None)
    a, probs = run_type(u)
    typed = [x['art_set_id'] for x in a[gart.SETS] if x['art_set_id'].endswith('_my_mod_chieftain')]
    mine = [x['art_set_id'] for x in a[gart.SETS] if x['art_set_id'].endswith(KEY)]
    looks = [x for x in a[gart.ARTS] if x['art_set_id'] in mine]
    check('both ticks, new general type: one copy of its art set for the unit, with uniform and pictures',
          not probs and len(mine) == 1 and mine[0] == f'{typed[0]}_{KEY}' and len(looks) == 2
          and all(x['uniform'].startswith(f'{KEY}_map_') and x['portrait'] == PORT for x in looks)
          and len({x['art_set_id'] for x in a[gart.SETS]}) == len(a[gart.SETS]), f'{probs} {mine} {typed}')


# the page's two new blocks, run in node when it is installed (skipped otherwise)
PAGE_JS = r"""const s = require('fs').readFileSync(process.argv[2], 'utf8');
const grab = name => { const i = s.indexOf('function ' + name + '('); let d = 0, j = s.indexOf('{', i);
  for (let k = j; k < s.length; k++) { if (s[k] === '{') d++; else if (s[k] === '}') { d--; if (!d) return s.slice(i, k + 1); } } };
const esc = x => String(x).replace(/</g, '&lt;');
const srcInfo = { G: { caste: 'lord' }, R: { caste: 'melee_infantry' } };
const isGeneralUnit = u => (srcInfo[u.clone_from] || {}).caste === 'lord';
const AGEN = {};
eval(grab('animForHtml') + ';' + grab('campaignLookHtml') + '; global.f1 = animForHtml; global.f2 = campaignLookHtml;');
const u = { clone_from: 'G', anim: { clips: 'C:/x', slots: {} } };
console.log(f1({ clone_from: 'R', anim: {} }) === '' ? 'ok regular: nothing' : 'BAD');
console.log(/his bodyguards/.test(f1(u)) && /keeps CA/.test(f1(u)) ? 'ok default line' : 'BAD');
u.anim.for = 'general'; console.log(/Reading the general/.test(f1(u)) ? 'ok reading' : 'BAD');
AGEN['G|C:/x'] = { table: 'hu1_warlord_axe_and_shield', skeleton: 'humanoid01s', actions: 760, slots: {} };
console.log(/press Use my clips/.test(f1(u)) ? 'ok before fill' : 'BAD');
u.anim.general_slots = { 1: {}, 2: {} }; console.log(/2 of his 760 actions/.test(f1(u)) && /agenclear/.test(f1(u)) ? 'ok filled' : 'BAD');
AGEN['G|C:/x'].skeleton = 'humanoid01s2'; console.log(/play on it as CA/.test(f1(u)) && !/stretched/.test(f1(u)) ? 'ok s2 note' : 'BAD');   // round 9 (separate AI "s2fit"): a note, not a warning
console.log(/camplook/.test(f2({ clone_from: 'G', portrait: { campaign: true } })) && /checked/.test(f2({ clone_from: 'G', portrait: { campaign: true } })) && f2({ clone_from: 'R' }) === '' && f2({ kind: 'change', clone_from: 'G' }) === '' ? 'ok campaign tick' : 'BAD');
"""


def t_page():
    node = shutil.which('node')
    if not node:
        print('[SKIP] page blocks: node is not installed')
        return
    import subprocess
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f:
        f.write(PAGE_JS)
    try:
        r = subprocess.run([node, f.name, os.path.join(HERE, 'editor.html')], capture_output=True, text=True, timeout=60)
    finally:
        os.unlink(f.name)
    lines = r.stdout.split('\n')
    ok = r.returncode == 0 and sum(ln.startswith('ok ') for ln in lines) == 7 and 'BAD' not in r.stdout
    check('page: "Animations for" and the campaign tick render as planned (7 cases)', ok, '' if ok else r.stdout + r.stderr)


def main():
    tmp = tempfile.mkdtemp(prefix='test_general2_')
    try:
        t_anim(tmp)
        t_editor(tmp)
        t_campaign()
        t_both_ticks()
        t_page()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    n = sum(RESULTS)
    print(f'{n} of {len(RESULTS)} passed')
    sys.exit(0 if n == len(RESULTS) else 1)


if __name__ == '__main__':
    main()
