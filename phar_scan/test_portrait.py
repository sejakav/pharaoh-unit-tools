"""Self-test of the general's portrait (roadmap D8 P1, unit_portrait.py and unit_card_render.render_portrait).

Written 8 Dec 2026 by a separate AI (Claude, builder "portrait"), not by this toolkit's author. Pure Python with a fake
game database and fake game files (PNG headers only; no CA picture is needed or kept).

    py test_portrait.py
    py test_portrait.py --render <blender.exe> <game files folder> [<more folders>...]

The second form also renders a real portrait through unit_card_render.render_portrait: the game files folders must hold
the Royal Khopesh Guards' models (phar_scan's "Extract unit art samples" puts them in out/extracted) and
animations/skeletons/humanoid01s.anim. <blender.exe> may be a wrapper that runs Blender as a Python module.
Prints PASS / FAIL lines and exits with 1 on a FAIL.
"""
import glob
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hero_creator as hc         # noqa: E402
import unit_creator as uc         # noqa: E402
import unit_portrait as up        # noqa: E402
import unit_steps as us           # noqa: E402

RESULTS = []
SRC = 'phar_main_bodyguard_can_bay_axe_heavy_average'
SRC_CARD = 'phar_main_bodyguard_hero_can_bay_axe_average_default'
OTHER_GEN_CARD = 'phar_map_bodyguard_hero_thr_gen_axe_medium_average_elder'
REG = 'phar_main_nat_royal_khopesh_guards'
KEY = 'my_mod_leopard_general'


def check(name, ok, detail=''):
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f': {detail}' if detail else ''))


def png(w, h, tag=b''):
    """The first bytes of a PNG of w x h (all unit_card.png_size reads) and a tag to tell files apart."""
    return b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + b'IHDR' + struct.pack('>II', w, h) + b'\x08\x06\0\0\0' + tag


class G:
    def __init__(self, src_card=SRC_CARD):
        self.t = {
            'main_units': [{'unit': SRC, 'land_unit': SRC, 'caste': 'lord'},
                           {'unit': REG, 'land_unit': REG, 'caste': 'melee_infantry'}],
            'unit_variants': [{'unit': SRC, 'variant': SRC, 'unit_card': src_card},
                              {'unit': REG, 'variant': REG, 'unit_card': REG}]}

    def table(self, t):
        return {'rows': self.t.get(t, [])}

    def keys_of(self, t, col):
        return {r.get(col) for r in self.t.get(t, [])}


class Files:
    """Fake game files: CA's general card with portraits (some masks, no large mask2), another general card, a
    regular card without any. `where` like packindex.GameFiles."""
    def __init__(self, with_src=True):
        self.where = {}
        cards = [OTHER_GEN_CARD, REG] + ([SRC_CARD] if with_src else [])
        for c in cards:
            for f in ('icons', 'icons_medium', 'icons_big'):
                self.where[f'ui/units/{f}/{c}.png'] = png(136, 280, c.encode())
        gen = [OTHER_GEN_CARD] + ([SRC_CARD] if with_src else [])
        for c in gen:
            self.where[f'ui/units/portholes/{c}.png'] = png(300, 300, c.encode())
            self.where[f'ui/units/minspec_portholes/{c}.png'] = png(150, 150, c.encode())
        if with_src:
            self.where[f'ui/units/portholes/large/{SRC_CARD}.png'] = png(600, 600, b'large')
            self.where[f'ui/units/portholes/{SRC_CARD}_mask1.png'] = png(300, 300, b'm1')
            self.where[f'ui/units/portholes/{SRC_CARD}_mask2.png'] = png(300, 300, b'm2')
            self.where[f'ui/units/minspec_portholes/{SRC_CARD}_mask1.png'] = png(150, 150, b'mm1')

    def exists(self, p):
        return p in self.where

    def read(self, p):
        return self.where[p]


def rows(card=KEY):
    return {'unit_variants': [{'unit': KEY, 'variant': KEY, 'unit_card': card}]}


def spec(mode=None, clone_from=SRC):
    s = {'key': KEY, 'clone_from': clone_from, 'name': 'Leopard General', 'card': {'mode': 'render'}}
    if mode:
        s['portrait'] = {'mode': mode}
    return s


def fresh():
    hc._SIZES.clear()
    up._REF.clear()


def run(u, files=None, g=None, r=None, render=None, cards_dir=None):
    fresh()
    log, warns = {}, []
    out = up.build(g or G(), files or Files(), u, r or rows(), log, warns, render, cards_dir)
    return out, log.get('notes', []), warns


