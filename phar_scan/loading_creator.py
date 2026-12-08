"""Loading screen tips and the per-faction texts shown around the start of a campaign.

Spec entries (inside a mod spec):

"tips": [
  {"kind": "new", "key": "<new key>", "title": "...", "text": "...",
   "category": "campaign" | "generic" | "battle",
   "cultures": ["phar_main_clt_kemet", ...],   # empty or missing: every culture
   "units": ["<main_units key>", ...],         # battle tips: shown when these units fight
   "weighting": 1, "max_displays": -1},        # -1: no limit
  {"kind": "change", "tip": "<game tip key>", "title": "...", "text": "...", "off": false}
]
"faction_texts": [
  {"faction": "phar_main_bay", "quote": "...", "start_text": "...", "short_description": "..."}   # only the fields given are changed
]
New rows go in the mod's own tables; changes replace the base game's rows and text (see unit_creator.write_pack).
"""
import collections, re
import unit_creator as uc

CATEGORIES = ('campaign', 'generic', 'battle')
DEFAULT_IMAGE = 'UI\\loading_ui\\load_images\\default\\phar_placeholder_load_screen.png'
# faction text field -> (loc key prefix, keyed by leader or by faction)
FACTION_FIELDS = {
    'quote': ('custom_loading_screen_components_localised_text_{}custom_quote', 'faction'),
    'start_text': ('frontend_faction_leaders_start_campaign_text_', 'leader'),
    'short_description': ('frontend_faction_leaders_short_description_', 'leader'),
}
# In the tables but never shown by Pharaoh (tested in game): accepted in old specs, ignored with a warning.
UNUSED_FIELDS = {'loading_text': 'loading screen text', 'description': 'full description'}
TIP_LOC = ('loading_screen_quotes_title_', 'loading_screen_quotes_description_', 'loading_screen_quotes_bulletpoints_')


class LoadingData:
    def __init__(self, gdb):
        self.gdb = gdb
        self.tips = {r['key']: r for r in gdb.table('loading_screen_quotes')['rows']}
        self.tip_cultures = collections.defaultdict(list)
        for r in gdb.table('loading_screen_quotes_to_cultures')['rows']:
            self.tip_cultures[r['loading_quote']].append(r['culture'])
        self.tip_units = collections.defaultdict(list)
        for r in gdb.table('loading_screen_quotes_to_units')['rows']:
            self.tip_units[r['quote']].append(r['unit'])
        self.cultures = gdb.keys_of('cultures', 'key') - {'*'}
        self.units = gdb.keys_of('main_units', 'unit')
        self.custom_screens = gdb.keys_of('custom_loading_screens', 'key')
        # faction -> frontend leaders (skins included), via political parties
        party_factions = collections.defaultdict(list)
        for r in gdb.table('faction_political_parties_junctions')['rows']:
            party_factions[r['political_party_key']].append(r['faction_key'])
        playable = gdb.keys_of('frontend_factions', 'faction')
        self.leaders = collections.defaultdict(list)
        for r in gdb.table('political_parties_frontend_leaders_junctions')['rows']:
            for f in party_factions.get(r['political_party'], []):
                if f in playable:
                    self.leaders[f].append(r['frontend_leader'])
        for v in self.leaders.values():
            v.sort()
        weights = [r['weighting'] for r in self.tips.values()]
        self.weight_range = (min(weights), max(weights))


def faction_loc_keys(ld, faction, field):
    pre, by = FACTION_FIELDS[field]
    if by == 'faction':
        return [pre.format(faction)]
    return [pre + l for l in ld.leaders[faction]]


def _markup(text, what, warn, known_text):
    for a, b, name in (('[[', ']]', 'square'), ('{{', '}}', 'curly')):
        if text.count(a) != text.count(b):
            warn.append(f"{what}: unbalanced {name} brackets; the game may show the text wrongly")
    for ref in re.findall(r'\{\{tr:([^}]+)\}\}', text):
        if known_text is not None and ref not in known_text and 'ui_text_replacements_localised_text_' + ref not in known_text:
            warn.append(f"{what}: {{{{tr:{ref}}}}} points at no text in the game")


def _text(s, field, what, warn, known, required=True, longest=None):
    v = s.get(field)
    if v is None:
        if required:
            raise uc.Problem(f"{what}: needs a {field}")
        return None
    if not isinstance(v, str) or (required and not v.strip()):
        raise uc.Problem(f"{what}: the {field} can't be empty")
    _markup(v, what, warn, known)
    if longest and len(v) > longest:
        warn.append(f"{what}: the {field} is {len(v)} characters; the longest in the base game is {longest}, so it may not fit")
    return v


