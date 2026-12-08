"""Guided new-unit steps (roadmap A10): one checklist from copying a game unit to building the pack.

Written 8 Dec 2026 by a separate AI (Claude, builder "a10"), not by this toolkit's author. See docs/designs/a10.md.

A new unit's page shows six steps at the top, each worked out here from the unit as the page has it, what its folders
hold and the last check of the mod:
  1 copy a game unit (sections 1, 2), 2 your own model (section 7), 3 its look (section 8), 4 animations (section 10),
  5 unit card (section 9), 6 check and build (the Checks panel and Build pack).
Each step is {'n', 'title', 'state', 'line', 'go'}; state is one of
  'done'      nothing more to do here,
  'todo'      needs you (the line says what),
  'optional'  fine as it is, the line says what you could do,
  'warn'      done, but the checks before building (unit_checks.py, A7) or the check of the mod warned about it.
'go' tells the page where a click takes you: {'section': number or 'checks', 'focus': CSS selector}.
Plain words only: no table names, no slot numbers. Pure Python: reads only the unit's own folders, never the game.
"""
import os

import unit_anim
import unit_checks

STATES = ('done', 'todo', 'optional', 'warn')
STANDIN_SUFFIX = '_standin.rigid_model_v2'


def _clean(folder):
    return (folder or '').strip().strip('"')


def art_folder(folder):
    """What an art folder holds, enough to say whether the Blender export is there: {'exists', 'models', 'packs',
    'parts', 'textures', 'standin'}."""
    folder = _clean(folder)
    out = {'exists': bool(folder) and os.path.isdir(folder), 'models': 0, 'packs': 0, 'parts': False, 'textures': 0,
           'standin': False}
    if not out['exists']:
        return out
    try:
        names = os.listdir(folder)
    except OSError:
        out['exists'] = False
        return out
    for n in names:
        low = n.lower()
        if low.endswith(STANDIN_SUFFIX):
            out['standin'] = True
        elif low.endswith('.rigid_model_v2'):
            out['models'] += 1
        elif low.endswith('.pack'):
            out['packs'] += 1
        elif low.endswith('_parts.json'):
            out['parts'] = True
        elif low.endswith('.dds'):
            out['textures'] += 1
    return out


def clips_folder(folder):
    """The clips the add-on wrote into a folder: {'ok', 'clips', 'error'} (unit_anim.own_clips, errors in plain words)."""
    folder = _clean(folder)
    if not folder:
        return {'ok': False, 'clips': 0, 'error': ''}
    try:
        d = unit_anim.own_clips(folder)
    except Exception as exc:   # unit_creator.Problem or a broken file: say it, never fail the page
        return {'ok': False, 'clips': 0, 'error': str(exc).replace('animations: ', '')}
    return {'ok': True, 'clips': len(d.get('clips') or []), 'error': ''}


def facts(unit, ui=None):
    """What the unit's folders hold. ui: what the page knows that the saved unit doesn't (see steps())."""
    ui = ui or {}
    art = unit.get('art') or {}
    anim = unit.get('anim') or {}
    return {'art': art_folder(art.get('folder')) if (art or ui.get('art_on')) else None,
            'clips': clips_folder(anim.get('clips')) if anim.get('clips') else None}


def _mine(text, unit):
    """Does a line from the check speak of this unit (its name or key)?"""
    name, key = (unit.get('name') or '').strip(), (unit.get('key') or '').strip()
    return bool((name and name in text) or (key and key in text))


def _first(lines):
    s = lines[0].split(': ', 1)
    return s[1] if len(s) == 2 and len(s[0]) < 60 else lines[0]


def _step(n, title, state, line, section, focus=''):
    return {'n': n, 'title': title, 'state': state, 'line': line, 'go': {'section': section, 'focus': focus}}


def step_copy(unit, src_name):
    t = 'Copy a game unit'
    if not unit.get('clone_from'):
        return _step(1, t, 'todo', 'Pick the game unit to start from: yours gets its stats, weapons and moves.', 1, '#q')
    if not (unit.get('name') or '').strip():
        return _step(1, t, 'todo', 'Give your unit a name.', 2, '#name')
    import unit_creator as uc
    if not uc.KEY_RE.match(unit.get('key') or ''):
        return _step(1, t, 'todo', 'Its key needs 3 to 80 lowercase letters, digits or underscores.', 2, '#key')
    return _step(1, t, 'done', f"Copied from {src_name or unit['clone_from']}.", 2, '#name')


