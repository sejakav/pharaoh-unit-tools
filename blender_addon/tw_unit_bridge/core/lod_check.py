"""Detail-level check (D11): how the cut-down copies (LOD1-3) look where the game shows them.

Added by a separate AI (D11), not the add-on's original author.

The exported .rigid_model_v2 files are read back, each level is drawn (Workbench, grey, two views: front and
three-quarter from 25 degrees up) and box-filtered down to the size the game draws it on a 1080p screen with a 45
degree field of view (one pixel = 0.77 mm x distance) at the distance where that level switches in, the worst case.
Each level is compared with the full-detail model at the same size:
- outline overlap (IoU of the coverage, mean of the two views): the whole soldier must keep 98 / 95 / 92 % at
  LOD1 / 2 / 3, each part 95 / 85 / 70 %. CA's Royal Khopesh Guards keep 98.9 / 96.9 / 93.2 % as a soldier;
- area kept, for thin parts (weapons): at least 75 %, or the blade or shaft fades away;
- vertices per triangle of the full-detail part: at most 1.2 (CA's parts stay under 1.14). Flat shading makes every
  triangle corner its own vertex (2 to 3 per triangle), which the detail levels hardly reduce.
Anything below is a warning, never an error. A picture (<stem>_detail_check.png) shows each level at its game size,
enlarged with hard pixels: pixels lost against full detail red, pixels added blue.
"""

from __future__ import annotations

import json
import math
import re
import tempfile
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

from . import rmv2

WHOLE_MIN = (0.98, 0.95, 0.92)        # whole soldier, outline kept at LOD1 / 2 / 3
PART_MIN = (0.95, 0.85, 0.70)         # each part
THIN_AREA_MIN = 0.75                  # area kept by thin parts
THIN_KINDS = ("weapon",)
VPT_MAX = 1.2                         # vertices per triangle at full detail
VPT_MIN_TRIS = 200                    # small parts (a few boxes) are not worth a smoothing hint
SOLDIER_DISTANCES = (10.0, 20.0, 30.0)   # where a whole soldier's LOD1 / 2 / 3 switch in
SCREEN_H, VFOV = 1080, math.radians(45.0)
CELL = 512                            # render pixels per cell (every level is drawn at most this big)
ROWS_PER_RENDER = 4
FRAME = 2.2                           # cell size in units of the row's radius
VIEWS = (("front", 0.0, 0.0), ("three-quarter", 45.0, 25.0))   # azimuth, elevation (degrees)
PICTURE_VIEW = 1
MAX_GROUP_ROWS = 8
SCENE_NAME = "__tw_detail_check"
_PART_SUFFIX = re.compile(r"_part\d+$")


def px_size(d: float) -> float:
    """Metres per screen pixel at distance d (1080p, 45 degree vertical field of view)."""
    return 2.0 * d * math.tan(VFOV / 2) / SCREEN_H


# ---------------------------------------------------------------- reading the models

class _Model:
    """One .rigid_model_v2: LOD distances, and per object (parts named <object> or <object>_partN) the meshes of
    each LOD in Blender's axes."""

    def __init__(self, path: Path):
        self.path = Path(path)
        m = rmv2.read(self.path.read_bytes())
        self.distances = [float(l.distance) for l in m.lods]
        self.groups: dict[str, list[list[tuple]]] = {}
        self.counts: dict[str, list[list[int]]] = {}
        self.skipped = 0
        for li, lod in enumerate(m.lods):
            for part in lod.parts:
                name = _PART_SUFFIX.sub("", part.material.name) or "part"
                g = self.groups.setdefault(name, [[] for _ in m.lods])
                c = self.counts.setdefault(name, [[0, 0] for _ in m.lods])
                arr = _part_arrays(part)
                if arr is None:
                    self.skipped += 1
                    continue
                g[li].append(arr)
                c[li][0] += arr[2]
                c[li][1] += len(arr[1])

    def lod_at(self, d: float) -> int:
        """The level shown just beyond distance d (each LOD is used up to its distance)."""
        return next((i for i, x in enumerate(self.distances) if x > d + 1e-6), len(self.distances) - 1)

    def arrays(self, level: int, names=None) -> list[tuple]:
        return [a for n, g in self.groups.items() if names is None or n in names for a in g[level]]

    def tris(self, level: int, names=None) -> int:
        return sum(c[level][1] for n, c in self.counts.items() if names is None or n in names)


