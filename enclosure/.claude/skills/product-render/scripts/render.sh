#!/usr/bin/env bash
# Headless Blender product renders. Usage: render.sh --design out/<name> [--shots hero,transparent,...] [options]
# See render.py for all options. Prints RENDERED <path> per output.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
BL=/Applications/Blender.app/Contents/MacOS/Blender
log="$(mktemp -t product-render)"
if ! "$BL" -b --factory-startup --python "$here/render.py" -- "$@" >"$log" 2>&1; then
  grep -E 'Error|Traceback|raise|SystemExit' -A3 "$log" | tail -30; rm -f "$log"; exit 1
fi
grep -E '^(RENDERED|OUTPUTS)' "$log" || { tail -30 "$log"; rm -f "$log"; exit 1; }
rm -f "$log"
