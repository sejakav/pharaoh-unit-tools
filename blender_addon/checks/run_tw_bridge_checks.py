"""
Total War Unit Bridge 0.14.0 - check script for your own Blender.

Runs the add-on on YOUR files (a Total War unit exported from AssetEditor, Mixamo downloads) and prints a
PASS / FAIL / INFO report. It works in throwaway scenes and writes only into OUTPUT_DIR.

How to run (Windows, from a Command Prompt; adjust the Blender path):

    "C:\\Program Files\\Blender Foundation\\Blender 4.5\\blender.exe" -b -P run_tw_bridge_checks.py

The add-on must already be installed and enabled in that Blender. Fill in the paths below first.
Leave a path empty ("") to skip the checks that need it.
"""

# ----------------------------------------------------------------------------- settings
# glTF/GLB of a humanoid unit exported from AssetEditor (Import/Export -> RMV2 to glTF).
TW_RIG_GLTF = r""
# A Mixamo character download: FBX Binary, "With Skin", 30 FPS (for skin transfer + retarget).
MIXAMO_FBX = r""
# Optional folder of Mixamo animation FBX files (for the batch check). 2-3 clips is plenty.
MIXAMO_CLIPS_DIR = r""
# Optional bone map JSON. Leave empty to use the built-in Mixamo -> WH3 humanoid01 map.
BONE_MAP_JSON = r""
# Scratch output folder. Created if missing. Leave empty for a temp folder.
OUTPUT_DIR = r""
# Which game the rig is for: "PHARAOH" (clips at 20 FPS) or "WH3" (30 FPS). Picks that game's weapon set.
GAME = "PHARAOH"
# Optional (checks 22 and 24, added by a separate AI): CA's humanoid01 animations folder, ...\animations\battle\humanoid01
# (the toolkit's "Extract animation samples" writes one), to compare weapon grips and capes with CA's own clips.
CA_ANIMS_DIR = r""
# Optional (check 40, added by a separate AI): a folder of CA's chariots and horses copied by the unit editor's
# "Copy chariot for Blender" (folders with chariot.json) and "Copy CA's horse for Blender" (folders with parts.json),
# e.g. ...\phar_scan\out\ca_chariots or a folder holding ca_chariots and ca_parts. Read only; nothing is written there.
# Check 45 (separate AI, beasts) also looks there for CA's oxen01.anim / camel01.anim and ox / camel models.
# Check 47 (separate AI, beastclips) round-trips CA's ox and camel clips found there (animations/battle/oxen01, camel01).
# Check 54 (separate AI, armoury) imports CA's khopesh (*khopesh*sword_01.rigid_model_v2) when one is found there.
CA_REAL_DIR = r""
# ----------------------------------------------------------------------------------------

import importlib
import json
import math
import struct
import tempfile
import time
import traceback
from pathlib import Path

import bpy
import addon_utils
from mathutils import Vector

ADDON = "bl_ext.user_default.tw_unit_bridge"
report = []
CHECKS = []


def log(status, check, msg):
    line = f"[{status:4}] {check}: {msg}"
    report.append(line)
    print(line)


def need(*paths):
    return all(p and Path(p).exists() for p in paths)


def fresh():
    bpy.ops.wm.read_homefile(use_empty=True)
    if not hasattr(bpy.types.Scene, "tw_bridge"):
        addon_utils.enable(ADDON)
    p = bpy.context.scene.tw_bridge
    p.output_dir = str(OUT)
    p.save_to_library = False   # checks 1-24 test the classic folders (textures, anims/pharaoh); check 25 the library
    p.game = GAME or "PHARAOH"  # also picks that game's weapon set
    if BONE_MAP_JSON:
        p.custom_skeleton_map = BONE_MAP_JSON
    return p


def import_any(path):
    before = set(bpy.data.objects)
    if str(path).lower().endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=str(path))
    else:
        bpy.ops.import_scene.gltf(filepath=str(path))
    return [o for o in bpy.data.objects if o not in before]


def arm_of(objs):
    return next(o for o in objs if o.type == "ARMATURE")


def select_only(objs, active=None):
    for o in bpy.context.view_layer.objects:
        o.select_set(o in objs)
    bpy.context.view_layer.objects.active = active or (objs[0] if objs else None)


def height(obj):
    zs = [(obj.matrix_world @ Vector(c)).z for c in obj.bound_box]
    return max(zs) - min(zs)


def glb_json(path):
    data = Path(path).read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + n])


def bone_map(src, tgt):
    pl = importlib.import_module(ADDON + ".core.profile_loader")
    return pl.resolve_bone_map([b.name for b in src.data.bones], [b.name for b in tgt.data.bones],
                               pl.load_skeleton_profile(BONE_MAP_JSON))


def game_limbs(tgt, m):
    """(source bone, its next source bone) for every limb segment, as the GAME skeleton defines them: a game bone
    with exactly one mapped next bone (unmapped bones in between skipped). Fixed 8 Dec 2026 by a separate AI (D7):
    the old rule (a source bone with exactly one mapped direct child) measured a body-shape difference, not motion,
    on rigs with an extra bone between pelvis and thighs (Character Creator, CMU, Biped: 19 deg of false error).
    For Mixamo rigs both rules pick the same limbs."""
    inv = {t: s_ for s_, t in m.items()}
    pairs = []
    for t, s_ in inv.items():
        nxt, stack = [], list(tgt.data.bones[t].children)
        while stack:
            c = stack.pop()
            if c.name in inv:
                nxt.append(c.name)
            else:
                stack.extend(c.children)
        if len(nxt) == 1:
            pairs.append((s_, inv[nxt[0]]))
    return pairs


def limb_errors(src, tgt, m):
    """Angle between matching limbs (bone head -> next mapped bone head) on the two rigs, in degrees."""
    out = {}
    for s, c in game_limbs(tgt, m):
        ds = (src.matrix_world @ src.pose.bones[c].head) - (src.matrix_world @ src.pose.bones[s].head)
        dt = (tgt.matrix_world @ tgt.pose.bones[m[c]].head) - (tgt.matrix_world @ tgt.pose.bones[m[s]].head)
        if ds.length > 1e-5 and dt.length > 1e-5:
            out[m[s]] = math.degrees(ds.angle(dt))
    return out


def check(name):
    def deco(fn):
        def run():
            try:
                fn(name)
            except Exception as exc:
                log("FAIL", name, f"crashed: {type(exc).__name__}: {exc}")
                traceback.print_exc()
        CHECKS.append(run)
        return fn
    return deco


@check("1 add-on enabled")
def c_enabled(name):
    mod = importlib.import_module(ADDON)
    manifest = Path(mod.__file__).with_name("blender_manifest.toml").read_text()
    ver = next((l.split('"')[1] for l in manifest.splitlines() if l.startswith("version")), "?")
    log("PASS" if tuple(int(x) for x in ver.split(".")[:2]) >= (0, 4) else "FAIL", name, f"version {ver} in Blender {bpy.app.version_string}")


@check("2 bone map fits your rig")
def c_map(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    m = bone_map(src, tgt)
    p.source_armature, p.target_armature = src, tgt
    try:
        r = bpy.ops.tw_bridge.auto_align()
    except RuntimeError as exc:
        return log("FAIL", name, str(exc).strip().splitlines()[-1])
    fingers = sum(1 for v in m.values() if "finger" in v or "thumb" in v)
    log("PASS" if r == {"FINISHED"} else "FAIL", name, f"{len(m)} bones matched ({fingers} finger bones) on '{tgt.name}'")


@check("3 auto-align")
def c_align(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    src.rotation_euler.z += math.radians(90)
    bpy.context.view_layer.update()
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    m = bone_map(src, tgt)
    sl = next(b for b in m if b.lower().endswith("leftarm"))
    sr = next(b for b in m if b.lower().endswith("rightarm"))

    def line(a, l, r):
        v = (a.matrix_world @ a.data.bones[r].head_local) - (a.matrix_world @ a.data.bones[l].head_local)
        v.z = 0
        return v
    facing = math.degrees(line(src, sl, sr).angle(line(tgt, m[sl], m[sr])))
    log("PASS" if facing < 2 else "FAIL", name, f"after a 90 deg turn, the rigs now face {facing:.1f} deg apart")


@check("4 skin transfer")
def c_skin(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    objs = import_any(MIXAMO_FBX)
    src = arm_of(objs)
    meshes = [o for o in objs if o.type == "MESH" and o.parent is src]
    if not meshes:
        return log("SKIP", name, "the Mixamo FBX has no skinned mesh (download it 'With Skin')")
    mesh = max(meshes, key=lambda o: len(o.data.vertices))
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    if src.animation_data:
        src.animation_data.action = None  # compare heights in rest pose
    for pb in src.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()
    h0 = height(mesh)
    # Fit to TW Proportions: the skin around each joint should sit on the TW joint as it sat on Mixamo's own joint
    m = bone_map(src, tgt)
    joints = [(s_, t_) for s_, t_ in m.items() if t_ in ("lowerarm_left", "hand_left", "lowerleg_left", "foot_left", "upperarm_left")]
    rest = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    rings = {}
    for s_, t_ in joints:
        j = src.matrix_world @ src.data.bones[s_].head_local
        near = sorted(range(len(rest)), key=lambda i: (rest[i] - j).length)[:30]
        rings[t_] = (near, ((sum((rest[i] for i in near), Vector()) / 30) - j).length)
    select_only([mesh])
    r = bpy.ops.tw_bridge.transfer_skin()
    bpy.context.view_layer.update()
    h1 = height(mesh)
    after = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    drift = {t_: abs(((sum((after[i] for i in near), Vector()) / 30) - (tgt.matrix_world @ tgt.data.bones[t_].head_local)).length - d0)
             for t_, (near, d0) in rings.items()}
    worst_joint = max(drift.values()) if drift else 0.0
    stray = [g.name for g in mesh.vertex_groups if g.name not in tgt.data.bones]
    over4 = sum(1 for v in mesh.data.vertices if len([g for g in v.groups if g.weight > 1e-5]) > 4)
    fit_ok = not p.fit_proportions or worst_joint < 0.015
    ok = r == {"FINISHED"} and abs(h1 / h0 - 1) < 0.1 and not stray and not over4 and fit_ok
    log("PASS" if ok else "FAIL", name,
        f"{mesh.name}: height {h0:.2f} m -> {h1:.2f} m, {len(stray)} stray groups, {over4} verts over 4 bones; "
        f"Fit to TW Proportions {'on' if p.fit_proportions else 'off'}: the skin at the left shoulder, elbow, wrist, knee "
        f"and ankle sits on the TW joints within {worst_joint * 100:.1f} cm of how it sat on Mixamo's")


@check("5 retarget one clip")
def c_retarget(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    src_fps = bpy.context.scene.render.fps
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    t0 = time.time()
    r = bpy.ops.tw_bridge.retarget_anim()
    secs = time.time() - t0
    fps = bpy.context.scene.render.fps  # the add-on's Game setting: 20 for Pharaoh, 30 for Warhammer III
    m = bone_map(src, tgt)
    sact, tact = src.animation_data.action, tgt.animation_data.action
    s0, s1 = sact.frame_range
    s_len = (s1 - s0) / src_fps
    t_len = (tact.frame_range[1] - tact.frame_range[0]) / fps
    worst = 0.0
    k_end = int(tact.frame_range[1] - tact.frame_range[0])
    for k in sorted(set(range(0, k_end + 1, max(1, k_end // 10))) | {k_end}):  # always include the last frame (loop seam)
        sf = s0 + (s1 - s0) * k / k_end
        bpy.context.scene.frame_set(int(sf), subframe=sf - int(sf))
        s_dirs = {n: (src.matrix_world @ src.pose.bones[n].head).copy() for n in m}
        bpy.context.scene.frame_set(int(tact.frame_range[0]) + k)
        # source heads were read at the source time; compare against target heads at the target frame
        for s, c in game_limbs(tgt, m):   # limbs as the game skeleton defines them (D7, 8 Dec 2026)
            ds = s_dirs[c] - s_dirs[s]
            dt = (tgt.matrix_world @ tgt.pose.bones[m[c]].head) - (tgt.matrix_world @ tgt.pose.bones[m[s]].head)
            if ds.length > 1e-5 and dt.length > 1e-5:
                worst = max(worst, math.degrees(ds.angle(dt)))
    ok = r == {"FINISHED"} and worst < 2 and abs(s_len - t_len) < 0.05
    log("PASS" if ok else "FAIL", name,
        f"{secs:.1f}s; limbs point within {worst:.2f} deg of the Mixamo pose (last frame included); "
        f"clip {s_len:.2f}s -> {t_len:.2f}s at {fps} FPS")
    # the clip exported while the Mixamo rig (with its own, longer or shorter action) is still in the scene
    select_only([tgt], tgt)
    glb, _m = importlib.import_module(ADDON + ".core.gltf_exporter").export_staging_glb(
        bpy.context, OUT, "check_single_clip", export_animations=True, game_skeleton=p.game_skeleton)
    jj = glb_json(glb)
    keys = {jj["accessors"][smp["input"]]["count"] for a in jj.get("animations", []) for smp in a["samplers"]}
    log("PASS" if keys == {k_end + 1} else "FAIL", name + " (export)",
        f"check_single_clip.glb has {sorted(keys)} keys per channel for a {k_end + 1}-frame clip")
    # weapon bones: held at CA's measured grip for the weapon set (see the add-on's core/weapon_sets.py)
    ws = importlib.import_module(ADDON + ".core.weapon_sets")
    prof = importlib.import_module(ADDON + ".core.profile_loader").load_skeleton_profile(BONE_MAP_JSON)
    follow, notes = ws.resolve(prof, p.weapon_set, tgt)
    if not follow:
        return log("INFO", name + " (weapons)", f"no weapon bones to follow on this rig for weapon set {p.weapon_set}")
    err, dist = 0.0, {}
    for k in range(0, k_end + 1, max(1, k_end // 10)):
        bpy.context.scene.frame_set(int(tact.frame_range[0]) + k)
        for prop, (hand, local) in follow.items():
            rel = tgt.pose.bones[hand].matrix.inverted() @ tgt.pose.bones[prop].matrix
            err = max(err, ws.difference(rel, local)[0])
            dist[prop] = (tgt.pose.bones[prop].head - tgt.pose.bones[hand].head).length
    held = ", ".join(f"{pr} {dist[pr]:.3f} m from {h}" for pr, (h, _) in follow.items())
    log("PASS" if err < 0.1 and not notes else "WARN", name + " (weapons)",
        f"weapon set {p.weapon_set}: {held}; grip off by at most {err:.3f} cm" + (f". {'; '.join(notes)}" if notes else ""))


@check("6 batch retarget")
def c_batch(name):
    if not need(TW_RIG_GLTF, MIXAMO_CLIPS_DIR):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_CLIPS_DIR")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    p.target_armature = tgt
    p.batch_input_dir = MIXAMO_CLIPS_DIR
    select_only([tgt])
    counts = {c: len(getattr(bpy.data, c)) for c in ("objects", "meshes", "materials", "images", "actions")}
    bpy.ops.tw_bridge.batch_retarget()
    left = {c: len(getattr(bpy.data, c)) - n for c, n in counts.items() if len(getattr(bpy.data, c)) != n}
    rep = json.loads((OUT / "anims" / "batch_report.json").read_text())
    for c in rep:
        if c["status"] != "OK":
            log("FAIL", name, f"{c['clip']}: {c.get('reason')}")
            continue
        j = glb_json(c["output_glb"])
        anims = [a.get("name") for a in j.get("animations", [])]
        marker = [n["name"] for n in j["nodes"] if n.get("name", "").startswith("//skeleton//")]
        keys = {j["accessors"][smp["input"]]["count"] for a in j.get("animations", []) for smp in a["samplers"]}
        ok = len(anims) == 1 and len(marker) == 1 and keys == {c["frames"]}
        log("PASS" if ok else "FAIL", name, f"{c['clip']}: {len(anims)} animation {anims}, {c['frames']} frames at {c.get('fps')} FPS "
            f"(file has {sorted(keys)} keys per channel), marker {marker}, in_place={c['in_place']}")
    log("PASS" if not left else "FAIL", name + " (cleanup)", "nothing left behind" if not left else f"left behind: {left}")


@check("7 export for AssetEditor")
def c_export(name):
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    p = fresh()
    objs = import_any(TW_RIG_GLTF)
    select_only([o for o in objs if o.type == "MESH"])
    p.export_name = "check_export"
    try:
        r = bpy.ops.tw_bridge.export_for_ae()
    except RuntimeError as exc:
        return log("FAIL", name, str(exc).strip().splitlines()[-1])
    j = glb_json(OUT / "check_export.glb")
    marker = [n["name"] for n in j["nodes"] if n.get("name", "").startswith("//skeleton//")]
    joints = len(j["skins"][0]["joints"]) if j.get("skins") else 0
    log("PASS" if r == {"FINISHED"} and len(marker) == 1 and joints else "FAIL", name,
        f"check_export.glb: marker {marker}, {joints} joints. Now import it in AssetEditor to finish the test.")



@check("8 Pharaoh textures")
def c_textures(name):
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    p = fresh()
    objs = import_any(TW_RIG_GLTF)
    meshes = [o for o in objs if o.type == "MESH"]
    select_only(meshes)
    p.export_name = "check_textures"
    p.texture_size = "512"
    mats = {s.material.name for o in meshes for s in o.material_slots if s.material}
    if not mats:
        return log("SKIP", name, "the TW rig's meshes have no materials")
    try:
        r = bpy.ops.tw_bridge.export_pharaoh_textures()
    except RuntimeError as exc:
        return log("FAIL", name, str(exc).strip().splitlines()[-1])
    files = sorted((OUT / "textures").glob("check_textures*.dds"))
    bad = []
    for f in files:
        b = f.read_bytes()
        h, w = struct.unpack_from("<II", b, 12)
        mips = struct.unpack_from("<I", b, 28)[0]
        srgb = f.stem.endswith(("_diffuse", "_specular"))
        head = 148 if srgb else 128
        fmt_ok = (b[84:88] == b"DX10" and struct.unpack_from("<I", b, 128)[0] == 78) if srgb else b[84:88] == b"DXT5"
        size = head + sum(max(1, (w >> i) // 4 or 1) * max(1, (h >> i) // 4 or 1) * 16 for i in range(mips))
        if not fmt_ok or len(b) != size or (w, h) != (512, 512):
            bad.append(f.name)
    parts = OUT / "textures" / "check_textures_parts.json"
    ok = r == {"FINISHED"} and len(files) == 4 * len(mats) and not bad and parts.exists()
    warn = [i.message for i in p.issues]
    log("PASS" if ok else "FAIL", name, f"{len(files)} .dds files for {len(mats)} material(s) in {OUT / 'textures'}"
        + ("" if parts.exists() else "; no check_textures_parts.json") + (f"; wrong: {bad}" if bad else "") + (f"; notes: {warn[:3]}" if warn else ""))


@check("9 triangle budget")
def c_budget(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    objs = import_any(MIXAMO_FBX)
    src = arm_of(objs)
    meshes = [o for o in objs if o.type == "MESH" and o.parent is src]
    if not meshes:
        return log("SKIP", name, "the Mixamo FBX has no skinned mesh")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    select_only(meshes)
    bpy.ops.tw_bridge.transfer_skin()
    bud = importlib.import_module(ADDON + ".core.budget")
    before = bud.total(meshes)
    p.tri_budget = "WHOLE"
    limit = bud.BUDGETS["WHOLE"][1]
    select_only(meshes)
    r = bpy.ops.tw_bridge.reduce_to_budget()
    after = bud.total(meshes)
    over4 = sum(1 for o in meshes for v in o.data.vertices if len([g for g in v.groups if g.weight > 1e-5]) > 4)
    unweighted = sum(1 for o in meshes for v in o.data.vertices if not v.groups)
    ok = r == {"FINISHED"} and after <= limit and (before <= limit or after > 0.9 * limit) and not over4 and not unweighted
    log("PASS" if ok else "FAIL", name, f"{before:,} -> {after:,} triangles (CA's whole soldier budget {limit:,}); "
        f"{over4} verts over 4 bones, {unweighted} without weights")


@check("10 Pharaoh unit export (no AssetEditor)")
def c_unit_export(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    for o in tobjs:
        if o.type == "MESH":
            bpy.data.objects.remove(o)      # the unit's own model only
    objs = import_any(MIXAMO_FBX)
    src = arm_of(objs)
    meshes = [o for o in objs if o.type == "MESH" and o.parent is src]
    if not meshes:
        return log("SKIP", name, "the Mixamo FBX has no skinned mesh")
    p.source_armature, p.target_armature = src, tgt
    p.export_name, p.texture_size, p.tri_budget = "check_unit", "512", "WHOLE"
    bpy.ops.tw_bridge.auto_align()
    select_only(meshes)
    bpy.ops.tw_bridge.transfer_skin()
    select_only(meshes)
    bpy.ops.tw_bridge.reduce_to_budget()
    select_only(meshes)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    secs = time.time() - t0
    rm = importlib.import_module(ADDON + ".core.rmv2")
    tables = importlib.import_module(ADDON + ".core.rmv2_export").bone_tables()
    folder = OUT / "textures"
    model_file, stand_file = folder / "check_unit.rigid_model_v2", folder / "check_unit_standin.rigid_model_v2"
    if r != {"FINISHED"} or not model_file.exists() or not stand_file.exists():
        return log("FAIL", name, f"{r}; model written: {model_file.exists()}, stand-in written: {stand_file.exists()}")
    m, s_ = rm.read(model_file.read_bytes()), rm.read(stand_file.read_bytes())
    table = tables.get(m.skeleton, [])
    parts_json = json.loads((folder / "check_unit_parts.json").read_text())
    objects = {e["object"] for e in parts_json["parts"]}
    problems = []
    tris = [sum(len(x.indices) // 3 for x in lod.parts) for lod in m.lods]
    if len(m.lods) != 4 or tris != sorted(tris, reverse=True):
        problems.append(f"LOD triangles {tris}")
    for lod in m.lods + s_.lods:
        for part in lod.parts:
            v = part.vertices
            if v is None or (v["weight"].astype(int).sum(1) != 255).any() or (v["bone"] >= len(table)).any():
                problems.append(f"bad weights/bones in {part.material.name}")
            # since 0.5.9 the stand-in is its own shapes, not cut-down objects, so only the full model's parts are objects
            if lod in m.lods and part.material.name.rsplit("_part", 1)[0] not in objects:
                problems.append(f"part {part.material.name} is not an object in the parts.json")
            if len(part.indices) and part.indices.max() >= len(v):
                problems.append(f"index out of range in {part.material.name}")
    stand_ok = [l.level for l in s_.lods] == [4, 5] and all(x.material.textures for l in s_.lods for x in l.parts)
    if not stand_ok:
        problems.append("the stand-in is not LOD 4/5 with texture paths")
    log("PASS" if not problems else "FAIL", name,
        f"{secs:.1f}s; {model_file.name}: skeleton {m.skeleton}, LOD triangles {' / '.join(f'{t:,}' for t in tris)}, "
        f"parts {[x.material.name for x in m.lods[0].parts]}; stand-in "
        f"{' / '.join(str(sum(len(x.indices) // 3 for x in l.parts)) for l in s_.lods)} triangles"
        + (f"; problems: {problems[:4]}" if problems else ""))


@check("11 armour on a CA body (Import CA Model, Weights from CA Body, armour only)")
def c_armour(name):
    """Added by a separate AI (v0.5.5). Exports your unit's own mesh as a model, imports it back as a CA part, then
    copies its weights onto a 4 mm shell round it (stand-in armour) and exports that as armour only."""
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    import numpy as np
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    unit = [o for o in tobjs if o.type == "MESH" and o.vertex_groups]
    if not unit:
        return log("SKIP", name, "the glTF has no skinned mesh")
    p.target_armature = tgt
    ci = importlib.import_module(ADDON + ".core.ca_import")
    rx = importlib.import_module(ADDON + ".core.rmv2_export")
    folder = OUT / "check_armour"
    folder.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    rx.export_model(bpy.context, unit[:1], tgt, folder / "ca_body.rigid_model_v2", "humanoid01s")
    src_co = np.array([tuple(unit[0].matrix_world @ v.co) for v in unit[0].data.vertices])
    for o in tobjs:
        if o.type == "MESH":
            bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    objs, notes = ci.import_folder(bpy.context, folder, tgt, files=[folder / "ca_body.rigid_model_v2"])
    problems = []
    if len(objs) != 1 or not objs[0].get(ci.REF):
        problems.append(f"imported {len(objs)} object(s) {notes[:2]}")
        return log("FAIL", name, "; ".join(problems))
    body = objs[0]
    body[ci.SLOT] = "Body"
    co = np.array([tuple(body.matrix_world @ v.co) for v in body.data.vertices])
    from mathutils.kdtree import KDTree
    kd = KDTree(len(src_co))
    for i, q in enumerate(src_co):
        kd.insert(q, i)
    kd.balance()
    drift = max(kd.find(q)[2] for q in co)
    if drift > 0.002:
        problems.append(f"imported vertices are up to {drift * 1000:.1f} mm from your mesh")
    shell = body.copy(); shell.data = body.data.copy(); bpy.context.scene.collection.objects.link(shell)
    del shell[ci.REF]
    shell.name = "check_armour_shell"
    for g in list(shell.vertex_groups):
        shell.vertex_groups.remove(g)
    for v in shell.data.vertices:     # 4 mm: a unit's model has layers (skin, armour, cloak) a thicker shell would cross
        v.co = v.co + v.normal * 0.004
    bpy.context.view_layer.update()
    select_only([shell])
    bpy.ops.tw_bridge.weights_from_ca()

    def wmap(o):
        n = {g.index: g.name for g in o.vertex_groups}
        return [{n[g.group]: g.weight for g in v.groups} for v in o.data.vertices]
    wb, ws = wmap(body), wmap(shell)
    limbs = ("spine", "clav", "upperarm", "lowerarm", "upperleg", "lowerleg", "root", "pelvis", "neck", "foot")
    err = [sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b)) for a, b in zip(wb, ws)
           if a and max(a, key=a.get).split("_")[0] in limbs]
    # A unit's model has layers (skin, armour plates, cloak) within millimetres of each other, so some shell vertices
    # sit over another layer and take its weights; a CA body has one layer. The typical vertex must match.
    off = float(np.mean(np.array(err) > 0.25)) if err else 1.0
    if not err or np.median(err) > 0.05 or off > 0.15 or max(len(x) for x in ws) > 4:
        problems.append(f"shell weights off: median {np.median(err) if err else -1:.3f}, {off * 100:.0f}% of vertices off by over 0.25")
    p.output_dir, p.export_name, p.texture_size, p.export_part = str(folder), "check_armour", "512", "ARMOUR"
    select_only([shell, body], shell)
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    tex = folder / "textures"
    if r != {"FINISHED"} or not (tex / "check_armour.rigid_model_v2").exists() or (tex / "check_armour_standin.rigid_model_v2").exists():
        problems.append(f"armour-only export: {r}")
    else:
        rm = importlib.import_module(ADDON + ".core.rmv2")
        m = rm.read((tex / "check_armour.rigid_model_v2").read_bytes())
        if len(m.lods[0].parts) != 1:
            problems.append(f"armour export has {len(m.lods[0].parts)} parts (the CA reference must be left out)")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; import within {drift * 1000:.2f} mm; shell weights where armour goes "
        f"({len(err)} vertices): median difference {np.median(err):.3f}, {off * 100:.1f}% off by over 0.25 (where layers of your model overlap); "
        f"armour-only export without stand-in" + (f"; problems: {problems[:3]}" if problems else ""))


@check("12 skirt or kilt (Weights from CA Body with Skirt or kilt)")
def c_skirt(name):
    """Added by a separate AI (v0.5.6). A made-up rig with CA's skirt bones, a made-up wrapped CA kilt (front, side
    flaps, sides on the legs, back) and a closed kilt round it: with Skirt or kilt, the closed kilt must carry no
    side-flap weight, keep the skirt bones, and change bone more gently from vertex to vertex than without it."""
    import numpy as np
    p = fresh()
    ci = importlib.import_module(ADDON + ".core.ca_import")
    arm_data = bpy.data.armatures.new("check_skirt_rig")
    arm = bpy.data.objects.new("check_skirt_rig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones
    def bone(n, head, tail, parent=None):
        b = eb.new(n); b.head, b.tail = head, tail
        if parent:
            b.parent = eb[parent]
        return b
    bone("root", (0, 0, 0.9), (0, 0, 1.0))
    bone("pelvis", (0, 0, 1.0), (0, 0, 1.1), "root")
    bone("upperleg_left", (0.1, 0, 0.95), (0.1, 0, 0.5), "pelvis")
    bone("upperleg_right", (-0.1, 0, 0.95), (-0.1, 0, 0.5), "pelvis")
    bone("skirt_front_0", (0, -0.2, 1.0), (0, -0.2, 0.8), "pelvis")
    bone("skirt_front_left_0", (0.12, -0.16, 1.0), (0.12, -0.16, 0.8), "pelvis")
    bone("skirt_front_right_0", (-0.12, -0.16, 1.0), (-0.12, -0.16, 0.8), "pelvis")
    bone("skirt_back_0", (0, 0.2, 1.0), (0, 0.2, 0.8), "pelvis")
    bpy.ops.object.mode_set(mode="OBJECT")
    p.target_armature = arm

    def tube(nm, r, seg, rings):
        import bmesh
        me = bpy.data.meshes.new(nm)
        bm = bmesh.new()
        vs = [[bm.verts.new((r * math.sin(2 * math.pi * j / seg), -r * math.cos(2 * math.pi * j / seg), 1.0 - 0.45 * i / (rings - 1)))
               for j in range(seg)] for i in range(rings)]
        for i in range(rings - 1):
            for j in range(seg):
                bm.faces.new((vs[i][j], vs[i][(j + 1) % seg], vs[i + 1][(j + 1) % seg], vs[i + 1][j]))
        bm.normal_update(); bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new(nm, me)
        bpy.context.scene.collection.objects.link(ob)
        bpy.context.view_layer.update()
        return ob

    ca = tube("check_ca_kilt", 0.20, 48, 10)
    ca[ci.REF] = True; ca[ci.SLOT] = "Armor"
    ca.parent = arm
    for v in ca.data.vertices:                  # angle 0 = front (-y), growing towards +x (the left)
        a = math.degrees(math.atan2(v.co.x, -v.co.y))
        n = ("skirt_front_0" if abs(a) < 25 else "skirt_front_left_0" if 25 <= a < 75 else
             "skirt_front_right_0" if -75 < a <= -25 else "upperleg_left" if 75 <= a < 135 else
             "upperleg_right" if -135 < a <= -75 else "skirt_back_0")
        (ca.vertex_groups.get(n) or ca.vertex_groups.new(name=n)).add([v.index], 1.0, "REPLACE")

    def run(cloth):
        k = tube("check_kilt", 0.215, 64, 14)
        p.ca_weights_cloth = cloth
        select_only([k])
        r = bpy.ops.tw_bridge.weights_from_ca()
        names = [b.name for b in arm.data.bones]
        W = ci.bone_weights(k, names)
        e = np.array([tuple(x.vertices) for x in k.data.edges])
        jump = float(np.abs(W[e[:, 0]] - W[e[:, 1]]).sum(1).max())
        flaps = float(W[:, [names.index(n) for n in ("skirt_front_left_0", "skirt_front_right_0")]].sum(1).max())
        per = [len(v.groups) for v in k.data.vertices]
        return r, W, jump, flaps, per, names

    r0, W0, jump0, flaps0, _, names = run(False)
    r1, W1, jump1, flaps1, per1, _ = run(True)
    problems = []
    if r0 != {"FINISHED"} or r1 != {"FINISHED"}:
        problems.append(f"operator returned {r0} / {r1}")
    if flaps0 < 0.5:
        problems.append(f"the made-up kilt took no side-flap weight without the tick ({flaps0:.2f})")
    if flaps1 > 1e-4:
        problems.append(f"side-flap weight left with the tick: {flaps1:.3f}")
    if max(per1) > 4 or np.abs(W1.sum(1) - 1).max() > 0.01:
        problems.append(f"weights not 4 bones summing to 1 (up to {max(per1)} bones, sums off by {np.abs(W1.sum(1) - 1).max():.3f})")
    if W1[:, names.index("skirt_front_0")].max() < 0.5 or W1[:, names.index("skirt_back_0")].max() < 0.5:
        problems.append("the skirt bones were lost")
    if not jump1 < jump0 * 0.75:
        problems.append(f"weights not smoother: biggest jump between neighbours {jump1:.2f} with the tick, {jump0:.2f} without")
    log("PASS" if not problems else "FAIL", name,
        f"side-flap weight {flaps0:.2f} without the tick, {flaps1:.3f} with it; biggest weight jump between neighbouring "
        f"vertices {jump0:.2f} -> {jump1:.2f}; up to {max(per1)} bones per vertex" + (f"; problems: {problems}" if problems else ""))


@check("13 a character in parts (TW Slot and Version, Export Pharaoh Unit as Parts, Start from CA Model)")
def c_parts(name):
    """Added by a separate AI (v0.5.7). Your unit's mesh as Body version 1 and a copy as Body version 2, a box on the
    head as Helm 1, exported as parts; then the export imported back as a starting mesh, its CA-style textures (Pharaoh
    texture nodes) exported again unchanged."""
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    import filecmp
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    unit = [o for o in tobjs if o.type == "MESH" and o.vertex_groups]
    if not unit:
        return log("SKIP", name, "the glTF has no skinned mesh")
    p.target_armature = tgt
    ci = importlib.import_module(ADDON + ".core.ca_import")
    b1 = unit[0]
    b2 = b1.copy(); b2.data = b1.data.copy(); bpy.context.scene.collection.objects.link(b2); b2.name = "check_body_2"
    bpy.ops.mesh.primitive_cube_add(size=0.12, location=tuple(tgt.matrix_world @ tgt.data.bones["head"].head_local))
    helm = bpy.context.active_object; helm.name = "check_helm"
    helm.data.materials.append(b1.active_material)
    hg = helm.vertex_groups.new(name="head"); hg.add(list(range(len(helm.data.vertices))), 1.0, "REPLACE")
    helm.parent = tgt; md = helm.modifiers.new("Armature", "ARMATURE"); md.object = tgt
    for o in [o for o in tobjs if o.type == "MESH" and o is not b1]:
        bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    for o, (sl, ver) in ((b1, ("Body", "1")), (b2, ("Body", "2")), (helm, ("Helm", "1"))):
        o.tw_part.slot, o.tw_part.version = sl, ver
    folder = OUT / "check_parts"
    p.output_dir, p.export_name, p.texture_size, p.export_part = str(folder), "check_parts", "512", "PARTS"
    select_only([b1, b2, helm], b1)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    tex = folder / "textures"
    problems = []
    man = json.loads((tex / "check_parts_parts.json").read_text()) if (tex / "check_parts_parts.json").exists() else {}
    got = sorted((m["slot"], m["version"]) for m in man.get("models", []))
    if r != {"FINISHED"} or got != [("Body", "1"), ("Body", "2"), ("Helm", "1")]:
        problems.append(f"export {r}, parts {got}")
    if not (tex / "check_parts_standin.rigid_model_v2").exists():
        problems.append("no far-away stand-in")
    rm = importlib.import_module(ADDON + ".core.rmv2")
    for m in man.get("models", []):
        try:
            rm.read((tex / m["file"]).read_bytes())
        except Exception as exc:
            problems.append(f"{m['file']} unreadable: {exc}")
    # back in as a starting mesh: editable, slots kept, textures as Pharaoh texture nodes
    for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    objs, notes = ci.import_folder(bpy.context, tex, tgt, editable=True, manifest_name="check_parts_parts.json")
    bpy.context.view_layer.update()
    slots = sorted((o.tw_part.slot, o.get(ci.REF) is None) for o in objs)
    if slots != [("Body", True), ("Body", True), ("Helm", True)]:
        problems.append(f"start import: {slots} {notes[:2]}")
    p.export_name = "check_parts_again"
    select_only(objs, objs[0])
    for o in objs:
        o.tw_part.version = o.name[-1] if o.name[-1].isdigit() else "1"
    r2 = bpy.ops.tw_bridge.export_pharaoh_unit()
    man2 = json.loads((tex / "check_parts_again_parts.json").read_text()) if (tex / "check_parts_again_parts.json").exists() else {}
    same = 0
    for m1 in man.get("models", []):
        for t in m1["textures"]:
            src = tex / t["diffuse"]
            outs = [tex / t2["diffuse"] for m2 in man2.get("models", []) for t2 in m2["textures"]]
            same += any(o.exists() and filecmp.cmp(src, o, shallow=False) for o in outs)
    if r2 != {"FINISHED"} or not same:
        problems.append(f"second export {r2}: unchanged textures copied as they are: {same}")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; parts {', '.join(f'{a} {b}' for a, b in got)}; stand-in written; imported back as a "
        f"starting mesh with slots kept; {same} texture(s) copied byte for byte on the second export"
        + (f"; problems: {problems[:3]}" if problems else ""))


@check("14 the Pharaoh look (Set Up Faction Paint, Faction Preview, Bake Normals, Looks Like CA?)")
def c_look(name):
    """Added by a separate AI (v0.5.8). A plain white sphere: the report must call it too bright, flat and without
    faction colour; faction paint gives it a mask; the preview must not change what is exported; normals baked from a
    bumpy copy must give it surface detail, which the report then sees."""
    import filecmp
    import numpy as np
    p = fresh()
    look = importlib.import_module(ADDON + ".core.look")
    import bmesh

    def sphere(nm, seg, rings):
        me = bpy.data.meshes.new(nm)
        bm = bmesh.new()
        bm.loops.layers.uv.new("UVMap")
        bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=0.3, calc_uvs=True)
        bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new(nm, me)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = (0, 0, 1)
        bpy.context.view_layer.update()
        return ob
    low = sphere("check_look", 32, 16)
    m = bpy.data.materials.new("check_look_mat"); m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.9, 0.9, 0.9, 1)
    low.data.materials.append(m)
    p.texture_size = "512"
    select_only([low], low)
    t0 = time.time()
    problems = []
    bpy.ops.tw_bridge.look_report()
    first = bpy.data.texts["TW Look Report"].as_string()
    for want in ("brighter than CA", "flat", "no faction colour"):
        if want not in first:
            problems.append(f"the report on a white, flat sphere did not say '{want}'")
    look.setup_faction_paint(low, 512)
    mask = next((n for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.name == "TW Mask"), None)
    if mask is None or mask.image is None:
        problems.append("Set Up Faction Paint made no TW Mask")
    else:
        px = np.zeros((512, 512, 4), np.float32); px[..., 3] = 1; px[200:300, :, 0] = 1      # a red band
        mask.image.pixels.foreach_set(px.ravel())
    folder = OUT / "check_look"
    p.output_dir, p.export_name = str(folder / "a"), "check_look"
    bpy.ops.tw_bridge.export_pharaoh_textures()
    look.set_preview(low, True)
    p.output_dir = str(folder / "b")
    bpy.ops.tw_bridge.export_pharaoh_textures()
    same = all(filecmp.cmp(folder / "a" / "textures" / f"check_look_{k}.dds", folder / "b" / "textures" / f"check_look_{k}.dds",
                           shallow=False) for k in ("diffuse", "specular", "normal", "mask"))
    if not same:
        problems.append("the faction preview changed the exported textures")
    look.set_preview(low, False)
    high = sphere("check_look_detail", 96, 48)
    tex = bpy.data.textures.new("check_bumps", "CLOUDS"); tex.noise_scale = 0.05
    d = high.modifiers.new("d", "DISPLACE"); d.texture = tex; d.strength = 0.01
    select_only([high, low], low)
    r = bpy.ops.tw_bridge.bake_normals()
    bpy.data.objects.remove(high)
    bpy.context.view_layer.update()
    select_only([low], low)
    bpy.ops.tw_bridge.look_report()
    after = bpy.data.texts["TW Look Report"].as_string()
    if r != {"FINISHED"} or "flat" in after:
        problems.append(f"after Bake Normals ({r}) the report still calls it flat")
    tilt = next((l.strip() for l in after.splitlines() if "normal detail" in l), "?")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; report on a white flat sphere flags brightness, flatness and no faction colour; "
        f"mask painted; preview leaves the export byte for byte the same; baked: {tilt}"
        + (f"; problems: {problems}" if problems else ""))


@check("15 far-away stand-in built from the parts (with a weapon on be_prop_1)")
def c_standin(name):
    """Added by a separate AI (v0.5.9). Your unit's mesh exported as a whole soldier with a reference 'weapon' (a box on
    be_prop_1): the stand-in must be one part per level (4 at 500 m, 5 at 10,000 m), a few hundred triangles, every
    vertex on one bone, the weapon on be_prop_1, and its own baked textures, not one flat colour."""
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    import numpy as np
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    unit = [o for o in tobjs if o.type == "MESH" and o.vertex_groups]
    if not unit:
        return log("SKIP", name, "the glTF has no skinned mesh")
    p.target_armature = tgt
    ci = importlib.import_module(ADDON + ".core.ca_import")
    rm = importlib.import_module(ADDON + ".core.rmv2")
    import bmesh
    me = bpy.data.meshes.new("check_weapon")
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= 0.8; v.co.y *= 0.04; v.co.z *= 0.06
    bm.loops.layers.uv.new("UVMap"); bm.to_mesh(me); bm.free()
    weapon = bpy.data.objects.new("check_weapon", me)
    bpy.context.scene.collection.objects.link(weapon)
    wm = bpy.data.materials.new("check_weapon_mat"); wm.use_nodes = True
    next(n for n in wm.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (0.8, 0.1, 0.05, 1)
    me.materials.append(wm)
    weapon[ci.REF] = True; weapon[ci.ATTACH] = "be_prop_1"; weapon[ci.SLOT] = "weapon_2"
    bpy.context.view_layer.update()
    folder = OUT / "check_standin"
    p.output_dir, p.export_name, p.texture_size, p.export_part, p.standin_kind = str(folder), "check_far", "512", "WHOLE", "SHAPES"
    select_only(unit, unit[0])
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    tex = folder / "textures"
    problems = []
    path = tex / "check_far_standin.rigid_model_v2"
    if r != {"FINISHED"} or not path.exists():
        return log("FAIL", name, f"export {r}, no stand-in")
    m = rm.read(path.read_bytes())
    table = json.loads((Path(importlib.import_module(ADDON).__file__).parent / "profiles" / "skeletons" /
                        "pharaoh_bone_tables.json").read_text())[m.skeleton]
    levels = [(l.level, len(l.parts), sum(len(q.indices) // 3 for q in l.parts)) for l in m.lods]
    if [x[0] for x in levels] != [4, 5] or any(x[1] != 1 for x in levels) or levels[0][2] > 400:
        problems.append(f"levels {levels}")
    v = m.lods[0].parts[0].vertices
    if (v["weight"][:, 1:] > 0).any():
        problems.append("vertices on more than one bone")
    bones = {table[b] for b in v["bone"][:, 0]}
    if "be_prop_1" not in bones:
        problems.append("no weapon on be_prop_1")
    for k in ("diffuse", "specular", "normal", "mask"):
        if not (tex / f"check_far_standin_{k}.dds").exists():
            problems.append(f"no check_far_standin_{k}.dds")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; levels {', '.join(f'{a}: {c} triangles' for a, b, c in levels)}; one bone per vertex; "
        f"bones {len(bones)} incl. be_prop_1; its own textures" + (f"; problems: {problems}" if problems else ""))


@check("16 Pharaoh animation files")
def c_pharaoh_anim(name):
    """Added by a separate AI (v0.6.0). A retargeted clip written as the game's own .anim, read back and replayed on
    the rig: every bone must land where the Blender action put it."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    select_only([tgt], tgt)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_anim()
    folder = OUT / "anims" / "pharaoh"
    files = sorted(folder.glob("*.anim"), key=lambda f: f.stat().st_mtime)
    if r != {"FINISHED"} or not files:
        return log("FAIL", name, f"export returned {r}, no .anim in {folder}")
    clip = ae.read_anim(files[-1].read_bytes())
    listed = json.loads((folder / "clips.json").read_text())["clips"]
    f0 = int(act.frame_range[0])
    n = len(clip["frames"])
    want = {}
    for k in range(0, n, max(1, n // 8)):
        bpy.context.scene.frame_set(f0 + k)
        want[k] = {b.name: (tgt.matrix_world @ b.matrix).copy() for b in tgt.pose.bones}
    back = ae.apply_clip(bpy.context, tgt, clip, "check_read_back")
    in_clip = {n for n, _p in clip["bones"]}
    skirt_panel = set(getattr(ae, "SKIRT_PANEL", ()))   # v0.7.0: the kilt rule writes these on export, on purpose
    skirt_panel |= set(getattr(ae, "CAPE_BONES", ())) | set(getattr(ae, "PAD_BONES", ()))   # D5: so does the cape rule
    for b in tgt.data.bones:                            # ...which moves the bones that hang from them too
        if b.name in skirt_panel:
            skirt_panel |= {c.name for c in b.children_recursive}   # (name, parent) pairs; fixed 8 Dec 2026, it compared no bones before
    cm = deg = 0.0
    compared = 0
    for k, mats in want.items():
        bpy.context.scene.frame_set(int(back.frame_range[0]) + k)
        for b in tgt.pose.bones:
            if b.name not in mats or b.name not in in_clip or b.name in skirt_panel:
                continue
            compared += 1
            m = tgt.matrix_world @ b.matrix
            cm = max(cm, (m.translation - mats[b.name].translation).length * 100)
            a = m.to_quaternion().rotation_difference(mats[b.name].to_quaternion()).angle
            deg = max(deg, math.degrees(min(a, 2 * math.pi - a)))
    entry = next((c for c in listed if c["file"] == files[-1].name), None)
    ok = clip["skeleton"] == "humanoid01" and len(clip["bones"]) == 72 and cm < 0.1 and deg < 0.1 and entry is not None \
        and compared > 0
    log("PASS" if ok else "FAIL", name,
        f"{time.time() - t0:.1f}s; {files[-1].name}: {clip['skeleton']}, {len(clip['bones'])} bones, {n} frames at "
        f"{clip['fps']:.0f} FPS; read back and replayed ({compared} bone poses compared): within {cm:.3f} cm and {deg:.3f} deg; "
        + (f"clips.json lists it ({entry['seconds']} s, {entry['speed']} m/s, role '{entry['role'] or 'none'}')" if entry else "not in clips.json"))


@check("17 attack timing (Mark Impact Here)")
def c_attack_timing(name):
    """Added by a separate AI (v0.6.1). A clip named as an attack: the impact marked on it lands in clips.json for the
    unit editor, and its travel is taken off so it ends where it started (as CA's attacks do)."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    act.name = "check_attack_TW"
    f0 = int(act.frame_range[0])
    bpy.context.scene.frame_set(f0 + 10)
    select_only([tgt], tgt)
    r1 = bpy.ops.tw_bridge.mark_impact()
    r2 = bpy.ops.tw_bridge.export_pharaoh_anim()
    folder = OUT / "anims" / "pharaoh"
    entry = next((c for c in json.loads((folder / "clips.json").read_text())["clips"] if c["file"] == "check_attack.anim"), None)
    clip = ae.read_anim((folder / "check_attack.anim").read_bytes()) if (folder / "check_attack.anim").exists() else None
    problems = []
    if r1 != {"FINISHED"} or r2 != {"FINISHED"} or entry is None or clip is None:
        return log("FAIL", name, f"mark {r1}, export {r2}, in clips.json: {entry is not None}")
    if entry.get("role") != "attack":
        problems.append(f"role {entry.get('role')}")
    if abs((entry.get("impact") or -1) - 0.5) > 1e-3 or entry.get("impact_how") != "marked":
        problems.append(f"impact {entry.get('impact')} ({entry.get('impact_how')}), marked at 0.50 s")
    r0, rn = clip["frames"][0][0][0], clip["frames"][-1][0][0]
    gap = math.hypot(rn[0] - r0[0], rn[2] - r0[2])
    if gap > 0.01:
        problems.append(f"root ends {gap:.3f} m from its start")
    log("PASS" if not problems else "FAIL", name,
        f"impact at {entry.get('impact')} s ({entry.get('impact_how')}); the walk's {entry.get('returned_m', 0)} m of travel taken "
        f"off, root ends {gap * 100:.1f} cm from its start" + (f"; problems: {problems}" if problems else ""))


@check("18 kilt clears the legs")
def c_kilt(name):
    """Added by a separate AI (v0.7.0, roadmap D4). An exported clip turns the kilt's back panel just clear of the
    legs: applying the rule again to what was written changes nothing, and a panel the action keys itself is kept."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    sc = importlib.import_module(ADDON + ".core.skirt_clear")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"
    t0 = time.time()
    info = ae.export_action(bpy.context, tgt, act, folder / "check_kilt_walk.anim")
    secs = time.time() - t0
    clip = ae.read_anim((folder / "check_kilt_walk.anim").read_bytes())
    frames = [list(f) for f in clip["frames"]]
    again = [list(f) for f in clip["frames"]]
    sc.skirt_clear(clip["bones"], again, ae.skeletons()["bind"])
    names = [n for n, _p in clip["bones"]]
    drift = 0.0
    for f0, f1 in zip(frames, again):
        for n in ae.SKIRT_PANEL:
            i = names.index(n)
            a, b = f0[i][1], f1[i][1]
            dot = abs(sum(x * y for x, y in zip(a, b))) / max(1e-9, math.sqrt(sum(x * x for x in a) * sum(y * y for y in b)))
            drift = max(drift, math.degrees(2 * math.acos(min(1.0, dot))))
    # a panel keyed by hand is written as keyed
    pb = tgt.pose.bones.get("skirt_back_0")
    kept = None
    if pb is not None:
        pb.rotation_mode = "QUATERNION"
        f0 = int(act.frame_range[0])
        bpy.context.scene.frame_set(f0)
        pb.rotation_quaternion = (0.966, 0.259, 0.0, 0.0)     # 30 degrees
        pb.keyframe_insert("rotation_quaternion", frame=f0)
        info2 = ae.export_action(bpy.context, tgt, act, folder / "check_kilt_keyed.anim")
        kept = "skirt_back_0" not in info2.get("skirt", {})
    turned = info.get("skirt", {})
    ok = drift < 1.5 and kept is not False and secs < 30
    log("PASS" if ok else "FAIL", name,
        f"{secs:.1f}s; largest turn {', '.join(f'{k} {v:.0f} deg' for k, v in turned.items()) or 'none'}; "
        f"rule applied again moves the panel by at most {drift:.2f} deg; a hand-keyed panel is "
        f"{'kept' if kept else 'not kept' if kept is False else 'not tested (no skirt_back_0 on this rig)'}")


@check("19 built-in Pharaoh rig")
def c_builtin_rig(name):
    """Added by a separate AI (v0.7.0, roadmap A2). The rig the add-on builds itself matches the AssetEditor rig bone
    for bone, and retargeting with no Target Rig set uses it."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    rig = importlib.import_module(ADDON + ".core.tw_rig")
    p = fresh()
    built = rig.build_rig(bpy.context)
    problems, worst_mm, worst_deg = [], 0.0, 0.0
    if TW_RIG_GLTF and Path(TW_RIG_GLTF).exists():
        ref = arm_of(import_any(TW_RIG_GLTF))
        for b in ref.data.bones:
            mine = built.data.bones.get(b.name)
            if mine is None:
                problems.append(f"no bone {b.name}"); continue
            m, r = built.matrix_world @ mine.matrix_local, ref.matrix_world @ b.matrix_local
            worst_mm = max(worst_mm, (m.translation - r.translation).length * 1000)
            ang = m.to_quaternion().rotation_difference(r.to_quaternion()).angle
            worst_deg = max(worst_deg, math.degrees(min(ang, 2 * math.pi - ang)))
        bpy.data.objects.remove(ref, do_unlink=True)
    retarget = "not tested (needs MIXAMO_FBX)"
    if need(MIXAMO_FBX):
        src = arm_of(import_any(MIXAMO_FBX))
        bpy.data.objects.remove(built, do_unlink=True)
        p.source_armature, p.target_armature = src, None
        r = bpy.ops.tw_bridge.retarget_anim()
        used = p.target_armature
        ok_r = r == {"FINISHED"} and used is not None and used.animation_data and used.animation_data.action
        retarget = f"retarget with no Target Rig set: {'used ' + used.name if ok_r else 'failed'}"
        if not ok_r:
            problems.append("retarget without a Target Rig failed")
    ok = not problems and worst_mm < 0.01 and worst_deg < 0.01
    log("PASS" if ok else "FAIL", name,
        f"75 bones; against your TW_RIG_GLTF: within {worst_mm:.4f} mm and {worst_deg:.4f} deg; {retarget}"
        + (f"; problems: {problems[:3]}" if problems else ""))


# ----------------------------------------------------------------------------- check 20 (added by a separate AI, D7)
_UE_PARTS = {"Shoulder": "clavicle", "Arm": "upperarm", "ForeArm": "lowerarm", "Hand": "hand", "UpLeg": "thigh",
             "Leg": "calf", "Foot": "foot", "ToeBase": "ball"}


def _ue_name(base):
    """Mixamo part name -> the Unreal mannequin's name for it (None for end bones)."""
    simple = {"Hips": "pelvis", "Spine": "spine_01", "Spine1": "spine_02", "Spine2": "spine_03", "Neck": "neck_01", "Head": "head"}
    if base in simple:
        return simple[base]
    for full, s_ in (("Left", "l"), ("Right", "r")):
        if base.startswith(full):
            r = base[len(full):]
            if r in _UE_PARTS:
                return f"{_UE_PARTS[r]}_{s_}"
            mm = __import__("re").match(r"Hand(Thumb|Index|Middle|Ring|Pinky)([123])$", r)
            if mm:
                return f"{mm.group(1).lower()}_0{mm.group(2)}_{s_}"
    return None


def _rigify_truth():
    gt = {"Hips": "spine", "Spine": "spine.001", "Spine1": "spine.002", "Spine2": "spine.003", "Neck": "spine.004", "Head": "spine.006"}
    for full, S in (("Left", "L"), ("Right", "R")):
        for k, v in {"Shoulder": "shoulder", "Arm": "upper_arm", "ForeArm": "forearm", "Hand": "hand", "UpLeg": "thigh",
                     "Leg": "shin", "Foot": "foot", "ToeBase": "toe"}.items():
            gt[full + k] = f"{v}.{S}"
        for f in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
            for i in (1, 2, 3):
                gt[f"{full}Hand{f}{i}"] = f"{'thumb' if f == 'Thumb' else 'f_' + f.lower()}.0{i}.{S}"
    return gt


def _auto_map(src, tgt):
    """The add-on's own bone match for this rig: (profile, source bone -> TW bone)."""
    pl = importlib.import_module(ADDON + ".core.profile_loader")
    bm = importlib.import_module(ADDON + ".core.bone_matcher")
    prof = bm.profile_for_source(src, pl.load_skeleton_profile(""))
    return prof, pl.resolve_bone_map([b.name for b in src.data.bones], [b.name for b in tgt.data.bones], prof)


def _limb_worst(src, tgt, m, src_frames, tgt_frames):
    """Worst angle between matching limbs (game-skeleton limbs) over paired source / TW frames."""
    worst = 0.0
    pairs = game_limbs(tgt, m)
    for sf, tf in zip(src_frames, tgt_frames):
        bpy.context.scene.frame_set(int(sf), subframe=sf - int(sf))
        sh = {n: (src.matrix_world @ src.pose.bones[n].head).copy() for n in m}
        bpy.context.scene.frame_set(tf)
        for s_, c in pairs:
            ds = sh[c] - sh[s_]
            dt = (tgt.matrix_world @ tgt.pose.bones[m[c]].head) - (tgt.matrix_world @ tgt.pose.bones[m[s_]].head)
            if ds.length > 1e-5 and dt.length > 1e-5:
                worst = max(worst, math.degrees(ds.angle(dt)))
    return worst


@check("20 other animation sources")
def c_other_sources(name):
    """Added by a separate AI (D7). Rigs that don't use Mixamo's bone names: the add-on must recognise their bones
    by itself, align, move the skin and retarget them, and give the same result as the Mixamo original.
    (a) the Mixamo character renamed the Unreal way and turned 90 deg, (b) its walk written to .bvh and batch
    retargeted, (c) Blender's own Rigify human metarig (if the Rigify add-on is there) with a posed arm and leg."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if BONE_MAP_JSON:
        return log("SKIP", name, "uses the built-in map (BONE_MAP_JSON is set)")
    # reference: the Mixamo walk as it is
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    tact = tgt.animation_data.action
    t0f, t1f = (int(x) for x in tact.frame_range)
    key_bones = [b.name for b in tgt.pose.bones if b.name in set(bone_map(src, tgt).values())]
    ref = {}
    for f in range(t0f, t1f + 1):
        bpy.context.scene.frame_set(f)
        ref[f - t0f] = {n: (tgt.matrix_world @ tgt.pose.bones[n].matrix).to_quaternion() for n in key_bones}

    # (a) the same character with Unreal names, turned 90 deg
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    objs = import_any(MIXAMO_FBX)
    src = arm_of(objs)
    src_fps = bpy.context.scene.render.fps   # the clip's own rate (retargeting switches the scene to the game's)
    truth = {}
    for b in list(src.data.bones):
        base = b.name.split(":")[-1]
        new = _ue_name(base) or ("end_" + base.lower())
        b.name = new   # Blender renames the vertex groups and the action's channels with it
        if _ue_name(base):
            truth[base] = b.name
    src.rotation_euler.z += math.radians(90)
    bpy.context.view_layer.update()
    prof, m = _auto_map(src, tgt)
    match = getattr(prof, "match", None)
    right = sum(1 for k, v in truth.items() if (match.slots.get(k) if match else None) == v)
    p.source_armature, p.target_armature = src, tgt
    r1 = bpy.ops.tw_bridge.auto_align()
    r2 = bpy.ops.tw_bridge.retarget_anim()
    sact, tact = src.animation_data.action, tgt.animation_data.action
    s0, s1 = sact.frame_range
    k_end = int(tact.frame_range[1] - tact.frame_range[0])
    ks = sorted(set(range(0, k_end + 1, max(1, k_end // 10))) | {k_end})
    limb = _limb_worst(src, tgt, m, [s0 + (s1 - s0) * k / k_end for k in ks], [int(tact.frame_range[0]) + k for k in ks])
    vs = 0.0
    for k in range(k_end + 1):
        bpy.context.scene.frame_set(int(tact.frame_range[0]) + k)
        for n in key_bones:
            if k in ref:
                a = (tgt.matrix_world @ tgt.pose.bones[n].matrix).to_quaternion().rotation_difference(ref[k][n]).angle
                vs = max(vs, math.degrees(min(a, 2 * math.pi - a)))
    status = importlib.import_module(ADDON + ".core.bone_matcher").describe(src, prof)[0] if prof else "?"
    # its skin moves over too (vertex groups carry the Unreal names)
    meshes = [o for o in objs if o.type == "MESH" and o.parent is src]
    skin = "no skinned mesh"
    skin_ok = True
    if meshes:
        mesh = max(meshes, key=lambda o: len(o.data.vertices))
        tgt.animation_data.action = None
        src.animation_data.action = None
        for pb in list(src.pose.bones) + list(tgt.pose.bones):
            pb.matrix_basis.identity()
        bpy.context.view_layer.update()
        h0 = height(mesh)
        select_only([mesh])
        r3 = bpy.ops.tw_bridge.transfer_skin()
        stray = [g.name for g in mesh.vertex_groups if g.name not in tgt.data.bones]
        h1 = height(mesh)
        skin_ok = r3 == {"FINISHED"} and not stray and abs(h1 / h0 - 1) < 0.1
        skin = f"skin moved ({len(stray)} stray groups, height {h0:.2f} -> {h1:.2f} m)"
    ok = r1 == r2 == {"FINISHED"} and right >= 0.95 * len(truth) and match is not None and not match.ask_user \
        and limb < 2 and vs < 0.5 and skin_ok and len(m) >= 40
    log("PASS" if ok else "FAIL", name + " (Unreal names)",
        f"'{status}': {right}/{len(truth)} bones found right, {'asked the user' if match and match.ask_user else 'no question'}; "
        f"limbs within {limb:.2f} deg of the source; the TW result within {vs:.3f} deg of the Mixamo original's; {skin}")

    # (b) its walk written to .bvh, then Batch Retarget on the folder
    folder = OUT / "check_bvh_clips"
    folder.mkdir(parents=True, exist_ok=True)
    for f in folder.glob("*.bvh"):
        f.unlink()
    src.animation_data.action = sact
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = int(s0), int(s1)
    sc.render.fps, sc.render.fps_base = src_fps, 1.0   # the .bvh keeps the clip's own speed
    select_only([src], src)
    try:
        bpy.ops.export_anim.bvh(filepath=str(folder / "walk_unreal_names.bvh"), frame_start=int(s0), frame_end=int(s1))
    except (AttributeError, RuntimeError) as exc:
        log("SKIP", name + " (BVH)", f"Blender's BVH exporter isn't available: {exc}")
    else:
        p = fresh()
        tgt = arm_of(import_any(TW_RIG_GLTF))
        p.target_armature = tgt
        p.batch_input_dir = str(folder)
        bout = OUT / "check_bvh_out"
        p.output_dir = str(bout)
        select_only([tgt])
        r = bpy.ops.tw_bridge.batch_retarget()
        rep = json.loads((bout / "anims" / "batch_report.json").read_text())
        c = rep[0] if rep else {}
        ok = r == {"FINISHED"} and c.get("status") == "OK" and abs(c.get("frames", 0) - (k_end + 1)) <= 1 \
            and "automatically" in c.get("bones", "") and (GAME != "PHARAOH" or c.get("anim"))
        log("PASS" if ok else "FAIL", name + " (BVH batch)",
            f"{c.get('clip')}: {c.get('status')} {c.get('reason', '')}, {c.get('frames')} frames (the FBX gave {k_end + 1}); "
            f"'{c.get('bones')}'" + ("; .anim written" if c.get("anim") else ""))

    # (c) Blender's Rigify human metarig, an arm and a leg posed
    rigify_was_on = addon_utils.check("rigify")[1]
    if not rigify_was_on:
        try:
            addon_utils.enable("rigify", default_set=True)   # switched off again below
        except Exception:
            pass
    if not addon_utils.check("rigify")[1]:
        return log("SKIP", name + " (Rigify)", "the Rigify add-on isn't available")
    try:
        _rigify_part(name)
    finally:
        if not rigify_was_on:
            addon_utils.disable("rigify", default_set=True)


def _rigify_part(name):
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    before = set(bpy.data.objects)
    bpy.ops.object.armature_human_metarig_add()
    src = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
    bpy.ops.object.mode_set(mode="OBJECT")
    truth = _rigify_truth()
    prof, m = _auto_map(src, tgt)
    match = getattr(prof, "match", None)
    right = sum(1 for k, v in truth.items() if (match.slots.get(k) if match else None) == v)
    src.animation_data_create()
    src.animation_data.action = bpy.data.actions.new("check_rigify_pose")
    pose = {"upper_arm.L": (40, 0, 0), "forearm.L": (0, 0, 35), "upper_arm.R": (-30, 0, 10), "thigh.R": (35, 0, 0),
            "shin.R": (-50, 0, 0), "spine.003": (8, 0, 0), "spine.004": (0, 15, 0)}
    for f, amount in ((1, 0.0), (11, 1.0), (21, 0.5)):
        for bn, (x, y, z) in pose.items():
            pb = src.pose.bones[bn]
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = (math.radians(x * amount), math.radians(y * amount), math.radians(z * amount))
            pb.keyframe_insert("rotation_euler", frame=f)
    bpy.context.scene.render.fps = 30
    p.source_armature, p.target_armature = src, tgt
    r1 = bpy.ops.tw_bridge.auto_align()
    r2 = bpy.ops.tw_bridge.retarget_anim()
    tact = tgt.animation_data.action
    k_end = int(tact.frame_range[1] - tact.frame_range[0])
    ks = list(range(k_end + 1))
    limb = _limb_worst(src, tgt, m, [1 + 20 * k / k_end for k in ks], [int(tact.frame_range[0]) + k for k in ks])
    status = importlib.import_module(ADDON + ".core.bone_matcher").describe(src, prof)[0] if prof else "?"
    ok = r1 == r2 == {"FINISHED"} and right >= 0.95 * len(truth) and match is not None and not match.ask_user and limb < 2
    log("PASS" if ok else "FAIL", name + " (Rigify)",
        f"'{status}': {right}/{len(truth)} bones found right, {'asked the user' if match and match.ask_user else 'no question'}; "
        f"posed arm, leg, chest and neck: limbs within {limb:.2f} deg of the metarig's")


@check("22 weapon grips (spear, axe, two-handed)")
def c_weapon_grips(name):
    """Added by a separate AI (D1). (a) Your Mixamo clip baked with each new Weapon choice: the weapon's shaft runs
    through the right fist in every frame, and within 5 cm of the middle of the unit's right-hand fingers if its mesh
    has them (0.9 cm in Mixamo's sword clips on CA's Leopard Guard body; 3.4 cm in a walk, whose hand is open). (b) With
    CA_ANIMS_DIR: CA's own carry clips run through the grips give back CA's weapon bone (two-handed: within 1 cm and
    1.5 deg, the left fist on the shaft; one-handed: within 0.5 cm and 1 deg). (c) Made-up poses: a two-handed hold is
    aimed through both fists, also held the other way round; a left hand away from the shaft is reported; a spear held
    overhand in a blow is turned to point at it."""
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Matrix
    ws = importlib.import_module(ADDON + ".core.weapon_sets")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    rt = importlib.import_module(ADDON + ".core.retargeter")
    prof = importlib.import_module(ADDON + ".core.profile_loader").load_skeleton_profile(BONE_MAP_JSON)
    sets = ("pharaoh_spear_shield", "pharaoh_one_hand_axe", "pharaoh_two_handed_spear", "pharaoh_two_handed_axe")
    missing = [k for k in sets if k not in prof.get("weapon_sets", {})]
    if missing:
        return log("FAIL", name, f"the bone map has no weapon set {', '.join(missing)}")

    def right_prop(set_key):
        return next(pr for pr, r in ws.get_set(prof, set_key)["follow"].items() if r.get("hand") == "hand_right")

    # (a) a Mixamo clip with each new weapon
    if need(MIXAMO_FBX):
        for set_key in sets:
            p = fresh()
            objs = import_any(TW_RIG_GLTF)
            tgt = arm_of(objs)
            src = arm_of(import_any(MIXAMO_FBX))
            if not (src.animation_data and src.animation_data.action):
                return log("SKIP", name, "the Mixamo FBX has no animation")
            p.source_armature, p.target_armature = src, tgt
            p.weapon_set = set_key              # the panel's Weapon choice
            bpy.ops.tw_bridge.auto_align()
            st = rt.retarget_action_to_tw_rig(bpy.context, src, tgt, prof, action_name="check_grip_TW",
                                              tw_fps=20, weapon_set=p.weapon_set)
            act = tgt.animation_data.action
            prop = right_prop(set_key)
            fist = ws.fist_point(prof, set_key, prop)
            mesh = next((o for o in objs if o.type == "MESH" and any(g.name.startswith("finger_") and g.name.endswith(
                tuple(f"right_{i}" for i in range(3))) for g in o.vertex_groups)), None)
            fing = []
            if mesh is not None:
                gi = {g.index for g in mesh.vertex_groups if g.name.startswith("finger_") and "_right_" in g.name}
                fing = [v.index for v in mesh.data.vertices if sum(g.weight for g in v.groups if g.group in gi) > 0.5]
            worst = worst_f = 0.0
            for f in range(int(act.frame_range[0]), int(act.frame_range[1]) + 1):
                bpy.context.scene.frame_set(f)
                m = tgt.pose.bones[prop].matrix
                worst = max(worst, ws.line_cm(m, tgt.pose.bones["hand_right"].matrix @ fist))
                if fing:
                    ev = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
                    c = sum((ev.vertices[i].co for i in fing), Vector()) / len(fing)
                    c = tgt.matrix_world.inverted() @ mesh.matrix_world @ c
                    worst_f = max(worst_f, ws.line_cm(m, c))
                    mesh.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
            ok = worst <= 2.0 and (not fing or worst_f <= 5.0) and act.get("tw_weapon_set") == set_key
            log("PASS" if ok else "FAIL", name, f"{set_key} on the Mixamo clip: {prop}'s shaft at most {worst:.2f} cm from "
                f"the right fist" + (f", {worst_f:.2f} cm from the unit's right-hand fingers" if fing else
                                     " (the unit's mesh has no right-hand finger weights to compare)")
                + (f"; notes: {' '.join(st['hold_notes'])}" if st["hold_notes"] else ""))

    # (b) CA's own carry clips through the grips
    if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir():
        want = {"pharaoh_two_handed_spear": ("hu1_f_sp_stand_01", "hu1_2hsp_sandstorm_walk_01", "hu1_2hsp_sandstorm_run_013"),
                "pharaoh_two_handed_axe": ("hu1_2hh_stand_01", "hu1_2hh_run_01", "hu1_2hax_sandstorm_walk_01"),
                "pharaoh_spear_shield": ("hu1_alt_sp_stand_01", "hu1_adi_dlc_ajax_sps_walk_01"),
                "pharaoh_one_hand_axe": ("hu1_giant_axe_stand_01", "hu1_giant_axe_walk_01")}
        found = {f.stem: f for f in Path(CA_ANIMS_DIR).rglob("*.anim") if any(f.stem in v for v in want.values())}
        fresh()
        tgt = arm_of(import_any(TW_RIG_GLTF))
        tgt.data.pose_position = "POSE"
        up = Vector((0.0, 0.0, 1.0))
        fwd = ws.rig_forward(tgt, up)
        compared = 0
        for set_key, stems in want.items():
            follow, _n = ws.resolve(prof, set_key, tgt)
            rules = ws.hold_rules(prof, set_key, follow)
            prop = right_prop(set_key)
            two = bool(rules.get(prop, {}).get("two_hand"))
            for stem in stems:
                if stem not in found:
                    continue
                clip = ae.read_anim(found[stem].read_bytes())
                act = ae.apply_clip(bpy.context, tgt, clip, "check_ca_" + stem)
                frames, ca = [], []
                for f in range(1, len(clip["frames"]) + 1):
                    bpy.context.scene.frame_set(f)
                    frames.append({b.name: b.matrix.copy() for b in tgt.pose.bones})
                    ca.append(tgt.pose.bones[prop].matrix.copy())
                info = {}
                out, _notes = ws.place_props(frames, {prop: follow[prop]}, rules, 20, up, fwd, "", stem, info)
                cm = max(ws.difference(out[k][prop], ca[k])[0] for k in range(len(frames)))
                dg = max(ws.difference(out[k][prop], ca[k])[1] for k in range(len(frames)))
                extra, ok = "", cm <= 0.5 and dg <= 1.0
                if two:
                    th = rules[prop]["two_hand"]
                    w = info[prop]["weights"]
                    left = max((ws.line_cm(out[k][prop], frames[k][th["other"]] @ th["other_fist"])
                                for k in range(len(frames)) if w and w[k] >= 0.999), default=99.0)
                    ok = cm <= 1.0 and dg <= 1.5 and left <= 1.0 and info[prop]["two_handed"] and not info[prop]["reversed"]
                    extra = f", left fist {left:.2f} cm from the shaft, two hands {min(w) if w else 0:.0%} to {max(w) if w else 0:.0%} of the time"
                compared += 1
                log("PASS" if ok else "FAIL", name, f"CA's {stem} with {set_key}: {prop} within {cm:.2f} cm and {dg:.2f} deg "
                    f"of CA's over {len(frames)} frames{extra}")
                bpy.data.actions.remove(act)
        if not compared:
            log("INFO", name, f"none of CA's reference clips found in {CA_ANIMS_DIR}")
    else:
        log("INFO", name, "CA_ANIMS_DIR not set: CA's clips not compared")

    # (c) made-up poses on the rig's rest pose
    fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    up = Vector((0.0, 0.0, 1.0))
    fwd = ws.rig_forward(tgt, up)
    rest = {b.name: b.matrix_local.copy() for b in tgt.data.bones}
    problems = []
    set_key = "pharaoh_two_handed_spear"
    follow, _n = ws.resolve(prof, set_key, tgt)
    rules = ws.hold_rules(prof, set_key, follow)
    r = rules.get("be_prop_0")
    if not r or not r.get("two_hand"):
        problems.append("no two-hand rule for the two-handed spear on this rig")
    else:
        th = r["two_hand"]
        hand = rest["hand_right"]
        pr = hand @ r["fist"]
        base_tip = ws._tip(hand @ r["base"])
        d = (Matrix.Rotation(math.radians(20), 3, up) @ base_tip).normalized()   # 20 deg off the right hand's own grip
        pl = pr + d * 0.57                                                        # the left fist 57 cm along it
        lrot = rest["hand_left"].to_3x3().to_4x4()
        left = Matrix.Translation(pl - lrot.to_3x3() @ th["other_fist"]) @ lrot
        ahead = fwd if d.dot(fwd) >= 0 else -fwd
        # as CA holds it: the left fist ahead, tip past it; the other way round: the right fist ahead, tip past it
        for label, forward, tip_want, rev in (("as CA holds it", ahead, d, False), ("the other way round", -ahead, -d, True)):
            info = {}
            out, notes = ws.place_props([{"hand_right": hand, "hand_left": left}] * 6, {"be_prop_0": follow["be_prop_0"]},
                                        rules, 20, up, forward, "walk", "made_up", info)
            m = out[0]["be_prop_0"]
            lcm, rcm = ws.line_cm(m, pl), ws.line_cm(m, pr)
            tip_ok = ws._tip(m).dot(tip_want) > 0.99
            if not (lcm < 0.01 and rcm < 0.01 and tip_ok and info["be_prop_0"]["two_handed"]):
                problems.append(f"{label}: fists {rcm:.2f} / {lcm:.2f} cm from the shaft, tip right: {tip_ok}")
            if info["be_prop_0"]["reversed"] != rev or (rev and not notes):
                problems.append(f"{label}: reversed {info['be_prop_0']['reversed']}, notes {notes}")
        far = Matrix.Translation(Vector((0.0, 0.0, -0.5))) @ rest["hand_left"]
        _o, notes = ws.place_props([{"hand_right": hand, "hand_left": far}] * 6, {"be_prop_0": follow["be_prop_0"]},
                                   rules, 20, up, fwd, "walk", "made_up")
        if not any("never reaches" in n for n in notes):
            problems.append(f"a left hand far from the shaft was not reported ({notes})")
    set_key = "pharaoh_spear_shield"
    follow, _n = ws.resolve(prof, set_key, tgt)
    rules = ws.hold_rules(prof, set_key, follow)
    r = rules.get("be_prop_1")
    if not r or not r.get("tip_flip"):
        problems.append("no overhand rule for the spear and shield on this rig")
    else:
        hand = rest["hand_right"]
        pr = hand @ r["fist"]
        tip = ws._tip(hand @ r["base"])
        back = (-fwd * 0.9 - up * 0.4).normalized()            # an overhand thrust: tip back and down
        turn = tip.rotation_difference(back).to_matrix().to_4x4()
        over = Matrix.Translation(pr) @ turn @ Matrix.Translation(-pr) @ hand
        info = {}
        out, notes = ws.place_props([{"hand_right": over}] * 6, {"be_prop_1": follow["be_prop_1"]}, rules, 20, up, fwd,
                                    "attack", "made_up", info)
        t = ws._tip(out[0]["be_prop_1"])
        if not (info["be_prop_1"]["flipped"] and t.dot(fwd) > 0.8 and ws.line_cm(out[0]["be_prop_1"], pr) < 0.01):
            problems.append(f"overhand spear: flipped {info['be_prop_1']['flipped']}, tip forward {t.dot(fwd):+.2f}")
        _o, notes2 = ws.place_props([{"hand_right": hand}] * 6, {"be_prop_1": follow["be_prop_1"]}, rules, 20, up, fwd,
                                    "attack", "made_up")
        if notes2:
            problems.append(f"an ordinary hold was changed: {notes2}")
    log("PASS" if not problems else "FAIL", name, "made-up poses: two-handed spear aimed through both fists (also held the "
        "other way round), a left hand away from it reported, an overhand spear turned toward the blow"
        + (f"; problems: {problems}" if problems else ""))


@check("21 detail levels (per-part switch distances, Check Detail Levels, Smooth Flat Parts)")
def c_detail_levels(name):
    """Added by a separate AI (D11). Your unit's mesh with a helmet (a sphere on the head) and its own weapon (a thin
    rod on be_prop_1), exported as a whole soldier: the model keeps 10/20/30/500 m, the helmet and weapon are cut
    down harder at 10 m (CA's hair and weapons switch at 3/6/14 and 3/5/10 m); the detail check that runs after the
    export passes the whole soldier and writes its picture. Then as parts: the helmet's own model switches at
    CA's hair distances 3/6/14/200 m. Then the unit's mesh shaded flat: the check names it, Smooth Flat Parts (with
    nothing selected) smooths it, and the next export no longer does."""
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    unit = [o for o in tobjs if o.type == "MESH" and o.vertex_groups]
    if not unit:
        return log("SKIP", name, "the glTF has no skinned mesh")
    for o in [o for o in tobjs if o.type == "MESH" and o not in unit]:
        bpy.data.objects.remove(o)
    p.target_armature = tgt
    rm = importlib.import_module(ADDON + ".core.rmv2")
    lc = importlib.import_module(ADDON + ".core.lod_check")
    mat = unit[0].active_material

    def bound(obj, bone):
        if mat is not None:
            obj.data.materials.append(mat)
        if not obj.data.uv_layers:           # a planar projection: one UV per vertex, smooth tangents
            uv = obj.data.uv_layers.new(name="UVMap")
            for lp in obj.data.loops:
                co = obj.data.vertices[lp.vertex_index].co
                uv.data[lp.index].uv = (co.x + 0.5 * co.z, co.y + 0.5 * co.z)
        vg = obj.vertex_groups.new(name=bone)
        vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        obj.parent = tgt
        obj.matrix_parent_inverse = tgt.matrix_world.inverted()
        md = obj.modifiers.new("Armature", "ARMATURE")
        md.object = tgt
        obj.data.shade_smooth()
        return obj
    head = tgt.matrix_world @ tgt.data.bones["head"].head_local
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.13, location=tuple(head + Vector((0, 0, 0.08))))
    helm = bound(bpy.context.active_object, "head")
    helm.name = "check_helm"
    prop_at = tgt.matrix_world @ tgt.data.bones["be_prop_1"].head_local
    seg, rings = 24, 8                         # a rod 0.9 m long, 3 cm thick: 384 triangles
    verts = [(0.015 * math.cos(2 * math.pi * i / seg), 0.015 * math.sin(2 * math.pi * i / seg), 0.9 * k / (rings - 1) - 0.45)
             for k in range(rings) for i in range(seg)]
    faces = [(k * seg + i, k * seg + (i + 1) % seg, (k + 1) * seg + (i + 1) % seg, (k + 1) * seg + i)
             for k in range(rings - 1) for i in range(seg)]
    verts += [(0.0, 0.0, -0.45), (0.0, 0.0, 0.45)]
    bot, top = rings * seg, rings * seg + 1
    faces += [(bot, (i + 1) % seg, i) for i in range(seg)]
    faces += [(top, (rings - 1) * seg + i, (rings - 1) * seg + (i + 1) % seg) for i in range(seg)]
    me = bpy.data.meshes.new("check_weapon_rod")
    me.from_pydata(verts, [], faces)
    weapon = bpy.data.objects.new("check_weapon_rod", me)
    bpy.context.scene.collection.objects.link(weapon)
    weapon.location = tuple(prop_at)
    weapon = bound(weapon, "be_prop_1")
    bpy.context.view_layer.update()
    folder = OUT / "check_detail"
    p.output_dir, p.texture_size, p.standin_kind = str(folder), "512", "CUT"
    tex = folder / "textures"
    problems = []

    def export(stem, mode, objs):
        p.export_name, p.export_part = stem, mode
        select_only(objs, objs[0])
        t = time.time()
        r = bpy.ops.tw_bridge.export_pharaoh_unit()
        if r != {"FINISHED"}:
            problems.append(f"{stem}: export {r}")
        return time.time() - t

    # 1. whole soldier with helmet and weapon
    secs = export("check_lod", "WHOLE", unit + [helm, weapon])
    line = p.detail_check_line
    share = {}
    dists = []
    if (tex / "check_lod.rigid_model_v2").exists():
        m = rm.read((tex / "check_lod.rigid_model_v2").read_bytes())
        dists = [l.distance for l in m.lods]
        for nm in (unit[0].name, helm.name, weapon.name):
            t = [sum(len(x.indices) // 3 for x in l.parts if x.material.name.startswith(nm[:31])) for l in m.lods]
            share[nm] = round(t[1] / max(t[0], 1), 2)
    if dists != [10.0, 20.0, 30.0, 500.0]:
        problems.append(f"whole model distances {dists}")
    if not (share.get(unit[0].name, 0) > 0.45 and share.get(helm.name, 1) < 0.4 and share.get(weapon.name, 1) < 0.25):
        problems.append(f"LOD1 shares {share} (body about 0.55, helmet 0.27, weapon 0.12)")
    kinds = {o.name: importlib.import_module(ADDON + ".core.rmv2_export").part_kind(o) for o in unit + [helm, weapon]}
    if kinds.get(helm.name) != "hair" or kinds.get(weapon.name) != "weapon":
        problems.append(f"kinds {kinds}")
    t = time.time()
    res = lc.run_for_export(bpy.context, tex, "check_lod", "WHOLE", kinds)
    check_secs = time.time() - t
    soldier = next((r for r in res["rows"] if r["whole"]), None)
    keep = [round(x["iou"], 3) for x in soldier["measures"]] if soldier else []
    if res["status"] == "SKIPPED" or soldier is None:
        problems.append(f"check did not run: {res['line']}")
    elif len(keep) != 3 or any(k < w for k, w in zip(keep, lc.WHOLE_MIN)):
        problems.append(f"whole soldier keeps {keep}, wants {lc.WHOLE_MIN}")
    for r in res["rows"]:
        if not r["whole"] and r["kind"] == "body" and not r["flat"] and not r["ok"]:
            problems.append(f"{r['label']}: {[round(x['iou'], 3) for x in r['measures']]}")
    pic = tex / "check_lod_detail_check.png"
    if not pic.exists() or pic.stat().st_size < 10000:
        problems.append("no detail-check picture")
    if not line.startswith("Detail levels:"):
        problems.append(f"report line {line!r}")
    if check_secs > 60:
        problems.append(f"the check took {check_secs:.0f} s")
    # 2. as parts: the helmet's own model at CA's hair distances
    unit[0].tw_part.slot, helm.tw_part.slot = "Body", "Helm"
    export("check_lod_parts", "PARTS", unit + [helm])
    helm_file = tex / "check_lod_parts_helm_1.rigid_model_v2"
    hd = [l.distance for l in rm.read(helm_file.read_bytes()).lods] if helm_file.exists() else []
    if hd != [3.0, 6.0, 14.0, 200.0]:
        problems.append(f"helmet part distances {hd}")
    if "Detail levels:" not in p.detail_check_line or "not checked" in p.detail_check_line:
        problems.append(f"parts check: {p.detail_check_line}")
    unit[0].tw_part.slot = helm.tw_part.slot = "NONE"
    # 3. flat shading named, Smooth Flat Parts, gone
    for o in unit:
        if o.data.has_custom_normals:
            with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o],
                                           selected_editable_objects=[o]):
                bpy.ops.mesh.customdata_custom_splitnormals_clear()
        o.data.shade_flat()
        o.data.update()
    export("check_lod_flat", "WHOLE", unit)
    flat1 = p.detail_check_flat
    if unit[0].name[:31] not in flat1 or "WARN" not in p.detail_check_line:
        problems.append(f"flat shading not named: {p.detail_check_line[:160]}")
    select_only([])
    r = bpy.ops.tw_bridge.smooth_flat_parts()
    export("check_lod_flat", "WHOLE", unit)
    flat2 = p.detail_check_flat
    if r != {"FINISHED"} or flat2:
        problems.append(f"after Smooth Flat Parts {r}: still flat {flat2!r}")
    r2 = bpy.ops.tw_bridge.check_detail_levels()
    if r2 != {"FINISHED"}:
        problems.append(f"Check Detail Levels {r2}")
    log("PASS" if not problems else "FAIL", name,
        f"export {secs:.1f}s, check {check_secs:.1f}s; LOD1 keeps {share} of LOD0; soldier outline "
        f"{' / '.join(f'{k:.1%}' for k in keep)} at 10 / 20 / 30 m; helmet part {hd}; flat named "
        f"{flat1!r}, after Smooth Flat Parts {flat2!r}; {res['status']}"
        + (f"; problems: {problems[:4]}" if problems else ""))


@check("23 charge and multi-blow attacks")
def c_multi_blow(name):
    """Added by a separate AI (v0.7, roadmap D2/D3). Two markers (IMPACT.001, IMPACT) give clips.json two blows with
    IMPACT the main one; an attack that travels forward is also written as <name>_jump.anim with the travel kept (role
    'jump attack') beside the in-place one; Guess Impacts puts IMPACT markers where the export's guess puts the blows
    (on an attack or slash from MIXAMO_CLIPS_DIR if there is one, else on the walk)."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    act.name = "check_blows_attack_TW"
    f0 = int(act.frame_range[0])
    act.pose_markers.new("IMPACT.001").frame = f0 + 5
    act.pose_markers.new("IMPACT").frame = f0 + 15
    select_only([tgt], tgt)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_anim()
    folder = OUT / "anims" / "pharaoh"
    listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
    entry, jump = listed.get("check_blows_attack.anim"), listed.get("check_blows_attack_jump.anim")
    problems = []
    if r != {"FINISHED"} or entry is None:
        return log("FAIL", name, f"export {r}, in clips.json: {entry is not None}")
    if entry.get("impacts") != [0.25, 0.75] or entry.get("main") != 1 or abs(entry.get("impact", -1) - 0.75) > 1e-3 \
            or len(entry.get("impact_roots", [])) != 2:
        problems.append(f"blows {entry.get('impacts')} main {entry.get('main')} impact {entry.get('impact')}")

    def root_end(f):
        clip = ae.read_anim((folder / f).read_bytes())
        a, b = clip["frames"][0][0][0], clip["frames"][-1][0][0]
        return b[2] - a[2], math.hypot(b[0] - a[0], b[2] - a[2])
    fwd = entry.get("returned_m", 0.0)
    travel = "the walk travels under 1 m, no _jump copy expected"
    if fwd >= 1.0:   # the walk, named as an attack, travels: a jumping (charge) attack
        if jump is None or not (folder / "check_blows_attack_jump.anim").exists():
            problems.append("no _jump copy of a travelling attack")
        else:
            jf, _ = root_end("check_blows_attack_jump.anim")
            _, gap = root_end("check_blows_attack.anim")
            if jump.get("role") != "jump attack" or abs(jf - fwd) > 0.02 or abs(jump.get("travel_m", 0) - jf) > 0.01 \
                    or gap > 0.01 or entry.get("role") != "attack" or jump.get("impacts") != [0.25, 0.75]:
                problems.append(f"_jump copy: role {jump.get('role')}, ends {jf:.2f} m forward (source {fwd:.2f}), "
                                f"travel_m {jump.get('travel_m')}; in-place copy ends {gap:.3f} m from its start")
            travel = (f"{jump['file']} keeps the {jf:.2f} m of travel (role '{jump.get('role')}'), "
                      f"{entry['file']} ends {gap * 100:.1f} cm from its start (role '{entry.get('role')}')")
    elif jump is not None:
        problems.append("a _jump copy of an attack that travels under 1 m")
    # Guess Impacts: on an attack from the clips folder if there is one
    clipdir = Path(MIXAMO_CLIPS_DIR) if MIXAMO_CLIPS_DIR else None
    att = next((f for f in sorted(clipdir.iterdir()) if f.suffix.lower() == ".fbx" and ae.role_of(f.stem) == "attack"),
               None) if clipdir and clipdir.is_dir() else None
    on = "the walk"
    if att is not None:
        src2 = arm_of(import_any(att))
        if src2.animation_data and src2.animation_data.action:
            p.source_armature = src2
            bpy.ops.tw_bridge.auto_align()
            bpy.ops.tw_bridge.retarget_anim()
            on = att.stem
    act2 = tgt.animation_data.action
    for m in list(act2.pose_markers):
        act2.pose_markers.remove(m)
    select_only([tgt], tgt)
    g = bpy.ops.tw_bridge.guess_impacts()
    bones, frames, _info = ae.sample_action(bpy.context, tgt, act2)
    prof = importlib.import_module(ADDON + ".core.profile_loader").load_skeleton_profile(BONE_MAP_JSON)
    ks, main = ae.guess_impacts(bones, frames, ae.weapon_bone_for(prof, p.weapon_set))
    f2 = int(act2.frame_range[0])
    marks = sorted((m.frame - f2, m.name) for m in act2.pose_markers)
    want = sorted(int(k + 0.5) for k in ks)
    if g != {"FINISHED"} or [f for f, _n in marks] != want or not marks \
            or dict((n, f) for f, n in marks).get("IMPACT") != int(ks[main] + 0.5):
        problems.append(f"Guess Impacts {g}: markers {marks}, guess {ks} (main {main})")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; markers IMPACT.001 + IMPACT: clips.json blows {entry.get('impacts')} s, main "
        f"{entry.get('main')} (impact {entry.get('impact')} s); {travel}; Guess Impacts on {on}: "
        f"{', '.join(f'{n} at {f / ae.FPS:.2f} s' for f, n in marks)}" + (f"; problems: {problems}" if problems else ""))


@check("24 capes (cape motion on export, Cape or Cloak weights)")
def c_cape(name):
    """Added by a separate AI (v0.7.0, roadmap D5). Exported clips swing the cape (core/cape_motion.py) and turn the
    shoulder pads: a walk loops with no jump, a proxy cape weighted with Cape or Cloak keeps out of the legs at least
    as well as a cape left at bind, a cape the action keys by hand is written as keyed, and the button's weights sum
    to 1 on the cape bones. With CA_ANIMS_DIR: the rule, run on CA's own walk, run and attack (cape reset to bind),
    must come within 16, 13 and 18 degrees of CA's hand-keyed cape (bind scores 15.9, 19.3 and 26.1)."""
    if not need(MIXAMO_FBX):
        return log("SKIP", name, "needs MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    ae = importlib.import_module(ADDON + ".core.anim_export")
    cm = importlib.import_module(ADDON + ".core.cape_motion")
    bind = ae.skeletons()["bind"]
    problems, notes = [], []
    t0 = time.time()

    def filled(clip):
        return [[(t if t is not None else tuple(bind[n][0]), q if q is not None else tuple(bind[n][1]))
                 for (t, q), (n, _p) in zip(fr, clip["bones"])] for fr in clip["frames"]]

    def ang(a, b):
        d = abs(sum(x * y for x, y in zip(a, b))) / max(1e-12, math.sqrt(sum(x * x for x in a) * sum(y * y for y in b)))
        return math.degrees(2 * math.acos(min(1.0, d)))

    # 1. CA's own clips, if the kit has them
    ca = {}
    if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir():
        for k in ("walk", "run", "attack"):
            hit = next(Path(CA_ANIMS_DIR).rglob(f"hu1_sws_{k}_01.anim"), None)
            if hit:
                ca[k] = ae.read_anim(hit.read_bytes())
    limit = {"walk": 16.0, "run": 13.0, "attack": 18.0}
    scored = {}
    for k, clip in ca.items():
        bones, want = clip["bones"], filled(clip)
        idx = {n: i for i, (n, _p) in enumerate(bones)}
        fr = [[(t, tuple(bind[n][1]) if n in cm.CAPE_BONES else q) for (t, q), (n, _p) in zip(f, bones)] for f in want]
        cm.cape_dynamics(bones, fr, bind, role=k)
        Ra, _ = cm.worlds(bones, *cm.arrays(fr))
        Rb, _ = cm.worlds(bones, *cm.arrays(want))
        scored[k] = float(np.mean([cm.qangle(Ra[idx[n]], Rb[idx[n]]).mean() for n in cm.CAPE_BONES]))
        if scored[k] > limit[k]:
            problems.append(f"CA {k}: {scored[k]:.1f} deg from CA's cape (limit {limit[k]:.0f})")
    if scored:
        notes.append("against CA's cape: " + ", ".join(f"{k} {v:.1f} deg" for k, v in scored.items()))
    else:
        notes.append("CA's clips not given (CA_ANIMS_DIR), so not scored against CA's cape")

    # 2. our own walk: exported with and without the rule
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF)) if need(TW_RIG_GLTF) else None
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    if tgt is not None:
        bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    tgt = p.target_armature
    if "cape_0" not in tgt.data.bones:
        return log("SKIP", name, f"{tgt.name} has no cape bones")
    act = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"
    folder.mkdir(parents=True, exist_ok=True)
    info = ae.export_action(bpy.context, tgt, act, folder / "check_cape_walk.anim")
    ae.export_action(bpy.context, tgt, act, folder / "check_cape_walk_bind.anim", cloth=False)
    walk = ae.read_anim((folder / "check_cape_walk.anim").read_bytes())
    walk_bind = ae.read_anim((folder / "check_cape_walk_bind.anim").read_bytes())
    names = [n for n, _p in walk["bones"]]
    wf = filled(walk)
    swing = max(ang(f[names.index(n)][1], bind[n][1]) for f in wf for n in cm.CAPE_BONES)
    pads = max(ang(f[names.index(n)][1], bind[n][1]) for f in wf for n in cm.PAD_BONES)
    if swing < 2.0:
        problems.append(f"the walk turns the cape only {swing:.1f} deg")
    if pads < 1.0:
        problems.append(f"the walk turns the shoulder pads only {pads:.1f} deg")
    steps = [max(ang(wf[k][names.index(n)][1], wf[k + 1][names.index(n)][1]) for n in cm.CAPE_BONES)
             for k in range(len(wf) - 1)]
    loop_jump = steps[-1] if steps else 0.0     # last frame -> first frame (the last frame is the first again)
    first_last = max(ang(wf[0][names.index(n)][1], wf[-1][names.index(n)][1]) for n in cm.CAPE_BONES)
    seam = (info.get("cape") or {}).get("seam", 99.0)
    if first_last > 1.0 or seam > 1.0 or loop_jump > 1.5 * max(steps[:-1] or [0.0]) + 1.0:
        problems.append(f"jump at the loop: first/last frames {first_last:.2f} deg apart, next pass starts {seam:.2f} "
                        f"deg off, last step {loop_jump:.1f} deg")
    notes.append(f"walk: cape swings up to {swing:.0f} deg, pads {pads:.0f} deg; loop: first = last within "
                 f"{first_last:.2f} deg, next pass starts {seam:.2f} deg off, step into the loop {loop_jump:.1f} deg "
                 f"(largest other step {max(steps[:-1] or [0.0]):.1f})")

    # 3. a proxy cape built here, weighted with the Cape or Cloak button
    B = tgt.data.bones
    H = {n: B[n].head_local.copy() for n in ("cape_0", "cape_1", "cape_middle_0", "cape_middle_1")}
    zs = [H["cape_0"].z, H["cape_1"].z, H["cape_middle_0"].z, H["cape_middle_1"].z, H["cape_middle_1"].z - 0.30]
    ys = [H["cape_0"].y, H["cape_1"].y, H["cape_middle_0"].y, H["cape_middle_1"].y, H["cape_middle_1"].y + 0.04]
    half = [0.12, 0.17, 0.19, 0.245, 0.26]
    verts, faces, nr, ncol = [], [], 17, 7
    for c in range(ncol):
        for r in range(nr):
            u = r / (nr - 1) * 4
            k = min(3, int(u))
            w = u - k
            z = zs[k] + (zs[k + 1] - zs[k]) * w
            y = ys[k] + (ys[k + 1] - ys[k]) * w + 0.03            # 3 cm behind the cape bones' line
            hw = half[k] + (half[k + 1] - half[k]) * w
            verts.append(tgt.matrix_world @ Vector(((c / (ncol - 1) * 2 - 1) * hw, y, z)))
    for c in range(ncol - 1):
        for r in range(nr - 1):
            i = c * nr + r
            faces.append((i, i + 1, i + 1 + nr, i + nr))
    me = bpy.data.meshes.new("check_proxy_cape")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    cape = bpy.data.objects.new("check_proxy_cape", me)
    bpy.context.scene.collection.objects.link(cape)
    bpy.context.view_layer.update()
    select_only([cape], cape)
    r_w = bpy.ops.tw_bridge.cape_weights(part="CAPE")
    rig_names = {b.name for b in B}
    gname = {g.index: g.name for g in cape.vertex_groups}
    worst_sum, worst_cape = 0.0, 1.0
    for v in cape.data.vertices:
        ws = [(gname[g.group], g.weight) for g in v.groups if gname[g.group] in rig_names]
        worst_sum = max(worst_sum, abs(sum(x for _n, x in ws) - 1.0))
        worst_cape = min(worst_cape, sum(x for n, x in ws if n in cm.CAPE_BONES))
    if r_w != {"FINISHED"} or worst_sum > 1e-3 or worst_cape < 0.5:
        problems.append(f"Cape or Cloak: {r_w}, weight sums off by up to {worst_sum:.3f}, least on the cape bones {worst_cape:.2f}")
    # ... and a shoulder pad (a small box over the left shoulder) with the Shoulder Pads button
    j = tgt.matrix_world @ B["upperarm_left"].head_local
    me2 = bpy.data.meshes.new("check_pad")
    me2.from_pydata([tuple(j + Vector((dx, dy, 0.04 + dz))) for dx in (-0.06, 0.06) for dy in (-0.06, 0.06)
                     for dz in (0.0, 0.04)], [], [])
    pad = bpy.data.objects.new("check_pad", me2)
    bpy.context.scene.collection.objects.link(pad)
    bpy.context.view_layer.update()
    select_only([pad], pad)
    r_p = bpy.ops.tw_bridge.cape_weights(part="PADS")
    g = pad.vertex_groups.get("shoulder_pad_left")
    pad_w = min((g.weight(v.index) if g else 0.0) for v in pad.data.vertices) if g else 0.0
    if r_p != {"FINISHED"} or pad_w < 0.99:
        problems.append(f"Shoulder Pads: {r_p}, least weight on shoulder_pad_left {pad_w:.2f}")
    notes.append(f"Cape or Cloak: {len(verts)} proxy vertices, weights sum to 1 (within {worst_sum:.4f}), at least "
                 f"{worst_cape:.2f} on the cape bones; Shoulder Pads: {pad_w:.2f} on shoulder_pad_left")

    # the proxy against the legs (thigh, shin and foot capsules, from the posed rig's bone heads), frame by frame
    legs = [(a.format(s=s), b.format(s=s), r) for s in ("left", "right") for a, b, r in
            (("upperleg_{s}", "lowerleg_{s}", 0.08), ("lowerleg_{s}", "foot_{s}", 0.06), ("foot_{s}", "toe_{s}_0", 0.05))]

    def seg_d(x, a, b):
        ab = b - a
        t = max(0.0, min(1.0, (x - a).dot(ab) / max(ab.dot(ab), 1e-12)))
        return (x - (a + ab * t)).length

    def heads():
        return {n: tgt.matrix_world @ tgt.pose.bones[n].head for a, b, _r in legs for n in (a, b)}

    def cape_points():
        ev = cape.evaluated_get(bpy.context.evaluated_depsgraph_get())
        m = ev.to_mesh()
        pts = [cape.matrix_world @ v.co for v in m.vertices]
        ev.to_mesh_clear()
        return pts

    saved = tgt.animation_data.action
    tgt.animation_data.action = None
    for pb in tgt.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()
    hp, cp = heads(), cape_points()
    radius = [min(r, min(seg_d(x, hp[a], hp[b]) for x in cp) - 0.005) for a, b, r in legs]   # what the rest pose clears

    def inside(clip, label):
        act2 = ae.apply_clip(bpy.context, tgt, clip, f"check_cape_{label}")
        counts = []
        for f in range(len(clip["frames"])):
            bpy.context.scene.frame_set(f + 1)
            hp, cp = heads(), cape_points()
            counts.append(sum(1 for x in cp if any(seg_d(x, hp[a], hp[b]) < r for (a, b, _r0), r in zip(legs, radius))))
        tgt.animation_data.action = None
        bpy.data.actions.remove(act2)
        return sum(counts) / max(1, len(counts)), max(counts or [0])

    runs = [("our walk", walk, walk_bind)]
    if "run" in ca:     # CA's run, its cape put back to bind, and the same with the rule: the heel that kicks up behind
        rb = dict(ca["run"])
        rb["frames"] = [[(t, tuple(bind[n][1]) if n in cm.CAPE_BONES or n in cm.PAD_BONES else q)
                         for (t, q), (n, _p) in zip(f, rb["bones"])] for f in filled(ca["run"])]
        rr = dict(rb)
        rr["frames"] = [list(f) for f in rb["frames"]]
        cm.cape_dynamics(rr["bones"], rr["frames"], bind, role="run")
        runs.append(("CA's run", rr, rb))
    for label, with_rule, at_bind in runs:
        m1, x1 = inside(with_rule, "rule")
        m0, x0 = inside(at_bind, "bind")
        notes.append(f"{label}: proxy vertices inside the legs per frame {m1:.1f} (max {x1}), cape at bind {m0:.1f} (max {x0})")
        if m1 > m0 + 0.5 or x1 > max(x0, 2):
            problems.append(f"{label}: the cape goes into the legs more than at bind ({m1:.1f} vs {m0:.1f})")
    tgt.animation_data.action = saved

    # 4. a cape keyed by hand is written as keyed (its children still swing from it)
    pb = tgt.pose.bones["cape_0"]
    pb.rotation_mode = "QUATERNION"
    f0 = int(act.frame_range[0])
    bpy.context.scene.frame_set(f0)
    pb.rotation_quaternion = (0.985, 0.0, 0.0, 0.174)     # 20 degrees
    pb.keyframe_insert("rotation_quaternion", frame=f0)
    ae.export_action(bpy.context, tgt, act, folder / "check_cape_keyed.anim")
    ae.export_action(bpy.context, tgt, act, folder / "check_cape_keyed_bind.anim", cloth=False)
    k1 = filled(ae.read_anim((folder / "check_cape_keyed.anim").read_bytes()))
    k0 = filled(ae.read_anim((folder / "check_cape_keyed_bind.anim").read_bytes()))
    i0, i1 = names.index("cape_0"), names.index("cape_1")
    kept = max(ang(a[i0][1], b[i0][1]) for a, b in zip(k1, k0))
    child = max(ang(a[i1][1], b[i1][1]) for a, b in zip(k1, k0))
    if kept > 0.01 or child < 0.5:
        problems.append(f"hand-keyed cape_0 moved {kept:.3f} deg (cape_1 under it swings {child:.1f} deg)")
    notes.append(f"hand-keyed cape_0 written as keyed (within {kept:.3f} deg), cape_1 under it still swings")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


@check("25 library folder")
def c_library(name):
    """Added by a separate AI (roadmap A3, builder ux). With Save in Library on (the add-on's default), Export Pharaoh
    Animation writes into library/<clip set>/ (empty Clip Set Name: my_clips), Export Pharaoh Unit as parts into
    library/<Export Name>/, Batch Retarget's .anim files into library/<Mixamo clips folder's name>/, and each records
    the library in <Unit Editor Folder>/out/library.json for the unit editor. Off, the old folders are used. Uses the
    built-in rig; a stand-in phar_scan folder in OUTPUT_DIR (your own Unit Editor Folder setting is put back after)."""
    import shutil
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    lib_ui = importlib.import_module(ADDON + ".library_ui")
    rig = importlib.import_module(ADDON + ".core.tw_rig")
    p = fresh()
    prefs = lib_ui.prefs()
    if prefs is None:
        return log("FAIL", name, "the add-on has no preferences (Unit Editor Folder, Library Folder)")
    folder = OUT / "library_check"
    shutil.rmtree(folder, ignore_errors=True)
    fake = folder / "phar_scan"
    fake.mkdir(parents=True)
    (fake / "editor.py").write_text("# stand-in for the unit editor's folder (check 25)\n")
    old = (prefs.phar_scan_folder, prefs.library_folder)
    problems, seen = [], []
    t0 = time.time()
    try:
        prefs.phar_scan_folder, prefs.library_folder = str(fake), ""
        out = folder / "output"
        lib = out / "library"
        p.output_dir, p.export_name, p.texture_size = str(out), "check_lib_unit", "512"
        if p.save_to_library is not False:
            problems.append("fresh() did not switch the library off")
        p.save_to_library = True
        arm = rig.build_rig(bpy.context)
        p.target_armature = arm
        # 1. a clip: two keys on spine_0, exported with an empty Clip Set Name
        select_only([arm], arm)
        bpy.ops.object.mode_set(mode="POSE")
        pb = arm.pose.bones["spine_0"]
        pb.rotation_mode = "XYZ"
        for f, z in ((1, 0.0), (11, 0.3)):
            pb.rotation_euler = (0.0, 0.0, z)
            pb.keyframe_insert("rotation_euler", frame=f)
        bpy.ops.object.mode_set(mode="OBJECT")
        arm.animation_data.action.name = "check_lib_walk_TW"
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        clips = lib / "my_clips"
        listed = json.loads((clips / "clips.json").read_text()).get("clips", []) if (clips / "clips.json").exists() else []
        if r != {"FINISHED"} or not (clips / "check_lib_walk.anim").exists() or "check_lib_walk.anim" not in [c.get("file") for c in listed]:
            problems.append(f"Export Pharaoh Animation {r}: library/my_clips holds {sorted(x.name for x in clips.glob('*'))}")
        else:
            seen.append("library/my_clips/check_lib_walk.anim + clips.json")
        # 2. a unit as parts: a cube on spine_0, Body version 1
        bpy.ops.mesh.primitive_cube_add(size=0.3, location=(0.0, 0.0, 1.0))
        cube = bpy.context.active_object
        cube.name = "check_lib_body"
        mat = bpy.data.materials.new("check_lib_mat")
        mat.use_nodes = True
        mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.6, 0.4, 0.2, 1.0)
        cube.data.materials.append(mat)
        vg = cube.vertex_groups.new(name=pb.name)
        vg.add(list(range(len(cube.data.vertices))), 1.0, "REPLACE")
        mod = cube.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        cube.parent = arm
        cube.tw_part.slot, cube.tw_part.version = "Body", "1"
        p.export_part = "PARTS"
        select_only([cube], cube)
        r = bpy.ops.tw_bridge.export_pharaoh_unit()
        unit = lib / "check_lib_unit"
        man = unit / "check_lib_unit_parts.json"
        models = json.loads(man.read_text()).get("models", []) if man.exists() else []
        if r != {"FINISHED"} or not models or not all((unit / m["file"]).exists() for m in models) \
                or not all((unit / f"check_lib_unit_{k}.dds").exists() for k in ("diffuse", "specular", "normal", "mask")):
            problems.append(f"Export Pharaoh Unit (parts) {r}: library/check_lib_unit holds {sorted(x.name for x in unit.glob('*'))}")
        else:
            seen.append(f"library/check_lib_unit: {len(models)} part model(s), parts list, 4 textures")
        # 3. Batch Retarget: its .anim files go to library/<the clips folder's name>
        clipdir = Path(MIXAMO_CLIPS_DIR) if MIXAMO_CLIPS_DIR else None
        fbx = sorted((f for f in clipdir.iterdir() if f.suffix.lower() == ".fbx"), key=lambda f: f.stat().st_size)[:1] \
            if clipdir and clipdir.is_dir() else []
        if fbx:
            one = folder / "check_set"
            one.mkdir()
            shutil.copy(fbx[0], one / fbx[0].name)
            p.batch_input_dir, p.batch_write_anims, p.batch_include_mesh = str(one), True, False
            select_only([arm], arm)
            r = bpy.ops.tw_bridge.batch_retarget()
            bset = lib / "check_set"
            got = json.loads((bset / "clips.json").read_text()).get("clips", []) if (bset / "clips.json").exists() else []
            if r != {"FINISHED"} or not got or not all((bset / c["file"]).exists() for c in got):
                problems.append(f"Batch Retarget {r}: library/check_set holds {sorted(x.name for x in bset.glob('*'))}")
            else:
                seen.append(f"Batch Retarget: library/check_set with {len(got)} clip(s)")
        else:
            seen.append("Batch Retarget not tried (needs MIXAMO_CLIPS_DIR)")
        # 4. the note for the unit editor
        note = fake / "out" / "library.json"
        j = json.loads(note.read_text()) if note.exists() else {}
        if j.get("library") != str(lib) or j.get("known", [None])[0] != str(lib):
            problems.append(f"library.json: {j}")
        else:
            seen.append("phar_scan/out/library.json names the library")
        # 5. Save in Library off: the old places
        p.save_to_library = False
        select_only([cube], cube)
        r1 = bpy.ops.tw_bridge.export_pharaoh_textures()
        select_only([arm], arm)
        r2 = bpy.ops.tw_bridge.export_pharaoh_anim()
        if r1 != {"FINISHED"} or r2 != {"FINISHED"} or not (out / "textures" / "check_lib_unit_parts.json").exists() \
                or not (out / "anims" / "pharaoh" / "check_lib_walk.anim").exists():
            problems.append(f"Save in Library off: textures {r1}, animation {r2}, output holds {sorted(x.name for x in out.glob('*'))}")
        else:
            seen.append("off: textures/ and anims/pharaoh/ as before")
    finally:
        prefs.phar_scan_folder, prefs.library_folder = old
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(seen)
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 26 (added by a separate AI, A4/A7)
@check("26 clip checks for the unit editor")
def c_clip_checks(name):
    """Added by a separate AI (roadmap A7). The numbers the unit editor warns from before a build: an exported clip's
    clips.json entry carries "checks" (kilt; shield when the left hand holds a weapon bone), the kilt rule leaves no
    leg inside the back panel, a made-up pose with the right hand pushed through the shield and the kilt panel turned
    into the legs is caught (and a shield held clear of the body is not), and unit_checks.json keeps the detail-level
    check and the look report beside the parts (merged, not overwritten)."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    ae = importlib.import_module(ADDON + ".core.anim_export")
    cc = importlib.import_module(ADDON + ".core.clip_checks")
    ur = importlib.import_module(ADDON + ".core.unit_report")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    act.name = "check_clipchecks_walk_TW"
    select_only([tgt], tgt)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_anim()
    folder = OUT / "anims" / "pharaoh"
    entry = next((c for c in json.loads((folder / "clips.json").read_text())["clips"]
                  if c["file"] == "check_clipchecks_walk.anim"), None)
    problems = []
    if r != {"FINISHED"} or entry is None:
        return log("FAIL", name, f"export {r}, in clips.json: {entry is not None}")
    chk = entry.get("checks") or {}
    if "kilt" not in chk:
        problems.append(f"clips.json checks {sorted(chk)}, no kilt")
    elif chk["kilt"]["worst_cm"] > 2.0:
        problems.append(f"the kilt rule left a leg {chk['kilt']['worst_cm']} cm inside the kilt")
    clip = ae.read_anim((folder / "check_clipchecks_walk.anim").read_bytes())
    bones = clip["bones"]
    names = [n for n, _p in bones]
    bind = ae.skeletons()["bind"]
    pose = [tuple(bind[n]) if n in bind else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)) for n in names]
    RW, PW = cc._arrays(bones, [pose])
    hand_r = PW[names.index("hand_right")][0]
    left = PW[names.index("hand_left")][0]
    root = PW[names.index("animroot")][0]

    def with_shield(at):   # be_prop_2 (a child of animroot) at a world point, square to the world
        fr = list(pose)
        fr[names.index("be_prop_2")] = (tuple(float(x) for x in (at - root)), (0.0, 0.0, 0.0, 1.0))
        return [fr, fr]
    hit = cc.shield(bones, with_shield(hand_r), "be_prop_2")
    clear = cc.shield(bones, with_shield(left + (left - PW[names.index("spine_2")][0]) * 3.0), "be_prop_2")
    if not hit or hit["frames"] != 2 or not any("right" in x for x in hit["parts"]):
        problems.append(f"right hand pushed through the shield: {hit}")
    if not clear or clear["frames"] != 0:
        problems.append(f"shield held away from the body: {clear}")
    held = [list(f) for f in clip["frames"]]   # a weapon bone kept at the left hand is found as the held shield
    for f in range(len(held)):
        w_r, w_p = cc._arrays(bones, [held[f]])
        off = cc._qrot(w_r[names.index("hand_left")][0], np.array([0.0, 0.05, 0.0]))
        held[f][names.index("be_prop_3")] = (tuple(float(x) for x in w_p[names.index("hand_left")][0] + off
                                                   - w_p[names.index("animroot")][0]), (0.0, 0.0, 0.0, 1.0))
    found = cc.held_left(bones, held)
    kilt_in = list(pose)
    i0 = names.index("skirt_back_0")
    q = bind["skirt_back_0"][1]
    turn = (0.0, 0.0, math.sin(math.radians(35)), math.cos(math.radians(35)))   # +z: into the legs (the rule turns -z)
    x1, y1, z1, w1 = q
    x2, y2, z2, w2 = turn
    kilt_in[i0] = (tuple(bind["skirt_back_0"][0]), (w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                                                    w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2))
    k_in, k_bind = cc.kilt(bones, [kilt_in]), cc.kilt(bones, [pose])
    if not k_in or k_in["frames"] != 1 or k_in["worst_cm"] < 2.0:
        problems.append(f"kilt panel turned into the legs: {k_in}")
    # unit_checks.json: merged per key
    uf = OUT / "check26_art"
    ur.save(uf, "detail", ur.detail_entry({"status": "WARN", "line": "Detail levels: WARN: test", "warnings": ["test"]}))
    ur.save(uf, "look", ur.look_entry([{"object": "body", "material": "m", "flags": ["diffuse brighter than CA's: test"]},
                                       {"object": "helm", "material": "h", "flags": []}]))
    rep = json.loads((uf / ur.NAME).read_text())
    if rep.get("detail", {}).get("status") != "WARN" or len(rep.get("look", {}).get("flagged", [])) != 1 \
            or rep.get("look", {}).get("measured") != 2:
        problems.append(f"unit_checks.json {rep}")
    from_export = OUT / "textures" / ur.NAME     # written by check 21's Export Pharaoh Unit, if it ran
    exp = json.loads(from_export.read_text()).get("detail", {}).get("status") if from_export.exists() else None
    if found != "be_prop_3":
        problems.append(f"held weapon bone found: {found}")
    sh = chk.get("shield")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; exported walk: kilt {chk.get('kilt')}, shield "
        + (f"{sh['frames']} frames, {sh['worst_cm']} cm ({sh['bone']})" if sh else "none held")
        + f"; right hand through a shield: {hit['frames'] if hit else '?'} frames, {hit['worst_cm'] if hit else '?'} cm "
        f"({', '.join(hit['parts'][:2]) if hit else ''}); shield held clear: {clear['frames'] if clear else '?'} frames; "
        f"kilt turned into the legs: {k_in['worst_cm'] if k_in else '?'} cm (at bind {k_bind['worst_cm'] if k_bind else '?'} cm); "
        f"held bone {found}; unit_checks.json merged" + (f"; Export Pharaoh Unit wrote detail {exp}" if exp else
                                                         "; (no Export Pharaoh Unit in this run)")
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 28 (added by a separate AI, presets)
def _bad_downloads(folder, good_dir):
    """Mixamo downloads with wrong settings, made from good ones with Blender's FBX exporter: (file, words the fix must
    say). 60 fps; an attack with keyframe reduction (sparse keys); a walk made In Place; a character without skin;
    Collada; a text (ASCII) FBX."""
    folder.mkdir(parents=True, exist_ok=True)
    good = sorted(f for f in Path(good_dir).iterdir() if f.suffix.lower() == ".fbx")
    walk = next((f for f in good if "walk" in f.stem.lower()), None)
    attack = next((f for f in good if any(w in f.stem.lower() for w in ("slash", "attack"))), None)
    want = []

    def export(src_file, name, fps=None, simplify=0.0, in_place=False, skinless=False):
        bpy.ops.wm.read_homefile(use_empty=True)
        objs = import_any(src_file)
        arm = arm_of(objs)
        if in_place:   # Mixamo's In Place: the hips keep their height but not their travel
            act = arm.animation_data.action
            fcs = list(getattr(act, "fcurves", None) or [])
            for layer in getattr(act, "layers", []):
                for strip in layer.strips:
                    for bag in getattr(strip, "channelbags", []):
                        fcs += list(bag.fcurves)
            for fc in fcs:
                if fc.data_path.endswith("location") and "Hips" in fc.data_path and fc.array_index in (0, 2):
                    for k in fc.keyframe_points:
                        k.co[1] = fc.keyframe_points[0].co[1]
                        k.handle_left[1] = k.handle_right[1] = k.co[1]
        if fps:
            bpy.context.scene.render.fps = fps
        keep = [arm] + ([] if skinless else [o for o in objs if o.type == "MESH"])
        select_only(keep, arm)
        bpy.ops.export_scene.fbx(filepath=str(folder / name), use_selection=True, object_types={"ARMATURE", "MESH"},
                                 add_leaf_bones=False, bake_anim=not skinless, bake_anim_use_all_actions=False,
                                 bake_anim_use_nla_strips=False, bake_anim_simplify_factor=simplify)
    if walk is not None:
        export(walk, "sword and shield walk 60.fbx", fps=60)
        want.append(("sword and shield walk 60.fbx", "30"))
        export(walk, "sword and shield walk in place.fbx", in_place=True)
        want.append(("sword and shield walk in place.fbx", "In Place off"))
    if attack is not None:
        export(attack, "sword and shield slash reduced.fbx", simplify=40.0)
        want.append(("sword and shield slash reduced.fbx", "Keyframe Reduction: none"))
    if MIXAMO_FBX and Path(MIXAMO_FBX).exists():
        export(MIXAMO_FBX, "Y Bot.fbx", skinless=True)
        want.append(("Y Bot.fbx", "With Skin"))
    (folder / "sword and shield kick.dae").write_text("<COLLADA/>")
    want.append(("sword and shield kick.dae", "FBX Binary"))
    (folder / "sword and shield idle text.fbx").write_text("; FBX 7.4.0 project file\n")
    want.append(("sword and shield idle text.fbx", "FBX Binary"))
    return want


@check("28 weapon types, Mixamo shopping list, one button per job")
def c_presets(name):
    """Added by a separate AI (presets, roadmap A8, A9, A6). The weapon type sets panel 1's Weapon, the role words and
    clips.json's 'unit_preset'; the shopping list ticks MIXAMO_CLIPS_DIR's clips; downloads with wrong settings (made
    here from good ones) are each caught with their fix and good ones pass; Make Animations from Folder works from an
    empty scene; Make Unit from Model makes the unit from the Mixamo character; the one popup asks only when needed."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    if not need(MIXAMO_CLIPS_DIR):
        return log("SKIP", name, "needs MIXAMO_CLIPS_DIR")
    import shutil
    pre = importlib.import_module(ADDON + ".core.presets")
    mc = importlib.import_module(ADDON + ".core.mixamo_check")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    ob = importlib.import_module(ADDON + ".one_button")
    pl = importlib.import_module(ADDON + ".core.profile_loader")
    problems = []
    t0 = time.time()
    # A8: every weapon type points at a real weapon set; choosing one sets panel 1's Weapon and the role words
    p = fresh()
    sets = pl.load_skeleton_profile(BONE_MAP_JSON).get("weapon_sets", {})
    for key, entry in pre.PRESETS.items():
        if entry["weapon_set"] not in sets:
            problems.append(f"{key}: no weapon set {entry['weapon_set']}")
        p.unit_preset = key
        if p.weapon_set != entry["weapon_set"] or not p.unit_preset_chosen:
            problems.append(f"{key}: Weapon is {p.weapon_set}")
    p.unit_preset = "AXE"
    if ae.role_of("axe chop 2") != "attack" or ob.use_preset(p) != "AXE":
        problems.append(f"AXE: 'axe chop 2' read as '{ae.role_of('axe chop 2')}'")
    p.weapon_set = "pharaoh_two_handed_spear"   # changed by hand in panel 1: the clips are made for that type
    if ob.use_preset(p) != "TWO_HANDED_SPEAR" or ae.PRESET["clips"]["key"] != "TWO_HANDED_SPEAR":
        problems.append(f"a hand-set Weapon is not followed ({ob.use_preset(p)})")
    p.unit_preset = "SWORD_SHIELD"
    if ae.role_of("axe chop 2") != "":
        problems.append("the axe's role words stayed after switching to sword and shield")
    # A9: the shopping list, ticked from the clips folder
    rows = pre.checklist(MIXAMO_CLIPS_DIR, "SWORD_SHIELD", ae.role_of)
    have = {r["role"] for r in rows if r["have"]}
    files = [f for f in Path(MIXAMO_CLIPS_DIR).iterdir() if f.suffix.lower() in pre.CLIP_EXTS]
    roles_in = {ae.role_of(f.stem) for f in files} - {""}
    if not roles_in <= have | {"jump attack"}:
        problems.append(f"shopping list: clips of roles {sorted(roles_in)} but ticked {sorted(have)}")
    ticked = sum(1 for r in rows if r["have"])
    # A9: downloads with wrong settings
    bad_dir = OUT / "presets_bad_downloads"
    shutil.rmtree(bad_dir, ignore_errors=True)
    want = _bad_downloads(bad_dir, MIXAMO_CLIPS_DIR)
    bpy.ops.wm.read_homefile(use_empty=True)
    found = {r["file"]: r for r in mc.check_folder(bpy.context, bad_dir)}
    caught = 0
    for f, words in want:
        r = found.get(f)
        if r is None or not r["fix"] or not any(words in n for n in r["notes"]):
            problems.append(f"{f}: not caught ({r['notes'] if r else 'not checked'})")
        else:
            caught += 1
    good = {r["file"]: r for r in mc.check_folder(bpy.context, MIXAMO_CLIPS_DIR)}
    wrongly = [f for f, r in good.items() if r["fix"]]
    if wrongly:
        problems.append(f"good downloads flagged: {[good[f]['notes'] for f in wrongly]}")
    # A6: Make Animations from Folder, from an empty scene (with the skinless character in the folder: left out)
    clips = OUT / "presets_clips"
    shutil.rmtree(clips, ignore_errors=True)
    shutil.copytree(MIXAMO_CLIPS_DIR, clips)
    if (bad_dir / "Y Bot.fbx").exists():
        shutil.copy(bad_dir / "Y Bot.fbx", clips / "Y Bot.fbx")
    p = fresh()
    p.output_dir = str(OUT / "presets_out")
    shutil.rmtree(OUT / "presets_out", ignore_errors=True)
    asks0 = ob.animation_questions(p)
    p.batch_input_dir = str(clips)
    asks1 = ob.animation_questions(p)
    if asks0 != ["folder", "weapon"] or asks1 != ["weapon"]:
        problems.append(f"popup asks {asks0} with nothing set, {asks1} with sword-and-shield clips")
    ta = time.time()
    r = bpy.ops.tw_bridge.make_animations(weapon="AXE")
    ta = time.time() - ta
    cj = OUT / "presets_out" / "anims" / "pharaoh" / "clips.json"
    data = json.loads(cj.read_text()) if cj.exists() else {}
    listed = {c["file"]: c for c in data.get("clips", [])}
    up = data.get("unit_preset") or {}
    if r != {"FINISHED"} or p.target_armature is None or up.get("key") != "AXE" \
            or up.get("copy_from", {}).get("table") != "hu1_basic_axe_and_shield" or p.weapon_set != "pharaoh_one_hand_axe":
        problems.append(f"Make Animations {r}: rig {p.target_armature}, unit_preset {up.get('key')}, Weapon {p.weapon_set}")
    want_anims = [ae.safe(f.stem) + ".anim" for f in files]
    missing = [a for a in want_anims if a not in listed]
    if missing or "y_bot.anim" in listed:
        problems.append(f"clips.json lacks {missing}" + (" and has the character" if "y_bot.anim" in listed else ""))
    attacks = [c for c in listed.values() if c.get("role") == "attack"]
    if roles_in & {"attack"} and not all(c.get("impacts") for c in attacks):
        problems.append("an attack without a guessed blow")
    summary = p.one_button_summary
    if "Left out Y Bot.fbx" not in summary and (bad_dir / "Y Bot.fbx").exists():
        problems.append("the summary doesn't say the character was left out")
    gone = pre.missing_roles("AXE", roles_in)
    if gone and f"Missing for a full unit: {', '.join(gone)}" not in summary:
        problems.append(f"the summary doesn't list the missing {gone}")
    p.batch_input_dir = str(clips)
    if ob.animation_questions(p):
        problems.append("asks again after the weapon type was chosen")
    # A6: Make Unit from Model
    unit = "not run (needs MIXAMO_FBX with a skinned mesh)"
    if need(MIXAMO_FBX):
        p = fresh()
        p.output_dir, p.texture_size, p.export_name = str(OUT / "presets_unit"), "512", "presets_unit"
        objs = import_any(MIXAMO_FBX)
        arm = arm_of(objs)
        if any(o.type == "MESH" for o in objs):
            select_only([arm], arm)
            tu = time.time()
            r = bpy.ops.tw_bridge.make_unit()
            tu = time.time() - tu
            model = OUT / "presets_unit" / "textures" / "presets_unit.rigid_model_v2"
            meshes = [o for o in objs if o.type == "MESH"]
            on_rig = all(m.type == "ARMATURE" and m.object is p.target_armature for o in meshes for m in o.modifiers
                         if m.type == "ARMATURE")
            first = p.one_button_summary.splitlines()[0] if p.one_button_summary else ""
            if r != {"FINISHED"} or not model.exists() or not on_rig or not first.startswith("Exported the whole soldier"):
                problems.append(f"Make Unit {r}: model {model.exists()}, on the game rig {on_rig}, summary '{first}'")
            unit = f"Make Unit from Model {tu:.1f}s: {first[:80]}..."
            # when it stops or asks
            extra = bpy.data.objects.new("ca_body_ref", bpy.data.meshes.new("ca_body_ref"))
            bpy.context.scene.collection.objects.link(extra)
            extra.data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
            extra["tw_ca_reference"] = True
            bpy.context.view_layer.update()
            select_only(meshes)
            if not ob.plan_unit(bpy.context, p)["ask"]:
                problems.append("doesn't ask whole-or-armour with CA's parts in the scene")
            meshes[0].tw_part.slot = "Body"
            if "TW Slot" not in ob.plan_unit(bpy.context, p)["stop"]:
                problems.append("doesn't stop on half-tagged parts")
    bpy.ops.wm.read_homefile(use_empty=True)
    skel = bpy.data.objects.new("Y Bot", bpy.data.armatures.new("Y Bot"))
    bpy.context.scene.collection.objects.link(skel)
    bpy.context.view_layer.update()   # Blender 5.3: a new object is selectable only after this
    select_only([skel], skel)
    stop = ob.plan_unit(bpy.context, bpy.context.scene.tw_bridge)["stop"]
    if "With Skin" not in stop:
        problems.append(f"a character without skin isn't caught ({stop})")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; {len(pre.PRESETS)} weapon types set their weapon sets; shopping list ticks {ticked} of "
        f"{len(rows)} for {len(files)} clip(s); {caught} of {len(want)} bad downloads caught, {len(good)} good ones pass; "
        f"Make Animations from Folder {ta:.1f}s: {len(listed)} clip(s), made for {up.get('label')} (copy "
        f"{up.get('copy_from', {}).get('unit')}); {unit}" + (f"; problems: {problems}" if problems else ""))


@check("27 bows, slings and javelins")
def c_missile(name):
    """Added by a separate AI (roadmap D6, missile units, part P1). (a) Mark Release Here on your clip named as a fire
    clip, baked with the Bow set: clips.json gets role 'fire', the marked release, missile 'bow', the bow hand and its
    place against the root, which matches the written .anim and Blender's own pose of the hands; the bow and the arrow
    sit at their measured grips in the written clip. (b) No marker: the guessed release, and Guess Release puts the
    marker there. (c) An aim clip gets role 'aim'; a fire clip that walks gets no role. (d) With CA_ANIMS_DIR: the guess
    on CA's bow and sling fire clips lands within 0.05 s of CA's FIRE_POS, and CA's bow and javelin clips through the
    Bow and Javelin + Shield grips give back CA's bow, arrow and javelin bones (within 0.5 cm / 1 deg, javelin 2 cm /
    6 deg: CA's own spread is 1.4 cm / 5 deg)."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    ms = importlib.import_module(ADDON + ".core.missile")
    ws = importlib.import_module(ADDON + ".core.weapon_sets")
    prof = importlib.import_module(ADDON + ".core.profile_loader").load_skeleton_profile(BONE_MAP_JSON)
    p = fresh()
    p.weapon_set = "pharaoh_bow"
    p.in_place_anim = True
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    act.name = "check_missile_fire_TW"
    f0 = int(act.frame_range[0])
    folder = OUT / "anims" / "pharaoh"
    problems = []
    t0 = time.time()

    def export(clip_name):
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        return r, listed.get(clip_name + ".anim")

    def game_worlds(clip_name, k):
        clip = ae.read_anim((folder / (clip_name + ".anim")).read_bytes())
        return ae._worlds(clip["bones"], clip["frames"][k])
    # (a) marked
    bpy.context.scene.frame_set(f0 + 7)
    select_only([tgt], tgt)
    bpy.ops.tw_bridge.mark_release()
    hands_blender = (tgt.pose.bones["hand_left"].head - tgt.pose.bones["hand_right"].head).length
    r, e = export("check_missile_fire")
    if r != {"FINISHED"} or e is None:
        return log("FAIL", name, f"export {r}, in clips.json: {e is not None}")
    W = game_worlds("check_missile_fire", 7)
    rel = (W["animroot"].inverted() @ W["hand_left"]).to_translation()
    pt = Vector(e.get("release_point") or (9, 9, 9))
    hands_game = (W["hand_left"].to_translation() - W["hand_right"].to_translation()).length
    if (e.get("role"), e.get("release"), e.get("release_how"), e.get("missile"), e.get("release_hand")) != \
            ("fire", 0.35, "marked", "bow", "hand_left") or (pt - rel).length > 0.001 or abs(hands_game - hands_blender) > 0.002:
        problems.append(f"marked: {[e.get(k) for k in ('role', 'release', 'release_how', 'missile', 'release_hand')]}, "
                        f"hand point {(pt - rel).length * 100:.2f} cm from the .anim's, hands {hands_game:.3f} m apart "
                        f"in the .anim and {hands_blender:.3f} m in Blender")
    grips = []
    for prop, hand in (("be_prop_3", "hand_left"), ("be_prop_4", "hand_right")):
        g = ws.get_set(prof, "pharaoh_bow")["follow"][prop]["grip"]
        want = ws._matrix(g)
        worst = (0.0, 0.0)
        clip = ae.read_anim((folder / "check_missile_fire.anim").read_bytes())
        for fr in clip["frames"]:
            Wk = ae._worlds(clip["bones"], fr)
            d = ws.difference(Wk[hand].inverted() @ Wk[prop], want)
            worst = (max(worst[0], d[0]), max(worst[1], d[1]))
        grips.append(f"{prop} in {hand} within {worst[0]:.2f} cm / {worst[1]:.2f} deg of the grip")
        if worst[0] > 0.1 or worst[1] > 0.2:
            problems.append(grips[-1])
    marked = f"marked at 0.35 s: {e['release']} s ({e['release_how']}, {e['missile']}, {e['release_hand']}); " + "; ".join(grips)
    # (b) guessed, and Guess Release
    for m in list(act.pose_markers):
        act.pose_markers.remove(m)
    r, e = export("check_missile_fire")
    bones, frames, _info = ae.sample_action(bpy.context, tgt, act)
    g = ms.guess_release(bones, frames, "bow")
    select_only([tgt], tgt)
    gr = bpy.ops.tw_bridge.guess_release()
    mk = [(m.frame - f0, m.name) for m in act.pose_markers]
    if e.get("release_how") != "guessed" or g is None or abs(e.get("release", -1) - round(g, 3)) > 1e-3 \
            or gr != {"FINISHED"} or mk != [(int(round(g * 20)), "RELEASE")]:
        problems.append(f"guessed: clips.json {e.get('release')} ({e.get('release_how')}), guess {g}, Guess Release {gr} {mk}")
    guessed = f"guessed {e.get('release')} s, Guess Release marker at frame {mk[0][0] if mk else None}"
    # (c) roles
    act.name = "check_missile_aim_TW"
    for m in list(act.pose_markers):
        act.pose_markers.remove(m)
    r, e = export("check_missile_aim")
    aim_ok = e is not None and e.get("role") == "aim" and "release" not in e
    p.in_place_anim = False
    p.source_armature = src
    bpy.ops.tw_bridge.retarget_anim()
    act2 = tgt.animation_data.action
    act2.name = "check_missile_walking_fire_TW"
    r, e2 = export("check_missile_walking_fire")
    # D6 round 5 (separate AI, missile3): a fire clip walking forward now fires while moving (role 'moving fire')
    walk_ok = e2 is not None and (e2.get("speed", 0) <= ms.STILL_MPS or e2.get("role") == (
        getattr(ms, "MOVING_FIRE", "") if e2.get("direction") == "forward" else ""))
    if not aim_ok or not walk_ok:
        problems.append(f"roles: aim clip {e and e.get('role')}, walking fire clip {e2 and e2.get('role')} at "
                        f"{e2 and e2.get('speed')} m/s")
    roles = (f"aim clip role '{e.get('role')}'; a fire clip walking {e2.get('speed')} m/s gets role "
             f"'{e2.get('role')}'")
    # (d) CA's clips
    ca = "CA_ANIMS_DIR not set: CA's clips not compared"
    if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir():
        files = {}   # stem.anim -> the body clip (a bow's own string clip has the same name in a 'bow' folder)
        for f in sorted(Path(CA_ANIMS_DIR).rglob("*.anim")):
            if any(f.with_name(f.stem + ext).is_file() for ext in (".anm.meta", ".meta")):
                files.setdefault(f.name, f)

        def fire_time(stem):
            for ext in (".anm.meta", ".meta"):
                f = files[stem + ".anim"].with_name(stem + ext) if stem + ".anim" in files else None
                if f is None or not f.is_file():
                    continue
                b = f.read_bytes()
                i = b.find(b"FIRE_POS")
                if i > 0:
                    return struct.unpack_from("<f", b, i + 8 + 4)[0]
            return None
        rows = []
        for stem, kind in (("hu1_archer_bow_aim_fire_stand_01", "bow"), ("hu1_hippo_bow_moving_fire_fwd_01", "bow"),
                           ("hu1_switch_swsl_fire_to_sling_01", "sling"), ("hu1_switch_swsl_fire_to_sling_02", "sling")):
            if stem + ".anim" not in files or fire_time(stem) is None:
                continue
            clip = ae.read_anim(files[stem + ".anim"].read_bytes())
            a = ae.apply_clip(bpy.context, tgt, clip, "check_ca_" + stem)
            bones, frames, _info = ae.sample_action(bpy.context, tgt, a)
            gt, ft = ms.guess_release(bones, frames, ms.kind_of(stem)), fire_time(stem)
            rows.append(f"{stem} {gt:.3f} s (CA {ft:.3f})")
            if abs(gt - ft) > 0.05:
                problems.append(f"guess on {stem}: {gt:.3f} s, CA's FIRE_POS {ft:.3f} s")
            bpy.data.actions.remove(a)
        for stem, set_key, prop, t1, lim in (("hu1_archer_bow_aim_fire_stand_01", "pharaoh_bow", "be_prop_3", 2.0, (0.5, 1.0)),
                                             ("hu1_archer_bow_aim_fire_stand_01", "pharaoh_bow", "be_prop_4", 0.25, (0.5, 1.0)),
                                             ("hu1_jav_missile_aim_to_stand_01", "pharaoh_javelin_shield", "be_prop_5", 0.3, (2.0, 6.0))):
            if stem + ".anim" not in files:
                continue
            follow, _n = ws.resolve(prof, set_key, tgt)
            clip = ae.read_anim(files[stem + ".anim"].read_bytes())
            a = ae.apply_clip(bpy.context, tgt, clip, "check_ca_" + stem)
            cm = dg = 0.0
            for f in range(1, min(len(clip["frames"]), int(t1 * 20) + 1) + 1):
                bpy.context.scene.frame_set(f)
                hand, local = follow[prop]
                d = ws.difference(tgt.pose.bones[hand].matrix @ local, tgt.pose.bones[prop].matrix)
                cm, dg = max(cm, d[0]), max(dg, d[1])
            rows.append(f"{prop} ({set_key}) on {stem}: {cm:.2f} cm / {dg:.2f} deg from CA's")
            if cm > lim[0] or dg > lim[1]:
                problems.append(rows[-1])
            bpy.data.actions.remove(a)
        ca = "CA's clips: " + "; ".join(rows) if rows else f"none of CA's missile clips found in {CA_ANIMS_DIR}"
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; {marked}; {guessed}; {roles}; {ca}" + (f"; problems: {problems}" if problems else ""))


@check("30 missile weapon types, fire-loop and shot-line checks")
def c_missile2(name):
    """Added by a separate AI (roadmap D6 round 3, builder "missile2"; docs/designs/missile2.md). (a) The Bow, Javelins
    and Shield and Sling weapon types: each sets its weapon set (with that missile), reads its clip names (a bow's 'aim
    recoil' is a fire clip), names a CA unit and table to copy, and has a needed fire clip in its shopping list; bow
    clip names pick Bow. (b) A fire clip whose shot points sideways (the Mixamo walk exported as a bow fire clip: its
    hands swing side to side) is turned at export with Face the Shot Forward on: clips.json gets turned_deg and its shot
    within 20 deg of forward; with the option off it is written as it is and warned. (c) A fire clip cut to half a step
    doesn't loop: the loop check warns. (d) Make Animations from Folder lists a fire clip with its release. (e) With
    CA_ANIMS_DIR: CA's own bow and javelin fire clips pass both checks."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import shutil
    ae = importlib.import_module(ADDON + ".core.anim_export")
    ms = importlib.import_module(ADDON + ".core.missile")
    cc = importlib.import_module(ADDON + ".core.clip_checks")
    pre = importlib.import_module(ADDON + ".core.presets")
    ob = importlib.import_module(ADDON + ".one_button")
    sets = importlib.import_module(ADDON + ".core.profile_loader").load_skeleton_profile(BONE_MAP_JSON).get("weapon_sets", {})
    problems, notes = [], []
    t0 = time.time()
    # (a) the weapon types
    p = fresh()
    for key, kind, fire_name in (("BOW", "bow", "standing aim recoil"), ("JAVELIN_SHIELD", "javelin", "javelin throw"),
                                 ("SLING", "sling", "sling hurl")):
        entry = pre.PRESETS[key]
        p.unit_preset = key
        ob.use_preset(p)
        fire_needed = any(it["role"] == "fire" and it["needed"] for it in entry["shopping"])
        if p.weapon_set != entry["weapon_set"] or sets.get(entry["weapon_set"], {}).get("missile") != kind \
                or ae.role_of(fire_name) != "fire" or not fire_needed or entry["copy_from"]["unit"] not in pre.plain_list(key):
            problems.append(f"{key}: Weapon {p.weapon_set}, missile {sets.get(entry['weapon_set'], {}).get('missile')}, "
                            f"'{fire_name}' read as '{ae.role_of(fire_name)}', fire needed {fire_needed}")
        notes.append(f"{key} -> {entry['copy_from']['name']} ({entry['copy_from']['table']})")
    if pre.guess_from_names(["Standing Aim Recoil.fbx", "Standing Draw Arrow.fbx"])[0] != ["BOW"]:
        problems.append(f"bow names guessed as {pre.guess_from_names(['Standing Draw Arrow.fbx'])}")
    # (b) a sideways shot, turned or warned
    p.unit_preset = "BOW"
    p.in_place_anim = True
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    act.name = "check_m2_fire_TW"
    folder = OUT / "anims" / "pharaoh"

    def export(clip_name):
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        return r, listed.get(clip_name + ".anim") or {}
    p.missile_face_forward = False
    r, off = export("check_m2_fire")
    shot0 = ((off.get("checks") or {}).get("missile") or {}).get("shot") or {}
    warned = [n for n in ms.check_notes(off) if "degrees to the" in n]
    p.missile_face_forward = True
    r2, on = export("check_m2_fire")
    shot1 = ((on.get("checks") or {}).get("missile") or {}).get("shot") or {}
    clip = ae.read_anim((folder / "check_m2_fire.anim").read_bytes())
    again = cc.missile(clip["bones"], clip["frames"], "fire", "bow", on.get("release"))
    if r != {"FINISHED"} or r2 != {"FINISHED"} or off.get("role") != "fire" or not shot0.get("off") or "turned_deg" in off \
            or not warned or abs(on.get("turned_deg") or 0) < cc.SHOT_DEG or abs(shot1.get("deg", 99)) > 1.0 \
            or abs((again.get("shot") or {}).get("deg", 99)) > 1.0:
        problems.append(f"sideways shot: off {shot0} turned {off.get('turned_deg')} warned {bool(warned)}; on "
                        f"turned {on.get('turned_deg')} -> {shot1}; the written clip {again.get('shot')}")
    turned = (f"a walk as a bow fire clip shoots {shot0.get('deg')} deg off: option off -> warned; on -> turned "
              f"{on.get('turned_deg')} deg, now {shot1.get('deg')} deg (written clip {(again.get('shot') or {}).get('deg')})")
    # (c) a clip that doesn't loop
    loop_full = ((on.get("checks") or {}).get("missile") or {}).get("loop") or {}
    f0, f1 = act.frame_range
    act.use_frame_range = True
    act.frame_start, act.frame_end = f0, f0 + max(4, int((f1 - f0) * 0.3))
    act.name = "check_m2_fire_half_TW"
    r3, half = export("check_m2_fire_half")
    loop_half = ((half.get("checks") or {}).get("missile") or {}).get("loop") or {}
    if not loop_half.get("off") or not any("jumps each time" in n for n in ms.check_notes(half)):
        problems.append(f"loop: a cut clip's gap {loop_half}, notes {ms.check_notes(half)}")
    loops = (f"hands end {loop_full.get('gap_cm')} cm from the start over the whole walk, {loop_half.get('gap_cm')} cm "
             f"when cut ({'warned' if loop_half.get('off') else 'not warned'})")
    act.use_frame_range = False
    # (d) Make Animations from Folder names the release
    clips = OUT / "missile2_clips"
    shutil.rmtree(clips, ignore_errors=True)
    clips.mkdir(parents=True)
    shutil.copy(MIXAMO_FBX, clips / "bow aim recoil.fbx")
    p = fresh()
    p.output_dir = str(OUT / "missile2_out")
    shutil.rmtree(OUT / "missile2_out", ignore_errors=True)
    p.batch_input_dir = str(clips)
    r4 = bpy.ops.tw_bridge.make_animations(weapon="BOW")
    summary = p.one_button_summary
    line = next((x for x in summary.splitlines() if "bow_aim_recoil" in x), "")
    if r4 != {"FINISHED"} or "the arrow leaves at" not in line:
        problems.append(f"Make Animations {r4}: '{line}' in {summary[:300]!r}")
    # (e) CA's own fire clips
    ca = "CA_ANIMS_DIR not set: CA's clips not checked"
    if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir():
        rows = []
        for stem, kind, rel in (("hu1_archer_bow_aim_fire_stand_01", "bow", None),
                                ("hu1_2hsp_moving_throw_stick_01", "javelin", None), ("hu1_2hsp_throw_torch_01", "javelin", None)):
            f = next(Path(CA_ANIMS_DIR).rglob(stem + ".anim"), None)
            if f is None:
                continue
            b = next((g.read_bytes() for g in (f.with_name(stem + ".anm.meta"), f.with_name(stem + ".meta")) if g.is_file()), b"")
            i = b.find(b"FIRE_POS")
            rel = struct.unpack_from("<f", b, i + 8 + 4)[0] if i > 0 else None
            clip = ae.read_anim(f.read_bytes())
            bind = ae.skeletons()["bind"]   # bones the file leaves out sit at their bind pose
            frames = [[(t if t is not None else tuple(bind[n][0]), q if q is not None else tuple(bind[n][1]))
                       for (n, _p), (t, q) in zip(clip["bones"], fr)] for fr in clip["frames"]]
            got = cc.missile(clip["bones"], frames, "fire", kind, rel)
            lp, sh = got.get("loop") or {}, got.get("shot") or {}
            rows.append(f"{stem}: loop {lp.get('gap_cm')} cm, shot {sh.get('deg')} deg at {rel and round(rel, 2)} s")
            if lp.get("off") or sh.get("off") or not sh:
                problems.append(rows[-1])
        ca = "CA's clips: " + "; ".join(rows) if rows else f"none of CA's fire clips found in {CA_ANIMS_DIR}"
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; {'; '.join(notes)}; {turned}; {loops}; Make Animations: {line.strip()}; {ca}"
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 32 (added by a separate AI, chariot2)
@check("32 chariot crew clips stay on the chariot")
def c_chariot_crew(name):
    """Added by a separate AI (roadmap D10 P1, builder "chariot2"; docs/designs/d10-chariots-and-mounts.md, "Build notes,
    round 5"). (a) The Mixamo walk exported as a Foot soldier still travels (nothing changed for foot units). (b) The same
    walk exported with Who moves = Chariot crew: animroot at the origin with no rotation in every frame, the body (its
    'root' bone) does not travel off, hips 0.8-1.0 m up (CA's crew: 0.91 m), clips.json says attached with the travel
    taken off, and the walk loses its walk role (a crewman doesn't walk). (c) A bow fire clip as Chariot crew keeps the
    release marker. (d) Make Animations from Folder as Chariot crew says so and points at the editor's Chariot and crew.
    (e) With CA_ANIMS_DIR: CA's own crew stand clip is already pinned (pinning changes nothing) and its hips are
    0.8-1.0 m."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import shutil
    ae = importlib.import_module(ADDON + ".core.anim_export")
    cc = importlib.import_module(ADDON + ".core.crew_clip")
    problems, notes = [], []
    t0 = time.time()
    p = fresh()
    p.in_place_anim = False
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"

    def export(stem):
        act.name = stem + "_TW"
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        clip = ae.read_anim((folder / f"{stem}.anim").read_bytes())
        return r, listed.get(stem + ".anim") or {}, clip

    def world(clip, k, bone):
        W = ae._worlds(clip["bones"], clip["frames"][k])
        return W[bone].to_translation()

    # (a) foot soldier: as before
    p.clip_body = "FOOT"
    r, foot, clip = export("check_c2_walk")
    roots = [fr[0][0] for fr in clip["frames"]]
    foot_m = math.hypot(roots[-1][0] - roots[0][0], roots[-1][2] - roots[0][2])
    if r != {"FINISHED"} or foot_m < 0.5 or "attached" in foot:
        problems.append(f"foot soldier: {r}, root travels {foot_m:.2f} m, entry {foot.get('attached')}")
    # (b) chariot crew
    p.clip_body = "CHARIOT"
    r, crew, clip = export("check_c2_crew_walk")
    n = len(clip["frames"])
    worst_t = max(max(abs(c) for c in fr[0][0]) for fr in clip["frames"])
    worst_q = max(1.0 - abs(fr[0][1][3]) for fr in clip["frames"])
    body = [world(clip, k, "root") for k in range(n)]
    drift = max(math.hypot(b.x - body[0].x, b.z - body[0].z) for b in body)
    end_drift = math.hypot(body[-1].x - body[0].x, body[-1].z - body[0].z)
    hips = sum(b.y for b in body) / n
    a = crew.get("attached") or {}
    if r != {"FINISHED"} or worst_t > 1e-4 or worst_q > 1e-4 or end_drift > 0.01 or drift > 0.3 \
            or not 0.8 <= hips <= 1.0 or a.get("travel_removed_m", 0) < 0.5 or crew.get("role"):
        problems.append(f"chariot crew: {r}, animroot off by {worst_t:.5f} m / {worst_q:.5f}, body moves {drift:.2f} m "
                        f"(ends {end_drift:.3f} m from its start), hips {hips:.2f} m, entry {a}, role {crew.get('role')!r}")
    notes.append(f"foot walk travels {foot_m:.2f} m; as crew: animroot fixed (worst {worst_t:.1e} m), the body sways "
                 f"{drift:.2f} m and ends {end_drift * 100:.1f} cm from its start, hips {hips:.2f} m, "
                 f"{a.get('travel_removed_m')} m of travel taken off, role {crew.get('role')!r}")
    # (c) the bow crewman's fire clip keeps the release marker
    p.in_place_anim = True
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    f0 = int(round(act.frame_range[0]))
    act.pose_markers.new("RELEASE").frame = f0 + 12
    r, fire, clip = export("check_c2_crew_bow_fire")
    if r != {"FINISHED"} or fire.get("role") != "fire" or fire.get("release_how") != "marked" \
            or abs((fire.get("release") or 0) - 12 / 20) > 1e-3 or "attached" not in fire \
            or max(max(abs(c) for c in fr[0][0]) for fr in clip["frames"]) > 1e-4:
        problems.append(f"bow fire as crew: {r}, role {fire.get('role')}, release {fire.get('release')} "
                        f"({fire.get('release_how')}), attached {fire.get('attached')}")
    notes.append(f"bow fire as crew: release {fire.get('release')} s ({fire.get('release_how')})")
    # (d) Make Animations from Folder as chariot crew
    clips = OUT / "chariot2_clips"
    shutil.rmtree(clips, ignore_errors=True)
    clips.mkdir(parents=True)
    shutil.copy(MIXAMO_FBX, clips / "standing idle.fbx")
    p = fresh()
    p.output_dir = str(OUT / "chariot2_out")
    shutil.rmtree(OUT / "chariot2_out", ignore_errors=True)
    p.batch_input_dir = str(clips)
    p.clip_body = "CHARIOT"
    r4 = bpy.ops.tw_bridge.make_animations(weapon="BOW")
    summary = p.one_button_summary
    made = json.loads((OUT / "chariot2_out" / "anims" / "pharaoh" / "clips.json").read_text())["clips"] \
        if (OUT / "chariot2_out" / "anims" / "pharaoh" / "clips.json").is_file() else []
    if r4 != {"FINISHED"} or "chariot crewman" not in summary or "Chariot and crew" not in summary \
            or not made or not all(c.get("attached") for c in made) or "Missing for a full unit: walk" in summary:
        problems.append(f"Make Animations {r4}: attached {[c.get('attached') for c in made]}; {summary[:400]!r}")
    # (e) CA's own crew clip
    ca = "CA_ANIMS_DIR not set: CA's crew clip not checked"
    f = next(Path(CA_ANIMS_DIR).rglob("hu1_wm_chariot01_bow2_stand_01.anim"), None) if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir() else None
    if f is not None:
        c = ae.read_anim(f.read_bytes())
        bind = ae.skeletons()["bind"]
        frames = [[(t if t is not None else tuple(bind[nm][0]), q if q is not None else tuple(bind[nm][1]))
                   for (nm, _p), (t, q) in zip(c["bones"], fr)] for fr in c["frames"]]
        before = [[(tuple(t), tuple(q)) for t, q in fr] for fr in frames]
        got = cc.pin(c["bones"], frames)
        moved = max(abs(a_ - b_) for f1, f2 in zip(before, frames) for (t1, q1), (t2, q2) in zip(f1, f2)
                    for a_, b_ in zip(t1 + q1, t2 + tuple(x * (1 if q1[3] * q2[3] >= 0 else -1) for x in q2)))
        ca = f"CA's {f.stem}: pinning moves it {moved:.1e}, hips {got.get('hips_m')} m"
        if moved > 1e-4 or not got.get("hips_m") or not 0.8 <= got["hips_m"][0] <= got["hips_m"][1] <= 1.0:
            problems.append(ca)
    elif CA_ANIMS_DIR:
        ca = f"CA's crew stand clip not found in {CA_ANIMS_DIR}"
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; {'; '.join(notes)}; Make Animations: {(summary.splitlines() or [''])[0][:80]}; {ca}"
        + (f"; problems: {problems}" if problems else ""))


@check("33 rider clips (Who moves: Rider)")
def c_rider(name):
    """Added by a separate AI (builder "cavalry", roadmap D10 P2b, docs/designs/cavalry.md). A Mixamo walk exported
    with "Clip is for: Rider" is written seated: the animroot stays at the origin (no travel), the hips sit at the
    saddle height measured on CA's rider walk (1.66 m) on every frame, the thighs, shins and kilt hold CA's seat, the
    upper body keeps the lean it has in the foot export, and every weapon bone stays where it was against the body
    part holding it. clips.json marks it seat "rider" and keeps its role (walk) though it doesn't travel. A Foot
    soldier export of the same clip is the plain walk, as before. (The editor's part, putting a rider clip on the
    CA rider clip's path, is tested in phar_scan/test_rider.py.)"""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Quaternion
    ae = importlib.import_module(ADDON + ".core.anim_export")
    rd = importlib.import_module(ADDON + ".core.rider")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"
    t0 = time.time()

    def export(stem, kind):
        p.clip_body = kind
        act.name = stem + "_TW"
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        return r, listed.get(stem + ".anim") or {}, ae.read_anim((folder / (stem + ".anim")).read_bytes())
    r1, foot, fa = export("check_rider_walk_foot", "FOOT")
    r2, ride, ra = export("check_rider_walk_seated", "RIDER")
    p.clip_body = "FOOT"
    problems = []
    if r1 != {"FINISHED"} or r2 != {"FINISHED"}:
        problems.append(f"export {r1} {r2}")
    names = [n for n, _p in ra["bones"]]
    par = [pp for _n, pp in ra["bones"]]

    def q(v):
        return Quaternion((v[3], v[0], v[1], v[2]))

    def under(fr, bone):   # (position, rotation) relative to the animroot
        chain, i = [], names.index(bone)
        while i > 0:
            chain.append(i)
            i = par[i]
        P, R = Vector((0, 0, 0)), Quaternion()
        for i in reversed(chain):
            P, R = P + R @ Vector(fr[i][0]), R @ q(fr[i][1])
        return P, R
    root_off = max(Vector(fr[0][0]).length + (1 - abs(q(fr[0][1]).w)) for fr in ra["frames"])
    hips = [fr[names.index("root")][0][1] for fr in ra["frames"]]
    legs = max(1 - abs(q(fr[names.index(b)][1]).dot(q(rd.SEAT_ROT[b]))) for fr in ra["frames"]
               for b in ("upperleg_left", "upperleg_right", "lowerleg_left", "skirt_back_0"))
    lean = max(1 - abs(under(f, "spine_0")[1].dot(under(g, "spine_0")[1])) for f, g in zip(ra["frames"], fa["frames"]))
    travel_foot = (Vector(fa["frames"][-1][0][0]) - Vector(fa["frames"][0][0][0])).length
    prop_cm = 0.0
    for b in [n for n in names if n.startswith("be_prop_")]:
        i = names.index(b)
        best = min(max(((under(f, a)[1].inverted() @ (Vector(f[i][0]) - under(f, a)[0]))
                        - (under(g, a)[1].inverted() @ (Vector(g[i][0]) - under(g, a)[0]))).length
                       for f, g in zip(ra["frames"], fa["frames"])) for a in rd.ANCHORS if a in names)
        prop_cm = max(prop_cm, best * 100)
    if root_off > 1e-4:
        problems.append(f"the animroot moves or turns ({root_off:.5f})")
    if not all(abs(h - rd.SEAT_HIPS[0][1]) < 0.02 for h in hips):
        problems.append(f"hips at {min(hips):.3f}-{max(hips):.3f} m, not {rd.SEAT_HIPS[0][1]} m")
    if legs > 1e-4:
        problems.append(f"legs off the seat pose ({legs:.5f})")
    if lean > 1e-3:
        problems.append(f"the upper body's lean changed ({lean:.5f})")
    if prop_cm > 1.0:
        problems.append(f"a weapon bone moved {prop_cm:.1f} cm against the hand holding it")
    if ride.get("seat") != "rider" or ride.get("role") != "walk" or ride.get("direction") != "still":
        problems.append(f"clips.json rider entry {({k: ride.get(k) for k in ('seat', 'role', 'direction')})}")
    if foot.get("seat") or foot.get("role") != "walk" or travel_foot < 0.5 or len(fa["frames"]) != len(ra["frames"]):
        problems.append(f"foot export: seat {foot.get('seat')} role {foot.get('role')} travel {travel_foot:.2f} m")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; foot walk travels {travel_foot:.2f} m; rider walk: animroot still, hips "
        f"{min(hips):.3f}-{max(hips):.3f} m, legs in CA's seat, upper body as made (worst {lean:.1e}), weapon bones "
        f"within {prop_cm:.2f} cm of their hands, clips.json seat {ride.get('seat')}, role {ride.get('role')}"
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 36 (added by a separate AI, missile3)
@check("36 fire while moving, shooting-stance transitions, Join Clips")
def c_missile3(name):
    """Added by a separate AI (roadmap D6 round 5, builder "missile3"; docs/designs/missile3.md). (a) Clip names give
    the roles moving fire, aim start and aim end (an aim_start clip is not an aim loop; a bow's aim recoil stays a fire
    clip). (b) A fire clip walking forward gets the role 'moving fire' in clips.json with its release and the missile
    checks; an aim clip that walks still gets no role. (c) Join Clips on three pieces cut from a clip (draw, aim,
    release; the release piece marked): the joined action's length (4-frame cross-fades), the RELEASE marker carried
    to the right frame, frames away from the seams equal to their source, the seams smoother than a hard cut, only
    the source actions' bones keyed; Start at Full Draw puts the release first; the operator; the joined clip exports
    as a fire clip released at the marker. (d) With CA_ANIMS_DIR: CA's own moving fire clip exported under a moving
    fire name gets that role and a release within 0.05 s of CA's FIRE_POS."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    ms = importlib.import_module(ADDON + ".core.missile")
    jc = importlib.import_module(ADDON + ".core.join_clips")
    ju = importlib.import_module(ADDON + ".join_ui")
    problems, notes = [], []
    t0 = time.time()
    # (a) names
    want = {"standing aim start": "aim start", "Standing_Aim_End": "aim end", "bow moving fire": "moving fire",
            "stand_to_shoot_stand": "aim start", "shoot_stand_to_combat_idle": "aim end", "aim_to_idle": "aim end",
            "standing aim recoil": "fire", "standing aim overdraw": "aim", "javelin throw moving": "moving fire"}
    got = {n: ae.role_of(n) for n in want}
    if got != want:
        problems.append(f"names: {got}")
    # (b) a fire clip that walks forward
    p = fresh()
    p.weapon_set = "pharaoh_bow"
    p.in_place_anim = False
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    walk = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"

    def export(act, clip_name):
        tgt.animation_data.action = act
        act.name = clip_name + "_TW"
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        return r, listed.get(clip_name + ".anim") or {}
    r, e = export(walk, "check_m3_fire")
    mv_ok = (r == {"FINISHED"} and e.get("direction") == "forward" and e.get("speed", 0) > ms.STILL_MPS
             and e.get("role") == "moving fire" and e.get("release") is not None
             and "loop" in ((e.get("checks") or {}).get("missile") or {}))
    r2, e2 = export(walk, "check_m3_aim_hold")
    if not mv_ok or e2.get("role") != "":
        problems.append(f"walking fire: role '{e.get('role')}' at {e.get('speed')} m/s {e.get('direction')}, release "
                        f"{e.get('release')}, checks {(e.get('checks') or {}).get('missile')}; walking aim role '{e2.get('role')}'")
    notes.append(f"a fire clip walking {e.get('speed', 0):.2f} m/s forward: role '{e.get('role')}', release "
                 f"{e.get('release')} s ({e.get('release_how')}); a walking aim clip: role '{e2.get('role')}'")
    # (c) Join Clips on three pieces of the in-place walk
    p.in_place_anim = True
    p.source_armature = src
    bpy.ops.tw_bridge.retarget_anim()
    base = tgt.animation_data.action
    f0 = int(round(base.frame_range[0]))

    def hands(act):
        bones, frames, _i = ae.sample_action(bpy.context, tgt, act)
        out = []
        for fr in frames:
            W = ae._worlds(bones, fr)
            out.append([W[h].to_translation() for h in ("hand_left", "hand_right")])
        return out
    whole = hands(base)   # the draw piece ends where the hands are furthest from the first frame: a real seam
    e_ = max(range(9, len(whole)), key=lambda i: max((whole[i][j] - whole[0][j]).length for j in range(2)))
    pieces = {}
    for key, a, b in (("draw", e_ - 9, e_), ("aim", 0, 5), ("release", 6, 19)):
        act = base.copy()
        act.name = f"check_m3_{key}_TW"
        act.use_frame_range = True
        act.frame_start, act.frame_end = f0 + a, f0 + b
        for m in list(act.pose_markers):
            act.pose_markers.remove(m)
        pieces[key] = act
    pieces["release"].pose_markers.new(ms.RELEASE_MARKER).frame = f0 + 10
    src_h = {k: hands(a) for k, a in pieces.items()}
    joined, rep = ju.join_actions(bpy.context, tgt, pieces["draw"], pieces["aim"], pieces["release"], full_draw=False)
    k_ = jc.BLEND_FRAMES
    n_want = 10 + 6 + 14 - 2 * k_
    rel_want = (10 - k_) + (6 - k_) + 4
    jh = hands(joined)
    mk = [(int(round(m.frame)) - rep["start"], m.name) for m in joined.pose_markers]
    same = max(max((jh[i][j] - src_h["draw"][i][j]).length for j in range(2)) for i in range(10 - k_))
    same = max(same, max(max((jh[rep["starts"][2] + k_ + i][j] - src_h["release"][k_ + i][j]).length for j in range(2))
                         for i in range(14 - k_)))

    def step(seq, i):
        return max((seq[i + 1][j] - seq[i][j]).length for j in range(2))
    cut = max((src_h["aim"][0][j] - src_h["draw"][-1][j]).length for j in range(2))   # the draw -> aim seam, cut hard
    s1 = rep["starts"][1]
    smooth = max(step(jh, i) for i in range(s1 - 1, s1 + k_))                       # ... and cross-faded
    keyed_ok = ae.keyed_bones(joined) == set().union(*(ae.keyed_bones(a) for a in pieces.values()))
    if (len(jh) != n_want or mk != [(rel_want, ms.RELEASE_MARKER)] or same > 0.001 or not keyed_ok
            or cut < 0.1 or smooth > 0.6 * cut):
        problems.append(f"join: {len(jh)} frames (want {n_want}), marker {mk} (want {rel_want}), {same * 100:.2f} cm from "
                        f"the source away from the seams, seam step {smooth * 100:.1f} cm (hard cut {cut * 100:.1f} cm), "
                        f"keyed bones the same {keyed_ok}")
    notes.append(f"joined draw 10 + aim 6 + release 14 frames into {len(jh)} (marker at frame {mk[0][0] if mk else None}, "
                 f"release {rep['release']:.2f} s {rep['release_how']}); the draw-to-aim seam moves a hand {smooth * 100:.1f} cm a "
                 f"frame at most, where a hard cut jumps {cut * 100:.1f} cm; away from the seams within {same * 100:.3f} cm of the source; hands end "
                 f"{rep['loop_gap_cm']} cm from the start")
    joined2, rep2 = ju.join_actions(bpy.context, tgt, pieces["draw"], pieces["aim"], pieces["release"], full_draw=True)
    if [w for w, _n in rep2["parts"]] != ["release", "draw", "aim"] or abs(rep2["release"] - 4 / 20) > 1e-6:
        problems.append(f"full draw: parts {rep2['parts']}, release {rep2['release']}")
    p.join_draw, p.join_aim, p.join_release, p.join_full_draw = None, pieces["aim"], pieces["release"], True
    select_only([tgt], tgt)
    r3 = bpy.ops.tw_bridge.join_fire_clip()
    made = tgt.animation_data.action
    r4, e4 = export(made, "check_m3_joined_fire")
    if r3 != {"FINISHED"} or e4.get("role") != "fire" or e4.get("release_how") != "marked" or abs(e4.get("release", -1) - 0.2) > 1e-3:
        problems.append(f"operator {r3}: {made.name} exported as role '{e4.get('role')}', release {e4.get('release')} "
                        f"({e4.get('release_how')})")
    notes.append(f"Start at Full Draw: {' + '.join(w for w, _n in rep2['parts'])}, release at {rep2['release']:.2f} s; the "
                 f"operator made {made.name}, exported as '{e4.get('role')}' released at {e4.get('release')} s")
    # (d) CA's own moving fire clip
    ca = "CA_ANIMS_DIR not set: CA's moving fire clip not checked"
    if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir():
        f = next(Path(CA_ANIMS_DIR).rglob("hu1_hippo_bow_moving_fire_fwd_01.anim"), None)
        meta = f.with_name("hu1_hippo_bow_moving_fire_fwd_01.anm.meta") if f else None
        if f is not None and meta.is_file():
            b = meta.read_bytes()
            i = b.find(b"FIRE_POS")
            ft = struct.unpack_from("<f", b, i + 8 + 4)[0]
            a = ae.apply_clip(bpy.context, tgt, ae.read_anim(f.read_bytes()), "check_m3_ca")
            r5, e5 = export(a, "check_m3_hippo_bow_moving_fire")
            ca = f"CA's hu1_hippo_bow_moving_fire_fwd_01: role '{e5.get('role')}', release {e5.get('release')} s (CA {ft:.3f})"
            if e5.get("role") != "moving fire" or abs((e5.get("release") or -9) - ft) > 0.05:
                problems.append(ca)
        else:
            ca = f"hu1_hippo_bow_moving_fire_fwd_01 not found in {CA_ANIMS_DIR}"
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; names {got}; {'; '.join(notes)}; {ca}" + (f"; problems: {problems}" if problems else ""))



# ---- 37 (added by a separate AI, builder "horse", D10 P3): your own horse on a game skeleton read from its file ----
@check("37 your own horse: a rig from a skeleton file; export, import and weights on it")
def c_horse_rig(name):
    t0 = time.time()
    p = fresh()
    ae = importlib.import_module(ADDON + ".core.anim_export")
    tr = importlib.import_module(ADDON + ".core.tw_rig")
    re_ = importlib.import_module(ADDON + ".core.rmv2_export")
    rm = importlib.import_module(ADDON + ".core.rmv2")
    ci = importlib.import_module(ADDON + ".core.ca_import")
    problems, notes = [], []
    # (a) humanoid01s' bind pose written as a skeleton file builds the add-on's own rig (the conversion is right)
    sk = ae.skeletons()
    hb = [tuple(b) for b in sk["humanoid01s"]["bones"]]
    hf = [(tuple(sk["bind"][n][0]), tuple(sk["bind"][n][1])) for n, _ in hb]
    hpath = OUT / "check_horse_humanoid01s.anim"
    ae.write_anim(hpath, "humanoid01s", hb, [hf, hf])
    r = bpy.ops.tw_bridge.add_rig_from_skeleton(filepath=str(hpath))
    rig = p.target_armature
    built = {b["name"]: Vector(b["head"]) for b in tr.rig_data()["bones"]}
    worst = max((rig.data.bones[n].head_local - h).length for n, h in built.items() if n in rig.data.bones) if rig else 9
    if r != {"FINISHED"} or set(built) != set(rig.data.bones.keys()) or worst > 2e-4:
        problems.append(f"humanoid01s from its file: {r}, {len(rig.data.bones) if rig else 0} bones, heads {worst * 1000:.2f} mm "
                        "from the built-in rig")
    notes.append(f"humanoid01s from a skeleton file: 75 bones, heads within {worst * 1000:.2f} mm of the built-in rig")
    # (b) a small quadruped skeleton (game axes, y up, +z forward): its own bone order, marker and tables
    p = fresh()
    Q = [("animroot", -1, (0, 0, 0)), ("root", 0, (0, 1.2, -0.5)), ("spine_0", 1, (0, 0.05, 0.4)), ("neck_0", 2, (0, 0.2, 0.6)),
         ("head", 3, (0, 0.4, 0.3)), ("upperarm_left", 2, (0.2, -0.3, 0.5)), ("hand_left", 5, (0, -0.8, 0)),
         ("leg_left_0", 1, (0.2, -0.2, 0)), ("foot_left", 7, (0, -0.9, 0)), ("tail_0", 1, (0, 0.1, -0.3))]
    qb, qf = [(n, par) for n, par, _ in Q], [(t, (0.0, 0.0, 0.0, 1.0)) for _, _, t in Q]
    qpath = OUT / "check_horse_testquad01.anim"
    ae.write_anim(qpath, "testquad01", qb, [qf, qf])
    r = bpy.ops.tw_bridge.add_rig_from_skeleton(filepath=str(qpath))
    rig = p.target_armature
    order = re_.bone_tables().get("testquad01")
    marker = bpy.data.objects.get("//skeleton//testquad01")
    if r != {"FINISHED"} or order != [n for n, _ in qb] or marker is None or marker.parent is not rig:
        problems.append(f"testquad01 rig: {r}, table {order}, marker {marker}")
    head_at = rig.data.bones["head"].head_local if rig else Vector()
    if (head_at - Vector((0, -0.8, 1.85))).length > 1e-3:
        problems.append(f"testquad01 head at {tuple(round(x, 3) for x in head_at)}, want (0, -0.8, 1.85)")
    humans = json.loads((Path(re_.__file__).parent.parent / "profiles" / "skeletons" / "pharaoh_bone_tables.json").read_text())
    if any(re_.bone_tables()[k] != humans[k] for k in ("humanoid01", "humanoid01s")):
        problems.append("the humanoid bone tables changed")

    def box(nm, loc, size, group, cuts):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
        o = bpy.context.object
        o.name, o.scale = nm, size
        bpy.ops.object.transform_apply(scale=True)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.subdivide(number_cuts=cuts)
        bpy.ops.object.mode_set(mode="OBJECT")
        if group:
            o.vertex_groups.new(name=group).add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
            o.parent = rig
            o.modifiers.new("Armature", "ARMATURE").object = rig
        o.data.materials.append(bpy.data.materials.new(nm + "_mat"))
        return o
    body = box("horse_body", (0, 0.3, 1.2), (0.5, 1.4, 0.5), "root", 6)
    head = box("horse_head", (0, -1.0, 1.9), (0.25, 0.5, 0.25), "head", 4)
    select_only([body, head], body)
    p.export_name, p.texture_size = "check_horse", "512"
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    folder = OUT / "textures"
    mf, sf = folder / "check_horse.rigid_model_v2", folder / "check_horse_standin.rigid_model_v2"
    if r != {"FINISHED"} or not mf.exists() or not sf.exists():
        return log("FAIL", name, f"Export Pharaoh Unit on the testquad01 rig: {r}; model {mf.exists()}, stand-in {sf.exists()}")
    m, s_ = rm.read(mf.read_bytes()), rm.read(sf.read_bytes())
    tris = [sum(len(x.indices) // 3 for x in lod.parts) for lod in m.lods]
    got = {}
    for part in m.lods[0].parts:
        v = part.vertices
        got[part.material.name] = sorted({order[int(b)] for b, w in zip(v["bone"].ravel(), v["weight"].ravel()) if w})
    if m.skeleton != "testquad01" or len(m.lods) != 4 or got != {"horse_body": ["root"], "horse_head": ["head"]}:
        problems.append(f"model: skeleton {m.skeleton}, {len(m.lods)} LODs, bones per part {got}")
    if s_.skeleton != "testquad01" or [l.level for l in s_.lods] != [4, 5]:
        problems.append(f"stand-in: skeleton {s_.skeleton}, levels {[l.level for l in s_.lods]}")
    notes.append(f"testquad01 (10 bones): model LODs {' / '.join(str(t) for t in tris)} triangles, each part on its bone by "
                 f"the file's order; stand-in {' / '.join(str(sum(len(x.indices) // 3 for x in l.parts)) for l in s_.lods)} (cut-down)")
    # (c) the model comes back as reference (CA's horse in real use); a new mesh takes its weights
    objs, inotes = ci.import_model(bpy.context, mf, rig)
    groups = sorted({g.name for o in objs for g in o.vertex_groups})
    mine = box("my_horse_head", (0, -1.0, 1.9), (0.27, 0.52, 0.27), None, 2)
    select_only([mine], mine)
    r2 = bpy.ops.tw_bridge.weights_from_ca()
    mg = sorted(g.name for g in mine.vertex_groups)
    if groups != ["head", "root"] or r2 != {"FINISHED"} or "head" not in mg:
        problems.append(f"import back: groups {groups} {inotes}; weights from it: {r2}, {mg}")
    notes.append(f"imported back on its bones ({', '.join(groups)}); Weights from CA Body gave a new mesh {', '.join(mg)}")
    # (d) a model on a skeleton the scene has no rig for is refused in words, not mapped onto the soldier's bones
    bad = bytearray(mf.read_bytes())
    bad[12:140] = b"nosuch01".ljust(128, b"\0")
    (OUT / "check_horse_nosuch01.rigid_model_v2").write_bytes(bytes(bad))
    try:
        ci.import_model(bpy.context, OUT / "check_horse_nosuch01.rigid_model_v2", rig)
        problems.append("a nosuch01 model was imported onto another rig")
    except ValueError as exc:
        if "Add Rig from Skeleton File" not in str(exc):
            problems.append(f"nosuch01: {exc}")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))

# ----------------------------------------------------------------------------- check 38 (added by a separate AI, chariotbody)
def _chariot_fixture(folder, rmv2, write_anim):
    """A CA-shaped chariot made here (no CA files needed): a 35-bone tech skeleton with wheels, pivot, pole and crew
    and horse attach points, and a weighted2 model of 2 parts with attach points and 3 detail levels."""
    import numpy as np
    folder = Path(folder)
    (folder / "tech").mkdir(parents=True, exist_ok=True)
    s = math.sqrt(0.5)
    # (name, parent, local t (game), local q xyzw)
    bones = [("animroot", -1, (0, 0, 0), (0, 0, 0, 1)), ("root", 0, (0, 0.0, 0), (0, 0, 0, 1)),
             ("pivot_0", 1, (0, 0.55, 0.8), (0, 0, 0, 1)), ("pole_0", 2, (0, 0, 0.6), (0, 0, 0, 1)),
             ("pole_1", 3, (0, 0.1, 0.9), (0, 0, 0, 1)), ("yoke", 4, (0, 0.3, 0.6), (0, 0, 0, 1)),
             ("wheel_left_0", 1, (0.82, 0.37, 0), (0, 0, s, s)), ("wheel_right_0", 1, (-0.82, 0.37, 0), (0, 0, -s, s)),
             ("axle", 1, (0, 0.37, 0), (0, 0, 0, 1)), ("body", 1, (0, 0.45, -0.1), (0, 0, 0, 1))]
    for k in range(3):
        bones.append((f"ap_crewposition_{k}", 9, (0.3 - 0.3 * k, 0.05, -0.2), (0, 0, 0, 1)))
    for k in range(2):
        bones.append((f"ap_draughtposition_{k}", 5, (0.6 - 1.2 * k, -0.4, 0.2), (0, 0, 0, 1)))
    k = 0
    while len(bones) < 35:
        bones.append((f"detail_{k}", 9, (0.05 * k, 0.6, -0.3), (0, 0, 0, 1)))
        k += 1
    names = [(n, p) for n, p, _t, _q in bones]
    frame = [(t, q) for _n, _p, t, q in bones]
    write_anim(folder / "tech" / "test_chariot_01.anim", "tombchariot01", names, [frame, frame], fps=20)
    # bind world positions (game)
    W = []
    for n, p, t, q in bones:
        x, y, z, w = q
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = R, t
        W.append(W[p] @ M if p >= 0 else M)
    idx = {n: i for i, (n, _p) in enumerate(names)}

    def box(c, half):
        cx, cy, cz = c
        hx, hy, hz = half
        v = np.array([[cx + sx * hx, cy + sy * hy, cz + sz * hz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
        f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        tris = [t for a, b, c2, d in f for t in ((a, b, c2), (a, c2, d))]
        return v, np.array(tris)

    def wheel(cx, cy, r, w, seg):
        ang = np.linspace(0, 2 * math.pi, seg, endpoint=False)
        ring = [[cx + sx * w, cy + r * math.sin(a), r * math.cos(a)] for sx in (-1, 1) for a in ang]
        v = np.array(ring + [[cx - w, cy, 0], [cx + w, cy, 0]])
        tris = []
        for i in range(seg):
            j = (i + 1) % seg
            tris += [(i, j, seg + j), (i, seg + j, seg + i), (2 * seg, j, i), (2 * seg + 1, seg + i, seg + j)]
        return v, np.array(tris)

    def rec(parts):
        vs, ts, bs = [], [], []
        off = 0
        for v, t, bone in parts:
            vs.append(v)
            ts.append(t + off)
            bs += [idx[bone]] * len(v)
            off += len(v)
        v = np.concatenate(vs)
        r = np.zeros(len(v), rmv2.VERTEX_DTYPES[rmv2.VERTEX_WEIGHTED2])
        r["pos"][:, :3] = v.astype(np.float16)
        r["bone"][:, 0] = bs
        r["bone"][:, 1] = bs
        r["weight"][:, 0] = 255
        n = v - v.mean(0)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        r["normal"] = rmv2.pack_unit(n)
        r["uv"][:, 0] = (v[:, 0] * 0.3 + 0.5).astype(np.float16)
        r["uv"][:, 1] = (v[:, 2] * 0.2 + 0.5).astype(np.float16)
        r["tangent"] = rmv2.pack_unit(np.tile([1.0, 0, 0], (len(v), 1)))
        r["bitangent"] = rmv2.pack_unit(np.tile([0, 0, 1.0], (len(v), 1)))
        return r, np.concatenate(ts)[:, [0, 2, 1]].ravel().astype("<u2")

    ident = b"".join(np.array(r, "<f4").tobytes() for r in ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0)))

    def part(name, pieces, tex):
        p = rmv2.Part(material_type=rmv2.MATERIAL_WEIGHTED, shader_name=b"default_dry\0")
        p.material = rmv2.Material(vertex_type=rmv2.VERTEX_WEIGHTED2, name=name)
        p.material.attachments = [(n, ident, idx[n]) for n in ("ap_crewposition_0", "ap_crewposition_1",
                                                               "ap_draughtposition_0", "pivot_0")]
        p.material.textures = [(rmv2.TEX_DIFFUSE, f"warmachines/chariot/test_chariot/tex/{tex}_diffuse.dds"),
                               (rmv2.TEX_NORMAL, f"warmachines/chariot/test_chariot/tex/{tex}_normal.dds")]
        p.material.ints = [(0, 0)]
        p.vertices, p.indices = rec(pieces)
        pos = p.vertices["pos"][:, :3].astype(np.float32)
        p.bbox = tuple(float(x) for x in np.concatenate([pos.min(0), pos.max(0)]))
        return p

    model = rmv2.Model(version=7, skeleton="test_chariot_01")
    for level, (dist, seg) in enumerate(((30.0, 32), (80.0, 12), (250.0, 6))):
        lod = rmv2.Lod(distance=dist, level=level, quality=2 if level == 0 else 0, pad=b"\0\0\0")
        bv, bt = box((0, 0.75, -0.1), (0.55, 0.3, 0.45))
        pv, pt = box((0, 0.6, 1.6), (0.04, 0.04, 1.0))
        lod.parts.append(part("test_chariot_01_part1", [(bv, bt, "body"), (pv, pt, "pole_0")], "test_chariot_01"))
        lv, lt = wheel(0.82, 0.37, 0.37, 0.04, seg)
        rv, rt = wheel(-0.82, 0.37, 0.37, 0.04, seg)
        lod.parts.append(part("test_chariot_01_part2", [(lv, lt, "wheel_left_0"), (rv, rt, "wheel_right_0")],
                              "test_chariot_props"))
        model.lods.append(lod)
    (folder / "test_chariot_01.rigid_model_v2").write_bytes(rmv2.write(model))
    return {"bones": names, "worlds": W, "model": folder / "test_chariot_01.rigid_model_v2",
            "lod_tris": [sum(len(p.indices) // 3 for p in l.parts) for l in model.lods], "ca": model}


@check("38 chariot body on CA's chariot skeleton")
def c_chariot_body(name):
    """Added by a separate AI (roadmap D10 P3, builder "chariotbody"; docs/designs/chariotbody.md). A CA-shaped chariot
    is made here. Import CA Chariot: the rig has all 35 bones at their bind places (under 0.1 mm), the meshes are on
    CA's bones. The body is widened 10 %, an unweighted piece and a piece parented to the left wheel bone are added.
    Export Chariot Body: the file reads back as RMV2 7 with CA's skeleton name, CA's 3 detail levels at CA's distances
    (later levels within 15 points of CA's share of triangles), 2 bone weights summing to 255 on every vertex, bones
    inside the skeleton, CA's attach points and texture paths in every part; the wheels stay on the wheel bones, the
    hub piece on wheel_left_0, the unweighted piece takes a chariot bone; the _chariot.json is written. A rig bone
    moved 5 mm is refused."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Matrix
    import numpy as np
    cb = importlib.import_module(ADDON + ".core.chariot_body")
    rmv2 = importlib.import_module(ADDON + ".core.rmv2")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    problems, t0 = [], time.time()
    p = fresh()
    fx = _chariot_fixture(OUT / "check_chariot_ca", rmv2, ae.write_anim)
    r = bpy.ops.tw_bridge.import_ca_chariot(filepath=str(fx["model"]))
    rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
    if r != {"FINISHED"} or rig is None:
        return log("FAIL", name, f"Import CA Chariot: {r}")
    worst = max((rig.data.bones[n].head_local - ae.C @ Vector(W[:3, 3])).length for (n, _p), W in zip(fx["bones"], fx["worlds"]))
    if len(rig.data.bones) != 35 or worst > 1e-4:
        problems.append(f"rig: {len(rig.data.bones)} bones, worst bind place {worst * 1000:.3f} mm")
    meshes = cb.meshes_of(rig)
    groups = sorted(sorted(vg.name for vg in m.vertex_groups) for m in meshes)
    if groups != [["body", "pole_0"], ["wheel_left_0", "wheel_right_0"]]:
        problems.append(f"imported meshes' bones {groups}")
    body = next(m for m in meshes if m.name.endswith("part1"))
    for v in body.data.vertices:
        v.co.x *= 1.1
    bpy.ops.mesh.primitive_cube_add(size=0.2, location=(0, -1.3, 0.1))   # game (0, 0.1, 1.3): beside the pole
    loose = bpy.context.active_object
    loose.parent = rig
    bpy.ops.mesh.primitive_cube_add(size=0.1, location=(0, 0, 0))
    hub = bpy.context.active_object
    hub.parent, hub.parent_type, hub.parent_bone = rig, "BONE", "wheel_left_0"
    hub.matrix_world = Matrix.Translation(rig.data.bones["wheel_left_0"].head_local)
    bpy.context.view_layer.update()
    select_only([rig], rig)
    r = bpy.ops.tw_bridge.export_chariot_body(name="check_chariot_body")
    folder = Path(p.output_dir) / "chariot"
    f, man = folder / "check_chariot_body.rigid_model_v2", folder / "check_chariot_body_chariot.json"
    if r != {"FINISHED"} or not f.is_file() or not man.is_file():
        return log("FAIL", name, f"Export Chariot Body: {r}; files {[x.name for x in folder.glob('*')] if folder.is_dir() else []}")
    m = rmv2.read(f.read_bytes())
    ca = fx["ca"]
    if m.version != 7 or m.skeleton != ca.skeleton:
        problems.append(f"header: version {m.version}, skeleton {m.skeleton!r} (CA {ca.skeleton!r})")
    if [(l.distance, l.level) for l in m.lods] != [(l.distance, l.level) for l in ca.lods]:
        problems.append(f"detail levels {[(l.distance, l.level) for l in m.lods]}")
    tris = [sum(len(q.indices) // 3 for q in l.parts) for l in m.lods]
    for i in range(1, len(tris)):
        ours, theirs = tris[i] / tris[0], fx["lod_tris"][i] / fx["lod_tris"][0]
        if abs(ours - theirs) > 0.15:
            problems.append(f"level {i + 1}: {ours:.0%} of the triangles, CA {theirs:.0%}")
    def _nm(x):
        return x if isinstance(x, str) else rmv2._cstr(x)
    ca_att = [_nm(a[0]) for a in ca.lods[0].parts[0].material.attachments]
    for l in m.lods:
        for q in l.parts:
            v = q.vertices
            if q.material.vertex_type != rmv2.VERTEX_WEIGHTED2 or v is None:
                problems.append(f"{q.material.name}: vertex type {q.material.vertex_type}")
                continue
            if set(v["weight"].astype(int).sum(1).tolist()) != {255} or int(v["bone"].max()) >= 35:
                problems.append(f"{q.material.name}: weights or bones out of range")
            if [_nm(a[0]) for a in q.material.attachments] != ca_att or not q.material.texture(0):
                problems.append(f"{q.material.name}: attach points or textures lost")
    names = [b for b, _p in fx["bones"]]
    allv = np.concatenate([q.vertices for q in m.lods[0].parts])
    pos, b0 = allv["pos"][:, :3].astype(float), allv["bone"][:, 0]
    wheel = (np.abs(pos[:, 0]) > 0.75) & (pos[:, 1] < 0.8) & (np.abs(pos[:, 2]) < 0.4)
    on_wheels = sorted({names[i] for i in b0[wheel]})
    near = (np.abs(pos[:, 2] - 1.3) < 0.11) & (np.abs(pos[:, 0]) < 0.11) & (np.abs(pos[:, 1] - 0.1) < 0.11)
    loose_on = sorted({names[i] for i in b0[near]})
    if not on_wheels or not set(on_wheels) <= {"wheel_left_0", "wheel_right_0"}:
        problems.append(f"wheel vertices on {on_wheels}")
    if not loose_on or not set(loose_on) <= set(names):
        problems.append(f"the unweighted piece on {loose_on}")
    hub_part = next((q for q in m.lods[0].parts if q.material.name.startswith(hub.name)), None)
    hub_on = sorted({names[i] for i in hub_part.vertices["bone"][:, 0]}) if hub_part else []
    if hub_on != ["wheel_left_0"]:
        problems.append(f"the piece parented to wheel_left_0 is on {hub_on}")
    res = json.loads(man.read_text(encoding="utf-8"))
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones["ap_crewposition_1"]
    eb.head.x += 0.005
    eb.tail.x += 0.005
    bpy.ops.object.mode_set(mode="OBJECT")
    try:
        cb.export_chariot(bpy.context, rig, folder / "check_chariot_moved.rigid_model_v2")
        problems.append("a bone moved 5 mm was not refused")
        refused = ""
    except cb.ChariotError as exc:
        refused = str(exc)[:60]
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; rig 35 bones (worst {worst * 1000:.3f} mm); exported {tris} triangles at "
        f"{[l.distance for l in m.lods]} m (CA {fx['lod_tris']}); wheels on {on_wheels}, loose piece on {loose_on}, hub on "
        f"{hub_on}; json warnings {res['warnings']}; moved bone: '{refused}...'" + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 39 (added by a separate AI, polish)
@check("39 shopping lists for missile transitions, chariot crews and riders")
def c_polish_lists(name):
    """Added by a separate AI (builder "polish", round 6; docs/designs/polish.md part 1). (a) The bow and javelin lists
    have 'nice to have' lines for fire while moving, aim start and aim end, the sling's only aim start and aim end
    (CA's sling tables have no fire while moving), and the names they suggest are read as those roles. (b) With Who
    moves = Chariot crew the list asks for no walk, run or death; a stand, an idle and a shield-up clip in a folder each
    tick their own line (shield up before idle, as the unit editor's crew autofill sorts them); a bow crewman misses
    only the fire. (c) With Who moves = Rider: stand, walk, run and attack are needed, deaths not; foot lists and the
    old call forms are unchanged. (d) With MIXAMO_CLIPS_DIR: Make Animations from Folder with Who moves = Rider writes
    seated clips, names the rider in its summary, gives the horsemen next step and asks for no death."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import shutil
    pre = importlib.import_module(ADDON + ".core.presets")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    problems, notes = [], []
    t0 = time.time()
    # (a) missile lines
    for key, want in (("BOW", {"moving fire", "aim start", "aim end"}), ("JAVELIN_SHIELD", {"moving fire", "aim start", "aim end"}),
                      ("SLING", {"aim start", "aim end"})):
        extra = {it["role"] for it in pre.shopping(key) if it["role"] in ("moving fire", "aim start", "aim end")}
        lines = [it for it in pre.shopping(key) if it["role"] in want]
        if extra != want or any(it["needed"] or it["names"] or not it["example"].startswith("e.g.") for it in lines):
            problems.append(f"{key}: transition lines {sorted(extra)}")
    named = {n: ae.role_of(n) for n in ("bow aim start", "bow aim end", "javelin moving fire")}
    if named != {"bow aim start": "aim start", "bow aim end": "aim end", "javelin moving fire": "moving fire"}:
        problems.append(f"suggested names read as {named}")
    # (b) chariot crew
    crew = {it["role"] for it in pre.shopping("BOW", "CHARIOT")}
    if crew & {"walk", "run", "death"} or "fire" not in crew:
        problems.append(f"crew list roles {sorted(crew)}")
    folder = OUT / "polish_crew_clips"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for f in ("Sword And Shield Idle.fbx", "Sword And Shield Block Idle.fbx", "Bow Stand.fbx"):
        (folder / f).write_bytes(b"")
    rows = pre.checklist(folder, "BOW", ae.role_of, "CHARIOT")
    got = {it["what"].split(" (")[0]: it["have"] for it in rows if it["role"] == "stand"}
    want = {"standing on the chariot": ["Bow Stand.fbx"], "a standing idle": ["Sword And Shield Idle.fbx"],
            "standing with the shield up": ["Sword And Shield Block Idle.fbx"]}
    if got != want:
        problems.append(f"crew ticks {got}")
    miss_crew = pre.missing_roles("BOW", ["stand"], "CHARIOT")
    if miss_crew != ["fire"]:
        problems.append(f"crew missing {miss_crew}")
    # (c) rider, and foot unchanged
    miss_rider = pre.missing_roles("SWORD_SHIELD", ["stand"], "RIDER")
    if miss_rider != ["walk", "run", "attack"]:
        problems.append(f"rider missing {miss_rider}")
    if pre.missing_roles("SWORD_SHIELD", ["stand"]) != pre.missing_roles("SWORD_SHIELD", ["stand"], "FOOT") \
            or "death" not in pre.missing_roles("SWORD_SHIELD", ["stand"]):
        problems.append("the foot list changed")
    txt = pre.plain_list("BOW", body="RIDER")
    if "(rider)" not in txt or "horsemen" not in txt or "horse archers" not in txt.lower():   # round 8 ("horsearcher"): riders shoot now
        problems.append("the rider's plain list doesn't say what it is for")
    notes.append(f"crew list {len(pre.shopping('BOW', 'CHARIOT'))} lines, ticks {sum(1 for v in got.values() if v)} of 3 "
                 f"stand lines; crew misses {miss_crew}, rider misses {miss_rider}")
    # (d) Make Animations from Folder, Who moves = Rider
    if need(MIXAMO_CLIPS_DIR):
        clips = OUT / "polish_rider_clips"
        shutil.rmtree(clips, ignore_errors=True)
        shutil.copytree(MIXAMO_CLIPS_DIR, clips)
        p = fresh()
        p.output_dir = str(OUT / "polish_rider_out")
        shutil.rmtree(OUT / "polish_rider_out", ignore_errors=True)
        p.batch_input_dir = str(clips)
        p.clip_body = "RIDER"
        ta = time.time()
        r = bpy.ops.tw_bridge.make_animations(weapon="SWORD_SHIELD")
        ta = time.time() - ta
        cj = OUT / "polish_rider_out" / "anims" / "pharaoh" / "clips.json"
        listed = json.loads(cj.read_text()).get("clips", []) if cj.exists() else []
        summary = p.one_button_summary
        first = summary.splitlines()[0] if summary else ""
        if r != {"FINISHED"} or not listed or not all(c.get("seat") == "rider" for c in listed) \
                or "(rider)" not in first or "horsemen" not in summary or ("Missing" in summary and "death" in summary.split("Missing", 1)[1].splitlines()[0]):
            problems.append(f"Make Animations as Rider {r}: {len(listed)} clip(s), seats {[c.get('seat') for c in listed]}; "
                            f"summary {summary[:400]!r}")
        notes.append(f"Make Animations as Rider {ta:.1f}s: {len(listed)} seated clip(s); '{first[:70]}'")
        p.clip_body = "FOOT"
    else:
        notes.append("MIXAMO_CLIPS_DIR not set: Make Animations as Rider not run")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 40 (added by a separate AI, realdata)
def _eff_weights(rm, v):
    """[{bone: weight}] per vertex, as the game reads the vertex (rmv2.weights)."""
    out = []
    for bb, w in zip(v["bone"].tolist(), rm.weights(v).tolist()):
        d = {}
        for bi, wi in zip(bb, w):
            if wi > 0:
                d[bi] = d.get(bi, 0.0) + wi
        out.append(d)
    return out


def _weights_match(rm, ca_v, our_v, tol=2.5 / 255):
    """(worst difference over CA's vertices, how many differ by more than tol): each CA vertex against the best of our
    vertices at the same place (CA has co-located vertices with different weights, so the nearest one is not enough)."""
    from mathutils.kdtree import KDTree
    ce, oe = _eff_weights(rm, ca_v), _eff_weights(rm, our_v)
    kd = KDTree(len(our_v))
    for i, p in enumerate(our_v["pos"][:, :3].astype(float)):
        kd.insert(p, i)
    kd.balance()
    worst, bad = 0.0, 0
    for i, p in enumerate(ca_v["pos"][:, :3].astype(float)):
        hits = kd.find_range(p, 1e-4) or [kd.find(p)]
        best = min(max(abs(ce[i].get(k, 0.0) - oe[j].get(k, 0.0)) for k in set(ce[i]) | set(oe[j])) for _c, j, _d in hits)
        worst, bad = max(worst, best), bad + (best > tol)
    return worst, bad


@check("40 real CA chariots and horses")
def c_real_data(name):
    """Added by a separate AI (round 7, builder "realdata"; docs/designs/realdata.md). (a) Always: a weighted2 chariot
    part with CA's one-byte blends (bytes (127, 0) and (191, 255): the game reads 0.50/0.50 and 0.75/0.25) imports
    with those splits and exports them back; Add Pharaoh Horse Rig builds horse01 (99 bones, CA's order, marker,
    Target Rig) and a box on it exports with CA's horse distances 15/30/45/1000 m and horse attach points. (b) With
    CA_REAL_DIR: every CA chariot there (chariot.json) goes through Import CA Chariot -> Export Chariot Body unchanged:
    CA's skeleton name, bone count (35, the oxen 36), every vertex's bones and weights as CA's (within 2.5/255), CA's
    LOD distances, triangles per LOD within 5 % of CA's; every CA horse model there (parts.json) imports on the
    built-in horse rig (bones within horse01's 0-44) and exports back with skeleton horse01, its bones and weights as
    CA's, 4 LODs at 15/30/45/1000 m; Weights from CA Body gives a new mesh horse bones. Without it: INFO."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    cb = importlib.import_module(ADDON + ".core.chariot_body")
    rm = importlib.import_module(ADDON + ".core.rmv2")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    gs = importlib.import_module(ADDON + ".core.game_skeleton")
    ci = importlib.import_module(ADDON + ".core.ca_import")
    rx = importlib.import_module(ADDON + ".core.rmv2_export")
    problems, notes, t0 = [], [], time.time()
    # (a1) CA's one-byte blends: make the check-38 chariot and blend a few pole vertices the way CA's files do
    p = fresh()
    folder = OUT / "check_realdata_chariot"
    fx = _chariot_fixture(folder, rm, ae.write_anim)
    m = rm.read(fx["model"].read_bytes())
    names = [b for b, _p in fx["bones"]]
    body, pole = names.index("body"), names.index("pole_0")
    blends = ((127, 0, 0.5), (191, 255, 0.75), (229, 0, 0.9))
    for lod in m.lods:
        v = lod.parts[0].vertices
        on_pole = np.nonzero(v["bone"][:, 0] == pole)[0][:len(blends)]
        for vi, (w0, w1, _f) in zip(on_pole, blends):
            v["bone"][vi] = (body, pole)
            v["weight"][vi] = (w0, w1)
    fx["model"].write_bytes(rm.write(m))
    r = bpy.ops.tw_bridge.import_ca_chariot(filepath=str(fx["model"]))
    rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
    if r != {"FINISHED"} or rig is None:
        return log("FAIL", name, f"Import CA Chariot on the blended fixture: {r}")
    mesh = next(o for o in cb.meshes_of(rig) if o.name.endswith("part1"))
    gb, gp = mesh.vertex_groups["body"].index, mesh.vertex_groups["pole_0"].index
    got = []
    for vi, (_w0, _w1, f) in zip(on_pole, blends):
        ws = {g.group: g.weight for g in mesh.data.vertices[int(vi)].groups}
        got.append((round(ws.get(gb, 0.0), 3), round(ws.get(gp, 0.0), 3)))
        if abs(ws.get(gb, 0.0) - f) > 0.01 or abs(ws.get(gp, 0.0) - (1 - f)) > 0.01:
            problems.append(f"blend bytes {_w0}/{_w1}: imported body {ws.get(gb, 0.0):.3f} pole {ws.get(gp, 0.0):.3f}, "
                            f"want {f:.2f}/{1 - f:.2f}")
    out = Path(p.output_dir) / "chariot" / "check_realdata_blend.rigid_model_v2"
    cb.export_chariot(bpy.context, rig, out)
    worst, bad = _weights_match(rm, rm.read(fx["model"].read_bytes()).lods[0].parts[0].vertices,
                                np.concatenate([q.vertices for q in rm.read(out.read_bytes()).lods[0].parts]))
    if bad:
        problems.append(f"blended fixture exported: {bad} vertices off CA's weights (worst {worst * 255:.1f}/255)")
    notes.append(f"CA-style one-byte blends imported as {got} and exported back (worst {worst * 255:.1f}/255)")
    # (a2) the built-in horse rig
    p = fresh()
    r = bpy.ops.tw_bridge.add_pharaoh_horse_rig()
    hr = p.target_armature
    order = json.loads(hr.data[gs.ORDER_PROP]) if hr else []
    if r != {"FINISHED"} or hr is None or len(order) != 99 or order[:2] != ["animroot", "root"] \
            or bpy.data.objects.get("//skeleton//horse01") is None or rx.bone_tables().get("horse01") != order:
        problems.append(f"Add Pharaoh Horse Rig: {r}, {len(order)} bones, table {'horse01' in rx.bone_tables()}")
    else:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1.4))
        bx = bpy.context.object
        bx.scale = (0.4, 1.2, 0.4)
        bpy.ops.object.transform_apply(scale=True)
        bx.vertex_groups.new(name="spine_1").add(list(range(len(bx.data.vertices))), 1.0, "REPLACE")
        bx.parent = hr
        bx.modifiers.new("Armature", "ARMATURE").object = hr
        bx.data.materials.append(bpy.data.materials.new("check_horse_box"))
        res = rx.export_model(bpy.context, [bx], hr, OUT / "check_realdata_horse_box.rigid_model_v2", "horse01")
        hb = rm.read((OUT / "check_realdata_horse_box.rigid_model_v2").read_bytes())
        att = [rm._cstr(a[0]) if isinstance(a[0], bytes) else a[0] for a in hb.lods[0].parts[0].material.attachments]
        if hb.skeleton != "horse01" or [l.distance for l in hb.lods] != [15.0, 30.0, 45.0, 1000.0] \
                or att != ["root", "spine_1", "spine_2", "head", "clav_left", "clav_right"] \
                or {order[int(b)] for b in hb.lods[0].parts[0].vertices["bone"][:, 0]} != {"spine_1"}:
            problems.append(f"horse box: {hb.skeleton}, {[l.distance for l in hb.lods]} m, attach {att}")
        notes.append(f"Add Pharaoh Horse Rig: 99 bones; a box on spine_1 exports on horse01 at "
                     f"{'/'.join(f'{l.distance:g}' for l in hb.lods)} m with CA's 6 horse attach points")
    # (b) CA's own files
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    if real is None or not real.is_dir():
        log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
            + (f"; problems: {problems}" if problems else ""))
        return log("INFO", name, "CA_REAL_DIR not set: CA's own chariots and horses were not compared (fill it in with "
                                 "the folder the unit editor's Copy chariot / Copy CA's horse for Blender wrote)")
    chariots = sorted(real.rglob("chariot.json"))
    for man in chariots:
        p = fresh()
        unit = man.parent.name
        try:
            info = json.loads(man.read_text(encoding="utf-8"))
            r = bpy.ops.tw_bridge.import_ca_chariot(filepath=str(man))
            rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
            if r != {"FINISHED"} or rig is None:
                problems.append(f"{unit}: Import CA Chariot {r}")
                continue
            out = Path(p.output_dir) / "chariot" / f"check_real_{unit}.rigid_model_v2"
            cb.export_chariot(bpy.context, rig, out)
            ca, me = rm.read((man.parent / info["file"]).read_bytes()), rm.read(out.read_bytes())
            sk = gs.read_skeleton((man.parent / info["tech"]).read_bytes())
            ca_tris = [sum(len(q.indices) // 3 for q in l.parts) for l in ca.lods]
            tris = [sum(len(q.indices) // 3 for q in l.parts) for l in me.lods]
            worst, bad = _weights_match(rm, np.concatenate([q.vertices for q in ca.lods[0].parts]),
                                        np.concatenate([q.vertices for q in me.lods[0].parts]))
            blended = sum(1 for d in _eff_weights(rm, np.concatenate([q.vertices for q in ca.lods[0].parts])) if len(d) > 1)
            why = []
            if me.skeleton != ca.skeleton or len(rig.data.bones) != len(sk["bones"]):
                why.append(f"skeleton {me.skeleton!r} ({len(rig.data.bones)} bones), CA {ca.skeleton!r} ({len(sk['bones'])})")
            if [l.distance for l in me.lods] != [l.distance for l in ca.lods]:
                why.append(f"LODs {[l.distance for l in me.lods]} m, CA {[l.distance for l in ca.lods]}")
            if any(abs(a - b) > 0.05 * b for a, b in zip(tris, ca_tris)):
                why.append(f"triangles {tris}, CA {ca_tris}")
            if bad:
                why.append(f"{bad} vertices off CA's weights (worst {worst * 255:.1f}/255)")
            if why:
                problems.append(f"{unit}: " + ", ".join(why))
            notes.append(f"{unit}: {len(sk['bones'])} bones, {blended} blended vertices kept (worst "
                         f"{worst * 255:.1f}/255), {'/'.join(str(t) for t in tris)} triangles at "
                         f"{'/'.join(f'{l.distance:g}' for l in me.lods)} m")
        except Exception as exc:
            problems.append(f"{unit}: {type(exc).__name__}: {exc}")
    horses = 0
    for man in sorted(real.rglob("parts.json")):
        try:
            data = json.loads(man.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if data.get("skeleton") != "horse01":
            continue
        for mdl in data.get("models", []):
            f = man.parent / mdl["file"]
            if not f.is_file():
                continue
            p = fresh()
            bpy.ops.tw_bridge.add_pharaoh_horse_rig()
            arm = p.target_armature
            order = json.loads(arm.data[gs.ORDER_PROP])
            try:
                objs, inotes = ci.import_model(bpy.context, f, arm, slot=mdl.get("slot", ""), editable=True)
                out = OUT / f"check_real_horse_{man.parent.name}_{f.stem}.rigid_model_v2"
                rx.export_model(bpy.context, objs, arm, out, "horse01")
                ca, me = rm.read(f.read_bytes()), rm.read(out.read_bytes())
                worst, bad = _weights_match(rm, ca.lods[0].parts[0].vertices,
                                            np.concatenate([q.vertices for q in me.lods[0].parts]))
                used = sorted({int(b) for q in me.lods[0].parts for b in q.vertices["bone"][rm.weights(q.vertices) > 0]})
                why = []
                if me.skeleton != "horse01" or [l.distance for l in me.lods] != [15.0, 30.0, 45.0, 1000.0]:
                    why.append(f"skeleton {me.skeleton}, LODs {[l.distance for l in me.lods]}")
                if bad or inotes or (used and used[-1] > 44):
                    why.append(f"{bad} vertices off CA's weights (worst {worst * 255:.1f}/255), bones up to "
                               f"{used[-1] if used else '-'}, {inotes}")
                if why:
                    problems.append(f"horse {f.stem}: " + ", ".join(why))
                horses += 1
            except Exception as exc:
                problems.append(f"horse {f.stem}: {type(exc).__name__}: {exc}")
    if horses:
        notes.append(f"{horses} CA horse model(s) round-trip on the built-in horse rig (bones, weights, horse01)")
        # Weights from CA Body: a slightly bigger copy of the last body takes horse bones
        p = fresh()
        bpy.ops.tw_bridge.add_pharaoh_horse_rig()
        arm = p.target_armature
        body_man = next((m for m in sorted(real.rglob("parts.json"))
                         if any(x.get("slot", "").lower() in ("body", "horse") and (m.parent / x["file"]).is_file()
                                for x in json.loads(m.read_text(encoding="utf-8")).get("models", []))), None)
        if body_man is not None:
            refs, _n = ci.import_folder(bpy.context, body_man.parent, arm)
            src = ci.reference_objects(bpy.context, body_only=True)
            mine = src[0].copy()
            mine.data = src[0].data.copy()
            for k in list(mine.keys()):
                del mine[k]
            mine.vertex_groups.clear()
            mine.modifiers.clear()
            mine.parent = None
            mine.name = "check_my_horse"
            bpy.context.scene.collection.objects.link(mine)
            for v in mine.data.vertices:
                v.co *= 1.03
            select_only([mine], mine)
            r = bpy.ops.tw_bridge.weights_from_ca()
            gm = sorted(g.name for g in mine.vertex_groups)
            if r != {"FINISHED"} or len(gm) < 10 or not set(gm) <= set(order[:45]) \
                    or any(str(o.get(ci.SLOT, "")).lower() not in ("body", "horse") for o in src):
                problems.append(f"Weights from CA Body on a new horse: {r}, {len(gm)} bones, sources "
                                f"{[o.get(ci.SLOT) for o in src]}")
            notes.append(f"Weights from CA Body: a new horse took {len(gm)} horse bones from CA's "
                         f"{src[0].get(ci.SLOT)} only")
    if not chariots and not horses:
        notes.append(f"no chariot.json or horse parts.json under {real}")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))



# ----------------------------------------------------------------------------- check 45 (added by a separate AI, beasts)
def _as_w4(rm, parts):
    """All parts' vertices as one 4-weight array (CA's camel mixes a weighted4 body and weighted2 teeth in a LOD): each
    vertex's weights as the game reads them, back in bytes. Added by a separate AI (beasts)."""
    import numpy as np
    dt = rm.VERTEX_DTYPES[rm.VERTEX_WEIGHTED4]
    out = []
    for q in parts:
        v = q.vertices
        w = np.zeros(len(v), dt)
        w["pos"] = v["pos"]
        k = v["bone"].shape[1]
        w["bone"][:, :k] = v["bone"]
        w["weight"][:, :k] = np.clip(np.round(rm.weights(v) * 255), 0, 255).astype(np.uint8)
        out.append(w)
    return np.concatenate(out)


@check("45 oxen and camels")
def c_beasts(name):
    """Added by a separate AI (round 8, builder "beasts"; docs/designs/beasts.md). (a) Always: Add Pharaoh Ox Rig and
    Add Pharaoh Camel Rig build oxen01 (110 bones) and camel01 (53) in the built-in file's order, with the marker, the
    Target Rig and a bone table; a box on each exports with that skeleton name, CA's mount distances 15/30/45/1000 m,
    CA's attach block (ox: the horse's six names; camel: none) and reads back through Import CA Model onto the same
    bones; Add Pharaoh Horse Rig still builds horse01 with its six attach points. (b) With CA_REAL_DIR: every
    oxen01.anim / camel01.anim there builds (Add Rig from Skeleton File's path) the same rig as the built-in one (names,
    parents, heads within 0.1 mm), and every CA model on oxen01 / camel01 there imports on the built-in rig and exports
    back with its skeleton, CA's LOD distances and attach block, and every vertex's bones and weights as CA's."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    rm = importlib.import_module(ADDON + ".core.rmv2")
    gs = importlib.import_module(ADDON + ".core.game_skeleton")
    ci = importlib.import_module(ADDON + ".core.ca_import")
    rx = importlib.import_module(ADDON + ".core.rmv2_export")
    problems, notes, t0 = [], [], time.time()
    want = {"oxen01": (110, "spine_1", ["root", "spine_1", "spine_2", "head", "clav_left", "clav_right"]),
            "camel01": (53, "hump", [])}
    attach = lambda me: [rm._cstr(a[0]) if isinstance(a[0], bytes) else a[0] for a in me.lods[0].parts[0].material.attachments]   # noqa: E731

    def built_in(sk):
        p = fresh()
        r = bpy.ops.tw_bridge.add_pharaoh_mount_rig(skeleton=sk)
        return r, p.target_armature

    for sk, (n, bone, att) in want.items():
        r, arm = built_in(sk)
        order = json.loads(arm.data[gs.ORDER_PROP]) if arm else []
        if r != {"FINISHED"} or arm is None or len(order) != n or len(arm.data.bones) != n \
                or bpy.data.objects.get(f"//skeleton//{sk}") is None or rx.bone_tables().get(sk) != order:
            problems.append(f"Add Pharaoh rig {sk}: {r}, {len(order)} bones")
            continue
        bpy.ops.mesh.primitive_cube_add(size=1, location=arm.data.bones[bone].head_local + Vector((0, 0, 0.1)))
        bx = bpy.context.object
        bx.scale = (0.5, 1.2, 0.4)
        bpy.ops.object.transform_apply(scale=True)
        bx.vertex_groups.new(name=bone).add(list(range(len(bx.data.vertices))), 1.0, "REPLACE")
        bx.parent = arm
        bx.modifiers.new("Armature", "ARMATURE").object = arm
        bx.data.materials.append(bpy.data.materials.new(f"check_{sk}_box"))
        out = OUT / f"check_beasts_{sk}_box.rigid_model_v2"
        rx.export_model(bpy.context, [bx], arm, out, sk)
        me = rm.read(out.read_bytes())
        used = {order[int(b)] for b in me.lods[0].parts[0].vertices["bone"][:, 0]}
        if me.skeleton != sk or [l.distance for l in me.lods] != [15.0, 30.0, 45.0, 1000.0] or attach(me) != att \
                or used != {bone}:
            problems.append(f"{sk} box: {me.skeleton}, {[l.distance for l in me.lods]} m, attach {attach(me)}, bones {used}")
        objs, inotes = ci.import_model(bpy.context, out, arm, editable=True)
        groups = {g.name for o in objs for g in o.vertex_groups}
        if not objs or inotes or groups != {bone}:
            problems.append(f"{sk} box read back: {len(objs)} meshes, groups {groups}, {inotes}")
        notes.append(f"{sk}: {n} bones; a box on {bone} exports at {'/'.join(f'{l.distance:g}' for l in me.lods)} m, "
                     f"{len(att)} attach points, and reads back")
    p = fresh()
    bpy.ops.tw_bridge.add_pharaoh_horse_rig()
    if len(p.target_armature.data.bones) != 99 or gs.builtin_attachments("horse01") != want["oxen01"][2]:
        problems.append("Add Pharaoh Horse Rig changed")
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    if real is None or not real.is_dir():
        log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
            + (f"; problems: {problems}" if problems else ""))
        return log("INFO", name, "CA_REAL_DIR not set: CA's own oxen and camel files were not compared")
    files = 0
    for sk in want:
        for f in sorted(real.rglob(f"{sk}.anim")):
            _r, arm = built_in(sk)   # (fresh() inside: first)
            mine = gs.build_rig_from_file(bpy.context, f)
            a_b = [(b.name, b.parent.name if b.parent else "", b.head_local.copy()) for b in mine.data.bones]
            b_b = {b.name: (b.parent.name if b.parent else "", b.head_local.copy()) for b in arm.data.bones}
            worst = max((h - b_b[nm][1]).length for nm, _p, h in a_b if nm in b_b) if a_b else 1.0
            if [x[0] for x in a_b] != list(b_b) or any(b_b[nm][0] != pa for nm, pa, _h in a_b) or worst > 1e-4:
                problems.append(f"{sk}: CA's {f.name} builds another rig than the built-in one (worst {worst * 1000:.2f} mm)")
            files += 1
            notes.append(f"CA's {f.name}: the same {len(a_b)} bones as the built-in rig (worst {worst * 1000:.3f} mm)")
    models = 0
    for f in sorted(real.rglob("*.rigid_model_v2")):
        head = f.read_bytes()[:140]
        sk = head[12:140].split(b"\0", 1)[0].decode("ascii", "replace")
        if sk not in want:
            continue
        try:
            ca = rm.read(f.read_bytes())
            _r, arm = built_in(sk)
            objs, inotes = ci.import_model(bpy.context, f, arm, editable=True)
            out = OUT / f"check_beasts_real_{f.stem}.rigid_model_v2"
            rx.export_model(bpy.context, objs, arm, out, sk)
            me = rm.read(out.read_bytes())
            worst, bad = _weights_match(rm, _as_w4(rm, ca.lods[0].parts), _as_w4(rm, me.lods[0].parts))
            why = []
            if me.skeleton != sk or [l.distance for l in me.lods] != [l.distance for l in ca.lods]:
                why.append(f"skeleton {me.skeleton}, LODs {[l.distance for l in me.lods]} (CA {[l.distance for l in ca.lods]})")
            if attach(me) != attach(ca):
                why.append(f"attach {attach(me)} (CA {attach(ca)})")
            if bad or inotes:
                why.append(f"{bad} vertices off CA's weights (worst {worst * 255:.1f}/255) {inotes}")
            if why:
                problems.append(f"{f.stem}: " + ", ".join(why))
            models += 1
        except Exception as exc:
            problems.append(f"{f.stem}: {type(exc).__name__}: {exc}")
    notes.append(f"{models} CA ox/camel model(s) round-trip on the built-in rigs (skeleton, LODs, attach points, weights)"
                 if models else f"no CA ox or camel model under {real}")
    if not files:
        notes.append(f"no oxen01.anim / camel01.anim under {real}")
    # round 9 (separate AI, beastclips): the report line, lost when round 8 was merged (check 45 ran but never reported)
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))
# ----------------------------------------------------------------------------- check 42 (added by a separate AI, chariottex)
def _static_wreck(path, rmv2):
    """A bone-less wreck made here in the layout measured on CA's 49 chariot wrecks (header skeleton "building",
    material 68, static 32-byte vertices with position w 1), 2 detail levels: what "Copy chariot for Blender" copies."""
    import numpy as np
    dt = np.dtype([("pos", "<f2", 4), ("uv", "<f2", 2), ("uv2", "<f2", 2), ("normal", "u1", 4), ("tangent", "u1", 4),
                   ("bitangent", "u1", 4), ("rgba", "u1", 4)])
    m = rmv2.Model(version=7, skeleton="building")
    for level, dist in enumerate((40.0, 900.0)):
        v = np.zeros(6 - 3 * level, dt)
        v["pos"][:, 0] = np.arange(len(v)) * 0.1
        v["pos"][:, 3] = 1.0
        p = rmv2.Part(material_type=68, shader_name=b"\0" * 12)
        p.material = rmv2.Material(vertex_type=0, name="ca_wreck")
        p.material.textures = [(rmv2.TEX_DIFFUSE, "warmachines/chariot/test_chariot/tex/test_chariot_01_diffuse.dds")]
        p.raw_vertices, p.vertex_count = v.tobytes(), len(v)
        p.indices = np.arange(len(v), dtype="<u2")
        lod = rmv2.Lod(distance=dist, level=level, pad=b"\0\0\0")
        lod.parts.append(p)
        m.lods.append(lod)
    Path(path).write_bytes(rmv2.write(m))


@check("42 chariot body: your own textures and your own wreck")
def c_chariot_tex_wreck(name):
    """Added by a separate AI (round 8, builder "chariottex"; docs/designs/chariotbody.md round 8 addendum). The
    CA-shaped chariot of check 38 with a chariot.json, a diffuse .dds and a bone-less CA-style wreck (as Copy chariot
    for Blender now copies). Import CA Chariot remembers the wreck's format and sets My own textures off. Off: Export
    Chariot Body writes no textures and keeps CA's paths. On: 4 BC3 .dds per material, CA's unchanged diffuse copied
    byte for byte, every part of every detail level names its set by bare name in slots 0/1/11/3, the gloss slot kept.
    Export Wreck (the rig posed: the chariot tipped 30 degrees): a bone-less model in CA's wreck format (header
    "building", material 68, 32-byte static vertices with w 1, no attach points, matrix -1, each level's positions
    around its centre = the pivot in the material's transform), at the copied wreck's 2 detail levels, moved by the
    pose, wearing the body's textures; without a copied wreck the measured default at the chariot's 3 levels; an
    unknown wreck vertex layout and own textures without the body's are refused. With CA_REAL_DIR: every real chariot
    exports its own textures (CA's copied diffuse byte for byte; DDS headers as CA's: diffuse/specular DX10 sRGB BC3,
    normal/mask DXT5) and a wreck; where CA's own wreck is found under CA_REAL_DIR (<model>_destroyed.rigid_model_v2,
    as Copy chariot for Blender now copies it) the wreck is made from it and matches it: header, part types, detail
    levels, texture slots, no bones, positions around each level's pivot."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    from mathutils import Euler
    cb = importlib.import_module(ADDON + ".core.chariot_body")
    ct = importlib.import_module(ADDON + ".core.chariot_tex")
    cw = importlib.import_module(ADDON + ".core.chariot_wreck")
    rmv2 = importlib.import_module(ADDON + ".core.rmv2")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    dds = importlib.import_module(ADDON + ".core.dds_bc3")
    problems, notes, t0 = [], [], time.time()
    p = fresh()
    src = OUT / "check_chariot_tex_ca"
    fx = _chariot_fixture(src, rmv2, ae.write_anim)
    (src / "tex").mkdir(exist_ok=True)
    px = np.zeros((64, 64, 4), np.float32)
    px[..., 0], px[..., 3] = 0.8, 1.0
    dds.write_dds_bc3(str(src / "tex" / "test_chariot_01_diffuse.dds"), px, srgb=True)
    ca_diffuse = (src / "tex" / "test_chariot_01_diffuse.dds").read_bytes()
    _static_wreck(src / "test_chariot_01_destroyed.rigid_model_v2", rmv2)
    (src / "chariot.json").write_text(json.dumps({
        "file": "test_chariot_01.rigid_model_v2", "tech": "tech/test_chariot_01.anim", "engine": "test_engine",
        "model": "warmachines/chariot/test_chariot/test_chariot_01.rigid_model_v2",
        "textures": {"warmachines/chariot/test_chariot/tex/test_chariot_01_diffuse.dds": "tex/test_chariot_01_diffuse.dds"},
        "wreck": "warmachines/chariot/test_chariot/test_chariot_01_destroyed.rigid_model_v2",
        "wreck_file": "test_chariot_01_destroyed.rigid_model_v2"}), encoding="utf-8")
    r = bpy.ops.tw_bridge.import_ca_chariot(filepath=str(src / "chariot.json"))
    rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
    if r != {"FINISHED"} or rig is None:
        return log("FAIL", name, f"Import CA Chariot: {r}")
    info = cb.rig_info(rig)
    tpl = info.get("wreck_template") or {}
    if rig.get(ct.ROOT_PROP) is not False or tpl.get("vertex_types") != [0] or len(tpl.get("lods", [])) != 2 \
            or tpl.get("skeleton") != "building":
        problems.append(f"import: own textures {rig.get(ct.ROOT_PROP)!r}, wreck template {tpl.get('vertex_types')} "
                        f"{len(tpl.get('lods', []))} levels")
    folder = Path(p.output_dir) / "chariot"
    select_only([rig], rig)
    # off: CA's textures
    r = bpy.ops.tw_bridge.export_chariot_body(name="check_tex_off")
    off = rmv2.read((folder / "check_tex_off.rigid_model_v2").read_bytes()) if r == {"FINISHED"} else None
    if off is None or list(folder.glob("check_tex_off*.dds")) or \
            not off.lods[0].parts[0].material.texture(0).startswith("warmachines/chariot/test_chariot/"):
        problems.append(f"own textures off: {r}, dds {[f.name for f in folder.glob('check_tex_off*.dds')]}")
    # on
    rig[ct.ROOT_PROP] = True
    res = cb.export_chariot(bpy.context, rig, folder / "check_tex_on.rigid_model_v2", texture_size=256)
    on = rmv2.read((folder / "check_tex_on.rigid_model_v2").read_bytes())
    dds_files = sorted(f.name for f in folder.glob("check_tex_on*.dds"))
    tex = res.get("textures") or {}
    if len(dds_files) != 4 * len(tex.get("sets", {})) or len(tex.get("sets", {})) != 2 or sorted(tex["files"]) != dds_files:
        problems.append(f"own textures: files {dds_files}, sets {tex.get('sets')}")
    bad = [f for f in dds_files if (folder / f).read_bytes()[:4] != b"DDS "]
    if bad:
        problems.append(f"not DDS: {bad}")
    sets = set(tex.get("sets", {}).values())
    for li, l in enumerate(on.lods):
        for q in l.parts:
            names = {s: q.material.texture(s) for s in (0, 1, 11, 3)}
            pre = {n.rsplit("_", 1)[0] for n in names.values()}
            if len(pre) != 1 or not pre <= sets or any("/" in n for n in names.values()):
                problems.append(f"level {li + 1} {q.material.name}: textures {names}")
    body_set = next((v for k, v in tex.get("sets", {}).items() if "part1" in k), None)
    copied = (folder / f"{body_set}_diffuse.dds").read_bytes() if body_set else b""
    if copied != ca_diffuse:
        problems.append(f"CA's unchanged diffuse was not copied byte for byte ({len(copied)} vs {len(ca_diffuse)} bytes)")
    m = rmv2.Material(textures=[(0, "a/x_diffuse.dds"), (1, "a/x_normal.dds"), (12, "a/x_gloss_map.dds")])
    ct.point_at(m, "mine")
    if m.textures != [(0, "mine_diffuse.dds"), (1, "mine_normal.dds"), (12, "a/x_gloss_map.dds"),
                      (11, "mine_specular.dds"), (3, "mine_mask.dds")]:
        problems.append(f"point_at: {m.textures}")
    # the wreck, posed: tipped 30 degrees about the chariot's length
    rig.data.pose_position = "POSE"
    rig.pose.bones["root"].rotation_mode = "XYZ"
    rig.pose.bones["root"].rotation_euler = Euler((0, math.radians(30), 0))
    bpy.context.view_layer.update()
    select_only([rig], rig)
    r = bpy.ops.tw_bridge.export_chariot_wreck(name="check_tex_on")
    wf = folder / "check_tex_on_destroyed.rigid_model_v2"
    if r != {"FINISHED"} or not wf.is_file():
        return log("FAIL", name, f"Export Wreck: {r}; " + "; ".join(problems))
    w = rmv2.read(wf.read_bytes())
    wj = json.loads((folder / "check_tex_on_destroyed.json").read_text(encoding="utf-8"))
    if w.skeleton != "building" or [l.distance for l in w.lods] != [40.0, 900.0] or wj["format"] != "ca":
        problems.append(f"wreck header/levels: {w.skeleton!r} {[l.distance for l in w.lods]} {wj['format']}")
    ys = []
    for l in w.lods:
        for q in l.parts:
            if q.material_type != 68 or q.material.vertex_type != 0 or q.vertices is not None \
                    or len(q.raw_vertices) != 32 * q.vertex_count or q.material.attachments:
                problems.append(f"wreck part {q.material.name}: type {q.material_type}/{q.material.vertex_type}, "
                                f"{len(q.raw_vertices)} bytes for {q.vertex_count}")
                continue
            if any("/" in q.material.texture(s) for s in (0, 1, 11, 3)):
                problems.append(f"wreck part {q.material.name} does not wear your textures: {q.material.texture(0)}")
            v = np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)
            piv = np.frombuffer(q.material.transform, "<f4")
            if q.material.matrix_index != -1 or set(v["pos"][:, 3].astype(float)) != {1.0} \
                    or not np.allclose(piv[3:], np.frombuffer(rmv2.Material.identity_transform(), "<f4")[3:]):
                problems.append(f"wreck part {q.material.name}: matrix {q.material.matrix_index}, w "
                                f"{set(v['pos'][:, 3].astype(float))}, transform {piv[:6]}")
            ys.append((v["pos"][:, :3].astype(float), piv[:3].astype(float)))
    for li, l in enumerate(w.lods):   # each level's positions sit around its own centre (the pivot)
        k0 = sum(len(x.parts) for x in w.lods[:li])
        allp = np.concatenate([a for a, _pv in ys[k0:k0 + len(l.parts)]])
        if np.abs((allp.min(0) + allp.max(0)) / 2).max() > 0.01:
            problems.append(f"wreck level {li + 1} not around its pivot: centre {((allp.min(0) + allp.max(0)) / 2).round(3)}")
    pts = np.concatenate([a + pv for a, pv in ys[:len(w.lods[0].parts)]]) if ys else np.zeros((1, 3))
    body = np.concatenate([q.vertices["pos"][:, :3].astype(float) for q in on.lods[0].parts])
    tilt = float(np.abs((pts.max(0) - pts.min(0)) - (body.max(0) - body.min(0))).max())
    if tilt < 0.05:
        problems.append(f"the wreck did not follow the pose (width change {tilt:.3f} m)")
    # guessed default, refusals
    info2 = dict(info)
    info2.pop("wreck_template", None)
    rig[cb.PROP] = json.dumps(info2)
    g = cw.export_wreck(bpy.context, rig, folder, "check_tex_on")
    gm = rmv2.read(Path(g["path"]).read_bytes())
    if g["format"] != "measured" or [l.distance for l in gm.lods] != [l.distance for l in fx["ca"].lods] \
            or {q.material_type for l in gm.lods for q in l.parts} != {68} or gm.skeleton != "building":
        problems.append(f"default wreck: {g['format']}, {gm.skeleton!r}, {[l.distance for l in gm.lods]}")
    info3 = dict(info)
    info3["wreck_template"] = dict(tpl, vertex_types=[4])
    rig[cb.PROP] = json.dumps(info3)
    try:
        cw.export_wreck(bpy.context, rig, folder, "check_tex_on")
        problems.append("a wreck vertex layout 4 was not refused")
    except cw.WreckError as exc:
        notes.append(f"layout 4 refused: '{str(exc)[:50]}...'")
    rig[cb.PROP] = json.dumps(info)
    try:
        cw.export_wreck(bpy.context, rig, folder, "check_no_body")
        problems.append("own textures without the body's json was not refused")
    except cw.WreckError:
        pass
    notes.append(f"textures {dds_files[:4]}...; wreck {[q.vertex_count for l in w.lods for q in l.parts]} vertices at "
                 f"{[l.distance for l in w.lods]} m, tilt {tilt:.2f} m; default at {[l.distance for l in gm.lods]} m")
    # CA's real chariots (optional)
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    if real and real.is_dir():
        done = []
        import shutil
        for cj0 in sorted(real.rglob("chariot.json")):
            # CA's wreck: named in chariot.json (Copy chariot for Blender, round 8), or found anywhere under CA_REAL_DIR
            man0 = json.loads(cj0.read_text(encoding="utf-8"))
            mstem = Path(man0.get("file", "x")).stem
            ca_wreck = (cj0.parent / man0["wreck_file"]) if man0.get("wreck_file") else \
                next(iter(sorted(real.rglob(f"{mstem}_destroyed.rigid_model_v2"))), None)
            cj = cj0
            if ca_wreck is not None and not man0.get("wreck_file"):   # a copy of the folder with the wreck in it
                tmpd = OUT / "check_real_tex_src" / cj0.parent.name
                if tmpd.exists():
                    shutil.rmtree(tmpd)
                shutil.copytree(cj0.parent, tmpd)
                shutil.copy(ca_wreck, tmpd / ca_wreck.name)
                cj = tmpd / "chariot.json"
                cj.write_text(json.dumps(dict(man0, wreck_file=ca_wreck.name)), encoding="utf-8")
            fresh()
            bpy.ops.tw_bridge.import_ca_chariot(filepath=str(cj))
            rg = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
            if rg is None:
                problems.append(f"{cj.parent.name}: import failed")
                continue
            rg[ct.ROOT_PROP] = True
            out = OUT / "check_real_tex" / cj.parent.name
            stem = cj.parent.name[:40]
            rs = cb.export_chariot(bpy.context, rg, out / f"{stem}.rigid_model_v2", texture_size=256)
            mm = rmv2.read((out / f"{stem}.rigid_model_v2").read_bytes())
            ca = rmv2.read((cj.parent / man0["file"]).read_bytes())
            gloss_ok = all(q.material.texture(12) == c.material.texture(12) for q, c in zip(mm.lods[0].parts, ca.lods[0].parts))
            names_ok = all("/" not in q.material.texture(s) for l in mm.lods for q in l.parts for s in (0, 1, 11, 3))
            man = json.loads(cj.read_text(encoding="utf-8"))
            same = None
            for gp, rel in (man.get("textures") or {}).items():
                if gp.endswith("_diffuse.dds") and (cj.parent / rel).is_file():
                    base = gp.rsplit("/", 1)[-1]
                    for q, c in zip(mm.lods[0].parts, ca.lods[0].parts):
                        if c.material.texture(0).rsplit("/", 1)[-1] == base:
                            same = (out / q.material.texture(0)).read_bytes() == (cj.parent / rel).read_bytes()
            heads = {}
            for f in rs["textures"]["files"]:
                d = (out / f).read_bytes()[:132]
                heads[f.rsplit("_", 1)[-1]] = (d[84:88], struct.unpack_from("<I", d, 128)[0] if d[84:88] == b"DX10" else None)
            want = {"diffuse.dds": (b"DX10", 78), "specular.dds": (b"DX10", 78), "normal.dds": (b"DXT5", None),
                    "mask.dds": (b"DXT5", None)}
            if any(heads.get(k) != v for k, v in want.items()):
                problems.append(f"{cj0.parent.name}: texture formats {heads}")
            rg.data.pose_position = "REST"
            wr = cw.export_wreck(bpy.context, rg, out, stem)
            wm = rmv2.read(Path(wr["path"]).read_bytes())
            if not gloss_ok or not names_ok or same is False or not wm.lods:
                problems.append(f"{cj0.parent.name}: gloss kept {gloss_ok}, bare names {names_ok}, CA diffuse copied "
                                f"{same}, wreck levels {len(wm.lods)}")
            vs = ""
            if ca_wreck is not None:
                cw_m = rmv2.read(ca_wreck.read_bytes())
                diff = []
                if wm.skeleton != cw_m.skeleton or wr["format"] != "ca":
                    diff.append(f"header {wm.skeleton!r} vs {cw_m.skeleton!r} ({wr['format']})")
                if [l.distance for l in wm.lods] != [l.distance for l in cw_m.lods]:
                    diff.append(f"levels {[l.distance for l in wm.lods]} vs {[l.distance for l in cw_m.lods]}")
                types = lambda mm: {(q.material_type, q.material.vertex_type, q.material.matrix_index,
                                     len(q.material.attachments), bytes(q.shader_name)) for l in mm.lods for q in l.parts}
                if types(wm) != types(cw_m):
                    diff.append(f"parts {types(wm)} vs {types(cw_m)}")
                if any(len(q.raw_vertices) != 32 * q.vertex_count for l in wm.lods for q in l.parts):
                    diff.append("vertex size")
                ca_slots = sorted({s for l in cw_m.lods for q in l.parts for s, _t in q.material.textures})
                our_slots = sorted({s for l in wm.lods for q in l.parts for s, _t in q.material.textures})
                if ca_slots != our_slots:
                    diff.append(f"texture slots {our_slots} vs CA {ca_slots}")
                if diff:
                    problems.append(f"{cj0.parent.name}: wreck differs from CA's: {diff}")
                vs = f" (matches CA's wreck: {cw_m.skeleton!r}, {len(cw_m.lods)} levels)"
            done.append(f"{cj0.parent.name.split('_')[-2]}: {len(rs['textures']['files'])} dds"
                        + (", CA diffuse byte-identical" if same else "")
                        + f", wreck {sum(q.vertex_count for q in wm.lods[0].parts):,} v{vs}")
        notes.append("real: " + "; ".join(done) if done else f"no chariot.json under {real}")
    else:
        notes.append("CA_REAL_DIR not set: real chariots skipped")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))

# ----------------------------------------------------------------------------- check 41 (added by a separate AI, horseanim)
def _horse_gait(sk, n, speed, swing_deg=20.0, start=None):
    """Added by a separate AI (builder "horseanim"). A synthetic horse01 clip standing in for CA's (none was read yet):
    every bone at its bind pose, the animroot travelling forward (+z) at `speed`, the legs swinging in a walk's
    pattern, the hips bobbing, the neck nodding. (bones, frames) as anim_export.write_anim takes them."""
    import math as _m
    bones = [tuple(b) for b in sk["bones"]]
    names = [b[0] for b in bones]
    phase = {"upperarm_left": 0.0, "lowerarm_left": 0.0, "leg_right_0": 0.25, "leg_right_1": 0.25,
             "upperarm_right": 0.5, "lowerarm_right": 0.5, "leg_left_0": 0.75, "leg_left_1": 0.75,
             "neck_0": 0.0, "tail_0": 0.3}
    frames = []
    t0 = start if start is not None else (0.0, 0.0, 0.0)   # CA's horse clips start at the origin (measured)
    for k in range(n):
        u = k / (n - 1)
        fr = []
        for nm in names:
            t, q = sk["bind"][nm]
            t, q = list(t), list(q)
            if nm == "animroot":
                t = [t0[0], t0[1], t0[2] + speed * u * (n - 1) / 20.0]
            elif nm == "root":
                t[1] += 0.03 * _m.sin(4 * _m.pi * u)
            elif nm in phase:
                a = _m.radians(swing_deg if nm != "neck_0" else 6.0) * _m.sin(2 * _m.pi * (u + phase[nm])) / 2
                rx = (_m.sin(a), 0.0, 0.0, _m.cos(a))   # a turn about the bone's own x, times its bind rotation
                x1, y1, z1, w1 = q
                x2, y2, z2, w2 = rx
                q = [w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2]
            fr.append((tuple(t), tuple(q)))
        frames.append(fr)
    return bones, frames


def _quadruped_rig(name="check_quad_src"):
    """Added by a separate AI (builder "horseanim"). A small four-legged rig as another animation pack names it
    (pelvis, spine, neck, head, tail, thigh/shin/hoof, upper_arm/forearm/hoof, .L/.R), facing -y, z up, with a walk:
    the hips travel 1.5 m along -y, the legs swing."""
    arm = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(obj)
    select_only([obj], obj)
    bpy.ops.object.mode_set(mode="EDIT")
    E = {}

    def b(n, h, t, par=None):
        e = arm.edit_bones.new(n)
        e.head, e.tail = h, t
        if par:
            e.parent = E[par]
        E[n] = e
    b("pelvis", (0, 0.6, 1.3), (0, 0.3, 1.32))
    b("spine.001", (0, 0.3, 1.32), (0, -0.1, 1.35), "pelvis")
    b("spine.002", (0, -0.1, 1.35), (0, -0.5, 1.4), "spine.001")
    b("neck", (0, -0.5, 1.4), (0, -0.8, 1.75), "spine.002")
    b("head", (0, -0.8, 1.75), (0, -1.2, 1.6), "neck")
    b("tail.001", (0, 0.65, 1.3), (0, 0.8, 1.0), "pelvis")
    b("tail.002", (0, 0.8, 1.0), (0, 0.85, 0.7), "tail.001")
    for s, x in (("L", 0.18), ("R", -0.18)):
        b(f"thigh.{s}", (x, 0.55, 1.2), (x, 0.5, 0.75), "pelvis")
        b(f"shin.{s}", (x, 0.5, 0.75), (x, 0.6, 0.3), f"thigh.{s}")
        b(f"hind_hoof.{s}", (x, 0.6, 0.3), (x, 0.58, 0.0), f"shin.{s}")
        b(f"shoulder.{s}", (x * 0.6, -0.45, 1.35), (x, -0.5, 1.1), "spine.002")
        b(f"upper_arm.{s}", (x, -0.5, 1.1), (x, -0.45, 0.7), f"shoulder.{s}")
        b(f"forearm.{s}", (x, -0.45, 0.7), (x, -0.47, 0.3), f"upper_arm.{s}")
        b(f"front_hoof.{s}", (x, -0.47, 0.3), (x, -0.5, 0.0), f"forearm.{s}")
    bpy.ops.object.mode_set(mode="OBJECT")
    act = bpy.data.actions.new("check_quad_walk")
    obj.animation_data_create()
    obj.animation_data.action = act
    from mathutils import Quaternion as _Q
    for f in range(1, 31):
        u = (f - 1) / 29
        pb = obj.pose.bones["pelvis"]
        pb.rotation_mode = "QUATERNION"
        pb.location = (0, 0, 0)
        pb.keyframe_insert("location", frame=f)
        # the hips travel 1.5 m forward (-y in the world; the bone's local axes: y along the bone, which points +y-ish)
        pb.matrix = obj.matrix_world.inverted() @ (__import__("mathutils").Matrix.Translation((0, -1.5 * u, 0.02 * math.sin(4 * math.pi * u)))
                                                   @ (obj.matrix_world @ obj.data.bones["pelvis"].matrix_local))
        pb.keyframe_insert("location", frame=f)
        pb.keyframe_insert("rotation_quaternion", frame=f)
        for nm, ph in (("thigh.L", 0.75), ("thigh.R", 0.25), ("upper_arm.L", 0.0), ("upper_arm.R", 0.5)):
            q = obj.pose.bones[nm]
            q.rotation_mode = "QUATERNION"
            q.rotation_quaternion = _Q((1, 0, 0), math.radians(25) * math.sin(2 * math.pi * (u + ph)))
            q.keyframe_insert("rotation_quaternion", frame=f)
    return obj, act


@check("41 horse clips of your own (Who moves: Horse)")
def c_horse_anim(name):
    """Added by a separate AI (builder "horseanim", roadmap D10 P3 part P1, docs/designs/horseanim.md). No CA horse clip
    was on the build machine, so a synthetic one is written on the real horse01 skeleton the add-on carries (a walk:
    the animroot travels 1.3 m/s, the legs swing). On Add Pharaoh Horse Rig's rig: Import CA Horse Clip makes it an
    action; Export Pharaoh Animation with Who moves: Horse writes it back unchanged (16-bit rounding); with the neck and
    hips edited it keeps CA's length and animroot on every frame exactly, the edit in the clip; a changed frame range is
    refused, and so are Horse on the soldier rig, Foot on the horse rig and Batch Retarget with Horse. clips.json marks
    horse01 and the role. A small quadruped rig from another pack is matched (4 legs and their sides, hips, neck, head,
    tail) and Retarget Quadruped Clip brings its walk onto the horse rig, exported as Horse without a CA source.
    CA_REAL_DIR with CA's horse clips (copied by the editor into clips/ next to parts.json, or CA's own
    animations/battle/horse01 folders): up to 12 round-trip too (hr1_trot_01 is CA's one version 5 horse clip).
    The editor's part (the horse table, fitting to CA's slots) is tested in phar_scan/test_horse_anim.py."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Quaternion
    t0 = time.time()
    ae = importlib.import_module(ADDON + ".core.anim_export")
    gs = importlib.import_module(ADDON + ".core.game_skeleton")
    hc = importlib.import_module(ADDON + ".core.horse_clip")
    p = fresh()
    problems, notes = [], []
    r = bpy.ops.tw_bridge.add_pharaoh_horse_rig()
    rig = p.target_armature
    sk = gs.builtin_skeleton("horse01")
    ca_dir = OUT / "check_horse_anim_ca"
    ca_dir.mkdir(parents=True, exist_ok=True)
    bones, frames = _horse_gait(sk, 27, 1.3)
    ca_path = ca_dir / "hr1_walk_01.anim"
    ae.write_anim(ca_path, "horse01", bones, frames)
    ca = ae.read_anim(ca_path.read_bytes())
    folder = OUT / "anims" / "pharaoh"

    def q(v):
        return Quaternion((v[3], v[0], v[1], v[2]))

    def diff(a, b):   # worst translation (m) and rotation (deg) between two clips, frame by frame, bone by bone
        dt = dr = 0.0
        for fa, fb in zip(a["frames"], b["frames"]):
            for (ta, qa), (tb, qb) in zip(fa, fb):
                dt = max(dt, (Vector(ta) - Vector(tb)).length)
                dr = max(dr, math.degrees(q(qa).rotation_difference(q(qb)).angle) % 360)
        return dt, dr if dr <= 180 else 360 - dr

    def op(fn, **kw):   # an operator that refuses reports an error, which bpy.ops raises
        try:
            return fn(**kw)
        except RuntimeError:
            return {"CANCELLED"}

    def export_horse():
        select_only([rig], rig)
        res = op(bpy.ops.tw_bridge.export_pharaoh_anim)
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]} \
            if (folder / "clips.json").is_file() else {}
        return res, listed
    # (a) import
    r1 = bpy.ops.tw_bridge.import_ca_horse_clip(filepath=str(ca_path))
    act = rig.animation_data.action if rig.animation_data else None
    src = hc.source_of(act)
    if r != {"FINISHED"} or r1 != {"FINISHED"} or act is None or p.clip_body != "HORSE" or not src or src["frames"] != 27:
        problems.append(f"import: rig {r}, import {r1}, action {act}, who moves {p.clip_body}, source {bool(src)}")
        return log("FAIL", name, "; ".join(problems))
    # (b) unchanged round trip
    act.name = "check_horse_walk_same"
    r2, listed = export_horse()
    same = ae.read_anim((folder / "check_horse_walk_same.anim").read_bytes())
    dt, dr = diff(ca, same)
    entry = listed.get("check_horse_walk_same.anim") or {}
    if r2 != {"FINISHED"} or same["skeleton"] != "horse01" or same["bones"] != ca["bones"] or len(same["frames"]) != 27 \
            or dt > 1e-4 or dr > 0.05:
        problems.append(f"unchanged export: {r2}, {same['skeleton']}, {len(same['frames'])} frames, worst {dt * 1000:.3f} mm "
                        f"{dr:.3f} deg")
    if entry.get("role") != "walk" or entry.get("skeleton") != "horse01" or not (entry.get("horse") or {}).get("kept_path"):
        problems.append(f"clips.json entry {({k: entry.get(k) for k in ('role', 'skeleton', 'horse')})}")
    notes.append(f"CA walk round trip: {len(same['frames'])} frames, within {dt * 1000:.3f} mm / {dr:.3f} deg")
    # (c) edited: a prouder neck, the hips raised a little (a rear); animroot moved too, to see it put back
    for f in range(1, 28):
        bpy.context.scene.frame_set(f)
        for bn, ang, lift in (("neck_0", -15.0, 0.0), ("root", 0.0, 0.05), ("animroot", 0.0, 0.3)):
            pb = rig.pose.bones[bn]
            pb.rotation_quaternion = pb.rotation_quaternion @ Quaternion((1, 0, 0), math.radians(ang))
            pb.location = pb.location + Vector((0, lift, 0))
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    act.name = "check_horse_walk_proud"
    r3, listed = export_horse()
    ed = ae.read_anim((folder / "check_horse_walk_proud.anim").read_bytes())
    root_err = max((Vector(a[0][0]) - Vector(b[0][0])).length + (1 - abs(q(a[0][1]).dot(q(b[0][1]))))
                   for a, b in zip(ca["frames"], ed["frames"]))
    ni = [n for n, _ in ca["bones"]].index("neck_0")
    neck = max(math.degrees(q(a[ni][1]).rotation_difference(q(b[ni][1])).angle) for a, b in zip(ca["frames"], ed["frames"]))
    neck = 360 - neck if neck > 180 else neck
    if r3 != {"FINISHED"} or len(ed["frames"]) != 27 or root_err > 1e-4 or not 10 < neck < 20:
        problems.append(f"edited export: {r3}, {len(ed['frames'])} frames, animroot off CA's by {root_err:.5f}, neck "
                        f"turned {neck:.1f} deg (want about 15)")
    notes.append(f"edited walk: 27 frames, animroot = CA's (worst {root_err:.1e}), neck {neck:.1f} deg prouder")
    # (d) a longer action is refused
    pb = rig.pose.bones["neck_0"]
    pb.keyframe_insert("rotation_quaternion", frame=31)
    before = (folder / "check_horse_walk_proud.anim").read_bytes()
    r4, _l = export_horse()
    if r4 != {"CANCELLED"} or (folder / "check_horse_walk_proud.anim").read_bytes() != before:
        problems.append(f"a 31-frame edit of a 27-frame CA clip was not refused ({r4})")
    for fc in [fc for fc in hc_fcurves(act) if fc.data_path.startswith('pose.bones["neck_0"]')]:
        for kp in [k for k in fc.keyframe_points if k.co.x > 27.5]:
            fc.keyframe_points.remove(kp)
    # (e) wrong pairings refused
    p.clip_body = "FOOT"
    r5, _l = export_horse()
    p.clip_body = "HORSE"
    p.batch_input_dir = str(ca_dir)
    r6 = op(bpy.ops.tw_bridge.batch_retarget)
    soldier = bpy.ops.tw_bridge.add_pharaoh_rig() and p.target_armature
    if soldier is not None and soldier.animation_data is None:
        soldier.animation_data_create()
    if soldier is not None:
        soldier.animation_data.action = bpy.data.actions.new("check_horse_on_soldier")
        soldier.pose.bones["root"].keyframe_insert("location", frame=1)
        soldier.pose.bones["root"].keyframe_insert("location", frame=5)
    select_only([soldier], soldier)
    r7 = op(bpy.ops.tw_bridge.export_pharaoh_anim)
    p.clip_body = "FOOT"
    r8 = op(bpy.ops.tw_bridge.export_pharaoh_anim)
    foot = ae.read_anim((folder / "check_horse_on_soldier.anim").read_bytes()) if r8 == {"FINISHED"} else {}
    if r5 != {"CANCELLED"} or r6 != {"CANCELLED"} or r7 != {"CANCELLED"} or foot.get("skeleton") != "humanoid01" \
            or len(foot.get("bones", [])) != 72:
        problems.append(f"refusals: Foot on the horse rig {r5}, batch with Horse {r6}, Horse on the soldier rig {r7}; "
                        f"Foot on the soldier rig {r8} {foot.get('skeleton')}")
    notes.append("refused: a longer action, Foot on the horse rig, Horse on the soldier rig, Batch with Horse; a soldier "
                 "clip still exports as humanoid01")
    # (f) another quadruped: matched and retargeted, exported without a CA source
    p.target_armature = rig
    p.clip_body = "HORSE"
    quad, qact = _quadruped_rig()
    bones_q = [{"name": b.name, "parent": b.parent.name if b.parent else "", "head": tuple(quad.matrix_world @ b.head_local),
                "tail": tuple(quad.matrix_world @ b.tail_local)} for b in quad.data.bones]
    m = hc.match_quadruped(bones_q)
    want = {"upperarm_left": "upper_arm.L", "upperarm_right": "upper_arm.R", "leg_left_0": "thigh.L",
            "leg_right_0": "thigh.R", "root": "pelvis", "head": "head", "tail_0": "tail.001",
            "toe_left_0": "hind_hoof.L", "finger_middle_right_0": "front_hoof.R"}
    wrong = {k: (m["map"].get(k), v) for k, v in want.items() if m["map"].get(k) != v}
    if wrong or m["missing"]:
        problems.append(f"quadruped match: wrong {wrong}, missing {m['missing']}, notes {m['notes']}")
    p.source_armature = quad
    select_only([rig], rig)
    r9 = op(bpy.ops.tw_bridge.retarget_quadruped)
    ract = rig.animation_data.action if rig.animation_data else None
    ract.name = "check_horse_from_quad"
    r10, listed = export_horse()
    rq = ae.read_anim((folder / "check_horse_from_quad.anim").read_bytes()) if r10 == {"FINISHED"} else {"frames": []}
    e2 = listed.get("check_horse_from_quad.anim") or {}
    travel = (Vector(rq["frames"][-1][0][0]) - Vector(rq["frames"][0][0][0])) if rq["frames"] else Vector()
    li = [n for n, _ in sk["bones"]].index("leg_left_0")
    swing = max((math.degrees(q(a[li][1]).rotation_difference(q(rq["frames"][0][li][1])).angle) for a in rq["frames"]),
                default=0)
    swing = 360 - swing if swing > 180 else swing
    if r9 != {"FINISHED"} or r10 != {"FINISHED"} or len(rq["frames"]) != 30 or travel.z < 1.0 or abs(travel.x) > 0.2 \
            or swing < 20 or (e2.get("horse") or {}).get("kept_path") is not False \
            or not -0.1 < ((e2.get("horse") or {}).get("hoof_low_m") or -9) < 0.25:
        problems.append(f"retarget: {r9}, export {r10}, {len(rq['frames'])} frames, travel {tuple(round(x, 2) for x in travel)}"
                        f", left hind leg swings {swing:.0f} deg, clips.json horse {e2.get('horse')}")
    notes.append(f"quadruped rig matched ({len(m['map'])} horse bones), retargeted walk travels {travel.z:.2f} m forward "
                 f"(the source's 1.5 m by hip height), hind leg swings {swing:.0f} deg, lowest hoof "
                 f"{(e2.get('horse') or {}).get('hoof_low_m')} m")
    # (g) CA's own horse clips, when the editor copied some (CA_REAL_DIR)
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    got = sorted(real.rglob("clips/*.anim")) if real and real.is_dir() else []
    if real and real.is_dir():   # or CA's own folders (animations/battle/horse01/...), e.g. the extracted mount samples
        loose = sorted(x for x in real.rglob("*.anim") if "horse01" in x.parts and "battle" in x.parts)
        pick = [x for x in loose if x.stem in ("hr1_walk_01", "hr1_trot_01", "hr1_gallop_01", "hr1_jumping_attack_01",
                                                "hr1_stand_01", "hr1_attack_05")]
        got += pick + [x for x in loose if x not in pick][:max(0, 12 - len(pick))]
    worst = (0.0, 0.0)
    for f in got[:12]:
        p.target_armature = rig
        rr = op(bpy.ops.tw_bridge.import_ca_horse_clip, filepath=str(f))
        a = rig.animation_data.action
        a.name = "check_real_" + f.stem
        rx, _l = export_horse()
        if rr != {"FINISHED"} or rx != {"FINISHED"}:
            problems.append(f"CA's {f.name}: import {rr}, export {rx}")
            continue
        mine = ae.read_anim((folder / (ae.safe(a.name) + ".anim")).read_bytes())
        caf = hc.read_clip(f.read_bytes())   # CA's hr1_trot_01 is version 5
        full = {"frames": [[(t if t is not None else sk["bind"][n][0], qq if qq is not None else sk["bind"][n][1])
                            for (n, _p), (t, qq) in zip(caf["bones"], fr)] for fr in caf["frames"]]}
        order = [n for n, _ in caf["bones"]]
        mine_sub = {"frames": [[fr[[n for n, _ in mine["bones"]].index(n)] for n in order] for fr in mine["frames"]]}
        d = diff(full, mine_sub)
        worst = (max(worst[0], d[0]), max(worst[1], d[1]))
        if len(mine["frames"]) != len(caf["frames"]) or d[0] > 1e-3 or d[1] > 0.1:
            problems.append(f"CA's {f.name}: {len(mine['frames'])}/{len(caf['frames'])} frames, {d[0] * 1000:.2f} mm {d[1]:.2f} deg")
    notes.append(f"CA's own horse clips: {len(got[:12])} round-tripped (incl. {', '.join(x.stem for x in got[:3])}; worst {worst[0] * 1000:.2f} mm, {worst[1]:.3f} deg)"
                 if got else "no CA horse clips under CA_REAL_DIR (clips/*.anim): synthetic CA walk only")
    p.clip_body = "FOOT"
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


def hc_fcurves(action):
    """Added by a separate AI (builder "horseanim"): an action's F-curves (Blender 4.4+ layered actions and older)."""
    out = list(getattr(action, "fcurves", None) or [])
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out += list(bag.fcurves)
    return out


# ----------------------------------------------------------------------------- check 43 (added by a separate AI, horsearcher)
@check("43 horse archers and javelin riders (a rider's shot)")
def c_horse_archer(name):
    """Added by a separate AI (builder "horsearcher", round 8; docs/designs/horsearcher.md). (a) The weapon types Horse
    archer and Javelin rider set their weapon set and Who moves = Rider, name the CA unit to copy, and ask for a whole
    shot from the saddle; Bow with Who moves = Rider asks for it too and no longer says riders take no shooting; a
    'Standing Draw Arrow' ticks the shot on a rider's list. (b) A fire clip with a RELEASE marker exported with Who moves
    = Rider keeps the marker's release (the same as the Foot export) and is seated (hips at the saddle, legs in CA's
    seat, the animroot still); clips.json has role fire, seat rider, release marked. (c) Without the marker, a sideways
    bow shot (the Mixamo walk) with Face the Shot Forward on is turned BEFORE seating: turned_deg as on foot, the seat
    still square (legs in the seat pose), the release the same as the Foot export's guess, the shot forward. (d) A draw
    clip (aim) exported as Rider is a fire clip with a release; as Foot it stays aim. (The editor's part, seating and
    turning the shot to CA's four directions, is tested in phar_scan/test_horsearcher.py.)"""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Quaternion
    pre = importlib.import_module(ADDON + ".core.presets")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    rd = importlib.import_module(ADDON + ".core.rider")
    cc = importlib.import_module(ADDON + ".core.clip_checks")
    problems, notes = [], []
    t0 = time.time()
    # (a) the weapon types
    p = fresh()
    for key, kind in (("HORSE_ARCHER", "bow"), ("JAVELIN_RIDER", "javelin")):
        entry = pre.PRESETS[key]
        p.clip_body = "FOOT"
        p.unit_preset = key
        fire = [it for it in pre.shopping(key) if it["role"] == "fire" and it["needed"]]
        txt = pre.plain_list(key)
        if p.weapon_set != entry["weapon_set"] or p.clip_body != "RIDER" or not fire \
                or entry["copy_from"]["unit"] not in txt or "(rider)" not in txt:
            problems.append(f"{key}: Weapon {p.weapon_set}, Who moves {p.clip_body}, fire lines {len(fire)}")
        notes.append(f"{key} -> {entry['copy_from']['name']} ({entry['copy_from']['table']})")
    bow_rider = pre.plain_list("BOW", body="RIDER")
    if "take no shooting" in bow_rider or "whole shot from the saddle" not in bow_rider:
        problems.append("Bow + Rider list still refuses shooting")
    folder_dl = OUT / "horsearcher_clips"
    folder_dl.mkdir(parents=True, exist_ok=True)
    (folder_dl / "Standing Draw Arrow.fbx").write_bytes(b"")
    ticks = [it["have"] for it in pre.checklist(folder_dl, "HORSE_ARCHER", ae.role_of) if it["role"] == "fire" and it["needed"]]
    if ticks != [["Standing Draw Arrow.fbx"]]:
        problems.append(f"'Standing Draw Arrow' doesn't tick the rider's shot: {ticks}")
    p.unit_preset = "SWORD_SHIELD"
    p.clip_body = "FOOT"
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        notes.append("TW_RIG_GLTF / MIXAMO_FBX not set: exports not run")
        return log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
                   + (f"; problems: {problems}" if problems else ""))
    # (b)-(d) exports
    p.unit_preset = "BOW"
    p.clip_body = "FOOT"
    p.in_place_anim = True
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"
    f0 = int(round(act.frame_range[0]))

    def export(stem, body):
        p.clip_body = body
        act.name = stem + "_TW"
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        return r, listed.get(stem + ".anim") or {}, ae.read_anim((folder / (stem + ".anim")).read_bytes())

    def q(v):
        return Quaternion((v[3], v[0], v[1], v[2]))

    def seated(clip):
        names = [n for n, _p in clip["bones"]]
        legs = max(1 - abs(q(fr[names.index(b)][1]).dot(q(rd.SEAT_ROT[b]))) for fr in clip["frames"]
                   for b in ("upperleg_left", "upperleg_right", "lowerleg_left", "lowerleg_right"))
        hips = [fr[names.index("root")][0][1] for fr in clip["frames"]]
        root = max(Vector(fr[0][0]).length + (1 - abs(q(fr[0][1]).w)) for fr in clip["frames"])
        return legs < 1e-4 and all(abs(h - rd.SEAT_HIPS[0][1]) < 0.02 for h in hips) and root < 1e-4, \
            f"legs {legs:.1e}, hips {min(hips):.2f}-{max(hips):.2f} m, animroot {root:.1e}"
    # (b) a marked release
    p.missile_face_forward = False
    act.pose_markers.new("RELEASE").frame = f0 + 12
    rb1, foot, _fa = export("check_ha_fire_marked", "FOOT")
    rb2, ride, ra = export("check_ha_fire_marked", "RIDER")
    ok, how = seated(ra)
    if rb1 != {"FINISHED"} or rb2 != {"FINISHED"} or not ok or ride.get("release_how") != "marked" \
            or abs((ride.get("release") or -1) - (foot.get("release") or -2)) > 1e-3 or ride.get("role") != "fire" \
            or ride.get("seat") != "rider":
        problems.append(f"marked: foot {foot.get('release')} rider {ride.get('release')} ({ride.get('release_how')}), role "
                        f"{ride.get('role')}, seat {ride.get('seat')}; {how}")
    notes.append(f"RELEASE marker kept through seating ({ride.get('release')} s, foot {foot.get('release')} s); {how}")
    for m in list(act.pose_markers):
        act.pose_markers.remove(m)
    # (c) a guessed release and Face the Shot Forward, before seating
    p.missile_face_forward = True
    rc1, foot, _fa = export("check_ha_fire_guess", "FOOT")
    rc2, ride, ra = export("check_ha_fire_guess", "RIDER")
    ok, how = seated(ra)
    shot = ((ride.get("checks") or {}).get("missile") or {}).get("shot") or {}
    again = cc.missile(ra["bones"], ra["frames"], "fire", "bow", ride.get("release"))
    if rc1 != {"FINISHED"} or rc2 != {"FINISHED"} or not ok or ride.get("release_how") != "guessed" \
            or abs((ride.get("release") or -1) - (foot.get("release") or -2)) > 1e-3 \
            or abs((ride.get("turned_deg") or 0) - (foot.get("turned_deg") or 0)) > 0.2 or not foot.get("turned_deg") \
            or abs(shot.get("deg", 99)) > cc.SHOT_DEG or abs((again.get("shot") or {}).get("deg", 99)) > cc.SHOT_DEG:
        problems.append(f"guessed: foot {foot.get('release')} turned {foot.get('turned_deg')}; rider {ride.get('release')} "
                        f"turned {ride.get('turned_deg')}, shot {shot}, written clip {again.get('shot')}; {how}")
    notes.append(f"sideways shot turned {ride.get('turned_deg')} deg before seating (foot {foot.get('turned_deg')}), seat "
                 f"square, shot {shot.get('deg')} deg, release {ride.get('release')} s as on foot")
    # (d) a draw clip on a rider is a whole shot
    p.missile_face_forward = False
    rd1, foot, _fa = export("check_ha_draw_arrow", "FOOT")
    rd2, ride, _ra = export("check_ha_draw_arrow", "RIDER")
    if rd1 != {"FINISHED"} or rd2 != {"FINISHED"} or foot.get("role") != "aim" or ride.get("role") != "fire" \
            or "release" not in ride:
        problems.append(f"draw clip: foot role {foot.get('role')}, rider role {ride.get('role')} release {ride.get('release')}")
    notes.append(f"a draw clip: foot '{foot.get('role')}', rider '{ride.get('role')}' out at {ride.get('release')} s")
    p.clip_body = "FOOT"
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 47 (added by a separate AI, beastclips)
def _beast_gait(sk, n, speed, phase, start=None):
    """Added by a separate AI (builder "beastclips", round 9). A synthetic CA-like clip on any mount skeleton: every bone
    at its bind pose, the animroot travelling forward (+z) at `speed`, the bones in `phase` swinging about their own x."""
    import math as _m
    bones = [tuple(b) for b in sk["bones"]]
    t0 = start if start is not None else (0.0, 0.0, 0.0)
    frames = []
    for k in range(n):
        u = k / (n - 1)
        fr = []
        for nm, _p in bones:
            t, q = (list(x) for x in sk["bind"][nm])
            if nm == "animroot":
                t = [t0[0], t0[1], t0[2] + speed * k / 20.0]
            elif nm == "root":
                t[1] += 0.03 * _m.sin(4 * _m.pi * u)
            elif nm in phase:
                a = _m.radians(20.0) * _m.sin(2 * _m.pi * (u + phase[nm])) / 2
                x1, y1, z1, w1 = q
                x2, y2, z2, w2 = _m.sin(a), 0.0, 0.0, _m.cos(a)
                q = [w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2]
            fr.append((tuple(t), tuple(q)))
        frames.append(fr)
    return bones, frames


@check("47 ox and camel clips of your own (Who moves: Horse, ox or camel)")
def c_beast_clips(name):
    """Added by a separate AI (builder "beastclips", round 9; docs/designs/beastclips.md). Check 41's horse steps on Add
    Pharaoh Ox Rig (oxen01) and Add Pharaoh Camel Rig (camel01), with a synthetic CA walk on each real skeleton the
    add-on carries (CA's ox walk is 17 frames, 1.20 m; the camel's 33 frames, 2.12 m: measured on CA's real files):
    Import CA Mount Clip makes it an action, Export Pharaoh Animation with Who moves: Horse, ox or camel writes it back
    unchanged (16-bit rounding) as an oxen01 / camel01 clip of every bone; an edited neck keeps CA's length and animroot
    exactly; a longer action, Foot on the ox rig and a horse clip on the camel rig are refused; clips.json says oxen01 /
    camel01, the role and the "mount" facts. A small quadruped from another pack retargets onto the camel rig (legs
    matched to left_upperarm, left_leg_0 ...). With CA_REAL_DIR (CA's animations/battle/oxen01 and camel01 folders, or the
    editor's copied clips/ next to a parts.json naming oxen01/camel01), up to 6 of CA's own clips of each round-trip.
    The editor's part (the <key>_oxen / <key>_camel tables) is tested in phar_scan/test_beastclips.py."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Quaternion
    t0 = time.time()
    ae = importlib.import_module(ADDON + ".core.anim_export")
    gs = importlib.import_module(ADDON + ".core.game_skeleton")
    hc = importlib.import_module(ADDON + ".core.horse_clip")
    p = fresh()
    problems, notes = [], []
    folder = OUT / "anims" / "pharaoh"
    ca_dir = OUT / "check_beast_clips_ca"
    ca_dir.mkdir(parents=True, exist_ok=True)

    def q(v):
        return Quaternion((v[3], v[0], v[1], v[2]))

    def diff(a, b):
        dt = dr = 0.0
        for fa, fb in zip(a["frames"], b["frames"]):
            for (ta, qa), (tb, qb) in zip(fa, fb):
                dt = max(dt, (Vector(ta) - Vector(tb)).length)
                d = math.degrees(q(qa).rotation_difference(q(qb)).angle) % 360
                dr = max(dr, d if d <= 180 else 360 - d)
        return dt, dr

    def op(fn, **kw):
        try:
            return fn(**kw)
        except RuntimeError:
            return {"CANCELLED"}

    def export(rig):
        select_only([rig], rig)
        res = op(bpy.ops.tw_bridge.export_pharaoh_anim)
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]} \
            if (folder / "clips.json").is_file() else {}
        return res, listed
    beasts = {"oxen01": ("ox", 110, "ox_cathay_walk_1_01", 17, 1.5,
                         {"upperarm_left": 0.0, "upperarm_right": 0.5, "leg_left_0": 0.75, "leg_right_0": 0.25}),
              "camel01": ("camel", 53, "camel01_walk", 33, 1.325,
                          {"left_upperarm": 0.0, "right_upperarm": 0.5, "left_leg_0": 0.75, "right_leg_0": 0.25})}
    rigs = {}
    for skn, (word, nb, ca_name, nf, speed, phase) in beasts.items():
        p.clip_body = "FOOT"
        r = bpy.ops.tw_bridge.add_pharaoh_mount_rig(skeleton=skn)
        rig = rigs[skn] = p.target_armature
        sk = gs.builtin_skeleton(skn)
        bones, frames = _beast_gait(sk, nf, speed, phase)
        ca_path = ca_dir / f"{ca_name}.anim"
        ae.write_anim(ca_path, skn, bones, frames)
        ca = ae.read_anim(ca_path.read_bytes())
        # (a) import
        r1 = bpy.ops.tw_bridge.import_ca_horse_clip(filepath=str(ca_path))
        act = rig.animation_data.action if rig.animation_data else None
        src = hc.source_of(act)
        if r != {"FINISHED"} or r1 != {"FINISHED"} or act is None or p.clip_body != "HORSE" or not src \
                or src["frames"] != nf or len(rig.data.bones) != nb:
            problems.append(f"{word}: rig {r} ({len(rig.data.bones)} bones), import {r1}, who moves {p.clip_body}")
            continue
        # (b) unchanged round trip
        act.name = f"check_{word}_walk_same"
        r2, listed = export(rig)
        same = ae.read_anim((folder / f"check_{word}_walk_same.anim").read_bytes())
        dt, dr = diff(ca, same)
        e = listed.get(f"check_{word}_walk_same.anim") or {}
        if r2 != {"FINISHED"} or same["skeleton"] != skn or same["bones"] != ca["bones"] or len(same["frames"]) != nf \
                or dt > 1e-4 or dr > 0.05:
            problems.append(f"{word} unchanged export: {r2}, {same['skeleton']}, {len(same['bones'])} bones, "
                            f"{len(same['frames'])} frames, worst {dt * 1000:.3f} mm {dr:.3f} deg")
        if e.get("role") != "walk" or e.get("skeleton") != skn or not (e.get("mount") or {}).get("kept_path") \
                or "horse" in e or (e.get("mount") or {}).get("animal") != word:
            problems.append(f"{word} clips.json entry {({k: e.get(k) for k in ('role', 'skeleton', 'mount', 'horse')})}")
        # (c) an edited neck and hips, the animroot moved too (put back)
        for f in range(1, nf + 1):
            bpy.context.scene.frame_set(f)
            for bn, ang, lift in (("neck_0", -15.0, 0.0), ("root", 0.0, 0.05), ("animroot", 0.0, 0.3)):
                pb = rig.pose.bones[bn]
                pb.rotation_quaternion = pb.rotation_quaternion @ Quaternion((1, 0, 0), math.radians(ang))
                pb.location = pb.location + Vector((0, lift, 0))
                pb.keyframe_insert("rotation_quaternion", frame=f)
                pb.keyframe_insert("location", frame=f)
        act.name = f"check_{word}_walk_proud"
        r3, listed = export(rig)
        ed = ae.read_anim((folder / f"check_{word}_walk_proud.anim").read_bytes())
        root_err = max((Vector(a[0][0]) - Vector(b[0][0])).length + (1 - abs(q(a[0][1]).dot(q(b[0][1]))))
                       for a, b in zip(ca["frames"], ed["frames"]))
        ni = [n for n, _ in ca["bones"]].index("neck_0")
        neck = max(math.degrees(q(a[ni][1]).rotation_difference(q(b[ni][1])).angle) for a, b in zip(ca["frames"], ed["frames"]))
        neck = 360 - neck if neck > 180 else neck
        if r3 != {"FINISHED"} or len(ed["frames"]) != nf or root_err > 1e-4 or not 10 < neck < 20:
            problems.append(f"{word} edited export: {r3}, {len(ed['frames'])} frames, animroot off by {root_err:.5f}, "
                            f"neck {neck:.1f} deg")
        # (d) a longer action is refused; (e) Foot on the animal's rig is refused
        pb = rig.pose.bones["neck_0"]
        pb.keyframe_insert("rotation_quaternion", frame=nf + 4)
        before = (folder / f"check_{word}_walk_proud.anim").read_bytes()
        r4, _l = export(rig)
        for fc in [fc for fc in hc_fcurves(act) if fc.data_path.startswith('pose.bones["neck_0"]')]:
            for kp in [k for k in fc.keyframe_points if k.co.x > nf + 0.5]:
                fc.keyframe_points.remove(kp)
        p.clip_body = "FOOT"
        r5, _l = export(rig)
        p.clip_body = "HORSE"
        if r4 != {"CANCELLED"} or (folder / f"check_{word}_walk_proud.anim").read_bytes() != before or r5 != {"CANCELLED"}:
            problems.append(f"{word} refusals: a longer action {r4}, Foot on the {word} rig {r5}")
        notes.append(f"{word} ({skn}, {nb} bones): CA-like walk round trip within {dt * 1000:.3f} mm / {dr:.3f} deg, "
                     f"edited neck {neck:.1f} deg with CA's {nf} frames and animroot (worst {root_err:.1e})")
    # (f) a horse clip on the camel rig is refused; the horse rig still reads Horse
    hb, hf = _horse_gait(gs.builtin_skeleton("horse01"), 27, 1.3)
    hpath = ca_dir / "hr1_walk_01.anim"
    ae.write_anim(hpath, "horse01", hb, hf)
    if "camel01" in rigs:
        p.target_armature = rigs["camel01"]
        r6 = op(bpy.ops.tw_bridge.import_ca_horse_clip, filepath=str(hpath))
        if r6 != {"CANCELLED"}:
            problems.append(f"a horse clip on the camel rig was not refused ({r6})")
    # (g) another quadruped retargeted onto the camel rig
    if "camel01" in rigs:
        rig = rigs["camel01"]
        p.target_armature = rig
        quad, qact = _quadruped_rig(name="check_quad_src47")
        p.source_armature = quad
        select_only([rig], rig)
        r7 = op(bpy.ops.tw_bridge.retarget_quadruped)
        bones_q = [{"name": b.name, "parent": b.parent.name if b.parent else "", "head": tuple(quad.matrix_world @ b.head_local),
                    "tail": tuple(quad.matrix_world @ b.tail_local)} for b in quad.data.bones]
        m = hc.match_quadruped(bones_q, hc.MOUNT_CHAINS["camel01"])
        want = {"left_upperarm": "upper_arm.L", "right_upperarm": "upper_arm.R", "left_leg_0": "thigh.L",
                "root": "pelvis", "head": "head", "tail_0": "tail.001", "left_foot_index_0": "hind_hoof.L"}
        wrong = {k: (m["map"].get(k), v) for k, v in want.items() if m["map"].get(k) != v}
        ract = rig.animation_data.action if rig.animation_data else None
        if ract is not None:
            ract.name = "check_camel_from_quad"
        r8, listed = export(rig)
        rq = ae.read_anim((folder / "check_camel_from_quad.anim").read_bytes()) if r8 == {"FINISHED"} else {"frames": []}
        travel = (Vector(rq["frames"][-1][0][0]) - Vector(rq["frames"][0][0][0])) if rq["frames"] else Vector()
        e2 = listed.get("check_camel_from_quad.anim") or {}
        if r7 != {"FINISHED"} or r8 != {"FINISHED"} or wrong or len(rq["frames"]) != 30 or travel.z < 1.0 \
                or (e2.get("mount") or {}).get("kept_path") is not False or e2.get("skeleton") != "camel01":
            problems.append(f"camel retarget: {r7}, export {r8}, wrong {wrong}, {len(rq['frames'])} frames, travel "
                            f"{tuple(round(x, 2) for x in travel)}, clips.json {e2.get('mount')}")
        notes.append(f"a quadruped retargeted onto the camel ({len(m['map'])} camel bones matched), travels {travel.z:.2f} m")
    # (h) CA's own ox and camel clips (CA_REAL_DIR)
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    done = []
    worst = (0.0, 0.0)
    for skn, rig in rigs.items():
        if not (real and real.is_dir()):
            break
        got = sorted(x for x in real.rglob("*.anim") if skn in x.parts and "battle" in x.parts)
        for pj in real.rglob("parts.json"):
            try:
                if json.loads(pj.read_text(encoding="utf-8")).get("skeleton") == skn:
                    got += sorted((pj.parent / "clips").glob("*.anim"))
            except (ValueError, OSError):
                pass
        pick = [x for x in got if any(w in x.stem for w in ("walk", "gallop", "run", "charge", "stand_01", "attack_01"))]
        sk = gs.builtin_skeleton(skn)
        for f in (pick + [x for x in got if x not in pick])[:6]:
            p.target_armature = rig
            p.clip_body = "HORSE"
            rr = op(bpy.ops.tw_bridge.import_ca_horse_clip, filepath=str(f))
            a = rig.animation_data.action
            a.name = "check_real_" + f.stem
            rx, _l = export(rig)
            if rr != {"FINISHED"} or rx != {"FINISHED"}:
                problems.append(f"CA's {f.name}: import {rr}, export {rx}")
                continue
            mine = ae.read_anim((folder / (ae.safe(a.name) + ".anim")).read_bytes())
            caf = hc.read_clip(f.read_bytes())
            full = {"frames": [[(t if t is not None else sk["bind"][n][0], qq if qq is not None else sk["bind"][n][1])
                                for (n, _p), (t, qq) in zip(caf["bones"], fr)] for fr in caf["frames"]]}
            order = [n for n, _ in caf["bones"]]
            idx = [n for n, _ in mine["bones"]]
            d = diff(full, {"frames": [[fr[idx.index(n)] for n in order] for fr in mine["frames"]]})
            worst = (max(worst[0], d[0]), max(worst[1], d[1]))
            done.append(f.stem)
            if len(mine["frames"]) != len(caf["frames"]) or d[0] > 1e-3 or d[1] > 0.1:
                problems.append(f"CA's {f.name}: {len(mine['frames'])}/{len(caf['frames'])} frames, {d[0] * 1000:.2f} mm "
                                f"{d[1]:.2f} deg")
    notes.append(f"CA's own ox/camel clips: {len(done)} round-tripped ({', '.join(done[:4])}; worst {worst[0] * 1000:.2f} mm, "
                 f"{worst[1]:.3f} deg)" if done else "no CA ox/camel clips under CA_REAL_DIR: synthetic CA walks only")
    p.clip_body = "FOOT"
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 48 (added by a separate AI, breakup)

def _breakup_fixture(folder, fx, rmv2, cw, write_anim, empty=False):
    """CA's break-up of the check-38 chariot, made here in CA's measured format (no CA files needed): 4 static pieces
    (body, left wheel, right wheel, pole) whose frame 0 is the live chariot moved 0.6 m forward, matrix index = bone,
    positions around the pivot; a 3-frame clip that lifts, spins and scatters them (the left wheel starts turned 180
    degrees about y, as many of CA's pieces do). Returns (frames as game 4x4 per bone, CA's model)."""
    import numpy as np
    from mathutils import Matrix, Quaternion, Vector as V
    idx = {n: i for i, (n, _p) in enumerate(fx["bones"])}
    groups = [("body", 0), ("wheel_left_0", 1), ("wheel_right_0", 2), ("pole_0", 3)]
    pos, tri = {b: [] for _n, b in groups}, {b: [] for _n, b in groups}
    for q in fx["ca"].lods[0].parts:
        t = q.indices.reshape(-1, 3)
        for name, b in groups:
            sel = q.vertices["bone"][:, 0] == idx[name]
            keep = sel[t].all(1)
            remap = np.cumsum(sel) - 1
            tri[b].append(remap[t[keep]] + sum(len(x) for x in pos[b]))
            pos[b].append(q.vertices["pos"][sel, :3].astype(np.float64))
    s = V((0.0, 0.0, 0.6))

    def G(t, axis=(0, 1, 0), deg=0.0):
        return Matrix.Translation(V(t)) @ Quaternion(V(axis), math.radians(deg)).to_matrix().to_4x4()
    f0 = [G(s), G((0.82, 0.37, 0.6), (0, 1, 0), 180), G(s), G((0.0, 0.6, 2.2))]
    f1 = [Matrix.Translation(V((0, 0.5, 0))) @ m for m in f0]
    f1[1] = f1[1] @ G((0, 0, 0), (1, 0, 0), 90)
    f2 = [G((0.4, -0.2, 0.8), (0, 0, 1), 10), G((2.0, 0.05, 0.6), (0, 0, 1), 90), G((-2.0, 0.05, 0.2), (0, 0, 1), -90),
          G((0.5, 0.0, 3.0), (0, 1, 0), 30)]
    frames = [f0, f1, f2]
    m = rmv2.Model(version=7, skeleton="building")
    lod = rmv2.Lod(distance=1000.0, level=0, quality=2, pad=b"\0\0\0")
    for _n, b in groups:
        x = np.concatenate(pos[b]) + np.array(s)
        A = np.array(f0[b].inverted())
        y = x @ A[:3, :3].T + A[:3, 3]
        pv = (y.min(0) + y.max(0)) / 2
        v = np.zeros(len(y), cw.STATIC_DTYPE)
        v["pos"][:, :3] = (y - pv).astype(np.float16)
        v["pos"][:, 3] = 1.0
        p = rmv2.Part(material_type=68, shader_name=b"default_dry\0")
        p.material = rmv2.Material(vertex_type=0, name="building_piece01_destruct01_ani")
        p.material.textures = [(rmv2.TEX_DIFFUSE, "warmachines/chariot/test_chariot/tex/test_chariot_01_diffuse.dds")]
        p.material.matrix_index = b
        p.material.transform = np.asarray(pv, "<f4").tobytes() + rmv2.Material.identity_transform()[12:]
        p.raw_vertices, p.vertex_count = v.tobytes(), len(v)
        p.indices = np.concatenate(tri[b]).ravel().astype("<u2")
        lod.parts.append(p)
    m.lods.append(lod)
    folder = Path(folder)
    (folder / "test_chariot_01_destruct.rigid_model_v2").write_bytes(rmv2.write(m))

    def tq(M):
        t, q, _s = M.decompose()
        return (tuple(t), (q.x, q.y, q.z, q.w))
    write_anim(folder / "test_chariot_01_destruct.anim", "building", [("building_piece01_destruct01_anim", -1)] * 4,
               [[tq(M) for M in fr] for fr in (frames[:1] if empty else frames)], fps=20)   # empty: held still, as CA's
    return frames, m


def _near(a, b):
    """Distance from every point of a to the nearest point of b (metres)."""
    import numpy as np
    from mathutils.kdtree import KDTree
    kd = KDTree(len(b))
    for i, x in enumerate(b):
        kd.insert(Vector(x), i)
    kd.balance()
    return np.array([kd.find(Vector(x))[2] for x in a])


@check("48 chariot break-up: your pieces on CA's flight")
def c_chariot_breakup(name):
    """Added by a separate AI (round 9, builder "breakup"; docs/designs/breakup.md). The CA-shaped chariot of check 38
    with a CA-style break-up made here (4 static pieces, frame 0 = the chariot moved 0.6 m forward, a 3-frame clip) in
    its chariot.json. Break-up Pieces: the body, both wheels and the pole each go to their CA piece, keyed to fly
    (frame 3 = CA's last frame). Export Break-up: CA's format (header "building", CA's one level at 1000 m, parts
    68/static, matrix index = bone, parent -1, no attach points, CA's part name), and every vertex placed by the clip's
    first frame (t + R (v + pivot)) lies on the chariot moved 0.6 m (under 2 mm); the wreck where the pieces land =
    the pieces at the last frame (under 5 mm) and is marked as the break-up's; Export Wreck's posed wreck now carries
    the 0.6 m and is never replaced by Export Break-up; one click without pieces makes them (hidden); a bone number
    outside CA's clip and an empty CA clip are refused. With CA_REAL_DIR: every real chariot whose break-up is found
    (chariot.json, or <model>_destruct.* anywhere under it) is cut from CA's own chariot and exported: frame 0 lies on
    CA's live model (median under 1 cm), CA's bones covered, and the landing wreck compared with CA's wreck."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    import shutil
    cb = importlib.import_module(ADDON + ".core.chariot_body")
    cbu = importlib.import_module(ADDON + ".core.chariot_breakup")
    cw = importlib.import_module(ADDON + ".core.chariot_wreck")
    rmv2 = importlib.import_module(ADDON + ".core.rmv2")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    problems, notes, t0 = [], [], time.time()
    p = fresh()
    src = OUT / "check_breakup_ca"
    if src.exists():
        shutil.rmtree(src)
    fx = _chariot_fixture(src, rmv2, ae.write_anim)
    frames, ca_bu = _breakup_fixture(src, fx, rmv2, cw, ae.write_anim)
    man = {"file": "test_chariot_01.rigid_model_v2", "tech": "tech/test_chariot_01.anim", "engine": "test_engine",
           "model": "warmachines/chariot/test_chariot/test_chariot_01.rigid_model_v2",
           "break_up": "warmachines/chariot/test_chariot/test_chariot_01_destruct.rigid_model_v2",
           "break_up_anim": "warmachines/chariot/test_chariot/test_chariot_01_destruct.anim",
           "break_up_file": "test_chariot_01_destruct.rigid_model_v2",
           "break_up_anim_file": "test_chariot_01_destruct.anim"}
    (src / "chariot.json").write_text(json.dumps(man), encoding="utf-8")
    r = bpy.ops.tw_bridge.import_ca_chariot(filepath=str(src / "chariot.json"))
    rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
    if r != {"FINISHED"} or rig is None:
        return log("FAIL", name, f"Import CA Chariot: {r}")
    live = np.concatenate([q.vertices["pos"][:, :3].astype(np.float64) for q in fx["ca"].lods[0].parts])
    shift = np.array(cbu.SHIFT)
    # (a) Break-up Pieces
    select_only([rig], rig)
    r = bpy.ops.tw_bridge.chariot_breakup_pieces()
    pieces = cbu.pieces_of(rig)
    want = {0: (0, 0.75, -0.1), 1: (0.82, 0.37, 0), 2: (-0.82, 0.37, 0), 3: (0, 0.6, 1.6)}   # CA piece centres (game)
    got = {}
    for o in pieces:
        n = len(o.data.vertices)
        co = np.zeros(n * 3)
        o.data.vertices.foreach_get("co", co)
        g = ae.C.inverted().to_3x3()
        gp = co.reshape(n, 3) @ np.array(g).T
        got.setdefault(int(o[cbu.PIECE]), []).append(gp)
    centres = {b: ((np.concatenate(v).min(0) + np.concatenate(v).max(0)) / 2) for b, v in got.items()}
    if r != {"FINISHED"} or sorted(got) != [0, 1, 2, 3] or \
            any(np.linalg.norm(centres[b] - np.array(c)) > 0.05 for b, c in want.items() if b in centres):
        problems.append(f"pieces: {r}, bones {sorted(got)}, centres { {b: c.round(2).tolist() for b, c in centres.items()} }")
    wl = next((o for o in pieces if int(o[cbu.PIECE]) == 1), None)
    if wl is not None and wl.animation_data and wl.animation_data.action:
        bpy.context.scene.frame_set(3)
        M = rig.matrix_world.inverted() @ wl.matrix_world
        want3 = cbu.to_armature(_breakup_preview_move(frames, 2, 1, shift))
        err = max(abs(a - b) for ra, rb in zip(M, want3) for a, b in zip(ra, rb))
        bpy.context.scene.frame_set(1)
        if err > 1e-3:
            problems.append(f"preview: the left wheel at frame 3 is {err:.4f} off CA's last frame")
    else:
        problems.append("preview: the left wheel piece is not keyed")
    # (b) Export Break-up
    folder = Path(p.output_dir) / "chariot"
    for f in folder.glob("check_bu*"):
        f.unlink()
    select_only([rig], rig)
    r = bpy.ops.tw_bridge.export_chariot_breakup(name="check_bu")
    bf = folder / "check_bu_destruct.rigid_model_v2"
    if r != {"FINISHED"} or not bf.is_file():
        return log("FAIL", name, f"Export Break-up: {r}; " + "; ".join(problems))
    m = rmv2.read(bf.read_bytes())
    bj = json.loads((folder / "check_bu_destruct.json").read_text(encoding="utf-8"))
    kinds = {(q.material_type, q.material.vertex_type, q.material.parent_matrix_index, len(q.material.attachments),
              q.material.name) for q in m.lods[0].parts}
    if m.skeleton != "building" or [(l.distance, l.level) for l in m.lods] != [(1000.0, 0)] or \
            kinds != {(68, 0, -1, 0, "building_piece01_destruct01_ani")} or \
            sorted({q.material.matrix_index for q in m.lods[0].parts}) != [0, 1, 2, 3] or bj["bones"] != 4:
        problems.append(f"format: {m.skeleton!r}, levels {[(l.distance, l.level) for l in m.lods]}, kinds {kinds}")
    placed, landed = [], []
    for q in m.lods[0].parts:
        v = np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)
        y = v["pos"][:, :3].astype(np.float64) + np.frombuffer(q.material.transform[:12], "<f4")
        G0 = np.array(frames[0][q.material.matrix_index])
        GL = np.array(frames[-1][q.material.matrix_index])
        placed.append(y @ G0[:3, :3].T + G0[:3, 3])
        landed.append(y @ GL[:3, :3].T + GL[:3, 3])
        bb = np.array(q.bbox)
        if np.abs(bb[:3] - y.min(0)).max() > 2e-3 or np.abs(bb[3:] - y.max(0)).max() > 2e-3:
            problems.append(f"part bbox {bb.round(3)} is not stored + pivot")
            break
    placed, landed = np.concatenate(placed), np.concatenate(landed)
    d0 = _near(placed - shift, live)
    if d0.max() > 0.002:
        problems.append(f"frame 0 is not the chariot moved 0.6 m: up to {d0.max() * 1000:.1f} mm off")
    # (c) the wreck where they land
    wj_path = folder / "check_bu_destroyed.json"
    wj = json.loads(wj_path.read_text(encoding="utf-8")) if wj_path.is_file() else {}
    if wj.get("source") != "break-up":
        problems.append(f"landing wreck: {wj.get('source')!r}")
    else:
        w = rmv2.read((folder / "check_bu_destroyed.rigid_model_v2").read_bytes())
        wp = np.concatenate([np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64)
                             + np.frombuffer(q.material.transform[:12], "<f4") for q in w.lods[0].parts])
        dl = _near(wp, landed)
        if dl.max() > 0.005 or w.skeleton != "building" or wj.get("shift") != [0.0, 0.0, 0.0]:
            problems.append(f"landing wreck: up to {dl.max() * 1000:.1f} mm from the pieces' last frame, {w.skeleton!r}")
        notes.append(f"break-up {len(m.lods[0].parts)} parts on 4 bones, frame 0 within {d0.max() * 1000:.2f} mm of the "
                     f"chariot +0.6 m; wreck where they land within {dl.max() * 1000:.2f} mm")
    # (d) Export Wreck (posed) carries the 0.6 m and is not replaced by Export Break-up
    rig.data.pose_position = "REST"
    select_only([rig], rig)
    r = bpy.ops.tw_bridge.export_chariot_wreck(name="check_bu")
    wj = json.loads(wj_path.read_text(encoding="utf-8"))
    w = rmv2.read((folder / "check_bu_destroyed.rigid_model_v2").read_bytes())
    wp = np.concatenate([np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64)
                         + np.frombuffer(q.material.transform[:12], "<f4") for q in w.lods[0].parts])
    dw = _near(wp - shift, live)
    if r != {"FINISHED"} or wj.get("shift") != [0.0, 0.0, 0.6000000238418579] and wj.get("shift") != [0.0, 0.0, 0.6] \
            or dw.max() > 0.005:
        problems.append(f"Export Wreck: shift {wj.get('shift')}, standing wreck {dw.max() * 1000:.1f} mm off the chariot +0.6 m")
    res = cbu.export_breakup(bpy.context, rig, folder, "check_bu")
    if not (res.get("wreck") or {}).get("skipped") or \
            json.loads(wj_path.read_text(encoding="utf-8")).get("source") == "break-up":
        problems.append(f"Export Break-up replaced Export Wreck's wreck: {res.get('wreck')}")
    # (e) one click without pieces; a bad bone number
    cbu._remove(cbu.pieces_of(rig))
    res = cbu.export_breakup(bpy.context, rig, folder, "check_bu1", wreck=False)
    col = bpy.context.view_layer.layer_collection.children.get(f"{cbu.COLLECTION} ({rig.name})")
    if not res.get("made_pieces") or res["bones_used"] != [0, 1, 2, 3] or col is None or not col.hide_viewport \
            or (folder / "check_bu1_destroyed.json").exists():
        problems.append(f"one click: made {res.get('made_pieces')}, bones {res.get('bones_used')}, hidden "
                        f"{col.hide_viewport if col else None}")
    pc = cbu.pieces_of(rig)[0]
    pc[cbu.PIECE] = 9
    try:
        cbu.export_breakup(bpy.context, rig, folder, "check_bu2")
        problems.append("a piece on bone 9 (CA's clip has 4) was not refused")
    except cbu.BreakupError:
        pass
    # (f) an empty CA clip: refused
    src2 = OUT / "check_breakup_empty"
    if src2.exists():
        shutil.rmtree(src2)
    fx2 = _chariot_fixture(src2, rmv2, ae.write_anim)
    _breakup_fixture(src2, fx2, rmv2, cw, ae.write_anim, empty=True)
    (src2 / "chariot.json").write_text(json.dumps(man), encoding="utf-8")
    fresh()
    bpy.ops.tw_bridge.import_ca_chariot(filepath=str(src2 / "chariot.json"))
    rig2 = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
    try:
        cbu.make_pieces(bpy.context, rig2)
        problems.append("an empty CA break-up clip was not refused")
    except cbu.BreakupError as exc:
        notes.append(f"empty clip refused: '{str(exc)[:40]}...'")
    # (g) CA's real chariots (optional)
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    if real and real.is_dir():
        done = []
        for cj0 in sorted(real.rglob("chariot.json")):
            man0 = json.loads(cj0.read_text(encoding="utf-8"))
            mstem = Path(man0.get("file", "x")).stem
            bfile = (cj0.parent / man0["break_up_file"]) if man0.get("break_up_file") else \
                next(iter(sorted(real.rglob(f"{mstem}_destruct.rigid_model_v2"))), None)
            if bfile is None or not bfile.is_file() or not bfile.with_suffix(".anim").is_file():
                done.append(f"{cj0.parent.name}: no break-up found")
                continue
            tmpd = OUT / "check_real_breakup_src" / cj0.parent.name
            if tmpd.exists():
                shutil.rmtree(tmpd)
            shutil.copytree(cj0.parent, tmpd)
            shutil.copy(bfile, tmpd / bfile.name)
            shutil.copy(bfile.with_suffix(".anim"), tmpd / bfile.with_suffix(".anim").name)
            (tmpd / "chariot.json").write_text(json.dumps(dict(man0, break_up_file=bfile.name,
                                                               break_up_anim_file=bfile.with_suffix(".anim").name)),
                                               encoding="utf-8")
            fresh()
            bpy.ops.tw_bridge.import_ca_chariot(filepath=str(tmpd / "chariot.json"))
            rg = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
            if rg is None:
                problems.append(f"{cj0.parent.name}: import failed")
                continue
            out = OUT / "check_real_breakup" / cj0.parent.name
            stem = mstem[:40]
            try:
                rs = cbu.export_breakup(bpy.context, rg, out, stem)
            except cbu.BreakupError as exc:
                done.append(f"{mstem}: refused ({str(exc)[:30]}...)")
                continue
            ca = cbu.read_ca(cb.rig_info(rg))
            mm = rmv2.read(Path(rs["path"]).read_bytes())
            pts = []
            for q in mm.lods[0].parts:
                y = np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64) + \
                    np.frombuffer(q.material.transform[:12], "<f4")
                G0 = np.array(ca["frames"][0][q.material.matrix_index])
                pts.append(y @ G0[:3, :3].T + G0[:3, 3])
            pts = np.concatenate(pts)[::5] - shift
            lv = rmv2.read((tmpd / man0["file"]).read_bytes())
            lp = np.concatenate([q.vertices["pos"][:, :3].astype(np.float64) for q in lv.lods[0].parts
                                 if q.vertices is not None])
            d = _near(pts, lp)
            if np.median(d) > 0.01:
                problems.append(f"{mstem}: our break-up's frame 0 is {np.median(d) * 1000:.1f} mm (median) off CA's chariot")
            ca_bones = [b for b in ca["used"] if b >= 0]
            wv = ""
            caw = next(iter(sorted(real.rglob(f"{mstem}_destroyed.rigid_model_v2"))), None)
            if caw is not None and (rs.get("wreck") or {}).get("path"):
                A = rmv2.read(caw.read_bytes())
                B = rmv2.read(Path(rs["wreck"]["path"]).read_bytes())
                pa = np.concatenate([np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64)
                                     + np.frombuffer(q.material.transform[:12], "<f4") for q in A.lods[0].parts])
                pb = np.concatenate([np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64)
                                     + np.frombuffer(q.material.transform[:12], "<f4") for q in B.lods[0].parts])
                dw = _near(pb[::5], pa)
                wv = f", landing wreck {np.median(dw) * 1000:.0f} mm from CA's"
                if np.median(dw) > 0.1:
                    problems.append(f"{mstem}: the wreck where your pieces land is {np.median(dw):.2f} m (median) from CA's")
            done.append(f"{mstem}: {len(rs['bones_used'])}/{len(ca_bones)} bones, frame 0 {np.median(d) * 1000:.2f} mm{wv}")
        notes.append("real: " + "; ".join(done) if done else f"no chariot.json under {real}")
    else:
        notes.append("CA_REAL_DIR not set: real chariots skipped")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


def _breakup_preview_move(frames, f, b, shift):
    """The preview's expected game move of piece b at clip frame f: T(-s) G_f G_0^-1 T(s)."""
    from mathutils import Matrix as M
    s = M.Translation(Vector(tuple(shift)))
    return s.inverted() @ frames[f][b] @ frames[0][b].inverted() @ s


# ----------------------------------------------------------------------------- check 54 (added by a separate AI,
# builder "armoury", round 10): CA's parts library, Import CA Part. The library folder is what the unit editor's
# "Copy for Blender" writes (one folder per part: model, textures, parts.json, thumb.png); made up here, so no CA
# file is needed. CA's real khopesh is used too when CA_REAL_DIR holds one.

def _armoury_fixture(folder, rmv2, tables):
    """A made-up CA weapon (static prop, 32-byte vertices, on be_prop_1), a made-up helmet skinned to the head
    (weighted4, humanoid01s), each in its library folder with a parts.json and a picture."""
    import numpy as np
    cw = importlib.import_module(ADDON + ".core.chariot_wreck")
    folder = Path(folder)
    # the weapon: a 0.9 m blade along the prop bone's +x (game axes), a box
    v = np.array([[x, y, z] for x in (-0.15, 0.75) for y in (-0.02, 0.02) for z in (-0.005, 0.005)], float)
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tri = np.array([t for a, b, c, d in faces for t in ((a, b, c), (a, c, d))])
    sv = np.zeros(len(v), cw.STATIC_DTYPE)
    sv["pos"][:, :3] = v.astype(np.float16)
    sv["uv"][:, 0] = (v[:, 0] + 0.5).astype(np.float16)
    m = rmv2.Model(version=7, skeleton="")
    lod = rmv2.Lod(distance=100.0, level=0, quality=2, pad=b"\0\0\0")
    p = rmv2.Part(material_type=rmv2.MATERIAL_WEIGHTED, shader_name=b"default_dry\0")
    p.material = rmv2.Material(vertex_type=0, name="check_blade")
    p.raw_vertices, p.vertex_count = sv.tobytes(), len(sv)
    p.indices = tri.ravel().astype("<u2")
    lod.parts.append(p)
    m.lods.append(lod)
    w = folder / "check_gen_egy_sword_01"
    w.mkdir(parents=True, exist_ok=True)
    (w / "check_gen_egy_sword_01.rigid_model_v2").write_bytes(rmv2.write(m))
    img = bpy.data.images.new("check_thumb", 16, 16)
    img.filepath_raw = str(w / "thumb.png")
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    (w / "parts.json").write_text(json.dumps({
        "part": {"name": "gen egy sword 01", "kind": "sword", "culture": "Egyptian", "two_handed": False, "held": True,
                 "where": "right hand", "thumb": "thumb.png"},
        "skeleton": "humanoid01s",
        "models": [{"file": "check_gen_egy_sword_01.rigid_model_v2", "slot": "weapon_2", "attach": "be_prop_1",
                    "textures": [{}]}]}), encoding="utf-8")
    # the helmet: a box round the head bone's rest position, every vertex on the head (bone index of humanoid01s)
    names = tables["humanoid01s"]
    head = names.index("head")
    hv = np.array([[x, y, z] for x in (-0.12, 0.12) for y in (1.55, 1.85) for z in (-0.12, 0.14)], float)
    r = np.zeros(len(hv), rmv2.VERTEX_DTYPES[rmv2.VERTEX_WEIGHTED4])
    r["pos"][:, :3] = hv.astype(np.float16)
    r["bone"][:, 0] = head
    r["weight"][:, 0] = 255
    n = hv - hv.mean(0)
    r["normal"] = rmv2.pack_unit(n / np.linalg.norm(n, axis=1, keepdims=True))
    mh = rmv2.Model(version=7, skeleton="humanoid01s")
    lh = rmv2.Lod(distance=100.0, level=0, quality=2, pad=b"\0\0\0")
    ph = rmv2.Part(material_type=rmv2.MATERIAL_WEIGHTED, shader_name=b"default_dry\0")
    ph.material = rmv2.Material(vertex_type=rmv2.VERTEX_WEIGHTED4, name="check_helmet")
    ph.vertices, ph.indices = r, tri.ravel().astype("<u2")
    lh.parts.append(ph)
    mh.lods.append(lh)
    h = folder / "check_hit_gen_helmet_01"
    h.mkdir(parents=True, exist_ok=True)
    (h / "check_hit_gen_helmet_01.rigid_model_v2").write_bytes(rmv2.write(mh))
    (h / "parts.json").write_text(json.dumps({
        "part": {"name": "hit gen helmet 01", "kind": "helmet", "culture": "Hittite", "held": False, "where": "worn"},
        "skeleton": "humanoid01s",
        "models": [{"file": "check_hit_gen_helmet_01.rigid_model_v2", "slot": "Helm", "attach": None,
                    "textures": [{}]}]}), encoding="utf-8")
    return w, h


@check("54 CA's parts library: Import CA Part")
def c_armoury(name):
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    t0 = time.time()
    import numpy as np
    import shutil
    car = importlib.import_module(ADDON + ".core.armoury")
    ca_import = importlib.import_module(ADDON + ".core.ca_import")
    rmv2 = importlib.import_module(ADDON + ".core.rmv2")
    bone_tables = importlib.import_module(ADDON + ".core.rmv2_export").bone_tables
    aui = importlib.import_module(ADDON + ".armoury_ui")
    problems, notes = [], []
    lib = OUT / "check_armoury" / "parts"
    if lib.parent.exists():
        shutil.rmtree(lib.parent)
    wdir, hdir = _armoury_fixture(lib, rmv2, bone_tables())
    p = fresh()
    bpy.ops.tw_bridge.add_pharaoh_rig()
    arm = p.target_armature
    s = bpy.context.window_manager.tw_armoury
    s.folder = str(lib)
    found = aui.entries(s, refresh=True)
    # (a) listing, search, kinds, pictures
    if [e["id"] for e in found] != ["check_hit_gen_helmet_01", "check_gen_egy_sword_01"] or not found[1]["held"] \
            or found[1]["attach"] != "be_prop_1" or not found[1]["thumb"] or found[0]["held"]:
        problems.append(f"library listing: {[(e['id'], e['kind'], e['attach'], bool(e['thumb'])) for e in found]}")
    s.search = "egyptian sword"
    items = aui._pick_items(s, bpy.context)
    thumb = found[1]["thumb"] if len(found) > 1 else ""
    loaded = aui._PREVIEWS is not None and thumb in aui._PREVIEWS   # icon ids are 0 in background Blender (no UI)
    if [i[0] for i in items] != ["check_gen_egy_sword_01"] or not loaded or not (items[0][3] or bpy.app.background):
        problems.append(f"search 'egyptian sword': {[(i[0], i[3]) for i in items]}, picture loaded {loaded}")
    s.search = ""
    s.kind = "helmet"
    if [i[0] for i in aui._pick_items(s, bpy.context)] != ["check_hit_gen_helmet_01"]:
        problems.append("kind filter 'helmet'")
    s.kind = "ALL"
    notes.append(f"{len(found)} parts listed, search and kind filter, picture loaded")
    # (b) the weapon: at rest exactly where Import CA Model puts it, parented to be_prop_1
    bpy.ops.tw_bridge.import_ca_part(part="check_gen_egy_sword_01")
    blade = next((o for o in bpy.data.objects if o.get(car.PART) == "check_gen_egy_sword_01"), None)
    ref, _n = ca_import.import_folder(bpy.context, wdir, arm)
    bpy.context.view_layer.update()
    if blade is None or not ref:
        problems.append("the weapon was not imported")
    else:
        wv = lambda o: np.array([tuple(o.matrix_world @ v.co) for v in o.data.vertices])
        d_rest = float(np.abs(wv(blade) - wv(ref[0])).max())
        if blade.parent != arm or blade.parent_type != "BONE" or blade.parent_bone != "be_prop_1" or d_rest > 1e-5 \
                or not blade.get(ca_import.REF):
            problems.append(f"weapon at rest: parent {blade.parent_bone!r}, {d_rest * 1000:.3f} mm from Import CA Model's")
        # posed: the bone moves from its rest pose; the weapon moves with it, exactly
        pb = arm.pose.bones["be_prop_1"]
        pb.location = (0.1, 0.4, -0.2)
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.3, -0.7, 1.1)
        bpy.context.view_layer.update()
        bone = arm.data.bones["be_prop_1"]
        move = arm.matrix_world @ pb.matrix @ bone.matrix_local.inverted() @ arm.matrix_world.inverted()
        want = np.array([tuple(move @ (ref[0].matrix_world @ v.co)) for v in ref[0].data.vertices])
        d_pose = float(np.abs(wv(blade) - want).max())
        travel = float(np.abs(wv(blade) - wv(ref[0])).max())
        if d_pose > 1e-4 or travel < 0.05:
            problems.append(f"posed weapon: {d_pose * 1000:.3f} mm off the bone's move (moved {travel:.2f} m)")
        notes.append(f"weapon on be_prop_1: rest {d_rest * 1000:.3f} mm from Import CA Model, posed {d_pose * 1000:.3f} mm "
                     f"off the bone's move ({travel:.2f} m moved)")
        pb.location = (0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
    # (c) the helmet: skinned to the head, reference; as a starting mesh it is yours, in its slot
    bpy.ops.tw_bridge.import_ca_part(part="check_hit_gen_helmet_01")
    helm = next((o for o in bpy.data.objects if o.get(car.PART) == "check_hit_gen_helmet_01"), None)
    if helm is None or [g.name for g in helm.vertex_groups] != ["head"] or not helm.get(ca_import.REF) \
            or helm.parent != arm or not any(m.type == "ARMATURE" for m in helm.modifiers):
        problems.append(f"helmet: {helm and [g.name for g in helm.vertex_groups]}")
    s.editable = True
    bpy.ops.tw_bridge.import_ca_part(part="check_hit_gen_helmet_01")
    mine = [o for o in bpy.data.objects if o.get(car.PART) == "check_hit_gen_helmet_01" and not o.get(ca_import.REF)]
    if len(mine) != 1 or mine[0].tw_part.slot != "Helm" or ca_import.START_COLLECTION not in [c.name for c in mine[0].users_collection]:
        problems.append(f"helmet as a starting mesh: {[(o.name, o.tw_part.slot) for o in mine]}")
    # a weapon is never a starting mesh: it stays CA's
    before = len(bpy.data.objects)
    bpy.ops.tw_bridge.import_ca_part(part="check_gen_egy_sword_01")
    newest = [o for o in bpy.data.objects if o.get(car.PART) == "check_gen_egy_sword_01"]
    if len(bpy.data.objects) != before + 1 or not all(o.get(ca_import.REF) for o in newest):
        problems.append("a weapon with Starting Mesh on did not come in as reference")
    s.editable = False
    notes.append("helmet skinned to the head (reference, and as a starting mesh in Helm)")
    # (d) an empty library and a missing pick are plain errors
    s.folder = str(OUT / "check_armoury" / "nothing_here")
    try:
        r = bpy.ops.tw_bridge.import_ca_part()
        if r != {"CANCELLED"}:
            problems.append("an empty library did not refuse")
    except RuntimeError as exc:
        if "No CA part picked" not in str(exc):
            problems.append(f"empty library: {exc}")
    # (e) CA's real khopesh, when CA_REAL_DIR holds one (a Copy for Blender folder or a loose model)
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    kh = next(iter(sorted(real.rglob("*khopesh*sword_01.rigid_model_v2"))), None) if real and real.is_dir() else None
    if kh is not None:
        k = OUT / "check_armoury" / "real" / "khopesh"
        k.mkdir(parents=True, exist_ok=True)
        shutil.copy(kh, k / kh.name)
        (k / "parts.json").write_text(json.dumps({"part": {"name": "khopesh", "kind": "khopesh", "held": True},
                                                  "models": [{"file": kh.name, "slot": "weapon_2", "attach": "be_prop_1",
                                                              "textures": [{}]}]}), encoding="utf-8")
        s.folder = str(k.parent)
        aui.entries(s, refresh=True)
        bpy.ops.tw_bridge.import_ca_part(part="khopesh")
        o = next((x for x in bpy.data.objects if x.get(car.PART) == "khopesh"), None)
        if o is None or o.parent_bone != "be_prop_1":
            problems.append("CA's khopesh was not imported onto be_prop_1")
        else:
            ext = max(o.dimensions)
            notes.append(f"CA's khopesh: {len(o.data.vertices)} vertices, {ext:.2f} m long, on be_prop_1")
    else:
        notes.append("no CA khopesh under CA_REAL_DIR: real part skipped")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 51 (added by a separate AI, factioncolours)

def _fc_part(name, mats, cols=8, rows=6, uv_rot=False):
    """A flat 2 x 1.5 m test part (a kilt-like grid, its own UVs), faces left to right in the given materials: [(name,
    base colour, metallic)]. uv_rot: the UVs turned a quarter (a CA-like part with other UVs)."""
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = [[bm.verts.new((x / cols * 2.0 - 1.0, 0.0, y / rows * 1.5)) for x in range(cols + 1)] for y in range(rows + 1)]
    uvl = bm.loops.layers.uv.new("UVMap")
    for y in range(rows):
        for x in range(cols):
            f = bm.faces.new((vs[y][x], vs[y][x + 1], vs[y + 1][x + 1], vs[y + 1][x]))
            f.material_index = min(len(mats) - 1, x * len(mats) // cols)
            for lp in f.loops:
                u, v = (lp.vert.co.x + 1.0) / 2.0 * 0.9 + 0.05, lp.vert.co.z / 1.5 * 0.9 + 0.05
                lp[uvl].uv = (v, 1.0 - u) if uv_rot else (u, v)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    for mname, col, metal in mats:
        m = bpy.data.materials.get(mname) or bpy.data.materials.new(mname)
        m.use_nodes = True
        b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = (*col, 1.0)
        b.inputs["Metallic"].default_value = metal
        me.materials.append(m)
    return ob


@check("51 faction colours marked for you")
def c_faction_colours(name):
    """Added by a separate AI (round 10, builder "factioncolours"; docs/designs/factioncolours.md). (a) Auto by names:
    on a part with a cloth-named and a metal material only the cloth is marked, primary, on all its faces; (b) Mark
    Selected Faces (the operator, in Edit Mode): only the selected faces' UV area takes the second colour, one channel
    per pixel, the rest kept; (c) from CA's masks: a CA reference part at the same place with other UVs and a red band
    in its _mask.dds (found next to its *_diffuse by name, decoded by the add-on) gives your part the band where it is
    (share within 4 points of CA's); (d) Export: each set's _mask.dds holds the marks; the diffuse under the mask is
    grey (saturation < 0.06) at CA's brightness, elsewhere as before; a material not marked by these tools writes the
    same bytes as without this feature; the preview (with its greying inputs) leaves the export unchanged. With
    CA_REAL_DIR: every CA *_mask.dds found there is decoded (channels, overlap, alpha)."""
    import numpy as np
    t0 = time.time()
    fresh()
    fc = importlib.import_module(ADDON + ".core.faction_colours")
    pt = importlib.import_module(ADDON + ".core.pharaoh_textures")
    dds = importlib.import_module(ADDON + ".core.dds_bc3")
    look = importlib.import_module(ADDON + ".core.look")
    ca_import = importlib.import_module(ADDON + ".core.ca_import")
    problems, notes = [], []
    folder = OUT / "check_faction_colours"
    folder.mkdir(parents=True, exist_ok=True)

    def mask_of(mat):
        return fc._pixels(look._bsdf_and_mask(mat)[1].image)

    def area(ob, mi, n):
        return fc.raster(ob, n, mat_index=mi)[0] >= 0

    # (a) names
    ob = _fc_part("fc_kilt", [("fc_linen_kilt", (0.45, 0.08, 0.06), 0.0), ("fc_bronze", (0.6, 0.4, 0.2), 1.0)])
    select_only([ob])
    r = bpy.ops.tw_bridge.faction_auto()
    linen, bronze = ob.material_slots[0].material, ob.material_slots[1].material
    mk = mask_of(linen)
    n = mk.shape[0]
    a0 = area(ob, 0, n)
    share = fc.mask_share(mk, a0)
    if r != {"FINISHED"} or share[0] < 0.98 or share[1] or share[2] or not linen.get(fc.GREY):
        problems.append(f"names: cloth marked {share} (want primary on all of it), flag {linen.get(fc.GREY)}")
    mb = mask_of(bronze)
    if mb is not None and (mb[..., :3] > 0.5).any():
        problems.append("names: the metal material was marked")
    notes.append(f"names: linen primary on {share[0]:.0%} of its faces, bronze none")

    # (b) Mark Selected Faces: 4 faces of the bronze, second colour
    pick = [p.index for p in ob.data.polygons if p.material_index == 1][:4]
    for p in ob.data.polygons:
        p.select = p.index in pick
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    r = bpy.ops.tw_bridge.faction_mark(channel="SECONDARY")
    bpy.ops.object.mode_set(mode="OBJECT")
    mb = mask_of(bronze)
    nb = mb.shape[0]
    sel_area = fc.raster(ob, nb, mat_index=1, faces=pick)[0] >= 0
    rest = area(ob, 1, nb) & ~sel_area
    g_in = float((mb[..., 1] > 0.5)[sel_area].mean())
    g_out = float((mb[..., 1] > 0.5)[rest].mean())
    overlap = float(((mb[..., :3] > 0.5).sum(-1) > 1).mean())
    if r != {"FINISHED"} or g_in < 0.99 or g_out > 0.0 or overlap > 0 or (mb[..., 0] > 0.5).any():
        problems.append(f"faces: second colour on {g_in:.0%} of the selected faces, {g_out:.0%} of the others, "
                        f"overlap {overlap:.1%}")
    mk2 = mask_of(linen)
    if not np.array_equal(mk2, mk):
        problems.append("faces: marking the bronze changed the linen's mask")
    notes.append(f"faces: second colour on {g_in:.0%} of 4 selected faces, {g_out:.0%} elsewhere")

    # (c) from CA's masks: a CA part at the same place, UVs turned, a red band (in 3D: 0.5-0.8 m up) in its _mask.dds
    ca = _fc_part("fc_ca_kilt", [("fc_ca_mat", (0.3, 0.3, 0.3), 0.0)], uv_rot=True)
    ca[ca_import.REF] = True
    cm = ca.material_slots[0].material
    diff = bpy.data.images.new("fc_ca_kilt_diffuse", 64, 64)
    diff.filepath_raw = str(folder / "fc_ca_kilt_diffuse.png")
    diff.file_format = "PNG"
    diff.save()
    diff.source = "FILE"
    tex = cm.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = diff
    N = 256
    tri, bary, _ = fc.raster(ca, N)
    me = ca.data
    me.calc_loop_triangles()
    zs = np.array([[me.vertices[i].co.z for i in t.vertices] for t in me.loop_triangles])
    z = np.where(tri >= 0, (zs[np.maximum(tri, 0)] * bary).sum(-1), -1.0)
    band = np.zeros((N, N, 4), np.float32)
    band[..., 3] = 1.0
    band[(z >= 0.5) & (z <= 0.8), 0] = 1.0
    dds.write_dds_bc3(str(folder / "fc_ca_kilt_mask.dds"), band, srgb=False)
    ca_share = float(((z >= 0.5) & (z <= 0.8))[tri >= 0].mean())
    mine = _fc_part("fc_my_kilt", [("fc_plain", (0.2, 0.25, 0.5), 0.0)])
    select_only([mine])
    r = bpy.ops.tw_bridge.faction_auto()
    mp = mine.material_slots[0].material
    mm = mask_of(mp)
    am = area(mine, 0, mm.shape[0])
    got = fc.mask_share(mm, am)
    # where the band should be on my part
    t2, b2, _ = fc.raster(mine, mm.shape[0])
    me2 = mine.data
    me2.calc_loop_triangles()
    zs2 = np.array([[me2.vertices[i].co.z for i in t.vertices] for t in me2.loop_triangles])
    z2 = np.where(t2 >= 0, (zs2[np.maximum(t2, 0)] * b2).sum(-1), -1.0)
    inner = (z2 > 0.55) & (z2 < 0.75)
    outer = (t2 >= 0) & ((z2 < 0.42) | (z2 > 0.88))
    hit_in = float((mm[..., 0] > 0.5)[inner].mean())
    hit_out = float((mm[..., 0] > 0.5)[outer].mean())
    if r != {"FINISHED"} or abs(got[0] - ca_share) > 0.04 or hit_in < 0.98 or hit_out > 0.01 or mp.get(fc.FROM) != "CA's mask":
        problems.append(f"CA's mask: red {got[0]:.1%} (CA's {ca_share:.1%}), inside the band {hit_in:.0%}, outside "
                        f"{hit_out:.1%}, from {mp.get(fc.FROM)}")
    notes.append(f"CA's mask: red {got[0]:.1%} of my part (CA's band {ca_share:.1%}), {hit_in:.0%} inside the band")

    # (d) export: masks, grey under them, the rest unchanged; unmarked material and preview leave the bytes alone
    select_only([ob, mine])
    res, _man = pt.export_pharaoh_textures([ob, mine], folder / "out", "fc_check")
    files = {p.name: p for r_ in res for p in r_.files}
    lin_mask = fc.decode_dds(files["fc_check_fc_linen_kilt_mask.dds"].read_bytes())
    lin_diff = fc.decode_dds(files["fc_check_fc_linen_kilt_diffuse.dds"].read_bytes())
    n3 = lin_mask.shape[0]
    a3 = area(ob, 0, n3)
    red = (lin_mask[..., 0] > 0.5) & a3
    rgb = lin_diff[..., :3][red]
    sat = (rgb.max(-1) - rgb.min(-1)) / np.maximum(rgb.max(-1), 1e-4)
    lum = float(np.median(dds.srgb_to_linear(rgb) @ fc.LUMA))
    if not red.mean() or np.median(sat) > 0.06 or abs(lum - fc.CA_GREY_LINEAR) > 0.03:
        problems.append(f"export: under the mask saturation {np.median(sat):.3f}, brightness {lum:.3f} linear")
    br_mask = fc.decode_dds(files["fc_check_fc_bronze_mask.dds"].read_bytes())
    g_share = float((br_mask[..., 1] > 0.5).mean())
    # the same export with the bronze unmarked: its bytes as with no faction tools at all
    bronze[fc.GREY] = False
    res2, _ = pt.export_pharaoh_textures([ob], folder / "out_plain", "fc_check")
    maps, _w, _n = pt.convert_material(bronze)
    plain = folder / "plain_diffuse.dds"
    dds.write_dds_bc3(str(plain), maps["diffuse"], srgb=True)
    same = (folder / "out_plain" / "fc_check_fc_bronze_diffuse.dds").read_bytes() == plain.read_bytes()
    if not same:
        problems.append("export: an unmarked material's diffuse differs from the plain conversion")
    # the preview (greying inputs on) changes nothing exported
    for o in (ob, mine):
        look.set_preview(o, True, look.DEFAULT_FACTION)
    fc.sync_preview([ob, mine])
    grp = bpy.data.node_groups.get(look.PREVIEW_GROUP)
    node = next(nd for nd in linen.node_tree.nodes if nd.type == "GROUP")
    res3, _ = pt.export_pharaoh_textures([ob], folder / "out_preview", "fc_check")
    same_prev = all((folder / "out_preview" / p.name).read_bytes() == (folder / "out_plain" / p.name).read_bytes()
                    for r_ in res2 for p in r_.files)
    if not same_prev or "Grey" not in node.inputs or node.inputs["Grey"].default_value != 1.0 or grp is None:
        problems.append(f"preview: export changed {not same_prev}, grey input {('Grey' in node.inputs)}")
    notes.append(f"export: grey under the mask (saturation {np.median(sat):.3f}, {lum:.3f} linear; CA's 0.02, "
                 f"{fc.CA_GREY_LINEAR}), bronze mask second colour {g_share:.1%}, unmarked material same bytes "
                 f"{same}, preview leaves the export unchanged {same_prev}")

    # (e) preview colours: a colour set, and a game faction from the unit editor's faction_colours.json
    pr = bpy.context.preferences.addons[ADDON].preferences
    old_ps = pr.phar_scan_folder
    try:
        ed = folder / "phar_scan"
        (ed / "out").mkdir(parents=True, exist_ok=True)
        (ed / "out" / "faction_colours.json").write_text(json.dumps({"factions": [
            {"key": "phar_main_seti", "name": "Seti", "army": [[30, 60, 140], [230, 220, 200], [200, 150, 40]]}]}))
        pr.phar_scan_folder = str(ed)
        r1 = bpy.ops.tw_bridge.faction_preset(preset="BLUE")
        p_ = bpy.context.scene.tw_bridge
        blue = tuple(round(x, 3) for x in p_.faction_primary)
        r2 = bpy.ops.tw_bridge.faction_game(faction="phar_main_seti")
        seti = tuple(round(x, 3) for x in p_.faction_primary)
        want = tuple(round(x, 3) for x in fc.srgb255_to_linear((30, 60, 140)))
        g_node = bpy.data.node_groups[look.PREVIEW_GROUP].nodes.get("faction_0")
        in_group = g_node is not None and tuple(round(x, 3) for x in g_node.outputs[0].default_value[:3]) == want
        if r1 != {"FINISHED"} or r2 != {"FINISHED"} or seti != want or blue == seti or not in_group:
            problems.append(f"preview colours: preset {r1} {blue}, game faction {r2} {seti} (want {want}), group {in_group}")
        notes.append(f"preview colours: a colour set and a game faction from faction_colours.json ({seti == want})")
    finally:
        pr.phar_scan_folder = old_ps

    # CA's own masks, when CA_REAL_DIR has some
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    if real and real.is_dir():
        seen = []
        for f in sorted(real.rglob("*_mask.dds"))[:20]:
            try:
                m = fc.decode_dds(f.read_bytes())
            except ValueError as exc:
                seen.append(f"{f.name}: {exc}")
                continue
            sh = fc.mask_share(m)
            ov = float(((m[..., :3] > 0.5).sum(-1) > 1).mean())
            seen.append(f"{f.stem}: R {sh[0]:.1%} G {sh[1]:.1%} B {sh[2]:.1%}, overlap {ov:.1%}, alpha {m[..., 3].mean():.3f}")
        notes.append("CA's masks: " + ("; ".join(seen) if seen else f"none under {real}"))
    else:
        notes.append("CA_REAL_DIR not set: CA's own masks not decoded")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


""
Total War Unit Bridge 0.14.0 - check script for your own Blender.

Runs the add-on on YOUR files (a Total War unit exported from AssetEditor, Mixamo downloads) and prints a
PASS / FAIL / INFO report. It works in throwaway scenes and writes only into OUTPUT_DIR.

How to run (Windows, from a Command Prompt; adjust the Blender path):

    "C:\\Program Files\\Blender Foundation\\Blender 4.5\\blender.exe" -b -P run_tw_bridge_checks.py

The add-on must already be installed and enabled in that Blender. Fill in the paths below first.
Leave a path empty ("") to skip the checks that need it.
"""

# ----------------------------------------------------------------------------- settings
# glTF/GLB of a humanoid unit exported from AssetEditor (Import/Export -> RMV2 to glTF).
TW_RIG_GLTF = r""
# A Mixamo character download: FBX Binary, "With Skin", 30 FPS (for skin transfer + retarget).
MIXAMO_FBX = r""
# Optional folder of Mixamo animation FBX files (for the batch check). 2-3 clips is plenty.
MIXAMO_CLIPS_DIR = r""
# Optional bone map JSON. Leave empty to use the built-in Mixamo -> WH3 humanoid01 map.
BONE_MAP_JSON = r""
# Scratch output folder. Created if missing. Leave empty for a temp folder.
OUTPUT_DIR = r""
# Which game the rig is for: "PHARAOH" (clips at 20 FPS) or "WH3" (30 FPS). Picks that game's weapon set.
GAME = "PHARAOH"
# Optional (checks 22 and 24, added by a separate AI): CA's humanoid01 animations folder, ...\animations\battle\humanoid01
# (the toolkit's "Extract animation samples" writes one), to compare weapon grips and capes with CA's own clips.
CA_ANIMS_DIR = r""
# Optional (check 40, added by a separate AI): a folder of CA's chariots and horses copied by the unit editor's
# "Copy chariot for Blender" (folders with chariot.json) and "Copy CA's horse for Blender" (folders with parts.json),
# e.g. ...\phar_scan\out\ca_chariots or a folder holding ca_chariots and ca_parts. Read only; nothing is written there.
# Check 45 (separate AI, beasts) also looks there for CA's oxen01.anim / camel01.anim and ox / camel models.
# Check 47 (separate AI, beastclips) round-trips CA's ox and camel clips found there (animations/battle/oxen01, camel01).
CA_REAL_DIR = r""
# ----------------------------------------------------------------------------------------

import importlib
import json
import math
import struct
import tempfile
import time
import traceback
from pathlib import Path

import bpy
import addon_utils
from mathutils import Vector

ADDON = "bl_ext.user_default.tw_unit_bridge"
report = []
CHECKS = []


def log(status, check, msg):
    line = f"[{status:4}] {check}: {msg}"
    report.append(line)
    print(line)


def need(*paths):
    return all(p and Path(p).exists() for p in paths)


def fresh():
    bpy.ops.wm.read_homefile(use_empty=True)
    if not hasattr(bpy.types.Scene, "tw_bridge"):
        addon_utils.enable(ADDON)
    p = bpy.context.scene.tw_bridge
    p.output_dir = str(OUT)
    p.save_to_library = False   # checks 1-24 test the classic folders (textures, anims/pharaoh); check 25 the library
    p.game = GAME or "PHARAOH"  # also picks that game's weapon set
    if BONE_MAP_JSON:
        p.custom_skeleton_map = BONE_MAP_JSON
    return p


def import_any(path):
    before = set(bpy.data.objects)
    if str(path).lower().endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=str(path))
    else:
        bpy.ops.import_scene.gltf(filepath=str(path))
    return [o for o in bpy.data.objects if o not in before]


def arm_of(objs):
    return next(o for o in objs if o.type == "ARMATURE")


def select_only(objs, active=None):
    for o in bpy.context.view_layer.objects:
        o.select_set(o in objs)
    bpy.context.view_layer.objects.active = active or (objs[0] if objs else None)


def height(obj):
    zs = [(obj.matrix_world @ Vector(c)).z for c in obj.bound_box]
    return max(zs) - min(zs)


def glb_json(path):
    data = Path(path).read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + n])


def bone_map(src, tgt):
    pl = importlib.import_module(ADDON + ".core.profile_loader")
    return pl.resolve_bone_map([b.name for b in src.data.bones], [b.name for b in tgt.data.bones],
                               pl.load_skeleton_profile(BONE_MAP_JSON))


def game_limbs(tgt, m):
    """(source bone, its next source bone) for every limb segment, as the GAME skeleton defines them: a game bone
    with exactly one mapped next bone (unmapped bones in between skipped). Fixed 8 Dec 2026 by a separate AI (D7):
    the old rule (a source bone with exactly one mapped direct child) measured a body-shape difference, not motion,
    on rigs with an extra bone between pelvis and thighs (Character Creator, CMU, Biped: 19 deg of false error).
    For Mixamo rigs both rules pick the same limbs."""
    inv = {t: s_ for s_, t in m.items()}
    pairs = []
    for t, s_ in inv.items():
        nxt, stack = [], list(tgt.data.bones[t].children)
        while stack:
            c = stack.pop()
            if c.name in inv:
                nxt.append(c.name)
            else:
                stack.extend(c.children)
        if len(nxt) == 1:
            pairs.append((s_, inv[nxt[0]]))
    return pairs


def limb_errors(src, tgt, m):
    """Angle between matching limbs (bone head -> next mapped bone head) on the two rigs, in degrees."""
    out = {}
    for s, c in game_limbs(tgt, m):
        ds = (src.matrix_world @ src.pose.bones[c].head) - (src.matrix_world @ src.pose.bones[s].head)
        dt = (tgt.matrix_world @ tgt.pose.bones[m[c]].head) - (tgt.matrix_world @ tgt.pose.bones[m[s]].head)
        if ds.length > 1e-5 and dt.length > 1e-5:
            out[m[s]] = math.degrees(ds.angle(dt))
    return out


def check(name):
    def deco(fn):
        def run():
            try:
                fn(name)
            except Exception as exc:
                log("FAIL", name, f"crashed: {type(exc).__name__}: {exc}")
                traceback.print_exc()
        CHECKS.append(run)
        return fn
    return deco


@check("1 add-on enabled")
def c_enabled(name):
    mod = importlib.import_module(ADDON)
    manifest = Path(mod.__file__).with_name("blender_manifest.toml").read_text()
    ver = next((l.split('"')[1] for l in manifest.splitlines() if l.startswith("version")), "?")
    log("PASS" if tuple(int(x) for x in ver.split(".")[:2]) >= (0, 4) else "FAIL", name, f"version {ver} in Blender {bpy.app.version_string}")


@check("2 bone map fits your rig")
def c_map(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    m = bone_map(src, tgt)
    p.source_armature, p.target_armature = src, tgt
    try:
        r = bpy.ops.tw_bridge.auto_align()
    except RuntimeError as exc:
        return log("FAIL", name, str(exc).strip().splitlines()[-1])
    fingers = sum(1 for v in m.values() if "finger" in v or "thumb" in v)
    log("PASS" if r == {"FINISHED"} else "FAIL", name, f"{len(m)} bones matched ({fingers} finger bones) on '{tgt.name}'")


@check("3 auto-align")
def c_align(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    src.rotation_euler.z += math.radians(90)
    bpy.context.view_layer.update()
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    m = bone_map(src, tgt)
    sl = next(b for b in m if b.lower().endswith("leftarm"))
    sr = next(b for b in m if b.lower().endswith("rightarm"))

    def line(a, l, r):
        v = (a.matrix_world @ a.data.bones[r].head_local) - (a.matrix_world @ a.data.bones[l].head_local)
        v.z = 0
        return v
    facing = math.degrees(line(src, sl, sr).angle(line(tgt, m[sl], m[sr])))
    log("PASS" if facing < 2 else "FAIL", name, f"after a 90 deg turn, the rigs now face {facing:.1f} deg apart")


@check("4 skin transfer")
def c_skin(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    objs = import_any(MIXAMO_FBX)
    src = arm_of(objs)
    meshes = [o for o in objs if o.type == "MESH" and o.parent is src]
    if not meshes:
        return log("SKIP", name, "the Mixamo FBX has no skinned mesh (download it 'With Skin')")
    mesh = max(meshes, key=lambda o: len(o.data.vertices))
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    if src.animation_data:
        src.animation_data.action = None  # compare heights in rest pose
    for pb in src.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()
    h0 = height(mesh)
    # Fit to TW Proportions: the skin around each joint should sit on the TW joint as it sat on Mixamo's own joint
    m = bone_map(src, tgt)
    joints = [(s_, t_) for s_, t_ in m.items() if t_ in ("lowerarm_left", "hand_left", "lowerleg_left", "foot_left", "upperarm_left")]
    rest = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    rings = {}
    for s_, t_ in joints:
        j = src.matrix_world @ src.data.bones[s_].head_local
        near = sorted(range(len(rest)), key=lambda i: (rest[i] - j).length)[:30]
        rings[t_] = (near, ((sum((rest[i] for i in near), Vector()) / 30) - j).length)
    select_only([mesh])
    r = bpy.ops.tw_bridge.transfer_skin()
    bpy.context.view_layer.update()
    h1 = height(mesh)
    after = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    drift = {t_: abs(((sum((after[i] for i in near), Vector()) / 30) - (tgt.matrix_world @ tgt.data.bones[t_].head_local)).length - d0)
             for t_, (near, d0) in rings.items()}
    worst_joint = max(drift.values()) if drift else 0.0
    stray = [g.name for g in mesh.vertex_groups if g.name not in tgt.data.bones]
    over4 = sum(1 for v in mesh.data.vertices if len([g for g in v.groups if g.weight > 1e-5]) > 4)
    fit_ok = not p.fit_proportions or worst_joint < 0.015
    ok = r == {"FINISHED"} and abs(h1 / h0 - 1) < 0.1 and not stray and not over4 and fit_ok
    log("PASS" if ok else "FAIL", name,
        f"{mesh.name}: height {h0:.2f} m -> {h1:.2f} m, {len(stray)} stray groups, {over4} verts over 4 bones; "
        f"Fit to TW Proportions {'on' if p.fit_proportions else 'off'}: the skin at the left shoulder, elbow, wrist, knee "
        f"and ankle sits on the TW joints within {worst_joint * 100:.1f} cm of how it sat on Mixamo's")


@check("5 retarget one clip")
def c_retarget(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    src_fps = bpy.context.scene.render.fps
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    t0 = time.time()
    r = bpy.ops.tw_bridge.retarget_anim()
    secs = time.time() - t0
    fps = bpy.context.scene.render.fps  # the add-on's Game setting: 20 for Pharaoh, 30 for Warhammer III
    m = bone_map(src, tgt)
    sact, tact = src.animation_data.action, tgt.animation_data.action
    s0, s1 = sact.frame_range
    s_len = (s1 - s0) / src_fps
    t_len = (tact.frame_range[1] - tact.frame_range[0]) / fps
    worst = 0.0
    k_end = int(tact.frame_range[1] - tact.frame_range[0])
    for k in sorted(set(range(0, k_end + 1, max(1, k_end // 10))) | {k_end}):  # always include the last frame (loop seam)
        sf = s0 + (s1 - s0) * k / k_end
        bpy.context.scene.frame_set(int(sf), subframe=sf - int(sf))
        s_dirs = {n: (src.matrix_world @ src.pose.bones[n].head).copy() for n in m}
        bpy.context.scene.frame_set(int(tact.frame_range[0]) + k)
        # source heads were read at the source time; compare against target heads at the target frame
        for s, c in game_limbs(tgt, m):   # limbs as the game skeleton defines them (D7, 8 Dec 2026)
            ds = s_dirs[c] - s_dirs[s]
            dt = (tgt.matrix_world @ tgt.pose.bones[m[c]].head) - (tgt.matrix_world @ tgt.pose.bones[m[s]].head)
            if ds.length > 1e-5 and dt.length > 1e-5:
                worst = max(worst, math.degrees(ds.angle(dt)))
    ok = r == {"FINISHED"} and worst < 2 and abs(s_len - t_len) < 0.05
    log("PASS" if ok else "FAIL", name,
        f"{secs:.1f}s; limbs point within {worst:.2f} deg of the Mixamo pose (last frame included); "
        f"clip {s_len:.2f}s -> {t_len:.2f}s at {fps} FPS")
    # the clip exported while the Mixamo rig (with its own, longer or shorter action) is still in the scene
    select_only([tgt], tgt)
    glb, _m = importlib.import_module(ADDON + ".core.gltf_exporter").export_staging_glb(
        bpy.context, OUT, "check_single_clip", export_animations=True, game_skeleton=p.game_skeleton)
    jj = glb_json(glb)
    keys = {jj["accessors"][smp["input"]]["count"] for a in jj.get("animations", []) for smp in a["samplers"]}
    log("PASS" if keys == {k_end + 1} else "FAIL", name + " (export)",
        f"check_single_clip.glb has {sorted(keys)} keys per channel for a {k_end + 1}-frame clip")
    # weapon bones: held at CA's measured grip for the weapon set (see the add-on's core/weapon_sets.py)
    ws = importlib.import_module(ADDON + ".core.weapon_sets")
    prof = importlib.import_module(ADDON + ".core.profile_loader").load_skeleton_profile(BONE_MAP_JSON)
    follow, notes = ws.resolve(prof, p.weapon_set, tgt)
    if not follow:
        return log("INFO", name + " (weapons)", f"no weapon bones to follow on this rig for weapon set {p.weapon_set}")
    err, dist = 0.0, {}
    for k in range(0, k_end + 1, max(1, k_end // 10)):
        bpy.context.scene.frame_set(int(tact.frame_range[0]) + k)
        for prop, (hand, local) in follow.items():
            rel = tgt.pose.bones[hand].matrix.inverted() @ tgt.pose.bones[prop].matrix
            err = max(err, ws.difference(rel, local)[0])
            dist[prop] = (tgt.pose.bones[prop].head - tgt.pose.bones[hand].head).length
    held = ", ".join(f"{pr} {dist[pr]:.3f} m from {h}" for pr, (h, _) in follow.items())
    log("PASS" if err < 0.1 and not notes else "WARN", name + " (weapons)",
        f"weapon set {p.weapon_set}: {held}; grip off by at most {err:.3f} cm" + (f". {'; '.join(notes)}" if notes else ""))


@check("6 batch retarget")
def c_batch(name):
    if not need(TW_RIG_GLTF, MIXAMO_CLIPS_DIR):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_CLIPS_DIR")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    p.target_armature = tgt
    p.batch_input_dir = MIXAMO_CLIPS_DIR
    select_only([tgt])
    counts = {c: len(getattr(bpy.data, c)) for c in ("objects", "meshes", "materials", "images", "actions")}
    bpy.ops.tw_bridge.batch_retarget()
    left = {c: len(getattr(bpy.data, c)) - n for c, n in counts.items() if len(getattr(bpy.data, c)) != n}
    rep = json.loads((OUT / "anims" / "batch_report.json").read_text())
    for c in rep:
        if c["status"] != "OK":
            log("FAIL", name, f"{c['clip']}: {c.get('reason')}")
            continue
        j = glb_json(c["output_glb"])
        anims = [a.get("name") for a in j.get("animations", [])]
        marker = [n["name"] for n in j["nodes"] if n.get("name", "").startswith("//skeleton//")]
        keys = {j["accessors"][smp["input"]]["count"] for a in j.get("animations", []) for smp in a["samplers"]}
        ok = len(anims) == 1 and len(marker) == 1 and keys == {c["frames"]}
        log("PASS" if ok else "FAIL", name, f"{c['clip']}: {len(anims)} animation {anims}, {c['frames']} frames at {c.get('fps')} FPS "
            f"(file has {sorted(keys)} keys per channel), marker {marker}, in_place={c['in_place']}")
    log("PASS" if not left else "FAIL", name + " (cleanup)", "nothing left behind" if not left else f"left behind: {left}")


@check("7 export for AssetEditor")
def c_export(name):
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    p = fresh()
    objs = import_any(TW_RIG_GLTF)
    select_only([o for o in objs if o.type == "MESH"])
    p.export_name = "check_export"
    try:
        r = bpy.ops.tw_bridge.export_for_ae()
    except RuntimeError as exc:
        return log("FAIL", name, str(exc).strip().splitlines()[-1])
    j = glb_json(OUT / "check_export.glb")
    marker = [n["name"] for n in j["nodes"] if n.get("name", "").startswith("//skeleton//")]
    joints = len(j["skins"][0]["joints"]) if j.get("skins") else 0
    log("PASS" if r == {"FINISHED"} and len(marker) == 1 and joints else "FAIL", name,
        f"check_export.glb: marker {marker}, {joints} joints. Now import it in AssetEditor to finish the test.")



@check("8 Pharaoh textures")
def c_textures(name):
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    p = fresh()
    objs = import_any(TW_RIG_GLTF)
    meshes = [o for o in objs if o.type == "MESH"]
    select_only(meshes)
    p.export_name = "check_textures"
    p.texture_size = "512"
    mats = {s.material.name for o in meshes for s in o.material_slots if s.material}
    if not mats:
        return log("SKIP", name, "the TW rig's meshes have no materials")
    try:
        r = bpy.ops.tw_bridge.export_pharaoh_textures()
    except RuntimeError as exc:
        return log("FAIL", name, str(exc).strip().splitlines()[-1])
    files = sorted((OUT / "textures").glob("check_textures*.dds"))
    bad = []
    for f in files:
        b = f.read_bytes()
        h, w = struct.unpack_from("<II", b, 12)
        mips = struct.unpack_from("<I", b, 28)[0]
        srgb = f.stem.endswith(("_diffuse", "_specular"))
        head = 148 if srgb else 128
        fmt_ok = (b[84:88] == b"DX10" and struct.unpack_from("<I", b, 128)[0] == 78) if srgb else b[84:88] == b"DXT5"
        size = head + sum(max(1, (w >> i) // 4 or 1) * max(1, (h >> i) // 4 or 1) * 16 for i in range(mips))
        if not fmt_ok or len(b) != size or (w, h) != (512, 512):
            bad.append(f.name)
    parts = OUT / "textures" / "check_textures_parts.json"
    ok = r == {"FINISHED"} and len(files) == 4 * len(mats) and not bad and parts.exists()
    warn = [i.message for i in p.issues]
    log("PASS" if ok else "FAIL", name, f"{len(files)} .dds files for {len(mats)} material(s) in {OUT / 'textures'}"
        + ("" if parts.exists() else "; no check_textures_parts.json") + (f"; wrong: {bad}" if bad else "") + (f"; notes: {warn[:3]}" if warn else ""))


@check("9 triangle budget")
def c_budget(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    objs = import_any(MIXAMO_FBX)
    src = arm_of(objs)
    meshes = [o for o in objs if o.type == "MESH" and o.parent is src]
    if not meshes:
        return log("SKIP", name, "the Mixamo FBX has no skinned mesh")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    select_only(meshes)
    bpy.ops.tw_bridge.transfer_skin()
    bud = importlib.import_module(ADDON + ".core.budget")
    before = bud.total(meshes)
    p.tri_budget = "WHOLE"
    limit = bud.BUDGETS["WHOLE"][1]
    select_only(meshes)
    r = bpy.ops.tw_bridge.reduce_to_budget()
    after = bud.total(meshes)
    over4 = sum(1 for o in meshes for v in o.data.vertices if len([g for g in v.groups if g.weight > 1e-5]) > 4)
    unweighted = sum(1 for o in meshes for v in o.data.vertices if not v.groups)
    ok = r == {"FINISHED"} and after <= limit and (before <= limit or after > 0.9 * limit) and not over4 and not unweighted
    log("PASS" if ok else "FAIL", name, f"{before:,} -> {after:,} triangles (CA's whole soldier budget {limit:,}); "
        f"{over4} verts over 4 bones, {unweighted} without weights")


@check("10 Pharaoh unit export (no AssetEditor)")
def c_unit_export(name):
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    for o in tobjs:
        if o.type == "MESH":
            bpy.data.objects.remove(o)      # the unit's own model only
    objs = import_any(MIXAMO_FBX)
    src = arm_of(objs)
    meshes = [o for o in objs if o.type == "MESH" and o.parent is src]
    if not meshes:
        return log("SKIP", name, "the Mixamo FBX has no skinned mesh")
    p.source_armature, p.target_armature = src, tgt
    p.export_name, p.texture_size, p.tri_budget = "check_unit", "512", "WHOLE"
    bpy.ops.tw_bridge.auto_align()
    select_only(meshes)
    bpy.ops.tw_bridge.transfer_skin()
    select_only(meshes)
    bpy.ops.tw_bridge.reduce_to_budget()
    select_only(meshes)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    secs = time.time() - t0
    rm = importlib.import_module(ADDON + ".core.rmv2")
    tables = importlib.import_module(ADDON + ".core.rmv2_export").bone_tables()
    folder = OUT / "textures"
    model_file, stand_file = folder / "check_unit.rigid_model_v2", folder / "check_unit_standin.rigid_model_v2"
    if r != {"FINISHED"} or not model_file.exists() or not stand_file.exists():
        return log("FAIL", name, f"{r}; model written: {model_file.exists()}, stand-in written: {stand_file.exists()}")
    m, s_ = rm.read(model_file.read_bytes()), rm.read(stand_file.read_bytes())
    table = tables.get(m.skeleton, [])
    parts_json = json.loads((folder / "check_unit_parts.json").read_text())
    objects = {e["object"] for e in parts_json["parts"]}
    problems = []
    tris = [sum(len(x.indices) // 3 for x in lod.parts) for lod in m.lods]
    if len(m.lods) != 4 or tris != sorted(tris, reverse=True):
        problems.append(f"LOD triangles {tris}")
    for lod in m.lods + s_.lods:
        for part in lod.parts:
            v = part.vertices
            if v is None or (v["weight"].astype(int).sum(1) != 255).any() or (v["bone"] >= len(table)).any():
                problems.append(f"bad weights/bones in {part.material.name}")
            # since 0.5.9 the stand-in is its own shapes, not cut-down objects, so only the full model's parts are objects
            if lod in m.lods and part.material.name.rsplit("_part", 1)[0] not in objects:
                problems.append(f"part {part.material.name} is not an object in the parts.json")
            if len(part.indices) and part.indices.max() >= len(v):
                problems.append(f"index out of range in {part.material.name}")
    stand_ok = [l.level for l in s_.lods] == [4, 5] and all(x.material.textures for l in s_.lods for x in l.parts)
    if not stand_ok:
        problems.append("the stand-in is not LOD 4/5 with texture paths")
    log("PASS" if not problems else "FAIL", name,
        f"{secs:.1f}s; {model_file.name}: skeleton {m.skeleton}, LOD triangles {' / '.join(f'{t:,}' for t in tris)}, "
        f"parts {[x.material.name for x in m.lods[0].parts]}; stand-in "
        f"{' / '.join(str(sum(len(x.indices) // 3 for x in l.parts)) for l in s_.lods)} triangles"
        + (f"; problems: {problems[:4]}" if problems else ""))


@check("11 armour on a CA body (Import CA Model, Weights from CA Body, armour only)")
def c_armour(name):
    """Added by a separate AI (v0.5.5). Exports your unit's own mesh as a model, imports it back as a CA part, then
    copies its weights onto a 4 mm shell round it (stand-in armour) and exports that as armour only."""
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    import numpy as np
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    unit = [o for o in tobjs if o.type == "MESH" and o.vertex_groups]
    if not unit:
        return log("SKIP", name, "the glTF has no skinned mesh")
    p.target_armature = tgt
    ci = importlib.import_module(ADDON + ".core.ca_import")
    rx = importlib.import_module(ADDON + ".core.rmv2_export")
    folder = OUT / "check_armour"
    folder.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    rx.export_model(bpy.context, unit[:1], tgt, folder / "ca_body.rigid_model_v2", "humanoid01s")
    src_co = np.array([tuple(unit[0].matrix_world @ v.co) for v in unit[0].data.vertices])
    for o in tobjs:
        if o.type == "MESH":
            bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    objs, notes = ci.import_folder(bpy.context, folder, tgt, files=[folder / "ca_body.rigid_model_v2"])
    problems = []
    if len(objs) != 1 or not objs[0].get(ci.REF):
        problems.append(f"imported {len(objs)} object(s) {notes[:2]}")
        return log("FAIL", name, "; ".join(problems))
    body = objs[0]
    body[ci.SLOT] = "Body"
    co = np.array([tuple(body.matrix_world @ v.co) for v in body.data.vertices])
    from mathutils.kdtree import KDTree
    kd = KDTree(len(src_co))
    for i, q in enumerate(src_co):
        kd.insert(q, i)
    kd.balance()
    drift = max(kd.find(q)[2] for q in co)
    if drift > 0.002:
        problems.append(f"imported vertices are up to {drift * 1000:.1f} mm from your mesh")
    shell = body.copy(); shell.data = body.data.copy(); bpy.context.scene.collection.objects.link(shell)
    del shell[ci.REF]
    shell.name = "check_armour_shell"
    for g in list(shell.vertex_groups):
        shell.vertex_groups.remove(g)
    for v in shell.data.vertices:     # 4 mm: a unit's model has layers (skin, armour, cloak) a thicker shell would cross
        v.co = v.co + v.normal * 0.004
    bpy.context.view_layer.update()
    select_only([shell])
    bpy.ops.tw_bridge.weights_from_ca()

    def wmap(o):
        n = {g.index: g.name for g in o.vertex_groups}
        return [{n[g.group]: g.weight for g in v.groups} for v in o.data.vertices]
    wb, ws = wmap(body), wmap(shell)
    limbs = ("spine", "clav", "upperarm", "lowerarm", "upperleg", "lowerleg", "root", "pelvis", "neck", "foot")
    err = [sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b)) for a, b in zip(wb, ws)
           if a and max(a, key=a.get).split("_")[0] in limbs]
    # A unit's model has layers (skin, armour plates, cloak) within millimetres of each other, so some shell vertices
    # sit over another layer and take its weights; a CA body has one layer. The typical vertex must match.
    off = float(np.mean(np.array(err) > 0.25)) if err else 1.0
    if not err or np.median(err) > 0.05 or off > 0.15 or max(len(x) for x in ws) > 4:
        problems.append(f"shell weights off: median {np.median(err) if err else -1:.3f}, {off * 100:.0f}% of vertices off by over 0.25")
    p.output_dir, p.export_name, p.texture_size, p.export_part = str(folder), "check_armour", "512", "ARMOUR"
    select_only([shell, body], shell)
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    tex = folder / "textures"
    if r != {"FINISHED"} or not (tex / "check_armour.rigid_model_v2").exists() or (tex / "check_armour_standin.rigid_model_v2").exists():
        problems.append(f"armour-only export: {r}")
    else:
        rm = importlib.import_module(ADDON + ".core.rmv2")
        m = rm.read((tex / "check_armour.rigid_model_v2").read_bytes())
        if len(m.lods[0].parts) != 1:
            problems.append(f"armour export has {len(m.lods[0].parts)} parts (the CA reference must be left out)")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; import within {drift * 1000:.2f} mm; shell weights where armour goes "
        f"({len(err)} vertices): median difference {np.median(err):.3f}, {off * 100:.1f}% off by over 0.25 (where layers of your model overlap); "
        f"armour-only export without stand-in" + (f"; problems: {problems[:3]}" if problems else ""))


@check("12 skirt or kilt (Weights from CA Body with Skirt or kilt)")
def c_skirt(name):
    """Added by a separate AI (v0.5.6). A made-up rig with CA's skirt bones, a made-up wrapped CA kilt (front, side
    flaps, sides on the legs, back) and a closed kilt round it: with Skirt or kilt, the closed kilt must carry no
    side-flap weight, keep the skirt bones, and change bone more gently from vertex to vertex than without it."""
    import numpy as np
    p = fresh()
    ci = importlib.import_module(ADDON + ".core.ca_import")
    arm_data = bpy.data.armatures.new("check_skirt_rig")
    arm = bpy.data.objects.new("check_skirt_rig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones
    def bone(n, head, tail, parent=None):
        b = eb.new(n); b.head, b.tail = head, tail
        if parent:
            b.parent = eb[parent]
        return b
    bone("root", (0, 0, 0.9), (0, 0, 1.0))
    bone("pelvis", (0, 0, 1.0), (0, 0, 1.1), "root")
    bone("upperleg_left", (0.1, 0, 0.95), (0.1, 0, 0.5), "pelvis")
    bone("upperleg_right", (-0.1, 0, 0.95), (-0.1, 0, 0.5), "pelvis")
    bone("skirt_front_0", (0, -0.2, 1.0), (0, -0.2, 0.8), "pelvis")
    bone("skirt_front_left_0", (0.12, -0.16, 1.0), (0.12, -0.16, 0.8), "pelvis")
    bone("skirt_front_right_0", (-0.12, -0.16, 1.0), (-0.12, -0.16, 0.8), "pelvis")
    bone("skirt_back_0", (0, 0.2, 1.0), (0, 0.2, 0.8), "pelvis")
    bpy.ops.object.mode_set(mode="OBJECT")
    p.target_armature = arm

    def tube(nm, r, seg, rings):
        import bmesh
        me = bpy.data.meshes.new(nm)
        bm = bmesh.new()
        vs = [[bm.verts.new((r * math.sin(2 * math.pi * j / seg), -r * math.cos(2 * math.pi * j / seg), 1.0 - 0.45 * i / (rings - 1)))
               for j in range(seg)] for i in range(rings)]
        for i in range(rings - 1):
            for j in range(seg):
                bm.faces.new((vs[i][j], vs[i][(j + 1) % seg], vs[i + 1][(j + 1) % seg], vs[i + 1][j]))
        bm.normal_update(); bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new(nm, me)
        bpy.context.scene.collection.objects.link(ob)
        bpy.context.view_layer.update()
        return ob

    ca = tube("check_ca_kilt", 0.20, 48, 10)
    ca[ci.REF] = True; ca[ci.SLOT] = "Armor"
    ca.parent = arm
    for v in ca.data.vertices:                  # angle 0 = front (-y), growing towards +x (the left)
        a = math.degrees(math.atan2(v.co.x, -v.co.y))
        n = ("skirt_front_0" if abs(a) < 25 else "skirt_front_left_0" if 25 <= a < 75 else
             "skirt_front_right_0" if -75 < a <= -25 else "upperleg_left" if 75 <= a < 135 else
             "upperleg_right" if -135 < a <= -75 else "skirt_back_0")
        (ca.vertex_groups.get(n) or ca.vertex_groups.new(name=n)).add([v.index], 1.0, "REPLACE")

    def run(cloth):
        k = tube("check_kilt", 0.215, 64, 14)
        p.ca_weights_cloth = cloth
        select_only([k])
        r = bpy.ops.tw_bridge.weights_from_ca()
        names = [b.name for b in arm.data.bones]
        W = ci.bone_weights(k, names)
        e = np.array([tuple(x.vertices) for x in k.data.edges])
        jump = float(np.abs(W[e[:, 0]] - W[e[:, 1]]).sum(1).max())
        flaps = float(W[:, [names.index(n) for n in ("skirt_front_left_0", "skirt_front_right_0")]].sum(1).max())
        per = [len(v.groups) for v in k.data.vertices]
        return r, W, jump, flaps, per, names

    r0, W0, jump0, flaps0, _, names = run(False)
    r1, W1, jump1, flaps1, per1, _ = run(True)
    problems = []
    if r0 != {"FINISHED"} or r1 != {"FINISHED"}:
        problems.append(f"operator returned {r0} / {r1}")
    if flaps0 < 0.5:
        problems.append(f"the made-up kilt took no side-flap weight without the tick ({flaps0:.2f})")
    if flaps1 > 1e-4:
        problems.append(f"side-flap weight left with the tick: {flaps1:.3f}")
    if max(per1) > 4 or np.abs(W1.sum(1) - 1).max() > 0.01:
        problems.append(f"weights not 4 bones summing to 1 (up to {max(per1)} bones, sums off by {np.abs(W1.sum(1) - 1).max():.3f})")
    if W1[:, names.index("skirt_front_0")].max() < 0.5 or W1[:, names.index("skirt_back_0")].max() < 0.5:
        problems.append("the skirt bones were lost")
    if not jump1 < jump0 * 0.75:
        problems.append(f"weights not smoother: biggest jump between neighbours {jump1:.2f} with the tick, {jump0:.2f} without")
    log("PASS" if not problems else "FAIL", name,
        f"side-flap weight {flaps0:.2f} without the tick, {flaps1:.3f} with it; biggest weight jump between neighbouring "
        f"vertices {jump0:.2f} -> {jump1:.2f}; up to {max(per1)} bones per vertex" + (f"; problems: {problems}" if problems else ""))


@check("13 a character in parts (TW Slot and Version, Export Pharaoh Unit as Parts, Start from CA Model)")
def c_parts(name):
    """Added by a separate AI (v0.5.7). Your unit's mesh as Body version 1 and a copy as Body version 2, a box on the
    head as Helm 1, exported as parts; then the export imported back as a starting mesh, its CA-style textures (Pharaoh
    texture nodes) exported again unchanged."""
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    import filecmp
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    unit = [o for o in tobjs if o.type == "MESH" and o.vertex_groups]
    if not unit:
        return log("SKIP", name, "the glTF has no skinned mesh")
    p.target_armature = tgt
    ci = importlib.import_module(ADDON + ".core.ca_import")
    b1 = unit[0]
    b2 = b1.copy(); b2.data = b1.data.copy(); bpy.context.scene.collection.objects.link(b2); b2.name = "check_body_2"
    bpy.ops.mesh.primitive_cube_add(size=0.12, location=tuple(tgt.matrix_world @ tgt.data.bones["head"].head_local))
    helm = bpy.context.active_object; helm.name = "check_helm"
    helm.data.materials.append(b1.active_material)
    hg = helm.vertex_groups.new(name="head"); hg.add(list(range(len(helm.data.vertices))), 1.0, "REPLACE")
    helm.parent = tgt; md = helm.modifiers.new("Armature", "ARMATURE"); md.object = tgt
    for o in [o for o in tobjs if o.type == "MESH" and o is not b1]:
        bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    for o, (sl, ver) in ((b1, ("Body", "1")), (b2, ("Body", "2")), (helm, ("Helm", "1"))):
        o.tw_part.slot, o.tw_part.version = sl, ver
    folder = OUT / "check_parts"
    p.output_dir, p.export_name, p.texture_size, p.export_part = str(folder), "check_parts", "512", "PARTS"
    select_only([b1, b2, helm], b1)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    tex = folder / "textures"
    problems = []
    man = json.loads((tex / "check_parts_parts.json").read_text()) if (tex / "check_parts_parts.json").exists() else {}
    got = sorted((m["slot"], m["version"]) for m in man.get("models", []))
    if r != {"FINISHED"} or got != [("Body", "1"), ("Body", "2"), ("Helm", "1")]:
        problems.append(f"export {r}, parts {got}")
    if not (tex / "check_parts_standin.rigid_model_v2").exists():
        problems.append("no far-away stand-in")
    rm = importlib.import_module(ADDON + ".core.rmv2")
    for m in man.get("models", []):
        try:
            rm.read((tex / m["file"]).read_bytes())
        except Exception as exc:
            problems.append(f"{m['file']} unreadable: {exc}")
    # back in as a starting mesh: editable, slots kept, textures as Pharaoh texture nodes
    for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    objs, notes = ci.import_folder(bpy.context, tex, tgt, editable=True, manifest_name="check_parts_parts.json")
    bpy.context.view_layer.update()
    slots = sorted((o.tw_part.slot, o.get(ci.REF) is None) for o in objs)
    if slots != [("Body", True), ("Body", True), ("Helm", True)]:
        problems.append(f"start import: {slots} {notes[:2]}")
    p.export_name = "check_parts_again"
    select_only(objs, objs[0])
    for o in objs:
        o.tw_part.version = o.name[-1] if o.name[-1].isdigit() else "1"
    r2 = bpy.ops.tw_bridge.export_pharaoh_unit()
    man2 = json.loads((tex / "check_parts_again_parts.json").read_text()) if (tex / "check_parts_again_parts.json").exists() else {}
    same = 0
    for m1 in man.get("models", []):
        for t in m1["textures"]:
            src = tex / t["diffuse"]
            outs = [tex / t2["diffuse"] for m2 in man2.get("models", []) for t2 in m2["textures"]]
            same += any(o.exists() and filecmp.cmp(src, o, shallow=False) for o in outs)
    if r2 != {"FINISHED"} or not same:
        problems.append(f"second export {r2}: unchanged textures copied as they are: {same}")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; parts {', '.join(f'{a} {b}' for a, b in got)}; stand-in written; imported back as a "
        f"starting mesh with slots kept; {same} texture(s) copied byte for byte on the second export"
        + (f"; problems: {problems[:3]}" if problems else ""))


@check("14 the Pharaoh look (Set Up Faction Paint, Faction Preview, Bake Normals, Looks Like CA?)")
def c_look(name):
    """Added by a separate AI (v0.5.8). A plain white sphere: the report must call it too bright, flat and without
    faction colour; faction paint gives it a mask; the preview must not change what is exported; normals baked from a
    bumpy copy must give it surface detail, which the report then sees."""
    import filecmp
    import numpy as np
    p = fresh()
    look = importlib.import_module(ADDON + ".core.look")
    import bmesh

    def sphere(nm, seg, rings):
        me = bpy.data.meshes.new(nm)
        bm = bmesh.new()
        bm.loops.layers.uv.new("UVMap")
        bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=0.3, calc_uvs=True)
        bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new(nm, me)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = (0, 0, 1)
        bpy.context.view_layer.update()
        return ob
    low = sphere("check_look", 32, 16)
    m = bpy.data.materials.new("check_look_mat"); m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.9, 0.9, 0.9, 1)
    low.data.materials.append(m)
    p.texture_size = "512"
    select_only([low], low)
    t0 = time.time()
    problems = []
    bpy.ops.tw_bridge.look_report()
    first = bpy.data.texts["TW Look Report"].as_string()
    for want in ("brighter than CA", "flat", "no faction colour"):
        if want not in first:
            problems.append(f"the report on a white, flat sphere did not say '{want}'")
    look.setup_faction_paint(low, 512)
    mask = next((n for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.name == "TW Mask"), None)
    if mask is None or mask.image is None:
        problems.append("Set Up Faction Paint made no TW Mask")
    else:
        px = np.zeros((512, 512, 4), np.float32); px[..., 3] = 1; px[200:300, :, 0] = 1      # a red band
        mask.image.pixels.foreach_set(px.ravel())
    folder = OUT / "check_look"
    p.output_dir, p.export_name = str(folder / "a"), "check_look"
    bpy.ops.tw_bridge.export_pharaoh_textures()
    look.set_preview(low, True)
    p.output_dir = str(folder / "b")
    bpy.ops.tw_bridge.export_pharaoh_textures()
    same = all(filecmp.cmp(folder / "a" / "textures" / f"check_look_{k}.dds", folder / "b" / "textures" / f"check_look_{k}.dds",
                           shallow=False) for k in ("diffuse", "specular", "normal", "mask"))
    if not same:
        problems.append("the faction preview changed the exported textures")
    look.set_preview(low, False)
    high = sphere("check_look_detail", 96, 48)
    tex = bpy.data.textures.new("check_bumps", "CLOUDS"); tex.noise_scale = 0.05
    d = high.modifiers.new("d", "DISPLACE"); d.texture = tex; d.strength = 0.01
    select_only([high, low], low)
    r = bpy.ops.tw_bridge.bake_normals()
    bpy.data.objects.remove(high)
    bpy.context.view_layer.update()
    select_only([low], low)
    bpy.ops.tw_bridge.look_report()
    after = bpy.data.texts["TW Look Report"].as_string()
    if r != {"FINISHED"} or "flat" in after:
        problems.append(f"after Bake Normals ({r}) the report still calls it flat")
    tilt = next((l.strip() for l in after.splitlines() if "normal detail" in l), "?")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; report on a white flat sphere flags brightness, flatness and no faction colour; "
        f"mask painted; preview leaves the export byte for byte the same; baked: {tilt}"
        + (f"; problems: {problems}" if problems else ""))


@check("15 far-away stand-in built from the parts (with a weapon on be_prop_1)")
def c_standin(name):
    """Added by a separate AI (v0.5.9). Your unit's mesh exported as a whole soldier with a reference 'weapon' (a box on
    be_prop_1): the stand-in must be one part per level (4 at 500 m, 5 at 10,000 m), a few hundred triangles, every
    vertex on one bone, the weapon on be_prop_1, and its own baked textures, not one flat colour."""
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    import numpy as np
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    unit = [o for o in tobjs if o.type == "MESH" and o.vertex_groups]
    if not unit:
        return log("SKIP", name, "the glTF has no skinned mesh")
    p.target_armature = tgt
    ci = importlib.import_module(ADDON + ".core.ca_import")
    rm = importlib.import_module(ADDON + ".core.rmv2")
    import bmesh
    me = bpy.data.meshes.new("check_weapon")
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= 0.8; v.co.y *= 0.04; v.co.z *= 0.06
    bm.loops.layers.uv.new("UVMap"); bm.to_mesh(me); bm.free()
    weapon = bpy.data.objects.new("check_weapon", me)
    bpy.context.scene.collection.objects.link(weapon)
    wm = bpy.data.materials.new("check_weapon_mat"); wm.use_nodes = True
    next(n for n in wm.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (0.8, 0.1, 0.05, 1)
    me.materials.append(wm)
    weapon[ci.REF] = True; weapon[ci.ATTACH] = "be_prop_1"; weapon[ci.SLOT] = "weapon_2"
    bpy.context.view_layer.update()
    folder = OUT / "check_standin"
    p.output_dir, p.export_name, p.texture_size, p.export_part, p.standin_kind = str(folder), "check_far", "512", "WHOLE", "SHAPES"
    select_only(unit, unit[0])
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    tex = folder / "textures"
    problems = []
    path = tex / "check_far_standin.rigid_model_v2"
    if r != {"FINISHED"} or not path.exists():
        return log("FAIL", name, f"export {r}, no stand-in")
    m = rm.read(path.read_bytes())
    table = json.loads((Path(importlib.import_module(ADDON).__file__).parent / "profiles" / "skeletons" /
                        "pharaoh_bone_tables.json").read_text())[m.skeleton]
    levels = [(l.level, len(l.parts), sum(len(q.indices) // 3 for q in l.parts)) for l in m.lods]
    if [x[0] for x in levels] != [4, 5] or any(x[1] != 1 for x in levels) or levels[0][2] > 400:
        problems.append(f"levels {levels}")
    v = m.lods[0].parts[0].vertices
    if (v["weight"][:, 1:] > 0).any():
        problems.append("vertices on more than one bone")
    bones = {table[b] for b in v["bone"][:, 0]}
    if "be_prop_1" not in bones:
        problems.append("no weapon on be_prop_1")
    for k in ("diffuse", "specular", "normal", "mask"):
        if not (tex / f"check_far_standin_{k}.dds").exists():
            problems.append(f"no check_far_standin_{k}.dds")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; levels {', '.join(f'{a}: {c} triangles' for a, b, c in levels)}; one bone per vertex; "
        f"bones {len(bones)} incl. be_prop_1; its own textures" + (f"; problems: {problems}" if problems else ""))


@check("16 Pharaoh animation files")
def c_pharaoh_anim(name):
    """Added by a separate AI (v0.6.0). A retargeted clip written as the game's own .anim, read back and replayed on
    the rig: every bone must land where the Blender action put it."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    select_only([tgt], tgt)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_anim()
    folder = OUT / "anims" / "pharaoh"
    files = sorted(folder.glob("*.anim"), key=lambda f: f.stat().st_mtime)
    if r != {"FINISHED"} or not files:
        return log("FAIL", name, f"export returned {r}, no .anim in {folder}")
    clip = ae.read_anim(files[-1].read_bytes())
    listed = json.loads((folder / "clips.json").read_text())["clips"]
    f0 = int(act.frame_range[0])
    n = len(clip["frames"])
    want = {}
    for k in range(0, n, max(1, n // 8)):
        bpy.context.scene.frame_set(f0 + k)
        want[k] = {b.name: (tgt.matrix_world @ b.matrix).copy() for b in tgt.pose.bones}
    back = ae.apply_clip(bpy.context, tgt, clip, "check_read_back")
    in_clip = {n for n, _p in clip["bones"]}
    skirt_panel = set(getattr(ae, "SKIRT_PANEL", ()))   # v0.7.0: the kilt rule writes these on export, on purpose
    skirt_panel |= set(getattr(ae, "CAPE_BONES", ())) | set(getattr(ae, "PAD_BONES", ()))   # D5: so does the cape rule
    for b in tgt.data.bones:                            # ...which moves the bones that hang from them too
        if b.name in skirt_panel:
            skirt_panel |= {c.name for c in b.children_recursive}   # (name, parent) pairs; fixed 8 Dec 2026, it compared no bones before
    cm = deg = 0.0
    compared = 0
    for k, mats in want.items():
        bpy.context.scene.frame_set(int(back.frame_range[0]) + k)
        for b in tgt.pose.bones:
            if b.name not in mats or b.name not in in_clip or b.name in skirt_panel:
                continue
            compared += 1
            m = tgt.matrix_world @ b.matrix
            cm = max(cm, (m.translation - mats[b.name].translation).length * 100)
            a = m.to_quaternion().rotation_difference(mats[b.name].to_quaternion()).angle
            deg = max(deg, math.degrees(min(a, 2 * math.pi - a)))
    entry = next((c for c in listed if c["file"] == files[-1].name), None)
    ok = clip["skeleton"] == "humanoid01" and len(clip["bones"]) == 72 and cm < 0.1 and deg < 0.1 and entry is not None \
        and compared > 0
    log("PASS" if ok else "FAIL", name,
        f"{time.time() - t0:.1f}s; {files[-1].name}: {clip['skeleton']}, {len(clip['bones'])} bones, {n} frames at "
        f"{clip['fps']:.0f} FPS; read back and replayed ({compared} bone poses compared): within {cm:.3f} cm and {deg:.3f} deg; "
        + (f"clips.json lists it ({entry['seconds']} s, {entry['speed']} m/s, role '{entry['role'] or 'none'}')" if entry else "not in clips.json"))


@check("17 attack timing (Mark Impact Here)")
def c_attack_timing(name):
    """Added by a separate AI (v0.6.1). A clip named as an attack: the impact marked on it lands in clips.json for the
    unit editor, and its travel is taken off so it ends where it started (as CA's attacks do)."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    act.name = "check_attack_TW"
    f0 = int(act.frame_range[0])
    bpy.context.scene.frame_set(f0 + 10)
    select_only([tgt], tgt)
    r1 = bpy.ops.tw_bridge.mark_impact()
    r2 = bpy.ops.tw_bridge.export_pharaoh_anim()
    folder = OUT / "anims" / "pharaoh"
    entry = next((c for c in json.loads((folder / "clips.json").read_text())["clips"] if c["file"] == "check_attack.anim"), None)
    clip = ae.read_anim((folder / "check_attack.anim").read_bytes()) if (folder / "check_attack.anim").exists() else None
    problems = []
    if r1 != {"FINISHED"} or r2 != {"FINISHED"} or entry is None or clip is None:
        return log("FAIL", name, f"mark {r1}, export {r2}, in clips.json: {entry is not None}")
    if entry.get("role") != "attack":
        problems.append(f"role {entry.get('role')}")
    if abs((entry.get("impact") or -1) - 0.5) > 1e-3 or entry.get("impact_how") != "marked":
        problems.append(f"impact {entry.get('impact')} ({entry.get('impact_how')}), marked at 0.50 s")
    r0, rn = clip["frames"][0][0][0], clip["frames"][-1][0][0]
    gap = math.hypot(rn[0] - r0[0], rn[2] - r0[2])
    if gap > 0.01:
        problems.append(f"root ends {gap:.3f} m from its start")
    log("PASS" if not problems else "FAIL", name,
        f"impact at {entry.get('impact')} s ({entry.get('impact_how')}); the walk's {entry.get('returned_m', 0)} m of travel taken "
        f"off, root ends {gap * 100:.1f} cm from its start" + (f"; problems: {problems}" if problems else ""))


@check("18 kilt clears the legs")
def c_kilt(name):
    """Added by a separate AI (v0.7.0, roadmap D4). An exported clip turns the kilt's back panel just clear of the
    legs: applying the rule again to what was written changes nothing, and a panel the action keys itself is kept."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    sc = importlib.import_module(ADDON + ".core.skirt_clear")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"
    t0 = time.time()
    info = ae.export_action(bpy.context, tgt, act, folder / "check_kilt_walk.anim")
    secs = time.time() - t0
    clip = ae.read_anim((folder / "check_kilt_walk.anim").read_bytes())
    frames = [list(f) for f in clip["frames"]]
    again = [list(f) for f in clip["frames"]]
    sc.skirt_clear(clip["bones"], again, ae.skeletons()["bind"])
    names = [n for n, _p in clip["bones"]]
    drift = 0.0
    for f0, f1 in zip(frames, again):
        for n in ae.SKIRT_PANEL:
            i = names.index(n)
            a, b = f0[i][1], f1[i][1]
            dot = abs(sum(x * y for x, y in zip(a, b))) / max(1e-9, math.sqrt(sum(x * x for x in a) * sum(y * y for y in b)))
            drift = max(drift, math.degrees(2 * math.acos(min(1.0, dot))))
    # a panel keyed by hand is written as keyed
    pb = tgt.pose.bones.get("skirt_back_0")
    kept = None
    if pb is not None:
        pb.rotation_mode = "QUATERNION"
        f0 = int(act.frame_range[0])
        bpy.context.scene.frame_set(f0)
        pb.rotation_quaternion = (0.966, 0.259, 0.0, 0.0)     # 30 degrees
        pb.keyframe_insert("rotation_quaternion", frame=f0)
        info2 = ae.export_action(bpy.context, tgt, act, folder / "check_kilt_keyed.anim")
        kept = "skirt_back_0" not in info2.get("skirt", {})
    turned = info.get("skirt", {})
    ok = drift < 1.5 and kept is not False and secs < 30
    log("PASS" if ok else "FAIL", name,
        f"{secs:.1f}s; largest turn {', '.join(f'{k} {v:.0f} deg' for k, v in turned.items()) or 'none'}; "
        f"rule applied again moves the panel by at most {drift:.2f} deg; a hand-keyed panel is "
        f"{'kept' if kept else 'not kept' if kept is False else 'not tested (no skirt_back_0 on this rig)'}")


@check("19 built-in Pharaoh rig")
def c_builtin_rig(name):
    """Added by a separate AI (v0.7.0, roadmap A2). The rig the add-on builds itself matches the AssetEditor rig bone
    for bone, and retargeting with no Target Rig set uses it."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    rig = importlib.import_module(ADDON + ".core.tw_rig")
    p = fresh()
    built = rig.build_rig(bpy.context)
    problems, worst_mm, worst_deg = [], 0.0, 0.0
    if TW_RIG_GLTF and Path(TW_RIG_GLTF).exists():
        ref = arm_of(import_any(TW_RIG_GLTF))
        for b in ref.data.bones:
            mine = built.data.bones.get(b.name)
            if mine is None:
                problems.append(f"no bone {b.name}"); continue
            m, r = built.matrix_world @ mine.matrix_local, ref.matrix_world @ b.matrix_local
            worst_mm = max(worst_mm, (m.translation - r.translation).length * 1000)
            ang = m.to_quaternion().rotation_difference(r.to_quaternion()).angle
            worst_deg = max(worst_deg, math.degrees(min(ang, 2 * math.pi - ang)))
        bpy.data.objects.remove(ref, do_unlink=True)
    retarget = "not tested (needs MIXAMO_FBX)"
    if need(MIXAMO_FBX):
        src = arm_of(import_any(MIXAMO_FBX))
        bpy.data.objects.remove(built, do_unlink=True)
        p.source_armature, p.target_armature = src, None
        r = bpy.ops.tw_bridge.retarget_anim()
        used = p.target_armature
        ok_r = r == {"FINISHED"} and used is not None and used.animation_data and used.animation_data.action
        retarget = f"retarget with no Target Rig set: {'used ' + used.name if ok_r else 'failed'}"
        if not ok_r:
            problems.append("retarget without a Target Rig failed")
    ok = not problems and worst_mm < 0.01 and worst_deg < 0.01
    log("PASS" if ok else "FAIL", name,
        f"75 bones; against your TW_RIG_GLTF: within {worst_mm:.4f} mm and {worst_deg:.4f} deg; {retarget}"
        + (f"; problems: {problems[:3]}" if problems else ""))


# ----------------------------------------------------------------------------- check 20 (added by a separate AI, D7)
_UE_PARTS = {"Shoulder": "clavicle", "Arm": "upperarm", "ForeArm": "lowerarm", "Hand": "hand", "UpLeg": "thigh",
             "Leg": "calf", "Foot": "foot", "ToeBase": "ball"}


def _ue_name(base):
    """Mixamo part name -> the Unreal mannequin's name for it (None for end bones)."""
    simple = {"Hips": "pelvis", "Spine": "spine_01", "Spine1": "spine_02", "Spine2": "spine_03", "Neck": "neck_01", "Head": "head"}
    if base in simple:
        return simple[base]
    for full, s_ in (("Left", "l"), ("Right", "r")):
        if base.startswith(full):
            r = base[len(full):]
            if r in _UE_PARTS:
                return f"{_UE_PARTS[r]}_{s_}"
            mm = __import__("re").match(r"Hand(Thumb|Index|Middle|Ring|Pinky)([123])$", r)
            if mm:
                return f"{mm.group(1).lower()}_0{mm.group(2)}_{s_}"
    return None


def _rigify_truth():
    gt = {"Hips": "spine", "Spine": "spine.001", "Spine1": "spine.002", "Spine2": "spine.003", "Neck": "spine.004", "Head": "spine.006"}
    for full, S in (("Left", "L"), ("Right", "R")):
        for k, v in {"Shoulder": "shoulder", "Arm": "upper_arm", "ForeArm": "forearm", "Hand": "hand", "UpLeg": "thigh",
                     "Leg": "shin", "Foot": "foot", "ToeBase": "toe"}.items():
            gt[full + k] = f"{v}.{S}"
        for f in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
            for i in (1, 2, 3):
                gt[f"{full}Hand{f}{i}"] = f"{'thumb' if f == 'Thumb' else 'f_' + f.lower()}.0{i}.{S}"
    return gt


def _auto_map(src, tgt):
    """The add-on's own bone match for this rig: (profile, source bone -> TW bone)."""
    pl = importlib.import_module(ADDON + ".core.profile_loader")
    bm = importlib.import_module(ADDON + ".core.bone_matcher")
    prof = bm.profile_for_source(src, pl.load_skeleton_profile(""))
    return prof, pl.resolve_bone_map([b.name for b in src.data.bones], [b.name for b in tgt.data.bones], prof)


def _limb_worst(src, tgt, m, src_frames, tgt_frames):
    """Worst angle between matching limbs (game-skeleton limbs) over paired source / TW frames."""
    worst = 0.0
    pairs = game_limbs(tgt, m)
    for sf, tf in zip(src_frames, tgt_frames):
        bpy.context.scene.frame_set(int(sf), subframe=sf - int(sf))
        sh = {n: (src.matrix_world @ src.pose.bones[n].head).copy() for n in m}
        bpy.context.scene.frame_set(tf)
        for s_, c in pairs:
            ds = sh[c] - sh[s_]
            dt = (tgt.matrix_world @ tgt.pose.bones[m[c]].head) - (tgt.matrix_world @ tgt.pose.bones[m[s_]].head)
            if ds.length > 1e-5 and dt.length > 1e-5:
                worst = max(worst, math.degrees(ds.angle(dt)))
    return worst


@check("20 other animation sources")
def c_other_sources(name):
    """Added by a separate AI (D7). Rigs that don't use Mixamo's bone names: the add-on must recognise their bones
    by itself, align, move the skin and retarget them, and give the same result as the Mixamo original.
    (a) the Mixamo character renamed the Unreal way and turned 90 deg, (b) its walk written to .bvh and batch
    retargeted, (c) Blender's own Rigify human metarig (if the Rigify add-on is there) with a posed arm and leg."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if BONE_MAP_JSON:
        return log("SKIP", name, "uses the built-in map (BONE_MAP_JSON is set)")
    # reference: the Mixamo walk as it is
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    tact = tgt.animation_data.action
    t0f, t1f = (int(x) for x in tact.frame_range)
    key_bones = [b.name for b in tgt.pose.bones if b.name in set(bone_map(src, tgt).values())]
    ref = {}
    for f in range(t0f, t1f + 1):
        bpy.context.scene.frame_set(f)
        ref[f - t0f] = {n: (tgt.matrix_world @ tgt.pose.bones[n].matrix).to_quaternion() for n in key_bones}

    # (a) the same character with Unreal names, turned 90 deg
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    objs = import_any(MIXAMO_FBX)
    src = arm_of(objs)
    src_fps = bpy.context.scene.render.fps   # the clip's own rate (retargeting switches the scene to the game's)
    truth = {}
    for b in list(src.data.bones):
        base = b.name.split(":")[-1]
        new = _ue_name(base) or ("end_" + base.lower())
        b.name = new   # Blender renames the vertex groups and the action's channels with it
        if _ue_name(base):
            truth[base] = b.name
    src.rotation_euler.z += math.radians(90)
    bpy.context.view_layer.update()
    prof, m = _auto_map(src, tgt)
    match = getattr(prof, "match", None)
    right = sum(1 for k, v in truth.items() if (match.slots.get(k) if match else None) == v)
    p.source_armature, p.target_armature = src, tgt
    r1 = bpy.ops.tw_bridge.auto_align()
    r2 = bpy.ops.tw_bridge.retarget_anim()
    sact, tact = src.animation_data.action, tgt.animation_data.action
    s0, s1 = sact.frame_range
    k_end = int(tact.frame_range[1] - tact.frame_range[0])
    ks = sorted(set(range(0, k_end + 1, max(1, k_end // 10))) | {k_end})
    limb = _limb_worst(src, tgt, m, [s0 + (s1 - s0) * k / k_end for k in ks], [int(tact.frame_range[0]) + k for k in ks])
    vs = 0.0
    for k in range(k_end + 1):
        bpy.context.scene.frame_set(int(tact.frame_range[0]) + k)
        for n in key_bones:
            if k in ref:
                a = (tgt.matrix_world @ tgt.pose.bones[n].matrix).to_quaternion().rotation_difference(ref[k][n]).angle
                vs = max(vs, math.degrees(min(a, 2 * math.pi - a)))
    status = importlib.import_module(ADDON + ".core.bone_matcher").describe(src, prof)[0] if prof else "?"
    # its skin moves over too (vertex groups carry the Unreal names)
    meshes = [o for o in objs if o.type == "MESH" and o.parent is src]
    skin = "no skinned mesh"
    skin_ok = True
    if meshes:
        mesh = max(meshes, key=lambda o: len(o.data.vertices))
        tgt.animation_data.action = None
        src.animation_data.action = None
        for pb in list(src.pose.bones) + list(tgt.pose.bones):
            pb.matrix_basis.identity()
        bpy.context.view_layer.update()
        h0 = height(mesh)
        select_only([mesh])
        r3 = bpy.ops.tw_bridge.transfer_skin()
        stray = [g.name for g in mesh.vertex_groups if g.name not in tgt.data.bones]
        h1 = height(mesh)
        skin_ok = r3 == {"FINISHED"} and not stray and abs(h1 / h0 - 1) < 0.1
        skin = f"skin moved ({len(stray)} stray groups, height {h0:.2f} -> {h1:.2f} m)"
    ok = r1 == r2 == {"FINISHED"} and right >= 0.95 * len(truth) and match is not None and not match.ask_user \
        and limb < 2 and vs < 0.5 and skin_ok and len(m) >= 40
    log("PASS" if ok else "FAIL", name + " (Unreal names)",
        f"'{status}': {right}/{len(truth)} bones found right, {'asked the user' if match and match.ask_user else 'no question'}; "
        f"limbs within {limb:.2f} deg of the source; the TW result within {vs:.3f} deg of the Mixamo original's; {skin}")

    # (b) its walk written to .bvh, then Batch Retarget on the folder
    folder = OUT / "check_bvh_clips"
    folder.mkdir(parents=True, exist_ok=True)
    for f in folder.glob("*.bvh"):
        f.unlink()
    src.animation_data.action = sact
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = int(s0), int(s1)
    sc.render.fps, sc.render.fps_base = src_fps, 1.0   # the .bvh keeps the clip's own speed
    select_only([src], src)
    try:
        bpy.ops.export_anim.bvh(filepath=str(folder / "walk_unreal_names.bvh"), frame_start=int(s0), frame_end=int(s1))
    except (AttributeError, RuntimeError) as exc:
        log("SKIP", name + " (BVH)", f"Blender's BVH exporter isn't available: {exc}")
    else:
        p = fresh()
        tgt = arm_of(import_any(TW_RIG_GLTF))
        p.target_armature = tgt
        p.batch_input_dir = str(folder)
        bout = OUT / "check_bvh_out"
        p.output_dir = str(bout)
        select_only([tgt])
        r = bpy.ops.tw_bridge.batch_retarget()
        rep = json.loads((bout / "anims" / "batch_report.json").read_text())
        c = rep[0] if rep else {}
        ok = r == {"FINISHED"} and c.get("status") == "OK" and abs(c.get("frames", 0) - (k_end + 1)) <= 1 \
            and "automatically" in c.get("bones", "") and (GAME != "PHARAOH" or c.get("anim"))
        log("PASS" if ok else "FAIL", name + " (BVH batch)",
            f"{c.get('clip')}: {c.get('status')} {c.get('reason', '')}, {c.get('frames')} frames (the FBX gave {k_end + 1}); "
            f"'{c.get('bones')}'" + ("; .anim written" if c.get("anim") else ""))

    # (c) Blender's Rigify human metarig, an arm and a leg posed
    rigify_was_on = addon_utils.check("rigify")[1]
    if not rigify_was_on:
        try:
            addon_utils.enable("rigify", default_set=True)   # switched off again below
        except Exception:
            pass
    if not addon_utils.check("rigify")[1]:
        return log("SKIP", name + " (Rigify)", "the Rigify add-on isn't available")
    try:
        _rigify_part(name)
    finally:
        if not rigify_was_on:
            addon_utils.disable("rigify", default_set=True)


def _rigify_part(name):
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    before = set(bpy.data.objects)
    bpy.ops.object.armature_human_metarig_add()
    src = next(o for o in bpy.data.objects if o not in before and o.type == "ARMATURE")
    bpy.ops.object.mode_set(mode="OBJECT")
    truth = _rigify_truth()
    prof, m = _auto_map(src, tgt)
    match = getattr(prof, "match", None)
    right = sum(1 for k, v in truth.items() if (match.slots.get(k) if match else None) == v)
    src.animation_data_create()
    src.animation_data.action = bpy.data.actions.new("check_rigify_pose")
    pose = {"upper_arm.L": (40, 0, 0), "forearm.L": (0, 0, 35), "upper_arm.R": (-30, 0, 10), "thigh.R": (35, 0, 0),
            "shin.R": (-50, 0, 0), "spine.003": (8, 0, 0), "spine.004": (0, 15, 0)}
    for f, amount in ((1, 0.0), (11, 1.0), (21, 0.5)):
        for bn, (x, y, z) in pose.items():
            pb = src.pose.bones[bn]
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = (math.radians(x * amount), math.radians(y * amount), math.radians(z * amount))
            pb.keyframe_insert("rotation_euler", frame=f)
    bpy.context.scene.render.fps = 30
    p.source_armature, p.target_armature = src, tgt
    r1 = bpy.ops.tw_bridge.auto_align()
    r2 = bpy.ops.tw_bridge.retarget_anim()
    tact = tgt.animation_data.action
    k_end = int(tact.frame_range[1] - tact.frame_range[0])
    ks = list(range(k_end + 1))
    limb = _limb_worst(src, tgt, m, [1 + 20 * k / k_end for k in ks], [int(tact.frame_range[0]) + k for k in ks])
    status = importlib.import_module(ADDON + ".core.bone_matcher").describe(src, prof)[0] if prof else "?"
    ok = r1 == r2 == {"FINISHED"} and right >= 0.95 * len(truth) and match is not None and not match.ask_user and limb < 2
    log("PASS" if ok else "FAIL", name + " (Rigify)",
        f"'{status}': {right}/{len(truth)} bones found right, {'asked the user' if match and match.ask_user else 'no question'}; "
        f"posed arm, leg, chest and neck: limbs within {limb:.2f} deg of the metarig's")


@check("22 weapon grips (spear, axe, two-handed)")
def c_weapon_grips(name):
    """Added by a separate AI (D1). (a) Your Mixamo clip baked with each new Weapon choice: the weapon's shaft runs
    through the right fist in every frame, and within 5 cm of the middle of the unit's right-hand fingers if its mesh
    has them (0.9 cm in Mixamo's sword clips on CA's Leopard Guard body; 3.4 cm in a walk, whose hand is open). (b) With
    CA_ANIMS_DIR: CA's own carry clips run through the grips give back CA's weapon bone (two-handed: within 1 cm and
    1.5 deg, the left fist on the shaft; one-handed: within 0.5 cm and 1 deg). (c) Made-up poses: a two-handed hold is
    aimed through both fists, also held the other way round; a left hand away from the shaft is reported; a spear held
    overhand in a blow is turned to point at it."""
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Matrix
    ws = importlib.import_module(ADDON + ".core.weapon_sets")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    rt = importlib.import_module(ADDON + ".core.retargeter")
    prof = importlib.import_module(ADDON + ".core.profile_loader").load_skeleton_profile(BONE_MAP_JSON)
    sets = ("pharaoh_spear_shield", "pharaoh_one_hand_axe", "pharaoh_two_handed_spear", "pharaoh_two_handed_axe")
    missing = [k for k in sets if k not in prof.get("weapon_sets", {})]
    if missing:
        return log("FAIL", name, f"the bone map has no weapon set {', '.join(missing)}")

    def right_prop(set_key):
        return next(pr for pr, r in ws.get_set(prof, set_key)["follow"].items() if r.get("hand") == "hand_right")

    # (a) a Mixamo clip with each new weapon
    if need(MIXAMO_FBX):
        for set_key in sets:
            p = fresh()
            objs = import_any(TW_RIG_GLTF)
            tgt = arm_of(objs)
            src = arm_of(import_any(MIXAMO_FBX))
            if not (src.animation_data and src.animation_data.action):
                return log("SKIP", name, "the Mixamo FBX has no animation")
            p.source_armature, p.target_armature = src, tgt
            p.weapon_set = set_key              # the panel's Weapon choice
            bpy.ops.tw_bridge.auto_align()
            st = rt.retarget_action_to_tw_rig(bpy.context, src, tgt, prof, action_name="check_grip_TW",
                                              tw_fps=20, weapon_set=p.weapon_set)
            act = tgt.animation_data.action
            prop = right_prop(set_key)
            fist = ws.fist_point(prof, set_key, prop)
            mesh = next((o for o in objs if o.type == "MESH" and any(g.name.startswith("finger_") and g.name.endswith(
                tuple(f"right_{i}" for i in range(3))) for g in o.vertex_groups)), None)
            fing = []
            if mesh is not None:
                gi = {g.index for g in mesh.vertex_groups if g.name.startswith("finger_") and "_right_" in g.name}
                fing = [v.index for v in mesh.data.vertices if sum(g.weight for g in v.groups if g.group in gi) > 0.5]
            worst = worst_f = 0.0
            for f in range(int(act.frame_range[0]), int(act.frame_range[1]) + 1):
                bpy.context.scene.frame_set(f)
                m = tgt.pose.bones[prop].matrix
                worst = max(worst, ws.line_cm(m, tgt.pose.bones["hand_right"].matrix @ fist))
                if fing:
                    ev = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
                    c = sum((ev.vertices[i].co for i in fing), Vector()) / len(fing)
                    c = tgt.matrix_world.inverted() @ mesh.matrix_world @ c
                    worst_f = max(worst_f, ws.line_cm(m, c))
                    mesh.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
            ok = worst <= 2.0 and (not fing or worst_f <= 5.0) and act.get("tw_weapon_set") == set_key
            log("PASS" if ok else "FAIL", name, f"{set_key} on the Mixamo clip: {prop}'s shaft at most {worst:.2f} cm from "
                f"the right fist" + (f", {worst_f:.2f} cm from the unit's right-hand fingers" if fing else
                                     " (the unit's mesh has no right-hand finger weights to compare)")
                + (f"; notes: {' '.join(st['hold_notes'])}" if st["hold_notes"] else ""))

    # (b) CA's own carry clips through the grips
    if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir():
        want = {"pharaoh_two_handed_spear": ("hu1_f_sp_stand_01", "hu1_2hsp_sandstorm_walk_01", "hu1_2hsp_sandstorm_run_013"),
                "pharaoh_two_handed_axe": ("hu1_2hh_stand_01", "hu1_2hh_run_01", "hu1_2hax_sandstorm_walk_01"),
                "pharaoh_spear_shield": ("hu1_alt_sp_stand_01", "hu1_adi_dlc_ajax_sps_walk_01"),
                "pharaoh_one_hand_axe": ("hu1_giant_axe_stand_01", "hu1_giant_axe_walk_01")}
        found = {f.stem: f for f in Path(CA_ANIMS_DIR).rglob("*.anim") if any(f.stem in v for v in want.values())}
        fresh()
        tgt = arm_of(import_any(TW_RIG_GLTF))
        tgt.data.pose_position = "POSE"
        up = Vector((0.0, 0.0, 1.0))
        fwd = ws.rig_forward(tgt, up)
        compared = 0
        for set_key, stems in want.items():
            follow, _n = ws.resolve(prof, set_key, tgt)
            rules = ws.hold_rules(prof, set_key, follow)
            prop = right_prop(set_key)
            two = bool(rules.get(prop, {}).get("two_hand"))
            for stem in stems:
                if stem not in found:
                    continue
                clip = ae.read_anim(found[stem].read_bytes())
                act = ae.apply_clip(bpy.context, tgt, clip, "check_ca_" + stem)
                frames, ca = [], []
                for f in range(1, len(clip["frames"]) + 1):
                    bpy.context.scene.frame_set(f)
                    frames.append({b.name: b.matrix.copy() for b in tgt.pose.bones})
                    ca.append(tgt.pose.bones[prop].matrix.copy())
                info = {}
                out, _notes = ws.place_props(frames, {prop: follow[prop]}, rules, 20, up, fwd, "", stem, info)
                cm = max(ws.difference(out[k][prop], ca[k])[0] for k in range(len(frames)))
                dg = max(ws.difference(out[k][prop], ca[k])[1] for k in range(len(frames)))
                extra, ok = "", cm <= 0.5 and dg <= 1.0
                if two:
                    th = rules[prop]["two_hand"]
                    w = info[prop]["weights"]
                    left = max((ws.line_cm(out[k][prop], frames[k][th["other"]] @ th["other_fist"])
                                for k in range(len(frames)) if w and w[k] >= 0.999), default=99.0)
                    ok = cm <= 1.0 and dg <= 1.5 and left <= 1.0 and info[prop]["two_handed"] and not info[prop]["reversed"]
                    extra = f", left fist {left:.2f} cm from the shaft, two hands {min(w) if w else 0:.0%} to {max(w) if w else 0:.0%} of the time"
                compared += 1
                log("PASS" if ok else "FAIL", name, f"CA's {stem} with {set_key}: {prop} within {cm:.2f} cm and {dg:.2f} deg "
                    f"of CA's over {len(frames)} frames{extra}")
                bpy.data.actions.remove(act)
        if not compared:
            log("INFO", name, f"none of CA's reference clips found in {CA_ANIMS_DIR}")
    else:
        log("INFO", name, "CA_ANIMS_DIR not set: CA's clips not compared")

    # (c) made-up poses on the rig's rest pose
    fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    up = Vector((0.0, 0.0, 1.0))
    fwd = ws.rig_forward(tgt, up)
    rest = {b.name: b.matrix_local.copy() for b in tgt.data.bones}
    problems = []
    set_key = "pharaoh_two_handed_spear"
    follow, _n = ws.resolve(prof, set_key, tgt)
    rules = ws.hold_rules(prof, set_key, follow)
    r = rules.get("be_prop_0")
    if not r or not r.get("two_hand"):
        problems.append("no two-hand rule for the two-handed spear on this rig")
    else:
        th = r["two_hand"]
        hand = rest["hand_right"]
        pr = hand @ r["fist"]
        base_tip = ws._tip(hand @ r["base"])
        d = (Matrix.Rotation(math.radians(20), 3, up) @ base_tip).normalized()   # 20 deg off the right hand's own grip
        pl = pr + d * 0.57                                                        # the left fist 57 cm along it
        lrot = rest["hand_left"].to_3x3().to_4x4()
        left = Matrix.Translation(pl - lrot.to_3x3() @ th["other_fist"]) @ lrot
        ahead = fwd if d.dot(fwd) >= 0 else -fwd
        # as CA holds it: the left fist ahead, tip past it; the other way round: the right fist ahead, tip past it
        for label, forward, tip_want, rev in (("as CA holds it", ahead, d, False), ("the other way round", -ahead, -d, True)):
            info = {}
            out, notes = ws.place_props([{"hand_right": hand, "hand_left": left}] * 6, {"be_prop_0": follow["be_prop_0"]},
                                        rules, 20, up, forward, "walk", "made_up", info)
            m = out[0]["be_prop_0"]
            lcm, rcm = ws.line_cm(m, pl), ws.line_cm(m, pr)
            tip_ok = ws._tip(m).dot(tip_want) > 0.99
            if not (lcm < 0.01 and rcm < 0.01 and tip_ok and info["be_prop_0"]["two_handed"]):
                problems.append(f"{label}: fists {rcm:.2f} / {lcm:.2f} cm from the shaft, tip right: {tip_ok}")
            if info["be_prop_0"]["reversed"] != rev or (rev and not notes):
                problems.append(f"{label}: reversed {info['be_prop_0']['reversed']}, notes {notes}")
        far = Matrix.Translation(Vector((0.0, 0.0, -0.5))) @ rest["hand_left"]
        _o, notes = ws.place_props([{"hand_right": hand, "hand_left": far}] * 6, {"be_prop_0": follow["be_prop_0"]},
                                   rules, 20, up, fwd, "walk", "made_up")
        if not any("never reaches" in n for n in notes):
            problems.append(f"a left hand far from the shaft was not reported ({notes})")
    set_key = "pharaoh_spear_shield"
    follow, _n = ws.resolve(prof, set_key, tgt)
    rules = ws.hold_rules(prof, set_key, follow)
    r = rules.get("be_prop_1")
    if not r or not r.get("tip_flip"):
        problems.append("no overhand rule for the spear and shield on this rig")
    else:
        hand = rest["hand_right"]
        pr = hand @ r["fist"]
        tip = ws._tip(hand @ r["base"])
        back = (-fwd * 0.9 - up * 0.4).normalized()            # an overhand thrust: tip back and down
        turn = tip.rotation_difference(back).to_matrix().to_4x4()
        over = Matrix.Translation(pr) @ turn @ Matrix.Translation(-pr) @ hand
        info = {}
        out, notes = ws.place_props([{"hand_right": over}] * 6, {"be_prop_1": follow["be_prop_1"]}, rules, 20, up, fwd,
                                    "attack", "made_up", info)
        t = ws._tip(out[0]["be_prop_1"])
        if not (info["be_prop_1"]["flipped"] and t.dot(fwd) > 0.8 and ws.line_cm(out[0]["be_prop_1"], pr) < 0.01):
            problems.append(f"overhand spear: flipped {info['be_prop_1']['flipped']}, tip forward {t.dot(fwd):+.2f}")
        _o, notes2 = ws.place_props([{"hand_right": hand}] * 6, {"be_prop_1": follow["be_prop_1"]}, rules, 20, up, fwd,
                                    "attack", "made_up")
        if notes2:
            problems.append(f"an ordinary hold was changed: {notes2}")
    log("PASS" if not problems else "FAIL", name, "made-up poses: two-handed spear aimed through both fists (also held the "
        "other way round), a left hand away from it reported, an overhand spear turned toward the blow"
        + (f"; problems: {problems}" if problems else ""))


@check("21 detail levels (per-part switch distances, Check Detail Levels, Smooth Flat Parts)")
def c_detail_levels(name):
    """Added by a separate AI (D11). Your unit's mesh with a helmet (a sphere on the head) and its own weapon (a thin
    rod on be_prop_1), exported as a whole soldier: the model keeps 10/20/30/500 m, the helmet and weapon are cut
    down harder at 10 m (CA's hair and weapons switch at 3/6/14 and 3/5/10 m); the detail check that runs after the
    export passes the whole soldier and writes its picture. Then as parts: the helmet's own model switches at
    CA's hair distances 3/6/14/200 m. Then the unit's mesh shaded flat: the check names it, Smooth Flat Parts (with
    nothing selected) smooths it, and the next export no longer does."""
    if not need(TW_RIG_GLTF):
        return log("SKIP", name, "needs TW_RIG_GLTF")
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    unit = [o for o in tobjs if o.type == "MESH" and o.vertex_groups]
    if not unit:
        return log("SKIP", name, "the glTF has no skinned mesh")
    for o in [o for o in tobjs if o.type == "MESH" and o not in unit]:
        bpy.data.objects.remove(o)
    p.target_armature = tgt
    rm = importlib.import_module(ADDON + ".core.rmv2")
    lc = importlib.import_module(ADDON + ".core.lod_check")
    mat = unit[0].active_material

    def bound(obj, bone):
        if mat is not None:
            obj.data.materials.append(mat)
        if not obj.data.uv_layers:           # a planar projection: one UV per vertex, smooth tangents
            uv = obj.data.uv_layers.new(name="UVMap")
            for lp in obj.data.loops:
                co = obj.data.vertices[lp.vertex_index].co
                uv.data[lp.index].uv = (co.x + 0.5 * co.z, co.y + 0.5 * co.z)
        vg = obj.vertex_groups.new(name=bone)
        vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        obj.parent = tgt
        obj.matrix_parent_inverse = tgt.matrix_world.inverted()
        md = obj.modifiers.new("Armature", "ARMATURE")
        md.object = tgt
        obj.data.shade_smooth()
        return obj
    head = tgt.matrix_world @ tgt.data.bones["head"].head_local
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.13, location=tuple(head + Vector((0, 0, 0.08))))
    helm = bound(bpy.context.active_object, "head")
    helm.name = "check_helm"
    prop_at = tgt.matrix_world @ tgt.data.bones["be_prop_1"].head_local
    seg, rings = 24, 8                         # a rod 0.9 m long, 3 cm thick: 384 triangles
    verts = [(0.015 * math.cos(2 * math.pi * i / seg), 0.015 * math.sin(2 * math.pi * i / seg), 0.9 * k / (rings - 1) - 0.45)
             for k in range(rings) for i in range(seg)]
    faces = [(k * seg + i, k * seg + (i + 1) % seg, (k + 1) * seg + (i + 1) % seg, (k + 1) * seg + i)
             for k in range(rings - 1) for i in range(seg)]
    verts += [(0.0, 0.0, -0.45), (0.0, 0.0, 0.45)]
    bot, top = rings * seg, rings * seg + 1
    faces += [(bot, (i + 1) % seg, i) for i in range(seg)]
    faces += [(top, (rings - 1) * seg + i, (rings - 1) * seg + (i + 1) % seg) for i in range(seg)]
    me = bpy.data.meshes.new("check_weapon_rod")
    me.from_pydata(verts, [], faces)
    weapon = bpy.data.objects.new("check_weapon_rod", me)
    bpy.context.scene.collection.objects.link(weapon)
    weapon.location = tuple(prop_at)
    weapon = bound(weapon, "be_prop_1")
    bpy.context.view_layer.update()
    folder = OUT / "check_detail"
    p.output_dir, p.texture_size, p.standin_kind = str(folder), "512", "CUT"
    tex = folder / "textures"
    problems = []

    def export(stem, mode, objs):
        p.export_name, p.export_part = stem, mode
        select_only(objs, objs[0])
        t = time.time()
        r = bpy.ops.tw_bridge.export_pharaoh_unit()
        if r != {"FINISHED"}:
            problems.append(f"{stem}: export {r}")
        return time.time() - t

    # 1. whole soldier with helmet and weapon
    secs = export("check_lod", "WHOLE", unit + [helm, weapon])
    line = p.detail_check_line
    share = {}
    dists = []
    if (tex / "check_lod.rigid_model_v2").exists():
        m = rm.read((tex / "check_lod.rigid_model_v2").read_bytes())
        dists = [l.distance for l in m.lods]
        for nm in (unit[0].name, helm.name, weapon.name):
            t = [sum(len(x.indices) // 3 for x in l.parts if x.material.name.startswith(nm[:31])) for l in m.lods]
            share[nm] = round(t[1] / max(t[0], 1), 2)
    if dists != [10.0, 20.0, 30.0, 500.0]:
        problems.append(f"whole model distances {dists}")
    if not (share.get(unit[0].name, 0) > 0.45 and share.get(helm.name, 1) < 0.4 and share.get(weapon.name, 1) < 0.25):
        problems.append(f"LOD1 shares {share} (body about 0.55, helmet 0.27, weapon 0.12)")
    kinds = {o.name: importlib.import_module(ADDON + ".core.rmv2_export").part_kind(o) for o in unit + [helm, weapon]}
    if kinds.get(helm.name) != "hair" or kinds.get(weapon.name) != "weapon":
        problems.append(f"kinds {kinds}")
    t = time.time()
    res = lc.run_for_export(bpy.context, tex, "check_lod", "WHOLE", kinds)
    check_secs = time.time() - t
    soldier = next((r for r in res["rows"] if r["whole"]), None)
    keep = [round(x["iou"], 3) for x in soldier["measures"]] if soldier else []
    if res["status"] == "SKIPPED" or soldier is None:
        problems.append(f"check did not run: {res['line']}")
    elif len(keep) != 3 or any(k < w for k, w in zip(keep, lc.WHOLE_MIN)):
        problems.append(f"whole soldier keeps {keep}, wants {lc.WHOLE_MIN}")
    for r in res["rows"]:
        if not r["whole"] and r["kind"] == "body" and not r["flat"] and not r["ok"]:
            problems.append(f"{r['label']}: {[round(x['iou'], 3) for x in r['measures']]}")
    pic = tex / "check_lod_detail_check.png"
    if not pic.exists() or pic.stat().st_size < 10000:
        problems.append("no detail-check picture")
    if not line.startswith("Detail levels:"):
        problems.append(f"report line {line!r}")
    if check_secs > 60:
        problems.append(f"the check took {check_secs:.0f} s")
    # 2. as parts: the helmet's own model at CA's hair distances
    unit[0].tw_part.slot, helm.tw_part.slot = "Body", "Helm"
    export("check_lod_parts", "PARTS", unit + [helm])
    helm_file = tex / "check_lod_parts_helm_1.rigid_model_v2"
    hd = [l.distance for l in rm.read(helm_file.read_bytes()).lods] if helm_file.exists() else []
    if hd != [3.0, 6.0, 14.0, 200.0]:
        problems.append(f"helmet part distances {hd}")
    if "Detail levels:" not in p.detail_check_line or "not checked" in p.detail_check_line:
        problems.append(f"parts check: {p.detail_check_line}")
    unit[0].tw_part.slot = helm.tw_part.slot = "NONE"
    # 3. flat shading named, Smooth Flat Parts, gone
    for o in unit:
        if o.data.has_custom_normals:
            with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o],
                                           selected_editable_objects=[o]):
                bpy.ops.mesh.customdata_custom_splitnormals_clear()
        o.data.shade_flat()
        o.data.update()
    export("check_lod_flat", "WHOLE", unit)
    flat1 = p.detail_check_flat
    if unit[0].name[:31] not in flat1 or "WARN" not in p.detail_check_line:
        problems.append(f"flat shading not named: {p.detail_check_line[:160]}")
    select_only([])
    r = bpy.ops.tw_bridge.smooth_flat_parts()
    export("check_lod_flat", "WHOLE", unit)
    flat2 = p.detail_check_flat
    if r != {"FINISHED"} or flat2:
        problems.append(f"after Smooth Flat Parts {r}: still flat {flat2!r}")
    r2 = bpy.ops.tw_bridge.check_detail_levels()
    if r2 != {"FINISHED"}:
        problems.append(f"Check Detail Levels {r2}")
    log("PASS" if not problems else "FAIL", name,
        f"export {secs:.1f}s, check {check_secs:.1f}s; LOD1 keeps {share} of LOD0; soldier outline "
        f"{' / '.join(f'{k:.1%}' for k in keep)} at 10 / 20 / 30 m; helmet part {hd}; flat named "
        f"{flat1!r}, after Smooth Flat Parts {flat2!r}; {res['status']}"
        + (f"; problems: {problems[:4]}" if problems else ""))


@check("23 charge and multi-blow attacks")
def c_multi_blow(name):
    """Added by a separate AI (v0.7, roadmap D2/D3). Two markers (IMPACT.001, IMPACT) give clips.json two blows with
    IMPACT the main one; an attack that travels forward is also written as <name>_jump.anim with the travel kept (role
    'jump attack') beside the in-place one; Guess Impacts puts IMPACT markers where the export's guess puts the blows
    (on an attack or slash from MIXAMO_CLIPS_DIR if there is one, else on the walk)."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    act.name = "check_blows_attack_TW"
    f0 = int(act.frame_range[0])
    act.pose_markers.new("IMPACT.001").frame = f0 + 5
    act.pose_markers.new("IMPACT").frame = f0 + 15
    select_only([tgt], tgt)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_anim()
    folder = OUT / "anims" / "pharaoh"
    listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
    entry, jump = listed.get("check_blows_attack.anim"), listed.get("check_blows_attack_jump.anim")
    problems = []
    if r != {"FINISHED"} or entry is None:
        return log("FAIL", name, f"export {r}, in clips.json: {entry is not None}")
    if entry.get("impacts") != [0.25, 0.75] or entry.get("main") != 1 or abs(entry.get("impact", -1) - 0.75) > 1e-3 \
            or len(entry.get("impact_roots", [])) != 2:
        problems.append(f"blows {entry.get('impacts')} main {entry.get('main')} impact {entry.get('impact')}")

    def root_end(f):
        clip = ae.read_anim((folder / f).read_bytes())
        a, b = clip["frames"][0][0][0], clip["frames"][-1][0][0]
        return b[2] - a[2], math.hypot(b[0] - a[0], b[2] - a[2])
    fwd = entry.get("returned_m", 0.0)
    travel = "the walk travels under 1 m, no _jump copy expected"
    if fwd >= 1.0:   # the walk, named as an attack, travels: a jumping (charge) attack
        if jump is None or not (folder / "check_blows_attack_jump.anim").exists():
            problems.append("no _jump copy of a travelling attack")
        else:
            jf, _ = root_end("check_blows_attack_jump.anim")
            _, gap = root_end("check_blows_attack.anim")
            if jump.get("role") != "jump attack" or abs(jf - fwd) > 0.02 or abs(jump.get("travel_m", 0) - jf) > 0.01 \
                    or gap > 0.01 or entry.get("role") != "attack" or jump.get("impacts") != [0.25, 0.75]:
                problems.append(f"_jump copy: role {jump.get('role')}, ends {jf:.2f} m forward (source {fwd:.2f}), "
                                f"travel_m {jump.get('travel_m')}; in-place copy ends {gap:.3f} m from its start")
            travel = (f"{jump['file']} keeps the {jf:.2f} m of travel (role '{jump.get('role')}'), "
                      f"{entry['file']} ends {gap * 100:.1f} cm from its start (role '{entry.get('role')}')")
    elif jump is not None:
        problems.append("a _jump copy of an attack that travels under 1 m")
    # Guess Impacts: on an attack from the clips folder if there is one
    clipdir = Path(MIXAMO_CLIPS_DIR) if MIXAMO_CLIPS_DIR else None
    att = next((f for f in sorted(clipdir.iterdir()) if f.suffix.lower() == ".fbx" and ae.role_of(f.stem) == "attack"),
               None) if clipdir and clipdir.is_dir() else None
    on = "the walk"
    if att is not None:
        src2 = arm_of(import_any(att))
        if src2.animation_data and src2.animation_data.action:
            p.source_armature = src2
            bpy.ops.tw_bridge.auto_align()
            bpy.ops.tw_bridge.retarget_anim()
            on = att.stem
    act2 = tgt.animation_data.action
    for m in list(act2.pose_markers):
        act2.pose_markers.remove(m)
    select_only([tgt], tgt)
    g = bpy.ops.tw_bridge.guess_impacts()
    bones, frames, _info = ae.sample_action(bpy.context, tgt, act2)
    prof = importlib.import_module(ADDON + ".core.profile_loader").load_skeleton_profile(BONE_MAP_JSON)
    ks, main = ae.guess_impacts(bones, frames, ae.weapon_bone_for(prof, p.weapon_set))
    f2 = int(act2.frame_range[0])
    marks = sorted((m.frame - f2, m.name) for m in act2.pose_markers)
    want = sorted(int(k + 0.5) for k in ks)
    if g != {"FINISHED"} or [f for f, _n in marks] != want or not marks \
            or dict((n, f) for f, n in marks).get("IMPACT") != int(ks[main] + 0.5):
        problems.append(f"Guess Impacts {g}: markers {marks}, guess {ks} (main {main})")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; markers IMPACT.001 + IMPACT: clips.json blows {entry.get('impacts')} s, main "
        f"{entry.get('main')} (impact {entry.get('impact')} s); {travel}; Guess Impacts on {on}: "
        f"{', '.join(f'{n} at {f / ae.FPS:.2f} s' for f, n in marks)}" + (f"; problems: {problems}" if problems else ""))


@check("24 capes (cape motion on export, Cape or Cloak weights)")
def c_cape(name):
    """Added by a separate AI (v0.7.0, roadmap D5). Exported clips swing the cape (core/cape_motion.py) and turn the
    shoulder pads: a walk loops with no jump, a proxy cape weighted with Cape or Cloak keeps out of the legs at least
    as well as a cape left at bind, a cape the action keys by hand is written as keyed, and the button's weights sum
    to 1 on the cape bones. With CA_ANIMS_DIR: the rule, run on CA's own walk, run and attack (cape reset to bind),
    must come within 16, 13 and 18 degrees of CA's hand-keyed cape (bind scores 15.9, 19.3 and 26.1)."""
    if not need(MIXAMO_FBX):
        return log("SKIP", name, "needs MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    ae = importlib.import_module(ADDON + ".core.anim_export")
    cm = importlib.import_module(ADDON + ".core.cape_motion")
    bind = ae.skeletons()["bind"]
    problems, notes = [], []
    t0 = time.time()

    def filled(clip):
        return [[(t if t is not None else tuple(bind[n][0]), q if q is not None else tuple(bind[n][1]))
                 for (t, q), (n, _p) in zip(fr, clip["bones"])] for fr in clip["frames"]]

    def ang(a, b):
        d = abs(sum(x * y for x, y in zip(a, b))) / max(1e-12, math.sqrt(sum(x * x for x in a) * sum(y * y for y in b)))
        return math.degrees(2 * math.acos(min(1.0, d)))

    # 1. CA's own clips, if the kit has them
    ca = {}
    if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir():
        for k in ("walk", "run", "attack"):
            hit = next(Path(CA_ANIMS_DIR).rglob(f"hu1_sws_{k}_01.anim"), None)
            if hit:
                ca[k] = ae.read_anim(hit.read_bytes())
    limit = {"walk": 16.0, "run": 13.0, "attack": 18.0}
    scored = {}
    for k, clip in ca.items():
        bones, want = clip["bones"], filled(clip)
        idx = {n: i for i, (n, _p) in enumerate(bones)}
        fr = [[(t, tuple(bind[n][1]) if n in cm.CAPE_BONES else q) for (t, q), (n, _p) in zip(f, bones)] for f in want]
        cm.cape_dynamics(bones, fr, bind, role=k)
        Ra, _ = cm.worlds(bones, *cm.arrays(fr))
        Rb, _ = cm.worlds(bones, *cm.arrays(want))
        scored[k] = float(np.mean([cm.qangle(Ra[idx[n]], Rb[idx[n]]).mean() for n in cm.CAPE_BONES]))
        if scored[k] > limit[k]:
            problems.append(f"CA {k}: {scored[k]:.1f} deg from CA's cape (limit {limit[k]:.0f})")
    if scored:
        notes.append("against CA's cape: " + ", ".join(f"{k} {v:.1f} deg" for k, v in scored.items()))
    else:
        notes.append("CA's clips not given (CA_ANIMS_DIR), so not scored against CA's cape")

    # 2. our own walk: exported with and without the rule
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF)) if need(TW_RIG_GLTF) else None
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    if tgt is not None:
        bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    tgt = p.target_armature
    if "cape_0" not in tgt.data.bones:
        return log("SKIP", name, f"{tgt.name} has no cape bones")
    act = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"
    folder.mkdir(parents=True, exist_ok=True)
    info = ae.export_action(bpy.context, tgt, act, folder / "check_cape_walk.anim")
    ae.export_action(bpy.context, tgt, act, folder / "check_cape_walk_bind.anim", cloth=False)
    walk = ae.read_anim((folder / "check_cape_walk.anim").read_bytes())
    walk_bind = ae.read_anim((folder / "check_cape_walk_bind.anim").read_bytes())
    names = [n for n, _p in walk["bones"]]
    wf = filled(walk)
    swing = max(ang(f[names.index(n)][1], bind[n][1]) for f in wf for n in cm.CAPE_BONES)
    pads = max(ang(f[names.index(n)][1], bind[n][1]) for f in wf for n in cm.PAD_BONES)
    if swing < 2.0:
        problems.append(f"the walk turns the cape only {swing:.1f} deg")
    if pads < 1.0:
        problems.append(f"the walk turns the shoulder pads only {pads:.1f} deg")
    steps = [max(ang(wf[k][names.index(n)][1], wf[k + 1][names.index(n)][1]) for n in cm.CAPE_BONES)
             for k in range(len(wf) - 1)]
    loop_jump = steps[-1] if steps else 0.0     # last frame -> first frame (the last frame is the first again)
    first_last = max(ang(wf[0][names.index(n)][1], wf[-1][names.index(n)][1]) for n in cm.CAPE_BONES)
    seam = (info.get("cape") or {}).get("seam", 99.0)
    if first_last > 1.0 or seam > 1.0 or loop_jump > 1.5 * max(steps[:-1] or [0.0]) + 1.0:
        problems.append(f"jump at the loop: first/last frames {first_last:.2f} deg apart, next pass starts {seam:.2f} "
                        f"deg off, last step {loop_jump:.1f} deg")
    notes.append(f"walk: cape swings up to {swing:.0f} deg, pads {pads:.0f} deg; loop: first = last within "
                 f"{first_last:.2f} deg, next pass starts {seam:.2f} deg off, step into the loop {loop_jump:.1f} deg "
                 f"(largest other step {max(steps[:-1] or [0.0]):.1f})")

    # 3. a proxy cape built here, weighted with the Cape or Cloak button
    B = tgt.data.bones
    H = {n: B[n].head_local.copy() for n in ("cape_0", "cape_1", "cape_middle_0", "cape_middle_1")}
    zs = [H["cape_0"].z, H["cape_1"].z, H["cape_middle_0"].z, H["cape_middle_1"].z, H["cape_middle_1"].z - 0.30]
    ys = [H["cape_0"].y, H["cape_1"].y, H["cape_middle_0"].y, H["cape_middle_1"].y, H["cape_middle_1"].y + 0.04]
    half = [0.12, 0.17, 0.19, 0.245, 0.26]
    verts, faces, nr, ncol = [], [], 17, 7
    for c in range(ncol):
        for r in range(nr):
            u = r / (nr - 1) * 4
            k = min(3, int(u))
            w = u - k
            z = zs[k] + (zs[k + 1] - zs[k]) * w
            y = ys[k] + (ys[k + 1] - ys[k]) * w + 0.03            # 3 cm behind the cape bones' line
            hw = half[k] + (half[k + 1] - half[k]) * w
            verts.append(tgt.matrix_world @ Vector(((c / (ncol - 1) * 2 - 1) * hw, y, z)))
    for c in range(ncol - 1):
        for r in range(nr - 1):
            i = c * nr + r
            faces.append((i, i + 1, i + 1 + nr, i + nr))
    me = bpy.data.meshes.new("check_proxy_cape")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    cape = bpy.data.objects.new("check_proxy_cape", me)
    bpy.context.scene.collection.objects.link(cape)
    bpy.context.view_layer.update()
    select_only([cape], cape)
    r_w = bpy.ops.tw_bridge.cape_weights(part="CAPE")
    rig_names = {b.name for b in B}
    gname = {g.index: g.name for g in cape.vertex_groups}
    worst_sum, worst_cape = 0.0, 1.0
    for v in cape.data.vertices:
        ws = [(gname[g.group], g.weight) for g in v.groups if gname[g.group] in rig_names]
        worst_sum = max(worst_sum, abs(sum(x for _n, x in ws) - 1.0))
        worst_cape = min(worst_cape, sum(x for n, x in ws if n in cm.CAPE_BONES))
    if r_w != {"FINISHED"} or worst_sum > 1e-3 or worst_cape < 0.5:
        problems.append(f"Cape or Cloak: {r_w}, weight sums off by up to {worst_sum:.3f}, least on the cape bones {worst_cape:.2f}")
    # ... and a shoulder pad (a small box over the left shoulder) with the Shoulder Pads button
    j = tgt.matrix_world @ B["upperarm_left"].head_local
    me2 = bpy.data.meshes.new("check_pad")
    me2.from_pydata([tuple(j + Vector((dx, dy, 0.04 + dz))) for dx in (-0.06, 0.06) for dy in (-0.06, 0.06)
                     for dz in (0.0, 0.04)], [], [])
    pad = bpy.data.objects.new("check_pad", me2)
    bpy.context.scene.collection.objects.link(pad)
    bpy.context.view_layer.update()
    select_only([pad], pad)
    r_p = bpy.ops.tw_bridge.cape_weights(part="PADS")
    g = pad.vertex_groups.get("shoulder_pad_left")
    pad_w = min((g.weight(v.index) if g else 0.0) for v in pad.data.vertices) if g else 0.0
    if r_p != {"FINISHED"} or pad_w < 0.99:
        problems.append(f"Shoulder Pads: {r_p}, least weight on shoulder_pad_left {pad_w:.2f}")
    notes.append(f"Cape or Cloak: {len(verts)} proxy vertices, weights sum to 1 (within {worst_sum:.4f}), at least "
                 f"{worst_cape:.2f} on the cape bones; Shoulder Pads: {pad_w:.2f} on shoulder_pad_left")

    # the proxy against the legs (thigh, shin and foot capsules, from the posed rig's bone heads), frame by frame
    legs = [(a.format(s=s), b.format(s=s), r) for s in ("left", "right") for a, b, r in
            (("upperleg_{s}", "lowerleg_{s}", 0.08), ("lowerleg_{s}", "foot_{s}", 0.06), ("foot_{s}", "toe_{s}_0", 0.05))]

    def seg_d(x, a, b):
        ab = b - a
        t = max(0.0, min(1.0, (x - a).dot(ab) / max(ab.dot(ab), 1e-12)))
        return (x - (a + ab * t)).length

    def heads():
        return {n: tgt.matrix_world @ tgt.pose.bones[n].head for a, b, _r in legs for n in (a, b)}

    def cape_points():
        ev = cape.evaluated_get(bpy.context.evaluated_depsgraph_get())
        m = ev.to_mesh()
        pts = [cape.matrix_world @ v.co for v in m.vertices]
        ev.to_mesh_clear()
        return pts

    saved = tgt.animation_data.action
    tgt.animation_data.action = None
    for pb in tgt.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()
    hp, cp = heads(), cape_points()
    radius = [min(r, min(seg_d(x, hp[a], hp[b]) for x in cp) - 0.005) for a, b, r in legs]   # what the rest pose clears

    def inside(clip, label):
        act2 = ae.apply_clip(bpy.context, tgt, clip, f"check_cape_{label}")
        counts = []
        for f in range(len(clip["frames"])):
            bpy.context.scene.frame_set(f + 1)
            hp, cp = heads(), cape_points()
            counts.append(sum(1 for x in cp if any(seg_d(x, hp[a], hp[b]) < r for (a, b, _r0), r in zip(legs, radius))))
        tgt.animation_data.action = None
        bpy.data.actions.remove(act2)
        return sum(counts) / max(1, len(counts)), max(counts or [0])

    runs = [("our walk", walk, walk_bind)]
    if "run" in ca:     # CA's run, its cape put back to bind, and the same with the rule: the heel that kicks up behind
        rb = dict(ca["run"])
        rb["frames"] = [[(t, tuple(bind[n][1]) if n in cm.CAPE_BONES or n in cm.PAD_BONES else q)
                         for (t, q), (n, _p) in zip(f, rb["bones"])] for f in filled(ca["run"])]
        rr = dict(rb)
        rr["frames"] = [list(f) for f in rb["frames"]]
        cm.cape_dynamics(rr["bones"], rr["frames"], bind, role="run")
        runs.append(("CA's run", rr, rb))
    for label, with_rule, at_bind in runs:
        m1, x1 = inside(with_rule, "rule")
        m0, x0 = inside(at_bind, "bind")
        notes.append(f"{label}: proxy vertices inside the legs per frame {m1:.1f} (max {x1}), cape at bind {m0:.1f} (max {x0})")
        if m1 > m0 + 0.5 or x1 > max(x0, 2):
            problems.append(f"{label}: the cape goes into the legs more than at bind ({m1:.1f} vs {m0:.1f})")
    tgt.animation_data.action = saved

    # 4. a cape keyed by hand is written as keyed (its children still swing from it)
    pb = tgt.pose.bones["cape_0"]
    pb.rotation_mode = "QUATERNION"
    f0 = int(act.frame_range[0])
    bpy.context.scene.frame_set(f0)
    pb.rotation_quaternion = (0.985, 0.0, 0.0, 0.174)     # 20 degrees
    pb.keyframe_insert("rotation_quaternion", frame=f0)
    ae.export_action(bpy.context, tgt, act, folder / "check_cape_keyed.anim")
    ae.export_action(bpy.context, tgt, act, folder / "check_cape_keyed_bind.anim", cloth=False)
    k1 = filled(ae.read_anim((folder / "check_cape_keyed.anim").read_bytes()))
    k0 = filled(ae.read_anim((folder / "check_cape_keyed_bind.anim").read_bytes()))
    i0, i1 = names.index("cape_0"), names.index("cape_1")
    kept = max(ang(a[i0][1], b[i0][1]) for a, b in zip(k1, k0))
    child = max(ang(a[i1][1], b[i1][1]) for a, b in zip(k1, k0))
    if kept > 0.01 or child < 0.5:
        problems.append(f"hand-keyed cape_0 moved {kept:.3f} deg (cape_1 under it swings {child:.1f} deg)")
    notes.append(f"hand-keyed cape_0 written as keyed (within {kept:.3f} deg), cape_1 under it still swings")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


@check("25 library folder")
def c_library(name):
    """Added by a separate AI (roadmap A3, builder ux). With Save in Library on (the add-on's default), Export Pharaoh
    Animation writes into library/<clip set>/ (empty Clip Set Name: my_clips), Export Pharaoh Unit as parts into
    library/<Export Name>/, Batch Retarget's .anim files into library/<Mixamo clips folder's name>/, and each records
    the library in <Unit Editor Folder>/out/library.json for the unit editor. Off, the old folders are used. Uses the
    built-in rig; a stand-in phar_scan folder in OUTPUT_DIR (your own Unit Editor Folder setting is put back after)."""
    import shutil
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    lib_ui = importlib.import_module(ADDON + ".library_ui")
    rig = importlib.import_module(ADDON + ".core.tw_rig")
    p = fresh()
    prefs = lib_ui.prefs()
    if prefs is None:
        return log("FAIL", name, "the add-on has no preferences (Unit Editor Folder, Library Folder)")
    folder = OUT / "library_check"
    shutil.rmtree(folder, ignore_errors=True)
    fake = folder / "phar_scan"
    fake.mkdir(parents=True)
    (fake / "editor.py").write_text("# stand-in for the unit editor's folder (check 25)\n")
    old = (prefs.phar_scan_folder, prefs.library_folder)
    problems, seen = [], []
    t0 = time.time()
    try:
        prefs.phar_scan_folder, prefs.library_folder = str(fake), ""
        out = folder / "output"
        lib = out / "library"
        p.output_dir, p.export_name, p.texture_size = str(out), "check_lib_unit", "512"
        if p.save_to_library is not False:
            problems.append("fresh() did not switch the library off")
        p.save_to_library = True
        arm = rig.build_rig(bpy.context)
        p.target_armature = arm
        # 1. a clip: two keys on spine_0, exported with an empty Clip Set Name
        select_only([arm], arm)
        bpy.ops.object.mode_set(mode="POSE")
        pb = arm.pose.bones["spine_0"]
        pb.rotation_mode = "XYZ"
        for f, z in ((1, 0.0), (11, 0.3)):
            pb.rotation_euler = (0.0, 0.0, z)
            pb.keyframe_insert("rotation_euler", frame=f)
        bpy.ops.object.mode_set(mode="OBJECT")
        arm.animation_data.action.name = "check_lib_walk_TW"
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        clips = lib / "my_clips"
        listed = json.loads((clips / "clips.json").read_text()).get("clips", []) if (clips / "clips.json").exists() else []
        if r != {"FINISHED"} or not (clips / "check_lib_walk.anim").exists() or "check_lib_walk.anim" not in [c.get("file") for c in listed]:
            problems.append(f"Export Pharaoh Animation {r}: library/my_clips holds {sorted(x.name for x in clips.glob('*'))}")
        else:
            seen.append("library/my_clips/check_lib_walk.anim + clips.json")
        # 2. a unit as parts: a cube on spine_0, Body version 1
        bpy.ops.mesh.primitive_cube_add(size=0.3, location=(0.0, 0.0, 1.0))
        cube = bpy.context.active_object
        cube.name = "check_lib_body"
        mat = bpy.data.materials.new("check_lib_mat")
        mat.use_nodes = True
        mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.6, 0.4, 0.2, 1.0)
        cube.data.materials.append(mat)
        vg = cube.vertex_groups.new(name=pb.name)
        vg.add(list(range(len(cube.data.vertices))), 1.0, "REPLACE")
        mod = cube.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        cube.parent = arm
        cube.tw_part.slot, cube.tw_part.version = "Body", "1"
        p.export_part = "PARTS"
        select_only([cube], cube)
        r = bpy.ops.tw_bridge.export_pharaoh_unit()
        unit = lib / "check_lib_unit"
        man = unit / "check_lib_unit_parts.json"
        models = json.loads(man.read_text()).get("models", []) if man.exists() else []
        if r != {"FINISHED"} or not models or not all((unit / m["file"]).exists() for m in models) \
                or not all((unit / f"check_lib_unit_{k}.dds").exists() for k in ("diffuse", "specular", "normal", "mask")):
            problems.append(f"Export Pharaoh Unit (parts) {r}: library/check_lib_unit holds {sorted(x.name for x in unit.glob('*'))}")
        else:
            seen.append(f"library/check_lib_unit: {len(models)} part model(s), parts list, 4 textures")
        # 3. Batch Retarget: its .anim files go to library/<the clips folder's name>
        clipdir = Path(MIXAMO_CLIPS_DIR) if MIXAMO_CLIPS_DIR else None
        fbx = sorted((f for f in clipdir.iterdir() if f.suffix.lower() == ".fbx"), key=lambda f: f.stat().st_size)[:1] \
            if clipdir and clipdir.is_dir() else []
        if fbx:
            one = folder / "check_set"
            one.mkdir()
            shutil.copy(fbx[0], one / fbx[0].name)
            p.batch_input_dir, p.batch_write_anims, p.batch_include_mesh = str(one), True, False
            select_only([arm], arm)
            r = bpy.ops.tw_bridge.batch_retarget()
            bset = lib / "check_set"
            got = json.loads((bset / "clips.json").read_text()).get("clips", []) if (bset / "clips.json").exists() else []
            if r != {"FINISHED"} or not got or not all((bset / c["file"]).exists() for c in got):
                problems.append(f"Batch Retarget {r}: library/check_set holds {sorted(x.name for x in bset.glob('*'))}")
            else:
                seen.append(f"Batch Retarget: library/check_set with {len(got)} clip(s)")
        else:
            seen.append("Batch Retarget not tried (needs MIXAMO_CLIPS_DIR)")
        # 4. the note for the unit editor
        note = fake / "out" / "library.json"
        j = json.loads(note.read_text()) if note.exists() else {}
        if j.get("library") != str(lib) or j.get("known", [None])[0] != str(lib):
            problems.append(f"library.json: {j}")
        else:
            seen.append("phar_scan/out/library.json names the library")
        # 5. Save in Library off: the old places
        p.save_to_library = False
        select_only([cube], cube)
        r1 = bpy.ops.tw_bridge.export_pharaoh_textures()
        select_only([arm], arm)
        r2 = bpy.ops.tw_bridge.export_pharaoh_anim()
        if r1 != {"FINISHED"} or r2 != {"FINISHED"} or not (out / "textures" / "check_lib_unit_parts.json").exists() \
                or not (out / "anims" / "pharaoh" / "check_lib_walk.anim").exists():
            problems.append(f"Save in Library off: textures {r1}, animation {r2}, output holds {sorted(x.name for x in out.glob('*'))}")
        else:
            seen.append("off: textures/ and anims/pharaoh/ as before")
    finally:
        prefs.phar_scan_folder, prefs.library_folder = old
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(seen)
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 26 (added by a separate AI, A4/A7)
@check("26 clip checks for the unit editor")
def c_clip_checks(name):
    """Added by a separate AI (roadmap A7). The numbers the unit editor warns from before a build: an exported clip's
    clips.json entry carries "checks" (kilt; shield when the left hand holds a weapon bone), the kilt rule leaves no
    leg inside the back panel, a made-up pose with the right hand pushed through the shield and the kilt panel turned
    into the legs is caught (and a shield held clear of the body is not), and unit_checks.json keeps the detail-level
    check and the look report beside the parts (merged, not overwritten)."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    ae = importlib.import_module(ADDON + ".core.anim_export")
    cc = importlib.import_module(ADDON + ".core.clip_checks")
    ur = importlib.import_module(ADDON + ".core.unit_report")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    act.name = "check_clipchecks_walk_TW"
    select_only([tgt], tgt)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_anim()
    folder = OUT / "anims" / "pharaoh"
    entry = next((c for c in json.loads((folder / "clips.json").read_text())["clips"]
                  if c["file"] == "check_clipchecks_walk.anim"), None)
    problems = []
    if r != {"FINISHED"} or entry is None:
        return log("FAIL", name, f"export {r}, in clips.json: {entry is not None}")
    chk = entry.get("checks") or {}
    if "kilt" not in chk:
        problems.append(f"clips.json checks {sorted(chk)}, no kilt")
    elif chk["kilt"]["worst_cm"] > 2.0:
        problems.append(f"the kilt rule left a leg {chk['kilt']['worst_cm']} cm inside the kilt")
    clip = ae.read_anim((folder / "check_clipchecks_walk.anim").read_bytes())
    bones = clip["bones"]
    names = [n for n, _p in bones]
    bind = ae.skeletons()["bind"]
    pose = [tuple(bind[n]) if n in bind else ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)) for n in names]
    RW, PW = cc._arrays(bones, [pose])
    hand_r = PW[names.index("hand_right")][0]
    left = PW[names.index("hand_left")][0]
    root = PW[names.index("animroot")][0]

    def with_shield(at):   # be_prop_2 (a child of animroot) at a world point, square to the world
        fr = list(pose)
        fr[names.index("be_prop_2")] = (tuple(float(x) for x in (at - root)), (0.0, 0.0, 0.0, 1.0))
        return [fr, fr]
    hit = cc.shield(bones, with_shield(hand_r), "be_prop_2")
    clear = cc.shield(bones, with_shield(left + (left - PW[names.index("spine_2")][0]) * 3.0), "be_prop_2")
    if not hit or hit["frames"] != 2 or not any("right" in x for x in hit["parts"]):
        problems.append(f"right hand pushed through the shield: {hit}")
    if not clear or clear["frames"] != 0:
        problems.append(f"shield held away from the body: {clear}")
    held = [list(f) for f in clip["frames"]]   # a weapon bone kept at the left hand is found as the held shield
    for f in range(len(held)):
        w_r, w_p = cc._arrays(bones, [held[f]])
        off = cc._qrot(w_r[names.index("hand_left")][0], np.array([0.0, 0.05, 0.0]))
        held[f][names.index("be_prop_3")] = (tuple(float(x) for x in w_p[names.index("hand_left")][0] + off
                                                   - w_p[names.index("animroot")][0]), (0.0, 0.0, 0.0, 1.0))
    found = cc.held_left(bones, held)
    kilt_in = list(pose)
    i0 = names.index("skirt_back_0")
    q = bind["skirt_back_0"][1]
    turn = (0.0, 0.0, math.sin(math.radians(35)), math.cos(math.radians(35)))   # +z: into the legs (the rule turns -z)
    x1, y1, z1, w1 = q
    x2, y2, z2, w2 = turn
    kilt_in[i0] = (tuple(bind["skirt_back_0"][0]), (w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                                                    w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2))
    k_in, k_bind = cc.kilt(bones, [kilt_in]), cc.kilt(bones, [pose])
    if not k_in or k_in["frames"] != 1 or k_in["worst_cm"] < 2.0:
        problems.append(f"kilt panel turned into the legs: {k_in}")
    # unit_checks.json: merged per key
    uf = OUT / "check26_art"
    ur.save(uf, "detail", ur.detail_entry({"status": "WARN", "line": "Detail levels: WARN: test", "warnings": ["test"]}))
    ur.save(uf, "look", ur.look_entry([{"object": "body", "material": "m", "flags": ["diffuse brighter than CA's: test"]},
                                       {"object": "helm", "material": "h", "flags": []}]))
    rep = json.loads((uf / ur.NAME).read_text())
    if rep.get("detail", {}).get("status") != "WARN" or len(rep.get("look", {}).get("flagged", [])) != 1 \
            or rep.get("look", {}).get("measured") != 2:
        problems.append(f"unit_checks.json {rep}")
    from_export = OUT / "textures" / ur.NAME     # written by check 21's Export Pharaoh Unit, if it ran
    exp = json.loads(from_export.read_text()).get("detail", {}).get("status") if from_export.exists() else None
    if found != "be_prop_3":
        problems.append(f"held weapon bone found: {found}")
    sh = chk.get("shield")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; exported walk: kilt {chk.get('kilt')}, shield "
        + (f"{sh['frames']} frames, {sh['worst_cm']} cm ({sh['bone']})" if sh else "none held")
        + f"; right hand through a shield: {hit['frames'] if hit else '?'} frames, {hit['worst_cm'] if hit else '?'} cm "
        f"({', '.join(hit['parts'][:2]) if hit else ''}); shield held clear: {clear['frames'] if clear else '?'} frames; "
        f"kilt turned into the legs: {k_in['worst_cm'] if k_in else '?'} cm (at bind {k_bind['worst_cm'] if k_bind else '?'} cm); "
        f"held bone {found}; unit_checks.json merged" + (f"; Export Pharaoh Unit wrote detail {exp}" if exp else
                                                         "; (no Export Pharaoh Unit in this run)")
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 28 (added by a separate AI, presets)
def _bad_downloads(folder, good_dir):
    """Mixamo downloads with wrong settings, made from good ones with Blender's FBX exporter: (file, words the fix must
    say). 60 fps; an attack with keyframe reduction (sparse keys); a walk made In Place; a character without skin;
    Collada; a text (ASCII) FBX."""
    folder.mkdir(parents=True, exist_ok=True)
    good = sorted(f for f in Path(good_dir).iterdir() if f.suffix.lower() == ".fbx")
    walk = next((f for f in good if "walk" in f.stem.lower()), None)
    attack = next((f for f in good if any(w in f.stem.lower() for w in ("slash", "attack"))), None)
    want = []

    def export(src_file, name, fps=None, simplify=0.0, in_place=False, skinless=False):
        bpy.ops.wm.read_homefile(use_empty=True)
        objs = import_any(src_file)
        arm = arm_of(objs)
        if in_place:   # Mixamo's In Place: the hips keep their height but not their travel
            act = arm.animation_data.action
            fcs = list(getattr(act, "fcurves", None) or [])
            for layer in getattr(act, "layers", []):
                for strip in layer.strips:
                    for bag in getattr(strip, "channelbags", []):
                        fcs += list(bag.fcurves)
            for fc in fcs:
                if fc.data_path.endswith("location") and "Hips" in fc.data_path and fc.array_index in (0, 2):
                    for k in fc.keyframe_points:
                        k.co[1] = fc.keyframe_points[0].co[1]
                        k.handle_left[1] = k.handle_right[1] = k.co[1]
        if fps:
            bpy.context.scene.render.fps = fps
        keep = [arm] + ([] if skinless else [o for o in objs if o.type == "MESH"])
        select_only(keep, arm)
        bpy.ops.export_scene.fbx(filepath=str(folder / name), use_selection=True, object_types={"ARMATURE", "MESH"},
                                 add_leaf_bones=False, bake_anim=not skinless, bake_anim_use_all_actions=False,
                                 bake_anim_use_nla_strips=False, bake_anim_simplify_factor=simplify)
    if walk is not None:
        export(walk, "sword and shield walk 60.fbx", fps=60)
        want.append(("sword and shield walk 60.fbx", "30"))
        export(walk, "sword and shield walk in place.fbx", in_place=True)
        want.append(("sword and shield walk in place.fbx", "In Place off"))
    if attack is not None:
        export(attack, "sword and shield slash reduced.fbx", simplify=40.0)
        want.append(("sword and shield slash reduced.fbx", "Keyframe Reduction: none"))
    if MIXAMO_FBX and Path(MIXAMO_FBX).exists():
        export(MIXAMO_FBX, "Y Bot.fbx", skinless=True)
        want.append(("Y Bot.fbx", "With Skin"))
    (folder / "sword and shield kick.dae").write_text("<COLLADA/>")
    want.append(("sword and shield kick.dae", "FBX Binary"))
    (folder / "sword and shield idle text.fbx").write_text("; FBX 7.4.0 project file\n")
    want.append(("sword and shield idle text.fbx", "FBX Binary"))
    return want


@check("28 weapon types, Mixamo shopping list, one button per job")
def c_presets(name):
    """Added by a separate AI (presets, roadmap A8, A9, A6). The weapon type sets panel 1's Weapon, the role words and
    clips.json's 'unit_preset'; the shopping list ticks MIXAMO_CLIPS_DIR's clips; downloads with wrong settings (made
    here from good ones) are each caught with their fix and good ones pass; Make Animations from Folder works from an
    empty scene; Make Unit from Model makes the unit from the Mixamo character; the one popup asks only when needed."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    if not need(MIXAMO_CLIPS_DIR):
        return log("SKIP", name, "needs MIXAMO_CLIPS_DIR")
    import shutil
    pre = importlib.import_module(ADDON + ".core.presets")
    mc = importlib.import_module(ADDON + ".core.mixamo_check")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    ob = importlib.import_module(ADDON + ".one_button")
    pl = importlib.import_module(ADDON + ".core.profile_loader")
    problems = []
    t0 = time.time()
    # A8: every weapon type points at a real weapon set; choosing one sets panel 1's Weapon and the role words
    p = fresh()
    sets = pl.load_skeleton_profile(BONE_MAP_JSON).get("weapon_sets", {})
    for key, entry in pre.PRESETS.items():
        if entry["weapon_set"] not in sets:
            problems.append(f"{key}: no weapon set {entry['weapon_set']}")
        p.unit_preset = key
        if p.weapon_set != entry["weapon_set"] or not p.unit_preset_chosen:
            problems.append(f"{key}: Weapon is {p.weapon_set}")
    p.unit_preset = "AXE"
    if ae.role_of("axe chop 2") != "attack" or ob.use_preset(p) != "AXE":
        problems.append(f"AXE: 'axe chop 2' read as '{ae.role_of('axe chop 2')}'")
    p.weapon_set = "pharaoh_two_handed_spear"   # changed by hand in panel 1: the clips are made for that type
    if ob.use_preset(p) != "TWO_HANDED_SPEAR" or ae.PRESET["clips"]["key"] != "TWO_HANDED_SPEAR":
        problems.append(f"a hand-set Weapon is not followed ({ob.use_preset(p)})")
    p.unit_preset = "SWORD_SHIELD"
    if ae.role_of("axe chop 2") != "":
        problems.append("the axe's role words stayed after switching to sword and shield")
    # A9: the shopping list, ticked from the clips folder
    rows = pre.checklist(MIXAMO_CLIPS_DIR, "SWORD_SHIELD", ae.role_of)
    have = {r["role"] for r in rows if r["have"]}
    files = [f for f in Path(MIXAMO_CLIPS_DIR).iterdir() if f.suffix.lower() in pre.CLIP_EXTS]
    roles_in = {ae.role_of(f.stem) for f in files} - {""}
    if not roles_in <= have | {"jump attack"}:
        problems.append(f"shopping list: clips of roles {sorted(roles_in)} but ticked {sorted(have)}")
    ticked = sum(1 for r in rows if r["have"])
    # A9: downloads with wrong settings
    bad_dir = OUT / "presets_bad_downloads"
    shutil.rmtree(bad_dir, ignore_errors=True)
    want = _bad_downloads(bad_dir, MIXAMO_CLIPS_DIR)
    bpy.ops.wm.read_homefile(use_empty=True)
    found = {r["file"]: r for r in mc.check_folder(bpy.context, bad_dir)}
    caught = 0
    for f, words in want:
        r = found.get(f)
        if r is None or not r["fix"] or not any(words in n for n in r["notes"]):
            problems.append(f"{f}: not caught ({r['notes'] if r else 'not checked'})")
        else:
            caught += 1
    good = {r["file"]: r for r in mc.check_folder(bpy.context, MIXAMO_CLIPS_DIR)}
    wrongly = [f for f, r in good.items() if r["fix"]]
    if wrongly:
        problems.append(f"good downloads flagged: {[good[f]['notes'] for f in wrongly]}")
    # A6: Make Animations from Folder, from an empty scene (with the skinless character in the folder: left out)
    clips = OUT / "presets_clips"
    shutil.rmtree(clips, ignore_errors=True)
    shutil.copytree(MIXAMO_CLIPS_DIR, clips)
    if (bad_dir / "Y Bot.fbx").exists():
        shutil.copy(bad_dir / "Y Bot.fbx", clips / "Y Bot.fbx")
    p = fresh()
    p.output_dir = str(OUT / "presets_out")
    shutil.rmtree(OUT / "presets_out", ignore_errors=True)
    asks0 = ob.animation_questions(p)
    p.batch_input_dir = str(clips)
    asks1 = ob.animation_questions(p)
    if asks0 != ["folder", "weapon"] or asks1 != ["weapon"]:
        problems.append(f"popup asks {asks0} with nothing set, {asks1} with sword-and-shield clips")
    ta = time.time()
    r = bpy.ops.tw_bridge.make_animations(weapon="AXE")
    ta = time.time() - ta
    cj = OUT / "presets_out" / "anims" / "pharaoh" / "clips.json"
    data = json.loads(cj.read_text()) if cj.exists() else {}
    listed = {c["file"]: c for c in data.get("clips", [])}
    up = data.get("unit_preset") or {}
    if r != {"FINISHED"} or p.target_armature is None or up.get("key") != "AXE" \
            or up.get("copy_from", {}).get("table") != "hu1_basic_axe_and_shield" or p.weapon_set != "pharaoh_one_hand_axe":
        problems.append(f"Make Animations {r}: rig {p.target_armature}, unit_preset {up.get('key')}, Weapon {p.weapon_set}")
    want_anims = [ae.safe(f.stem) + ".anim" for f in files]
    missing = [a for a in want_anims if a not in listed]
    if missing or "y_bot.anim" in listed:
        problems.append(f"clips.json lacks {missing}" + (" and has the character" if "y_bot.anim" in listed else ""))
    attacks = [c for c in listed.values() if c.get("role") == "attack"]
    if roles_in & {"attack"} and not all(c.get("impacts") for c in attacks):
        problems.append("an attack without a guessed blow")
    summary = p.one_button_summary
    if "Left out Y Bot.fbx" not in summary and (bad_dir / "Y Bot.fbx").exists():
        problems.append("the summary doesn't say the character was left out")
    gone = pre.missing_roles("AXE", roles_in)
    if gone and f"Missing for a full unit: {', '.join(gone)}" not in summary:
        problems.append(f"the summary doesn't list the missing {gone}")
    p.batch_input_dir = str(clips)
    if ob.animation_questions(p):
        problems.append("asks again after the weapon type was chosen")
    # A6: Make Unit from Model
    unit = "not run (needs MIXAMO_FBX with a skinned mesh)"
    if need(MIXAMO_FBX):
        p = fresh()
        p.output_dir, p.texture_size, p.export_name = str(OUT / "presets_unit"), "512", "presets_unit"
        objs = import_any(MIXAMO_FBX)
        arm = arm_of(objs)
        if any(o.type == "MESH" for o in objs):
            select_only([arm], arm)
            tu = time.time()
            r = bpy.ops.tw_bridge.make_unit()
            tu = time.time() - tu
            model = OUT / "presets_unit" / "textures" / "presets_unit.rigid_model_v2"
            meshes = [o for o in objs if o.type == "MESH"]
            on_rig = all(m.type == "ARMATURE" and m.object is p.target_armature for o in meshes for m in o.modifiers
                         if m.type == "ARMATURE")
            first = p.one_button_summary.splitlines()[0] if p.one_button_summary else ""
            if r != {"FINISHED"} or not model.exists() or not on_rig or not first.startswith("Exported the whole soldier"):
                problems.append(f"Make Unit {r}: model {model.exists()}, on the game rig {on_rig}, summary '{first}'")
            unit = f"Make Unit from Model {tu:.1f}s: {first[:80]}..."
            # when it stops or asks
            extra = bpy.data.objects.new("ca_body_ref", bpy.data.meshes.new("ca_body_ref"))
            bpy.context.scene.collection.objects.link(extra)
            extra.data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
            extra["tw_ca_reference"] = True
            bpy.context.view_layer.update()
            select_only(meshes)
            if not ob.plan_unit(bpy.context, p)["ask"]:
                problems.append("doesn't ask whole-or-armour with CA's parts in the scene")
            meshes[0].tw_part.slot = "Body"
            if "TW Slot" not in ob.plan_unit(bpy.context, p)["stop"]:
                problems.append("doesn't stop on half-tagged parts")
    bpy.ops.wm.read_homefile(use_empty=True)
    skel = bpy.data.objects.new("Y Bot", bpy.data.armatures.new("Y Bot"))
    bpy.context.scene.collection.objects.link(skel)
    bpy.context.view_layer.update()   # Blender 5.3: a new object is selectable only after this
    select_only([skel], skel)
    stop = ob.plan_unit(bpy.context, bpy.context.scene.tw_bridge)["stop"]
    if "With Skin" not in stop:
        problems.append(f"a character without skin isn't caught ({stop})")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; {len(pre.PRESETS)} weapon types set their weapon sets; shopping list ticks {ticked} of "
        f"{len(rows)} for {len(files)} clip(s); {caught} of {len(want)} bad downloads caught, {len(good)} good ones pass; "
        f"Make Animations from Folder {ta:.1f}s: {len(listed)} clip(s), made for {up.get('label')} (copy "
        f"{up.get('copy_from', {}).get('unit')}); {unit}" + (f"; problems: {problems}" if problems else ""))


@check("27 bows, slings and javelins")
def c_missile(name):
    """Added by a separate AI (roadmap D6, missile units, part P1). (a) Mark Release Here on your clip named as a fire
    clip, baked with the Bow set: clips.json gets role 'fire', the marked release, missile 'bow', the bow hand and its
    place against the root, which matches the written .anim and Blender's own pose of the hands; the bow and the arrow
    sit at their measured grips in the written clip. (b) No marker: the guessed release, and Guess Release puts the
    marker there. (c) An aim clip gets role 'aim'; a fire clip that walks gets no role. (d) With CA_ANIMS_DIR: the guess
    on CA's bow and sling fire clips lands within 0.05 s of CA's FIRE_POS, and CA's bow and javelin clips through the
    Bow and Javelin + Shield grips give back CA's bow, arrow and javelin bones (within 0.5 cm / 1 deg, javelin 2 cm /
    6 deg: CA's own spread is 1.4 cm / 5 deg)."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    ms = importlib.import_module(ADDON + ".core.missile")
    ws = importlib.import_module(ADDON + ".core.weapon_sets")
    prof = importlib.import_module(ADDON + ".core.profile_loader").load_skeleton_profile(BONE_MAP_JSON)
    p = fresh()
    p.weapon_set = "pharaoh_bow"
    p.in_place_anim = True
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    act.name = "check_missile_fire_TW"
    f0 = int(act.frame_range[0])
    folder = OUT / "anims" / "pharaoh"
    problems = []
    t0 = time.time()

    def export(clip_name):
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        return r, listed.get(clip_name + ".anim")

    def game_worlds(clip_name, k):
        clip = ae.read_anim((folder / (clip_name + ".anim")).read_bytes())
        return ae._worlds(clip["bones"], clip["frames"][k])
    # (a) marked
    bpy.context.scene.frame_set(f0 + 7)
    select_only([tgt], tgt)
    bpy.ops.tw_bridge.mark_release()
    hands_blender = (tgt.pose.bones["hand_left"].head - tgt.pose.bones["hand_right"].head).length
    r, e = export("check_missile_fire")
    if r != {"FINISHED"} or e is None:
        return log("FAIL", name, f"export {r}, in clips.json: {e is not None}")
    W = game_worlds("check_missile_fire", 7)
    rel = (W["animroot"].inverted() @ W["hand_left"]).to_translation()
    pt = Vector(e.get("release_point") or (9, 9, 9))
    hands_game = (W["hand_left"].to_translation() - W["hand_right"].to_translation()).length
    if (e.get("role"), e.get("release"), e.get("release_how"), e.get("missile"), e.get("release_hand")) != \
            ("fire", 0.35, "marked", "bow", "hand_left") or (pt - rel).length > 0.001 or abs(hands_game - hands_blender) > 0.002:
        problems.append(f"marked: {[e.get(k) for k in ('role', 'release', 'release_how', 'missile', 'release_hand')]}, "
                        f"hand point {(pt - rel).length * 100:.2f} cm from the .anim's, hands {hands_game:.3f} m apart "
                        f"in the .anim and {hands_blender:.3f} m in Blender")
    grips = []
    for prop, hand in (("be_prop_3", "hand_left"), ("be_prop_4", "hand_right")):
        g = ws.get_set(prof, "pharaoh_bow")["follow"][prop]["grip"]
        want = ws._matrix(g)
        worst = (0.0, 0.0)
        clip = ae.read_anim((folder / "check_missile_fire.anim").read_bytes())
        for fr in clip["frames"]:
            Wk = ae._worlds(clip["bones"], fr)
            d = ws.difference(Wk[hand].inverted() @ Wk[prop], want)
            worst = (max(worst[0], d[0]), max(worst[1], d[1]))
        grips.append(f"{prop} in {hand} within {worst[0]:.2f} cm / {worst[1]:.2f} deg of the grip")
        if worst[0] > 0.1 or worst[1] > 0.2:
            problems.append(grips[-1])
    marked = f"marked at 0.35 s: {e['release']} s ({e['release_how']}, {e['missile']}, {e['release_hand']}); " + "; ".join(grips)
    # (b) guessed, and Guess Release
    for m in list(act.pose_markers):
        act.pose_markers.remove(m)
    r, e = export("check_missile_fire")
    bones, frames, _info = ae.sample_action(bpy.context, tgt, act)
    g = ms.guess_release(bones, frames, "bow")
    select_only([tgt], tgt)
    gr = bpy.ops.tw_bridge.guess_release()
    mk = [(m.frame - f0, m.name) for m in act.pose_markers]
    if e.get("release_how") != "guessed" or g is None or abs(e.get("release", -1) - round(g, 3)) > 1e-3 \
            or gr != {"FINISHED"} or mk != [(int(round(g * 20)), "RELEASE")]:
        problems.append(f"guessed: clips.json {e.get('release')} ({e.get('release_how')}), guess {g}, Guess Release {gr} {mk}")
    guessed = f"guessed {e.get('release')} s, Guess Release marker at frame {mk[0][0] if mk else None}"
    # (c) roles
    act.name = "check_missile_aim_TW"
    for m in list(act.pose_markers):
        act.pose_markers.remove(m)
    r, e = export("check_missile_aim")
    aim_ok = e is not None and e.get("role") == "aim" and "release" not in e
    p.in_place_anim = False
    p.source_armature = src
    bpy.ops.tw_bridge.retarget_anim()
    act2 = tgt.animation_data.action
    act2.name = "check_missile_walking_fire_TW"
    r, e2 = export("check_missile_walking_fire")
    # D6 round 5 (separate AI, missile3): a fire clip walking forward now fires while moving (role 'moving fire')
    walk_ok = e2 is not None and (e2.get("speed", 0) <= ms.STILL_MPS or e2.get("role") == (
        getattr(ms, "MOVING_FIRE", "") if e2.get("direction") == "forward" else ""))
    if not aim_ok or not walk_ok:
        problems.append(f"roles: aim clip {e and e.get('role')}, walking fire clip {e2 and e2.get('role')} at "
                        f"{e2 and e2.get('speed')} m/s")
    roles = (f"aim clip role '{e.get('role')}'; a fire clip walking {e2.get('speed')} m/s gets role "
             f"'{e2.get('role')}'")
    # (d) CA's clips
    ca = "CA_ANIMS_DIR not set: CA's clips not compared"
    if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir():
        files = {}   # stem.anim -> the body clip (a bow's own string clip has the same name in a 'bow' folder)
        for f in sorted(Path(CA_ANIMS_DIR).rglob("*.anim")):
            if any(f.with_name(f.stem + ext).is_file() for ext in (".anm.meta", ".meta")):
                files.setdefault(f.name, f)

        def fire_time(stem):
            for ext in (".anm.meta", ".meta"):
                f = files[stem + ".anim"].with_name(stem + ext) if stem + ".anim" in files else None
                if f is None or not f.is_file():
                    continue
                b = f.read_bytes()
                i = b.find(b"FIRE_POS")
                if i > 0:
                    return struct.unpack_from("<f", b, i + 8 + 4)[0]
            return None
        rows = []
        for stem, kind in (("hu1_archer_bow_aim_fire_stand_01", "bow"), ("hu1_hippo_bow_moving_fire_fwd_01", "bow"),
                           ("hu1_switch_swsl_fire_to_sling_01", "sling"), ("hu1_switch_swsl_fire_to_sling_02", "sling")):
            if stem + ".anim" not in files or fire_time(stem) is None:
                continue
            clip = ae.read_anim(files[stem + ".anim"].read_bytes())
            a = ae.apply_clip(bpy.context, tgt, clip, "check_ca_" + stem)
            bones, frames, _info = ae.sample_action(bpy.context, tgt, a)
            gt, ft = ms.guess_release(bones, frames, ms.kind_of(stem)), fire_time(stem)
            rows.append(f"{stem} {gt:.3f} s (CA {ft:.3f})")
            if abs(gt - ft) > 0.05:
                problems.append(f"guess on {stem}: {gt:.3f} s, CA's FIRE_POS {ft:.3f} s")
            bpy.data.actions.remove(a)
        for stem, set_key, prop, t1, lim in (("hu1_archer_bow_aim_fire_stand_01", "pharaoh_bow", "be_prop_3", 2.0, (0.5, 1.0)),
                                             ("hu1_archer_bow_aim_fire_stand_01", "pharaoh_bow", "be_prop_4", 0.25, (0.5, 1.0)),
                                             ("hu1_jav_missile_aim_to_stand_01", "pharaoh_javelin_shield", "be_prop_5", 0.3, (2.0, 6.0))):
            if stem + ".anim" not in files:
                continue
            follow, _n = ws.resolve(prof, set_key, tgt)
            clip = ae.read_anim(files[stem + ".anim"].read_bytes())
            a = ae.apply_clip(bpy.context, tgt, clip, "check_ca_" + stem)
            cm = dg = 0.0
            for f in range(1, min(len(clip["frames"]), int(t1 * 20) + 1) + 1):
                bpy.context.scene.frame_set(f)
                hand, local = follow[prop]
                d = ws.difference(tgt.pose.bones[hand].matrix @ local, tgt.pose.bones[prop].matrix)
                cm, dg = max(cm, d[0]), max(dg, d[1])
            rows.append(f"{prop} ({set_key}) on {stem}: {cm:.2f} cm / {dg:.2f} deg from CA's")
            if cm > lim[0] or dg > lim[1]:
                problems.append(rows[-1])
            bpy.data.actions.remove(a)
        ca = "CA's clips: " + "; ".join(rows) if rows else f"none of CA's missile clips found in {CA_ANIMS_DIR}"
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; {marked}; {guessed}; {roles}; {ca}" + (f"; problems: {problems}" if problems else ""))


@check("30 missile weapon types, fire-loop and shot-line checks")
def c_missile2(name):
    """Added by a separate AI (roadmap D6 round 3, builder "missile2"; docs/designs/missile2.md). (a) The Bow, Javelins
    and Shield and Sling weapon types: each sets its weapon set (with that missile), reads its clip names (a bow's 'aim
    recoil' is a fire clip), names a CA unit and table to copy, and has a needed fire clip in its shopping list; bow
    clip names pick Bow. (b) A fire clip whose shot points sideways (the Mixamo walk exported as a bow fire clip: its
    hands swing side to side) is turned at export with Face the Shot Forward on: clips.json gets turned_deg and its shot
    within 20 deg of forward; with the option off it is written as it is and warned. (c) A fire clip cut to half a step
    doesn't loop: the loop check warns. (d) Make Animations from Folder lists a fire clip with its release. (e) With
    CA_ANIMS_DIR: CA's own bow and javelin fire clips pass both checks."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import shutil
    ae = importlib.import_module(ADDON + ".core.anim_export")
    ms = importlib.import_module(ADDON + ".core.missile")
    cc = importlib.import_module(ADDON + ".core.clip_checks")
    pre = importlib.import_module(ADDON + ".core.presets")
    ob = importlib.import_module(ADDON + ".one_button")
    sets = importlib.import_module(ADDON + ".core.profile_loader").load_skeleton_profile(BONE_MAP_JSON).get("weapon_sets", {})
    problems, notes = [], []
    t0 = time.time()
    # (a) the weapon types
    p = fresh()
    for key, kind, fire_name in (("BOW", "bow", "standing aim recoil"), ("JAVELIN_SHIELD", "javelin", "javelin throw"),
                                 ("SLING", "sling", "sling hurl")):
        entry = pre.PRESETS[key]
        p.unit_preset = key
        ob.use_preset(p)
        fire_needed = any(it["role"] == "fire" and it["needed"] for it in entry["shopping"])
        if p.weapon_set != entry["weapon_set"] or sets.get(entry["weapon_set"], {}).get("missile") != kind \
                or ae.role_of(fire_name) != "fire" or not fire_needed or entry["copy_from"]["unit"] not in pre.plain_list(key):
            problems.append(f"{key}: Weapon {p.weapon_set}, missile {sets.get(entry['weapon_set'], {}).get('missile')}, "
                            f"'{fire_name}' read as '{ae.role_of(fire_name)}', fire needed {fire_needed}")
        notes.append(f"{key} -> {entry['copy_from']['name']} ({entry['copy_from']['table']})")
    if pre.guess_from_names(["Standing Aim Recoil.fbx", "Standing Draw Arrow.fbx"])[0] != ["BOW"]:
        problems.append(f"bow names guessed as {pre.guess_from_names(['Standing Draw Arrow.fbx'])}")
    # (b) a sideways shot, turned or warned
    p.unit_preset = "BOW"
    p.in_place_anim = True
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    act.name = "check_m2_fire_TW"
    folder = OUT / "anims" / "pharaoh"

    def export(clip_name):
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        return r, listed.get(clip_name + ".anim") or {}
    p.missile_face_forward = False
    r, off = export("check_m2_fire")
    shot0 = ((off.get("checks") or {}).get("missile") or {}).get("shot") or {}
    warned = [n for n in ms.check_notes(off) if "degrees to the" in n]
    p.missile_face_forward = True
    r2, on = export("check_m2_fire")
    shot1 = ((on.get("checks") or {}).get("missile") or {}).get("shot") or {}
    clip = ae.read_anim((folder / "check_m2_fire.anim").read_bytes())
    again = cc.missile(clip["bones"], clip["frames"], "fire", "bow", on.get("release"))
    if r != {"FINISHED"} or r2 != {"FINISHED"} or off.get("role") != "fire" or not shot0.get("off") or "turned_deg" in off \
            or not warned or abs(on.get("turned_deg") or 0) < cc.SHOT_DEG or abs(shot1.get("deg", 99)) > 1.0 \
            or abs((again.get("shot") or {}).get("deg", 99)) > 1.0:
        problems.append(f"sideways shot: off {shot0} turned {off.get('turned_deg')} warned {bool(warned)}; on "
                        f"turned {on.get('turned_deg')} -> {shot1}; the written clip {again.get('shot')}")
    turned = (f"a walk as a bow fire clip shoots {shot0.get('deg')} deg off: option off -> warned; on -> turned "
              f"{on.get('turned_deg')} deg, now {shot1.get('deg')} deg (written clip {(again.get('shot') or {}).get('deg')})")
    # (c) a clip that doesn't loop
    loop_full = ((on.get("checks") or {}).get("missile") or {}).get("loop") or {}
    f0, f1 = act.frame_range
    act.use_frame_range = True
    act.frame_start, act.frame_end = f0, f0 + max(4, int((f1 - f0) * 0.3))
    act.name = "check_m2_fire_half_TW"
    r3, half = export("check_m2_fire_half")
    loop_half = ((half.get("checks") or {}).get("missile") or {}).get("loop") or {}
    if not loop_half.get("off") or not any("jumps each time" in n for n in ms.check_notes(half)):
        problems.append(f"loop: a cut clip's gap {loop_half}, notes {ms.check_notes(half)}")
    loops = (f"hands end {loop_full.get('gap_cm')} cm from the start over the whole walk, {loop_half.get('gap_cm')} cm "
             f"when cut ({'warned' if loop_half.get('off') else 'not warned'})")
    act.use_frame_range = False
    # (d) Make Animations from Folder names the release
    clips = OUT / "missile2_clips"
    shutil.rmtree(clips, ignore_errors=True)
    clips.mkdir(parents=True)
    shutil.copy(MIXAMO_FBX, clips / "bow aim recoil.fbx")
    p = fresh()
    p.output_dir = str(OUT / "missile2_out")
    shutil.rmtree(OUT / "missile2_out", ignore_errors=True)
    p.batch_input_dir = str(clips)
    r4 = bpy.ops.tw_bridge.make_animations(weapon="BOW")
    summary = p.one_button_summary
    line = next((x for x in summary.splitlines() if "bow_aim_recoil" in x), "")
    if r4 != {"FINISHED"} or "the arrow leaves at" not in line:
        problems.append(f"Make Animations {r4}: '{line}' in {summary[:300]!r}")
    # (e) CA's own fire clips
    ca = "CA_ANIMS_DIR not set: CA's clips not checked"
    if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir():
        rows = []
        for stem, kind, rel in (("hu1_archer_bow_aim_fire_stand_01", "bow", None),
                                ("hu1_2hsp_moving_throw_stick_01", "javelin", None), ("hu1_2hsp_throw_torch_01", "javelin", None)):
            f = next(Path(CA_ANIMS_DIR).rglob(stem + ".anim"), None)
            if f is None:
                continue
            b = next((g.read_bytes() for g in (f.with_name(stem + ".anm.meta"), f.with_name(stem + ".meta")) if g.is_file()), b"")
            i = b.find(b"FIRE_POS")
            rel = struct.unpack_from("<f", b, i + 8 + 4)[0] if i > 0 else None
            clip = ae.read_anim(f.read_bytes())
            bind = ae.skeletons()["bind"]   # bones the file leaves out sit at their bind pose
            frames = [[(t if t is not None else tuple(bind[n][0]), q if q is not None else tuple(bind[n][1]))
                       for (n, _p), (t, q) in zip(clip["bones"], fr)] for fr in clip["frames"]]
            got = cc.missile(clip["bones"], frames, "fire", kind, rel)
            lp, sh = got.get("loop") or {}, got.get("shot") or {}
            rows.append(f"{stem}: loop {lp.get('gap_cm')} cm, shot {sh.get('deg')} deg at {rel and round(rel, 2)} s")
            if lp.get("off") or sh.get("off") or not sh:
                problems.append(rows[-1])
        ca = "CA's clips: " + "; ".join(rows) if rows else f"none of CA's fire clips found in {CA_ANIMS_DIR}"
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; {'; '.join(notes)}; {turned}; {loops}; Make Animations: {line.strip()}; {ca}"
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 32 (added by a separate AI, chariot2)
@check("32 chariot crew clips stay on the chariot")
def c_chariot_crew(name):
    """Added by a separate AI (roadmap D10 P1, builder "chariot2"; docs/designs/d10-chariots-and-mounts.md, "Build notes,
    round 5"). (a) The Mixamo walk exported as a Foot soldier still travels (nothing changed for foot units). (b) The same
    walk exported with Who moves = Chariot crew: animroot at the origin with no rotation in every frame, the body (its
    'root' bone) does not travel off, hips 0.8-1.0 m up (CA's crew: 0.91 m), clips.json says attached with the travel
    taken off, and the walk loses its walk role (a crewman doesn't walk). (c) A bow fire clip as Chariot crew keeps the
    release marker. (d) Make Animations from Folder as Chariot crew says so and points at the editor's Chariot and crew.
    (e) With CA_ANIMS_DIR: CA's own crew stand clip is already pinned (pinning changes nothing) and its hips are
    0.8-1.0 m."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import shutil
    ae = importlib.import_module(ADDON + ".core.anim_export")
    cc = importlib.import_module(ADDON + ".core.crew_clip")
    problems, notes = [], []
    t0 = time.time()
    p = fresh()
    p.in_place_anim = False
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"

    def export(stem):
        act.name = stem + "_TW"
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        clip = ae.read_anim((folder / f"{stem}.anim").read_bytes())
        return r, listed.get(stem + ".anim") or {}, clip

    def world(clip, k, bone):
        W = ae._worlds(clip["bones"], clip["frames"][k])
        return W[bone].to_translation()

    # (a) foot soldier: as before
    p.clip_body = "FOOT"
    r, foot, clip = export("check_c2_walk")
    roots = [fr[0][0] for fr in clip["frames"]]
    foot_m = math.hypot(roots[-1][0] - roots[0][0], roots[-1][2] - roots[0][2])
    if r != {"FINISHED"} or foot_m < 0.5 or "attached" in foot:
        problems.append(f"foot soldier: {r}, root travels {foot_m:.2f} m, entry {foot.get('attached')}")
    # (b) chariot crew
    p.clip_body = "CHARIOT"
    r, crew, clip = export("check_c2_crew_walk")
    n = len(clip["frames"])
    worst_t = max(max(abs(c) for c in fr[0][0]) for fr in clip["frames"])
    worst_q = max(1.0 - abs(fr[0][1][3]) for fr in clip["frames"])
    body = [world(clip, k, "root") for k in range(n)]
    drift = max(math.hypot(b.x - body[0].x, b.z - body[0].z) for b in body)
    end_drift = math.hypot(body[-1].x - body[0].x, body[-1].z - body[0].z)
    hips = sum(b.y for b in body) / n
    a = crew.get("attached") or {}
    if r != {"FINISHED"} or worst_t > 1e-4 or worst_q > 1e-4 or end_drift > 0.01 or drift > 0.3 \
            or not 0.8 <= hips <= 1.0 or a.get("travel_removed_m", 0) < 0.5 or crew.get("role"):
        problems.append(f"chariot crew: {r}, animroot off by {worst_t:.5f} m / {worst_q:.5f}, body moves {drift:.2f} m "
                        f"(ends {end_drift:.3f} m from its start), hips {hips:.2f} m, entry {a}, role {crew.get('role')!r}")
    notes.append(f"foot walk travels {foot_m:.2f} m; as crew: animroot fixed (worst {worst_t:.1e} m), the body sways "
                 f"{drift:.2f} m and ends {end_drift * 100:.1f} cm from its start, hips {hips:.2f} m, "
                 f"{a.get('travel_removed_m')} m of travel taken off, role {crew.get('role')!r}")
    # (c) the bow crewman's fire clip keeps the release marker
    p.in_place_anim = True
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    f0 = int(round(act.frame_range[0]))
    act.pose_markers.new("RELEASE").frame = f0 + 12
    r, fire, clip = export("check_c2_crew_bow_fire")
    if r != {"FINISHED"} or fire.get("role") != "fire" or fire.get("release_how") != "marked" \
            or abs((fire.get("release") or 0) - 12 / 20) > 1e-3 or "attached" not in fire \
            or max(max(abs(c) for c in fr[0][0]) for fr in clip["frames"]) > 1e-4:
        problems.append(f"bow fire as crew: {r}, role {fire.get('role')}, release {fire.get('release')} "
                        f"({fire.get('release_how')}), attached {fire.get('attached')}")
    notes.append(f"bow fire as crew: release {fire.get('release')} s ({fire.get('release_how')})")
    # (d) Make Animations from Folder as chariot crew
    clips = OUT / "chariot2_clips"
    shutil.rmtree(clips, ignore_errors=True)
    clips.mkdir(parents=True)
    shutil.copy(MIXAMO_FBX, clips / "standing idle.fbx")
    p = fresh()
    p.output_dir = str(OUT / "chariot2_out")
    shutil.rmtree(OUT / "chariot2_out", ignore_errors=True)
    p.batch_input_dir = str(clips)
    p.clip_body = "CHARIOT"
    r4 = bpy.ops.tw_bridge.make_animations(weapon="BOW")
    summary = p.one_button_summary
    made = json.loads((OUT / "chariot2_out" / "anims" / "pharaoh" / "clips.json").read_text())["clips"] \
        if (OUT / "chariot2_out" / "anims" / "pharaoh" / "clips.json").is_file() else []
    if r4 != {"FINISHED"} or "chariot crewman" not in summary or "Chariot and crew" not in summary \
            or not made or not all(c.get("attached") for c in made) or "Missing for a full unit: walk" in summary:
        problems.append(f"Make Animations {r4}: attached {[c.get('attached') for c in made]}; {summary[:400]!r}")
    # (e) CA's own crew clip
    ca = "CA_ANIMS_DIR not set: CA's crew clip not checked"
    f = next(Path(CA_ANIMS_DIR).rglob("hu1_wm_chariot01_bow2_stand_01.anim"), None) if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir() else None
    if f is not None:
        c = ae.read_anim(f.read_bytes())
        bind = ae.skeletons()["bind"]
        frames = [[(t if t is not None else tuple(bind[nm][0]), q if q is not None else tuple(bind[nm][1]))
                   for (nm, _p), (t, q) in zip(c["bones"], fr)] for fr in c["frames"]]
        before = [[(tuple(t), tuple(q)) for t, q in fr] for fr in frames]
        got = cc.pin(c["bones"], frames)
        moved = max(abs(a_ - b_) for f1, f2 in zip(before, frames) for (t1, q1), (t2, q2) in zip(f1, f2)
                    for a_, b_ in zip(t1 + q1, t2 + tuple(x * (1 if q1[3] * q2[3] >= 0 else -1) for x in q2)))
        ca = f"CA's {f.stem}: pinning moves it {moved:.1e}, hips {got.get('hips_m')} m"
        if moved > 1e-4 or not got.get("hips_m") or not 0.8 <= got["hips_m"][0] <= got["hips_m"][1] <= 1.0:
            problems.append(ca)
    elif CA_ANIMS_DIR:
        ca = f"CA's crew stand clip not found in {CA_ANIMS_DIR}"
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; {'; '.join(notes)}; Make Animations: {(summary.splitlines() or [''])[0][:80]}; {ca}"
        + (f"; problems: {problems}" if problems else ""))


@check("33 rider clips (Who moves: Rider)")
def c_rider(name):
    """Added by a separate AI (builder "cavalry", roadmap D10 P2b, docs/designs/cavalry.md). A Mixamo walk exported
    with "Clip is for: Rider" is written seated: the animroot stays at the origin (no travel), the hips sit at the
    saddle height measured on CA's rider walk (1.66 m) on every frame, the thighs, shins and kilt hold CA's seat, the
    upper body keeps the lean it has in the foot export, and every weapon bone stays where it was against the body
    part holding it. clips.json marks it seat "rider" and keeps its role (walk) though it doesn't travel. A Foot
    soldier export of the same clip is the plain walk, as before. (The editor's part, putting a rider clip on the
    CA rider clip's path, is tested in phar_scan/test_rider.py.)"""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Quaternion
    ae = importlib.import_module(ADDON + ".core.anim_export")
    rd = importlib.import_module(ADDON + ".core.rider")
    p = fresh()
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"
    t0 = time.time()

    def export(stem, kind):
        p.clip_body = kind
        act.name = stem + "_TW"
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        return r, listed.get(stem + ".anim") or {}, ae.read_anim((folder / (stem + ".anim")).read_bytes())
    r1, foot, fa = export("check_rider_walk_foot", "FOOT")
    r2, ride, ra = export("check_rider_walk_seated", "RIDER")
    p.clip_body = "FOOT"
    problems = []
    if r1 != {"FINISHED"} or r2 != {"FINISHED"}:
        problems.append(f"export {r1} {r2}")
    names = [n for n, _p in ra["bones"]]
    par = [pp for _n, pp in ra["bones"]]

    def q(v):
        return Quaternion((v[3], v[0], v[1], v[2]))

    def under(fr, bone):   # (position, rotation) relative to the animroot
        chain, i = [], names.index(bone)
        while i > 0:
            chain.append(i)
            i = par[i]
        P, R = Vector((0, 0, 0)), Quaternion()
        for i in reversed(chain):
            P, R = P + R @ Vector(fr[i][0]), R @ q(fr[i][1])
        return P, R
    root_off = max(Vector(fr[0][0]).length + (1 - abs(q(fr[0][1]).w)) for fr in ra["frames"])
    hips = [fr[names.index("root")][0][1] for fr in ra["frames"]]
    legs = max(1 - abs(q(fr[names.index(b)][1]).dot(q(rd.SEAT_ROT[b]))) for fr in ra["frames"]
               for b in ("upperleg_left", "upperleg_right", "lowerleg_left", "skirt_back_0"))
    lean = max(1 - abs(under(f, "spine_0")[1].dot(under(g, "spine_0")[1])) for f, g in zip(ra["frames"], fa["frames"]))
    travel_foot = (Vector(fa["frames"][-1][0][0]) - Vector(fa["frames"][0][0][0])).length
    prop_cm = 0.0
    for b in [n for n in names if n.startswith("be_prop_")]:
        i = names.index(b)
        best = min(max(((under(f, a)[1].inverted() @ (Vector(f[i][0]) - under(f, a)[0]))
                        - (under(g, a)[1].inverted() @ (Vector(g[i][0]) - under(g, a)[0]))).length
                       for f, g in zip(ra["frames"], fa["frames"])) for a in rd.ANCHORS if a in names)
        prop_cm = max(prop_cm, best * 100)
    if root_off > 1e-4:
        problems.append(f"the animroot moves or turns ({root_off:.5f})")
    if not all(abs(h - rd.SEAT_HIPS[0][1]) < 0.02 for h in hips):
        problems.append(f"hips at {min(hips):.3f}-{max(hips):.3f} m, not {rd.SEAT_HIPS[0][1]} m")
    if legs > 1e-4:
        problems.append(f"legs off the seat pose ({legs:.5f})")
    if lean > 1e-3:
        problems.append(f"the upper body's lean changed ({lean:.5f})")
    if prop_cm > 1.0:
        problems.append(f"a weapon bone moved {prop_cm:.1f} cm against the hand holding it")
    if ride.get("seat") != "rider" or ride.get("role") != "walk" or ride.get("direction") != "still":
        problems.append(f"clips.json rider entry {({k: ride.get(k) for k in ('seat', 'role', 'direction')})}")
    if foot.get("seat") or foot.get("role") != "walk" or travel_foot < 0.5 or len(fa["frames"]) != len(ra["frames"]):
        problems.append(f"foot export: seat {foot.get('seat')} role {foot.get('role')} travel {travel_foot:.2f} m")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; foot walk travels {travel_foot:.2f} m; rider walk: animroot still, hips "
        f"{min(hips):.3f}-{max(hips):.3f} m, legs in CA's seat, upper body as made (worst {lean:.1e}), weapon bones "
        f"within {prop_cm:.2f} cm of their hands, clips.json seat {ride.get('seat')}, role {ride.get('role')}"
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 36 (added by a separate AI, missile3)
@check("36 fire while moving, shooting-stance transitions, Join Clips")
def c_missile3(name):
    """Added by a separate AI (roadmap D6 round 5, builder "missile3"; docs/designs/missile3.md). (a) Clip names give
    the roles moving fire, aim start and aim end (an aim_start clip is not an aim loop; a bow's aim recoil stays a fire
    clip). (b) A fire clip walking forward gets the role 'moving fire' in clips.json with its release and the missile
    checks; an aim clip that walks still gets no role. (c) Join Clips on three pieces cut from a clip (draw, aim,
    release; the release piece marked): the joined action's length (4-frame cross-fades), the RELEASE marker carried
    to the right frame, frames away from the seams equal to their source, the seams smoother than a hard cut, only
    the source actions' bones keyed; Start at Full Draw puts the release first; the operator; the joined clip exports
    as a fire clip released at the marker. (d) With CA_ANIMS_DIR: CA's own moving fire clip exported under a moving
    fire name gets that role and a release within 0.05 s of CA's FIRE_POS."""
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        return log("SKIP", name, "needs TW_RIG_GLTF and MIXAMO_FBX")
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    ms = importlib.import_module(ADDON + ".core.missile")
    jc = importlib.import_module(ADDON + ".core.join_clips")
    ju = importlib.import_module(ADDON + ".join_ui")
    problems, notes = [], []
    t0 = time.time()
    # (a) names
    want = {"standing aim start": "aim start", "Standing_Aim_End": "aim end", "bow moving fire": "moving fire",
            "stand_to_shoot_stand": "aim start", "shoot_stand_to_combat_idle": "aim end", "aim_to_idle": "aim end",
            "standing aim recoil": "fire", "standing aim overdraw": "aim", "javelin throw moving": "moving fire"}
    got = {n: ae.role_of(n) for n in want}
    if got != want:
        problems.append(f"names: {got}")
    # (b) a fire clip that walks forward
    p = fresh()
    p.weapon_set = "pharaoh_bow"
    p.in_place_anim = False
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    walk = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"

    def export(act, clip_name):
        tgt.animation_data.action = act
        act.name = clip_name + "_TW"
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        return r, listed.get(clip_name + ".anim") or {}
    r, e = export(walk, "check_m3_fire")
    mv_ok = (r == {"FINISHED"} and e.get("direction") == "forward" and e.get("speed", 0) > ms.STILL_MPS
             and e.get("role") == "moving fire" and e.get("release") is not None
             and "loop" in ((e.get("checks") or {}).get("missile") or {}))
    r2, e2 = export(walk, "check_m3_aim_hold")
    if not mv_ok or e2.get("role") != "":
        problems.append(f"walking fire: role '{e.get('role')}' at {e.get('speed')} m/s {e.get('direction')}, release "
                        f"{e.get('release')}, checks {(e.get('checks') or {}).get('missile')}; walking aim role '{e2.get('role')}'")
    notes.append(f"a fire clip walking {e.get('speed', 0):.2f} m/s forward: role '{e.get('role')}', release "
                 f"{e.get('release')} s ({e.get('release_how')}); a walking aim clip: role '{e2.get('role')}'")
    # (c) Join Clips on three pieces of the in-place walk
    p.in_place_anim = True
    p.source_armature = src
    bpy.ops.tw_bridge.retarget_anim()
    base = tgt.animation_data.action
    f0 = int(round(base.frame_range[0]))

    def hands(act):
        bones, frames, _i = ae.sample_action(bpy.context, tgt, act)
        out = []
        for fr in frames:
            W = ae._worlds(bones, fr)
            out.append([W[h].to_translation() for h in ("hand_left", "hand_right")])
        return out
    whole = hands(base)   # the draw piece ends where the hands are furthest from the first frame: a real seam
    e_ = max(range(9, len(whole)), key=lambda i: max((whole[i][j] - whole[0][j]).length for j in range(2)))
    pieces = {}
    for key, a, b in (("draw", e_ - 9, e_), ("aim", 0, 5), ("release", 6, 19)):
        act = base.copy()
        act.name = f"check_m3_{key}_TW"
        act.use_frame_range = True
        act.frame_start, act.frame_end = f0 + a, f0 + b
        for m in list(act.pose_markers):
            act.pose_markers.remove(m)
        pieces[key] = act
    pieces["release"].pose_markers.new(ms.RELEASE_MARKER).frame = f0 + 10
    src_h = {k: hands(a) for k, a in pieces.items()}
    joined, rep = ju.join_actions(bpy.context, tgt, pieces["draw"], pieces["aim"], pieces["release"], full_draw=False)
    k_ = jc.BLEND_FRAMES
    n_want = 10 + 6 + 14 - 2 * k_
    rel_want = (10 - k_) + (6 - k_) + 4
    jh = hands(joined)
    mk = [(int(round(m.frame)) - rep["start"], m.name) for m in joined.pose_markers]
    same = max(max((jh[i][j] - src_h["draw"][i][j]).length for j in range(2)) for i in range(10 - k_))
    same = max(same, max(max((jh[rep["starts"][2] + k_ + i][j] - src_h["release"][k_ + i][j]).length for j in range(2))
                         for i in range(14 - k_)))

    def step(seq, i):
        return max((seq[i + 1][j] - seq[i][j]).length for j in range(2))
    cut = max((src_h["aim"][0][j] - src_h["draw"][-1][j]).length for j in range(2))   # the draw -> aim seam, cut hard
    s1 = rep["starts"][1]
    smooth = max(step(jh, i) for i in range(s1 - 1, s1 + k_))                       # ... and cross-faded
    keyed_ok = ae.keyed_bones(joined) == set().union(*(ae.keyed_bones(a) for a in pieces.values()))
    if (len(jh) != n_want or mk != [(rel_want, ms.RELEASE_MARKER)] or same > 0.001 or not keyed_ok
            or cut < 0.1 or smooth > 0.6 * cut):
        problems.append(f"join: {len(jh)} frames (want {n_want}), marker {mk} (want {rel_want}), {same * 100:.2f} cm from "
                        f"the source away from the seams, seam step {smooth * 100:.1f} cm (hard cut {cut * 100:.1f} cm), "
                        f"keyed bones the same {keyed_ok}")
    notes.append(f"joined draw 10 + aim 6 + release 14 frames into {len(jh)} (marker at frame {mk[0][0] if mk else None}, "
                 f"release {rep['release']:.2f} s {rep['release_how']}); the draw-to-aim seam moves a hand {smooth * 100:.1f} cm a "
                 f"frame at most, where a hard cut jumps {cut * 100:.1f} cm; away from the seams within {same * 100:.3f} cm of the source; hands end "
                 f"{rep['loop_gap_cm']} cm from the start")
    joined2, rep2 = ju.join_actions(bpy.context, tgt, pieces["draw"], pieces["aim"], pieces["release"], full_draw=True)
    if [w for w, _n in rep2["parts"]] != ["release", "draw", "aim"] or abs(rep2["release"] - 4 / 20) > 1e-6:
        problems.append(f"full draw: parts {rep2['parts']}, release {rep2['release']}")
    p.join_draw, p.join_aim, p.join_release, p.join_full_draw = None, pieces["aim"], pieces["release"], True
    select_only([tgt], tgt)
    r3 = bpy.ops.tw_bridge.join_fire_clip()
    made = tgt.animation_data.action
    r4, e4 = export(made, "check_m3_joined_fire")
    if r3 != {"FINISHED"} or e4.get("role") != "fire" or e4.get("release_how") != "marked" or abs(e4.get("release", -1) - 0.2) > 1e-3:
        problems.append(f"operator {r3}: {made.name} exported as role '{e4.get('role')}', release {e4.get('release')} "
                        f"({e4.get('release_how')})")
    notes.append(f"Start at Full Draw: {' + '.join(w for w, _n in rep2['parts'])}, release at {rep2['release']:.2f} s; the "
                 f"operator made {made.name}, exported as '{e4.get('role')}' released at {e4.get('release')} s")
    # (d) CA's own moving fire clip
    ca = "CA_ANIMS_DIR not set: CA's moving fire clip not checked"
    if CA_ANIMS_DIR and Path(CA_ANIMS_DIR).is_dir():
        f = next(Path(CA_ANIMS_DIR).rglob("hu1_hippo_bow_moving_fire_fwd_01.anim"), None)
        meta = f.with_name("hu1_hippo_bow_moving_fire_fwd_01.anm.meta") if f else None
        if f is not None and meta.is_file():
            b = meta.read_bytes()
            i = b.find(b"FIRE_POS")
            ft = struct.unpack_from("<f", b, i + 8 + 4)[0]
            a = ae.apply_clip(bpy.context, tgt, ae.read_anim(f.read_bytes()), "check_m3_ca")
            r5, e5 = export(a, "check_m3_hippo_bow_moving_fire")
            ca = f"CA's hu1_hippo_bow_moving_fire_fwd_01: role '{e5.get('role')}', release {e5.get('release')} s (CA {ft:.3f})"
            if e5.get("role") != "moving fire" or abs((e5.get("release") or -9) - ft) > 0.05:
                problems.append(ca)
        else:
            ca = f"hu1_hippo_bow_moving_fire_fwd_01 not found in {CA_ANIMS_DIR}"
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; names {got}; {'; '.join(notes)}; {ca}" + (f"; problems: {problems}" if problems else ""))



# ---- 37 (added by a separate AI, builder "horse", D10 P3): your own horse on a game skeleton read from its file ----
@check("37 your own horse: a rig from a skeleton file; export, import and weights on it")
def c_horse_rig(name):
    t0 = time.time()
    p = fresh()
    ae = importlib.import_module(ADDON + ".core.anim_export")
    tr = importlib.import_module(ADDON + ".core.tw_rig")
    re_ = importlib.import_module(ADDON + ".core.rmv2_export")
    rm = importlib.import_module(ADDON + ".core.rmv2")
    ci = importlib.import_module(ADDON + ".core.ca_import")
    problems, notes = [], []
    # (a) humanoid01s' bind pose written as a skeleton file builds the add-on's own rig (the conversion is right)
    sk = ae.skeletons()
    hb = [tuple(b) for b in sk["humanoid01s"]["bones"]]
    hf = [(tuple(sk["bind"][n][0]), tuple(sk["bind"][n][1])) for n, _ in hb]
    hpath = OUT / "check_horse_humanoid01s.anim"
    ae.write_anim(hpath, "humanoid01s", hb, [hf, hf])
    r = bpy.ops.tw_bridge.add_rig_from_skeleton(filepath=str(hpath))
    rig = p.target_armature
    built = {b["name"]: Vector(b["head"]) for b in tr.rig_data()["bones"]}
    worst = max((rig.data.bones[n].head_local - h).length for n, h in built.items() if n in rig.data.bones) if rig else 9
    if r != {"FINISHED"} or set(built) != set(rig.data.bones.keys()) or worst > 2e-4:
        problems.append(f"humanoid01s from its file: {r}, {len(rig.data.bones) if rig else 0} bones, heads {worst * 1000:.2f} mm "
                        "from the built-in rig")
    notes.append(f"humanoid01s from a skeleton file: 75 bones, heads within {worst * 1000:.2f} mm of the built-in rig")
    # (b) a small quadruped skeleton (game axes, y up, +z forward): its own bone order, marker and tables
    p = fresh()
    Q = [("animroot", -1, (0, 0, 0)), ("root", 0, (0, 1.2, -0.5)), ("spine_0", 1, (0, 0.05, 0.4)), ("neck_0", 2, (0, 0.2, 0.6)),
         ("head", 3, (0, 0.4, 0.3)), ("upperarm_left", 2, (0.2, -0.3, 0.5)), ("hand_left", 5, (0, -0.8, 0)),
         ("leg_left_0", 1, (0.2, -0.2, 0)), ("foot_left", 7, (0, -0.9, 0)), ("tail_0", 1, (0, 0.1, -0.3))]
    qb, qf = [(n, par) for n, par, _ in Q], [(t, (0.0, 0.0, 0.0, 1.0)) for _, _, t in Q]
    qpath = OUT / "check_horse_testquad01.anim"
    ae.write_anim(qpath, "testquad01", qb, [qf, qf])
    r = bpy.ops.tw_bridge.add_rig_from_skeleton(filepath=str(qpath))
    rig = p.target_armature
    order = re_.bone_tables().get("testquad01")
    marker = bpy.data.objects.get("//skeleton//testquad01")
    if r != {"FINISHED"} or order != [n for n, _ in qb] or marker is None or marker.parent is not rig:
        problems.append(f"testquad01 rig: {r}, table {order}, marker {marker}")
    head_at = rig.data.bones["head"].head_local if rig else Vector()
    if (head_at - Vector((0, -0.8, 1.85))).length > 1e-3:
        problems.append(f"testquad01 head at {tuple(round(x, 3) for x in head_at)}, want (0, -0.8, 1.85)")
    humans = json.loads((Path(re_.__file__).parent.parent / "profiles" / "skeletons" / "pharaoh_bone_tables.json").read_text())
    if any(re_.bone_tables()[k] != humans[k] for k in ("humanoid01", "humanoid01s")):
        problems.append("the humanoid bone tables changed")

    def box(nm, loc, size, group, cuts):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
        o = bpy.context.object
        o.name, o.scale = nm, size
        bpy.ops.object.transform_apply(scale=True)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.subdivide(number_cuts=cuts)
        bpy.ops.object.mode_set(mode="OBJECT")
        if group:
            o.vertex_groups.new(name=group).add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
            o.parent = rig
            o.modifiers.new("Armature", "ARMATURE").object = rig
        o.data.materials.append(bpy.data.materials.new(nm + "_mat"))
        return o
    body = box("horse_body", (0, 0.3, 1.2), (0.5, 1.4, 0.5), "root", 6)
    head = box("horse_head", (0, -1.0, 1.9), (0.25, 0.5, 0.25), "head", 4)
    select_only([body, head], body)
    p.export_name, p.texture_size = "check_horse", "512"
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    folder = OUT / "textures"
    mf, sf = folder / "check_horse.rigid_model_v2", folder / "check_horse_standin.rigid_model_v2"
    if r != {"FINISHED"} or not mf.exists() or not sf.exists():
        return log("FAIL", name, f"Export Pharaoh Unit on the testquad01 rig: {r}; model {mf.exists()}, stand-in {sf.exists()}")
    m, s_ = rm.read(mf.read_bytes()), rm.read(sf.read_bytes())
    tris = [sum(len(x.indices) // 3 for x in lod.parts) for lod in m.lods]
    got = {}
    for part in m.lods[0].parts:
        v = part.vertices
        got[part.material.name] = sorted({order[int(b)] for b, w in zip(v["bone"].ravel(), v["weight"].ravel()) if w})
    if m.skeleton != "testquad01" or len(m.lods) != 4 or got != {"horse_body": ["root"], "horse_head": ["head"]}:
        problems.append(f"model: skeleton {m.skeleton}, {len(m.lods)} LODs, bones per part {got}")
    if s_.skeleton != "testquad01" or [l.level for l in s_.lods] != [4, 5]:
        problems.append(f"stand-in: skeleton {s_.skeleton}, levels {[l.level for l in s_.lods]}")
    notes.append(f"testquad01 (10 bones): model LODs {' / '.join(str(t) for t in tris)} triangles, each part on its bone by "
                 f"the file's order; stand-in {' / '.join(str(sum(len(x.indices) // 3 for x in l.parts)) for l in s_.lods)} (cut-down)")
    # (c) the model comes back as reference (CA's horse in real use); a new mesh takes its weights
    objs, inotes = ci.import_model(bpy.context, mf, rig)
    groups = sorted({g.name for o in objs for g in o.vertex_groups})
    mine = box("my_horse_head", (0, -1.0, 1.9), (0.27, 0.52, 0.27), None, 2)
    select_only([mine], mine)
    r2 = bpy.ops.tw_bridge.weights_from_ca()
    mg = sorted(g.name for g in mine.vertex_groups)
    if groups != ["head", "root"] or r2 != {"FINISHED"} or "head" not in mg:
        problems.append(f"import back: groups {groups} {inotes}; weights from it: {r2}, {mg}")
    notes.append(f"imported back on its bones ({', '.join(groups)}); Weights from CA Body gave a new mesh {', '.join(mg)}")
    # (d) a model on a skeleton the scene has no rig for is refused in words, not mapped onto the soldier's bones
    bad = bytearray(mf.read_bytes())
    bad[12:140] = b"nosuch01".ljust(128, b"\0")
    (OUT / "check_horse_nosuch01.rigid_model_v2").write_bytes(bytes(bad))
    try:
        ci.import_model(bpy.context, OUT / "check_horse_nosuch01.rigid_model_v2", rig)
        problems.append("a nosuch01 model was imported onto another rig")
    except ValueError as exc:
        if "Add Rig from Skeleton File" not in str(exc):
            problems.append(f"nosuch01: {exc}")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))

# ----------------------------------------------------------------------------- check 38 (added by a separate AI, chariotbody)
def _chariot_fixture(folder, rmv2, write_anim):
    """A CA-shaped chariot made here (no CA files needed): a 35-bone tech skeleton with wheels, pivot, pole and crew
    and horse attach points, and a weighted2 model of 2 parts with attach points and 3 detail levels."""
    import numpy as np
    folder = Path(folder)
    (folder / "tech").mkdir(parents=True, exist_ok=True)
    s = math.sqrt(0.5)
    # (name, parent, local t (game), local q xyzw)
    bones = [("animroot", -1, (0, 0, 0), (0, 0, 0, 1)), ("root", 0, (0, 0.0, 0), (0, 0, 0, 1)),
             ("pivot_0", 1, (0, 0.55, 0.8), (0, 0, 0, 1)), ("pole_0", 2, (0, 0, 0.6), (0, 0, 0, 1)),
             ("pole_1", 3, (0, 0.1, 0.9), (0, 0, 0, 1)), ("yoke", 4, (0, 0.3, 0.6), (0, 0, 0, 1)),
             ("wheel_left_0", 1, (0.82, 0.37, 0), (0, 0, s, s)), ("wheel_right_0", 1, (-0.82, 0.37, 0), (0, 0, -s, s)),
             ("axle", 1, (0, 0.37, 0), (0, 0, 0, 1)), ("body", 1, (0, 0.45, -0.1), (0, 0, 0, 1))]
    for k in range(3):
        bones.append((f"ap_crewposition_{k}", 9, (0.3 - 0.3 * k, 0.05, -0.2), (0, 0, 0, 1)))
    for k in range(2):
        bones.append((f"ap_draughtposition_{k}", 5, (0.6 - 1.2 * k, -0.4, 0.2), (0, 0, 0, 1)))
    k = 0
    while len(bones) < 35:
        bones.append((f"detail_{k}", 9, (0.05 * k, 0.6, -0.3), (0, 0, 0, 1)))
        k += 1
    names = [(n, p) for n, p, _t, _q in bones]
    frame = [(t, q) for _n, _p, t, q in bones]
    write_anim(folder / "tech" / "test_chariot_01.anim", "tombchariot01", names, [frame, frame], fps=20)
    # bind world positions (game)
    W = []
    for n, p, t, q in bones:
        x, y, z, w = q
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = R, t
        W.append(W[p] @ M if p >= 0 else M)
    idx = {n: i for i, (n, _p) in enumerate(names)}

    def box(c, half):
        cx, cy, cz = c
        hx, hy, hz = half
        v = np.array([[cx + sx * hx, cy + sy * hy, cz + sz * hz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
        f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        tris = [t for a, b, c2, d in f for t in ((a, b, c2), (a, c2, d))]
        return v, np.array(tris)

    def wheel(cx, cy, r, w, seg):
        ang = np.linspace(0, 2 * math.pi, seg, endpoint=False)
        ring = [[cx + sx * w, cy + r * math.sin(a), r * math.cos(a)] for sx in (-1, 1) for a in ang]
        v = np.array(ring + [[cx - w, cy, 0], [cx + w, cy, 0]])
        tris = []
        for i in range(seg):
            j = (i + 1) % seg
            tris += [(i, j, seg + j), (i, seg + j, seg + i), (2 * seg, j, i), (2 * seg + 1, seg + i, seg + j)]
        return v, np.array(tris)

    def rec(parts):
        vs, ts, bs = [], [], []
        off = 0
        for v, t, bone in parts:
            vs.append(v)
            ts.append(t + off)
            bs += [idx[bone]] * len(v)
            off += len(v)
        v = np.concatenate(vs)
        r = np.zeros(len(v), rmv2.VERTEX_DTYPES[rmv2.VERTEX_WEIGHTED2])
        r["pos"][:, :3] = v.astype(np.float16)
        r["bone"][:, 0] = bs
        r["bone"][:, 1] = bs
        r["weight"][:, 0] = 255
        n = v - v.mean(0)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        r["normal"] = rmv2.pack_unit(n)
        r["uv"][:, 0] = (v[:, 0] * 0.3 + 0.5).astype(np.float16)
        r["uv"][:, 1] = (v[:, 2] * 0.2 + 0.5).astype(np.float16)
        r["tangent"] = rmv2.pack_unit(np.tile([1.0, 0, 0], (len(v), 1)))
        r["bitangent"] = rmv2.pack_unit(np.tile([0, 0, 1.0], (len(v), 1)))
        return r, np.concatenate(ts)[:, [0, 2, 1]].ravel().astype("<u2")

    ident = b"".join(np.array(r, "<f4").tobytes() for r in ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0)))

    def part(name, pieces, tex):
        p = rmv2.Part(material_type=rmv2.MATERIAL_WEIGHTED, shader_name=b"default_dry\0")
        p.material = rmv2.Material(vertex_type=rmv2.VERTEX_WEIGHTED2, name=name)
        p.material.attachments = [(n, ident, idx[n]) for n in ("ap_crewposition_0", "ap_crewposition_1",
                                                               "ap_draughtposition_0", "pivot_0")]
        p.material.textures = [(rmv2.TEX_DIFFUSE, f"warmachines/chariot/test_chariot/tex/{tex}_diffuse.dds"),
                               (rmv2.TEX_NORMAL, f"warmachines/chariot/test_chariot/tex/{tex}_normal.dds")]
        p.material.ints = [(0, 0)]
        p.vertices, p.indices = rec(pieces)
        pos = p.vertices["pos"][:, :3].astype(np.float32)
        p.bbox = tuple(float(x) for x in np.concatenate([pos.min(0), pos.max(0)]))
        return p

    model = rmv2.Model(version=7, skeleton="test_chariot_01")
    for level, (dist, seg) in enumerate(((30.0, 32), (80.0, 12), (250.0, 6))):
        lod = rmv2.Lod(distance=dist, level=level, quality=2 if level == 0 else 0, pad=b"\0\0\0")
        bv, bt = box((0, 0.75, -0.1), (0.55, 0.3, 0.45))
        pv, pt = box((0, 0.6, 1.6), (0.04, 0.04, 1.0))
        lod.parts.append(part("test_chariot_01_part1", [(bv, bt, "body"), (pv, pt, "pole_0")], "test_chariot_01"))
        lv, lt = wheel(0.82, 0.37, 0.37, 0.04, seg)
        rv, rt = wheel(-0.82, 0.37, 0.37, 0.04, seg)
        lod.parts.append(part("test_chariot_01_part2", [(lv, lt, "wheel_left_0"), (rv, rt, "wheel_right_0")],
                              "test_chariot_props"))
        model.lods.append(lod)
    (folder / "test_chariot_01.rigid_model_v2").write_bytes(rmv2.write(model))
    return {"bones": names, "worlds": W, "model": folder / "test_chariot_01.rigid_model_v2",
            "lod_tris": [sum(len(p.indices) // 3 for p in l.parts) for l in model.lods], "ca": model}


@check("38 chariot body on CA's chariot skeleton")
def c_chariot_body(name):
    """Added by a separate AI (roadmap D10 P3, builder "chariotbody"; docs/designs/chariotbody.md). A CA-shaped chariot
    is made here. Import CA Chariot: the rig has all 35 bones at their bind places (under 0.1 mm), the meshes are on
    CA's bones. The body is widened 10 %, an unweighted piece and a piece parented to the left wheel bone are added.
    Export Chariot Body: the file reads back as RMV2 7 with CA's skeleton name, CA's 3 detail levels at CA's distances
    (later levels within 15 points of CA's share of triangles), 2 bone weights summing to 255 on every vertex, bones
    inside the skeleton, CA's attach points and texture paths in every part; the wheels stay on the wheel bones, the
    hub piece on wheel_left_0, the unweighted piece takes a chariot bone; the _chariot.json is written. A rig bone
    moved 5 mm is refused."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Matrix
    import numpy as np
    cb = importlib.import_module(ADDON + ".core.chariot_body")
    rmv2 = importlib.import_module(ADDON + ".core.rmv2")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    problems, t0 = [], time.time()
    p = fresh()
    fx = _chariot_fixture(OUT / "check_chariot_ca", rmv2, ae.write_anim)
    r = bpy.ops.tw_bridge.import_ca_chariot(filepath=str(fx["model"]))
    rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
    if r != {"FINISHED"} or rig is None:
        return log("FAIL", name, f"Import CA Chariot: {r}")
    worst = max((rig.data.bones[n].head_local - ae.C @ Vector(W[:3, 3])).length for (n, _p), W in zip(fx["bones"], fx["worlds"]))
    if len(rig.data.bones) != 35 or worst > 1e-4:
        problems.append(f"rig: {len(rig.data.bones)} bones, worst bind place {worst * 1000:.3f} mm")
    meshes = cb.meshes_of(rig)
    groups = sorted(sorted(vg.name for vg in m.vertex_groups) for m in meshes)
    if groups != [["body", "pole_0"], ["wheel_left_0", "wheel_right_0"]]:
        problems.append(f"imported meshes' bones {groups}")
    body = next(m for m in meshes if m.name.endswith("part1"))
    for v in body.data.vertices:
        v.co.x *= 1.1
    bpy.ops.mesh.primitive_cube_add(size=0.2, location=(0, -1.3, 0.1))   # game (0, 0.1, 1.3): beside the pole
    loose = bpy.context.active_object
    loose.parent = rig
    bpy.ops.mesh.primitive_cube_add(size=0.1, location=(0, 0, 0))
    hub = bpy.context.active_object
    hub.parent, hub.parent_type, hub.parent_bone = rig, "BONE", "wheel_left_0"
    hub.matrix_world = Matrix.Translation(rig.data.bones["wheel_left_0"].head_local)
    bpy.context.view_layer.update()
    select_only([rig], rig)
    r = bpy.ops.tw_bridge.export_chariot_body(name="check_chariot_body")
    folder = Path(p.output_dir) / "chariot"
    f, man = folder / "check_chariot_body.rigid_model_v2", folder / "check_chariot_body_chariot.json"
    if r != {"FINISHED"} or not f.is_file() or not man.is_file():
        return log("FAIL", name, f"Export Chariot Body: {r}; files {[x.name for x in folder.glob('*')] if folder.is_dir() else []}")
    m = rmv2.read(f.read_bytes())
    ca = fx["ca"]
    if m.version != 7 or m.skeleton != ca.skeleton:
        problems.append(f"header: version {m.version}, skeleton {m.skeleton!r} (CA {ca.skeleton!r})")
    if [(l.distance, l.level) for l in m.lods] != [(l.distance, l.level) for l in ca.lods]:
        problems.append(f"detail levels {[(l.distance, l.level) for l in m.lods]}")
    tris = [sum(len(q.indices) // 3 for q in l.parts) for l in m.lods]
    for i in range(1, len(tris)):
        ours, theirs = tris[i] / tris[0], fx["lod_tris"][i] / fx["lod_tris"][0]
        if abs(ours - theirs) > 0.15:
            problems.append(f"level {i + 1}: {ours:.0%} of the triangles, CA {theirs:.0%}")
    def _nm(x):
        return x if isinstance(x, str) else rmv2._cstr(x)
    ca_att = [_nm(a[0]) for a in ca.lods[0].parts[0].material.attachments]
    for l in m.lods:
        for q in l.parts:
            v = q.vertices
            if q.material.vertex_type != rmv2.VERTEX_WEIGHTED2 or v is None:
                problems.append(f"{q.material.name}: vertex type {q.material.vertex_type}")
                continue
            if set(v["weight"].astype(int).sum(1).tolist()) != {255} or int(v["bone"].max()) >= 35:
                problems.append(f"{q.material.name}: weights or bones out of range")
            if [_nm(a[0]) for a in q.material.attachments] != ca_att or not q.material.texture(0):
                problems.append(f"{q.material.name}: attach points or textures lost")
    names = [b for b, _p in fx["bones"]]
    allv = np.concatenate([q.vertices for q in m.lods[0].parts])
    pos, b0 = allv["pos"][:, :3].astype(float), allv["bone"][:, 0]
    wheel = (np.abs(pos[:, 0]) > 0.75) & (pos[:, 1] < 0.8) & (np.abs(pos[:, 2]) < 0.4)
    on_wheels = sorted({names[i] for i in b0[wheel]})
    near = (np.abs(pos[:, 2] - 1.3) < 0.11) & (np.abs(pos[:, 0]) < 0.11) & (np.abs(pos[:, 1] - 0.1) < 0.11)
    loose_on = sorted({names[i] for i in b0[near]})
    if not on_wheels or not set(on_wheels) <= {"wheel_left_0", "wheel_right_0"}:
        problems.append(f"wheel vertices on {on_wheels}")
    if not loose_on or not set(loose_on) <= set(names):
        problems.append(f"the unweighted piece on {loose_on}")
    hub_part = next((q for q in m.lods[0].parts if q.material.name.startswith(hub.name)), None)
    hub_on = sorted({names[i] for i in hub_part.vertices["bone"][:, 0]}) if hub_part else []
    if hub_on != ["wheel_left_0"]:
        problems.append(f"the piece parented to wheel_left_0 is on {hub_on}")
    res = json.loads(man.read_text(encoding="utf-8"))
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones["ap_crewposition_1"]
    eb.head.x += 0.005
    eb.tail.x += 0.005
    bpy.ops.object.mode_set(mode="OBJECT")
    try:
        cb.export_chariot(bpy.context, rig, folder / "check_chariot_moved.rigid_model_v2")
        problems.append("a bone moved 5 mm was not refused")
        refused = ""
    except cb.ChariotError as exc:
        refused = str(exc)[:60]
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; rig 35 bones (worst {worst * 1000:.3f} mm); exported {tris} triangles at "
        f"{[l.distance for l in m.lods]} m (CA {fx['lod_tris']}); wheels on {on_wheels}, loose piece on {loose_on}, hub on "
        f"{hub_on}; json warnings {res['warnings']}; moved bone: '{refused}...'" + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 39 (added by a separate AI, polish)
@check("39 shopping lists for missile transitions, chariot crews and riders")
def c_polish_lists(name):
    """Added by a separate AI (builder "polish", round 6; docs/designs/polish.md part 1). (a) The bow and javelin lists
    have 'nice to have' lines for fire while moving, aim start and aim end, the sling's only aim start and aim end
    (CA's sling tables have no fire while moving), and the names they suggest are read as those roles. (b) With Who
    moves = Chariot crew the list asks for no walk, run or death; a stand, an idle and a shield-up clip in a folder each
    tick their own line (shield up before idle, as the unit editor's crew autofill sorts them); a bow crewman misses
    only the fire. (c) With Who moves = Rider: stand, walk, run and attack are needed, deaths not; foot lists and the
    old call forms are unchanged. (d) With MIXAMO_CLIPS_DIR: Make Animations from Folder with Who moves = Rider writes
    seated clips, names the rider in its summary, gives the horsemen next step and asks for no death."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import shutil
    pre = importlib.import_module(ADDON + ".core.presets")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    problems, notes = [], []
    t0 = time.time()
    # (a) missile lines
    for key, want in (("BOW", {"moving fire", "aim start", "aim end"}), ("JAVELIN_SHIELD", {"moving fire", "aim start", "aim end"}),
                      ("SLING", {"aim start", "aim end"})):
        extra = {it["role"] for it in pre.shopping(key) if it["role"] in ("moving fire", "aim start", "aim end")}
        lines = [it for it in pre.shopping(key) if it["role"] in want]
        if extra != want or any(it["needed"] or it["names"] or not it["example"].startswith("e.g.") for it in lines):
            problems.append(f"{key}: transition lines {sorted(extra)}")
    named = {n: ae.role_of(n) for n in ("bow aim start", "bow aim end", "javelin moving fire")}
    if named != {"bow aim start": "aim start", "bow aim end": "aim end", "javelin moving fire": "moving fire"}:
        problems.append(f"suggested names read as {named}")
    # (b) chariot crew
    crew = {it["role"] for it in pre.shopping("BOW", "CHARIOT")}
    if crew & {"walk", "run", "death"} or "fire" not in crew:
        problems.append(f"crew list roles {sorted(crew)}")
    folder = OUT / "polish_crew_clips"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for f in ("Sword And Shield Idle.fbx", "Sword And Shield Block Idle.fbx", "Bow Stand.fbx"):
        (folder / f).write_bytes(b"")
    rows = pre.checklist(folder, "BOW", ae.role_of, "CHARIOT")
    got = {it["what"].split(" (")[0]: it["have"] for it in rows if it["role"] == "stand"}
    want = {"standing on the chariot": ["Bow Stand.fbx"], "a standing idle": ["Sword And Shield Idle.fbx"],
            "standing with the shield up": ["Sword And Shield Block Idle.fbx"]}
    if got != want:
        problems.append(f"crew ticks {got}")
    miss_crew = pre.missing_roles("BOW", ["stand"], "CHARIOT")
    if miss_crew != ["fire"]:
        problems.append(f"crew missing {miss_crew}")
    # (c) rider, and foot unchanged
    miss_rider = pre.missing_roles("SWORD_SHIELD", ["stand"], "RIDER")
    if miss_rider != ["walk", "run", "attack"]:
        problems.append(f"rider missing {miss_rider}")
    if pre.missing_roles("SWORD_SHIELD", ["stand"]) != pre.missing_roles("SWORD_SHIELD", ["stand"], "FOOT") \
            or "death" not in pre.missing_roles("SWORD_SHIELD", ["stand"]):
        problems.append("the foot list changed")
    txt = pre.plain_list("BOW", body="RIDER")
    if "(rider)" not in txt or "horsemen" not in txt or "horse archers" not in txt.lower():   # round 8 ("horsearcher"): riders shoot now
        problems.append("the rider's plain list doesn't say what it is for")
    notes.append(f"crew list {len(pre.shopping('BOW', 'CHARIOT'))} lines, ticks {sum(1 for v in got.values() if v)} of 3 "
                 f"stand lines; crew misses {miss_crew}, rider misses {miss_rider}")
    # (d) Make Animations from Folder, Who moves = Rider
    if need(MIXAMO_CLIPS_DIR):
        clips = OUT / "polish_rider_clips"
        shutil.rmtree(clips, ignore_errors=True)
        shutil.copytree(MIXAMO_CLIPS_DIR, clips)
        p = fresh()
        p.output_dir = str(OUT / "polish_rider_out")
        shutil.rmtree(OUT / "polish_rider_out", ignore_errors=True)
        p.batch_input_dir = str(clips)
        p.clip_body = "RIDER"
        ta = time.time()
        r = bpy.ops.tw_bridge.make_animations(weapon="SWORD_SHIELD")
        ta = time.time() - ta
        cj = OUT / "polish_rider_out" / "anims" / "pharaoh" / "clips.json"
        listed = json.loads(cj.read_text()).get("clips", []) if cj.exists() else []
        summary = p.one_button_summary
        first = summary.splitlines()[0] if summary else ""
        if r != {"FINISHED"} or not listed or not all(c.get("seat") == "rider" for c in listed) \
                or "(rider)" not in first or "horsemen" not in summary or ("Missing" in summary and "death" in summary.split("Missing", 1)[1].splitlines()[0]):
            problems.append(f"Make Animations as Rider {r}: {len(listed)} clip(s), seats {[c.get('seat') for c in listed]}; "
                            f"summary {summary[:400]!r}")
        notes.append(f"Make Animations as Rider {ta:.1f}s: {len(listed)} seated clip(s); '{first[:70]}'")
        p.clip_body = "FOOT"
    else:
        notes.append("MIXAMO_CLIPS_DIR not set: Make Animations as Rider not run")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 40 (added by a separate AI, realdata)
def _eff_weights(rm, v):
    """[{bone: weight}] per vertex, as the game reads the vertex (rmv2.weights)."""
    out = []
    for bb, w in zip(v["bone"].tolist(), rm.weights(v).tolist()):
        d = {}
        for bi, wi in zip(bb, w):
            if wi > 0:
                d[bi] = d.get(bi, 0.0) + wi
        out.append(d)
    return out


def _weights_match(rm, ca_v, our_v, tol=2.5 / 255):
    """(worst difference over CA's vertices, how many differ by more than tol): each CA vertex against the best of our
    vertices at the same place (CA has co-located vertices with different weights, so the nearest one is not enough)."""
    from mathutils.kdtree import KDTree
    ce, oe = _eff_weights(rm, ca_v), _eff_weights(rm, our_v)
    kd = KDTree(len(our_v))
    for i, p in enumerate(our_v["pos"][:, :3].astype(float)):
        kd.insert(p, i)
    kd.balance()
    worst, bad = 0.0, 0
    for i, p in enumerate(ca_v["pos"][:, :3].astype(float)):
        hits = kd.find_range(p, 1e-4) or [kd.find(p)]
        best = min(max(abs(ce[i].get(k, 0.0) - oe[j].get(k, 0.0)) for k in set(ce[i]) | set(oe[j])) for _c, j, _d in hits)
        worst, bad = max(worst, best), bad + (best > tol)
    return worst, bad


@check("40 real CA chariots and horses")
def c_real_data(name):
    """Added by a separate AI (round 7, builder "realdata"; docs/designs/realdata.md). (a) Always: a weighted2 chariot
    part with CA's one-byte blends (bytes (127, 0) and (191, 255): the game reads 0.50/0.50 and 0.75/0.25) imports
    with those splits and exports them back; Add Pharaoh Horse Rig builds horse01 (99 bones, CA's order, marker,
    Target Rig) and a box on it exports with CA's horse distances 15/30/45/1000 m and horse attach points. (b) With
    CA_REAL_DIR: every CA chariot there (chariot.json) goes through Import CA Chariot -> Export Chariot Body unchanged:
    CA's skeleton name, bone count (35, the oxen 36), every vertex's bones and weights as CA's (within 2.5/255), CA's
    LOD distances, triangles per LOD within 5 % of CA's; every CA horse model there (parts.json) imports on the
    built-in horse rig (bones within horse01's 0-44) and exports back with skeleton horse01, its bones and weights as
    CA's, 4 LODs at 15/30/45/1000 m; Weights from CA Body gives a new mesh horse bones. Without it: INFO."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    cb = importlib.import_module(ADDON + ".core.chariot_body")
    rm = importlib.import_module(ADDON + ".core.rmv2")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    gs = importlib.import_module(ADDON + ".core.game_skeleton")
    ci = importlib.import_module(ADDON + ".core.ca_import")
    rx = importlib.import_module(ADDON + ".core.rmv2_export")
    problems, notes, t0 = [], [], time.time()
    # (a1) CA's one-byte blends: make the check-38 chariot and blend a few pole vertices the way CA's files do
    p = fresh()
    folder = OUT / "check_realdata_chariot"
    fx = _chariot_fixture(folder, rm, ae.write_anim)
    m = rm.read(fx["model"].read_bytes())
    names = [b for b, _p in fx["bones"]]
    body, pole = names.index("body"), names.index("pole_0")
    blends = ((127, 0, 0.5), (191, 255, 0.75), (229, 0, 0.9))
    for lod in m.lods:
        v = lod.parts[0].vertices
        on_pole = np.nonzero(v["bone"][:, 0] == pole)[0][:len(blends)]
        for vi, (w0, w1, _f) in zip(on_pole, blends):
            v["bone"][vi] = (body, pole)
            v["weight"][vi] = (w0, w1)
    fx["model"].write_bytes(rm.write(m))
    r = bpy.ops.tw_bridge.import_ca_chariot(filepath=str(fx["model"]))
    rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
    if r != {"FINISHED"} or rig is None:
        return log("FAIL", name, f"Import CA Chariot on the blended fixture: {r}")
    mesh = next(o for o in cb.meshes_of(rig) if o.name.endswith("part1"))
    gb, gp = mesh.vertex_groups["body"].index, mesh.vertex_groups["pole_0"].index
    got = []
    for vi, (_w0, _w1, f) in zip(on_pole, blends):
        ws = {g.group: g.weight for g in mesh.data.vertices[int(vi)].groups}
        got.append((round(ws.get(gb, 0.0), 3), round(ws.get(gp, 0.0), 3)))
        if abs(ws.get(gb, 0.0) - f) > 0.01 or abs(ws.get(gp, 0.0) - (1 - f)) > 0.01:
            problems.append(f"blend bytes {_w0}/{_w1}: imported body {ws.get(gb, 0.0):.3f} pole {ws.get(gp, 0.0):.3f}, "
                            f"want {f:.2f}/{1 - f:.2f}")
    out = Path(p.output_dir) / "chariot" / "check_realdata_blend.rigid_model_v2"
    cb.export_chariot(bpy.context, rig, out)
    worst, bad = _weights_match(rm, rm.read(fx["model"].read_bytes()).lods[0].parts[0].vertices,
                                np.concatenate([q.vertices for q in rm.read(out.read_bytes()).lods[0].parts]))
    if bad:
        problems.append(f"blended fixture exported: {bad} vertices off CA's weights (worst {worst * 255:.1f}/255)")
    notes.append(f"CA-style one-byte blends imported as {got} and exported back (worst {worst * 255:.1f}/255)")
    # (a2) the built-in horse rig
    p = fresh()
    r = bpy.ops.tw_bridge.add_pharaoh_horse_rig()
    hr = p.target_armature
    order = json.loads(hr.data[gs.ORDER_PROP]) if hr else []
    if r != {"FINISHED"} or hr is None or len(order) != 99 or order[:2] != ["animroot", "root"] \
            or bpy.data.objects.get("//skeleton//horse01") is None or rx.bone_tables().get("horse01") != order:
        problems.append(f"Add Pharaoh Horse Rig: {r}, {len(order)} bones, table {'horse01' in rx.bone_tables()}")
    else:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1.4))
        bx = bpy.context.object
        bx.scale = (0.4, 1.2, 0.4)
        bpy.ops.object.transform_apply(scale=True)
        bx.vertex_groups.new(name="spine_1").add(list(range(len(bx.data.vertices))), 1.0, "REPLACE")
        bx.parent = hr
        bx.modifiers.new("Armature", "ARMATURE").object = hr
        bx.data.materials.append(bpy.data.materials.new("check_horse_box"))
        res = rx.export_model(bpy.context, [bx], hr, OUT / "check_realdata_horse_box.rigid_model_v2", "horse01")
        hb = rm.read((OUT / "check_realdata_horse_box.rigid_model_v2").read_bytes())
        att = [rm._cstr(a[0]) if isinstance(a[0], bytes) else a[0] for a in hb.lods[0].parts[0].material.attachments]
        if hb.skeleton != "horse01" or [l.distance for l in hb.lods] != [15.0, 30.0, 45.0, 1000.0] \
                or att != ["root", "spine_1", "spine_2", "head", "clav_left", "clav_right"] \
                or {order[int(b)] for b in hb.lods[0].parts[0].vertices["bone"][:, 0]} != {"spine_1"}:
            problems.append(f"horse box: {hb.skeleton}, {[l.distance for l in hb.lods]} m, attach {att}")
        notes.append(f"Add Pharaoh Horse Rig: 99 bones; a box on spine_1 exports on horse01 at "
                     f"{'/'.join(f'{l.distance:g}' for l in hb.lods)} m with CA's 6 horse attach points")
    # (b) CA's own files
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    if real is None or not real.is_dir():
        log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
            + (f"; problems: {problems}" if problems else ""))
        return log("INFO", name, "CA_REAL_DIR not set: CA's own chariots and horses were not compared (fill it in with "
                                 "the folder the unit editor's Copy chariot / Copy CA's horse for Blender wrote)")
    chariots = sorted(real.rglob("chariot.json"))
    for man in chariots:
        p = fresh()
        unit = man.parent.name
        try:
            info = json.loads(man.read_text(encoding="utf-8"))
            r = bpy.ops.tw_bridge.import_ca_chariot(filepath=str(man))
            rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
            if r != {"FINISHED"} or rig is None:
                problems.append(f"{unit}: Import CA Chariot {r}")
                continue
            out = Path(p.output_dir) / "chariot" / f"check_real_{unit}.rigid_model_v2"
            cb.export_chariot(bpy.context, rig, out)
            ca, me = rm.read((man.parent / info["file"]).read_bytes()), rm.read(out.read_bytes())
            sk = gs.read_skeleton((man.parent / info["tech"]).read_bytes())
            ca_tris = [sum(len(q.indices) // 3 for q in l.parts) for l in ca.lods]
            tris = [sum(len(q.indices) // 3 for q in l.parts) for l in me.lods]
            worst, bad = _weights_match(rm, np.concatenate([q.vertices for q in ca.lods[0].parts]),
                                        np.concatenate([q.vertices for q in me.lods[0].parts]))
            blended = sum(1 for d in _eff_weights(rm, np.concatenate([q.vertices for q in ca.lods[0].parts])) if len(d) > 1)
            why = []
            if me.skeleton != ca.skeleton or len(rig.data.bones) != len(sk["bones"]):
                why.append(f"skeleton {me.skeleton!r} ({len(rig.data.bones)} bones), CA {ca.skeleton!r} ({len(sk['bones'])})")
            if [l.distance for l in me.lods] != [l.distance for l in ca.lods]:
                why.append(f"LODs {[l.distance for l in me.lods]} m, CA {[l.distance for l in ca.lods]}")
            if any(abs(a - b) > 0.05 * b for a, b in zip(tris, ca_tris)):
                why.append(f"triangles {tris}, CA {ca_tris}")
            if bad:
                why.append(f"{bad} vertices off CA's weights (worst {worst * 255:.1f}/255)")
            if why:
                problems.append(f"{unit}: " + ", ".join(why))
            notes.append(f"{unit}: {len(sk['bones'])} bones, {blended} blended vertices kept (worst "
                         f"{worst * 255:.1f}/255), {'/'.join(str(t) for t in tris)} triangles at "
                         f"{'/'.join(f'{l.distance:g}' for l in me.lods)} m")
        except Exception as exc:
            problems.append(f"{unit}: {type(exc).__name__}: {exc}")
    horses = 0
    for man in sorted(real.rglob("parts.json")):
        try:
            data = json.loads(man.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if data.get("skeleton") != "horse01":
            continue
        for mdl in data.get("models", []):
            f = man.parent / mdl["file"]
            if not f.is_file():
                continue
            p = fresh()
            bpy.ops.tw_bridge.add_pharaoh_horse_rig()
            arm = p.target_armature
            order = json.loads(arm.data[gs.ORDER_PROP])
            try:
                objs, inotes = ci.import_model(bpy.context, f, arm, slot=mdl.get("slot", ""), editable=True)
                out = OUT / f"check_real_horse_{man.parent.name}_{f.stem}.rigid_model_v2"
                rx.export_model(bpy.context, objs, arm, out, "horse01")
                ca, me = rm.read(f.read_bytes()), rm.read(out.read_bytes())
                worst, bad = _weights_match(rm, ca.lods[0].parts[0].vertices,
                                            np.concatenate([q.vertices for q in me.lods[0].parts]))
                used = sorted({int(b) for q in me.lods[0].parts for b in q.vertices["bone"][rm.weights(q.vertices) > 0]})
                why = []
                if me.skeleton != "horse01" or [l.distance for l in me.lods] != [15.0, 30.0, 45.0, 1000.0]:
                    why.append(f"skeleton {me.skeleton}, LODs {[l.distance for l in me.lods]}")
                if bad or inotes or (used and used[-1] > 44):
                    why.append(f"{bad} vertices off CA's weights (worst {worst * 255:.1f}/255), bones up to "
                               f"{used[-1] if used else '-'}, {inotes}")
                if why:
                    problems.append(f"horse {f.stem}: " + ", ".join(why))
                horses += 1
            except Exception as exc:
                problems.append(f"horse {f.stem}: {type(exc).__name__}: {exc}")
    if horses:
        notes.append(f"{horses} CA horse model(s) round-trip on the built-in horse rig (bones, weights, horse01)")
        # Weights from CA Body: a slightly bigger copy of the last body takes horse bones
        p = fresh()
        bpy.ops.tw_bridge.add_pharaoh_horse_rig()
        arm = p.target_armature
        body_man = next((m for m in sorted(real.rglob("parts.json"))
                         if any(x.get("slot", "").lower() in ("body", "horse") and (m.parent / x["file"]).is_file()
                                for x in json.loads(m.read_text(encoding="utf-8")).get("models", []))), None)
        if body_man is not None:
            refs, _n = ci.import_folder(bpy.context, body_man.parent, arm)
            src = ci.reference_objects(bpy.context, body_only=True)
            mine = src[0].copy()
            mine.data = src[0].data.copy()
            for k in list(mine.keys()):
                del mine[k]
            mine.vertex_groups.clear()
            mine.modifiers.clear()
            mine.parent = None
            mine.name = "check_my_horse"
            bpy.context.scene.collection.objects.link(mine)
            for v in mine.data.vertices:
                v.co *= 1.03
            select_only([mine], mine)
            r = bpy.ops.tw_bridge.weights_from_ca()
            gm = sorted(g.name for g in mine.vertex_groups)
            if r != {"FINISHED"} or len(gm) < 10 or not set(gm) <= set(order[:45]) \
                    or any(str(o.get(ci.SLOT, "")).lower() not in ("body", "horse") for o in src):
                problems.append(f"Weights from CA Body on a new horse: {r}, {len(gm)} bones, sources "
                                f"{[o.get(ci.SLOT) for o in src]}")
            notes.append(f"Weights from CA Body: a new horse took {len(gm)} horse bones from CA's "
                         f"{src[0].get(ci.SLOT)} only")
    if not chariots and not horses:
        notes.append(f"no chariot.json or horse parts.json under {real}")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))



# ----------------------------------------------------------------------------- check 45 (added by a separate AI, beasts)
def _as_w4(rm, parts):
    """All parts' vertices as one 4-weight array (CA's camel mixes a weighted4 body and weighted2 teeth in a LOD): each
    vertex's weights as the game reads them, back in bytes. Added by a separate AI (beasts)."""
    import numpy as np
    dt = rm.VERTEX_DTYPES[rm.VERTEX_WEIGHTED4]
    out = []
    for q in parts:
        v = q.vertices
        w = np.zeros(len(v), dt)
        w["pos"] = v["pos"]
        k = v["bone"].shape[1]
        w["bone"][:, :k] = v["bone"]
        w["weight"][:, :k] = np.clip(np.round(rm.weights(v) * 255), 0, 255).astype(np.uint8)
        out.append(w)
    return np.concatenate(out)


@check("45 oxen and camels")
def c_beasts(name):
    """Added by a separate AI (round 8, builder "beasts"; docs/designs/beasts.md). (a) Always: Add Pharaoh Ox Rig and
    Add Pharaoh Camel Rig build oxen01 (110 bones) and camel01 (53) in the built-in file's order, with the marker, the
    Target Rig and a bone table; a box on each exports with that skeleton name, CA's mount distances 15/30/45/1000 m,
    CA's attach block (ox: the horse's six names; camel: none) and reads back through Import CA Model onto the same
    bones; Add Pharaoh Horse Rig still builds horse01 with its six attach points. (b) With CA_REAL_DIR: every
    oxen01.anim / camel01.anim there builds (Add Rig from Skeleton File's path) the same rig as the built-in one (names,
    parents, heads within 0.1 mm), and every CA model on oxen01 / camel01 there imports on the built-in rig and exports
    back with its skeleton, CA's LOD distances and attach block, and every vertex's bones and weights as CA's."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    rm = importlib.import_module(ADDON + ".core.rmv2")
    gs = importlib.import_module(ADDON + ".core.game_skeleton")
    ci = importlib.import_module(ADDON + ".core.ca_import")
    rx = importlib.import_module(ADDON + ".core.rmv2_export")
    problems, notes, t0 = [], [], time.time()
    want = {"oxen01": (110, "spine_1", ["root", "spine_1", "spine_2", "head", "clav_left", "clav_right"]),
            "camel01": (53, "hump", [])}
    attach = lambda me: [rm._cstr(a[0]) if isinstance(a[0], bytes) else a[0] for a in me.lods[0].parts[0].material.attachments]   # noqa: E731

    def built_in(sk):
        p = fresh()
        r = bpy.ops.tw_bridge.add_pharaoh_mount_rig(skeleton=sk)
        return r, p.target_armature

    for sk, (n, bone, att) in want.items():
        r, arm = built_in(sk)
        order = json.loads(arm.data[gs.ORDER_PROP]) if arm else []
        if r != {"FINISHED"} or arm is None or len(order) != n or len(arm.data.bones) != n \
                or bpy.data.objects.get(f"//skeleton//{sk}") is None or rx.bone_tables().get(sk) != order:
            problems.append(f"Add Pharaoh rig {sk}: {r}, {len(order)} bones")
            continue
        bpy.ops.mesh.primitive_cube_add(size=1, location=arm.data.bones[bone].head_local + Vector((0, 0, 0.1)))
        bx = bpy.context.object
        bx.scale = (0.5, 1.2, 0.4)
        bpy.ops.object.transform_apply(scale=True)
        bx.vertex_groups.new(name=bone).add(list(range(len(bx.data.vertices))), 1.0, "REPLACE")
        bx.parent = arm
        bx.modifiers.new("Armature", "ARMATURE").object = arm
        bx.data.materials.append(bpy.data.materials.new(f"check_{sk}_box"))
        out = OUT / f"check_beasts_{sk}_box.rigid_model_v2"
        rx.export_model(bpy.context, [bx], arm, out, sk)
        me = rm.read(out.read_bytes())
        used = {order[int(b)] for b in me.lods[0].parts[0].vertices["bone"][:, 0]}
        if me.skeleton != sk or [l.distance for l in me.lods] != [15.0, 30.0, 45.0, 1000.0] or attach(me) != att \
                or used != {bone}:
            problems.append(f"{sk} box: {me.skeleton}, {[l.distance for l in me.lods]} m, attach {attach(me)}, bones {used}")
        objs, inotes = ci.import_model(bpy.context, out, arm, editable=True)
        groups = {g.name for o in objs for g in o.vertex_groups}
        if not objs or inotes or groups != {bone}:
            problems.append(f"{sk} box read back: {len(objs)} meshes, groups {groups}, {inotes}")
        notes.append(f"{sk}: {n} bones; a box on {bone} exports at {'/'.join(f'{l.distance:g}' for l in me.lods)} m, "
                     f"{len(att)} attach points, and reads back")
    p = fresh()
    bpy.ops.tw_bridge.add_pharaoh_horse_rig()
    if len(p.target_armature.data.bones) != 99 or gs.builtin_attachments("horse01") != want["oxen01"][2]:
        problems.append("Add Pharaoh Horse Rig changed")
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    if real is None or not real.is_dir():
        log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
            + (f"; problems: {problems}" if problems else ""))
        return log("INFO", name, "CA_REAL_DIR not set: CA's own oxen and camel files were not compared")
    files = 0
    for sk in want:
        for f in sorted(real.rglob(f"{sk}.anim")):
            _r, arm = built_in(sk)   # (fresh() inside: first)
            mine = gs.build_rig_from_file(bpy.context, f)
            a_b = [(b.name, b.parent.name if b.parent else "", b.head_local.copy()) for b in mine.data.bones]
            b_b = {b.name: (b.parent.name if b.parent else "", b.head_local.copy()) for b in arm.data.bones}
            worst = max((h - b_b[nm][1]).length for nm, _p, h in a_b if nm in b_b) if a_b else 1.0
            if [x[0] for x in a_b] != list(b_b) or any(b_b[nm][0] != pa for nm, pa, _h in a_b) or worst > 1e-4:
                problems.append(f"{sk}: CA's {f.name} builds another rig than the built-in one (worst {worst * 1000:.2f} mm)")
            files += 1
            notes.append(f"CA's {f.name}: the same {len(a_b)} bones as the built-in rig (worst {worst * 1000:.3f} mm)")
    models = 0
    for f in sorted(real.rglob("*.rigid_model_v2")):
        head = f.read_bytes()[:140]
        sk = head[12:140].split(b"\0", 1)[0].decode("ascii", "replace")
        if sk not in want:
            continue
        try:
            ca = rm.read(f.read_bytes())
            _r, arm = built_in(sk)
            objs, inotes = ci.import_model(bpy.context, f, arm, editable=True)
            out = OUT / f"check_beasts_real_{f.stem}.rigid_model_v2"
            rx.export_model(bpy.context, objs, arm, out, sk)
            me = rm.read(out.read_bytes())
            worst, bad = _weights_match(rm, _as_w4(rm, ca.lods[0].parts), _as_w4(rm, me.lods[0].parts))
            why = []
            if me.skeleton != sk or [l.distance for l in me.lods] != [l.distance for l in ca.lods]:
                why.append(f"skeleton {me.skeleton}, LODs {[l.distance for l in me.lods]} (CA {[l.distance for l in ca.lods]})")
            if attach(me) != attach(ca):
                why.append(f"attach {attach(me)} (CA {attach(ca)})")
            if bad or inotes:
                why.append(f"{bad} vertices off CA's weights (worst {worst * 255:.1f}/255) {inotes}")
            if why:
                problems.append(f"{f.stem}: " + ", ".join(why))
            models += 1
        except Exception as exc:
            problems.append(f"{f.stem}: {type(exc).__name__}: {exc}")
    notes.append(f"{models} CA ox/camel model(s) round-trip on the built-in rigs (skeleton, LODs, attach points, weights)"
                 if models else f"no CA ox or camel model under {real}")
    if not files:
        notes.append(f"no oxen01.anim / camel01.anim under {real}")
    # round 9 (separate AI, beastclips): the report line, lost when round 8 was merged (check 45 ran but never reported)
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))
# ----------------------------------------------------------------------------- check 42 (added by a separate AI, chariottex)
def _static_wreck(path, rmv2):
    """A bone-less wreck made here in the layout measured on CA's 49 chariot wrecks (header skeleton "building",
    material 68, static 32-byte vertices with position w 1), 2 detail levels: what "Copy chariot for Blender" copies."""
    import numpy as np
    dt = np.dtype([("pos", "<f2", 4), ("uv", "<f2", 2), ("uv2", "<f2", 2), ("normal", "u1", 4), ("tangent", "u1", 4),
                   ("bitangent", "u1", 4), ("rgba", "u1", 4)])
    m = rmv2.Model(version=7, skeleton="building")
    for level, dist in enumerate((40.0, 900.0)):
        v = np.zeros(6 - 3 * level, dt)
        v["pos"][:, 0] = np.arange(len(v)) * 0.1
        v["pos"][:, 3] = 1.0
        p = rmv2.Part(material_type=68, shader_name=b"\0" * 12)
        p.material = rmv2.Material(vertex_type=0, name="ca_wreck")
        p.material.textures = [(rmv2.TEX_DIFFUSE, "warmachines/chariot/test_chariot/tex/test_chariot_01_diffuse.dds")]
        p.raw_vertices, p.vertex_count = v.tobytes(), len(v)
        p.indices = np.arange(len(v), dtype="<u2")
        lod = rmv2.Lod(distance=dist, level=level, pad=b"\0\0\0")
        lod.parts.append(p)
        m.lods.append(lod)
    Path(path).write_bytes(rmv2.write(m))


@check("42 chariot body: your own textures and your own wreck")
def c_chariot_tex_wreck(name):
    """Added by a separate AI (round 8, builder "chariottex"; docs/designs/chariotbody.md round 8 addendum). The
    CA-shaped chariot of check 38 with a chariot.json, a diffuse .dds and a bone-less CA-style wreck (as Copy chariot
    for Blender now copies). Import CA Chariot remembers the wreck's format and sets My own textures off. Off: Export
    Chariot Body writes no textures and keeps CA's paths. On: 4 BC3 .dds per material, CA's unchanged diffuse copied
    byte for byte, every part of every detail level names its set by bare name in slots 0/1/11/3, the gloss slot kept.
    Export Wreck (the rig posed: the chariot tipped 30 degrees): a bone-less model in CA's wreck format (header
    "building", material 68, 32-byte static vertices with w 1, no attach points, matrix -1, each level's positions
    around its centre = the pivot in the material's transform), at the copied wreck's 2 detail levels, moved by the
    pose, wearing the body's textures; without a copied wreck the measured default at the chariot's 3 levels; an
    unknown wreck vertex layout and own textures without the body's are refused. With CA_REAL_DIR: every real chariot
    exports its own textures (CA's copied diffuse byte for byte; DDS headers as CA's: diffuse/specular DX10 sRGB BC3,
    normal/mask DXT5) and a wreck; where CA's own wreck is found under CA_REAL_DIR (<model>_destroyed.rigid_model_v2,
    as Copy chariot for Blender now copies it) the wreck is made from it and matches it: header, part types, detail
    levels, texture slots, no bones, positions around each level's pivot."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    from mathutils import Euler
    cb = importlib.import_module(ADDON + ".core.chariot_body")
    ct = importlib.import_module(ADDON + ".core.chariot_tex")
    cw = importlib.import_module(ADDON + ".core.chariot_wreck")
    rmv2 = importlib.import_module(ADDON + ".core.rmv2")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    dds = importlib.import_module(ADDON + ".core.dds_bc3")
    problems, notes, t0 = [], [], time.time()
    p = fresh()
    src = OUT / "check_chariot_tex_ca"
    fx = _chariot_fixture(src, rmv2, ae.write_anim)
    (src / "tex").mkdir(exist_ok=True)
    px = np.zeros((64, 64, 4), np.float32)
    px[..., 0], px[..., 3] = 0.8, 1.0
    dds.write_dds_bc3(str(src / "tex" / "test_chariot_01_diffuse.dds"), px, srgb=True)
    ca_diffuse = (src / "tex" / "test_chariot_01_diffuse.dds").read_bytes()
    _static_wreck(src / "test_chariot_01_destroyed.rigid_model_v2", rmv2)
    (src / "chariot.json").write_text(json.dumps({
        "file": "test_chariot_01.rigid_model_v2", "tech": "tech/test_chariot_01.anim", "engine": "test_engine",
        "model": "warmachines/chariot/test_chariot/test_chariot_01.rigid_model_v2",
        "textures": {"warmachines/chariot/test_chariot/tex/test_chariot_01_diffuse.dds": "tex/test_chariot_01_diffuse.dds"},
        "wreck": "warmachines/chariot/test_chariot/test_chariot_01_destroyed.rigid_model_v2",
        "wreck_file": "test_chariot_01_destroyed.rigid_model_v2"}), encoding="utf-8")
    r = bpy.ops.tw_bridge.import_ca_chariot(filepath=str(src / "chariot.json"))
    rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
    if r != {"FINISHED"} or rig is None:
        return log("FAIL", name, f"Import CA Chariot: {r}")
    info = cb.rig_info(rig)
    tpl = info.get("wreck_template") or {}
    if rig.get(ct.ROOT_PROP) is not False or tpl.get("vertex_types") != [0] or len(tpl.get("lods", [])) != 2 \
            or tpl.get("skeleton") != "building":
        problems.append(f"import: own textures {rig.get(ct.ROOT_PROP)!r}, wreck template {tpl.get('vertex_types')} "
                        f"{len(tpl.get('lods', []))} levels")
    folder = Path(p.output_dir) / "chariot"
    select_only([rig], rig)
    # off: CA's textures
    r = bpy.ops.tw_bridge.export_chariot_body(name="check_tex_off")
    off = rmv2.read((folder / "check_tex_off.rigid_model_v2").read_bytes()) if r == {"FINISHED"} else None
    if off is None or list(folder.glob("check_tex_off*.dds")) or \
            not off.lods[0].parts[0].material.texture(0).startswith("warmachines/chariot/test_chariot/"):
        problems.append(f"own textures off: {r}, dds {[f.name for f in folder.glob('check_tex_off*.dds')]}")
    # on
    rig[ct.ROOT_PROP] = True
    res = cb.export_chariot(bpy.context, rig, folder / "check_tex_on.rigid_model_v2", texture_size=256)
    on = rmv2.read((folder / "check_tex_on.rigid_model_v2").read_bytes())
    dds_files = sorted(f.name for f in folder.glob("check_tex_on*.dds"))
    tex = res.get("textures") or {}
    if len(dds_files) != 4 * len(tex.get("sets", {})) or len(tex.get("sets", {})) != 2 or sorted(tex["files"]) != dds_files:
        problems.append(f"own textures: files {dds_files}, sets {tex.get('sets')}")
    bad = [f for f in dds_files if (folder / f).read_bytes()[:4] != b"DDS "]
    if bad:
        problems.append(f"not DDS: {bad}")
    sets = set(tex.get("sets", {}).values())
    for li, l in enumerate(on.lods):
        for q in l.parts:
            names = {s: q.material.texture(s) for s in (0, 1, 11, 3)}
            pre = {n.rsplit("_", 1)[0] for n in names.values()}
            if len(pre) != 1 or not pre <= sets or any("/" in n for n in names.values()):
                problems.append(f"level {li + 1} {q.material.name}: textures {names}")
    body_set = next((v for k, v in tex.get("sets", {}).items() if "part1" in k), None)
    copied = (folder / f"{body_set}_diffuse.dds").read_bytes() if body_set else b""
    if copied != ca_diffuse:
        problems.append(f"CA's unchanged diffuse was not copied byte for byte ({len(copied)} vs {len(ca_diffuse)} bytes)")
    m = rmv2.Material(textures=[(0, "a/x_diffuse.dds"), (1, "a/x_normal.dds"), (12, "a/x_gloss_map.dds")])
    ct.point_at(m, "mine")
    if m.textures != [(0, "mine_diffuse.dds"), (1, "mine_normal.dds"), (12, "a/x_gloss_map.dds"),
                      (11, "mine_specular.dds"), (3, "mine_mask.dds")]:
        problems.append(f"point_at: {m.textures}")
    # the wreck, posed: tipped 30 degrees about the chariot's length
    rig.data.pose_position = "POSE"
    rig.pose.bones["root"].rotation_mode = "XYZ"
    rig.pose.bones["root"].rotation_euler = Euler((0, math.radians(30), 0))
    bpy.context.view_layer.update()
    select_only([rig], rig)
    r = bpy.ops.tw_bridge.export_chariot_wreck(name="check_tex_on")
    wf = folder / "check_tex_on_destroyed.rigid_model_v2"
    if r != {"FINISHED"} or not wf.is_file():
        return log("FAIL", name, f"Export Wreck: {r}; " + "; ".join(problems))
    w = rmv2.read(wf.read_bytes())
    wj = json.loads((folder / "check_tex_on_destroyed.json").read_text(encoding="utf-8"))
    if w.skeleton != "building" or [l.distance for l in w.lods] != [40.0, 900.0] or wj["format"] != "ca":
        problems.append(f"wreck header/levels: {w.skeleton!r} {[l.distance for l in w.lods]} {wj['format']}")
    ys = []
    for l in w.lods:
        for q in l.parts:
            if q.material_type != 68 or q.material.vertex_type != 0 or q.vertices is not None \
                    or len(q.raw_vertices) != 32 * q.vertex_count or q.material.attachments:
                problems.append(f"wreck part {q.material.name}: type {q.material_type}/{q.material.vertex_type}, "
                                f"{len(q.raw_vertices)} bytes for {q.vertex_count}")
                continue
            if any("/" in q.material.texture(s) for s in (0, 1, 11, 3)):
                problems.append(f"wreck part {q.material.name} does not wear your textures: {q.material.texture(0)}")
            v = np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)
            piv = np.frombuffer(q.material.transform, "<f4")
            if q.material.matrix_index != -1 or set(v["pos"][:, 3].astype(float)) != {1.0} \
                    or not np.allclose(piv[3:], np.frombuffer(rmv2.Material.identity_transform(), "<f4")[3:]):
                problems.append(f"wreck part {q.material.name}: matrix {q.material.matrix_index}, w "
                                f"{set(v['pos'][:, 3].astype(float))}, transform {piv[:6]}")
            ys.append((v["pos"][:, :3].astype(float), piv[:3].astype(float)))
    for li, l in enumerate(w.lods):   # each level's positions sit around its own centre (the pivot)
        k0 = sum(len(x.parts) for x in w.lods[:li])
        allp = np.concatenate([a for a, _pv in ys[k0:k0 + len(l.parts)]])
        if np.abs((allp.min(0) + allp.max(0)) / 2).max() > 0.01:
            problems.append(f"wreck level {li + 1} not around its pivot: centre {((allp.min(0) + allp.max(0)) / 2).round(3)}")
    pts = np.concatenate([a + pv for a, pv in ys[:len(w.lods[0].parts)]]) if ys else np.zeros((1, 3))
    body = np.concatenate([q.vertices["pos"][:, :3].astype(float) for q in on.lods[0].parts])
    tilt = float(np.abs((pts.max(0) - pts.min(0)) - (body.max(0) - body.min(0))).max())
    if tilt < 0.05:
        problems.append(f"the wreck did not follow the pose (width change {tilt:.3f} m)")
    # guessed default, refusals
    info2 = dict(info)
    info2.pop("wreck_template", None)
    rig[cb.PROP] = json.dumps(info2)
    g = cw.export_wreck(bpy.context, rig, folder, "check_tex_on")
    gm = rmv2.read(Path(g["path"]).read_bytes())
    if g["format"] != "measured" or [l.distance for l in gm.lods] != [l.distance for l in fx["ca"].lods] \
            or {q.material_type for l in gm.lods for q in l.parts} != {68} or gm.skeleton != "building":
        problems.append(f"default wreck: {g['format']}, {gm.skeleton!r}, {[l.distance for l in gm.lods]}")
    info3 = dict(info)
    info3["wreck_template"] = dict(tpl, vertex_types=[4])
    rig[cb.PROP] = json.dumps(info3)
    try:
        cw.export_wreck(bpy.context, rig, folder, "check_tex_on")
        problems.append("a wreck vertex layout 4 was not refused")
    except cw.WreckError as exc:
        notes.append(f"layout 4 refused: '{str(exc)[:50]}...'")
    rig[cb.PROP] = json.dumps(info)
    try:
        cw.export_wreck(bpy.context, rig, folder, "check_no_body")
        problems.append("own textures without the body's json was not refused")
    except cw.WreckError:
        pass
    notes.append(f"textures {dds_files[:4]}...; wreck {[q.vertex_count for l in w.lods for q in l.parts]} vertices at "
                 f"{[l.distance for l in w.lods]} m, tilt {tilt:.2f} m; default at {[l.distance for l in gm.lods]} m")
    # CA's real chariots (optional)
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    if real and real.is_dir():
        done = []
        import shutil
        for cj0 in sorted(real.rglob("chariot.json")):
            # CA's wreck: named in chariot.json (Copy chariot for Blender, round 8), or found anywhere under CA_REAL_DIR
            man0 = json.loads(cj0.read_text(encoding="utf-8"))
            mstem = Path(man0.get("file", "x")).stem
            ca_wreck = (cj0.parent / man0["wreck_file"]) if man0.get("wreck_file") else \
                next(iter(sorted(real.rglob(f"{mstem}_destroyed.rigid_model_v2"))), None)
            cj = cj0
            if ca_wreck is not None and not man0.get("wreck_file"):   # a copy of the folder with the wreck in it
                tmpd = OUT / "check_real_tex_src" / cj0.parent.name
                if tmpd.exists():
                    shutil.rmtree(tmpd)
                shutil.copytree(cj0.parent, tmpd)
                shutil.copy(ca_wreck, tmpd / ca_wreck.name)
                cj = tmpd / "chariot.json"
                cj.write_text(json.dumps(dict(man0, wreck_file=ca_wreck.name)), encoding="utf-8")
            fresh()
            bpy.ops.tw_bridge.import_ca_chariot(filepath=str(cj))
            rg = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
            if rg is None:
                problems.append(f"{cj.parent.name}: import failed")
                continue
            rg[ct.ROOT_PROP] = True
            out = OUT / "check_real_tex" / cj.parent.name
            stem = cj.parent.name[:40]
            rs = cb.export_chariot(bpy.context, rg, out / f"{stem}.rigid_model_v2", texture_size=256)
            mm = rmv2.read((out / f"{stem}.rigid_model_v2").read_bytes())
            ca = rmv2.read((cj.parent / man0["file"]).read_bytes())
            gloss_ok = all(q.material.texture(12) == c.material.texture(12) for q, c in zip(mm.lods[0].parts, ca.lods[0].parts))
            names_ok = all("/" not in q.material.texture(s) for l in mm.lods for q in l.parts for s in (0, 1, 11, 3))
            man = json.loads(cj.read_text(encoding="utf-8"))
            same = None
            for gp, rel in (man.get("textures") or {}).items():
                if gp.endswith("_diffuse.dds") and (cj.parent / rel).is_file():
                    base = gp.rsplit("/", 1)[-1]
                    for q, c in zip(mm.lods[0].parts, ca.lods[0].parts):
                        if c.material.texture(0).rsplit("/", 1)[-1] == base:
                            same = (out / q.material.texture(0)).read_bytes() == (cj.parent / rel).read_bytes()
            heads = {}
            for f in rs["textures"]["files"]:
                d = (out / f).read_bytes()[:132]
                heads[f.rsplit("_", 1)[-1]] = (d[84:88], struct.unpack_from("<I", d, 128)[0] if d[84:88] == b"DX10" else None)
            want = {"diffuse.dds": (b"DX10", 78), "specular.dds": (b"DX10", 78), "normal.dds": (b"DXT5", None),
                    "mask.dds": (b"DXT5", None)}
            if any(heads.get(k) != v for k, v in want.items()):
                problems.append(f"{cj0.parent.name}: texture formats {heads}")
            rg.data.pose_position = "REST"
            wr = cw.export_wreck(bpy.context, rg, out, stem)
            wm = rmv2.read(Path(wr["path"]).read_bytes())
            if not gloss_ok or not names_ok or same is False or not wm.lods:
                problems.append(f"{cj0.parent.name}: gloss kept {gloss_ok}, bare names {names_ok}, CA diffuse copied "
                                f"{same}, wreck levels {len(wm.lods)}")
            vs = ""
            if ca_wreck is not None:
                cw_m = rmv2.read(ca_wreck.read_bytes())
                diff = []
                if wm.skeleton != cw_m.skeleton or wr["format"] != "ca":
                    diff.append(f"header {wm.skeleton!r} vs {cw_m.skeleton!r} ({wr['format']})")
                if [l.distance for l in wm.lods] != [l.distance for l in cw_m.lods]:
                    diff.append(f"levels {[l.distance for l in wm.lods]} vs {[l.distance for l in cw_m.lods]}")
                types = lambda mm: {(q.material_type, q.material.vertex_type, q.material.matrix_index,
                                     len(q.material.attachments), bytes(q.shader_name)) for l in mm.lods for q in l.parts}
                if types(wm) != types(cw_m):
                    diff.append(f"parts {types(wm)} vs {types(cw_m)}")
                if any(len(q.raw_vertices) != 32 * q.vertex_count for l in wm.lods for q in l.parts):
                    diff.append("vertex size")
                ca_slots = sorted({s for l in cw_m.lods for q in l.parts for s, _t in q.material.textures})
                our_slots = sorted({s for l in wm.lods for q in l.parts for s, _t in q.material.textures})
                if ca_slots != our_slots:
                    diff.append(f"texture slots {our_slots} vs CA {ca_slots}")
                if diff:
                    problems.append(f"{cj0.parent.name}: wreck differs from CA's: {diff}")
                vs = f" (matches CA's wreck: {cw_m.skeleton!r}, {len(cw_m.lods)} levels)"
            done.append(f"{cj0.parent.name.split('_')[-2]}: {len(rs['textures']['files'])} dds"
                        + (", CA diffuse byte-identical" if same else "")
                        + f", wreck {sum(q.vertex_count for q in wm.lods[0].parts):,} v{vs}")
        notes.append("real: " + "; ".join(done) if done else f"no chariot.json under {real}")
    else:
        notes.append("CA_REAL_DIR not set: real chariots skipped")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))

# ----------------------------------------------------------------------------- check 41 (added by a separate AI, horseanim)
def _horse_gait(sk, n, speed, swing_deg=20.0, start=None):
    """Added by a separate AI (builder "horseanim"). A synthetic horse01 clip standing in for CA's (none was read yet):
    every bone at its bind pose, the animroot travelling forward (+z) at `speed`, the legs swinging in a walk's
    pattern, the hips bobbing, the neck nodding. (bones, frames) as anim_export.write_anim takes them."""
    import math as _m
    bones = [tuple(b) for b in sk["bones"]]
    names = [b[0] for b in bones]
    phase = {"upperarm_left": 0.0, "lowerarm_left": 0.0, "leg_right_0": 0.25, "leg_right_1": 0.25,
             "upperarm_right": 0.5, "lowerarm_right": 0.5, "leg_left_0": 0.75, "leg_left_1": 0.75,
             "neck_0": 0.0, "tail_0": 0.3}
    frames = []
    t0 = start if start is not None else (0.0, 0.0, 0.0)   # CA's horse clips start at the origin (measured)
    for k in range(n):
        u = k / (n - 1)
        fr = []
        for nm in names:
            t, q = sk["bind"][nm]
            t, q = list(t), list(q)
            if nm == "animroot":
                t = [t0[0], t0[1], t0[2] + speed * u * (n - 1) / 20.0]
            elif nm == "root":
                t[1] += 0.03 * _m.sin(4 * _m.pi * u)
            elif nm in phase:
                a = _m.radians(swing_deg if nm != "neck_0" else 6.0) * _m.sin(2 * _m.pi * (u + phase[nm])) / 2
                rx = (_m.sin(a), 0.0, 0.0, _m.cos(a))   # a turn about the bone's own x, times its bind rotation
                x1, y1, z1, w1 = q
                x2, y2, z2, w2 = rx
                q = [w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2]
            fr.append((tuple(t), tuple(q)))
        frames.append(fr)
    return bones, frames


def _quadruped_rig(name="check_quad_src"):
    """Added by a separate AI (builder "horseanim"). A small four-legged rig as another animation pack names it
    (pelvis, spine, neck, head, tail, thigh/shin/hoof, upper_arm/forearm/hoof, .L/.R), facing -y, z up, with a walk:
    the hips travel 1.5 m along -y, the legs swing."""
    arm = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(obj)
    select_only([obj], obj)
    bpy.ops.object.mode_set(mode="EDIT")
    E = {}

    def b(n, h, t, par=None):
        e = arm.edit_bones.new(n)
        e.head, e.tail = h, t
        if par:
            e.parent = E[par]
        E[n] = e
    b("pelvis", (0, 0.6, 1.3), (0, 0.3, 1.32))
    b("spine.001", (0, 0.3, 1.32), (0, -0.1, 1.35), "pelvis")
    b("spine.002", (0, -0.1, 1.35), (0, -0.5, 1.4), "spine.001")
    b("neck", (0, -0.5, 1.4), (0, -0.8, 1.75), "spine.002")
    b("head", (0, -0.8, 1.75), (0, -1.2, 1.6), "neck")
    b("tail.001", (0, 0.65, 1.3), (0, 0.8, 1.0), "pelvis")
    b("tail.002", (0, 0.8, 1.0), (0, 0.85, 0.7), "tail.001")
    for s, x in (("L", 0.18), ("R", -0.18)):
        b(f"thigh.{s}", (x, 0.55, 1.2), (x, 0.5, 0.75), "pelvis")
        b(f"shin.{s}", (x, 0.5, 0.75), (x, 0.6, 0.3), f"thigh.{s}")
        b(f"hind_hoof.{s}", (x, 0.6, 0.3), (x, 0.58, 0.0), f"shin.{s}")
        b(f"shoulder.{s}", (x * 0.6, -0.45, 1.35), (x, -0.5, 1.1), "spine.002")
        b(f"upper_arm.{s}", (x, -0.5, 1.1), (x, -0.45, 0.7), f"shoulder.{s}")
        b(f"forearm.{s}", (x, -0.45, 0.7), (x, -0.47, 0.3), f"upper_arm.{s}")
        b(f"front_hoof.{s}", (x, -0.47, 0.3), (x, -0.5, 0.0), f"forearm.{s}")
    bpy.ops.object.mode_set(mode="OBJECT")
    act = bpy.data.actions.new("check_quad_walk")
    obj.animation_data_create()
    obj.animation_data.action = act
    from mathutils import Quaternion as _Q
    for f in range(1, 31):
        u = (f - 1) / 29
        pb = obj.pose.bones["pelvis"]
        pb.rotation_mode = "QUATERNION"
        pb.location = (0, 0, 0)
        pb.keyframe_insert("location", frame=f)
        # the hips travel 1.5 m forward (-y in the world; the bone's local axes: y along the bone, which points +y-ish)
        pb.matrix = obj.matrix_world.inverted() @ (__import__("mathutils").Matrix.Translation((0, -1.5 * u, 0.02 * math.sin(4 * math.pi * u)))
                                                   @ (obj.matrix_world @ obj.data.bones["pelvis"].matrix_local))
        pb.keyframe_insert("location", frame=f)
        pb.keyframe_insert("rotation_quaternion", frame=f)
        for nm, ph in (("thigh.L", 0.75), ("thigh.R", 0.25), ("upper_arm.L", 0.0), ("upper_arm.R", 0.5)):
            q = obj.pose.bones[nm]
            q.rotation_mode = "QUATERNION"
            q.rotation_quaternion = _Q((1, 0, 0), math.radians(25) * math.sin(2 * math.pi * (u + ph)))
            q.keyframe_insert("rotation_quaternion", frame=f)
    return obj, act


@check("41 horse clips of your own (Who moves: Horse)")
def c_horse_anim(name):
    """Added by a separate AI (builder "horseanim", roadmap D10 P3 part P1, docs/designs/horseanim.md). No CA horse clip
    was on the build machine, so a synthetic one is written on the real horse01 skeleton the add-on carries (a walk:
    the animroot travels 1.3 m/s, the legs swing). On Add Pharaoh Horse Rig's rig: Import CA Horse Clip makes it an
    action; Export Pharaoh Animation with Who moves: Horse writes it back unchanged (16-bit rounding); with the neck and
    hips edited it keeps CA's length and animroot on every frame exactly, the edit in the clip; a changed frame range is
    refused, and so are Horse on the soldier rig, Foot on the horse rig and Batch Retarget with Horse. clips.json marks
    horse01 and the role. A small quadruped rig from another pack is matched (4 legs and their sides, hips, neck, head,
    tail) and Retarget Quadruped Clip brings its walk onto the horse rig, exported as Horse without a CA source.
    CA_REAL_DIR with CA's horse clips (copied by the editor into clips/ next to parts.json, or CA's own
    animations/battle/horse01 folders): up to 12 round-trip too (hr1_trot_01 is CA's one version 5 horse clip).
    The editor's part (the horse table, fitting to CA's slots) is tested in phar_scan/test_horse_anim.py."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Quaternion
    t0 = time.time()
    ae = importlib.import_module(ADDON + ".core.anim_export")
    gs = importlib.import_module(ADDON + ".core.game_skeleton")
    hc = importlib.import_module(ADDON + ".core.horse_clip")
    p = fresh()
    problems, notes = [], []
    r = bpy.ops.tw_bridge.add_pharaoh_horse_rig()
    rig = p.target_armature
    sk = gs.builtin_skeleton("horse01")
    ca_dir = OUT / "check_horse_anim_ca"
    ca_dir.mkdir(parents=True, exist_ok=True)
    bones, frames = _horse_gait(sk, 27, 1.3)
    ca_path = ca_dir / "hr1_walk_01.anim"
    ae.write_anim(ca_path, "horse01", bones, frames)
    ca = ae.read_anim(ca_path.read_bytes())
    folder = OUT / "anims" / "pharaoh"

    def q(v):
        return Quaternion((v[3], v[0], v[1], v[2]))

    def diff(a, b):   # worst translation (m) and rotation (deg) between two clips, frame by frame, bone by bone
        dt = dr = 0.0
        for fa, fb in zip(a["frames"], b["frames"]):
            for (ta, qa), (tb, qb) in zip(fa, fb):
                dt = max(dt, (Vector(ta) - Vector(tb)).length)
                dr = max(dr, math.degrees(q(qa).rotation_difference(q(qb)).angle) % 360)
        return dt, dr if dr <= 180 else 360 - dr

    def op(fn, **kw):   # an operator that refuses reports an error, which bpy.ops raises
        try:
            return fn(**kw)
        except RuntimeError:
            return {"CANCELLED"}

    def export_horse():
        select_only([rig], rig)
        res = op(bpy.ops.tw_bridge.export_pharaoh_anim)
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]} \
            if (folder / "clips.json").is_file() else {}
        return res, listed
    # (a) import
    r1 = bpy.ops.tw_bridge.import_ca_horse_clip(filepath=str(ca_path))
    act = rig.animation_data.action if rig.animation_data else None
    src = hc.source_of(act)
    if r != {"FINISHED"} or r1 != {"FINISHED"} or act is None or p.clip_body != "HORSE" or not src or src["frames"] != 27:
        problems.append(f"import: rig {r}, import {r1}, action {act}, who moves {p.clip_body}, source {bool(src)}")
        return log("FAIL", name, "; ".join(problems))
    # (b) unchanged round trip
    act.name = "check_horse_walk_same"
    r2, listed = export_horse()
    same = ae.read_anim((folder / "check_horse_walk_same.anim").read_bytes())
    dt, dr = diff(ca, same)
    entry = listed.get("check_horse_walk_same.anim") or {}
    if r2 != {"FINISHED"} or same["skeleton"] != "horse01" or same["bones"] != ca["bones"] or len(same["frames"]) != 27 \
            or dt > 1e-4 or dr > 0.05:
        problems.append(f"unchanged export: {r2}, {same['skeleton']}, {len(same['frames'])} frames, worst {dt * 1000:.3f} mm "
                        f"{dr:.3f} deg")
    if entry.get("role") != "walk" or entry.get("skeleton") != "horse01" or not (entry.get("horse") or {}).get("kept_path"):
        problems.append(f"clips.json entry {({k: entry.get(k) for k in ('role', 'skeleton', 'horse')})}")
    notes.append(f"CA walk round trip: {len(same['frames'])} frames, within {dt * 1000:.3f} mm / {dr:.3f} deg")
    # (c) edited: a prouder neck, the hips raised a little (a rear); animroot moved too, to see it put back
    for f in range(1, 28):
        bpy.context.scene.frame_set(f)
        for bn, ang, lift in (("neck_0", -15.0, 0.0), ("root", 0.0, 0.05), ("animroot", 0.0, 0.3)):
            pb = rig.pose.bones[bn]
            pb.rotation_quaternion = pb.rotation_quaternion @ Quaternion((1, 0, 0), math.radians(ang))
            pb.location = pb.location + Vector((0, lift, 0))
            pb.keyframe_insert("rotation_quaternion", frame=f)
            pb.keyframe_insert("location", frame=f)
    act.name = "check_horse_walk_proud"
    r3, listed = export_horse()
    ed = ae.read_anim((folder / "check_horse_walk_proud.anim").read_bytes())
    root_err = max((Vector(a[0][0]) - Vector(b[0][0])).length + (1 - abs(q(a[0][1]).dot(q(b[0][1]))))
                   for a, b in zip(ca["frames"], ed["frames"]))
    ni = [n for n, _ in ca["bones"]].index("neck_0")
    neck = max(math.degrees(q(a[ni][1]).rotation_difference(q(b[ni][1])).angle) for a, b in zip(ca["frames"], ed["frames"]))
    neck = 360 - neck if neck > 180 else neck
    if r3 != {"FINISHED"} or len(ed["frames"]) != 27 or root_err > 1e-4 or not 10 < neck < 20:
        problems.append(f"edited export: {r3}, {len(ed['frames'])} frames, animroot off CA's by {root_err:.5f}, neck "
                        f"turned {neck:.1f} deg (want about 15)")
    notes.append(f"edited walk: 27 frames, animroot = CA's (worst {root_err:.1e}), neck {neck:.1f} deg prouder")
    # (d) a longer action is refused
    pb = rig.pose.bones["neck_0"]
    pb.keyframe_insert("rotation_quaternion", frame=31)
    before = (folder / "check_horse_walk_proud.anim").read_bytes()
    r4, _l = export_horse()
    if r4 != {"CANCELLED"} or (folder / "check_horse_walk_proud.anim").read_bytes() != before:
        problems.append(f"a 31-frame edit of a 27-frame CA clip was not refused ({r4})")
    for fc in [fc for fc in hc_fcurves(act) if fc.data_path.startswith('pose.bones["neck_0"]')]:
        for kp in [k for k in fc.keyframe_points if k.co.x > 27.5]:
            fc.keyframe_points.remove(kp)
    # (e) wrong pairings refused
    p.clip_body = "FOOT"
    r5, _l = export_horse()
    p.clip_body = "HORSE"
    p.batch_input_dir = str(ca_dir)
    r6 = op(bpy.ops.tw_bridge.batch_retarget)
    soldier = bpy.ops.tw_bridge.add_pharaoh_rig() and p.target_armature
    if soldier is not None and soldier.animation_data is None:
        soldier.animation_data_create()
    if soldier is not None:
        soldier.animation_data.action = bpy.data.actions.new("check_horse_on_soldier")
        soldier.pose.bones["root"].keyframe_insert("location", frame=1)
        soldier.pose.bones["root"].keyframe_insert("location", frame=5)
    select_only([soldier], soldier)
    r7 = op(bpy.ops.tw_bridge.export_pharaoh_anim)
    p.clip_body = "FOOT"
    r8 = op(bpy.ops.tw_bridge.export_pharaoh_anim)
    foot = ae.read_anim((folder / "check_horse_on_soldier.anim").read_bytes()) if r8 == {"FINISHED"} else {}
    if r5 != {"CANCELLED"} or r6 != {"CANCELLED"} or r7 != {"CANCELLED"} or foot.get("skeleton") != "humanoid01" \
            or len(foot.get("bones", [])) != 72:
        problems.append(f"refusals: Foot on the horse rig {r5}, batch with Horse {r6}, Horse on the soldier rig {r7}; "
                        f"Foot on the soldier rig {r8} {foot.get('skeleton')}")
    notes.append("refused: a longer action, Foot on the horse rig, Horse on the soldier rig, Batch with Horse; a soldier "
                 "clip still exports as humanoid01")
    # (f) another quadruped: matched and retargeted, exported without a CA source
    p.target_armature = rig
    p.clip_body = "HORSE"
    quad, qact = _quadruped_rig()
    bones_q = [{"name": b.name, "parent": b.parent.name if b.parent else "", "head": tuple(quad.matrix_world @ b.head_local),
                "tail": tuple(quad.matrix_world @ b.tail_local)} for b in quad.data.bones]
    m = hc.match_quadruped(bones_q)
    want = {"upperarm_left": "upper_arm.L", "upperarm_right": "upper_arm.R", "leg_left_0": "thigh.L",
            "leg_right_0": "thigh.R", "root": "pelvis", "head": "head", "tail_0": "tail.001",
            "toe_left_0": "hind_hoof.L", "finger_middle_right_0": "front_hoof.R"}
    wrong = {k: (m["map"].get(k), v) for k, v in want.items() if m["map"].get(k) != v}
    if wrong or m["missing"]:
        problems.append(f"quadruped match: wrong {wrong}, missing {m['missing']}, notes {m['notes']}")
    p.source_armature = quad
    select_only([rig], rig)
    r9 = op(bpy.ops.tw_bridge.retarget_quadruped)
    ract = rig.animation_data.action if rig.animation_data else None
    ract.name = "check_horse_from_quad"
    r10, listed = export_horse()
    rq = ae.read_anim((folder / "check_horse_from_quad.anim").read_bytes()) if r10 == {"FINISHED"} else {"frames": []}
    e2 = listed.get("check_horse_from_quad.anim") or {}
    travel = (Vector(rq["frames"][-1][0][0]) - Vector(rq["frames"][0][0][0])) if rq["frames"] else Vector()
    li = [n for n, _ in sk["bones"]].index("leg_left_0")
    swing = max((math.degrees(q(a[li][1]).rotation_difference(q(rq["frames"][0][li][1])).angle) for a in rq["frames"]),
                default=0)
    swing = 360 - swing if swing > 180 else swing
    if r9 != {"FINISHED"} or r10 != {"FINISHED"} or len(rq["frames"]) != 30 or travel.z < 1.0 or abs(travel.x) > 0.2 \
            or swing < 20 or (e2.get("horse") or {}).get("kept_path") is not False \
            or not -0.1 < ((e2.get("horse") or {}).get("hoof_low_m") or -9) < 0.25:
        problems.append(f"retarget: {r9}, export {r10}, {len(rq['frames'])} frames, travel {tuple(round(x, 2) for x in travel)}"
                        f", left hind leg swings {swing:.0f} deg, clips.json horse {e2.get('horse')}")
    notes.append(f"quadruped rig matched ({len(m['map'])} horse bones), retargeted walk travels {travel.z:.2f} m forward "
                 f"(the source's 1.5 m by hip height), hind leg swings {swing:.0f} deg, lowest hoof "
                 f"{(e2.get('horse') or {}).get('hoof_low_m')} m")
    # (g) CA's own horse clips, when the editor copied some (CA_REAL_DIR)
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    got = sorted(real.rglob("clips/*.anim")) if real and real.is_dir() else []
    if real and real.is_dir():   # or CA's own folders (animations/battle/horse01/...), e.g. the extracted mount samples
        loose = sorted(x for x in real.rglob("*.anim") if "horse01" in x.parts and "battle" in x.parts)
        pick = [x for x in loose if x.stem in ("hr1_walk_01", "hr1_trot_01", "hr1_gallop_01", "hr1_jumping_attack_01",
                                                "hr1_stand_01", "hr1_attack_05")]
        got += pick + [x for x in loose if x not in pick][:max(0, 12 - len(pick))]
    worst = (0.0, 0.0)
    for f in got[:12]:
        p.target_armature = rig
        rr = op(bpy.ops.tw_bridge.import_ca_horse_clip, filepath=str(f))
        a = rig.animation_data.action
        a.name = "check_real_" + f.stem
        rx, _l = export_horse()
        if rr != {"FINISHED"} or rx != {"FINISHED"}:
            problems.append(f"CA's {f.name}: import {rr}, export {rx}")
            continue
        mine = ae.read_anim((folder / (ae.safe(a.name) + ".anim")).read_bytes())
        caf = hc.read_clip(f.read_bytes())   # CA's hr1_trot_01 is version 5
        full = {"frames": [[(t if t is not None else sk["bind"][n][0], qq if qq is not None else sk["bind"][n][1])
                            for (n, _p), (t, qq) in zip(caf["bones"], fr)] for fr in caf["frames"]]}
        order = [n for n, _ in caf["bones"]]
        mine_sub = {"frames": [[fr[[n for n, _ in mine["bones"]].index(n)] for n in order] for fr in mine["frames"]]}
        d = diff(full, mine_sub)
        worst = (max(worst[0], d[0]), max(worst[1], d[1]))
        if len(mine["frames"]) != len(caf["frames"]) or d[0] > 1e-3 or d[1] > 0.1:
            problems.append(f"CA's {f.name}: {len(mine['frames'])}/{len(caf['frames'])} frames, {d[0] * 1000:.2f} mm {d[1]:.2f} deg")
    notes.append(f"CA's own horse clips: {len(got[:12])} round-tripped (incl. {', '.join(x.stem for x in got[:3])}; worst {worst[0] * 1000:.2f} mm, {worst[1]:.3f} deg)"
                 if got else "no CA horse clips under CA_REAL_DIR (clips/*.anim): synthetic CA walk only")
    p.clip_body = "FOOT"
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


def hc_fcurves(action):
    """Added by a separate AI (builder "horseanim"): an action's F-curves (Blender 4.4+ layered actions and older)."""
    out = list(getattr(action, "fcurves", None) or [])
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out += list(bag.fcurves)
    return out


# ----------------------------------------------------------------------------- check 43 (added by a separate AI, horsearcher)
@check("43 horse archers and javelin riders (a rider's shot)")
def c_horse_archer(name):
    """Added by a separate AI (builder "horsearcher", round 8; docs/designs/horsearcher.md). (a) The weapon types Horse
    archer and Javelin rider set their weapon set and Who moves = Rider, name the CA unit to copy, and ask for a whole
    shot from the saddle; Bow with Who moves = Rider asks for it too and no longer says riders take no shooting; a
    'Standing Draw Arrow' ticks the shot on a rider's list. (b) A fire clip with a RELEASE marker exported with Who moves
    = Rider keeps the marker's release (the same as the Foot export) and is seated (hips at the saddle, legs in CA's
    seat, the animroot still); clips.json has role fire, seat rider, release marked. (c) Without the marker, a sideways
    bow shot (the Mixamo walk) with Face the Shot Forward on is turned BEFORE seating: turned_deg as on foot, the seat
    still square (legs in the seat pose), the release the same as the Foot export's guess, the shot forward. (d) A draw
    clip (aim) exported as Rider is a fire clip with a release; as Foot it stays aim. (The editor's part, seating and
    turning the shot to CA's four directions, is tested in phar_scan/test_horsearcher.py.)"""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Quaternion
    pre = importlib.import_module(ADDON + ".core.presets")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    rd = importlib.import_module(ADDON + ".core.rider")
    cc = importlib.import_module(ADDON + ".core.clip_checks")
    problems, notes = [], []
    t0 = time.time()
    # (a) the weapon types
    p = fresh()
    for key, kind in (("HORSE_ARCHER", "bow"), ("JAVELIN_RIDER", "javelin")):
        entry = pre.PRESETS[key]
        p.clip_body = "FOOT"
        p.unit_preset = key
        fire = [it for it in pre.shopping(key) if it["role"] == "fire" and it["needed"]]
        txt = pre.plain_list(key)
        if p.weapon_set != entry["weapon_set"] or p.clip_body != "RIDER" or not fire \
                or entry["copy_from"]["unit"] not in txt or "(rider)" not in txt:
            problems.append(f"{key}: Weapon {p.weapon_set}, Who moves {p.clip_body}, fire lines {len(fire)}")
        notes.append(f"{key} -> {entry['copy_from']['name']} ({entry['copy_from']['table']})")
    bow_rider = pre.plain_list("BOW", body="RIDER")
    if "take no shooting" in bow_rider or "whole shot from the saddle" not in bow_rider:
        problems.append("Bow + Rider list still refuses shooting")
    folder_dl = OUT / "horsearcher_clips"
    folder_dl.mkdir(parents=True, exist_ok=True)
    (folder_dl / "Standing Draw Arrow.fbx").write_bytes(b"")
    ticks = [it["have"] for it in pre.checklist(folder_dl, "HORSE_ARCHER", ae.role_of) if it["role"] == "fire" and it["needed"]]
    if ticks != [["Standing Draw Arrow.fbx"]]:
        problems.append(f"'Standing Draw Arrow' doesn't tick the rider's shot: {ticks}")
    p.unit_preset = "SWORD_SHIELD"
    p.clip_body = "FOOT"
    if not need(TW_RIG_GLTF, MIXAMO_FBX):
        notes.append("TW_RIG_GLTF / MIXAMO_FBX not set: exports not run")
        return log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
                   + (f"; problems: {problems}" if problems else ""))
    # (b)-(d) exports
    p.unit_preset = "BOW"
    p.clip_body = "FOOT"
    p.in_place_anim = True
    tgt = arm_of(import_any(TW_RIG_GLTF))
    src = arm_of(import_any(MIXAMO_FBX))
    if not (src.animation_data and src.animation_data.action):
        return log("SKIP", name, "the Mixamo FBX has no animation")
    p.source_armature, p.target_armature = src, tgt
    bpy.ops.tw_bridge.auto_align()
    bpy.ops.tw_bridge.retarget_anim()
    act = tgt.animation_data.action
    folder = OUT / "anims" / "pharaoh"
    f0 = int(round(act.frame_range[0]))

    def export(stem, body):
        p.clip_body = body
        act.name = stem + "_TW"
        select_only([tgt], tgt)
        r = bpy.ops.tw_bridge.export_pharaoh_anim()
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]}
        return r, listed.get(stem + ".anim") or {}, ae.read_anim((folder / (stem + ".anim")).read_bytes())

    def q(v):
        return Quaternion((v[3], v[0], v[1], v[2]))

    def seated(clip):
        names = [n for n, _p in clip["bones"]]
        legs = max(1 - abs(q(fr[names.index(b)][1]).dot(q(rd.SEAT_ROT[b]))) for fr in clip["frames"]
                   for b in ("upperleg_left", "upperleg_right", "lowerleg_left", "lowerleg_right"))
        hips = [fr[names.index("root")][0][1] for fr in clip["frames"]]
        root = max(Vector(fr[0][0]).length + (1 - abs(q(fr[0][1]).w)) for fr in clip["frames"])
        return legs < 1e-4 and all(abs(h - rd.SEAT_HIPS[0][1]) < 0.02 for h in hips) and root < 1e-4, \
            f"legs {legs:.1e}, hips {min(hips):.2f}-{max(hips):.2f} m, animroot {root:.1e}"
    # (b) a marked release
    p.missile_face_forward = False
    act.pose_markers.new("RELEASE").frame = f0 + 12
    rb1, foot, _fa = export("check_ha_fire_marked", "FOOT")
    rb2, ride, ra = export("check_ha_fire_marked", "RIDER")
    ok, how = seated(ra)
    if rb1 != {"FINISHED"} or rb2 != {"FINISHED"} or not ok or ride.get("release_how") != "marked" \
            or abs((ride.get("release") or -1) - (foot.get("release") or -2)) > 1e-3 or ride.get("role") != "fire" \
            or ride.get("seat") != "rider":
        problems.append(f"marked: foot {foot.get('release')} rider {ride.get('release')} ({ride.get('release_how')}), role "
                        f"{ride.get('role')}, seat {ride.get('seat')}; {how}")
    notes.append(f"RELEASE marker kept through seating ({ride.get('release')} s, foot {foot.get('release')} s); {how}")
    for m in list(act.pose_markers):
        act.pose_markers.remove(m)
    # (c) a guessed release and Face the Shot Forward, before seating
    p.missile_face_forward = True
    rc1, foot, _fa = export("check_ha_fire_guess", "FOOT")
    rc2, ride, ra = export("check_ha_fire_guess", "RIDER")
    ok, how = seated(ra)
    shot = ((ride.get("checks") or {}).get("missile") or {}).get("shot") or {}
    again = cc.missile(ra["bones"], ra["frames"], "fire", "bow", ride.get("release"))
    if rc1 != {"FINISHED"} or rc2 != {"FINISHED"} or not ok or ride.get("release_how") != "guessed" \
            or abs((ride.get("release") or -1) - (foot.get("release") or -2)) > 1e-3 \
            or abs((ride.get("turned_deg") or 0) - (foot.get("turned_deg") or 0)) > 0.2 or not foot.get("turned_deg") \
            or abs(shot.get("deg", 99)) > cc.SHOT_DEG or abs((again.get("shot") or {}).get("deg", 99)) > cc.SHOT_DEG:
        problems.append(f"guessed: foot {foot.get('release')} turned {foot.get('turned_deg')}; rider {ride.get('release')} "
                        f"turned {ride.get('turned_deg')}, shot {shot}, written clip {again.get('shot')}; {how}")
    notes.append(f"sideways shot turned {ride.get('turned_deg')} deg before seating (foot {foot.get('turned_deg')}), seat "
                 f"square, shot {shot.get('deg')} deg, release {ride.get('release')} s as on foot")
    # (d) a draw clip on a rider is a whole shot
    p.missile_face_forward = False
    rd1, foot, _fa = export("check_ha_draw_arrow", "FOOT")
    rd2, ride, _ra = export("check_ha_draw_arrow", "RIDER")
    if rd1 != {"FINISHED"} or rd2 != {"FINISHED"} or foot.get("role") != "aim" or ride.get("role") != "fire" \
            or "release" not in ride:
        problems.append(f"draw clip: foot role {foot.get('role')}, rider role {ride.get('role')} release {ride.get('release')}")
    notes.append(f"a draw clip: foot '{foot.get('role')}', rider '{ride.get('role')}' out at {ride.get('release')} s")
    p.clip_body = "FOOT"
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 47 (added by a separate AI, beastclips)
def _beast_gait(sk, n, speed, phase, start=None):
    """Added by a separate AI (builder "beastclips", round 9). A synthetic CA-like clip on any mount skeleton: every bone
    at its bind pose, the animroot travelling forward (+z) at `speed`, the bones in `phase` swinging about their own x."""
    import math as _m
    bones = [tuple(b) for b in sk["bones"]]
    t0 = start if start is not None else (0.0, 0.0, 0.0)
    frames = []
    for k in range(n):
        u = k / (n - 1)
        fr = []
        for nm, _p in bones:
            t, q = (list(x) for x in sk["bind"][nm])
            if nm == "animroot":
                t = [t0[0], t0[1], t0[2] + speed * k / 20.0]
            elif nm == "root":
                t[1] += 0.03 * _m.sin(4 * _m.pi * u)
            elif nm in phase:
                a = _m.radians(20.0) * _m.sin(2 * _m.pi * (u + phase[nm])) / 2
                x1, y1, z1, w1 = q
                x2, y2, z2, w2 = _m.sin(a), 0.0, 0.0, _m.cos(a)
                q = [w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2]
            fr.append((tuple(t), tuple(q)))
        frames.append(fr)
    return bones, frames


@check("47 ox and camel clips of your own (Who moves: Horse, ox or camel)")
def c_beast_clips(name):
    """Added by a separate AI (builder "beastclips", round 9; docs/designs/beastclips.md). Check 41's horse steps on Add
    Pharaoh Ox Rig (oxen01) and Add Pharaoh Camel Rig (camel01), with a synthetic CA walk on each real skeleton the
    add-on carries (CA's ox walk is 17 frames, 1.20 m; the camel's 33 frames, 2.12 m: measured on CA's real files):
    Import CA Mount Clip makes it an action, Export Pharaoh Animation with Who moves: Horse, ox or camel writes it back
    unchanged (16-bit rounding) as an oxen01 / camel01 clip of every bone; an edited neck keeps CA's length and animroot
    exactly; a longer action, Foot on the ox rig and a horse clip on the camel rig are refused; clips.json says oxen01 /
    camel01, the role and the "mount" facts. A small quadruped from another pack retargets onto the camel rig (legs
    matched to left_upperarm, left_leg_0 ...). With CA_REAL_DIR (CA's animations/battle/oxen01 and camel01 folders, or the
    editor's copied clips/ next to a parts.json naming oxen01/camel01), up to 6 of CA's own clips of each round-trip.
    The editor's part (the <key>_oxen / <key>_camel tables) is tested in phar_scan/test_beastclips.py."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    from mathutils import Quaternion
    t0 = time.time()
    ae = importlib.import_module(ADDON + ".core.anim_export")
    gs = importlib.import_module(ADDON + ".core.game_skeleton")
    hc = importlib.import_module(ADDON + ".core.horse_clip")
    p = fresh()
    problems, notes = [], []
    folder = OUT / "anims" / "pharaoh"
    ca_dir = OUT / "check_beast_clips_ca"
    ca_dir.mkdir(parents=True, exist_ok=True)

    def q(v):
        return Quaternion((v[3], v[0], v[1], v[2]))

    def diff(a, b):
        dt = dr = 0.0
        for fa, fb in zip(a["frames"], b["frames"]):
            for (ta, qa), (tb, qb) in zip(fa, fb):
                dt = max(dt, (Vector(ta) - Vector(tb)).length)
                d = math.degrees(q(qa).rotation_difference(q(qb)).angle) % 360
                dr = max(dr, d if d <= 180 else 360 - d)
        return dt, dr

    def op(fn, **kw):
        try:
            return fn(**kw)
        except RuntimeError:
            return {"CANCELLED"}

    def export(rig):
        select_only([rig], rig)
        res = op(bpy.ops.tw_bridge.export_pharaoh_anim)
        listed = {c["file"]: c for c in json.loads((folder / "clips.json").read_text())["clips"]} \
            if (folder / "clips.json").is_file() else {}
        return res, listed
    beasts = {"oxen01": ("ox", 110, "ox_cathay_walk_1_01", 17, 1.5,
                         {"upperarm_left": 0.0, "upperarm_right": 0.5, "leg_left_0": 0.75, "leg_right_0": 0.25}),
              "camel01": ("camel", 53, "camel01_walk", 33, 1.325,
                          {"left_upperarm": 0.0, "right_upperarm": 0.5, "left_leg_0": 0.75, "right_leg_0": 0.25})}
    rigs = {}
    for skn, (word, nb, ca_name, nf, speed, phase) in beasts.items():
        p.clip_body = "FOOT"
        r = bpy.ops.tw_bridge.add_pharaoh_mount_rig(skeleton=skn)
        rig = rigs[skn] = p.target_armature
        sk = gs.builtin_skeleton(skn)
        bones, frames = _beast_gait(sk, nf, speed, phase)
        ca_path = ca_dir / f"{ca_name}.anim"
        ae.write_anim(ca_path, skn, bones, frames)
        ca = ae.read_anim(ca_path.read_bytes())
        # (a) import
        r1 = bpy.ops.tw_bridge.import_ca_horse_clip(filepath=str(ca_path))
        act = rig.animation_data.action if rig.animation_data else None
        src = hc.source_of(act)
        if r != {"FINISHED"} or r1 != {"FINISHED"} or act is None or p.clip_body != "HORSE" or not src \
                or src["frames"] != nf or len(rig.data.bones) != nb:
            problems.append(f"{word}: rig {r} ({len(rig.data.bones)} bones), import {r1}, who moves {p.clip_body}")
            continue
        # (b) unchanged round trip
        act.name = f"check_{word}_walk_same"
        r2, listed = export(rig)
        same = ae.read_anim((folder / f"check_{word}_walk_same.anim").read_bytes())
        dt, dr = diff(ca, same)
        e = listed.get(f"check_{word}_walk_same.anim") or {}
        if r2 != {"FINISHED"} or same["skeleton"] != skn or same["bones"] != ca["bones"] or len(same["frames"]) != nf \
                or dt > 1e-4 or dr > 0.05:
            problems.append(f"{word} unchanged export: {r2}, {same['skeleton']}, {len(same['bones'])} bones, "
                            f"{len(same['frames'])} frames, worst {dt * 1000:.3f} mm {dr:.3f} deg")
        if e.get("role") != "walk" or e.get("skeleton") != skn or not (e.get("mount") or {}).get("kept_path") \
                or "horse" in e or (e.get("mount") or {}).get("animal") != word:
            problems.append(f"{word} clips.json entry {({k: e.get(k) for k in ('role', 'skeleton', 'mount', 'horse')})}")
        # (c) an edited neck and hips, the animroot moved too (put back)
        for f in range(1, nf + 1):
            bpy.context.scene.frame_set(f)
            for bn, ang, lift in (("neck_0", -15.0, 0.0), ("root", 0.0, 0.05), ("animroot", 0.0, 0.3)):
                pb = rig.pose.bones[bn]
                pb.rotation_quaternion = pb.rotation_quaternion @ Quaternion((1, 0, 0), math.radians(ang))
                pb.location = pb.location + Vector((0, lift, 0))
                pb.keyframe_insert("rotation_quaternion", frame=f)
                pb.keyframe_insert("location", frame=f)
        act.name = f"check_{word}_walk_proud"
        r3, listed = export(rig)
        ed = ae.read_anim((folder / f"check_{word}_walk_proud.anim").read_bytes())
        root_err = max((Vector(a[0][0]) - Vector(b[0][0])).length + (1 - abs(q(a[0][1]).dot(q(b[0][1]))))
                       for a, b in zip(ca["frames"], ed["frames"]))
        ni = [n for n, _ in ca["bones"]].index("neck_0")
        neck = max(math.degrees(q(a[ni][1]).rotation_difference(q(b[ni][1])).angle) for a, b in zip(ca["frames"], ed["frames"]))
        neck = 360 - neck if neck > 180 else neck
        if r3 != {"FINISHED"} or len(ed["frames"]) != nf or root_err > 1e-4 or not 10 < neck < 20:
            problems.append(f"{word} edited export: {r3}, {len(ed['frames'])} frames, animroot off by {root_err:.5f}, "
                            f"neck {neck:.1f} deg")
        # (d) a longer action is refused; (e) Foot on the animal's rig is refused
        pb = rig.pose.bones["neck_0"]
        pb.keyframe_insert("rotation_quaternion", frame=nf + 4)
        before = (folder / f"check_{word}_walk_proud.anim").read_bytes()
        r4, _l = export(rig)
        for fc in [fc for fc in hc_fcurves(act) if fc.data_path.startswith('pose.bones["neck_0"]')]:
            for kp in [k for k in fc.keyframe_points if k.co.x > nf + 0.5]:
                fc.keyframe_points.remove(kp)
        p.clip_body = "FOOT"
        r5, _l = export(rig)
        p.clip_body = "HORSE"
        if r4 != {"CANCELLED"} or (folder / f"check_{word}_walk_proud.anim").read_bytes() != before or r5 != {"CANCELLED"}:
            problems.append(f"{word} refusals: a longer action {r4}, Foot on the {word} rig {r5}")
        notes.append(f"{word} ({skn}, {nb} bones): CA-like walk round trip within {dt * 1000:.3f} mm / {dr:.3f} deg, "
                     f"edited neck {neck:.1f} deg with CA's {nf} frames and animroot (worst {root_err:.1e})")
    # (f) a horse clip on the camel rig is refused; the horse rig still reads Horse
    hb, hf = _horse_gait(gs.builtin_skeleton("horse01"), 27, 1.3)
    hpath = ca_dir / "hr1_walk_01.anim"
    ae.write_anim(hpath, "horse01", hb, hf)
    if "camel01" in rigs:
        p.target_armature = rigs["camel01"]
        r6 = op(bpy.ops.tw_bridge.import_ca_horse_clip, filepath=str(hpath))
        if r6 != {"CANCELLED"}:
            problems.append(f"a horse clip on the camel rig was not refused ({r6})")
    # (g) another quadruped retargeted onto the camel rig
    if "camel01" in rigs:
        rig = rigs["camel01"]
        p.target_armature = rig
        quad, qact = _quadruped_rig(name="check_quad_src47")
        p.source_armature = quad
        select_only([rig], rig)
        r7 = op(bpy.ops.tw_bridge.retarget_quadruped)
        bones_q = [{"name": b.name, "parent": b.parent.name if b.parent else "", "head": tuple(quad.matrix_world @ b.head_local),
                    "tail": tuple(quad.matrix_world @ b.tail_local)} for b in quad.data.bones]
        m = hc.match_quadruped(bones_q, hc.MOUNT_CHAINS["camel01"])
        want = {"left_upperarm": "upper_arm.L", "right_upperarm": "upper_arm.R", "left_leg_0": "thigh.L",
                "root": "pelvis", "head": "head", "tail_0": "tail.001", "left_foot_index_0": "hind_hoof.L"}
        wrong = {k: (m["map"].get(k), v) for k, v in want.items() if m["map"].get(k) != v}
        ract = rig.animation_data.action if rig.animation_data else None
        if ract is not None:
            ract.name = "check_camel_from_quad"
        r8, listed = export(rig)
        rq = ae.read_anim((folder / "check_camel_from_quad.anim").read_bytes()) if r8 == {"FINISHED"} else {"frames": []}
        travel = (Vector(rq["frames"][-1][0][0]) - Vector(rq["frames"][0][0][0])) if rq["frames"] else Vector()
        e2 = listed.get("check_camel_from_quad.anim") or {}
        if r7 != {"FINISHED"} or r8 != {"FINISHED"} or wrong or len(rq["frames"]) != 30 or travel.z < 1.0 \
                or (e2.get("mount") or {}).get("kept_path") is not False or e2.get("skeleton") != "camel01":
            problems.append(f"camel retarget: {r7}, export {r8}, wrong {wrong}, {len(rq['frames'])} frames, travel "
                            f"{tuple(round(x, 2) for x in travel)}, clips.json {e2.get('mount')}")
        notes.append(f"a quadruped retargeted onto the camel ({len(m['map'])} camel bones matched), travels {travel.z:.2f} m")
    # (h) CA's own ox and camel clips (CA_REAL_DIR)
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    done = []
    worst = (0.0, 0.0)
    for skn, rig in rigs.items():
        if not (real and real.is_dir()):
            break
        got = sorted(x for x in real.rglob("*.anim") if skn in x.parts and "battle" in x.parts)
        for pj in real.rglob("parts.json"):
            try:
                if json.loads(pj.read_text(encoding="utf-8")).get("skeleton") == skn:
                    got += sorted((pj.parent / "clips").glob("*.anim"))
            except (ValueError, OSError):
                pass
        pick = [x for x in got if any(w in x.stem for w in ("walk", "gallop", "run", "charge", "stand_01", "attack_01"))]
        sk = gs.builtin_skeleton(skn)
        for f in (pick + [x for x in got if x not in pick])[:6]:
            p.target_armature = rig
            p.clip_body = "HORSE"
            rr = op(bpy.ops.tw_bridge.import_ca_horse_clip, filepath=str(f))
            a = rig.animation_data.action
            a.name = "check_real_" + f.stem
            rx, _l = export(rig)
            if rr != {"FINISHED"} or rx != {"FINISHED"}:
                problems.append(f"CA's {f.name}: import {rr}, export {rx}")
                continue
            mine = ae.read_anim((folder / (ae.safe(a.name) + ".anim")).read_bytes())
            caf = hc.read_clip(f.read_bytes())
            full = {"frames": [[(t if t is not None else sk["bind"][n][0], qq if qq is not None else sk["bind"][n][1])
                                for (n, _p), (t, qq) in zip(caf["bones"], fr)] for fr in caf["frames"]]}
            order = [n for n, _ in caf["bones"]]
            idx = [n for n, _ in mine["bones"]]
            d = diff(full, {"frames": [[fr[idx.index(n)] for n in order] for fr in mine["frames"]]})
            worst = (max(worst[0], d[0]), max(worst[1], d[1]))
            done.append(f.stem)
            if len(mine["frames"]) != len(caf["frames"]) or d[0] > 1e-3 or d[1] > 0.1:
                problems.append(f"CA's {f.name}: {len(mine['frames'])}/{len(caf['frames'])} frames, {d[0] * 1000:.2f} mm "
                                f"{d[1]:.2f} deg")
    notes.append(f"CA's own ox/camel clips: {len(done)} round-tripped ({', '.join(done[:4])}; worst {worst[0] * 1000:.2f} mm, "
                 f"{worst[1]:.3f} deg)" if done else "no CA ox/camel clips under CA_REAL_DIR: synthetic CA walks only")
    p.clip_body = "FOOT"
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


# ----------------------------------------------------------------------------- check 48 (added by a separate AI, breakup)

def _breakup_fixture(folder, fx, rmv2, cw, write_anim, empty=False):
    """CA's break-up of the check-38 chariot, made here in CA's measured format (no CA files needed): 4 static pieces
    (body, left wheel, right wheel, pole) whose frame 0 is the live chariot moved 0.6 m forward, matrix index = bone,
    positions around the pivot; a 3-frame clip that lifts, spins and scatters them (the left wheel starts turned 180
    degrees about y, as many of CA's pieces do). Returns (frames as game 4x4 per bone, CA's model)."""
    import numpy as np
    from mathutils import Matrix, Quaternion, Vector as V
    idx = {n: i for i, (n, _p) in enumerate(fx["bones"])}
    groups = [("body", 0), ("wheel_left_0", 1), ("wheel_right_0", 2), ("pole_0", 3)]
    pos, tri = {b: [] for _n, b in groups}, {b: [] for _n, b in groups}
    for q in fx["ca"].lods[0].parts:
        t = q.indices.reshape(-1, 3)
        for name, b in groups:
            sel = q.vertices["bone"][:, 0] == idx[name]
            keep = sel[t].all(1)
            remap = np.cumsum(sel) - 1
            tri[b].append(remap[t[keep]] + sum(len(x) for x in pos[b]))
            pos[b].append(q.vertices["pos"][sel, :3].astype(np.float64))
    s = V((0.0, 0.0, 0.6))

    def G(t, axis=(0, 1, 0), deg=0.0):
        return Matrix.Translation(V(t)) @ Quaternion(V(axis), math.radians(deg)).to_matrix().to_4x4()
    f0 = [G(s), G((0.82, 0.37, 0.6), (0, 1, 0), 180), G(s), G((0.0, 0.6, 2.2))]
    f1 = [Matrix.Translation(V((0, 0.5, 0))) @ m for m in f0]
    f1[1] = f1[1] @ G((0, 0, 0), (1, 0, 0), 90)
    f2 = [G((0.4, -0.2, 0.8), (0, 0, 1), 10), G((2.0, 0.05, 0.6), (0, 0, 1), 90), G((-2.0, 0.05, 0.2), (0, 0, 1), -90),
          G((0.5, 0.0, 3.0), (0, 1, 0), 30)]
    frames = [f0, f1, f2]
    m = rmv2.Model(version=7, skeleton="building")
    lod = rmv2.Lod(distance=1000.0, level=0, quality=2, pad=b"\0\0\0")
    for _n, b in groups:
        x = np.concatenate(pos[b]) + np.array(s)
        A = np.array(f0[b].inverted())
        y = x @ A[:3, :3].T + A[:3, 3]
        pv = (y.min(0) + y.max(0)) / 2
        v = np.zeros(len(y), cw.STATIC_DTYPE)
        v["pos"][:, :3] = (y - pv).astype(np.float16)
        v["pos"][:, 3] = 1.0
        p = rmv2.Part(material_type=68, shader_name=b"default_dry\0")
        p.material = rmv2.Material(vertex_type=0, name="building_piece01_destruct01_ani")
        p.material.textures = [(rmv2.TEX_DIFFUSE, "warmachines/chariot/test_chariot/tex/test_chariot_01_diffuse.dds")]
        p.material.matrix_index = b
        p.material.transform = np.asarray(pv, "<f4").tobytes() + rmv2.Material.identity_transform()[12:]
        p.raw_vertices, p.vertex_count = v.tobytes(), len(v)
        p.indices = np.concatenate(tri[b]).ravel().astype("<u2")
        lod.parts.append(p)
    m.lods.append(lod)
    folder = Path(folder)
    (folder / "test_chariot_01_destruct.rigid_model_v2").write_bytes(rmv2.write(m))

    def tq(M):
        t, q, _s = M.decompose()
        return (tuple(t), (q.x, q.y, q.z, q.w))
    write_anim(folder / "test_chariot_01_destruct.anim", "building", [("building_piece01_destruct01_anim", -1)] * 4,
               [[tq(M) for M in fr] for fr in (frames[:1] if empty else frames)], fps=20)   # empty: held still, as CA's
    return frames, m


def _near(a, b):
    """Distance from every point of a to the nearest point of b (metres)."""
    import numpy as np
    from mathutils.kdtree import KDTree
    kd = KDTree(len(b))
    for i, x in enumerate(b):
        kd.insert(Vector(x), i)
    kd.balance()
    return np.array([kd.find(Vector(x))[2] for x in a])


@check("48 chariot break-up: your pieces on CA's flight")
def c_chariot_breakup(name):
    """Added by a separate AI (round 9, builder "breakup"; docs/designs/breakup.md). The CA-shaped chariot of check 38
    with a CA-style break-up made here (4 static pieces, frame 0 = the chariot moved 0.6 m forward, a 3-frame clip) in
    its chariot.json. Break-up Pieces: the body, both wheels and the pole each go to their CA piece, keyed to fly
    (frame 3 = CA's last frame). Export Break-up: CA's format (header "building", CA's one level at 1000 m, parts
    68/static, matrix index = bone, parent -1, no attach points, CA's part name), and every vertex placed by the clip's
    first frame (t + R (v + pivot)) lies on the chariot moved 0.6 m (under 2 mm); the wreck where the pieces land =
    the pieces at the last frame (under 5 mm) and is marked as the break-up's; Export Wreck's posed wreck now carries
    the 0.6 m and is never replaced by Export Break-up; one click without pieces makes them (hidden); a bone number
    outside CA's clip and an empty CA clip are refused. With CA_REAL_DIR: every real chariot whose break-up is found
    (chariot.json, or <model>_destruct.* anywhere under it) is cut from CA's own chariot and exported: frame 0 lies on
    CA's live model (median under 1 cm), CA's bones covered, and the landing wreck compared with CA's wreck."""
    if GAME != "PHARAOH":
        return log("SKIP", name, "Pharaoh only")
    import numpy as np
    import shutil
    cb = importlib.import_module(ADDON + ".core.chariot_body")
    cbu = importlib.import_module(ADDON + ".core.chariot_breakup")
    cw = importlib.import_module(ADDON + ".core.chariot_wreck")
    rmv2 = importlib.import_module(ADDON + ".core.rmv2")
    ae = importlib.import_module(ADDON + ".core.anim_export")
    problems, notes, t0 = [], [], time.time()
    p = fresh()
    src = OUT / "check_breakup_ca"
    if src.exists():
        shutil.rmtree(src)
    fx = _chariot_fixture(src, rmv2, ae.write_anim)
    frames, ca_bu = _breakup_fixture(src, fx, rmv2, cw, ae.write_anim)
    man = {"file": "test_chariot_01.rigid_model_v2", "tech": "tech/test_chariot_01.anim", "engine": "test_engine",
           "model": "warmachines/chariot/test_chariot/test_chariot_01.rigid_model_v2",
           "break_up": "warmachines/chariot/test_chariot/test_chariot_01_destruct.rigid_model_v2",
           "break_up_anim": "warmachines/chariot/test_chariot/test_chariot_01_destruct.anim",
           "break_up_file": "test_chariot_01_destruct.rigid_model_v2",
           "break_up_anim_file": "test_chariot_01_destruct.anim"}
    (src / "chariot.json").write_text(json.dumps(man), encoding="utf-8")
    r = bpy.ops.tw_bridge.import_ca_chariot(filepath=str(src / "chariot.json"))
    rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
    if r != {"FINISHED"} or rig is None:
        return log("FAIL", name, f"Import CA Chariot: {r}")
    live = np.concatenate([q.vertices["pos"][:, :3].astype(np.float64) for q in fx["ca"].lods[0].parts])
    shift = np.array(cbu.SHIFT)
    # (a) Break-up Pieces
    select_only([rig], rig)
    r = bpy.ops.tw_bridge.chariot_breakup_pieces()
    pieces = cbu.pieces_of(rig)
    want = {0: (0, 0.75, -0.1), 1: (0.82, 0.37, 0), 2: (-0.82, 0.37, 0), 3: (0, 0.6, 1.6)}   # CA piece centres (game)
    got = {}
    for o in pieces:
        n = len(o.data.vertices)
        co = np.zeros(n * 3)
        o.data.vertices.foreach_get("co", co)
        g = ae.C.inverted().to_3x3()
        gp = co.reshape(n, 3) @ np.array(g).T
        got.setdefault(int(o[cbu.PIECE]), []).append(gp)
    centres = {b: ((np.concatenate(v).min(0) + np.concatenate(v).max(0)) / 2) for b, v in got.items()}
    if r != {"FINISHED"} or sorted(got) != [0, 1, 2, 3] or \
            any(np.linalg.norm(centres[b] - np.array(c)) > 0.05 for b, c in want.items() if b in centres):
        problems.append(f"pieces: {r}, bones {sorted(got)}, centres { {b: c.round(2).tolist() for b, c in centres.items()} }")
    wl = next((o for o in pieces if int(o[cbu.PIECE]) == 1), None)
    if wl is not None and wl.animation_data and wl.animation_data.action:
        bpy.context.scene.frame_set(3)
        M = rig.matrix_world.inverted() @ wl.matrix_world
        want3 = cbu.to_armature(_breakup_preview_move(frames, 2, 1, shift))
        err = max(abs(a - b) for ra, rb in zip(M, want3) for a, b in zip(ra, rb))
        bpy.context.scene.frame_set(1)
        if err > 1e-3:
            problems.append(f"preview: the left wheel at frame 3 is {err:.4f} off CA's last frame")
    else:
        problems.append("preview: the left wheel piece is not keyed")
    # (b) Export Break-up
    folder = Path(p.output_dir) / "chariot"
    for f in folder.glob("check_bu*"):
        f.unlink()
    select_only([rig], rig)
    r = bpy.ops.tw_bridge.export_chariot_breakup(name="check_bu")
    bf = folder / "check_bu_destruct.rigid_model_v2"
    if r != {"FINISHED"} or not bf.is_file():
        return log("FAIL", name, f"Export Break-up: {r}; " + "; ".join(problems))
    m = rmv2.read(bf.read_bytes())
    bj = json.loads((folder / "check_bu_destruct.json").read_text(encoding="utf-8"))
    kinds = {(q.material_type, q.material.vertex_type, q.material.parent_matrix_index, len(q.material.attachments),
              q.material.name) for q in m.lods[0].parts}
    if m.skeleton != "building" or [(l.distance, l.level) for l in m.lods] != [(1000.0, 0)] or \
            kinds != {(68, 0, -1, 0, "building_piece01_destruct01_ani")} or \
            sorted({q.material.matrix_index for q in m.lods[0].parts}) != [0, 1, 2, 3] or bj["bones"] != 4:
        problems.append(f"format: {m.skeleton!r}, levels {[(l.distance, l.level) for l in m.lods]}, kinds {kinds}")
    placed, landed = [], []
    for q in m.lods[0].parts:
        v = np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)
        y = v["pos"][:, :3].astype(np.float64) + np.frombuffer(q.material.transform[:12], "<f4")
        G0 = np.array(frames[0][q.material.matrix_index])
        GL = np.array(frames[-1][q.material.matrix_index])
        placed.append(y @ G0[:3, :3].T + G0[:3, 3])
        landed.append(y @ GL[:3, :3].T + GL[:3, 3])
        bb = np.array(q.bbox)
        if np.abs(bb[:3] - y.min(0)).max() > 2e-3 or np.abs(bb[3:] - y.max(0)).max() > 2e-3:
            problems.append(f"part bbox {bb.round(3)} is not stored + pivot")
            break
    placed, landed = np.concatenate(placed), np.concatenate(landed)
    d0 = _near(placed - shift, live)
    if d0.max() > 0.002:
        problems.append(f"frame 0 is not the chariot moved 0.6 m: up to {d0.max() * 1000:.1f} mm off")
    # (c) the wreck where they land
    wj_path = folder / "check_bu_destroyed.json"
    wj = json.loads(wj_path.read_text(encoding="utf-8")) if wj_path.is_file() else {}
    if wj.get("source") != "break-up":
        problems.append(f"landing wreck: {wj.get('source')!r}")
    else:
        w = rmv2.read((folder / "check_bu_destroyed.rigid_model_v2").read_bytes())
        wp = np.concatenate([np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64)
                             + np.frombuffer(q.material.transform[:12], "<f4") for q in w.lods[0].parts])
        dl = _near(wp, landed)
        if dl.max() > 0.005 or w.skeleton != "building" or wj.get("shift") != [0.0, 0.0, 0.0]:
            problems.append(f"landing wreck: up to {dl.max() * 1000:.1f} mm from the pieces' last frame, {w.skeleton!r}")
        notes.append(f"break-up {len(m.lods[0].parts)} parts on 4 bones, frame 0 within {d0.max() * 1000:.2f} mm of the "
                     f"chariot +0.6 m; wreck where they land within {dl.max() * 1000:.2f} mm")
    # (d) Export Wreck (posed) carries the 0.6 m and is not replaced by Export Break-up
    rig.data.pose_position = "REST"
    select_only([rig], rig)
    r = bpy.ops.tw_bridge.export_chariot_wreck(name="check_bu")
    wj = json.loads(wj_path.read_text(encoding="utf-8"))
    w = rmv2.read((folder / "check_bu_destroyed.rigid_model_v2").read_bytes())
    wp = np.concatenate([np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64)
                         + np.frombuffer(q.material.transform[:12], "<f4") for q in w.lods[0].parts])
    dw = _near(wp - shift, live)
    if r != {"FINISHED"} or wj.get("shift") != [0.0, 0.0, 0.6000000238418579] and wj.get("shift") != [0.0, 0.0, 0.6] \
            or dw.max() > 0.005:
        problems.append(f"Export Wreck: shift {wj.get('shift')}, standing wreck {dw.max() * 1000:.1f} mm off the chariot +0.6 m")
    res = cbu.export_breakup(bpy.context, rig, folder, "check_bu")
    if not (res.get("wreck") or {}).get("skipped") or \
            json.loads(wj_path.read_text(encoding="utf-8")).get("source") == "break-up":
        problems.append(f"Export Break-up replaced Export Wreck's wreck: {res.get('wreck')}")
    # (e) one click without pieces; a bad bone number
    cbu._remove(cbu.pieces_of(rig))
    res = cbu.export_breakup(bpy.context, rig, folder, "check_bu1", wreck=False)
    col = bpy.context.view_layer.layer_collection.children.get(f"{cbu.COLLECTION} ({rig.name})")
    if not res.get("made_pieces") or res["bones_used"] != [0, 1, 2, 3] or col is None or not col.hide_viewport \
            or (folder / "check_bu1_destroyed.json").exists():
        problems.append(f"one click: made {res.get('made_pieces')}, bones {res.get('bones_used')}, hidden "
                        f"{col.hide_viewport if col else None}")
    pc = cbu.pieces_of(rig)[0]
    pc[cbu.PIECE] = 9
    try:
        cbu.export_breakup(bpy.context, rig, folder, "check_bu2")
        problems.append("a piece on bone 9 (CA's clip has 4) was not refused")
    except cbu.BreakupError:
        pass
    # (f) an empty CA clip: refused
    src2 = OUT / "check_breakup_empty"
    if src2.exists():
        shutil.rmtree(src2)
    fx2 = _chariot_fixture(src2, rmv2, ae.write_anim)
    _breakup_fixture(src2, fx2, rmv2, cw, ae.write_anim, empty=True)
    (src2 / "chariot.json").write_text(json.dumps(man), encoding="utf-8")
    fresh()
    bpy.ops.tw_bridge.import_ca_chariot(filepath=str(src2 / "chariot.json"))
    rig2 = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
    try:
        cbu.make_pieces(bpy.context, rig2)
        problems.append("an empty CA break-up clip was not refused")
    except cbu.BreakupError as exc:
        notes.append(f"empty clip refused: '{str(exc)[:40]}...'")
    # (g) CA's real chariots (optional)
    real = Path(CA_REAL_DIR) if CA_REAL_DIR else None
    if real and real.is_dir():
        done = []
        for cj0 in sorted(real.rglob("chariot.json")):
            man0 = json.loads(cj0.read_text(encoding="utf-8"))
            mstem = Path(man0.get("file", "x")).stem
            bfile = (cj0.parent / man0["break_up_file"]) if man0.get("break_up_file") else \
                next(iter(sorted(real.rglob(f"{mstem}_destruct.rigid_model_v2"))), None)
            if bfile is None or not bfile.is_file() or not bfile.with_suffix(".anim").is_file():
                done.append(f"{cj0.parent.name}: no break-up found")
                continue
            tmpd = OUT / "check_real_breakup_src" / cj0.parent.name
            if tmpd.exists():
                shutil.rmtree(tmpd)
            shutil.copytree(cj0.parent, tmpd)
            shutil.copy(bfile, tmpd / bfile.name)
            shutil.copy(bfile.with_suffix(".anim"), tmpd / bfile.with_suffix(".anim").name)
            (tmpd / "chariot.json").write_text(json.dumps(dict(man0, break_up_file=bfile.name,
                                                               break_up_anim_file=bfile.with_suffix(".anim").name)),
                                               encoding="utf-8")
            fresh()
            bpy.ops.tw_bridge.import_ca_chariot(filepath=str(tmpd / "chariot.json"))
            rg = next((o for o in bpy.data.objects if o.type == "ARMATURE" and cb.PROP in o), None)
            if rg is None:
                problems.append(f"{cj0.parent.name}: import failed")
                continue
            out = OUT / "check_real_breakup" / cj0.parent.name
            stem = mstem[:40]
            try:
                rs = cbu.export_breakup(bpy.context, rg, out, stem)
            except cbu.BreakupError as exc:
                done.append(f"{mstem}: refused ({str(exc)[:30]}...)")
                continue
            ca = cbu.read_ca(cb.rig_info(rg))
            mm = rmv2.read(Path(rs["path"]).read_bytes())
            pts = []
            for q in mm.lods[0].parts:
                y = np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64) + \
                    np.frombuffer(q.material.transform[:12], "<f4")
                G0 = np.array(ca["frames"][0][q.material.matrix_index])
                pts.append(y @ G0[:3, :3].T + G0[:3, 3])
            pts = np.concatenate(pts)[::5] - shift
            lv = rmv2.read((tmpd / man0["file"]).read_bytes())
            lp = np.concatenate([q.vertices["pos"][:, :3].astype(np.float64) for q in lv.lods[0].parts
                                 if q.vertices is not None])
            d = _near(pts, lp)
            if np.median(d) > 0.01:
                problems.append(f"{mstem}: our break-up's frame 0 is {np.median(d) * 1000:.1f} mm (median) off CA's chariot")
            ca_bones = [b for b in ca["used"] if b >= 0]
            wv = ""
            caw = next(iter(sorted(real.rglob(f"{mstem}_destroyed.rigid_model_v2"))), None)
            if caw is not None and (rs.get("wreck") or {}).get("path"):
                A = rmv2.read(caw.read_bytes())
                B = rmv2.read(Path(rs["wreck"]["path"]).read_bytes())
                pa = np.concatenate([np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64)
                                     + np.frombuffer(q.material.transform[:12], "<f4") for q in A.lods[0].parts])
                pb = np.concatenate([np.frombuffer(q.raw_vertices, cw.STATIC_DTYPE)["pos"][:, :3].astype(np.float64)
                                     + np.frombuffer(q.material.transform[:12], "<f4") for q in B.lods[0].parts])
                dw = _near(pb[::5], pa)
                wv = f", landing wreck {np.median(dw) * 1000:.0f} mm from CA's"
                if np.median(dw) > 0.1:
                    problems.append(f"{mstem}: the wreck where your pieces land is {np.median(dw):.2f} m (median) from CA's")
            done.append(f"{mstem}: {len(rs['bones_used'])}/{len(ca_bones)} bones, frame 0 {np.median(d) * 1000:.2f} mm{wv}")
        notes.append("real: " + "; ".join(done) if done else f"no chariot.json under {real}")
    else:
        notes.append("CA_REAL_DIR not set: real chariots skipped")
    log("PASS" if not problems else "FAIL", name, f"{time.time() - t0:.1f}s; " + "; ".join(notes)
        + (f"; problems: {problems}" if problems else ""))


def _breakup_preview_move(frames, f, b, shift):
    """The preview's expected game move of piece b at clip frame f: T(-s) G_f G_0^-1 T(s)."""
    from mathutils import Matrix as M
    s = M.Translation(Vector(tuple(shift)))
    return s.inverted() @ frames[f][b] @ frames[0][b].inverted() @ s



@check("50 variety inside a unit (Slots from Collections, How often, Export Colour Variant)")
def c_variety(name):
    """Added by a separate AI (round 10, builder "variety"). Naming rules (a mesh named helm_2 keeps version 2, so the
    Helm collection's own meshes are numbered round it). Meshes sorted into collections Body (two bodies), Helm/1 and
    Helm/wig x2 (two boxes worn together) get their slots, versions and How often by one click; Export Pharaoh Unit
    (Parts) writes How often into the parts list; Export Colour Variant writes nothing while nothing changed, and after
    the helmet's material turns red writes only the helmet set's changed textures, under the export's own names."""
    va = importlib.import_module(ADDON + ".core.variety")
    tags, unplaced = va.plan_tags([("a", ["Helm"]), ("b", ["wig x2"]), ("c", ["Helm"]), ("Shield", ["Scene Collection"]),
                                   ("helm_2", ["Scene Collection"])], {"Helm": "Unit", "wig x2": "Helm", "Unit": None})
    pure = tags == {"a": ("Helm", "1", 1), "c": ("Helm", "3", 1), "b": ("Helm", "wig", 2), "helm_2": ("Helm", "2", 1)} \
        and unplaced == ["Shield"] and va.from_name("Helm.001") == ("Helm", "2", None)
    if not need(TW_RIG_GLTF):
        return log("PASS" if pure else "FAIL", name, f"naming rules only (needs TW_RIG_GLTF for the export): {tags} {unplaced}")
    p = fresh()
    tobjs = import_any(TW_RIG_GLTF)
    tgt = arm_of(tobjs)
    unit = [o for o in tobjs if o.type == "MESH" and o.vertex_groups]
    if not unit:
        return log("SKIP", name, "the glTF has no skinned mesh")
    p.target_armature = tgt
    b1 = unit[0]
    for o in [o for o in tobjs if o.type == "MESH" and o is not b1]:
        bpy.data.objects.remove(o)
    b2 = b1.copy(); b2.data = b1.data.copy(); b2.name = "check_body_b"
    mat = bpy.data.materials.new("check_helm_paint"); mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.5, 0.5, 0.5, 1.0)
    head = tgt.matrix_world @ tgt.data.bones["head"].head_local
    boxes = []
    for i in range(3):
        bpy.ops.mesh.primitive_cube_add(size=0.1 + 0.02 * i, location=tuple(head))
        bx = bpy.context.active_object; bx.name = f"check_helm_{i}"
        bx.data.materials.append(mat)
        g = bx.vertex_groups.new(name="head"); g.add(list(range(len(bx.data.vertices))), 1.0, "REPLACE")
        bx.parent = tgt; md = bx.modifiers.new("Armature", "ARMATURE"); md.object = tgt
        boxes.append(bx)
    cols = {}
    for cname, parent in (("Body", None), ("Helm", None), ("1", "Helm"), ("wig x2", "Helm")):
        c = bpy.data.collections.new(cname); cols[cname] = c
        (cols[parent].children if parent else bpy.context.scene.collection.children).link(c)
    for o, cname in ((b1, "Body"), (b2, "Body"), (boxes[0], "1"), (boxes[1], "wig x2"), (boxes[2], "wig x2")):
        for c in list(o.users_collection):
            c.objects.unlink(o)
        cols[cname].objects.link(o)
    bpy.context.view_layer.update()
    problems = [] if pure else [f"naming rules: {tags} {unplaced}"]
    r = bpy.ops.tw_bridge.parts_from_collections()
    got = {o.name: (o.tw_part.slot, o.tw_part.version, o.tw_part.weight) for o in [b1, b2] + boxes}
    want = {b1.name: ("Body", "1" if b1.name < b2.name else "2", 1), b2.name: ("Body", "2" if b1.name < b2.name else "1", 1),
            "check_helm_0": ("Helm", "1", 1), "check_helm_1": ("Helm", "wig", 2), "check_helm_2": ("Helm", "wig", 2)}
    if r != {"FINISHED"} or got != want or p.export_part != "PARTS":
        problems.append(f"Slots from Collections {r}: {got}, export_part {p.export_part}")
    folder = OUT / "check_variety"
    p.output_dir, p.export_name, p.texture_size = str(folder), "check_variety", "512"
    select_only([b1, b2] + boxes, b1)
    t0 = time.time()
    r = bpy.ops.tw_bridge.export_pharaoh_unit()
    lib = importlib.import_module(ADDON + ".library_ui")
    out = lib.unit_dir(p)
    man = json.loads((out / "check_variety_parts.json").read_text()) if (out / "check_variety_parts.json").exists() else {}
    weights = sorted((m["slot"], m["version"], m.get("weight")) for m in man.get("models", []))
    if r != {"FINISHED"} or weights != [("Body", "1", 1), ("Body", "2", 1), ("Helm", "1", 1), ("Helm", "wig", 2)]:
        problems.append(f"export {r}: {weights}")
    try:
        bpy.ops.tw_bridge.export_colour_variant(name="same")
        same = "accepted"
    except RuntimeError as exc:
        same = "refused" if "no texture differs" in str(exc) else f"failed: {exc}"
    if same != "refused" or (out / "variants" / "same").exists():
        problems.append(f"an unchanged scene as a colour variant was {same}")
    bsdf.inputs["Base Color"].default_value = (0.8, 0.05, 0.05, 1.0)
    r = bpy.ops.tw_bridge.export_colour_variant(name="Red Paint")
    vdir = out / "variants" / "red_paint"
    written = sorted(f.name for f in vdir.iterdir()) if vdir.is_dir() else []
    helm_sets = {st for e in man.get("parts", []) if e["object"].startswith("check_helm") for st in e["sets"]}
    body_sets = {st for e in man.get("parts", []) if not e["object"].startswith("check_helm") for st in e["sets"]}
    ok_names = written and all(any(f == f"{st}_{sx}.dds" for st in helm_sets for sx in ("diffuse", "specular", "normal", "mask"))
                               for f in written)
    if r != {"FINISHED"} or not ok_names or not any(f.endswith("_diffuse.dds") for f in written) \
            or any(f.startswith(tuple(body_sets - helm_sets)) for f in written if body_sets - helm_sets):
        problems.append(f"colour variant {r}: wrote {written}; helmet sets {sorted(helm_sets)}")
    for f in written:
        if (vdir / f).read_bytes()[:4] != b"DDS " or (vdir / f).read_bytes() == (out / f).read_bytes():
            problems.append(f"{f} is not a changed DDS")
    log("PASS" if not problems else "FAIL", name,
        f"{time.time() - t0:.1f}s; tagged {len(got)} meshes from collections (Helm 'wig x2' = version wig, How often 2); "
        f"parts list weights {weights}; unchanged scene refused as a colour variant; red helmet wrote {written}"
        + (f"; problems: {problems[:3]}" if problems else ""))


if __name__ == "__main__":
    if not bpy.app.background:
        raise SystemExit("Run this from the command line with -b so it can't touch an open .blend (see the top of the file).")
    OUT = Path(OUTPUT_DIR) if OUTPUT_DIR else Path(tempfile.mkdtemp(prefix="tw_bridge_checks_"))
    OUT.mkdir(parents=True, exist_ok=True)
    if not hasattr(bpy.types.Scene, "tw_bridge"):
        addon_utils.enable(ADDON)
    for run in CHECKS:
        run()
    out_file = OUT / "tw_bridge_check_report.txt"
    out_file.write_text("\n".join(report), encoding="utf-8")
    print("\n" + "=" * 70 + "\n" + "\n".join(report) + f"\n\nReport and test files are in {OUT}")
