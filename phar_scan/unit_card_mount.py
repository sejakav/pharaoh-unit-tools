"""Unit cards that show the mount: the rider in the saddle on his horse or camel, a chariot with its team and crew.

Written 9 Dec 2026 by a separate AI (Claude, builder "mountcards"), not by this toolkit's author. Design:
docs/designs/mountcards.md. Untested in game.

unit_card_render.plan(..., mount=True) (only the unit card's render() asks for it) hands its job here. For a unit
whose land_units row names a mount or an engine, extend() turns the job into a list of groups, each a set of models on
one skeleton in one pose, placed at the origin or at a bone of an earlier group:
  - horsemen and camel riders: the rider (the unit's own look, as the foot card has it) in his table's SEATED stand
    (slot 1), and the mount (mounts -> variants -> its look) in the mount table's stand; both at the entity origin,
    which is where CA's clips put them (measured: horse root 1.36 m up at z 0, rider hips 1.64 m up 0.58 m ahead);
  - chariots: the chariot model on its tech skeleton (battlefield_engines -> warscape_animated(_lod), tech/<model>.anim)
    turned to face forwards, each horse or ox at ap_draughtposition_<i> in its stand, one man per crew role
    (officers -> crew group -> battle_personalities) at his rider_attachment_point in his table's stand.
Rows and files are read with the mod's own on top, so the user's own horse (unit_horse: mounts <key>_horse), chariot body
(unit_chariot_body), crew looks (unit_chariot) and horse clips (unit_horse_anim, unit_anim.GENERATED) are what is drawn.
card_mount_blender.py renders the job. When anything is missing, the job is returned unchanged (the rider standing, as
before) with a note that says what was missing.
"""
import hashlib
import os
import struct
import xml.etree.ElementTree as ET

import rmv2
from assets import norm

MOUNT_RENDERER = 3   # 2: CA's framing (round 10 follow-up); 3: CA's brightness (the foot card's dimmed lights); raise when the mounted card's look changes, so cached mounted cards are rendered again
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, 'card_mount_blender.py')

# Framing, matched to CA's own cards of six mounted units (round 10 follow-up, ui/units/icons_big read from the game):
# CA shows the mount from its side with its head to the card's right and the rider at the left edge, cropped at the
# horse's chest; a chariot's card is a close side view of the box with one crewman above it, no horses in sight.
# azimuth/elevation in degrees (positive azimuth: the mount's head to the right), top_share: the top of the focus man's
# head that far down the card, lean: how far the centre moves from his hips towards the mount's head, bottom: the card's
# bottom edge in metres above the ground, or above the focus man's feet with bottom_from "focus" (chariots: their
# floors stand 0.6-0.8 m up), crew "focus": only the chosen crewman is drawn, as on CA's chariot cards.
FRAME = {'horse01': {'azimuth': 30.0, 'elevation': -4.0, 'lens': 50.0, 'top_share': 0.25, 'lean': 0.65, 'bottom': 0.75},
         'camel01': {'azimuth': 30.0, 'elevation': -4.0, 'lens': 50.0, 'top_share': 0.30, 'lean': 0.6, 'bottom': 1.3},
         'chariot': {'azimuth': 45.0, 'elevation': 8.0, 'lens': 50.0, 'top_share': 0.25, 'lean': 0.0, 'bottom': -0.35,
                     'bottom_from': 'focus', 'crew': 'focus'}}
SEAT_SKELETONS = ('horse01', 'camel01')   # a rider sits on these; an ox only pulls (the Sea Peoples' oxen chariot)


class _Rows:
    """The game's tables with the unit's own rows on top (own rows are found first)."""
    def __init__(self, gdb, rows):
        self.gdb, self.rows = gdb, rows or {}

    def table(self, t):
        try:
            base = self.gdb.table(t)['rows']
        except Exception:   # a data.pack table the schema can't read: the unit's own rows only
            base = []
        return {'rows': list(self.rows.get(t, [])) + list(base)}

    def keys_of(self, t, col):
        return {r.get(col) for r in self.table(t)['rows']}


def _one(rows, col, val):
    return next((r for r in rows if r.get(col) == val), None) if val not in (None, '') else None


# ---------------------------------------------------------------- stand clips

