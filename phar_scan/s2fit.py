"""The general's bigger skeleton (humanoid01s2): the user's model and clips fitted to it at build time (round 9).

Written 8 Dec 2026 by a separate AI (Claude, builder "s2fit"), not by this toolkit's author. Design:
docs/designs/s2fit.md. Untested in game.

Every chariot general and every legendary lord moves on humanoid01s2 (97 bones); the user's model is made on the
soldier rig humanoid01s (75 bones; or humanoid01, 72). Measured on CA's real skeleton files:
  - humanoid01s and humanoid01s2 share their first 68 bones in the same order (humanoid01 and s2 their first 58);
    s2 then has a longer kilt (skirt_front_0..4, skirt_front_left/right_0..3) and a 7-segment cape;
  - the rest poses agree on every body bone (to 1e-8 m): s2 is not bigger. Only 12 cloth bones sit elsewhere
    (skirt_front_0/1/2, skirt_front_left/right_1, cape_1, cape_left/middle/right_0 and _1): shorter segments, more of
    them, over the same cloth;
  - all 32 of CA's s2 animation tables (and its 25 s2 campaign map sets) play humanoid01 / humanoid01s clips; CA's
    clips key only rotations on the cape and kilt bones, so those keep s2's own lengths.
So "fitting" a model is renumbering its bones by name into s2's order and naming s2 in its header; nothing is moved
(cloth vertices keep their bone by name: at rest nothing moves). A model that only uses bones with the same number
and rest pose in s2 is worn as it is (CA's own chariot generals wear humanoid01s models on s2 tables). The user's clips
(the add-on writes a translation for every bone) get s2's own translations on the cloth bones whose rest differs.

Entry points: general_look() (hero_creator / general_mounted: the general's look on an s2 table), twin() (the campaign
map figure: a look for a map set whose skeleton differs from the model's), fix_clips() (general_anim: his own clips).
"""
import re
import struct

import numpy as np

import rmv2
import tw_anim
import unit_creator as uc
from assets import norm

BIG = 'humanoid01s2'
SMALL = ('humanoid01', 'humanoid01s')       # what the user's models and clips are made on
CLOTH = ('skirt_', 'cape_')                  # bones the game's cloth or CA's clips move; their rest may differ
TOL = 1e-3                                   # m: a bone "sits elsewhere" beyond this
SKEL = 'animations/skeletons/{}.anim'
SUFFIX = {BIG: '_s2', 'humanoid01s': '_hu1s'}   # twin names: <variant>_s2 / <variant>_hu1s


class Unfit(Exception):
    """The model can't be fitted (the reason in plain words); the caller keeps its old warning."""


# ---------------------------------------------------------------- skeletons

def _qmat(q):
    x, y, z, w = q
    n = (x * x + y * y + z * z + w * w) ** 0.5 or 1.0
    x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def parse_skeleton(data, name=None):
    """{'name', 'bones', 'parents', 'index', 'local': [(t, q)], 'world': (n, 4, 4)} from a skeleton .anim's bytes."""
    a = tw_anim.read(data)
    frame = next(tw_anim.frames(a))
    bones = [b for b, _ in a['bones']]
    parents = [p for _, p in a['bones']]
    world = np.zeros((len(bones), 4, 4))
    for i, p in enumerate(parents):
        t, q = frame[i]
        m = np.eye(4)
        m[:3, :3] = _qmat(q)
        m[:3, 3] = t
        world[i] = world[p] @ m if 0 <= p < i else m
    return {'name': name or a['skeleton'], 'bones': bones, 'parents': parents,
            'index': {b: i for i, b in enumerate(bones)}, 'local': [frame[i] for i in range(len(bones))],
            'world': world}


def skeleton(files, name):
    """The game's skeleton `name` (animations/skeletons/<name>.anim), or None if it can't be read."""
    path = SKEL.format(name)
    try:
        if files is None or not files.exists(path):
            return None
        cache = getattr(files, '_s2fit_skeletons', None)
        if cache is None:
            cache = {}
            try:
                files._s2fit_skeletons = cache
            except AttributeError:
                pass
        if name not in cache:
            cache[name] = parse_skeleton(files.read(path), name)
        return cache[name]
    except (OSError, KeyError, ValueError, struct.error, AssertionError, NotImplementedError, IndexError):
        return None


