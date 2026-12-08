"""Self-test of unit_campaign_figure.py (roadmap D9 P0: the general's campaign-map figure wears the own model).

Written 8 Dec 2026 by a separate AI (Claude, builder "d9"), not by this toolkit's author. Pure Python with a fake
game database shaped like the RPFM schema's tables (equipped_ancillaries_to_commanded_unit_junctions v5,
campaign_character_art_sets v7, campaign_character_arts v10, agent_uniforms v11; their rows are not on this machine,
so the values are made up in CA's style) and a campaign animation set written in AssetEditor's layout. The chain runs
through the real hero_creator.apply (D8 P0) and general_creator.bodyguard_rows, as the editor runs them.

    py test_campaign_figure.py

Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import collections
import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import unit_creator as uc   # noqa: E402
import hero_creator as hc   # noqa: E402
import general_creator as gc   # noqa: E402
import unit_campaign_figure as cf   # noqa: E402
import test_hero as th   # noqa: E402  (its fake game: a copied Canaanite axe general, D8)

RESULTS = []
KEY, SRC, GEN = th.KEY, th.SRC, th.GEN
TYPE = 'phar_main_general_can_bay'
SET = 'phar_main_art_set_can_gen_axe_heavy'
CAM = 'cam_hu1s_warlord_axe_and_shield'


def check(name, ok, detail=''):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


def cam_set(skeleton='humanoid01s', name=CAM):
    """A small campaign animation set in CA's shape: global docks and status_normal idle + run."""
    return {'version': 3, 'name': name, 'skeleton': skeleton, 'statuses': [
        {'name': 'global', 'persistent': [['animations/campaign/persistent/cam_hu1_base_persistent_metadata_0.anm.meta',
                                           'persistent', '', '', 0.0]],
         'poses': [], 'docks': [['animations/battle/humanoid01/sword_and_shield/stand/campaign/cam_hu1_sws_stand_idle_pose.anim',
                                 'dock', '', '', 0.2, 'HAND_RIGHT']]},
        {'name': 'status_normal',
         'idle': [['animations/battle/humanoid01/sword_and_shield/stand/campaign/cam_hu1_sws_stand_idle_11.anim',
                   'idle', '', '', 0.3, 1.0]],
         'porthole': [], 'selection': [], 'transitions': [],
         'actions': [['animations/battle/humanoid01/sword_and_shield/stand/campaign/cam_hu1_sws_celebrate_13.anim',
                      'action', '', '', 0.2, 'celebrate', 7, False]],
         'unk1': [], 'unknown': [], 'unk3': [],
         'locomotion': [['animations/battle/humanoid01/sword_and_shield/locomotion/campaign/cam_hu1_hippo_run_01.anim',
                         'run', '', '', 0.2, 1.0, 4.2, 3.1]]}]}


class Files:
    def __init__(self, files):
        self.f = files

    def exists(self, p):
        return p in self.f

    def read(self, p):
        return self.f[p]


def files(skeleton='humanoid01s', name=CAM):
    return Files({f'{cf.BIN_DIR}{name}.bin': cf.write_cam_bin(cam_set(skeleton, name))})


