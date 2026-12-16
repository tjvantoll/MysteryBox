#!/usr/bin/env python3
"""Merge kicad_mech.py and step_mech.py output into a boards/blues-boards.json entry.

  board_entry.py --id notecarrier-cx-v1.7 --name "Notecarrier CX v1.7" \
      --kicad cx_kicad.json --step cx_step.json [--source URL ...] [--min-top 7.31] [--note TEXT] [--write [--replace]]

Rules:
  pcb             KiCad outline + thickness (exact); STEP if no KiCad
  holes           KiCad mounting holes; Notecard standoffs go to `notes`, never to holes
  connectors      STEP edge parts that are cable connectors at the edge (overhang >= -0.8 mm),
                  named from KiCad. They become wall cutouts automatically.
  edge_candidates other edge parts (switches, buttons, set-back connectors). Not cut: check each
                  datasheet and move side-actuated ones into connectors by hand.
  heights         STEP max heights; `--min-top` raises the top to a part the STEP lacks (a seated Notecard)
  holes           with mixed sizes, only the largest (the board's own pattern); the rest go to notes
  other_features  KiCad buttons, LEDs, vertical connectors away from the edges (access: top)
Without --write it prints the entry. --write adds a NEW id to boards/blues-boards.json. For an id that
already exists it only fills keys that are null or missing there, and prints what it changed; the
curated values (and extra keys such as notecard_seat) stay. --replace overwrites the whole entry.
Confidence is "measured-from-drawing" (KiCad + STEP), never "datasheet": check against the datasheet.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[4]
BOARDS = PROJECT / "boards" / "blues-boards.json"


def _rel(src: str) -> str:
    """A local file path relative to the project, so entries name no machine path. URLs pass through."""
    if "://" in src:
        return src
    try:
        return str(Path(src).resolve().relative_to(PROJECT))
    except (ValueError, OSError):
        return src
CONNECTOR = re.compile(r"usb|12402012|10118192|conn|jst|\dB-?PH|ph-|srss|sm0\dB|qwiic|sim|sf72|sma|u\.?fl|rj\d|barrel|terminal", re.I)
KINDS = [("usb-c", r"usb[- _]?c|type[- _]?c|12402012|hro.*type|usb4105|gct.*usb4"),
         ("micro-usb", r"micro[- _]?usb|usb[- _]?micro|10118192|10103594|micro[- _]?b"),
         ("jst-ph", r"\bph\b|\dB-?PH|jst.?ph"),
         ("jst-sh", r"srss|\bsh\b|sm0\dB|qwiic|stemma"),
         ("sim", r"sim|sf72"),
         ("u.fl", r"u\.?fl|ipex|mhf"),
         ("sma", r"\bsma\b")]


def connector_kind(text):
    for name, rx in KINDS:
        if re.search(rx, text, re.I):
            return name
    return None


TOP_ACCESS = re.compile(r"button|tact|skrp|switch|led|sml-|ltst|qwiic|srss|sim", re.I)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--kicad")
    ap.add_argument("--step")
    ap.add_argument("--source", action="append", default=[])
    ap.add_argument("--extra-top", type=float, default=0.0,
                    help="mm to add to the STEP's tallest part")
    ap.add_argument("--min-top", type=float, default=0.0,
                    help="top height of a part the STEP lacks, above the PCB top: a seated Notecard reaches "
                         "5.92 on standard carriers and 7.31 on the CX. The entry uses the larger value.")
    ap.add_argument("--note", action="append", default=[], help="add a sentence to the entry's notes")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--replace", action="store_true", help="with --write: overwrite an existing entry completely")
    a = ap.parse_args()
    k = json.loads(Path(a.kicad).read_text()) if a.kicad else {}
    s = json.loads(Path(a.step).read_text()) if a.step else {}
    if not k and not s:
        raise SystemExit("give --kicad and/or --step")

    pcb = k.get("pcb") or s.get("pcb")
    if k.get("pcb") and s.get("pcb"):
        dl = abs(k["pcb"][0] - s["pcb"][0]) + abs(k["pcb"][1] - s["pcb"][1])
        if dl > 0.5:
            print(f"WARNING: KiCad outline {k['pcb'][:2]} and STEP PCB {s['pcb'][:2]} differ; check versions")
        if pcb[2] is None:
            pcb[2] = s["pcb"][2]
    notes = []
    for h in k.get("other_holes", []):
        notes.append(f"{h['ref']} {h['footprint']} hole d{h['d']} at ({h['x']}, {h['y']}): {h['kind']}")

    by_ref = {pp["ref"]: pp for pp in k.get("parts", [])}
    connectors, candidates, unlabelled = [], [], 0
    for e in s.get("edge_parts", []):
        c = {k2: e[k2] for k2 in ("name", "edge", "offset", "z_center_above_pcb_top", "w", "h", "overhang", "z_range", "bbox_xy")}
        if e["name"] == "?":  # no KiCad part under it (STEP-only board, or frames that do not match)
            unlabelled += 1
            c["note"] = "unidentified part at the edge: look at the model and the datasheet"
            candidates.append(c)
            continue
        pp = by_ref.get(e["name"].split()[0], {})
        kind = connector_kind(pp.get("footprint", "") + " " + pp.get("value", "") + " " + e["name"])
        if kind:
            c["kind"] = kind
        if e["overhang"] > 0:
            c["note"] = f"sticks out {e['overhang']} mm past the PCB edge: needs clearance or an opening"
        # cable connectors that face the edge become wall cutouts; switches, buttons and anything
        # set back from the edge are only candidates (many are top-actuated or vertical)
        if kind == "sim" and e["overhang"] <= 0:
            c["note"] = "nano-SIM socket: an opening is only needed to change the SIM card (or for an external SIM)"
            candidates.append(c)
        elif CONNECTOR.search(e["name"]) and e["overhang"] >= -0.8:
            if not kind:
                print(f"WARNING: connector {e['name']} has no known kind (usb-c, micro-usb, ...): "
                      "check whether its cable plug needs a bigger opening")
            connectors.append(c)
        else:
            candidates.append(c)
    if unlabelled:
        print(f"WARNING: {unlabelled} edge part(s) could not be identified and went to edge_candidates, "
              "not connectors." + ("" if k else " Without --kicad nothing is identified: add openings by hand."))
    edge_refs = {c["name"].split()[0] for c in connectors}
    other = []
    for p in k.get("parts", []):
        if p["ref"] in edge_refs or not TOP_ACCESS.search(p["footprint"] + " " + p["value"]):
            continue
        x0, y0, x1, y1 = p["bbox_xy"]
        other.append({"name": f"{p['ref']} {p['value']}", "access": "top" if p["side"] == "top" else "bottom",
                      "x": p["x"], "y": p["y"], "w": round(x1 - x0, 2), "d": round(y1 - y0, 2), "bbox_xy": p["bbox_xy"]})

    if a.extra_top == 0 and a.min_top == 0 and any(re.search(r"m\.?2|mdt[45]", p["footprint"] + " " + p["value"], re.I)
                                for p in k.get("parts", [])):
        print("WARNING: the board has an M.2 (Notecard) socket and no --min-top. Carrier STEP models "
              "usually omit the Notecard: give --min-top 5.92 (standard seat) or 7.31 (CX), or the lid may hit it.")
    # mounting holes: with mixed sizes, the largest size is the board's own mounting pattern; smaller
    # holes are usually for a module on top (Feather holes on the Notecarrier F) and go to notes
    holes = k.get("holes", [])
    if len({h["d"] for h in holes}) > 1:
        dmax = max(h["d"] for h in holes)
        small = [h for h in holes if h["d"] < dmax]
        holes = [h for h in holes if h["d"] == dmax]
        notes.append("smaller holes, probably for a module on top, not used as enclosure mounts: "
                     + ", ".join(f"({h['x']}, {h['y']}) d{h['d']}" for h in small))
    top = s.get("max_component_height_top")
    entry = {
        "name": a.name,
        "pcb": pcb,
        "holes": [{"x": h["x"], "y": h["y"], "d": h["d"]} for h in holes],
        "max_component_height_top": round(max(top + a.extra_top, a.min_top), 2) if top is not None else None,
        "max_component_height_bottom": s.get("max_component_height_bottom"),
        "connectors": connectors,
        "edge_candidates": candidates,
        "other_features": other,
        "notes": "; ".join(a.note + notes
                           + ([f"+{a.extra_top} mm added to the STEP height"] if a.extra_top else [])
                           + ([f"top height at least {a.min_top} mm for parts the STEP lacks (STEP alone: {top})"]
                              if a.min_top else [])),
        "source": " ; ".join(a.source + [_rel(x) for x in (k.get("source"), s.get("source")) if x]),
        "confidence": "measured-from-drawing",
    }
    if s.get("step_transform"):
        entry["step_transform_default"] = s["step_transform"]
    print(json.dumps(entry, indent=1))
    if a.write:
        lib = json.loads(BOARDS.read_text()) if BOARDS.exists() else {}
        if a.id not in lib or a.replace:
            verb = "replaced" if a.id in lib else "added"
            lib[a.id] = entry
        else:
            cur, filled = lib[a.id], []
            for key, val in entry.items():
                if (cur.get(key) is None or cur.get(key) == []) and val not in (None, [], ""):
                    cur[key] = val
                    filled.append(key)
            verb = f"kept the curated entry; filled {filled or 'nothing (no null keys)'} in"
            diffs = [key for key in ("pcb", "holes", "max_component_height_top", "max_component_height_bottom")
                     if cur.get(key) != entry.get(key) and key not in filled]
            if diffs:
                print(f"NOTE: extracted values differ from the curated entry for {diffs}; "
                      "compare them and use --replace only if the extraction is right")
        BOARDS.write_text(json.dumps(lib, indent=1) + "\n")
        print(f"{verb} {a.id} in {BOARDS}")


if __name__ == "__main__":
    main()
