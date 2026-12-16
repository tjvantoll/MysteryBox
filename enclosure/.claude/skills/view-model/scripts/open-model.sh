#!/usr/bin/env bash
# Open one or more 3D model files in a viewer the user can rotate, zoom and pan.
#
# Inside Herdr (HC_TERMINAL_ID set, herdr-app on PATH, the model-view mod
# installed): each file opens in a model-view pane split to the right of the
# agent's own pane. It renders STL, STEP, 3MF, OBJ, glTF and re-renders when
# the file changes on disk.
# Elsewhere, or with --quicklook: macOS Quick Look (`qlmanage -p`), STL/OBJ/USDZ
# only. Preview.app cannot open STL.
#
# Usage: open-model.sh [--quicklook|--f3d] <file-or-name> [more ...]
#   --f3d opens a standalone f3d window (STEP too) that reloads when the file changes;
#   good for screen sharing outside Herdr.
#   - An existing path is used as is.
#   - A bare name (e.g. LegL.stl or LegL) is searched for under the current directory.
# Exit codes: 0 opened, 1 not found, 2 ambiguous name (matches printed), 3 bad usage,
#             4 Herdr pane could not be opened (error printed).

set -euo pipefail

quicklook=0
f3dwin=0
if [ "${1:-}" = "--quicklook" ]; then quicklook=1; shift; fi
if [ "${1:-}" = "--f3d" ]; then f3dwin=1; shift; fi

if [ "$#" -eq 0 ]; then
  echo "usage: open-model.sh [--quicklook|--f3d] <file-or-name> [more ...]" >&2
  exit 3
fi

files=()
for arg in "$@"; do
  if [ -f "$arg" ]; then
    files+=("$(cd "$(dirname "$arg")" && pwd)/$(basename "$arg")")
    continue
  fi
  name="$(basename "$arg")"
  case "$name" in
    *.*) pattern="$name" ;;
    *)   pattern="$name.stl" ;;
  esac
  matches=()
  while IFS= read -r m; do matches+=("$m"); done < <(
    find "$PWD" -type f -iname "$pattern" -not -path '*/.*' -not -path '*/node_modules/*' 2>/dev/null | sort
  )
  if [ "${#matches[@]}" -eq 0 ]; then
    echo "not found: $arg (searched $PWD for $pattern)" >&2
    exit 1
  elif [ "${#matches[@]}" -gt 1 ]; then
    echo "ambiguous: $arg matches ${#matches[@]} files:" >&2
    printf '  %s\n' "${matches[@]}" >&2
    exit 2
  fi
  files+=("${matches[0]}")
done

if [ "$f3dwin" -eq 1 ]; then
  for f in "${files[@]}"; do
    nohup f3d --watch --up=+Z --camera-direction=-1,1,-0.8 --grid --edges=0 --filename \
      --resolution=1280,900 "$f" >/dev/null 2>&1 &
    disown || true
    printf 'opened in an f3d window (reloads on change):\n  %s\n' "$f"
  done
  exit 0
fi

herdr_home="${HERDR_APP_HOME:-$HOME/.config/herdr-app}"
if [ "$quicklook" -eq 0 ] && [ -n "${HC_TERMINAL_ID:-}" ] && command -v herdr-app >/dev/null 2>&1 \
   && [ -f "$herdr_home/mods/model-view/main.js" ]; then
  # The agent's own pane: split there, not beside whatever the user has focused.
  pane="$(herdr-app ls | python3 -I -c '
import json, os, sys
tid = os.environ["HC_TERMINAL_ID"]
for s in json.load(sys.stdin)["spaces"]:
    for t in s["tabs"]:
        for x in t["terminals"]:
            if x["terminal"] == tid or x["terminal"].split("/")[-1] == tid:
                print(x["pane"]); sys.exit()
')" || pane=""
  for f in "${files[@]}"; do
    props="$(python3 -I -c 'import json, sys; print(json.dumps({"file": sys.argv[1]}))' "$f")"
    if [ -n "$pane" ]; then
      out="$(herdr-app do pane.split --pane "$pane" --direction right --mod model-view --props "$props" 2>&1)" || { echo "herdr: $out" >&2; exit 4; }
    else
      out="$(herdr-app do pane.split --direction right --mod model-view --props "$props" 2>&1)" || { echo "herdr: $out" >&2; exit 4; }
    fi
    newpane="$(printf '%s' "$out" | python3 -I -c 'import json, sys; print(json.load(sys.stdin).get("pane", ""))' 2>/dev/null || true)"
    printf 'opened in a Herdr model-view pane %s:\n  %s\n' "$newpane" "$f"
  done
  exit 0
fi

# One Quick Look panel at a time: close any panel this script opened before.
pkill -x qlmanage 2>/dev/null || true

# Detach so the panel stays open after this script returns.
nohup qlmanage -p "${files[@]}" >/dev/null 2>&1 &
disown || true

printf 'opened in Quick Look:\n'
printf '  %s\n' "${files[@]}"