def moved(src, dst, tol=TOL):
    """Names of the bones both skeletons have whose rest pose (world place or turn) differs."""
    out = set()
    for b, i in src['index'].items():
        j = dst['index'].get(b)
        if j is None:
            continue
        a, c = src['world'][i], dst['world'][j]
        if np.abs(a[:3, 3] - c[:3, 3]).max() > tol or np.abs(a[:3, :3] - c[:3, :3]).max() > 1e-3:
            out.add(b)
    return out


def cloth(name):
    return name.startswith(CLOTH)


# ---------------------------------------------------------------- one model

def header_skeleton(data):
    if len(data) < 140 or data[:4] != b'RMV2':
        return ''
    return data[12:140].split(b'\0', 1)[0].decode('utf-8', 'replace')


def fit_model(data, src, dst):
    """(fitted bytes or None when the model fits as it is, facts). Raises Unfit."""
    try:
        m = rmv2.read(data)
    except (ValueError, struct.error) as e:
        raise Unfit(f'the model could not be read ({e})') from None
    facts = {'cloth': [], 'renumbered': 0, 'parts': 0, 'vertices': 0}
    if m.skeleton == dst['name']:
        return None, facts
    if m.skeleton != src['name']:
        raise Unfit(f"the model is bound to {m.skeleton or 'no skeleton'}, not {src['name']}")
    n = len(src['bones'])
    remap = np.array([dst['index'].get(b, -1) for b in src['bones']], dtype=np.int64)
    used = set()
    skinned = []
    for lod in m.lods:
        for p in lod.parts:
            if p.vertices is None:
                if p.material.vertex_type in (rmv2.VERTEX_WEIGHTED2, rmv2.VERTEX_WEIGHTED4) and p.vertex_count:
                    raise Unfit('a skinned part of the model has a vertex layout this editor does not know')
                continue
            if p.material.vertex_type not in (rmv2.VERTEX_WEIGHTED2, rmv2.VERTEX_WEIGHTED4):
                continue
            b = p.vertices['bone'].astype(np.int64)
            w = rmv2.weights(p.vertices)
            used |= set(int(x) for x in np.unique(b[w > 0]))
            skinned.append(p)
            for _n, _m, bone in p.material.attachments:
                if 0 <= bone:
                    used.add(int(bone))
    beyond = sorted(i for i in used if i >= n)
    if beyond:
        raise Unfit(f"the model uses bone number {beyond[0]}, but {src['name']} has {n} bones")
    names = {src['bones'][i] for i in used}
    missing = sorted(b for b in names if b not in dst['index'])
    if missing:
        raise Unfit(f"{dst['name']} has no bone {missing[0]}, which the model uses")
    away = moved(src, dst)
    body = sorted(b for b in names & away if not cloth(b))
    if body:
        raise Unfit(f"{dst['name']} puts {body[0]} elsewhere than {src['name']} (not only the cape and kilt bones)")
    facts['cloth'] = sorted(names & away)
    facts['renumbered'] = sum(1 for i in used if remap[i] != i)
    if not facts['renumbered'] and not facts['cloth']:
        return None, facts
    for p in skinned:
        b = p.vertices['bone'].astype(np.int64)
        ok = b < n
        new = np.where(ok, remap[np.minimum(b, n - 1)], 0)   # a weightless slot beyond the skeleton: bone 0
        p.vertices['bone'] = np.maximum(new, 0).astype(np.uint8)
        facts['parts'] += 1
        facts['vertices'] += len(p.vertices)
    for lod in m.lods:
        for p in lod.parts:
            p.material.attachments = [(an, am, int(remap[bone]) if 0 <= bone < n else bone)
                                      for an, am, bone in p.material.attachments]
    m.skeleton, m.skeleton_raw = dst['name'], None
    return rmv2.write(m), facts


# ---------------------------------------------------------------- a look (.variantmeshdefinition)

class _Mine:
    """The mod's own files by normalised path (the user's models, written by unit_art and friends)."""

    def __init__(self, art_files):
        self.by = {norm(k): k for k in (art_files or {})}
        self.files = art_files or {}

    def key(self, path):
        return self.by.get(norm(path))

    def read(self, path):
        return self.files[self.by[norm(path)]]


def _swap_ext(path, ext, suffix):
    """'.../x.wsmodel' -> '.../x_s2.wsmodel' (keeping the path's own case and slashes)."""
    return path[:-len(ext)] + suffix + path[-len(ext):]


