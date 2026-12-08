"""Campaign start (startpos) changes, built through the Assembly Kit and BOB.

The game's campaign start is campaigns/<campaign>/startpos.esf, which BOB builds from the Assembly Kit's
start_pos_* tables (raw_data/db/*.xml). This module reads those tables, applies a spec, checks it, and writes
the changed tables back for BOB, keeping a backup of the originals to restore afterwards.

Spec (inside a mod spec's "campaign"):
  {"regions": {"<region>": {"owner": "<faction key or ''>", "capital": true}},
   "armies": {"<character ID>": {"units": ["<main_units key>", ...], "pos": [x, y]}},
   "new_armies": [{"faction": "<faction key>", "pos": [x, y], "units": [...]}]}
Positions are pixels on the region lookup image (origin top left); the tables store y from the bottom.
"""
import collections, glob, hashlib, json, os, re, shutil, struct, time, uuid, zlib
import unit_creator as uc

CAMPAIGN = 'phar_combi'
TABLES = ('start_pos_factions', 'start_pos_regions', 'start_pos_characters', 'start_pos_land_units', 'start_pos_settlements',
          'start_pos_diplomacy')
WRITES = ('start_pos_regions', 'start_pos_characters', 'start_pos_land_units', 'start_pos_diplomacy', 'start_pos_factions',
          'start_pos_settlements')
STANCES = ('war', 'neutral', 'military_allies', 'defensive_allies', 'vassal')   # vassal: a is the vassal of b
# also backed up and restored: what new regions (map_creator) add
MAP_TABLES = ('regions', 'campaign_map_regions', 'region_to_province_junctions', 'campaign_map_settlements',
              'start_pos_region_slot_templates', 'start_pos_region_religions', 'provinces')
# changed only by region economy edits, and only where the Assembly Kit has the table
OPTIONAL_TABLES = ('slot_template_to_building_superchain_junctions',)
ALL_TABLES = TABLES + MAP_TABLES + OPTIONAL_TABLES
BOB_PACK_REL = ('raw_data', 'EmpireDesignData', 'campaigns', CAMPAIGN + '.pack')
MAX_UNITS = 19          # 20 cards with the general
NEAR = 4                # armies closer than this (lookup pixels) sit on top of each other

_REC = re.compile(rb'<(\w+) record_uuid="([^"]*)" record_timestamp="(\d+)" record_key="([^"]*)">\r?\n(.*?)</\1>\r?\n', re.S)
_FLD = re.compile(rb'<(\w+)(\s[^>]*)?>(.*?)</\1>|<(\w+)(\s[^>]*)?/>', re.S)


def _unesc(b):
    return b.decode('utf-8').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&apos;', "'").replace('&amp;', '&')


def _esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').encode('utf-8')


