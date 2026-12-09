"""Renders a mounted unit's card inside Blender: the rider on his horse or camel, or a chariot with its team and crew.

Written 9 Dec 2026 by a separate AI (Claude, builder "mountcards"), not by this toolkit's author. Design:
docs/designs/mountcards.md. Run in the background by unit_card_render.render() for a job that unit_card_mount.extend()
made (it has "groups"); not meant to be opened by hand:

    blender -b --factory-startup --python card_mount_blender.py -- <job folder> <output folder>

Each group is a set of models on one skeleton in the first frame of one clip (or the skeleton's bind pose), placed at
the origin or at a bone of an earlier group (a horse at the chariot's ap_draughtposition_<i>, a crewman at his
ap_crewposition_<n>); "unturn" turns a group so that its animroot faces forwards (CA's chariots face -z at bind).
Posing, materials, lights and the three card sizes are card_render_blender's (the foot card), so both kinds of card
look alike. The camera is a three-quarter front view framed on the focus figure (the rider, or the chosen crewman): the
top of his head job.frame.top_share down the card, the card's bottom edge frame.bottom metres above the ground.
Writes icons_big.png, icons_medium.png, icons.png and render.json (with the posed bone positions the tests read);
on failure, error.txt.
"""
import json
import math
import os
import sys
import traceback

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import card_render_blender as crb   # noqa: E402  (the foot card: posing, materials, lights, sizes)
import rmv2      # noqa: E402
import tw_anim   # noqa: E402

HEAD_TOP_M = 0.13          # the top of the head above the head bone (CA's humanoid01: about 0.12-0.15 m)
FOOT_SPAN_M = 1.84         # the foot card's span (FRAME_LO..FRAME_HI of a 1.6 m head): lights are scaled from it
REPORT = ('animroot', 'root', 'spine_0', 'spine_1', 'spine_2', 'neck_0', 'head', 'foot_left', 'foot_right', 'hand_right',
          'chassis_0', 'pivot_0')


def pose(skel, clip, twist=0.0):
    """(names, bind world, posed world) in game space, as card_render_blender.bind_and_pose, but a clip with bones the
    skeleton lacks (CA's chariot crew clips carry humanoid01s' kilt bones) is read too: those bones stay at rest."""
    names = [b[0] for b in skel['bones']]
    parents = [b[1] for b in skel['bones']]
    bind = next(tw_anim.frames(skel))
    local_b = {n: crb._local(*bind[i]) for i, n in enumerate(names)}
    local_p = dict(local_b)
    if clip is not None:
        cn = [b[0] for b in clip['bones']]
        fill = {i: (bind[names.index(n)] if n in names else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)))
                for i, n in enumerate(cn)}
        fr = next(tw_anim.frames(clip, fill))
        for i, n in enumerate(cn):
            if n in local_p:
                local_p[n] = crb._local(*fr[i])
    wb, wp = {}, {}
    for i, n in enumerate(names):
        p = parents[i]
        wb[n] = (wb[names[p]] @ local_b[n]) if p >= 0 else local_b[n]
        wp[n] = (wp[names[p]] @ local_p[n]) if p >= 0 else local_p[n]
    if twist and 'spine_1' in wp:   # as the foot card: the upper body turned towards the camera (not used by default)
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


def alpha_mode(part):
    """The model part's alpha mode (its material's int 0: 0 off, 1 or more on; CA's manes, tails, tassels and
    feathers are cut out of their diffuse's alpha this way)."""
    for k, v in getattr(part.material, 'ints', None) or []:
        if k == 0:
            return int(v)
    return 0


def cut_out(mat):
    """Cut the material out where its diffuse's alpha is clear (as the game does for an alpha model); the foot
    card's material() leaves alpha alone."""
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    tex = next((n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image is not None
                and n.image.colorspace_settings.name == 'sRGB'), None)   # the diffuse is the first sRGB image
    if bsdf is None or tex is None or 'Alpha' not in bsdf.inputs:
        return False
    nt.links.new(tex.outputs['Alpha'], bsdf.inputs['Alpha'])
    for attr, val in (('surface_render_method', 'DITHERED'), ('blend_method', 'CLIP')):   # Eevee (old and new)
        if hasattr(mat, attr):
            try:
                setattr(mat, attr, val)
            except (TypeError, ValueError):
                pass
    return True


def _blender_point(m):
    return [round(float(x), 4) for x in crb.to_blender(np.array([list(m.to_translation())]))[0]]


