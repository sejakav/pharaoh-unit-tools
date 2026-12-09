"""Renders a unit card inside Blender (run in the background by unit_card_render.py; not meant to be opened by hand).

Written by a separate AI (Claude), not the original author of phar_scan. 7 Dec 2026.

    blender -b --factory-startup --python card_render_blender.py -- <job folder> <output folder>

The job folder holds what unit_card_render.plan() gathered from the game and the mod: each model of the unit
(.rigid_model_v2, LOD 0 only), one diffuse texture per model part, the skeletons' bind poses and the unit's stand clip,
listed in job.json. The models are posed on the CPU (linear blend skinning, as the game does), props are put on their
be_prop bones, and the unit is lit and framed like CA's own cards: the top of the figure 19% down the card, the card
ending below the knees, a slight three-quarter view. Writes icons_big.png (544x1112), icons_medium.png (244x520),
icons.png (136x280) and render.json; on failure, error.txt.
"""
import json
import math
import os
import sys
import traceback

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import rmv2      # noqa: E402  (phar_scan's model reader)
import tw_anim   # noqa: E402

SIZES = {'icons_big': (544, 1112), 'icons_medium': (244, 520), 'icons': (136, 280)}
# 32-byte vertex of CA's static models (props: weapons, shields): checked on the khopesh and shield
STATIC = np.dtype([('pos', '<f2', 4), ('uv', '<f2', 2), ('uv2', '<f2', 2), ('normal', 'u1', 4),
                   ('bitangent', 'u1', 4), ('tangent', 'u1', 4), ('color', 'u1', 4)])
# CA's framing, measured on the Royal Khopesh Guards' card (544x1112): the card spans from mid-shin (0.17 of the
# figure's height) to 1.35 of it, so the top of the head sits 30% down the card and a plume or helmet has room above.
# The figure's height comes from the skeleton (head bone / 0.86), so helmets and plumes do not change the shot.
FRAME_LO, FRAME_HI, HEAD_SHARE = 0.17, 1.35, 0.86
# Renderer 2 (after the first in-game look): 15% closer than CA's own framing, because a figure without a plume or
# helmet otherwise looks small on the card; the top of the head sits 25% down the card, the bottom edge near the knees.
FRAME_LO, FRAME_HI = 0.25, 1.25
# In the stand pose the shield hangs at the soldier's side, edge-on to a camera in front. The upper body (spine_1 and
# everything above it, and the props) is turned this many degrees towards the camera's side, the legs stay planted.
TWIST = 14.0


# ---------------------------------------------------------------- posing

def _local(t, q):
    return Matrix.Translation(Vector(t)) @ Quaternion((q[3], q[0], q[1], q[2])).normalized().to_matrix().to_4x4()


def bind_and_pose(skel, clip, twist=0.0):
    """World matrices (game space) of every bone of `skel`, at bind and in the clip's first frame."""
    names = [b[0] for b in skel['bones']]
    parents = [b[1] for b in skel['bones']]
    bind = next(tw_anim.frames(skel))
    local_b = {n: _local(*bind[i]) for i, n in enumerate(names)}
    local_p = dict(local_b)
    if clip is not None:
        cn = [b[0] for b in clip['bones']]
        fill = {i: bind[names.index(n)] for i, n in enumerate(cn) if n in names}
        fr = next(tw_anim.frames(clip, fill))
        for i, n in enumerate(cn):
            if n in local_p:
                local_p[n] = _local(*fr[i])
    wb, wp = {}, {}
    for i, n in enumerate(names):
        p = parents[i]
        wb[n] = (wb[names[p]] @ local_b[n]) if p >= 0 else local_b[n]
        wp[n] = (wp[names[p]] @ local_p[n]) if p >= 0 else local_p[n]
    if twist and 'spine_1' in wp:   # turn the upper body about the vertical (game y) through spine_1
        upper, i0 = {'spine_1'}, names.index('spine_1')
        for i, n in enumerate(names):
            if i > i0 and parents[i] >= 0 and names[parents[i]] in upper:
                upper.add(n)
        upper |= {n for n in names if n.startswith('be_prop')}
        piv = wp['spine_1'].to_translation()
        T = Matrix.Translation(piv) @ Matrix.Rotation(math.radians(twist), 4, 'Y') @ Matrix.Translation(-piv)
        for n in upper:
            wp[n] = T @ wp[n]
    return names, wb, wp


def to_blender(a):
    """Game axes to Blender's (the add-on's convention: game = (-x, z, -y))."""
    return np.stack([-a[:, 0], -a[:, 2], a[:, 1]], 1)


def posed_part(part, names, wb, wp, attach):
    """(positions, normals, uvs, triangles) of one LOD 0 part, posed, in Blender axes; None for layouts not handled."""
    if part.vertices is not None:                      # skinned (2 or 4 bone weights)
        v = part.vertices
        pos = v['pos'][:, :3].astype(float)
        nrm = v['normal'][:, :3].astype(float) / 127.5 - 1.0
        uv = v['uv'].astype(float)
        bones, w = v['bone'].astype(int), v['weight'].astype(float) / 255.0
        w = w / np.maximum(w.sum(1, keepdims=True), 1e-6)
        D = np.stack([np.array(wp[n] @ wb[n].inverted()) for n in names])
        bones = np.clip(bones, 0, len(names) - 1)
        M = np.einsum('nk,nkij->nij', w, D[bones])
        pos = np.einsum('nij,nj->ni', M, np.c_[pos, np.ones(len(pos))])[:, :3]
        nrm = np.einsum('nij,nj->ni', M[:, :3, :3], nrm)
    elif len(part.raw_vertices) == STATIC.itemsize * part.vertex_count:   # a static prop
        v = np.frombuffer(part.raw_vertices, STATIC)
        pos = v['pos'][:, :3].astype(float)
        nrm = v['normal'][:, :3].astype(float) / 127.5 - 1.0
        uv = v['uv'].astype(float)
        if attach and attach in wp:
            m = np.array(wp[attach])
            pos = pos @ m[:3, :3].T + m[:3, 3]
            nrm = nrm @ m[:3, :3].T
    else:
        return None
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-6)
    tri = part.indices.reshape(-1, 3).astype(int)
    return to_blender(pos), to_blender(nrm), np.c_[uv[:, 0], 1.0 - uv[:, 1]], tri