class XmlTable:
    """An Assembly Kit table file, edited in place: untouched records stay byte for byte, and a changed record
    only has the changed field values replaced (field attributes and layout are kept)."""

    def __init__(self, path):
        self.path = path
        self.data = open(path, 'rb').read()
        self.records = []
        for m in _REC.finditer(self.data):
            self.records.append(self._parse(m.group(0), m.span(), m.group(1).decode()))
        self.tag = self.records[0]['tag'] if self.records else None
        self.added = []

    @staticmethod
    def _parse(text, span, tag):
        fields = collections.OrderedDict()
        for f in _FLD.finditer(text.split(b'>', 1)[1]):
            if f.group(1):
                fields[f.group(1).decode()] = _unesc(f.group(3))
            else:
                fields[f.group(4).decode()] = ''
        return {'span': span, 'tag': tag, 'text': text, 'fields': fields, 'changed': False, 'deleted': False}

    def rows(self):
        return [r['fields'] for r in self.records + self.added if not r['deleted']]

    def find(self, **kv):
        return [r for r in self.records + self.added if not r['deleted'] and all(r['fields'].get(k) == v for k, v in kv.items())]

    def set(self, rec, field, value):
        if field not in rec['fields']:
            raise uc.Problem(f'{self.tag}: no field {field}')
        value = str(value)
        if rec['fields'][field] == value:
            return
        head, body = rec['text'].split(b'>', 1)
        pat = re.compile(rb'(<' + field.encode() + rb'(?:\s[^>]*)?)(?:>.*?</' + field.encode() + rb'>|/>)', re.S)
        body, n = pat.subn(lambda m: m.group(1) + b'>' + _esc(value) + b'</' + field.encode() + b'>', body, count=1)
        if n != 1:
            raise uc.Problem(f'{self.tag}: could not edit {field}')
        rec['text'] = head + b'>' + body
        rec['fields'][field] = value
        rec['changed'] = True

    def add_copy(self, template, record_key, **values):
        """A new record laid out like an existing one, with a fresh uuid and key."""
        text = template['text']
        text = re.sub(rb'record_uuid="[^"]*"', b'record_uuid="{%s}"' % str(uuid.uuid4()).encode(), text, count=1)
        text = re.sub(rb'record_timestamp="\d+"', b'record_timestamp="%d"' % int(time.time() * 1000), text, count=1)
        text = re.sub(rb'record_key="[^"]*"', b'record_key="%s"' % str(record_key).encode(), text, count=1)
        rec = self._parse(text, None, template['tag'])
        rec['fields'] = collections.OrderedDict(rec['fields'])
        for k, v in values.items():
            self.set(rec, k, v)
        rec['changed'] = True
        self.added.append(rec)
        return rec

    def rekey(self, rec, record_key):
        """Give a record a new record_key (where the key is made from fields that changed)."""
        rec['text'] = re.sub(rb'record_key="[^"]*"', b'record_key="%s"' % _esc(record_key), rec['text'], count=1)
        rec['changed'] = True

    def delete(self, rec):
        rec['deleted'] = True

    def dirty(self):
        return bool(self.added) or any(r['changed'] or r['deleted'] for r in self.records)

    def render(self):
        out, pos = [], 0
        for r in self.records:
            a, b = r['span']
            out.append(self.data[pos:a])
            if not r['deleted']:
                out.append(r['text'])
            pos = b
        tail = self.data[pos:]
        i = tail.rfind(b'</dataroot>')
        if i < 0:
            raise uc.Problem(f'{self.path}: not an Assembly Kit table')
        out.append(tail[:i] + b''.join(r['text'] for r in self.added if not r['deleted']) + tail[i:])
        return b''.join(out)


def ak_paths(ak):
    db = os.path.join(ak, 'raw_data', 'db')
    maps = os.path.join(ak, 'raw_data', 'EmpireDesignData', 'campaign_maps', CAMPAIGN)
    look = sorted(glob.glob(os.path.join(maps, '*lookup*.bmp')))
    return {'db': db, 'lookup': look[0] if look else None,
            'startpos': os.path.join(ak, 'working_data', 'campaigns', CAMPAIGN, 'startpos.esf')}


def read_bmp_index(path, colour_to_index, step=2):
    """Region index (0 = none) for every step-th pixel of a 24/32-bit BMP, top row first. Pure Python."""
    b = open(path, 'rb').read()
    if b[:2] != b'BM':
        raise uc.Problem(f'{path} is not a BMP')
    off, = struct.unpack_from('<I', b, 10)
    w, h = struct.unpack_from('<ii', b, 18)
    bpp, = struct.unpack_from('<H', b, 28)
    if bpp not in (24, 32):
        raise uc.Problem(f'{path}: expected a 24- or 32-bit image, found {bpp}-bit')
    px = bpp // 8
    top_down = h < 0
    h = abs(h)
    row = (w * px + 3) & ~3
    ow, oh = w // step, h // step
    out = bytearray(ow * oh * 2)
    for oy in range(oh):
        y = oy * step
        src = off + (y if top_down else h - 1 - y) * row
        line = b[src:src + w * px]
        for ox in range(ow):
            i = ox * step * px
            idx = colour_to_index.get((line[i + 2], line[i + 1], line[i]), 0)
            if idx:
                struct.pack_into('<H', out, (oy * ow + ox) * 2, idx)
    return w, h, ow, oh, bytes(out)


