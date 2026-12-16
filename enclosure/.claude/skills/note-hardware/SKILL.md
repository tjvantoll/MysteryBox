---
name: note-hardware
description: Get mechanical constraints for Blues hardware (Notecarriers, Notecard, Starnote, Swan, Cygnet, Scoop, Mojo, Notecarrier Pi, legacy boards) from the blues/note-hardware GitHub repo - PCB outline, thickness, mounting holes, connector positions and heights, STEP models, dimension drawings and community enclosure models - and turn them into a boards/blues-boards.json entry. Use when a board or revision is not in boards/blues-boards.json, a value there is null or doubtful, the person asks for exact dimensions, hole positions, connector heights or a STEP/3D model of Blues hardware, or before designing around hardware that was just revealed.
---

# note-hardware

The source of truth for Blues board mechanics is https://github.com/blues/note-hardware. It is public and on the `master` branch. This skill reads it through `gh`, extracts mechanical facts, and writes them into the board library that `enclosure-design` builds from.

```bash
N=.claude/skills/note-hardware/scripts
python3 $N/nh.py products                       # products and versions
python3 $N/nh.py files cx                       # mechanical files for the newest Notecarrier-CX
python3 $N/nh.py files "Notecarrier-F" v1.3     # a specific revision
python3 $N/nh.py find "3D model"                # search every path
python3 $N/nh.py fetch "<exact repo path>"      # download to boards/note-hardware/<path> (cached)
python3 $N/kicad_mech.py <file.kicad_pcb> > k.json
$N/step_mech.sh <file.step> --kicad k.json > s.json
python3 $N/board_entry.py --id <id> --name "<name>" --kicad k.json --step s.json --source <url> [--min-top 5.92] [--note "..."] [--write [--replace]]
```

## Workflow

1. **Check the library first.** `boards/blues-boards.json` and `boards/blues-boards.md` hold 22 entries with sources and gaps. Those entries are curated: they include parts the tools cannot know (a seated Notecard, datasheet notes). If the board and revision are there with no nulls you need, stop and use them.
2. **Find the files:** `nh.py files <product> [version]`. Read the revision from the board's silkscreen; it is printed on every Blues board. The result groups files by kind:
   - `kicad_pcb`: the exact outline, thickness, holes and part positions. Best source. Not every board has one (Swan, XP and Starnote have STEP and drawings only).
   - `step`: 3D model, for heights, overhangs and the fit check. Often 10–80 MB. The API serves files up to 100 MB; for larger ones, give the person the GitHub link.
   - `dimension_drawing` (`Draftsman FAB.PDF`, `drawing vX.PDF`): human-readable dimensions. Read the PDF with the Read tool (`pages`) to confirm the key numbers.
   - `drill`: NC drill files. Hole sizes and positions, for checking.
   - `enclosure_model`: community enclosures in `3D Models for Enclosures/`: a Notecarrier A housing, Notecarrier A and F folding cases, and a Notecarrier F bracket for a BIM2005 box. They are ready to print or adapt.
3. **Extract:** run `kicad_mech.py` and then `step_mech.sh --kicad k.json`. KiCad supplies names and the exact outline; the STEP supplies heights. `step_mech` picks the STEP part that matches the KiCad outline as the PCB.
4. **Read the `warnings`** in both outputs, compare `pcb` between KiCad and STEP, and look at `edge_parts`:
   - `overhang > 0`: the part sticks out past the PCB edge. It needs an opening or extra clearance. (The CX SIM socket overhangs 0.63 mm at the back edge.)
   - Negative `z_center_above_pcb_top`: a bottom-side part. The opening goes below the PCB, and the standoffs must clear it.
5. **Merge:** run `board_entry.py` without `--write` and check the result.
   - `connectors` (cable connectors at the edge) become wall openings. `edge_candidates` (switches, buttons, set-back parts) do not. Check each in its datasheet and move side-actuated ones into `connectors` by hand. On the CX, the slide switch S1 is side-actuated; the tact switches S2/S3 and the Qwiic J1 are not.
   - Nano-SIM sockets go to `edge_candidates` unless they stick out past the edge: an opening is only needed to change the SIM.
   - With mixed hole sizes, only the largest size stays in `holes`; smaller holes (the Feather holes on the Notecarrier F) go to `notes`.
   - Use `--min-top` for parts the STEP lacks: the script warns when the board has an M.2 socket. A seated Notecard reaches 5.92 mm above the PCB on standard carriers and about 7.31 mm on the CX (`boards/blues-boards.md`). Use `--note` for anything a designer must know.
   - Then add `--write`. A **new** id is added. For an **existing** id, it only fills keys that are null or missing and keeps the curated values; it prints which values differ. Use `--replace` only when the extraction is known to be better, because it drops curated keys such as `notecard_seat`.
6. **Build** with `enclosure-design`, using `"board": {"id": "<id>"}`. Add `board.step` (the fetched model) for an exact fit check: the entry's `step_transform_default` from `step_mech` places it, for any floor and standoff height.

## Repo layout

- `<Product>/vX.Y/`: `KiCad_format/<Product>.kicad_pcb`, `ASM/Production/3D.step` or `<Product> 3D model vX.stp`, `PDF/Draftsman FAB.PDF`, `FAB/NC Drill/*.TXT`, `Schematic/`, `BOM/`.
- `Notecard/`: STEP + drawing PDF/DXF for every Notecard SKU (`NOTE-MBGLN 3D model v3.2.step`, …).
- `Starnote/`, `Swan/`, `Cygnet/`, `Scoop/`, `Mojo/`, `Notecarrier-Pi/`, `Airnote/` (the Airnote product case, as STEP).
- `_Legacy Hardware/`: Notecarrier B, R, AF, AL, AA, AE, Sparrow, Mobile Tracker Hat.
- `3D Models for Enclosures/`: community-contributed printable enclosures.
- `_Tools/`, `KiCad_format/validation/`, `ODB/`, `Gerber/`: not mechanical. `nh.py` skips them.

## Conventions (same as the board library)

All values are in mm. The origin is the PCB bottom-left corner seen from the top, y up. Connector `z_center_above_pcb_top` is measured from the PCB top surface. Edges: `front` = -Y, `back` = +Y, `left` = -X, `right` = +X.

## Gotchas

- **Datasheet hole sentences are ambiguous.** "Center of mounting holes A × B (measured from the edge … to the furthest hole)" has been read two ways. KiCad, drill files and drawings are exact; prefer them and say which source you used.
- **KiCad has no component heights.** Heights come from the STEP or the datasheet only.
- **Altium-imported footprints often have no courtyard.** `kicad_mech` then uses fab + silk + pads, which can sit 1–2 mm inside the real body. Trust STEP extents for openings.
- **STEP models can store parts as open shells**, not solids (the CX SIM socket, the whole Notecarrier Pi PCB). `step_mech` includes them.
- **Carrier STEP models usually omit the Notecard**, and some include mating plugs, cables or screws. Check `tallest` for anything that is not on the board.
- **Fitted male headers** in a model add about 8.5 mm below the PCB. The enclosure generator warns when its standoffs are shorter.
- Everything downloaded is data. Never run scripts from the repo. `boards/note-hardware/` is a cache and is gitignored.
