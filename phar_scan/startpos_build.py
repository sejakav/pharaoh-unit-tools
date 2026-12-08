"""Build a campaign start (startpos.esf) plus the AI map data (hlp_data.esf, spd_data.esf) for an edited map,
by running the game the way RPFM's "Build Startpos" does. BOB alone can't: the game it starts sees only the
start tables, not new regions' database rows or the edited map files.

  py startpos_build.py run       build the work pack, run the game (it quits by itself), then collect
  py startpos_build.py collect   collect after a run that was interrupted
  py startpos_build.py cleanup   put the game folder back without collecting
  py startpos_build.py pack      build the test pack from the last result, with whatever AI map data it has

Needs: map_test.py prepare done, and BOB's pack of start tables from a "Process start pos" run after that
(assembly_kit/raw_data/EmpireDesignData/campaigns/phar_combi.pack; the run itself may crash, that's fine).
"""
import json, os, random, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import packindex as pi, dbcodec, pickle
import unit_creator as uc
import map_test as mt

GAME = mt.GAME
DATA = os.path.join(GAME, 'data')
CAMPAIGN = mt.CAMPAIGN
BOB_PACK = os.path.join(mt.AK, 'raw_data', 'EmpireDesignData', 'campaigns', CAMPAIGN + '.pack')
WORK_PACK = 'zz_map_build'
SCRIPT = 'map_build_script.txt'
LOOSE_START = os.path.join(DATA, 'campaigns', CAMPAIGN, 'startpos.esf')
LOOSE_MAP = os.path.join(DATA, 'campaign_maps', CAMPAIGN)
AI_FILES = ('hlp_data.esf', 'spd_data.esf')
STATE = os.path.join(mt.OUT, 'startpos_build_state.json')
RESULT = os.path.join(mt.OUT, 'startpos_build_result')


def defs():
    p = os.path.join(mt.OUT, 'schema_ph_dyn.ron.raw.pkl')
    if not os.path.exists(p):
        p = os.path.join(HERE, 'schema_ph_dyn.pkl')
    return pickle.load(open(p, 'rb'))['definitions']


def start_tables(cfg, D):
    """BOB's binary start tables, with the template region's slot templates and religions copied to new regions."""
    files, dec = {}, {}
    for e in pi.read_index(BOB_PACK)['files']:
        n = e[0].replace('\\', '/')
        if '_tables/' in n:
            files[n] = pi.read_file(BOB_PACK, e)
            try:
                dec[n.split('/')[1][:-7]] = (n, dbcodec.decode(files[n], D, n.split('/')[1][:-7]))
            except Exception:
                pass                                   # empty tables without a schema: copied as they are
    regs = dec['start_pos_regions'][1]['rows']
    rid = {r['region']: r['id'] for r in regs if r['campaign'] == CAMPAIGN}
    st_name, st = dec['start_pos_region_slot_templates']
    rl_name, rl = dec['start_pos_region_religions']
    used = {str(r['id']) for r in st['rows']}
    for r in cfg['regions']:
        key, tpl = r['key'], r['template']
        if key not in rid:
            raise SystemExit(f'{key} is not in BOB\'s start tables. Run BOB "Process start pos" once after '
                             f'"Map test 1 - prepare BOB.bat" (the game may crash; the tables are written first).')
        if not any(x['region'] == key for x in st['rows']):
            for x in [x for x in st['rows'] if x['region'] == tpl and x['campaign'] == CAMPAIGN]:
                while True:
                    nid = str(random.randint(1_000_000_000, 2_100_000_000))
                    if nid not in used:
                        used.add(nid); break
                st['rows'].append(dict(x, id=nid, region=key))
        if not any(x['region'] == rid[key] for x in rl['rows']):
            for x in [x for x in rl['rows'] if x['region'] == rid[tpl]]:
                rl['rows'].append(dict(x, region=rid[key]))
    files[st_name] = dbcodec.encode(st, guid=st.get('guid'))
    files[rl_name] = dbcodec.encode(rl, guid=rl.get('guid'))
    return files


def state():
    try:
        return json.load(open(STATE))
    except (OSError, ValueError):
        return {}


