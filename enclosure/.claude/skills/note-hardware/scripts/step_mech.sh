#!/usr/bin/env bash
# Mechanical facts from a board STEP model.
# Usage: step_mech.sh <model.step> [--kicad kicad.json]
set -euo pipefail
[ -f "${1:-}" ] || { echo "usage: step_mech.sh <model.step> [--kicad kicad.json]" >&2; exit 3; }
export STEP_MECH_FILE="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"; shift
while [ $# -gt 0 ]; do
  case "$1" in
    --kicad) export STEP_MECH_KICAD="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"; shift 2 ;;
    *) echo "unknown option $1" >&2; exit 3 ;;
  esac
done
here="$(cd "$(dirname "$0")" && pwd)"
log="$(mktemp -t step-mech)"
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd "$here/step_mech.py" >"$log" 2>&1 || true
if grep -q 'STEP_MECH>>>' "$log"; then sed -n '/<<<STEP_MECH/,/STEP_MECH>>>/p' "$log" | sed '1d;$d'; rm -f "$log"
else tail -20 "$log"; rm -f "$log"; exit 1; fi
