# Mystery Box enclosure studio

This is the enclosure workstream for the Blues webinar "AI Best Practices, Put to the Test: Build an IoT Product in One Hour" (16 Dec 2026, 11:00 EST / 16:00 GMT). The hardware is a mystery until the session starts. Design an enclosure around it live, print the base during the session, and make marketing images for the product site.

This folder is `enclosure/` in the MysteryBox repo. **Start Claude Code in this folder**, not in the repo root: the skills in `.claude/skills/`, the FreeCAD MCP in `.mcp.json` and every script path assume it.

## Pipeline

1. **Board:** identify it, including the revision on the silkscreen. Get its dimensions from `boards/blues-boards.json`. If it is missing, or a value is null, use the `note-hardware` skill (the blues/note-hardware repo: KiCad + STEP). Never guess a dimension.
2. **Design** (`enclosure-design` skill): `designs/<name>.json` → `build.sh` → `out/<name>/`. `fit_check.ok` must be true.
3. **Look** (`view-model` skill): take snapshots and Read them yourself. Open the model for the audience (Herdr pane or `--f3d`). Show it in FreeCAD through the FreeCAD MCP.
4. **Print** (`bambu-print` skill): slice the **base first**, because it must print during the session. Report the time. Alex presses Print in Bambu Studio. Print the lid later.
5. **Market** (`product-render` skill): render hero, transparent and GLB for the website, plus a turntable if there is time.

## Rules

- Speed matters: one hour, live. Prefer a working simple design now over a clever one later. Build, check, show, iterate.
- Run the fit check and look at a snapshot before you show or slice a design.
- **Every part is 3D-printed** (FDM, no supports). Check each part the way it sits on the plate: the base as built, the lid upside down. Nothing may start in mid-air: no strip thinner than 1.2 mm across an opening, no overhang past 45°, no loose island. No feature may be thinner than 0.8 mm (two 0.4 mm lines). Fix a print fault in the generator, so every design gets the fix, not only in one design's params. The `enclosure-design` skill lists the rules.
- Ask before you open a file in Bambu Studio for printing: is the plate clear, is filament loaded? Never send a print job yourself.
- Never print, log or echo secrets: the printer access code and serial in `~/Library/Application Support/BambuStudio/BambuStudio.conf`, and tokens in `~/.claude.json`. The session is screen-shared and recorded.
- Design params live in `designs/`. Generated files go in `out/`. Don't edit generated files; change the params and rebuild.
- `out/`, `boards/step/` (STEP models, 48 MB) and `boards/note-hardware/` (download cache) are gitignored. A fresh clone has no STEP models, so the fit check uses the block proxy until you fetch them (`boards/blues-boards.md`).
- Units are millimetres everywhere. The PCB origin is the bottom-left corner seen from above.

## Tools on this Mac

- FreeCAD 1.1.3 with the FreeCADMCP addon 0.1.32 (RPC auto-starts with the GUI). The MCP server is pinned in `.mcp.json`. FreeCAD's GUI must be running for MCP calls. Headless builds use `freecadcmd` and don't need the GUI.
- Bambu Studio 2.09 (CLI used for slicing) and a Bambu Lab H2S (0.4 nozzle, AMS, PETG Basic, Textured PEI plate).
- Blender 5.2 (Cycles on the M4 GPU), f3d 4.0, ffmpeg.
