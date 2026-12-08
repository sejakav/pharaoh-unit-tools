"""Weights for a cape, cloak or shoulder pads on humanoid01's cape and pad bones (roadmap D5).

Written by a separate AI (Claude), not the add-on's original author.

Weights from CA's bodies never reach cape_0/cape_1/cape_*_0/_1 or shoulder_pad_left/right (CA's bodies carry none),
so a cape a layperson makes would hang off spine_2 like a board, and the cape motion written into every clip
(core/cape_motion.py) would never show. weight_cape() weights the cape area of a mesh the way the D5 proxy cape was
weighted:
  - down the back, by height against the bones' heads: cape_0 at the top, then cape_1, then the strands' _0, then _1
    (blended over a band at each bone head, so the cloth bends smoothly);
  - on the strand levels, by side: cape_left / cape_middle / cape_right, blended between their columns;
  - at the edges of the cape area (above the neck, in front of the back line) it blends into the weights the vertex
    had (or spine_2 when it had none), so a clasp or a cloak's front stays on the body.
The cape area: the vertices selected in Edit Mode if the mesh was in Edit Mode with some selected; otherwise every
loose part of the mesh that hangs down the back (most of its vertices at or behind the back, i.e. the cape bones'
line, which runs along the skin of CA's bodies, and reaching below cape_1), so a cape that is one piece of a whole
character mesh is found and the body, kilt or pelt next to it are not.

weight_pads() weights a mesh's shoulder-pad area (the loose parts that sit over a shoulder, or the Edit Mode
selection) fully to shoulder_pad_left/right. With no Edit Mode selection the mesh itself must be the pads (most of it
over the shoulders): on a whole armour mesh a collar's scales or a strap there would be taken for pads.
"""
from __future__ import annotations

import numpy as np

CAPE_TOP = "cape_0"
LEVELS = ("cape_0", "cape_1", "{s}_0", "{s}_1")
SIDES = ("cape_left", "cape_middle", "cape_right")
LEAF = 0.30            # the strands' last bone is taken as 30 cm long (as core/cape_motion.LEAF)
FRONT = 0.10           # how far in front of the cape bones' line a vertex still counts as cape (m)
BLEND = 0.06           # width of the blend into the body weights at the cape area's edges (m)
NECK = 0.04            # how far above cape_0's head the cape area reaches (m)
PAD_REACH = 0.20       # a shoulder-pad vertex lies within this of the shoulder joint (upperarm head) ...
PAD_BELOW = 0.12       # ... and not further than this below it
BACK_TOL = 0.02        # a cape part's vertices are at most this far in front of the back line ...
MOST = 0.6             # ... most of them (this share)


def islands(me) -> np.ndarray:
    """Loose-part label per vertex (union-find over the edges)."""
    n = len(me.vertices)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    ev = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ev)
    for a, b in ev.reshape(-1, 2).tolist():
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    return np.array([find(i) for i in range(n)], dtype=np.int64)


def _parts_where(labels, ok, extra=None):
    """Vertices of the loose parts in which at least MOST of the vertices are ok (and extra holds for the part)."""
    keep = np.zeros(len(labels), bool)
    for lab in np.unique(labels):
        m = labels == lab
        if ok[m].mean() >= MOST and (extra is None or extra(m)):
            keep |= m
    return keep


def _smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _rest_points(ob, arm):
    """Vertex positions in the armature's rest space (Blender axes: z up, +y back), (V, 3)."""
    m = np.array(arm.matrix_world.inverted() @ ob.matrix_world)
    co = np.empty(len(ob.data.vertices) * 3)
    ob.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    return co @ m[:3, :3].T + m[:3, 3]


def _old_weights(ob, arm):
    """{vertex: {bone: weight}} over the rig's deform bones."""
    bones = {b.name for b in arm.data.bones}
    gname = {g.index: g.name for g in ob.vertex_groups if g.name in bones}
    out = []
    for v in ob.data.vertices:
        w = {gname[g.group]: g.weight for g in v.groups if g.group in gname and g.weight > 0}
        out.append(w)
    return out