# ---------------------------------------------------------------- the scene

# Faction colours for parts painted through their colour mask (CA's shields, cloth): the mask's red, green and blue say how
# much of the first, second and third faction colour tints the diffuse. A card is shared by every faction, so these are
# neutral Egyptian ones (red, cream, blue), in Blender's linear colour.
FACTION = [(0.40, 0.025, 0.02), (0.70, 0.60, 0.36), (0.012, 0.045, 0.20)]


def _image(path, colourspace):
    """A texture, or None when it is missing or Blender cannot read it (it would otherwise draw bright pink)."""
    if not path or not os.path.isfile(path):
        return None
    try:
        img = bpy.data.images.load(path)
        img.colorspace_settings.name = colourspace
        if img.size[0] == 0 or not img.has_data:
            bpy.data.images.remove(img)
            return None
        return img
    except RuntimeError:
        return None


def material(name, tex_path, mask_path=None, spec_path=None, gloss_path=None):
    """CA's specular/gloss materials in Blender's Principled BSDF. CA paints metal with a dark diffuse and puts the
    metal's colour in the specular map, so where the specular is bright against the diffuse (6 x (spec - 0.6 x diffuse),
    clamped) it is read as metal of that colour; gloss, where there is a map, becomes roughness (1 - gloss), else 0.5."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Roughness'].default_value = 0.55
    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = 0.35
    img = _image(tex_path, 'sRGB')
    if img is not None:
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = img
        colour = tex.outputs['Color']
        mimg = _image(mask_path, 'Non-Color')
        if mimg is not None:
            mt = nt.nodes.new('ShaderNodeTexImage')
            mt.image = mimg
            sep = nt.nodes.new('ShaderNodeSeparateColor')
            nt.links.new(mt.outputs['Color'], sep.inputs['Color'])
            for k, col in enumerate(FACTION):         # c = mix(c, c * colour_k, mask_k), as the game tints
                mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'
                mul.inputs['Factor'].default_value = 1.0
                nt.links.new(colour, mul.inputs['A']); mul.inputs['B'].default_value = (*col, 1.0)
                mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
                nt.links.new(sep.outputs[k], mix.inputs['Factor'])
                nt.links.new(colour, mix.inputs['A']); nt.links.new(mul.outputs['Result'], mix.inputs['B'])
                colour = mix.outputs['Result']
        simg = _image(spec_path, 'sRGB')
        if simg is not None:
            st = nt.nodes.new('ShaderNodeTexImage'); st.image = simg
            bw = nt.nodes.new('ShaderNodeRGBToBW'); nt.links.new(st.outputs['Color'], bw.inputs['Color'])
            dbw = nt.nodes.new('ShaderNodeRGBToBW'); nt.links.new(colour, dbw.inputs['Color'])
            # metal: bright specular over a dark diffuse (CA's convention); skin and cloth have the reverse
            half = nt.nodes.new('ShaderNodeMath'); half.operation = 'MULTIPLY'; half.inputs[1].default_value = 0.6
            nt.links.new(dbw.outputs['Val'], half.inputs[0])
            sub = nt.nodes.new('ShaderNodeMath'); sub.operation = 'SUBTRACT'
            nt.links.new(bw.outputs['Val'], sub.inputs[0]); nt.links.new(half.outputs['Value'], sub.inputs[1])
            mr = nt.nodes.new('ShaderNodeMath'); mr.operation = 'MULTIPLY'; mr.inputs[1].default_value = 6.0; mr.use_clamp = True
            nt.links.new(sub.outputs['Value'], mr.inputs[0])
            mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
            nt.links.new(mr.outputs['Value'], mix.inputs['Factor'])
            nt.links.new(colour, mix.inputs['A']); nt.links.new(st.outputs['Color'], mix.inputs['B'])
            colour = mix.outputs['Result']
            half_m = nt.nodes.new('ShaderNodeMath'); half_m.operation = 'MULTIPLY'; half_m.inputs[1].default_value = 0.5
            nt.links.new(mr.outputs['Value'], half_m.inputs[0])
            nt.links.new(half_m.outputs['Value'], bsdf.inputs['Metallic'])   # half: the card scene has nothing bright to reflect
        gimg = _image(gloss_path, 'Non-Color')
        if gimg is not None:
            gt = nt.nodes.new('ShaderNodeTexImage'); gt.image = gimg
            inv = nt.nodes.new('ShaderNodeInvert')
            nt.links.new(gt.outputs['Color'], inv.inputs['Color'])
            sepg = nt.nodes.new('ShaderNodeSeparateColor'); nt.links.new(inv.outputs['Color'], sepg.inputs['Color'])
            nt.links.new(sepg.outputs[0], bsdf.inputs['Roughness'])
        else:
            bsdf.inputs['Roughness'].default_value = 0.5
        nt.links.new(colour, bsdf.inputs['Base Color'])
    else:
        bsdf.inputs['Base Color'].default_value = (0.45, 0.42, 0.38, 1.0)
    return m


def add_mesh(name, pos, nrm, uv, tri, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata(pos.tolist(), [], tri.tolist())
    lay = me.uv_layers.new(name='UVMap')
    lay.data.foreach_set('uv', uv[tri.ravel()].astype(np.float32).ravel())
    me.update(calc_edges=True)
    me.validate(clean_customdata=False)
    me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), dtype=bool))
    if len(me.vertices) == len(nrm):
        me.normals_split_custom_set_from_vertices([tuple(n) for n in nrm])
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def light(name, kind, loc, energy, colour, size=1.0):
    ld = bpy.data.lights.new(name, kind)
    ld.energy, ld.color = energy, colour
    if kind == 'AREA':
        ld.size = size
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    bpy.context.scene.collection.objects.link(ob)
    return ob


# Round 10 (separate AI, builder "mountcards", approved by the user 9 Dec 2026): the unit card's lights, shared by the
# foot card (main) and the mounted card (card_mount_blender.py); the portrait keeps its own copy of the old numbers.
# The first lights (key 1400 W, fill 110 W, rim 900 W, world 0.25) made cards about twice as bright as CA's (mean
# luminance of the figure's opaque pixels: Royal Khopesh Guards 0.53 against CA's 0.27) and a black horse grey.
# Directions and colours are unchanged; LIGHT_SCALE and WORLD_STRENGTH were measured against CA's cards (design
# mountcards.md, section 9).
CARD_LIGHTS = (('key', (-2.2, -3.0, 2.6), 1400.0, (1.0, 0.91, 0.80), 1.6),
               ('fill', (3.0, -2.2, 0.6), 110.0, (0.80, 0.86, 1.0), 3.0),
               ('rim', (1.2, 3.0, 2.4), 900.0, (1.0, 0.95, 0.88), 1.2))
LIGHT_SCALE = 0.25      # measured: the figure's mean luminance 1.05x CA's on the Royal Khopesh Guards (was 2.0x)
WORLD_STRENGTH = 0.12   # the ambient fill (was 0.25); it barely moves the means


def figure_luminance(rgba):
    """Mean luminance (Rec. 709, of the stored sRGB values) of the card's opaque pixels: how bright the figure is."""
    a = rgba.reshape(-1, 4)
    m = a[:, 3] > 0.9
    return round(float((a[m, :3] @ np.array([0.2126, 0.7152, 0.0722])).mean()), 4) if m.any() else 0.0


