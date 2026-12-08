"""Read Total War: Pharaoh Dynasties Assembly Kit database files.

Two sources, both read from the user's own install / public schema, never shipped:
  * raw_data/db/<table>.xml       CA's table data (one element per row)
  * raw_data/db/TWaD_<table>.xml  CA's table definition (fields, keys, required, foreign keys)
  * RPFM schema (schema_ph_dyn.ron) as a fallback definition for tables whose TWaD we didn't load.
"""
import os, pickle, xml.etree.ElementTree as ET
from dataclasses import dataclass, field


@dataclass
class Field:
    name: str
    is_key: bool = False
    required: bool = False
    ref: tuple | None = None          # (table, column) this field points to
    is_filename: bool = False
    filename_paths: str = ""          # e.g. "ui/units/icons/%.png"
    localised: bool = False
    source: str = ""                  # 'twad' or 'rpfm'


@dataclass
class TableDef:
    name: str
    fields: dict = field(default_factory=dict)

    @property
    def keys(self):
        return [f.name for f in self.fields.values() if f.is_key]


def load_twad(path):
    root = ET.parse(path).getroot()
    name = os.path.basename(path)[5:-4]
    t = TableDef(name)
    for fe in root.findall('field'):
        g = lambda k: (fe.findtext(k) or '').strip()
        f = Field(g('name'), is_key=g('primary_key') == '1', required=g('required') == '1',
                  is_filename=g('is_filename') == '1', filename_paths=g('filename_relative_path'),
                  source='twad')
        if g('column_source_table'):
            f.ref = (g('column_source_table'), g('column_source_column'))
        t.fields[f.name] = f
    return t


def load_rpfm_defs(schema_pickle):
    sch = pickle.load(open(schema_pickle, 'rb'))['definitions']
    out = {}
    for tname, versions in sch.items():
        d = max(versions, key=lambda v: v['version'])
        t = TableDef(tname[:-len('_tables')])
        for f in d['fields']:
            t.fields[f['name']] = Field(f['name'], is_key=f['is_key'],
                                        ref=tuple(f['is_reference']) if f['is_reference'] else None,
                                        is_filename=f['is_filename'],
                                        filename_paths=f['filename_relative_path'] or '', source='rpfm')
        for f in d['localised_fields']:
            t.fields[f['name']] = Field(f['name'], localised=True, source='rpfm')
        out[t.name] = t
    return out


def load_rows(path):
    """Rows of one AK table xml as list of dicts. Localised text keeps its value."""
    table = os.path.basename(path)[:-4]
    rows = []
    for _, el in ET.iterparse(path, events=('end',)):
        if el.tag == table:
            rows.append({c.tag: (c.text or '') for c in el})
            el.clear()
    return rows


class AKDB:
    def __init__(self, db_dir, rpfm_schema_pickle, cache=None):
        self.dir = db_dir
        self.defs = load_rpfm_defs(rpfm_schema_pickle)
        self.twad_tables = set()
        for fn in os.listdir(db_dir):
            if fn.startswith('TWaD_') and fn.endswith('.xml'):
                t = load_twad(os.path.join(db_dir, fn))
                rp = self.defs.get(t.name)
                if rp:  # keep RPFM's localised-field knowledge, prefer CA for the rest
                    for f in rp.fields.values():
                        if f.localised:
                            if f.name in t.fields:
                                t.fields[f.name].localised = True
                            else:
                                t.fields[f.name] = f
                self.defs[t.name] = t
                self.twad_tables.add(t.name)
        self._rows = {}
        self.cache = cache

    def has_data(self, table):
        return os.path.exists(os.path.join(self.dir, table + '.xml'))

    def rows(self, table):
        if table not in self._rows:
            p = os.path.join(self.dir, table + '.xml')
            self._rows[table] = load_rows(p) if os.path.exists(p) else None
        return self._rows[table]

    def incoming(self, target):
        """(table, field, is_key) for every field that references `target`."""
        out = []
        for t in self.defs.values():
            for f in t.fields.values():
                if f.ref and f.ref[0] == target:
                    out.append((t.name, f.name, f.is_key))
        return sorted(out)
