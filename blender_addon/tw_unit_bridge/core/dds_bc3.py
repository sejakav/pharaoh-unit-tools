"""BC3 (DXT5) texture compression and DDS writing in plain numpy.

Blender ships numpy, so this needs nothing installed. Quality is a straightforward
principal-axis fit per 4x4 block: below CA's own tools, good enough for game use.
"""
import struct

import numpy as np

DXGI_BC3_UNORM = 77
DXGI_BC3_UNORM_SRGB = 78


# ---------------------------------------------------------------- colour space

def srgb_to_linear(c):
    c = np.asarray(c, dtype=np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


def linear_to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float32), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055).astype(np.float32)


# ---------------------------------------------------------------- resizing and mips

def resize(img, height, width):
    """Bilinear resize of an (h, w, c) float array."""
    h, w = img.shape[:2]
    if (h, w) == (height, width):
        return img.astype(np.float32)
    ys = (np.arange(height, dtype=np.float32) + 0.5) * h / height - 0.5
    xs = (np.arange(width, dtype=np.float32) + 0.5) * w / width - 0.5
    y0 = np.clip(np.floor(ys).astype(int), 0, h - 1); y1 = np.clip(y0 + 1, 0, h - 1)
    x0 = np.clip(np.floor(xs).astype(int), 0, w - 1); x1 = np.clip(x0 + 1, 0, w - 1)
    fy = np.clip(ys - y0, 0, 1)[:, None, None]; fx = np.clip(xs - x0, 0, 1)[None, :, None]
    a = img[y0][:, x0]; b = img[y0][:, x1]; c = img[y1][:, x0]; d = img[y1][:, x1]
    return ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy).astype(np.float32)