def t_copy():
    f = Files()
    out, notes, warns = run(spec(), f)
    want = {f'ui/units/portholes/{KEY}.png': f'ui/units/portholes/{SRC_CARD}.png',
            f'ui/units/portholes/large/{KEY}.png': f'ui/units/portholes/large/{SRC_CARD}.png',
            f'ui/units/minspec_portholes/{KEY}.png': f'ui/units/minspec_portholes/{SRC_CARD}.png',
            f'ui/units/portholes/{KEY}_mask1.png': f'ui/units/portholes/{SRC_CARD}_mask1.png',
            f'ui/units/portholes/{KEY}_mask2.png': f'ui/units/portholes/{SRC_CARD}_mask2.png',
            f'ui/units/minspec_portholes/{KEY}_mask1.png': f'ui/units/minspec_portholes/{SRC_CARD}_mask1.png'}
    check('copy (the default): exactly the copied general\'s portrait files and masks, under the unit\'s card name',
          set(out) == set(want) and all(out[k] == f.read(v) for k, v in want.items()), sorted(out))
    check('copy: no warning, the note says what was copied and CA\'s sizes',
          not warns and any('copied from ' + SRC_CARD in n for n in notes)
          and any('portholes 300x300' in n and 'portholes/large 600x600' in n for n in notes), str(notes + warns))
    out2, _, _ = run(spec('copy'), f)
    check('copy said out loud is the same as none', out2 == out)
    fresh()
    out3 = up.build(G(), f, spec(), rows(), {}, [], None, None, building=False)
    check('copy on a check: the same paths, nothing read yet', set(out3) == set(out) and not any(out3.values()))


def t_card_has_one():
    out, notes, warns = run(spec(), r=rows(SRC_CARD))
    check('the copied card (CA\'s general card) keeps its own portrait: nothing written, no warning',
          out == {} and not warns and any('the one of the card' in n for n in notes), str(notes + warns))
    out, notes, warns = run(spec('render'), r=rows(OTHER_GEN_CARD), render=lambda s: (_ for _ in ()).throw(AssertionError))
    check('a card picked from the game\'s general cards uses its portrait, even with Render chosen (nothing rendered)',
          out == {} and not warns, str(notes + warns))
    out, notes, warns = run(spec(), r=rows(REG))
    check('a game card without a portrait (a regular unit\'s) gets the copied general\'s',
          f'ui/units/portholes/{REG}.png' in out and not warns, sorted(out))


def t_render():
    asked = []

    def later(sizes):
        asked.append(dict(sizes))
        return None, ['the portrait is rendered when you build (or with Render portrait now)']
    out, notes, warns = run(spec('render'), render=later)
    check('render, on a check: asks for CA\'s sizes of the copied card',
          asked == [{'portholes': (300, 300), 'portholes/large': (600, 600), 'minspec_portholes': (150, 150)}], str(asked))
    check('render, on a check: the three portrait files as placeholders, no masks, no warning',
          out == {f'ui/units/{f}/{KEY}.png': b'' for f in up.PORTRAITS} and not warns, str(sorted(out)) + str(warns))
    tmp = tempfile.mkdtemp(prefix='portrait_test_')
    try:
        pid = '0123456789abcdef'
        os.makedirs(os.path.join(tmp, pid))
        for f, (w, h) in asked[0].items():
            with open(os.path.join(tmp, pid, up.out_name(f)), 'wb') as fh:
                fh.write(png(w, h, b'rendered'))
        out, notes, warns = run(spec('render'), render=lambda s: (pid, ['posed in its stand pose']), cards_dir=tmp)
        check('render, on a build: the rendered PNGs go into the pack at CA\'s sizes',
              {k: hc_size(v) for k, v in out.items()} == {f'ui/units/portholes/{KEY}.png': (300, 300),
                                                          f'ui/units/portholes/large/{KEY}.png': (600, 600),
                                                          f'ui/units/minspec_portholes/{KEY}.png': (150, 150)}
              and all(v.endswith(b'rendered') for v in out.values()) and not warns
              and any('rendered from the unit' in n for n in notes), str(notes + warns))
        try:
            up.read_rendered(tmp, '../../etc', 'portholes')
            ok = False
        except uc.Problem:
            ok = True
        check('a rendered portrait is only read by its id and folder', ok)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def hc_size(b):
    import unit_card
    return unit_card.png_size(b[:24])


