"""The ground textures of the countryside round a town, as CA paints its own.

Measured on CA's 10 Hittite towns, 60 to 400 m from the nearest house: CA's countryside is a mix. On flat ground
grass is only a fifth to two fifths of it, with scree, sand, mud, rock and forest floor in patches between; rock
comes in from about 8 to 12 degrees and holds most ground past 18. Each pixel blends several textures (a family
entropy of about 0.6), and the patches are small (the same texture 16 m on two times in three, 64 m on two times in
five). The generator's own painting had flat ground 77% grass, scree only past 12 degrees and almost no rock, in
patches far larger and purer (entropy 0.2; the same texture 64 m on three times in four).

The pattern library records each CA town's countryside (battlemap_patterns.Town._country): the mean of each of its 8
textures on ground of each steepness. pick() takes one town of the map's culture (so each map has one town's look,
not the blur of all of them) and turns it into the map's own textures; mix_layers() makes, on the painting's 8 m
grid, each texture's share of the open ground: the town's share for the ground's steepness, broken into patches by
noise (MIX_WAVE metres, MIX_STRENGTH), which battlemap_write.blend_image lays under the painting's own masks (forest
floor under trees, mud, sand, squares and the rest) in place of its base, second grass, rock and scree (and the grass it lays under scrub). CA's forest
floor is left out of the mix: the painting lays it under the trees it grows."""
import math
import random
from array import array

import battlemap_paint as bp

MIX_WAVE = 90.0          # metres: the largest patches of the mix
MIX_OCTAVES = 4
MIX_STRENGTH = 9.0       # how strongly the patches pull the mix toward one texture (0: every pixel the same blend)
CALIBRATE = 3000         # cells sampled to set each band's weights so its patches average to CA's mix
CALIBRATE_ROUNDS = 6
LEFT_OUT = ('forest',)   # CA's textures left out of the mix (the painting lays them itself)


def pick(lib, culture, seed):
    """One CA town's countryside of the culture from a pattern library ({'names', 'bins', 'town'}), chosen by the
    seed; None if the library holds none (one made before the countryside was recorded)."""
    towns = sorted((t for t in (lib or {}).get('towns', ()) if t.get('culture') == culture and t.get('country')), key=lambda t: t['name'])
    if not towns:
        return None
    t = random.Random(f'{seed}/country').choice(towns)
    return dict(t['country'], town=t['name'])


def mixes(country, ours, texture_map):
    """The country's mix on each band of steepness in the map's own texture slots (0-7): [(from, to, [8 shares])],
    CA's textures matched to the map's by texture_map (battlemap_write), LEFT_OUT ones dropped, each band adding up
    to 1 (a band with no points takes the nearest band's)."""
    slots = texture_map(country['names'], ours)
    out = []
    for lo, hi, n, mean in country['bins']:
        if not mean:
            out.append([lo, hi, None]); continue
        v = [0.0] * 8
        for k, w in enumerate(mean):
            if slots[k] is None or any(word in (country['names'][k] or '').lower() for word in LEFT_OUT):
                continue
            v[slots[k]] += w
        t = sum(v)
        out.append([lo, hi, [x / t for x in v] if t > 0 else None])
    for i, band in enumerate(out):                                      # a band with no points: the nearest that has
        if band[2] is None:
            near = min((b for b in out if b[2] is not None), key=lambda b: abs(b[0] - band[0]), default=None)
            band[2] = near[2] if near else None
    return [tuple(b) for b in out if b[2] is not None]


def mix_layers(p, bands, seed, ground=None):
    """{slot: share of the open ground, 0-1, on the painting's 8 m grid}: the band's mix for each cell's steepness
    (blended between the middles of the bands), broken into patches. ground: (x, z) -> the finished ground's height,
    whose steepness is read as CA's was (over 8 m: the finished ground is rougher than the painting's 8 m grid);
    without it, the painting's own."""
    w, h = p.w, p.h
    if ground is None:
        sl = p.slope()
    else:
        sl = array('f', bytes(4 * w * h))
        for j in range(h):
            z = p.z_of(j)
            for i in range(w):
                x = p.x_of(i)
                sl[j * w + i] = math.degrees(math.atan(math.hypot(ground(x + 4, z) - ground(x - 4, z), ground(x, z + 4) - ground(x, z - 4)) / 8.0))
    used = [k for k in range(8) if any(m[k] > 0.005 for _, _, m in bands)]
    noise = {k: bp.fbm(w, h, p.cell, MIX_WAVE, MIX_OCTAVES, f'{seed}/mix/{k}') for k in used}
    sample = [c for c in range(0, w * h, max(1, w * h // CALIBRATE))]

    def calibrated(mix):
        """Weights that, broken into patches by the noise, give mix on the average (the patches favour whichever
        texture's noise is highest, which evens the shares out: each weight is nudged by how far its share fell short)."""
        wt = {k: max(mix[k], 1e-6) for k in used}
        for _ in range(CALIBRATE_ROUNDS):
            got = {k: 0.0 for k in used}
            for c in sample:
                e = {k: wt[k] * math.exp(MIX_STRENGTH * noise[k][c]) for k in used}; t = sum(e.values())
                for k in used:
                    got[k] += e[k] / t
            for k in used:
                if mix[k] > 1e-4:
                    wt[k] *= (mix[k] / max(got[k] / len(sample), 1e-6)) ** 0.8
                else:
                    wt[k] = 1e-6
        t = sum(wt.values())
        return [wt.get(k, 0.0) / t for k in range(8)]
    mids = [((lo + hi) / 2.0 if hi < 60 else lo + 10.0, calibrated(mix)) for lo, hi, mix in bands]
    out = {k: array('f', bytes(4 * w * h)) for k in used}
    for c in range(w * h):
        s = sl[c]
        if s <= mids[0][0]:
            m = mids[0][1]
        elif s >= mids[-1][0]:
            m = mids[-1][1]
        else:
            i = max(i for i in range(len(mids)) if mids[i][0] <= s); a, b = mids[i], mids[i + 1]; f = (s - a[0]) / (b[0] - a[0])
            m = [x * (1 - f) + y * f for x, y in zip(a[1], b[1])]
        ws = {k: m[k] * math.exp(MIX_STRENGTH * noise[k][c]) for k in used}; t = sum(ws.values()) or 1.0
        for k in used:
            out[k][c] = ws[k] / t
    return out
