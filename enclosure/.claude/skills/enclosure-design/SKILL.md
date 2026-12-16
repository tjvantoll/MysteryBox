---
name: enclosure-design
description: Design a 3D-printable enclosure (base + lid) around a PCB with a parametric FreeCAD generator, check the fit, and export print-ready STL/STEP. Use when asked to design, change or fix an enclosure, case, box or housing for a board (Notecarrier, Swan, Cygnet, Feather or any PCB), add a cutout, port, vent, window, logo or text, or make it print faster.
---

# Enclosure design

One JSON params file per design in `designs/`, one generator: `scripts/enclosure.py`.
A build takes about 2 seconds and writes everything to `out/<name>/`.

## Workflow

1. **Identify the board.** Look it up in `boards/blues-boards.json` (and `boards/blues-boards.md`, which lists sources, confidence and gaps). There are 22 entries: Notecarrier F (alone, + Swan, + Cygnet), X, XM, XP, XS, XI, CX, A, B, R, Pi, Notecard, Starnote, Swan, Cygnet and Scoop, plus generic Feather and SparkFun 1×1 fallbacks. Use one as `"board": {"id": "..."}`. The fallbacks have no PCB thickness, so measure it and set `board.pcb`. If the board or revision is not there, or a value you need is null, use the **`note-hardware` skill**: it extracts exact outline, holes, connectors and heights from the blues/note-hardware repo (KiCad + STEP) and writes a library entry. For non-Blues boards, use the datasheet, and ask the person to confirm with calipers. **Do not guess a dimension.** Say which values are measured and which are estimates.
2. **Write `designs/<name>.json`.** Start from `designs/example-notecarrier-cx.json` (a full example: split, real STEP fit check, top openings for a Qwiic cable and two LEDs, and a SIM slot), `designs/example-fast-base.json` (the leanest, fastest base) or `designs/test-carrier-b-split.json`. Board `connectors` (side openings) become cutouts automatically. Items in the board's `other_features` with `access: top` (buttons, LEDs) do **not**: add a `top` cutout for each one the product needs. Header pins, Notecard seats and similar are listed in the board entry too (`header_pins_*`, `notecard_seat`).
3. **Build:** `.claude/skills/enclosure-design/scripts/build.sh designs/<name>.json`, which prints a JSON report.
4. **Read the report.** Read `warnings` and act on each one: the standoffs were raised for parts under the PCB, header pins reach below the standoffs, the board has no mounting holes, or the text was shrunk. `fit_check.ok` must be `true`: every interference volume (PCB/base, PCB/lid, base/lid, components/lid) is 0 and both solids are valid. If it is not, fix the params and build again. Never hand off a design that fails the check.
5. **Look at it:** run the `view-model` skill's `snapshot.sh` on `out/<name>/<name>_exploded.stl` (views `iso`, then `top` to check standoffs and cutouts), and Read the PNGs. Then check the printed side: snapshot `<name>_base.stl` from `left`, `right`, `front` and `back`. Every side opening must have full wall above it or be open to the top. Open it for the person with `open-model.sh`.
6. **Show it in FreeCAD (live demo):** with FreeCAD open, call the FreeCAD MCP `execute_code` tool with the code below. FreeCAD runs it in its own process, so replace `<ENCLOSURE>` with the absolute path of this folder (`pwd`):
   ```python
   import sys; sys.path.insert(0, "<ENCLOSURE>/.claude/skills/enclosure-design/scripts")
   import importlib, enclosure; importlib.reload(enclosure)
   print(enclosure.run("<ENCLOSURE>/designs/<name>.json", show=True))
   ```
   This builds the same parts into a coloured document (white base, translucent blue lid, green board) and fits the view. Then call `get_view` (`Isometric`) to grab a screenshot.
7. Hand off to `bambu-print` (base first) and `product-render`.

## Params (all mm)

