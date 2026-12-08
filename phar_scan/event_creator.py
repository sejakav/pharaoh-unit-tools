"""Missions, dilemmas and incidents, written as database records plus a campaign script that fires them.

Dilemmas and incidents are complete database records (like CA's own: dilemmas / incidents, choice details,
payloads, options); missions are database records for their title and picture, with objectives and rewards set by
the script's mission manager. The script (script/campaign/mod/<mod>_events.lua) decides when each event fires.

Spec (mod spec "events" list):
  {"key": "...", "kind": "mission" | "dilemma" | "incident", "title": "...", "text": "...", "image": "...",
   "who": "player" | ["<faction>", ...],
   "when": {"type": "start"} | {"type": "turn", "turn": 5} | {"type": "capture", "region": "<region>"} |
           {"type": "after", "event": "<event key>", "choice": 1},      # choice: a dilemma's choice, 1-4
   "objective": {"type": "CAPTURE_REGIONS", "regions": [...]} | {"type": "OWN_N_REGIONS_INCLUDING", "total": 10} |
                {"type": "RAZE_OR_SACK_N_DIFFERENT_SETTLEMENTS_INCLUDING", "total": 3} |
                {"type": "DEFEAT_N_ARMIES_OF_FACTION", "faction": "...", "total": 2} | {"type": "DESTROY_FACTION", "faction": "..."} |
                {"type": "MAKE_ALLIANCE", "faction": "..."} | {"type": "HAVE_AT_LEAST_X_OF_A_POOLED_RESOURCE", "resource": "troy_gold", "total": 5000} |
                {"type": "CONSTRUCT_N_BUILDINGS_INCLUDING", "building": "<building level>", "total": 1},
   "turns": 10,                                                           # missions: turns to do it (0: no limit)
   "rewards": [{"type": "resource", "resource": "troy_gold", "amount": 500} | {"type": "item", "item": "<ancillary>"} |
               {"type": "bundle", "bundle": "<effect bundle>", "turns": 5}],
   "choices": [{"label": "...", "text": "...", "rewards": [...]}, ...]}  # dilemmas: 2 to 4 choices
"""
import collections, re
import script_common as sco
import unit_creator as uc

KINDS = ('mission', 'dilemma', 'incident')
RESOURCES = ('troy_gold', 'troy_food', 'troy_bronze', 'troy_wood', 'troy_stones')
FACTOR = {'dilemma': 'troy_resource_factor_faction', 'incident': 'troy_resource_factor_events', 'mission': 'troy_resource_factor_missions'}
OBJECTIVES = ('CAPTURE_REGIONS', 'OWN_N_REGIONS_INCLUDING', 'RAZE_OR_SACK_N_DIFFERENT_SETTLEMENTS_INCLUDING', 'DEFEAT_N_ARMIES_OF_FACTION',
              'DESTROY_FACTION', 'MAKE_ALLIANCE', 'HAVE_AT_LEAST_X_OF_A_POOLED_RESOURCE', 'CONSTRUCT_N_BUILDINGS_INCLUDING')
CHOICES = ('FIRST', 'SECOND', 'THIRD', 'FOURTH')
DEFAULT_IMAGE = {'mission': 'ambitions_art/grand_ambition_scene_conqueror', 'dilemma': 'dilemmas_art/court_dilemma_7',
                 'incident': 'ambitions_art/grand_ambition_scene_overseer'}
NOTHING = ('TEXT_DISPLAY', 'LOOKUP[dummy_do_nothing]')      # what CA gives a choice that does nothing


def _int(v, what, lo=None):
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise uc.Problem(f'{what} must be a whole number')
    if lo is not None and v < lo:
        raise uc.Problem(f'{what} must be at least {lo}')
    return v


