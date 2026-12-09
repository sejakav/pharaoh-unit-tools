"""A unit card rendered from the unit itself: what it wears in game, in its own stand pose, framed like CA's cards.

Written by a separate AI (Claude), not the original author of phar_scan. 7 Dec 2026.

plan() gathers, through the game's files with the mod's own on top:
  - the unit's variant mesh definition, and from each slot its first model (the game picks one at random per soldier),
    following .wsmodel -> .rigid_model_v2 and each LOD 0 part's material -> its diffuse texture;
  - the bind pose of each model's skeleton (animations/skeletons/<skeleton>.anim);
  - the unit's stand clip: land_units.man_animation names a table in animations/animation_tables/animation_tables.animpack,
    whose <table>.frg lists the clips by slot (slot 0 the skeleton, slot 1 the stand). If that fails, CA's sword and shield
    stand (hu1_sws_stand_01) is used and the build log says so.
Everything goes into a job folder, and render() runs Blender in the background on card_render_blender.py. The card is
named after a hash of everything that went in, so a unit is rendered once and again only when its models, textures,
pose or this renderer change. Cards are kept in out/cards/<id>/ like the pictures made in the page (unit_card.py).
"""
import glob
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET

import rmv2
import unit_creator as uc
from assets import norm

RENDERER = 4   # raise when the look changes, so cached cards are rendered again (2: closer, more contrast, upper body turned;
              # 3, round 6 by a separate AI "polish": faces wound outwards, so Cycles no longer renders the card dark;
              # 4, round 10 by a separate AI "mountcards": lights dimmed to CA's brightness, card_render_blender.LIGHT_SCALE)
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, 'card_render_blender.py')
TABLES = 'animations/animation_tables/animation_tables.animpack'
FALLBACK_STAND = 'animations/battle/humanoid01/sword_and_shield/stand/hu1_sws_stand_01.anim'
_TABLES = {}


# ---------------------------------------------------------------- the stand clip

def _str(b, i):
    n = struct.unpack_from('<H', b, i)[0]
    return b[i + 2:i + 2 + n].decode('utf-8', 'replace'), i + 2 + n


def _animpack(b):
    n, i, out = struct.unpack_from('<i', b, 0)[0], 4, {}
    for _ in range(n):
        name, i = _str(b, i)
        size = struct.unpack_from('<i', b, i)[0]; i += 4
        out[name.replace('\\', '/').lower()] = b[i:i + size]; i += size
    return out


def frg_entries(b):
    """(slot, anim path) of each entry of a fragment file (layout from AssetEditor's source)."""
    i = 4
    for _ in range(struct.unpack_from('<i', b, 0)[0]):     # skeleton names
        _, i = _str(b, i)
    _mn, _mx, count = struct.unpack_from('<iii', b, i); i += 12
    out = []
    for _ in range(count):
        _id, slot = struct.unpack_from('<ii', b, i); i += 8
        anim, i = _str(b, i)
        for _ in range(3):                                  # metadata, sound, skeleton
            _, i = _str(b, i)
        i += 16                                             # blend, weight, unknown, weapon bone
        _, i = _str(b, i)                                   # comment
        i += 1                                              # ignore flag
        out.append((slot, norm(anim)))
    return out


def _sits(files, anim, seated):
    """D10 P2a (separate AI, builder "cavalry"): the clip sits on a mount (unit_rider.sits); noted in `seated`."""
    try:
        import unit_rider
        if unit_rider.sits(files.read(anim)):
            seated.append(anim)
            return True
    except Exception:
        pass
    return False