def _part_arrays(part):
    if part.vertices is not None:
        pos = part.vertices["pos"][:, :3].astype(np.float64)
    elif part.material.vertex_type == rmv2.VERTEX_STATIC and part.vertex_count \
            and len(part.raw_vertices) == 32 * part.vertex_count:
        # CA's static (prop) vertex, 32 bytes: position half4 first
        raw = np.frombuffer(part.raw_vertices, "u1").reshape(part.vertex_count, 32)
        pos = raw[:, :8].copy().view("<f2").astype(np.float64)[:, :3]
    else:
        return None
    if not len(part.indices):
        return None
    pos = np.stack([-pos[:, 0], -pos[:, 2], pos[:, 1]], axis=1)          # game -> Blender axes
    tris = part.indices.reshape(-1, 3)[:, [0, 2, 1]].astype(np.int64)
    return pos, tris, len(pos)


def kind_from_distances(distances) -> str:
    from .rmv2_export import PART_LOD_DISTANCES
    for kind, d in PART_LOD_DISTANCES.items():
        if len(d) == len(distances) and all(abs(a - b) < 1e-3 for a, b in zip(d, distances)):
            return kind
    return "body"


# ---------------------------------------------------------------- rendering

def _scene():
    sc = bpy.data.scenes.get(SCENE_NAME) or bpy.data.scenes.new(SCENE_NAME)
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.color_depth = "8"
    sc.render.use_compositing = False
    sc.render.use_sequencer = False
    sc.display.render_aa = "8"
    sh = sc.display.shading
    sh.light = "STUDIO"
    sh.color_type = "SINGLE"
    sh.single_color = (0.8, 0.8, 0.8)
    sh.show_cavity = False
    sh.show_shadows = False
    sh.show_specular_highlight = False
    sh.show_object_outline = False
    sc.view_settings.view_transform = "Standard"
    cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new(SCENE_NAME + "_cam", bpy.data.cameras.new(SCENE_NAME + "_cam"))
        sc.collection.objects.link(cam)
        sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.clip_start, cam.data.clip_end = 0.1, 200.0
    cam.location = (0.0, -50.0, 0.0)
    cam.rotation_euler = (math.pi / 2, 0.0, 0.0)          # looking along +Y, up +Z: the rig's front
    return sc


def _remove_scene(sc):
    objs = list(sc.collection.objects)
    datas = [o.data for o in objs]
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    for d in datas:
        if d is not None and d.users == 0:
            (bpy.data.meshes if isinstance(d, bpy.types.Mesh) else bpy.data.cameras).remove(d)
    bpy.data.scenes.remove(sc)


def _mesh_object(sc, name, arrays):
    pos = np.concatenate([a[0] for a in arrays]) if arrays else np.zeros((0, 3))
    offs = np.cumsum([0] + [a[2] for a in arrays[:-1]]) if arrays else []
    tris = np.concatenate([a[1] + o for a, o in zip(arrays, offs)]) if arrays else np.zeros((0, 3), np.int64)
    me = bpy.data.meshes.new(name)
    if len(tris):
        me.vertices.add(len(pos))
        me.vertices.foreach_set("co", pos.astype(np.float32).ravel())
        me.loops.add(tris.size)
        me.loops.foreach_set("vertex_index", tris.astype(np.int32).ravel())
        me.polygons.add(len(tris))
        me.polygons.foreach_set("loop_start", np.arange(0, tris.size, 3, dtype=np.int32))
        me.update(calc_edges=True)
        me.validate(verbose=False)
        me.shade_smooth()                      # the exported vertices are split where their normals differ
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    return ob