def game(land_animation=CAM, battle_filename='.', uniform_young='phar_uniform_can_gen_axe_heavy',
         extra_sets=()):
    g = th.game()
    g.t.update({
        gc.JUNC: [
            {'agent_subtypes': TYPE, 'campaign': '', 'commanded_unit': SRC, 'culture': '', 'equipped_armor_type': 'phar_main_armour_heavy',
             'equipped_mount_type': '', 'equipped_shield_type': '', 'equipped_weapon_type': 'phar_main_weapon_axe', 'factions': '',
             'subculture': '', 'equipped_bodyguard_skin_type': '', 'equipped_character_skin_type': '', 'art_set': SET},
            {'agent_subtypes': TYPE, 'campaign': '', 'commanded_unit': SRC, 'culture': '', 'equipped_armor_type': 'phar_main_armour_heavy',
             'equipped_mount_type': '', 'equipped_shield_type': 'phar_main_shield_light', 'equipped_weapon_type': 'phar_main_weapon_axe',
             'factions': '', 'subculture': '', 'equipped_bodyguard_skin_type': '', 'equipped_character_skin_type': '', 'art_set': SET},
            {'agent_subtypes': 'phar_main_general_egy', 'campaign': '', 'commanded_unit': 'phar_main_other_bodyguard', 'culture': '',
             'equipped_armor_type': '', 'equipped_mount_type': '', 'equipped_shield_type': '', 'equipped_weapon_type': '',
             'factions': '', 'subculture': '', 'equipped_bodyguard_skin_type': '', 'equipped_character_skin_type': '',
             'art_set': 'phar_main_art_set_egy_gen'}],
        cf.SETS: [{'agent_type': 'general', 'art_set_id': SET, 'culture': 'phar_main_clt_canaan', 'subculture': '', 'faction': '',
                   'is_custom': False, 'is_male': True, 'agent_subtype': TYPE, 'campaign_map_scale': 1.0, 'main_unit': SRC},
                  {'agent_type': 'general', 'art_set_id': 'phar_main_art_set_egy_gen', 'culture': '', 'subculture': '', 'faction': '',
                   'is_custom': False, 'is_male': True, 'agent_subtype': 'phar_main_general_egy', 'campaign_map_scale': 1.0,
                   'main_unit': 'phar_main_other_bodyguard'}] + list(extra_sets),
        cf.ARTS: [
            {'art_set_id': SET, 'level': 0, 'age': 0, 'portrait': 'ui/portraits/x', 'season': 'all', 'uniform': uniform_young,
             'card': 'phar_main_bodyguard_hero_can_bay_axe_average_default', 'info': '', 'sea_uniform': 'phar_uniform_ship',
             'navy_uniform': '', 'land_animation': land_animation, 'sea_animation': 'cam_heavy_ship_04', 'navy_animation': '',
             'id': 1001, 'religion': '', 'land_animation_vfx_filter': 0, 'sea_animation_vfx_filter': 0,
             'navy_animation_vfx_filter': 0, 'vo_actor_group': 'x', 'porthole_composite_scene': '', 'weight': 0},
            {'art_set_id': SET, 'level': 0, 'age': 50, 'portrait': 'ui/portraits/y', 'season': 'all',
             'uniform': 'phar_uniform_can_gen_axe_heavy_elder', 'card': 'phar_main_bodyguard_hero_can_bay_axe_average_elder',
             'info': '', 'sea_uniform': 'phar_uniform_ship', 'navy_uniform': '', 'land_animation': land_animation,
             'sea_animation': 'cam_heavy_ship_04', 'navy_animation': '', 'id': 1002, 'religion': '',
             'land_animation_vfx_filter': 0, 'sea_animation_vfx_filter': 0, 'navy_animation_vfx_filter': 0,
             'vo_actor_group': 'x', 'porthole_composite_scene': '', 'weight': 0},
            {'art_set_id': 'phar_main_art_set_egy_gen', 'level': 0, 'age': 0, 'portrait': '', 'season': 'all',
             'uniform': 'phar_uniform_egy', 'card': '', 'info': '', 'sea_uniform': '', 'navy_uniform': '', 'land_animation': CAM,
             'sea_animation': '', 'navy_animation': '', 'id': 1003, 'religion': '', 'land_animation_vfx_filter': 0,
             'sea_animation_vfx_filter': 0, 'navy_animation_vfx_filter': 0, 'vo_actor_group': 'x',
             'porthole_composite_scene': '', 'weight': 0}],
        cf.UNIF: [
            {'filename': GEN, 'uniform_name': 'phar_uniform_can_gen_axe_heavy', 'battle_filename': battle_filename,
             'campaign_porthole_filename': '', 'campaign_politician_filename': '', 'campaign_porthole_camera_settings': ''},
            {'filename': GEN + '_elder', 'uniform_name': 'phar_uniform_can_gen_axe_heavy_elder', 'battle_filename': battle_filename,
             'campaign_porthole_filename': '', 'campaign_politician_filename': '', 'campaign_porthole_camera_settings': ''},
            {'filename': 'phar_uniform_ship_v', 'uniform_name': 'phar_uniform_ship', 'battle_filename': '.',
             'campaign_porthole_filename': '', 'campaign_politician_filename': '', 'campaign_porthole_camera_settings': ''},
            {'filename': 'egy_v', 'uniform_name': 'phar_uniform_egy', 'battle_filename': '.',
             'campaign_porthole_filename': '', 'campaign_politician_filename': '', 'campaign_porthole_camera_settings': ''}],
        cf.SET_CAMP: [{'art_set_id': SET, 'campaign': 'phar_combi', 'key': 77}],
    })
    return g


