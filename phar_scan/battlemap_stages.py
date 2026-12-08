"""The generator's stages in their fixed order, and the small ones that need no module of their own yet.

A stage is a function design(model, plan, catalogue, rng) that reads the model and returns operations. It changes
nothing itself: the runner applies what it returns. Stages don't call each other; they read claims.
"""
import battlemap_terrain, battlemap_sites, battlemap_settlement, battlemap_ground, battlemap_cover


def water(model, plan, catalogue, rng):
    """Rivers and coasts. Not made yet: maps are dry land."""
    return []


def conform(model, plan, catalogue, rng):
    """Changes the ground to meet the claims posted so far."""
    ops = []
    for cid, c in model.claims.items():
        n = c['needs']
        if n.get('level') not in (None, False):
            ops.append({'op': 'level', 'area': c['polygon'], **({} if n['level'] is True else {'to': n['level']}), 'note': f'levelled for {c["owner"]}'})
        if 'max_slope' in n:
            ops.append({'op': 'soften', 'area': c['polygon'], 'max_slope': n['max_slope'], 'note': f'eased for {c["owner"]}'})
    return ops


def logic(model, plan, catalogue, rng):
    """Battle logic beyond what a battle's own record holds (its zones, lines and hills come from the sites stage).
    Nothing yet. No-go ground is not drawn from slope: on CA's maps under a third of even the steepest ground is
    inside a no-go region, so those mark other things (water, cliffs built of rock pieces, thickets)."""
    return []


STAGES = (('terrain', battlemap_terrain.design), ('water', water), ('sites', battlemap_sites.design), ('conform', conform),
          ('settlement', battlemap_settlement.design), ('ground', battlemap_ground.design), ('cover', battlemap_cover.design), ('logic', logic))