def build(gdb, tips, faction_texts, warn, logs, known_text=None, longest=None):
    """Returns (new_rows, override_rows, loc, override_loc). known_text: loc keys in the game, for {{tr:}} checks."""
    ld = LoadingData(gdb)
    longest = longest or {}
    new, over = collections.defaultdict(list), collections.defaultdict(list)
    loc, over_loc = [], []
    keys = set()
    for s in tips:
        if s.get('kind', 'new') == 'new':
            k = s.get('key')
            what = f"tip '{s.get('title') or k}'"
            if not uc.KEY_RE.match(k or ''):
                raise uc.Problem(f"{what}: key '{k}' must be 3-80 lowercase letters, digits and underscores")
            if k in ld.tips or k in keys:
                raise uc.Problem(f"{what}: key '{k}' is already used")
            keys.add(k)
            title = _text(s, 'title', what, warn, known_text, longest=longest.get('title'))
            text = _text(s, 'text', what, warn, known_text, longest=longest.get('text'))
            cat = s.get('category')
            if cat not in CATEGORIES:
                raise uc.Problem(f"{what}: choose when it shows ({', '.join(CATEGORIES)})")
            cultures = sorted(set(s.get('cultures') or []))
            bad = [c for c in cultures if c not in ld.cultures]
            if bad:
                raise uc.Problem(f"{what}: unknown culture(s) {', '.join(bad)}")
            units = sorted(set(s.get('units') or []))
            bad = [u for u in units if u not in ld.units]
            if bad:
                raise uc.Problem(f"{what}: unknown unit(s) {', '.join(bad)}")
            if units and cat != 'battle':
                raise uc.Problem(f"{what}: only battle tips are tied to units")
            if cat == 'battle' and not units and not cultures:
                warn.append(f"{what}: base-game battle tips are tied to units or a culture; this one has neither")
            try:
                weight, maxd = int(s.get('weighting', 1)), int(s.get('max_displays', -1))
            except (TypeError, ValueError):
                raise uc.Problem(f"{what}: how often and how many times must be whole numbers")
            if weight < 1:
                raise uc.Problem(f"{what}: how often must be at least 1")
            if maxd == 0 or maxd < -1:
                raise uc.Problem(f"{what}: times shown must be -1 (no limit) or at least 1")
            if weight > ld.weight_range[1]:
                warn.append(f"{what}: weighting {weight} is above any base-game tip ({ld.weight_range[1]}); it will crowd out the others")
            new['loading_screen_quotes'].append({'image': DEFAULT_IMAGE, 'key': k, 'max_displays': maxd, 'weighting': weight,
                                                 'first_shown_weighting': 0, 'category': cat})
            new['loading_screen_quotes_to_cultures'] += [{'culture': c, 'loading_quote': k} for c in cultures]
            new['loading_screen_quotes_to_units'] += [{'quote': k, 'unit': u} for u in units]
            loc += [(TIP_LOC[0] + k, title, False), (TIP_LOC[1] + k, text, False), (TIP_LOC[2] + k, '', False)]
            who = (f"{len(cultures)} culture(s)" if cultures else 'every culture') + (f", {len(units)} unit(s)" if units else '')
            logs.append({'key': title, 'copied': [('loading_screen_quotes', 1), ('loading_screen_quotes_to_cultures', len(cultures)),
                         ('loading_screen_quotes_to_units', len(units))], 'skipped': [],
                         'factions': [f"{cat} tip for {who}"], 'own_copies': [], 'notes': []})
        else:
            k = s.get('tip')
            if k not in ld.tips:
                raise uc.Problem(f"'{k}' is not a loading screen tip in the game")
            if k in keys:
                raise uc.Problem(f"tip '{k}' is changed twice")
            keys.add(k)
            what, done = f"tip '{s.get('title') or k}'", []
            title = _text(s, 'title', what, warn, known_text, required=False, longest=longest.get('title'))
            text = _text(s, 'text', what, warn, known_text, required=False, longest=longest.get('text'))
            if title is not None:
                if not title.strip():
                    raise uc.Problem(f"{what}: the title can't be empty")
                over_loc.append((TIP_LOC[0] + k, title, False)); done.append('title')
            if text is not None:
                if not text.strip():
                    raise uc.Problem(f"{what}: the text can't be empty")
                over_loc.append((TIP_LOC[1] + k, text, False)); done.append('text')
            if s.get('off'):
                over['loading_screen_quotes'].append(dict(ld.tips[k], weighting=0, max_displays=0)); done.append('switched off')
            if not done:
                warn.append(f"{what}: nothing is changed")
            logs.append({'key': s.get('title') or k, 'copied': [], 'skipped': [], 'factions': ['changed: ' + (', '.join(done) or 'nothing')],
                         'own_copies': [], 'notes': []})
    seen = set()
    for s in faction_texts:
        f = s.get('faction')
        if f not in ld.leaders:
            raise uc.Problem(f"'{f}' is not a playable faction")
        if f in seen:
            raise uc.Problem(f"faction '{f}' has its texts changed twice")
        seen.add(f)
        done = []
        for field, name in UNUSED_FIELDS.items():
            if s.get(field) is not None:
                warn.append(f"{f}: the {name} is never shown in Pharaoh, so it was left out")
        for field in FACTION_FIELDS:
            v = s.get(field)
            if v is None:
                continue
            what = f"{f} {field.replace('_', ' ')}"
            if field == 'quote' and f not in ld.custom_screens:
                raise uc.Problem(f"{f}: has no faction loading screen, so there is no quote to change")
            if not isinstance(v, str):
                raise uc.Problem(f"{what}: must be text")
            _markup(v, what, warn, known_text)
            for key in faction_loc_keys(ld, f, field):
                over_loc.append((key, v, False))
            done.append(field.replace('_', ' '))
        if not done:
            warn.append(f"{f}: no text is changed")
        logs.append({'key': f, 'copied': [], 'skipped': [], 'factions': ['changed: ' + (', '.join(done) or 'nothing')],
                     'own_copies': [], 'notes': []})
    return new, over, loc, over_loc