def main(job_dir, out_dir):
    job = json.load(open(os.path.join(job_dir, 'job.json'), encoding='utf-8'))
    J = lambda f: os.path.join(job_dir, f)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    scene = bpy.context.scene
    frame = dict({'azimuth': -20.0, 'elevation': 8.0, 'lens': 85.0, 'top_share': 0.22, 'bottom': 0.45, 'lean': 0.0},
                 **(job.get('frame') or {}))
    notes, pts, placed, report, bounds, cut = [], [], [], {}, {}, 0
    for gi, g in enumerate(job['groups']):
        skels = {k: tw_anim.read(J(f)) for k, f in g['skeletons'].items()}
        clip = tw_anim.read(J(g['pose'])) if g.get('pose') else None
        posed = {k: pose(s, clip, g.get('twist', 0.0)) for k, s in skels.items()}
        default = g.get('skeleton') or next(iter(skels))
        P = Matrix.Identity(4)
        pl = g.get('place')
        if pl:   # at a bone of an earlier group (game space, that group's placement included)
            pg = placed[pl['group']]
            bone = pg[2].get(pl['bone'])
            if bone is None:
                notes.append(f"{g['name']}: {pl['bone']} is not on {job['groups'][pl['group']]['name']}, left out")
                placed.append(posed[default])
                continue
            P = bone.copy()
        U = Matrix.Identity(4)
        if g.get('unturn') and 'animroot' in posed[default][2]:
            # CA's chariot meshes are made facing forwards in the animroot's own space, and the skeleton's bind turns
            # the animroot half round: the turn is taken off the bind and the pose alike (so the mesh is not turned),
            # and the attach points (crew, team) come out facing forwards with it.
            U = posed[default][2]['animroot'].inverted()
        posed = {k: (n, {b: U @ m for b, m in wb.items()}, {b: P @ U @ m for b, m in wp.items()})
                 for k, (n, wb, wp) in posed.items()}
        placed.append(posed[default])
        gpts = []
        hidden = frame.get('crew') == 'focus' and g['name'].startswith('crew_') and gi != job.get('focus', 0)
        for mi, m in enumerate([] if hidden else g['models']):   # CA's chariot cards show one crewman
            model = rmv2.read(open(J(m['file']), 'rb').read())
            names, wb, wp = posed.get(model.skeleton or default) or posed[default]
            for pi, part in enumerate(model.lods[0].parts):
                got = crb.posed_part(part, names, wb, wp, m.get('attach'))
                if got is None:
                    notes.append(f"{g['name']} {m.get('name', m['file'])} part {pi}: vertex layout not handled, left out")
                    continue
                pos, nrm, uv, tri = got
                tex = {k: (m.get(k) or []) for k in ('textures', 'masks', 'specs', 'glosses')}
                pick = lambda k: J(tex[k][pi]) if pi < len(tex[k]) and tex[k][pi] else None
                mat = crb.material(f'g{gi}m{mi}p{pi}', pick('textures'), pick('masks'), pick('specs'), pick('glosses'))
                if alpha_mode(part) and cut_out(mat):
                    cut += 1
                crb.add_mesh(f'g{gi}m{mi}p{pi}', pos, nrm, uv, np.ascontiguousarray(tri[:, ::-1]), mat)   # the mirror's winding (polish)
                gpts.append(pos)
        wp = posed[default][2]
        report[g['name']] = {b: _blender_point(wp[b]) for b in wp if b in REPORT or b.startswith('ap_')}
        if gpts:
            a = np.concatenate(gpts)
            bounds[g['name']] = [[round(float(x), 4) for x in a.min(0)], [round(float(x), 4) for x in a.max(0)]]
            pts.append(a)
    if not pts:
        raise RuntimeError('nothing to render: no model part could be read')
    pts = np.concatenate(pts)
    ground = float(pts[:, 2].min())
    # the focus figure: his head and hips set the frame
    fw = placed[job.get('focus', 0)][2]
    if 'head' in fw:
        head = np.array(_blender_point(fw['head']))
        head_top = float(head[2]) + HEAD_TOP_M
    else:
        fp = bounds.get(job['groups'][job.get('focus', 0)]['name'])
        head_top = fp[1][2] if fp else float(pts[:, 2].max())
        notes.append('the focus figure has no head bone: framed on the top of its model')
    hips = np.array(_blender_point(fw['root'])) if 'root' in fw else np.array([float(pts[:, 0].mean()), float(pts[:, 1].mean()), 0])
    z_lo = ground + float(frame['bottom'])
    if frame.get('bottom_from') == 'focus' and 'animroot' in fw:   # above the focus man's feet (a chariot's floor)
        z_lo = float(_blender_point(fw['animroot'])[2]) + float(frame['bottom'])
    span = (head_top - z_lo) / (1.0 - float(frame['top_share']))
    z_hi = z_lo + span
    z_mid = (z_lo + z_hi) / 2
    cx, cy = float(hips[0]), float(hips[1])
    heads = [np.array(_blender_point(placed[i][2]['head'])) for i in job.get('lean_to') or []
             if i < len(placed) and 'head' in placed[i][2]]
    if heads and float(frame.get('lean') or 0):   # moved part of the way towards the mount's head (or the team's)
        t = np.mean(heads, 0)
        cx, cy = cx + float(frame['lean']) * (float(t[0]) - cx), cy + float(frame['lean']) * (float(t[1]) - cy)
    lens = float(frame['lens'])
    cam_d = bpy.data.cameras.new('card')
    cam_d.lens, cam_d.sensor_fit, cam_d.sensor_height = lens, 'VERTICAL', 24.0
    dist = (span / 2) / math.tan(math.atan(12.0 / lens))
    a, e = math.radians(float(frame['azimuth'])), math.radians(float(frame['elevation']))
    cam = bpy.data.objects.new('card', cam_d)
    cam.location = (cx - dist * math.sin(a) * math.cos(e), cy - dist * math.cos(a) * math.cos(e), z_mid + dist * math.sin(e))
    scene.collection.objects.link(cam)
    crb.aim(cam, (cx, cy, z_mid))
    scene.camera = cam
    c = Vector((cx, cy, z_mid))
    k = max(1.0, span / FOOT_SPAN_M)   # the foot card's lights, moved out and brightened with the bigger scene
    key = crb.light('key', 'AREA', c + k * Vector((-2.2, -3.0, 2.6)), 1400.0 * k * k, (1.0, 0.91, 0.80), 1.6 * k); crb.aim(key, c)
    fill = crb.light('fill', 'AREA', c + k * Vector((3.0, -2.2, 0.6)), 110.0 * k * k, (0.80, 0.86, 1.0), 3.0 * k); crb.aim(fill, c)
    rim = crb.light('rim', 'AREA', c + k * Vector((1.2, 3.0, 2.4)), 900.0 * k * k, (1.0, 0.95, 0.88), 1.2 * k); crb.aim(rim, c)
    world = scene.world or bpy.data.worlds.new('World')
    scene.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value = (0.32, 0.30, 0.28, 1.0)
    bg.inputs['Strength'].default_value = 0.25
    engine = os.environ.get('CARD_ENGINE', '').upper()
    if engine == 'WORKBENCH':   # a quick grey look at the framing (tests); cards are rendered with Eevee or Cycles
        scene.render.engine = 'BLENDER_WORKBENCH'
        scene.display.shading.light, scene.display.shading.color_type = 'STUDIO', 'TEXTURE'
    else:
        engine = crb.set_engine(scene)
    r = scene.render
    r.resolution_x, r.resolution_y = crb.SIZES['icons_big']
    r.resolution_percentage = 100
    r.film_transparent = True
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGBA'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = float(frame.get('exposure') or 0.0)   # stops; 0 = the foot card's (see the design, 8)
    os.makedirs(out_dir, exist_ok=True)
    raw = os.path.join(out_dir, '_render.png')
    r.filepath = raw
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(raw)
    w, h = img.size
    rgba = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]
    bpy.data.images.remove(img)
    os.remove(raw)
    for name, (cw, ch) in crb.SIZES.items():
        crb.save_png(rgba if (cw, ch) == (w, h) else crb.resample(rgba, cw, ch), os.path.join(out_dir, name + '.png'))
    json.dump({'kind': 'mounted_card', 'scene': job.get('scene'), 'engine': engine, 'blender': bpy.app.version_string,
               'notes': notes, 'groups': [g['name'] for g in job['groups']], 'bones': report, 'bounds': bounds,
               'frame_m': [round(z_lo, 3), round(z_hi, 3)], 'head_top_m': round(head_top, 3), 'ground_m': round(ground, 3),
               'camera_distance': round(dist, 3), 'cut_out_parts': cut},
              open(os.path.join(out_dir, 'render.json'), 'w'), indent=1)


if __name__ == '__main__':
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    try:
        main(argv[0], argv[1])
    except Exception:
        os.makedirs(argv[1], exist_ok=True)
        with open(os.path.join(argv[1], 'error.txt'), 'w', encoding='utf-8') as f:
            f.write(traceback.format_exc())
        sys.exit(1)