def spec(wearer='general', figure=True, bodyguard_for=(TYPE,), **kw):
    s = th.spec(wearer)
    if figure:
        s['art']['campaign_figure'] = True
    if bodyguard_for:
        s['bodyguard_for'] = list(bodyguard_for)
    s.update(kw)
    return s


def build(g, s, fs=None, with_hero=True):
    """What the editor does for one unit: clone + art (fake), hero.apply, bodyguard rows, then apply_all."""
    rows = th.unit_rows(g)
    log, warns = {}, []
    if with_hero:
        hc.apply(g, s, rows, log, warns)
    all_rows, ch_over = collections.defaultdict(list), collections.defaultdict(list)
    for t, rs in rows.items():
        all_rows[t] += rs
    if s.get('bodyguard_for'):
        ch_over[gc.JUNC] += gc.bodyguard_rows(g, s, s['key'], log)
    logs = [{'key': s['key'], 'copied': [], 'skipped': [], 'factions': log.get('factions', []), 'own_copies': [],
             'notes': log.get('notes', [])}]
    probs = cf.apply_all(g, fs if fs is not None else files(), [s], all_rows, ch_over, logs, warns)
    return all_rows, ch_over, logs, warns, probs


def t_off():
    g = game(); s = spec(figure=False)
    a, o, logs, warns, probs = build(g, s)
    ref = collections.defaultdict(list)
    for t, rs in th.unit_rows(g).items():
        ref[t] += rs
    check('off: no campaign tables written', not any(a.get(t) for t in (cf.SETS, cf.ARTS, cf.UNIF, cf.SET_CAMP)), str(dict(a).keys()))
    check('off: junction rows keep CA\'s art set', all(r['art_set'] == SET for r in o[gc.JUNC]) and len(o[gc.JUNC]) == 2)
    check('off: no problems, no new notes', not probs and not any('Campaign map' in n for n in logs[0]['notes']), str(probs))
    check('off: a change-kind unit with the tick is ignored',
          cf.apply_all(g, files(), [{'kind': 'change', 'unit': SRC, 'art': {'campaign_figure': True}}], a, o, [], []) == [])


