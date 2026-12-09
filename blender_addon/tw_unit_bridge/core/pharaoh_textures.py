"""Write Pharaoh-style textures (diffuse / specular+gloss / normal / mask DDS) from a Blender material.

Pharaoh (Troy engine) uses a specular/gloss layout, checked by decoding CA's own files:
    _diffuse.dds   BC3 sRGB   RGB colour (metal parts dark)      A cut-out
    _specular.dds  BC3 sRGB   RGB shine colour                   A gloss (shiny = white)
    _normal.dds    DXT5       R 255, G = Y, B 0, A = X  (the same "orange" layout as Warhammer III)
    _mask.dds      DXT5       R, G, B where the faction colours go
Blender's Principled BSDF is metal/roughness, converted here the standard way:
    diffuse  = base colour x (1 - 0.7 x metallic)    (0.5.8: CA's metal keeps ~30% in its diffuse)
    specular = mix(4% grey, base colour, metallic)
    gloss    = 1 - roughness
The material is read directly, not baked. Each Principled input is evaluated through the node
types imports create: Image Texture, Mix, Math, Separate Color, Invert, RGB and Value (glTF's
metal/roughness split, its alpha cut-off, an FBX colour tint). Normal must be a tangent-space Normal
Map node fed by an Image Texture. Anything else falls back to the input's plain value, with a
warning naming the node.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import dds_bc3 as dds
from . import faction_colours   # round 10 (separate AI, factioncolours): grey under a marked material's mask

SUFFIXES = ("diffuse", "specular", "normal", "mask")
F0_DIELECTRIC = 0.04


@dataclass
class TextureResult:
    material: str
    files: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    size: int = 0


# ---------------------------------------------------------------- reading the node tree

def _image_pixels(image):
    """(h, w, 4) float32, top row first, as stored in the file (sRGB-encoded for 8-bit colour images)."""
    if image is None or (not image.has_data and not _try_load(image)):
        return None
    w, h = image.size
    if w == 0 or h == 0:
        return None
    ch = image.channels
    buf = np.empty(w * h * ch, dtype=np.float32)
    image.pixels.foreach_get(buf)
    px = buf.reshape(h, w, ch)[::-1]
    if ch < 4:
        full = np.ones((h, w, 4), dtype=np.float32)
        full[..., :ch] = px
        if ch == 1:
            full[..., 1] = full[..., 2] = px[..., 0]
        px = full
    return np.ascontiguousarray(px)


def _try_load(image):
    try:
        image.pixels[0]
    except Exception:
        return False
    return image.has_data


def _is_linear_data(image):
    return image.is_float or image.colorspace_settings.name in ("Non-Color", "Linear", "Linear Rec.709", "Raw")


LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


class _Unsupported(Exception):
    pass


class _Evaluator:
    """Evaluates the few node types imports create (Image Texture, Mix, Math, Separate Color, Invert,
    RGB, Value) into numpy arrays at one size. Colours are linear RGB, shape (n, n, 3) or (3,);
    values are (n, n) or a float. Anything else raises _Unsupported, naming the node."""

    MATH = {
        "ADD": lambda a, b: a + b, "SUBTRACT": lambda a, b: a - b, "MULTIPLY": lambda a, b: a * b,
        "DIVIDE": lambda a, b: np.divide(a, b, out=np.zeros(np.broadcast(a, b).shape, np.float32), where=np.asarray(b) != 0),
        "POWER": lambda a, b: np.power(np.maximum(a, 0), b), "MINIMUM": np.minimum, "MAXIMUM": np.maximum,
        "LESS_THAN": lambda a, b: (np.asarray(a) < b).astype(np.float32),
        "GREATER_THAN": lambda a, b: (np.asarray(a) > b).astype(np.float32),
        "ROUND": lambda a, b: np.floor(np.asarray(a) + 0.5), "ABSOLUTE": lambda a, b: np.abs(a),
    }
    BLEND = {
        "MIX": lambda a, b: b, "MULTIPLY": lambda a, b: a * b, "ADD": lambda a, b: a + b,
        "SUBTRACT": lambda a, b: a - b, "SCREEN": lambda a, b: 1 - (1 - a) * (1 - b),
        "DARKEN": np.minimum, "LIGHTEN": np.maximum,
    }

    def __init__(self, size):
        self.n = size
        self.cache = {}

    def image(self, node):
        key = node.name
        if key not in self.cache:
            if node.image is None:
                raise _Unsupported(f"the Image Texture node '{node.name}' has no image")
            px = _image_pixels(node.image)
            if px is None:
                raise _Unsupported(f"image '{node.image.name}' could not be read (missing file?)")
            px = dds.resize(px, self.n, self.n)
            rgb = px[..., :3] if _is_linear_data(node.image) else dds.srgb_to_linear(px[..., :3])
            self.cache[key] = (rgb, px[..., 3], px)
        return self.cache[key]

    def socket(self, sock, want):
        """Value of an input socket; want is 'colour' or 'value'."""
        if sock.is_linked and sock.links:
            link = sock.links[0]
            return self.convert(self.output(link.from_node, link.from_socket), want)
        v = sock.default_value
        if want == "colour":
            return np.array(v[:3], dtype=np.float32) if hasattr(v, "__len__") else np.full(3, float(v), np.float32)
        return float(v) if not hasattr(v, "__len__") else float(np.dot(np.array(v[:3], np.float32), LUMA))

    @staticmethod
    def convert(val, want):
        kind, arr = val
        if kind == want:
            return arr
        if want == "value":                     # colour -> value, as Blender does
            return np.tensordot(np.asarray(arr, np.float32), LUMA, axes=([-1], [0]))
        a = np.asarray(arr, np.float32)
        return np.repeat(a[..., None], 3, axis=-1) if a.ndim else np.full(3, float(a), np.float32)

    def output(self, node, out):
        t = node.type
        if t == "GROUP" and node.node_tree is not None and node.node_tree.name.startswith("TW Faction Preview"):
            return "colour", self.socket(node.inputs["Base"], "colour")   # v0.5.8: the viewport preview, not the texture
        if t == "TEX_IMAGE":
            if node.inputs["Vector"].is_linked:
                raise _Unsupported(f"image '{node.image.name if node.image else node.name}' has its own UV mapping nodes")
            rgb, alpha, _ = self.image(node)
            return ("value", alpha) if out.name == "Alpha" else ("colour", rgb)
        if t == "RGB":
            return "colour", np.array(out.default_value[:3], np.float32)
        if t == "VALUE":
            return "value", float(out.default_value)
        if t in ("SEPARATE_COLOR", "SEPRGB"):
            if t == "SEPARATE_COLOR" and node.mode != "RGB":
                raise _Unsupported(f"Separate Color node '{node.name}' is in {node.mode} mode")
            chan = {"Red": 0, "R": 0, "Green": 1, "G": 1, "Blue": 2, "B": 2}[out.name]
            c = self.socket(node.inputs[0], "colour")
            return "value", np.asarray(c)[..., chan]
        if t == "INVERT":
            f = self.socket(node.inputs["Fac"], "value"); c = self.socket(node.inputs["Color"], "colour")
            f = np.asarray(f)[..., None] if np.ndim(f) else f
            return "colour", c * (1 - f) + (1 - c) * f
        if t == "MATH":
            op = self.MATH.get(node.operation)
            if op is None:
                raise _Unsupported(f"Math node '{node.name}' uses {node.operation}")
            a = self.socket(node.inputs[0], "value"); b = self.socket(node.inputs[1], "value")
            r = np.asarray(op(a, b), np.float32)
            return "value", np.clip(r, 0, 1) if node.use_clamp else r
        if t in ("MIX", "MIX_RGB"):
            if t == "MIX":
                if node.data_type not in ("RGBA", "FLOAT"):
                    raise _Unsupported(f"Mix node '{node.name}' mixes {node.data_type}")
                kind = "colour" if node.data_type == "RGBA" else "value"
                suffix = "_Color" if kind == "colour" else "_Float"
                ins = {s.identifier: s for s in node.inputs}
                f_in, a_in, b_in = ins["Factor_Float"], ins["A" + suffix], ins["B" + suffix]
                blend = node.blend_type if kind == "colour" else "MIX"
                clamp = node.clamp_result if kind == "colour" else node.clamp_factor
            else:
                kind, f_in, a_in, b_in = "colour", node.inputs["Fac"], node.inputs["Color1"], node.inputs["Color2"]
                blend, clamp = node.blend_type, node.use_clamp
            fn = self.BLEND.get(blend)
            if fn is None:
                raise _Unsupported(f"Mix node '{node.name}' uses {blend}")
            f = np.clip(self.socket(f_in, "value"), 0, 1)
            a, b = self.socket(a_in, kind), self.socket(b_in, kind)
            if kind == "colour" and np.ndim(f):
                f = np.asarray(f)[..., None]
            r = a * (1 - f) + fn(a, b) * f
            return kind, np.clip(r, 0, 1) if clamp else r
        raise _Unsupported(f"a '{node.name}' node ({t.replace('_', ' ').title()})")


def _upstream_images(socket, seen=None):
    seen = set() if seen is None else seen
    found = []
    for link in socket.links if socket.is_linked else []:
        node = link.from_node
        if node.name in seen:
            continue
        seen.add(node.name)
        if node.type == "TEX_IMAGE" and node.image is not None:
            found.append(node.image)
        for s in node.inputs:
            found += _upstream_images(s, seen)
    return found


def principled_node(material):
    if not material or not material.use_nodes or not material.node_tree:
        return None
    nodes = material.node_tree.nodes
    outputs = [n for n in nodes if n.type == "OUTPUT_MATERIAL"]
    out = next((n for n in outputs if n.is_active_output), outputs[0] if outputs else None)
    if out and out.inputs["Surface"].is_linked:
        node = out.inputs["Surface"].links[0].from_node
        if node.type == "BSDF_PRINCIPLED":
            return node
    return next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)


# ---------------------------------------------------------------- conversion

def _pick_size(requested, sizes):
    if requested and requested > 0:
        return int(requested)
    if not sizes:
        return 512
    biggest = max(sizes)
    p = 1 << int(round(np.log2(max(biggest, 1))))
    return int(min(max(p, 256), 4096))


def convert_material(material, size=0, mask_image=None):
    """Returns ({suffix: (h, w, 4) float array}, warnings, size)."""
    bsdf = principled_node(material)
    if bsdf is None:
        raise ValueError(f"material '{material.name if material else None}' has no Principled BSDF node")
    inp = bsdf.inputs
    warnings = []
    sizes = []
    for name in ("Base Color", "Metallic", "Roughness", "Alpha", "Normal"):
        for img in _upstream_images(inp[name]):
            if img.size[0] and img.size[1]:
                sizes.append(max(img.size))
    if mask_image is not None and mask_image.size[0]:
        sizes.append(max(mask_image.size))
    n = _pick_size(size, sizes)
    ev = _Evaluator(n)

    def value(name, want, fallback):
        try:
            return ev.socket(inp[name], want)
        except _Unsupported as exc:
            warnings.append(f"{name}: {exc}, which the exporter cannot read; its plain value was used")
            return fallback(inp[name])

    base_rgb = value("Base Color", "colour", lambda s: np.array(s.default_value[:3], np.float32))
    m = value("Metallic", "value", lambda s: float(s.default_value))
    r = value("Roughness", "value", lambda s: float(s.default_value))
    a = value("Alpha", "value", lambda s: float(s.default_value))
    full = lambda x, ch=None: np.broadcast_to(np.asarray(x, np.float32), (n, n) if ch is None else (n, n, ch))
    base_rgb = full(base_rgb, 3)
    m, r, a = (np.clip(full(x), 0, 1) for x in (m, r, a))

    out = {}
    diffuse = np.empty((n, n, 4), np.float32)
    # metal keeps 30% of its colour in the diffuse, as CA's does (v0.5.8; measured on CA's khopesh guards' armour,
    # legs, bracelet and Sherden helmet: metal diffuse / specular 0.23-0.32), so it is not a black hole in shadow
    diffuse[..., :3] = dds.linear_to_srgb(base_rgb * (1.0 - 0.7 * m)[..., None])
    diffuse[..., 3] = a
    out["diffuse"] = diffuse

    spec = np.empty((n, n, 4), np.float32)
    spec[..., :3] = dds.linear_to_srgb(F0_DIELECTRIC * (1.0 - m)[..., None] + base_rgb * m[..., None])
    spec[..., 3] = 1.0 - r
    out["specular"] = spec

    normal = np.zeros((n, n, 4), np.float32)
    normal[..., 0] = 1.0
    normal[..., 1] = normal[..., 3] = 0.5
    sock = inp["Normal"]
    if sock.is_linked:
        node = sock.links[0].from_node
        inner = node.inputs["Color"].links[0].from_node if node.type == "NORMAL_MAP" and node.inputs["Color"].is_linked else None
        if node.type != "NORMAL_MAP" or node.space != "TANGENT" or inner is None or inner.type != "TEX_IMAGE":
            warnings.append(f"Normal: only a tangent-space Normal Map node fed by an Image Texture can be read "
                            f"(found '{node.name}'); the surface was left flat")
        else:
            try:
                px = ev.image(inner)[2]                        # raw stored values, as normal maps are data
                strength = 1.0 if node.inputs["Strength"].is_linked else float(node.inputs["Strength"].default_value)
                normal[..., 1] = np.clip(0.5 + (px[..., 1] - 0.5) * strength, 0, 1)
                normal[..., 3] = np.clip(0.5 + (px[..., 0] - 0.5) * strength, 0, 1)
            except _Unsupported as exc:
                warnings.append(f"Normal: {exc}; the surface was left flat")
    out["normal"] = normal

    mask = np.zeros((n, n, 4), np.float32)
    if mask_image is not None:
        px = _image_pixels(mask_image)
        if px is None:
            warnings.append(f"Faction mask: image '{mask_image.name}' could not be read")
        else:
            mask[..., :3] = dds.resize(px, n, n)[..., :3]
    out["mask"] = mask
    return out, warnings, n


def _safe(name):
    keep = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in name.lower())
    return keep.strip("_") or "material"


PARTS_FORMAT = "tw_unit_bridge pharaoh parts 1"

# Added by a separate AI (v0.5.7): Pharaoh texture nodes. An Image Texture node named (or labelled) one of these in a
# material is that texture as it is, instead of one worked out from the Principled BSDF: CA's own textures on parts
# imported as a starting mesh, a faction mask painted for this material. An unchanged .dds on disk is copied byte for
# byte (CA's compression and size kept); a painted or other image is written from its pixels.
TW_NODES = {"diffuse": "tw diffuse", "specular": "tw specular", "normal": "tw normal", "mask": "tw mask"}


def texture_nodes(material) -> dict:
    """{suffix: image} of the material's Pharaoh texture nodes."""
    out = {}
    if material is None or not material.use_nodes or material.node_tree is None:
        return out
    for node in material.node_tree.nodes:
        if node.type != "TEX_IMAGE" or node.image is None:
            continue
        for suffix, name in TW_NODES.items():
            if name in (node.name.strip().lower(), node.label.strip().lower()):
                out.setdefault(suffix, node.image)
    return out


