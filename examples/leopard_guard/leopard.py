# The Leopard Guard: the first whole character in parts (option 3), built on CA's Egyptian soldier.
# Written by Claude (the Unit Bridge add-on chat), 7 Dec 2026. Runs inside Blender (bpy), add-on 0.5.7.
#
# Parts (slot, version):
#   Body 1      CA's generic Egyptian body, as it is (CA's skin material, face paint kept for variety)
#   Helm 1      striped linen headcloth (nemes-like), on CA's wig shape, faction-colour stripes
#   Helm 2      CA's wig with a bronze diadem
#   Armor 1     leopard pelt over the left shoulder, broad bead collar, belt, pleated kilt with painted apron, tail
#   Armor 2     broad bead collar over the bronze scale corselet, belt and kilt (the first armour piece)
#   Boots 1     CA's legs (sandals), as they are
#   Bracelet 1  CA's bracelet, as it is
# Weapons and shield stay the copied unit's (the Royal Khopesh Guards').
import bpy, sys, importlib, math, time, json
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

t0 = time.time()
ZIP = "/home/claude/work/v054/tw_unit_bridge-0.5.9.zip"
A = "bl_ext.user_default.tw_unit_bridge"
PARTS = "/mnt/user-data/uploads/Total War PHARAOH DYNASTIES/phar_scan/out/ca_parts/tmp_parts_only_khopesh"
OUT = "/home/claude/leopard/out"
EXPORT = "/home/claude/leopard/export"

bpy.ops.extensions.package_install_files(filepath=ZIP, repo="user_default", enable_on_install=True)
import addon_utils
if not hasattr(bpy.types.Scene, "tw_bridge"):
    addon_utils.enable(A)
ci = importlib.import_module(A + ".core.ca_import")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.gltf(filepath="/home/claude/untrusted/pharaoh_unit.glb")
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    bpy.data.objects.remove(o, do_unlink=True)
bpy.context.view_layer.update()
arm.data.pose_position = "REST"
P = bpy.context.scene.tw_bridge
P.target_armature = arm
P.game_skeleton = "humanoid01s"

exec(open("/home/claude/armour1/make_armour.py").read().split("# ---------------------------------------------------------------- textures")[0])
exec("def paint_sc():" + open("/home/claude/armour1/make_armour.py").read().split("def paint():", 1)[1].split("\ndef image(")[0])
OUT = "/home/claude/leopard/out"          # (make_armour.py set its own)

# CA's parts: body, wig, legs and bracelet as starting meshes (yours to export); CA's kilt armour as reference only
man = json.load(open(f"{PARTS}/parts.json"))
by_slot = {m["slot"]: m for m in man["models"]}
start = {}
for slot in ("Body", "Helm", "Boots", "Bracelet"):
    m = by_slot[slot]
    tex = [{k: f"{PARTS}/{v}" for k, v in t.items() if v} for t in m["textures"]]
    obs, notes = ci.import_model(bpy.context, f"{PARTS}/{m['file']}", arm, tex, slot, m["file"][:-15], editable=True)
    start[slot] = obs[0]
    print("RESULT start", slot, obs[0].name, len(obs[0].data.polygons), notes)
m = by_slot["Armor"]
ca_kilt = ci.import_model(bpy.context, f"{PARTS}/{m['file']}", arm, [{}], "Armor", "ca_kilt")[0][0]
for m in man["models"]:            # the unit's khopesh and shield, as reference: the far-away stand-in carries them
    if m.get("attach"):
        tex = [{k: f"{PARTS}/{v}" for k, v in t.items() if v} for t in m["textures"]]
        obs, notes = ci.import_model(bpy.context, f"{PARTS}/{m['file']}", arm, tex, m["slot"], m["file"][:-15],
                                     attach=m["attach"])
        print("RESULT prop", m["slot"], [o.name for o in obs], notes)
