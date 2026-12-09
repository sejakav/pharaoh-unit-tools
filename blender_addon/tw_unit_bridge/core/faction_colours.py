"""Faction colours marked for you: Auto (from CA's own masks, or from names), Mark Selected Faces, grey under the mask.

Written 9 Dec 2026 by a separate AI (Claude, builder "factioncolours"), not the add-on's original author. Design:
docs/designs/factioncolours.md. Builds on core/look.py (0.5.8: the "TW Mask" image per material, the preview group)
and core/pharaoh_textures.py (which writes a material's TW Mask as its _mask.dds). Untested in game.

What CA's files say (measured 8-9 Dec 2026, see the design):
  - the game tints a material where its wsmodel material's t_colour_mask_map says: red = the faction's primary colour,
    green = secondary, blue = tertiary, c = lerp(c, c x colour, mask) in linear light; alpha is unused;
  - CA's masks use one channel per pixel (no overlap), soft edges; the khopesh guards' armour has red on 1.3%,
    the Sherden leather armour red on 13.5% and green on 1.5%;
  - under the mask CA's diffuse is grey (saturation median 0.01-0.03) of middle brightness (0.42-0.57 sRGB, 0.16-0.29
    linear, middle of five masks 0.19), so the faction colour is the cloth's colour. GREY: Export does the same to a
    marked material. 9 Dec, with the coordinator's extract (ca_real3): six masks (khopesh guards' and Sherden leather
    armour, Sea Peoples' bronze armour, the maryannu shield, the Hittite chariot) use red and green, never blue.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

from . import dds_bc3 as dds

CA_GREY_LINEAR = 0.19          # CA's diffuse under the mask, middle of five masks' medians (see the docstring)
LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
GREY = "tw_faction_grey"       # material flag: Export makes the diffuse grey under the mask
LIFT = "tw_faction_lift"       # material: the brightness factor Export will use (for the preview)
FROM = "tw_faction_from"       # material: how the mask was made (shown in reports)
CHANNELS = {"PRIMARY": 0, "SECONDARY": 1, "TERTIARY": 2, "CLEAR": -1}
CLOTH = ("cloth", "linen", "fabric", "tunic", "kilt", "skirt", "sash", "cape", "cloak", "robe", "banner", "flag",
         "shendyt", "loincloth", "scarf", "headcloth", "nemes", "textile", "wool")
TRIM = ("trim", "stripe", "border", "band", "plume", "feather", "crest", "tassel", "ribbon", "hem")
REACH = 0.04                   # metres: how far CA's part may be from yours for its mask to count
WORK = 512                     # the CA transfer is worked out at most this size, then scaled up
BLEED = 2                      # pixels of bleed into empty texture around marked faces (no seams in the mip maps)
# Preview colour sets: the playable leaders' army colours, faction_uniform_colours (primary, secondary, tertiary,
# sRGB 0-255) as read from the game's data_db.pack on 9 Dec 2026. Every faction's own colours come from the unit
# editor's faction_colours.json, when it has written one.
PRESETS = {
    "phar_main_ramesses": ("Ramesses", ((100, 90, 170), (155, 44, 44), (128, 128, 128))),
    "phar_main_seti": ("Seti", ((130, 95, 150), (184, 122, 12), (148, 47, 22))),
    "phar_main_tausret": ("Tausret", ((80, 165, 118), (104, 39, 137), (201, 92, 92))),
    "phar_main_suppiluliuma": ("Hatti", ((26, 99, 147), (105, 176, 236), (101, 56, 117))),
    "phar_main_irsu": ("Irsu", ((98, 36, 2), (202, 139, 26), (128, 128, 128))),
    "phar_main_bay": ("Bay", ((88, 97, 11), (184, 122, 12), (159, 186, 95))),
    "phar_sea_peleset": ("Peleset", ((200, 130, 55), (96, 52, 17), (193, 109, 37))),
    "phar_sea_sherden": ("Sherden", ((2, 34, 47), (167, 87, 45), (193, 109, 37))),
}
EDITOR_FILE = "faction_colours.json"


def srgb255_to_linear(rgb) -> tuple:
    return tuple(float(x) for x in dds.srgb_to_linear(np.asarray(rgb, np.float32) / 255.0))


# ---------------------------------------------------------------- CA's DDS files (pure numpy)

def decode_dds(data: bytes) -> np.ndarray:
    """(h, w, 4) float32 0-1, top row first, of a BC1 (DXT1) or BC3 (DXT5) .dds, legacy or DX10 header (first mip).
    Values as stored (an sRGB texture is not converted)."""
    if data[:4] != b"DDS ":
        raise ValueError("not a .dds file")
    h, w = int.from_bytes(data[12:16], "little"), int.from_bytes(data[16:20], "little")
    four, off = data[84:88], 128
    if four == b"DX10":
        fmt = int.from_bytes(data[128:132], "little")
        kind, off = {70: 1, 71: 1, 72: 1, 76: 3, 77: 3, 78: 3}.get(fmt), 148
    else:
        kind = {b"DXT1": 1, b"DXT5": 3}.get(four)
    if kind is None:
        raise ValueError(f"unsupported .dds format {four!r}")
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    size = 16 if kind == 3 else 8
    blk = np.frombuffer(data, np.uint8, bw * bh * size, off).reshape(-1, size)
    col = blk[:, 8:] if kind == 3 else blk
    c0 = col[:, 0].astype(np.uint16) | (col[:, 1].astype(np.uint16) << 8)
    c1 = col[:, 2].astype(np.uint16) | (col[:, 3].astype(np.uint16) << 8)

    def rgb(c):
        return np.stack([((c >> 11) & 31) / 31.0, ((c >> 5) & 63) / 63.0, (c & 31) / 31.0], -1).astype(np.float32)

    p0, p1 = rgb(c0), rgb(c1)
    four_c = ((c0 > c1) | (kind == 3))[:, None]
    p2 = np.where(four_c, (2 * p0 + p1) / 3, (p0 + p1) / 2)
    p3 = np.where(four_c, (p0 + 2 * p1) / 3, 0.0)
    pal = np.stack([p0, p1, p2, p3], 1)                                   # (n, 4, 3)
    bits = col[:, 4:8].astype(np.uint32)
    bits = bits[:, 0] | (bits[:, 1] << 8) | (bits[:, 2] << 16) | (bits[:, 3] << 24)
    idx = (bits[:, None] >> (2 * np.arange(16, dtype=np.uint32))) & 3     # (n, 16)
    out = np.ones((len(blk), 16, 4), np.float32)
    out[..., :3] = np.take_along_axis(pal, idx[..., None].astype(np.int64).repeat(3, -1), 1)
    if kind == 3:
        a0, a1 = blk[:, 0].astype(np.float32), blk[:, 1].astype(np.float32)
        ab = np.zeros(len(blk), np.uint64)
        for k in range(6):
            ab |= blk[:, 2 + k].astype(np.uint64) << np.uint64(8 * k)
        ai = ((ab[:, None] >> (3 * np.arange(16, dtype=np.uint64))) & np.uint64(7)).astype(np.int64)
        big = a0 > a1
        apal = [a0, a1]
        for k in range(2, 8):           # BC3: 6 steps between a0 and a1, or 4 steps then 0 and 255
            small = ((6 - k) * a0 + (k - 1) * a1) / 5 if k < 6 else np.full_like(a0, 0.0 if k == 6 else 255.0)
            apal.append(np.where(big, ((8 - k) * a0 + (k - 1) * a1) / 7, small))
        apal = np.stack(apal, 1) / 255.0                                  # (n, 8)
        out[..., 3] = np.take_along_axis(apal, ai, 1)
    img = out.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)
    return np.ascontiguousarray(img[:h, :w])


# ---------------------------------------------------------------- grey under the mask (pure numpy)

def grey_under_mask(src: np.ndarray, mask: np.ndarray):
    """src: (h, w, 4) sRGB-encoded diffuse, mask (h, w, >=3) 0-1, same size. Returns (diffuse, factor, share): the
    colour made grey by the mask's amount, the masked part's middle brightness moved to CA's (factor clamped 0.5-4),
    pixels the mask does not touch unchanged; share = part of the texture marked (mask over 0.5)."""
    m = np.clip(np.asarray(mask, np.float32)[..., :3].sum(-1), 0, 1)
    sel = m > 0.5
    if not sel.any():
        return src, 1.0, 0.0
    lin = dds.srgb_to_linear(np.clip(src[..., :3], 0, 1))
    lum = lin @ LUMA
    factor = float(np.clip(CA_GREY_LINEAR / max(float(np.median(lum[sel])), 1e-4), 0.5, 4.0))
    grey = np.clip(lum * factor, 0, 1)[..., None]
    new = dds.linear_to_srgb(lin * (1 - m[..., None]) + grey * m[..., None])
    out = np.array(src, np.float32, copy=True)
    touched = m > 0
    rgb = out[..., :3]
    rgb[touched] = new[touched]
    return out, factor, float(sel.mean())


def mask_share(mask: np.ndarray, where=None) -> list[float]:
    """Share of the pixels (or of `where`) over 0.5 in red, green, blue."""
    m = np.asarray(mask)[..., :3]
    m = m[where] if where is not None else m.reshape(-1, 3)
    return [float((m[..., k] > 0.5).mean()) if m.size else 0.0 for k in range(3)]


# ---------------------------------------------------------------- Blender side

def _bpy():
    import bpy
    return bpy


def _pixels(img) -> np.ndarray | None:
    from . import pharaoh_textures as pt
    return pt._image_pixels(img)


def _write(img, arr):
    """Put a top-row-first (h, w, 4) array into a Blender image and keep it in the .blend."""
    img.pixels.foreach_set(np.ascontiguousarray(arr[::-1], np.float32).ravel())
    img.update()
    try:
        img.pack()
    except RuntimeError:
        pass


def mask_node(obj, mat):
    """The material's TW Mask image node, made (black, the diffuse's size) if missing (look.setup_faction_paint)."""
    from . import look
    _, node = look._bsdf_and_mask(mat)
    if node is None:
        look.setup_faction_paint(obj)
        _, node = look._bsdf_and_mask(mat)
    if node is not None and node.image is not None:
        node.image.colorspace_settings.name = "Non-Color"
    return node


def raster(obj, size, mat_index=None, faces=None):
    """Which triangle covers each pixel of a texture of size (h, w) (or n x n), top row first, and where in it:
    (tri (h, w) int, -1 = none; bary (h, w, 3); the loop triangles' polygon indices). mat_index / faces (polygon
    indices) limit the faces."""
    h, w = (size, size) if isinstance(size, int) else (int(size[0]), int(size[1]))
    me = obj.data
    me.calc_loop_triangles()
    tri = np.full((h, w), -1, np.int32)
    bary = np.zeros((h, w, 3), np.float32)
    uvl = me.uv_layers.active
    lts = me.loop_triangles
    polys = np.zeros(len(lts), np.int64)
    lts.foreach_get("polygon_index", polys)
    if uvl is None or not len(lts):
        return tri, bary, polys
    uv = np.zeros(len(me.loops) * 2, np.float32)
    uvl.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    loops = np.zeros(len(lts) * 3, np.int64)
    lts.foreach_get("loops", loops)
    loops = loops.reshape(-1, 3)
    mats = np.zeros(len(lts), np.int64)
    lts.foreach_get("material_index", mats)
    keep = np.ones(len(lts), bool)
    if mat_index is not None:
        keep &= mats == mat_index
    if faces is not None:
        keep &= np.isin(polys, np.asarray(list(faces), np.int64))
    ys, xs = np.mgrid[0:h, 0:w]
    px, py = (xs + 0.5) / w, 1.0 - (ys + 0.5) / h
    for t in np.nonzero(keep)[0]:
        q = uv[loops[t]].astype(np.float64)
        d = (q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (q[1, 1] - q[0, 1])
        if abs(d) < 1e-14:
            continue
        x0, x1 = int(max(0, np.floor(q[:, 0].min() * w))), int(min(w, np.ceil(q[:, 0].max() * w) + 1))
        y0, y1 = int(max(0, np.floor((1 - q[:, 1].max()) * h))), int(min(h, np.ceil((1 - q[:, 1].min()) * h) + 1))
        if x0 >= x1 or y0 >= y1:
            continue
        sx, sy = px[y0:y1, x0:x1], py[y0:y1, x0:x1]
        l1 = ((sx - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (sy - q[0, 1])) / d
        l2 = ((q[1, 0] - q[0, 0]) * (sy - q[0, 1]) - (sx - q[0, 0]) * (q[1, 1] - q[0, 1])) / d
        inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (l1 + l2 <= 1 + 1e-6)
        if not inside.any():
            continue
        sub_t, sub_b = tri[y0:y1, x0:x1], bary[y0:y1, x0:x1]
        sub_t[inside] = t
        sub_b[inside] = np.stack([1 - l1 - l2, l1, l2], -1)[inside]
    return tri, bary, polys


def _bleed(values, changed, free, steps=BLEED):
    """Spread changed pixels' values into free (uncovered) neighbours, `steps` pixels."""
    values, changed = values.copy(), changed.copy()
    for _ in range(steps):
        grow = np.zeros_like(changed)
        src = np.zeros_like(values)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            nb = np.roll(changed, (dy, dx), (0, 1))
            nv = np.roll(values, (dy, dx), (0, 1))
            take = nb & free & ~changed & ~grow
            src[take] = nv[take]
            grow |= take
        values[grow] = src[grow]
        changed |= grow
    return values, changed


