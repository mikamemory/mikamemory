#!/bin/bash
set -eu
HERE="$(cd -- "$(dirname -- "$0")" && pwd -P)"
cd -- "$HERE/.."
# Retain the proven macOS interpreter search from MikaMemory's installer.
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"

usable_python() {
    command -v "$1" >/dev/null 2>&1 &&
        "$1" -c 'import sys, venv; assert sys.version_info >= (3,12)' 2>/dev/null
}

PY=""
if [ -n "${MIKAMEMORY_PYTHON:-}" ]; then
    if usable_python "$MIKAMEMORY_PYTHON"; then
        PY="$MIKAMEMORY_PYTHON"
    else
        echo "The selected Python must be 3.12 or newer with venv." >&2
        exit 1
    fi
else
    for candidate in python3.12 python3; do
        if usable_python "$candidate"; then
            PY="$candidate"
            break
        fi
    done
fi
if [ -z "$PY" ]; then
    echo "Python 3.12 or newer with venv is required." >&2
    exit 1
fi

"$PY" -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c 'import mcp, uvicorn, httpx, pypdf, pypdfium2, PIL; import ControlCenter.WebAdapter; print("MikaMemory dependencies verified")'
# Preserve the original installer's macOS Finder launch permission.
chmod +x "$HERE/Install.command" "$HERE/Start.command" "$HERE/MikaMemory.app/Contents/MacOS/MikaMemoryLauncher"
test -x "$HERE/Install.command" && test -x "$HERE/Start.command" && test -x "$HERE/MikaMemory.app/Contents/MacOS/MikaMemoryLauncher" || { echo "Launcher execute permission could not be set." >&2; exit 1; }
echo "Installation complete. Open MikaMemory.app in the mac folder."
