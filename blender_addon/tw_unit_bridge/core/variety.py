"""Variety inside a unit: slots and versions from collections, colour variants (round 10, builder "variety").

Added 9 Dec 2026 by a separate AI (Claude, builder "variety"), not the add-on's original author. Design:
docs/designs/variety.md. The unit editor reads what this writes (phar_scan/unit_variety.py):
  - the parts list's models get "weight" (How often): CA writes how often an alternative shows by repeating it in the
    look file, the editor does that from this number;
  - <unit folder>/variants/<name>/ holds repainted copies of the unit's textures under the export's own file names;
    the editor makes each model wearing a changed texture set a twin .wsmodel over the same geometry.
No bpy at import: the pure helpers are used by the check kit too.
"""
import json
import re
import shutil
import tempfile
from pathlib import Path

# The person slots a part of your own can fill (ca_import.PART_SLOTS) and the words that name them in a collection or
# object name (singular or plural, any case).
SLOT_WORDS = {
    "Body": ("body", "skin"),
    "Helm": ("helm", "helmet", "head", "hair", "hat", "headdress", "wig"),
    "Armor": ("armor", "armour", "torso", "kilt", "tunic"),
    "Boots": ("boots", "boot", "legs", "leg", "feet", "sandals", "shoes", "greaves"),
    "Bracelet": ("bracelet", "bracelets", "bracer", "bracers"),
    "Amulet": ("amulet", "necklace", "collar"),
    "Beard": ("beard", "beards"),
}
MAX_WEIGHT = 9
_WEIGHT = re.compile(r"^(.*?)[\s_\-]*[x×*](\d{1,2})$", re.I)    # "wig x2", "wig_x3", "wig*2", "wig×2"


def slot_of(word: str) -> str:
    """The slot a collection or object name names (whole name or its first word), or ''."""
    w = str(word or "").strip().lower()
    for slot, words in SLOT_WORDS.items():
        if w in words or (w.endswith("s") and w[:-1] in words) or w == slot.lower():
            return slot
    return ""


def split_weight(name: str):
    """('wig', 2) from 'wig x2'; (name, None) without a weight."""
    m = _WEIGHT.match(str(name or "").strip())
    if not m or not m.group(1).strip():
        return str(name or "").strip(), None
    return m.group(1).strip(), max(1, min(MAX_WEIGHT, int(m.group(2))))


def version_name(text: str) -> str:
    """A version as the add-on writes it in file names: lower case letters, digits and underscores; numbers lose their
    leading zeros."""
    v = re.sub(r"[^a-z0-9]+", "_", str(text or "").strip().lower()).strip("_")
    return str(int(v)) if v.isdigit() else (v or "1")


def from_name(name: str):
    """(slot, version, weight) from an object name such as 'Helm.2', 'helm_wig x2', 'Beard 3' or 'Helm.001' (a
    Blender copy: version 2); ('', '', None) when the first word is not a slot."""
    base, weight = split_weight(name)
    m = re.match(r"^([A-Za-z]+)(?:[\s._\-]+(.*))?$", base)
    if not m:
        return "", "", None
    slot = slot_of(m.group(1))
    if not slot:
        return "", "", None
    rest = (m.group(2) or "").strip()
    if re.fullmatch(r"\d{3}", rest):              # Blender's duplicate suffix: Helm.001 is the second helm
        return slot, str(int(rest) + 1), weight
    return slot, version_name(rest) if rest else "1", weight


def plan_tags(objects, collections):
    """Slots, versions and How often for meshes from where they sit.
    objects: [(name, [collection names it is in])]; collections: {name: parent name or None}.
    Returns ({object name: (slot, version, weight)}, [names it could not place]).
    A collection named after a slot makes each mesh directly in it a version (1, 2... in name order, or its own
    weight suffix); a collection inside it is one version named after it (its meshes worn together), with an "x2"
    suffix as How often. Meshes in no such collection are tagged from their own name."""
    out, unplaced = {}, []
    direct = {}
    for name, cols in sorted(objects):
        found = None
        for c in cols:
            chain, cur = [], c
            while cur is not None and cur not in chain:
                chain.append(cur)
                cur = collections.get(cur)
            for i in reversed(range(len(chain))):      # the outermost slot collection: Helm / hair is Helm's "hair"
                cn = chain[i]
                slot = slot_of(split_weight(cn)[0])
                if slot:
                    found = (slot, chain[i - 1] if i > 0 else None)
                    break
            if found:
                break
        if found is None:
            slot, ver, w = from_name(name)
            if slot:
                out[name] = (slot, ver, w or 1)
            else:
                unplaced.append(name)
            continue
        slot, sub = found
        if sub is None:
            direct.setdefault(slot, []).append(name)
        else:
            base, w = split_weight(sub)
            out[name] = (slot, version_name(base), w or 1)
    for slot, names in direct.items():
        taken = {v for (s, v, _) in out.values() if s == slot}
        n = 0
        for name in sorted(names):
            n += 1
            while str(n) in taken:
                n += 1
            out[name] = (slot, str(n), split_weight(name)[1] or 1)
    return out, unplaced


def colour_variant(main_dir: Path, stem: str, name: str, export_fn):
    """Write the textures that differ from the export into main_dir/variants/<name>/ under the export's own names.
    export_fn(tmp_dir) -> path of the parts list it wrote there (the add-on's export_pharaoh_textures for the same
    meshes). Returns (written file names, notes). Raises ValueError in plain words."""
    main_dir = Path(main_dir)
    manifest = main_dir / f"{stem}_parts.json"
    if not manifest.is_file():
        raise ValueError(f"no {manifest.name} in {main_dir}: Export Pharaoh Unit (or Textures Only) first")
    vname = version_name(name)
    if not re.search(r"[a-z]", vname):
        raise ValueError("give the colour variant a name with letters (red, worn, gold...)")
    main = {e["object"]: e.get("sets") or [] for e in json.loads(manifest.read_text(encoding="utf-8")).get("parts", [])}
    tmp = Path(tempfile.mkdtemp(prefix="tw_colour_"))
    try:
        new_manifest = Path(export_fn(tmp))
        new = {e["object"]: e.get("sets") or [] for e in json.loads(new_manifest.read_text(encoding="utf-8")).get("parts", [])}
        notes, chosen = [], {}
        for obj, sets in main.items():
            if obj not in new:
                notes.append(f"{obj} was not exported again (not in the scene?): its textures stay")
                continue
            if len(new[obj]) != len(sets):
                notes.append(f"{obj} now has {len(new[obj])} material(s), the export had {len(sets)}: matched in order")
            for i, (old_set, new_set) in enumerate(zip(sets, new[obj])):
                for suffix in ("diffuse", "specular", "normal", "mask"):
                    a, b = main_dir / f"{old_set}_{suffix}.dds", tmp / f"{new_set}_{suffix}.dds"
                    if not a.is_file() or not b.is_file():
                        continue
                    data = b.read_bytes()
                    if data == a.read_bytes():
                        continue
                    fname = f"{old_set}_{suffix}.dds"
                    if fname in chosen and chosen[fname] != data:
                        notes.append(f"{fname}: objects sharing it were recoloured differently; the first is kept")
                        continue
                    chosen[fname] = data
        if not chosen:
            raise ValueError("no texture differs from the export: recolour the materials (or swap their images) first")
        out = main_dir / "variants" / vname
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        for fname, data in sorted(chosen.items()):
            (out / fname).write_bytes(data)
        return sorted(chosen), notes
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