def card_lights(scene, c, k=1.0):
    """The card's three area lights around c (moved out k times, k*k as bright, for a bigger scene) and its world."""
    for name, off, energy, colour, size in CARD_LIGHTS:
        aim(light(name, 'AREA', c + k * Vector(off), energy * LIGHT_SCALE * k * k, colour, size * k), c)
    world = scene.world or bpy.data.worlds.new('World')
    scene.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value = (0.32, 0.30, 0.28, 1.0)
    bg.inputs['Strength'].default_value = WORLD_STRENGTH


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat('-Z', 'Y').to_euler()


def frame_camera(pts, head_z, azimuth, elevation, lens):
    """A camera that frames the figure like CA's cards (FRAME_LO, FRAME_HI above)."""
    zmin = float(pts[:, 2].min())
    h = (head_z - zmin) / HEAD_SHARE if head_z is not None else float(pts[:, 2].max()) - zmin
    z_lo, z_hi = zmin + FRAME_LO * h, zmin + FRAME_HI * h
    span, z_mid = z_hi - z_lo, (z_lo + z_hi) / 2
    seen = pts[(pts[:, 2] >= z_lo) & (pts[:, 2] <= z_hi)]
    cx = (float(seen[:, 0].min()) + float(seen[:, 0].max())) / 2
    cy = (float(seen[:, 1].min()) + float(seen[:, 1].max())) / 2
    W, H = SIZES['icons_big']
    cam_d = bpy.data.cameras.new('card')
    cam_d.lens, cam_d.sensor_fit, cam_d.sensor_height = lens, 'VERTICAL', 24.0
    dist = (span / 2) / math.tan(math.atan(12.0 / lens))
    a, e = math.radians(azimuth), math.radians(elevation)
    cam = bpy.data.objects.new('card', cam_d)
    cam.location = (cx - dist * math.sin(a) * math.cos(e), cy - dist * math.cos(a) * math.cos(e), z_mid + dist * math.sin(e))
    bpy.context.scene.collection.objects.link(cam)
    aim(cam, (cx, cy, z_mid))
    bpy.context.scene.camera = cam
    return (cx, cy, z_mid), dist


def set_engine(scene):
    want = os.environ.get('CARD_ENGINE', '').upper()
    names = ['CYCLES'] if want == 'CYCLES' else ['BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE', 'CYCLES']
    for n in names:
        try:
            scene.render.engine = n
            break
        except TypeError:
            continue
    if scene.render.engine == 'CYCLES':
        scene.cycles.samples = int(os.environ.get('CARD_SAMPLES', '48'))
        scene.cycles.use_denoising = True
    else:
        ee = scene.eevee
        if hasattr(ee, 'taa_render_samples'):
            ee.taa_render_samples = 64
    return scene.render.engine


# ---------------------------------------------------------------- the three sizes

def _weights(n_in, n_out):
    """Area weights for box resampling n_in samples to n_out."""
    W = np.zeros((n_out, n_in))
    s = n_in / n_out
    for o in range(n_out):
        a, b = o * s, (o + 1) * s
        for i in range(int(math.floor(a)), min(int(math.ceil(b)), n_in)):
            W[o, i] = max(0.0, min(b, i + 1) - max(a, i))
    return W / W.sum(1, keepdims=True)


def resample(rgba, w, h):
    """rgba: (H, W, 4) floats, straight alpha. Crops to the new shape's aspect, then averages by area (premultiplied)."""
    H0, W0 = rgba.shape[:2]
    keep = min(W0, round(H0 * w / h))
    x0 = (W0 - keep) // 2
    a = rgba[:, x0:x0 + keep].copy()
    a[..., :3] *= a[..., 3:4]
    out = np.einsum('oh,hwc->owc', _weights(H0, h), a)
    out = np.einsum('ow,hwc->hoc', _weights(keep, w), out)
    al = out[..., 3:4]
    out[..., :3] = np.where(al > 1e-6, out[..., :3] / np.maximum(al, 1e-6), 0.0)
    return np.clip(out, 0, 1)


def save_png(rgba, path):
    h, w = rgba.shape[:2]
    img = bpy.data.images.new(os.path.basename(path), w, h, alpha=True)
    img.pixels.foreach_set(rgba[::-1].astype(np.float32).ravel())   # Blender's rows run bottom-up
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


# ---------------------------------------------------------------- main