def _view_rotation(az: float, el: float) -> Matrix:
    """Turns the model so the fixed camera (in front, at -Y) sees it from azimuth az, elevation el."""
    return Matrix.Rotation(math.radians(el), 4, "X") @ Matrix.Rotation(math.radians(-az), 4, "Z")


def _render(sc, path: Path) -> np.ndarray:
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=sc.name)
    im = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = im.size
        px = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(px)
    finally:
        bpy.data.images.remove(im)
    return px.reshape(h, w, 4)[::-1].copy()                 # top row first


def _box(N: int, n: int) -> np.ndarray:
    """n x N area weights: output pixel i averages the input pixels covering [i N/n, (i+1) N/n)."""
    W = np.zeros((n, N), np.float32)
    edges = np.arange(n + 1) * N / n
    for i in range(n):
        a, b = edges[i], edges[i + 1]
        for j in range(int(a), min(int(math.ceil(b)), N)):
            W[i, j] = min(b, j + 1) - max(a, j)
        W[i] /= W[i].sum()
    return W


def _downsample(img: np.ndarray, n: int) -> np.ndarray:
    """Box-filter an RGBA cell to n x n (premultiplied colour): what the game shows at that size."""
    a = img[..., 3:4]
    pre = np.concatenate([img[..., :3] * a, a], axis=2)
    if n >= img.shape[0]:
        return pre
    W = _box(img.shape[0], n)
    return np.stack([W @ pre[..., c] @ W.T for c in range(4)], axis=2)


def _compare(ref: np.ndarray, lod: np.ndarray) -> dict:
    ar, al = ref[..., 3], lod[..., 3]
    union = np.maximum(ar, al).sum()
    iou = float(np.minimum(ar, al).sum() / union) if union > 0 else 1.0
    return {"iou": iou, "area": float(al.sum() / max(ar.sum(), 1e-6))}


# ---------------------------------------------------------------- the check

def _row(label, kind, members, distances, whole):
    return {"label": label, "kind": kind, "members": members, "distances": list(distances), "whole": whole}


def rows_for_export(folder: Path, stem: str, mode: str, kinds: dict | None = None) -> list[dict]:
    """The rows to check for what Export Pharaoh Unit wrote: mode WHOLE / ARMOUR (<stem>.rigid_model_v2, plus a
    row per object when there are several) or PARTS (each part model, plus the whole soldier from the first
    version of each slot, as the stand-in is built). kinds: {object name: kind} for the per-object rows."""
    folder = Path(folder)
    kinds = {k[:31]: v for k, v in (kinds or {}).items()}      # part names are cut to 31 characters
    if mode == "PARTS":
        man = json.loads((folder / f"{stem}_parts.json").read_text(encoding="utf-8"))
        rows, first = [], {}
        for m in man.get("models", []):
            model = _Model(folder / m["file"])
            kind = kind_from_distances(model.distances)
            rows.append(_row(f"{m['slot']} {m['version']}", kind, [(model, None)], model.distances[:3], False))
            first.setdefault(m["slot"], model)
        if len(first) > 1:
            rows.insert(0, _row("whole soldier", "body", [(mdl, None) for mdl in first.values()], SOLDIER_DISTANCES, True))
        return rows
    model = _Model(folder / f"{stem}.rigid_model_v2")
    whole = mode == "WHOLE"
    rows = [_row("whole soldier" if whole else "armour", "body", [(model, None)], model.distances[:3], whole)]
    if len(model.groups) > 1:
        big = sorted(model.groups, key=lambda n: -model.tris(0, {n}))[:MAX_GROUP_ROWS]
        for n in big:
            rows.append(_row(n, kinds.get(n, "body"), [(model, {n})], model.distances[:3], False))
    return rows