def stand_clip(files, anim_key):
    """(path of the unit's stand clip, how it was found)."""
    try:   # the unit's own animation table built this run (unit_anim.py, same separate AI)
        import unit_anim
        own = unit_anim.GENERATED.get((anim_key or '').lower())
    except ImportError:
        own = None
    seated = []   # D10 P2a (separate AI, builder "cavalry"): a rider's stand sits on a horse the card doesn't draw
    if own:
        for slot, anim in frg_entries(own):
            if slot == 1 and files.exists(anim) and not _sits(files, anim, seated):
                return anim, f'its stand pose ({anim.rsplit("/", 1)[-1][:-5]}, from its own table)'
    if anim_key and files.exists(TABLES):
        if TABLES not in _TABLES:
            try:
                _TABLES[TABLES] = _animpack(files.read(TABLES))
            except Exception:
                _TABLES[TABLES] = {}
        frg = _TABLES[TABLES].get(f'animations/animation_tables/{anim_key.lower()}.frg')
        if frg:
            try:
                for slot, anim in frg_entries(frg):
                    if slot == 1 and files.exists(anim) and not _sits(files, anim, seated):
                        return anim, f'its stand pose ({anim.rsplit("/", 1)[-1][:-5]})'
            except struct.error:
                pass
    if files.exists(FALLBACK_STAND):
        if seated:   # cavalry (separate AI)
            return FALLBACK_STAND, ("CA's sword and shield stand pose: the rider is shown standing, as his own stand "
                                    "sits on a horse the card doesn't draw")
        return FALLBACK_STAND, "CA's sword and shield stand pose (its own was not found)"
    return None, 'no stand pose found: the bind pose'


# ---------------------------------------------------------------- the unit's models

def _xml(data):
    txt = data.decode('utf-8-sig', 'replace') if isinstance(data, (bytes, bytearray)) else data
    return ET.fromstring(txt.strip())


def _slots(files, vmd_path, depth=0, soldier=0):
    """(slot name, attach point, model path) for each slot's model of one soldier: alternative number `soldier`
    (wrapping round), 0 for the unit card."""
    if depth > 4 or not files.exists(vmd_path):
        return []
    out = []
    for slot in _xml(files.read(vmd_path)).iter('SLOT'):
        # separate AI, builder "variety": distinct alternatives in their order (CA repeats one to make it commoner, so
        # "Another soldier" skips repeats), and CA's whole sub-looks (VARIANT_MESH_REFERENCE) count as alternatives
        alts = list(dict.fromkeys(norm(x.get('model') or x.get('definition') or '') for x in slot
                                  if x.tag in ('VARIANT_MESH', 'VARIANT_MESH_REFERENCE')))
        alts = [a for a in alts if a]
        if not alts:
            continue
        model = alts[soldier % len(alts)]
        if model.endswith('.variantmeshdefinition'):
            out += _slots(files, model, depth + 1, soldier)
        else:
            out.append((slot.get('name') or '', slot.get('attach_point') or '', model))
    return out


# texture kinds the renderer uses: material slot name and the slot number older models embed (rmv2.TEX_*)
KINDS = {'textures': ('t_diffuse_map', 0), 'masks': ('t_colour_mask_map', 3), 'specs': ('t_specular_colour_map', 11),
         'glosses': ('t_gloss_map', 12), 'normals': ('t_normal_map', 1)}   # normals: for Copy parts for Blender


def _wsmodel(files, path):
    """(geometry path, {kind: {part index: texture path}}) of a .wsmodel (or a bare .rigid_model_v2), kinds as KINDS."""
    found = {k: {} for k in KINDS}
    if path.endswith('.rigid_model_v2'):
        return path, found
    root = _xml(files.read(path))
    geo = norm(root.findtext('geometry') or '')
    for m in root.iter('material'):
        if (m.get('lod_index') or '0') != '0':
            continue
        mp = norm(m.text or '')
        if not files.exists(mp):
            continue
        for t in _xml(files.read(mp)).iter('texture'):
            slot, src = (t.findtext('slot') or '').strip(), norm(t.findtext('source') or '')
            for kind, (name, _) in KINDS.items():
                if slot == name and files.exists(src):
                    found[kind][int(m.get('part_index') or 0)] = src
    return geo, found


def variant_definition(gdb, rows, key, art_files):
    mine = next((r for r in rows.get('unit_variants', []) if r.get('unit') == key), None)
    if mine is None:
        raise uc.Problem(f'{key}: no unit_variants row, so there is nothing to render')
    own = f'variantmeshes/variantmeshdefinitions/{key}.variantmeshdefinition'
    if own in art_files:
        return own
    variants = {r['variant_name']: r for r in gdb.table('variants')['rows']}
    variants.update({r['variant_name']: r for r in rows.get('variants', [])})
    v = variants.get(mine.get('variant'))
    if not v:
        raise uc.Problem(f"{key}: its variant {mine.get('variant')} is not in the variants table")
    return norm(f"variantmeshes/variantmeshdefinitions/{v['variant_filename']}.variantmeshdefinition")


