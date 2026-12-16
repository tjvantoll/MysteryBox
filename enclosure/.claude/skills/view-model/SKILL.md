---
name: view-model
description: Show 3D models (STL, STEP, 3MF, OBJ, glTF) to the person in a viewer they can orbit - a Herdr model-view pane, an f3d window, or Quick Look - and render PNG snapshots from fixed views so the agent can check its own geometry. Use when asked to open, show, view or preview a model, enclosure, STL or STEP, or before handing off a design to check it visually.
---

# View model

```bash
V=.claude/skills/view-model/scripts
$V/open-model.sh out/<name>/<name>_exploded.stl      # Herdr pane beside the agent (or Quick Look outside Herdr)
$V/open-model.sh --f3d out/<name>/<name>_assembly.step   # standalone f3d window, best for screen sharing
$V/snapshot.sh out/<name>/<name>_exploded.stl iso top front   # PNGs for the agent to Read
```

## For the person (`open-model.sh`)

- **Inside Herdr** (`HC_TERMINAL_ID` set and the `model-view` mod installed), the model opens in a pane split to the right of the agent. **It re-renders when the file changes**, so after a rebuild just say it updated. Don't open the same file again. Views: `herdr-app do model-view.iso` (also `.front`, `.top`, `.right`, `.fit`, `.edges`, `.orbit:<deg>`).
- `--f3d`: an f3d window with `--watch` (reloads on change). It reads STEP too, and is good for the webinar screen share.
- Otherwise, Quick Look (STL/OBJ only, no STEP).
- Exit codes: 0 opened, 1 not found, 2 ambiguous (matches printed), 4 Herdr pane failed (then try `--f3d`).

## For the agent (`snapshot.sh`)

Views: `iso` (default), `iso-back`, `front`, `back`, `left`, `right`, `top`, `bottom`. Output goes to `<model dir>/snapshots/<stem>_<view>.png`. Read the PNGs and check:
- `iso` of `_exploded.stl`: overall shape, lid lip, branding.
- `top` of `_base.stl`: standoffs or pins line up with the board holes.
- `front`/`left`/...: the cutouts are on the right face and at the right height.
- `bottom` of `_lid.stl`: the debossed text is on the bed face (the lid prints upside down).

Snapshots are geometry checks. For marketing images, use the `product-render` skill.
