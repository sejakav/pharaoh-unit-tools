"""Wrong Mixamo download settings, caught on import with a plain fix (roadmap A9).

Written by a separate AI (presets, 8 Dec 2026), not the add-on's original author.

What a download looks like after Blender's FBX import, measured on the user's own files (the Sword And Shield pack and
Walking.fbx): every file comes in at 30 fps; clips downloaded Without Skin have no mesh; the pack's character (Y Bot)
has a mesh and a 2-frame T-pose with nothing moving; walks travel 1.35-1.58 m, runs 2.25-2.78 m, idles and the slash
0.00-0.01 m. Keys on the moving rotation curves: Walking.fbx on every frame, the pack's clips on 31-95% of frames
(idles 31-52%, walks, runs, attacks and the death 70-95%) with every bone sharing the same key times. Those clips worked
in game. A clip with quick moves keyed on under half of its frames is reported (Keyframe Reduction on).

Each check gives one plain line: what is wrong and what to choose on Mixamo instead.
"""

from __future__ import annotations

from pathlib import Path



from . import anim_export

GOOD_FPS = 30
SPARSE_KEYS = 0.5      # moving curves keyed on fewer than this share of frames: Keyframe Reduction was on
IN_PLACE_M = 0.25      # a walk, run or charge whose hips end closer than this to where they started was made In Place
TRAVEL_ROLES = ("walk", "run", "charge")
# Sparse keys are only reported on clips with quick moves, where they soften the blow or the footfalls. On idles they
# do no harm, and the user's own pack idles are keyed on 31-52% of frames.
QUICK_ROLES = ("walk", "run", "charge", "attack", "jump attack", "death")


def _fcurves(action) -> list:
    out = list(getattr(action, "fcurves", None) or [])
    for layer in getattr(action, "layers", []):     # Blender 4.4+ layered actions
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out += list(bag.fcurves)
    return out


def _hips(arm):
    for pb in arm.pose.bones:
        if pb.name.lower().split(":")[-1] in ("hips", "pelvis", "hip"):
            return pb
    roots = [pb for pb in arm.pose.bones if pb.parent is None]
    return max(roots, key=lambda pb: len(pb.children_recursive)) if roots else None