def _apply(obj, mat_index, new_rgb, where, how, grey=True) -> float:
    """Write new_rgb (h, w, 3) into the material's mask where `where`, bleed into texture no face of the object uses;
    flag the material. Returns the share of this material's faces (on this object) now marked."""
    mat = obj.material_slots[mat_index].material
    img = mask_node(obj, mat).image
    w, h = img.size
    if new_rgb.shape[:2] != (h, w):
        raise ValueError("mask size mismatch")
    arr = _pixels(img)
    if arr is None or arr.shape[:2] != (h, w):
        arr = np.zeros((h, w, 4), np.float32)
    arr[..., 3] = 1.0
    all_tri, _, _ = raster(obj, (h, w))
    vals = arr[..., :3].copy()
    vals[where] = new_rgb[where]
    vals, _ = _bleed(vals, where, all_tri < 0)
    arr[..., :3] = vals
    _write(img, arr)
    mat[GREY] = bool(grey)
    mat[FROM] = how
    store_lift(mat, arr)
    mine = raster(obj, (h, w), mat_index=mat_index)[0] >= 0
    return float((arr[..., :3].max(-1) > 0.5)[mine].mean()) if mine.any() else 0.0


def store_lift(mat, mask_arr):
    """Remember the brightness factor Export will use, for the preview."""
    from . import pharaoh_textures as pt
    try:
        maps, _, n = pt.convert_material(mat, size=min(256, mask_arr.shape[0]))
        _, factor, _ = grey_under_mask(maps["diffuse"], dds.resize(np.ascontiguousarray(mask_arr, np.float32), n, n))
        mat[LIFT] = factor
    except Exception:
        mat[LIFT] = 1.0


