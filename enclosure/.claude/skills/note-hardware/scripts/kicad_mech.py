#!/usr/bin/env python3
"""Mechanical facts from a KiCad PCB file (.kicad_pcb), as JSON.

  kicad_mech.py <board.kicad_pcb> [--edge-margin 2.5]

Output (mm, origin = PCB bottom-left corner seen from the top, y up; the same
convention as boards/blues-boards.json):
  pcb            [length_x, width_y, thickness]  from Edge.Cuts and (general (thickness))
  holes          mounting holes (np_thru_hole or MTG/MountingHole footprints, drill >= 2 mm)
  other_holes    large drills in other footprints (Notecard standoffs, connector pegs)
  edge_parts     footprints whose courtyard reaches within --edge-margin of an edge:
                 the candidates for wall cutouts, with edge, offset along the edge,
                 width along the edge and overhang past the edge. No heights: KiCad
                 does not store them. Get heights from step_mech.py or the datasheet.
  parts          connectors, switches, buttons, LEDs, antennas, SIM and M.2 sockets anywhere
                 on the board, with centre, extent and side (top/bottom)
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

INTERESTING = re.compile(
    r"usb|conn|jst|ph-|sh-|srss|sm0\dB|qwiic|header|socket|switch|button|tact|skrp|evq|pts|led|"
    r"u\.?fl|ipex|mhf|sma|antenna|ant|sim|m\.?2|mdt|nano|battery|bat|swd|jtag|ftsh|buzzer|speaker|mic",
    re.I)
REF_INTERESTING = re.compile(r"^(J|P|S|SW|LD|LED|BT|ANT|AE|CN)\d", re.I)


# ---------------------------------------------------------------- s-expressions

def tokens(text):
    for m in re.finditer(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+', text):
        yield m.group(0)


def parse(text):
    stack = [[]]
    for t in tokens(text):
        if t == "(":
            stack.append([])
        elif t == ")":
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]


def kids(node, name):
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


def kid(node, name):
    k = kids(node, name)
    return k[0] if k else None


def xy(node):
    return float(node[1]), float(node[2])


# ---------------------------------------------------------------- geometry

def rotate(px, py, deg):
    """KiCad rotation (y axis down): positive angles turn counter-clockwise on screen."""
    a = math.radians(deg)
    return px * math.cos(a) + py * math.sin(a), -px * math.sin(a) + py * math.cos(a)


def arc_points(start, mid, end, n=16):
    (x1, y1), (x2, y2), (x3, y3) = start, mid, end
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-12:
        return [start, mid, end]
    ux = ((x1**2 + y1**2) * (y2 - y3) + (x2**2 + y2**2) * (y3 - y1) + (x3**2 + y3**2) * (y1 - y2)) / d
    uy = ((x1**2 + y1**2) * (x3 - x2) + (x2**2 + y2**2) * (x1 - x3) + (x3**2 + y3**2) * (x2 - x1)) / d
    r = math.hypot(x1 - ux, y1 - uy)
    a1, a2, a3 = (math.atan2(y - uy, x - ux) for x, y in (start, mid, end))
    # choose the sweep direction that passes through mid
    def between(a, b, c):
        return (b - a) % (2 * math.pi) <= (c - a) % (2 * math.pi)
    sweep = (a3 - a1) % (2 * math.pi)
    if not between(a1, a2, a3):
        sweep -= 2 * math.pi
    return [(ux + r * math.cos(a1 + sweep * i / n), uy + r * math.sin(a1 + sweep * i / n)) for i in range(n + 1)]


def shape_points(g):
    """Points of a gr_*/fp_* graphic item, in its own coordinate frame."""
    t = g[0].split("_", 1)[1]
    if t in ("line", "rect"):
        a, b = xy(kid(g, "start")), xy(kid(g, "end"))
        return [a, b, (a[0], b[1]), (b[0], a[1])] if t == "rect" else [a, b]
    if t == "arc":
        return arc_points(xy(kid(g, "start")), xy(kid(g, "mid")), xy(kid(g, "end")))
    if t == "circle":
        c, e = xy(kid(g, "center")), xy(kid(g, "end"))
        r = math.hypot(e[0] - c[0], e[1] - c[1])
        return [(c[0] + r * math.cos(k * math.pi / 8), c[1] + r * math.sin(k * math.pi / 8)) for k in range(16)]
    if t in ("poly", "curve"):
        pts = kid(g, "pts")
        return [xy(p) for p in kids(pts, "xy")] if pts else []
    return []


def layer_of(node):
    l = kid(node, "layer")
    return l[1] if l else None


# ---------------------------------------------------------------- extraction

def extract(path: Path, edge_margin: float) -> dict:
    root = parse(path.read_text(errors="replace"))
    general = kid(root, "general")
    thickness = float(kid(general, "thickness")[1]) if general and kid(general, "thickness") else None

    edge_pts = []
    for g in root:
        if isinstance(g, list) and g and g[0].startswith("gr_") and layer_of(g) == "Edge.Cuts":
            edge_pts += shape_points(g)
    fps = kids(root, "footprint")
    for fp in fps:  # some boards draw the outline inside a footprint
        at = kid(fp, "at")
        fx, fy = float(at[1]), float(at[2])
        rot = float(at[3]) if len(at) > 3 else 0.0
        for g in fp:
            if isinstance(g, list) and g and g[0].startswith("fp_") and layer_of(g) == "Edge.Cuts":
                edge_pts += [(fx + p[0], fy + p[1]) for p in (rotate(x, y, rot) for x, y in shape_points(g))]
    if not edge_pts:
        raise SystemExit("no Edge.Cuts outline found")
    x0 = min(p[0] for p in edge_pts); x1 = max(p[0] for p in edge_pts)
    y0 = min(p[1] for p in edge_pts); y1 = max(p[1] for p in edge_pts)
    L, W = x1 - x0, y1 - y0

    def board(x, y):  # KiCad (y down, arbitrary origin) -> PCB bottom-left origin, y up
        return round(x - x0, 3), round(y1 - y, 3)

    holes, other_holes, edge_parts, parts = [], [], [], []
    for fp in fps:
        lib = fp[1] if len(fp) > 1 and isinstance(fp[1], str) else ""
        name = lib.split(":")[-1]
        side = "bottom" if layer_of(fp) == "B.Cu" else "top"
        at = kid(fp, "at")
        fx, fy = float(at[1]), float(at[2])
        rot = float(at[3]) if len(at) > 3 else 0.0
        props = {p[1]: p[2] for p in kids(fp, "property") if len(p) > 2}
        ref, value = props.get("Reference", "?"), props.get("Value", "")

        def to_board(px, py):
            rx, ry = rotate(px, py, rot)
            return fx + rx, fy + ry

        # holes
        for pad in kids(fp, "pad"):
            drill = kid(pad, "drill")
            if not drill or len(drill) < 2:
                continue
            vals = [v for v in drill[1:] if isinstance(v, str) and re.fullmatch(r"[\d.]+", v)]
            if not vals:
                continue
            d = float(vals[0])
            if d < 2.0:
                continue
            px, py = xy(kid(pad, "at"))
            bx, by = board(*to_board(px, py))
            h = {"x": bx, "y": by, "d": round(d, 3), "ref": ref, "footprint": name}
            mount = pad[2] == "np_thru_hole" or re.search(r"mtg|mount|hole", name, re.I)
            if re.search(r"standoff|9774", name, re.I):
                h["kind"] = "standoff (Notecard or module screw), not an enclosure mount"
                other_holes.append(h)
            elif mount:
                holes.append(h)
            else:
                h["kind"] = "connector or part peg"
                other_holes.append(h)

        # extent: courtyard if drawn; otherwise (common in Altium imports) the union of
        # fab, silkscreen and pads, which together cover the body better than any one of them
        pts = []
        for g in fp:
            if isinstance(g, list) and g and g[0].startswith("fp_") and layer_of(g) in ("F.CrtYd", "B.CrtYd"):
                pts += [to_board(*p) for p in shape_points(g)]
        if not pts:
            for g in fp:
                if isinstance(g, list) and g and g[0].startswith("fp_") and layer_of(g) in ("F.Fab", "B.Fab", "F.SilkS", "B.SilkS"):
                    pts += [to_board(*p) for p in shape_points(g)]
            for pad in kids(fp, "pad"):
                px, py = xy(kid(pad, "at"))
                sz = kid(pad, "size")
                sx, sy = (float(sz[1]), float(sz[2])) if sz else (0.5, 0.5)
                pts += [to_board(px + dx, py + dy) for dx in (-sx / 2, sx / 2) for dy in (-sy / 2, sy / 2)]
        if not pts:
            continue
        bpts = [board(*p) for p in pts]
        bx0, bx1 = min(p[0] for p in bpts), max(p[0] for p in bpts)
        by0, by1 = min(p[1] for p in bpts), max(p[1] for p in bpts)
        cx, cy = board(fx, fy)
        info = {"ref": ref, "value": value, "footprint": name, "side": side,
                "x": cx, "y": cy, "bbox_xy": [round(bx0, 2), round(by0, 2), round(bx1, 2), round(by1, 2)]}
        is_part = bool(INTERESTING.search(name + " " + value)) or bool(REF_INTERESTING.match(ref))
        if re.search(r"fiducial|testpoint|logo|mtg|mounting", name, re.I):
            is_part = False
        castellated = bool(re.search(r"castellat", name + " " + value, re.I))
        if is_part:
            parts.append(info)
        # near an edge?
        dist = {"left": bx0, "right": L - bx1, "front": by0, "back": W - by1}
        for edge, dd in dist.items():
            if dd <= edge_margin and is_part and not castellated:  # castellated pads are solder edges
                along = (by0, by1) if edge in ("left", "right") else (bx0, bx1)
                edge_parts.append({**info, "edge": edge, "offset": round((along[0] + along[1]) / 2, 2),
                                   "w": round(along[1] - along[0], 2), "overhang": round(-dd, 2)})
    return {
        "source": str(path),
        "pcb": [round(L, 3), round(W, 3), thickness],
        "holes": sorted(holes, key=lambda h: (h["y"], h["x"])),
        "other_holes": other_holes,
        "edge_parts": sorted(edge_parts, key=lambda e: (e["edge"], e["offset"])),
        "parts": sorted(parts, key=lambda p: p["ref"]),
        "note": "No component heights in KiCad: use step_mech.py or the datasheet. Edge parts with "
                "overhang > 0 stick out past the PCB edge; allow for it in clearance.",
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pcb")
    ap.add_argument("--edge-margin", type=float, default=2.5)
    a = ap.parse_args()
    print(json.dumps(extract(Path(a.pcb), a.edge_margin), indent=1))


if __name__ == "__main__":
    sys.exit(main())
