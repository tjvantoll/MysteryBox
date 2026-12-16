# Enclosure

The enclosure studio for the Mystery Box webinar. Claude Code designs a 3D-printed case around the board, checks the fit, slices it for a Bambu Lab H2S and renders product images.

Start Claude Code in this folder (`cd enclosure && claude`). `CLAUDE.md` has the pipeline and rules. The skills are in `.claude/skills/`:

| skill | does |
|---|---|
| `enclosure-design` | parametric FreeCAD generator: `designs/<name>.json` → base, lid, fit check, STL/STEP |
| `note-hardware` | exact board outline, holes, connectors and heights from [blues/note-hardware](https://github.com/blues/note-hardware) |
| `view-model` | snapshots and a 3D viewer |
| `bambu-print` | headless slicing for the H2S; a person presses Print |
| `product-render` | Blender hero, transparent and GLB renders |

Needs: FreeCAD 1.1, Bambu Studio 2.09, Blender 5.2, f3d, `uv`, and `gh` signed in.

## Letter Know

The main box sits on top of the mailbox lid and holds the Notecarrier CX and the OLED. Small pods inside the mailbox hold the sensors. Qwiic cables chain them together through a hole in the lid.

| part | design | print files in `prints/letter-know/` |
|---|---|---|
| Main box (Notecarrier CX) | `designs/letter-know.json` | `letter-know_base` (the cap with the OLED window is still to come) |
| Distance pod (VL53L1X) | `designs/letter-know-tof.json` | `letter-know-tof_base`, `letter-know-tof_lid` |
| Climate pod (SHT40) | `designs/letter-know-sht40.json` | `letter-know-sht40_base`, `letter-know-sht40_lid` |
| Motion pod (LIS3DH) | `designs/letter-know-accel.json` | `letter-know-accel_base`, `letter-know-accel_lid` |

- Each part comes as STL (to print) and STEP (to edit in CAD).
- Print in PETG with no supports. Print the base as it is and the lid upside down. We used 0.24 mm layers and 10% infill.
- Fix the main box to the mailbox lid with two M3 or #6 screws through the floor. Screw heads must be under 3.5 mm tall.
- Fix the pods with one screw through the middle of the floor, or with VHB tape. Tubes inside each pod cap clamp the board, and the cap is a tight push fit.
- The distance pod has a 6 × 9 mm window sized from the keep-clear cones in ST's VL53L1X datasheet (DS12385, Fig. 19). If the sensor reads short, print that cap in black.

The Adafruit board sizes are in `boards/blues-boards.json`. To run the fit check against the real board models, download their STEP files from [adafruit/Adafruit_CAD_Parts](https://github.com/adafruit/Adafruit_CAD_Parts) into `boards/step/adafruit/` (that folder is gitignored).