class StartPos:
    def __init__(self, ak, gdb):
        self.ak, self.gdb = ak, gdb
        self.paths = ak_paths(ak)
        self.t = {t: XmlTable(os.path.join(self.paths['db'], t + '.xml')) for t in TABLES}
        F = self.t['start_pos_factions'].rows()
        self.fac_by_id = {f['ID']: dict(f) for f in F if f['campaign'] == CAMPAIGN}
        self.id_of = {f['faction']: f['ID'] for f in self.fac_by_id.values()}
        self.regions = {r['region']: dict(r) for r in self.t['start_pos_regions'].rows() if r['campaign'] == CAMPAIGN}
        self.region_by_id = {r['id']: r for r in self.regions.values()}
        self.chars = {c['ID']: dict(c) for c in self.t['start_pos_characters'].rows() if c['faction'] in self.fac_by_id}
        self.units_of = collections.defaultdict(list)
        for u in self.t['start_pos_land_units'].rows():
            if u['general'] in self.chars:
                self.units_of[u['general']].append(u['unit_type'])
        cmap = {(r['r'], r['g'], r['b']): r['key'] for r in gdb.table('regions')['rows']}
        self.colour_region = {c: k for c, k in cmap.items() if k in self.regions}
        self._lookup = None

    def lookup(self, step=2):
        if self._lookup is None:
            if not self.paths['lookup']:
                raise uc.Problem('the region map (lookup image) is missing from the Assembly Kit')
            keys = sorted(self.regions)
            index = {c: keys.index(k) + 1 for c, k in self.colour_region.items()}
            w, h, ow, oh, data = read_bmp_index(self.paths['lookup'], index, step)
            self._lookup = {'w': w, 'h': h, 'ow': ow, 'oh': oh, 'step': step, 'regions': keys, 'data': data}
        return self._lookup

    def region_at(self, x, y):
        L = self.lookup()
        ox, oy = int(x) // L['step'], int(y) // L['step']
        if not (0 <= ox < L['ow'] and 0 <= oy < L['oh']):
            return None
        i, = struct.unpack_from('<H', L['data'], (oy * L['ow'] + ox) * 2)
        return L['regions'][i - 1] if i else None

    def armies(self):
        """Characters on the map (with a position), grouped per faction."""
        H = self.lookup()['h']
        out = []
        for cid, c in self.chars.items():
            if c['startx'] in ('-1', '') or float(c['startx']) < 0:
                continue
            out.append({'id': cid, 'faction': self.fac_by_id[c['faction']]['faction'], 'subtype': c['subtype'],
                        'x': round(float(c['startx'])), 'y': round(H - float(c['starty'])), 'units': self.units_of[cid],
                        'general_unit': c['override_general_unit'], 'name_id': c['Name'], 'surname_id': c['Surname'], 'age': c['Age']})
        return out

    def relations(self):
        """Starting relations between this campaign's factions: [{a, b, stance, access, nap}] (vassal: a serves b)."""
        out = []
        for r in self.t['start_pos_diplomacy'].rows():
            fa, fb = self.fac_by_id.get(r['faction1']), self.fac_by_id.get(r['faction2'])
            if not fa or not fb:
                continue
            a, b, st = fa['faction'], fb['faction'], r['stance']
            if st == 'subject':
                st = 'vassal'
            elif st == 'sovereign':
                a, b, st = b, a, 'vassal'
            out.append({'a': a, 'b': b, 'stance': st, 'access': r.get('grants_military_access') == '1',
                        'nap': r.get('non_aggression_pact') == '1'})
        return out

    def _apply_diplomacy(self, spec, warn, log, fname):
        D = self.t['start_pos_diplomacy']
        for e in spec.get('diplomacy') or []:
            a, b, st = e.get('a'), e.get('b'), e.get('stance')
            for f in (a, b):
                if f not in self.id_of:
                    raise uc.Problem(f"Diplomacy: '{f}' is not a faction in this campaign")
            if a == b:
                raise uc.Problem(f'Diplomacy: {fname(a)} with itself')
            if st not in STANCES + ('none',):
                raise uc.Problem(f"Diplomacy: unknown stance '{st}'")
            ia, ib = self.id_of[a], self.id_of[b]
            old = D.find(faction1=ia, faction2=ib) + D.find(faction1=ib, faction2=ia)
            if st == 'none':
                for r in old:
                    D.delete(r)
                log.append(f'{fname(a)} and {fname(b)}: no special relation')
                continue
            peace = st != 'war'    # war ends access and pacts
            vals = {'faction1': ia, 'faction2': ib, 'stance': 'subject' if st == 'vassal' else st,
                    'grants_military_access': '1' if e.get('access') and peace else '0',
                    'non_aggression_pact': '1' if e.get('nap') and peace else '0'}
            e = dict(e, access=e.get('access') and peace, nap=e.get('nap') and peace)
            if old:
                rec = old[0]
                for r in old[1:]:
                    D.delete(r)
                for k, v in vals.items():
                    D.set(rec, k, v)
            else:
                tmpl = D.find()[0]
                used = {r['key'] for r in D.rows()}
                k = str(zlib.crc32(f'{ia}:{ib}'.encode()) % 2_000_000_000 + 10)
                while k in used:
                    k = str(int(k) + 1)
                D.add_copy(tmpl, ia + ib, key=k, relations_modifier='0', grants_trade_agreement='0', unique='0', **vals)
            what = {'war': 'at war', 'neutral': 'at peace', 'military_allies': 'military allies', 'defensive_allies': 'defensive allies'}
            extra = [x for x, on in (('military access', e.get('access')), ('non-aggression pact', e.get('nap'))) if on]
            log.append((f'{fname(a)} is the vassal of {fname(b)}' if st == 'vassal' else f'{fname(a)} and {fname(b)}: {what[st]}')
                       + (f" ({', '.join(extra)})" if extra else ''))
        lords = collections.defaultdict(set)
        for r in self.relations():
            if r['stance'] == 'vassal':
                lords[r['a']].add(r['b'])
        for f, ls in lords.items():
            if len(ls) > 1:
                raise uc.Problem(f"Diplomacy: {fname(f)} is the vassal of {len(ls)} factions ({', '.join(fname(x) for x in sorted(ls))}); one at most")
            if self.fac_by_id[self.id_of[f]].get('playable') == '1':
                warn.append(f'Diplomacy: {fname(f)} is playable and starts as a vassal')
        groups = self.gdb.keys_of('cai_personality_groups', 'key')
        for f, g in (spec.get('ai') or {}).items():
            if f not in self.id_of:
                raise uc.Problem(f"AI: '{f}' is not a faction in this campaign")
            g = g if g in groups else g + '_normal'     # a family with easy/normal/hard versions
            if g not in groups:
                raise uc.Problem(f"AI: '{g}' is not an AI personality")
            rec = self.t['start_pos_factions'].find(ID=self.id_of[f], campaign=CAMPAIGN)[0]
            self.t['start_pos_factions'].set(rec, 'cai_personality_group', g)
            log.append(f'{fname(f)}: AI personality {g}')

    # ---------------------------------------------------------------- apply + checks
    def apply(self, spec, warn, mod_units=()):
        g = self.gdb
        mu = {r['unit']: r for r in g.table('main_units')['rows']}
        F = {r['key']: r for r in g.table('factions')['rows']}
        H = self.lookup()['h']
        R, C, U = self.t['start_pos_regions'], self.t['start_pos_characters'], self.t['start_pos_land_units']
        log = []
        fname = lambda k: _NAMES.get('fac:' + k, k)
        rname = lambda k: _NAMES.get('reg:' + k, k)
        # regions
        before = collections.defaultdict(set)
        for r in self.regions.values():
            before[r['owning_faction']].add(r['region'])
        for reg, ch in (spec.get('regions') or {}).items():
            if reg not in self.regions:
                raise uc.Problem(f"'{reg}' is not a region of this campaign")
            rec = R.find(region=reg, campaign=CAMPAIGN)[0]
            if 'owner' in ch:
                o = ch['owner'] or ''
                if o and o not in self.id_of:
                    raise uc.Problem(f"{rname(reg)}: '{o}' is not a faction in this campaign")
                R.set(rec, 'owning_faction', self.id_of[o] if o else '')
            if 'capital' in ch:
                R.set(rec, 'faction_capital', '1' if ch['capital'] else '0')
            log.append(f"{rname(reg)}: " + ', '.join(
                ([f"owned by {fname(ch['owner']) if ch.get('owner') else 'nobody'}"] if 'owner' in ch else []) +
                (['capital' if ch.get('capital') else 'not a capital'] if 'capital' in ch else [])))
        owned = collections.defaultdict(list)
        for r in R.rows():
            if r['campaign'] == CAMPAIGN:
                owned[r['owning_faction']].append(r)
        for fid, regs in owned.items():
            if not fid:
                if any(r['faction_capital'] == '1' for r in regs):
                    raise uc.Problem('a region with no owner is marked as a capital: ' +
                                     ', '.join(rname(r['region']) for r in regs if r['faction_capital'] == '1'))
                continue
            caps = [r for r in regs if r['faction_capital'] == '1']
            fk = self.fac_by_id[fid]['faction']
            had_cap = any(self.regions[x]['faction_capital'] == '1' for x in before.get(fid, ()))
            if len(caps) > 1:
                raise uc.Problem(f"{fname(fk)} has {len(caps)} capitals ({', '.join(rname(r['region']) for r in caps)}); pick one")
            if not caps and had_cap:
                raise uc.Problem(f"{fname(fk)} has no capital any more; mark one of its regions as its capital")
        for fid, regs in before.items():
            if fid and regs and not owned.get(fid):
                fk = self.fac_by_id[fid]['faction']
                (warn if self.fac_by_id[fid]['playable'] != '1' else warn).append(
                    f"{fname(fk)} starts with no settlement" + (" and is playable; check its campaign still starts" if self.fac_by_id[fid]['playable'] == '1' else ''))
        self._apply_diplomacy(spec, warn, log, fname)
        # units
        def check_units(units, who, fk, base=()):
            if len(units) > MAX_UNITS:
                raise uc.Problem(f"{who}: {len(units)} units; an army holds {MAX_UNITS} besides its general")
            for u in units:
                if u in mod_units:
                    raise uc.Problem(f"{who}: {u} is a unit made in this mod; BOB builds the campaign start from the base game only, so it can't be placed there yet")
                if u not in mu:
                    raise uc.Problem(f"{who}: unknown unit {u}")
                if mu[u]['caste'] in ('lord', 'hero'):
                    raise uc.Problem(f"{who}: {u} is a general or hero unit, not a unit for an army")
            grp = F.get(fk, {}).get('military_group')
            allowed = {r['unit'] for r in g.table('units_to_groupings_military_permissions')['rows'] if r['military_group'] == grp}
            odd = [u for u in units if allowed and u not in allowed and u not in base]
            if odd:
                warn.append(f"{who}: {len(odd)} unit(s) {fname(fk)} can't normally recruit ({', '.join(_NAMES.get('unit:' + u, u) for u in odd[:4])}{'…' if len(odd) > 4 else ''})")
        def check_pos(pos, who):
            try:
                x, y = int(pos[0]), int(pos[1])
            except (TypeError, ValueError, IndexError):
                raise uc.Problem(f"{who}: a position is two whole numbers")
            reg = self.region_at(x, y)
            if not reg:
                raise uc.Problem(f"{who}: {x}, {y} is in the sea or off the map")
            return x, y, reg
        used_ids = {int(r['ID']) for r in C.rows() if r['ID'].isdigit()} | {int(r['id']) for r in U.rows() if r['id'].isdigit()}
        def new_id(seed):
            v = uc.fresh_int(seed, used_ids, lo=1_000_000_000, hi=2_100_000_000); used_ids.add(v); return v
        any_unit = U.records[0]
        def set_units(cid, units):
            rows = U.find(general=cid)
            for i, u in enumerate(units):
                if i < len(rows):
                    U.set(rows[i], 'unit_type', u)
                else:
                    nid = new_id(f'{cid}:{i}:{u}')
                    U.add_copy(rows[0] if rows else any_unit, nid, id=nid, unit_type=u, general=cid, soldiers=100,
                               source_recruitment_manager=(rows[0]['fields'] if rows else {}).get('source_recruitment_manager', 'none'))
            for r in rows[len(units):]:
                U.delete(r)
        placed = []
        for cid, ch in (spec.get('armies') or {}).items():
            if cid not in self.chars:
                raise uc.Problem(f"army {cid} is not in this campaign")
            c = self.chars[cid]
            fk = self.fac_by_id[c['faction']]['faction']
            who = f"{fname(fk)}'s army ({_NAMES.get('char:' + cid) or _NAMES.get('sub:' + c['subtype'], c['subtype'])})"
            if 'units' in ch:
                check_units(ch['units'], who, fk, base=self.units_of[cid])
                set_units(cid, ch['units'])
            if 'pos' in ch:
                x, y, reg = check_pos(ch['pos'], who)
                old = (c['startx'], c['starty'])
                for rec in C.find(faction=c['faction']):
                    if (rec['fields']['startx'], rec['fields']['starty']) == old:   # the general and anyone stacked with him
                        C.set(rec, 'startx', x); C.set(rec, 'starty', H - y)
                placed.append((x, y, who))
            log.append(f"{who}: " + ', '.join((['units changed'] if 'units' in ch else []) + ([f'moved to {rname(reg)}'] if 'pos' in ch else [])))
        for i, na in enumerate(spec.get('new_armies') or []):
            fk = na.get('faction')
            if fk not in self.id_of:
                raise uc.Problem(f"new army {i + 1}: '{fk}' is not a faction in this campaign")
            who = f"{fname(fk)}'s new army {i + 1}"
            fid = self.id_of[fk]
            gens = [c for c in self.chars.values() if c['faction'] == fid and 'general' in c['subtype'] and 'hero' not in c['subtype']]
            if not gens:
                raise uc.Problem(f"{who}: {fname(fk)} has no ordinary general in the campaign start to copy")
            gens.sort(key=lambda c: (c['unique'] != '0', c['startx'] in ('-1', ''), not self.units_of[c['ID']], c['ID']))
            tmpl = gens[0]   # prefer an ordinary general already leading an army
            x, y, reg = check_pos(na.get('pos'), who)
            units = na.get('units') or []
            check_units(units, who, fk)
            nid = new_id(f'{fk}:new:{i}')
            names = [r for r in self.gdb.table('names')['rows']]
            grp = next((r['names_group'] for r in names if r['id'] == tmpl['Name']), None)
            pool = sorted(r['id'] for r in names if r['names_group'] == grp and r['type'] == 0) if grp is not None else []
            name = pool[zlib.crc32(str(nid).encode()) % len(pool)] if pool else tmpl['Name']
            trec = C.find(ID=tmpl['ID'])[0]
            age = tmpl['Age'] if tmpl['Age'].isdigit() and int(tmpl['Age']) >= 18 else '36'
            C.add_copy(trec, nid, ID=nid, Name=name, startx=x, starty=H - y, is_in_generals_pool='0', immortal='0',
                       unique='0', Age=age)
            set_units(str(nid), units)
            placed.append((x, y, who))
            log.append(f"{who}: in {rname(reg)} with {len(units)} unit(s)")
        others = [(a['x'], a['y']) for a in self.armies()]
        for x, y, who in placed:
            if sum(1 for ox, oy in others if abs(ox - x) < NEAR and abs(oy - y) < NEAR) > 1 or \
               sum(1 for ox, oy, _ in placed if abs(ox - x) < NEAR and abs(oy - y) < NEAR) > 1:
                warn.append(f"{who}: sits on top of another army")
        return log

    def outputs(self):
        return {t: self.t[t].render() for t in WRITES if self.t[t].dirty()}