def mark_faces(obj, channel: str, faces, grey=True) -> list[str]:
    """Fill the given polygons' UV area in each of their materials' masks with one channel (CLEAR: none)."""
    ch = CHANNELS[channel]
    faces = set(int(f) for f in faces)
    notes = []
    used = sorted({p.material_index for p in obj.data.polygons if p.index in faces})
    for mi in used:
        mat = obj.material_slots[mi].material if mi < len(obj.material_slots) else None
        if mat is None or mask_node(obj, mat) is None:
            notes.append(f"{obj.name}: a material slot without a Principled BSDF material was skipped")
            continue
        if mat.get("tw_skin"):
            notes.append(f"{mat.name}: skin (CA's skin material takes no faction colour), skipped")
            continue
        w, h = mask_node(obj, mat).image.size
        tri, _, _ = raster(obj, (h, w), mat_index=mi, faces=faces)
        where = tri >= 0
        new = np.zeros((h, w, 3), np.float32)
        if ch >= 0:
            new[..., ch] = 1.0
        share = _apply(obj, mi, new, where, f"faces ({channel.lower()})", grey)
        notes.append(f"{mat.name}: {int(where.sum()):,} pixels {'cleared' if ch < 0 else channel.lower()}; "
                     f"faction colour on {share:.0%} now")
    return notes


