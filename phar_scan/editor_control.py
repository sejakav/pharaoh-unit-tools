"""Restarting the unit editor on the port an open page uses (roadmap A5 "Safer building").

Written 8 Dec 2026 by a separate AI (Claude, builder "ux"). The editor remembers its port in out/editor_port.txt and,
on each start, writes a random token to out/editor_token.txt. "Restart editor for an open page.bat" runs
`editor.py --restart`: if an editor still answers on the remembered port, it is asked to stop (POST /api/shutdown with
the token; a web page can't read the file, so it can't stop the editor), then the new one starts on that port.
"""
import json
import os
import secrets
import socket
import time
import urllib.error
import urllib.request

PORT_FILE = 'editor_port.txt'
TOKEN_FILE = 'editor_token.txt'
WHO = 'phar_scan unit editor'


def remembered_port(out_dir):
    try:
        p = int(open(os.path.join(out_dir, PORT_FILE)).read().strip())
        return p if 0 < p < 65536 else None
    except (OSError, ValueError):
        return None


def new_token(out_dir):
    tok = secrets.token_hex(16)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, TOKEN_FILE), 'w') as fh:
        fh.write(tok)
    return tok


def read_token(out_dir):
    try:
        return open(os.path.join(out_dir, TOKEN_FILE)).read().strip()
    except OSError:
        return ''


def port_free(port, host='127.0.0.1'):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name != 'nt':   # closed connections waiting out TIME_WAIT don't count (the editor's server binds the same way)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def ping(port, timeout=2.0):
    """'editor' when the unit editor answers on the port, 'old' for an editor from before /api/ping (its 404 answer),
    '' when something else or nothing does."""
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/ping', timeout=timeout) as r:
            return 'editor' if json.loads(r.read() or b'{}').get('editor') == WHO else ''
    except urllib.error.HTTPError as e:
        try:
            return 'old' if e.code == 404 and json.loads(e.read() or b'{}') == {'error': 'not found'} else ''
        except ValueError:
            return ''
    except (OSError, ValueError, urllib.error.URLError):
        return ''


def stop(port, token, timeout=60.0):
    """Ask the editor on the port to stop and wait until the port is free. Returns (ok, message)."""
    if port_free(port):
        return True, f'no editor was running on port {port}'
    who = ping(port)
    if who == 'old':
        return False, (f'an older unit editor is running on port {port} and can\'t be asked to stop. Close its black '
                       'window, then run this again.')
    if who != 'editor':
        return False, (f'port {port} is used by another program, not the unit editor. Close the old editor window '
                       'if one is open, or start Unit Editor.bat and reopen the page at its new address.')
    req = urllib.request.Request(f'http://127.0.0.1:{port}/api/shutdown', method='POST',
                                 data=json.dumps({'token': token}).encode(), headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return False, (f'the editor running on port {port} did not accept the request to stop (it was started from '
                           'another phar_scan folder, or is an older version). Close its black window, then run this again.')
        return False, f'the editor on port {port} did not stop ({e})'
    except (OSError, urllib.error.URLError):
        pass   # it may close the connection as it stops
    end = time.time() + timeout
    while time.time() < end:
        if port_free(port):
            return True, f'stopped the editor that was running on port {port}'
        time.sleep(0.2)
    return False, f'the editor on port {port} did not stop in {int(timeout)} seconds; close its black window'