def plan(files, gdb, u, rows, art_files, soldier=0, sources=None, mount=False):
    """(job dict, {job file name: bytes}, card id, notes).
    mount (separate AI, builder "mountcards"): a horseman's, camel rider's or chariot's card shows the mount
    (unit_card_mount.py); only the unit card's render() asks for it."""
    import unit_art as ua
    key = u['key']
    vmd = variant_definition(gdb, rows, key, art_files)
    blobs, names, models, notes, skeletons = {}, {}, [], [], {}

    def put(path, ext):
        if path not in names:
            names[path] = f'f{len(names)}{ext}'
            blobs[names[path]] = files.read(path)
            if sources is not None:
                sources[names[path]] = path
        return names[path]

    for slot, attach, model in _slots(files, vmd, soldier=soldier):
        try:
            geo, found = _wsmodel(files, model)
            if not files.exists(geo):
                notes.append(f'{slot}: {geo} not found, left out'); continue
            m = {'name': slot, 'file': put(geo, '.rigid_model_v2'), 'attach': attach or None}
            lod0 = rmv2.read(blobs[m['file']]).lods[0].parts
            parts = len(lod0)
            for i, part in enumerate(lod0):   # older (Troy) models name their textures inside, by slot number
                for slot_no, path in getattr(part.material, 'textures', []) or []:
                    path = norm(path.split(b'\0', 1)[0].decode('latin-1') if isinstance(path, bytes) else str(path))
                    for kind, (_, no) in KINDS.items():
                        if slot_no == no and i not in found[kind] and files.exists(path):
                            found[kind][i] = path
            for kind, got in found.items():
                m[kind] = [put(got[i], '.dds') if i in got else None for i in range(parts)]
            models.append(m)
            sk = rmv2.read(blobs[m['file']]).skeleton
            if sk and sk not in skeletons and files.exists(f'animations/skeletons/{sk}.anim'):
                skeletons[sk] = put(f'animations/skeletons/{sk}.anim', '.anim')
        except (ET.ParseError, ValueError, KeyError) as e:
            notes.append(f'{slot}: could not be read ({e}), left out')
    if not models:
        raise uc.Problem(f'{key}: no model of the unit could be read for its card')
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    land = (mu.get(u.get('clone_from')) or {}).get('land_unit')
    skel, anim_key = ua.unit_skeleton(gdb, land) if land else (None, None)
    if not skeletons:
        sk = skel or 'humanoid01s'
        if files.exists(f'animations/skeletons/{sk}.anim'):
            skeletons[sk] = put(f'animations/skeletons/{sk}.anim', '.anim')
    if not skeletons:
        raise uc.Problem(f'{key}: the skeleton for its card was not found')
    own_land = next((r for r in rows.get('land_units', []) if r.get('key') == key), None)
    if own_land and own_land.get('man_animation'):   # its own animation table (unit_anim.py) when it has one
        try:
            import unit_anim
            if own_land['man_animation'].lower() in unit_anim.GENERATED:
                anim_key = own_land['man_animation']
        except ImportError:
            pass
    pose, how = stand_clip(files, anim_key)
    job = {'renderer': RENDERER, 'models': models, 'skeletons': skeletons, 'skeleton': skel if skel in skeletons else next(iter(skeletons)),
           'pose': put(pose, '.anim') if pose else None}
    if mount:   # mounted units: the rider on his horse or camel, the chariot with its team and crew (separate AI, mountcards)
        import unit_card_mount
        job, how = unit_card_mount.extend(files, gdb, u, rows, job, how, put, notes, soldier)
    h = hashlib.sha1(json.dumps(job, sort_keys=True).encode())
    if os.path.isfile(SCRIPT):   # a change to the Blender side renders the cards again too
        h.update(open(SCRIPT, 'rb').read())
    for n in sorted(blobs):
        h.update(n.encode()); h.update(blobs[n])
    notes.append(f'posed in {how}')
    return job, blobs, h.hexdigest()[:16], notes


# ---------------------------------------------------------------- Copy parts for Blender

