"""Plain-language problems for the unit editor (roadmap A5 "Safer building").

Written 8 Dec 2026 by a separate AI (Claude, builder "ux"). explain(text) turns the generic problems the editor and
Python produce (a file in use, a missing file or folder, a crash) into what happened and what to do, in plain words.
The original text stays at the end in brackets for experts. Problems the creators already word for a layperson pass
through unchanged. Nothing here changes what is checked; only the words.
"""
import os
import re

SCHEMA_URL = 'https://github.com/Frodo45127/rpfm-schemas'


def _name(path):
    return os.path.basename(path.replace('\\', '/').rstrip('/')) or path


def _keep(original):
    return f' (Details: {original})'


def explain(text):
    """The plain version of a problem message (a str), or the message itself when it is already plain."""
    t = str(text or '').strip()
    if not t or t.startswith('The game is running'):
        return t
    head = ''
    m = re.match(r'^(Pack not written|custom art|animations|unit card): ', t)
    if m:
        head, rest = m.group(1), t[m.end():]
    else:
        rest = t
    out = _explain(head, rest)
    if out is None:
        return t
    return out + _keep(t)


def _explain(head, rest):
    # a file Windows won't let us replace: the game, its launcher, RPFM or AssetEditor has it open
    m = re.search(r"\[(?:Errno 13|WinError 32|WinError 5)\][^']*'([^']+)'", rest) or \
        re.search(r'(?:Permission denied|being used by another process)[^\'"]*[\'"]([^\'"]+)[\'"]', rest)
    if m or 'PermissionError' in rest or 'being used by another process' in rest:
        f = _name(m.group(1)) if m else 'a file'
        pack = f.lower().endswith('.pack')
        what = 'The pack was not written' if head == 'Pack not written' or pack else 'The editor could not write a file'
        return (f"{what}: Windows says {f} is in use. Usually the game has it open (it keeps enabled mod packs open "
                "while it runs), or the game's launcher, RPFM or AssetEditor does. Close them, then try again. If "
                f"{f} is set to read-only, untick that in its Properties.")
    if re.search(r'\[Errno 28\]|No space left|WinError 112', rest):
        return 'The disk is full, so nothing was written. Free some space on the drive, then try again.'
    m = re.search(r"\[Errno 2\][^']*'([^']+)'", rest)
    if m:
        f = m.group(1)
        if f.lower().endswith('schema_ph_dyn.ron'):
            return schema_missing(os.path.dirname(f))
        return (f"The editor looked for {_name(f)} and it isn't there ({f}). If you moved or renamed it, put it back "
                "or pick it again; if it is one of the game's files, check the game's files in Steam.")
    # animations: the clips folder
    m = re.match(r'no clips\.json in (.*?); write the clips', rest)
    if head == 'animations' and m:
        folder = m.group(1)
        if folder in ('', '(no folder)'):
            return ('Your clips: no folder is picked. Choose a clip set from the library list in section 10, or type '
                    'the folder the Blender add-on wrote your clips to.')
        if not os.path.isdir(folder):
            return (f"Your clips: there is no folder {folder}. Choose a clip set from the library list in section 10, "
                    "or check the path (it may have been moved or renamed).")
        return (f"Your clips: {folder} has no clips.json, so it isn't a set of clips the Blender add-on wrote. Choose "
                "a clip set from the library list in section 10, or in Blender use Export Pharaoh Animation or Batch "
                "Retarget (with Write Pharaoh .anim Files ticked): they write the clips and clips.json.")
    if head == 'custom art':
        m = re.match(r'no folder at (.*)$', rest)
        if m:
            return (f"Own model (section 7): there is no folder {m.group(1)}. Choose your unit from the library list "
                    "in section 7, or check the path (it may have been moved or renamed).")
        if rest.startswith('give the folder that holds'):
            return ('Own model (section 7): no folder is picked. Choose your unit from the library list in section 7, '
                    'or type the folder Blender\'s Export Pharaoh Unit wrote to.')
    if head == 'unit card' and 'Blender' in rest and 'not found' in rest:
        return ('Unit card: Blender was not found. Run Setup.bat in phar_scan once (it finds Blender and remembers '
                'it), or install Blender 4.2 or later.')
    # Python's own messages that reached the page: a crash inside the editor
    m = re.match(r'^(KeyError|TypeError|ValueError|AttributeError|IndexError|ZeroDivisionError|UnicodeDecodeError|'
                 r'struct\.error|error|RuntimeError|AssertionError): ', rest)
    if m:
        return ('Something went wrong inside the editor, so this step did not finish. Nothing of the game\'s was '
                'changed. The editor\'s black window shows the details: copy them into a bug report. Saving your mod '
                '(Save) and restarting the editor often helps.')
    return None


def schema_missing(folder):
    return (f"The editor needs the community schema file schema_ph_dyn.ron in {folder}. Download it from {SCHEMA_URL} "
            "(the file schema_ph_dyn.ron; on its page use the download button), put it in that folder, then start "
            "the editor again.")


def startup_problem(exc, here, game):
    """A plain message for an error while the editor starts (reading the schema, the Assembly Kit, the packs), or
    None for one we don't know."""
    t = f'{type(exc).__name__}: {exc}'
    if isinstance(exc, FileNotFoundError):
        f = getattr(exc, 'filename', '') or ''
        if str(f).lower().endswith('schema_ph_dyn.ron'):
            return schema_missing(here)
        if 'assembly_kit' in str(f).replace('\\', '/').lower():
            return ("The editor builds its rules from the game's Assembly Kit the first time it starts, and the Assembly "
                    f"Kit is not installed ({f} is missing). Install the game's Assembly Kit (in Steam it is listed "
                    "under Library, Tools), then start the editor again." + _keep(t))
    if not os.path.isdir(os.path.join(game, 'data')):
        return (f"The editor expects to sit inside the game folder, next to its data folder, and {game} has no data "
                "folder. Move the phar_scan folder into the game folder (Steam: right-click the game, Manage, Browse "
                "local files) and start it from there." + _keep(t))
    if isinstance(exc, PermissionError):
        return explain(t)
    return None


def startup_checks(here, game, schema, ak_db, profile):
    """What is missing before the editor can start, as plain messages (empty when nothing is)."""
    out = []
    if not os.path.isdir(os.path.join(game, 'data')):
        out.append(f"The editor expects to sit inside the game folder, next to its data folder, and {game} has no data "
                   "folder. Move the phar_scan folder into the game folder (Steam: right-click the game, Manage, Browse "
                   "local files) and start it from there.")
    if not os.path.isfile(schema):
        out.append(schema_missing(here))
    if not os.path.isfile(profile) and not os.path.isdir(ak_db):
        out.append("The editor builds its rules from the game's Assembly Kit the first time it starts, and the Assembly "
                   f"Kit is not installed (there is no {ak_db}). Install the game's Assembly Kit (in Steam it is listed "
                   "under Library, Tools), then start the editor again.")
    return out
