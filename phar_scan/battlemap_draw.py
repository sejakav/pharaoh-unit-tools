"""Draws a battle map's plan for review: one page (HTML with SVG drawings) per map, made from the same data BOB reads.

The page has an overview of the whole map and one drawing per battle (catchment): terrain shading, buildings and
walls, no-go ground, each side's deployment zone, the playable area, capture locations, the AI's hints, and for a
settlement the siege AI graph. The validator's findings are listed beside each drawing and marked on it by number.
Nothing here is judged from a picture: every mark is drawn from the map's own numbers.

  python battlemap_draw.py <map folder> [output.html]
Standard library only.
"""
import base64, html, math, os, struct, sys, zlib
import battlemap_read as br, battlemap_check as bc, battlemap_tiff as bt

SIDE = {'0': ('#1f6fb2', 'side 0'), '1': ('#d9822b', 'side 1')}
HINT = {'AIH_AMBUSH_MELEE_LINE': ('#2456c9', 'ambush melee line'), 'AIH_AMBUSH_MISSILE_LINE': ('#2e9b45', 'ambush missile line'),
        'AIH_AMBUSH_CAVALRY_LINE': ('#d13030', 'ambush cavalry line'), 'AIH_AMBUSH_DEFENDER_INITIAL_PATH': ('#111', 'ambush path'),
        'AIH_AMBUSH_ASSAULT_AREA': ('#7b2fbf', 'ambush assault area'), 'AIH_FORT_PERIMETER': ('#7a4a12', 'fort perimeter'),
        'AIH_FORT_APPROACH': ('#b3261e', 'fort approach'), 'AIH_RESERVES_DEPLOYMENT_LINE': ('#555', 'reserves line'),
        'AIH_DEFAULT_DEPLOYMENT_LINE': ('#0a7d7d', 'default deployment line'), 'AIH_DEFENSIVE_HILL': ('#8a6d00', 'defensive hill')}
LEVEL = {'problem': '#b3261e', 'warning': '#b07800', 'note': '#555'}
SOURCE_WORDS = {'guide': "CA's guide", 'maps': "CA's own maps", 'file': 'the files'}


# ---- terrain shading ---------------------------------------------------------------------------------------
BORDER = 256.0        # a map's images reach one tile cell (256 m) beyond the map on every side