def t_on():
    g = game(); before = copy.deepcopy(g.t); s = spec()
    a, o, logs, warns, probs = build(g, s)
    sets, arts, unif = a[cf.SETS], a[cf.ARTS], a[cf.UNIF]
    new_set = f'{SET}_{KEY}'
    check('on: no problems', not probs, str(probs))
    check('on: one art set copied, main_unit = the unit, CA\'s map scale and type',
          len(sets) == 1 and sets[0]['art_set_id'] == new_set and sets[0]['main_unit'] == KEY
          and sets[0]['campaign_map_scale'] == 1.0 and sets[0]['agent_subtype'] == TYPE, str(sets))
    check('on: both looks (young, elder) copied with fresh ids',
          len(arts) == 2 and {r['age'] for r in arts} == {0, 50} and all(r['art_set_id'] == new_set for r in arts)
          and not ({r['id'] for r in arts} & {1001, 1002, 1003}) and len({r['id'] for r in arts}) == 2, str([r['id'] for r in arts]))
    check('on: the looks keep CA\'s portraits, cards, land animation set and sea uniform',
          all(r['land_animation'] == CAM and r['sea_uniform'] == 'phar_uniform_ship' for r in arts)
          and sorted(r['card'] for r in arts) == sorted(r['card'] for r in g.t[cf.ARTS][:2]))
    names = {r['uniform_name'] for r in unif}
    check('on: one map uniform per CA uniform, named <key>_map_<n>, wearing <key>_general',
          names == {f'{KEY}_map_1', f'{KEY}_map_2'} and all(r['filename'] == KEY + '_general' for r in unif), str(unif))
    check('on: the looks point at the new uniforms', {r['uniform'] for r in arts} == names)
    check('on: battle_filename left at CA\'s default where CA leaves it empty', all(r['battle_filename'] == '.' for r in unif))
    check('on: every junction row of the unit uses the copy', len(o[gc.JUNC]) == 2 and all(r['art_set'] == new_set for r in o[gc.JUNC]))
    check('on: the art set\'s campaign row is copied with a fresh key',
          len(a[cf.SET_CAMP]) == 1 and a[cf.SET_CAMP][0]['art_set_id'] == new_set and a[cf.SET_CAMP][0]['key'] != 77, str(a[cf.SET_CAMP]))
    check('on: nothing of CA\'s changed', g.t == before)
    notes = logs[0]['notes']
    check('on: the notes say the map figure, the animation set and its skeleton',
          any('Campaign map figure' in n for n in notes) and any(CAM in n and 'humanoid01s' in n for n in notes), str(notes))
    check('on: no warning for a humanoid01s set', not [w for w in warns if 'stretched' in w], str(warns))
    # the written tables keep every field of CA's rows (so uc.write_pack finds all fields)
    check('on: copied rows have CA\'s fields', set(sets[0]) == set(g.t[cf.SETS][0]) and set(arts[0]) == set(g.t[cf.ARTS][0])
          and set(unif[0]) == set(g.t[cf.UNIF][0]))


def t_battle_filename():
    g = game(battle_filename=GEN)
    a, o, logs, warns, probs = build(g, spec())
    check('battle_filename: where CA fills it, it wears the own model too', all(r['battle_filename'] == KEY + '_general' for r in a[cf.UNIF]))


def t_both():
    g = game()
    a, o, logs, warns, probs = build(g, spec('both'))
    check('both: the general and his bodyguards wearing it also works', not probs and len(a[cf.SETS]) == 1, str(probs))


def t_new_general_type():
    """A new general type (general_creator) whose bodyguard is the unit: junction rows and art set are new rows."""
    g = game(); s = spec(bodyguard_for=())
    rows = th.unit_rows(g); log, warns = {}, []
    hc.apply(g, s, rows, log, warns)
    gspec = {'clone_from': TYPE, 'key': 'my_mod_chieftain', 'name': 'Chieftain', 'factions': [], 'bodyguards': {SRC: KEY}}
    g.t['agent_subtypes'] = [{'key': TYPE, 'associated_unit_override': ''}]
    g.t['faction_agent_permitted_subtypes'] = [{'agent': 'general', 'faction': 'f1', 'subtype': TYPE, 'campaign': ''}]
    g.t['factions'] = [{'key': 'f1'}]
    g.t['names_groups'] = []
    gen_rows, rem, loc = gc.clone_general(g, None, gspec, {KEY}, ['f1'], {}, warns)
    all_rows, ch_over = collections.defaultdict(list), collections.defaultdict(list)
    for src in (rows, gen_rows):
        for t, rs in src.items():
            all_rows[t] += rs
    before_sets = [dict(r) for r in all_rows[cf.SETS]]
    probs = cf.apply_all(g, files(), [s], all_rows, ch_over, [], warns)
    mine = [r for r in all_rows[gc.JUNC] if r['commanded_unit'] == KEY]
    copied = before_sets[0]['art_set_id'] if before_sets else '?'
    check('new general type: its junction rows use a copy of its own (copied) art set',
          not probs and mine and all(r['art_set'] == f'{copied}_{KEY}' for r in mine), f"{probs} {[r['art_set'] for r in mine]}")
    new = [r for r in all_rows[cf.SETS] if r['art_set_id'] == f'{copied}_{KEY}']
    check('new general type: the copy keeps the new type', len(new) == 1 and new[0]['agent_subtype'] == 'my_mod_chieftain', str(new))