def name_channel(*names) -> int | None:
    """0 (primary) for cloth-like names, 1 (secondary) for trim-like ones, else None."""
    text = " ".join(str(n or "").lower() for n in names)
    words = set(re.split(r"[^a-z]+", text))
    if any(w in words or w in text for w in TRIM):
        return 1
    if any(w in words or w in text for w in CLOTH):
        return 0
    return None


def _metal(mat, n) -> np.ndarray:
    from . import pharaoh_textures as pt
    bsdf = pt.principled_node(mat)
    try:
        m = pt._Evaluator(n).socket(bsdf.inputs["Metallic"], "value")
    except Exception:
        m = float(bsdf.inputs["Metallic"].default_value)
    return np.broadcast_to(np.asarray(m, np.float32), (n, n)) > 0.5


def _name_of(obj, mi):
    """The material's name, and the object's when the object wears only this material."""
    used = {p.material_index for p in obj.data.polygons}
    mat = obj.material_slots[mi].material
    return name_channel(mat.name, obj.name if used == {mi} else "")


def by_names(obj, mi, grey=True):
    """(note, marked share) after marking a cloth- or trim-named material, metal left out; None if the name says
    nothing."""
    mat = obj.material_slots[mi].material
    ch = _name_of(obj, mi)
    if ch is None:
        return None
    node = mask_node(obj, mat)
    if node is None:
        return None
    w, h = node.image.size
    tri, _, _ = raster(obj, (h, w), mat_index=mi)
    metal = dds.resize(_metal(mat, 256).astype(np.float32)[..., None], h, w)[..., 0] > 0.5
    where = (tri >= 0) & ~metal
    new = np.zeros((h, w, 3), np.float32)
    new[..., ch] = 1.0
    if not where.any():
        return f"{mat.name}: named like {('cloth', 'trim')[ch]} but all metal, left alone", 0.0
    share = _apply(obj, mi, new, where, "names", grey)
    return f"{mat.name}: {('primary', 'secondary')[ch]} from its name, on {share:.0%} of it (metal left out)", share


