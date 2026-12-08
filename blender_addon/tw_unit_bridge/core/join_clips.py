"""Join Clips (roadmap D6 part P2): draw + aim + release clips into one fire clip, the release marker carried over.

Added 8 Dec 2026 by a separate AI (Claude, builder "missile3"), not the add-on's original author. Design:
docs/designs/missile3.md (addendum to docs/designs/d6-missile-units.md, approved by the user).

The game plays one fire clip (slot 1889) after the aim loop (1880). CA's fire clips start at full draw, let go at 13 to
30 per cent of the clip, reload and end at full draw again, so they loop with the aim. Bow clip packs often come as
separate clips instead: drawing the arrow, holding the aim, letting go. join() puts such clips end to end with a short
cross-fade at each seam; with full_draw the order becomes release, draw, aim, which starts and ends at full draw like
CA's. The release moment comes from the release clip alone (its RELEASE marker, else the add-on's guess on it), since a
guess over the joined clip could pick the draw.

Poses here are per frame {bone name: Matrix (the pose bone's matrix_basis)}; only bones the source actions key are
joined, so the kilt and cape rules (which skip bones an action keys itself) still apply to the joined clip.
"""
from __future__ import annotations

BLEND_FRAMES = 4        # 0.2 s at 20 FPS: the cross-fade at each seam


def order(draw, aim, release, full_draw: bool) -> list:
    """The parts to join, in order, as (role word, action) without the ones not given."""
    parts = [("draw", draw), ("aim", aim), ("release", release)]
    if full_draw:
        parts = [parts[2], parts[0], parts[1]]
    return [(w, a) for w, a in parts if a is not None]


def _mix(a, b, w):
    """Matrix a blended toward b by w (location and scale lerped, rotation slerped)."""
    from mathutils import Matrix
    la, ra, sa = a.decompose()
    lb, rb, sb = b.decompose()
    if ra.dot(rb) < 0:
        rb = -rb
    return Matrix.LocRotScale(la.lerp(lb, w), ra.slerp(rb, w), sa.lerp(sb, w))


def join(parts: list, blend: int = BLEND_FRAMES) -> tuple[list, list]:
    """parts: lists of poses (one per frame). Returns (poses, starts): the joined poses and the frame index in them
    where each part starts. Each seam cross-fades over up to `blend` frames: the last frames of one part blend into the
    first of the next (the joined clip is that many frames shorter per seam)."""
    out, starts = [], []
    for poses in parts:
        poses = list(poses)
        if not out:
            starts.append(0)
            out = [dict(p) for p in poses]
            continue
        k = max(0, min(blend, len(out) - 1, len(poses) - 1))
        starts.append(len(out) - k)
        for i in range(k):
            w = (i + 1) / (k + 1)
            a, b = out[len(out) - k + i], poses[i]
            out[len(out) - k + i] = {n: (_mix(a[n], b[n], w) if n in a and n in b else b.get(n, a.get(n)))
                                     for n in set(a) | set(b)}
        out += [dict(p) for p in poses[k:]]
    return out, starts
