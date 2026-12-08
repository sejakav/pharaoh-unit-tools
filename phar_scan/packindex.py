"""Read the file list of Total War .pack files without loading their contents.

Follows RPFM's reader (rpfm_lib/src/files/pack/pack_versions/pfh5.rs, pfh6.rs):
  magic 'PFH5'/'PFH6', u32 type|flags, u32 dependency count, u32 dependency index size,
  u32 file count, u32 file index size, u32 timestamp, [PFH6: 280-byte subheader],
  dependency names (0-terminated), then per file: u32 size, [u32 timestamp], u8 compressed, path (0-terminated).
File data follows the index in the same order.
"""
import os, struct, glob, json, gzip

HAS_EXTENDED_HEADER = 0x100
HAS_ENCRYPTED_INDEX = 0x80
HAS_INDEX_WITH_TIMESTAMPS = 0x40
HAS_ENCRYPTED_DATA = 0x10
CACHE_VERSION = 2
PACK_TYPES = {0: 'boot', 1: 'release', 2: 'patch', 3: 'mod', 4: 'movie'}


def _unreadable(msg):
    """A PackError that the unit editor also reports as a plain problem (unit_creator.Problem), not a crash."""
    try:
        import unit_creator
        return type('UnreadableFile', (unit_creator.Problem, PackError), {})(msg)
    except Exception:
        return PackError(msg)


class PackError(Exception):
    pass


def read_index(path):
    """Return {'path','version','type','flags','dependencies','files':[(name, size, compressed, offset)]}."""
    with open(path, 'rb') as f:
        head = f.read(28)
        if len(head) < 28:
            raise PackError(f'{path}: too short to be a pack')
        magic = head[:4].decode('ascii', 'replace')
        if magic not in ('PFH5', 'PFH6'):
            raise PackError(f'{path}: unsupported pack version {magic!r}')
        tf, n_deps, deps_size, n_files, idx_size, _ts = struct.unpack('<6I', head[4:28])
        flags, ptype = tf & ~0xF, tf & 0xF
        if flags & HAS_ENCRYPTED_INDEX:
            raise PackError(f'{path}: encrypted index not supported')
        # PFH6 has a 280-byte subheader. RPFM does not skip PFH5's 'extended header' bytes either.
        extra = 280 if magic == 'PFH6' else 0
        f.seek(28 + extra)
        buf = f.read(deps_size + idx_size)
        if len(buf) < deps_size + idx_size:
            raise PackError(f'{path}: index truncated')
    deps, pos = [], 0
    for _ in range(n_deps):
        e = buf.index(b'\0', pos); deps.append(buf[pos:e].decode('utf-8', 'replace')); pos = e + 1
    stamp = 4 if flags & HAS_INDEX_WITH_TIMESTAMPS else 0
    data_pos = 28 + extra + deps_size + idx_size
    files = []
    for _ in range(n_files):
        size = struct.unpack_from('<I', buf, pos)[0]; pos += 4 + stamp
        comp = buf[pos]; pos += 1
        e = buf.index(b'\0', pos)
        name = buf[pos:e].decode('utf-8', 'replace').replace('\\', '/').lower(); pos = e + 1
        files.append((name, size, bool(comp), data_pos))
        data_pos += size
    if pos != len(buf):
        raise PackError(f'{path}: index length mismatch ({pos} != {len(buf)})')
    return {'path': path, 'version': magic, 'type': PACK_TYPES.get(ptype, ptype), 'flags': flags,
            'encrypted_data': bool(flags & HAS_ENCRYPTED_DATA), 'dependencies': deps, 'files': files}


def read_file(pack_path, entry):
    """Bytes of one uncompressed, unencrypted file from a pack (entry = item of read_index()['files'])."""
    name, size, comp, off = entry
    if comp:
        raise PackError(f'{name}: compressed in {pack_path}, not supported yet')
    with open(pack_path, 'rb') as f:
        f.seek(off)
        return f.read(size)


