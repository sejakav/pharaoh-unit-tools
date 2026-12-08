from pathlib import Path

import bpy

MARKER_PREFIX = "//skeleton//"


def safe_stem(name: str) -> str:
    return "".join(c if c.isalnum() or c in "_-" else "_" for c in name).strip("_") or "unit_export"


def scene_markers(context) -> list[bpy.types.Object]:
    return [o for o in context.view_layer.objects if o.name.startswith(MARKER_PREFIX)]


def _prepare_marker(context, game_skeleton: str):
    """Find or make the //skeleton//<name> node AssetEditor needs to bind to a game skeleton.

    Returns (marker object or None, cleanup callable).
    """
    markers = scene_markers(context)
    if len(markers) > 1:
        chosen = [m for m in markers if m.select_get()]
        if len(chosen) != 1:
            raise ValueError(f"The scene has {len(markers)} //skeleton// markers; select exactly one of them to export.")
        markers = chosen
    if markers:
        return markers[0], (lambda: None)

    name = game_skeleton.strip().lower()
    if not name:
        return None, (lambda: None)
    full = MARKER_PREFIX + name
    existing = bpy.data.objects.get(full)
    coll = context.scene.collection
    if existing is not None:  # in the file but not in this view layer: link it just for the export
        coll.objects.link(existing)
        return existing, (lambda: coll.objects.unlink(existing))
    marker = bpy.data.objects.new(full, None)
    coll.objects.link(marker)
    if marker.name != full:  # name clash we couldn't see; don't export a broken marker
        bpy.data.objects.remove(marker, do_unlink=True)
        raise ValueError(f"Couldn't create an object named '{full}'.")
    return marker, (lambda: bpy.data.objects.remove(marker, do_unlink=True))


def export_staging_glb(
    context,
    out_dir: Path,
    filename_stem: str,
    export_animations: bool = True,
    game_skeleton: str = "humanoid01",
) -> tuple[Path, str | None]:
    """Export the selection (plus the rig its meshes use and the skeleton marker) as a .glb for AssetEditor.

    Only the active action of each object is exported, so every file holds exactly one animation.
    """
    selected = [o for o in context.selected_objects if o.type in {"MESH", "ARMATURE", "EMPTY"}]
    if not any(o.type in {"MESH", "ARMATURE"} for o in selected):
        raise ValueError("Select the TW rig and/or its meshes to export.")

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{safe_stem(filename_stem)}.glb"

    to_export = set(selected)
    for o in selected:
        if o.type == "MESH":
            for m in o.modifiers:
                if m.type == "ARMATURE" and m.object is not None:
                    to_export.add(m.object)

    prev_sel = list(context.selected_objects)
    prev_active = context.view_layer.objects.active
    scene = context.scene
    prev_range = (scene.frame_start, scene.frame_end)
    # Added by a separate AI (v0.5.2): with one armature, the exporter also gathers every other armature action in
    # the file (export_anim_single_armature, on by default), and their ranges leaked into the clip: a 365-frame
    # bake exported 547 keys next to its 547-frame Mixamo source. That option is now off; as a second guard the
    # export is also clipped to the exported actions' own frame range.
    clip_range = None
    if export_animations:
        ranges = [o.animation_data.action.frame_range for o in to_export
                  if o.type == "ARMATURE" and o.animation_data and o.animation_data.action]
        if ranges:
            clip_range = (int(round(min(r[0] for r in ranges))), int(round(max(r[1] for r in ranges))))
    marker, cleanup = _prepare_marker(context, game_skeleton)
    try:
        if clip_range:
            scene.frame_start, scene.frame_end = clip_range
        if marker is not None:
            to_export.add(marker)
        for o in context.view_layer.objects:
            o.select_set(o in to_export)
        bpy.ops.export_scene.gltf(
            filepath=str(out_path),
            export_format="GLB",
            use_selection=True,
            export_yup=True,
            export_apply=False,
            export_texcoords=True,
            export_normals=True,
            export_tangents=True,
            export_materials="EXPORT",
            export_skins=True,
            export_all_influences=False,
            export_animations=export_animations,
            export_animation_mode="ACTIVE_ACTIONS",
            export_anim_single_armature=False,
            export_frame_range=clip_range is not None,
            export_anim_slide_to_zero=True,
            export_force_sampling=True,
            export_optimize_animation_size=False,
            export_cameras=False,
            export_lights=False,
        )
    finally:
        scene.frame_start, scene.frame_end = prev_range
        marker_name = marker.name if marker is not None else None
        for o in context.view_layer.objects:  # restore selection before the temporary marker goes away
            o.select_set(o in prev_sel)
        if prev_active is not None and prev_active.name in context.view_layer.objects:
            context.view_layer.objects.active = prev_active
        cleanup()
        context.view_layer.update()
    if export_animations:
        _name_single_animation(out_path, filename_stem)
    return out_path, marker_name


def _name_single_animation(path: Path, name: str) -> None:
    """The exporter calls an ACTIVE_ACTIONS animation "Animation"; AssetEditor names the .anim after it.

    Rewrites the .glb's JSON chunk so the animation carries the clip's name instead.
    """
    import json
    import struct

    data = path.read_bytes()
    magic, version, _total = struct.unpack_from("<4sII", data, 0)
    json_len, json_type = struct.unpack_from("<II", data, 12)
    if magic != b"glTF" or json_type != 0x4E4F534A:
        return
    doc = json.loads(data[20:20 + json_len])
    anims = doc.get("animations", [])
    if len(anims) != 1:
        return
    anims[0]["name"] = safe_stem(name)
    body = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    body += b" " * ((4 - len(body) % 4) % 4)
    rest = data[20 + json_len:]
    out = struct.pack("<4sII", magic, version, 12 + 8 + len(body) + len(rest)) + struct.pack("<II", len(body), json_type) + body + rest
    path.write_bytes(out)