def mip_chain(img, linear_rgb=False):
    """Full mip chain down to 1x1 by 2x2 averaging. With linear_rgb the RGB channels are
    sRGB-encoded and are averaged in linear light (alpha always plain)."""
    levels = [img.astype(np.float32)]
    cur = levels[0]
    while cur.shape[0] > 1 or cur.shape[1] > 1:
        h, w = cur.shape[:2]
        nh, nw = max(1, h // 2), max(1, w // 2)
        work = cur.copy()
        if linear_rgb:
            work[..., :3] = srgb_to_linear(work[..., :3])
        if h > 1:
            work = 0.5 * (work[0:nh * 2:2] + work[1:nh * 2:2])
        if w > 1:
            work = 0.5 * (work[:, 0:nw * 2:2] + work[:, 1:nw * 2:2])
        if linear_rgb:
            work[..., :3] = linear_to_srgb(work[..., :3])
        cur = work
        levels.append(cur)
    return levels


# ---------------------------------------------------------------- BC3 block encoder

def _blocks(img):
    """(h, w, 4) floats 0..1 -> (nb, 16, 4) floats 0..255, edge-padded to whole blocks."""
    h, w = img.shape[:2]
    ph, pw = (-h) % 4, (-w) % 4
    if ph or pw:
        img = np.pad(img, ((0, ph), (0, pw), (0, 0)), mode="edge")
    H, W = img.shape[:2]
    b = img.reshape(H // 4, 4, W // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)
    return np.clip(b, 0, 1).astype(np.float32) * 255.0, H // 4, W // 4


def _to565(c):
    q = np.empty(c.shape[:-1], dtype=np.int32)
    r = np.clip(np.rint(c[..., 0] * 31 / 255), 0, 31).astype(np.int32)
    g = np.clip(np.rint(c[..., 1] * 63 / 255), 0, 63).astype(np.int32)
    b = np.clip(np.rint(c[..., 2] * 31 / 255), 0, 31).astype(np.int32)
    q[...] = (r << 11) | (g << 5) | b
    return q


def _from565(q):
    r = (q >> 11) & 31; g = (q >> 5) & 63; b = q & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.float32)


def _encode_colour(rgb):
    """rgb: (nb, 16, 3) 0..255 -> (nb, 8) uint8 BC1 colour blocks, always 4-colour mode."""
    nb = rgb.shape[0]
    mean = rgb.mean(axis=1, keepdims=True)
    d = rgb - mean
    cov = np.einsum("nki,nkj->nij", d, d)
    axis = np.ones((nb, 3), dtype=np.float32)
    for _ in range(6):                               # power iteration for the main axis
        axis = np.einsum("nij,nj->ni", cov, axis)
        axis /= np.maximum(np.linalg.norm(axis, axis=1, keepdims=True), 1e-6)
    t = np.einsum("nki,ni->nk", d, axis)
    tmin, tmax = t.min(axis=1), t.max(axis=1)
    inset = (tmax - tmin) / 16.0
    e0 = mean[:, 0] + axis * (tmax - inset)[:, None]
    e1 = mean[:, 0] + axis * (tmin + inset)[:, None]
    c0, c1 = _to565(e0), _to565(e1)
    swap = c0 < c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    p0, p1 = _from565(c0), _from565(c1)
    pal = np.stack([p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3], axis=1)          # (nb, 4, 3)
    dist = ((rgb[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)                 # (nb, 16, 4)
    idx = dist.argmin(-1).astype(np.uint32)
    idx[c0 == c1] = 0
    bits = (idx << (2 * np.arange(16, dtype=np.uint32))).sum(axis=1, dtype=np.uint64).astype(np.uint32)
    out = np.zeros((nb, 8), dtype=np.uint8)
    out[:, 0:2] = c0.astype("<u2").view(np.uint8).reshape(nb, 2)
    out[:, 2:4] = c1.astype("<u2").view(np.uint8).reshape(nb, 2)
    out[:, 4:8] = bits.astype("<u4").view(np.uint8).reshape(nb, 4)
    return out


def _encode_alpha(a):
    """a: (nb, 16) 0..255 -> (nb, 8) uint8 BC3 alpha blocks (8-value mode)."""
    nb = a.shape[0]
    a0 = np.clip(np.rint(a.max(axis=1)), 0, 255).astype(np.int32)
    a1 = np.clip(np.rint(a.min(axis=1)), 0, 255).astype(np.int32)
    flat = a0 == a1
    a0f, a1f = a0.astype(np.float32), a1.astype(np.float32)
    pal = np.stack([a0f, a1f] + [((7 - i) * a0f + i * a1f) / 7 for i in range(1, 7)], axis=1)  # (nb, 8)
    pal = np.floor(pal + 0.5)
    idx = np.abs(a[:, :, None] - pal[:, None, :]).argmin(-1).astype(np.uint64)
    idx[flat] = 0
    bits = (idx << (3 * np.arange(16, dtype=np.uint64))).sum(axis=1, dtype=np.uint64)
    out = np.zeros((nb, 8), dtype=np.uint8)
    out[:, 0] = a0; out[:, 1] = a1
    out[:, 2:8] = bits.astype("<u8").view(np.uint8).reshape(nb, 8)[:, :6]
    return out


def encode_bc3(img):
    """img: (h, w, 4) floats 0..1, row 0 at the top. Returns the BC3 bytes of one mip level."""
    blocks, _, _ = _blocks(img)
    alpha = _encode_alpha(blocks[:, :, 3])
    colour = _encode_colour(blocks[:, :, :3])
    return np.concatenate([alpha, colour], axis=1).tobytes()


# ---------------------------------------------------------------- DDS file

def _header(width, height, mips, dx10_format=None):
    DDSD = 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | 0x80000       # caps height width pixelformat mipcount linearsize
    linear = max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * 16
    fourcc = b"DX10" if dx10_format is not None else b"DXT5"
    pf = struct.pack("<II4s5I", 32, 0x4, fourcc, 0, 0, 0, 0, 0)
    caps = 0x1000 | 0x8 | 0x400000                                  # texture, complex, mipmap
    h = struct.pack("<4s7I44s", b"DDS ", 124, DDSD, height, width, linear, 0, mips, b"\0" * 44)
    h += pf + struct.pack("<5I", caps, 0, 0, 0, 0)
    if dx10_format is not None:
        h += struct.pack("<5I", dx10_format, 3, 0, 1, 0)            # texture2d, array size 1
    return h


def write_dds_bc3(path, img, srgb=False, srgb_mips=None):
    """Write img ((h, w, 4) floats 0..1, top row first) as a BC3 DDS with a full mip chain.
    srgb=True writes a DX10 header with BC3_UNORM_SRGB (as CA's diffuse and specular maps);
    otherwise a plain DXT5 header (as CA's normal and mask maps)."""
    levels = mip_chain(img, linear_rgb=srgb if srgb_mips is None else srgb_mips)
    data = b"".join(encode_bc3(level) for level in levels)
    h, w = img.shape[:2]
    with open(path, "wb") as f:
        f.write(_header(w, h, len(levels), DXGI_BC3_UNORM_SRGB if srgb else None))
        f.write(data)
    return len(levels)