def main(job_dir, out_dir):
    job = json.load(open(os.path.join(job_dir, 'job.json'), encoding='utf-8'))
    J = lambda f: os.path.join(job_dir, f)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    scene = bpy.context.scene
    skels = {k: tw_anim.read(J(f)) for k, f in job['skeletons'].items()}
    clip = tw_anim.read(J(job['pose'])) if job.get('pose') else None
    posed = {k: bind_and_pose(s, clip, job.get('twist', TWIST)) for k, s in skels.items()}
    default = job.get('skeleton') or next(iter(skels))
    notes, pts = [], []
    for mi, m in enumerate(job['models']):
        model = rmv2.read(open(J(m['file']), 'rb').read())
        names, wb, wp = posed.get(model.skeleton or default) or posed[default]
        for pi, part in enumerate(model.lods[0].parts):
            got = posed_part(part, names, wb, wp, m.get('attach'))
            if got is None:
                notes.append(f"{m.get('name', m['file'])} part {pi}: vertex layout not handled, left out")
                continue
            pos, nrm, uv, tri = got
            got = {k: (m.get(k) or []) for k in ('textures', 'masks', 'specs', 'glosses')}
            pick = lambda k: J(got[k][pi]) if pi < len(got[k]) and got[k][pi] else None
            mat = material(f'm{mi}p{pi}', pick('textures'), pick('masks'), pick('specs'), pick('glosses'))
            # Round 6 (separate AI, builder "polish"): wound back as in main_portrait; the game-to-Blender axis change
            # is a mirror, so 98.8% of the faces pointed inwards and Cycles rendered the card dark.
            add_mesh(f'm{mi}p{pi}', pos, nrm, uv, np.ascontiguousarray(tri[:, ::-1]), mat)
            pts.append(pos)
    if not pts:
        raise RuntimeError('nothing to render: no model part could be read')
    pts = np.concatenate(pts)
    names, wb, wp = posed[default]
    head_z = float(wp['head'].to_translation()[1]) if 'head' in wp else None   # game y is up
    centre, dist = frame_camera(pts, head_z, job.get('azimuth', -12.0), job.get('elevation', 4.0), job.get('lens', 85.0))
    card_lights(scene, Vector(centre))   # round 10 (separate AI, mountcards): dimmed to CA's brightness, shared
    engine = set_engine(scene)
    r = scene.render
    r.resolution_x, r.resolution_y = SIZES['icons_big']
    r.resolution_percentage = 100
    r.film_transparent = True
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGBA'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    os.makedirs(out_dir, exist_ok=True)
    raw = os.path.join(out_dir, '_render.png')
    r.filepath = raw
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(raw)
    w, h = img.size
    rgba = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]
    bpy.data.images.remove(img)
    os.remove(raw)
    for name, (cw, ch) in SIZES.items():
        save_png(rgba if (cw, ch) == (w, h) else resample(rgba, cw, ch), os.path.join(out_dir, name + '.png'))
    json.dump({'engine': engine, 'blender': bpy.app.version_string, 'notes': notes, 'models': len(job['models']),
               'camera_distance': round(dist, 3), 'luminance': figure_luminance(rgba)},   # mountcards: brightness
              open(os.path.join(out_dir, 'render.json'), 'w'), indent=1)


# ---------------------------------------------------------------- clip previews (roadmap A4)
# Added 8 Dec 2026 by a separate AI (Claude). A job with "kind": "clip" (anim_preview.py in the unit editor) renders a
# short looping preview of the unit playing one clip: grey Workbench, PREVIEW_SIZE, `fps` frames a second, the root's
# travel taken off so the soldier stays in view while a ground of stripes moves under him at the clip's own pace
# (feet that slide show against the stripes). Frames at a blow (job "impacts", seconds) get a red border and are held
# a little longer; a strip along the bottom shows where the loop is, with the blows marked red. Writes preview.png
# (an animated PNG, anim_png.py) and preview.json; on failure, error.txt.

PREVIEW_SIZE = (240, 320)
PREVIEW_FPS = 10.0
BLOW_HOLD_MS = 300                 # extra time a blow frame stays on screen
STRIPE_M = 0.5                     # ground stripes every half metre
GREYS = 248                        # palette: 0..247 greys, then the marks
RED, WHITE, DARK = 248, 249, 250


def clip_pose(names, parents, bind, clip_frame, cn):
    """World matrices (game space) of every bone with the clip's frame applied (bones the clip lacks stay at bind)."""
    local = {n: _local(*bind[i]) for i, n in enumerate(names)}
    if clip_frame is not None:
        for i, n in enumerate(cn):
            if n in local:
                local[n] = _local(*clip_frame[i])
    w = {}
    for i, n in enumerate(names):
        p = parents[i]
        w[n] = (w[names[p]] @ local[n]) if p >= 0 else local[n]
    return w


class _Skin:
    """One LOD 0 part, ready to be posed again and again."""

    def __init__(self, part, names, attach):
        self.attach, self.static = attach, part.vertices is None
        if not self.static:
            v = part.vertices
            self.pos = np.c_[v['pos'][:, :3].astype(float), np.ones(len(v))]
            self.bones = np.clip(v['bone'].astype(int), 0, len(names) - 1)
            w = v['weight'].astype(float) / 255.0
            self.w = w / np.maximum(w.sum(1, keepdims=True), 1e-6)
        else:
            v = np.frombuffer(part.raw_vertices, STATIC)
            self.pos = v['pos'][:, :3].astype(float)
        self.tri = part.indices.reshape(-1, 3).astype(int)

    def posed(self, names, inv_bind, world, shift):
        """Positions in game space, shifted by `shift` (4x4 numpy, the root's travel taken off)."""
        if self.static:
            m = shift @ np.array(world[self.attach]) if self.attach in world else shift
            return self.pos @ m[:3, :3].T + m[:3, 3]
        D = np.stack([shift @ np.array(world[n]) @ inv_bind[n] for n in names])
        M = np.einsum('nk,nkij->nij', self.w, D[self.bones])
        return np.einsum('nij,nj->ni', M, self.pos)[:, :3]


def _material(name, rgb):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    return m


