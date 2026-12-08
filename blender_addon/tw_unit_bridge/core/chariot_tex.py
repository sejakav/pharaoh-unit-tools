"""Your own chariot textures (roadmap D10 P3, part P0b): Export Chariot Body with "My own textures".

Added 8 Dec 2026 by a separate AI (Claude, builder "chariottex"), not the add-on's original author. Design:
docs/designs/chariotbody.md, round 8 addendum. Untested in game.

Measured on six of CA's Pharaoh chariots: every part (all 4 detail levels alike) names five textures inside the RMV2:
slot 0 diffuse, 1 normal, 11 specular, 3 mask, 12 gloss_map, under the model folder's tex/ (2048 x 2048 BC3). The mask
is a "test_mask.dds" on 5 of 6 and the gloss_map always a file that is in no pack, so the game copes with both missing.

With My own textures on, the add-on's Export Pharaoh Textures code (pharaoh_textures.export_pharaoh_textures) writes
the four Pharaoh textures of every material on the chariot meshes next to the model, and the model's parts name them
by bare file name in slots 0, 1, 11 and 3. Slot 12 (gloss: Pharaoh keeps gloss in the specular's alpha) stays CA's
path. The unit editor copies the files into the mod and puts the full game path in front of each bare name.

The files match CA's chariot textures (checked on the 2048 px .dds of three CA chariot folders): diffuse and specular
BC3 sRGB with a DX10 header (DXGI 78), normal and mask plain DXT5, 12 mip levels, the same header flags and sizes
(dds_bc3.write_dds_bc3 with srgb on for diffuse/specular). Kit check 42 compares the headers.
"""
from __future__ import annotations

from pathlib import Path

from . import pharaoh_textures, rmv2

ROOT_PROP = "tw_chariot_own_textures"   # on the chariot rig: the "My own textures" checkbox (off: CA's textures)
SIZE = 2048                             # CA's chariot textures are 2048 px
SLOTS = {"diffuse": rmv2.TEX_DIFFUSE, "normal": rmv2.TEX_NORMAL, "specular": rmv2.TEX_SPECULAR, "mask": rmv2.TEX_MASK}


def wanted(rig) -> bool:
    return bool(rig is not None and rig.get(ROOT_PROP, False))


def export_sets(meshes, out_dir, stem, size: int = SIZE) -> dict:
    """The four Pharaoh textures of every material the meshes use, written into out_dir.
    {"sets": {material name: prefix}, "files": [file names], "warnings": [...], "size": px}."""
    results, manifest = pharaoh_textures.export_pharaoh_textures(meshes, out_dir, stem, size=size)
    sets, files, warns = {}, [], []
    for res in results:
        names = [Path(f).name for f in res.files]
        diffuse = next(n for n in names if n.endswith("_diffuse.dds"))
        sets[res.material] = diffuse[:-len("_diffuse.dds")]
        files += names
        warns += [f"{res.material}: {w}" for w in res.warnings]
    try:
        Path(manifest).unlink()   # the soldier's _parts.json: the chariot's json says which part wears what
    except OSError:
        pass
    return {"sets": sets, "files": files, "warnings": warns, "size": max((r.size for r in results), default=size)}


def point_at(material: rmv2.Material, prefix: str) -> None:
    """A part's material names the user's texture set (bare file names) in the diffuse, normal, specular and mask
    slots, in CA's slot order; any other slot (gloss) is kept as it was."""
    have = {s for s, _p in material.textures}
    out = []
    for slot, path in material.textures:
        suffix = next((k for k, s in SLOTS.items() if s == slot), None)
        out.append((slot, f"{prefix}_{suffix}.dds" if suffix else path))
    for suffix, slot in SLOTS.items():
        if slot not in have:
            out.append((slot, f"{prefix}_{suffix}.dds"))
    material.textures = out