def t_fallbacks():
    def no_blender(sizes):
        raise uc.Problem('unit card: Blender 4.2 or later was not found under Program Files')
    out, notes, warns = run(spec('render'), render=no_blender)
    check('render without Blender: CA\'s portrait is copied instead, and a warning says why',
          f'ui/units/portholes/{KEY}.png' in out and out[f'ui/units/portholes/{KEY}.png'].endswith(SRC_CARD.encode())
          and len(warns) == 1 and 'not rendered' in warns[0] and 'Blender' in warns[0], str(warns))
    out, notes, warns = run(spec('render'), render=None)
    check('render where it cannot be rendered at all: copied, with a warning', bool(out) and len(warns) == 1, str(warns))

    nosrc = Files(with_src=False)
    out, notes, warns = run(spec(), nosrc)
    check('copy when the copied general\'s card has no portrait: the warning remains (neither applies)',
          out == {} and len(warns) == 1 and 'may show empty' in warns[0] and 'Render from my model' in warns[0], str(warns))
    asked = []
    out, notes, warns = run(spec('render'), nosrc, render=lambda s: (asked.append(dict(s)), (None, []))[1])
    check('render when the copied card has no portrait: sized like another of the game\'s general portraits, no warning',
          asked == [{'portholes': (300, 300), 'minspec_portholes': (150, 150)}] and not warns
          and set(out) == {f'ui/units/portholes/{KEY}.png', f'ui/units/minspec_portholes/{KEY}.png'}, str(asked) + str(warns))
    out, notes, warns = run(spec('render'), nosrc, render=no_blender)
    check('render failing with nothing to copy: one warning naming both', out == {} and len(warns) == 1
          and 'not rendered' in warns[0] and 'may show empty' in warns[0], str(warns))


def t_others():
    out, notes, warns = run(spec(clone_from=REG), r=rows())
    check('a regular unit is left alone', out == {} and not notes and not warns, str(notes + warns))
    try:
        run(spec('paint'))
        ok = False
    except uc.Problem as e:
        ok = 'portrait' in str(e)
    check('an unknown portrait choice is a plain problem', ok)
    out, notes, warns = run(spec(), r={'unit_variants': []})
    check('no card row: nothing to do', out == {} and not warns)


def t_steps():
    u = {'key': KEY, 'clone_from': SRC, 'name': 'x', 'art': {'folder': 'f'}, 'card': {'mode': 'render'}}
    s = us.step_card(u, {'card_mode': 'render', 'general': True, 'portrait': 'copy'})
    check('steps: a general with a rendered card says the portrait is copied', 'portrait is copied' in s['line'], s['line'])
    s = us.step_card(u, {'card_mode': 'render', 'general': True, 'portrait': 'render'})
    check('steps: ... or rendered from the model', 'portrait is rendered' in s['line'], s['line'])
    s = us.step_card(u, {'card_mode': 'render'})
    check('steps: other units say nothing of portraits', 'portrait' not in s['line'], s['line'])
    s = us.step_card(dict(u, card={'mode': 'game', 'card': 'c'}), {'card_mode': 'game', 'general': True})
    check('steps: a picked game card says its own portrait is used if it has one', 'uses its own' in s['line'], s['line'])


def png_lum(path):
    """Mean luminance of the opaque pixels of an 8-bit RGBA PNG (test_mountcards' reader)."""
    import test_mountcards
    return test_mountcards.png_luminance(path)


