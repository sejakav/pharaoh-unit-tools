"""Point-and-click unit editor for Total War: Pharaoh Dynasties.

Double-click 'Unit Editor.bat' (or run: py editor.py). It reads your game's own data, opens in your browser
at http://127.0.0.1:<port>, and runs only on this computer. Every unit goes through unit_creator's checks
before a pack is written.
"""
import json, os, re, sys, pickle, threading, webbrowser, socket, collections, traceback, shutil
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import packindex, dbcodec, ron, unit_creator as uc, item_creator as ic, tech_creator as tc, loading_creator as lc, faction_creator as fc, campaign_creator as cc, map_creator as mc, province_creator as pc, region_creator as rc, \
    recruit_creator as rcr, area_creator as ac, unit_changer as uch, general_creator as gc, building_creator as bc, event_creator as evc, deity_creator as dc, legacy_creator as lgc, economy_creator as ecc, clash_check as cl, bundle_creator as bdc, script_common as sco
import unit_art as ua   # own unit models and textures (B7; added by a separate AI, see unit_art.py)
import unit_card as ucard   # unit cards (added by a separate AI, see unit_card.py)
import unit_card_render as ucr   # cards rendered from the unit in Blender (same)
import hero_creator as hero   # the general wears the own model (separate AI "d8", see hero_creator.py, D8 P0)
import unit_look as ulook   # a unit's look mixed from the game's parts (same)
import unit_anim as uanim   # a unit's own animation table (same)
import game_state, plain_errors, editor_control, unit_library as ulib   # A5 safer building, A3 library (separate AI, builder ux)
import unit_checks as uchecks   # checks before building (same, A7)
import anim_preview as apv   # clip previews rendered in Blender (same, A4)
import unit_steps as usteps   # A10 guided new-unit steps (separate AI, builder a10)
import unit_portrait as uportrait   # general portraits, copied or rendered (separate AI, builder portrait, D8 P1)
import unit_chariot as uchar   # D10 chariot crew: read-out and own looks (separate AI, builder "chariot")
import unit_campaign_figure as ucfig   # D9 P0 the general's campaign-map figure wears the own model (separate AI, builder "d9")
import unit_crew_anim as ucrew   # D10 P1 chariot crew's own animations (separate AI, builder "chariot2")
import unit_chariot_body as ucbody   # D10 P3 your own chariot body (separate AI, builder "chariotbody")
import general_anim as ganim, general_art as gart   # the general's own clips; his campaign portrait and card (separate AI, builder general2, D8)
import general_mounted as gmount, campaign_clips as cclips   # chariot/horse generals wear the model; his own map clips (separate AI "mountedgen", round 8)
import unit_horse as uhorse   # D10 P3 your own horses (separate AI, builder "horse")
import unit_horse_anim as uhanim   # D10 P3 P1 your own horse clips (separate AI, builder "horseanim")
import general_elder as gelder   # the old general's elder model on the campaign map (separate AI, builder "polish", round 6)
import unit_sounds as usnd   # sounds and voices of a new unit (separate AI, builder "sounds", round 10)
import unit_stats as ustats   # stats with a comparison: similar CA units, worth by CA's prices (separate AI, builder "stats", round 10)
import testbattle   # Test in a battle: build, start the game with only this mod, read its logs (separate AI, builder "testbattle", round 10)
import blender_jobs   # the add-on's one-button jobs run from the editor (roadmap stage 2, 9 Dec 2026)
import outside_tools   # New unit mode: look at the built pack in RPFM or AssetEditor (redesign, 9 Dec 2026)
import armoury   # CA's parts library: weapons, shields, helmets for a look (separate AI, builder "armoury", round 10)
import unit_colours as ucol   # faction colours: the copied unit's own kept, mask notes, list for Blender (separate AI, builder "factioncolours", round 10)
import unit_variety as uvar   # variety inside a unit: how often each part shows, CA's kept, colour variants (separate AI, builder "variety", round 10)
import base64

GAME = os.path.dirname(HERE)                     # phar_scan sits inside the game folder
DATA = os.path.join(GAME, 'data')
AK_DB = os.path.join(GAME, 'assembly_kit', 'raw_data', 'db')
AK = os.path.join(GAME, 'assembly_kit')
OUT = os.path.join(HERE, 'out')
SPECS = os.path.join(HERE, 'units')
CARDS = os.path.join(OUT, 'cards')   # pictures made into unit cards (unit_card.py, separate AI)
CARD_JOBS = os.path.join(OUT, 'card_jobs')   # what Blender renders a card from, while it does
PREVIEWS = os.path.join(OUT, 'previews')   # clip previews rendered in Blender (separate AI, anim_preview.py, A4)
SCHEMA = os.path.join(HERE, 'schema_ph_dyn.ron')

STAT_GROUPS = [  # (group, [(table.field, label, hint)])
    ('Unit', [('main_units.num_men', 'Men', ''), ('land_units.melee_attack', 'Melee attack', ''),
              ('land_units.melee_defence', 'Melee defence', ''), ('land_units.charge_bonus', 'Charge bonus', ''),
              ('land_units.morale', 'Morale', ''), ('land_units.bonus_hit_points', 'Bonus hit points', 'per man'),
              ('land_units.accuracy', 'Accuracy', ''), ('land_units.primary_ammo', 'Ammunition', ''),
              ('main_units.multiplayer_cost', 'Custom battle cost', '')]),
    ('Campaign', [('main_units.create_time', 'Turns to recruit', ''),
                  ('main_units.campaign_cap', 'Campaign cap', 'most a faction can have; -1 = no limit')]),
    ('Speed and body', [('battle_entities.run_speed', 'Speed', 'm/s; the game shows it x10'),
                        ('battle_entities.charge_speed', 'Charge speed', 'm/s'), ('battle_entities.walk_speed', 'Walk speed', 'm/s'),
                        ('battle_entities.hit_points', 'Base hit points', 'per man'), ('battle_entities.mass', 'Mass', 'kg')]),
    ('Armour and shield', [('unit_armour_types.armour_value', 'Armour', ''),
                           ('unit_shield_types.shield_defence_value', 'Shield defence', ''),
                           ('unit_shield_types.shield_armour_value', 'Shield armour', ''),
                           ('unit_shield_types.missile_block_chance', 'Missile block chance', '%')]),
    ('Melee weapon', [('melee_weapons.damage', 'Base damage', ''), ('melee_weapons.ap_damage', 'Armour-piercing damage', ''),
                      ('melee_weapons.lethal_blow_chance', 'Lethality', '0.12 = 12%'),
                      ('melee_weapons.bonus_v_infantry', 'Bonus vs infantry', ''), ('melee_weapons.bonus_v_large', 'Bonus vs large', ''),
                      ('melee_weapons.bonus_v_cavalry', 'Bonus vs cavalry', ''), ('melee_weapons.bonus_v_shield', 'Bonus vs shields', ''),
                      ('melee_weapons.armour_durability_damage', 'Armour wear dealt', ''),
                      ('melee_weapons.melee_attack_interval', 'Attack interval', 'seconds')]),
    ('Missile weapon', [('projectiles.damage', 'Base damage', ''), ('projectiles.ap_damage', 'Armour-piercing damage', ''),
                        ('projectiles.effective_range', 'Range', ''), ('projectiles.base_reload_time', 'Reload time', 'seconds'),
                        ('projectiles.lethal_blow_chance', 'Lethality', '0.05 = 5%'),
                        ('projectiles.projectile_number', 'Projectiles per shot', ''),
                        ('projectiles.bonus_v_infantry', 'Bonus vs infantry', ''), ('projectiles.bonus_v_large', 'Bonus vs large', '')]),
]
STAT_FIELDS = [(p, l) for _, items in STAT_GROUPS for p, l, _ in items]


MAP_KEYS = ('splits', 'borders', 'provinces', 'moves', 'open', 'areas')
ECON_TABLES = ('start_pos_regions', 'start_pos_settlements', 'start_pos_region_slot_templates', 'campaign_map_settlements')



