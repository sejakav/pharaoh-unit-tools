"""The Pharaoh look pass: faction colours painted in Blender, normal maps baked from a detailed mesh, and a report that
compares a unit's textures with CA's own.

Added by a separate AI (Claude) in v0.5.8, not the add-on's original author.

Faction colours. The game tints a part where its _mask texture is red, green or blue with the faction's primary,
secondary and tertiary colour: colour = mix(colour, colour x faction colour, mask channel) (the unit editor's card
renderer does the same). setup_faction_paint() gives each material an Image Texture node "TW Mask" (the add-on exports
it as that material's mask, pharaoh_textures.TW_NODES) and makes it the image Texture Paint paints on. The preview is a
node group "TW Faction Preview" put in front of the Base Color; the exporter reads straight through it.

The report's ranges were measured on 7 Dec 2026 from CA's own Pharaoh soldier textures (copied read-only by the unit
editor's "Copy parts for Blender"): the generic Egyptian body, wig, legs and bracelet, the Royal Khopesh Guards' armour,
a Sherden bronze helmet and leather armour, and Troy boots. Linear luminance of the pixels each model's UVs cover:
  diffuse median 0.009 (wig) .. 0.075 (skin); 90th percentile at most 0.28 (the khopesh guards' linen)
  specular of non-metal 0.039 .. 0.053 (the 4% grey); of metal (specular over 0.10) median 0.11 .. 0.22
  gloss (specular alpha) 90th percentile at most 0.63; normal-map tilt median 0.09 .. 0.33
  faction mask on 2% (khopesh guards' armour) .. 17% (Sherden leather) of an armour; none on bodies, hair, legs
  texture detail 625 (Troy boots) .. 2,920 (bracelet) pixels per metre; body 914, armour 680-840, helmets 1,590-1,870
Eight textures: a guide to CA's style, not a rule. The report says "outside CA's range", never "wrong".
"""
from __future__ import annotations

import math

import bpy
import numpy as np

from . import dds_bc3 as dds
from . import pharaoh_textures as pt

PREVIEW_GROUP = "TW Faction Preview"
DEFAULT_FACTION = ((0.40, 0.025, 0.02), (0.70, 0.60, 0.36), (0.012, 0.045, 0.20))   # the card renderer's (linear)
PAINT = {"PRIMARY": (1.0, 0.0, 0.0), "SECONDARY": (0.0, 1.0, 0.0), "TERTIARY": (0.0, 0.0, 1.0), "ERASE": (0.0, 0.0, 0.0)}

CA = {   # see the module docstring
    "diffuse_median": (0.009, 0.075), "diffuse_p90_max": 0.28,
    "spec_dielectric": (0.039, 0.053), "spec_metal": (0.11, 0.22),
    "gloss_p90_max": 0.63, "normal_median": (0.09, 0.33),
    "mask_share_armour": (0.02, 0.17), "px_per_m": (625, 2920),
}
SLOT_TRIANGLES = {"Body": 6800, "Helm": 4900, "Armor": 8200, "Boots": 1100, "Bracelet": 1600, "Amulet": 1600, "Beard": 1600}


# ---------------------------------------------------------------- faction colours

def preview_group(colours=None):
    """The shared node group: Base, Mask in; Color out = Base tinted by the three faction colours where Mask says."""
    g = bpy.data.node_groups.get(PREVIEW_GROUP)
    if g is None:
        g = bpy.data.node_groups.new(PREVIEW_GROUP, "ShaderNodeTree")
        g.interface.new_socket("Base", in_out="INPUT", socket_type="NodeSocketColor")
        g.interface.new_socket("Mask", in_out="INPUT", socket_type="NodeSocketColor")
        g.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
        nodes, links = g.nodes, g.links
        gi = nodes.new("NodeGroupInput"); go = nodes.new("NodeGroupOutput")
        sep = nodes.new("ShaderNodeSeparateColor")
        links.new(gi.outputs["Mask"], sep.inputs["Color"])
        colour = gi.outputs["Base"]
        for k in range(3):
            rgb = nodes.new("ShaderNodeRGB"); rgb.name = f"faction_{k}"
            mul = nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"
            mul.inputs["Factor"].default_value = 1.0
            links.new(colour, mul.inputs["A"]); links.new(rgb.outputs["Color"], mul.inputs["B"])
            mix = nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"
            links.new(sep.outputs[k], mix.inputs["Factor"])
            links.new(colour, mix.inputs["A"]); links.new(mul.outputs["Result"], mix.inputs["B"])
            colour = mix.outputs["Result"]
        links.new(colour, go.inputs["Color"])
    for k, c in enumerate(colours or DEFAULT_FACTION):
        n = g.nodes.get(f"faction_{k}")
        if n is not None:
            n.outputs["Color"].default_value = (*c, 1.0)
    return g