def t_render_job(blender, roots):
    """The real renderer: unit_card_render.render_portrait over CA's sample Royal Khopesh Guards."""
    import unit_card
    import unit_card_render as ucr

    class F:
        where = {}

        def _p(self, p):
            return next((os.path.join(r, p) for r in roots if os.path.isfile(os.path.join(r, p))), None)

        def exists(self, p):
            return self._p(p) is not None

        def read(self, p):
            q = self._p(p)
            if q is None:
                raise KeyError(p)
            with open(q, 'rb') as fh:
                return fh.read()

    k = 'phar_main_pharaoh_elite_royal_khopesh_guards'
    g = G()
    g.t['main_units'].append({'unit': k, 'land_unit': k, 'caste': 'lord'})
    g.t['variants'] = [{'variant_name': k, 'variant_filename': k}]
    g.t['battle_animations_table'] = [{'key': 'hu1_basic_sword_and_shield', 'skeleton': 'humanoid01s'}]
    g.t['land_units'] = [{'key': k, 'man_animation': 'hu1_basic_sword_and_shield'}]
    u = {'key': 'test_portrait_general', 'clone_from': k}
    r = {'unit_variants': [{'unit': u['key'], 'variant': k}]}
    tmp = tempfile.mkdtemp(prefix='portrait_render_')
    try:
        with open(os.path.join(tmp, 'blender_path.txt'), 'w') as fh:
            fh.write(blender)
        # CA's shapes at half size (portholes 675x1016, portholes/large 1350x2032, minspec_portholes 568x600)
        sizes = {'portholes': (338, 508), 'portholes/large': (675, 1016), 'minspec_portholes': (284, 300)}
        cards, jobs = os.path.join(tmp, 'cards'), os.path.join(tmp, 'jobs')
        os.makedirs(cards); os.makedirs(jobs)
        pid, notes = ucr.render_portrait(F(), g, u, r, {}, sizes, cards, jobs, tmp, do_render=False)
        check('render job: a check only notes it', pid is None and 'when you build' in notes[0], str(notes))
        pid, notes = ucr.render_portrait(F(), g, u, r, {}, sizes, cards, jobs, tmp)
        got = {f: unit_card.png_size(up.read_rendered(cards, pid, f)[:24]) for f in sizes}
        check('render job: one PNG per portrait folder at the asked sizes', got == sizes, str(got))
        import json
        info = json.load(open(os.path.join(cards, pid, 'portrait.json')))
        full, bust = info['frames']['full'], info['frames']['bust']
        lo, hi = full['frame_m']
        check('render job (round 10, CA\'s framing): portholes show the whole general, ankles to above the head',
              lo < 0.25 and hi > 1.8 and sorted(full['folders']) == ['portholes', 'portholes/large'],
              f'{lo} .. {hi} m, camera {full["camera_distance"]} m, {info["engine"]}')
        lo, hi = bust['frame_m']
        check('render job: minspec_portholes show him from the waist up', 0.6 < lo < 1.2 and hi > 1.8, f'{lo} .. {hi} m')
        check('render job: he holds nothing, as on CA\'s portraits', any('holds nothing' in n for n in info['notes']),
              str(info['notes']))
        ca = os.environ.get('TW_CA_REAL3') or '/home/claude/ca_real3'
        means = {}
        for f in ('portholes', 'minspec_portholes'):
            got = [png_lum(p) for p in sorted(glob.glob(os.path.join(ca, 'ui', 'units', f, '*.png'))) if 'mask' not in p]
            got = [x for x in got if x is not None]
            if got:
                means[f] = sum(got) / len(got)
        if means:
            ours = {'portholes': full['luminance'], 'minspec_portholes': bust['luminance']}
            check('render job: as bright as CA\'s portraits (mean of theirs, within 15%)',
                  all(abs(ours[f] / means[f] - 1) <= 0.15 for f in means),
                  ', '.join(f'{f}: ours {ours[f]:.3f} CA {means[f]:.3f}' for f in means))
        else:
            print('[SKIP] brightness against CA\'s portraits: none here (TW_CA_REAL3)')
        try:
            import numpy as np
            import bpy
            img = bpy.data.images.load(os.path.join(cards, pid, 'portholes_large.png'))
            a = np.array(img.pixels[:]).reshape(img.size[1], img.size[0], 4)[::-1, :, 3]
            top_rows = a[: a.shape[0] // 12].max()
            centre = a[a.shape[0] // 4: 3 * a.shape[0] // 4, a.shape[1] // 3: 2 * a.shape[1] // 3].mean()
            check('render job: transparent above the head, the figure in the middle',
                  top_rows < 0.05 and centre > 0.5, f'top alpha {top_rows:.2f}, centre alpha {centre:.2f}')
            shutil.copy(os.path.join(cards, pid, 'portholes_large.png'), os.path.join(tempfile.gettempdir(), 'test_portrait.png'))
        except ImportError:
            pass
        pid2, _ = ucr.render_portrait(F(), g, u, r, {}, sizes, cards, jobs, tmp)
        check('render job: the second time it is not rendered again (same id, cached)', pid2 == pid)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    for t in (t_copy, t_card_has_one, t_render, t_fallbacks, t_others, t_steps):
        t()
    args = sys.argv[1:]
    if args[:1] == ['--render'] and len(args) >= 3:
        t_render_job(args[1], args[2:])
    print(f"{sum(RESULTS)} of {len(RESULTS)} PASS" if all(RESULTS) else f"{RESULTS.count(False)} FAILED")
    return 0 if all(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())