def _raw_dds(image):
    """The image's .dds file, if it is one, unchanged since it was loaded."""
    try:
        import bpy
        path = Path(bpy.path.abspath(image.filepath_raw or image.filepath)) if image.source == "FILE" else None
    except Exception:
        return None
    if path is None or path.suffix.lower() != ".dds" or not path.is_file() or image.is_dirty:
        return None
    data = path.read_bytes()
    return data if data[:4] == b"DDS " else None


def used_materials(obj):
    """An object's materials in the order glTF export makes its primitives (and AssetEditor its parts):
    material slot order, unused slots skipped (checked on Blender 4.2 and 5.3's glTF exporter)."""
    used = {p.material_index for p in obj.data.polygons} if obj.data.polygons else set()
    return [s.material for i, s in enumerate(obj.material_slots) if i in used and s.material]


def export_pharaoh_textures(objects, out_dir, stem, size=0, mask_image=None):
    """Write the four Pharaoh DDS files for each material the mesh objects use, and <stem>_parts.json,
    which says which texture set each object's parts wear (the unit editor matches it to the model's
    part names). One material: <stem>_<suffix>.dds; several: <stem>_<material>_<suffix>.dds.
    Returns (list of TextureResult, manifest path)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    per_object = [(o, used_materials(o)) for o in objects]
    materials = []
    for _, mats in per_object:
        for m in mats:
            if m not in materials:
                materials.append(m)
    if not materials:
        raise ValueError("the selected meshes use no materials")
    single = len(materials) == 1
    prefixes, used_prefix = {}, set()
    for mat in materials:
        prefix = stem if single else f"{stem}_{_safe(mat.name)}"
        n = 2
        while prefix in used_prefix:
            prefix = f"{stem}_{_safe(mat.name)}_{n}"; n += 1
        used_prefix.add(prefix)
        prefixes[mat.name] = prefix
    results = []
    for mat in materials:
        maps, warnings, n = convert_material(mat, size=size, mask_image=mask_image)
        res = TextureResult(material=mat.name, warnings=warnings, size=n)
        given = texture_nodes(mat)                                     # v0.5.7: Pharaoh texture nodes win
        maps = faction_colours.export_hook(mat, maps, given, mask_image)   # round 10 (separate AI, factioncolours)
        for suffix in SUFFIXES:
            path = out_dir / f"{prefixes[mat.name]}_{suffix}.dds"
            img = given.get(suffix)
            raw = _raw_dds(img) if img is not None else None
            if raw is not None:
                path.write_bytes(raw)
            elif img is not None:
                px = _image_pixels(img)
                if px is None:
                    res.warnings.append(f"{suffix}: the image '{img.name}' in the node '{TW_NODES[suffix].title()}' "
                                        f"could not be read; worked out from the material instead")
                    px = maps[suffix]
                dds.write_dds_bc3(str(path), np.ascontiguousarray(px, np.float32),
                                  srgb=suffix in ("diffuse", "specular"))
            else:
                dds.write_dds_bc3(str(path), maps[suffix], srgb=suffix in ("diffuse", "specular"))
            res.files.append(path)
        results.append(res)
    manifest = {"format": PARTS_FORMAT, "stem": stem,
                "parts": [{"object": o.name, "materials": [m.name for m in mats], "sets": [prefixes[m.name] for m in mats]}
                          for o, mats in per_object if mats],
                # v0.5.7: sets whose material is marked as skin (CA's skin material: blood, mud, face paint)
                "skin": sorted({prefixes[m.name] for m in materials if m.get("tw_skin")})}
    mpath = out_dir / f"{stem}_parts.json"
    mpath.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return results, mpath