# ---- CA's masks on the reference parts

def _ref_mask_path(mat) -> Path | None:
    """CA's _mask.dds for a reference part's material: next to its diffuse by name, or as the copied parts.json says."""
    bpy = _bpy()
    for node in (mat.node_tree.nodes if mat and mat.use_nodes else []):
        if node.type != "TEX_IMAGE" or node.image is None or node.image.source != "FILE":
            continue
        p = Path(bpy.path.abspath(node.image.filepath))
        if not p.stem.lower().endswith("_diffuse"):
            continue
        guess = p.with_name(p.stem[: -len("_diffuse")] + "_mask.dds")
        if guess.is_file():
            return guess
        man = p.parent / "parts.json"
        if man.is_file():
            try:
                data = json.loads(man.read_text(encoding="utf-8"))
            except ValueError:
                data = {}
            for m in data.get("models", []):
                for t in m.get("textures") or []:
                    if (t or {}).get("diffuse", "").lower() == p.name.lower() and t.get("mask"):
                        return p.parent / t["mask"]
        return None
    return None


def _read_mask(path: Path | None, img=None) -> np.ndarray | None:
    if img is not None:
        px = _pixels(img)
        return None if px is None else px[..., :3]
    if path is None or not path.is_file() or path.name.lower().startswith("default_black"):
        return None
    try:
        return decode_dds(path.read_bytes())[..., :3]
    except (ValueError, OSError):
        return None


