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
            add_mesh(f'm{mi}p{pi}', pos, nrm, uv, tri, mat)
            pts.append(pos)
    if not pts:
        raise RuntimeError('nothing to render: no model part could be read')
    pts = np.concatenate(pts)
    names, wb, wp = posed[default]
    head_z = float(wp['head'].to_translation()[1]) if 'head' in wp else None   # game y is up
    centre, dist = frame_camera(pts, head_z, job.get('azimuth', -12.0), job.get('elevation', 4.0), job.get('lens', 85.0))
    c = Vector(centre)
    key = light('key', 'AREA', c + Vector((-2.2, -3.0, 2.6)), 1400.0, (1.0, 0.91, 0.80), 1.6); aim(key, c)
    fill = light('fill', 'AREA', c + Vector((3.0, -2.2, 0.6)), 110.0, (0.80, 0.86, 1.0), 3.0); aim(fill, c)
    rim = light('rim', 'AREA', c + Vector((1.2, 3.0, 2.4)), 900.0, (1.0, 0.95, 0.88), 1.2); aim(rim, c)
    world = scene.world or bpy.data.worlds.new('World')
    scene.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value = (0.32, 0.30, 0.28, 1.0)
    bg.inputs['Strength'].default_value = 0.25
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
               'camera_distance': round(dist, 3)}, open(os.path.join(out_dir, 'render.json'), 'w'), indent=1)


if __name__ == '__main__':
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    job_dir, out_dir = argv[0], argv[1]
    try:
        main(job_dir, out_dir)
    except Exception:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, 'error.txt'), 'w', encoding='utf-8') as f:
            f.write(traceback.format_exc())
        sys.exit(1)
