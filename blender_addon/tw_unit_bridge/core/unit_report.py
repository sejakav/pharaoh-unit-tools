"""unit_checks.json: what the add-on's own checks found, kept beside the unit's parts for the unit editor (roadmap A7).

Written by a separate AI (Claude), not the add-on's original author. No bpy, so the kit can test it on its own.

The unit editor reads <art folder>/unit_checks.json and lists, before a build, what Blender found:
  "detail": the detail-level check of the last Export Pharaoh Unit ({status, line, warnings, flat});
  "look":   the last "Looks Like CA?" report ({rows: [{object, material, flags}], flagged}).
Each entry carries "when" (seconds since 1970) so the editor can say how old it is. Saving never fails an export.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

NAME = "unit_checks.json"
FORMAT = "tw_unit_bridge unit checks 1"


def save(folder, key: str, value: dict) -> Path | None:
    """Merge value under key into <folder>/unit_checks.json. Returns the path, or None if it could not be written."""
    try:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / NAME
        data = {}
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                data = {}
        data["format"] = FORMAT
        data[key] = dict(value, when=round(time.time()))
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        return path
    except OSError:
        return None


def detail_entry(res: dict) -> dict:
    """The detail-level check's result (lod_check.check) as kept for the editor."""
    return {"status": res.get("status", ""), "line": res.get("line", ""), "warnings": list(res.get("warnings", [])),
            "flat": list(res.get("flat", []))}


def look_entry(rows: list) -> dict:
    """The look report's rows (look.report) as kept for the editor: only what was flagged, per object and material."""
    flagged = [{"object": r.get("object", ""), "material": r.get("material", ""), "flags": list(r.get("flags", []))}
               for r in rows if r.get("flags")]
    return {"measured": len(rows), "flagged": flagged}