def step_model(unit, fx, ui, warns):
    t = 'Your own model'
    art, a = unit.get('art') or {}, (fx or {}).get('art')
    if not art and not ui.get('art_on'):
        return _step(2, t, 'optional', 'It wears the copied unit\'s model. To use yours, export it from Blender '
                     '(Export Pharaoh Unit) and pick it here.', 7, '#arton')
    if not _clean(art.get('folder')):
        return _step(2, t, 'todo', 'Pick your model from the library list, or type the folder Blender exported it to.',
                     7, '[data-lib=art]')
    if not a or not a['exists']:
        return _step(2, t, 'todo', 'The folder isn\'t there any more: pick it again from the library list.', 7,
                     '[data-lib=art]')
    mode = art.get('mode') or 'whole'
    if not a['models'] and not a['packs']:
        return _step(2, t, 'todo', 'The folder has no model yet: in Blender, press Export Pharaoh Unit.', 7, '#artdir')
    if a['parts'] and mode != 'parts':
        return _step(2, t, 'todo', 'Blender exported it in parts: choose "parts, with versions" under "The model is".',
                     7, '#artmode')
    if mode == 'parts' and not a['parts']:
        return _step(2, t, 'todo', 'The folder has no parts list: choose "the whole soldier", or export it from '
                     'Blender with Parts.', 7, '#artmode')
    if mode != 'parts' and a['models'] > 1:
        return _step(2, t, 'todo', 'The folder has more than one model: keep only this unit\'s.', 7, '#artdir')
    if warns:
        return _step(2, t, 'warn', _first(warns), 7, '#artcheck')
    what = 'in parts' if mode == 'parts' else 'armour only' if mode == 'armour' else 'the whole soldier'
    return _step(2, t, 'done', f'Your model ({what}) is in its folder.', 7, '#artcheck')


def step_look(unit):
    t = 'Its look'
    look = unit.get('look') or {}
    n = len(look.get('slots') or {})
    if n:
        return _step(3, t, 'done', f"{n} part{'s' if n > 1 else ''} taken from other game units.", 8, '')
    if (look.get('standin') or 'auto') != 'auto':
        return _step(3, t, 'done', 'Its far-away look is chosen.', 8, '')
    return _step(3, t, 'optional', 'Mix in helmets, armour or shields from other game units if you like.', 8, '')


def step_anim(unit, fx, warns):
    t = 'Animations'
    anim = unit.get('anim') or {}
    slots = anim.get('slots') or {}
    own = sum(1 for v in slots.values() if isinstance(v, dict) and v.get('own'))
    other = len(slots) - own
    c = (fx or {}).get('clips')
    if anim.get('clips') and c is not None and not c['ok']:
        return _step(4, t, 'todo', (c['error'] or 'Your clips folder can\'t be read.') if len(c['error']) < 160
                     else 'Your clips folder can\'t be read: export the clips from Blender again.', 10, '#aclips')
    if anim.get('clips') and c and c['ok'] and not c['clips']:
        return _step(4, t, 'todo', 'Your clips folder has no clips yet: export them from Blender.', 10, '#aclips')
    if anim.get('clips') and not own:
        return _step(4, t, 'todo', f"{c['clips'] if c else 'Your'} clip{'s' if not c or c['clips'] != 1 else ''} "
                     'loaded but not used: press Use my clips.', 10, '#aautofill')
    if not slots:
        return _step(4, t, 'optional', 'It moves like the copied unit. To use your own moves, pick your clips and '
                     'press Use my clips.', 10, '[data-lib=clips]')
    if warns:
        return _step(4, t, 'warn', _first(warns), 10, '')
    parts = []
    if own:
        parts.append(f"{own} action{'s' if own > 1 else ''} play your clips")
    if other:
        parts.append(f"{other} play{'s' if other == 1 else ''} other game units' clips")
    return _step(4, t, 'done', ', '.join(parts) + '. Preview any of them in section 10.', 10, '')


def card_mode(unit, ui):
    """The card choice as the page shows it (the server's default as unit_card.default_mode)."""
    import unit_card
    return (ui or {}).get('card_mode') or (unit.get('card') or {}).get('mode') or unit_card.default_mode(unit)


