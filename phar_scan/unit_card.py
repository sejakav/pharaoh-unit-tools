"""Unit cards for new units: keep the copied unit's card, point at another of the game's cards, or ship your own picture.

Added by a separate AI (Claude), not the original author of phar_scan. 7 Dec 2026.

How Pharaoh finds a unit's card (checked in the game's files): the unit's unit_variants rows name it in `unit_card`, and
the game reads ui/units/icons/<card>.png (136x280), ui/units/icons_medium/<card>.png (244x520) and
ui/units/icons_big/<card>.png (544x1112), each a picture on a transparent background. A faction-colour mask
(<card>_mask1.png) and a painted "alt" set are optional: 2,802 of the game's 4,854 cards have no mask and 3,437 no alt set.

The page crops your picture to these three sizes itself (so no image library is needed here) and sends the PNGs to
save_own(), which keeps them under out/cards/<id>/ until a build puts them in the pack. A card made this way is named
after the unit's key, so it never replaces one of the game's files.
"""
import hashlib
import os
import re
import struct

import unit_creator as uc

SIZES = {'icons': (136, 280), 'icons_medium': (244, 520), 'icons_big': (544, 1112)}
MODES = ('copied', 'game', 'own', 'render')
ID_RE = re.compile(r'^[0-9a-f]{16}$')
CARD_RE = re.compile(r'^[a-z0-9_]+$')
_PNG = b'\x89PNG\r\n\x1a\n'


def png_size(data):
    """(width, height) of a PNG, or None when the bytes are not one."""
    if len(data) < 24 or data[:8] != _PNG or data[12:16] != b'IHDR':
        return None
    return struct.unpack('>II', data[16:24])


def card_path(folder, card):
    return f'ui/units/{folder}/{card}.png'


class Cards:
    """The game's unit cards, for the page's picker."""
    def __init__(self, files, gdb, tr):
        self.files, self.gdb, self.tr = files, gdb, tr
        self._list = None

    def list(self):
        if self._list is None:
            have = set()
            for p in self.files.where:
                m = re.match(r'^ui/units/icons/([^/]+)\.png$', p)
                if m and not m.group(1).endswith('_mask1') and self.files.exists(card_path('icons_big', m.group(1))):
                    have.add(m.group(1))
            names = {}
            land = {r['key']: r for r in self.gdb.table('land_units')['rows']}
            for r in self.gdb.table('unit_variants')['rows']:
                c = (r.get('unit_card') or '').lower()
                if c in have:
                    u = r.get('unit') or ''
                    nm = self.tr('land_units_onscreen_name_' + u, '') if u in land else ''
                    if nm:
                        names.setdefault(c, set()).add(nm)
            self._list = sorted(({'card': c, 'names': sorted(names.get(c, ()))} for c in have),
                                key=lambda x: ((x['names'] or [x['card']])[0].lower(), x['card']))
        return self._list


def source_card(gdb, unit_key, land_unit=None):
    """The card a game unit shows (its first unit_variants row that names one)."""
    for r in gdb.table('unit_variants')['rows']:
        if r.get('unit') in (unit_key, land_unit) and r.get('unit_card'):
            return r['unit_card'].lower()
    return ''


# ---------------------------------------------------------------- your own picture

def save_own(out_dir, pngs):
    """Keep the three PNGs the page made from your picture. Returns the id the spec stores."""
    blobs = {}
    for folder, (w, h) in SIZES.items():
        b = pngs.get(folder)
        if not isinstance(b, (bytes, bytearray)):
            raise uc.Problem(f'unit card: the {folder} picture is missing')
        if png_size(b) != (w, h):
            raise uc.Problem(f'unit card: the {folder} picture should be a {w}x{h} PNG')
        blobs[folder] = bytes(b)
    cid = hashlib.sha1(b''.join(blobs[f] for f in SIZES)).hexdigest()[:16]
    d = os.path.join(out_dir, cid)
    os.makedirs(d, exist_ok=True)
    for folder, b in blobs.items():
        with open(os.path.join(d, folder + '.png'), 'wb') as f:
            f.write(b)
    return cid


def read_own(out_dir, cid, folder):
    if not ID_RE.match(cid or '') or folder not in SIZES:
        raise uc.Problem('unit card: unknown picture')
    p = os.path.join(out_dir, cid, folder + '.png')
    if not os.path.isfile(p):
        raise uc.Problem('unit card: the saved picture is gone (pick the picture again)')
    with open(p, 'rb') as f:
        return f.read()


# ---------------------------------------------------------------- the build

def default_mode(u):
    """A unit with its own model or a changed look (unit_look.py) gets a card rendered from it unless another is chosen;
    others keep the copied one."""
    return 'render' if u.get('art') or (u.get('look') or {}).get('slots') else 'copied'


def build(files, out_dir, u, rows, log, render=None):
    """Point the new unit's unit_variants rows at its card. Returns {pack path: bytes} to add to the pack.
    render() -> (card id or None, notes) renders the unit (unit_card_render.py); None means "when you build"."""
    card = u.get('card') or {}
    mode = card.get('mode') or default_mode(u)
    if mode not in MODES:
        raise uc.Problem(f"{u['key']}: unknown unit card choice '{mode}'")
    if mode == 'copied':
        return {}
    mine = [r for r in rows.get('unit_variants', []) if r.get('unit') == u['key']]
    if not mine:
        raise uc.Problem(f"{u['key']}: no unit_variants row to give the unit card to")
    out = {}
    if mode == 'game':
        name = (card.get('card') or '').lower()
        if not CARD_RE.match(name) or not all(files.exists(card_path(f, name)) for f in SIZES):
            raise uc.Problem(f"{u['key']}: the game has no unit card called '{card.get('card')}'")
        note = f"unit card: the game's {name}"
    else:
        name = u['key']
        if any(files.exists(card_path(f, name)) for f in SIZES):
            name += '_card'   # never replace one of the game's own files
        cid, how = card.get('id'), 'your own picture'
        if mode == 'render':
            if render is None:
                raise uc.Problem(f"{u['key']}: the unit card cannot be rendered here")
            cid, notes = render()
            how = 'rendered from the unit, ' + '; '.join(notes)
        for folder in SIZES:
            out[card_path(folder, name)] = read_own(out_dir, cid, folder) if cid else b''   # b'': a check, not a build
        note = f'unit card: {how}, as {name}'
    for r in mine:
        r['unit_card'] = name
    log.setdefault('notes', []).append(note)
    return out