def ca_sources(objects) -> list[dict]:
    """CA's parts in the scene (Import CA Model) with their masks: [{object, mask (h, w, 3) or None}]. Props lying at
    the rig's origin (weapons, shields) are left out."""
    from . import ca_import, look
    out = []
    for o in objects:
        if o.type != "MESH" or not o.get(ca_import.REF) or o.get(ca_import.ATTACH):
            continue
        mat = o.material_slots[0].material if o.material_slots else None
        if mat is None:
            continue
        _, node = look._bsdf_and_mask(mat)
        mask = _read_mask(None, node.image) if node is not None and node.image is not None else \
            _read_mask(_ref_mask_path(mat))
        out.append({"object": o, "mask": mask})
    return out


def _source_tree(sources):
    """One BVH over all CA parts (world space, rest shape), with each triangle's UVs and mask."""
    from mathutils.bvhtree import BVHTree
    verts, tris, uvs, owner = [], [], [], []
    base = 0
    for k, s in enumerate(sources):
        o = s["object"]
        me = o.data
        me.calc_loop_triangles()
        mw = o.matrix_world
        verts += [tuple(mw @ v.co) for v in me.vertices]
        uvl = me.uv_layers.active
        for t in me.loop_triangles:
            tris.append(tuple(base + i for i in t.vertices))
            uvs.append([tuple(uvl.data[li].uv) if uvl else (0.0, 0.0) for li in t.loops])
            owner.append(k)
        base += len(me.vertices)
    if not tris:
        return None, None, None, None
    return BVHTree.FromPolygons(verts, tris), np.asarray(verts, np.float64), (np.asarray(tris), np.asarray(uvs)), \
        np.asarray(owner)


