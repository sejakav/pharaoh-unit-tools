"""The old general's own look on the campaign map (round 6, the elder part left open by D9 P0).

Written 8 Dec 2026 by a separate AI (Claude, builder "polish"), not by this toolkit's author. Design:
docs/designs/polish.md (part 5). Untested in game.

CA's campaign art sets hold a look per age (campaign_character_arts.age): a young one and an elder one whose map uniform
is CA's `_elder` figure (e.g. phar_uniform_can_gen_axe_heavy_elder -> variant phar_main_bodyguard_hero_..._elder;
d8.md: 3,714 bodyguard_hero variants in young/elder versions). With "Also on the campaign map"
(unit_campaign_figure.py) every look wore the user's one model, so old generals looked young.

Spec (inside a copied general unit's "art", next to "campaign_figure"):
  "art": {..., "campaign_figure": true, "elder_folder": "<folder exported from Blender, like 'folder'>"}
Empty or missing (the default): nothing changes; the build note says the same model is worn at every age. Given:
build() makes the elder model like the unit's own art (unit_art.build, under <key>_elder: its own model, materials,
textures and .variantmeshdefinition) and adds the variant <key>_general_elder (the general's variants row, his scale,
as hero_creator's <key>_general, wearing the elder definition). unit_campaign_figure then dresses the copied map
uniforms of CA's elder looks in it. Portraits and cards are not changed by this (the unit's, or CA's, at every age).
"""
import unit_art
import unit_creator as uc
import hero_creator as hero


def folder(u):
    return ((u.get('art') or {}).get('elder_folder') or '').strip().strip('"')


def wanted(u):
    """An elder model folder is given on a copied unit."""
    return u.get('kind') != 'change' and bool(folder(u))


def variant_name(key):
    return f'{key}_general_elder'


def is_elder(look, uniform_row=None):
    """Is this CA look an old general's? CA names those uniforms and figures with _elder (its arts rows' age is the
    other sign, but its values could not be read here, so names decide)."""
    names = [(look or {}).get('uniform') or '']
    if uniform_row:
        names += [uniform_row.get('uniform_name') or '', uniform_row.get('filename') or '',
                  uniform_row.get('battle_filename') or '']
    return any('_elder' in (n or '').lower() for n in names)


def built(all_rows, key):
    """The elder variant's name if the build made it, else None."""
    name = variant_name(key)
    return name if any(r.get('variant_name') == name for r in all_rows.get('variants') or []) else None


def build(gdb, files, u, rows, mod, warns, log):
    """After unit_art.build and hero_creator.apply: the elder model and its general variant. Returns {pack path: bytes};
    adds the variants row to `rows`. Without a folder: {} and nothing changed."""
    if not wanted(u):
        return {}
    key = u['key']
    art = u.get('art') or {}
    if not art.get('campaign_figure'):
        warns.append(f"{key}: the elder model is only worn on the campaign map; tick 'Also on the campaign map' to use it")
        return {}
    if not hero.wanted(u):
        raise uc.Problem(f"{key}: the elder model is the old general's; choose who wears your model: the general (or the "
                         "general and his bodyguards)")
    gen = next((r for r in rows.get('variants', []) if r.get('variant_name') == f'{key}_general'), None)
    if gen is None:
        raise uc.Problem(f"{key}: the general's own model was not made, so there is no general to give an elder look")
    name = variant_name(key)
    if name in gdb.keys_of('variants', 'variant_name') or any(r.get('variant_name') == name for r in rows.get('variants', [])):
        raise uc.Problem(f"{key}: the game already has a variant called {name}; give the unit another key")
    ekey = f'{key}_elder'
    sub_art = {k: v for k, v in art.items() if k not in ('elder_folder', 'campaign_figure', 'wearer')}
    sub_art['folder'] = folder(u)
    shadow = dict(u, key=ekey, art=sub_art)
    scratch = {'unit_variants': [{'unit': ekey, 'variant': ''}]}   # unit_art.build points a unit at its model; thrown away
    sub_warns, sub_log = [], {}
    try:
        out = unit_art.build(gdb, files, shadow, scratch, mod, sub_warns, sub_log)
    except uc.Problem as e:
        raise uc.Problem(f"{key}: elder model: {str(e).replace(ekey, key + ' (elder)')}")
    own = next(r for r in scratch['variants'] if r.get('variant_name') == ekey)
    v = dict(gen, variant_name=name, variant_filename=own['variant_filename'],
             low_poly_filename=own.get('low_poly_filename', ''))
    if 'super_low_poly_filename' in own:
        v['super_low_poly_filename'] = own.get('super_low_poly_filename', '')
    rows.setdefault('variants', []).append(v)
    warns += [w.replace(f'{ekey}:', f'{key} (elder model):', 1) for w in sub_warns]
    made = '; '.join(sub_log.get('notes', []))
    log.setdefault('notes', []).append(f"Elder model for old generals on the campaign map: {made} (variant {name}, "
                                       f"the general's scale)")
    return out
