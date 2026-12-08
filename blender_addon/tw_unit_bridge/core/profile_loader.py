from fnmatch import fnmatch
import json
from pathlib import Path
import re


PROFILES_DIR = Path(__file__).resolve().parent.parent / "profiles"
DEFAULT_PROFILE = PROFILES_DIR / "skeletons" / "wh3_humanoid01.json"

# "mixamorig:", "mixamorig1:", "mixamorig_" ... all mean the same Mixamo skeleton
_MIXAMO_PREFIX = re.compile(r"^mixamorig\d*[:_]")


class BoneMapError(ValueError):
    """Raised when the bone map doesn't cover the bones a step needs."""


def load_skeleton_profile(custom_path: str = "") -> dict:
    if custom_path:
        path = Path(custom_path)
        if not path.is_file():
            raise FileNotFoundError(f"Skeleton map JSON not found: {path}")
    else:
        path = DEFAULT_PROFILE
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def normalize_bone_name(name: str) -> str:
    return _MIXAMO_PREFIX.sub("", name.strip().lower())


def resolve_bone_map(source_bones: list[str], target_bones: list[str], profile: dict) -> dict[str, str]:
    """Source bone name -> target bone name, for every direct_map entry present on both rigs."""
    src_by_norm = {normalize_bone_name(b): b for b in source_bones}
    tgt_by_lower = {b.lower(): b for b in target_bones}

    resolved: dict[str, str] = {}
    for src_key, tgt_candidates in profile.get("direct_map", {}).items():
        actual_src = src_by_norm.get(normalize_bone_name(src_key))
        if not actual_src:
            continue
        candidates = [tgt_candidates] if isinstance(tgt_candidates, str) else list(tgt_candidates)
        for cand in candidates:
            actual_tgt = tgt_by_lower.get(cand.lower())
            if actual_tgt:
                resolved[actual_src] = actual_tgt
                break
    return resolved


def resolve_first_matching_bone(bones: list[str], candidates: list[str]) -> str | None:
    by_lower = {b.lower(): b for b in bones}
    by_norm = {normalize_bone_name(b): b for b in bones}
    for cand in candidates:
        hit = by_lower.get(cand.lower()) or by_norm.get(normalize_bone_name(cand))
        if hit:
            return hit
    return None


def require_core_bones(source_bones: list[str], target_bones: list[str], profile: dict, target_name: str) -> dict[str, str]:
    """Resolve the map and fail loudly unless every bone in the profile's "required" list matched."""
    bone_map = resolve_bone_map(source_bones, target_bones, profile)
    src_by_norm = {normalize_bone_name(b): b for b in source_bones}
    missing = []
    for key in profile.get("required", []):
        src = src_by_norm.get(normalize_bone_name(key))
        if src is None:
            missing.append(f"{key} (not on the Mixamo rig)")
        elif src not in bone_map:
            want = profile.get("direct_map", {}).get(key, [])
            want = [want] if isinstance(want, str) else want
            missing.append(f"{key} -> {'/'.join(want) or '?'}")
    total = len(profile.get("required", []))
    matched = total - len(missing)
    rm = profile.get("root_motion", {})
    if rm.get("target_hips_candidates") and not resolve_first_matching_bone(target_bones, rm["target_hips_candidates"]):
        missing.append(f"hips bone {'/'.join(rm['target_hips_candidates'])} not on the target rig")
    if missing:
        shown = ", ".join(missing[:6]) + (" ..." if len(missing) > 6 else "")
        raise BoneMapError(
            f"Bone map '{profile.get('name', '?')}' doesn't fit '{target_name}': {matched} of {total} core bones "
            f"matched. Missing: {shown}. Load a matching Skeleton Map JSON (or Save Map JSON and edit it)."
        )
    return bone_map


def resolve_weight_merges(source_bones: list[str], source_parents: dict[str, str | None],
                          bone_map: dict[str, str], target_bones: list[str], profile: dict) -> dict[str, str]:
    """Where each *unmapped* source bone's skin weights should go on the target rig.

    Order: explicit "merge_weights" entries, then legacy "collapse_weights_into" patterns, then the nearest
    mapped ancestor, so no weight is ever dropped.
    """
    tgt_by_lower = {b.lower(): b for b in target_bones}
    merges: dict[str, str] = {}

    explicit = {normalize_bone_name(k): v for k, v in profile.get("merge_weights", {}).items()}
    legacy = []
    for parent_key, patterns in profile.get("collapse_weights_into", {}).items():
        parent_src = next((b for b in source_bones if normalize_bone_name(b) == normalize_bone_name(parent_key)), None)
        if parent_src in bone_map:
            legacy.append(([normalize_bone_name(p) for p in patterns], bone_map[parent_src]))

    for b in source_bones:
        if b in bone_map:
            continue
        n = normalize_bone_name(b)
        tgt = tgt_by_lower.get(explicit[n].lower()) if n in explicit else None
        if tgt is None:
            tgt = next((t for pats, t in legacy if any(fnmatch(n, p) for p in pats)), None)
        if tgt is None:
            p = source_parents.get(b)
            while p is not None and p not in bone_map:
                p = source_parents.get(p)
            tgt = bone_map.get(p) if p else None
        if tgt:
            merges[b] = tgt
    return merges


def resolve_prop_follow(target_bones: list[str], bone_map: dict[str, str], profile: dict) -> dict[str, str]:
    """prop bone -> hand bone it should follow, for pairs present on the target rig and not driven directly."""
    tgt = set(target_bones)
    driven = set(bone_map.values())
    return {p: h for p, h in profile.get("prop_follow", {}).items() if p in tgt and h in tgt and p not in driven}


def infer_clip_in_place(clip_stem: str, profile: dict, default_in_place: bool = False) -> bool:
    """Heuristically choose root-motion vs. in-place based on the Mixamo clip filename."""
    lower = clip_stem.lower()
    kw = profile.get("batch_root_motion_keywords", {})
    for word in kw.get("locomotion", []):
        if word in lower:
            return False
    for word in kw.get("in_place", []):
        if word in lower:
            return True
    return default_in_place


def export_resolved_profile(source_bones: list[str], target_bones: list[str], base_profile: dict, out_path: Path) -> Path:
    """Write the current match as an editable JSON map (every direct_map entry, matched or not)."""
    bone_map = resolve_bone_map(source_bones, target_bones, base_profile)
    exported = dict(base_profile)
    exported["name"] = f"Custom map ({out_path.stem})"
    exported["direct_map"] = {}
    for key, cands in base_profile.get("direct_map", {}).items():
        src = next((b for b in source_bones if normalize_bone_name(b) == normalize_bone_name(key)), None)
        exported["direct_map"][key] = [bone_map[src]] if src in bone_map else (cands if isinstance(cands, list) else [cands])
    exported["_unmatched_source_keys"] = [
        k for k in base_profile.get("direct_map", {})
        if next((b for b in source_bones if normalize_bone_name(b) == normalize_bone_name(k)), None) not in bone_map
    ]
    exported["_target_bones_not_driven"] = [b for b in target_bones if b not in set(bone_map.values())]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(exported, indent=2), encoding="utf-8")
    return out_path