def t_nobody_leads():
    g = game()
    a, o, logs, warns, probs = build(g, spec(bodyguard_for=()))
    check('nobody leads it: a warning, no rows, no problem',
          not probs and not a.get(cf.SETS) and any('no general leads this unit' in w for w in warns), str(warns))


def t_wrong_wearer():
    g = game()
    a, o, logs, warns, probs = build(g, spec('bodyguards'))
    check('bodyguards wear it: a plain problem asks for the general', len(probs) == 1 and 'choose who wears it' in probs[0], str(probs))


def t_unit_failed():
    g = game(); s = spec()
    all_rows, ch_over = collections.defaultdict(list), collections.defaultdict(list)
    probs = cf.apply_all(g, files(), [s], all_rows, ch_over, [], [])
    check('unit did not build: nothing more is said', probs == [] and not all_rows.get(cf.SETS), str(probs))


def t_no_general_variant():
    g = game()
    a, o, logs, warns, probs = build(g, spec(), with_hero=False)
    check('no <key>_general variant: a plain problem', len(probs) == 1 and 'was not made' in probs[0], str(probs))


def t_big_skeleton():
    g = game(land_animation='cam_hu1s2_warlord_axe_and_shield')
    a, o, logs, warns, probs = build(g, spec(), fs=files('humanoid01s2', 'cam_hu1s2_warlord_axe_and_shield'))
    check('hu1s2 set: a warning about the bigger skeleton', any('stretched' in w and 'humanoid01s2' in w for w in warns), str(warns))
    a, o, logs, warns, probs = build(g, spec(), fs=Files({}))
    check('hu1s2 set not readable: still warned from its name, and the notes say the file was not found',
          any('stretched' in w for w in warns) and any('not found' in n for n in logs[0]['notes']), str(logs[0]['notes']))
    g = game()
    a, o, logs, warns, probs = build(g, spec(), fs=Files({}))
    check('unreadable normal set: no warning, a note only', not [w for w in warns if 'stretched' in w] and not probs)


def t_missing_uniform():
    g = game(uniform_young='phar_uniform_missing')
    a, o, logs, warns, probs = build(g, spec())
    young = next(r for r in a[cf.ARTS] if r['age'] == 0)
    check('uniform not in agent_uniforms: that look stays CA\'s, with a warning',
          young['uniform'] == 'phar_uniform_missing' and any('not in agent_uniforms' in w for w in warns), str(warns))
    g = game(uniform_young='')
    a, o, logs, warns, probs = build(g, spec())
    check('look without a uniform: counted in a warning', any('1 of art set' in w for w in warns), str(warns))


def t_bin():
    s = cam_set()
    b = cf.write_cam_bin(s)
    r = cf.read_cam_bin(b)
    check('bin: reads back name, skeleton, statuses', r['name'] == CAM and r['skeleton'] == 'humanoid01s'
          and [x['name'] for x in r['statuses']] == ['global', 'status_normal'], str(r['statuses'][:1]))
    check('bin: entries read back (strings, floats, ints, flag)',
          r['statuses'][1]['actions'][0][5:] == ['celebrate', 7, False]
          and abs(r['statuses'][1]['locomotion'][0][6] - 4.2) < 1e-6 and r['statuses'][0]['docks'][0][5] == 'HAND_RIGHT')
    check('bin: written again, the same bytes', cf.write_cam_bin(r) == b)
    check('bin: header as AssetEditor writes it (version 3, table offset, 1, 0, 1)',
          b[:4] == (3).to_bytes(4, 'little') and int.from_bytes(b[8:12], 'little') == 1 and int.from_bytes(b[12:16], 'little') == 0)
    check('bin: clip list', len(cf.cam_clips(r)) == 5 and cf.cam_clips(r)[0].endswith('.anm.meta'), str(cf.cam_clips(r)))
    for bad, what in ((b[:30], 'cut short'), (b'\x02\x00\x00\x00' + b[4:], 'version 2')):
        try:
            cf.read_cam_bin(bad); ok = False
        except uc.Problem:
            ok = True
        check(f'bin: {what} is a plain problem', ok)
    skel, note = cf.set_skeleton(files(), CAM)
    check('bin: the set\'s skeleton read through the game files', skel == 'humanoid01s' and '5 clips' in note, note)