def motion(context, arm) -> dict:
    """{'frames', 'moving' (rotation curves that move), 'keys' (share of frames keyed on them, median),
    'travel_m' (the hips' ground distance from the first to the last frame)}."""
    act = arm.animation_data.action if arm is not None and arm.animation_data else None
    if act is None:
        return {"frames": 0, "moving": 0, "keys": 0.0, "travel_m": 0.0}
    f0, f1 = (int(round(x)) for x in act.frame_range)
    span = max(1, f1 - f0 + 1)
    dens = []
    for fc in _fcurves(act):
        pts = fc.keyframe_points
        if "rotation" not in fc.data_path or len(pts) < 2:
            continue
        vals = [k.co[1] for k in pts]
        if max(vals) - min(vals) > 1e-3:
            dens.append(len(pts) / span)
    dens.sort()
    travel = 0.0
    hips = _hips(arm)
    if hips is not None and f1 > f0:
        scene = context.scene
        keep = scene.frame_current
        scene.frame_set(f0)
        a = arm.matrix_world @ hips.head
        scene.frame_set(f1)
        b = arm.matrix_world @ hips.head
        scene.frame_set(keep)
        travel = ((b.x - a.x) ** 2 + (b.y - a.y) ** 2) ** 0.5
    return {"frames": span, "moving": len(dens), "keys": dens[len(dens) // 2] if dens else 0.0, "travel_m": travel}


def check_clip(context, arm, imported, source_fps: float, name: str) -> dict:
    """One imported download. Returns {'notes': [plain lines], 'fix': a setting should be changed on Mixamo,
    'character': it is the character, not a clip (leave it out of the clips), 'skin', 'fps', 'keys', 'travel_m',
    'role'}. arm: the file's armature (None if it has none)."""
    skin = any(o.type == "MESH" and o.data.polygons for o in imported)
    out = {"notes": [], "fix": False, "character": False, "skin": skin, "fps": round(float(source_fps), 2),
           "keys": 1.0, "travel_m": 0.0, "role": anim_export.role_of(name)}
    if arm is None:
        out["notes"].append(f"{name}: no skeleton in the file; download it from Mixamo as FBX Binary")
        out["fix"] = True
        return out
    m = motion(context, arm)
    out.update(keys=round(m["keys"], 2), travel_m=round(m["travel_m"], 3))
    if m["moving"] == 0 or m["frames"] <= 2:
        out["character"] = True
        if skin:
            out["notes"].append(f"{name}: the character (it doesn't move), left out of the clips; use it with Make "
                                "Unit from Model")
        else:
            out["fix"] = True
            out["notes"].append(f"{name}: a character without its mesh: download the character again with Skin: "
                                "With Skin")
        return out
    if abs(source_fps - GOOD_FPS) > 0.5:
        out["fix"] = True
        why = "twice the size for nothing" if source_fps > GOOD_FPS else "quick moves lose detail"
        out["notes"].append(f"{name}: downloaded at {source_fps:g} frames per second ({why}): choose 30 on Mixamo")
    if m["frames"] >= 6 and m["keys"] < SPARSE_KEYS and out["role"] in QUICK_ROLES:
        out["fix"] = True
        out["notes"].append(f"{name}: keys on only {m['keys'] * 100:.0f}% of the frames, so Keyframe Reduction was "
                            "probably on (quick moves such as the blow get softened): download again with Keyframe "
                            "Reduction: none")
    role = out["role"]
    if role in TRAVEL_ROLES and m["travel_m"] < IN_PLACE_M:
        out["fix"] = True
        out["notes"].append(f"{name}: a {role} that doesn't move forward ({m['travel_m']:.2f} m), so In Place was "
                            f"ticked: download it again with In Place off (the unit editor matches the pace from the travel)")
    elif role == anim_export.JUMP_ROLE and m["travel_m"] < IN_PLACE_M:
        out["fix"] = True
        out["notes"].append(f"{name}: a leaping attack that stays put ({m['travel_m']:.2f} m): download it again with "
                            "In Place off")
    if skin:
        out["notes"].append(f"{name}: carries the character's mesh (With Skin): fine, but Without Skin downloads are "
                            "smaller")
    return out


def scan_folder(folder) -> list[tuple[str, str]]:
    """Files in the clips folder the add-on can't read, without importing anything: [(file name, plain fix)]."""
    folder = Path(folder) if folder else None
    if not folder or not folder.is_dir():
        return []
    out = []
    for p in sorted(folder.iterdir()):
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext == ".dae":
            out.append((p.name, "Collada (.dae) isn't read: download it again with Format: FBX Binary (.fbx)"))
        elif ext == ".zip":
            out.append((p.name, "a zip file: unzip it into this folder first (Mixamo packs come zipped)"))
        elif ext == ".fbx":
            try:
                with p.open("rb") as fh:
                    head = fh.read(23)
            except OSError:
                continue
            if not head.startswith(b"Kaydara FBX Binary"):
                out.append((p.name, "a text (ASCII) FBX, which Blender can't read: download it again with Format: "
                                    "FBX Binary (.fbx)"))
    return out


def check_folder(context, folder) -> list[dict]:
    """Import every clip in the folder, check it, and remove it again (the scene is left as it was). One row per file:
    {'file', 'notes', 'fix', 'character', 'skin', 'role', ...}; files that can't be read come from scan_folder."""
    from . import batch_retargeter as br
    rows = [{"file": n, "notes": [f"{n}: {fix}"], "fix": True, "character": False, "skin": False, "role": ""}
            for n, fix in scan_folder(folder)]
    bad = {r["file"] for r in rows}
    scene = context.scene
    keep = (scene.render.fps, scene.render.fps_base, scene.frame_start, scene.frame_end, scene.frame_current)
    try:
        for f in sorted(Path(folder).iterdir()):
            if not f.is_file() or f.suffix.lower() not in br.SUPPORTED_EXTS or f.name in bad:
                continue
            before = br._snapshot()
            try:
                scene.render.fps, scene.render.fps_base = GOOD_FPS, 1.0
                imported = br._import_clip(f)
                fps = scene.render.fps / scene.render.fps_base
                arms = [o for o in imported if o.type == "ARMATURE"]
                arm = next((o for o in arms if o.animation_data and o.animation_data.action), arms[0] if arms else None)
                rows.append(dict(check_clip(context, arm, imported, fps, f.stem), file=f.name))
            except Exception as exc:   # one unreadable file doesn't stop the others
                rows.append({"file": f.name, "notes": [f"{f.name}: can't be read ({exc}); download it again as FBX "
                                                       "Binary"], "fix": True, "character": False, "skin": False, "role": ""})
            finally:
                br._remove_new(before)
    finally:
        scene.render.fps, scene.render.fps_base, scene.frame_start, scene.frame_end = keep[:4]
        scene.frame_set(keep[4])
    return rows