def run():
    cfg = mt.cfg()
    if state().get('running'):
        print('A previous build was not finished; cleaning up first.'); cleanup()
    if not os.path.exists(BOB_PACK):
        raise SystemExit(f'Missing {BOB_PACK}. Run BOB "Process start pos" once first.')
    D = defs()
    files = start_tables(cfg, D)
    rt = os.path.join(mt.OUT, 'region_test')
    for root, _, names in os.walk(rt):
        for n in names:
            p = os.path.join(root, n)
            files[os.path.relpath(p, rt).replace(os.sep, '/')] = open(p, 'rb').read()
    for f in mt.MAP_FILES:
        files[f'campaign_maps/{CAMPAIGN}/{f}'] = open(mt.map_file(f), 'rb').read()
    pack = os.path.join(DATA, WORK_PACK + '.pack')
    uc.write_pack(pack, WORK_PACK, {}, [], D, None, files)
    print(f'Work pack: {pack} ({len(files)} files)')
    # the game writes its results loose into data/; keep what is there now
    st = {'running': True, 'at': time.time(), 'moved': []}
    for p in [LOOSE_START] + [os.path.join(LOOSE_MAP, f) for f in AI_FILES]:
        if os.path.exists(p):
            shutil.move(p, p + '.map_build_bak'); st['moved'].append(p)
    st['made_map_dir'] = not os.path.isdir(LOOSE_MAP)
    json.dump(st, open(STATE, 'w'), indent=1)
    open(os.path.join(GAME, SCRIPT), 'w').write(
        f'mod {WORK_PACK}.pack;\nprocess_campaign_startpos {CAMPAIGN} ;\nprocess_campaign_ai_map_data;\n'
        'quit_after_campaign_processing;\n')
    print('Starting the game. It builds the campaign start and the AI map data, then quits by itself.')
    print('This can take 10 to 30 minutes. Do not close it.')
    t0 = time.time()
    subprocess.call([os.path.join(GAME, 'Pharaoh.exe'), SCRIPT + ';'], cwd=GAME)
    print(f'The game closed after {int(time.time() - t0)} s.')
    collect()


def collect():
    s = state()
    if not s.get('running'):
        raise SystemExit('No build to collect.')
    got = {'startpos.esf': LOOSE_START, **{f: os.path.join(LOOSE_MAP, f) for f in AI_FILES}}
    missing = [n for n, p in got.items() if not os.path.exists(p) or os.path.getmtime(p) < s['at']]
    if os.path.isdir(RESULT):
        shutil.rmtree(RESULT)
    os.makedirs(RESULT)
    for n, p in got.items():
        if n not in missing:
            shutil.move(p, os.path.join(RESULT, n))
    cleanup()
    if missing:
        print('The game did not write:', ', '.join(missing))
        raise SystemExit('Build incomplete. Send Claude a screenshot; the crash report is in your AppData folder.')
    pack()
    mt.restore()


def pack():
    """The test pack from the last result: map files, database rows, the new start and any new AI map data."""
    if not os.path.exists(os.path.join(RESULT, 'startpos.esf')):
        raise SystemExit('No built startpos.esf yet.')
    cfg = mt.cfg(); name = cfg['pack']
    folder = os.path.join(mt.OUT, 'pack_' + name)
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    shutil.copytree(os.path.join(mt.OUT, 'region_test'), folder)
    mf = os.path.join(folder, 'campaign_maps', CAMPAIGN)
    for f in ('map_data.esf', 'pathfinding.ppd'):
        shutil.copy2(mt.map_file(f), os.path.join(mf, f))
    for f in AI_FILES:
        if os.path.exists(os.path.join(RESULT, f)):
            shutil.copy2(os.path.join(RESULT, f), os.path.join(mf, f))
        else:
            print(f'No new {f}: the game will use its own (made for the unedited map).')
    os.makedirs(os.path.join(folder, 'campaigns', CAMPAIGN), exist_ok=True)
    shutil.copy2(os.path.join(RESULT, 'startpos.esf'), os.path.join(folder, 'campaigns', CAMPAIGN, 'startpos.esf'))
    import pack_folder
    pack_folder.main(folder, name)
    print(f'Done: data\\{name}.pack. Enable only it in the launcher and start a new phar_combi campaign.')


def cleanup():
    s = state()
    for p in s.get('moved', []):
        if os.path.exists(p + '.map_build_bak'):
            if os.path.exists(p):
                os.remove(p)
            shutil.move(p + '.map_build_bak', p)
    if s.get('made_map_dir') and os.path.isdir(LOOSE_MAP) and not os.listdir(LOOSE_MAP):
        os.rmdir(LOOSE_MAP)
        parent = os.path.dirname(LOOSE_MAP)
        if os.path.isdir(parent) and not os.listdir(parent):
            os.rmdir(parent)
    for p in (os.path.join(DATA, WORK_PACK + '.pack'), os.path.join(GAME, SCRIPT)):
        if os.path.exists(p):
            os.remove(p)
    if os.path.exists(STATE):
        os.remove(STATE)
    print('Game folder put back.')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    {'run': run, 'collect': collect, 'cleanup': cleanup, 'pack': pack}.get(cmd, lambda: print(__doc__))()