def t_two_units_one_set():
    """Two ticked units copied from the same general: each gets its own copy of the art set."""
    g = game()
    s1 = spec(); s2 = spec(key=KEY + '_b', name='B')
    all_rows, ch_over = collections.defaultdict(list), collections.defaultdict(list)
    warns = []
    for s in (s1, s2):
        rows = th.unit_rows(g, s['key'])
        hc.apply(g, s, rows, {}, warns)
        for t, rs in rows.items():
            all_rows[t] += rs
    ch_over[gc.JUNC] += gc.bodyguard_rows(g, s1, s1['key'], {})
    other = [dict(r, commanded_unit=s2['key'], equipped_weapon_type='phar_main_weapon_spear') for r in g.t[gc.JUNC][:1]]
    ch_over[gc.JUNC] += other
    probs = cf.apply_all(g, files(), [s1, s2], all_rows, ch_over, [], warns)
    ids = [r['art_set_id'] for r in all_rows[cf.SETS]]
    uni = [r['uniform_name'] for r in all_rows[cf.UNIF]]
    check('two units: two art set copies, distinct uniforms and ids',
          not probs and len(ids) == 2 and len(set(ids)) == 2 and len(set(uni)) == len(uni) == 4
          and len({r['id'] for r in all_rows[cf.ARTS]}) == 4, f'{probs} {ids} {uni}')


def t_table_unreadable():
    class Broken(th.G):
        def table(self, t):
            if t == cf.UNIF:
                raise ValueError('unknown table version 12')
            return super().table(t)
    g = game(); g.__class__ = Broken
    a, o, logs, warns, probs = build(g, spec())
    check('a campaign table the editor cannot decode: one plain problem, no crash',
          len(probs) == 1 and 'could not be read' in probs[0] and not a.get(cf.SETS), str(probs))


# ---------------------------------------------------------------- round 6 (separate AI, builder "polish"): elder model

def _fake_art_build(gdb, files, u, rows, mod, warns, log):
    """Stands in for unit_art.build (no model files here): the variant and files it would make under u['key']."""
    k = u['key']
    rows.setdefault('variants', []).append({'variant_name': k, 'variant_filename': k, 'low_poly_filename': '', 'scale': 1.0})
    log.setdefault('notes', []).append(f"Own model: {u['art']['folder']}/old.rigid_model_v2")
    return {f'variantmeshes/variantmeshdefinitions/{k}.variantmeshdefinition': b'<x/>'}


def build_elder(g, s, folder='C:/mods/old_general'):
    """build() with general_elder.build run after hero_creator.apply, as editor.py does."""
    import general_elder as ge
    import unit_art
    real = unit_art.build
    unit_art.build = _fake_art_build
    try:
        if folder:
            s['art']['elder_folder'] = folder
        rows = th.unit_rows(g)
        log, warns = {}, []
        hc.apply(g, s, rows, log, warns)
        made = ge.build(g, None, s, rows, 'my_mod', warns, log)
    finally:
        unit_art.build = real
    all_rows, ch_over = collections.defaultdict(list), collections.defaultdict(list)
    for t, rs in rows.items():
        all_rows[t] += rs
    ch_over[gc.JUNC] += gc.bodyguard_rows(g, s, s['key'], log)
    logs = [{'key': s['key'], 'copied': [], 'skipped': [], 'factions': [], 'own_copies': [], 'notes': log.get('notes', [])}]
    probs = cf.apply_all(g, files(), [s], all_rows, ch_over, logs, warns)
    return all_rows, logs, warns, probs, made