def _write(ob, arm, rows, max_bones=4):
    """rows: {vertex: {bone: weight}}: replaces those vertices' weights on the rig's bones (top max_bones,
    normalised), and binds the mesh to the rig if it is not yet (as Weights from CA Body does)."""
    bones = {b.name for b in arm.data.bones}
    rig_groups = [g for g in ob.vertex_groups if g.name in bones]
    for vi, w in rows.items():
        for g in rig_groups:
            g.remove([vi])
        top = sorted(w.items(), key=lambda kv: -kv[1])[:max_bones]
        total = sum(x for _n, x in top) or 1.0
        for n, x in top:
            if x <= 1e-4:
                continue
            g = ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n)
            g.add([vi], float(x / total), "REPLACE")
    if ob.parent is not arm:
        mw = ob.matrix_world.copy()
        ob.parent = arm
        ob.matrix_parent_inverse = arm.matrix_world.inverted()
        ob.matrix_world = mw
    if not any(m.type == "ARMATURE" and m.object is arm for m in ob.modifiers):
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = arm


def _blend(cape_w, share, old):
    if share >= 1.0 - 1e-6:
        return cape_w
    old = old or {"spine_2": 1.0}
    tot = sum(old.values()) or 1.0
    out = {n: x * share for n, x in cape_w.items()}
    for n, x in old.items():
        out[n] = out.get(n, 0.0) + (1 - share) * x / tot
    return out


def _lerp_axis(z, zs, vals):
    """Piecewise-linear value at heights z from points (zs falling), extended flat at both ends."""
    zs, vals = np.asarray(zs, float), np.asarray(vals, float)
    return np.interp(-z, -zs, vals)


def cape_rows(P, arm, selected=None, labels=None):
    """The cape weights for points P (rest space): ({vertex: {bone: weight}} before blending, share per vertex).
    selected: the cape area (bool per vertex), or None to take the loose parts (labels) that hang down the back."""
    B = arm.data.bones
    missing = [n for n in (CAPE_TOP, "cape_1", *(f"{s}_{k}" for s in SIDES for k in (0, 1))) if n not in B]
    if missing:
        raise ValueError(f"the rig has no cape bones ({', '.join(missing[:3])}): use Pharaoh's rig (humanoid01s)")
    h = {n: np.array(B[n].head_local) for n in [CAPE_TOP, "cape_1"] + [f"{s}_{k}" for s in SIDES for k in (0, 1)]}
    z0, z1 = h["cape_0"][2], h["cape_1"][2]
    z2 = np.mean([h[f"{s}_0"][2] for s in SIDES])
    z3 = np.mean([h[f"{s}_1"][2] for s in SIDES])
    # the cape bones' line down the back (y at each height), and where the strands' cloth ends
    s1 = h["cape_middle_1"] - h["cape_middle_0"]
    tip = h["cape_middle_1"] + s1 / max(np.linalg.norm(s1), 1e-9) * LEAF
    zs = [z0, z1, z2, z3, tip[2]]
    ys = [h["cape_0"][1], h["cape_1"][1], h["cape_middle_0"][1], h["cape_middle_1"][1], tip[1]]
    z, x, y = P[:, 2], P[:, 0], P[:, 1]
    line = _lerp_axis(z, zs, ys)
    if selected is None:
        labels = np.zeros(len(P), np.int64) if labels is None else labels
        cape = _parts_where(labels, y >= line - BACK_TOL, lambda m: z[m].min() < z1)
        share = cape * _smooth((y - (line - FRONT)) / BLEND + 0.5) * _smooth(((z0 + NECK) - z) / BLEND + 0.5)
    else:
        share = np.where(selected, _smooth(((z0 + NECK + BLEND) - z) / BLEND), 0.0)
    # down the chain: weight of each level, blended over a band around each bone head
    bounds = [z1, z2, z3]
    seglen = [z0 - z1, z1 - z2, z2 - z3, max(z3 - tip[2], 0.1)]
    level = np.zeros((len(P), 4))
    up = np.ones(len(P))           # how much is still "above" the boundary being placed
    for k, zb in enumerate(bounds):
        band = 0.3 * min(seglen[k], seglen[k + 1])
        above = _smooth((z - (zb - band)) / (2 * band))    # 1 above the band, 0 below it
        level[:, k] = up * above
        up = up * (1 - above)
    level[:, 3] = up
    # across the strands: left / middle / right columns at each strand level
    rows = {}
    cols = {k: sorted(((h[f"{s}_{k}"][0], s) for s in SIDES)) for k in (0, 1)}
    for vi in range(len(P)):
        if share[vi] <= 1e-4:
            continue
        w = {}
        for k, bone in enumerate(("cape_0", "cape_1")):
            if level[vi, k] > 1e-4:
                w[bone] = level[vi, k]
        for k in (0, 1):
            lv = level[vi, 2 + k]
            if lv <= 1e-4:
                continue
            xs = [c[0] for c in cols[k]]
            names = [c[1] for c in cols[k]]
            xi = x[vi]
            if xi <= xs[0]:
                w[f"{names[0]}_{k}"] = w.get(f"{names[0]}_{k}", 0) + lv
            elif xi >= xs[-1]:
                w[f"{names[-1]}_{k}"] = w.get(f"{names[-1]}_{k}", 0) + lv
            else:
                j = int(np.searchsorted(xs, xi)) - 1
                u = float(_smooth((xi - xs[j]) / max(xs[j + 1] - xs[j], 1e-9)))
                w[f"{names[j]}_{k}"] = w.get(f"{names[j]}_{k}", 0) + lv * (1 - u)
                w[f"{names[j + 1]}_{k}"] = w.get(f"{names[j + 1]}_{k}", 0) + lv * u
        rows[vi] = w
    return rows, share


