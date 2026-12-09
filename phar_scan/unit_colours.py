"""Faction colours of a new unit (round 10, builder "factioncolours").

Written 9 Dec 2026 by a separate AI (Claude), not by this toolkit's author. Design: docs/designs/factioncolours.md.
Untested in game.

How the game colours a unit (measured on CA's files, see the design): each part's wsmodel material has a
t_colour_mask_map; where that mask is red, green or blue the diffuse is multiplied by the faction's primary,
secondary or tertiary colour. unit_art.py already puts the Blender add-on's <set>_mask.dds there. The colours come from
faction_uniform_colours (one row per faction) unless unit_variants_colours has a row for the unit's variant (by
unit_variants.name) and the faction or subculture.

  - copy_variant_colours: clone_unit renames the copied unit's own unit_variants record (name = its land unit) to the
    new key; CA's unit_variants_colours rows for the old name are copied for the new one (fresh keys), so the new unit
    keeps the copied unit's special colours. Nothing happens when there are none.
    Checked 9 Dec on the game's tables (the coordinator's extract): all 1,171 unit_variants_colours rows (table version
    2: no subculture column) name a unit_variants.name, which is the unit's key in 2,344 of 3,099 records; every one has
    soldier_type 'mount': they colour the chariot or horse of 84 mounted units per faction (e.g. 90 rows, 89 factions,
    for the Hittite royal chariots), while the soldiers take faction_uniform_colours. A copied chariot or cavalry unit
    lost its mount's colours before this; the copy (clone_unit + this) was run on two real chariot units: 90 rows
    each, fresh keys, no clash, references resolve.
  - mask_notes: the masks going into the pack, decoded: all black = "no faction colours"; one set over 60% marked =
    far more than CA's armour (1-17%).
  - save_for_blender: out/faction_colours.json, every faction's name and army colours, for the add-on's preview.
"""
import json
import os

import numpy as np

import unit_creator as uc

EDITOR_FILE = 'faction_colours.json'


def copy_variant_colours(gdb, src_unit, new_key, rows, log):
    """Add unit_variants_colours rows for the new unit's renamed unit_variants records. Returns rows added."""
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    src_land = (mu.get(src_unit) or {}).get('land_unit', src_unit)
    old = {(r.get('faction'), r.get('name')) for r in gdb.table('unit_variants')['rows'] if r.get('unit') == src_land}
    old_by_faction = {}
    for f, n in old:
        old_by_faction.setdefault(f, set()).add(n)
    renamed = {}
    for r in rows.get('unit_variants', []):
        if r.get('unit') != new_key:
            continue
        for n in old_by_faction.get(r.get('faction'), ()):
            if n and n != r.get('name'):
                renamed[n] = r.get('name')
    if not renamed:
        return 0
    src_rows = [r for r in gdb.table('unit_variants_colours')['rows'] if r.get('unit_variant') in renamed]
    if not src_rows:
        return 0
    used = {r.get('key') for r in gdb.table('unit_variants_colours')['rows']}
    used |= {r.get('key') for r in rows.get('unit_variants_colours', [])}
    out = rows.setdefault('unit_variants_colours', [])
    for i, r in enumerate(src_rows):
        y = dict(r)
        y['unit_variant'] = renamed[r['unit_variant']]
        y['key'] = uc.fresh_int(f'unit_variants_colours:{new_key}:{i}', used)
        used.add(y['key'])
        out.append(y)
    kinds = sorted({r.get('soldier_type') or 'all' for r in src_rows})
    what = "its chariot's or horse's colours" if kinds == ['mount'] else f"its own colours ({', '.join(kinds)})"
    log.setdefault('notes', []).append(
        f"faction colours: the copied unit's special colours kept, {what} per faction ({len(src_rows)} "
        f"unit_variants_colours row(s), {len({r.get('faction') or r.get('subculture') for r in src_rows})} faction(s))")
    return len(src_rows)


# ---------------------------------------------------------------- the masks (BC1/BC3 decoder, plain numpy)

