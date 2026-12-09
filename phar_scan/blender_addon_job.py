"""Runs inside Blender, started by the unit editor (blender_jobs.py): the add-on's one-button jobs without opening Blender.

  blender -b --python-exit-code 3 -P blender_addon_job.py -- <job.json> <result.json>

job.json: {"kind": "model" | "anims", "output_dir": ..., and for "model": "model" (a .fbx, .glb, .gltf or .blend file),
"name" (the export name), "mode" (WHOLE or ARMOUR, used only when the add-on would ask); for "anims": "folder" (the
Mixamo clips), "weapon" (a weapon type key, or "" to let the clip names decide), "set_name" (or "")}.
result.json: {"ok", "level", "lines" (the add-on's own summary), "library", "where", "blend"}.

It only calls the add-on's own functions (one_button.make_unit, make_animations): the same chain as the Start here
panel's two buttons, with the answers to the panel's questions given in the job. Written 9 Dec 2026 (editor runs the
add-on, roadmap stage 2).
"""
import importlib
import json
import os
import sys
import traceback

import addon_utils
import bpy

args = sys.argv[sys.argv.index('--') + 1:]
JOB, RESULT = args[0], args[1]


def finish(d):
    with open(RESULT, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)


def addon():
    names = [m.__name__ for m in addon_utils.modules() if m.__name__.split('.')[-1] == 'tw_unit_bridge']
    if not names:
        raise RuntimeError('The Total War Unit Bridge add-on is not installed in this Blender. Run Setup.bat once.')
    name = names[0]
    if name not in bpy.context.preferences.addons:
        addon_utils.enable(name, default_set=False)
    try:
        return importlib.import_module(name + '.one_button'), importlib.import_module(name + '.library_ui')
    except ImportError:
        ver = '.'.join(map(str, getattr(sys.modules.get(name), 'bl_info', {}).get('version', ()))) or 'an older version'
        raise RuntimeError(f'The Total War Unit Bridge add-on in this Blender is {ver}, older than the Start here buttons '
                           '(0.9.0). Install the newest tw_unit_bridge zip (Setup.bat, or Blender: Edit > Preferences > '
                           'Get Extensions > Install from Disk).') from None


def load_model(path):
    """Put the model in an empty scene (or open the .blend); return the objects Make Unit should use."""
    ext = os.path.splitext(path)[1].lower()
    if ext == '.blend':
        bpy.ops.wm.open_mainfile(filepath=path)
        return [o for o in bpy.context.scene.objects if o.type in ('MESH', 'ARMATURE') and o.visible_get()]
    bpy.ops.wm.read_homefile(use_empty=True)
    before = set(bpy.data.objects)
    if ext == '.fbx':
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext in ('.glb', '.gltf'):
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        raise RuntimeError(f'{os.path.basename(path)}: give a .fbx, .glb, .gltf or .blend file')
    new = [o for o in bpy.data.objects if o not in before and o.type in ('MESH', 'ARMATURE')]
    if not new:
        raise RuntimeError(f'{os.path.basename(path)} has no model in it')
    return new


def main():
    with open(JOB, encoding='utf-8') as f:
        job = json.load(f)
    ob, lib = addon()
    stop = ob._Stop
    try:
        if job['kind'] == 'model':
            objs = load_model(job['model'])
        else:
            bpy.ops.wm.read_homefile(use_empty=True)
            objs = []
        ctx = bpy.context
        props = ctx.scene.tw_bridge
        props.game = 'PHARAOH'
        props.output_dir = job['output_dir']
        if job['kind'] == 'anims':
            props.batch_input_dir = job['folder']
            if job.get('weapon'):
                props.unit_preset = job['weapon']          # marks it chosen, sets the grips
            else:
                ob.animation_questions(props)              # the clip names decide it when they can
            if job.get('set_name'):
                props.clip_set_name = job['set_name']
            level, lines = ob.make_animations(ctx, props)
            where = str(lib.library_root(props) / lib.clip_set_name(props)) if props.save_to_library else \
                os.path.join(job['output_dir'], 'anims', 'pharaoh')
        else:
            props.export_name = job.get('name') or 'custom_unit'
            ob._select(ctx, objs)
            plan = ob.plan_unit(ctx, props)
            if plan['stop']:
                raise stop(plan['stop'])
            mode = job.get('mode') if plan['ask'] and job.get('mode') in ('WHOLE', 'ARMOUR') else plan['mode']
            level, lines = ob.make_unit(ctx, props, mode)
            where = str(lib.unit_dir(props))
        blend = os.path.join(job['output_dir'], (job.get('name') or job.get('set_name') or job['kind']) + '.blend')
        try:   # the scene as it ended, to fine-tune by hand in Blender
            bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
        except Exception:
            blend = ''
        finish({'ok': True, 'level': level, 'lines': lines, 'library': str(lib.library_root(props)) if props.save_to_library else '',
                'where': where, 'blend': blend})
    except stop as exc:
        finish({'ok': False, 'lines': [str(exc)]})


try:
    main()
except Exception as exc:
    finish({'ok': False, 'lines': [f'Blender stopped: {exc}'], 'trace': traceback.format_exc()})
    sys.exit(3)