def _ground(span):
    """A floor and a set of stripes across the soldier's forward direction (Blender -y is the game's forward)."""
    floor = bpy.data.meshes.new('floor')
    s, f = span, 3 * span
    floor.from_pydata([(-f, -f, -0.002), (f, -f, -0.002), (f, f, -0.002), (-f, f, -0.002)], [], [(0, 1, 2, 3)])
    fo = bpy.data.objects.new('floor', floor)
    fo.data.materials.append(_material('floor', (0.62, 0.62, 0.60)))
    bpy.context.scene.collection.objects.link(fo)
    verts, faces = [], []
    n = int(2 * s / STRIPE_M) + 2
    for k in range(n):
        y = -s + k * STRIPE_M
        b = len(verts)
        verts += [(-s, y - 0.03, 0.0), (s, y - 0.03, 0.0), (s, y + 0.03, 0.0), (-s, y + 0.03, 0.0)]
        faces.append((b, b + 1, b + 2, b + 3))
    me = bpy.data.meshes.new('stripes')
    me.from_pydata(verts, [], faces)
    so = bpy.data.objects.new('stripes', me)
    so.data.materials.append(_material('stripes', (0.38, 0.38, 0.37)))
    bpy.context.scene.collection.objects.link(so)
    return so


def _preview_scene(scene, size):
    scene.render.engine = 'BLENDER_WORKBENCH'
    sh = scene.display.shading
    sh.light, sh.color_type = 'STUDIO', 'MATERIAL'
    sh.show_shadows = True
    sh.shadow_intensity = 0.35
    sh.show_cavity = False
    scene.display.render_aa = '8'
    world = scene.world or bpy.data.worlds.new('World')
    scene.world = world
    world.color = (0.80, 0.80, 0.79)
    r = scene.render
    r.resolution_x, r.resolution_y = size
    r.resolution_percentage = 100
    r.film_transparent = False
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'


def _render_grey(scene, path):
    """The frame as rows of grey palette indices (0..GREYS-1), top row first."""
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]
    bpy.data.images.remove(img)
    os.remove(path)
    lum = px[..., 0] * 0.2126 + px[..., 1] * 0.7152 + px[..., 2] * 0.0722
    return np.clip(np.round(lum * (GREYS - 1)), 0, GREYS - 1).astype(np.uint8)


def _marks(g, k, n, blows, blow_frames):
    """Red border on blow frames; along the bottom a strip with the play position and the blows."""
    h, w = g.shape
    g = g.copy()
    if k in blow_frames:
        b = 5
        g[:b], g[-b:], g[:, :b], g[:, -b:] = RED, RED, RED, RED
    y0 = h - 9 if k not in blow_frames else h - 14
    g[y0:y0 + 4, 8:w - 8] = DARK
    for t in blows:
        x = 8 + int(round(t * (w - 17)))
        g[y0 - 2:y0 + 6, max(8, x - 1):x + 2] = RED
    x = 8 + int(round((k / max(1, n - 1)) * (w - 17)))
    g[y0:y0 + 4, 8:x + 1] = WHITE
    return g