def table_stand(files, table):
    """The first stand clip (slot 1) of an animation table that is in the game's (or the mod's) files: a table built
    this run (unit_anim.GENERATED: the user's own clips) first, then CA's animation_tables.animpack. None if none."""
    import unit_card_render as ucr
    if not table:
        return None
    frgs = []
    try:
        import unit_anim
        own = unit_anim.GENERATED.get(table.lower())
        if own:
            frgs.append(own)
    except ImportError:
        pass
    if files.exists(ucr.TABLES):
        if ucr.TABLES not in ucr._TABLES:
            try:
                ucr._TABLES[ucr.TABLES] = ucr._animpack(files.read(ucr.TABLES))
            except Exception:
                ucr._TABLES[ucr.TABLES] = {}
        frg = ucr._TABLES[ucr.TABLES].get(f'animations/animation_tables/{table.lower()}.frg')
        if frg:
            frgs.append(frg)
    for frg in frgs:
        try:
            for slot, anim in ucr.frg_entries(frg):
                if slot == 1 and files.exists(anim):
                    return anim
        except struct.error:
            continue
    return None


# ---------------------------------------------------------------- models (as unit_card_render.plan gathers them)

def model_entry(files, model, slot, attach, put):
    """One model as plan() lists it: {'name', 'file', 'attach', textures...}, and its skeleton name. Raises on files
    it cannot read (callers note and leave the model out)."""
    import unit_card_render as ucr
    geo, found = ucr._wsmodel(files, model)
    if not files.exists(geo):
        raise KeyError(f'{geo} not found')
    m = {'name': slot, 'file': put(geo, '.rigid_model_v2'), 'attach': attach or None}
    model_obj = rmv2.read(files.read(geo))
    lod0 = model_obj.lods[0].parts
    for i, part in enumerate(lod0):   # older (Troy) models and chariots name their textures inside, by slot number
        for slot_no, path in getattr(part.material, 'textures', []) or []:
            path = norm(path.split(b'\0', 1)[0].decode('latin-1') if isinstance(path, bytes) else str(path))
            for kind, (_, no) in ucr.KINDS.items():
                if slot_no == no and i not in found[kind] and files.exists(path):
                    found[kind][i] = path
    for kind, got in found.items():
        m[kind] = [put(got[i], '.dds') if i in got else None for i in range(len(lod0))]
    return m, model_obj.skeleton


def look(files, vmd, put, notes, what, soldier=0):
    """(models, {skeleton: file}, default skeleton) of a look (a variant mesh definition), or None if nothing of it
    could be read; notes say what was left out."""
    import unit_card_render as ucr
    models, skeletons = [], {}
    try:
        slots = ucr._slots(files, vmd, soldier=soldier)
    except ET.ParseError as e:
        notes.append(f'{what}: its look {vmd} could not be read ({e})')
        return None
    for slot, attach, model in slots:
        try:
            m, sk = model_entry(files, model, slot, attach, put)
        except (ET.ParseError, ValueError, KeyError, struct.error, IndexError) as e:
            notes.append(f'{what} {slot}: could not be read ({e}), left out')
            continue
        models.append(m)
        if sk and sk not in skeletons and files.exists(f'animations/skeletons/{sk}.anim'):
            skeletons[sk] = put(f'animations/skeletons/{sk}.anim', '.anim')
    if not models or not skeletons:
        notes.append(f'{what}: no model of its look {vmd} could be read' if not models else
                     f'{what}: the skeleton of its look {vmd} is not in the game files')
        return None
    return models, skeletons, next(iter(skeletons))


def _group(name, got, pose, **kw):
    models, skeletons, default = got
    g = {'name': name, 'models': models, 'skeletons': skeletons, 'skeleton': default, 'pose': pose}
    g.update(kw)
    return g


def _short(path):
    return path.rsplit('/', 1)[-1].rsplit('.', 1)[0]


# ---------------------------------------------------------------- the job

def kind(gdb, u, rows):
    """'rider', 'chariot' or None for the unit's land_units row (its own, else the copied unit's)."""
    land = _land(_Rows(gdb, rows), u)
    if not land:
        return None
    return 'chariot' if land.get('engine') else 'rider' if land.get('mount') else None


def _land(over, u):
    t = over.table('land_units')['rows']
    own = _one(t, 'key', u.get('key'))
    if own:
        return own
    mu = _one(over.table('main_units')['rows'], 'unit', u.get('clone_from'))
    return _one(t, 'key', (mu or {}).get('land_unit'))


def _rider_table(over, u, land):
    """The rider's table: the unit's own (built this run) or its land_units row's."""
    return land.get('man_animation') or ''


