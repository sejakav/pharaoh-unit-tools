"""Your own chariot wreck (roadmap D10 P3, part P1b): Export Wreck.

Added 8 Dec 2026 by a separate AI (Claude, builder "chariottex"), not the add-on's original author. Design:
docs/designs/chariotbody.md, round 8 addendum. Untested in game.

When a chariot dies the game plays its break-up (`<model>_destruct`) and then leaves the wreck,
battlefield_engines.destroyed_model = `<model>_destroyed.rigid_model_v2`. Measured on all 49 of CA's chariot wrecks
(read from the game on 8 Dec 2026): a model without bones (its tech skeleton, where there is one, has 0 bones), header
skeleton "building" (48 of 49), 4 detail levels at the chariot's distances (30/60/120/1000 or 10000 m) on most, every
part material 68 ("default"), vertex layout 0 (static, 32 bytes: half4 position with w 1, half2 uv, half2 uv2 = 0,
byte4 normal, tangent and bitangent with x and z swapped against the weighted layout (face normals agree 0.78 swapped,
0.30 not; tangent along dP/du 0.96), byte4 colour 0, all w bytes 0), shader default_dry, no attach points, matrix index
-1, and the chariot's own five texture slots. Each detail level's positions are stored around the level's bounding-box
centre, which is the pivot (the first three floats of the material's transform; then three identity 3x4 matrices); the
part's bounding box is in model space. When "Copy chariot for Blender" copied CA's wreck, Import CA Chariot remembered
its header and detail levels and the wreck copies those; any part layout but static is refused (CA has none).

Export Wreck writes your chariot meshes as they are posed now (pose the chariot rig to tip the body or drop a wheel, or
leave it standing), baked without bones, as `<name>_destroyed.rigid_model_v2` with `<name>_destroyed.json` next to
the chariot body, at the template's detail levels (else the chariot's), each cut to the same share of triangles.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

import bpy
import numpy as np

from . import chariot_tex, rmv2
from .rmv2_export import _decimated, _parts_of, _remove, part_names, used_slots

SUFFIX = "_destroyed"
MATERIAL_DEFAULT = 68          # AssetEditor's ModelMaterialEnum.default_type (CA's bone-less shield)
STATIC_DTYPE = np.dtype([("pos", "<f2", 4), ("uv", "<f2", 2), ("uv2", "<f2", 2), ("normal", "u1", 4),
                         ("tangent", "u1", 4), ("bitangent", "u1", 4), ("rgba", "u1", 4)])
WRITABLE = (rmv2.VERTEX_STATIC,)
HEADER = "building"            # CA's wreck header skeleton (48 of 49)
BREAKUP_SHIFT = (0.0, 0.0, 0.6)   # round 9 (separate AI, breakup): CA's break-up/wreck frame vs the live chariot (game)


class WreckError(ValueError):
    """A plain-words refusal."""


def _b64(b: bytes) -> str:
    return base64.b64encode(b or b"").decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.b64decode((s or "").encode("ascii"))


def template(data: bytes) -> dict:
    """The format of CA's wreck model (bytes of <model>_destroyed.rigid_model_v2), as Import CA Chariot remembers it."""
    m = rmv2.read(data)
    parts = []
    for p in m.lods[0].parts:
        parts.append({"material_type": p.material_type, "vertex_type": p.material.vertex_type, "flags": p.flags,
                      "shader": _b64(p.shader_name), "shader_unknown": _b64(p.shader_unknown),
                      "shader_zero": _b64(p.shader_zero), "material": _b64(p.material.write())})
    return {"skeleton": m.skeleton, "skeleton_raw": _b64(m.skeleton_raw),
            "lods": [{"distance": l.distance, "level": l.level, "quality": l.quality, "pad": _b64(l.pad),
                      "triangles": sum(len(p.indices) // 3 for p in l.parts)} for l in m.lods],
            "parts": parts, "vertex_types": sorted({p.material.vertex_type for l in m.lods for p in l.parts}),
            "material_types": sorted({p.material_type for l in m.lods for p in l.parts})}


def measured(info: dict) -> dict:
    """The default when CA's wreck was not copied: CA's wreck format as measured (above) at the chariot's detail
    levels, each part with the chariot part's material block (its textures) and shader."""
    parts = [{"material_type": MATERIAL_DEFAULT, "vertex_type": rmv2.VERTEX_STATIC, "flags": 0,
              "shader": p["shader"], "shader_unknown": p["shader_unknown"], "shader_zero": p["shader_zero"],
              "material": p["material"]} for p in info["parts"]]
    return {"skeleton": HEADER, "skeleton_raw": "", "lods": info["lods"], "parts": parts,
            "vertex_types": [rmv2.VERTEX_STATIC], "material_types": [MATERIAL_DEFAULT], "measured": True}


def _material(tp: dict, name: str, pivot) -> rmv2.Material:
    """A wreck part's material: the template's block as a static part (no attach points, matrix -1), the pivot in
    its transform, three identity matrices after it (as CA's wrecks)."""
    raw = _unb64(tp["material"])
    m = rmv2.Material.read(raw, 0, len(raw))
    m._raw_names = None
    m.name = name[:31]
    m.vertex_type = rmv2.VERTEX_STATIC
    m.attachments = []
    m.matrix_index = m.parent_matrix_index = -1
    m.transform = np.asarray(pivot, "<f4").tobytes() + rmv2.Material.identity_transform()[12:]
    return m


def to_static(v4: np.ndarray, pivot) -> np.ndarray:
    """rmv2_export's 4-weight vertices -> CA's wreck vertices (bones dropped, positions around the pivot)."""
    s = np.zeros(len(v4), STATIC_DTYPE)
    s["pos"][:, :3] = (v4["pos"][:, :3].astype(np.float64) - np.asarray(pivot)).astype(np.float16)
    s["pos"][:, 3] = 1.0
    s["uv"] = v4["uv"]
    for f in ("normal", "tangent", "bitangent"):
        s[f][:, :3] = v4[f][:, [2, 1, 0]]
    return s


def _posed_copy(context, obj, name: str):
    """A plain mesh with obj's shape as posed now (every modifier, the Armature too), in obj's world place, all on
    one group "root" (so rmv2_export's part builder takes it; the bones are dropped afterwards)."""
    deps = context.evaluated_depsgraph_get()
    deps.update()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
    me.name = name
    tmp = bpy.data.objects.new(name, me)
    tmp.matrix_world = obj.evaluated_get(deps).matrix_world.copy()
    context.scene.collection.objects.link(tmp)
    tmp.vertex_groups.clear()   # the mesh keeps CA's bone groups (names live on the mesh in Blender 4+): one group only
    g = tmp.vertex_groups.new(name="root")
    g.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    return tmp


def _body_textures(out_dir: Path, stem: str) -> dict | None:
    man = out_dir / f"{stem}_chariot.json"
    if not man.is_file():
        return None
    try:
        return (json.loads(man.read_text(encoding="utf-8")).get("textures") or None)
    except ValueError:
        return None


def export_wreck(context, rig, out_dir, stem: str, objects=None, shift=None) -> dict:
    """Your chariot meshes as posed now -> out_dir/<stem>_destroyed.rigid_model_v2 + <stem>_destroyed.json.
    shift (round 9, separate AI "breakup"): game-axes offset added to every level's pivot (and box); None = the
    measured 0.6 m forward: CA's wreck is its break-up's last frame, which starts 0.6 m ahead of the live chariot
    (core/chariot_breakup.py), so the posed chariot lands where it stood. Export Break-up's wreck passes (0, 0, 0)."""
    from . import chariot_body as cb   # (chariot_body imports this module's template() lazily too)
    info = cb.rig_info(rig)
    tpl = info.get("wreck_template") or measured(info)
    bad = [t for t in tpl["vertex_types"] if t not in WRITABLE]
    if bad:
        raise WreckError(f"CA's wreck of this chariot uses a vertex layout ({bad[0]}) this add-on can't write (CA's "
                         "other wrecks are static); CA's wreck stays (nothing was written)")
    meshes = [o for o in (objects if objects is not None else cb.meshes_of(rig)) if o.type == "MESH" and o.data.polygons]
    meshes.sort(key=lambda o: (cb.PART not in o, int(o[cb.PART]) if cb.PART in o else 0, o.name))
    if not meshes:
        raise WreckError("no meshes on the chariot rig to write as the wreck")
    out_dir = Path(out_dir)
    own = None
    if chariot_tex.wanted(rig):
        own = _body_textures(out_dir, stem)
        if not own or not own.get("sets"):
            raise WreckError(f"My own textures is on, but {stem}_chariot.json in {out_dir} lists no textures of yours: "
                             "run Export Chariot Body first (the wreck wears the body's textures)")
    temps, warnings, lod_tris = [], [], []
    try:
        bases = []
        for o in meshes:
            b = _posed_copy(context, o, f"__tw_wreck0_{o.name}")
            temps.append(b)
            slots = used_slots(o)
            bases.append((o, b, slots, part_names(o, slots)))
        first = max(tpl["lods"][0].get("triangles") or 1, 1)
        sh = np.asarray(BREAKUP_SHIFT if shift is None else shift, np.float32)   # round 9 (separate AI, breakup)
        model = rmv2.Model(version=7, skeleton=tpl["skeleton"], skeleton_raw=_unb64(tpl["skeleton_raw"]) or None)
        for li, L in enumerate(tpl["lods"]):
            share = min(1.0, (L.get("triangles") or first) / first)
            lod = rmv2.Lod(distance=L["distance"], level=L["level"], quality=L["quality"],
                           pad=_unb64(L["pad"]) or b"\0\0\0")
            n, made = 0, []
            for o, b, slots, names in bases:
                src = b if li == 0 else _decimated(context, b, share, f"__tw_wreck{li}_{o.name}")
                if src is not b:
                    temps.append(src)
                for part, slot, pname in zip(_parts_of(src, rig, ["root"], names, slots), slots, names):
                    if part is None:
                        if li == 0:
                            raise WreckError(f"{o.name}: a material has no faces")
                        continue
                    made.append((o, slot, pname, part))
            if not made:
                raise WreckError(f"detail level {li + 1} of the wreck lost every part; give the model more triangles")
            box = np.array([q.bbox for _o, _s, _n, q in made])
            pivot = ((box[:, :3].min(0) + box[:, 3:].max(0)) / 2.0).astype(np.float32)   # this level's centre
            for o, slot, pname, part in made:
                ci = cb._part_index(o, slot, info)
                tp = tpl["parts"][min(ci, len(tpl["parts"]) - 1)]
                part.raw_vertices = to_static(part.vertices, pivot).tobytes()
                part.vertex_count, part.vertices = len(part.vertices), None
                part.material = _material(tp, pname, pivot + sh)
                part.bbox = tuple(float(a) for a in np.asarray(part.bbox) + np.concatenate([sh, sh]))   # round 9
                part.material_type, part.flags = tp["material_type"], tp["flags"]
                part.shader_name, part.shader_unknown, part.shader_zero = (
                    _unb64(tp["shader"]), _unb64(tp["shader_unknown"]), _unb64(tp["shader_zero"]))
                if own:
                    mats = o.material_slots
                    mat = mats[slot].material if slot < len(mats) else None
                    prefix = own["sets"].get(mat.name) if mat is not None else None
                    if prefix:
                        chariot_tex.point_at(part.material, prefix)
                    elif li == 0:
                        warnings.append(f"{pname}: its material has no texture set of yours; it keeps CA's")
                lod.parts.append(part)
                n += len(part.indices) // 3
            model.lods.append(lod)
            lod_tris.append(n)
        data = rmv2.write(model)
        rmv2.read(data)                      # reads back, or this raises before anything is written
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{stem}{SUFFIX}.rigid_model_v2"
        path.write_bytes(data)
        summary = {"made_by": "Total War Unit Bridge, chariot wreck (separate AI)", "model": path.name,
                   "format": "measured" if tpl.get("measured") else "ca", "ca_wreck": info.get("wreck_ca_path", ""),
                   "shift": [float(a) for a in sh],   # round 9 (separate AI, breakup)
                   "skeleton": model.skeleton, "vertex_type": rmv2.VERTEX_STATIC,
                   "lods": [{"distance": l.distance, "triangles": t} for l, t in zip(model.lods, lod_tris)],
                   "parts": [{"name": p.material.name, "material_type": p.material_type,
                              "vertex_type": p.material.vertex_type,
                              "textures": [rmv2._cstr(t) if isinstance(t, bytes) else t for _s, t in p.material.textures]}
                             for p in model.lods[0].parts],
                   "textures": own, "warnings": warnings}
        man = out_dir / f"{stem}{SUFFIX}.json"
        man.write_text(json.dumps(summary, indent=1), encoding="utf-8")
        summary["path"], summary["manifest"] = str(path), str(man)
        return summary
    finally:
        _remove(temps)