def main_clip(job_dir, out_dir):
    sys.path.insert(0, HERE)
    import anim_png
    job = json.load(open(os.path.join(job_dir, 'job.json'), encoding='utf-8'))
    J = lambda f: os.path.join(job_dir, f)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    scene = bpy.context.scene
    size = tuple(job.get('size') or PREVIEW_SIZE)
    fps = float(job.get('fps') or PREVIEW_FPS)
    skels = {k: tw_anim.read(J(f)) for k, f in job['skeletons'].items()}
    clip = tw_anim.read(J(job['clip']))
    cn = [b[0] for b in clip['bones']]
    clip_frames = []
    secs = max(0.0, (len(clip['parts'][0][1]) - 1) / clip['fps']) if clip['parts'][0][1] else 0.0
    default = job.get('skeleton') or next(iter(skels))
    rigs = {}
    for k, s in skels.items():
        names = [b[0] for b in s['bones']]
        parents = [b[1] for b in s['bones']]
        bind = next(tw_anim.frames(s))
        fill = {i: bind[names.index(n)] for i, n in enumerate(cn) if n in names}
        frs = list(tw_anim.frames(clip, fill))
        wb = clip_pose(names, parents, bind, None, cn)
        rigs[k] = (names, parents, bind, frs, {n: np.array(wb[n].inverted()) for n in names})
        if k == default:
            clip_frames = frs
    n_out = max(1, int(math.floor(secs * fps + 1e-6)) + 1) if secs > 0 else 1
    n_out = min(n_out, int(job.get('max_frames') or 120))
    times = [min(secs, k / fps) for k in range(n_out)] if n_out > 1 else [0.0]
    src = lambda t: min(len(clip_frames) - 1, int(round(t * clip['fps'])))
    skins, notes = [], []
    for mi, m in enumerate(job['models']):
        model = rmv2.read(open(J(m['file']), 'rb').read())
        sk = model.skeleton if model.skeleton in rigs else default
        for pi, part in enumerate(model.lods[0].parts):
            if part.vertices is None and len(part.raw_vertices) != STATIC.itemsize * part.vertex_count:
                notes.append(f"{m.get('name', m['file'])} part {pi}: vertex layout not handled, left out")
                continue
            skins.append((sk, _Skin(part, rigs[sk][0], m.get('attach'))))
    if not skins:
        raise RuntimeError('nothing to render: no model part could be read')
    # every frame posed first: the camera frames all of them
    posed, travel = [], []
    in_place = job.get('in_place', True)
    for t in times:
        worlds = {}
        for k, (names, parents, bind, frs, _ib) in rigs.items():
            worlds[k] = clip_pose(names, parents, bind, frs[src(t)], cn)
        root = worlds[default].get('animroot')
        r = root.to_translation() if root is not None else Vector((0, 0, 0))
        travel.append((r.x, r.z))
        shift = np.eye(4)
        if in_place:
            shift[0, 3], shift[2, 3] = -r.x, -r.z
        posed.append([to_blender(sk.posed(rigs[k][0], rigs[k][4], worlds[k], shift)) for k, sk in skins])
    allpts = np.concatenate([np.concatenate(p) for p in posed])
    lo, hi = allpts.min(0), allpts.max(0)
    grey = _material('unit', (0.55, 0.55, 0.55))
    obs = []
    for j, (k, sk) in enumerate(skins):
        me = bpy.data.meshes.new(f'p{j}')
        me.from_pydata(posed[0][j].tolist(), [], sk.tri[:, ::-1].tolist())   # coordinator: same mirror winding fix as the card and portrait jobs (polish)
        me.update(calc_edges=True)
        me.validate(clean_customdata=False)
        me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), dtype=bool))
        me.materials.append(grey)
        ob = bpy.data.objects.new(f'p{j}', me)
        scene.collection.objects.link(ob)
        obs.append(ob)
    zmin = float(lo[2])
    span = float(max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]))
    stripes = _ground(max(6.0, 3 * span))
    stripes.location.z = zmin + 0.001
    stripes.parent = None
    for ob in bpy.data.objects:
        if ob.name == 'floor':
            ob.location.z = zmin
    # camera: a three-quarter front view that holds every frame
    az, el, lens = math.radians(job.get('azimuth', -35.0)), math.radians(job.get('elevation', 12.0)), 50.0
    c = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2))
    cam_d = bpy.data.cameras.new('preview')
    cam_d.lens, cam_d.sensor_fit, cam_d.sensor_height = lens, 'VERTICAL', 24.0
    cam = bpy.data.objects.new('preview', cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam
    view = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))   # from the target
    half_v = math.atan(12.0 / lens)
    half_h = math.atan(math.tan(half_v) * size[0] / size[1])
    fwd = -view
    right = fwd.cross(Vector((0, 0, 1))).normalized()
    up = right.cross(fwd).normalized()
    pick = allpts[:: max(1, len(allpts) // 40000)] - np.array(c)
    a_f, a_u, a_r = pick @ np.array(fwd), np.abs(pick @ np.array(up)), np.abs(pick @ np.array(right))
    dist = float(np.max(np.maximum(a_u / math.tan(half_v), a_r / math.tan(half_h)) * 1.06 - a_f))
    cam.location = c + view * max(dist, 1.0)
    aim(cam, c)
    _preview_scene(scene, size)
    impacts = [float(x) for x in (job.get('impacts') or []) if 0.0 <= float(x) <= secs + 1e-6]
    blow_frames = {min(range(n_out), key=lambda k: abs(times[k] - t)) for t in impacts} if n_out > 1 else set()
    os.makedirs(out_dir, exist_ok=True)
    frames_out, delays = [], []
    tmp = os.path.join(out_dir, '_frame.png')
    for k in range(n_out):
        for j, ob in enumerate(obs):
            ob.data.vertices.foreach_set('co', posed[k][j].astype(np.float32).ravel())
            ob.data.update()
        if in_place:   # the ground moves back under the soldier as far as he travelled
            gx, gz = travel[k][0] - travel[0][0], travel[k][1] - travel[0][1]
            off = to_blender(np.array([[gx, 0.0, gz]]))[0]
            stripes.location.y = (-off[1]) % STRIPE_M
        g = _render_grey(scene, tmp)
        g = _marks(g, k, n_out, [t / secs for t in impacts] if secs else [], blow_frames)
        frames_out.append([bytes(row) for row in g])
        delays.append(1000.0 / fps + (BLOW_HOLD_MS if k in blow_frames else 0))
    palette = [(round(255 * (i / (GREYS - 1))),) * 3 for i in range(GREYS)] + [(220, 30, 30), (255, 255, 255), (60, 60, 60)]
    nbytes = anim_png.write(os.path.join(out_dir, 'preview.png'), frames_out, palette, delays)
    json.dump({'kind': 'clip', 'blender': bpy.app.version_string, 'frames': n_out, 'fps': fps, 'seconds': round(secs, 3),
               'impacts': impacts, 'blow_frames': sorted(blow_frames), 'size': list(size), 'bytes': nbytes,
               'travel_m': round(math.hypot(travel[-1][0] - travel[0][0], travel[-1][1] - travel[0][1]), 3),
               'notes': notes}, open(os.path.join(out_dir, 'preview.json'), 'w'), indent=1)


# ---------------------------------------------------------------- general portraits (roadmap D8 P1)
# Added 8 Dec 2026 by a separate AI (Claude, builder "portrait"). A job with "kind": "portrait" (unit_card_render.
# render_portrait) is the card's job plus "sizes" {portrait folder: [w, h]} read from CA's own portraits: the same unit,
# textures, stand pose and lights, but a head-and-shoulders camera: from the chest (PORTRAIT_LO of the figure's height)
# to just above the head (PORTRAIT_HI), centred on the head bone, a slight three-quarter view, transparent background.
# Rendered once at the largest size and scaled down to the others; writes <folder with / as _>.png and portrait.json.
PORTRAIT_LO, PORTRAIT_HI = 0.62, 1.04   # renderer 1 (head and shoulders); kept for reference
# Renderer 2 (round 10, a separate AI, builder "mountcards", from CA's own portraits of six generic generals read from
# the game): CA's portholes (675x1016) and portholes/large (1350x2032) show the WHOLE general, standing, from the ankles
# to a little above the head (the top of the skull about 18% down the picture), near-frontal, empty-handed; the
# minspec_portholes (568x600) show him from the waist up (skull top about 28% down). So each folder gets its framing
# (PORTRAIT_FRAMES: bottom edge as a share of the figure's height above the ground, skull top share), weapons and
# shields (models at attach points) are left out and the upper body is not turned, as on CA's, and the card's lights (card_lights, dimmed to CA's
# brightness) light it. Rendered once per framing at its largest size, the others scaled from it.
PORTRAIT_FRAMES = {'full': (0.07, 0.18), 'bust': (0.47, 0.25)}
PORTRAIT_FRAME_OF = {'minspec_portholes': 'bust'}   # every other folder (portholes, portholes/large): full


def main_portrait(job_dir, out_dir):
    job = json.load(open(os.path.join(job_dir, 'job.json'), encoding='utf-8'))
    J = lambda f: os.path.join(job_dir, f)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    scene = bpy.context.scene
    skels = {k: tw_anim.read(J(f)) for k, f in job['skeletons'].items()}
    clip = tw_anim.read(J(job['pose'])) if job.get('pose') else None
    posed = {k: bind_and_pose(s, clip, job.get('portrait_twist', 0.0)) for k, s in skels.items()}   # CA's stand square on
    default = job.get('skeleton') or next(iter(skels))
    notes, pts, held = [], [], []
    for mi, m in enumerate(job['models']):
        if m.get('attach') and not job.get('portrait_props'):   # CA's general portraits hold nothing
            held.append(m.get('name') or m['file'])
            continue
        model = rmv2.read(open(J(m['file']), 'rb').read())
        names, wb, wp = posed.get(model.skeleton or default) or posed[default]
        for pi, part in enumerate(model.lods[0].parts):
            got = posed_part(part, names, wb, wp, m.get('attach'))
            if got is None:
                notes.append(f"{m.get('name', m['file'])} part {pi}: vertex layout not handled, left out")
                continue
            pos, nrm, uv, tri = got
            got = {k: (m.get(k) or []) for k in ('textures', 'masks', 'specs', 'glosses')}
            pick = lambda k: J(got[k][pi]) if pi < len(got[k]) and got[k][pi] else None
            # tri[:, ::-1]: the game-to-Blender axis change is a mirror, so the faces would point inwards; Cycles then
            # turns the (correct) shading normals round and the figure renders dark. Wound back here.
            add_mesh(f'm{mi}p{pi}', pos, nrm, uv, np.ascontiguousarray(tri[:, ::-1]),
                     material(f'm{mi}p{pi}', pick('textures'), pick('masks'), pick('specs'), pick('glosses')))
            pts.append(pos)
    if held:
        notes.append('left out as on CA\'s portraits (he holds nothing): ' + ', '.join(held))
    if not pts:
        raise RuntimeError('nothing to render: no model part could be read')
    pts = np.concatenate(pts)
    sizes = {f: tuple(int(x) for x in s) for f, s in job['sizes'].items()}
    names, wb, wp = posed[default]
    zmin = float(pts[:, 2].min())
    if 'head' in wp:
        head = to_blender(np.array([list(wp['head'].to_translation())]))[0]   # game y is up
        h = (float(head[2]) - zmin) / HEAD_SHARE
        skull = float(head[2]) + 0.13 * h / 1.86   # the top of the skull: 0.13 m above the head bone on a 1.86 m man
    else:   # no head bone: the top of the model
        h = float(pts[:, 2].max()) - zmin
        skull = zmin + 0.93 * h
        notes.append('no head bone: framed on the top of the model')
    if 'root' in wp:
        hips = to_blender(np.array([list(wp['root'].to_translation())]))[0]
        mid = (hips + head) / 2 if 'head' in wp else hips   # between hips and head: CA's portraits centre the body
        cx, cy = float(mid[0]), float(mid[1])
    else:
        cx, cy = float(pts[:, 0].mean()), float(pts[:, 1].mean())
    lens = job.get('portrait_lens', 85.0)
    a, e = math.radians(job.get('portrait_azimuth', -8.0)), math.radians(job.get('portrait_elevation', 2.0))
    card_lights(scene, Vector((cx, cy, zmin + 0.5 * h)))   # the card's lights (round 10: dimmed to CA's brightness)
    engine = set_engine(scene)
    r = scene.render
    r.resolution_percentage = 100
    r.film_transparent = True
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGBA'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    os.makedirs(out_dir, exist_ok=True)
    frames, cam = {}, None
    for kind in ('full', 'bust'):
        group = {f: s for f, s in sizes.items() if PORTRAIT_FRAME_OF.get(f, 'full') == kind}
        if not group:
            continue
        W, H = max(group.values(), key=lambda s: s[0] * s[1])
        lo_share, top_share = PORTRAIT_FRAMES[kind]
        z_lo = zmin + lo_share * h
        span = (skull - z_lo) / (1.0 - top_share)
        z_hi, z_mid = z_lo + span, z_lo + span / 2
        cam_d = bpy.data.cameras.new(f'portrait_{kind}')
        cam_d.lens, cam_d.sensor_fit, cam_d.sensor_height = lens, 'VERTICAL', 24.0
        dist = (span / 2) / math.tan(math.atan(12.0 / lens))
        cam = bpy.data.objects.new(f'portrait_{kind}', cam_d)
        cam.location = (cx - dist * math.sin(a) * math.cos(e), cy - dist * math.cos(a) * math.cos(e), z_mid + dist * math.sin(e))
        scene.collection.objects.link(cam)
        aim(cam, (cx, cy, z_mid))
        scene.camera = cam
        r.resolution_x, r.resolution_y = W, H
        raw = os.path.join(out_dir, '_render.png')
        r.filepath = raw
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(raw)
        w, hh = img.size
        rgba = np.array(img.pixels[:], dtype=np.float32).reshape(hh, w, 4)[::-1]
        bpy.data.images.remove(img)
        os.remove(raw)
        for folder, (pw, ph) in group.items():
            save_png(rgba if (pw, ph) == (w, hh) else resample(rgba, pw, ph),
                     os.path.join(out_dir, folder.replace('/', '_') + '.png'))
        frames[kind] = {'frame_m': [round(z_lo, 3), round(z_hi, 3)], 'camera_distance': round(dist, 3),
                        'luminance': figure_luminance(rgba), 'folders': sorted(group)}
    full = frames.get('full') or next(iter(frames.values()))
    json.dump({'kind': 'portrait', 'engine': engine, 'blender': bpy.app.version_string, 'notes': notes,
               'sizes': {f: list(s) for f, s in sizes.items()}, 'frames': frames,
               'camera_distance': full['camera_distance'], 'frame_m': full['frame_m']},
              open(os.path.join(out_dir, 'portrait.json'), 'w'), indent=1)


# ---------------------------------------------------------------- CA's parts library pictures (round 10)
# Added 8 Dec 2026 by a separate AI (Claude, builder "armoury"); see armoury.py and docs/designs/armoury.md.
# A job with "kind": "thumbs" lists parts (one model, LOD 0, and its diffuse per part, unposed: a weapon in its prop
# bone's frame, a helmet where it sits on the bind pose). Each is drawn alone, in the fast Workbench renderer with
# its texture, from a three-quarter view, and written as <id>.png (size x size, transparent background).

def _thumb_material(name, tex_path):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    img = _image(tex_path, 'sRGB')
    if img is not None:
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = img
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        nt.nodes.active = tex
    else:
        bsdf.inputs['Base Color'].default_value = (0.55, 0.50, 0.44, 1.0)
    m.diffuse_color = (0.55, 0.50, 0.44, 1.0)
    return m


def main_thumbs(job_dir, out_dir):
    job = json.load(open(os.path.join(job_dir, 'job.json'), encoding='utf-8'))
    J = lambda f: os.path.join(job_dir, f)
    scene = bpy.context.scene
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    scene.render.engine = 'BLENDER_WORKBENCH'
    sh = scene.display.shading
    sh.light, sh.color_type = 'STUDIO', 'TEXTURE'
    sh.show_specular_highlight = True
    if hasattr(sh, 'show_cavity'):
        sh.show_cavity = True
    size = int(job.get('size') or 128)
    r = scene.render
    r.resolution_x = r.resolution_y = size * 2     # drawn at twice the size, then averaged down (smooth edges)
    r.resolution_percentage = 100
    r.film_transparent = True
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGBA'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.exposure = 0.6          # CA's diffuse maps are dark (metal colour lives in the specular)
    cam_d = bpy.data.cameras.new('thumb')
    cam_d.type = 'ORTHO'
    cam = bpy.data.objects.new('thumb', cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam
    os.makedirs(out_dir, exist_ok=True)
    done = []
    for it in job['items']:
        obs = []
        try:
            model = rmv2.read(open(J(it['file']), 'rb').read())
            pts = []
            for pi, part in enumerate(model.lods[0].parts):
                if part.vertices is not None:
                    v = part.vertices
                    pos, uv = v['pos'][:, :3].astype(float), v['uv'].astype(float)
                    nrm = v['normal'][:, :3].astype(float) / 127.5 - 1.0
                elif len(part.raw_vertices) == STATIC.itemsize * part.vertex_count:
                    v = np.frombuffer(part.raw_vertices, STATIC)
                    pos, uv = v['pos'][:, :3].astype(float), v['uv'].astype(float)
                    nrm = v['normal'][:, :3].astype(float) / 127.5 - 1.0
                else:
                    continue
                nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-6)
                tri = part.indices.reshape(-1, 3).astype(int)
                tex = (it.get('textures') or [])
                mat = _thumb_material(f"t{it['id']}{pi}", J(tex[pi]) if pi < len(tex) and tex[pi] else None)
                P = to_blender(pos)
                obs.append(add_mesh(f"t{it['id']}{pi}", P, to_blender(nrm), np.c_[uv[:, 0], 1.0 - uv[:, 1]],
                                    np.ascontiguousarray(tri[:, ::-1]), mat))
                pts.append(P)
            if not pts:
                continue
            P = np.concatenate(pts)
            lo, hi = P.min(0), P.max(0)
            c = Vector(((lo + hi) / 2).tolist())
            ext = float(np.max(hi - lo))
            d = Vector((-0.55, -1.0, 0.45)).normalized()     # three-quarter view from the front left, a bit above
            if it.get('kind') == 'shield':   # a shield from its face: along its thin axis, away from the handle
                q0 = P - P.mean(0)            # (the handle sticks out at the back, so the far side from it is the face)
                w0, v0 = np.linalg.eigh(q0.T @ q0)
                t = v0[:, int(np.argmin(w0))]
                proj = P @ t
                if proj.max() - proj.mean() > proj.mean() - proj.min():
                    t = -t
                d = (Vector(t.tolist()) + Vector((-0.25, -0.25, 0.2))).normalized()
            cam.location = c + d * (ext * 3 + 1.0)
            aim(cam, c)
            # fit the ortho view to the part as seen from the camera
            R = cam.rotation_euler.to_matrix().inverted()   # matrix_world is stale until the scene updates
            q = np.array([tuple(R @ (Vector(p) - c)) for p in P[::max(1, len(P) // 4000)]])
            xy = q[:, :2] - q[:, :2].mean(0)
            w_, v_ = np.linalg.eigh(xy.T @ xy)
            if it.get('held') and w_.max() > 6 * max(w_.min(), 1e-9):   # a long weapon: along the diagonal, bigger
                ax = v_[:, int(np.argmax(w_))]
                roll = math.atan2(ax[1], ax[0]) - math.radians(45.0)
                cam.rotation_euler = (cam.rotation_euler.to_matrix() @
                                      Matrix.Rotation(roll, 3, 'Z')).to_euler()
                R = cam.rotation_euler.to_matrix().inverted()
                q = np.array([tuple(R @ (Vector(p) - c)) for p in P[::max(1, len(P) // 4000)]])
            cam_d.ortho_scale = max(float(np.ptp(q[:, 0])), float(np.ptp(q[:, 1])), 1e-3) * 1.12
            cam_d.clip_end = ext * 8 + 10.0
            raw = os.path.join(out_dir, f"_{it['id']}.png")
            r.filepath = raw
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load(raw)
            w, h = img.size
            rgba = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]
            bpy.data.images.remove(img)
            os.remove(raw)
            save_png(resample(rgba, size, size), os.path.join(out_dir, it['id'] + '.png'))
            done.append(it['id'])
        finally:
            for ob in obs:
                me = ob.data
                bpy.data.objects.remove(ob, do_unlink=True)
                bpy.data.meshes.remove(me)
    if not done and job['items']:
        raise RuntimeError('no part could be drawn')


if __name__ == '__main__':
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    job_dir, out_dir = argv[0], argv[1]
    try:
        kind = json.load(open(os.path.join(job_dir, 'job.json'), encoding='utf-8')).get('kind')   # A4 (separate AI)
        {'clip': main_clip, 'portrait': main_portrait,   # portrait: D8 P1 (separate AI)
         'thumbs': main_thumbs}.get(kind, main)(job_dir, out_dir)   # thumbs: CA's parts library (separate AI, armoury)
    except Exception:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, 'error.txt'), 'w', encoding='utf-8') as f:
            f.write(traceback.format_exc())
        sys.exit(1)
