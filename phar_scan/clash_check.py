"""Clashes between the parts of one mod, found before its pack is written.

Each part of a mod (units, changed units, buildings, general types, deities, legacies, the court, the campaign start…)
adds its own rows. Two parts can meet on the same game record: both change it, one takes it out while the other
changes it or puts it back, or both add the same thing. Left alone, the game would settle these by load order,
silently. resolve() combines what can be combined (changes to different fields of one row, identical rows), and
reports the rest as problems that name both parts.

Sources records which part each row, removal and text came from; editor.py tags them as it collects them.
"""
import collections
import unit_creator as uc

# tables whose key is a made-up number: two rows are the same thing when these fields match
SAME_THING = {'building_units_allowed': ('building', 'unit', 'faction')}
UNKNOWN = 'another part of the mod'


class Sources:
    """Which part of the mod each row, removal and text came from."""

    def __init__(self):
        self.of_row, self.of_text = {}, {}
        self.of_removal = collections.defaultdict(dict)   # table -> {key tuple: part}

    def rows(self, by_table, part):
        for rs in (by_table or {}).values():
            for r in rs:
                self.of_row.setdefault(id(r), part)
        return by_table or {}

    def removals(self, by_table, part):
        for t, ks in (by_table or {}).items():
            for k in ks:
                self.of_removal[t].setdefault(tuple(k), part)
        return by_table or {}

    def texts(self, entries, part):
        for e in entries or []:
            self.of_text.setdefault(id(e), part)
        return entries or []

    def row(self, r):
        return self.of_row.get(id(r), UNKNOWN)

    def text(self, e):
        return self.of_text.get(id(e), UNKNOWN)


def _key(k):   # a row's key for a message: its non-empty parts
    return ', '.join(str(v) for v in k if v not in ('', None))


def _show(v):
    return f"'{v}'" if isinstance(v, str) else str(v)


def _both(a, b):
    return f"{a} changes" if a == b else f"{a} and {b} both change"


def resolve(gdb, defs, new, over, removals, loc, over_loc, src, problems, notes, warnings):
    """Combines and checks the mod's rows in place. new/over: {table: [rows]}; removals: {table: set of key tuples};
    loc/over_loc: lists of (key, text, tooltip). Appends to problems (these stop the build), notes and warnings."""
    def keyf(t):
        pk = uc.table_keys(defs, t)[0] if defs.get(t + '_tables') else []
        return pk, (lambda r: tuple(r.get(f) for f in pk))

    def game_rows(t):
        return gdb.table(t)['rows'] if gdb.by_table.get(t) else []

    # 1. two changes to one game row: combine them if they set different fields, else report
    for t in list(over):
        pk, key = keyf(t)
        if not pk:
            continue
        groups = collections.OrderedDict()
        for r in over[t]:
            groups.setdefault(key(r), []).append(r)
        if all(len(g) == 1 for g in groups.values()):
            continue
        game = {key(r): r for r in game_rows(t)}
        out = []
        for k, g in groups.items():
            if len(g) == 1 or all(x == g[0] for x in g[1:]):
                out.append(g[0]); continue
            base = game.get(k) or g[0]
            merged, clash = dict(base), None
            for f in base:
                changes = collections.OrderedDict()   # shown value -> (value, part)
                for x in g:
                    if f in x and x[f] != base[f]:
                        changes.setdefault(repr(x[f]), (x[f], src.row(x)))
                if len(changes) > 1 and clash is None:
                    clash = (f, list(changes.values()))
                elif len(changes) == 1:
                    merged[f] = next(iter(changes.values()))[0]
            parts = list(dict.fromkeys(src.row(x) for x in g))
            what = f"the same {t} row ({_key(k)})"
            if clash:
                f, ((va, pa), (vb, pb)) = clash[0], clash[1][:2]
                problems.append(f"{_both(pa, pb)} {what}: {f} {_show(va)} against {_show(vb)}. Make the change in one place.")
                out.append(g[0])
            else:
                src.of_row[id(merged)] = ' and '.join(parts)
                out.append(merged)
                notes.append(f"{' and '.join(parts)} change {what} in different ways; both changes are kept.")
        over[t] = out

    # 2. one part takes a row out while another changes it (the change would quietly put it back)
    for t, gone in removals.items():
        pk, key = keyf(t)
        for r in over.get(t, []):
            k = key(r)
            if k in gone:
                a, b = src.of_removal[t].get(k, UNKNOWN), src.row(r)
                if a != b:
                    problems.append(f"{a} takes a {t} row out ({_key(k)}), but {b} changes that row. Do one or the other.")

    # 3. rows added twice: identical ones are kept once, different ones with one key are reported
    for t in list(new):
        pk, key = keyf(t)
        same = SAME_THING.get(t)
        game = {key(r) for r in game_rows(t)} if pk else set()
        seen, things, keep = {}, {}, []
        for r in new[t]:
            if pk:
                k = key(r)
                if k in seen:
                    if seen[k] != r:
                        a, b = src.row(seen[k]), src.row(r)
                        problems.append(f"{a} and {b} both add a {t} row with the key {_key(k)}." if a != b else
                                        f"{a} adds two different {t} rows with the key {_key(k)}.")
                    continue
                seen[k] = r
                if k in game:
                    warnings.append(f"{src.row(r)} adds a {t} row whose key the game already uses ({_key(k)}); "
                                    "the game's own row is the one used.")
            if same:
                n = tuple(r.get(f) for f in same)
                if n in things:
                    a = things[n]
                    if {f: v for f, v in a.items() if f not in pk} == {f: v for f, v in r.items() if f not in pk}:
                        if src.row(a) != src.row(r):
                            notes.append(f"{src.row(a)} and {src.row(r)} both add the same {t} row ({_key(n)}); it is added once.")
                        continue
                    warnings.append(f"{src.row(a)} and {src.row(r)} both add {t} for ({_key(n)}) with different settings; "
                                    "the game gets both rows.")
                things.setdefault(n, r)
            keep.append(r)
        new[t] = keep

    # 4. one part takes a thing out of a numbered-key table while another adds the same thing back
    for t, fields in SAME_THING.items():
        gone = removals.get(t)
        if not gone or not new.get(t):
            continue
        pk, key = keyf(t)
        gone_things = {tuple(r.get(f) for f in fields): src.of_removal[t].get(key(r), UNKNOWN) for r in game_rows(t) if key(r) in gone}
        for r in new[t]:
            n = tuple(r.get(f) for f in fields)
            if n in gone_things and gone_things[n] != src.row(r):
                problems.append(f"{gone_things[n]} takes {t} ({_key(n)}) out, but {src.row(r)} adds it again. Do one or the other.")

    # 5. text: one key with two different texts
    for name, entries in (('text', loc), ('changed text', over_loc)):
        seen, keep = {}, []
        for e in entries:
            if e[0] in seen:
                if seen[e[0]][1] != e[1]:
                    a, b = src.text(seen[e[0]]), src.text(e)
                    problems.append(f"{a} and {b} both set the text {e[0]} differently ('{seen[e[0]][1][:40]}' against '{e[1][:40]}')."
                                    if a != b else f"{a} sets the text {e[0]} twice, differently.")
                continue
            seen[e[0]] = e; keep.append(e)
        entries[:] = keep
    both = {e[0]: e for e in over_loc}
    for e in loc:
        o = both.get(e[0])
        if o and o[1] != e[1]:
            problems.append(f"{src.text(e)} and {src.text(o)} both set the text {e[0]} differently ('{e[1][:40]}' against '{o[1][:40]}').")