class GameFiles:
    """Every file path across the game's packs (+ any loose files), with the pack that holds it."""

    def __init__(self, data_dir, include_mods=False, cache=None):
        self.data_dir = data_dir
        self.where = {}      # path -> (pack path, entry)
        self.encrypted_packs = set()
        self.packs = []
        self.errors = []
        if cache and os.path.exists(cache) and self._load_cache(cache):
            return
        for p in sorted(glob.glob(os.path.join(data_dir, '*.pack'))):
            try:
                idx = read_index(p)
            except (PackError, OSError, ValueError) as e:
                self.errors.append(str(e)); continue
            if idx['type'] == 'mod' and not include_mods:
                continue
            if idx['encrypted_data']:
                self.encrypted_packs.add(p)
                self.errors.append(f'{p}: data encrypted, files listed but not readable')
            self.packs.append({'pack': os.path.basename(p), 'type': idx['type'], 'files': len(idx['files'])})
            for e in idx['files']:
                self.where[e[0]] = (p, e)
        for root, _dirs, names in os.walk(data_dir):   # loose files count as present
            for n in names:
                if n.lower().endswith('.pack'):
                    continue
                full = os.path.join(root, n)
                rel = os.path.relpath(full, data_dir).replace('\\', '/').lower()
                self.where.setdefault(rel, (None, (rel, os.path.getsize(full), False, 0)))
        if cache:
            self._save_cache(cache)

    def _signature(self):
        return [(os.path.basename(p), os.path.getsize(p), int(os.path.getmtime(p)))
                for p in sorted(glob.glob(os.path.join(self.data_dir, '*.pack')))]

    def _save_cache(self, cache):
        with gzip.open(cache, 'wt', encoding='utf-8') as f:
            json.dump({'version': CACHE_VERSION, 'sig': self._signature(), 'packs': self.packs, 'errors': self.errors,
                       'encrypted': sorted(self.encrypted_packs),
                       'where': {k: [v[0], list(v[1])] for k, v in self.where.items()}}, f)

    def _load_cache(self, cache):
        try:
            with gzip.open(cache, 'rt', encoding='utf-8') as f:
                d = json.load(f)
        except (OSError, ValueError):
            return False
        if d.get('version') != CACHE_VERSION or [list(x) for x in self._signature()] != d['sig']:
            return False
        self.packs, self.errors = d['packs'], d['errors']
        self.encrypted_packs = set(d.get('encrypted') or
                                   [e.split(': data encrypted')[0] for e in self.errors if ': data encrypted' in e])
        self.where = {k: (v[0], tuple(v[1])) for k, v in d['where'].items()}
        return True

    def is_encrypted(self, path):
        v = self.where.get(path.replace('\\', '/').lower())
        return bool(v and v[0] in self.encrypted_packs)

    def by_stem(self):
        """file name without extension -> list of full paths (built once)."""
        if not hasattr(self, '_stems'):
            self._stems = {}
            for k in self.where:
                name = k.rsplit('/', 1)[-1]
                self._stems.setdefault(name.split('.', 1)[0], []).append(k)
        return self._stems

    def exists(self, path):
        return path.replace('\\', '/').lower() in self.where

    def read(self, path):
        p, e = self.where[path.replace('\\', '/').lower()]
        if p is not None and p in self.encrypted_packs:
            # coordinator (separate AI), after the unit sweep of 8 Dec: a file in an encrypted pack used to come back as
            # unreadable bytes (one CA look file then crashed the check); now it is a plain problem the build reports
            raise _unreadable(f"{path} is in {os.path.basename(p)}, whose files are encrypted; the tools can't read it. "
                              "Copy another unit, or leave this part as the game's")
        if p is None:
            return open(os.path.join(self.data_dir, e[0]), 'rb').read()
        return read_file(p, e)

    def has_folder(self, folder):
        """True if any file lies under `folder` (at any depth)."""
        if not hasattr(self, '_dirs'):
            self._dirs = set()
            for k in self.where:
                parts = k.split('/')
                for i in range(1, len(parts)):
                    self._dirs.add('/'.join(parts[:i]))
        return folder.replace('\\', '/').strip('/').lower() in self._dirs

    def glob_prefix(self, prefix):
        prefix = prefix.lower()
        return [k for k in self.where if k.startswith(prefix)]