def extend(files, gdb, u, rows, job, how, put, notes, soldier=0):
    """(job, how): the card job with the mount, or unchanged with a note when the unit has none or it can't be drawn."""
    over = _Rows(gdb, rows)
    land = _land(over, u)
    if not land or not (land.get('engine') or land.get('mount')):
        return job, how
    try:
        if land.get('engine'):
            out = _chariot(files, over, u, land, job, put, notes, soldier)
        else:
            out = _rider(files, over, u, land, job, put, notes)
    except Exception as e:   # never stop a build over the card's mount
        notes.append(f'the card could not show the mount ({type(e).__name__}: {e}); the unit is shown on foot')
        return job, how
    if out is None:
        return job, how
    new, how2 = out
    new.update({'renderer': job.get('renderer'), 'mount_renderer': MOUNT_RENDERER, 'kind': 'mounted_card'})
    if os.path.isfile(SCRIPT):   # a change to the mounted card's Blender script renders mounted cards again
        new['script'] = hashlib.sha1(open(SCRIPT, 'rb').read()).hexdigest()[:16]
    return new, how2


def _rider(files, over, u, land, job, put, notes):
    from unit_horse import mount_chain
    mt, v, vmd, skel = mount_chain(over, land.get('mount'))
    noun = {'camel01': 'camel', 'oxen01': 'ox'}.get(skel, 'horse')
    if mt is None:
        notes.append(f"card: its mount {land.get('mount')} is not in the game's mounts table, so the rider is shown "
                     "standing")
        return None
    if skel and skel not in SEAT_SKELETONS:
        notes.append(f'card: a rider on a {skel} mount is not drawn yet, so the rider is shown standing')
        return None
    if v is None or not files.exists(vmd):
        notes.append(f"card: the {noun}'s look ({mt.get('variant')}) is not in the game files, so the rider is shown "
                     "standing")
        return None
    seat = table_stand(files, _rider_table(over, u, land))
    if not seat:
        notes.append("card: the rider's stand clip was not found, so the rider is shown standing")
        return None
    mount_pose = table_stand(files, mt.get('animation'))
    if not mount_pose:
        notes.append(f"card: the {noun}'s stand clip ({mt.get('animation')}) was not found, so the rider is shown "
                     "standing")
        return None
    got = look(files, vmd, put, notes, f'card: the {noun}')
    if got is None:
        return None
    rider = _group('rider', (job['models'], job['skeletons'], job['skeleton']), put(seat, '.anim'), twist=0.0)
    beast = _group(noun, got, put(mount_pose, '.anim'))
    frame = dict(FRAME.get(skel) or FRAME['horse01'])
    new = {'scene': 'rider', 'groups': [rider, beast], 'focus': 0, 'lean_to': [1], 'frame': frame}
    mine = ' (yours)' if str(mt.get('key') or '').startswith((u.get('key') or '\0') + '_') else ''
    how = (f"the saddle on his {noun}{mine} ({mt.get('key')}): rider in {_short(seat)}, {noun} in "
           f"{_short(mount_pose)}")
    return new, how


