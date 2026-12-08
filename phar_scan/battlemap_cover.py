"""Stage 7, cover: what grows and lies on the ground.

Forest is painted as the forest floor material: the game plants the trees itself wherever that texture is (BOB's
Vegetation step), up to a soft limit Terry warns about, so forest gets a budget of the map's area. Scrub and
stones are placed one by one from their layers. Claims are honoured last: ground a claim wants clear is cleared.
"""
import battlemap_signature as bsig

FOREST_SHARE = (0.025, 0.06)       # of the map; CA's Hittite map has about 6% forest floor, and 15% went far over Terry's soft limit


def design(model, plan, catalogue, rng):
    kit = catalogue.climate(model.climate); want = {**bsig.tune(plan.get('signature'), 'cover', rng), **(plan.get('cover') or {})}; ops = []
    if want.get('forest_at') == 'chance':                    # one great wood: gathered round a point away from the map's edge
        f = model.fields; taken = model.claimed_cells(); best = None          # ...and off ground a battle or a town has claimed, which will be cleared
        for _ in range(16):
            x, z = round(rng.uniform(0.2, 0.8) * model.W), round(rng.uniform(0.2, 0.8) * model.H)
            hit = sum(1 for dx in range(-400, 401, 80) for dz in range(-400, 401, 80)
                      if int(round((z + dz + 256.0) / f.cell)) * f.w + int(round((x + dx + 256.0) / f.cell)) in taken)
            if best is None or hit < best[0]:
                best = (hit, [x, z])
        want['forest_at'] = best[1]
    if 'floor' in catalogue.materials(model.climate):
        ops.append({'op': 'spread', 'layer': 'floor', 'share': want.get('forest', round(rng.uniform(*FOREST_SHARE), 3)), 'max_slope': 16.0,
                    'patch': want.get('forest_patch', round(rng.uniform(300, 520))), 'soft': 0.25, **({'at': want['forest_at'], 'reach': 1000.0} if want.get('forest_at') else {}), 'note': 'forest (the game plants its trees)'})
    plants = kit['plants']
    if 'scrub' in plants:
        ops.append({'op': 'cover', 'layer': 'scrub', 'cover': want.get('scrub', round(rng.uniform(0.08, 0.2), 2)), 'patch': round(rng.uniform(140, 240)), 'max_slope': 24, 'note': 'scrub'})
    if 'stones' in plants:
        ops.append({'op': 'cover', 'layer': 'stones', 'cover': want.get('stones', round(rng.uniform(0.05, 0.12), 2)), 'patch': round(rng.uniform(110, 170)), 'min_slope': 4, 'max_slope': 40, 'note': 'stones on slopes'})
    if 'trees' in plants and want.get('lone_trees', 0.015):
        ops.append({'op': 'cover', 'layer': 'trees', 'cover': want.get('lone_trees', 0.015), 'patch': round(rng.uniform(90, 150)), 'max_slope': 14, 'dense': 0.35, 'note': 'a few trees standing alone'})
    for cid, c in model.claims.items():
        clear = c['needs'].get('clear')
        if clear:
            layers = list(clear) + (['floor'] if 'trees' in clear else [])
            ops.append({'op': 'clear', 'area': c['polygon'], 'layers': layers, 'note': f'kept clear for {c["owner"]}'})
    return ops