def t_elder():
    import general_elder as ge
    g = game(); before = copy.deepcopy(g.t)
    a, logs, warns, probs, made = build_elder(g, spec())
    ev = ge.variant_name(KEY)
    gen = next(r for r in a['variants'] if r['variant_name'] == KEY + '_general')
    old = next((r for r in a['variants'] if r['variant_name'] == ev), None)
    check('elder: the elder model is built under <key>_elder and its general variant added at the general\'s scale',
          not probs and old is not None and old['variant_filename'] == KEY + '_elder' and old.get('scale') == gen.get('scale')
          and any(p.endswith(f'{KEY}_elder.variantmeshdefinition') for p in made)
          and not any(r['variant_name'] == KEY + '_elder' for r in a['variants']), f'{probs} {old} {list(made)}')
    by = {r['uniform']: r for r in a[cf.ARTS]}
    unif = {r['uniform_name']: r for r in a[cf.UNIF]}
    young = next(r for r in a[cf.ARTS] if r['age'] == 0)
    elder = next(r for r in a[cf.ARTS] if r['age'] == 50)
    check('elder: the old look\'s map uniform wears the elder model, the young look the unit\'s',
          unif[elder['uniform']]['filename'] == ev and unif[young['uniform']]['filename'] == KEY + '_general', str(unif))
    notes = ' '.join(logs[0]['notes'])
    check('elder: the notes say old generals wear the elder model', 'wear your elder model' in notes and 'Elder model' in notes,
          notes[-400:])
    check('elder: nothing of CA\'s changed', g.t == before and len(by) == 2)


def t_elder_absent():
    g = game()
    a, logs, warns, probs, made = build_elder(g, spec(), folder='')
    notes = ' '.join(logs[0]['notes'])
    check('no elder folder: every look wears the one model (as before) and the note says how to dress old generals',
          not made and all(r['filename'] == KEY + '_general' for r in a[cf.UNIF])
          and 'wear the same model as young ones' in notes and 'elder model folder' in notes, notes[-300:])


def t_elder_without_tick():
    import general_elder as ge
    g = game()
    s = spec(figure=False)
    s['art']['elder_folder'] = 'C:/x'
    rows, log, warns = th.unit_rows(g), {}, []
    hc.apply(g, s, rows, log, warns)
    made = ge.build(g, None, s, rows, 'my_mod', warns, log)
    check('elder folder without the campaign-map tick: nothing built, a plain warning', not made
          and any("Also on the campaign map" in w for w in warns), str(warns))
    s2 = spec(wearer='bodyguards')
    s2['art']['elder_folder'] = 'C:/x'
    try:
        ge.build(g, None, s2, th.unit_rows(g), 'my_mod', [], {})
        check('elder folder when the bodyguards wear the model: a plain problem', False)
    except uc.Problem as e:
        check('elder folder when the bodyguards wear the model: a plain problem', 'old general' in str(e), str(e))
    check('elder: CA\'s look names decide what is elder',
          ge.is_elder({'uniform': 'phar_uniform_x_elder'}) and not ge.is_elder({'uniform': 'phar_uniform_x'})
          and ge.is_elder({'uniform': 'u'}, {'uniform_name': 'u', 'filename': 'phar_main_bodyguard_hero_x_elder'}))


if __name__ == '__main__':
    for f in (t_off, t_on, t_battle_filename, t_both, t_new_general_type, t_nobody_leads, t_wrong_wearer, t_unit_failed,
              t_no_general_variant, t_big_skeleton, t_missing_uniform, t_bin, t_two_units_one_set,
              t_table_unreadable, t_elder, t_elder_absent, t_elder_without_tick):   # t_elder*: round 6 ("polish")
        try:
            f()
        except Exception as e:   # a crash is a FAIL with its reason
            import traceback
            traceback.print_exc()
            check(f.__name__ + ' ran', False, repr(e))
    print(f'{sum(RESULTS)}/{len(RESULTS)} passed')
    sys.exit(0 if all(RESULTS) else 1)