def read_heights(path, max_side=384):
    """A coarse grid of heights (rows of floats) from the map's height image, and how many pixels one value stands for."""
    try:
        w, h, spp, bits, fmt, comp = bt.tiff_info(path)
        step = max(1, math.ceil(max(w, h) / max_side))
        v = bt.read_tiff(path, every=step).values()
        return [list(v[r * w:(r + 1) * w:step]) for r in range(len(v) // w)], step
    except Exception:
        return None


def cover_grids(m, gw, gh, step):
    """How many trees, bushes and stones stand in each cell of the shading grid: {kind: rows of counts}."""
    import battlemap_kit as bk
    out = {k: [[0] * gw for _ in range(gh)] for k in ('trees', 'scrub', 'stones')}; px = 2.0 * step
    for e in m.of('ECVegetation'):
        if e.pos is None:
            continue
        x, z = e.at(); i = int((x + BORDER) / px); j = int((z + BORDER) / px)
        if 0 <= i < gw and 0 <= j < gh:
            out[bk.plant_class(e.attr('ECVegetation', 'key') or '')][j][i] += 1
    return out


# ground types worth seeing on the plan: name in the game's table -> (colour, strength, the word in the key)
GROUND_TINTS = {'mud': ((112, 72, 38), 0.85, 'mud'), 'mud_deep': ((70, 42, 20), 0.9, 'deep mud'), 'dynamic_grass_to_mud': ((150, 120, 84), 0.6, 'turns to mud in rain'),
                'dynamic_grass_to_sand': ((226, 204, 120), 0.6, 'soft sand'), 'sand': ((232, 200, 140), 0.5, 'sand'), 'shallow_water': ((93, 170, 220), 0.8, 'shallow water'),
                'road': ((200, 150, 110), 0.7, 'road')}


def ground_grids(m, gw, gh, step):
    """What the map's own images say about its ground, on the shading grid: 'forest' (0 to 1: how much forest texture,
    where the game plants trees) and one grid of 0/1 per painted ground type. Needs the catalogue; without it, nothing."""
    out = {}
    try:
        import battlemap_catalogue as bcat
        cat = bcat.load()
    except Exception:
        return out
    def image(kind, word):
        for i, _ in m.images.get(kind, {}).get('layers', []):
            p = os.path.join(m.folder, f'{m.name}.{word}.{i}.tif')
            if os.path.exists(p):
                return p
    try:
        slots = [i for i in range(1, 9) if cat.data['textures'].get(m.settings.get(f'texture_{i}', '')) == 'forest']
        p = image('Blend8', 'blend')
        if p and slots:
            im = bt.read_tiff(p, every=step); w = im.w; d = im.data; rows = []
            for r in range(min(gh, im.h)):
                base = r * w * 8
                rows.append([min(1.0, sum(d[base + x * 8 + s - 1] for s in slots) / 255.0) for x in range(0, w, step)][:gw])
            out['forest'] = rows
        p = image('GroundType', 'ground_type')
        if p:
            im = bt.read_tiff(p, every=step); w = im.w; d = im.data; names = {g['id']: g['name'] for g in cat.data['ground_types']}
            for r in range(min(gh, im.h)):
                for i, v in enumerate(d[r * w:(r + 1) * w:step][:gw]):
                    n = names.get(v)
                    if n in GROUND_TINTS:
                        out.setdefault(n, [[0] * gw for _ in range(gh)])[r][i] = 1
    except Exception:
        pass
    return out


def shade_png(rows, cover=None, full=1.0, ground=None):
    """A hillshaded, height-tinted PNG (as a data: URL) from a grid of heights. cover: counts of plants per cell,
    drawn as tints (trees dark green, scrub pale green, stones grey); full: the count that gives the whole tint."""
    h, w = len(rows), len(rows[0]); lo = min(map(min, rows)); hi = max(map(max, rows)); span = (hi - lo) or 1.0
    tints = [(cover[k], c, s) for k, c, s in (('scrub', (150, 165, 95), 0.45), ('stones', (120, 118, 112), 0.5), ('trees', (52, 96, 52), 0.85)) if cover and k in cover]
    under = [(ground[k], GROUND_TINTS[k][0], GROUND_TINTS[k][1]) for k in GROUND_TINTS if ground and k in ground]       # painted ground types, under the plants
    forest = ground.get('forest') if ground else None
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            v = rows[y][x]; dx = rows[y][min(w - 1, x + 1)] - rows[y][max(0, x - 1)]; dz = rows[min(h - 1, y + 1)][x] - rows[max(0, y - 1)][x]
            light = max(0.55, min(1.25, 1.0 - (dx + dz) / span * 6.0))      # lit from the top left
            t = (v - lo) / span
            r, g, b = 196 + 40 * t, 190 + 30 * t, 160 + 20 * t                # low ground darker and greener, high ground paler
            for grid, col, strength in under:
                if grid[y][x]:
                    r, g, b = r + (col[0] - r) * strength, g + (col[1] - g) * strength, b + (col[2] - b) * strength
            if forest and forest[y][x] > 0.08:
                a = min(1.0, forest[y][x] * 1.3) * 0.8
                r, g, b = r + (52 - r) * a, g + (96 - g) * a, b + (52 - b) * a
            for grid, col, strength in tints:
                n = grid[y][x]
                if n:
                    a = min(1.0, n / full) * strength
                    r, g, b = r + (col[0] - r) * a, g + (col[1] - g) * a, b + (col[2] - b) * a
            raw += bytes(max(0, min(255, int(c * light))) for c in (r, g, b))
    def chunk(k, data):
        return struct.pack('>I', len(data)) + k + data + struct.pack('>I', zlib.crc32(k + data) & 0xffffffff)
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(bytes(raw), 6)) + chunk(b'IEND', b'')
    return 'data:image/png;base64,' + base64.b64encode(png).decode(), lo, hi


def find_height_image(m):
    ids = [i for i, _ in m.images.get('Height', {}).get('layers', [])]
    for i in ids:
        p = os.path.join(m.folder, f'{m.name}.height.{i}.tif')
        if os.path.exists(p):
            return p
    return None


# ---- drawing -----------------------------------------------------------------------------------------------
def P(pts):
    return ' '.join(f'{x:.1f},{z:.1f}' for x, z in pts)


def _footprints():
    """Building footprints from the catalogue, if it has been built ({} if not: buildings are then drawn as marks)."""
    try:
        import battlemap_catalogue as bcat
        return bcat.load().data['footprints']['buildings']
    except Exception:
        return {}


_FOOT = _footprints()


def building_marks(m):
    """Buildings as small marks; walls, gates and towers stand out. [(x, z, kind)]"""
    out = []
    for e in m.of('ECBuilding'):
        if e.pos is None:
            continue
        k = e.attr('ECBuilding', 'key') or ''
        kind = 'gate' if 'gate' in k else 'tower' if 'tower' in k or 'bastion' in k else 'wall' if 'wall' in k else 'vp' if 'victory_point' in k else 'building'
        x, z = e.at(); box = _FOOT.get(k)
        if box and e.rot is not None and kind == 'building':   # a measured building is drawn as its footprint
            c, s = math.cos(math.radians(e.rot[1])), math.sin(math.radians(e.rot[1]))
            out.append((x, z, kind, [(x + a * c + b * s, z - a * s + b * c) for a, b in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]))]))
        else:
            out.append((x, z, kind, None))
    return out


