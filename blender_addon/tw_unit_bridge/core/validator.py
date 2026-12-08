from dataclasses import dataclass
import bpy


MAX_RMV2_VERTS = 65535
MAX_BONE_WEIGHTS = 4
WARSCAPE_FPS = 30  # Warhammer III; Pharaoh is 20 (the add-on's Game setting passes expected_fps)


@dataclass
class ValidationIssue:
    severity: str  # "ERROR" | "WARN"
    obj_name: str
    message: str


def validate_selection(context, expected_fps: int = WARSCAPE_FPS, game_name: str = "Total War",
                       tri_budget: tuple[str, int] | None = None) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    selected = list(context.selected_objects)

    if not selected:
        issues.append(ValidationIssue("ERROR", "Scene", "Select at least one mesh or armature."))
        return issues

    if context.scene.render.fps / context.scene.render.fps_base != expected_fps:
        issues.append(
            ValidationIssue(
                "WARN",
                "Scene",
                f"Scene FPS is {context.scene.render.fps / context.scene.render.fps_base:g}; {game_name} animations are {expected_fps} FPS.",
            )
        )

    if tri_budget:  # added by a separate AI (v0.5.3)
        from . import budget
        label, limit = tri_budget
        tris = budget.total(selected)
        if tris > limit:
            issues.append(ValidationIssue(
                "WARN", "Scene",
                f"{tris:,} triangles; CA's {label.lower()} budget is {limit:,}. Thousands of soldiers share a battle, so "
                f"press Reduce to Budget (AssetEditor's farther LODs scale from this)."))

    for obj in selected:
        if obj.type == "MESH":
            _validate_mesh(obj, issues)
        elif obj.type == "ARMATURE":
            _validate_armature(obj, issues)

    return issues


def _validate_mesh(obj: bpy.types.Object, issues: list[ValidationIssue]) -> None:
    mesh = obj.data

    vert_count = len(mesh.vertices)
    if vert_count > MAX_RMV2_VERTS:
        issues.append(
            ValidationIssue(
                "ERROR",
                obj.name,
                f"Has {vert_count} vertices (limit is {MAX_RMV2_VERTS}). Split by material or decimate.",
            )
        )

    if any(abs(s - 1.0) > 1e-4 for s in obj.scale):
        issues.append(ValidationIssue("WARN", obj.name, "Unapplied scale (Ctrl+A -> Apply Scale)."))
    euler = obj.matrix_basis.to_euler()
    if any(abs(r) > 1e-4 for r in euler):
        issues.append(ValidationIssue("WARN", obj.name, "Unapplied rotation (Ctrl+A -> Apply Rotation)."))

    arm_mod = next((m for m in obj.modifiers if m.type == "ARMATURE" and m.object), None)
    if arm_mod:
        arm_bones = {b.name for b in arm_mod.object.data.bones}
        orphan_groups = [vg.name for vg in obj.vertex_groups if vg.name not in arm_bones]
        if orphan_groups:
            issues.append(
                ValidationIssue(
                    "WARN",
                    obj.name,
                    f"{len(orphan_groups)} vertex group(s) not in armature '{arm_mod.object.name}' (e.g. {orphan_groups[0]}).",
                )
            )

        zero_weight = 0
        over_limit = 0
        for v in mesh.vertices:
            active_groups = [g for g in v.groups if g.weight > 1e-5]
            if not active_groups:
                zero_weight += 1
            elif len(active_groups) > MAX_BONE_WEIGHTS:
                over_limit += 1

        if zero_weight:
            issues.append(
                ValidationIssue("ERROR", obj.name, f"{zero_weight} vertices have zero bone weights.")
            )
        if over_limit:
            issues.append(
                ValidationIssue(
                    "ERROR",
                    obj.name,
                    f"{over_limit} vertices exceed {MAX_BONE_WEIGHTS} bone influences (use Auto-Fix Weights).",
                )
            )

    if not mesh.uv_layers:
        issues.append(ValidationIssue("ERROR", obj.name, "Missing UV map."))


def _validate_armature(obj: bpy.types.Object, issues: list[ValidationIssue]) -> None:
    if len(obj.name) > 64:
        issues.append(ValidationIssue("WARN", obj.name, "Skeleton name exceeds 64 chars."))

    anim = obj.animation_data
    if anim and anim.action:
        start, end = anim.action.frame_range
        if (end - start) < 1.0:
            issues.append(
                ValidationIssue(
                    "ERROR",
                    obj.name,
                    f"Action '{anim.action.name}' has fewer than 2 frames (single dynamic frames crash TW).",
                )
            )
