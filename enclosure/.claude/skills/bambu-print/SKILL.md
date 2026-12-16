---
name: bambu-print
description: Slice STL/3MF/STEP models headless for the Bambu Lab H2S with the Bambu Studio CLI, report print time and filament, and open the sliced plate in Bambu Studio so the person can press Print. Use when asked to print, slice, send to the printer, get a print-time estimate, or make a part print faster.
---

# Bambu print (H2S)

The agent slices. **The person starts the print** in Bambu Studio. This skill never sends a job to the printer.

## Quick start

```bash
S=.claude/skills/bambu-print/scripts/slice.py
python3 $S out/<name>/<name>_base.stl                       # estimate only
python3 $S out/<name>/<name>_base.stl --open                # and open in Bambu Studio
python3 $S out/<name>/<name>_base.stl --process "0.24mm Standard @BBL H2S" \
    --set sparse_infill_density=10% --name <name>_base_fast  # faster
python3 $S out/<name>/<name>_base.stl out/<name>/<name>_lid.stl --name <name>_both   # one plate
```

The script prints JSON with `ok`, `file` (the `.gcode.3mf`), `plates[].print_time`, `weight_g`, `filaments`, `support_used`, `outside_plate`, `settings`, `bbox_mm` and `plate_preview_png`. Read the plate preview PNG to check the layout.

A part that prints a strip or island in mid-air has a design fault. Fix it with the `enclosure-design` skill. Do not turn on supports.

## Workflow

1. Slice the part, by default without `--open`, and report the print time and grams in one line.
2. If the time does not fit the budget (in the webinar, the base must print during the session), apply the levers in order. Re-slice after each one:
   1. `--process "0.24mm Standard @BBL H2S"`
   2. `--set sparse_infill_density=10%`, `--set wall_loops=2`
   3. Change the geometry (the `enclosure-design` skill): thinner floor and wall, lower walls.
3. Before you open the file for printing, confirm with the person that **the plate is clear, the plate type is right and filament is loaded**. Then run again with `--open`. Bambu Studio opens the sliced project. The person checks the AMS slot mapping and presses **Print plate**. Tell them the Print dialog can turn off bed levelling and flow calibration to save a few minutes. If Bambu Studio shows the plate as not sliced, or the Print dialog reports a printer mismatch, they press **Slice plate** (about 2 s) and then **Print plate**. The GUI then slices with the same project settings.

## Defaults

- Printer `Bambu Lab H2S 0.4 nozzle`, process `0.20mm Standard @BBL H2S`, filament `Bambu PETG Basic @BBL H2S`.
- Plate: the plate type last selected in the Bambu Studio GUI (Textured PEI). Override with `--bed "Cool Plate"` etc.
- Orientation is kept as exported, because enclosure parts come out print-ready. Pass `--orient` for other models.
- Other filaments: `--filament "Bambu PLA Basic @BBL H2S"`. List the names with `python3 $S x --list filament` (also `machine`, `process`).

## Why the script flattens profiles

The Bambu Studio CLI ignores `inherits`/`include` in system profiles. Given raw system JSON, it silently slices with defaults: PLA temperatures, Cool Plate, and a 46-character stub start G-code. `slice.py` resolves the chain from `~/Library/Application Support/BambuStudio/system/BBL/` first. It also passes `--outputdir` + a bare `--export-3mf` name, because the CLI joins the two. After slicing, it writes the printer's `printer_model_id` (`O1S` for the H2S) into `slice_info.config`, because the CLI leaves it empty and GUI-sliced files carry it.

## Errors

- `Filaments are not compatible with the plate type`: pass a plate that suits the filament (PETG: Textured PEI or Engineering, not Cool Plate).
- `no <kind> profile named ...`: the error lists close matches. Use `--list`.
- `outside_plate: true`: the parts don't fit on one plate. Slice them separately.

## Safety

- Never read, print or log the printer access code or serial from `BambuStudio.conf`. The script reads only the `curr_bed_type` key there.
- Don't start a print without the person's confirmation, even when asked to "just print it".