def svg_panel(m, W, H, view, body, marks, shade, px=760):
    x0, z0, x1, z1 = view; vw, vh = x1 - x0, z1 - z0
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.0f} {z0:.0f} {vw:.0f} {vh:.0f}" width="{px}" height="{px * vh / vw:.0f}" '
         f'style="background:#e9e4d6;border:1px solid #bbb">']
    if shade:
        s.append(f'<image href="{shade}" x="{-BORDER:.0f}" y="{-BORDER:.0f}" width="{W + 2 * BORDER:.0f}" height="{H + 2 * BORDER:.0f}" preserveAspectRatio="none" opacity="0.9"/>')
    s.append(f'<rect x="0" y="0" width="{W}" height="{H}" fill="none" stroke="#333" stroke-width="{vw / 380:.1f}"/>')
    u = vw / 760      # one screen pixel in metres
    col = {'building': '#5b5348', 'wall': '#2b2620', 'gate': '#b3261e', 'tower': '#2b2620', 'vp': '#c79a00'}
    for x, z, k, poly in marks:
        if x0 <= x <= x1 and z0 <= z <= z1 and poly and u < 2.6:
            s.append(f'<polygon points="{P(poly)}" fill="{col[k]}" opacity="0.8"/>')
        elif x0 <= x <= x1 and z0 <= z <= z1:
            r = u * (3.2 if k in ('gate', 'tower', 'vp') else 2.2 if k == 'wall' else 1.5)
            s.append(f'<rect x="{x - r:.1f}" y="{z - r:.1f}" width="{2 * r:.1f}" height="{2 * r:.1f}" fill="{col[k]}" opacity="{0.9 if k != "building" else 0.55}"/>')
    s += body(u)
    bar = 100 if vw < 1500 else 500
    s.append(f'<g><rect x="{x0 + 14 * u:.1f}" y="{z1 - 22 * u:.1f}" width="{bar}" height="{4 * u:.1f}" fill="#111"/>'
             f'<text x="{x0 + 14 * u:.1f}" y="{z1 - 26 * u:.1f}" font-size="{12 * u:.1f}" font-family="sans-serif" fill="#111">{bar} m</text></g>')
    s.append('</svg>')
    return '\n'.join(s)


