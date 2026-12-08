"""Stage 6, ground: what the ground is made of, and what it does to troops.

Rock and scree go where the ground is steep. Then the terrain modifiers, each over a set share of the map, so no
map is drowned in one: mud where water would collect (wetness), ground that turns to mud in rain around it, soft
sand in sandy climates. A share starts from what CA painted on its own map of the climate and varies with chance.
A material is a texture and a ground type together (see the catalogue): painting 'mud' gives both the look and the
slowed, tired troops.

Ground a claim wants bare (a town's squares) is laid last with the climate's bare
material: plain ground whose texture grows no grass there (the game's grass rules say which; see the catalogue).
Grass grows from the texture blend alone, so a square left on a grass texture shows grass through its paving.
"""


import battlemap_signature as bsig


BARE_EDGE = 8.0         # metres the bare ground reaches either side of a claim's outline (the map's grain is 8 m, so the
                        # outline's own cells are filled whole)


def _share(rng, ca, floor, low=0.6, high=1.8):
    return round(max(floor, (ca or 0.0)) * rng.uniform(low, high), 4)


def design(model, plan, catalogue, rng):
    mats = catalogue.materials(model.climate); want = {**bsig.tune(plan.get('signature'), 'ground', rng), **(plan.get('ground') or {})}      # the brief's own shares win over the signature's
    ops = [{'op': 'wetness', 'note': 'where water would collect'}, {'op': 'ground', 'note': 'rock and scree by slope'}]

    def add(name, share, **kw):
        share = want.get(name, share)
        if name in mats and share and share > 0:
            ops.append({'op': 'spread', 'layer': name, 'share': share, **kw})
    add('wet', _share(rng, mats['wet']['ca_share'], 0.03), source='wetness', max_slope=6.0, patch=220.0, margin=320.0, note='ground that turns to mud in rain')
    add('mud', _share(rng, mats.get('mud', {}).get('ca_share'), 0.006), source='wetness', max_slope=4.0, rough=0.15, margin=320.0, note='mud in the wettest ground')
    add('soft_sand', _share(rng, mats['soft_sand']['ca_share'], 0.0) if mats['soft_sand']['ca_share'] else 0.0, max_slope=14.0 if plan.get('signature') == 'dunes' else 10.0, patch=320.0, note='soft sand')
    if mats.get('sand', {}).get('texture') and model.climate != 'anatolian':
        add('sand', round(rng.uniform(0.12, 0.3), 3), patch=380.0, soft=0.5, note='a second sand for variety')
    for cid, c in model.claims.items():                      # ground a claim wants dry gets no mud, wet ground or soft sand
        if c['needs'].get('dry'):
            ops.append({'op': 'clear', 'area': c['polygon'], 'layers': ['wet', 'mud', 'soft_sand'], 'feather': 16.0, 'note': f'kept dry for {c["owner"]}'})
    bare = [c for c in model.claims.values() if c['needs'].get('bare')]
    if bare:
        name, sure = catalogue.bare_material(model.climate)
        if name is None:
            raise ValueError(f"the {model.climate} climate has no plain ground that grows no grass, for the town's squares")
        others = [m for m in mats if m != name]
        for c in bare:
            ring = c['polygon'] + c['polygon'][:1]
            ops.append({'op': 'clear', 'area': c['polygon'], 'layers': others, 'feather': 8.0, 'note': f'bare for {c["owner"]}' + ('' if sure else ' (the grass rules were not found: chosen by its part alone)')})
            ops.append({'op': 'dab', 'layer': name, 'area': c['polygon'], 'note': f'bare for {c["owner"]}'})
            ops.append({'op': 'dab', 'layer': name, 'path': ring, 'radius': BARE_EDGE, 'feather': 0.5})
    return ops
