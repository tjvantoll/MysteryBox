---
name: product-render
description: Make marketing product shots of an enclosure with headless Blender (Cycles on the M4 GPU) - studio hero shot, transparent PNG with shadow for a website, exploded view, turntable MP4 and a GLB for a web 3D viewer. Use when asked for product photos, marketing images, renders, a hero image, a turntable or spin video, a GLB/3D model for the website, or images for the product page.
---

# Product render

```bash
R=.claude/skills/product-render/scripts/render.sh
$R --design out/<name>                                           # hero + transparent
$R --design out/<name> --shots hero,hero-top,exploded,transparent,glb
$R --design out/<name> --shots turntable --frames 96 --res 1080x1080
$R --design out/<name> --lid-color "#F26B1D" --base-color "#1B1B1F" --backdrop "#20232A"
```

Outputs go to `out/<name>/renders/`. Each output prints a `RENDERED <path>` line.

| shot | output | notes |
|---|---|---|
| `hero` | `<name>_hero.png` 1920×1080 | 3/4 view on a seamless backdrop |
| `hero-top` | `<name>_hero-top.png` | higher angle; shows the lid branding |
| `exploded` | `<name>_exploded.png` | lid lifted, green board visible |
| `transparent` | `<name>_transparent.png` 1600×1600 RGBA | shadow catcher; drop it straight onto a web page |
| `turntable` | `<name>_turntable.mp4` | EEVEE, 30 fps, ffmpeg |
| `glb` | `<name>.glb` | for `<model-viewer src="...glb">` on the marketing site |

## Workflow

1. Build the enclosure first (the `enclosure-design` skill). The renderer reads `out/<name>/*_report.json` and its STLs.
2. Render `hero` at a low resolution first (`--res 960x540 --samples 32`, about 4 s). Read the PNG and check the framing, colours and exposure. Then render the final shots.
3. Give the marketing-site builder the `transparent` PNG, the `hero` PNG and the `.glb`.

## Options

`--base-color`, `--lid-color`, `--board-color`, `--backdrop` take a hex value or one of `white black blue grey orange pcb`. Other options: `--layer-lines` (a faint 0.2 mm print-layer texture, for realism), `--exposure 0.5` (brighter) or `-0.5` (darker), `--samples N` (default 96), `--res WxH`, `--part file.stl:#hex` (render any extra mesh), `--out DIR`.

## Timing (M4, measured)

- The **first** Cycles render after a reboot or a Blender update spends about 2 min compiling Metal kernels. Warm it up before the session with a 960×540 hero.
- After that: hero 960×540 at 48 samples is about 4 s, and four shots at 960×540 take about 16 s. The final `hero,transparent` at full resolution (96 samples, `--layer-lines`) takes about 70 s. A 96-frame 1080×1080 turntable takes about 2 min, and a 48-frame 540×540 one about 29 s.

## Tips

- Pick colours that are honest to the filament that will be printed. Ask which spools are in the AMS.
- If an image looks washed out, try `--exposure -0.5`. If the product is dark (black base), try `--exposure 0.7`.
- The renders show the real CAD geometry, so a render is only as good as the design. Re-render after every design change.
