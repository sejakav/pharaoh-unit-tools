"""A mod's own effect bundles: named, reusable sets of effects.

A bundle is a game record (effect_bundles, effect_bundles_to_effects_junctions, its title and description), so
events can give it to a faction for some turns or for good. It can also be put in any other effect list of the
mod (an item, a technology, a building level, a deity's bonus, a legacy's or the court's bundles): before
anything is built, expand() replaces each {"bundle": key} entry there with the bundle's effects, each moved to a
scope that suits that holder and keeps what it affects. Change the bundle, and every holder changes with it.

Spec (mod spec "effect_bundles" list):
  {"key": "<new bundle key>", "name": "...", "description": "...", "target": "faction" | "region" | "province" |
   "character" | "force", "icon": "<ui_icon, optional>", "effects": [{"effect", "scope", "value"}]}
"""
import collections
import unit_creator as uc
import deity_creator as dc

TARGETS = {'faction': 'A faction', 'region': 'A region', 'province': 'A province', 'character': 'A character', 'force': 'An army'}
JUNC = 'effect_bundles_to_effects_junctions'
SCOPE_FIELDS = (('target', 8), ('ownership', 4), ('location', 2), ('territory', 1))   # what a scope affects, most telling first


def fit_scope(know, effect, scope, sources):
    """A scope for this effect on a holder whose effects start from one of these sources, keeping what the given
    scope affects (its target, ownership, location). Prefers scopes the game uses with the effect. None if none fits."""
    rows = know.scope_rows
    if scope in rows and rows[scope]['source'] in sources:
        return scope
    want = rows.get(scope) or {}

    def score(s):
        r = rows[s]
        return sum(w for f, w in SCOPE_FIELDS if want.get(f) and r.get(f) == want.get(f))
    used = [s for s in know.scopes.get(effect, ()) if s in rows and rows[s]['source'] in sources]
    if used:
        best = max(used, key=lambda s: (score(s), know.scope_counts[effect][s]))
        if score(best) >= 8 or not want:   # same target, or nothing to keep
            return best
    same = [s for s, r in rows.items() if r['source'] in sources and want.get('target') and r.get('target') == want.get('target')]
    if same:
        return max(same, key=score)
    return max(used, key=lambda s: (score(s), know.scope_counts[effect][s])) if used else None


def build(gdb, know, specs, log, warn):
    """Rows, loc for the mod's bundles."""
    eb = {r['key']: r for r in gdb.table('effect_bundles')['rows']}
    rows, loc, seen = collections.defaultdict(list), [], set()
    for b in specs or []:
        k, name = (b.get('key') or '').strip(), (b.get('name') or '').strip()
        label = f"Effect bundle {name or k}"
        if not uc.KEY_RE.match(k):
            raise uc.Problem(f"{label}: key: 3-80 lowercase letters, digits and underscores")
        if k in eb:
            raise uc.Problem(f"{label}: the key '{k}' is one of the game's effect bundles")
        if k in seen:
            raise uc.Problem(f"two effect bundles use the key '{k}'")
        seen.add(k)
        if not name:
            raise uc.Problem(f"{k}: give the effect bundle a name")
        target = b.get('target') or 'faction'
        if target not in TARGETS:
            raise uc.Problem(f"{label}: unknown holder '{target}'")
        if not b.get('effects'):
            raise uc.Problem(f"{label}: add at least one effect")
        tmpl = next((r for r in eb.values() if r['bundle_target'] == target and r['key'].startswith('phar')), None) or \
            next(r for r in eb.values() if r['bundle_target'] == target)
        icon = b.get('icon') or tmpl['ui_icon']
        rows['effect_bundles'].append(dict(tmpl, key=k, localised_title=name, localised_description=(b.get('description') or '').strip(),
                                           ui_icon=icon, bundle_target=target))
        loc += [(f'effect_bundles_localised_title_{k}', name, False),
                (f'effect_bundles_localised_description_{k}', (b.get('description') or '').strip(), False)]
        sources = dc.TARGET_SOURCES[target]
        effs = set()
        lines = []
        for e in b['effects']:
            eff, scope = e.get('effect'), e.get('scope')
            if eff not in know.effects:
                raise uc.Problem(f"{label}: effect '{eff}' does not exist")
            if scope not in know.scope_rows:
                raise uc.Problem(f"{label}: scope '{scope}' does not exist")
            if eff in effs:
                raise uc.Problem(f"{label}: '{eff}' is in the list twice (a bundle holds each effect once)")
            effs.add(eff)
            try:
                v = float(e.get('value'))
            except (TypeError, ValueError):
                raise uc.Problem(f"{label}: '{eff}' needs a number")
            if know.scope_rows[scope]['source'] not in sources:
                warn.append(f"{label}: '{eff}' starts from a {know.scope_rows[scope]['source']}, but the bundle is for "
                            f"{TARGETS[target].lower()}: as a bundle of its own it may do nothing (in other effect lists it is moved to fit)")
            know.advise(eff, scope, v, warn, label)
            rows[JUNC].append({'effect_bundle_key': k, 'effect_key': eff, 'effect_scope': scope, 'value': v,
                               'advancement_stage': 'start_turn_completed'})
            lines.append(f"{eff} {v:+g} ({scope})")
        log.append({'key': label, 'copied': [], 'skipped': [], 'own_copies': [], 'notes': [],
                    'factions': [f"for {TARGETS[target].lower()}; {len(lines)} effect{'s' if len(lines) != 1 else ''}"]})
    return rows, loc


