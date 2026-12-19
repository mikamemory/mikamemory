#!/bin/bash
set -euo pipefail

HERE="$(cd -- "$(dirname -- "$0")" && pwd -P)"
ROOT="$(cd -- "$HERE/.." && pwd -P)"
PY="$ROOT/.venv/bin/python"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONFAULTHANDLER=1

if [[ ! -x "$PY" ]]; then
    echo "Run mac/Install.command first." >&2
    exit 1
fi

cd -- "$ROOT"
MODE="${1:-}"
case "$MODE" in
    --stop) exec "$PY" -u -m ControlCenter shutdown ;;
    --url) exec "$PY" -u -m ControlCenter web-url ;;
    --status) exec "$PY" -u -m ControlCenter web-status ;;
    --browser)
        if [[ $# -eq 2 ]]; then
            exec "$PY" -u -m ControlCenter web --browser "$2"
        fi
        exec "$PY" -u -m ControlCenter web ;;
    ""|--foreground) ;;
    *) echo "Usage: bash ./mac/Start.command [--foreground | --url | --status | --stop | --browser [executable]]" >&2; exit 2 ;;
esac

if [[ "$(uname -s)" != Darwin ]]; then
    exec "$PY" -u -m ControlCenter web
fi

IFS=$'\t' read -r LOG_DIR CACHE < <("$PY" -c 'from Composition.Installation import Installation; s=Installation(); s.ensure_runtime(); print(s.log_dir, s.runtime/"MacWindow", sep="\t")')
LOG="$LOG_DIR/MikaMemory-Control-Center.log"
SWIFT="$ROOT/ControlCenter/MacWindow.swift"
PLIST="$ROOT/ControlCenter/MacWindow.plist"

if [[ ! -r "$SWIFT" || ! -r "$PLIST" ]]; then
    echo "The Mac window files are missing. Run Update-MMGitHub.cmd and copy the updated files." >&2
    exit 1
fi

TARGET="arm64-apple-macosx13.0"
KEY="$({ printf '%s\n' "$TARGET"; /usr/bin/shasum -a 256 < "$SWIFT"; /usr/bin/shasum -a 256 < "$PLIST"; } | /usr/bin/shasum -a 256)"
KEY="${KEY%% *}"
DEST="$CACHE/$KEY"
APP="$DEST/MikaMemory.app"
BIN="$APP/Contents/MacOS/MikaMemory"
mkdir -p "$DEST"

if [[ ! -x "$BIN" ]]; then
    if ! /usr/bin/xcode-select -p >/dev/null 2>&1 || ! SWIFTC="$(/usr/bin/xcrun --sdk macosx --find swiftc 2>/dev/null)"; then
        echo "The native Mac window needs Apple's Command Line Tools for its first build." >&2
        echo "Install them with: xcode-select --install" >&2
        echo "Or open Control Center in a browser with: bash ./mac/Start.command --browser" >&2
        exit 1
    fi
    # Use the SDK from the selected tools, not the host OS version or Conda's SDKROOT.
    if ! SDK="$(/usr/bin/xcrun --sdk macosx --show-sdk-path)" || [[ ! -d "$SDK" ]]; then
        echo "Apple's selected Command Line Tools do not provide a macOS SDK." >&2
        echo "Check the selected tools with: xcode-select -p" >&2
        exit 1
    fi
    echo "Building MikaMemory's native window (first launch only)..."
    BUILD="$(mktemp -d "$DEST/Build.XXXXXXXX")"
    TEMP_APP="$BUILD/MikaMemory.app"
    TEMP_BIN="$TEMP_APP/Contents/MacOS/MikaMemory"
    trap 'rm -f -- "$TEMP_BIN" "$TEMP_APP/Contents/Info.plist"; rmdir -- "$TEMP_APP/Contents/MacOS" "$TEMP_APP/Contents" "$TEMP_APP" "$BUILD" 2>/dev/null || true' EXIT
    mkdir -p "$TEMP_APP/Contents/MacOS"
    cp "$PLIST" "$TEMP_APP/Contents/Info.plist"
    /usr/bin/plutil -lint "$TEMP_APP/Contents/Info.plist" >/dev/null
    if ! "$SWIFTC" -sdk "$SDK" -target "$TARGET" -swift-version 5 -parse-as-library -O \
        -framework AppKit -framework WebKit "$SWIFT" -o "$TEMP_BIN"; then
        printf 'MikaMemory build failed. Swift: %s\nmacOS SDK: %s\nTarget: %s\n' "$SWIFTC" "$SDK" "$TARGET" >&2
        exit 1
    fi
    # Atomically publish the finished bundle. A concurrent launcher might finish first.
    "$PY" -B - "$TEMP_APP" "$APP" <<'PYTHON'
import errno
import os
from pathlib import Path
import sys
staged, app = map(Path, sys.argv[1:])
try:
    os.rename(staged, app)
except OSError as exc:
    if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY) or not (app/"Contents/MacOS/MikaMemory").is_file():
        raise
PYTHON
    rm -f -- "$TEMP_BIN" "$TEMP_APP/Contents/Info.plist"
    rmdir -- "$TEMP_APP/Contents/MacOS" "$TEMP_APP/Contents" "$TEMP_APP" "$BUILD" 2>/dev/null || true
    trap - EXIT
fi

# The one-time handoff stays off the command line and out of the launcher log.
URL="$("$PY" -u -m ControlCenter web-url)"
if [[ "$MODE" == --foreground ]]; then
    printf '%s\n' "$URL" | "$BIN" "$CACHE/Navigation.json"
else
    printf '%s\n' "$URL" | /usr/bin/nohup "$BIN" "$CACHE/Navigation.json" >>"$LOG" 2>&1 &
    echo "Control Center launch requested. Diagnostics: $LOG"
fi