_NAMES = {}


def spec_hash(campaign_spec):
    return hashlib.sha1(json.dumps(campaign_spec or {}, sort_keys=True).encode()).hexdigest()[:16]


class Workflow:
    """Prepare tables for BOB, pick up BOB's result, put the Assembly Kit back."""

    def __init__(self, ak, out_dir):
        self.ak, self.out = ak, out_dir
        self.paths = ak_paths(ak)
        self.backup = os.path.join(out_dir, 'ak_backup')
        self.state_path = os.path.join(out_dir, 'campaign_state.json')
        os.makedirs(self.backup, exist_ok=True)

    def state(self):
        try:
            return json.load(open(self.state_path))
        except (OSError, ValueError):
            return {}

    def _save(self, s):
        json.dump(s, open(self.state_path, 'w'), indent=1)

    def built(self, mod):
        p = os.path.join(self.out, 'startpos', mod + '.esf')
        try:
            meta = json.load(open(p + '.json'))
        except (OSError, ValueError):
            return None
        return {'path': p, **meta} if os.path.exists(p) else None

    def _ak_file(self, t):
        return os.path.join(self.paths['db'], t + '.xml')

    def ak_modified(self):
        """Tables in the Assembly Kit that differ from the backup (ours, from a prepare that wasn't collected)."""
        out = []
        for t in ALL_TABLES:
            b = os.path.join(self.backup, t + '.xml')
            if os.path.exists(b) and os.path.exists(self._ak_file(t)) and open(b, 'rb').read() != open(self._ak_file(t), 'rb').read():
                out.append(t)
        return out

    def bob_pack(self):
        return os.path.join(self.ak, *BOB_PACK_REL)

    def prepare(self, mod, campaign_spec, outputs, game_build=False):
        s = self.state()
        if s.get('pending') and s['pending'].get('mod') != mod:
            raise uc.Problem(f"the Assembly Kit is still set up for '{s['pending']['mod']}'; finish or cancel that first")
        written = s.get('pending', {}).get('written', {})
        for t in ALL_TABLES:
            ak, b = self._ak_file(t), os.path.join(self.backup, t + '.xml')
            if not os.path.exists(ak):
                continue
            cur = open(ak, 'rb').read()
            if not os.path.exists(b):
                shutil.copy2(ak, b)
            elif cur != open(b, 'rb').read() and hashlib.sha1(cur).hexdigest() != written.get(t):
                raise uc.Problem(f"{t} in the Assembly Kit was changed outside this editor (DAVE?). "
                                 f"The editor won't overwrite it. Put the original back from {b} or move the backup away.")
        # start every prepare from the originals
        for t in ALL_TABLES:
            if os.path.exists(os.path.join(self.backup, t + '.xml')):
                shutil.copy2(os.path.join(self.backup, t + '.xml'), self._ak_file(t))
        written = {}
        for t, data in outputs.items():
            open(self._ak_file(t), 'wb').write(data)
            written[t] = hashlib.sha1(data).hexdigest()
        sp, bp = self.paths['startpos'], self.bob_pack()
        self._save({'pending': {'mod': mod, 'hash': spec_hash(campaign_spec), 'at': time.time(), 'written': written,
                                'startpos_mtime': os.path.getmtime(sp) if os.path.exists(sp) else 0,
                                'game_build': game_build, 'bob_pack_mtime': os.path.getmtime(bp) if os.path.exists(bp) else 0}})
        return list(outputs)

    def collect(self):
        """If BOB has built a new startpos since prepare, keep it and restore the Assembly Kit."""
        s = self.state().get('pending')
        if not s:
            return {'status': 'idle'}
        if s.get('game_build'):
            # new regions: BOB's own game run can't build the start; once BOB has converted the tables
            # (its pack is newer than the preparation), the editor runs the game itself
            bp = self.bob_pack()
            if os.path.exists(bp) and os.path.getmtime(bp) > max(s['at'], s.get('bob_pack_mtime', 0)) \
                    and time.time() - os.path.getmtime(bp) > 2:
                return {'status': 'bob_done', 'mod': s['mod']}
            return {'status': 'waiting', 'mod': s['mod'], 'game_build': True}
        sp = self.paths['startpos']
        if not os.path.exists(sp) or os.path.getmtime(sp) <= s['startpos_mtime'] or os.path.getmtime(sp) < s['at']:
            return {'status': 'waiting', 'mod': s['mod']}
        time.sleep(0.5)
        if time.time() - os.path.getmtime(sp) < 2:      # BOB may still be writing
            return {'status': 'waiting', 'mod': s['mod']}
        d = os.path.join(self.out, 'startpos')
        os.makedirs(d, exist_ok=True)
        dst = os.path.join(d, s['mod'] + '.esf')
        shutil.copy2(sp, dst)
        json.dump({'hash': s['hash'], 'built_at': os.path.getmtime(sp)}, open(dst + '.json', 'w'))
        self.restore()
        return {'status': 'collected', 'mod': s['mod']}

    def finish(self, data):
        """Keep a campaign start the game built for the pending mod, and put the Assembly Kit back."""
        s = self.state().get('pending')
        if not s:
            raise uc.Problem('nothing is prepared')
        d = os.path.join(self.out, 'startpos')
        os.makedirs(d, exist_ok=True)
        dst = os.path.join(d, s['mod'] + '.esf')
        open(dst, 'wb').write(data)
        json.dump({'hash': s['hash'], 'built_at': time.time()}, open(dst + '.json', 'w'))
        self.restore()

    def restore(self):
        for t in ALL_TABLES:
            b = os.path.join(self.backup, t + '.xml')
            if os.path.exists(b):
                shutil.copy2(b, self._ak_file(t))
        s = self.state()
        s.pop('pending', None)
        self._save(s)
