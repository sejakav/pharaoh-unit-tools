"""Triangle budgets measured from CA's Pharaoh models, and reducing meshes to one.

Added by a separate AI (v0.5.3), not the add-on's original author.

Full-detail (LOD 1) triangles of CA's models, counted in their .rigid_model_v2 files: generic body 6,800; khopesh
guards' armour 8,203; generic hair 4,888; legs 1,108; bracelet 1,608; khopesh 452; shield 560. A whole soldier
(body, armour, hair, legs, bracelet) is about 22,600. CA's farther LODs keep roughly 55%, 27% and 12% of that.
"""

from __future__ import annotations

import bpy
import numpy as np

BUDGETS = {
    "WHOLE": ("Whole Soldier", 23000, "A whole person as one model (Section 7's \"whole person\"): CA's are about 22,600"),
    "BODY": ("Body", 6800, "CA's generic body"),
    "ARMOUR": ("Armour", 8200, "CA's khopesh guards' armour"),
    "HAIR": ("Hair or Helmet", 4900, "CA's generic hair"),
    "SHIELD": ("Shield", 600, "CA's generic shield: 560"),
    "WEAPON": ("Weapon", 500, "CA's khopesh: 452"),
}
SMALL_SHARE = 0.05  # pieces under this share of the total are left alone (eyes, buckles)


def triangles(obj) -> int:
    me = obj.data
    if not len(me.polygons):
        return 0
    counts = np.zeros(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_total", counts)
    return int((counts - 2).sum())


def total(objs) -> int:
    return sum(triangles(o) for o in objs if o.type == "MESH")


def _decimate(context, obj, ratio: float) -> None:
    mod = obj.modifiers.new(name="TW budget", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = max(0.0, min(1.0, ratio))
    mod.use_collapse_triangulate = True
    mod.use_symmetry = True
    mod.symmetry_axis = "X"      # the TW rig's left-right axis, so both sides lose the same edges
    with context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
        bpy.ops.object.modifier_move_to_index(modifier=mod.name, index=0)   # before the Armature modifier
        bpy.ops.object.modifier_apply(modifier=mod.name)


def reduce_to_budget(context, objs, budget: int) -> tuple[list[tuple[str, int, int]], list[str]]:
    """Simplify the meshes so together they have at most `budget` triangles. Returns (name, before, after) rows
    and notes. Pieces under 5% of the total are kept as they are; the rest lose the same share each."""
    meshes = [o for o in objs if o.type == "MESH"]
    before = {o.name: triangles(o) for o in meshes}
    whole = sum(before.values())
    notes: list[str] = []
    if whole <= budget:
        return [(n, t, t) for n, t in before.items()], notes
    small = [o for o in meshes if before[o.name] < SMALL_SHARE * whole]
    big = [o for o in meshes if o not in small]
    for o in list(big):
        if o.data.shape_keys:
            notes.append(f"{o.name} has shape keys, which Blender can't simplify; left as it is")
            big.remove(o)
    room = budget - sum(before[o.name] for o in meshes if o not in big)
    if room <= 0 or not big:
        notes.append("the pieces that can't be simplified already fill the budget")
        return [(n, t, triangles(bpy.data.objects[n])) for n, t in before.items()], notes
    for _attempt in range(3):   # collapse lands near, not on, the ratio; correct once or twice
        now = sum(triangles(o) for o in big)
        if now <= room:
            break
        ratio = room / now * (0.995 if _attempt else 1.0)
        for o in big:
            _decimate(context, o, ratio)
    for o in big:   # merged vertices blend their weights: back to the game's 4 bones per vertex, summing to 1
        if o.vertex_groups:
            with context.temp_override(object=o, active_object=o, selected_objects=[o]):
                bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
                bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    return [(n, t, triangles(bpy.data.objects[n])) for n, t in before.items()], notes
