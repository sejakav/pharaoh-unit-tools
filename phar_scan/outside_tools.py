"""Look at a built pack in the community tools: RPFM (the whole pack) and AssetEditor (a model or clip from it).

Added for the "New unit" mode (redesign, 9 Dec 2026). Only reads the pack's file list (packindex) and starts the
programs; nothing is written. AssetEditor is asked through its open-file pipe, as Map Workshop does; if it isn't
running, it is started and the page says to press Open again once its window is up.
Where the programs are: out/tools.json ({"assetedit_exe": ..., "rpfm_dir": ...}) if present, else the usual
download folders.
"""
import json, os, subprocess, sys, time

import packindex

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = r'\\.\pipe\TheAssetEditor.Ipc'
_DL = os.path.join(os.path.expanduser('~'), 'Downloads')
DEFAULTS = {
    'assetedit_exe': os.path.join(_DL, 'AssetEditor_079', 'AssetEditor', 'AssetEditor.exe'),
    'rpfm_dir': os.path.join(_DL, 'rpfm-v5.3.3-x86_64-pc-windows-msvc'),
}
MODEL_EXT = ('.variantmeshdefinition', '.wsmodel', '.rigid_model_v2')
ANIM_EXT = ('.anim',)


class ToolError(Exception):
    pass


def settings():
    s = dict(DEFAULTS)
    p = os.path.join(HERE, 'out', 'tools.json')
    try:
        with open(p, encoding='utf-8') as f:
            s.update({k: v for k, v in json.load(f).items() if k in DEFAULTS and isinstance(v, str) and v})
    except (OSError, ValueError):
        pass
    return s


def rpfm_exe(s=None):
    d = (s or settings())['rpfm_dir']
    for name in ('rpfm_ui.exe', 'rpfm.exe'):
        if os.path.isfile(os.path.join(d, name)):
            return os.path.join(d, name)
    return None


def assetedit_exe(s=None):
    p = (s or settings())['assetedit_exe']
    return p if os.path.isfile(p) else None


def pack_contents(pack, unit_keys=()):
    """What a built pack holds that is worth looking at: models and clips, the unit's own first."""
    if not os.path.isfile(pack):
        return None
    try:
        idx = packindex.read_index(pack)
    except (OSError, packindex.PackError) as e:
        return {'error': str(e)}
    names = [f[0] for f in idx['files']]
    keys = [k.lower() for k in unit_keys if k]
    mine = lambda n: any(k in n for k in keys)
    order = lambda n: (not mine(n), n)
    return {'files': len(names),
            'modified': time.strftime('%d %b %H:%M', time.localtime(os.path.getmtime(pack))),
            'models': sorted((n for n in names if n.endswith(MODEL_EXT)), key=order)[:300],
            'anims': sorted((n for n in names if n.endswith(ANIM_EXT)), key=order)[:300],
            'textures': sum(n.endswith('.dds') for n in names)}


def state(pack, unit_keys=()):
    s = settings()
    return {'pack': pack, 'built': pack_contents(pack, unit_keys),
            'rpfm': rpfm_exe(s), 'assetedit': assetedit_exe(s),
            'rpfm_hint': s['rpfm_dir'], 'assetedit_hint': s['assetedit_exe']}


def _start(exe, args=()):
    flags = 0x00000008 if sys.platform == 'win32' else 0   # DETACHED_PROCESS: keeps running after the editor stops
    subprocess.Popen([exe, *args], cwd=os.path.dirname(exe), creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_rpfm(pack):
    exe = rpfm_exe()
    if not exe:
        raise ToolError(f'RPFM not found in {settings()["rpfm_dir"]}. Put its folder in out/tools.json as "rpfm_dir".')
    if not os.path.isfile(pack):
        raise ToolError('Build the pack first.')
    _start(exe, [pack])
    return {'note': 'RPFM is opening the pack. Look, but close it before you build again: the game and the editor need the file.'}


def _pipe_send(msg, timeout=2.0):
    if sys.platform != 'win32':
        return None
    deadline = time.time() + timeout
    while True:
        try:
            with open(PIPE, 'r+b', buffering=0) as f:
                f.write((json.dumps(msg) + '\n').encode('utf-8'))
                line = b''
                while not line.endswith(b'\n'):
                    ch = f.read(1)
                    if not ch:
                        break
                    line += ch
            return json.loads(line.decode('utf-8') or '{}')
        except FileNotFoundError:
            return None
        except OSError:
            if time.time() > deadline:
                return None
            time.sleep(0.2)


def open_assetedit(pack, inner):
    exe = assetedit_exe()
    if not os.path.isfile(pack):
        raise ToolError('Build the pack first.')
    if not inner:
        raise ToolError('Pick a model or clip to open.')
    reply = _pipe_send({'action': 'open', 'path': inner, 'packPathOnDisk': pack, 'bringToFront': True})
    if reply is not None:
        if reply.get('ok'):
            return {'note': f'Opened in AssetEditor: {inner.split("/")[-1]}.'}
        raise ToolError(f'AssetEditor: {reply.get("error") or "could not open it"}')
    if not exe:
        raise ToolError(f'AssetEditor not found at {settings()["assetedit_exe"]}. Put its path in out/tools.json as "assetedit_exe".')
    _start(exe)
    return {'note': 'AssetEditor is starting. When its window is up, press Open again.', 'starting': True}