def step_card(unit, ui):
    t = 'Unit card'
    card, m = unit.get('card') or {}, card_mode(unit, ui)
    if m == 'game' and not card.get('card'):
        return _step(5, t, 'todo', 'Pick one of the game\'s cards from the list.', 9, '[name=cardmode]')
    if m == 'own' and not card.get('id'):
        return _step(5, t, 'todo', 'Pick your picture and crop it to the card.', 9, '[name=cardmode]')
    if m == 'render':
        return _step(5, t, 'done', 'A picture of your unit, made from its models when you build.' + portrait_line(m, ui),
                     9, '[name=cardmode]')
    if m == 'copied':
        if unit.get('art') or (unit.get('look') or {}).get('slots'):
            return _step(5, t, 'warn', 'It shows the copied unit, which looks different from yours: choose a picture '
                         'of your unit.', 9, '[name=cardmode]')
        return _step(5, t, 'optional', 'It shows the copied unit\'s card. Pick another or your own picture if you '
                     'like.', 9, '[name=cardmode]')
    return _step(5, t, 'done', 'Your card is chosen.' + portrait_line(m, ui), 9, '[name=cardmode]')


def portrait_line(m, ui):
    """For a general's unit with a card other than the copied one: which portrait the general gets (unit_portrait.py).
    Added by a separate AI (Claude, builder "portrait", D8 P1)."""
    ui = ui or {}
    if not ui.get('general') or m == 'copied':
        return ''
    if ui.get('portrait') == 'render':
        return " The general's portrait is rendered from your model."
    return (" The general's portrait is copied from the copied general's card" +
            (" (a card picked from the game's general cards uses its own)." if m == 'game' else '.'))


def step_build(unit, earlier, check):
    t = 'Check and build'
    if check is None:
        return _step(6, t, 'todo', 'Checking the mod…', 'checks', '#build')
    probs = [p for p in check.get('problems') or [] if _mine(p, unit)]
    if probs:
        return _step(6, t, 'todo', 'Fix this first: ' + _first(probs), 'checks', '')
    if check.get('problems'):
        return _step(6, t, 'todo', 'The check found a problem elsewhere in the mod: see Checks on the right.',
                     'checks', '')
    todo = [s for s in earlier if s['state'] == 'todo']
    if todo:
        return _step(6, t, 'todo', f"Finish step {todo[0]['n']} first.", todo[0]['go']['section'], todo[0]['go']['focus'])
    warns = [w for w in check.get('warnings') or [] if _mine(w, unit)]
    if check.get('built'):
        return _step(6, t, 'warn' if warns else 'done', 'Built. Enable the mod in the game launcher and find your '
                     'unit in a custom battle.', 'checks', '')
    if warns:
        return _step(6, t, 'warn', f"Ready to build, with {len(warns)} warning{'s' if len(warns) > 1 else ''} "
                     'about it (Checks, right): press Build pack.', 'checks', '#build')
    return _step(6, t, 'todo', 'All set: press Build pack.', 'checks', '#build')


def steps(unit, fx=None, check=None, ui=None, src_name='', anim_warns=None):
    """The six steps and the "Next" line for one new unit.

    unit: the unit as the page saves it (spec form). fx: facts(unit, ui) (worked out here if None). check: the last
    check of the mod as the page got it, {'problems', 'warnings', 'built'} or None while none ran yet. ui: what the
    saved form drops, {'art_on': own-model box ticked, 'card_mode': the card choice}. anim_warns: the A7 animation
    warnings of the last check for this unit (editor.py keeps them); art warnings come fresh from unit_checks."""
    ui = ui or {}
    if fx is None:
        fx = facts(unit, ui)
    try:
        art_w = unit_checks.art_warnings(unit) if unit.get('art') else []
    except Exception:
        art_w = []
    anim_w = [w for w in (anim_warns or []) if w not in art_w]
    first = step_copy(unit, src_name)
    if first['state'] == 'todo':   # nothing else means much before a unit is copied
        rest = [_step(n, t, 'optional', 'After step 1.', s) for n, t, s in
                ((2, 'Your own model', 7), (3, 'Its look', 8), (4, 'Animations', 10), (5, 'Unit card', 9))]
        out = [first] + rest + [_step(6, 'Check and build', 'todo', 'After step 1.', 'checks', '')]
    else:
        out = [first, step_model(unit, fx, ui, art_w), step_look(unit), step_anim(unit, fx, anim_w), step_card(unit, ui)]
        out.append(step_build(unit, out, check))
    nxt = next((s for s in out if s['state'] == 'todo'), None) or next((s for s in out if s['state'] == 'warn'), None)
    if nxt is None:
        line = 'Everything is done. Change anything above and build again.'
    else:
        line = f"Step {nxt['n']}, {nxt['title'].lower()}: {nxt['line']}"
    return {'steps': out, 'next': line, 'current': nxt['n'] if nxt else 0}
