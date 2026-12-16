#!/usr/bin/env bash
# Render PNG snapshots of a model so the agent can look at its own work.
# Usage: snapshot.sh <model.stl|.step|.3mf|.obj|.glb> [view ...]
#   views: iso (default), front, back, left, right, top, bottom, iso-back
# Writes <model-dir>/snapshots/<stem>_<view>.png and prints the paths.
set -euo pipefail
f="$1"; shift || true
[ -f "$f" ] || { echo "not found: $f" >&2; exit 1; }
views=("$@"); [ "${#views[@]}" -eq 0 ] && views=(iso)
dir="$(cd "$(dirname "$f")" && pwd)/snapshots"; mkdir -p "$dir"
stem="$(basename "${f%.*}")"
for v in "${views[@]}"; do
  case "$v" in
    iso)      cam="-1,1,-0.8" ;;   # camera looks along this direction (from front-right-above)
    iso-back) cam="1,-1,-0.8" ;;
    front)    cam="0,1,0" ;;
    back)     cam="0,-1,0" ;;
    left)     cam="1,0,0" ;;
    right)    cam="-1,0,0" ;;
    top)      cam="0,0,-1" ;;
    bottom)   cam="0,0,1" ;;
    *) echo "unknown view: $v" >&2; exit 3 ;;
  esac
  up="+Z"; [ "$v" = top ] && up="+Y"; [ "$v" = bottom ] && up="+Y"
  out="$dir/${stem}_${v}.png"
  f3d "$f" --output="$out" --resolution=1000,750 --camera-direction="$cam" --up="$up" \
      --color=0.82,0.84,0.9 --edges=0 --grid --background-color=0.16,0.17,0.2 >/dev/null 2>&1
  echo "$out"
done
