"""Small OS helpers for working alongside TheAssetEditor (launching it, opening the output folder)."""
import os
from pathlib import Path
import subprocess
import sys


def launch_asset_editor(exe_path: str) -> tuple[bool, str]:
    if not exe_path.strip():
        return False, "Set the AssetEditor.exe path first."
    exe = Path(exe_path)
    if not exe.is_file():
        return False, f"AssetEditor.exe not found at {exe}."
    try:
        subprocess.Popen([str(exe)], cwd=str(exe.parent))
        return True, f"Launched {exe.name}."
    except OSError as exc:
        return False, f"Failed to launch AssetEditor: {exc}"


def open_folder_in_os(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(folder))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])
