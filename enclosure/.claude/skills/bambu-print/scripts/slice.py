#!/usr/bin/env python3
"""Slice models headless with the Bambu Studio CLI and report the print estimate.

The Bambu Studio CLI does not resolve the `inherits` and `include` keys of its
system profiles: given a system profile it silently falls back to defaults
(PLA filament, a stub start G-code). This script flattens each profile first,
applies overrides, slices, and prints a JSON summary.

It never sends anything to a printer. The person starts the print in Bambu Studio.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

APP = Path("/Applications/BambuStudio.app")
CLI = APP / "Contents/MacOS/BambuStudio"
SUPPORT = Path.home() / "Library/Application Support/BambuStudio"
SYSTEM = SUPPORT / "system/BBL"

DEFAULT_PRINTER = "Bambu Lab H2S 0.4 nozzle"
DEFAULT_PROCESS = "0.20mm Standard @BBL H2S"
DEFAULT_FILAMENT = "Bambu PETG Basic @BBL H2S"
# Bambu Studio's BedType enum, as stored in BambuStudio.conf app.curr_bed_type
BED_TYPES = {"1": "Cool Plate", "2": "Engineering Plate", "3": "High Temp Plate",
             "4": "Textured PEI Plate", "5": "Cool Plate SuperTack"}
DEFAULT_BED = "Textured PEI Plate"


def gui_bed_type() -> str:
    """The plate type last chosen in the Bambu Studio GUI (reads only that one key)."""
    try:
        t = (SUPPORT / "BambuStudio.conf").read_text()
        conf = json.loads(t[: t.rfind("}") + 1])
        return BED_TYPES.get(str(conf.get("app", {}).get("curr_bed_type")), DEFAULT_BED)
    except (OSError, ValueError):
        return DEFAULT_BED

# Keys that describe the profile file itself, not slicer settings.
META_KEYS = {"inherits", "include", "instantiation"}


def index_profiles(kind: str) -> dict[str, Path]:
    idx: dict[str, Path] = {}
    for p in (SYSTEM / kind).glob("*.json"):
        try:
            name = json.loads(p.read_text()).get("name")
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if name:
            idx[name] = p
    return idx


def resolve(kind: str, name: str, idx: dict[str, Path], seen: tuple = ()) -> dict:
    if name in seen:
        raise SystemExit(f"profile inheritance loop: {' -> '.join(seen + (name,))}")
    if name not in idx:
        close = [n for n in idx if name.lower() in n.lower()][:8]
        raise SystemExit(f"no {kind} profile named {name!r}. Close matches: {close}")
    own = json.loads(idx[name].read_text())
    out: dict = {}
    if own.get("inherits"):
        out.update(resolve(kind, own["inherits"], idx, seen + (name,)))
    for inc in own.get("include", []) or []:
        part = resolve(kind, inc, idx, seen + (name,))
        out.update({k: v for k, v in part.items() if k not in ("name", "from", "type", "setting_id")})
    out.update(own)
    for k in META_KEYS:
        out.pop(k, None)
    return out


def model_id_for(printer_model: str) -> str | None:
    """model_id (e.g. 'O1S' for the H2S) of the machine_model profile with this name."""
    for p in (SYSTEM / "machine").glob("*.json"):
        try:
            d = json.loads(p.read_text())
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if d.get("type") == "machine_model" and d.get("name") == printer_model:
            return d.get("model_id")
    return None


def patch_printer_model_id(gcode_3mf: Path, model_id: str) -> bool:
    """The CLI leaves slice_info's printer_model_id empty; the GUI fills it. Match the GUI."""
    with zipfile.ZipFile(gcode_3mf) as z:
        info = z.read("Metadata/slice_info.config").decode()
        if 'key="printer_model_id" value=""' not in info:
            return False
        entries = [(i, z.read(i.filename)) for i in z.infolist()]
    info = info.replace('key="printer_model_id" value=""', f'key="printer_model_id" value="{model_id}"')
    tmp = gcode_3mf.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w") as out:
        for i, data in entries:
            if i.filename == "Metadata/slice_info.config":
                data = info.encode()
            out.writestr(i, data, compress_type=i.compress_type)
    tmp.replace(gcode_3mf)
    return True