def check(rows: list[dict], picture: Path | None, progress=None) -> dict:
    """Render, measure and judge the rows (see rows_for_export). Returns {status PASS / WARN / SKIPPED, line,
    warnings, flat (object names over VPT_MAX), rows (measures), picture, seconds}. Never raises: if it can't
    render (no GPU context) the status is SKIPPED with the reason."""
    t0 = time.time()
    try:
        return _check(rows, picture, progress, t0)
    except Exception as exc:          # the check must never fail an export
        return {"status": "SKIPPED", "line": f"Detail levels: not checked ({type(exc).__name__}: {exc})",
                "warnings": [], "flat": [], "rows": [], "picture": None, "seconds": time.time() - t0}


def _check(rows, picture, progress, t0):
    if not rows:
        return {"status": "SKIPPED", "line": "Detail levels: not checked (no model)", "warnings": [], "flat": [],
                "rows": [], "picture": None, "seconds": 0.0}
    # cells: per row the full-detail reference and one per distance (each member at its level there)
    for r in rows:
        ref = [a for mdl, names in r["members"] for a in mdl.arrays(0, names)]
        if not ref:
            raise ValueError(f"{r['label']} has no readable triangles")
        pos = np.concatenate([a[0] for a in ref])
        lo, hi = pos.min(0), pos.max(0)
        r["center"], r["radius"] = (lo + hi) / 2, max(float(np.linalg.norm(hi - lo) / 2), 1e-3)
        r["cells"] = [ref]
        r["levels"], r["tris"] = [], [sum(mdl.tris(0, names) for mdl, names in r["members"])]
        for d in r["distances"]:
            lv = [mdl.lod_at(d) for mdl, _n in r["members"]]
            r["levels"].append(lv)
            r["cells"].append([a for (mdl, names), l in zip(r["members"], lv) for a in mdl.arrays(l, names)])
            r["tris"].append(sum(mdl.tris(l, names) for (mdl, names), l in zip(r["members"], lv)))
        r["px"] = [int(min(CELL, max(6, round(FRAME * r["radius"] / px_size(d))))) for d in r["distances"]]
        r["images"] = [{} for _ in r["cells"]]
    cols = 1 + max(len(r["distances"]) for r in rows)
    tmp = Path(tempfile.mkdtemp(prefix="tw_detail_"))
    sc = _scene()
    try:
        chunks = [rows[i:i + ROWS_PER_RENDER] for i in range(0, len(rows), ROWS_PER_RENDER)]
        done, total = 0, len(chunks) * len(VIEWS)
        for chunk in chunks:
            for o in [o for o in sc.collection.objects if o.type == "MESH"]:
                me = o.data
                bpy.data.objects.remove(o, do_unlink=True)
                bpy.data.meshes.remove(me)
            placed = []
            for k, r in enumerate(chunk):
                for c, arrays in enumerate(r["cells"]):
                    ob = _mesh_object(sc, f"__tw_dc_{k}_{c}", arrays)
                    off = Matrix.Translation((((c - (cols - 1) / 2) * FRAME), 0.0, ((len(chunk) - 1) / 2 - k) * FRAME))
                    norm = Matrix.Scale(1.0 / r["radius"], 4) @ Matrix.Translation(tuple(-r["center"]))
                    placed.append((ob, off, norm, r, c, k))
            sc.render.resolution_x, sc.render.resolution_y = cols * CELL, len(chunk) * CELL
            sc.camera.data.ortho_scale = FRAME * max(cols, len(chunk))
            for vname, az, el in VIEWS:
                rot = _view_rotation(az, el)
                for ob, off, norm, _r, _c, _k in placed:
                    ob.matrix_world = off @ rot @ norm
                img = _render(sc, tmp / "grid.png")
                for _ob, _off, _norm, r, c, k in placed:
                    r["images"][c][vname] = img[k * CELL:(k + 1) * CELL, c * CELL:(c + 1) * CELL]
                done += 1
                if progress:
                    progress(done / total)
    finally:
        _remove_scene(sc)
        for f in tmp.glob("*"):
            f.unlink()
        tmp.rmdir()

    # measures and verdicts
    warnings, flat, out_rows = [], {}, []
    for r in rows:
        mins = WHOLE_MIN if r["whole"] else PART_MIN
        r["measures"], r["small"] = [], []
        # vertices per triangle at full detail, per object
        r["flat"] = []
        for mdl, names in r["members"]:
            for n, c in mdl.counts.items():
                v, t = c[0]
                if (names is None or n in names) and t >= VPT_MIN_TRIS and v / t > VPT_MAX:
                    r["flat"].append((n, v / t))
                    flat[n] = v / t
        r["ok"] = not r["flat"]
        for i, (d, n) in enumerate(zip(r["distances"], r["px"])):
            ms = []
            small = {}
            for vname, _az, _el in VIEWS:
                ref = _downsample(r["images"][0][vname], n)
                got = _downsample(r["images"][i + 1][vname], n)
                ms.append(_compare(ref, got))
                small[vname] = (ref, got)
            iou = float(np.mean([m["iou"] for m in ms]))
            area = float(np.mean([m["area"] for m in ms]))
            meas = {"lod": i + 1, "distance": d, "px": n, "iou": iou, "worst_view_iou": min(m["iou"] for m in ms),
                    "area": area, "tris": r["tris"][i + 1], "levels": r["levels"][i]}
            r["measures"].append(meas)
            r["small"].append(small)
            stage = i
            if not r["whole"]:
                # a part judged by its own stage: a weapon inside a whole soldier is at its last level from 10 m on
                from .rmv2_export import PART_LOD_DISTANCES
                own = PART_LOD_DISTANCES.get(r["kind"], r["distances"])
                stage = max(0, next((j for j, x in enumerate(own) if x > d + 1e-6), len(own) - 1) - 1)
            want = mins[min(stage, len(mins) - 1)]
            what = "the whole soldier" if r["whole"] else r["label"]
            if iou < want:
                r["ok"] = False
                warnings.append(f"{what} keeps {iou:.0%} of its outline at {d:g} m (LOD{i + 1}, want {want:.0%})")
            if r["kind"] in THIN_KINDS and area < THIN_AREA_MIN:
                r["ok"] = False
                warnings.append(f"{what} keeps only {area:.0%} of its area at {d:g} m (LOD{i + 1}): the thin blade "
                                f"or shaft fades")
        out_rows.append({k: r[k] for k in ("label", "kind", "whole", "distances", "measures", "tris", "ok", "flat")})
    if flat:
        lo, hi = min(flat.values()), max(flat.values())
        many = len(flat) > 1
        warnings.append(f"{', '.join(sorted(flat))} {'are' if many else 'is'} flat-shaded ("
                        f"{lo:.1f}{f' to {hi:.1f}' if hi - lo >= 0.05 else ''} vertices per triangle, CA's parts stay "
                        f"under {VPT_MAX:g}), so {'their' if many else 'its'} detail levels save little: Smooth Flat Parts")
    status = "WARN" if warnings else "PASS"
    soldier = next((r for r in out_rows if r["whole"]), out_rows[0])
    keep = " / ".join(f"{m['iou']:.0%}" for m in soldier["measures"])
    dists = " / ".join(f"{m['distance']:g}" for m in soldier["measures"])
    what = "soldier" if soldier["whole"] else soldier["label"]
    if status == "PASS":
        line = f"Detail levels: PASS ({what} keeps {keep} of its outline at {dists} m)"
    else:
        line = f"Detail levels: WARN: {'; '.join(warnings[:2])}" + (f" (+{len(warnings) - 2} more)" if len(warnings) > 2 else "")
    pic = None
    if picture is not None:
        pic = _picture(rows, Path(picture), status, warnings)
        line += f"; picture {Path(picture).name}"
    return {"status": status, "line": line, "warnings": warnings, "flat": sorted(flat), "rows": out_rows,
            "picture": str(pic) if pic else None, "seconds": time.time() - t0}


