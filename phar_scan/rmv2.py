"""Read and write Total War .rigid_model_v2 (RMV2) files, version 7 as Pharaoh uses.

Written 7 Dec 2026 by a separate AI (Claude, from the Unit Bridge add-on chat), not by this toolkit's author; the same
file as the Unit Bridge add-on's core/rmv2.py (0.5.4). Used by unit_art.py for the far-away stand-in model. Pure Python (numpy for vertices), so it also runs
outside Blender. The layout follows AssetEditor's RigidModel code and was checked by reading CA's Pharaoh models and
writing them back byte for byte (tests in the add-on chat).

File:   header (140 bytes) | one LOD header per LOD (28 bytes in v7) | the parts of LOD 0, then LOD 1, ...
Part:   common header (80) | material block | vertices | indices (u16) | tail (rare)
Weighted material block: fixed struct (860) | attachment points (84 each) | textures (260 each) |
        string params (i32 index, u16 length, utf-8) | float params (i32, f32) | int params (i32, i32) |
        vec4 params (i32, 4 x f32) | anything left before the vertices, kept as read
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

import numpy as np

FILE_HEADER = struct.Struct("<4sII128s")                 # magic, version, lod count, skeleton
LOD_HEADER_V7 = struct.Struct("<IIIIfIB3s")              # parts, vertex bytes, index bytes, first part, distance, level, quality, pad
COMMON_HEADER = struct.Struct("<HHIIIII6f12s10s10s")     # type, flags, size, v-offset, v-count, i-offset, i-count, bbox, shader, ?, 0
MATERIAL_STRUCT = struct.Struct("<H32s256s256s2s156siiIIIIII124s")
ATTACHMENT = struct.Struct("<32s48si")
TEXTURE = struct.Struct("<i256s")

# texture slots of the weighted material (AssetEditor's TextureType)
TEX_DIFFUSE, TEX_NORMAL, TEX_MASK, TEX_SPECULAR, TEX_GLOSS = 0, 1, 3, 11, 12
VERTEX_STATIC, VERTEX_WEIGHTED2, VERTEX_WEIGHTED4 = 0, 3, 4
MATERIAL_WEIGHTED = 65

# 4-weight vertex (32 bytes): position half4 (w = 0), bone index x4, weight x4 (unorm), normal byte4, uv half2,
# bitangent byte4, tangent byte4. 2-weight vertex (28 bytes): bone index x2, weight x2.
VERTEX_DTYPES = {
    VERTEX_WEIGHTED4: np.dtype([("pos", "<f2", 4), ("bone", "u1", 4), ("weight", "u1", 4), ("normal", "u1", 4),
                                ("uv", "<f2", 2), ("bitangent", "u1", 4), ("tangent", "u1", 4)]),
    VERTEX_WEIGHTED2: np.dtype([("pos", "<f2", 4), ("bone", "u1", 2), ("weight", "u1", 2), ("normal", "u1", 4),
                                ("uv", "<f2", 2), ("bitangent", "u1", 4), ("tangent", "u1", 4)]),
}


def _cstr(b: bytes) -> str:
    return b.split(b"\0", 1)[0].decode("utf-8", "replace")


def _fixed(s: str, n: int) -> bytes:
    raw = s.encode("utf-8")
    if len(raw) >= n:
        raise ValueError(f"'{s}' is longer than the {n - 1} bytes this field holds")
    return raw + b"\0" * (n - len(raw))


@dataclass
class Material:
    vertex_type: int = VERTEX_WEIGHTED4
    name: str = ""
    texture_dir: str = ""
    filters: str = ""
    padding: bytes = b"\0\0"
    transform: bytes = b""                 # 156 bytes: pivot + three 3x4 matrices
    matrix_index: int = -1
    parent_matrix_index: int = -1
    attachments: list = field(default_factory=list)   # (name, 48-byte matrix, bone index)
    textures: list = field(default_factory=list)      # (slot, path)
    strings: list = field(default_factory=list)       # (index, value)
    floats: list = field(default_factory=list)
    ints: list = field(default_factory=list)
    vec4s: list = field(default_factory=list)          # (index, (x, y, z, w))
    tail_pad: bytes = b"\0" * 124
    extra: bytes = b""                                 # bytes after the parameters, kept as read

    @staticmethod
    def identity_transform() -> bytes:
        rows = [(1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0)]
        m = b"".join(struct.pack("<4f", *r) for r in rows)
        return struct.pack("<3f", 0, 0, 0) + m * 3

    @classmethod
    def read(cls, data: bytes, off: int, end: int) -> "Material":
        f = MATERIAL_STRUCT.unpack_from(data, off)
        m = cls(vertex_type=f[0], name=_cstr(f[1]), texture_dir=_cstr(f[2]), filters=_cstr(f[3]), padding=f[4],
                transform=f[5], matrix_index=f[6], parent_matrix_index=f[7], tail_pad=f[14])
        n_att, n_tex, n_str, n_flt, n_int, n_v4 = f[8:14]
        p = off + MATERIAL_STRUCT.size
        m._raw_names = (f[1], f[2], f[3])
        for _ in range(n_att):
            name, mat, bone = ATTACHMENT.unpack_from(data, p); p += ATTACHMENT.size
            m.attachments.append((name, mat, bone))
        for _ in range(n_tex):
            slot, path = TEXTURE.unpack_from(data, p); p += TEXTURE.size
            m.textures.append((slot, path))
        for _ in range(n_str):
            idx, n = struct.unpack_from("<iH", data, p); p += 6
            m.strings.append((idx, data[p:p + n].decode("utf-8"))); p += n
        for _ in range(n_flt):
            m.floats.append(struct.unpack_from("<if", data, p)); p += 8
        for _ in range(n_int):
            m.ints.append(struct.unpack_from("<ii", data, p)); p += 8
        for _ in range(n_v4):
            idx, *v = struct.unpack_from("<i4f", data, p); p += 20
            m.vec4s.append((idx, tuple(v)))
        m.extra = data[p:end]
        return m

    def texture(self, slot: int) -> str:
        return next((_cstr(p) if isinstance(p, bytes) else p for s, p in self.textures if s == slot), "")

    def write(self) -> bytes:
        names = getattr(self, "_raw_names", None)
        if names and (_cstr(names[0]), _cstr(names[1]), _cstr(names[2])) == (self.name, self.texture_dir, self.filters):
            name_b, dir_b, filt_b = names        # as read, stray bytes after the terminator included
        else:
            name_b, dir_b, filt_b = _fixed(self.name, 32), _fixed(self.texture_dir, 256), _fixed(self.filters, 256)
        out = [MATERIAL_STRUCT.pack(self.vertex_type, name_b, dir_b, filt_b, self.padding,
                                    self.transform or self.identity_transform(), self.matrix_index,
                                    self.parent_matrix_index, len(self.attachments), len(self.textures),
                                    len(self.strings), len(self.floats), len(self.ints), len(self.vec4s), self.tail_pad)]
        for name, mat, bone in self.attachments:
            out.append(ATTACHMENT.pack(name if isinstance(name, bytes) else _fixed(name, 32), mat, bone))
        for slot, path in self.textures:
            out.append(TEXTURE.pack(slot, path if isinstance(path, bytes) else _fixed(path, 256)))
        for idx, s in self.strings:
            raw = s.encode("utf-8")
            out.append(struct.pack("<iH", idx, len(raw)) + raw)
        for idx, v in self.floats:
            out.append(struct.pack("<if", idx, v))
        for idx, v in self.ints:
            out.append(struct.pack("<ii", idx, v))
        for idx, v in self.vec4s:
            out.append(struct.pack("<i4f", idx, *v))
        out.append(self.extra)
        return b"".join(out)


@dataclass
class Part:
    material_type: int = MATERIAL_WEIGHTED
    flags: int = 0
    bbox: tuple = (0.0,) * 6
    shader_name: bytes = b"default_dry\0"
    shader_unknown: bytes = b"\0" * 10
    shader_zero: bytes = b"\0" * 10
    material: Material = field(default_factory=Material)
    vertices: np.ndarray | None = None      # structured array of VERTEX_DTYPES[material.vertex_type]
    raw_vertices: bytes = b""               # used when the layout is not one of VERTEX_DTYPES
    vertex_count: int = 0
    indices: np.ndarray = field(default_factory=lambda: np.zeros(0, "<u2"))
    tail: bytes = b""

    def vertex_bytes(self) -> bytes:
        return self.vertices.tobytes() if self.vertices is not None else self.raw_vertices

    def write(self) -> bytes:
        mat = self.material.write()
        vb = self.vertex_bytes()
        ib = np.asarray(self.indices, "<u2").tobytes()
        v_off = COMMON_HEADER.size + len(mat)
        i_off = v_off + len(vb)
        size = i_off + len(ib) + len(self.tail)
        n_v = len(self.vertices) if self.vertices is not None else self.vertex_count
        head = COMMON_HEADER.pack(self.material_type, self.flags, size, v_off, n_v, i_off, len(self.indices),
                                  *self.bbox, self.shader_name, self.shader_unknown, self.shader_zero)
        return head + mat + vb + ib + self.tail


@dataclass
class Lod:
    distance: float
    level: int
    quality: int = 0
    pad: bytes = b"\x7d\x88\xae"            # what AssetEditor writes; CA's files hold stale bytes here
    parts: list = field(default_factory=list)
    declared_sizes: tuple | None = None     # (vertex bytes, index bytes) as read; None = compute


@dataclass
class Model:
    version: int = 7
    skeleton: str = ""
    lods: list = field(default_factory=list)
    skeleton_raw: bytes | None = None


def read(data: bytes) -> Model:
    magic, version, n_lods, skel = FILE_HEADER.unpack_from(data, 0)
    if magic != b"RMV2":
        raise ValueError("not an RMV2 file")
    if version != 7:
        raise ValueError(f"RMV2 version {version}: only version 7 (Pharaoh's) is handled here")
    model = Model(version=version, skeleton=_cstr(skel), skeleton_raw=skel)
    for i in range(n_lods):
        n_parts, v_size, i_size, first, dist, level, quality, pad = LOD_HEADER_V7.unpack_from(data, FILE_HEADER.size + LOD_HEADER_V7.size * i)
        lod = Lod(distance=dist, level=level, quality=quality, pad=pad, declared_sizes=(v_size, i_size))
        p = first
        for _ in range(n_parts):
            (mtype, flags, size, v_off, v_count, i_off, i_count, *rest) = COMMON_HEADER.unpack_from(data, p)
            bbox, shader, unk, zero = tuple(rest[:6]), rest[6], rest[7], rest[8]
            mat = Material.read(data, p + COMMON_HEADER.size, p + v_off)
            dtype = VERTEX_DTYPES.get(mat.vertex_type)
            vbytes = data[p + v_off:p + i_off]
            part = Part(material_type=mtype, flags=flags, bbox=bbox, shader_name=shader, shader_unknown=unk,
                        shader_zero=zero, material=mat, vertex_count=v_count,
                        indices=np.frombuffer(data, "<u2", i_count, p + i_off).copy(),
                        tail=data[p + i_off + 2 * i_count:p + size])
            if dtype is not None and v_count and len(vbytes) == dtype.itemsize * v_count:
                part.vertices = np.frombuffer(vbytes, dtype).copy()
            else:
                part.raw_vertices = vbytes
            lod.parts.append(part)
            p += size
        model.lods.append(lod)
    return model


def write(model: Model) -> bytes:
    head_size = FILE_HEADER.size + LOD_HEADER_V7.size * len(model.lods)
    bodies, lod_heads, offset = [], [], head_size
    for lod in model.lods:
        blobs = [p.write() for p in lod.parts]
        v_size = sum(len(p.vertex_bytes()) for p in lod.parts)
        i_size = sum(2 * len(p.indices) for p in lod.parts)
        if lod.declared_sizes is not None:
            v_size, i_size = lod.declared_sizes
        lod_heads.append(LOD_HEADER_V7.pack(len(lod.parts), v_size, i_size, offset, lod.distance, lod.level,
                                            lod.quality, lod.pad))
        bodies.extend(blobs)
        offset += sum(len(b) for b in blobs)
    skel = model.skeleton_raw if model.skeleton_raw is not None and _cstr(model.skeleton_raw) == model.skeleton \
        else _fixed(model.skeleton, 128)
    return FILE_HEADER.pack(b"RMV2", model.version, len(model.lods), skel) + b"".join(lod_heads) + b"".join(bodies)


# ---------------------------------------------------------------- vertex packing helpers

def pack_unit(v: np.ndarray) -> np.ndarray:
    """Unit vectors (n, 3) -> bytes (n, 4) the way CA stores normals: (x + 1) / 2 * 255, w = 0."""
    out = np.zeros((len(v), 4), "u1")
    out[:, :3] = np.clip(np.rint((np.asarray(v) + 1.0) * 127.5), 0, 255)
    return out


def unpack_unit(b: np.ndarray) -> np.ndarray:
    return b[:, :3].astype(np.float32) / 127.5 - 1.0


def weights(v: np.ndarray) -> np.ndarray:
    """Each vertex's bone weights as the game reads them, (n, k) floats summing to 1 (k = 2 or 4, same order as
    v["bone"]). Added by a separate AI (round 7, builder "realdata"; docs/designs/realdata.md).

    weighted2 (2 bones): only the FIRST weight byte counts; the second weight is 255 minus it. Measured on six of CA's
    Pharaoh chariots: blended vertices read e.g. bones (2, 25), bytes (127, 0) on five chariots and (191, 255) on the
    Hittite one, whose unblended vertices also carry 255 in the second byte; only "second = 255 - first" makes all of
    them sane. A file whose two bytes already sum to 255 (the add-on's own export) reads the same either way.
    weighted4 (4 bones): the four bytes, made to sum to 1 (CA's horses sum to 254-255)."""
    w = np.asarray(v["weight"]).astype(np.float64) / 255.0
    if w.ndim == 2 and w.shape[1] == 2:
        return np.stack([w[:, 0], 1.0 - w[:, 0]], axis=1)
    s = w.sum(axis=1, keepdims=True)
    return np.where(s > 0, w / np.maximum(s, 1e-9), w)