| key | default | meaning |
|---|---|---|
| `name` | `enclosure` | output base name, also `out/<name>/` |
| `board.id` | — | load a board from `boards/blues-boards.json`; other `board.*` keys override it |
| `board.pcb` | required | `[length_x, width_y, thickness]` |
| `board.holes` | `[]` | `[{"x","y","d"}]` from the PCB bottom-left corner |
| `board.max_component_height_top` | 10 | tallest part above the PCB (headers, antenna, Notecard + screw) |
| `board.connectors` | `[]` | `{"name","edge","offset","z_center_above_pcb_top","w","h","shape"}`. Each becomes a cutout when `auto_connector_cutouts` is true |
| `board.step` | — | optional STEP of the board, used for the fit check; `step_transform` `{"rotate":[["z",90]],"translate":[dx,dy],"pcb_bottom_z":z}` (z = the model's PCB bottom; valid for any floor/standoff), else the library entry's `step_transform_default`, else its bbox is aligned to the PCB origin |
| `wall` / `floor` / `lid_thickness` | 2.0 / 1.6 / 1.6 | shell thicknesses |
| `clearance` | 0.6 | PCB edge to inner wall |
| `top_gap` | 1.0 | tallest part to lid underside. The generator raises it so the lid lip clears the tallest part |
| `corner_radius` | 3.0 | outer vertical edges |
| `fit_tolerance` | 0.2 | lid lip gap per side (PETG on a Bambu printer: 0.15 is tight, 0.25 is loose) |
| `standoff` | `{"height":4,"outer_d":5.5,"style":"pin"}` | the height is raised automatically to clear `max_component_height_bottom` + 0.5. `pin` = locating pins through the PCB holes (no screws); `screw` = pilot holes (`screw_pilot_d` 2.2 for M2.5 self-tappers) |
| `lid` | `{"style":"lip","lip_depth":2.5,"lip_wall":1.2}` | friction-fit lip (the only style; a screwed lid is not built) |
| `split_above_pcb_top` | none | **Use this for the webinar.** The base walls stop this far above the PCB top (for example 2.0) and the lid becomes a deep cap that slides over a lip ring. The shallow base prints much faster, so it can print live and the cap later. Example: `designs/test-carrier-b-split.json` |
| `cutouts` | `[]` | `{"face":"front/back/left/right/top","u","z" (or "v" for top),"w","h","shape":"rect/round","d","r","label"}` |
| `cutout_margin` | 0.8 | added on each side of every cutout |
| `min_bridge` | 1.2 | the least full wall kept above a side opening in the base, or below it in the upside-down lid. With less, the opening becomes a notch open to that part's edge, and the other part forms that edge when assembled. The build lists each notch in `warnings` and as `notch` in the report |
| `usb_c_plug_opening` | [12.5, 6.5] | minimum [w, h] of an automatic USB-C opening, so the plug overmould reaches the receptacle. Measure the real cable and set it; `[0, 0]` = receptacle size |
| `micro_usb_plug_opening` | null | the same for Micro-USB. No default: the build warns until you measure the plug and set it |
| `vents` | none | `{"count","length","width","pitch","u","v"}`: slots through the lid |
| `text` | none | `{"string","size","depth","u","v","font","rotate"}`: debossed into the lid top. When the text only fits along the lid's long axis it turns 90° automatically (set `rotate` to 0 to stop that). If it still does not fit, it is scaled down, with a warning |
| `explode_gap` | 25 | lid lift in the exploded export |

Faces: `front` = -Y edge, `back` = +Y, `left` = -X, `right` = +X, `top` = lid. Side cutouts: `u` = position along the face from the PCB origin (x for front/back, y for left/right), `z` = centre height above the PCB **top**. Top cutouts: `u`,`v` = x,y.

## Outputs (`out/<name>/`)

- `<name>_base.stl/.step`: print as is (opening up).
- `<name>_lid.stl/.step`: already flipped, top face on the bed.
- `<name>_exploded.stl`, `_assembled.stl`, `_assembly.step`: for viewing.
- `_asm_lid.stl`, `_exploded_lid.stl`, `_exploded_board.stl`, `_board.stl`: for `product-render`.
- `<name>.FCStd`, `<name>_report.json`.

## Design rules for FDM on the H2S (0.4 mm nozzle, PETG)

- Check every part in its print orientation: the base as built, the lid upside down (the exported `_lid.stl` is already flipped). Material that starts in mid-air does not print: a thin strip over an opening, an overhang past 45°, a loose island. Find these before slicing, and fix them in `enclosure.py`, not in one design's params.
- No feature thinner than 0.8 mm (two 0.4 mm lines). Thinner walls and ribs print as one weak line, or not at all.
- Walls are 1.6 to 2.0 mm, and the floor is at least 1.2 mm. Keep the text depth at 0.6 mm or more and its stroke at 0.8 mm or more. Text below 6 mm high does not read.
- Use no supports. Round side holes up to about 8 mm bridge cleanly. For wider openings, use a rect with a flat top (bridge). Top cutouts are always fine.
- A thin strip over a side opening does not print. In a split design, a USB-C opening reaches the lip ring, and on the first test print a 0.6 mm ring strip over the USB-C/S1 slot failed. `min_bridge` now opens such openings to the base top. Do not lower it to keep the strip.
- To get a USB plug through, make the opening the plug's overmould size, not the receptacle size (USB-C plug: about 12.5 × 6.5).
- Antenna: no metal, and keep the u.FL/flex antenna away from walls with text or vents. An SMA bulkhead needs a 6.5 mm round hole.
- **Faster prints:** set `split_above_pcb_top` (1.5 to 2) so the live base is a shallow tray. Measured on the largest likely board (Notecarrier F + Swan, 56 × 108 mm): split base 33 min; with `wall` 1.6, `floor` 1.2, `standoff.height` 3, 0.24 mm layers and 10% infill, 25 min (`designs/example-fast-base.json`); the cap then takes 31 min. About 8–10 min of any print is start-up. On the 45 mm Carrier B, the base takes 24 min split against 32 min flat. Then lower `max_component_height_top` to the real value, use `wall` 1.6 and `floor` 1.2, and slice with `--process "0.24mm Standard @BBL H2S"` and `--set sparse_infill_density=10%`. In the Print dialog, turn off bed levelling and flow calibration. Base height drives print time more than any other value.

## Gotchas

- The board proxy is a conservative block (the full PCB footprint × `max_component_height_top`). A clash reported for `components_vs_lid` is real only for parts that reach the edges. Give a `board.step` for an exact check: STEP files are in `boards/step/` (not in git: `boards/blues-boards.md` says how to fetch them). Each needs the `step_transform` from the table in `boards/blues-boards.md`: `{"translate": [dx, dy], "pcb_bottom_z": -T}` (the CX and Pi entries carry it as `step_transform_default`, so no transform is needed for them). Without it, overhanging parts shift the model. A STEP build takes about 7 s instead of 2 s.
- If a Boolean leaves `base_valid`/`lid_valid` false, or `base_solids`/`lid_solids` is not 1, a cutout probably only grazes a face or cuts a part in two. Move it 0.1 mm or resize it.
- `fit_check` compares the enclosure with the same numbers it was built from, so it cannot catch a wrong board dimension. Only calipers, the datasheet or a `board.step` can.
- Text uses `/System/Library/Fonts/Supplemental/Arial Bold.ttf` by default. A missing font skips the text silently.