# ---------------------------------------------------------------- the picture

DISP = 176                    # pixels per level in the picture
LABEL_W, GAP, CAPTION, HEADER = 250, 10, 40, 58
BG, PANEL = (0.13, 0.13, 0.14), (0.19, 0.19, 0.21)
LOST, ADDED = np.array([0.95, 0.18, 0.12]), np.array([0.2, 0.45, 1.0])
GOOD, WARN = (0.16, 0.55, 0.25), (0.85, 0.45, 0.08)


def _cell_picture(ref: np.ndarray, got: np.ndarray, overlay: bool) -> np.ndarray:
    n = ref.shape[0]
    a = got[..., 3:4]
    rgb = got[..., :3] + (1 - a) * np.asarray(PANEL)
    if overlay:
        diff = got[..., 3] - ref[..., 3]           # coverage change of at least a quarter pixel
        lost, added = diff < -0.25, diff > 0.25
        rgb[lost] = LOST
        rgb[added] = ADDED
    idx = np.arange(DISP) * n // DISP          # hard pixels
    return rgb[idx][:, idx]


def _picture(rows, path: Path, status: str, warnings: list) -> Path:
    cols = 1 + max(len(r["distances"]) for r in rows)
    W = LABEL_W + cols * (DISP + GAP) + GAP
    row_h = DISP + CAPTION + GAP
    H = HEADER + len(rows) * row_h + GAP
    img = np.zeros((H, W, 4), np.float32)
    img[..., :3] = BG
    img[..., 3] = 1.0
    img[8:HEADER - 8, GAP:GAP + 120, :3] = GOOD if status == "PASS" else WARN
    texts = [(GAP + 12, 36, 22, status, (1, 1, 1)),
             (GAP + 140, 26, 15, "Each detail level at the size the game draws it (1080p) where it switches in, "
                                  "enlarged.", (0.9, 0.9, 0.9)),
             (GAP + 140, 46, 15, "Red: pixels lost against full detail.  Blue: pixels added.  % = outline kept.",
              (0.9, 0.9, 0.9))]
    view = VIEWS[PICTURE_VIEW][0]
    for k, r in enumerate(rows):
        y0 = HEADER + k * row_h
        img[y0:y0 + DISP + CAPTION, GAP:LABEL_W - GAP, :3] = PANEL
        img[y0:y0 + 6, GAP:LABEL_W - GAP, :3] = GOOD if r["ok"] else WARN
        texts.append((GAP + 8, y0 + 30, 17, r["label"][:26], (1, 1, 1)))
        texts.append((GAP + 8, y0 + 52, 14, ("soldier thresholds" if r["whole"] else f"kind: {r['kind']}"), (0.8, 0.8, 0.8)))
        texts.append((GAP + 8, y0 + 74, 16, "PASS" if r["ok"] else "WARN", GOOD if r["ok"] else WARN))
        texts.append((GAP + 8, y0 + 96, 14, f"{r['tris'][0]:,} triangles", (0.8, 0.8, 0.8)))
        for j, (n, vpt) in enumerate(r["flat"][:3]):
            texts.append((GAP + 8, y0 + 118 + 20 * j, 13, f"{n[:16]}: {vpt:.1f} verts/tri", WARN))
        if r["flat"]:
            texts.append((GAP + 8, y0 + 118 + 20 * min(len(r["flat"]), 3), 13, "flat-shaded: Smooth Flat Parts", WARN))
        for c in range(len(r["distances"]) + 1):
            x0 = LABEL_W + c * (DISP + GAP)
            if c == 0:
                ref, _got = r["small"][0][view]
                tile = _cell_picture(ref, ref, False)
                cap1, cap2 = f"full detail at {r['distances'][0]:g} m", f"{r['px'][0]} px frame"
            else:
                m = r["measures"][c - 1]
                ref, got = r["small"][c - 1][view]
                tile = _cell_picture(ref, got, True)
                cap1 = f"LOD{c} from {m['distance']:g} m ({m['px']} px)"
                cap2 = f"outline {m['iou']:.1%}  {m['tris']:,} tris"
            img[y0:y0 + DISP, x0:x0 + DISP, :3] = tile
            texts.append((x0 + 2, y0 + DISP + 16, 13, cap1, (0.9, 0.9, 0.9)))
            texts.append((x0 + 2, y0 + DISP + 33, 13, cap2, (0.9, 0.9, 0.9)))
    path.parent.mkdir(parents=True, exist_ok=True)
    im = bpy.data.images.new("__tw_detail_picture", W, H, alpha=True)
    try:
        im.pixels.foreach_set(img[::-1].ravel())
        im.filepath_raw = str(path)
        im.file_format = "PNG"
        im.save()
    finally:
        bpy.data.images.remove(im)
    try:                                       # captions (Blender's own font); the picture stands without them
        import blf
        import imbuf
        ib = imbuf.load(str(path))
        with blf.bind_imbuf(0, ib):
            for x, y, size, text, col in texts:
                blf.size(0, size)
                blf.color(0, col[0], col[1], col[2], 1.0)
                blf.position(0, x, H - y, 0)
                blf.draw_buffer(0, text)
        imbuf.write(ib, filepath=str(path))
    except Exception:
        pass
    return path