def _where(exc):
    """' (at unit_x.py:123 in f <- unit_y.py:45 in g)': the last two of the tool's own frames of an unexpected error, so
    a report of it says where it happened. Added by the coordinator (separate AI) after the unit sweep of 8 Dec."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        fr = [f for f in traceback.extract_tb(exc.__traceback__) if os.path.abspath(f.filename).startswith(here)]
        return (' (at ' + ' <- '.join(f'{os.path.basename(f.filename)}:{f.lineno} in {f.name}' for f in reversed(fr[-2:])) + ')'
                if fr else '')
    except Exception:
        return ''

class Data:
    def __init__(self):
        os.makedirs(OUT, exist_ok=True); os.makedirs(SPECS, exist_ok=True)
        self.profile_path = os.path.join(OUT, 'requirements_profile.json')
        if not os.path.exists(self.profile_path):
            print('First run: building the requirements profile from your Assembly Kit...')
            import scan
            scan.main(['--ak-db', AK_DB, '--rpfm-schema', SCHEMA, '--out', OUT])
        self.profile = json.load(open(self.profile_path))
        sp = os.path.join(OUT, 'schema_ph_dyn.ron.raw.pkl')
        if not os.path.exists(sp) or os.path.getmtime(sp) < os.path.getmtime(SCHEMA):
            pickle.dump(ron.load(SCHEMA), open(sp, 'wb'))
        self.defs = pickle.load(open(sp, 'rb'))['definitions']
        print('Reading the game packs...')
        self.files = packindex.GameFiles(DATA, cache=os.path.join(OUT, 'pack_index.json.gz'))
        self.gdb = uc.GameDB(self.files, self.defs)
        self.text = self._load_text()
        self.lock = threading.Lock()
        self.mapjob, self.startjob = mc.MapJob(), mc.StartJob()
        self._boxes = None
        self._split_map = (None, None)
        print('Ready.')

    def _load_text(self):
        lang = 'en'
        try:
            lang = open(os.path.join(DATA, 'language.txt')).read().strip().lower() or 'en'
        except OSError:
            pass
        keys = {}
        for path, (pack, entry) in self.files.where.items():
            if pack and path.endswith('.loc') and os.path.basename(pack).lower() in (f'local_{lang}.pack', 'local_en.pack'):
                try:
                    for k, v, _ in dbcodec.decode_loc(self.files.read(path))['rows']:
                        keys.setdefault(k, v)
                except Exception:
                    pass
        return keys

    def tr(self, key, fallback):
        v = self.text.get(key)
        if not v:
            return fallback
        return re.sub(r'\{\{tr:([^}]+)\}\}', lambda m: self.text.get(m.group(1)) or
                      self.text.get('ui_text_replacements_localised_text_' + m.group(1)) or m.group(1), v)

    # ---- API ------------------------------------------------------------------------------
    def init(self):
        g = self.gdb
        mu = g.table('main_units')['rows']; lu = {r['key']: r for r in g.table('land_units')['rows']}
        cards = {r['unit']: r['unit_card'] for r in g.table('unit_variants')['rows']}
        cb_general = {r['unit'] for r in g.table('units_custom_battle_permissions')['rows'] if r['general_unit']}
        units = []
        camp_bg = {r['commanded_unit'] for r in g.table(gc.JUNC)['rows'] if r['campaign'] in ('', gc.CAMPAIGN)}
        for m in mu:
            l = lu.get(m['land_unit'], {})
            if m['caste'] == 'lord' and m['unit'] not in cb_general and m['unit'] not in camp_bg:
                continue   # general units used nowhere
            if m['caste'] == 'hero':
                continue   # Troy leftovers
            nm = self.tr('land_units_onscreen_name_' + m['land_unit'], m['unit'])
            if m['caste'] == 'lord':   # many generals share a name; tell them apart by their equipment
                tail = re.sub(r'^.*?bodyguard_[a-z]+_[a-z]+_', '', m['unit'])
                extra = ', special' if m['unit'].startswith('phar_special_') else ''
                nm = f"{nm} ({tail.replace('_', ' ')}{extra})" if tail != m['unit'] else nm
            units.append({'key': m['unit'], 'name': nm,
                          'caste': m['caste'], 'class': l.get('class', ''), 'category': l.get('category', ''),
                          'prefix': m['unit'].split('_')[0],
                          'has_art': bool(cards.get(m['land_unit'])) and self.files.exists(
                              f"ui/units/icons/{(cards.get(m['land_unit']) or '').lower()}.png")})
        cb = collections.Counter(r['faction'] for r in g.table('units_custom_battle_permissions')['rows'])
        groups_with_buildings = set()
        allowed = collections.defaultdict(set)
        for r in g.table('units_to_groupings_military_permissions')['rows']:
            allowed[r['unit']].add(r['military_group'])
        for r in g.table('building_units_allowed')['rows']:
            groups_with_buildings |= allowed.get(r['unit'], set())
        factions = []
        for f in g.table('factions')['rows']:
            factions.append({'key': f['key'], 'name': self.tr('factions_screen_name_' + f['key'], f['key']),
                             'group': f['military_group'], 'prefix': f['key'].split('_')[0],
                             'custom_battle': cb.get(f['key'], 0) > 0, 'rebel': bool(f.get('is_rebel')),
                             'campaign': f['military_group'] in groups_with_buildings})
        used_abilities = {r['ability'] for r in g.table('land_units_to_unit_abilites_junctions')['rows']}
        catalogs = {
            'attributes': sorted(({'key': r['key'], 'name': self.name_of('unit_attributes_bullet_text_', r['key'])}
                                  for r in g.table('unit_attributes')['rows'] if r.get('show_in_ui')), key=lambda x: x['name'].lower()),
            'abilities': sorted(({'key': a, 'name': self.name_of('unit_abilities_onscreen_name_', a)} for a in used_abilities),
                                key=lambda x: x['name'].lower()),
            'bullet_points': sorted(({'key': r['key'], 'name': self.name_of('ui_unit_bullet_point_enums_onscreen_name_', r['key'])}
                                     for r in g.table('ui_unit_bullet_point_enums')['rows']), key=lambda x: x['name'].lower()),
            'weights': [{'key': r['key'], 'name': self.name_of('unit_weights_onscreen_text_', r['key'])}
                        for r in g.table('unit_weights')['rows']],
            'cost_factors': self.cost_factors(),
        }
        ranges = {}
        for p, _ in STAT_FIELDS:
            t, f = p.split('.', 1)
            r = uc._vanilla_range(g, t, f)
            if r:
                ranges[p] = r
        units.sort(key=lambda u: (u['prefix'] != 'phar', u['name'].lower()))
        factions.sort(key=lambda f: (f['prefix'] != 'phar', f['name'].lower()))
        ucol.save_for_blender(g, OUT, self.tr)   # faction colours for the add-on's preview (separate AI "factioncolours")
        # a stat every base-game record leaves at the same value has no known effect: leave it out
        live = lambda p: p in ranges and ranges[p][0] != ranges[p][1]
        return {'units': units, 'factions': factions, 'catalogs': catalogs, 'ranges': ranges,
                'stat_groups': [{'group': gname, 'items': [{'path': p, 'label': l, 'hint': h} for p, l, h in items if live(p)]}
                                for gname, items in STAT_GROUPS],
                'specs': sorted(x for x in os.listdir(SPECS) if x.endswith('.json')), 'data_dir': DATA}

    def cost_factors(self):
        """Resources a unit's campaign cost can use: the four usual ones, then any other a game unit uses."""
        g = self.gdb
        fac_res = {r['unique_id']: r['resource'] for r in g.table('pooled_resource_factor_junctions')['rows']}
        unit_costs = {r[f] for r in g.table('main_units')['rows'] for _, f in uc.COST_FIELDS}
        used = sorted({r['pooled_resource_factor'] for r in g.table('resource_cost_pooled_resource_junctions')['rows']
                       if r['resource_cost'] in unit_costs} - set(uc.STANDARD_FACTORS))
        out = []
        for f in list(uc.STANDARD_FACTORS) + used:
            res = fac_res.get(f) or re.sub(r'_(units|faction|character|buildings)$', '', f)
            nm = self.tr('pooled_resources_display_name_' + res, '')
            out.append({'key': f, 'name': (nm or res.replace('troy_', '').replace('phar_', '').replace('_', ' ')).strip().capitalize()
                        + ('' if f in uc.STANDARD_FACTORS else f' ({f})'),
                        'standard': f in uc.STANDARD_FACTORS})
        return out

    def _row(self, table, key):
        if not key:
            return None
        if not hasattr(self, '_idx'):
            self._idx = {}
        if table not in self._idx:
            self._idx[table] = {r['key']: r for r in self.gdb.table(table)['rows']}
        return self._idx[table].get(key)

    def resolve(self, m, l):
        """The record behind each stat table for this unit (None if it has none)."""
        rec = {'main_units': m, 'land_units': l,
               'battle_entities': self._row('battle_entities', l.get('man_entity')),
               'unit_armour_types': self._row('unit_armour_types', l.get('armour')),
               'unit_shield_types': self._row('unit_shield_types', l.get('shield')),
               'melee_weapons': self._row('melee_weapons', l.get('primary_melee_weapon')),
               'missile_weapons': self._row('missile_weapons', l.get('primary_missile_weapon'))}
        rec['projectiles'] = self._row('projectiles', (rec['missile_weapons'] or {}).get('default_projectile'))
        return rec

    def name_of(self, prefix, key):
        v = self.tr(prefix + key, '')
        return v.split('||')[0] if v else key

    def unit(self, key):
        g = self.gdb
        mu = {r['unit']: r for r in g.table('main_units')['rows']}
        if key not in mu:
            raise uc.Problem(f'unknown unit {key}')
        m = mu[key]; l = {r['key']: r for r in g.table('land_units')['rows']}[m['land_unit']]
        rec = self.resolve(m, l)
        stats = {p: (rec[p.split('.')[0]] or {}).get(p.split('.', 1)[1]) for p, _ in STAT_FIELDS
                 if rec[p.split('.')[0]] is not None}
        attrs = sorted(r['attribute'] for r in g.table('unit_attributes_to_groups_junctions')['rows']
                       if r['attribute_group'] == l.get('attribute_group'))
        abil = sorted(r['ability'] for r in g.table('land_units_to_unit_abilites_junctions')['rows'] if r['land_unit'] == m['land_unit'])
        bullets = sorted(r['bullet_point'] for r in g.table('ui_unit_bullet_point_unit_overrides')['rows'] if r['unit_key'] == key)
        mounted = bool(l.get('mount') or l.get('engine') or l.get('articulated_record'))
        cbf = sorted({r['faction'] for r in g.table('units_custom_battle_permissions')['rows'] if r['unit'] == key})
        groups = {r['military_group'] for r in g.table('units_to_groupings_military_permissions')['rows'] if r['unit'] == key}
        has_b = any(r['unit'] == key for r in g.table('building_units_allowed')['rows'])
        camp = sorted(f['key'] for f in g.table('factions')['rows'] if f['military_group'] in groups) if has_b else []
        return {'stats': stats, 'custom_battle_factions': cbf, 'campaign_factions': camp, 'caste': m['caste'],
                'costs': uc.unit_costs(g, key),
                'description': self.tr(uc.DESC_LOC + (l.get('short_description_text') or ''), '').strip().strip('"'),
                'description_raw': self.tr(uc.DESC_LOC + (l.get('short_description_text') or ''), ''),
                'attributes': attrs, 'abilities': abil, 'bullet_points': bullets, 'weight': m.get('weight', ''),
                'mounted': mounted, 'card': ucard.source_card(g, key, m['land_unit']),   # separate AI: for the unit card preview
                'bodyguard_of': [{'type': t, 'name': self.general_name(t), 'combos': c} for t, c in sorted(gc.bodyguard_of(g, key).items())]
                if m['caste'] == 'lord' else [],
                'name': self.tr('land_units_onscreen_name_' + m['land_unit'], key)}

    # ---- items ------------------------------------------------------------------------------
    def items_init(self):
        g = self.gdb
        if not hasattr(self, 'know'):
            self.know = ic.EffectKnowledge(g)
        k = self.know
        items = []
        for r in g.table('ancillaries')['rows']:
            if r['category'] in ic.CATEGORIES and r['key'].split('_')[0] == 'phar':
                items.append({'key': r['key'], 'name': self.tr('ancillaries_onscreen_name_' + r['key'], r['key']),
                              'category': r['category'], 'icon': norm_icon(r['character_panel_icon_override']),
                              'type': gc.equip_label(r['type']) if r['category'] in ('weapon', 'armour', 'shield', 'mount') else ''})
        items.sort(key=lambda x: x['name'].lower())
        effects, scopes = self.effect_catalog('character', 'ancillary_to_effects')
        for x in effects:
            x['on_items'] = x['usual']
        subs = [{'key': r['subculture'], 'name': self.tr('cultures_subcultures_name_' + r['subculture'], r['subculture'])}
                for r in g.table('cultures_subcultures')['rows']]
        subs.sort(key=lambda x: (x['key'].split('_')[0] != 'phar', x['name'].lower()))
        if not hasattr(self, 'realm_list'):
            self.realm_list = ic.realms(g, self.files)
        realms = [{'key': r, 'name': r.replace('_realm', '').replace('_', ' ').title(), 'campaigns': c}
                  for r, c in self.realm_list.items()]
        icons = sorted({i['icon'] for i in items if i['icon']})
        return {'items': items, 'effects': effects, 'scopes': scopes, 'subcultures': subs, 'realms': realms, 'icons': icons}

    def effect_catalog(self, source, usual_table):
        """Effects with readable text and the scopes the base game uses them with, for one kind of holder."""
        if not hasattr(self, 'know'):
            self.know = ic.EffectKnowledge(self.gdb)
        k = self.know
        srcs = {source} if isinstance(source, str) else set(source)
        ok_scopes = {s for s, row in k.scope_rows.items() if row['source'] in srcs}
        effects = []
        for key, row in k.effects.items():
            text = self.tr('effects_description_' + key, '')
            scopes = sorted(k.scopes.get(key, set()) & ok_scopes, key=lambda s: -k.scope_counts[key][s])  # most used first
            if not text or not scopes:
                continue
            vals = k.values.get(key) or [1]
            effects.append({'key': key, 'text': text, 'scopes': scopes, 'usual': key in k.used_in[usual_table],
                            'typical': sorted(vals)[len(vals) // 2], 'lo': min(vals) if k.values.get(key) else None, 'hi': max(vals) if k.values.get(key) else None,
                            'good_up': bool(row.get('is_positive_value_good'))})
        effects.sort(key=lambda x: (not x['usual'], x['text'].lower()))
        def scope_name(s):
            shown = re.sub(r'\[\[[^\]]*\]\]', '', self.tr('campaign_effect_scopes_localised_text_' + s, '')).strip()
            plain = s.split('_to_', 1)[-1].replace('_', ' ')
            return f'{shown} · {plain}' if shown else plain
        names = {s: scope_name(s) for s in ok_scopes}
        return effects, names

    # ---- technologies ----
    def _td(self):
        if not hasattr(self, 'td'):
            self.td = tc.TechData(self.gdb)
            for k in self.td.techs:
                tc._NAMES[k] = self.tr('technologies_onscreen_name_' + k, k)
            for t in self.td.trees:
                tc._NAMES['tree:' + t] = self.tree_name(t)
        return self.td

    def tree_name(self, t):
        r = self.gdb and next((x for x in self.gdb.table('technology_node_sets')['rows'] if x['key'] == t), None)
        if r and r['subculture']:
            return self.tr('cultures_subcultures_name_' + r['subculture'], t)
        if r and r['culture']:
            return self.tr('cultures_name_' + r['culture'], t)
        return t

    def tech_icon(self, name):
        p = f'ui/campaign ui/technologies/{name}.png'.lower()
        return p if self.files.exists(p) else ''

    def techs_init(self):
        td = self._td()
        effects, scopes = self.effect_catalog('faction', 'technology_effects_junction')
        trees = [{'key': t, 'name': self.tree_name(t)} for t in td.trees]
        used = sorted({r['technology_key'] for r in td.nodes.values()})
        techs = sorted(({'key': k, 'name': tc.gdb_name(k), 'icon': self.tech_icon(td.techs[k]['icon_name'])} for k in used),
                       key=lambda x: x['name'].lower())
        icons = sorted({(td.techs[k]['icon_name'], self.tech_icon(td.techs[k]['icon_name'])) for k in used if self.tech_icon(td.techs[k]['icon_name'])})
        return {'trees': trees, 'techs': techs, 'effects': effects, 'scopes': scopes,
                'icons': [{'name': n, 'path': p} for n, p in icons], 'cost_range': td.cost_range,
                'span': tc.SPAN, 'grid': tc.GRID, 'near': tc.NEAR}

    def tech_tree(self, tree):
        td = self._td()
        if tree not in td.by_slot:
            raise uc.Problem(f'unknown tree {tree}')
        nodes = [{'slot': [r['tier'], r['indent']], 'tech': r['technology_key'], 'name': tc.gdb_name(r['technology_key']),
                  'cost': r['research_points_required'], 'icon': self.tech_icon(td.techs[r['technology_key']]['icon_name'])}
                 for r in td.by_slot[tree].values()]
        keys = {r['key']: (r['tier'], r['indent']) for r in td.by_slot[tree].values()}
        links = [[keys[l['parent_key']], keys[l['child_key']]] for l in td.links if l['child_key'] in keys and l['parent_key'] in keys]
        return {'nodes': nodes, 'links': links}

    def tech(self, key):
        td = self._td()
        if key not in td.techs:
            raise uc.Problem(f'unknown technology {key}')
        eff = [{'effect': r['effect'], 'scope': r['effect_scope'], 'value': r['value']} for r in td.effects_of[key]]
        costs = sorted({r['research_points_required'] for r in td.nodes_of_tech[key]})
        builds = [r['building_level_key'] for r in self.gdb.table('building_level_required_technology_junctions')['rows'] if r['technology_key'] == key]
        return {'name': tc.gdb_name(key), 'description': self.tr('technologies_short_description_' + key, ''),
                'icon_name': td.techs[key]['icon_name'], 'icon': self.tech_icon(td.techs[key]['icon_name']), 'effects': eff,
                'cost': costs[0] if costs else 500, 'trees': sorted({r['technology_node_set'] for r in td.nodes_of_tech[key]}),
                'builds': len(builds)}

    # ---- factions ----
    def _fd(self):
        if not hasattr(self, 'fd'):
            self.fd = fc.FactionData(self.gdb, self.files)
        return self.fd

    def flag_icon(self, path):
        p = fc.flag_key(path).replace('\\', '/') + '/mon_64.png'
        return p if self.files.exists(p) else ''

    def factions_init(self):
        fd = self._fd()
        mp = set(fd.sources())
        sources = [{'key': k, 'name': self.tr('factions_screen_name_' + k, k), 'mp': k in mp,
                    'flag': self.flag_icon(fd.factions[k]['flags_path'])} for k in fd.sources(True)]
        sources.sort(key=lambda x: (not x['mp'], x['name'].lower()))
        names = {}
        for k, f in fd.factions.items():
            names.setdefault(fc.flag_key(f['flags_path']), self.tr('factions_screen_name_' + k, k))
        flags = sorted(({'path': p, 'name': names.get(p, f.replace('_', ' ')), 'icon': p.replace('\\', '/') + '/mon_64.png'}
                        for p, f in fd.flags.items()), key=lambda x: (not x['path'].startswith('ui\\flags\\phar'), x['name'].lower()))
        groups = [{'key': g, 'name': self.tr('frontend_faction_groups_localised_name_' + g, g)} for g in sorted(fd.groups)]
        units = []
        for u, rows in fd.cb_by_unit.items():
            units.append({'key': u, 'name': self.name_of('land_units_onscreen_name_', u), 'general': any(r['general_unit'] for r in rows),
                          'prefix': u.split('_')[0]})
        units.sort(key=lambda x: (x['prefix'] != 'phar', x['name'].lower()))
        return {'sources': sources, 'flags': flags, 'groups': [g for g in groups if 'IS HIDDEN' not in g['name']], 'units': units}

    def faction(self, key):
        fd = self._fd()
        if key not in fd.factions:
            raise uc.Problem(f'unknown faction {key}')
        f = fd.factions[key]
        uni = next((r for r in self.gdb.table('faction_uniform_colours')['rows'] if r['faction_name'] == key), None)
        ban = next((r for r in self.gdb.table('faction_banners')['rows'] if r['key'] == key), None)
        grp = next((r['faction_group'] for r in self.gdb.table('frontend_faction_groups_to_factions')['rows'] if r['faction_key'] == key), '')
        rgb = lambda r, pre, suf=('r', 'g', 'b'): [r[pre + s] for s in suf] if r else [128, 128, 128]
        return {'name': self.tr('factions_screen_name_' + key, key), 'adjective': self.tr('factions_screen_adjective_' + key, key),
                'flag': fc.flag_key(f['flags_path']), 'group': grp,
                'colours': {'army': [rgb(uni, p + '_colour_') for p in ('primary', 'secondary', 'tertiary')],
                            'banner': [rgb(ban, p + '_', ('red', 'green', 'blue')) for p in ('primary', 'secondary', 'tertiary')],
                            'ui': [rgb(f, 'primary_colour_'), rgb(f, 'secondary_colour_')]},
                'roster': [r['unit'] for r in fd.cb[key]],
                'subculture': self.tr('cultures_subcultures_name_' + f['subculture'], f['subculture'])}

    # ---- campaign start ----
    def _wf(self):
        return cc.Workflow(AK, OUT)

    def _startpos(self):
        """The base game's campaign start, read from the backup when the Assembly Kit holds a prepared mod."""
        wf = self._wf()
        src = AK
        if any(os.path.exists(os.path.join(wf.backup, t + '.xml')) for t in cc.TABLES):
            src = os.path.join(OUT, '_ak_view')
            db = os.path.join(src, 'raw_data', 'db')
            os.makedirs(db, exist_ok=True)
            for t in cc.TABLES:   # the backup where there is one (the Assembly Kit may hold a prepared mod)
                b = os.path.join(wf.backup, t + '.xml')
                shutil.copy2(b if os.path.exists(b) else wf._ak_file(t), os.path.join(db, t + '.xml'))
            maps = os.path.join(src, 'raw_data', 'EmpireDesignData', 'campaign_maps')
            if not os.path.exists(os.path.join(maps, cc.CAMPAIGN)):
                shutil.copytree(os.path.join(AK, 'raw_data', 'EmpireDesignData', 'campaign_maps', cc.CAMPAIGN),
                                os.path.join(maps, cc.CAMPAIGN))
        sp = cc.StartPos(src, self.gdb)
        if not cc._NAMES:
            for k in sp.id_of:
                cc._NAMES['fac:' + k] = self.tr('factions_screen_name_' + k, k)
            for k in sp.regions:
                cc._NAMES['reg:' + k] = self.tr('regions_onscreen_' + k, k)
            for r in self.gdb.table('main_units')['rows']:
                cc._NAMES['unit:' + r['unit']] = self.name_of('land_units_onscreen_name_', r['land_unit'])
            for cid, c in sp.chars.items():
                nm = self.tr('names_name_' + c['Name'], '')
                if nm:
                    cc._NAMES['char:' + cid] = nm
            for r in self.gdb.table('agent_subtypes')['rows']:
                cc._NAMES['sub:' + r['key']] = self.tr('agent_subtypes_onscreen_name_override_' + r['key'], r['key'])
        return sp

    def campaign_init(self):
        if not os.path.isdir(AK):
            raise uc.Problem(f'the Assembly Kit is not installed at {AK}')
        sp = self._startpos()
        L = sp.lookup()
        F = {r['key']: r for r in self.gdb.table('factions')['rows']}
        hexc = lambda f: '#%02x%02x%02x' % tuple(int(f.get(c, 128)) for c in ('primary_colour_r', 'primary_colour_g', 'primary_colour_b'))
        sett = {s['region']: s for s in sp.t['start_pos_settlements'].rows()}
        regions = []
        for k in L['regions']:
            r = sp.regions[k]
            owner = sp.fac_by_id.get(r['owning_faction'], {}).get('faction', '')
            regions.append({'key': k, 'name': cc._NAMES.get('reg:' + k, k), 'owner': owner, 'capital': r['faction_capital'] == '1'})
        factions = sorted(({'key': k, 'name': cc._NAMES.get('fac:' + k, k), 'colour': hexc(F.get(k, {})),
                            'playable': sp.fac_by_id[i]['playable'] == '1', 'major': sp.fac_by_id[i]['is_major'] == '1'}
                           for k, i in sp.id_of.items()), key=lambda x: (not x['playable'], x['name'].lower()))
        armies = sp.armies()
        for a in armies:
            nm = ' '.join(x for x in (self.tr('names_name_' + a['name_id'], ''), self.tr('names_name_' + a['surname_id'], '') if a['surname_id'] else '') if x)
            a['name'] = nm or cc._NAMES.get('sub:' + a['subtype'], a['subtype'])
            a['leader'] = 'hero' in a['subtype']
        mu = self.gdb.table('main_units')['rows']
        units = sorted(({'key': r['unit'], 'name': cc._NAMES.get('unit:' + r['unit'], r['unit']), 'prefix': r['unit'].split('_')[0]}
                        for r in mu if r['caste'] not in ('lord', 'hero')), key=lambda x: (x['prefix'] != 'phar', x['name'].lower()))
        groups = {}
        for r in self.gdb.table('units_to_groupings_military_permissions')['rows']:
            groups.setdefault(r['military_group'], []).append(r['unit'])
        fac_group = {k: F.get(k, {}).get('military_group', '') for k in sp.id_of}
        import base64
        rtp = {r['region']: r['province'] for r in self.gdb.table('region_to_province_junctions')['rows']}
        towns = {r['settlement_id'][11:] for r in self.gdb.table('campaign_map_settlements')['rows']}
        pcap = {r['region'] for r in self.gdb.table('region_to_province_junctions')['rows'] if r['is_capital']}
        ra = self._region_areas()
        for r in regions:
            r['province'] = rtp.get(r['key'], '')
            r['prov_capital'] = r['key'] in pcap
            r['filler'] = r['key'] == mc.FILLER
            r['splittable'] = r['key'] in towns and '_sea_' not in r['key']
            r['area'] = ra.get(r['key'], '')
        provinces = sorted(({'key': p, 'name': self.tr('provinces_onscreen_' + p, p)} for p in set(rtp.values())
                            if any(r['province'] == p for r in regions)), key=lambda x: x['name'].lower())
        try:
            towns = self._towns()
        except uc.Problem:
            towns = {}
        data = self._with_filler(sp, L, regions)
        return {'w': L['w'], 'h': L['h'], 'ow': L['ow'], 'oh': L['oh'], 'step': L['step'], 'map': base64.b64encode(data).decode(),
                'regions': regions, 'towns': towns, 'factions': factions, 'armies': armies, 'units': units, 'max_units': cc.MAX_UNITS,
                'provinces': provinces, 'min_hexes': mc.MIN_HEXES,
                'recruit': {k: groups.get(g, []) for k, g in fac_group.items()}}

    def _with_filler(self, sp, L, regions):
        """The editor's map data with the unplayable land ("Other regions") as one more, last, region."""
        col = next(((r['r'], r['g'], r['b']) for r in self.gdb.table('regions')['rows'] if r['key'] == mc.FILLER), None)
        if not col or not sp.paths['lookup']:
            return L['data']
        n = len(regions) + 1
        _, _, _, _, f = cc.read_bmp_index(sp.paths['lookup'], {col: n}, L['step'])
        out = bytearray(L['data'])
        for i in range(0, len(out), 2):
            if f[i] and not (out[i] or out[i + 1]):
                out[i], out[i + 1] = f[i], f[i + 1]
        regions.append({'key': mc.FILLER, 'name': 'Unplayable land', 'owner': '', 'capital': False, 'province': '',
                        'prov_capital': False, 'splittable': False, 'filler': True})
        return bytes(out)

    def _towns(self):
        """Main town centre of each region (lookup pixels, origin top left), from the base map."""
        if getattr(self, '_town_pos', None) is None:
            m = mc.base_map()
            b2 = bytes(m.hexes[2::16])
            slot0 = b2.translate(bytes(1 if (v >> 4) == 1 else 0 for v in range(256)))
            acc = {}
            i = slot0.find(1)
            while i >= 0:
                x, y = i % m.width, i // m.width
                r = m.region(x, y)
                if 0 <= r < len(m.regions):
                    a = acc.setdefault(m.regions[r], [0, 0, 0]); a[0] += x; a[1] += y; a[2] += 1
                i = slot0.find(1, i + 1)
            self._town_pos = {k: [round(a[0] / a[2]), round(m.height - 1 - a[1] / a[2])] for k, a in acc.items()}
        return self._town_pos

    # ---- new regions (map splits) ----
    def _region_box(self, key):
        """Bounding box (lookup pixels, origin top left) of a region on the editor's map."""
        if self._boxes is None:
            import struct
            L = self._startpos().lookup()
            ow, oh, st, data = L['ow'], L['oh'], L['step'], L['data']
            b = {}
            for i in range(ow * oh):
                v = data[2 * i] | (data[2 * i + 1] << 8)
                if v:
                    x, y = i % ow, i // ow
                    c = b.get(v)
                    if c is None:
                        b[v] = [x, y, x, y]
                    else:
                        if x < c[0]: c[0] = x
                        if x > c[2]: c[2] = x
                        if y < c[1]: c[1] = y
                        if y > c[3]: c[3] = y
            self._boxes = {L['regions'][v - 1]: (c[0] * st, c[1] * st, c[2] * st + st - 1, c[3] * st + st - 1)
                           for v, c in b.items()}
        return self._boxes.get(key)

    def _resolve_splits(self, splits, province_for=None):
        """(map with the base regions, resolved splits, problems, warnings)"""
        m = mc.base_map()
        rtp = {r['region']: r['province'] for r in self.gdb.table('region_to_province_junctions')['rows']}
        step = self._startpos().lookup()['step']
        res, probs, warns, used = [], [], [], set()
        names = {self.tr('regions_onscreen_' + r['key'], '').lower() for r in self.gdb.table('regions')['rows']}
        for sp in splits:
            new_land = sp.get('from') == mc.FILLER
            box = None if new_land else self._region_box(sp.get('from'))
            if not box and not new_land:
                probs.append(f"{sp.get('name') or 'New region'}: pick a region to split."); res.append(None); continue
            r = mc.resolve(m, sp, step, box, {sp.get('from'): province_for(sp)} if province_for else rtp)
            probs += r['problems']; warns += r['warnings']
            nm = (sp.get('name') or '').strip().lower()
            if nm and nm in names:
                warns.append(f"{sp['name']}: another region already has this name.")
            if sp.get('from') in used and not new_land:
                probs.append(f"{sp.get('name')}: split {self.tr('regions_onscreen_' + sp['from'], sp['from'])} only once per mod.")
            used.add(sp.get('from'))
            res.append(r)
        for a in range(len(res)):
            for b in range(a + 1, len(res)):
                if res[a] and res[b] and res[a].get('hexes', set()) & res[b].get('hexes', set()):
                    probs.append(f"{splits[a]['name']} and {splits[b]['name']} overlap.")
        return m, res, probs, warns

    def _provinces(self, camp):
        """(province plan, province_for(split)) of a campaign spec."""
        P = pc.Plan(self.gdb, camp, self.tr)

        def province_for(sp):
            ref = sp.get('province') or ''
            if ref:
                return P.resolve(ref)
            return P.province_of(sp.get('like') if sp.get('from') == mc.FILLER else sp.get('from'))
        return P, province_for

    def _map_hash(self, camp):
        """Cheap: the hash the map files of a campaign spec must have (no map work)."""
        splits, borders = camp.get('splits') or [], camp.get('borders') or []
        if not splits and not borders and not camp.get('open'):
            return None
        P, pf = self._provinces(camp)
        keys = [s.key for s in mc.region_specs(self.gdb, splits, pf)]
        return mc.map_hash(splits, self._hash_borders(camp), keys, mc.base_keys(self.gdb, splits))

    @staticmethod
    def _hash_borders(camp):
        b = camp.get('borders') or []
        return {'borders': b, 'open': camp['open']} if camp.get('open') else b

    def _plan(self, camp, quick_splits=False):
        """Everything the map and province edits of a campaign spec need, with their problems and warnings."""
        splits, borders = camp.get('splits') or [], camp.get('borders') or []
        P, pf = self._provinces(camp)
        out = {'problems': list(P.problems), 'warnings': list(P.warnings), 'prov': P, 'specs': [], 'rows': {}, 'loc': [],
               'extra': {}, 'map': None, 'hash': None, 'border_results': [], 'split_results': []}
        for sp in splits:
            ref = sp.get('province') or ''
            if ref and not P.resolve(ref):
                out['problems'].append(f"{sp.get('name') or 'New region'}: its province doesn't exist any more; choose another.")
        m, res, sprobs, swarns = self._resolve_splits(splits, pf) if splits else (mc.base_map(), [], [], [])
        out['problems'] += sprobs; out['warnings'] += swarns; out['split_results'] = res
        specs = mc.region_specs(self.gdb, splits, pf)
        split_regions = {'split:' + str(sp['id']): (s.key, s.province, s.name) for sp, s in zip(splits, specs) if sp.get('id')}
        P.check(split_regions)
        out['problems'] = list(dict.fromkeys(out['problems'] + P.problems))
        out['warnings'] = list(dict.fromkeys(out['warnings'] + P.warnings))
        if specs:
            w = []
            rows, loc = rc.build(self.gdb, specs, w.append)
            out['warnings'] += w
            caps = set(P.capitals.values())
            for r in rows.get('region_to_province_junctions', []):
                if r['region'] in caps:
                    r['is_capital'] = True
            out['rows'], out['loc'] = rows, loc
        prow, ploc = P.db_rows()
        for t, rs in prow.items():
            out['rows'].setdefault(t, []).extend(rs)
        out['loc'] = out['loc'] + ploc
        if P.needs_table():
            out['extra'] = mc.table_files(self, pc.JUNCTIONS, P.junction_table())
        for s, r in zip(specs, res or []):
            s.port = (r or {}).get('port_template')
        out['specs'] = specs
        keys = [s.key for s in specs]
        opens = camp.get('open') or []
        out['hash'] = (mc.map_hash(splits, self._hash_borders(camp), keys, mc.base_keys(self.gdb, splits))
                       if (splits or borders or opens) else None)
        border_res = []
        if borders and not sprobs:
            mm = self._map_with_splits(m, splits, res, keys, out['hash'])
            mm = mc.copy_map(mm)
            names = {s.key: s.name for s in specs}
            name_of = lambda k: names.get(k) or self.tr('regions_onscreen_' + k, k)
            step = self._startpos().lookup()['step']
            seen = set()
            for b in borders:
                if b.get('to') in seen:
                    out['problems'].append(f"{name_of(b.get('to'))}: reshape its borders in one go (it's listed twice).")
                seen.add(b.get('to'))
                r = mc.resolve_border(mm, b, step, name_of)
                out['problems'] += r['problems']; out['warnings'] += r['warnings']
                border_res.append(r)
                if not r['problems']:
                    mc.apply_border(mm, r, b['to'])
        elif borders:
            out['problems'].append('Borders: fix the new regions first.')
        out['border_results'] = border_res
        opened = set()
        if opens and not sprobs:
            mm = mc.copy_map(self._map_with_splits(m, splits, res, keys, out['hash']))
            for b, r in zip(borders, border_res):
                if not r['problems']:
                    mc.apply_border(mm, r, b['to'])
            step = self._startpos().lookup()['step']
            for o in opens:
                opened |= mc.resolve_open(mm, o, step)
            if not opened:
                out['problems'].append('Open land: the painted cells hold no impassable land of a playable region.')
        out['opened'] = opened
        groups = [(sp.get('name') or 'New region', r['hexes'], r.get('town') or set())
                  for sp, r in zip(splits, res) if r and r.get('new_land')]
        if borders and not sprobs:
            names = {s.key: s.name for s in specs}
            for b, r in zip(borders, border_res):
                if not r['problems'] and r.get('opened'):
                    hexes = set().union(*(h for d, h in r['moves'] if d == mc.FILLER))
                    groups.append((names.get(b['to']) or self.tr('regions_onscreen_' + b['to'], b['to']), hexes, set()))
        if groups and not sprobs:
            mm = mc.copy_map(self._map_with_splits(m, splits, res, keys, out['hash']))
            for b, r in zip(borders, border_res):
                if not r['problems']:
                    mc.apply_border(mm, r, b['to'])
            mc.apply_open(mm, opened)
            p, w = mc.cut_off(mm, groups)
            out['problems'] += p; out['warnings'] += w
        if splits or borders or opens:
            out['map'] = mc.MapPlan(out['hash'], m, splits, res, specs, out['rows'],
                                    [(b['to'], r) for b, r in zip(borders, border_res)], opened)
        out['game_build'] = bool(splits or borders or opens or P.new or P.moves or camp.get('areas'))
        return out

    def _map_with_splits(self, m, splits, res, keys, h):
        """The base map with the splits made (cached for border checks)."""
        tag = (mc.splits_hash(splits), tuple(keys))
        if self._split_map[0] != tag:
            mm = mc.copy_map(m)
            if splits:
                mc.apply_splits(mm, splits, res, keys)
            self._split_map = (tag, mm)
        return self._split_map[1]

    def split_check(self, body):
        split = body.get('split', body)
        camp = body.get('campaign') or {}
        with self.lock:
            P, pf = self._provinces(camp)
            m, res, probs, warns = self._resolve_splits([split], pf)
            r = res[0] or {}
            prov = pf(split)
            if (split.get('province') or '') and not prov:
                probs.append(f"{split.get('name') or 'New region'}: its province doesn't exist any more; choose another.")
            return {'problems': probs, 'warnings': warns, 'hexes': len(r.get('hexes', ())), 'rest': len(r.get('rest', ())),
                    'old_town': r.get('old_town'),
                    'key': mc.region_key(split, prov) if split.get('name') and prov else ''}

    def border_check(self, body):
        """Check one border of a campaign spec (body: campaign, to)."""
        camp = body.get('campaign') or {}
        with self.lock:
            plan = self._plan(camp)
            borders = camp.get('borders') or []
            i = next((n for n, b in enumerate(borders) if b.get('to') == body.get('to')), None)
            if i is None or i >= len(plan['border_results']):
                return {'problems': [p for p in plan['problems'] if p.startswith('Borders')] or ['Paint to start.'],
                        'warnings': [], 'taken': 0, 'donors': {}}
            r = plan['border_results'][i]
            return {'problems': r['problems'], 'warnings': r['warnings'], 'taken': r['taken'], 'donors': r['donors']}

    def campaign_status(self, mod, spec):
        wf = self._wf()
        res = wf.collect()
        spec = spec or {}
        h = self._map_hash(spec)
        res['map_job'] = self.mapjob.state
        res['start_job'] = self.startjob.state
        res['map_edits'] = bool(h)
        res['map_built'] = bool(h) and self.mapjob.built(mod, h)
        res['ai_built'] = res['map_built'] and mc.ai_built(self.mapjob.folder(mod))
        res['game_build'] = bool(h or spec.get('provinces') or spec.get('moves'))
        b = wf.built(mod) if mod else None
        res['built'] = bool(b)
        res['current'] = bool(b and b.get('hash') == cc.spec_hash(spec))
        res['ak_modified'] = wf.ak_modified() if res['status'] == 'idle' else []
        return res

    def campaign_prepare(self, spec):
        mod = spec.get('mod_name', '')
        if not uc.KEY_RE.match(mod or ''):
            raise uc.Problem('Mod name: use 3-80 lowercase letters, digits and underscores.')
        camp = spec.get('campaign') or {}
        with self.lock:
            sp = self._startpos()
            warns = []
            sp.apply(camp, warns, mod_units={u.get('key') for u in spec.get('units', [])})
            plan = self._plan(camp)
            if plan['game_build']:
                if self.mapjob.running() or self.startjob.running():
                    raise uc.Problem('the map or the campaign start is still being built; wait for it to finish')
                if plan['problems']:
                    raise uc.Problem('Map and provinces: ' + ' '.join(plan['problems']))
                warns += plan['warnings']
                wf = self._wf()
                tab = {}
                for t in cc.MAP_TABLES:   # the Assembly Kit may hold a previous preparation: read the originals
                    b = os.path.join(wf.backup, t + '.xml')
                    tab[t] = cc.XmlTable(b if os.path.exists(b) else wf._ak_file(t))
                tab['start_pos_settlements'] = sp.t['start_pos_settlements']
                fresh = mc.fresh_ids(sp.t['start_pos_regions'], sp.t['start_pos_settlements'], tab['start_pos_region_slot_templates'])
                ids = {r['region']: r['id'] for r in sp.t['start_pos_regions'].rows() if r.get('campaign') == cc.CAMPAIGN}
                ids.update(mc.ak_add(tab, sp.t['start_pos_regions'], plan['specs'], fresh))
                pc.ak_apply(plan['prov'], tab, sp.t['start_pos_regions'], fresh, ids)
                self._economy_ak(camp, sp, tab, warns)
                outs = {t: x.render() for t, x in tab.items() if x.dirty()}
                outs.update(sp.outputs())
                if sp.t['start_pos_regions'].dirty():
                    outs['start_pos_regions'] = sp.t['start_pos_regions'].render()
            else:
                tab = {}
                if camp.get('economy'):
                    wf = self._wf()
                    for t in ('start_pos_region_slot_templates', 'campaign_map_settlements'):
                        b = os.path.join(wf.backup, t + '.xml')
                        tab[t] = cc.XmlTable(b if os.path.exists(b) else wf._ak_file(t))
                    self._economy_ak(camp, sp, tab, warns)
                outs = {t: x.render() for t, x in tab.items() if x.dirty()}
                outs.update(sp.outputs())
                if not outs:
                    raise uc.Problem('nothing in the campaign start is changed')
            written = self._wf().prepare(mod, camp, outs, game_build=plan['game_build'])
            if plan['map'] and not self.mapjob.built(mod, plan['hash']):
                self.mapjob.start(self, mod, plan['map'])
        return {'ok': True, 'tables': written, 'warnings': warns, 'map': bool(plan['map'])}

    def _economy_ak(self, camp, sp, tab, warns):
        """Write the region economy changes into the Assembly Kit tables being prepared for BOB."""
        if not camp.get('economy'):
            return
        wf = self._wf()
        b, a = os.path.join(wf.backup, ecc.JUNC + '.xml'), wf._ak_file(ecc.JUNC)
        if ecc.JUNC not in tab and (os.path.exists(b) or os.path.exists(a)):
            tab[ecc.JUNC] = cc.XmlTable(b if os.path.exists(b) else a)
        T = {'start_pos_regions': sp.t['start_pos_regions'], 'start_pos_settlements': sp.t['start_pos_settlements'],
             'start_pos_region_slot_templates': tab['start_pos_region_slot_templates'],
             'campaign_map_settlements': tab['campaign_map_settlements']}
        if ecc.JUNC in tab:
            T[ecc.JUNC] = tab[ecc.JUNC]
        E = ecc.Economy(self.gdb, T, self.tr)
        ecc.apply(E, camp['economy'], self.gdb, None, warns, lambda k: self.tr('regions_onscreen_' + k, k))

    def _start_files(self, mod, plan, spec=None):
        files = mc.start_files(self, mod, plan['specs'], plan['rows'], plan['loc'],
                               self.mapjob.folder(mod) if plan['map'] else None, plan['extra'])
        camp = (spec or {}).get('campaign') or {}
        regs = dict(camp.get('areas') or {})
        for sp, s in zip(camp.get('splits') or [], plan['specs']):
            if sp.get('area'):
                regs[s.key] = sp['area']
        if not regs:
            return files
        probs = []
        rows, loc, maps = self._area_build(spec, [], [], probs)
        if probs:
            raise uc.Problem('Local areas: ' + ' '.join(probs))
        mod_units = {u.get('key') for u in spec.get('units', [])}
        for t in list(rows):   # the start build has no mod units: leave out what points at them
            rows[t] = [r for r in rows[t] if r.get('unit') not in mod_units]
        for t, rs in rows.items():
            if rs:
                meta = self.gdb.table(t)
                files[f'db/{t}_tables/{mod}_areas'] = dbcodec.encode({'version': meta['version'], 'guid': dbcodec.new_guid(),
                                                                     'fields': meta['fields'], 'rows': rs})
        files[f'text/db/{mod}_areas.loc'] = dbcodec.encode_loc(loc)
        ac.patch_start_tables(files, self.defs, {r: maps[k] for r, k in regs.items() if k in maps}, cc.CAMPAIGN)
        return files

    def campaign_gamebuild(self, spec):
        mod = spec.get('mod_name', '')
        camp = spec.get('campaign') or {}
        with self.lock:
            wf = self._wf()
            st = wf.collect()
            if st.get('status') != 'bob_done':
                raise uc.Problem('run BOB first (campaigns › phar_combi › Process start pos)')
            plan = self._plan(camp)
            if plan['problems']:
                raise uc.Problem('Map and provinces: ' + ' '.join(plan['problems']))
            if plan['map'] and not self.mapjob.built(mod, plan['hash']):
                raise uc.Problem('the map is not processed yet')
            files = self._start_files(mod, plan, spec)
            self.startjob.start(self, mod, files, wf.finish, ai_folder=self.mapjob.folder(mod) if plan['map'] else None)
        return {'ok': True}

    def campaign_aibuild(self, spec):
        """Run the game again for a mod whose start is built, to make the AI map data (hlp_data, spd_data)."""
        mod = spec.get('mod_name', '')
        camp = spec.get('campaign') or {}
        with self.lock:
            wf = self._wf()
            if wf.state().get('pending'):
                raise uc.Problem('the Assembly Kit is prepared for a build; finish or cancel that first')
            b = wf.built(mod)
            if not b or b.get('hash') != cc.spec_hash(camp):
                raise uc.Problem('build the campaign start first')
            plan = self._plan(camp)
            if not plan['map']:
                raise uc.Problem('the map is not changed: the base game\'s AI map data fits it')
            if not self.mapjob.built(mod, plan['hash']):
                raise uc.Problem('the map is not processed for these changes')
            files = self._start_files(mod, plan, spec)

            def keep(data, path=b['path']):
                open(path, 'wb').write(data)
            self.startjob.start(self, mod, files, keep, ai_folder=self.mapjob.folder(mod))
        return {'ok': True}

    def campaign_cancel(self):
        self._wf().restore()
        return {'ok': True}

    # ---- loading screens ----
    def loading_init(self):
        if not hasattr(self, 'ld'):
            self.ld = lc.LoadingData(self.gdb)
        ld = self.ld
        tips = []
        for k, r in ld.tips.items():
            tips.append({'key': k, 'category': r['category'], 'title': self.tr(lc.TIP_LOC[0] + k, ''),
                         'text': self.tr(lc.TIP_LOC[1] + k, ''), 'cultures': ld.tip_cultures[k], 'units': len(ld.tip_units[k]),
                         'off': r['weighting'] == 0 or r['max_displays'] == 0})
        tips.sort(key=lambda x: (x['category'], x['title'].lower()))
        cultures = sorted(({'key': c, 'name': self.tr('cultures_name_' + c, c)} for c in ld.cultures),
                          key=lambda x: (x['key'].split('_')[0] != 'phar', x['name'].lower()))
        factions = []
        for f, leaders in ld.leaders.items():
            texts = {}
            for field in lc.FACTION_FIELDS:
                if field == 'quote' and f not in ld.custom_screens:
                    continue
                ks = lc.faction_loc_keys(ld, f, field)
                texts[field] = self.tr(ks[0], '') if ks else ''
            factions.append({'key': f, 'name': self.tr('factions_screen_name_' + f, f), 'leaders': len(leaders), 'texts': texts})
        factions.sort(key=lambda x: (x['key'].split('_')[0] != 'phar', x['name'].lower()))
        return {'tips': tips, 'cultures': cultures, 'factions': factions, 'longest': self.tip_longest()}

    def tip_longest(self):
        if not hasattr(self, '_tip_longest'):
            ld = lc.LoadingData(self.gdb) if not hasattr(self, 'ld') else self.ld
            self._tip_longest = {'title': max(len(self.tr(lc.TIP_LOC[0] + k, '')) for k in ld.tips),
                                 'text': max(len(self.tr(lc.TIP_LOC[1] + k, '')) for k in ld.tips)}
        return self._tip_longest

    def item(self, key):
        g = self.gdb
        r = next((x for x in g.table('ancillaries')['rows'] if x['key'] == key), None)
        if not r:
            raise uc.Problem(f'unknown item {key}')
        eff = [{'effect': x['effect'], 'scope': x['effect_scope'], 'value': x['value']}
               for x in g.table('ancillary_to_effects')['rows'] if x['ancillary'] == key]
        subs = sorted(x['subculture'] for x in g.table('ancillary_included_subcultures')['rows'] if x['ancillary'] == key)
        skill = any(x['granted_ancillary'] == key for x in g.table('character_skill_level_to_ancillaries_junctions')['rows'])
        return {'name': self.tr('ancillaries_onscreen_name_' + key, key), 'description': self.tr('ancillaries_colour_text_' + key, ''),
                'category': r['category'], 'icon': norm_icon(r['character_panel_icon_override']), 'effects': eff,
                'subcultures': subs, 'from_skill': skill}

    def file(self, path):
        p = path.replace('\\', '/').lower()
        if not p.startswith('ui/') or not p.endswith('.png') or not self.files.exists(p):
            raise uc.Problem('not found')
        try:
            return self.files.read(p)
        except Exception:
            raise uc.Problem('not found')

    # ---- recruitment and local areas ----
    def _campaign_factions(self):
        try:
            return list(self._startpos().id_of)
        except Exception:
            return None

    def _rix(self, extra=None, areas=()):
        """The recruitment index: the game's, or the game's plus a mod's rows."""
        if extra:
            ix = rcr.Index(self.gdb, extra, self._campaign_factions(), self.tr)
        else:
            if getattr(self, '_rix_base', None) is None:
                self._rix_base = rcr.Index(self.gdb, None, self._campaign_factions(), self.tr)
            ix = self._rix_base
        ix.area_names = {a.get('key'): a.get('name') or a.get('key') for a in areas or ()}
        ix.alias = {}
        if extra:   # new areas' levels show the names of the levels they copy
            for m in getattr(self, '_last_area_maps', {}).values():
                ix.alias.update({v: k for k, v in m.items()})
        return ix

    def _region_areas(self):
        """Region key -> local area, from the regions' building slots in the campaign start."""
        if getattr(self, '_reg_areas', None) is None:
            ix = self._rix()
            sc_area = {r['building_superchain']: ix.area_of(c) for c, r in ix.chains.items()
                       if ix.kind(c) in ('local', 'town', 'garrison') and ix.area_of(c)}
            tmpl = collections.defaultdict(collections.Counter)
            for r in self.gdb.table('slot_template_to_building_superchain_junctions')['rows']:
                a = sc_area.get(r['building_superchain'])
                if a:
                    tmpl[r['slot_template']][a] += 1
            reg = collections.defaultdict(collections.Counter)
            try:
                wf = self._wf()
                b = os.path.join(wf.backup, 'start_pos_region_slot_templates.xml')
                t = cc.XmlTable(b if os.path.exists(b) else wf._ak_file('start_pos_region_slot_templates'))
                for r in t.rows():
                    if r.get('campaign') == cc.CAMPAIGN:
                        reg[r['region']].update(tmpl.get(r['slot_template'], {}))
            except Exception:
                pass
            self._reg_areas = {k: c.most_common(1)[0][0] for k, c in reg.items() if c}
        return self._reg_areas

    def recruit_init(self):
        ix = self._rix()
        ra = self._region_areas()
        counts = collections.Counter(ra.values())
        areas = [{'key': t, 'name': ix.area_name(t), 'regions': counts.get(t, 0)} for t in ix.areas]
        cf = set(ix.campaign_factions)
        factions = sorted(({'key': f, 'name': self.tr('factions_screen_name_' + f, f),
                            'subculture': self.tr('cultures_subcultures_name_' + ix.factions[f]['subculture'], '')}
                           for f in cf), key=lambda x: x['name'].lower())
        return {'chains': ix.catalog(), 'areas': areas, 'factions': factions}

    def recruit_chains(self, spec):
        """Chains of a mod's new areas, for the recruitment picker."""
        rows, _, _ = self._area_build(spec, [], [], [])
        if not rows:
            return {'chains': []}
        ix = self._rix(rows, spec.get('areas'))
        new = {r['key'] for r in rows.get('building_chains', [])}
        return {'chains': [dict(c, mod=True) for c in ix.catalog(extra_chains=new) if c['key'] in new]}

    def recruit_unit(self, key):
        return {'sources': self._rix().unit_sources(key)}

    def area(self, tok):
        ix = self._rix()
        if tok not in ix.areas:
            raise uc.Problem(f'unknown area {tok}')
        src = ac.AreaSource(self.gdb, tok)
        units = []
        for u, e in ac.area_units(self.gdb, src, ix).items():
            units.append({'key': u, 'name': self.tr('land_units_onscreen_name_' + u, u),
                          'where': [{'chain': c, 'name': ix.chain_label(c), 'level': lv} for c, lv in e['chains'].items()],
                          'garrison': e['garrison']})
        regs = sorted(({'key': k, 'name': self.tr('regions_onscreen_' + k, k)} for k, a in self._region_areas().items() if a == tok),
                      key=lambda x: x['name'])
        return {'key': tok, 'name': ix.area_name(tok), 'units': units, 'regions': regs,
                'chains': len(src.chains), 'templates': len(src.keys['slot_templates'])}

    def _area_build(self, spec, warns, logs, probs, src=None):
        """The rows of a mod's new local areas. Returns rows, loc, {area key: old -> new key map}."""
        rows, loc, maps = collections.defaultdict(list), [], {}
        if not spec.get('areas'):
            return rows, loc, maps
        ix = self._rix()
        mod_units = tuple(u.get('key') for u in spec.get('units', []))
        seen = set()
        memo = self.__dict__.setdefault('_area_memo', {})
        for a in spec['areas']:
            try:
                k = a.get('key')
                if k in seen:
                    raise uc.Problem(f"two local areas use the key '{k}'")
                seen.add(k)
                if k in ix.areas:
                    raise uc.Problem(f"local area key '{k}' is one of the game's areas")
                mk = json.dumps([a, mod_units], sort_keys=True)
                if mk not in memo:
                    log, w = {}, []
                    r, l, m = ac.clone_area(self.gdb, self.defs, self.text,
                                            dict(a, _mod_units=mod_units, _from_name=ix.area_name(a.get('clone_from'))),
                                            ix.areas, log, w)
                    memo[mk] = (r, l, m, log, w)
                r, l, m, log, w = memo[mk]
                if src:
                    src.rows(r, f"Local area {a.get('name') or k}"); src.texts(l, f"Local area {a.get('name') or k}")
                warns += w
                for t, rs in r.items():
                    rows[t] += rs
                loc += l
                maps[k] = m
                self._last_area_maps = dict(getattr(self, '_last_area_maps', {}), **{k: m})
                logs.append({'key': f"Local area: {a.get('name') or k}", 'copied': [], 'skipped': [], 'own_copies': [],
                             'factions': list(log.get('factions', [])), 'notes': []})
            except uc.Problem as e:
                probs.append(str(e))
        return rows, loc, maps

    def _check_area_regions(self, spec, probs, warns):
        areas = {a.get('key'): a for a in spec.get('areas') or []}
        ra = self._region_areas()
        camp = spec.get('campaign') or {}
        for reg, k in (camp.get('areas') or {}).items():
            a = areas.get(k)
            name = self.tr('regions_onscreen_' + reg, reg)
            if not a:
                probs.append(f"{name}: local area '{k}' is not in this mod")
            elif ra.get(reg) != a.get('clone_from'):
                probs.append(f"{name}: it isn't in {self._rix().area_name(a.get('clone_from'))}, which {a.get('name') or k} is copied from")
        for sp in camp.get('splits') or []:
            k = sp.get('area')
            if not k:
                continue
            a = areas.get(k)
            src = sp.get('like') if sp.get('from') == mc.FILLER else sp.get('from')
            if not a:
                probs.append(f"{sp.get('name') or 'New region'}: local area '{k}' is not in this mod")
            elif ra.get(src) != a.get('clone_from'):
                probs.append(f"{sp.get('name') or 'New region'}: its settlement is like {self.tr('regions_onscreen_' + src, src)}, "
                             f"which isn't in {self._rix().area_name(a.get('clone_from'))}")

    def recruit_overview(self, body):
        spec, faction = body.get('spec') or {}, body.get('faction')
        cap = {}
        res = self.run(spec, capture=cap)
        rows = cap.get('rows') or {}
        ix = self._rix(rows, spec.get('areas'))
        counts = collections.Counter(self._region_areas().values())
        ra = self._region_areas()
        camp = spec.get('campaign') or {}
        for reg, k in (camp.get('areas') or {}).items():
            if reg in ra:
                counts[ra[reg]] -= 1
            counts[k] += 1
        for sp in camp.get('splits') or []:
            src = sp.get('like') if sp.get('from') == mc.FILLER else sp.get('from')
            counts[sp.get('area') or ra.get(src)] += 1
        mod_units = {u.get('key') for u in spec.get('units', [])}
        mod_chains = {r['key'] for r in rows.get('building_chains', [])}
        owned = collections.Counter()
        try:
            sp = self._startpos()
            for k, r in sp.regions.items():
                if sp.fac_by_id.get(r.get('owning_faction'), {}).get('faction') == faction:
                    a = (camp.get('areas') or {}).get(k) or ra.get(k)
                    if a:
                        owned[a] += 1
        except Exception:
            pass
        out = rcr.overview(ix, faction, counts, mod_units, mod_chains, owned)
        names = {u: self.tr('land_units_onscreen_name_' + u, u) for b in out['blocks'] for c in b['chains'] for u in [x['key'] for x in c['units']]}
        names.update({u.get('key'): u.get('name') for u in spec.get('units', [])})
        for b in out['blocks']:
            for c in b['chains']:
                for x in c['units']:
                    x['name'] = names.get(x['key'], x['key'])
        for x in out['blocked']:
            x['name'] = names.get(x['unit'], x['unit'])
            x['chains'] = [ix.chain_label(c) for c in x['chains']]
        out['faction_name'] = self.tr('factions_screen_name_' + faction, faction)
        out['problems'] = res['problems']
        return out

    # ---- buildings ----
    def buildings_init(self):
        ix = self._rix()
        g = self.gdb
        chains = []
        sib = collections.Counter(r['building_superchain'] for r in ix.chains.values())
        for c, r in ix.chains.items():
            lv = ix.recruit_levels(c)
            if not lv or not c.startswith('phar'):
                continue
            fs = ix.builders(c)
            chains.append({'key': c, 'name': ix.chain_label(c), 'kind': ix.kind(c), 'builders': ix.builders_label(fs), 'n_builders': len(fs),
                           'levels': len(lv), 'category': r.get('chain_category') or '', 'versions': sib[r['building_superchain']]})
        chains.sort(key=lambda x: (x['n_builders'] == 0, x['name'].lower()))
        effects, scopes = self.effect_catalog(bc.building_sources(g), 'building_effects_junction')
        fac_res = {r['unique_id']: r['resource'] for r in g.table('pooled_resource_factor_junctions')['rows']}
        costs = [{'key': f, 'name': self.tr('pooled_resources_display_name_' + fac_res.get(f, ''), f.replace('troy_', '').replace('_buildings', '')).strip()}
                 for f in bc.COST_FACTORS]
        facs = sorted(({'key': f, 'name': self.tr('factions_screen_name_' + f, f)} for f in ix.campaign_factions), key=lambda x: x['name'].lower())
        return {'chains': chains, 'effects': effects, 'scopes': scopes, 'costs': costs, 'factions': facs}

    def building(self, key):
        ix = self._rix()
        if key not in ix.chains:
            raise uc.Problem(f'unknown building {key}')
        levels = bc.chain_info(self.gdb, key, ix)
        for l in levels:
            l['unit_names'] = {u: self.name_of('land_units_onscreen_name_', u) for u in l['units']}
        sc = ix.chains[key]['building_superchain']
        return {'key': key, 'name': ix.chain_label(key), 'levels': levels, 'builders': sorted(ix.builders(key)),
                'versions': [{'key': c, 'name': ix.chain_label(c), 'builders': ix.builders_label(ix.builders(c))}
                             for c, r in ix.chains.items() if r['building_superchain'] == sc and c != key]}

    # ---- region economy ----
    def _econ_tables(self, junctions=False):
        """The Assembly Kit tables a town's economy lives in, as the base game has them."""
        wf = self._wf()
        T = {}
        for t in ECON_TABLES + ((ecc.JUNC,) if junctions else ()):
            b, a = os.path.join(wf.backup, t + '.xml'), wf._ak_file(t)
            p = b if os.path.exists(b) else a
            if os.path.exists(p):
                T[t] = cc.XmlTable(p)
        return T

    def _level_label(self, lv):
        if not lv:
            return ''
        ix = self._rix()
        return ix.level_name(lv) or lv

    def economy_region(self, body):
        """A town's resource and buildings, with the mod's changes to it applied (body: region, economy)."""
        region = body.get('region')
        T = self._econ_tables()
        E = ecc.Economy(self.gdb, T, self.tr)
        warns, probs = [], []
        ch = body.get('economy') or {}
        if ch:
            try:
                ecc.apply(E, {region: ch}, self.gdb, None, warns, lambda k: self.tr('regions_onscreen_' + k, k))
            except uc.Problem as e:
                probs.append(str(e))
        base = ecc.Economy(self.gdb, self._econ_tables(), self.tr).info(region)
        info = E.info(region)
        lab = self._level_label
        info['base'] = {'resource': base['resource'], 'primary': base['primary'], 'secondary': base['secondary'], 'port': base['port'],
                        'public_order': base['public_order']}
        info['names'] = {lv: lab(lv) for lv in set(info['allowed']['primary'] + info['allowed']['secondary'] + info['allowed']['port']
                                                   + [info['primary'], info['port']] + info['secondary'] + base['secondary'] + info['infrastructure']) if lv}
        info['problems'], info['warnings'] = probs, warns
        return info

    def _economy_rows(self, camp, warns):
        """Database rows the economy changes need in the mod pack (slot templates and town icons)."""
        T = self._econ_tables()
        E = ecc.Economy(self.gdb, T, self.tr)
        game = {k: v for k, v in (camp.get('economy') or {}).items() if k in E.region_id}
        new, over, log = ecc.apply(E, game, self.gdb, None, warns, lambda k: self.tr('regions_onscreen_' + k, k))
        return new, over, log

    # ---- deities ----
    def _script_text(self, path):
        """A game script: from the packs, or from out/extracted (Extract game scripts.bat)."""
        try:
            if self.files.exists(path):
                return self.files.read(path).decode('utf-8', 'replace')
        except Exception:
            pass
        p = os.path.join(OUT, 'extracted', *path.split('/'))
        return open(p, encoding='utf-8', errors='replace').read() if os.path.exists(p) else None

    def _dd(self):
        if getattr(self, '_deities', None) is None:
            self._deities = dc.Deities(self.gdb, self.tr, self._script_text(dc.SCRIPT), self._script_text(dc.REALMS_SCRIPT))
        return self._deities

    def deities_init(self):
        dd = self._dd()
        if not hasattr(self, 'know'):
            self.know = ic.EffectKnowledge(self.gdb)
        pic = lambda p: p if p and self.files.exists(p) else ''
        gods = sorted(({'key': g['key'], 'name': g['name'], 'epithet': g['epithet'], 'portrait': pic(g['portrait']),
                        'culture': dc.CULTURES.get(g['culture'], g['culture']), 'levels': len(g['tiers'])} for g in dd.gods.values()),
                      key=lambda x: (x['culture'], x['name'].lower()))
        sources = {r['source'] for r in self.know.scope_rows.values()}
        effects, scopes = self.effect_catalog(sources, dc.JUNC)
        realms = sorted(({'key': k, 'name': dc.realm_name(k), 'regions': len(v),
                          'region_names': [self.tr('regions_onscreen_' + r, r) for r in v[:40]]} for k, v in dd.realms.items()),
                        key=lambda x: x['name'])
        return {'deities': gods, 'effects': effects, 'scopes': scopes, 'realms': realms, 'rules': dd.rules(),
                'scope_src': {s: r['source'] for s, r in self.know.scope_rows.items() if s in scopes},
                'target_sources': dc.TARGET_SOURCES}

    def deity(self, key):
        info = self._dd().info(key)
        if info['portrait'] and not self.files.exists(info['portrait']):
            info['portrait'] = ''
        info['cult_centre_name'] = self.tr('regions_onscreen_' + info['cult_centre'], info['cult_centre']) if info['cult_centre'] else ''
        return info

    # ---- ancient legacies ----
    def _lg(self):
        if getattr(self, '_legacies', None) is None:
            self._legacies = lgc.Legacies(self.gdb, self.tr, self._script_text)
            if not self._legacies.legacies:
                self._legacies = None
                raise uc.Problem("the game's ancient legacy scripts could not be read. Run Extract game scripts.bat.")
        return self._legacies

    def _thing_name(self, kind, key):
        if kind == 'bundle':
            return dc._clean(self.tr('effect_bundles_localised_title_' + key, '')) or key
        if kind == 'unit':
            return self.tr('land_units_onscreen_name_' + key, '') or self.tr('land_units_onscreen_name_' +
                   next((r['land_unit'] for r in self.gdb.table('main_units')['rows'] if r['unit'] == key), ''), key)
        if kind == 'item':
            return self.tr('ancillaries_onscreen_name_' + key, key)
        if kind == 'building':
            return self._rix().level_name(key) or key
        if kind == 'region':
            return self.tr('regions_onscreen_' + key, key)
        if kind == 'faction':
            return self.tr('factions_screen_name_' + key, key)
        if kind == 'resource':
            return self.tr('pooled_resources_display_name_' + key, key)
        return key

    def bundles_init(self):
        """What the effect bundle editor needs: every effect, the kinds of holder and the game's bundle icons."""
        if not hasattr(self, 'know'):
            self.know = ic.EffectKnowledge(self.gdb)
        sources = {r['source'] for r in self.know.scope_rows.values()}
        effects, scopes = self.effect_catalog(sources, bdc.JUNC)
        icons = {}
        for r in self.gdb.table('effect_bundles')['rows']:
            i = r['ui_icon']
            if i and i != '0' and i not in icons:
                icons[i] = next((p for p in (f'ui/campaign ui/effect_bundles/{i}', f'ui/campaign ui/effect_bundles/troy/{i}')
                                 if self.files.exists(p)), '')
        return {'effects': effects, 'scopes': scopes, 'targets': [{'key': k, 'name': v} for k, v in bdc.TARGETS.items()],
                'scope_src': {s: r['source'] for s, r in self.know.scope_rows.items() if s in scopes},
                'target_sources': dc.TARGET_SOURCES,
                'icons': sorted(({'key': k, 'path': p} for k, p in icons.items()), key=lambda x: x['key'].lower())}

    def legacies_init(self):
        lg = self._lg()
        if not hasattr(self, 'know'):
            self.know = ic.EffectKnowledge(self.gdb)
        sources = {r['source'] for r in self.know.scope_rows.values()}
        effects, scopes = self.effect_catalog(sources, dc.JUNC)
        fac_res = {r['unique_id']: r['resource'] for r in self.gdb.table('pooled_resource_factor_junctions')['rows']}
        legs = [{'key': k, 'name': L['name'], 'group': lgc.GROUPS.get(L['group'], L['group'])} for k, L in lg.legacies.items()]
        units = sorted(({'key': r['unit'], 'name': self.tr('land_units_onscreen_name_' + r['land_unit'], r['unit'])}
                        for r in self.gdb.table('main_units')['rows'] if r['unit'].startswith('phar') and r['caste'] not in ('lord', 'hero')),
                       key=lambda x: x['name'].lower())
        sp = self._startpos()
        facs = sorted(({'key': k, 'name': self.tr('factions_screen_name_' + k, k)} for k in sp.id_of), key=lambda x: x['name'].lower())
        return {'legacies': legs, 'effects': effects, 'scopes': scopes, 'units': units, 'factions': facs,
                'factors': {f: self.tr('pooled_resources_display_name_' + r, r) for f, r in fac_res.items()},
                'scope_src': {s: r['source'] for s, r in self.know.scope_rows.items() if s in scopes},
                'target_sources': dc.TARGET_SOURCES}

    def legacy(self, key):
        return self._lg().tree(key, self._thing_name)

    def _court(self):
        if getattr(self, '_court_obj', None) is None:
            c = lgc.Legacies(self.gdb, self.tr, self._script_text, court=True)
            if not c.legacies:
                raise uc.Problem("the game's court scripts could not be read. Run Extract game scripts.bat.")
            self._court_obj = c
        return self._court_obj

    def court_init(self):
        c = self._court()
        return {'parts': [{'key': k, 'name': L['name'], 'group': L['group']} for k, L in c.legacies.items()]}

    def court_part(self, key):
        return self._court().tree(key, self._thing_name)

    # ---- missions, dilemmas and incidents ----
    def _effect_line(self, effect, value):
        t = re.sub(r'\[\[[^\]]*\]\]|\{\{[^}]*\}\}', '', self.tr('effects_description_' + effect, '')).strip()
        if not t:
            return ''
        v = int(value) if float(value).is_integer() else value
        return re.sub(r'%([+-]?)n', lambda m: (f'{v:+}' if m.group(1) == '+' else str(abs(v)) if m.group(1) == '-' else str(v)), t)

    def _event_images(self):
        """Event pictures the game has (ui/eventpics), as the ui_image values events use."""
        pics = set()
        for p in self.files.glob_prefix('ui/eventpics/'):
            if not p.endswith('.png'):
                continue
            k = p[len('ui/eventpics/'):-4]
            if k.endswith('_blood'):
                continue
            pics.add(re.sub(r'_(emboss|painted)$', '', k) if k.startswith('dilemmas_art/') else k)
        if not pics:   # file list without the ui pack: the pictures Pharaoh's own events use
            pics = {r['ui_image'].lower() for t in ('missions', 'dilemmas') for r in self.gdb.table(t)['rows']
                    if r['key'].startswith('phar') and '/' in r['ui_image'] and not r['ui_image'].startswith('all/messenger')}
        def file(k):
            for f in (k + '.png', k + '_painted.png'):
                if self.files.exists('ui/eventpics/' + f):
                    return 'ui/eventpics/' + f
            return ''
        return sorted(({'key': k, 'file': file(k), 'group': 'dilemma' if k.startswith('dilemmas_art/') else 'scene'} for k in pics),
                      key=lambda x: (x['group'], x['key']))

    def _events_data(self):
        if getattr(self, '_evd', None) is None:
            sp = self._startpos()
            self._evd = evc.Data(self.gdb, {k: self.tr('regions_onscreen_' + k, k) for k in sp.regions},
                                 {k: self.tr('factions_screen_name_' + k, k) for k in sp.id_of})
        return self._evd

    def events_init(self):
        g = self.gdb
        sp = self._startpos()
        towns = {r['settlement_id'][11:] for r in g.table('campaign_map_settlements')['rows']}
        regions = sorted(({'key': k, 'name': self.tr('regions_onscreen_' + k, k)} for k in sp.regions if k in towns and '_sea_' not in k),
                         key=lambda x: x['name'].lower())
        factions = sorted(({'key': k, 'name': self.tr('factions_screen_name_' + k, k), 'playable': sp.fac_by_id[i]['playable'] == '1'}
                           for k, i in sp.id_of.items()), key=lambda x: (not x['playable'], x['name'].lower()))
        items = sorted(({'key': r['key'], 'name': self.tr('ancillaries_onscreen_name_' + r['key'], r['key']), 'category': r['category']}
                        for r in g.table('ancillaries')['rows'] if r['category'] in ic.CATEGORIES and r['key'].startswith('phar')),
                       key=lambda x: x['name'].lower())
        eff = collections.defaultdict(list)
        for r in g.table('effect_bundles_to_effects_junctions')['rows']:
            line = self._effect_line(r['effect_key'], r['value'])
            if line:
                eff[r['effect_bundle_key']].append(line)
        bundles = []
        for r in g.table('effect_bundles')['rows']:
            if r['bundle_target'] != 'faction' or not r['key'].startswith('phar') or not eff.get(r['key']):
                continue
            nm = re.sub(r'\[\[[^\]]*\]\]|\{\{[^}]*\}\}', '', self.tr('effect_bundles_localised_title_' + r['key'], '')).strip()
            if not nm or nm.startswith('(') or len(nm) < 4:   # some bundles' titles are only a range: name them from the key
                nm = re.sub(r'^phar_(main|map|sea|comb|combi)_|effect_bundle_?', '', r['key']).replace('_', ' ').strip().capitalize() + (f' {nm}' if nm else '')
            bundles.append({'key': r['key'], 'name': nm, 'effects': eff[r['key']][:6]})
        bundles.sort(key=lambda x: x['name'].lower())
        ix = self._rix()
        levels = []
        for lv, r in ix.levels.items():
            c = r['chain']
            if c in ix.chains and c.startswith('phar') and ix.builders(c):
                nm = ix.level_name(lv)
                if nm:
                    levels.append({'key': lv, 'name': nm, 'chain': ix.chain_label(c)})
        levels.sort(key=lambda x: (x['name'].lower(), x['key']))
        res = [{'key': k, 'name': self.tr('pooled_resources_display_name_' + k, k.replace('troy_', '')).strip()} for k in evc.RESOURCES]
        return {'factions': factions, 'regions': regions, 'items': items, 'bundles': bundles, 'levels': levels, 'resources': res,
                'images': self._event_images(), 'defaults': evc.DEFAULT_IMAGE}

    # ---- campaign generals ----
    def general_name(self, t):
        m = re.match(r'phar_(?:main|map|sea)_general_(obedience_)?(\w+)$', t)
        if not m:
            return t
        return f"{m.group(2).replace('_', ' ').title()} {'obedient general' if m.group(1) else 'general'}"

    def generals_init(self):
        types = gc.general_types(self.gdb)
        perm = collections.Counter(r['subtype'] for r in self.gdb.table('faction_agent_permitted_subtypes')['rows'] if r['agent'] == 'general')
        out = [{'key': k, 'name': self.general_name(k), 'factions': perm[k], 'names_group': r['names_group']} for k, r in types.items()]
        groups = sorted(self.gdb.keys_of('names_groups', 'ID'))
        label = lambda g: re.sub(r'^(phar_(main|map|sea)_)?names_', '', g).replace('_', ' ').title()
        cf = self._campaign_factions() or []
        facs = sorted(({'key': f, 'name': self.tr('factions_screen_name_' + f, f)} for f in cf), key=lambda x: x['name'].lower())
        return {'types': sorted(out, key=lambda x: x['name']), 'names_groups': [{'key': g, 'name': label(g)} for g in groups if g],
                'factions': facs}

    def general(self, key):
        info = gc.type_info(self.gdb, key)
        for b in info['bodyguards']:
            tail = re.sub(r'^.*?bodyguard_[a-z]+_[a-z]+_', '', b['unit']).replace('_', ' ')
            b['name'] = f"{self.name_of('land_units_onscreen_name_', b['unit'])} ({tail})" if tail != b['unit'] else b['unit']
        info['factions'] = [f for f in info['factions'] if f in set(self._campaign_factions() or info['factions'])]
        info['name'] = self.general_name(key)
        return info

    # ---- diplomacy and AI ----
    def ai_families(self):
        fam = collections.OrderedDict()
        for k in sorted(self.gdb.keys_of('cai_personality_groups', 'key')):
            if not k.startswith('phar'):
                continue
            m = re.match(r'(.*)_(easy|normal|hard)$', k)
            fam.setdefault(m.group(1) if m else k, set()).add(m.group(2) if m else '')
        out = []
        for base, lv in fam.items():
            nm = re.sub(r'^phar_(main|map|sea)_(personality_group_)?|_?personality_group(_plah)?$', '', base).replace('_', ' ').strip()
            out.append({'key': base, 'name': nm.capitalize() or base, 'levels': {'easy', 'normal', 'hard'} <= lv})
        return sorted(out, key=lambda x: x['name'])

    def _ai_overrides(self, ai):
        """Difficulty versions of the chosen AI personalities (cai_personality_group_overrides): override rows for
        keys the game has, new rows for the rest."""
        fams = {f['key']: f for f in self.ai_families()}
        have = {(r['difficulty_handicap'], r['faction_key'], r['campaign_key'], r['player_faction'], r['player_subculture'],
                 r['player_culture']) for r in self.gdb.table('cai_personality_group_overrides')['rows']}
        over, new = [], []
        for f, base in ai.items():
            fam = fams.get(base)
            for h in (1, -2, -3):
                g = (base + ('_easy' if h > 0 else '_hard')) if fam and fam['levels'] else base
                r = {'difficulty_handicap': h, 'faction_key': f, 'personality_group': g, 'campaign_key': cc.CAMPAIGN,
                     'player_faction': '', 'player_subculture': '', 'player_culture': ''}
                (over if (h, f, cc.CAMPAIGN, '', '', '') in have else new).append(r)
        return {'over': over, 'new': new}

    def diplomacy_init(self):
        sp = self._startpos()
        fams = self.ai_families()
        def fam_of(g):
            m = re.match(r'(.*)_(easy|normal|hard)$', g or '')
            return m.group(1) if m else (g or '')
        F = {r['key']: r for r in self.gdb.table('factions')['rows']}
        factions = sorted(({'key': k, 'name': cc._NAMES.get('fac:' + k, k), 'playable': sp.fac_by_id[i]['playable'] == '1',
                            'major': sp.fac_by_id[i]['is_major'] == '1', 'ai': fam_of(sp.fac_by_id[i].get('cai_personality_group')),
                            'subculture': self.tr('cultures_subcultures_name_' + F.get(k, {}).get('subculture', ''), ''),
                            'regions': sum(1 for r in sp.regions.values() if r['owning_faction'] == i)}
                           for k, i in sp.id_of.items()), key=lambda x: (not x['playable'], x['name'].lower()))
        return {'factions': factions, 'relations': sp.relations(), 'families': fams}

    def suggest(self, src, faction):
        u, why = uc.suggest_recruit_like(self.gdb, src, faction)
        return {'unit': u, 'name': self.tr('land_units_onscreen_name_' + u, u) if u else None, 'why': why,
                'options': self.recruitable(faction)}

    def recruitable(self, faction):
        g = self.gdb
        fa = {r['key']: r for r in g.table('factions')['rows']}
        if faction not in fa:
            return []
        grp = fa[faction]['military_group']
        allowed = {r['unit'] for r in g.table('units_to_groupings_military_permissions')['rows'] if r['military_group'] == grp}
        built = {r['unit'] for r in g.table('building_units_allowed')['rows'] if r['unit'] in allowed and r['faction'] in ('', faction)}
        return sorted(({'key': u, 'name': self.tr('land_units_onscreen_name_' + u, u)} for u in built), key=lambda x: x['name'])

    def run(self, spec, build=False, capture=None):
        with self.lock:
            mod = spec.get('mod_name', '')
            if not uc.KEY_RE.match(mod or ''):
                return {'ok': False, 'problems': ['Mod name: use 3-80 lowercase letters, digits and underscores.'],
                        'warnings': [], 'log': []}
            all_rows, all_loc, logs, probs, warns = collections.defaultdict(list), [], [], [], []
            keys_seen = set()
            saved_spec, spec = spec, json.loads(json.dumps(spec))   # effect bundles are expanded into this copy
            if spec.get('effect_bundles'):
                if not hasattr(self, 'know'):
                    self.know = ic.EffectKnowledge(self.gdb)
                used = []
                bdc.expand(self.gdb, self.know, spec, probs, used, lambda c: self._rix().chain_label(c))
                if used:
                    logs.append({'key': 'Effect bundles in other effect lists', 'copied': [], 'skipped': [], 'factions': used,
                                 'own_copies': [], 'notes': []})
            deity_lua = legacy_lua = court_lua = None
            over_rows, over_loc = {}, []
            ch_over, ch_loc_over, ch_removals = collections.defaultdict(list), [], collections.defaultdict(set)
            src = cl.Sources()

            def mark(part):   # rows, removals and texts that came in since the last mark belong to this part of the mod
                for pool in (all_rows, ch_over, over_rows):
                    src.rows(pool, part)
                src.removals(ch_removals, part)
                for texts in (all_loc, ch_loc_over, over_loc):
                    src.texts(texts, part)
            if spec.get('effect_bundles'):
                try:
                    rows, loc = bdc.build(self.gdb, self.know, spec['effect_bundles'], logs, warns)
                    for t, rs in rows.items():
                        all_rows[t] += rs
                    all_loc += loc
                except uc.Problem as e:
                    probs.append(str(e))
                mark('Effect bundles')
            area_rows, area_loc, area_maps = self._area_build(spec, warns, logs, probs, src)
            for t, rs in area_rows.items():
                all_rows[t] += rs
            all_loc += area_loc
            rix = None
            def unit_label(u):
                return (f"Changed unit {(u.get('name') or '').strip() or self.name_of('land_units_onscreen_name_', u.get('unit'))}"
                        if u.get('kind') == 'change' else f"Unit {u.get('name') or u.get('key')}")
            art_files = {}   # own unit models and textures (unit_art.py), added to the pack's files below
            anim_entries, anim_frgs = [], {}   # the units' own animation tables (separate AI, unit_anim.py)
            for u in spec.get('units', []):
                part = unit_label(u)
                if u.get('kind') == 'change':
                    try:
                        if 'change:' + str(u.get('unit')) in keys_seen:
                            raise uc.Problem(f"{u.get('unit')} is changed twice; change it in one place")
                        keys_seen.add('change:' + str(u.get('unit')))
                        log = {}

                        def get_rix():
                            return self._rix(area_rows, spec.get('areas')) if area_rows else self._rix()
                        new, over, rem, lnew, lover = uch.change_unit(self.gdb, self.defs, u, get_rix, log)
                        warns += ustats.warnings(self.gdb, u, STAT_FIELDS, ustats.unit_namer(self.gdb, self.tr))   # stats far off (separate AI, builder "stats")
                        for t, rs in new.items():
                            all_rows[t] += rs
                        for t, rs in over.items():
                            ch_over[t] += rs
                        for t, ks in rem.items():
                            ch_removals[t] |= set(ks)
                        all_loc += lnew; ch_loc_over += lover
                        nm = (u.get('name') or '').strip() or self.tr('land_units_onscreen_name_' + str(u.get('unit')), u.get('unit'))
                        logs.append({'key': f"Changed: {nm}", 'copied': [], 'skipped': [], 'factions': log.get('factions', []),
                                     'own_copies': log.get('own_copies', []), 'notes': log.get('notes', [])})
                    except uc.Problem as e:
                        probs.append(str(e))
                    mark(part)
                    continue
                try:
                    if u.get('key') in keys_seen:
                        raise uc.Problem(f"two units use the key '{u.get('key')}'")
                    keys_seen.add(u.get('key'))
                    if not (u.get('name') or '').strip():
                        raise uc.Problem(f"{u.get('key') or 'unit'}: give it a display name")
                    log = {}
                    rows, loc = uc.clone_unit(self.gdb, self.defs, self.profile, u, log)
                    warns += ustats.warnings(self.gdb, u, STAT_FIELDS, ustats.unit_namer(self.gdb, self.tr))   # stats far off (separate AI, builder "stats")
                    if u.get('art'):
                        art_files.update(ua.build(self.gdb, self.files, u, rows, mod, warns, log))
                        art_files.update(gmount.apply(self.gdb, self.files, u, rows, art_files, log, warns))   # a general on a chariot or horse (separate AI "mountedgen")
                        art_files.update(hero.apply(self.gdb, u, rows, log, warns, files=self.files, art_files=art_files) or {})   # who wears it: general/bodyguards (separate AI "d8", D8 P0); fitted to the bigger general skeleton (separate AI "s2fit")
                        art_files.update(gelder.build(self.gdb, self.files, u, rows, mod, warns, log))   # elder model (separate AI "polish")
                    ucol.apply(self.gdb, u, rows, art_files, log)   # faction colours kept and checked (separate AI "factioncolours")
                    hero.make_single(self.gdb, u, rows, log, warns)   # one hero figure, no bodyguards (separate AI "d8", D8 P2)
                    art_files.update(uchar.apply(self.gdb, self.files, u, rows, art_files, mod, log, warns))   # chariot size and crew looks (separate AI "chariot", D10 P0)
                    art_files.update(uhorse.apply(self.gdb, self.files, u, rows, art_files, mod, log, warns))   # your own horses (separate AI "horse", D10 P3)
                    art_files.update(ucbody.apply(self.gdb, self.files, u, rows, mod, log, warns))   # your own chariot body (separate AI "chariotbody", D10 P3)
                    if u.get('look'):   # the game's parts mixed into the unit's look (separate AI, unit_look.py)
                        art_files.update(ulook.build(self.gdb, ua._Overlay(self.files, art_files), self._look_cat(), u, rows, art_files, log))
                        warns += log.pop('look_warnings', [])   # CA's parts library (separate AI, builder "armoury")
                    # ---- variety inside the unit (separate AI, builder "variety", unit_variety.py): after the look, before the card ----
                    vinfo = {} if getattr(self, '_variety_want', None) == u.get('key') else None
                    art_files.update(uvar.apply(self.gdb, self.files, u, rows, art_files, log, warns, info=vinfo))
                    if vinfo is not None:
                        self._variety_got = vinfo
                    if uanim.changes(u):   # the unit's own animation table (separate AI, unit_anim.py)
                        entry, frgs, own = uanim.build(self.gdb, self.files, self._anim_tables(), u, rows, log)
                        anim_entries.append(entry); anim_frgs.update(frgs); art_files.update(own)   # own: the unit's own .anim clips
                    if uchar.anim_wanted(u):   # chariot crew roles' own animation tables (separate AI "chariot2", D10 P1)
                        for entry, frgs, own in ucrew.build(self.gdb, self.files, self._anim_tables(), u, rows, log):
                            anim_entries.append(entry); anim_frgs.update(frgs); art_files.update(own)
                    if ganim.wanted(u):   # the general's own clips (separate AI, builder general2, general_anim.py)
                        entry, frgs, own = ganim.build(self.gdb, self.files, self._anim_tables(), u, rows, log, warns)
                        if entry:
                            anim_entries.append(entry); anim_frgs.update(frgs); art_files.update(own)
                    if uhanim.wanted(u):   # the horses' own clips (separate AI, builder horseanim, unit_horse_anim.py): after the rider's table
                        for entry, frgs, own in uhanim.build(self.gdb, self.files, self._anim_tables(), u, rows, log, anim_entries):
                            anim_entries.append(entry); anim_frgs.update(frgs); art_files.update(own)
                    usnd.apply(self.gdb, u, rows, log, warns, tables=self._anim_tables,   # sounds and voices (separate AI "sounds", round 10):
                               name=lambda k: self.tr('land_units_onscreen_name_' + k, k))   # after the builders that change weapon or mount
                    if uanim.changes(u) or u.get('art'):   # checks before building (separate AI, unit_checks.py, A7): warnings only
                        a7 = uchecks.check(self.gdb, self.files, self._anim_tables() if uanim.changes(u) else None, u, art_files)
                        warns += a7; self.a7_by_unit[u.get('key')] = a7   # A10 (separate AI): kept per unit for its steps
                    else:
                        self.a7_by_unit.pop(u.get('key'), None)   # A10 (separate AI)
                    if getattr(self, '_preview_want', None) == u.get('key'):   # clip previews (separate AI, anim_preview.py, A4)
                        self._preview_got = apv.gather(ua._Overlay(self.files, art_files), self.gdb, u, rows, art_files, self._anim_tables)
                    def render_card(u=u, rows=rows):   # unit card rendered in Blender (separate AI): only on a build or Render card now
                        cid, notes = ucr.render(ua._Overlay(self.files, art_files), self.gdb, u, rows, art_files, CARDS, CARD_JOBS, OUT,
                                                do_render=build or getattr(self, '_render_now', None) == u.get('key'),
                                                soldier=0 if build else getattr(self, '_render_soldier', 0))
                        self._rendered = getattr(self, '_rendered', {}); self._rendered[u.get('key')] = cid
                        return cid, notes
                    art_files.update(ucard.build(self.files, CARDS, u, rows, log, render_card))   # unit card (separate AI)
                    def render_portrait(sizes, u=u, rows=rows):   # general's portrait in Blender (separate AI, builder portrait, D8 P1)
                        pid, notes = ucr.render_portrait(ua._Overlay(self.files, art_files), self.gdb, u, rows, art_files, sizes,
                                                         CARDS, CARD_JOBS, OUT,
                                                         do_render=build or getattr(self, '_portrait_now', None) == u.get('key'))
                        self._portraited = getattr(self, '_portraited', {}); self._portraited[u.get('key')] = pid
                        return pid, notes
                    art_files.update(uportrait.build(self.gdb, ua._Overlay(self.files, art_files), u, rows, log, warns,
                                                     render_portrait, CARDS, build))   # general's portrait: copied or rendered (replaces d8's portrait_check)
                    px = getattr(self, '_parts_export', None)
                    if px and px[0] == u.get('key'):   # Copy parts for Blender (separate AI)
                        self._parts_done = ucr.export_parts(ua._Overlay(self.files, art_files), self.gdb, u, rows, art_files, px[2], px[1])
                    if getattr(self, '_render_now', None) == u.get('key') and u.get('key') not in getattr(self, '_rendered', {}):
                        render_card()   # the look's Preview renders the unit whatever card it has
                    if u.get('bodyguard_for'):
                        ch_over[gc.JUNC] += gc.bodyguard_rows(self.gdb, u, u['key'], log)
                    if 'recruit' in u:
                        if rix is None:
                            rix = self._rix(area_rows, spec.get('areas'))
                        rcr.apply_recruit(rix, self.gdb, self.defs, u, u['key'], rows, log)
                    for t, rs in rows.items():
                        all_rows[t] += rs
                    all_loc += loc
                    logs.append({'key': u['key'], 'copied': log.get('copied', []), 'skipped': log.get('skipped', []),
                                 'factions': log.get('factions', []), 'own_copies': log.get('own_copies', []),
                                 'notes': log.get('notes', [])})
                except uc.Problem as e:
                    probs.append(str(e))
                mark(part)
            gkeys = set()
            for gspec in spec.get('generals') or []:
                try:
                    if gspec.get('key') in gkeys:
                        raise uc.Problem(f"two general types use the key '{gspec.get('key')}'")
                    gkeys.add(gspec.get('key'))
                    log = {}
                    rows, rem, loc = gc.clone_general(self.gdb, self.defs, gspec, {u.get('key') for u in spec.get('units', [])},
                                                      self._campaign_factions(), log, warns)
                    for t, rs in rows.items():
                        all_rows[t] += rs
                    for t, ks in rem.items():
                        ch_removals[t] |= set(ks)
                    all_loc += loc
                    logs.append({'key': f"General type: {gspec.get('name') or gspec.get('key')}", 'copied': [], 'skipped': [],
                                 'factions': log.get('factions', []), 'own_copies': [], 'notes': log.get('notes', [])})
                except uc.Problem as e:
                    probs.append(str(e))
                mark(f"General type {gspec.get('name') or gspec.get('key')}")
            # one copy of a campaign art set per (art set, unit), shared by D9's map figure and D8 P3's portrait and card
            # (separate AI, builder general2): with both ticks the copied looks get the map uniform and the pictures
            camp_copies = gart.ArtSetCopies(self.gdb, all_rows)
            # ---- the general's campaign-map figure (added by a separate AI, builder "d9", unit_campaign_figure.py, D9 P0) ----
            # after the units and general types: it follows every junction row that makes a general lead a ticked unit
            probs += ucfig.apply_all(self.gdb, self.files, spec.get('units', []), all_rows, ch_over, logs, warns, copies=camp_copies,
                                     art_files=art_files)   # art_files: map looks fitted to their set's skeleton (separate AI "s2fit")
            mark('Campaign map figures')
            # ---- the general's own campaign-map clips (separate AI "mountedgen", campaign_clips.py, D9 P2) ----
            cprobs, cfiles = cclips.apply_all(self.gdb, ua._Overlay(self.files, art_files), spec.get('units', []), all_rows, logs,
                                              warns, copies=camp_copies)
            probs += cprobs; art_files.update(cfiles)
            # ---- the general's campaign portrait and card (separate AI, builder general2, general_art.py, D8 P3) ----
            gprobs, gfiles = gart.apply_all(self.gdb, ua._Overlay(self.files, art_files), spec.get('units', []), all_rows, ch_over,
                                            logs, warns, copies=camp_copies)
            probs += gprobs; art_files.update(gfiles)
            mark('Campaign portraits and cards')
            bkeys = set()
            for bspec in spec.get('buildings') or []:
                try:
                    k = bspec.get('key') if bspec.get('kind') != 'change' else 'change:' + str(bspec.get('chain'))
                    if k in bkeys:
                        raise uc.Problem(f"two buildings use the key '{k}'" if bspec.get('kind') != 'change' else f"{bspec.get('chain')} is changed twice")
                    bkeys.add(k)
                    if not hasattr(self, 'know'):
                        self.know = ic.EffectKnowledge(self.gdb)
                    if rix is None:
                        rix = self._rix(area_rows, spec.get('areas')) if area_rows else self._rix()
                    log = {}
                    rows, over, rem, loc, lover = bc.build(self.gdb, self.defs, self.text, bspec, rix, self.know,
                                                           {u.get('key') for u in spec.get('units', [])}, log, warns)
                    for t, rs in rows.items():
                        all_rows[t] += rs
                    for t, rs in over.items():
                        ch_over[t] += rs
                    for t, ks in rem.items():
                        ch_removals[t] |= set(ks)
                    all_loc += loc; ch_loc_over += lover
                    nm = (bspec.get('name') or '').strip() or (rix.chain_label(bspec.get('chain') or bspec.get('clone_from') or ''))
                    logs.append({'key': ('Changed building: ' if bspec.get('kind') == 'change' else 'Building: ') + nm, 'copied': [],
                                 'skipped': [], 'factions': log.get('factions', []), 'own_copies': [], 'notes': log.get('notes', [])})
                except uc.Problem as e:
                    probs.append(str(e))
                mark(f"Changed building {bspec.get('chain')}" if bspec.get('kind') == 'change' else f"Building {bspec.get('name') or bspec.get('key')}")
            if spec.get('deities') or spec.get('deity_rules'):
                try:
                    if not hasattr(self, 'know'):
                        self.know = ic.EffectKnowledge(self.gdb)
                    rows, over, rem, lover, patch = dc.build(self.gdb, self.know, self._dd(), spec.get('deities') or [],
                                                             spec.get('deity_rules'), logs, warns, self._effect_line)
                    for t, rs in rows.items():
                        all_rows[t] += rs
                    for t, rs in over.items():
                        ch_over[t] += rs
                    for t, ks in rem.items():
                        ch_removals[t] |= set(ks)
                    ch_loc_over += lover
                    deity_lua = dc.script(mod, patch)
                except uc.Problem as e:
                    probs.append(str(e))
                mark('Deities')
            if spec.get('legacies'):
                try:
                    if not hasattr(self, 'know'):
                        self.know = ic.EffectKnowledge(self.gdb)
                    rows, over, rem, lover, lines = lgc.build(self.gdb, self.know, self._lg(), spec['legacies'], logs, warns,
                                                              self._effect_line)
                    for t, rs in rows.items():
                        all_rows[t] += rs
                    for t, rs in over.items():
                        ch_over[t] += rs
                    for t, ks in rem.items():
                        ch_removals[t] |= set(ks)
                    ch_loc_over += lover
                    legacy_lua = lgc.script(mod, lines)
                except uc.Problem as e:
                    probs.append(str(e))
                mark('Ancient legacies')
            if spec.get('court'):
                try:
                    if not hasattr(self, 'know'):
                        self.know = ic.EffectKnowledge(self.gdb)
                    rows, over, rem, lover, lines = lgc.build(self.gdb, self.know, self._court(), spec['court'], logs, warns,
                                                              self._effect_line, field='part', what='Court')
                    for t, rs in rows.items():
                        all_rows[t] += rs
                    for t, rs in over.items():
                        ch_over[t] += rs
                    for t, ks in rem.items():
                        ch_removals[t] |= set(ks)
                    ch_loc_over += lover
                    court_lua = lgc.script(mod, lines, "the court's")
                except uc.Problem as e:
                    probs.append(str(e))
                mark('The court')
            if all_rows.get('units_to_groupings_military_permissions'):   # several parts of a mod may allow the same pair
                seen, keep = set(), []
                for r in all_rows['units_to_groupings_military_permissions']:
                    if (r['unit'], r['military_group']) not in seen:
                        seen.add((r['unit'], r['military_group'])); keep.append(r)
                all_rows['units_to_groupings_military_permissions'] = keep
            if anim_entries:   # the mod's own animpack with the units' animation tables (separate AI)
                art_files.update(uanim.pack(mod, self._anim_tables().ver, anim_entries, anim_frgs))
            extra = dict(art_files)
            if deity_lua:
                extra[f'script/campaign/mod/{mod}_deities.lua'] = deity_lua.encode('utf-8')
            if legacy_lua:
                extra[f'script/campaign/mod/{mod}_legacies.lua'] = legacy_lua.encode('utf-8')
            if court_lua:
                extra[f'script/campaign/mod/{mod}_court.lua'] = court_lua.encode('utf-8')
            if spec.get('items'):
                if not hasattr(self, 'know'):
                    self.know = ic.EffectKnowledge(self.gdb)
                for it in spec['items']:
                    try:
                        if it.get('key') in keys_seen:
                            raise uc.Problem(f"two entries use the key '{it.get('key')}'")
                        keys_seen.add(it.get('key'))
                        log, w = {}, []
                        rows, loc = ic.clone_item(self.gdb, it, self.know, log, w)
                        for t, rs in rows.items():
                            all_rows[t] += rs
                        all_loc += loc; warns += w
                        how = []
                        d = it.get('drop') or {}
                        if d.get('common'):
                            how.append('common post-battle drop')
                        if d.get('rare_realms'):
                            how.append(f"rare drop in {len(d['rare_realms'])} region(s)")
                        if d.get('start_gift'):
                            how.append("given to the player's faction leader in new campaigns")
                        logs.append({'key': it['key'], 'copied': log.get('copied', []), 'skipped': [],
                                     'factions': [f"obtained by: {', '.join(how)}"] if how else
                                     ['obtained by: nothing yet (no drop list chosen)'], 'own_copies': [], 'notes': []})
                    except uc.Problem as e:
                        probs.append(str(e))
                    mark(f"Item {it.get('name') or it.get('key')}")
                try:
                    if not hasattr(self, 'realm_list'):
                        self.realm_list = ic.realms(self.gdb, self.files)
                    lua = ic.drop_script(mod, spec['items'], self.realm_list)
                    if lua:
                        extra[f'script/campaign/mod/{mod}.lua'] = lua.encode('utf-8')
                except uc.Problem as e:
                    probs.append(str(e))
            if spec.get('events'):
                try:
                    ev_log = []
                    rows, loc, checked = evc.build(self.gdb, self.defs, self._events_data(), spec['events'], ev_log, warns,
                                                  mod_items={i.get('key') for i in spec.get('items') or [] if i.get('key')},
                                                  mod_bundles={b.get('key') for b in spec.get('effect_bundles') or []
                                                               if b.get('key') and (b.get('target') or 'faction') == 'faction'})
                    for t, rs in rows.items():
                        all_rows[t] += rs
                    all_loc += loc
                    extra[f'script/campaign/mod/{mod}_events.lua'] = evc.script(mod, checked).encode('utf-8')
                    logs.append({'key': 'Missions, dilemmas and incidents', 'copied': [], 'skipped': [], 'factions': ev_log, 'own_copies': [],
                                 'notes': []})
                except uc.Problem as e:
                    probs.append(str(e))
                mark('Events')
            if spec.get('techs'):
                try:
                    self._td()
                    if not hasattr(self, 'know'):
                        self.know = ic.EffectKnowledge(self.gdb)
                    t_new, over_rows, t_loc, over_loc = tc.build(self.gdb, spec['techs'], self.know, warns, logs)
                    for t, rs in t_new.items():
                        all_rows[t] += rs
                    all_loc += t_loc
                    for s in spec['techs']:
                        if s.get('icon') and not self.tech_icon(s['icon']):
                            probs.append(f"{s.get('name') or s.get('key')}: icon {s['icon']} is not in the game files")
                except uc.Problem as e:
                    probs.append(str(e))
                mark('Technologies')
            if spec.get('tips') or spec.get('faction_texts'):
                try:
                    l_new, l_over, l_loc, l_oloc = lc.build(self.gdb, spec.get('tips', []), spec.get('faction_texts', []), warns, logs,
                                                            known_text=self.text, longest=self.tip_longest())
                    for t, rs in l_new.items():
                        all_rows[t] += rs
                    over_rows = collections.defaultdict(list, over_rows)
                    for t, rs in l_over.items():
                        over_rows[t] += rs
                    all_loc += l_loc
                    over_loc = over_loc + l_oloc
                except uc.Problem as e:
                    probs.append(str(e))
                mark('Loading screens')
            if spec.get('factions'):
                fd = self._fd()
                mod_units = {u.get('key'): u.get('clone_from') for u in spec.get('units', [])}
                fkeys = set()
                for f in spec['factions']:
                    try:
                        if f.get('key') in fkeys:
                            raise uc.Problem(f"two factions use the key '{f.get('key')}'")
                        fkeys.add(f.get('key'))
                        log = {}
                        rows, loc = fc.clone_faction(self.gdb, fd, f, mod_units, self.text, log, warns)
                        for t, rs in rows.items():
                            all_rows[t] += rs
                        all_loc += loc
                        logs.append({'key': f.get('name') or f.get('key'), 'copied': log.get('copied', []), 'skipped': [],
                                     'factions': log.get('factions', []), 'own_copies': [], 'notes': log.get('notes', [])})
                    except uc.Problem as e:
                        probs.append(str(e))
                    mark(f"Faction {f.get('name') or f.get('key')}")
            camp = spec.get('campaign') or {}
            if camp.get('areas') or any(sp.get('area') for sp in camp.get('splits') or []):
                self._check_area_regions(spec, probs, warns)
                logs.append({'key': 'Local areas in the campaign', 'copied': [], 'skipped': [], 'own_copies': [], 'notes': [],
                             'factions': [f"{self.tr('regions_onscreen_' + r, r)} -> {k}" for r, k in (camp.get('areas') or {}).items()]
                             + [f"{sp.get('name') or 'New region'} (new) -> {sp['area']}" for sp in camp.get('splits') or [] if sp.get('area')]})
            if any(camp.get(k) for k in MAP_KEYS):
                try:
                    plan = self._plan(camp)
                    probs += plan['problems']; warns += plan['warnings']
                    if not plan['problems']:
                        for t, rs in plan['rows'].items():
                            all_rows[t] += rs
                        all_loc += plan['loc']
                        extra.update(plan['extra'])
                        mf = self.mapjob.folder(mod)
                        built = plan['map'] and self.mapjob.built(mod, plan['hash'])
                        ai = built and mc.ai_built(mf)
                        notes = []
                        if plan['map']:
                            notes.append('AI map data (hlp_data, spd_data) rebuilt for the new map.' if ai else
                                         'The AI map data (hlp_data, spd_data) is the base game\'s. "Build the AI map data" in the campaign map makes new ones.')
                        if plan['extra']:
                            notes.append('Regions moved between provinces: the pack carries the whole region_to_province_junctions '
                                         'table in place of the base game\'s (another mod that changes it would clash).')
                        lines = [f"{s.name} ({s.key}): " + ('on the unplayable land, settlement like ' if sp.get('from') == mc.FILLER
                                                             else 'split from ') + f"{self.tr('regions_onscreen_' + s.template, s.template)}, "
                                 f"province {plan['prov'].pname(s.province)}" for sp, s in zip(camp.get('splits') or [], plan['specs'])]
                        lines += plan['prov'].summary()
                        names = {s.key: s.name for s in plan['specs']}
                        if plan.get('opened'):
                            lines.append(f"{len(plan['opened'])} impassable hexes made passable (test)")
                        for b, r in zip(camp.get('borders') or [], plan['border_results']):
                            lines.append(f"{names.get(b['to']) or self.tr('regions_onscreen_' + b['to'], b['to'])}: takes "
                                         + ', '.join(f'{n} hexes from {d}' for d, n in r['donors'].items()))
                        logs.append({'key': 'Map and provinces', 'copied': [], 'skipped': [], 'own_copies': [],
                                     'factions': lines, 'notes': notes})
                        if built:
                            for f in mc.MAP_FILES + (mc.AI_FILES if ai else ()):
                                extra[f'campaign_maps/{cc.CAMPAIGN}/{f}'] = open(os.path.join(mf, f), 'rb').read()
                        elif plan['map']:
                            (probs if build else warns).append('Map: not processed yet. Click "Prepare for BOB" in the campaign map.')
                except uc.Problem as e:
                    probs.append(str(e))
            mark('Campaign map')
            if camp.get('ai'):
                ov = self._ai_overrides(camp['ai'])
                over_rows = collections.defaultdict(list, over_rows)
                over_rows['cai_personality_group_overrides'] += ov['over']
                all_rows['cai_personality_group_overrides'] += ov['new']
                mark('Campaign start: AI personalities')
            if camp.get('economy'):
                try:
                    enew, eover, elog = self._economy_rows(camp, warns)
                    for t, rs in enew.items():
                        all_rows[t] += rs
                    over_rows = collections.defaultdict(list, over_rows)
                    for t, rs in eover.items():
                        over_rows[t] += rs
                    if elog:
                        logs.append({'key': 'Region economy', 'copied': [], 'skipped': [], 'factions': elog, 'own_copies': [], 'notes': []})
                except uc.Problem as e:
                    probs.append(str(e))
                mark('Region economy')
            # every part has added its rows: find where parts meet, then ship the tables rows were taken out of
            over_rows = collections.defaultdict(list, over_rows)
            for t, rs in ch_over.items():
                over_rows[t] += rs
            over_loc = list(over_loc) + ch_loc_over
            meet = []
            cl.resolve(self.gdb, self.defs, all_rows, over_rows, ch_removals, all_loc, over_loc, src, probs, meet, warns)
            if spec.get('units') and (spec.get('buildings') or any(u.get('recruit') == [] for u in spec['units'])):
                try:   # a unit's recruitment and the buildings' unit lists must agree
                    rcr.agreement(rix or (self._rix(area_rows, spec.get('areas')) if area_rows else self._rix()), self.gdb, spec,
                                  all_rows, over_rows, ch_removals, unit_label, probs, warns)
                except uc.Problem as e:
                    probs.append(str(e))
            if meet:
                logs.append({'key': 'Parts of this mod that change the same things', 'copied': [], 'skipped': [], 'factions': meet,
                             'own_copies': [], 'notes': []})
            for t, gone in ch_removals.items():
                pk = uch._keys(self.defs, t)
                ovr = {tuple(r[f] for f in pk): r for r in over_rows.pop(t, [])}
                rows = [ovr.pop(tuple(r[f] for f in pk), r) for r in self.gdb.table(t)['rows'] if tuple(r[f] for f in pk) not in gone]
                files = mc.table_files(self, t, rows + list(ovr.values()))
                if any(p in extra for p in files):
                    probs.append(f"Two parts of this mod each ship the whole {t} table; only one copy can be in the pack.")
                extra.update(files)
                warns.append(f"Taking rows out of {t} means the pack carries the whole table in place of the base game's: "
                             "another mod that changes that table will clash with this one.")
            if any(camp.get(k) for k in ('regions', 'armies', 'new_armies', 'diplomacy', 'ai', 'economy') + MAP_KEYS):
                try:
                    sp = self._startpos()
                    clog = sp.apply(camp, warns, mod_units={u.get('key') for u in spec.get('units', [])})
                    logs.append({'key': 'Campaign start', 'copied': [], 'skipped': [], 'factions': clog, 'own_copies': [], 'notes': []})
                    b = self._wf().built(mod)
                    if not b or b.get('hash') != cc.spec_hash(camp):
                        msg = ('Campaign start: not built yet. Click "Prepare for BOB" in the campaign map, run BOB, then build.'
                               if not b else 'Campaign start: changed since BOB built it. Click "Prepare for BOB" again and rerun BOB.')
                        (probs if build else warns).append(msg)
                    else:
                        extra[f'campaigns/{cc.CAMPAIGN}/startpos.esf'] = open(b['path'], 'rb').read()
                except uc.Problem as e:
                    probs.append(str(e))
            shipped = [p.rsplit('/', 1)[-1][:-4] for p in extra if p.startswith('script/campaign/mod/') and p.endswith('.lua')]
            same = [n for n in shipped if n in self._game_script_names()]
            if same:   # the game's mod loader skips a script whose name is already loaded
                probs.append(f"Mod name: the game has a script called {same[0]}.lua, so this mod's script of that name would never run. "
                             "Choose another mod name.")
            if not any(spec.get(x) for x in ('units', 'items', 'techs', 'tips', 'faction_texts', 'factions', 'areas', 'generals', 'buildings', 'events', 'deities', 'deity_rules', 'legacies', 'court', 'effect_bundles')) and not any(camp.values()):
                probs.append('Add at least one unit, item, technology, faction, event or loading screen change.')
            if not probs:
                merged = collections.defaultdict(list, {t: list(rs) for t, rs in all_rows.items()})
                for t, rs in over_rows.items():
                    merged[t] += rs
                probs += uc.check(self.gdb, self.defs, merged, ua._Overlay(self.files, art_files), self.profile,   # separate AI: own card files count
                                  [u for u in spec.get('units', []) if u.get('kind') != 'change'], warns)
            if capture is not None:
                capture['rows'] = all_rows
            res = {'ok': not probs, 'problems': probs, 'warnings': sorted(set(warns)), 'log': logs}
            if build and not probs:   # A5 (separate AI, builder ux): never write a pack while the game runs
                if game_state.guard_build(GAME, probs, res['warnings']):
                    res['ok'] = False
            if build and not probs:
                path = os.path.join(DATA, mod + '.pack')
                try:
                    res['files'] = uc.write_pack(path, mod, all_rows, all_loc, self.defs, self.gdb, extra,
                                                 override_rows=over_rows, override_loc=over_loc)
                    res['pack'] = path
                    json.dump(saved_spec, open(os.path.join(SPECS, mod + '.json'), 'w', encoding='utf-8'), indent=1)
                except (uc.Problem, OSError) as e:
                    res['ok'] = False; res['problems'] = [f'Pack not written: {e}']
            res['problems'] = [plain_errors.explain(p) for p in res['problems']]   # A5 (separate AI): plain words
            return res

    # ---- unit cards (added by a separate AI, see unit_card.py) ----
    def cards_list(self):
        with self.lock:
            if getattr(self, '_cards', None) is None:
                self._cards = ucard.Cards(self.files, self.gdb, self.tr)
            return {'cards': self._cards.list()}

    def card_save(self, body):
        try:
            pngs = {k: base64.b64decode(v) for k, v in (body.get('pngs') or {}).items() if isinstance(v, str)}
        except ValueError:
            raise uc.Problem('unit card: the pictures did not arrive whole')
        return {'id': ucard.save_own(CARDS, pngs)}

    def card_render(self, body):
        """Render one unit now (Render card now, or the look's Preview with `soldier`: which of each slot's alternatives):
        runs a check of the whole mod with that unit rendered."""
        key = body.get('key')
        self._render_now, self._rendered, self._render_soldier = key, {}, int(body.get('soldier') or 0)
        try:
            res = self.run(body.get('spec') or {})
        finally:
            self._render_now, self._render_soldier = None, 0
        cid = self._rendered.get(key)
        if not cid:
            mine = [p for p in res.get('problems', []) if key and key in p]
            raise uc.Problem((mine or res.get('problems') or ['the card was not rendered'])[0])
        return {'id': cid}

    # ---- general portraits (added by a separate AI, builder portrait, unit_portrait.py, D8 P1) ----
    def portrait_render(self, body):
        """Render one general's portrait now (Render portrait now): a check of the whole mod with it rendered."""
        key = body.get('key')
        self._portrait_now, self._portraited = key, {}
        try:
            res = self.run(body.get('spec') or {})
        finally:
            self._portrait_now = None
        pid = self._portraited.get(key)
        if not pid:
            mine = [p for p in res.get('problems', []) if key and key in p] or \
                [w for w in res.get('warnings', []) if key and key in w and 'portrait' in w]
            raise uc.Problem((mine or res.get('problems') or
                              ["the unit's card has a portrait of its own, so none is rendered"])[0])
        return {'id': pid}

    def portrait_own(self, pid, folder):
        return uportrait.read_rendered(CARDS, pid, folder)

    def look_parts(self, body):
        """Copy parts for Blender: one soldier's models and textures, read-only, into a folder with a parts.json."""
        key = body.get('key') or ''
        if not uc.KEY_RE.match(key):
            raise uc.Problem('give the unit a key first')
        folder = (body.get('folder') or '').strip() or os.path.join(OUT, 'ca_parts', key)
        self._parts_export, self._parts_done = (key, int(body.get('soldier') or 0), folder), None
        try:
            res = self.run(body.get('spec') or {})
        finally:
            self._parts_export = None
        if not self._parts_done:
            mine = [p for p in res.get('problems', []) if key in p]
            raise uc.Problem((mine or res.get('problems') or ['the parts were not copied'])[0])
        n, notes = self._parts_done
        return {'folder': folder, 'files': n, 'notes': notes}

    def unit_variety(self, body):
        """The unit's slots with their alternatives and how often each shows (separate AI, builder "variety")."""
        key = body.get('key') or ''
        self._variety_want, self._variety_got = key, None
        try:
            res = self.run(body.get('spec') or {})
        finally:
            self._variety_want = None
        if self._variety_got is None:
            mine = [p for p in res.get('problems', []) if key and key in p]
            raise uc.Problem((mine or res.get('problems') or ['the unit was not checked'])[0])
        if self._variety_got.get('error'):
            raise uc.Problem(self._variety_got['error'])
        return self._variety_got

    def _look_cat(self):
        if getattr(self, '_lookcat', None) is None:
            self._lookcat = ulook.Catalogue(self.files, self.gdb, self.tr)
            self._lookcat.armoury = armoury.Library(self.files, self._lookcat, OUT)   # separate AI, builder "armoury"
        return self._lookcat

    # ---- CA's parts library (added by a separate AI, builder "armoury", round 10; armoury.py) ----
    def _armoury_thumbs(self):
        if getattr(self, '_arthumbs', None) is None:
            self._arthumbs = armoury.Thumbs(OUT, os.path.join(OUT, 'armoury', 'thumbs'), CARD_JOBS)
        return self._arthumbs

    def armoury_offer(self, q):
        """The CA parts that fit one slot of a look (section 8, CA's parts library)."""
        with self.lock:
            lib = self._look_cat().armoury
            return armoury.offer(lib, q.get('slot', ''), q.get('attach', ''), q.get('anim', ''), q.get('q', ''),
                                 q.get('kind', ''), troy=q.get('troy') == '1', limit=int(q.get('limit') or 120))

    def armoury_thumbs(self, body):
        """Pictures of the parts the page shows: ready ones at once, the rest rendered in the background."""
        paths = [p for p in (body.get('paths') or [])[:200] if isinstance(p, str)]
        with self.lock:
            lib = self._look_cat().armoury
            paths = [p for p in paths if armoury.norm(p) in lib.index()['parts']]
        return self._armoury_thumbs().request(self.files, lib, paths)

    def armoury_copy(self, body):
        """Copy for Blender: the picked parts' models and textures, read-only, for the add-on's Import CA Part."""
        paths = [p for p in (body.get('paths') or []) if isinstance(p, str)]
        if not paths:
            raise uc.Problem("CA's parts library: pick a part first")
        folder = (body.get('folder') or '').strip().strip('"') or os.path.join(OUT, 'armoury', 'parts')
        with self.lock:
            done, notes = armoury.copy_for_blender(self.files, self._look_cat().armoury, paths, folder,
                                                   self._armoury_thumbs())
        return {'folder': folder, 'parts': [os.path.basename(d) for d in done], 'notes': notes}

    def look_units(self):
        with self.lock:
            return self._look_cat().summary()

    def _anim_tables(self):   # the game's animation tables, read once (separate AI, unit_anim.py)
        if getattr(self, '_animtab', None) is None:
            self._animtab = uanim.Tables(self.files)
        return self._animtab

    def anim_unit(self, key):
        """The animation table of a game unit and its actions, for section 10 (separate AI)."""
        with self.lock:
            m = next((r for r in self.gdb.table('main_units')['rows'] if r['unit'] == key), None)
            if not m:
                raise uc.Problem(f'animations: no game unit {key}')
            lu = next((r for r in self.gdb.table('land_units')['rows'] if r['key'] == m['land_unit']), {})
            table = (lu.get('man_animation') or '').lower()
            t = self._anim_tables()
            if table not in t.entries:
                raise uc.Problem(f"animations: {key}'s table {table or '(none)'} is not in the game's animation tables")
            return {'table': table, 'skeleton': t.entries[table]['skeleton'], 'actions': t.actions(table)}

    def anim_autofill(self, key, folder):
        """Your clips to the copied unit's actions by role (separate AI, roadmap A1): {slots, lines}."""
        base = self.anim_unit(key)
        with self.lock:
            own = uanim.own_clips(folder)
            slots, lines = uanim.autofill(self._anim_tables(), base['table'], own['clips'])
            fit = uanim.preset_fit(own.get('unit_preset'), base['table'])   # A8 (presets, separate AI)
            if fit:
                lines = [fit] + lines
        return {'slots': slots, 'lines': lines}

    def anim_general(self, key, folder):
        """The general of a game general's unit: his own animation table, and your clips to his actions by role
        (separate AI, builder general2, general_anim.py): {general, table, skeleton, slots, lines}."""
        with self.lock:
            m = next((r for r in self.gdb.table('main_units')['rows'] if r['unit'] == key), None)
            if not m or m.get('caste') != 'lord':
                raise uc.Problem(f'animations: {key} is not a general\'s unit')
            lu = next((r for r in self.gdb.table('land_units')['rows'] if r['key'] == m['land_unit']), {})
            if any(lu.get(f) for f in ('mount', 'engine', 'articulated_record')) and gmount.kind_of(self.gdb, lu) == 'foot':
                raise uc.Problem(f'animations: {key} is a general on a chariot or a mount; only a general on foot can get clips of his own for now')
            pers, table = gmount.general_table(self.gdb, lu)   # chariot and horse generals too (separate AI "mountedgen")
            t = self._anim_tables()
            if table not in t.entries:
                raise uc.Problem(f"animations: the general's table {table or '(none)'} is not in the game's animation tables")
            slots, lines = ganim.autofill(t, table, folder, getattr(self, 'files', None)) if folder else ({}, [])
            return {'general': pers['key'], 'table': table, 'skeleton': t.entries[table]['skeleton'], 'slots': slots,
                    'lines': lines, 'actions': len(t.actions(table))}

    def anim_clips(self, folder):
        """The unit's own clips in a folder the Unit Bridge add-on wrote (separate AI, step B1)."""
        return uanim.own_clips(folder)

    def anim_sources(self, table, slot):
        """Other tables with this action, with a few units that use each (separate AI)."""
        with self.lock:
            t = self._anim_tables()
            names = collections.defaultdict(set)
            for x in self._look_cat().units().values():
                names[(x['anim'] or '').lower()].add(x['name'])
            out = []
            for n, c, clip in t.sources(table, int(slot)):
                us = sorted(names.get(n, set()))
                out.append({'table': n, 'count': c, 'clip': clip, 'units': us[:3], 'more': max(0, len(us) - 3)})
            out.sort(key=lambda x: (not x['units'], x['table']))
            return out

    # ---- clip previews (added by a separate AI, anim_preview.py, roadmap A4) ----
    def _previews(self):
        if getattr(self, '_pv', None) is None:
            self._pv = apv.Previews(OUT, PREVIEWS, CARD_JOBS)
        return self._pv

    @staticmethod
    def _preview_stamp(spec, key):
        """What the unit's previews depend on: its part of the mod and the files in its clips and art folders."""
        u = next((x for x in spec.get('units', []) if x.get('key') == key), None)
        stamp = [u]
        for folder in ((u or {}).get('anim') or {}).get('clips'), ((u or {}).get('art') or {}).get('folder'):
            if folder and os.path.isdir(folder):
                stamp.append(sorted((e.name, e.stat().st_mtime, e.stat().st_size) for e in os.scandir(folder) if e.is_file()))
        return json.dumps(stamp, sort_keys=True, default=str)

    def anim_preview(self, body):
        """Start (or find) the preview of one action of a unit: {id, state, info}. The unit's models and table are
        gathered by a check of the mod, kept until the unit or its folders change."""
        key, spec = body.get('key') or '', body.get('spec') or {}
        if not uc.KEY_RE.match(key):
            raise uc.Problem('give the unit a key first')
        stamp = self._preview_stamp(spec, key)
        cache = getattr(self, '_pv_units', None) or {}
        self._pv_units = cache
        if cache.get(key, (None,))[0] != stamp:
            self._preview_want, self._preview_got = key, None
            try:
                res = self.run(spec)
            finally:
                self._preview_want = None
            if not self._preview_got:
                mine = [p for p in res.get('problems', []) if key in p]
                raise uc.Problem((mine or res.get('problems') or ['the unit could not be read for its preview'])[0])
            cache[key] = (stamp, self._preview_got)
        job, blobs, pid, info = apv.make_job(cache[key][1], int(body.get('slot')), int(body.get('pick') or 0))
        return self._previews().request(job, blobs, pid, info)

    # ---- guided new-unit steps (added by a separate AI, builder a10, unit_steps.py, roadmap A10) ----
    a7_by_unit = {}   # unit key -> the A7 warnings of the last check (set in run)

    def unit_steps(self, body):
        """The six steps at the top of a new unit's page: {steps, next, current}. body: {unit (as saved), ui
        {art_on, card_mode, src_name}, check (the page's last check: problems, warnings, built) or null}."""
        u, ui = body.get('unit') or {}, body.get('ui') or {}
        return usteps.steps(u, check=body.get('check'), ui=ui, src_name=ui.get('src_name') or '',
                            anim_warns=self.a7_by_unit.get(u.get('key')))

    def sounds(self, key):   # the copied unit's sounds and the choices, in plain words (separate AI "sounds", round 10)
        return usnd.describe(self.gdb, key, lambda k: self.tr('land_units_onscreen_name_' + k, k))

    def chariot(self, key):   # a chariot or horseman unit's parts and crew, read-only (separate AI "chariot", D10 M0)
        d = uhorse.add_to(self.gdb, self.files, uchar.describe(self.gdb, self.files, key))   # + Horses choice (separate AI "horse", D10 P3)
        try:   # + Horse clips choice (separate AI "horseanim", D10 P3 P1); the page works without it
            return uhanim.add_to(self.gdb, self._anim_tables(), d)
        except uc.Problem:
            return d

    # ---- D10 P3 your own horses (separate AI, builder "horse", unit_horse.py) ----
    def horse_check(self, folder, skeleton=''):
        """Check folder for the Horses choice: what the horse folder holds (round 8, separate AI "beasts": checked
        against the mount's skeleton, horse01 / oxen01 / camel01)."""
        with self.lock:
            return uhorse.check_folder(folder, skeleton or uhorse.SKELETON)

    def horse_parts(self, body):
        """Copy CA's horse for Blender: the copied unit's CA horse, its skeleton and a parts.json, read-only."""
        unit = body.get('unit') or ''
        with self.lock:
            folder = (body.get('folder') or '').strip().strip('"') or os.path.join(OUT, 'ca_parts', uhorse.parts_dir_name(self.gdb, unit))   # round 8 (beasts): <unit>_oxen / _camel
            out = uhorse.copy_for_blender(self.gdb, self.files, unit, folder)
            try:   # a few of CA's horse clips too, for Import CA Horse Clip (separate AI "horseanim", D10 P3 P1)
                out.update(uhanim.copy_clips(self.gdb, self.files, self._anim_tables(), unit, folder))
            except uc.Problem as exc:
                out['clip_notes'] = [str(exc)]
            return out

    def horse_anim_autofill(self, unit, folder):
        """The horses' actions filled from your clips (separate AI "horseanim", D10 P3 P1): {slots, lines, table}."""
        with self.lock:
            tables = self._anim_tables()
            mount = uhanim._source_mount(self.gdb, {'clone_from': unit}).get('mount')
            if not mount:
                raise uc.Problem(f'horse clips: {unit} has no horses (copy a horsemen or chariot unit)')
            d = uhanim.add_to(self.gdb, tables, {'horse': {'key': mount}})
            c = d['horse'].get('clips') or {}
            if not c.get('can'):
                raise uc.Problem(f"horse clips: {c.get('why') or 'this unit has no horses'}")
            slots, lines = uhanim.autofill(tables, c['table'].lower(), uanim.own_clips(folder)['clips'],
                                           c.get('skeleton') or uhanim.SKELETON)   # round 9 (separate AI "beastclips"): oxen and camels
        return {'slots': slots, 'lines': lines, 'table': c['table']}

    def chariot_body(self, key):   # the chariot's model, skeleton and detail levels, read-only (separate AI "chariotbody", D10 P3)
        with self.lock:
            return ucbody.describe(self.gdb, self.files, key)

    def chariot_body_copy(self, body):
        """Copy chariot for Blender (separate AI "chariotbody", D10 P3): CA's chariot model, its skeleton and textures,
        read-only, into a folder with a chariot.json for the Unit Bridge add-on's Import CA Chariot."""
        unit = body.get('unit') or ''
        folder = (body.get('folder') or '').strip().strip('"') or os.path.join(OUT, 'ca_chariots', unit)
        with self.lock:
            return ucbody.copy_for_blender(self.gdb, self.files, unit, folder)

    def chariot_anim_autofill(self, role, folder):
        """A crew role's own actions filled from your clips (separate AI "chariot2", D10 P1): {slots, lines, table}."""
        with self.lock:
            table = ucrew.role_table(self.gdb, role)
            own = uanim.own_clips(folder)
            slots, lines = ucrew.autofill(self._anim_tables(), self.files, table, own['clips'])
        return {'slots': slots, 'lines': lines, 'table': table}

    def look_unit(self, key):
        with self.lock:
            u = self._look_cat().unit(key)
            return {k: u[k] for k in ('key', 'name', 'anim', 'card', 'standin', 'slots')}

    def card_own(self, cid, folder):
        return ucard.read_own(CARDS, cid, folder)

    def art_check(self, body):
        """What a unit's art folder holds, for the page's "Check folder" (unit_art.py)."""
        with self.lock:
            return ua.describe(self.gdb, self.files, body.get('art') or {}, body.get('clone_from'))

    def _game_script_names(self):
        """Names (without .lua) of the game's own Lua scripts."""
        if getattr(self, '_script_names', None) is None:
            self._script_names = {p.rsplit('/', 1)[-1][:-4] for p in self.files.where if p.startswith('script/') and p.endswith('.lua')}
            ex = os.path.join(OUT, 'extracted', 'script')
            for root, _, names in os.walk(ex):
                self._script_names |= {n[:-4] for n in names if n.endswith('.lua')}
        return self._script_names

    # ---- Test in a battle (separate AI, builder "testbattle", round 10; testbattle.py, docs/designs/testbattle.md) ----
    def _testruns(self):
        if getattr(self, '_tb', None) is None:
            self._tb = testbattle.Runs(GAME, DATA, OUT, lambda path, name, files: uc.write_pack(path, name, {}, [], self.defs, None, files))
        return self._tb

    def testbattle_start(self, body):
        """Build the pack as Build pack does, then start the game with only this mod and the test helper.
        body: the spec plus "test": {"launcher_mods": bool, "start_game": bool, "auto_battle": bool (default on)}."""
        opts = body.pop('test', None) or {}
        res = self.run(body, build=True)
        if not res.get('ok'):
            return dict(res, test=None)
        units = testbattle.test_units(body, self.gdb, self.name_of)
        res['test'] = self._testruns().start(body.get('mod_name', ''), units, res.get('files') or [],
                                             launcher_mods=bool(opts.get('launcher_mods')),
                                             auto_battle=opts.get('auto_battle', True) is not False,
                                             start_game=opts.get('start_game', True) is not False)
        return res

    def testbattle_status(self):
        return self._testruns().status()

    def testbattle_logs(self):
        return self._testruns().read_logs()
    # ---- end of Test in a battle ----

    def save(self, spec):
        mod = spec.get('mod_name', '')
        if not uc.KEY_RE.match(mod or ''):
            raise uc.Problem('Mod name: use 3-80 lowercase letters, digits and underscores.')
        p = os.path.join(SPECS, mod + '.json')
        json.dump(spec, open(p, 'w', encoding='utf-8'), indent=1)
        return {'saved': p}

    def open_spec(self, name):
        if not re.match(r'^[a-z0-9_]+\.json$', name):
            raise uc.Problem('bad file name')
        return json.load(open(os.path.join(SPECS, name), encoding='utf-8'))


def norm_icon(p):
    return (p or '').replace('\\', '/').lower()


DATA_OBJ = None
BLENDER_JOBS = blender_jobs.Jobs(OUT)   # roadmap stage 2 (9 Dec 2026)
PICK_LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype='application/json'):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code); self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == '/':
                return self._send(200, open(os.path.join(HERE, 'editor.html'), 'rb').read(), 'text/html; charset=utf-8')
            if u.path == '/favicon.ico':
                self.send_response(204); self.end_headers(); return
            if u.path == '/api/init':
                return self._send(200, DATA_OBJ.init())
            if u.path == '/api/unit':
                return self._send(200, DATA_OBJ.unit(q['key']))
            if u.path == '/api/suggest':
                return self._send(200, DATA_OBJ.suggest(q['src'], q['faction']))
            if u.path == '/api/items/init':
                return self._send(200, DATA_OBJ.items_init())
            if u.path == '/api/item':
                return self._send(200, DATA_OBJ.item(q['key']))
            if u.path == '/api/campaign/init':
                return self._send(200, DATA_OBJ.campaign_init())
            if u.path == '/api/factions/init':
                return self._send(200, DATA_OBJ.factions_init())
            if u.path == '/api/faction':
                return self._send(200, DATA_OBJ.faction(q['key']))
            if u.path == '/api/loading/init':
                return self._send(200, DATA_OBJ.loading_init())
            if u.path == '/api/techs/init':
                return self._send(200, DATA_OBJ.techs_init())
            if u.path == '/api/techs/tree':
                return self._send(200, DATA_OBJ.tech_tree(q['key']))
            if u.path == '/api/tech':
                return self._send(200, DATA_OBJ.tech(q['key']))
            if u.path == '/api/blender/status':   # roadmap stage 2: the add-on run from the editor
                return self._send(200, BLENDER_JOBS.status())
            if u.path == '/api/blender/weapons':
                return self._send(200, {'weapons': blender_jobs.WEAPONS})
            if u.path == '/api/tools/state':   # New unit mode: the built pack, RPFM and AssetEditor (redesign)
                mod = re.sub(r'[^A-Za-z0-9_\-]', '', q.get('mod', ''))
                if not mod:
                    return self._send(200, {'error': 'No mod name.'})
                return self._send(200, outside_tools.state(os.path.join(DATA, mod + '.pack'), [k for k in q.get('keys', '').split(',') if k]))
            if u.path == '/api/file':
                try:
                    return self._send(200, DATA_OBJ.file(q['path']), 'image/png')
                except uc.Problem:
                    return self._send(404, b'', 'image/png')
            if u.path == '/api/look/units':   # a unit's look from the game's parts (separate AI)
                return self._send(200, DATA_OBJ.look_units())
            if u.path == '/api/look/unit':
                return self._send(200, DATA_OBJ.look_unit(q['key']))
            if u.path == '/api/sounds':   # sounds and voices (separate AI "sounds", round 10)
                try:
                    return self._send(200, DATA_OBJ.sounds(q.get('unit', '')))
                except uc.Problem as exc:
                    return self._send(200, {'error': plain_errors.explain(str(exc))})
            if u.path == '/api/armoury/offer':   # CA's parts library (separate AI, builder "armoury")
                return self._send(200, DATA_OBJ.armoury_offer(q))
            if u.path == '/api/armoury/thumb':
                try:
                    return self._send(200, DATA_OBJ._armoury_thumbs().image(q.get('id', '')), 'image/png')
                except uc.Problem:
                    return self._send(404, b'', 'image/png')
            if u.path == '/api/chariot':   # chariot and crew read-out (separate AI "chariot", D10 M0)
                return self._send(200, DATA_OBJ.chariot(q['key']))
            if u.path == '/api/horse/check':   # your horse's folder (separate AI "horse", D10 P3)
                try:
                    return self._send(200, DATA_OBJ.horse_check(q.get('dir', ''), q.get('skeleton', '')))   # + skeleton (round 8, beasts)
                except uc.Problem as exc:
                    return self._send(200, {'error': plain_errors.explain(str(exc))})
            if u.path == '/api/horse/anim/autofill':   # the horses' own clips (separate AI "horseanim", D10 P3 P1)
                try:
                    return self._send(200, DATA_OBJ.horse_anim_autofill(q.get('unit', ''), q.get('dir', '')))
                except uc.Problem as exc:
                    return self._send(200, {'error': plain_errors.explain(str(exc))})
            if u.path == '/api/chariot/body':   # the chariot's body read-out (separate AI "chariotbody", D10 P3)
                return self._send(200, DATA_OBJ.chariot_body(q['key']))
            if u.path == '/api/chariot/anim/autofill':   # a crew role's own clips (separate AI "chariot2", D10 P1)
                try:
                    return self._send(200, DATA_OBJ.chariot_anim_autofill(q.get('role', ''), q.get('dir', '')))
                except uc.Problem as exc:
                    return self._send(200, {'error': plain_errors.explain(str(exc))})
            if u.path == '/api/anim/unit':   # a unit's own animation table (separate AI)
                return self._send(200, DATA_OBJ.anim_unit(q['key']))
            if u.path == '/api/anim/autofill':   # your clips to the unit's actions by role (separate AI)
                try:
                    return self._send(200, DATA_OBJ.anim_autofill(q['key'], q.get('dir', '')))
                except uc.Problem as exc:
                    return self._send(200, {'error': plain_errors.explain(str(exc))})   # A5: plain words
            if u.path == '/api/anim/general':   # the general's own clips (separate AI, builder general2)
                try:
                    return self._send(200, DATA_OBJ.anim_general(q['key'], q.get('dir', '')))
                except uc.Problem as exc:
                    return self._send(200, {'error': plain_errors.explain(str(exc))})
            if u.path == '/api/anim/clips':   # your own clips from Blender (separate AI)
                try:
                    return self._send(200, DATA_OBJ.anim_clips(q.get('dir', '')))
                except uc.Problem as exc:
                    return self._send(200, {'error': plain_errors.explain(str(exc))})   # A5: plain words
            if u.path == '/api/anim/sources':
                return self._send(200, DATA_OBJ.anim_sources(q['table'], q['slot']))
            if u.path == '/api/anim/preview/status':   # clip previews (separate AI, A4)
                return self._send(200, DATA_OBJ._previews().status(q.get('id', '')))
            if u.path == '/api/anim/preview/img':
                try:
                    return self._send(200, DATA_OBJ._previews().image(q.get('id', '')), 'image/png')
                except uc.Problem:
                    return self._send(404, b'', 'image/png')
            if u.path == '/api/cards':   # unit cards (separate AI)
                return self._send(200, DATA_OBJ.cards_list())
            if u.path == '/api/portrait/own':   # a rendered general's portrait (separate AI, builder portrait)
                try:
                    return self._send(200, DATA_OBJ.portrait_own(q.get('id', ''), q.get('folder', 'portholes')), 'image/png')
                except uc.Problem:
                    return self._send(404, b'', 'image/png')
            if u.path == '/api/card/own':
                try:
                    return self._send(200, DATA_OBJ.card_own(q.get('id', ''), q.get('size', 'icons')), 'image/png')
                except uc.Problem:
                    return self._send(404, b'', 'image/png')
            if u.path == '/api/recruit/init':
                return self._send(200, DATA_OBJ.recruit_init())
            if u.path == '/api/recruit/unit':
                return self._send(200, DATA_OBJ.recruit_unit(q['key']))
            if u.path == '/api/buildings/init':
                return self._send(200, DATA_OBJ.buildings_init())
            if u.path == '/api/building':
                return self._send(200, DATA_OBJ.building(q['key']))
            if u.path == '/api/generals/init':
                return self._send(200, DATA_OBJ.generals_init())
            if u.path == '/api/general':
                return self._send(200, DATA_OBJ.general(q['key']))
            if u.path == '/api/court/init':
                return self._send(200, DATA_OBJ.court_init())
            if u.path == '/api/court/part':
                return self._send(200, DATA_OBJ.court_part(q['key']))
            if u.path == '/api/legacies/init':
                return self._send(200, DATA_OBJ.legacies_init())
            if u.path == '/api/legacy':
                return self._send(200, DATA_OBJ.legacy(q['key']))
            if u.path == '/api/deities/init':
                return self._send(200, DATA_OBJ.deities_init())
            if u.path == '/api/deity':
                return self._send(200, DATA_OBJ.deity(q['key']))
            if u.path == '/api/events/init':
                return self._send(200, DATA_OBJ.events_init())
            if u.path == '/api/bundles/init':
                return self._send(200, DATA_OBJ.bundles_init())
            if u.path == '/api/diplomacy/init':
                return self._send(200, DATA_OBJ.diplomacy_init())
            if u.path == '/api/area':
                return self._send(200, DATA_OBJ.area(q['key']))
            if u.path == '/api/open':
                return self._send(200, DATA_OBJ.open_spec(q['name']))
            if u.path == '/api/testbattle/status':   # Test in a battle (separate AI, builder "testbattle", round 10)
                return self._send(200, DATA_OBJ.testbattle_status())
            # ---- A5 / A3 (separate AI, builder ux): restart handshake, the shared library folder ----
            if u.path == '/api/ping':
                return self._send(200, {'editor': editor_control.WHO})
            if u.path == '/api/library':
                if self.headers.get('Host', '').split(':')[0] not in ('127.0.0.1', 'localhost'):
                    return self._send(403, {'error': 'local use only'})
                return self._send(200, ulib.listing(OUT, q.get('dir') or None))
            return self._send(404, {'error': 'not found'})
        except uc.Problem as e:
            return self._send(400, {'error': plain_errors.explain(str(e))})   # A5 (separate AI): plain words
        except Exception as e:
            traceback.print_exc(); return self._send(500, {'error': plain_errors.explain(f'{type(e).__name__}: {e}{_where(e)}')})

    def do_POST(self):
        try:
            if self.headers.get('Host', '').split(':')[0] not in ('127.0.0.1', 'localhost'):
                return self._send(403, {'error': 'local use only'})
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            if self.path in ('/api/blender/model', '/api/blender/anims'):   # roadmap stage 2
                try:
                    return self._send(200, BLENDER_JOBS.start(self.path.rsplit('/', 1)[1], body))
                except blender_jobs.JobError as exc:
                    return self._send(200, {'error': str(exc)})
            if self.path == '/api/pick':   # a file or folder dialog on this PC
                with PICK_LOCK:
                    try:
                        return self._send(200, {'path': blender_jobs.pick(body.get('kind', 'file'), body.get('title', ''))})
                    except Exception as exc:
                        return self._send(200, {'error': f'No file dialog here ({exc}): paste the path instead.'})
            if self.path in ('/api/tools/rpfm', '/api/tools/assetedit'):   # New unit mode (redesign)
                mod = re.sub(r'[^A-Za-z0-9_\-]', '', body.get('mod', ''))
                pack = os.path.join(DATA, mod + '.pack')
                try:
                    if self.path.endswith('rpfm'):
                        return self._send(200, outside_tools.open_rpfm(pack))
                    inner = body.get('inner', '')
                    contents = outside_tools.pack_contents(pack) or {}
                    if inner not in contents.get('models', []) + contents.get('anims', []):
                        return self._send(200, {'error': 'That file is not in the built pack.'})
                    return self._send(200, outside_tools.open_assetedit(pack, inner))
                except outside_tools.ToolError as exc:
                    return self._send(200, {'error': str(exc)})
            if self.path == '/api/check':
                return self._send(200, DATA_OBJ.run(body))
            if self.path == '/api/build':
                return self._send(200, DATA_OBJ.run(body, build=True))
            if self.path == '/api/campaign/status':
                return self._send(200, DATA_OBJ.campaign_status(body.get('mod_name', ''), body.get('campaign') or {}))
            if self.path == '/api/campaign/prepare':
                return self._send(200, DATA_OBJ.campaign_prepare(body))
            if self.path == '/api/economy/region':
                return self._send(200, DATA_OBJ.economy_region(body))
            if self.path == '/api/campaign/split':
                return self._send(200, DATA_OBJ.split_check(body))
            if self.path == '/api/campaign/border':
                return self._send(200, DATA_OBJ.border_check(body))
            if self.path == '/api/campaign/aibuild':
                return self._send(200, DATA_OBJ.campaign_aibuild(body))
            if self.path == '/api/campaign/gamebuild':
                return self._send(200, DATA_OBJ.campaign_gamebuild(body))
            if self.path == '/api/campaign/cancel':
                return self._send(200, DATA_OBJ.campaign_cancel())
            if self.path == '/api/recruit/chains':
                return self._send(200, DATA_OBJ.recruit_chains(body))
            if self.path == '/api/recruit/overview':
                return self._send(200, DATA_OBJ.recruit_overview(body))
            if self.path == '/api/horse/parts':   # Copy CA's horse for Blender (separate AI "horse", D10 P3)
                try:
                    return self._send(200, DATA_OBJ.horse_parts(body))
                except uc.Problem as exc:
                    return self._send(200, {'error': plain_errors.explain(str(exc))})
            if self.path == '/api/chariot/body/copy':   # Copy chariot for Blender (separate AI "chariotbody", D10 P3)
                return self._send(200, DATA_OBJ.chariot_body_copy(body))
            if self.path == '/api/unit/variety':   # variety inside a unit (separate AI, builder "variety")
                return self._send(200, DATA_OBJ.unit_variety(body))
            if self.path == '/api/look/parts':   # Copy parts for Blender (separate AI)
                return self._send(200, DATA_OBJ.look_parts(body))
            if self.path == '/api/armoury/thumbs':   # CA's parts library (separate AI, builder "armoury")
                return self._send(200, DATA_OBJ.armoury_thumbs(body))
            if self.path == '/api/armoury/copy':
                return self._send(200, DATA_OBJ.armoury_copy(body))
            if self.path == '/api/portrait/render':   # general portraits (separate AI, builder portrait)
                return self._send(200, DATA_OBJ.portrait_render(body))
            if self.path == '/api/card/render':   # unit cards (separate AI)
                return self._send(200, DATA_OBJ.card_render(body))
            if self.path == '/api/anim/preview':   # clip previews (separate AI, A4)
                return self._send(200, DATA_OBJ.anim_preview(body))
            if self.path == '/api/card/save':   # unit cards (separate AI)
                return self._send(200, DATA_OBJ.card_save(body))
            if self.path == '/api/art/check':
                return self._send(200, DATA_OBJ.art_check(body))
            if self.path == '/api/stats/compare':   # stats with a comparison (separate AI, builder "stats", unit_stats.py)
                return self._send(200, ustats.compare(DATA_OBJ.gdb, body.get('unit'), body.get('set'), body.get('costs'), STAT_FIELDS,
                                                      ustats.unit_namer(DATA_OBJ.gdb, DATA_OBJ.tr)))
            if self.path == '/api/unit/steps':   # A10 guided new-unit steps (separate AI)
                return self._send(200, DATA_OBJ.unit_steps(body))
            if self.path == '/api/save':
                return self._send(200, DATA_OBJ.save(body))
            if self.path == '/api/testbattle/start':   # Test in a battle (separate AI, builder "testbattle", round 10)
                return self._send(200, DATA_OBJ.testbattle_start(body))
            if self.path == '/api/testbattle/logs':   # read the game's logs now (same)
                return self._send(200, DATA_OBJ.testbattle_logs())
            # ---- A5 / A3 (separate AI, builder ux) ----
            if self.path == '/api/library':
                try:
                    ulib.set_library(OUT, body.get('folder', ''))
                except ValueError as e:
                    raise uc.Problem(f'Library folder: {e}')
                return self._send(200, ulib.listing(OUT))
            if self.path == '/api/shutdown':
                if not TOKEN or body.get('token') != TOKEN:
                    return self._send(403, {'error': 'wrong token'})
                if DATA_OBJ:
                    DATA_OBJ.lock.acquire(timeout=120)   # let a running build finish; none starts after this
                self._send(200, {'stopping': True})
                print('Another editor is taking over this port (Restart editor for an open page.bat). Stopping.')
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return None
            return self._send(404, {'error': 'not found'})
        except uc.Problem as e:
            return self._send(400, {'error': plain_errors.explain(str(e))})   # A5 (separate AI): plain words
        except Exception as e:
            traceback.print_exc(); return self._send(500, {'error': plain_errors.explain(f'{type(e).__name__}: {e}{_where(e)}')})