def _bsdf_and_mask(mat):
    bsdf = pt.principled_node(mat)
    mask = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"
                 and pt.TW_NODES["mask"] in (n.name.strip().lower(), n.label.strip().lower())), None)
    return bsdf, mask


def setup_faction_paint(obj, size=1024) -> list[str]:
    """A "TW Mask" image in each material of obj (made black if missing), the active paint image. Returns notes."""
    notes = []
    for slot in obj.material_slots:
        mat = slot.material
        if mat is None or not mat.use_nodes:
            continue
        bsdf, mask = _bsdf_and_mask(mat)
        if bsdf is None:
            notes.append(f"{mat.name}: no Principled BSDF, left alone")
            continue
        if mask is None:
            imgs = [i for i in pt._upstream_images(bsdf.inputs["Base Color"]) if i.size[0]]
            w, h = (tuple(imgs[0].size) if imgs else (size, size))
            img = bpy.data.images.new(f"{mat.name}_mask", w, h, alpha=False)
            img.colorspace_settings.name = "Non-Color"     # before any pixels are set
            img.generated_color = (0, 0, 0, 1)
            mask = mat.node_tree.nodes.new("ShaderNodeTexImage")
            mask.name = mask.label = "TW Mask"
            mask.image = img
            mask.location = (bsdf.location.x - 900, bsdf.location.y - 600)
            notes.append(f"{mat.name}: new {w}x{h} mask")
        elif mask.image is not None:
            mask.image.colorspace_settings.name = "Non-Color"
        mat.node_tree.nodes.active = mask
    return notes


def set_preview(obj, on: bool, colours=None) -> int:
    """Put the preview group in front of each material's Base Color (on) or take it out (off). Returns materials changed."""
    g = preview_group(colours)
    changed = 0
    for slot in obj.material_slots:
        mat = slot.material
        if mat is None or not mat.use_nodes:
            continue
        bsdf, mask = _bsdf_and_mask(mat)
        if bsdf is None:
            continue
        nt = mat.node_tree
        base_in = bsdf.inputs["Base Color"]
        node = next((n for n in nt.nodes if n.type == "GROUP" and n.node_tree is g), None)
        if on and node is None and mask is not None:
            node = nt.nodes.new("ShaderNodeGroup"); node.node_tree = g; node.name = node.label = PREVIEW_GROUP
            node.location = (bsdf.location.x - 250, bsdf.location.y + 200)
            if base_in.is_linked:
                nt.links.new(base_in.links[0].from_socket, node.inputs["Base"])
            else:
                node.inputs["Base"].default_value = base_in.default_value
            nt.links.new(mask.outputs["Color"], node.inputs["Mask"])
            nt.links.new(node.outputs["Color"], base_in)
            changed += 1
        elif not on and node is not None:
            src = node.inputs["Base"].links[0].from_socket if node.inputs["Base"].is_linked else None
            if src is not None:
                nt.links.new(src, base_in)
            else:
                base_in.default_value = node.inputs["Base"].default_value
            nt.nodes.remove(node)
            changed += 1
    return changed


def set_brush_colour(context, rgb) -> bool:
    """The Texture Paint brush colour (unified or the brush's own; the API moved between Blender versions)."""
    ts = context.tool_settings
    done = False
    for holder in (getattr(ts, "unified_paint_settings", None), getattr(ts.image_paint, "unified_paint_settings", None),
                   getattr(ts.image_paint, "brush", None)):
        if holder is not None and hasattr(holder, "color"):
            try:
                holder.color = rgb
                done = True
            except (AttributeError, TypeError):
                pass
    return done


# ---------------------------------------------------------------- normal maps