def export_parts(files, gdb, u, rows, art_files, folder, soldier=0):
    """One soldier's models and textures, under their own file names, and a parts.json the Blender add-on's
    Import CA Model reads (0.5.5). Returns (files written, notes)."""
    sources = {}
    job, blobs, _cid, notes = plan(files, gdb, u, rows, art_files, soldier, sources)
    os.makedirs(folder, exist_ok=True)
    wanted = {m['file'] for m in job['models']} | {f for m in job['models'] for k in KINDS for f in (m.get(k) or []) if f}
    out_name, used = {}, set()
    for f, path in sources.items():
        if f not in wanted:      # the renderer's skeleton and pose files
            continue
        name = path.rsplit('/', 1)[-1]
        stem, ext = name.rsplit('.', 1) if '.' in name else (name, '')
        k = 1
        while name.lower() in used:
            k += 1
            name = f'{stem}_{k}.{ext}'
        used.add(name.lower())
        out_name[f] = name
        with open(os.path.join(folder, name), 'wb') as fh:
            fh.write(blobs[f])
    kinds = {'textures': 'diffuse', 'masks': 'mask', 'specs': 'specular', 'glosses': 'gloss', 'normals': 'normal'}
    models = []
    for m in job['models']:
        n = len(m.get('textures') or [])
        models.append({'file': out_name[m['file']], 'slot': m['name'], 'attach': m.get('attach'),
                       'textures': [{kinds[k]: out_name[m[k][i]] for k in kinds if (m.get(k) or [None] * n)[i]} for i in range(n)]})
    manifest = {'unit': u.get('key'), 'soldier': soldier, 'skeleton': job.get('skeleton'), 'models': models,
                'note': 'Copied read-only from the game by the unit editor (Copy parts for Blender). '
                        "Open with the Blender add-on's Import CA Model (0.5.5 or later)."}
    with open(os.path.join(folder, 'parts.json'), 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, indent=1)
    return len(out_name) + 1, notes


# ---------------------------------------------------------------- Blender

def find_blender(out_dir):
    """Blender's path: out/blender_path.txt if you made one, else the newest Blender 4.2 or later under Program Files."""
    f = os.path.join(out_dir, 'blender_path.txt')
    if os.path.isfile(f):
        p = open(f, encoding='utf-8').read().strip().strip('"')
        if os.path.isfile(p):
            return p
    found = []
    for base in (os.environ.get('ProgramFiles', r'C:\Program Files'), os.environ.get('ProgramFiles(x86)', '')):
        for p in glob.glob(os.path.join(base or '', 'Blender Foundation', 'Blender *', 'blender.exe')):
            m = re.search(r'Blender (\d+)\.(\d+)', p)
            if m and (int(m.group(1)), int(m.group(2))) >= (4, 2):
                found.append(((int(m.group(1)), int(m.group(2))), p))
    if not found:
        raise uc.Problem('unit card: Blender 4.2 or later was not found under Program Files. Install it, or put the path '
                         f'of blender.exe in {f}')
    return max(found)[1]


def render(files, gdb, u, rows, art_files, cards_dir, jobs_dir, out_dir, do_render=True, soldier=0):
    """The id of the unit's rendered card in cards_dir, rendering it if needed (None when do_render is off and it is
    not rendered yet), and notes for the build log."""
    if not do_render:   # a check runs after every edit: gathering the models waits for a build
        return None, ['the card is rendered when you build (or with Render card now)']
    job, blobs, cid, notes = plan(files, gdb, u, rows, art_files, soldier,
                                  mount=(u.get('card') or {}).get('mount', True) is not False)   # separate AI, mountcards
    final = os.path.join(cards_dir, cid)
    if os.path.isfile(os.path.join(final, 'icons.png')):
        return cid, notes
    jd = os.path.join(jobs_dir, cid)
    shutil.rmtree(jd, ignore_errors=True)
    os.makedirs(jd)
    for n, b in blobs.items():
        with open(os.path.join(jd, n), 'wb') as f:
            f.write(b)
    with open(os.path.join(jd, 'job.json'), 'w', encoding='utf-8') as f:
        json.dump(job, f, indent=1)
    tmp = final + '_tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    exe = find_blender(out_dir)
    flags = 0x08000000 if sys.platform == 'win32' else 0   # no console window
    try:
        script = os.path.join(HERE, 'card_mount_blender.py') if job.get('groups') else SCRIPT   # mountcards (separate AI)
        p = subprocess.run([exe, '-b', '--factory-startup', '--python', script, '--', jd, tmp],
                           capture_output=True, timeout=900, creationflags=flags)
    except subprocess.TimeoutExpired:
        raise uc.Problem(f"{u['key']}: Blender took over 15 minutes on the unit card and was stopped")
    err = os.path.join(tmp, 'error.txt')
    if p.returncode != 0 or not os.path.isfile(os.path.join(tmp, 'icons.png')):
        why = open(err, encoding='utf-8').read().strip().splitlines()[-1] if os.path.isfile(err) else \
            (p.stderr or p.stdout or b'').decode('utf-8', 'replace').strip().splitlines()[-1:] or ['no output']
        raise uc.Problem(f"{u['key']}: Blender could not render the unit card: {why if isinstance(why, str) else why[0]}")
    shutil.rmtree(final, ignore_errors=True)
    os.replace(tmp, final)
    shutil.rmtree(jd, ignore_errors=True)
    try:
        info = json.load(open(os.path.join(final, 'render.json'), encoding='utf-8'))
        notes += info.get('notes', [])
    except (OSError, ValueError):
        pass
    return cid, notes