def parse_override(s: str) -> tuple[str, str]:
    if "=" not in s:
        raise argparse.ArgumentTypeError(f"override must be key=value, got {s!r}")
    k, v = s.split("=", 1)
    return k.strip(), v.strip()


def apply_overrides(profiles: dict[str, dict], overrides: list[tuple[str, str]]) -> list[str]:
    """Set each key in whichever flattened profile already has it (process first)."""
    notes = []
    for key, val in overrides:
        target = next((k for k in ("process", "filament", "machine") if key in profiles[k]), "process")
        cur = profiles[target].get(key)
        profiles[target][key] = [val] * len(cur) if isinstance(cur, list) else val
        notes.append(f"{target}.{key}={val}" + ("" if cur is not None else " (new key)"))
    return notes


def read_summary(out_dir: Path, gcode_3mf: Path) -> dict:
    res = json.loads((out_dir / "result.json").read_text()) if (out_dir / "result.json").exists() else {}
    summary: dict = {
        "ok": res.get("return_code") == 0 and gcode_3mf.exists(),
        "error": None if res.get("return_code") == 0 else res.get("error_string"),
        "file": str(gcode_3mf),
    }
    if not gcode_3mf.exists():
        return summary
    with zipfile.ZipFile(gcode_3mf) as z:
        info = ET.fromstring(z.read("Metadata/slice_info.config"))
        settings = json.loads(z.read("Metadata/project_settings.config"))
        thumb = out_dir / f"{gcode_3mf.name.removesuffix('.gcode.3mf')}_plate.png"
        if "Metadata/plate_1.png" in z.namelist():
            thumb.write_bytes(z.read("Metadata/plate_1.png"))
            summary["plate_preview_png"] = str(thumb)
    plates = []
    for plate in info.iter("plate"):
        md = {m.get("key"): m.get("value") for m in plate.iter("metadata")}
        secs = int(float(md.get("prediction") or 0))
        fil = [
            {k: f.get(k) for k in ("type", "color", "used_g", "used_m")}
            for f in plate.iter("filament")
        ]
        plates.append({
            "plate": int(md.get("index", 0)),
            "print_time_min": round(secs / 60, 1),
            "print_time": f"{secs // 3600}h {secs % 3600 // 60}m" if secs >= 3600 else f"{secs // 60}m {secs % 60}s",
            "weight_g": md.get("weight") or None,
            "support_used": md.get("support_used") == "true",
            "outside_plate": md.get("outside") == "true",
            "filaments": fil,
            "objects": [o.get("name") for o in plate.iter("object")],
        })
    summary["plates"] = plates
    summary["settings"] = {
        k: settings.get(k)
        for k in ("printer_settings_id", "print_settings_id", "filament_settings_id",
                  "layer_height", "wall_loops", "sparse_infill_density",
                  "enable_support", "curr_bed_type", "filament_type")
    }
    for p in res.get("sliced_plates", []):
        for o in p.get("objects", []):
            bb = o.get("bbox", {})
            summary.setdefault("bbox_mm", {})[o.get("name")] = [
                round(bb.get("width", 0), 2), round(bb.get("depth", 0), 2), round(bb.get("height", 0), 2)]
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("models", nargs="+", help="STL / 3MF / STEP / OBJ files to put on one plate")
    ap.add_argument("--printer", default=DEFAULT_PRINTER)
    ap.add_argument("--process", default=DEFAULT_PROCESS)
    ap.add_argument("--filament", default=DEFAULT_FILAMENT)
    ap.add_argument("--set", dest="overrides", action="append", type=parse_override, default=[],
                    metavar="KEY=VALUE", help="override a slicer setting, e.g. sparse_infill_density=10%%")
    ap.add_argument("--bed", default=None,
                    help='plate type: "Textured PEI Plate", "Cool Plate", "Engineering Plate", "High Temp Plate", '
                         '"Cool Plate SuperTack" (default: the plate last chosen in Bambu Studio)')
    ap.add_argument("--orient", action="store_true",
                    help="let Bambu Studio auto-orient (off by default: enclosure parts are exported print-ready)")
    ap.add_argument("--out", default=None, help="output folder (default: folder of the first model)")
    ap.add_argument("--name", default=None, help="output base name (default: first model's stem)")
    ap.add_argument("--open", action="store_true", help="open the sliced file in Bambu Studio afterwards")
    ap.add_argument("--list", choices=["machine", "process", "filament"],
                    help="list profile names that contain the --printer model name, then exit")
    a = ap.parse_args()

    if not CLI.exists():
        print(json.dumps({"ok": False, "error": f"Bambu Studio not found at {APP}"}))
        return 2

    if a.list:
        model = a.printer.split(" 0.")[0].replace("Bambu Lab ", "")
        names = sorted(n for n in index_profiles(a.list) if model in n)
        print("\n".join(names))
        return 0

    models = [Path(m).expanduser().resolve() for m in a.models]
    for m in models:
        if not m.exists():
            print(json.dumps({"ok": False, "error": f"model not found: {m}"}))
            return 1
    out_dir = Path(a.out).expanduser().resolve() if a.out else models[0].parent
    out_dir.mkdir(parents=True, exist_ok=True)
    name = a.name or models[0].stem
    gcode_3mf = out_dir / f"{name}.gcode.3mf"

    profiles = {
        "machine": resolve("machine", a.printer, index_profiles("machine")),
        "process": resolve("process", a.process, index_profiles("process")),
        "filament": resolve("filament", a.filament, index_profiles("filament")),
    }
    overrides = list(a.overrides)
    # Without a plate type the CLI assumes Cool Plate, which rejects PETG and others.
    overrides.append(("curr_bed_type", a.bed or gui_bed_type()))
    notes = apply_overrides(profiles, overrides)

    with tempfile.TemporaryDirectory(prefix="bambu-slice-") as tmp:
        paths = {}
        for kind, data in profiles.items():
            p = Path(tmp) / f"{kind}.json"
            p.write_text(json.dumps(data, indent=1))
            paths[kind] = p
        for stale in (gcode_3mf, out_dir / "result.json"):
            stale.unlink(missing_ok=True)
        cmd = [
            str(CLI),
            "--orient", "1" if a.orient else "0",
            "--arrange", "1",
            "--load-settings", f"{paths['machine']};{paths['process']}",
            "--load-filaments", str(paths["filament"]),
            "--slice", "0",
            "--debug", "1",
            "--outputdir", str(out_dir),
            # The CLI joins --outputdir and --export-3mf, so pass a bare file name.
            "--export-3mf", gcode_3mf.name,
            *map(str, models),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

    # The CLI also drops a loose plate_N.gcode next to the 3MF; the 3MF already holds it.
    for loose in out_dir.glob("plate_*.gcode"):
        loose.unlink()

    if gcode_3mf.exists():
        mid = model_id_for(profiles["machine"].get("printer_model", ""))
        if mid:
            patch_printer_model_id(gcode_3mf, mid)
    summary = read_summary(out_dir, gcode_3mf)
    summary["overrides"] = notes
    if not summary["ok"]:
        summary["cli_tail"] = (proc.stdout + proc.stderr).strip().splitlines()[-15:]
    print(json.dumps(summary, indent=2))

    if a.open and summary["ok"]:
        subprocess.run(["open", "-a", str(APP), str(gcode_3mf)], check=False)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