def _text(data):
    if isinstance(data, str):
        return data
    b = bytes(data)
    if b[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return b.decode('utf-16')
    return b.decode('utf-8-sig', 'replace')


def _geometry(ws_text):
    m = re.search(r'<geometry>\s*(.*?)\s*</geometry>', ws_text, re.S)
    return m.group(1) if m else None


def standin_path(low_poly):
    """variants.low_poly_filename -> the stand-in model's path in the packs."""
    return 'variantmeshes/_variantmodels/' + low_poly.replace('\\', '/') + '.rigid_model_v2'


def fit_look(files, art_files, text, standin=None, dst_name=BIG, suffix='_s2'):
    """The look `text` with each of the user's models that needs it swapped for a copy fitted to `dst_name`.
    Returns {'text': new text or None, 'made': {path: bytes}, 'standin': new low_poly_filename or None,
             'fitted': [model paths], 'as_is': [model paths], 'cloth': [bone names]}. Raises Unfit."""
    dst = skeleton(files, dst_name)
    if dst is None:
        raise Unfit(f"the game's {dst_name} skeleton ({SKEL.format(dst_name)}) could not be read")
    mine = _Mine(art_files)
    text = _text(text)
    out = {'text': None, 'made': {}, 'standin': None, 'fitted': [], 'as_is': [], 'cloth': set()}

    def fit_geometry(geo):
        k = mine.key(geo)
        data = mine.read(geo)
        src_name = header_skeleton(data)
        if src_name == dst_name:
            return None
        src = skeleton(files, src_name) if src_name in SMALL else None
        if src is None:
            raise Unfit(f"the model {geo.replace(chr(92), '/').rsplit('/', 1)[-1]} is bound to "
                        f"{src_name or 'no skeleton'}, and the game's {src_name or 'skeleton'} file could not be read")
        new, facts = fit_model(data, src, dst)
        if new is None:
            out['as_is'].append(k)
            return None
        out['cloth'] |= set(facts['cloth'])
        nk = _swap_ext(k, '.rigid_model_v2', suffix)
        out['made'][nk] = new
        out['fitted'].append(k)
        return nk

    swaps = {}
    for path in dict.fromkeys(re.findall(r'model="([^"]+)"', text)):
        if mine.key(path) is None:
            continue   # CA's own parts (bows, crowns) stay as CA made them
        low = norm(path)
        if low.endswith('.wsmodel'):
            ws = _text(mine.read(path))
            geo = _geometry(ws)
            if not geo or mine.key(geo) is None:
                continue
            nk = fit_geometry(geo)
            if nk is None:
                continue
            new_geo = _swap_ext(geo, '.rigid_model_v2', suffix)
            out['made'][_swap_ext(mine.key(path), '.wsmodel', suffix)] = ws.replace(geo, new_geo).encode('utf-8')
            swaps[path] = _swap_ext(path, '.wsmodel', suffix)
        elif low.endswith('.rigid_model_v2'):
            if fit_geometry(path) is not None:
                swaps[path] = _swap_ext(path, '.rigid_model_v2', suffix)
    if swaps:
        new = text
        for a, b in swaps.items():
            new = new.replace(f'model="{a}"', f'model="{b}"')
        out['text'] = new
    if standin:
        sp = standin_path(standin)
        if mine.key(sp) is not None and fit_geometry(sp) is not None:
            out['standin'] = standin + suffix
    for p in out['made']:
        if files is not None and files.exists(p) and mine.key(p) is None:
            raise uc.Problem(f'the game already has {p}; give the unit another key')
    out['cloth'] = sorted(out['cloth'])
    return out


def unfit_look(art_files, text, standin=None, suffix='_s2'):
    """The look back on the user's own (unfitted) models: each own '<x>_s2.<ext>' -> '<x>.<ext>' that the mod has.
    (new text or None, new low_poly_filename or None)."""
    mine = _Mine(art_files)
    text = _text(text)
    new = text
    for path in dict.fromkeys(re.findall(r'model="([^"]+)"', text)):
        for ext in ('.wsmodel', '.rigid_model_v2'):
            if norm(path).endswith(suffix + ext):
                back = path[:-len(suffix + ext)] + path[-len(ext):]
                if mine.key(path) is not None and mine.key(back) is not None:
                    new = new.replace(f'model="{path}"', f'model="{back}"')
    lp = None
    if standin and standin.endswith(suffix) and mine.key(standin_path(standin[:-len(suffix)])) is not None:
        lp = standin[:-len(suffix)]
    return (new if new != text else None), lp


def look_skeleton(files, art_files, text):
    """The skeleton the user's own models in a look are bound to ('' if it holds none of them)."""
    mine = _Mine(art_files)
    for path in re.findall(r'model="([^"]+)"', _text(text)):
        if mine.key(path) is None:
            continue
        geo = path
        if norm(path).endswith('.wsmodel'):
            geo = _geometry(_text(mine.read(path))) or ''
        if mine.key(geo) is not None:
            return header_skeleton(mine.read(geo))
    return ''


def definition_path(name):
    return f'variantmeshes/variantmeshdefinitions/{name}.variantmeshdefinition'


def _read(files, art_files, path):
    mine = _Mine(art_files)
    if mine.key(path) is not None:
        return mine.read(path)
    if files is not None and files.exists(path):
        return files.read(path)
    return None


def table_skeleton(gdb, table, rows=None):
    """The skeleton of an animation table (battle_animations_table), or None."""
    pool = list((rows or {}).get('battle_animations_table') or []) + list(gdb.table('battle_animations_table')['rows'])
    return next((r.get('skeleton') for r in pool if (r.get('key') or '').lower() == (table or '').lower()), None)


def on_big(gdb, table, rows=None):
    """Does this animation table play on humanoid01s2 (its row, or its name when the row is missing)?"""
    skel = table_skeleton(gdb, table, rows)
    return skel == BIG or (skel is None and (table or '').lower().startswith('hu1s2_'))


def _say_fit(r, who):
    parts = len(r['fitted'])
    cloth = (f"; its cape and kilt bones ({', '.join(r['cloth'][:4])}{'...' if len(r['cloth']) > 4 else ''}) keep "
             "their weights by name") if r['cloth'] else ''
    stand = ', the far-away stand-in too' if r['standin'] else ''
    return (f"{who} moves on the bigger general skeleton ({BIG}, the same body as the soldiers' with a longer cape and "
            f"kilt): he wears a copy of your model fitted to it ({parts} model file{'s' if parts != 1 else ''}"
            f"{stand}: bones renumbered by name{cloth})")


def general_look(files, art_files, v, out_name, who='the general', text=None):
    """The general's look for an s2 table. `v` is his new variants row (its variant_filename names the look he wears
    now; changed to `out_name` when a fitted look is made). `text`: the look's text if the caller has it.
    Returns ({path: bytes} to add, note). Raises Unfit (the caller keeps its warning)."""
    if text is None:
        text = _read(files, art_files, definition_path(v.get('variant_filename') or ''))
        if text is None:
            raise Unfit(f"his look {v.get('variant_filename')} was not found")
    r = fit_look(files, art_files, text, v.get('low_poly_filename') or None)
    if r['text'] is None and r['standin'] is None:
        return {}, (f"{who} moves on the bigger general skeleton ({BIG}); your model fits it as it is (it uses only "
                    "bones that sit where they do on the soldier skeleton, as CA's own chariot generals' models do)")
    made = dict(r['made'])
    out_vmd = definition_path(out_name)
    if files is not None and files.exists(out_vmd):
        raise uc.Problem(f'the game already has {out_vmd}; give the unit another key')
    made[out_vmd] = (r['text'] if r['text'] is not None else _text(text)).encode('utf-8')
    v['variant_filename'] = out_name
    if r['standin']:
        v['low_poly_filename'] = r['standin']
    return made, _say_fit(r, who[0].upper() + who[1:])


def twin(files, art_files, all_rows, variant, skel):
    """The variant to wear for a campaign map set on skeleton `skel`: `variant` itself when its own models suit it, else
    a twin <variant>_s2 (fitted) or <variant>_hu1s (back on the unfitted model), made once (rows into
    all_rows['variants'], files into art_files). Returns (variant name, note or None). Raises Unfit."""
    if not skel or art_files is None:
        return variant, None
    rows = all_rows.setdefault('variants', [])
    row = next((r for r in rows if r.get('variant_name') == variant), None)
    if row is None:
        return variant, None
    text = _read(files, art_files, definition_path(row.get('variant_filename') or ''))
    if text is None:
        return variant, None
    have = look_skeleton(files, art_files, text)
    if skel == BIG and have in SMALL:
        name = variant + SUFFIX[BIG]
        if any(r.get('variant_name') == name for r in rows):
            return name, None
        r = fit_look(files, art_files, text, row.get('low_poly_filename') or None)
        if r['text'] is None and r['standin'] is None:
            return variant, None
        new_text, standin = r['text'], r['standin']
        art_files.update(r['made'])
        note = _say_fit(r, f'On the map ({name})')
    elif skel in SMALL and have == BIG:
        name = variant + SUFFIX['humanoid01s']
        if any(r.get('variant_name') == name for r in rows):
            return name, None
        new_text, standin = unfit_look(art_files, text, row.get('low_poly_filename') or None)
        if new_text is None and standin is None:
            return variant, None
        note = f"on the map ({name}) the general wears your model as made, for a map set on {skel}"
    else:
        return variant, None
    out_vmd = definition_path(name)
    if files is not None and files.exists(out_vmd):
        raise uc.Problem(f'the game already has {out_vmd}; give the unit another key')
    art_files[out_vmd] = (new_text if new_text is not None else _text(text)).encode('utf-8')
    v = dict(row, variant_name=name, variant_filename=name)
    if standin:
        v['low_poly_filename'] = standin
    rows.append(v)
    return name, note


# ---------------------------------------------------------------- clips

def _clip_layout(d):
    """(skeleton, bones, translation map offset, static translations offset, frames offset, ap, ar, frame count) of a
    version 7 clip, or None for another version."""
    o = 0
    ver = struct.unpack_from('<I', d, o)[0]; o += 12
    n = struct.unpack_from('<h', d, o)[0]; o += 2
    skel = d[o:o + n].decode('utf-8', 'replace'); o += n
    if ver != 7:
        return None
    k = struct.unpack_from('<I', d, o)[0]; o += 4
    for _ in range(k):
        n = struct.unpack_from('<h', d, o)[0]; o += 2 + n
    o += 4   # duration
    nb = struct.unpack_from('<I', d, o)[0]; o += 4
    bones = []
    for _ in range(nb):
        n = struct.unpack_from('<h', d, o)[0]; o += 2
        bones.append(d[o:o + n].decode('utf-8', 'replace')); o += n + 4
    tmap = o
    o += 8 * nb
    sp, sr = struct.unpack_from('<II', d, o); o += 8
    static = o
    o += 12 * sp + 8 * sr
    ap, ar, fc = struct.unpack_from('<iii', d, o); o += 12
    if o + fc * (12 * ap + 8 * ar) != len(d):
        return None
    return skel, bones, tmap, static, o, ap, ar, fc


def fix_clip(data, src, dst):
    """A v7 clip made on `src` with the translations of the bones whose own rest differs on `dst` (the cape and kilt
    bones on humanoid01s2) set to dst's: (new bytes or None when unchanged, bones changed)."""
    lay = _clip_layout(bytes(data))
    if lay is None:
        return None, []
    _skel, bones, tmap, static, frames, ap, ar, fc = lay
    d = bytearray(data)
    changed = []
    for i, b in enumerate(bones):
        si, di = src['index'].get(b), dst['index'].get(b)
        if si is None or di is None:
            continue
        t_dst = dst['local'][di][0]
        if np.abs(np.array(src['local'][si][0]) - np.array(t_dst)).max() <= TOL:
            continue
        m = struct.unpack_from('<i', d, tmap + 4 * i)[0]
        if m < 0:
            continue   # no translation in the clip: the game takes the skeleton's own (as CA's clips do)
        if m >= 10000:
            struct.pack_into('<3f', d, static + 12 * (m - 10000), *t_dst)
        else:
            for f in range(fc):
                struct.pack_into('<3f', d, frames + f * (12 * ap + 8 * ar) + 12 * m, *t_dst)
        changed.append(b)
    return (bytes(d) if changed else None), changed


def fix_clips(files, own):
    """The general's own clips for an s2 table: each .anim in `own` made on humanoid01/humanoid01s gets s2's own
    translations on the cloth bones. Changes `own`; returns (clips changed, bone names) or None when s2 can't be read."""
    dst = skeleton(files, BIG)
    if dst is None:
        return None
    n, names = 0, set()
    for p, b in list(own.items()):
        if not p.lower().endswith('.anim') or not isinstance(b, (bytes, bytearray)):
            continue
        try:
            lay = _clip_layout(bytes(b))
        except (struct.error, UnicodeDecodeError):
            continue
        if lay is None or lay[0] not in SMALL:
            continue
        src = skeleton(files, lay[0])
        if src is None:
            continue
        new, changed = fix_clip(b, src, dst)
        if new is not None:
            own[p] = new
            n += 1
            names |= set(changed)
    return n, sorted(names)