def main(open_browser=True, port=None, restart=False):
    """Runs on the port given, else on the one it used last time (so a page left open reconnects), else any.
    restart (A5, separate AI, builder ux): first stop an editor still running on the remembered port, then take it."""
    global DATA_OBJ, TOKEN
    missing = plain_errors.startup_checks(HERE, GAME, SCHEMA, AK_DB, os.path.join(OUT, 'requirements_profile.json'))
    if missing:   # A5: say what is missing in plain words, not with a traceback
        print('\nThe editor can\'t start yet:\n\n' + '\n\n'.join('- ' + m for m in missing) + '\n')
        raise SystemExit(1)
    pf = os.path.join(OUT, 'editor_port.txt')
    try:   # read the game first: an editor still running keeps serving the page meanwhile
        DATA_OBJ = Data()
    except Exception as e:
        msg = plain_errors.startup_problem(e, HERE, GAME)
        if msg is None:
            raise
        print('\nThe editor can\'t start: ' + msg + '\n')
        raise SystemExit(1)
    if restart:
        port = port or editor_control.remembered_port(OUT)
        if port:
            ok, msg = editor_control.stop(port, editor_control.read_token(OUT))
            print(('' if ok else 'Could not restart on the same port: ') + msg[0].upper() + msg[1:] + '.')
            if not ok:
                raise SystemExit(1)
        else:
            print('No earlier editor port is remembered; starting on a new one.')
            open_browser = True
    tries = [port] if port else []
    try:
        tries.append(int(open(pf).read().strip()))
    except (OSError, ValueError):
        pass
    srv = None
    for p in tries + [0]:
        try:
            srv = ThreadingHTTPServer(('127.0.0.1', p), Handler); break
        except OSError:
            continue
    open(pf, 'w').write(str(srv.server_address[1]))
    TOKEN = editor_control.new_token(OUT)   # A5: only Restart editor for an open page.bat can stop this editor
    url = f'http://127.0.0.1:{srv.server_address[1]}/'
    print(f'Unit editor running at {url}  (close this window to stop it)')
    if open_browser:
        webbrowser.open(url)
    srv.serve_forever()
    srv.server_close()   # stopped by Restart editor for an open page.bat (A5): free the port at once


TOKEN = ''


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a.isdigit()]
    main(open_browser='--no-browser' not in sys.argv and '--restart' not in sys.argv,
         port=int(args[0]) if args else None, restart='--restart' in sys.argv)