# ---------------------------------------------------------------- general portraits (D8 P1)
# Added 8 Dec 2026 by a separate AI (Claude, builder "portrait"); see unit_portrait.py and docs/designs/portrait.md.
# The card's own job (plan()) with "kind": "portrait" and the pixel sizes of CA's portraits: card_render_blender.py
# frames him as CA's portraits do (round 10: whole figure, minspec waist up) and writes one PNG per portrait folder (unit_portrait.out_name). Kept in out/cards/<id>/.
PORTRAIT_RENDERER = 2   # 2 (round 10, a separate AI, mountcards): CA's framing (whole figure; minspec waist up), no props, the card's dimmed lights


def render_portrait(files, gdb, u, rows, art_files, sizes, cards_dir, jobs_dir, out_dir, do_render=True):
    """(id of the unit's rendered portrait in cards_dir or None when do_render is off, notes). sizes: {folder: (w, h)}."""
    import unit_portrait
    if not do_render:
        return None, ['the portrait is rendered when you build (or with Render portrait now)']
    job, blobs, _cid, notes = plan(files, gdb, u, rows, art_files)
    job.update(kind='portrait', portrait_renderer=PORTRAIT_RENDERER, sizes={f: list(s) for f, s in sizes.items()})
    h = hashlib.sha1(json.dumps(job, sort_keys=True).encode())
    if os.path.isfile(SCRIPT):
        h.update(open(SCRIPT, 'rb').read())
    for n in sorted(blobs):
        h.update(n.encode()); h.update(blobs[n])
    pid = h.hexdigest()[:16]
    final = os.path.join(cards_dir, pid)
    want = [os.path.join(final, unit_portrait.out_name(f)) for f in sizes]
    if all(os.path.isfile(p) for p in want):
        return pid, notes
    jd = os.path.join(jobs_dir, pid)
    shutil.rmtree(jd, ignore_errors=True)
    os.makedirs(jd)
    for n, b in blobs.items():
        with open(os.path.join(jd, n), 'wb') as f:
            f.write(b)
    with open(os.path.join(jd, 'job.json'), 'w', encoding='utf-8') as f:
        json.dump(job, f, indent=1)
    tmp = final + '_tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    exe = find_blender(out_dir)
    flags = 0x08000000 if sys.platform == 'win32' else 0
    try:
        p = subprocess.run([exe, '-b', '--factory-startup', '--python', SCRIPT, '--', jd, tmp],
                           capture_output=True, timeout=900, creationflags=flags)
    except subprocess.TimeoutExpired:
        raise uc.Problem(f"{u['key']}: Blender took over 15 minutes on the general's portrait and was stopped")
    err = os.path.join(tmp, 'error.txt')
    if p.returncode != 0 or not all(os.path.isfile(os.path.join(tmp, unit_portrait.out_name(f))) for f in sizes):
        why = open(err, encoding='utf-8').read().strip().splitlines()[-1] if os.path.isfile(err) else \
            ((p.stderr or p.stdout or b'').decode('utf-8', 'replace').strip().splitlines() or ['no output'])[-1]
        raise uc.Problem(f"{u['key']}: Blender could not render the general's portrait: {why}")
    shutil.rmtree(final, ignore_errors=True)
    os.replace(tmp, final)
    shutil.rmtree(jd, ignore_errors=True)
    try:
        notes += json.load(open(os.path.join(final, 'portrait.json'), encoding='utf-8')).get('notes', [])
    except (OSError, ValueError):
        pass
    return pid, notes