# ---------------------------------------------------------------- for the add-on's buttons

def run_for_export(context, folder: Path, stem: str, mode: str, kinds: dict | None = None) -> dict:
    """Check what Export Pharaoh Unit wrote to folder and write <stem>_detail_check.png there. Shows a progress
    bar when there is a window. Never raises."""
    wm = getattr(context, "window_manager", None)
    bar = wm is not None and getattr(context, "window", None) is not None

    def progress(f):
        if bar:
            wm.progress_update(int(f * 100))
    if bar:
        wm.progress_begin(0, 100)
    try:
        try:
            rows = rows_for_export(folder, stem, mode, kinds)
        except Exception as exc:
            return {"status": "SKIPPED", "line": f"Detail levels: not checked ({exc})", "warnings": [], "flat": [],
                    "rows": [], "picture": None, "seconds": 0.0}
        return check(rows, Path(folder) / f"{stem}_detail_check.png", progress)
    finally:
        if bar:
            wm.progress_end()


def show_picture(context, path) -> None:
    """Load the picture as 'TW Detail Check' and show it in an open Image Editor, if there is one."""
    if not path:
        return
    im = bpy.data.images.get("TW Detail Check")
    if im is None:
        im = bpy.data.images.load(str(path), check_existing=False)
        im.name = "TW Detail Check"
    else:
        im.filepath = str(path)
        im.reload()
    screen = getattr(getattr(context, "window", None), "screen", None)
    for area in (screen.areas if screen else []):
        if area.type == "IMAGE_EDITOR":
            area.spaces.active.image = im
            break


def objects_named(names) -> list:
    """The scene objects behind part names (cut to 31 characters, maybe with _partN)."""
    out = []
    for n in names:
        ob = bpy.data.objects.get(n) or next((o for o in bpy.data.objects if o.type == "MESH" and (
            o.name[:31] == n or n.startswith(o.name + "_part") or (len(n) == 31 and o.name.startswith(n)))), None)
        if ob is not None and ob not in out:
            out.append(ob)
    return out


def smooth_flat(objects, angle_deg: float = 30.0) -> list[str]:
    """Shade smooth, keeping edges sharper than angle_deg sharp (Blender's Shade Smooth by Angle), on the given
    meshes. Returns their names."""
    done = []
    for o in objects:
        if o.type != "MESH" or not o.data.polygons:
            continue
        me = o.data
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(angle_deg))
        done.append(o.name)
    return done
