"""Get the Assembly Kit ready for BOB to build a campaign start with new regions, then build the test pack.

  py map_test.py prepare   add the new regions to the Assembly Kit tables (originals backed up) and put the
                           edited map files where the game reads them while BOB builds the start
  py map_test.py collect   pack map files, database rows and BOB's startpos into data/<pack>.pack, then restore
  py map_test.py restore   put the Assembly Kit back as it was

Settings come from map_edits/map_test.json.
"""
import json, os, random, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import campaign_creator as cc

GAME = os.path.dirname(HERE)
AK = os.path.join(GAME, 'assembly_kit')
DB = os.path.join(AK, 'raw_data', 'db')
OUT = os.path.join(HERE, 'out')
BACKUP = os.path.join(OUT, 'ak_backup')
STATE = os.path.join(OUT, 'map_test_state.json')
CAMPAIGN = 'phar_combi'
TABLES = ('regions', 'campaign_map_regions', 'region_to_province_junctions', 'campaign_map_settlements',
          'start_pos_regions', 'start_pos_settlements', 'start_pos_region_slot_templates', 'start_pos_region_religions')
MAP_FILES = ('map_data.esf', 'pathfinding.ppd', 'phar_comb_lookup.tga', 'phar_comb_lookup.dds',
             'phar_comb_lookup_minimap.tga')
WD_MAP = os.path.join(AK, 'working_data', 'campaign_maps', CAMPAIGN)
STARTPOS = os.path.join(AK, 'working_data', 'campaigns', CAMPAIGN, 'startpos.esf')


def cfg():
    return json.load(open(os.path.join(HERE, 'map_edits', 'map_test.json')))


def map_file(name):
    """The edited map files: CAIME's output (fixed), and our lookup images."""
    for folder in (os.path.join(OUT, 'region_test', 'campaign_maps', CAMPAIGN),
                   os.path.join(OUT, 'caime', 'campaign_maps', CAMPAIGN)):
        p = os.path.join(folder, name)
        if os.path.exists(p):
            return p
    raise SystemExit(f'Missing map file {name}')


def state():
    try:
        return json.load(open(STATE))
    except (OSError, ValueError):
        return {}


def fresh_id(used):
    while True:
        i = random.randint(1_000_000_000, 2_100_000_000)
        if str(i) not in used:
            used.add(str(i)); return str(i)


