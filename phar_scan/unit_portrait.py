"""General portraits (roadmap D8 P1): a copied general whose card has no portrait gets one, copied or rendered.

Written 8 Dec 2026 by a separate AI (Claude, builder "portrait"), not by this toolkit's author. Design:
docs/designs/portrait.md (and d8.md, P1). Untested in game.

A general's card in Pharaoh comes with a portrait, the "porthole" of the battle UI: ui/units/portholes/<card>.png,
portholes/large/<card>.png and minspec_portholes/<card>.png, some with <card>_mask1.png / _mask2.png beside them. All 62
of the game's general cards have one, no regular unit's card has any (measured on the game's file index). A card of the
unit's own (rendered, or the user's picture: unit_card.py) has none, so the general's portrait would show empty.

Spec field on a copied general unit:
  "portrait": {"mode": "copy" | "render"}      none: "copy"
"copy":   CA's portrait files of the copied general's card go into the pack under the unit's card name.
"render": Blender renders a picture of the unit (round 10, a separate AI "mountcards": framed as CA's, whole figure / waist up) (unit_card_render.render_portrait), at the pixel
          sizes of CA's portraits read from the PNG headers on the PC; if that fails, CA's is copied and a warning says why.
A unit whose card already has a portrait (the copied card, or one picked from the game's general cards) needs neither.
"""
import re

import hero_creator as hero
import unit_card
import unit_creator as uc

MODES = ('copy', 'render')
MASKS = ('_mask1', '_mask2')
PORTRAITS = hero.PORTRAITS            # ('portholes', 'portholes/large', 'minspec_portholes')
_REF = {}                             # the first of the game's general portraits, for its sizes


def mode(u):
    m = (u.get('portrait') or {}).get('mode') or 'copy'
    if m not in MODES:
        raise uc.Problem(f"{u.get('key')}: the general's portrait must be one of {', '.join(MODES)}, not '{m}'")
    return m


def out_name(folder):
    """File name of a rendered portrait in its out/cards/<id>/ folder."""
    return folder.replace('/', '_') + '.png'


def has_portrait(files, card):
    return bool(card) and any(files.exists(hero.portrait_path(f, card)) for f in PORTRAITS)


def copy_files(files, src_card, card, read=True):
    """{pack path: bytes}: every portrait file (and mask) CA has for src_card, named for `card` (b'' when not `read`)."""
    out = {}
    if not src_card:
        return out
    for folder in PORTRAITS:
        for suffix in ('',) + MASKS:
            p = hero.portrait_path(folder, src_card + suffix)
            if files.exists(p):
                out[hero.portrait_path(folder, card + suffix)] = files.read(p) if read else b''
    return out


def _where(files):
    for f in (files, getattr(files, 'files', None)):   # the game's files, or unit_art._Overlay over them
        w = getattr(f, 'where', None)
        if w:
            return w
    return ()


def reference_sizes(files):
    """Sizes of the first of the game's general portraits (for a render when the copied card has none)."""
    if 'sizes' not in _REF:
        _REF['sizes'] = {}
        for p in _where(files):
            m = re.match(r'^ui/units/portholes/([^/]+)\.png$', p)
            if m and not m.group(1).endswith(MASKS):
                got = hero.portrait_sizes(files, m.group(1))
                if got:
                    _REF['sizes'] = got
                    break
    return _REF['sizes']


def read_rendered(cards_dir, pid, folder):
    """A rendered portrait's PNG (out/cards/<pid>/<folder>.png)."""
    import os
    if not unit_card.ID_RE.match(pid or '') or folder not in PORTRAITS:
        raise uc.Problem('portrait: unknown picture')
    p = os.path.join(cards_dir, pid, out_name(folder))
    if not os.path.isfile(p):
        raise uc.Problem('portrait: the rendered picture is gone (render it again)')
    with open(p, 'rb') as f:
        return f.read()


def build(gdb, files, u, rows, log, warns, render=None, cards_dir=None, building=True):
    """After unit_card.build(): the general's portrait for the unit's card. Returns {pack path: bytes} for the pack
    (b'' for a render that waits for the build, and for copies on a check: building False, as CA's portraits are up
    to 3 MB each and the editor checks after every edit). render(sizes) -> (portrait id or None, notes)."""
    mu = {r['unit']: r for r in gdb.table('main_units')['rows']}
    src = mu.get(u.get('clone_from')) or {}
    if src.get('caste') != 'lord':
        return {}
    m = mode(u)
    notes = log.setdefault('notes', [])
    mine = next((r for r in rows.get('unit_variants', []) if r.get('unit') == u['key']), None)
    card = ((mine or {}).get('unit_card') or '').lower()
    src_card = unit_card.source_card(gdb, u['clone_from'], src.get('land_unit'))
    sizes = hero.portrait_sizes(files, src_card)
    if sizes:
        notes.append(f"portraits of {src_card}: " + ', '.join(f'{f} {w}x{h}' for f, (w, h) in sizes.items()))
    if not card:
        return {}
    if has_portrait(files, card):
        notes.append(f"general's portrait: the one of the card {card}")
        return {}
    why = ''
    if m == 'render':
        want = sizes or reference_sizes(files)
        if not want:
            why = "the size of the game's portraits could not be read"
        elif render is None:
            why = 'it cannot be rendered here'
        else:
            try:
                pid, rnotes = render(want)
            except uc.Problem as e:
                why = str(e).replace('unit card: ', '', 1)
            else:
                out = {hero.portrait_path(f, card): read_rendered(cards_dir, pid, f) if pid else b''   # b'': a check
                       for f in want}
                notes.append(f"general's portrait: rendered from the unit ({', '.join(f'{w}x{h}' for w, h in want.values())}"
                             f"{'; ' + '; '.join(rnotes) if rnotes else ''}), as {card}")
                return out
    got = copy_files(files, src_card, card, read=building)
    if got:
        if why:
            warns.append(f"{u['key']}: the general's portrait was not rendered ({why}); "
                         f"the portrait of {src_card} is copied instead")
        notes.append(f"general's portrait: copied from {src_card} ({len(got)} files), as {card}")
        return got
    warns.append(f"{u['key']}: its card {card} has no general's portrait (ui/units/portholes/{card}.png) and "
                 + (f"{src_card} has none to copy" if src_card else 'the copied unit has no card to copy one from')
                 + (f", and it was not rendered ({why})" if why else '')
                 + ", so the general's portrait may show empty. "
                 + ("Choose Render from my model in section 9, or pick one of the game's general cards."
                    if m == 'copy' else "Pick one of the game's general cards in section 9."))
    return {}