def weight_cape(ob, arm, selected=None) -> dict:
    """Weight the cape area of mesh ob to arm's cape bones. selected: a bool per vertex (the Edit Mode selection) to
    use as the cape area, or None to find it (behind the back, below the neck). Returns counts."""
    P = _rest_points(ob, arm)
    sel = None if selected is None else np.asarray(selected, bool)
    rows, share = cape_rows(P, arm, sel, None if sel is not None else islands(ob.data))
    old = _old_weights(ob, arm)
    out = {vi: _blend(w, float(share[vi]), old[vi]) for vi, w in rows.items()}
    bare = [vi for vi in range(len(P)) if vi not in out and not old[vi]]
    for vi in bare:                                       # nothing on it yet: it rides on the upper back
        out[vi] = {"spine_2": 1.0}
    _write(ob, arm, out)
    full = int((share > 0.999).sum())
    return {"vertices": len(P), "cape": len(rows), "full": full, "edge": len(rows) - full, "body": len(bare),
            "left": len(P) - len(rows) - len(bare)}


def weight_pads(ob, arm, selected=None) -> dict:
    """Weight the loose parts of mesh ob that sit over a shoulder (or the Edit Mode selection) to shoulder_pad_left /
    right by side, fully. With no selection, a mesh that is mostly not over the shoulders is left alone
    ("not_pads" in the result)."""
    B = arm.data.bones
    for n in ("shoulder_pad_left", "shoulder_pad_right", "upperarm_left", "upperarm_right"):
        if n not in B:
            raise ValueError(f"the rig has no {n}: use Pharaoh's rig (humanoid01s)")
    P = _rest_points(ob, arm)
    old = _old_weights(ob, arm)
    sel = None if selected is None else np.asarray(selected, bool)
    out, count = {}, {"left": 0, "right": 0}
    labels = islands(ob.data) if sel is None else None
    if sel is None:     # with nothing selected the mesh must be the pads (a collar's scales or a strap also sit there)
        over_any = np.zeros(len(P), bool)
        for side in ("left", "right"):
            j = np.array(B[f"upperarm_{side}"].head_local)
            over_any |= (np.linalg.norm(P - j, axis=1) <= PAD_REACH) & (P[:, 2] >= j[2] - PAD_BELOW)
        if len(P) == 0 or over_any.mean() < MOST:
            return {"vertices": len(P), **count, "not_pads": True}
    for side in ("left", "right"):
        j = np.array(B[f"upperarm_{side}"].head_local)
        d = np.linalg.norm(P - j, axis=1)
        same = np.sign(P[:, 0]) == np.sign(j[0])
        over = (d <= PAD_REACH) & (P[:, 2] >= j[2] - PAD_BELOW) & same
        if sel is None:     # the loose parts that sit over this shoulder
            share = _parts_where(labels, over).astype(float)
        else:
            share = np.where(sel, 1.0, 0.0)
        for vi in np.nonzero(same & (share > 1e-4))[0]:
            out[int(vi)] = _blend({f"shoulder_pad_{side}": 1.0}, float(share[vi]), old[vi])
            count[side] += 1
    _write(ob, arm, out)
    return {"vertices": len(P), **count}