def catchment_body(m, I, nogo, findings):
    ents = I['entities']
    def body(u):
        s = []
        for g in nogo + [e.shape() for e in ents if e.kind == 'ECNoGoRegion' and e.shape()]:
            s.append(f'<polygon points="{P(g)}" fill="#b3261e" fill-opacity="0.22" stroke="#b3261e" stroke-width="{u:.1f}" stroke-opacity="0.6"/>')
        if I.get('playable'):
            s.append(f'<polygon points="{P(I["playable"])}" fill="none" stroke="#111" stroke-width="{2 * u:.1f}" stroke-dasharray="{8 * u:.0f} {5 * u:.0f}"/>')
        for al, sd in I.get('sides', {}).items():
            c = SIDE.get(al, ('#666', ''))[0]
            for a in sd['add']:
                s.append(f'<polygon points="{P(a)}" fill="{c}" fill-opacity="0.28" stroke="{c}" stroke-width="{2 * u:.1f}"/>')
            for a in sd['sub']:
                s.append(f'<polygon points="{P(a)}" fill="#fff" fill-opacity="0.55" stroke="{c}" stroke-width="{1.5 * u:.1f}" stroke-dasharray="{4 * u:.0f} {3 * u:.0f}"/>')
        for e in ents:
            sh = e.shape()
            if not sh:
                continue
            if e.kind == 'ECDeploymentZoneRegion' and 'GUERRILLA' in (e.attr(e.kind, 'region_type') or ''):
                s.append(f'<polygon points="{P(sh)}" fill="none" stroke="#444" stroke-width="{u:.1f}" stroke-dasharray="{2 * u:.0f} {4 * u:.0f}"/>')
            elif e.kind == 'ECSiegeAIBoundary':
                s.append(f'<poly{"gon" if e.closed else "line"} points="{P(sh)}" fill="none" stroke="#7b2fbf" stroke-opacity="0.35" stroke-width="{0.8 * u:.1f}"/>')
            elif e.kind == 'ECSiegeAINode':
                s.append(f'<polygon points="{P(sh)}" fill="#7b2fbf" fill-opacity="0.3" stroke="#5a1f8f" stroke-width="{1.2 * u:.1f}"/>')
            elif e.kind == 'ECSiegeAIEdge':
                t = e.attr(e.kind, 'siege_ai_edge_type')
                s.append(f'<polyline points="{P(sh)}" fill="none" stroke="{"#111" if t == "SAET_WALL" else "#5a1f8f"}" stroke-width="{(3 if t == "SAET_STREET" else 2) * u:.1f}"/>')
            elif e.kind == 'ECBattlefieldZone':
                s.append(f'<polygon points="{P(sh)}" fill="none" stroke="#0a7d7d" stroke-width="{1.5 * u:.1f}"/>')
            elif e.kind == 'ECAISeparator':
                s.append(f'<polygon points="{P(sh)}" fill="none" stroke="#7a4a12" stroke-width="{1.5 * u:.1f}" stroke-dasharray="{6 * u:.0f} {3 * u:.0f}"/>')
            elif e.kind == 'ECAIHint':
                c = HINT.get(e.attr('ECAIHint', 'type'), ('#f0f', ''))[0]; t = e.attr('ECAIHint', 'type')
                wd = (4 if t in ('AIH_AMBUSH_DEFENDER_INITIAL_PATH', 'AIH_FORT_PERIMETER') else 2.5) * u
                if e.closed:
                    s.append(f'<polygon points="{P(sh)}" fill="{c}" fill-opacity="{0.0 if t == "AIH_FORT_PERIMETER" else 0.2}" stroke="{c}" stroke-width="{wd:.1f}"/>')
                else:
                    s.append(f'<polyline points="{P(sh)}" fill="none" stroke="{c}" stroke-width="{wd:.1f}"/>')
                    if t in ('AIH_AMBUSH_DEFENDER_INITIAL_PATH', 'AIH_FORT_APPROACH'):      # which way it runs
                        s.append(f'<circle cx="{sh[0][0]:.1f}" cy="{sh[0][1]:.1f}" r="{5 * u:.1f}" fill="#fff" stroke="{c}" stroke-width="{2 * u:.1f}"/>')
                        s.append(f'<circle cx="{sh[-1][0]:.1f}" cy="{sh[-1][1]:.1f}" r="{5 * u:.1f}" fill="{c}"/>')
            elif e.kind == 'ECCaptureLocation':
                major = e.attr(e.kind, 'importance') == 'CLIT_MAJOR'; t = e.attr(e.kind, 'type') or ''
                if t:
                    s.append(f'<polygon points="{P(sh)}" fill="{"#f2c200" if major else "#fff"}" fill-opacity="0.75" stroke="#7a5c00" stroke-width="{1.5 * u:.1f}"/>')
        for n, f in findings:
            if f.at:
                c = LEVEL[f.level]
                s.append(f'<g><circle cx="{f.at[0]:.1f}" cy="{f.at[1]:.1f}" r="{11 * u:.1f}" fill="#fff" stroke="{c}" stroke-width="{3 * u:.1f}"/>'
                         f'<text x="{f.at[0]:.1f}" y="{f.at[1] + 4 * u:.1f}" font-size="{12 * u:.1f}" font-family="sans-serif" font-weight="700" text-anchor="middle" fill="{c}">{n}</text></g>')
        return s
    return body


def view_of(I, W, H):
    polys = [I['playable']] if I.get('playable') else []
    for sd in I.get('sides', {}).values():
        polys += sd['add']
    polys += [e.shape() for e in I['entities'] if e.kind in ('ECAIHint', 'ECSiegeAINode', 'ECCaptureLocation') and e.shape()]
    if not polys:
        return (0, 0, W, H)
    x0, z0, x1, z1 = bc.bbox(polys); pad = 0.06 * max(x1 - x0, z1 - z0) + 30
    x0, z0, x1, z1 = max(0, x0 - pad), max(0, z0 - pad), min(W, x1 + pad), min(H, z1 + pad)
    if (x1 - x0) < 0.6 * (z1 - z0):      # keep panels from getting too tall and thin
        c = (x0 + x1) / 2; half = 0.3 * (z1 - z0); x0, x1 = max(0, c - half), min(W, c + half)
    return (x0, z0, x1, z1)


