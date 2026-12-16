"""Mechanical facts from a board STEP model, as JSON. Runs inside FreeCAD (freecadcmd).

Use the wrapper:  step_mech.sh <model.step> [--kicad kicad.json]

Finds the PCB (the flat solid 0.5-2.2 mm thick with the largest footprint), then reports, in
PCB coordinates (origin = PCB bottom-left seen from the top, z = 0 at the PCB top):
  pcb                          [length_x, width_y, thickness]
  max_component_height_top     tallest part above the PCB top
  max_component_height_bottom  deepest part below the PCB bottom
  edge_parts                   clusters of parts that reach within 1.5 mm of an edge or past it:
                               ready-made `connectors` entries (edge, offset, z_center_above_pcb_top,
                               w, h, overhang). Labelled with KiCad refs when --kicad is given.
  tallest                      the five tallest clusters, with positions
  step_transform               the `board.step_transform` that puts this model on the enclosure's
                               standoffs; valid for any floor and standoff height
"""
import json
import os
import sys

import FreeCAD as App  # noqa: F401  (needed for Part)
import Part


def main():
    path = os.environ["STEP_MECH_FILE"]
    kicad = os.environ.get("STEP_MECH_KICAD")

    shape = Part.read(path)
    solids = list(shape.Solids)
    # some models ship parts as open shells (not closed solids); they still take up space
    in_solids = [sh for so in solids for sh in so.Shells]
    open_shells = [sh for sh in shape.Shells if not any(sh.isSame(x) for x in in_solids)]
    if not solids:
        raise SystemExit("no solids in the STEP file")
    # the PCB: a flat 0.5-2.2 mm solid or open shell. With KiCad data, the one whose outline
    # matches the KiCad size; otherwise the one with the largest footprint.
    cands = [s for s in solids + open_shells if 0.5 <= s.BoundBox.ZLength <= 2.2]
    if not cands:
        raise SystemExit("no PCB-like solid or shell (0.5-2.2 mm thick) found")
    hint = None
    if kicad and os.path.exists(kicad):
        kp = json.load(open(kicad)).get("pcb")
        if kp and kp[0] and kp[1]:
            hint = (kp[0], kp[1])
    warnings = []
    if hint:
        def err(sh):
            b = sh.BoundBox
            return min(abs(b.XLength - hint[0]) + abs(b.YLength - hint[1]),
                       abs(b.XLength - hint[1]) + abs(b.YLength - hint[0]))
        pcb = min(cands, key=err)
        if err(pcb) > 1.5:
            warnings.append(f"no PCB-sized part matches the KiCad outline {hint}; best is off by {err(pcb):.1f} mm")
    else:
        pcb = max(cands, key=lambda s: s.BoundBox.XLength * s.BoundBox.YLength)
    mb = shape.BoundBox
    if not hint and pcb.BoundBox.XLength * pcb.BoundBox.YLength < 0.3 * mb.XLength * mb.YLength:
        warnings.append("the detected PCB covers under 30% of the model footprint: check `pcb` before trusting this")
    pb = pcb.BoundBox
    L, W, T = pb.XLength, pb.YLength, pb.ZLength
    top, bot = pb.ZMax, pb.ZMin

    def rel(b):  # bbox in PCB coords: x, y from the PCB corner, z from the PCB top
        return [b.XMin - pb.XMin, b.YMin - pb.YMin, b.ZMin - top, b.XMax - pb.XMin, b.YMax - pb.YMin, b.ZMax - top]

    parts = []
    for s in solids + open_shells:
        if s.isSame(pcb) or (s.ShapeType == pcb.ShapeType and s.BoundBox.isInside(pcb.BoundBox.Center)
                             and abs(s.BoundBox.XLength - pcb.BoundBox.XLength) < 0.01):
            continue
        b = s.BoundBox
        # skip things far bigger than the board (enclosures, cables, assembly fixtures)
        if b.XLength > L + 20 or b.YLength > W + 20 or b.ZLength > 40:
            continue
        parts.append(rel(b))

    hmax_top = max((r[5] for r in parts), default=0.0)
    hmax_bot = max((-(r[2] + T) for r in parts if r[2] < -T + 0.01), default=0.0)

    # cluster solids whose boxes touch (a connector is many solids)
    def touch(a, b, tol=0.2):
        return not (a[3] + tol < b[0] or b[3] + tol < a[0] or a[4] + tol < b[1] or b[4] + tol < a[1]
                    or a[5] + tol < b[2] or b[5] + tol < a[2])

    def clusters(boxes):
        parent = list(range(len(boxes)))
        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                if touch(boxes[i], boxes[j]):
                    parent[find(i)] = find(j)
        groups = {}
        for i, bx in enumerate(boxes):
            groups.setdefault(find(i), []).append(bx)
        out = []
        for g in groups.values():
            out.append([min(x[0] for x in g), min(x[1] for x in g), min(x[2] for x in g),
                        max(x[3] for x in g), max(x[4] for x in g), max(x[5] for x in g)])
        return out

    # only parts on the board surface (above the PCB top, or below the bottom), not the PCB stack
    surface = [r for r in parts if r[5] > 0.05 or r[2] < -T - 0.05]
    EDGE = 1.5  # mm: parts this close to an edge, or past it, are cutout candidates
    near = [r for r in surface if r[0] < EDGE or r[1] < EDGE or r[3] > L - EDGE or r[4] > W - EDGE]
    labels = []
    if kicad and os.path.exists(kicad):
        k = json.load(open(kicad))
        labels = k.get("parts", [])

    def label(c):
        cx, cy = (c[0] + c[3]) / 2, (c[1] + c[4]) / 2
        best = None
        for p in labels:
            x0, y0, x1, y1 = p["bbox_xy"]
            if x0 - 0.5 <= cx <= x1 + 0.5 and y0 - 0.5 <= cy <= y1 + 0.5:
                area = (x1 - x0) * (y1 - y0)
                if best is None or area < best[0]:
                    best = (area, f"{p['ref']} {p['value']}".strip())
        return best[1] if best else None

    edge_parts = []
    for c in clusters(near):
        d = {"left": c[0], "right": L - c[3], "front": c[1], "back": W - c[4]}
        edge = min(d, key=d.get)
        if d[edge] > EDGE:
            continue
        along = (c[1], c[4]) if edge in ("left", "right") else (c[0], c[3])
        z0, z1 = c[2], c[5]
        e = {"name": label(c) or "?", "edge": edge, "offset": round((along[0] + along[1]) / 2, 2),
             "z_center_above_pcb_top": round((z0 + z1) / 2, 2), "w": round(along[1] - along[0], 2),
             "h": round(z1 - z0, 2), "overhang": round(-d[edge], 2),
             "bbox_xy": [round(v, 2) for v in (c[0], c[1], c[3], c[4])], "z_range": [round(z0, 2), round(z1, 2)]}
        edge_parts.append(e)

    tall = sorted(clusters([r for r in surface if r[5] > 0.05]), key=lambda c: -c[5])[:5]
    tallest = [{"name": label(c) or "?", "top": round(c[5], 2),
                "bbox_xy": [round(v, 2) for v in (c[0], c[1], c[3], c[4])]} for c in tall]

    pcb_bottom_z = bot  # the generator puts this 0.02 above the standoff tops, whatever floor/standoff are
    print("<<<STEP_MECH")
    print(json.dumps({
        "source": path,
        "pcb": [round(L, 3), round(W, 3), round(T, 3)],
        "max_component_height_top": round(hmax_top, 2),
        "max_component_height_bottom": round(hmax_bot, 2),
        "edge_parts": sorted(edge_parts, key=lambda e: (e["edge"], e["offset"])),
        "tallest": tallest,
        "step_transform": {"translate": [round(-pb.XMin, 3), round(-pb.YMin, 3)], "pcb_bottom_z": round(pcb_bottom_z, 3)},
        "warnings": warnings,
        "solids": len(solids),
        "open_shells": len(open_shells),
    }, indent=1))
    print("STEP_MECH>>>")


main()