def prepare():
    c = cfg()
    if state().get('prepared'):
        print('Undoing the previous preparation first.')
        restore()
    cs = os.path.join(OUT, 'campaign_state.json')
    if os.path.exists(cs) and json.load(open(cs)).get('pending'):
        raise SystemExit('The campaign start editor has a BOB run pending; finish or cancel it first.')
    os.makedirs(BACKUP, exist_ok=True)
    for t in TABLES:
        ak, b = os.path.join(DB, t + '.xml'), os.path.join(BACKUP, t + '.xml')
        if not os.path.exists(b):
            shutil.copy2(ak, b)
        elif open(ak, 'rb').read() != open(b, 'rb').read():
            raise SystemExit(f'{t}.xml in the Assembly Kit differs from the backup in {BACKUP}. Restore it first.')
    tab = {t: cc.XmlTable(os.path.join(DB, t + '.xml')) for t in TABLES}
    for r in c['regions']:
        key, tpl, name, rgb = r['key'], r['template'], r['name'], r['colour']
        if tab['regions'].find(key=key):
            raise SystemExit(f'{key} is already in the Assembly Kit')
        t = tab['regions'].find(key=tpl)[0]
        tab['regions'].add_copy(t, key, key=key, onscreen=name, battle_name=name, r=rgb[0], g=rgb[1], b=rgb[2])
        t = tab['campaign_map_regions'].find(campaign_map=CAMPAIGN, region=tpl)[0]
        tab['campaign_map_regions'].add_copy(t, CAMPAIGN + key, region=key, index=r['index'])
        t = tab['region_to_province_junctions'].find(region=tpl)[0]
        prov = r.get('province') or t['fields']['province']
        tab['region_to_province_junctions'].add_copy(t, key + prov, region=key, province=prov, is_capital=0)
        t = tab['campaign_map_settlements'].find(settlement_id='settlement:' + tpl)[0]
        tab['campaign_map_settlements'].add_copy(t, 'settlement:' + key, settlement_id='settlement:' + key)
        used = {x['id'] for x in tab['start_pos_regions'].rows()} | {x['id'] for x in tab['start_pos_settlements'].rows()}
        t = tab['start_pos_regions'].find(region=tpl, campaign=CAMPAIGN)[0]
        rid = fresh_id(used)
        tab['start_pos_regions'].add_copy(t, key + CAMPAIGN, id=rid, region=key)
        trid = t['fields']['id']
        for st in tab['start_pos_region_slot_templates'].find(campaign=CAMPAIGN, region=tpl):
            f = st['fields']; sid = fresh_id(used)
            tab['start_pos_region_slot_templates'].add_copy(
                st, sid + CAMPAIGN + key + f['slot_type'] + f['slot_template'], id=sid, region=key)
        for rr in tab['start_pos_region_religions'].find(region=trid):
            tab['start_pos_region_religions'].add_copy(rr, rid + rr['fields']['religion'], region=rid)
        t = tab['start_pos_settlements'].find(settlement_id='settlement:' + tpl, region=trid)[0]
        tab['start_pos_settlements'].add_copy(t, 'settlement:' + key + rid, settlement_id='settlement:' + key,
                                              region=rid, id=fresh_id(used),
                                              onscreen_name='{{tr:regions_onscreen_%s}}' % key)
        print(f'{key}: added to the Assembly Kit tables (start region id {rid})')
    for t, x in tab.items():
        open(os.path.join(DB, t + '.xml'), 'wb').write(x.render())
    made_dir = not os.path.isdir(WD_MAP)
    os.makedirs(WD_MAP, exist_ok=True)
    placed = []
    for f in MAP_FILES:
        shutil.copy2(map_file(f), os.path.join(WD_MAP, f)); placed.append(f)
    json.dump({'prepared': True, 'at': time.time(), 'made_dir': made_dir, 'placed': placed,
               'startpos_mtime': os.path.getmtime(STARTPOS) if os.path.exists(STARTPOS) else 0},
              open(STATE, 'w'), indent=1)
    print('Map files placed in', WD_MAP)
    print('Now run BOB: campaigns > phar_combi > "Campaign / Process start pos (phar_combi)". Then run collect.')


def restore():
    s = state()
    for t in TABLES:
        b = os.path.join(BACKUP, t + '.xml')
        if os.path.exists(b):
            shutil.copy2(b, os.path.join(DB, t + '.xml'))
    for f in s.get('placed', []):
        p = os.path.join(WD_MAP, f)
        if os.path.exists(p):
            os.remove(p)
    if s.get('made_dir') and os.path.isdir(WD_MAP) and not os.listdir(WD_MAP):
        os.rmdir(WD_MAP)
        parent = os.path.dirname(WD_MAP)
        if not os.listdir(parent):
            os.rmdir(parent)
    if os.path.exists(STATE):
        os.remove(STATE)
    print('Assembly Kit restored.')


def collect():
    c, s = cfg(), state()
    if not s.get('prepared'):
        raise SystemExit('Nothing prepared.')
    if not os.path.exists(STARTPOS) or os.path.getmtime(STARTPOS) <= s['startpos_mtime']:
        raise SystemExit('BOB has not written a new startpos.esf yet. Run BOB first (or "restore" to give up).')
    pack = c['pack']
    folder = os.path.join(OUT, 'pack_' + pack)
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    shutil.copytree(os.path.join(OUT, 'region_test'), folder)
    mf = os.path.join(folder, 'campaign_maps', CAMPAIGN)
    for f in ('map_data.esf', 'pathfinding.ppd'):
        shutil.copy2(map_file(f), os.path.join(mf, f))
    os.makedirs(os.path.join(folder, 'campaigns', CAMPAIGN), exist_ok=True)
    shutil.copy2(STARTPOS, os.path.join(folder, 'campaigns', CAMPAIGN, 'startpos.esf'))
    import pack_folder
    pack_folder.main(folder, pack)
    restore()


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    {'prepare': prepare, 'collect': collect, 'restore': restore}.get(cmd, lambda: print(__doc__))()