def _chariot(files, over, u, land, job, put, notes, soldier):
    import unit_chariot as uchar
    import unit_chariot_body as ucb
    import unit_creator as uc
    from unit_horse import mount_chain
    try:
        body = ucb.body_of(over, files, land.get('engine'))
    except uc.Problem as e:
        notes.append(f'card: {e}, so the chariot is not drawn')
        return None
    if not body.get('model') or not body.get('tech') or not body.get('bones'):
        notes.append("card: the chariot's model or its skeleton (tech/*.anim) is not in the game files, so the chariot "
                     "is not drawn")
        return None
    try:
        cm, csk = model_entry(files, body['model'], 'chariot', None, put)
    except (ET.ParseError, ValueError, KeyError, struct.error, IndexError) as e:
        notes.append(f"card: the chariot's model {body['model']} could not be read ({e}), so the chariot is not drawn")
        return None
    bones = body['bones']
    sk = csk or body.get('skeleton') or 'chariot'
    groups = [{'name': 'chariot', 'models': [cm], 'skeletons': {sk: put(body['tech'], '.anim')}, 'skeleton': sk,
               'pose': None, 'unturn': True}]
    yours = str(body['row'].get('key') or '').startswith(u.get('key') or '\0')   # unit_chariot_body's copy, under the unit's key
    said = [f"its chariot{' (yours)' if yours else ''} ({_short(body['model'])})"]
    # the team: one horse (ox) per draught point
    draught = sorted(b for b in bones if b.lower().startswith('ap_draughtposition'))
    if not draught and body['row'].get('draught_attachment_point') in bones:
        draught = [body['row']['draught_attachment_point']]
    mt, v, vmd, mskel = mount_chain(over, land.get('mount')) if land.get('mount') else (None, None, '', '')
    noun = {'oxen01': 'ox', 'camel01': 'camel'}.get(mskel, 'horse')
    if mt is None or v is None or not files.exists(vmd):
        notes.append(f"card: the chariot's {noun}s ({land.get('mount') or 'none named'}) could not be found, so the "
                     "chariot is drawn without them")
    elif not draught:
        notes.append("card: the chariot's skeleton has no draught points, so it is drawn without its team")
    else:
        pose = table_stand(files, mt.get('animation'))
        got = look(files, vmd, put, notes, f'card: the {noun}')
        if got and pose:
            for i, b in enumerate(draught):
                groups.append(_group(f'{noun}{i}', got, put(pose, '.anim'), place={'group': 0, 'bone': b}))
            own = str(mt.get('key') or '').startswith((u.get('key') or '\0') + '_')
            said.append(f"{len(draught)} {'oxen' if noun == 'ox' else noun + 's'}{' (yours)' if own else ''} in {_short(pose)}")
        elif got:
            notes.append(f"card: the {noun}s' stand clip ({mt.get('animation')}) was not found, so the chariot is "
                         "drawn without them")
    # the crew: one man per role, at his place on the chariot
    crew_points = sorted(b for b in bones if b.lower().startswith('ap_crewposition'))
    try:
        _off, _group_key, pers, _missing = uchar.crew_chain(over, land)
    except uchar.Unreadable as e:
        notes.append(f'card: {e}')
        pers = []
    variants = {r.get('variant_name'): r for r in over.table('variants')['rows'][::-1]}   # own rows win
    focus, crew, taken, labels = None, [], set(), {}
    for p in pers:
        at = p.get('rider_attachment_point') or ''
        short, label, _w = uchar.role_name(p.get('key', ''), _group_key, p.get('man_animations_table'), taken)
        taken.add(short)
        if at not in bones:
            notes.append(f"card: the {label.lower()} stands at {at or 'no place'}, which the chariot's skeleton doesn't "
                         "have, so he is left out")
            continue
        vr = variants.get(p.get('variant'))
        vpath = uchar.definition_path(vr) if vr else ''
        got = look(files, vpath, put, notes, f'card: the {label.lower()}', soldier) if vr and files.exists(vpath) else None
        pose = table_stand(files, p.get('man_animations_table'))
        if got is None or pose is None:
            notes.append(f"card: the {label.lower()}'s " + ('look' if got is None else 'stand clip') +
                         " was not found, so he is left out")
            continue
        groups.append(_group(f'crew_{short}', got, put(pose, '.anim'), place={'group': 0, 'bone': at}, twist=0.0))
        crew.append(label.lower())
        labels[len(groups) - 1] = f'the {label.lower()}'
        if focus is None or at.lower() == 'ap_crewposition_1':   # the man at the second place (archer, spearman)
            focus = len(groups) - 1
    if not crew and crew_points:   # no crew group: the unit's own figure at the crew places, in its stand
        pose = job.get('pose')
        n = max(1, min(len(crew_points), _crew_count(over, u, land)))
        for b in crew_points[:n]:
            groups.append(_group(f'crew_{b}', (job['models'], job['skeletons'], job['skeleton']), pose,
                                 place={'group': 0, 'bone': b}))
        focus = len(groups) - n + (1 if n > 1 else 0)   # the second place when there are two or more
        crew = [f'{n} of the unit\'s own men']
    if focus is None:
        notes.append("card: no crewman could be placed on the chariot, so the unit is shown on foot")
        return None
    said.append('crew: ' + ', '.join(crew) + f' (the card shows {labels.get(focus, "one")})')
    frame = dict(FRAME['chariot'])
    team = [i for i, x in enumerate(groups) if x.get('place', {}).get('bone', '').lower().startswith('ap_draught')]
    return {'scene': 'chariot', 'groups': groups, 'focus': focus, 'lean_to': team, 'frame': frame}, '; '.join(said)


def _crew_count(over, u, land):
    """Men per chariot (num_men / num_engines), 1 if not known."""
    mu = _one(over.table('main_units')['rows'], 'unit', u.get('key')) or \
        _one(over.table('main_units')['rows'], 'unit', u.get('clone_from')) or {}
    try:
        return max(1, int(float(mu.get('num_men'))) // max(1, int(float(land.get('num_engines')))))
    except (TypeError, ValueError):
        return 1