WORDS = {'settlement': 'Settlement battle', 'ambush': 'Ambush', 'field': 'Field battle', 'extras': 'Extras only'}


def review_page(folder, out=None, thumb=None):
    """Writes the review page for a map folder; returns (path, findings). thumb: also write a small picture of the
    whole map there (an SVG file), for a contact sheet of many maps."""
    m = br.BattleMap(folder, art=True)
    F, info = bc.check(m)
    try:                                                   # buildings against the ground: needs the catalogue (generated maps)
        import battlemap_catalogue as bcat
        F += bc.check_ground(m, bcat.load())
    except (FileNotFoundError, ValueError):
        pass
    W, H = m.size_m(bc.TILE)
    hp = find_height_image(m); got = read_heights(hp) if hp else None
    shade = None
    if got:
        rows, step = got
        cover = cover_grids(m, len(rows[0]), len(rows), step)
        ground = ground_grids(m, len(rows[0]), len(rows), step)
        shade = shade_png(rows, cover, full=max(1.0, 0.5 * (2.0 * step) ** 2 / 100.0), ground=ground)      # about half a plant per 100 m2 reads as thick

    marks = building_marks(m)
    cats = bc.catchments(m)
    nogo = [e.shape() for e in cats.get('', []) if e.kind == 'ECNoGoRegion' and e.shape()]
    esc = html.escape
    n = {k: sum(1 for f in F if f.level == k) for k in LEVEL}
    verdict = ('<b style="color:#b3261e">Not ready: %d problem(s)</b>' % n['problem'] if n['problem'] else
               '<b style="color:#b07800">Check the %d warning(s)</b>' % n['warning'] if n['warning'] else '<b style="color:#2e6b34">Passes every check</b>')
    h = [f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{esc(m.name)}: battle map review</title><style>'
         'body{font:14px/1.45 system-ui,"Segoe UI",sans-serif;color:#22201c;background:#f6f3ec;margin:20px}h1{font-size:20px;margin:0 0 4px}'
         'h2{font-size:16px;margin:26px 0 6px}.row{display:flex;gap:18px;align-items:flex-start;flex-wrap:wrap}.side{max-width:420px}'
         '.f{margin:3px 0}.n{display:inline-block;min-width:20px;font-weight:700}.hint{color:#6f6a60;font-size:12px}'
         '.key span{display:inline-block;margin:0 12px 4px 0;white-space:nowrap}.key i{display:inline-block;width:14px;height:10px;margin-right:4px;vertical-align:middle}'
         '</style></head><body>',
         f'<h1>{esc(m.name)}</h1><div>{m.cols} x {m.rows} tiles, {W:.0f} x {H:.0f} m · {verdict}'
         f' · {n["warning"]} warning(s), {n["note"]} note(s)</div>',
         '<div class="hint">Drawn from the map\'s own files. Positions are as the files store them (x to the right, z downwards).'
         + ('' if shade else ' No terrain shading: the height image could not be read here.')
         + (f' Ground from {shade[1]:.0f} to {shade[2]:.0f} m.' if shade else '') + '</div>',
         '<div class="key" style="margin-top:8px">'
         + ''.join(f'<span><i style="background:{c};opacity:{o}"></i>{t}</span>' for c, o, t in (
             ('#1f6fb2', .5, 'side 0 deploys'), ('#d9822b', .5, 'side 1 deploys'), ('#b3261e', .35, 'no-go ground'), ('#f2c200', .9, 'victory point'),
             ('#7b2fbf', .5, 'siege AI node and street'), ('#7a4a12', 1, 'fort perimeter'), ('#2b2620', 1, 'wall, tower'), ('#b3261e', 1, 'gate / fort approach'),
             ('#345f34', .85, 'trees and forest'), ('#96a55f', .6, 'scrub'), ('#70482a', .85, 'mud'), ('#967854', .6, 'turns to mud in rain'), ('#e2cc78', .6, 'soft sand'), ('#2456c9', 1, 'ambush melee'), ('#2e9b45', 1, 'ambush missile'), ('#d13030', 1, 'ambush cavalry'), ('#111', 1, 'ambush path, playable area (dashed)'))) + '</div>']
    def flist(fs):
        return ''.join(f'<div class="f"><span class="n" style="color:{LEVEL[f.level]}">{i}</span>{f.level.capitalize()}: {esc(f.text)}'
                       f' <span class="hint">({SOURCE_WORDS[f.source]})</span></div>' for i, f in fs) or '<div class="hint">Nothing found.</div>'
    general = list(enumerate([f for f in F if f.where not in info], 1))
    def overview(u):
        s = [f'<polygon points="{P(g)}" fill="#b3261e" fill-opacity="0.2"/>' for g in nogo]
        for name, I in info.items():
            if I['kind'] != 'extras':
                x0, z0, x1, z1 = view_of(I, W, H)
                s.append(f'<rect x="{x0:.0f}" y="{z0:.0f}" width="{x1 - x0:.0f}" height="{z1 - z0:.0f}" fill="none" stroke="#111" stroke-width="{2 * u:.1f}"/>'
                         f'<text x="{x0 + 8 * u:.0f}" y="{z0 + 18 * u:.0f}" font-size="{14 * u:.1f}" font-family="sans-serif" font-weight="700">{esc(name)}</text>')
        return s
    h.append(f'<h2>The whole map</h2><div class="row">{svg_panel(m, W, H, (0, 0, W, H), overview, marks, shade and shade[0], px=560)}'
             f'<div class="side">{flist(general)}<div class="hint" style="margin-top:8px">{len(marks)} buildings, '
             f'{len(m.of("ECVegetation"))} trees and plants, {len(m.of("ECPrefab"))} prefabs, {len(nogo)} shared no-go regions.</div></div></div>')
    for name in sorted(info):
        I = info[name]
        if I['kind'] == 'extras':
            continue
        fs = list(enumerate([f for f in F if f.where == name], 1))
        facts = []
        for al, sd in sorted(I.get('sides', {}).items()):
            facts.append(f'{SIDE.get(al, ("", "side " + al))[1]}: {sd["area"].m2 / 10000:.1f} ha to deploy on')
        if I['kind'] == 'settlement':
            k = lambda kind, **a: len([e for e in I['entities'] if e.kind == kind and all(e.attr(kind, x) == v for x, v in a.items())])
            facts.append(f'{k("ECSiegeAINode")} area nodes, {k("ECSiegeAIEdge", siege_ai_edge_type="SAET_STREET")} streets, '
                         f'{k("ECAIHint", type="AIH_FORT_APPROACH")} fort approaches, {k("ECCaptureLocation")} capture locations')
        h.append(f'<h2>{esc(name)}: {WORDS[I["kind"]]}</h2><div class="row">'
                 f'{svg_panel(m, W, H, view_of(I, W, H), catchment_body(m, I, nogo, fs), marks, shade and shade[0])}'
                 f'<div class="side">{flist(fs)}<div class="hint" style="margin-top:8px">{"<br>".join(esc(x) for x in facts)}</div></div></div>')
    h.append('</body></html>')
    out = out or os.path.join(folder, m.name + '_review.html')
    with open(out, 'w', encoding='utf-8') as f:
        f.write('\n'.join(h))
    if thumb:
        def small(u):
            s = [f'<polygon points="{P(g)}" fill="#b3261e" fill-opacity="0.2"/>' for g in nogo]
            for name, I in info.items():
                if I.get('playable'):
                    s.append(f'<polygon points="{P(I["playable"])}" fill="none" stroke="#111" stroke-width="{2.5 * u:.1f}"/>')
                for al, sd in I.get('sides', {}).items():
                    for g in ([] if sd['sub'] else sd['add']):               # a zone with a part cut out (the attacker's, round a town) would cover the picture
                        s.append(f'<polygon points="{P(g)}" fill="{SIDE.get(al, ("#888", ""))[0]}" fill-opacity="0.45" stroke="{SIDE.get(al, ("#888", ""))[0]}" stroke-width="{1.5 * u:.1f}"/>')
            return s
        with open(thumb, 'w', encoding='utf-8') as f:
            f.write(svg_panel(m, W, H, (0, 0, W, H), small, marks, shade and shade[0], px=320))
    return out, F


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path, F = review_page(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print('written:', path, '|', sum(f.level == 'problem' for f in F), 'problem(s),', sum(f.level == 'warning' for f in F), 'warning(s)')