def _lua(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


class Data:
    def __init__(self, gdb, regions, factions):
        """regions, factions: key -> display name."""
        self.gdb = gdb
        self.regions, self.factions = dict(regions), dict(factions)
        self.payload_of = {}     # effect bundle -> its payload key (cdir_events_payloads): events name bundles through these
        self.payload_keys = set()
        for r in gdb.table('cdir_events_payloads')['rows']:
            self.payload_keys.add(r['payload_key'])
            if r['effect_bundle_key']:
                self.payload_of.setdefault(r['effect_bundle_key'], r['payload_key'])
        self.items = gdb.keys_of('ancillaries', 'key')
        self.bundles = {r['key'] for r in gdb.table('effect_bundles')['rows'] if r['bundle_target'] == 'faction'}
        self.levels = gdb.keys_of('building_levels', 'level_name')
        self.taken = {t: gdb.keys_of(t, 'key') for t in ('missions', 'dilemmas', 'incidents')}


def _check_rewards(d, rewards, label, kind, allow_negative, mod_items=(), mod_bundles=()):
    out = []
    for r in rewards or []:
        t = r.get('type')
        if t == 'resource':
            if r.get('resource') not in RESOURCES:
                raise uc.Problem(f"{label}: unknown resource '{r.get('resource')}'")
            a = _int(r.get('amount'), f'{label}: an amount')
            if not a:
                continue
            if a < 0 and not allow_negative:
                raise uc.Problem(f'{label}: a reward can only take resources away in a dilemma choice')
            out.append({'type': t, 'resource': r['resource'], 'amount': a})
        elif t == 'item':
            if r.get('item') not in d.items and r.get('item') not in mod_items:   # the game's items, or this mod's own
                raise uc.Problem(f"{label}: unknown item '{r.get('item')}'")
            out.append({'type': t, 'item': r['item']})
        elif t == 'bundle':
            if r.get('bundle') not in d.bundles and r.get('bundle') not in mod_bundles:   # the game's faction bundles, or this mod's
                raise uc.Problem(f"{label}: '{r.get('bundle')}' is not an effect bundle for a faction")
            out.append({'type': t, 'bundle': r['bundle'], 'turns': _int(r.get('turns', 5), f'{label}: turns', 0)})
        else:
            raise uc.Problem(f"{label}: unknown reward '{t}'")
    return out


def _db_payloads(d, rewards, kind, new_payloads):
    """(payload_key, value) rows for a dilemma choice or an incident, in CA's own formats. A bundle the game has never
    given through an event gets a cdir_events_payloads row (new_payloads)."""
    out = []
    if not rewards:      # an event with nothing in it still needs a payload row to show
        return [NOTHING]
    for r in rewards:
        if r['type'] == 'resource':
            out.append(('FACTION_POOLED_RESOURCE_TRANSACTION',
                        f"RESOURCE[{r['resource']}];FACTOR[{FACTOR[kind]}];AMOUNT[{r['amount']}]" + (';REQUIRED' if r['amount'] < 0 else '')))
        elif r['type'] == 'item':
            out.append(('ADD_ANCILLARY', f"ANCILLARY_KEY[{r['item']}];TARGET_FACTION_LEADER"))
        elif r['type'] == 'bundle':
            pk = d.payload_of.get(r['bundle'])
            if not pk:
                pk = r['bundle'] if r['bundle'] not in d.payload_keys else r['bundle'] + '_payload'
                new_payloads.setdefault(r['bundle'], pk)
            out.append((pk, f"DURATION[{r['turns']}]"))
    if kind == 'dilemma' and any(r['type'] == 'bundle' for r in rewards):
        out.append(('TARGET', 'FACTION'))       # CA's dilemmas aim faction bundles at the faction like this
    return out


def build(gdb, defs, d, events, log, warn, mod_items=(), mod_bundles=()):
    """Rows and loc for all the mod's events, plus the checked events (for the script)."""
    rows, loc = collections.defaultdict(list), []
    keys = {}
    for e in events:
        k = (e.get('key') or '').strip()
        if not uc.KEY_RE.match(k):
            raise uc.Problem(f"event key '{k}': 3-80 lowercase letters, digits and underscores")
        if k in keys:
            raise uc.Problem(f"two events use the key '{k}'")
        keys[k] = e
    checked, new_payloads = [], {}
    ids = {t: gdb.keys_of(t, 'id') for t in ('cdir_events_dilemma_payloads', 'cdir_events_incident_payloads',
                                             'cdir_events_dilemma_option_junctions', 'cdir_events_incident_option_junctions')}
    for k, e in keys.items():
        kind = e.get('kind')
        title = (e.get('title') or '').strip()
        label = title or k
        if kind not in KINDS:
            raise uc.Problem(f"{label}: choose mission, dilemma or incident")
        if not title:
            raise uc.Problem(f'{k}: give it a title')
        table = kind + 's'
        if k in d.taken[table]:
            raise uc.Problem(f"{label}: the key '{k}' is already a {kind} in the game")
        who = e.get('who') or 'player'
        if who != 'player':
            bad = [f for f in who if f not in d.factions]
            if bad or not who:
                raise uc.Problem(f"{label}: {', '.join(bad) or 'no faction chosen'}")
        w = e.get('when') or {'type': 'start'}
        wt = w.get('type')
        when = {'type': wt}
        if wt == 'turn':
            when['turn'] = _int(w.get('turn'), f'{label}: the turn', 1)
        elif wt == 'capture':
            if w.get('region') not in d.regions:
                raise uc.Problem(f'{label}: choose the region to be taken')
            when['region'] = w['region']
        elif wt == 'after':
            prev = keys.get(w.get('event'))
            if not prev or w.get('event') == k:
                raise uc.Problem(f'{label}: choose the event it follows')
            when['event'] = w['event']
            if prev.get('kind') == 'dilemma':
                n = len(prev.get('choices') or [])
                c = _int(w.get('choice', 1), f'{label}: the choice', 1)
                if c > max(n, 1):
                    raise uc.Problem(f"{label}: '{prev.get('title') or prev['key']}' has {n} choices")
                when['choice'] = c
        elif wt != 'start':
            raise uc.Problem(f"{label}: unknown 'when' ({wt})")
        img = e.get('image') or DEFAULT_IMAGE[kind]
        text = (e.get('text') or '').strip()
        ev = {'key': k, 'kind': kind, 'who': who, 'when': when, 'title': title}
        if kind == 'mission':
            o = e.get('objective') or {}
            ot = o.get('type')
            if ot not in OBJECTIVES:
                raise uc.Problem(f'{label}: choose what the mission asks for')
            conds = []
            if ot == 'CAPTURE_REGIONS':
                regs = [r for r in o.get('regions') or []]
                if not regs or any(r not in d.regions for r in regs):
                    raise uc.Problem(f'{label}: choose the regions to capture')
                conds = [f'region {r}' for r in regs]
            if ot in ('OWN_N_REGIONS_INCLUDING', 'RAZE_OR_SACK_N_DIFFERENT_SETTLEMENTS_INCLUDING', 'DEFEAT_N_ARMIES_OF_FACTION',
                      'HAVE_AT_LEAST_X_OF_A_POOLED_RESOURCE', 'CONSTRUCT_N_BUILDINGS_INCLUDING'):
                conds.append(f"total {_int(o.get('total'), f'{label}: how many', 1)}")
            if ot in ('DEFEAT_N_ARMIES_OF_FACTION', 'DESTROY_FACTION', 'MAKE_ALLIANCE'):
                if o.get('faction') not in d.factions:
                    raise uc.Problem(f'{label}: choose the faction')
                conds.append(f"faction {o['faction']}")
            if ot == 'HAVE_AT_LEAST_X_OF_A_POOLED_RESOURCE':
                if o.get('resource') not in RESOURCES:
                    raise uc.Problem(f'{label}: choose the resource')
                conds.append(f"pooled_resource {o['resource']}")
            if ot == 'CONSTRUCT_N_BUILDINGS_INCLUDING':
                if o.get('building') not in d.levels:
                    raise uc.Problem(f'{label}: choose the building')
                conds.append(f"building_level {o['building']}")
            ev['objective'] = ot
            ev['conditions'] = conds
            ev['turns'] = _int(e.get('turns') or 0, f'{label}: turns', 0)
            ev['rewards'] = _check_rewards(d, e.get('rewards'), label, kind, False, mod_items, mod_bundles)
            if not any(r['type'] in ('resource', 'bundle') for r in ev['rewards']):
                raise uc.Problem(f'{label}: a mission needs a resource or effect bundle reward (an item can come as well)')
            rows['missions'].append(uc._template(gdb, defs, 'missions', {
                'generate': False, 'key': k, 'localised_title': title, 'localised_description': text, 'mission_type': ot,
                'ui_icon': 'event_province_positive.png', 'ui_image': img, 'prioritised': False, 'event_category': 'Military',
                'set_piece_battle': '', 'location_x': 0, 'location_y': 0, 'quest_mission': False, 'trigger_radius': 0.0,
                'quest_character': '', 'quest_mission_final': False, 'sticky_by_default': False, 'sound_popup_override': '',
                'sound_click_override': '', 'ui_skin': '', 'allow_go_to_location': True}))
            loc += [(f'missions_localised_title_{k}', title, False), (f'missions_localised_description_{k}', text, False)]
        else:
            rows[table].append(uc._template(gdb, defs, table, {
                'generate': False, 'key': k, 'ui_image': img, 'event_category': 'Event', 'sound_click_override': '', 'ui_skin': '',
                **({'localised_title': title, 'localised_description': text, 'prioritized': True,
                    'sound_popup_override': 'UI_CAM_EVENT_Dilemma'} if kind == 'dilemma' else
                   {'prioritised': True, 'sound_popup_override': 'UI_CAM_EVENT_Incident', 'instant_open': False})}))
            loc += [(f'{table}_localised_title_{k}', title, False), (f'{table}_localised_description_{k}', text, False)]
            opt_t = f'cdir_events_{kind}_option_junctions'
            kf = 'dilemma_key' if kind == 'dilemma' else 'incident_key'
            for ok, ov in (('VAR_CHANCE', '100'), ('GEN_TARGET_NONE', '')):
                rows[opt_t].append({'id': uc.fresh_int(f'{opt_t}:{k}:{ok}', ids[opt_t]), kf: k, 'option_key': ok, 'value': ov})
            pay_t = f'cdir_events_{kind}_payloads'
            if kind == 'dilemma':
                ch = e.get('choices') or []
                if not 2 <= len(ch) <= 4:
                    raise uc.Problem(f'{label}: a dilemma has 2 to 4 choices')
                ev['choices'] = []
                for i, c in enumerate(ch):
                    ck = CHOICES[i]
                    lab = (c.get('label') or '').strip()
                    if not lab:
                        raise uc.Problem(f'{label}: give choice {i + 1} a label')
                    rw = _check_rewards(d, c.get('rewards'), f'{label}, choice {i + 1}', kind, True, mod_items, mod_bundles)
                    rows['cdir_events_dilemma_choice_details'].append({'choice_key': ck, 'dilemma_key': k, 'voiceover_dialogue_event': ''})
                    ctext = (c.get('text') or '').strip()
                    loc += [(f'cdir_events_dilemma_choice_details_localised_choice_label_{k}{ck}', lab + ('||' + ctext if ctext else ''), False),
                            (f'cdir_events_dilemma_choice_details_localised_choice_title_{k}{ck}', lab, False),
                            (f'cdir_events_dilemma_choice_details_localised_choice_flavor_text_{k}{ck}', '', False)]
                    for pk, pv in _db_payloads(d, rw, kind, new_payloads):
                        rows[pay_t].append({'choice_key': ck, 'dilemma_key': k, 'id': uc.fresh_int(f'{pay_t}:{k}:{ck}:{pk}', ids[pay_t]),
                                            'payload_key': pk, 'value': pv})
                    ev['choices'].append({'label': lab, 'rewards': rw})
            else:
                rw = _check_rewards(d, e.get('rewards'), label, kind, True, mod_items, mod_bundles)
                for pk, pv in _db_payloads(d, rw, kind, new_payloads):
                    rows[pay_t].append({'id': uc.fresh_int(f'{pay_t}:{k}:{pk}', ids[pay_t]), 'incident_key': k, 'payload_key': pk, 'value': pv})
                ev['rewards'] = rw
        log.append(f"{kind} '{title}': {describe_when(when, keys, d)}, for "
                   + ('the player' if who == 'player' else ', '.join(d.factions.get(f, f) for f in who)))
        checked.append(ev)
    for b, pk in new_payloads.items():
        rows['cdir_events_payloads'].append({'effect_bundle_key': b, 'payload_key': pk})
    return rows, loc, checked


def describe_when(w, keys, d):
    t = w['type']
    if t == 'start':
        return 'at the start of the campaign (turn 1)'
    if t == 'turn':
        return f"on turn {w['turn']}"
    if t == 'capture':
        return f"when {d.regions.get(w['region'], w['region'])} is taken"
    prev = keys.get(w['event']) or {}
    return f"after '{prev.get('title') or w['event']}'" + (f" (choice {w['choice']})" if w.get('choice') else ' is done')


def _mission_payload(r):
    if r['type'] == 'resource':
        return (f"faction_pooled_resource_transaction{{resource {r['resource']};factor {FACTOR['mission']};"
                f"amount {r['amount']};}}")
    if r['type'] == 'bundle':
        return f"effect_bundle{{bundle_key {r['bundle']};turns {r['turns']};}}"
    return None


def _who(who):
    return _lua('player') if who == 'player' else '{' + ', '.join(_lua(f) for f in who) + '}'


def script(mod, events):
    """The campaign script that fires the events (script/campaign/mod/<mod>_events.lua)."""
    if not events:
        return None
    L = sco.header(mod, 'when its missions, dilemmas and incidents fire.',
                   'Each event fires once per faction; a saved value remembers that it has.')
    L += [
         'local function done_key(key, faction) return MOD .. "_ev_" .. key .. "_" .. faction end',
         'local function targets(who)',
         '\tif who == "player" then return cm:get_human_factions() end',
         '\treturn who',
         'end',
         'local function is_target(who, faction)',
         '\tfor _, f in ipairs(targets(who)) do if f == faction then return true end end',
         '\treturn false',
         'end',
         'local function pending_key(key, faction) return MOD .. "_ev_wait_" .. key .. "_" .. faction end',
         '-- the game only shows a dilemma to the faction whose turn it is: an event for another faction waits for its turn',
         'local function its_turn(faction) return cm:model():world():whose_turn_is_it():name() == faction end',
         'local WHO = {}',
         'local fire = {}']
    after = collections.defaultdict(list)
    for e in events:
        L.append(f'WHO[{_lua(e["key"])}] = {_who(e["who"])}')
        if e['when']['type'] == 'after':
            after[e['when']['event']].append(e)
    for e in events:
        k = e['key']
        L.append(f'fire[{_lua(k)}] = function(faction) try(function()')
        L.append(f'\tif not is_target(WHO[{_lua(k)}], faction) or cm:get_saved_value(done_key({_lua(k)}, faction)) then return end')
        L.append(f'\tif not its_turn(faction) then cm:set_saved_value(pending_key({_lua(k)}, faction), true) return end')
        L.append(f'\tcm:set_saved_value(pending_key({_lua(k)}, faction), false)')
        L.append(f'\tcm:set_saved_value(done_key({_lua(k)}, faction), true)')
        L.append(f'\tlog("firing {k} for " .. faction)')
        if e['kind'] == 'incident':
            L.append(f'\tcm:trigger_incident(faction, {_lua(k)}, true)')
            for nxt in after.get(k, []):   # an incident is done once shown: what follows it comes straight after
                L.append(f'\tfire[{_lua(nxt["key"])}](faction)')
        elif e['kind'] == 'dilemma':
            L.append(f'\tcm:trigger_dilemma(faction, {_lua(k)})')
        else:
            L.append(f'\tlocal mm = mission_manager:new(faction, {_lua(k)})')
            L.append(f'\tmm:add_new_objective({_lua(e["objective"])})')
            for c in e['conditions']:
                L.append(f'\tmm:add_condition({_lua(c)})')
            for r in e['rewards']:
                p = _mission_payload(r)
                if p:
                    L.append(f'\tmm:add_payload({_lua(p)})')
            if e.get('turns'):
                L.append(f'\tmm:set_turn_limit({e["turns"]})')
            L.append('\tmm:trigger()')
        L.append(f'end, {_lua("event " + k)}) end')
    L += ['-- events that were waiting for a faction\'s turn',
          f'core:add_listener({_lua(mod + "_ev_waiting")}, "FactionTurnStart", true, function(context) try(function()',
          '\tlocal f = context:faction():name()',
          '\tfor key, fn in pairs(fire) do if cm:get_saved_value(pending_key(key, f)) then fn(f) end end',
          'end, "waiting events") end, true)']
    starts = [e for e in events if e['when']['type'] == 'start']
    if starts:
        L += ['-- at the start of a new campaign',
              'cm:add_first_tick_callback(function() try(function()',
              '\tif cm:model():turn_number() > 1 then return end']
        for e in starts:
            L.append(f'\tfor _, f in ipairs(targets(WHO[{_lua(e["key"])}])) do fire[{_lua(e["key"])}](f) end')
        L.append('end, "campaign start") end)')
    for e in events:
        k, w = e['key'], e['when']
        if w['type'] == 'turn':
            L += [f'core:add_listener({_lua(mod + "_ev_" + k)}, "FactionTurnStart",',
                  f'\tfunction(context) return cm:model():turn_number() >= {w["turn"]} end,',
                  f'\tfunction(context) fire[{_lua(k)}](context:faction():name()) end, true)']
        elif w['type'] == 'capture':
            L += [f'core:add_listener({_lua(mod + "_ev_" + k)}, "RegionFactionChangeEvent",',
                  f'\tfunction(context) return context:region():name() == {_lua(w["region"])} and not context:region():owning_faction():is_null_interface() end,',
                  f'\tfunction(context) fire[{_lua(k)}](context:region():owning_faction():name()) end, true)']
        elif w['type'] == 'after':
            prev = next(x for x in events if x['key'] == w['event'])
            if prev['kind'] == 'mission':
                L += [f'core:add_listener({_lua(mod + "_ev_" + k)}, "MissionSucceeded",',
                      f'\tfunction(context) return context:mission():mission_record_key() == {_lua(prev["key"])} end,',
                      f'\tfunction(context) fire[{_lua(k)}](context:faction():name()) end, true)']
            elif prev['kind'] == 'dilemma':
                L += [f'core:add_listener({_lua(mod + "_ev_" + k)}, "DilemmaChoiceMadeEvent",',
                      f'\tfunction(context) return context:dilemma() == {_lua(prev["key"])} and context:choice() == {w.get("choice", 1) - 1} end,',
                      f'\tfunction(context) fire[{_lua(k)}](context:faction():name()) end, true)']
    items = [(e, r['item']) for e in events if e['kind'] == 'mission' for r in e['rewards'] if r['type'] == 'item']
    if items:
        L += ['-- missions that reward an item: the faction leader gets it when the mission succeeds',
              f'core:add_listener({_lua(mod + "_ev_items")}, "MissionSucceeded", true, function(context) try(function()',
              '\tlocal key = context:mission():mission_record_key()',
              '\tlocal leader = context:faction():faction_leader()',
              '\tif not leader or leader:is_null_interface() then return end']
        for e, it in items:
            L.append(f'\tif key == {_lua(e["key"])} then cm:force_add_ancillary(cm:char_lookup_str(leader), {_lua(it)}, false) end')
        L.append('end, "item rewards") end, true)')
    return '\n'.join(L) + '\n'