def _bary(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11 = (v0 * v0).sum(-1), (v0 * v1).sum(-1), (v1 * v1).sum(-1)
    d20, d21 = (v2 * v0).sum(-1), (v2 * v1).sum(-1)
    den = np.where(np.abs(d00 * d11 - d01 * d01) < 1e-18, 1e-18, d00 * d11 - d01 * d01)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    return np.stack([1 - v - w, v, w], -1)


def from_ca(obj, mi, sources, tree=None, reach=REACH, grey=True):
    """Each texel of the material's faces takes CA's mask value at the nearest point of CA's parts within `reach`.
    (note, marked share), or None when (almost) none of it is near CA's parts (nothing is written then)."""
    mat = obj.material_slots[mi].material
    node = mask_node(obj, mat)
    if node is None:
        return None
    tree = tree or _source_tree(sources)
    bvh, sverts, (stris, suvs), owner = tree
    if bvh is None:
        return None
    W, H = node.image.size
    k = min(1.0, WORK / max(W, H))
    hn, wn = max(1, int(H * k)), max(1, int(W * k))
    tri, bary, _ = raster(obj, (hn, wn), mat_index=mi)
    cov = tri >= 0
    if not cov.any():
        return None
    me = obj.data
    mw = np.asarray(obj.matrix_world, np.float64)
    co = np.zeros(len(me.vertices) * 3, np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    tv = np.zeros(len(me.loop_triangles) * 3, np.int64)
    me.loop_triangles.foreach_get("vertices", tv)
    tv = tv.reshape(-1, 3)
    ys, xs = np.nonzero(cov)
    t = tri[ys, xs]
    b = bary[ys, xs].astype(np.float64)
    pts = (co[tv[t]] * b[..., None]).sum(1)
    hit_idx = np.full(len(pts), -1, np.int64)
    hit_loc = np.zeros((len(pts), 3))
    from mathutils import Vector
    for i, p in enumerate(pts):
        loc, _nrm, idx, _d = bvh.find_nearest(Vector(p), reach)
        if idx is not None:
            hit_idx[i] = idx
            hit_loc[i] = loc
    ok = hit_idx >= 0
    if ok.mean() < 0.05:
        return None
    vals = np.zeros((len(pts), 3), np.float32)
    if ok.any():
        hi = hit_idx[ok]
        tri_v = sverts[stris[hi]]                                # (k, 3, 3)
        bb = _bary(hit_loc[ok], tri_v[:, 0], tri_v[:, 1], tri_v[:, 2])
        uv = (suvs[hi] * bb[..., None]).sum(1)
        got = np.zeros((len(hi), 3), np.float32)
        own = owner[hi]
        for k in np.unique(own):
            m = sources[k]["mask"]
            if m is None:
                continue
            sel = own == k
            mh, mw_ = m.shape[:2]
            cx = np.clip((uv[sel, 0] % 1.0) * mw_, 0, mw_ - 1).astype(int)
            cy = np.clip((1.0 - uv[sel, 1] % 1.0) * mh, 0, mh - 1).astype(int)
            got[sel] = m[cy, cx]
        vals[ok] = got
    small = np.zeros((hn, wn, 3), np.float32)
    small[ys, xs] = vals
    small, _ = _bleed(small, cov, ~cov, steps=2)                   # cover the edges before scaling up
    big = small[(np.arange(H) * hn) // H][:, (np.arange(W) * wn) // W]
    full_tri = raster(obj, (H, W), mat_index=mi)[0] if (H, W) != (hn, wn) else tri
    where = full_tri >= 0
    share = _apply(obj, mi, big, where, "CA's mask", grey)
    near = float(ok.mean())
    r, g, bl = mask_share(big, where)
    return (f"{mat.name}: from CA's masks ({near:.0%} of it near CA's parts): primary {r:.0%}, secondary {g:.0%}, "
            f"third {bl:.0%}" + ("" if share else " (CA has no faction colour there)")), share


def _own_ca_mask(mat) -> bool:
    """The material wears CA's own mask unchanged (Start from CA Model): a TW Mask from a .dds with colour in it."""
    from . import look, pharaoh_textures as pt
    _, node = look._bsdf_and_mask(mat)
    if node is None or node.image is None or pt._raw_dds(node.image) is None:
        return False
    px = _pixels(node.image)
    return px is not None and bool((px[..., :3] > 0.5).any())


def auto(context, objects, reach=REACH, grey=True) -> tuple[list[str], int]:
    """CA's masks where CA's parts are in the scene; names for materials CA's masks gave nothing (or with no CA parts).
    Returns (one note per material, materials marked)."""
    from . import pharaoh_textures as pt
    sources = ca_sources(context.scene.objects)
    with_mask = [s for s in sources if s["mask"] is not None]
    tree = _source_tree(sources) if with_mask else None
    notes, marked = [], 0
    if sources and not with_mask:
        notes.append("CA's parts in the scene have no faction mask (or it could not be read): names only")
    for obj in objects:
        if obj.type != "MESH" or not obj.data.polygons:
            continue
        for mi in sorted({p.material_index for p in obj.data.polygons}):
            mat = obj.material_slots[mi].material if mi < len(obj.material_slots) else None
            if mat is None:
                continue
            if mat.get("tw_skin"):
                notes.append(f"{mat.name}: skin, left alone (CA's skin takes no faction colour)")
                continue
            if pt.principled_node(mat) is None:
                notes.append(f"{mat.name}: no Principled BSDF, left alone")
                continue
            if _own_ca_mask(mat):
                notes.append(f"{mat.name}: keeps CA's own mask")
                continue
            got = None
            if tree is not None:
                got = from_ca(obj, mi, sources, tree, reach, grey)
                if got and not got[1] and _name_of(obj, mi) is not None:
                    got = by_names(obj, mi, grey) or got
            if got is None:
                got = by_names(obj, mi, grey)
            if got is None:
                notes.append(f"{mat.name}: nothing to go on (no CA part near, name not cloth-like): mark its faces")
                continue
            notes.append(got[0])
            marked += got[1] > 0
    return notes, marked


# ---- the preview shows the greying

def ensure_grey_preview(group):
    """Give the preview group (look.preview_group) inputs Grey and Lift: the base colour is made grey (and its
    brightness scaled by Lift) by the mask's amount, as Export does for a marked material. Old groups are upgraded."""
    names = {s.name for s in group.interface.items_tree if getattr(s, "in_out", "") == "INPUT"}
    if "Grey" in names:
        return
    s = group.interface.new_socket("Grey", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value = 0.0
    s = group.interface.new_socket("Lift", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value = 1.0
    nodes, links = group.nodes, group.links
    gi = next(n for n in nodes if n.type == "GROUP_INPUT")
    sep = next(n for n in nodes if n.type == "SEPARATE_COLOR")
    old = [lk.to_socket for lk in list(links) if lk.from_node == gi and lk.from_socket.name == "Base"]

    def math(op, a, b, clamp=False):
        m = nodes.new("ShaderNodeMath"); m.operation = op; m.use_clamp = clamp
        for sock, v in zip(m.inputs, (a, b)):
            if isinstance(v, (int, float)):
                sock.default_value = v
            else:
                links.new(v, sock)
        return m.outputs[0]

    msum = math("ADD", math("ADD", sep.outputs[0], sep.outputs[1]), sep.outputs[2], clamp=True)
    gm = math("MULTIPLY", gi.outputs["Grey"], msum)
    sat = math("SUBTRACT", 1.0, gm)
    val = math("ADD", math("MULTIPLY", gm, math("SUBTRACT", gi.outputs["Lift"], 1.0)), 1.0)
    hs = nodes.new("ShaderNodeHueSaturation")
    hs.name = "tw_faction_grey"
    links.new(gi.outputs["Base"], hs.inputs["Color"])
    links.new(sat, hs.inputs["Saturation"])
    links.new(val, hs.inputs["Value"])
    for to in old:
        links.new(hs.outputs["Color"], to)


def sync_preview(objects):
    """Set each previewed material's Grey/Lift from its flags. Returns materials set."""
    from . import look
    bpy = _bpy()
    g = bpy.data.node_groups.get(look.PREVIEW_GROUP)
    if g is None:
        return 0
    ensure_grey_preview(g)
    done = 0
    for o in objects:
        for slot in getattr(o, "material_slots", []):
            mat = slot.material
            if mat is None or not mat.use_nodes:
                continue
            for node in mat.node_tree.nodes:
                if node.type == "GROUP" and node.node_tree is g and "Grey" in node.inputs:
                    node.inputs["Grey"].default_value = 1.0 if mat.get(GREY) else 0.0
                    node.inputs["Lift"].default_value = float(mat.get(LIFT, 1.0))
                    done += 1
    return done


# ---- Export: grey under the mask (called by pharaoh_textures.export_pharaoh_textures)

def export_hook(mat, maps, given, mask_image):
    """A material marked by these tools (GREY) gets its diffuse made grey under its mask, as CA's. CA's own unchanged
    diffuse (TW Diffuse from a .dds) is left as it is. Returns maps; may drop given['diffuse'] (then maps wins)."""
    if mat is None or not mat.get(GREY):
        return maps
    from . import pharaoh_textures as pt
    m_img = given.get("mask") or mask_image
    if m_img is None:
        return maps
    d_img = given.get("diffuse")
    if d_img is not None and pt._raw_dds(d_img) is not None:
        return maps
    src = _pixels(d_img) if d_img is not None else maps.get("diffuse")
    mk = _pixels(m_img)
    if src is None or mk is None:
        return maps
    out, _factor, share = grey_under_mask(src, dds.resize(mk, src.shape[0], src.shape[1]))
    if not share:
        return maps
    maps = dict(maps)
    maps["diffuse"] = out
    given.pop("diffuse", None)
    return maps


# ---- the unit editor's faction list

def editor_factions() -> list[dict]:
    """[{key, name, army: [[r, g, b] x 3]}] from <Unit Editor Folder>/out/faction_colours.json, or []."""
    try:
        from .. import library_ui
        p = library_ui.prefs()
        ps = (getattr(p, "phar_scan_folder", "") or "").strip() if p else ""
        if not ps:
            return []
        f = Path(_bpy().path.abspath(ps)) / "out" / EDITOR_FILE
        data = json.loads(f.read_text(encoding="utf-8"))
        return [r for r in data.get("factions", []) if isinstance(r, dict) and len(r.get("army") or []) == 3]
    except (OSError, ValueError, ImportError, AttributeError):
        return []