def bake_normals(context, low, highs, size=1024, distance=0.02) -> list[str]:
    """Bake the high meshes' surface into a tangent-space normal map per material of `low` (Cycles, selected to
    active), and wire it into a Normal Map node on the Base BSDF, which the exporter reads. Returns notes."""
    scene = context.scene
    old_engine, old_samples = scene.render.engine, getattr(scene.cycles, "samples", None)
    notes, made = [], []
    try:
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 1
        b = scene.render.bake
        b.use_selected_to_active, b.cage_extrusion, b.max_ray_distance = True, distance, distance * 2
        b.normal_space = "TANGENT"
        b.use_clear, b.margin = True, 8
        for slot in low.material_slots:
            mat = slot.material
            if mat is None or not mat.use_nodes or pt.principled_node(mat) is None:
                continue
            img = bpy.data.images.new(f"{mat.name}_normal_baked", size, size, alpha=False, float_buffer=False)
            img.colorspace_settings.name = "Non-Color"
            img.generated_color = (0.5, 0.5, 1.0, 1.0)
            node = mat.node_tree.nodes.new("ShaderNodeTexImage")
            node.image = img
            node.name = node.label = "TW Baked Normal"
            mat.node_tree.nodes.active = node
            made.append((mat, node))
        if not made:
            return ["the game mesh has no material with a Principled BSDF to bake into"]
        bpy.ops.object.select_all(action="DESELECT")
        for h in highs:
            h.select_set(True)
        low.select_set(True)
        context.view_layer.objects.active = low
        bpy.ops.object.bake(type="NORMAL")
        for mat, node in made:
            nt = mat.node_tree
            bsdf = pt.principled_node(mat)
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.space = "TANGENT"
            nm.location = (bsdf.location.x - 250, bsdf.location.y - 400)
            node.location = (nm.location.x - 300, nm.location.y)
            nt.links.new(node.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
            for n in nt.nodes:          # a Pharaoh texture node "TW Normal" would win over the baked map
                if n.type == "TEX_IMAGE" and pt.TW_NODES["normal"] in (n.name.strip().lower(), n.label.strip().lower()):
                    n.name = n.label = "CA normal (replaced by the baked one)"
                    notes.append(f"{mat.name}: CA's normal map set aside for the baked one")
            node.image.pack()
            notes.append(f"{mat.name}: baked {size}x{size} into '{node.image.name}' (packed in the .blend)")
    finally:
        scene.render.engine = old_engine
        if old_samples is not None:
            scene.cycles.samples = old_samples
    return notes


# ---------------------------------------------------------------- the report

def _coverage(obj, mat_index, n=256):
    """Which pixels of an n x n texture the object's faces with this material cover, and its UV and 3D areas."""
    me = obj.data
    me.calc_loop_triangles()
    uv = me.uv_layers.active.data if me.uv_layers.active else None
    cov = np.zeros((n, n), bool)
    a3 = auv = 0.0
    if uv is None:
        return cov, 0.0, 0.0
    ys, xs = np.mgrid[0:n, 0:n]
    px, py = (xs + 0.5) / n, 1.0 - (ys + 0.5) / n
    mw = obj.matrix_world
    for t in me.loop_triangles:
        if t.material_index != mat_index:
            continue
        p = [mw @ me.vertices[i].co for i in t.vertices]
        a3 += ((p[1] - p[0]).cross(p[2] - p[0])).length / 2
        q = np.array([tuple(uv[li].uv) for li in t.loops], np.float64)
        d = (q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (q[1, 1] - q[0, 1])
        auv += abs(d) / 2
        if abs(d) < 1e-12:
            continue
        x0, x1 = int(max(0, np.floor(q[:, 0].min() * n))), int(min(n, np.ceil(q[:, 0].max() * n) + 1))
        y0, y1 = int(max(0, np.floor((1 - q[:, 1].max()) * n))), int(min(n, np.ceil((1 - q[:, 1].min()) * n) + 1))
        if x0 >= x1 or y0 >= y1:
            continue
        sx, sy = px[y0:y1, x0:x1], py[y0:y1, x0:x1]
        l1 = ((sx - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (sy - q[0, 1])) / d
        l2 = ((q[1, 0] - q[0, 0]) * (sy - q[0, 1]) - (sx - q[0, 0]) * (q[1, 1] - q[0, 1])) / d
        cov[y0:y1, x0:x1] |= (l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1)
    return cov, a3, auv


def _small(arr, n=256):
    return dds.resize(np.ascontiguousarray(arr, np.float32), n, n)


def _maps_for_report(mat, size):
    """The four textures as the exporter would write them (Pharaoh texture nodes as they are), sRGB-encoded where
    the files are, at `size`; and the full size each file would have. ({suffix: array}, {suffix: (w, h)}, notes)."""
    maps, warnings, n = pt.convert_material(mat, size=size)
    sizes = {k: (n, n) for k in maps}
    notes = list(warnings)
    for suffix, img in pt.texture_nodes(mat).items():
        sizes[suffix] = tuple(img.size)
        if pt._raw_dds(img) is not None:          # CA's own file, unchanged: nothing to compare (and Blender reads
            maps.pop(suffix, None)                # the alpha of CA's normal maps wrongly)
            notes.append(f"{suffix}: CA's own texture, unchanged")
            continue
        px = pt._image_pixels(img)
        if px is None:
            notes.append(f"{suffix}: CA's texture, which Blender cannot decode here, was left out of the numbers")
            maps.pop(suffix, None)
        else:
            maps[suffix] = px
    return maps, sizes, notes


def _pct(a, p):
    return float(np.percentile(a, p)) if a.size else float("nan")


def report(objects, export_size=0) -> list[dict]:
    """One row per (object, material): measured numbers and flags against CA's ranges."""
    rows = []
    lum = lambda rgb: rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722
    for obj in objects:
        if obj.type != "MESH":
            continue
        slot = getattr(getattr(obj, "tw_part", None), "slot", "NONE")
        used = sorted({p.material_index for p in obj.data.polygons})
        tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
        limit = SLOT_TRIANGLES.get(slot)
        obj_flags = []
        if limit and tris > limit * 1.15:
            obj_flags.append(f"{tris:,} triangles; CA's {slot.lower()} parts have about {limit:,}")
        for mi in used:
            mat = obj.material_slots[mi].material if mi < len(obj.material_slots) else None
            if mat is None or pt.principled_node(mat) is None:
                continue
            maps, sizes, notes = _maps_for_report(mat, export_size)
            cov, a3, auv = _coverage(obj, mi)
            r = {"object": obj.name, "material": mat.name, "slot": slot, "triangles": tris, "flags": list(obj_flags),
                 "notes": notes}
            obj_flags = []
            if not cov.any():
                r["flags"].append("no UVs for this material's faces")
                rows.append(r)
                continue
            w, h = sizes.get("diffuse", (0, 0))
            r["size"] = (w, h)
            r["px_per_m"] = math.sqrt(auv * w * h / a3) if a3 > 0 else 0.0
            metal = None
            if "specular" in maps:
                s = _small(maps["specular"])
                sl = lum(dds.srgb_to_linear(s[..., :3]))[cov]
                metal = sl > 0.10
                r["metal_share"] = float(metal.mean())
                r["spec_dielectric"] = _pct(sl[~metal], 50) if (~metal).any() else None
                r["spec_metal"] = _pct(sl[metal], 50) if metal.any() else None
                g = s[..., 3][cov]
                r["gloss"] = (_pct(g, 10), _pct(g, 50), _pct(g, 90))
            if "diffuse" in maps:       # over the non-metal pixels: CA's metal has a dark diffuse by design
                d = dds.srgb_to_linear(_small(maps["diffuse"])[..., :3])
                dl = lum(d)[cov]
                if metal is not None and (~metal).sum() > 20:
                    dl = dl[~metal]
                r["diffuse"] = (_pct(dl, 10), _pct(dl, 50), _pct(dl, 90))
            if "normal" in maps:
                nm = _small(maps["normal"])
                tilt = np.sqrt((nm[..., 3] * 2 - 1) ** 2 + (nm[..., 1] * 2 - 1) ** 2)[cov]
                r["normal_tilt"] = (_pct(tilt, 50), _pct(tilt, 90))
            if "mask" in maps:
                mk = _small(maps["mask"])[..., :3][cov]
                r["mask_share"] = float((mk.max(-1) > 0.25).mean())
            r["flags"] += _flags(r, skin=bool(mat.get("tw_skin")))
            rows.append(r)
    return rows


def _flags(r, skin=False):
    f = []
    lo, hi = CA["diffuse_median"]
    if "diffuse" in r:
        p10, med, p90 = r["diffuse"]
        if p90 > CA["diffuse_p90_max"] * 1.25:
            f.append(f"diffuse brighter than CA's: its bright parts reach {p90:.2f}, CA's brightest (white linen) "
                     f"{CA['diffuse_p90_max']:.2f} (linear). Whites look like plastic in battle: about 0.55 sRGB "
                     f"for white cloth")
        elif med > CA["diffuse_p90_max"] * 1.25:
            f.append(f"diffuse brighter than CA's: even its middle ({med:.2f}) is brighter than CA's whitest linen "
                     f"({CA['diffuse_p90_max']:.2f})")
        if med < lo * 0.5:
            f.append(f"diffuse darker than CA's darkest (middle {med:.4f}; CA's wig {lo:.3f})")
    if r.get("spec_dielectric") is not None and r["spec_dielectric"] > 0.08:
        f.append(f"non-metal parts shine like varnish (specular {r['spec_dielectric']:.3f}; CA's "
                 f"{CA['spec_dielectric'][0]:.3f}-{CA['spec_dielectric'][1]:.3f}): lower Metallic or Specular there")
    if r.get("spec_metal") is not None:
        if r["spec_metal"] > CA["spec_metal"][1] * 1.6:
            f.append(f"metal brighter than CA's (specular {r['spec_metal']:.2f}; CA's {CA['spec_metal'][0]:.2f}-"
                     f"{CA['spec_metal'][1]:.2f}): darker metal colour")
    if "gloss" in r and r["gloss"][2] > CA["gloss_p90_max"] * 1.2:
        f.append(f"glossier than any CA part (gloss {r['gloss'][2]:.2f} on its shiniest tenth; CA's at most "
                 f"{CA['gloss_p90_max']:.2f}): more Roughness")
    if "normal_tilt" in r and r["normal_tilt"][0] < CA["normal_median"][0] * 0.45:
        f.append(f"flat: the normal map has almost no surface detail (tilt {r['normal_tilt'][0]:.3f}; CA's "
                 f"{CA['normal_median'][0]:.2f}-{CA['normal_median'][1]:.2f}). Bake Normals from a detailed copy, "
                 f"or paint height detail")
    if "mask_share" in r and not skin:
        if r["mask_share"] == 0 and r["slot"] in ("Armor", "NONE"):
            f.append("no faction colour: every faction's unit will look the same (Set Up Faction Paint)")
        elif r["mask_share"] > 0.6:
            f.append(f"faction colour on {r['mask_share']:.0%} of it; CA's armour has "
                     f"{CA['mask_share_armour'][0]:.0%}-{CA['mask_share_armour'][1]:.0%}")
    ppm = r.get("px_per_m", 0)
    if ppm and ppm < CA["px_per_m"][0] * 0.7:
        f.append(f"blurry next to CA's: {ppm:.0f} texture pixels per metre (CA's {CA['px_per_m'][0]}-"
                 f"{CA['px_per_m'][1]}; body 914, armour 680-840): a bigger texture, or more of it for these faces")
    elif ppm > CA["px_per_m"][1] * 1.6:
        f.append(f"{ppm:.0f} texture pixels per metre, more than CA ever uses ({CA['px_per_m'][1]}): a smaller "
                 f"texture would do")
    return f


def report_text(rows) -> str:
    lines = ["Pharaoh look report (Unit Bridge add-on 0.5.8): your textures against CA's own soldiers.",
             "Numbers are linear luminance 0-1 unless said. 'CHECK' lines are outside CA's range; a guide, not a rule.",
             ""]
    for r in rows:
        head = f"{r['object']} / {r['material']}" + (f" ({r['slot']})" if r["slot"] != "NONE" else "")
        lines.append(head)
        bits = []
        if "size" in r:
            bits.append(f"texture {r['size'][0]}x{r['size'][1]}, {r.get('px_per_m', 0):.0f} px per metre")
        if "diffuse" in r:
            bits.append("diffuse {:.3f} / {:.3f} / {:.3f} (10% / middle / 90%, metal left out)".format(*r["diffuse"]))
        if "metal_share" in r:
            bits.append(f"metal {r['metal_share']:.0%}")
        if "gloss" in r:
            bits.append("gloss {:.2f} / {:.2f} / {:.2f}".format(*r["gloss"]))
        if "normal_tilt" in r:
            bits.append("normal detail {:.3f} / {:.3f}".format(*r["normal_tilt"]))
        if "mask_share" in r:
            bits.append(f"faction colour on {r['mask_share']:.0%}")
        bits.append(f"{r['triangles']:,} triangles in the object")
        lines += ["  " + b for b in bits]
        lines += ["  CHECK: " + x for x in r["flags"]] or ["  within CA's range"]
        lines += ["  note: " + x for x in r["notes"]]
        lines.append("")
    return "\n".join(lines)
