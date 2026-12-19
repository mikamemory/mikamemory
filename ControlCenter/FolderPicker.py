"""Native file and folder selection for the owner-local ControlCenter."""
import os
from pathlib import Path
import subprocess
import sys

WINDOWS_PICKER = Path(__file__).with_name("SelectFolder.ps1")
MAC_PICKER = Path(__file__).with_name("SelectFolder.applescript")
WINDOWS_FILE_PICKER = Path(__file__).with_name("SelectUnslothFile.ps1")
MAC_FILE_PICKER = Path(__file__).with_name("SelectUnslothFile.applescript")
FOLDER_START_ENV = "MIKAMEMORY_FOLDER_START"
FILE_NAME_ENV = "MIKAMEMORY_FILE_NAME"


def _select(start, *, windows, mac, kind, filename=""):
    start = (start if start.is_dir() else Path.home()).resolve()
    options = dict(capture_output=True, text=True, encoding="utf-8", errors="strict")
    if os.name == "nt":
        command = ["powershell.exe", "-NoProfile", "-STA", "-Command", windows.read_text(encoding="utf-8")]
        options["env"] = {**os.environ, FOLDER_START_ENV: str(start), FILE_NAME_ENV: filename}
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    elif sys.platform == "darwin":
        command = ["osascript", "-e", mac.read_text(encoding="utf-8"), str(start)]
    else:
        raise RuntimeError(f"Native {kind} selection is available on Windows and macOS; enter the path directly on this platform.")
    result = subprocess.run(command, **options)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"{kind.capitalize()} selection failed.")
    selected = result.stdout.rstrip("\r\n")
    return str(Path(selected)) if selected else None


def select_folder(initial):
    """Return a selected absolute path, or None when the owner cancels."""
    return _select(Path(initial).expanduser(), windows=WINDOWS_PICKER, mac=MAC_PICKER, kind="folder")


def select_unsloth_file(initial):
    """Browse for an existing database; cancellation does not update the field."""
    path = Path(initial).expanduser()
    start, filename = (path, "") if path.is_dir() else (path.parent, path.name if path.is_file() else "")
    return _select(start, windows=WINDOWS_FILE_PICKER, mac=MAC_FILE_PICKER, kind="file", filename=filename)
