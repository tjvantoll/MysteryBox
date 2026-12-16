#!/usr/bin/env bash
# Build an enclosure headless: build.sh <params.json>
# Prints the JSON report (fit check, sizes, output files).
set -euo pipefail
params="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
here="$(cd "$(dirname "$0")" && pwd)"
FC=/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd
log="$(mktemp -t enclosure-build)"
# freecadcmd prints progress noise; keep only the report between the markers.
"$FC" -c "import sys; sys.path.insert(0, '$here'); import enclosure; print('<<<REPORT'); print(enclosure.run('$params')); print('REPORT>>>')" >"$log" 2>&1 || { tail -40 "$log"; exit 1; }
if ! grep -q 'REPORT>>>' "$log"; then tail -40 "$log"; exit 1; fi
sed -n '/<<<REPORT/,/REPORT>>>/p' "$log" | sed '1d;$d'
rm -f "$log"