def decode_dds(data):
    """(h, w, 4) float32 0-1, top row first, of a BC1 (DXT1) or BC3 (DXT5) .dds, legacy or DX10 header (first mip).
    The same as the Blender add-on's core/faction_colours.decode_dds (written by the same separate AI)."""
    if data[:4] != b'DDS ':
        raise ValueError('not a .dds file')
    h, w = int.from_bytes(data[12:16], 'little'), int.from_bytes(data[16:20], 'little')
    four, off = data[84:88], 128
    if four == b'DX10':
        kind, off = {70: 1, 71: 1, 72: 1, 76: 3, 77: 3, 78: 3}.get(int.from_bytes(data[128:132], 'little')), 148
    else:
        kind = {b'DXT1': 1, b'DXT5': 3}.get(four)
    if kind is None:
        raise ValueError(f'unsupported .dds format {four!r}')
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    size = 16 if kind == 3 else 8
    blk = np.frombuffer(data, np.uint8, bw * bh * size, off).reshape(-1, size)
    col = blk[:, 8:] if kind == 3 else blk
    c0 = col[:, 0].astype(np.uint16) | (col[:, 1].astype(np.uint16) << 8)
    c1 = col[:, 2].astype(np.uint16) | (col[:, 3].astype(np.uint16) << 8)

    def rgb(c):
        return np.stack([((c >> 11) & 31) / 31.0, ((c >> 5) & 63) / 63.0, (c & 31) / 31.0], -1).astype(np.float32)

    p0, p1 = rgb(c0), rgb(c1)
    four_c = ((c0 > c1) | (kind == 3))[:, None]
    pal = np.stack([p0, p1, np.where(four_c, (2 * p0 + p1) / 3, (p0 + p1) / 2),
                    np.where(four_c, (p0 + 2 * p1) / 3, 0.0)], 1)
    bits = col[:, 4:8].astype(np.uint32)
    bits = bits[:, 0] | (bits[:, 1] << 8) | (bits[:, 2] << 16) | (bits[:, 3] << 24)
    idx = ((bits[:, None] >> (2 * np.arange(16, dtype=np.uint32))) & 3).astype(np.int64)
    out = np.ones((len(blk), 16, 4), np.float32)
    out[..., :3] = np.take_along_axis(pal, idx[..., None].repeat(3, -1), 1)
    if kind == 3:
        a0, a1 = blk[:, 0].astype(np.float32), blk[:, 1].astype(np.float32)
        ab = np.zeros(len(blk), np.uint64)
        for k in range(6):
            ab |= blk[:, 2 + k].astype(np.uint64) << np.uint64(8 * k)
        ai = ((ab[:, None] >> (3 * np.arange(16, dtype=np.uint64))) & np.uint64(7)).astype(np.int64)
        apal = [a0, a1]
        for k in range(2, 8):
            small = ((6 - k) * a0 + (k - 1) * a1) / 5 if k < 6 else np.full_like(a0, 0.0 if k == 6 else 255.0)
            apal.append(np.where(a0 > a1, ((8 - k) * a0 + (k - 1) * a1) / 7, small))
        out[..., 3] = np.take_along_axis(np.stack(apal, 1) / 255.0, ai, 1)
    img = out.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)
    return np.ascontiguousarray(img[:h, :w])


def mask_notes(key, art_files, log):
    """Notes on the unit's masks among the files going into the pack (its own folder: .../<key>/...). Returns
    {mask file name: (red, green, blue share)}."""
    shares = {}
    for path, data in sorted(art_files.items()):
        p = path.replace('\\', '/').lower()
        if f'/{key.lower()}/' not in p or not p.endswith('_mask.dds'):
            continue
        try:
            m = decode_dds(bytes(data))[..., :3] > 0.5
        except (ValueError, TypeError):
            continue
        shares[os.path.basename(path)] = tuple(float(m[..., k].mean()) for k in range(3))
    if not shares:
        return shares
    notes = log.setdefault('notes', [])
    if not any(sum(s) for s in shares.values()):
        notes.append('faction colours: none (every mask is black), so every faction\'s unit looks the same. In '
                     'Blender: Pharaoh look > Auto Faction Colours, or mark faces')
    else:
        marked = [f'{n[:-len("_mask.dds")]} {sum(s):.0%}' for n, s in shares.items() if sum(s)]
        notes.append('faction colours on: ' + ', '.join(marked))
        big = [n for n, s in shares.items() if sum(s) > 0.6]
        if big:
            notes.append(f"faction colour on over 60% of {', '.join(big)}; CA's armour has 1-17% (bands, plumes, "
                         f"trim): the whole part will be the faction's colour")
    return shares


def apply(gdb, u, rows, art_files, log):
    """Both of the above for one unit of a build (called by editor.py)."""
    if u.get('clone_from') and u.get('key'):
        copy_variant_colours(gdb, u['clone_from'], u['key'], rows, log)
    if u.get('key'):
        mask_notes(u['key'], art_files or {}, log)


# ---------------------------------------------------------------- for the Blender add-on's preview

def faction_list(gdb, tr=lambda k, fallback: fallback):
    """[{key, name, army: [[r, g, b] x 3]}] for every faction with a faction_uniform_colours row, sorted by name."""
    names = {r['key'] for r in gdb.table('factions')['rows']}
    out = []
    for r in gdb.table('faction_uniform_colours')['rows']:
        k = r.get('faction_name')
        if not k or (names and k not in names):
            continue
        army = [[int(r.get(f'{p}_colour_{c}') or 0) for c in 'rgb'] for p in ('primary', 'secondary', 'tertiary')]
        out.append({'key': k, 'name': tr('factions_screen_name_' + k, k), 'army': army})
    out.sort(key=lambda x: (x['name'].lower(), x['key']))
    return out


def save_for_blender(gdb, out_dir, tr=lambda k, fallback: fallback):
    """Write <out_dir>/faction_colours.json (the add-on reads it from <Unit Editor Folder>/out). Never fails the
    caller; returns the path or ''."""
    try:
        data = {'by': 'the unit editor (unit_colours.py)', 'factions': faction_list(gdb, tr)}
        if not data['factions']:
            return ''
        path = os.path.join(out_dir, EDITOR_FILE)
        text = json.dumps(data, indent=1)
        try:
            if open(path, encoding='utf-8').read() == text:
                return path
        except OSError:
            pass
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(text)
        os.replace(tmp, path)
        return path
    except Exception:
        return ''
