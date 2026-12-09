"""CA's parts library in Blender: the weapons, shields, helmets and worn parts the unit editor copied (round 10).

Written 8 Dec 2026 by a separate AI (Claude, builder "armoury"), not the add-on's original author. See
docs/designs/armoury.md and the unit editor's armoury.py.

The unit editor's section 8 ("CA's parts library", Copy for Blender) copies each picked CA part, read-only, into
<Unit Editor Folder>/out/armoury/parts/<part>/: its model, its textures, a parts.json (one model: slot, attach point,
textures; "part": name, kind, culture, two-handed, where it is held) and its picture (thumb.png) when one was drawn.

scan() lists that folder; matches() searches it. import_part() loads one part onto the Target Rig with ca_import
(the same code as Import CA Model): a worn part (helmet, armour, legs...) skinned as reference, or as a starting
mesh of your own; a held part (weapon, shield) as reference in its be_prop bone's frame and then parented to that
bone, so the bone's move from its rest pose moves it too: in any clip baked with Weapon Bones Follow Hands it is in
the hand. Nothing here is exported: in game the unit's slot holds CA's part itself (the editor's look).
"""
import json
from pathlib import Path

PART = "tw_ca_part"   # custom property: the part's library folder name
HELD_WORDS = ("weapon", "shield")


def default_folder(phar_scan_folder: str) -> Path | None:
    f = (phar_scan_folder or "").strip()
    return Path(f) / "out" / "armoury" / "parts" if f else None


def scan(folder) -> list[dict]:
    """Every part copied into the library folder, sorted by kind and name."""
    folder = Path(folder) if folder else None
    if folder is None or not folder.is_dir():
        return []
    out = []
    for d in sorted(p for p in folder.iterdir() if p.is_dir()):
        m = d / "parts.json"
        if not m.is_file():
            continue
        try:
            data = json.loads(m.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        models = data.get("models") or []
        if not models:
            continue
        part = data.get("part") or {}
        first = models[0]
        thumb = d / (part.get("thumb") or "thumb.png")
        out.append({
            "id": d.name, "dir": str(d), "name": part.get("name") or d.name.replace("_", " "),
            "kind": part.get("kind") or ("weapon" if first.get("attach") else str(first.get("slot") or "part").lower()),
            "culture": part.get("culture") or "", "two_handed": bool(part.get("two_handed")),
            "held": bool(first.get("attach")), "attach": first.get("attach") or "", "slot": first.get("slot") or "",
            "where": part.get("where") or "", "skeleton": data.get("skeleton") or "",
            "thumb": str(thumb) if thumb.is_file() else "",
        })
    out.sort(key=lambda e: (e["kind"], e["name"]))
    return out


def matches(entry: dict, query: str = "", kind: str = "") -> bool:
    if kind and kind != "ALL" and entry["kind"] != kind:
        return False
    hay = " ".join([entry["name"], entry["kind"], entry["culture"], entry["id"],
                    "two-handed" if entry["two_handed"] else ""]).lower()
    return all(w in hay for w in (query or "").lower().split())


def kinds(entries: list[dict]) -> list[str]:
    return sorted({e["kind"] for e in entries})


def parent_to_bone(ob, arm, bone_name: str):
    """Parent ob to the armature's bone so that, at the rest pose, it stays exactly where it is; posed, it moves as the
    bone moved from its rest pose. (Blender's bone parent is the bone's tail; the inverse uses the rest matrix.)"""
    from mathutils import Matrix
    bone = arm.data.bones[bone_name]
    world = ob.matrix_world.copy()
    ob.parent = arm
    ob.parent_type = "BONE"
    ob.parent_bone = bone_name
    rest_tail = arm.matrix_world @ bone.matrix_local @ Matrix.Translation((0.0, bone.length, 0.0))
    ob.matrix_parent_inverse = rest_tail.inverted()
    ob.matrix_basis = world


def import_part(context, entry: dict, arm, editable: bool = False) -> tuple[list, list[str]]:
    """Load one library part onto arm. (objects, notes)."""
    from . import ca_import
    if entry["held"] and editable:
        raise ValueError(f"{entry['name']} is a weapon or shield: it stays CA's (the unit's slot holds CA's part), so "
                         "it comes in as reference only")
    objects, notes = ca_import.import_folder(context, entry["dir"], arm, editable=editable)
    if not objects:
        raise ValueError(f"{entry['name']}: nothing could be imported" + (f" ({'; '.join(notes[:2])})" if notes else ""))
    for ob in objects:
        ob[PART] = entry["id"]
        if entry["held"]:
            attach = entry["attach"]
            if attach not in arm.data.bones:
                notes.append(f"{ob.name}: the rig has no {attach} bone; left at the rig's origin")
                continue
            parent_to_bone(ob, arm, attach)
    if entry["held"]:
        notes.append(f"on {entry['attach']} ({entry['where'] or 'its prop bone'}): it lies where CA builds weapons in "
                     "the rest pose and is in the hand in clips baked with Weapon Bones Follow Hands")
    return objects, notes