body, wig = start["Body"], start["Helm"]
bpy.context.view_layer.update()
head = arm.data.bones["head"].head_local.copy()
print("RESULT head bone", tuple(round(c, 3) for c in head))
rng = np.random.default_rng(11)
lerp = lambda a, b, t: a + (b - a) * t


def tris_of(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def uv_layer(ob):
    me = ob.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    return me.uv_layers.new(name="UVMap")


# ---------------------------------------------------------------- shapes
torso = surface_bvh(body, lambda b: b.split("_")[0] in ("spine", "root", "clav", "pelvis", "neck"))
upper = surface_bvh(body, lambda b: b.split("_")[0] in ("spine", "clav", "neck", "upperarm", "head"))


def pelt_band():
    """A leopard skin worn diagonally: over the left shoulder, across chest and back, down to the right hip."""
    n, rows = 56, 9
    zc = lambda th: 1.17 + 0.15 * math.sin(th)                    # high on the +x side (the left), low on the other
    half = lambda th: 0.10 + 0.012 * math.sin(3 * th + 1.0) + 0.008 * math.sin(7 * th)   # ragged edges
    verts, faces = [], []
    for r in range(rows + 1):
        for k in range(n):
            th = 2 * math.pi * k / n
            z = zc(th) + half(th) * (2 * r / rows - 1)
            z = min(z, 1.40)
            d = Vector((-math.sin(th), math.cos(th), 0.0))
            o = Vector((0.0, 0.02, z)) - d * 0.45
            hit, _n, _i, _d = torso.ray_cast(o, d, 0.45)
            p = (hit - d * 0.022) if hit is not None else Vector((0.0, 0.02, z)) - d * 0.16
            verts.append(tuple(p))
    for r in range(rows):
        for k in range(n):
            th = 2 * math.pi * (k + 0.5) / n
            if math.radians(50) < th < math.radians(133):
                continue          # open under the left arm (it hangs there in battle): the shoulder strip joins front and back
            a, b = r * n + k, r * n + (k + 1) % n
            faces.append((a, b, b + n, a + n))
    ob = new_obj("pelt", verts, faces)
    sm = ob.modifiers.new("sm", "SMOOTH"); sm.factor = 0.5; sm.iterations = 2
    apply_mods(ob)
    outward(ob)
    lay = uv_layer(ob)
    me = ob.data
    for f in me.polygons:
        c = f.center
        for li in f.loop_indices:
            vi = me.loops[li].vertex_index
            r = vi // n
            lay.data[li].uv = (theta_u(me.vertices[vi].co, c), lerp(0.02, 0.40, r / rows))
    bm = bmesh.new(); bm.from_mesh(me)                       # drop the points left under the arm
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(me); bm.free(); me.update()
    # over the shoulder: a wide strip from the band's front top, over the left shoulder, to its back top
    x0, m_ = 0.125, 20                       # as the scale corselet's straps, which follow the shoulder well
    verts, faces = [], []
    for i in range(m_ + 1):
        a = math.pi * (0.10 + 0.80 * i / m_)
        d = Vector((0.0, math.cos(a), -math.sin(a)))
        for dx in (-0.055, 0.055):
            o = Vector((x0 + dx, 0.03, 1.29)) - d * 0.30
            hit, _n, _i, _d = torso.ray_cast(o, d, 0.30)
            p = (hit - d * 0.024) if hit is not None else o + d * 0.15
            verts.append(tuple(p))
        if i:
            faces.append((2 * i - 2, 2 * i, 2 * i + 1, 2 * i - 1))
    sh = new_obj("pelt_shoulder", verts, faces)
    sm = sh.modifiers.new("sm", "SMOOTH"); sm.factor = 0.5; sm.iterations = 2
    apply_mods(sh)
    lay = uv_layer(sh)
    me = sh.data
    for f in me.polygons:
        for li in f.loop_indices:
            vi = me.loops[li].vertex_index
            lay.data[li].uv = (lerp(0.30, 0.70, (vi // 2) / m_), lerp(0.405, 0.445, vi % 2))
    return ob, sh


def tail(kilt):
    """The leopard's tail hanging at the right hip, over the kilt."""
    th = 1.5 * math.pi + 0.25                                      # the -x side, a little to the back
    d = Vector((-math.sin(th), math.cos(th), 0.0))
    verts, faces, rows = [], [], 14
    bvh = BVHTree.FromObject(kilt, bpy.context.evaluated_depsgraph_get())
    for r in range(rows + 1):
        z = lerp(1.02, 0.60, r / rows)
        w = lerp(0.022, 0.012, r / rows)
        side = Vector((math.cos(th), math.sin(th), 0.0))
        for s in (-1, 1):
            o = Vector((0.0, 0.02, z)) - d * 0.45 + side * w * s
            hit, _n, _i, _d = bvh.ray_cast(o, d, 0.45)
            p = (hit - d * 0.012) if hit is not None else o + d * 0.2
            verts.append(tuple(p))
        if r:
            a = 2 * (r - 1)
            faces.append((a, a + 2, a + 3, a + 1))
    ob = new_obj("tail", verts, faces)
    outward(ob)
    lay = uv_layer(ob)
    me = ob.data
    for f in me.polygons:
        for li in f.loop_indices:
            vi = me.loops[li].vertex_index
            lay.data[li].uv = (lerp(0.90, 0.99, vi % 2), lerp(0.03, 0.38, (vi // 2) / rows))
    return ob


def collar():
    """A broad bead collar (usekh) lying on the shoulders and chest: rays straight down onto the body."""
    n, rows = 64, 7
    c = Vector((head.x, 0.035, 0.0))
    bvh = surface_bvh(body, lambda b: b.split("_")[0] in ("spine", "clav", "neck"))   # never the face or the arms
    verts, faces = [], []
    for r in range(rows + 1):
        for k in range(n):
            th = 2 * math.pi * k / n
            front = max(0.0, -math.cos(th))                        # wider at the front, as worn
            rad = lerp(0.078, 0.175 + 0.035 * front, r / rows)
            x, y = c.x + rad * math.sin(th) * 1.05, c.y - rad * math.cos(th) * (0.95 if front else 0.80)
            o = Vector((x, y, 1.53))
            hit, nrm, _i, _d = bvh.ray_cast(o, Vector((0, 0, -1)), 0.6)
            p = (hit + nrm * 0.012) if hit is not None else Vector((x, y, 1.40))
            verts.append(tuple(p))
    for r in range(rows):
        for k in range(n):
            a, b = r * n + k, r * n + (k + 1) % n
            faces.append((a, a + n, b + n, b))
    ob = new_obj("collar", verts, faces)
    sm = ob.modifiers.new("sm", "SMOOTH"); sm.factor = 0.5; sm.iterations = 2
    apply_mods(ob)
    lay = uv_layer(ob)
    me = ob.data
    for f in me.polygons:
        cc = f.center
        for li in f.loop_indices:
            vi = me.loops[li].vertex_index
            r = vi // n
            t = math.atan2(me.vertices[vi].co.x - c.x, -(me.vertices[vi].co.y - c.y)) % (2 * math.pi)
            tc = math.atan2(cc.x - c.x, -(cc.y - c.y)) % (2 * math.pi)
            if t - tc > math.pi: t -= 2 * math.pi
            if tc - t > math.pi: t += 2 * math.pi
            lay.data[li].uv = ((t + math.pi) / (2 * math.pi), lerp(0.52, 0.70, r / rows))
    return ob


def headcloth_uv(ob):
    """Cylindrical UVs round the head for the striped cloth: u round, v up (0.72..1.0)."""
    lay = uv_layer(ob)
    me = ob.data
    zs = [v.co.z for v in me.vertices]
    z0, z1 = min(zs), max(zs)
    ang = lambda p: math.atan2(p.x - head.x, -(p.y - head.y)) % (2 * math.pi)
    for f in me.polygons:
        tc = ang(f.center)
        for li in f.loop_indices:
            p = me.vertices[me.loops[li].vertex_index].co
            t = ang(p)
            if t - tc > math.pi: t -= 2 * math.pi
            if tc - t > math.pi: t += 2 * math.pi
            lay.data[li].uv = ((t + math.pi) / (2 * math.pi), lerp(0.72, 1.0, (p.z - z0) / (z1 - z0)))


def diadem():
    """A bronze band round the wig at the brow."""
    n = 64
    z = head.z + 0.085
    bvh = BVHTree.FromObject(wig, bpy.context.evaluated_depsgraph_get())
    bvh_b = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    verts, faces = [], []
    for dz in (-0.016, 0.016):
        for k in range(n):
            th = 2 * math.pi * k / n
            d = Vector((-math.sin(th), math.cos(th), 0.0))
            o = Vector((head.x, head.y + 0.01, z + dz)) - d * 0.3
            hits = [h for h in (bvh.ray_cast(o, d, 0.3), bvh_b.ray_cast(o, d, 0.3)) if h[0] is not None]
            hit = min(hits, key=lambda h: h[3])[0] if hits else Vector((head.x, head.y, z + dz)) - d * 0.1
            verts.append(tuple(hit - d * 0.006))
    for k in range(n):
        a, b = k, (k + 1) % n
        faces.append((a, b, b + n, a + n))
    ob = new_obj("diadem", verts, faces)
    outward(ob, centre=(head.x, head.y + 0.01))
    lay = uv_layer(ob)
    me = ob.data
    for f in me.polygons:
        for li in f.loop_indices:
            vi = me.loops[li].vertex_index
            lay.data[li].uv = (lerp(0.0, 1.0, (vi % n) / n), lerp(0.705, 0.715, vi // n))
    return ob


# ---------------------------------------------------------------- the leopard gear texture
def paint_gear(S=1024):
    yy, xx = np.mgrid[0:S, 0:S]
    u = (xx + 0.5) / S
    v = 1.0 - (yy + 0.5) / S
    base = np.zeros((S, S, 3)); metal = np.zeros((S, S)); rough = np.full((S, S), 0.7); hgt = np.zeros((S, S))
    mask = np.zeros((S, S, 3))
    def blur(a, n=2):
        for _ in range(n):
            a = (a + np.roll(a, 1, 0) + np.roll(a, -1, 0) + np.roll(a, 1, 1) + np.roll(a, -1, 1)) / 5
        return a
    fine = blur(rng.random((S, S)), 2)
    gold = np.array([0.80, 0.60, 0.25]); bronze = np.array([0.58, 0.41, 0.22])
    faience = np.array([0.10, 0.42, 0.55]); linen = np.array([0.88, 0.85, 0.77])

    # leopard fur: v 0.0-0.45 (band, shoulder strip and tail)
    L = v < 0.45
    fur = np.array([0.60, 0.40, 0.17]) * (0.9 + 0.2 * fine[..., None])
    belly = np.clip(1 - np.abs((v - 0.21) / 0.21), 0, 1)                  # lighter towards the band's middle
    fur = fur * (0.85 + 0.15 * belly[..., None])
    # rosettes: rings of dark blobs round a darker centre, scattered (tiling in u)
    dark = np.zeros((S, S))
    pts = []
    tries = 0
    while len(pts) < 70 and tries < 20000:
        tries += 1
        p = rng.random(2) * (1.0, 0.45)
        if all(min(abs(p[0] - q[0]), 1 - abs(p[0] - q[0])) ** 2 + ((p[1] - q[1]) * 0.31) ** 2 > (44 / S) ** 2 for q in pts):
            pts.append(p)
    ux, vy = u[L], v[L]
    dk = np.zeros(ux.shape)
    AS = 0.31        # on the body one v unit is ~0.53 m and one u unit ~1.7 m: v distances count 0.31 of u
    def blob(cu, cv, ru, rv):
        du = ((ux - cu + 0.5) % 1.0 - 0.5) * S
        dv = (vy - cv) * AS * S
        return (du / ru) ** 2 + (dv / rv) ** 2 < 1
    for (pu, pv) in pts:
        n_b = int(rng.integers(4, 7))
        rr = rng.uniform(15, 21)
        ph = rng.uniform(0, 2 * math.pi)
        for b in range(n_b):
            a = ph + 2 * math.pi * b / n_b + rng.uniform(-0.25, 0.25)
            cu = pu + rr * math.cos(a) / S; cv = pv + rr * math.sin(a) / (S * AS)
            dk = np.maximum(dk, blob(cu, cv, rng.uniform(5.0, 7.5), rng.uniform(4.0, 6.0)) * 1.0)
        dk = np.maximum(dk, blob(pu, pv, rr * 0.75, rr * 0.75) * 0.28)        # the warmer, darker middle
    for _ in range(90):                                                     # small solid spots between
        dk = np.maximum(dk, blob(rng.random(), rng.random() * 0.45, rng.uniform(3.5, 5.5), rng.uniform(3.5, 5.5)) * 1.0)
    dark[L] = dk
    dark = blur(dark, 1)
    col = fur * (1 - 0.82 * dark[..., None]) + np.array([0.06, 0.04, 0.03]) * 0.82 * dark[..., None]
    base[L] = col[L]; rough[L] = 0.88; hgt[L] = 0.25 * fine[L] + 0.15 * dark[L]
    # the tail's tip is dark
    tip = L & (u > 0.9) & (v < 0.09)
    base[tip] = np.array([0.07, 0.05, 0.04])

    # bead collar: v 0.52-0.70, rows from the neck outwards
    C = (v >= 0.52) & (v < 0.70)
    cr = (v - 0.52) / 0.18 * 7                                   # 0 at the neck .. 7 at the outer edge
    rowi = np.floor(cr).astype(int)
    fy = cr - rowi
    beads = (np.sin(u * 2 * math.pi * 130) * 0.5 + 0.5) * np.sin(math.pi * fy)
    kinds = {0: "gold", 1: "R", 2: "gold", 3: "faience", 4: "G", 5: "gold", 6: "drops"}
    base[C] = gold; metal[C] = 1; rough[C] = 0.35
    for k_, kind in kinds.items():
        m_ = C & (rowi == k_)
        if kind == "R":
            base[m_] = (0.85, 0.85, 0.85); metal[m_] = 0; rough[m_] = 0.45; mask[m_] = (1, 0, 0)
        elif kind == "G":
            base[m_] = (0.85, 0.85, 0.85); metal[m_] = 0; rough[m_] = 0.45; mask[m_] = (0, 1, 0)
        elif kind == "faience":
            base[m_] = faience; metal[m_] = 0; rough[m_] = 0.3
        elif kind == "drops":
            drop = (np.sin(u * 2 * math.pi * 64) > 0.0)
            base[m_ & drop] = faience; metal[m_ & drop] = 0; rough[m_ & drop] = 0.3
    sep = C & ((fy < 0.12) | (fy > 0.88))
    base[sep] = gold * 0.7; metal[sep] = 1; rough[sep] = 0.4; mask[sep] = 0
    hgt[C] = 0.6 * beads[C]

    # diadem: v 0.70-0.72, bronze with a raised middle line
    D = (v >= 0.70) & (v < 0.72)
    base[D] = bronze * (0.95 + 0.15 * fine[D][..., None]); metal[D] = 1; rough[D] = 0.28
    hgt[D] = 0.4 + 0.4 * np.exp(-((v[D] - 0.71) / 0.003) ** 2)

    # striped headcloth: v 0.72-1.0, horizontal stripes of faction colour and gold-linen, fine weave
    Hc = v >= 0.72
    hs = (v - 0.72) / 0.28 * 16
    stripe = (np.floor(hs).astype(int) % 2) == 0
    weave = blur(rng.random((S, S)), 1)
    base[Hc] = linen * (0.92 + 0.1 * weave[Hc][..., None]); rough[Hc] = 0.8; metal[Hc] = 0
    st = Hc & stripe
    base[st] = (0.85, 0.85, 0.85); mask[st] = (1, 0, 0)
    gl = Hc & ~stripe
    base[gl] = np.array([0.86, 0.72, 0.38]) * (0.92 + 0.1 * weave[gl][..., None])
    fold = 0.5 + 0.5 * np.sin((hs - np.floor(hs)) * math.pi)
    hgt[Hc] = 0.25 * fold[Hc] + 0.08 * weave[Hc]

    hb = blur(hgt, 1); k = 6.0
    dx = (np.roll(hb, -1, 1) - np.roll(hb, 1, 1)) * k / 2
    dy = (np.roll(hb, 1, 0) - np.roll(hb, -1, 0)) * k / 2
    nrm = np.stack([-dx, -dy, np.ones_like(hb)], -1); nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    return np.clip(base, 0, 1), np.clip(metal, 0, 1), np.clip(rough, 0.05, 1), nrm, mask


def ca_tone(base, metal):
    """Bring colours into CA's range (the add-on 0.5.8's look report): non-metal at most 0.30 linear luminance (CA's
    whitest linen is 0.28), metal at most 0.20 (CA's bronze and gold 0.11-0.22). Keeps each colour's hue."""
    lin = np.where(base <= 0.04045, base / 12.92, ((base + 0.055) / 1.055) ** 2.4)
    lum = lin @ np.array([0.2126, 0.7152, 0.0722])
    cap = np.where(metal > 0.5, 0.20, 0.30)
    k = 0.55 * cap                                               # soft above k, so weave and folds keep their shading
    out = np.where(lum > k, k + (cap - k) * np.tanh((lum - k) / (cap - k)), lum)
    f = out / np.maximum(lum, 1e-6)
    lin = lin * f[..., None]
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)


def make_material(name, maps, prefix):
    base, metal, rough, nrm, mask = maps
    base = ca_tone(base, metal)
    OUTD = OUT
    def img(nm, rgb, colour):
        H, W = rgb.shape[:2]
        if rgb.ndim == 2:
            rgb = np.repeat(rgb[..., None], 3, -1)
        im = bpy.data.images.new(nm, W, H, alpha=True)
        im.colorspace_settings.name = "sRGB" if colour else "Non-Color"
        im.pixels.foreach_set(np.concatenate([rgb, np.ones((H, W, 1))], -1)[::-1].astype(np.float32).ravel())
        im.update(); im.filepath_raw = f"{OUTD}/{nm}.png"; im.file_format = "PNG"; im.save()
        return im
    m = bpy.data.materials.new(name)
    m.use_nodes = True; nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    def tex(im, label=None):
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = im
        if label: t.name = t.label = label
        return t
    nt.links.new(tex(img(prefix + "_base", base, True)).outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex(img(prefix + "_metal", metal, False)).outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(tex(img(prefix + "_rough", rough, False)).outputs["Color"], bsdf.inputs["Roughness"])
    nm_ = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(tex(img(prefix + "_normal", nrm * 0.5 + 0.5, False)).outputs["Color"], nm_.inputs["Color"])
    nt.links.new(nm_.outputs["Normal"], bsdf.inputs["Normal"])
    tex(img(prefix + "_mask", mask, False), "TW Mask")              # the faction mask of this material (add-on 0.5.7)
    return m


import os
os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------- build
# the scale corselet set (the first armour piece), and a second kilt + belt for the pelt version
cors, straps, belt, kilt, apron = build(body, ca_kilt)
bpy.data.objects.remove(apron, do_unlink=True)
for ob, t in ((cors, 0.005), (straps[0], 0.004), (straps[1], 0.004), (belt, 0.006), (kilt, 0.003)):
    solidify(ob, t)
pelt, pelt_sh = pelt_band()
tl = tail(kilt)
col = collar()
for ob, t in ((pelt, 0.004), (pelt_sh, 0.004), (tl, 0.003), (col, 0.004)):
    solidify(ob, t)
belt2 = belt.copy(); belt2.data = belt.data.copy(); bpy.context.scene.collection.objects.link(belt2)
kilt2 = kilt.copy(); kilt2.data = kilt.data.copy(); bpy.context.scene.collection.objects.link(kilt2)
col2 = col.copy(); col2.data = col.data.copy(); bpy.context.scene.collection.objects.link(col2)
bpy.context.view_layer.update()

# weights: worn pieces from CA's body; kilt and tail from CA's kilt, without the side-flap bones (Skirt or kilt)
on_body = [cors, *straps, belt, belt2, pelt, pelt_sh, col, col2]
for ob in on_body + [kilt, kilt2, tl]:
    ob.parent = None
print("RESULT weights body", ci.weights_from_reference(on_body, [body], arm))
print("RESULT weights kilt", ci.weights_from_reference([kilt, kilt2, tl], [ca_kilt], arm))
for ob in (kilt, kilt2, tl):
    print("RESULT tidy", ob.name, ci.tidy_cloth(ob, arm))

# Helm 1: the striped headcloth on the wig's shape; Helm 2: the wig with a diadem
cloth = wig.copy(); cloth.data = wig.data.copy(); bpy.context.scene.collection.objects.link(cloth)
cloth.name = "headcloth"
for v in cloth.data.vertices:                                 # a little fuller than hair, as cloth over it
    v.co += v.normal * 0.004
headcloth_uv(cloth)
dia = diadem()
solidify(dia, 0.003)
dia.parent = None
print("RESULT weights diadem", ci.weights_from_reference([dia], [wig], arm))

# materials
gear = make_material("leopard_gear", paint_gear(), "leo_gear")
scm = make_material("scale_set", paint_sc(), "leo_scale")
for ob in (pelt, pelt_sh, tl, col, col2, cloth, dia):
    ob.data.materials.clear(); ob.data.materials.append(gear)
for ob in (cors, *straps, belt, belt2, kilt, kilt2):
    ob.data.materials.clear(); ob.data.materials.append(scm)


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


armor1 = join([pelt, pelt_sh, tl, col, belt2, kilt2], "leopard_pelt")
armor2 = join([cors, *straps, belt, kilt, col2], "scale_and_collar")
helm2 = join([wig, dia], "wig_diadem")
tags = {body: ("Body", "1"), cloth: ("Helm", "1"), helm2: ("Helm", "2"), armor1: ("Armor", "1"), armor2: ("Armor", "2"),
        start["Boots"]: ("Boots", "1"), start["Bracelet"]: ("Bracelet", "1")}
for ob, (sl, ver) in tags.items():
    ob.tw_part.slot, ob.tw_part.version = sl, ver
    print("RESULT part", sl, ver, ob.name, tris_of(ob), "triangles", len(ob.data.materials), "material(s)")
bpy.ops.wm.save_as_mainfile(filepath="/home/claude/leopard/leopard_guard.blend")

# export as parts
bpy.ops.object.select_all(action="DESELECT")
for ob in tags:
    ob.select_set(True)
bpy.context.view_layer.objects.active = body
P.output_dir, P.export_name, P.texture_size, P.export_part = EXPORT, "leopard_guard", "1024", "PARTS"
P.faction_mask = None
r = bpy.ops.tw_bridge.export_pharaoh_unit()
print("RESULT export", r, f"{time.time() - t0:.0f}s")