def _holders(gdb, spec, chain_name=lambda c: c):
    """Every effect list in the mod: (where, list, sources its effects start from). A bundle's own list is not one."""
    import building_creator as bc
    eb = {r['key']: r['bundle_target'] for r in gdb.table('effect_bundles')['rows']}
    out = []
    for it in spec.get('items') or []:
        if it.get('effects'):
            out.append((f"Item {it.get('name') or it.get('key')}", it['effects'], {'character'}))
    for t in spec.get('techs') or []:
        if t.get('effects'):
            out.append((f"Technology {t.get('name') or t.get('key') or t.get('tech')}", t['effects'], {'faction'}))
    bsrc = bc.building_sources(gdb)
    for b in spec.get('buildings') or []:
        for i, l in enumerate(b.get('levels') or []):
            if (l or {}).get('effects'):
                nm = b.get('name') or (f"Changed building {chain_name(b['chain'])}" if b.get('kind') == 'change' and b.get('chain') else b.get('key'))
                out.append((f"{nm if str(nm).startswith('Changed') else 'Building ' + str(nm)}, level {i + 1}", l['effects'], bsrc))
    for d in spec.get('deities') or []:
        for k, effs in (d.get('bundles') or {}).items():
            out.append((f"Deity {d.get('name') or d.get('deity')}, {k}", effs, set(dc.TARGET_SOURCES.get(eb.get(k), ['faction']))))
    for part in ('legacies', 'court'):
        for l in spec.get(part) or []:
            for k, effs in (l.get('bundles') or {}).items():
                out.append((f"{'Legacy' if part == 'legacies' else 'Court'} {l.get('name') or l.get('legacy') or l.get('part')}, {k}", effs,
                            set(dc.TARGET_SOURCES.get(eb.get(k), ['faction']))))
    return out


def expand(gdb, know, spec, problems, notes, chain_name=lambda c: c):
    """Replaces every {"bundle": key} entry in the mod's effect lists with that bundle's effects, moved to fit the holder.
    The spec is changed in place (pass a copy). An effect a holder gets twice with one scope is added up; with two
    different scopes it is reported."""
    mine = {b.get('key'): b for b in spec.get('effect_bundles') or [] if b.get('key')}
    for where, effs, sources in _holders(gdb, spec, chain_name):
        if not any(isinstance(e, dict) and e.get('bundle') for e in effs):
            continue
        out, at = [], {}
        for e in effs:
            if not e.get('bundle'):
                at.setdefault(e.get('effect'), len(out)); out.append(dict(e)); continue
            b = mine.get(e['bundle'])
            if not b:
                problems.append(f"{where}: the effect bundle '{e['bundle']}' isn't in this mod")
                continue
            moved = []
            for x in b.get('effects') or []:
                sc = fit_scope(know, x.get('effect'), x.get('scope'), sources)
                if not sc:
                    problems.append(f"{where}: '{x.get('effect')}' from {b.get('name') or b['key']} can't go there "
                                    f"(the game has no scope for it that starts from a {' or '.join(sorted(sources))})")
                    continue
                if sc != x.get('scope'):
                    moved.append(f"{x.get('effect')}: {x.get('scope')} -> {sc}")
                y = {'effect': x.get('effect'), 'scope': sc, 'value': x.get('value')}
                i = at.get(y['effect'])
                if i is None:
                    at[y['effect']] = len(out); out.append(y)
                elif out[i]['scope'] == sc:
                    try:
                        out[i]['value'] = float(out[i]['value']) + float(y['value'])
                    except (TypeError, ValueError):
                        pass
                    notes.append(f"{where}: '{y['effect']}' comes twice, from {b.get('name') or b['key']} too; the values are added up")
                else:
                    problems.append(f"{where}: '{y['effect']}' comes twice with different scopes ({out[i]['scope']} and {sc}, "
                                    f"one from {b.get('name') or b['key']}); a holder can have each effect once")
            notes.append(f"{where}: effects of {b.get('name') or b['key']}" + (f" (moved to fit: {'; '.join(moved)})" if moved else ''))
        effs[:] = out
