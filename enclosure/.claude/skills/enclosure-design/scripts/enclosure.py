"""Parametric 3D-printable enclosure for a PCB, built with FreeCAD.

Runs two ways:
  * headless:  build.sh params.json            (freecadcmd, fast, no GUI)
  * in the FreeCAD GUI through the FreeCAD MCP `execute_code` tool:
        import sys; sys.path.insert(0, "<this folder>")
        import importlib, enclosure; importlib.reload(enclosure)
        print(enclosure.run("<params.json>", show=True))

Coordinates (mm): PCB bottom-left corner at x=0, y=0 seen from above,
component side up. Side cutouts use `u` = position along the face measured
from the PCB origin (x for front/back, y for left/right) and `z` = height of
the opening's centre above the PCB *top* surface. Faces: front = -Y,
back = +Y, left = -X, right = +X, top = lid.

Outputs in `out_dir`: <name>_base.stl/.step, <name>_lid.stl/.step (laid flat
for printing), <name>_assembly.step, <name>_assembled.stl, <name>_exploded.stl,
<name>_board.stl, <name>.FCStd and <name>_report.json.
"""
from __future__ import annotations

import json
import re
import math
import os
from pathlib import Path

import FreeCAD as App
import Part

V = App.Vector
SIDES = ("left", "right", "front", "back")
HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[3]  # the enclosure folder that holds .claude/, boards/ and designs/
BOARDS = PROJECT / "boards" / "blues-boards.json"
DEFAULT_FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"

DEFAULTS = {
    "name": "enclosure",
    "out_dir": None,  # default: <project>/out/<name>
    "wall": 2.0,
    "floor": 1.6,
    "lid_thickness": 1.6,
    "clearance": 0.6,  # gap between PCB edge and inner wall
    "top_gap": 1.0,  # gap between tallest component and lid underside
    "corner_radius": 3.0,
    "fit_tolerance": 0.2,  # per side, lid lip vs base cavity (PETG on a Bambu: 0.15-0.25)
    "standoff": {"height": 4.0, "outer_d": 5.5, "style": "pin", "screw_pilot_d": 2.2},
    "lid": {"style": "lip", "lip_depth": 2.5, "lip_wall": 1.2},
    # "split": base walls stop this far above the PCB top and the lid becomes a deep cap.
    # A shallow base prints much faster (print the base live, the cap later). None = flat lid.
    "split_above_pcb_top": None,
    "chamfer_bottom": 0.5,  # outer bottom edge chamfer, hides elephant foot
    "cutout_margin": 0.8,  # added on every side of every cutout
    # a side opening that would leave less full wall than this above it in the base (or below it
    # in the upside-down lid) becomes a notch open to the part's edge: a thin strip bridging the
    # opening cannot print. The other part still forms that edge of the opening when assembled.
    "min_bridge": 1.2,
    "auto_connector_cutouts": True,
    # opening for a USB-C cable: the plug overmould must pass through the wall to reach the
    # receptacle, so auto cutouts for USB-C are at least this size [w, h] (measure your cable)
    "usb_c_plug_opening": [12.5, 6.5],  # [0, 0] = receptacle size only
    "micro_usb_plug_opening": None,  # no safe default: measure the cable's plug, e.g. [11, 8]
    "cutouts": [],
    "vents": None,  # {"face": "top", "count": 6, "length": 20, "width": 2, "pitch": 4, "u": cx, "v": cy}
    "hold_down": None,  # {"outer_d": 5.0, "gap": 0.2}: lid tubes around each pin that clamp the PCB
    "text": None,  # {"string": "MYSTERY BOX", "size": 7, "depth": 0.6, "u": cx, "v": cy, "font": path}
    "explode_gap": 25.0,
}


# ---------------------------------------------------------------- params

def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_params(src) -> dict:
    if isinstance(src, (str, os.PathLike)):
        p = json.loads(Path(src).read_text())
        p.setdefault("_params_path", str(Path(src).resolve()))
    else:
        p = dict(src)
    p = _merge(DEFAULTS, p)
    board = dict(p.get("board") or {})
    if board.get("id"):
        lib = json.loads(BOARDS.read_text()) if BOARDS.exists() else {}
        if board["id"] not in lib:
            raise ValueError(f"board id {board['id']!r} not in {BOARDS}; known: {sorted(lib)}")
        board = _merge(lib[board["id"]], {k: v for k, v in board.items() if k != "id"})
    if not board.get("pcb"):
        raise ValueError("params need board.pcb = [length_x, width_y, thickness] or board.id")
    if any(v is None for v in board["pcb"]):
        raise ValueError(f"board.pcb has unknown values {board['pcb']}: measure them and set board.pcb in the params")
    p["_warnings"] = []
    if board.get("max_component_height_top") is None:
        p["_warnings"].append("max_component_height_top unknown: using 10 mm. Measure the tallest part.")
    # board data may carry explicit nulls for unknown values; treat them as defaults
    for k, default in (("holes", []), ("connectors", []), ("max_component_height_top", 10.0),
                       ("max_component_height_bottom", 0.0)):
        if board.get(k) is None:
            board[k] = default
    board["holes"] = [h for h in board["holes"] if h.get("x") is not None and h.get("y") is not None]
    if not board["holes"]:
        p["_warnings"].append("board has no mounting holes: nothing holds the PCB at standoff height. "
                              "Add holes, or a ledge/cutout plan, before printing.")
    if board.get("step"):
        sp = Path(board["step"]).expanduser()
        if not sp.is_absolute():
            sp = PROJECT / sp
        if not sp.exists():
            raise ValueError(f"board.step not found: {sp}")
        board["step"] = str(sp)
    p["board"] = board
    p["out_dir"] = str(Path(p["out_dir"]).expanduser()) if p.get("out_dir") else str(PROJECT / "out" / p["name"])
    return p


# ---------------------------------------------------------------- geometry helpers

def rounded_box(x0, y0, z0, lx, ly, lz, r) -> Part.Shape:
    box = Part.makeBox(lx, ly, lz, V(x0, y0, z0))
    r = min(r, lx / 2 - 0.01, ly / 2 - 0.01)
    if r <= 0.05:
        return box
    vertical = [e for e in box.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > 1e-6]
    return box.makeFillet(r, vertical)


def rounded_rect_prism(face, cx, cy, cz, w, h, depth, r) -> Part.Shape:
    """A w x h (rounded) rectangle opening, extruded `depth` through the given face."""
    r = max(0.0, min(r, w / 2 - 0.01, h / 2 - 0.01))
    if face in ("front", "back"):
        b = Part.makeBox(w, depth, h, V(cx - w / 2, cy - depth / 2, cz - h / 2))
        axis = "y"
    elif face in ("left", "right"):
        b = Part.makeBox(depth, w, h, V(cx - depth / 2, cy - w / 2, cz - h / 2))
        axis = "x"
    else:  # top / bottom
        b = Part.makeBox(w, h, depth, V(cx - w / 2, cy - h / 2, cz - depth / 2))
        axis = "z"
    if r <= 0.05:
        return b
    def along(e):
        a, c = e.Vertexes[0].Point, e.Vertexes[1].Point
        d = {"x": abs(a.x - c.x), "y": abs(a.y - c.y), "z": abs(a.z - c.z)}
        return d[axis] > 1e-6
    return b.makeFillet(r, [e for e in b.Edges if along(e)])


def cylinder_through(face, cx, cy, cz, d, depth) -> Part.Shape:
    if face in ("front", "back"):
        return Part.makeCylinder(d / 2, depth, V(cx, cy - depth / 2, cz), V(0, 1, 0))
    if face in ("left", "right"):
        return Part.makeCylinder(d / 2, depth, V(cx - depth / 2, cy, cz), V(1, 0, 0))
    return Part.makeCylinder(d / 2, depth, V(cx, cy, cz - depth / 2), V(0, 0, 1))


def text_solid(string, size, depth, cx, cy, z_top, font=None, rotate=None, max_w=None, max_h=None,
               warnings=None) -> Part.Shape | None:
    """Text extruded downward from z_top, centred on (cx, cy). For debossing.

    rotate=None turns the text 90 degrees when it only fits along the lid's long axis;
    text that still does not fit inside max_w x max_h is scaled down (with a warning).
    """
    font = font or DEFAULT_FONT
    if not string or not Path(font).exists():
        if warnings is not None and string:
            warnings.append(f"font not found, text skipped: {font}")
        return None
    chars = Part.makeWireString(string, font, size, 0)
    faces = []
    for wires in chars:
        if not wires:
            continue
        try:
            f = Part.makeFace(wires, "Part::FaceMakerBullseye")
        except Exception:
            continue
        faces.extend(f.Faces)
    if not faces:
        return None
    shell = Part.makeCompound(faces)
    bb = shell.BoundBox
    tw, th = bb.XLength, bb.YLength
    if rotate is None and max_w and max_h:
        rotate = 90 if (tw > max_w and max_h > max_w) else 0  # too wide across, lid is longer in y
    if rotate:
        shell.rotate(V(bb.Center.x, bb.Center.y, 0), V(0, 0, 1), rotate)
        bb = shell.BoundBox
    if max_w and max_h:
        k = min(1.0, max_w / bb.XLength, max_h / bb.YLength)
        if k < 1.0:
            shell = shell.scale(k, V(bb.Center.x, bb.Center.y, 0))
            if warnings is not None:
                warnings.append(f"text '{string}' scaled to {k:.0%} to fit the lid (size {size} -> {size * k:.1f})")
            bb = shell.BoundBox
    shell.translate(V(cx - (bb.XMin + bb.XMax) / 2, cy - (bb.YMin + bb.YMax) / 2, 0))
    solids = [f.extrude(V(0, 0, depth + 0.2)) for f in shell.Faces]
    t = solids[0].multiFuse(solids[1:]) if len(solids) > 1 else solids[0]
    t.translate(V(0, 0, z_top - depth))
    return t


# ---------------------------------------------------------------- build

def build(params) -> dict:
    p = load_params(params)
    b = p["board"]
    L, W, T = b["pcb"]
    so = p["standoff"]
    wall, floor, lid_t = p["wall"], p["floor"], p["lid_thickness"]
    tol, r = p["fit_tolerance"], p["corner_radius"]
    # clearance: one number, or per side {"left", "right", "front", "back"} (e.g. a cable bay at one end)
    cl = p["clearance"]
    cs = ({s: cl.get(s, DEFAULTS["clearance"]) for s in SIDES} if isinstance(cl, dict)
          else dict.fromkeys(SIDES, cl))
    c = max(cs.values())

    warnings = p["_warnings"]
    bottom_need = (b.get("max_component_height_bottom") or 0) + 0.5
    if so["height"] < bottom_need:
        warnings.append(f"standoff.height raised from {so['height']} to {bottom_need:.2f} mm: "
                        f"parts under the PCB reach {bottom_need - 0.5:.2f} mm")
        so = dict(so, height=round(bottom_need, 2))
        p["standoff"] = so
    pins = b.get("header_pins_below_bottom")
    if pins and pins + 0.3 > so["height"]:
        warnings.append(f"if male headers are fitted, their pins reach {pins} mm below the PCB but the standoffs "
                        f"are {so['height']} mm: trim the pins or set standoff.height to {pins + 0.5:.1f}")
    pcb_bottom = floor + so["height"]
    pcb_top = pcb_bottom + T
    lip_d = p["lid"]["lip_depth"]
    split = p.get("split_above_pcb_top")
    if p["lid"]["style"] != "lip":
        raise ValueError("only lid.style 'lip' is supported")
    if split is not None:
        # cap mode: the lip rises from the base wall, outside the PCB, so no lip clearance needed
        cavity_top = pcb_top + b["max_component_height_top"] + p["top_gap"]
    else:
        # the flat lid's lip hangs lip_depth into the cavity, so it must clear the tallest part too
        cavity_top = pcb_top + b["max_component_height_top"] + max(p["top_gap"], lip_d + 0.5)

    ix0, iy0 = -cs["left"], -cs["front"]
    ilx, ily = L + cs["left"] + cs["right"], W + cs["front"] + cs["back"]
    ox0, oy0 = ix0 - wall, iy0 - wall
    olx, oly = ilx + 2 * wall, ily + 2 * wall
    r_in = max(0.5, r - wall)
    if split is not None:
        base_h = min(cavity_top - 1.0, pcb_top + split)  # base wall top; the cap sits on it
        # the cap's lip pocket must stay below the cap's top plate
        cavity_top = max(cavity_top, base_h + lip_d + 0.6)
    else:
        base_h = cavity_top  # base walls rise to the cavity top; the flat lid sits on them
    lid_top = cavity_top + lid_t

    # --- base shell
    outer = rounded_box(ox0, oy0, 0, olx, oly, base_h, r)
    if p["chamfer_bottom"] > 0:
        try:
            bottom = [e for e in outer.Edges if e.BoundBox.ZMax < 1e-6]
            outer = outer.makeChamfer(p["chamfer_bottom"], bottom)
        except Exception:
            pass
    cavity = rounded_box(ix0, iy0, floor, ilx, ily, base_h, r_in)
    base = outer.cut(cavity)

    # --- standoffs (and pins or pilot holes)
    for h in b["holes"]:
        post = Part.makeCylinder(so["outer_d"] / 2, so["height"] + 0.01, V(h["x"], h["y"], floor - 0.01))
        base = base.fuse(post)
        d = h.get("d") or 2.7
        if so["style"] == "pin":
            pin_d = max(1.0, d - 0.4)
            pin = Part.makeCylinder(pin_d / 2, T + 1.2, V(h["x"], h["y"], pcb_bottom - 0.01))
            tip = Part.makeCone(pin_d / 2, pin_d / 2 - 0.35, 0.5, V(h["x"], h["y"], pcb_bottom + T + 1.19))
            base = base.fuse(pin).fuse(tip)
        else:
            hole = Part.makeCylinder(so["screw_pilot_d"] / 2, so["height"] + floor - 0.6, V(h["x"], h["y"], 0.6))
            base = base.cut(hole)

    # --- lid (built in assembled position, top surface at lid_top)
    lid_cfg = p["lid"]
    if split is None:
        lid = rounded_box(ox0, oy0, base_h, olx, oly, lid_t, r)
        lip_x0, lip_y0 = ix0 + tol, iy0 + tol
        lip_lx, lip_ly = ilx - 2 * tol, ily - 2 * tol
        lip_outer = rounded_box(lip_x0, lip_y0, base_h - lip_d, lip_lx, lip_ly, lip_d + 0.01, max(0.5, r_in - tol))
        lw = lid_cfg["lip_wall"]
        lip_inner = rounded_box(lip_x0 + lw, lip_y0 + lw, base_h - lip_d - 1, lip_lx - 2 * lw, lip_ly - 2 * lw,
                                lip_d + 1.0, max(0.3, r_in - tol - lw))
        lid = lid.fuse(lip_outer.cut(lip_inner))
    else:
        # base: a lip ring (inner half of the wall) rises lip_d above the base wall
        hw = wall / 2
        ring_outer = rounded_box(ox0 + hw + tol, oy0 + hw + tol, base_h - 0.01, olx - 2 * (hw + tol),
                                 oly - 2 * (hw + tol), lip_d + 0.01, max(0.5, r - hw - tol))
        ring_inner = rounded_box(ix0, iy0, base_h - 1, ilx, ily, lip_d + 2, r_in)
        base = base.fuse(ring_outer.cut(ring_inner))
        # cap: outer shell from the base wall top to lid_top, hollow, with a pocket for the lip
        cap = rounded_box(ox0, oy0, base_h, olx, oly, lid_top - base_h, r)
        cap = cap.cut(rounded_box(ix0, iy0, base_h - 1, ilx, ily, cavity_top - base_h + 1, r_in))
        cap = cap.cut(rounded_box(ox0 + hw, oy0 + hw, base_h - 1, olx - 2 * hw, oly - 2 * hw, lip_d + 1.3,
                                  max(0.5, r - hw)))  # pocket top = base_h + lip_d + 0.3
        lid = cap

    # --- hold-down tubes: hang from the lid around each pin and stop just above the PCB, so the
    # board cannot lift off its pins when the box is mounted upside down or gets knocked.
    # The lid prints upside down, so the tubes grow straight up from its top plate.
    hold_cyls = []
    hd = p.get("hold_down")
    board_step_shape = None
    if hd:
        gap = hd.get("gap", 0.2)
        min_clear = hd.get("min_clear", 0.5)  # the board floats on its pins, so keep tubes this far from parts
        z0 = pcb_top + gap
        if b.get("step") and Path(b["step"]).exists():
            board_step_shape = import_board_step(b, pcb_bottom)
        for h in b["holes"]:
            d = h.get("d") or 2.7
            inner = (max(1.0, d - 0.4) + 0.5) if so["style"] == "pin" else d + 0.5
            outer = hd.get("outer_d", max(inner + 1.6, 4.5))
            if (outer - inner) / 2 < 0.8:
                warnings.append(f"hold-down tube wall {(outer - inner) / 2:.2f} mm is under 0.8 mm: set hold_down.outer_d")
            length = cavity_top - z0 + 0.01
            tube = Part.makeCylinder(outer / 2, length, V(h["x"], h["y"], z0))
            tube = tube.cut(Part.makeCylinder(inner / 2, length + 1, V(h["x"], h["y"], z0 - 0.5)))
            if board_step_shape is not None:
                reach = outer / 2 + min_clear + 0.5
                near = [s for s in board_step_shape.Solids
                        if s.BoundBox.ZMax > pcb_top + 0.15
                        and s.BoundBox.XMin < h["x"] + reach and s.BoundBox.XMax > h["x"] - reach
                        and s.BoundBox.YMin < h["y"] + reach and s.BoundBox.YMax > h["y"] - reach]
                dmin = min((tube.distToShape(s)[0] for s in near), default=99.0)
                if dmin < min_clear:
                    warnings.append(f"hold-down tube at hole ({h['x']}, {h['y']}) dropped: only {dmin:.2f} mm from a "
                                    f"part (needs {min_clear}). The other tubes still hold the board")
                    continue
            lid = lid.fuse(tube)
            hold_cyls.append(Part.makeCylinder(outer / 2 + 0.05, length + 1, V(h["x"], h["y"], z0 - 0.5)))
        if not b.get("step"):
            warnings.append("hold_down tubes reach the PCB top near each hole: only a board.step can check them "
                            "against parts there")

    # --- cutouts: explicit ones plus one per board connector
    cutouts = list(p["cutouts"])
    if p["auto_connector_cutouts"]:
        for k in b["connectors"]:
            if k.get("edge") in cs and cs[k["edge"]] - (k.get("overhang") or 0) > 3.0:
                warnings.append(f"'{k.get('name', 'connector')}' is {cs[k['edge']]:.1f} mm from the {k['edge']} wall "
                                "(extra clearance on that side): no automatic opening. Add a cutout if it needs one")
                continue
            if k.get("edge") and k.get("offset") is not None and k.get("w") and k.get("h"):
                w, h = k["w"], k["h"]
                kind = k.get("kind")
                if not kind:  # older entries: infer from the name
                    nm = k.get("name", "")
                    kind = ("usb-c" if re.search(r"usb[- ]?c|type[- ]?c|12402012", nm, re.I) else
                            "micro-usb" if re.search(r"micro[- ]?usb|10118192", nm, re.I) else None)
                plug = p.get({"usb-c": "usb_c_plug_opening", "micro-usb": "micro_usb_plug_opening"}.get(kind, ""), None)
                if plug:
                    w = max(w, plug[0] - 2 * p["cutout_margin"])
                    h = max(h, plug[1] - 2 * p["cutout_margin"])
                elif kind == "micro-usb":
                    warnings.append(f"'{k.get('name', 'Micro-USB')}' opening is receptacle-sized; a cable's plug "
                                    "overmould may not reach it. Measure the plug and set micro_usb_plug_opening [w, h]")
                cutouts.append({"face": k["edge"], "u": k["offset"], "z": k.get("z_center_above_pcb_top", k["h"] / 2),
                                "w": w, "h": h, "shape": k.get("shape", "rect"),
                                "label": k.get("name", "connector"), "auto": True})
    m = p["cutout_margin"]
    # side openings on the same face that overlap merge into one slot: say so
    side = [cu for cu in cutouts if cu["face"] not in ("top", "bottom")]
    # floor holes must miss the standoffs (a screw head or cable needs a clear floor)
    for cu in cutouts:
        if cu["face"] == "bottom":
            rad = max(cu.get("w", cu.get("d", 5)), cu.get("h", cu.get("d", 5))) / 2 + p["cutout_margin"]
            for h in b["holes"]:
                if math.hypot(cu["u"] - h["x"], cu["v"] - h["y"]) < rad + so["outer_d"] / 2:
                    warnings.append(f"floor opening '{cu.get('label', '?')}' hits the standoff at "
                                    f"({h['x']}, {h['y']}): move it")
    for i, a in enumerate(side):
        for bb_ in side[i + 1:]:
            if a["face"] != bb_["face"]:
                continue
            wa = a.get("w", a.get("d", 5)) / 2 + m
            wb = bb_.get("w", bb_.get("d", 5)) / 2 + m
            if abs(a["u"] - bb_["u"]) < wa + wb:
                warnings.append(f"{a['face']} openings '{a.get('label', '?')}' and '{bb_.get('label', '?')}' "
                                f"overlap by {wa + wb - abs(a['u'] - bb_['u']):.1f} mm and merge into one slot")
    depth = wall + c + 4
    mb = p["min_bridge"]
    # wall levels for the bridge rule. The base prints as built; the lid prints upside down.
    if split is not None:
        base_wall_top, base_top = base_h, base_h + lip_d  # full wall, then the half-wall lip ring
        lid_bottom, lid_full = base_h, base_h + lip_d + 0.3  # cap rim, then full wall above the pocket
    else:
        base_wall_top = base_top = base_h
        lid_bottom = lid_full = base_h - lip_d  # tip of the lid's lip
    cutters = []  # (base cutter, lid cutter)
    report_cutouts = []
    for cu in cutouts:
        face = cu["face"]
        shape = cu.get("shape", "rect")
        w = cu.get("w", cu.get("d", 5)) + 2 * m
        h = cu.get("h", cu.get("d", 5)) + 2 * m
        if face == "top":
            cx, cy, cz = cu["u"], cu["v"], lid_top - lid_t / 2
            dz = lid_t + lip_d + 2
        elif face == "bottom":  # through the base floor only: screw holes, a cable exit
            cx, cy, cz = cu["u"], cu["v"], floor / 2
            dz = floor + 2
        else:
            cz = pcb_top + cu.get("z", 0)
            if face == "front":
                cx, cy = cu["u"], iy0 - wall / 2
            elif face == "back":
                cx, cy = cu["u"], iy0 + ily + wall / 2
            elif face == "left":
                cx, cy = ix0 - wall / 2, cu["u"]
            elif face == "right":
                cx, cy = ix0 + ilx + wall / 2, cu["u"]
            else:
                raise ValueError(f"unknown face {face!r}")
            dz = depth
        if shape == "round":
            ow = oh = cu.get("d", w - 2 * m) + 2 * m
            cutter = cylinder_through(face, cx, cy, cz, ow, dz)
        else:
            ow, oh = w, h
            cutter = rounded_rect_prism(face, cx, cy, cz, w, h, dz, cu.get("r", 1.0))
        base_cut = lid_cut = cutter
        if face == "bottom":
            lid_cut = None
        notch = []
        if face not in ("top", "bottom"):
            zb, zt = cz - oh / 2, cz + oh / 2
            label = cu.get("label", "?")
            if zb < base_top and zt > base_wall_top - mb:
                top = base_top + 1
                base_cut = cutter.fuse(rounded_rect_prism(face, cx, cy, (cz + top) / 2, ow, top - cz, dz, 0))
                notch.append("base")
                if zt < base_top - 0.001:
                    warnings.append(f"{face} opening '{label}' left a {base_top - zt:.2f} mm strip over it in the base "
                                    f"({max(0.0, base_wall_top - zt):.2f} mm of full wall): opened it to the base top "
                                    "so it prints without a bridge")
            if lid_bottom + 0.001 < zb < lid_full + mb and zt > lid_bottom:
                bot = lid_bottom - 1
                lid_cut = cutter.fuse(rounded_rect_prism(face, cx, cy, (cz + bot) / 2, ow, cz - bot, dz, 0))
                notch.append("lid")
                warnings.append(f"{face} opening '{label}' left a {zb - lid_bottom:.2f} mm strip under it in the lid "
                                "(printed upside down): opened it to the lid rim so it prints without a bridge")
        cutters.append((base_cut, lid_cut))
        rc = {k: cu.get(k) for k in ("label", "face", "u", "v", "z", "w", "h", "d", "shape", "auto") if cu.get(k) is not None}
        rc["opening_mm"] = [round(w, 2), round(h, 2)]  # w/h above plus cutout_margin on each side
        if notch:
            rc["notch"] = notch  # parts where the opening runs out to the edge (no bridge)
        report_cutouts.append(rc)

    # --- vents (slots through the lid by default)
    v = p.get("vents")
    if v:
        n, sl, sw, pitch = v.get("count", 6), v.get("length", 20), v.get("width", 2), v.get("pitch", 4)
        vx, vy = v.get("u", L / 2), v.get("v", W / 2)
        for i in range(n):
            off = (i - (n - 1) / 2) * pitch
            vent = rounded_rect_prism("top", vx, vy + off, lid_top - lid_t / 2, sl, sw, lid_t + 2, sw / 2 - 0.01)
            cutters.append((vent, vent))

    for base_cut, lid_cut in cutters:
        base = base.cut(base_cut)
        if lid_cut is not None:
            lid = lid.cut(lid_cut)

    # --- debossed text on the lid top
    t = p.get("text")
    if t and t.get("string"):
        ts = text_solid(t["string"], t.get("size", 7), t.get("depth", 0.6), t.get("u", L / 2), t.get("v", W / 2),
                        lid_top, t.get("font"), rotate=t.get("rotate"),
                        max_w=ilx - 2 * max(r_in, 2.0), max_h=ily - 2 * max(r_in, 2.0), warnings=warnings)
        if ts is not None:
            tb = ts.BoundBox
            for (_, cu), info in zip(cutters, report_cutouts + [{"label": "vent"}] * (len(cutters) - len(report_cutouts))):
                if cu is not None and cu.BoundBox.ZMax > lid_top - lid_t and cu.BoundBox.intersect(tb):
                    warnings.append(f"text '{t['string']}' overlaps the opening '{info.get('label', '?')}': move or shrink the text")
            lid = lid.cut(ts)

    base = base.removeSplitter()
    lid = lid.removeSplitter()

    # --- board proxy: PCB plus a component envelope (conservative)
    pcb = Part.makeBox(L, W, T, V(0, 0, pcb_bottom))
    for h in b["holes"]:
        pcb = pcb.cut(Part.makeCylinder((h.get("d") or 2.7) / 2, T + 2, V(h["x"], h["y"], pcb_bottom - 1)))
    env_h = b["max_component_height_top"]
    envelope = Part.makeBox(L, W, env_h, V(0, 0, pcb_top)) if env_h > 0 else None
    if envelope is not None:
        for cyl in hold_cyls:  # the tubes reach into the block proxy by design; the STEP check covers them
            envelope = envelope.cut(cyl)
    board_shape = pcb
    if b.get("step") and Path(b["step"]).expanduser().exists():
        board_shape = board_step_shape if board_step_shape is not None else import_board_step(b, pcb_bottom)

    return {
        "params": p,
        "base": base,
        "lid": lid,
        "pcb": pcb,
        "envelope": envelope,
        "board": board_shape,
        "levels": {"pcb_bottom": pcb_bottom, "pcb_top": pcb_top, "base_h": base_h, "lid_top": lid_top, "lid_t": lid_t},
        "outer": [olx, oly, lid_top],
        "inner": [ilx, ily, base_h - floor],
        "cutouts": report_cutouts,
    }


def import_board_step(b, pcb_bottom) -> Part.Shape:
    s = Part.read(str(Path(b["step"]).expanduser()))
    tr = b.get("step_transform") or b.get("step_transform_default") or {}
    for axis, ang in tr.get("rotate", []):  # e.g. [["x", 90], ["z", 180]]
        s.rotate(V(0, 0, 0), {"x": V(1, 0, 0), "y": V(0, 1, 0), "z": V(0, 0, 1)}[axis], ang)
    if "pcb_bottom_z" in tr:  # the model's PCB bottom (after rotation) sits 0.02 above the standoffs
        dx, dy = (tr.get("translate") or [0, 0])[:2]
        s.translate(V(dx, dy, pcb_bottom + 0.02 - tr["pcb_bottom_z"]))
    elif "translate" in tr:
        s.translate(V(*tr["translate"]))
    else:  # align the STEP bounding box min corner to the PCB origin
        bb = s.BoundBox
        s.translate(V(-bb.XMin, -bb.YMin, pcb_bottom - bb.ZMin))
    return s


# ---------------------------------------------------------------- checks

def fit_check(r: dict) -> dict:
    """Interference between board and enclosure; must all be ~0 mm^3."""
    out = {}
    pairs = {"pcb_vs_base": (r["pcb"], r["base"]), "pcb_vs_lid": (r["pcb"], r["lid"]),
             "base_vs_lid": (r["base"], r["lid"])}
    if r["envelope"] is not None:
        pairs["components_vs_lid"] = (r["envelope"], r["lid"])
    if r["board"] is not r["pcb"]:
        pairs["board_step_vs_base"] = (r["board"], r["base"])
        pairs["board_step_vs_lid"] = (r["board"], r["lid"])
    for k, (a, b) in pairs.items():
        try:
            out[k] = round(a.common(b).Volume, 3)
        except Exception as e:  # noqa: BLE001
            out[k] = f"error: {e}"
    # pins are meant to pass through the PCB holes, so pcb_vs_base > 0 means a clash
    out["ok"] = all((v == 0 or (isinstance(v, float) and v < 0.01)) for k, v in out.items() if k != "ok")
    out["base_valid"] = r["base"].isValid()
    out["lid_valid"] = r["lid"].isValid()
    out["base_solids"] = len(r["base"].Solids)
    out["lid_solids"] = len(r["lid"].Solids)
    out["ok"] = (out["ok"] and out["base_valid"] and out["lid_valid"]
                 and out["base_solids"] == 1 and out["lid_solids"] == 1)
    return out


# ---------------------------------------------------------------- export

def _mesh(shape, path, deflection=0.05):
    import MeshPart
    MeshPart.meshFromShape(Shape=shape, LinearDeflection=deflection, AngularDeflection=0.35, Relative=False).write(str(path))


def export(r: dict) -> dict:
    p = r["params"]
    out = Path(p["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    n = p["name"]
    lv = r["levels"]
    files = {}

    base, lid = r["base"], r["lid"]
    # print orientation: base as built; lid flipped so its flat top is on the bed
    lid_print = lid.copy()
    lid_print.rotate(V(0, 0, 0), V(1, 0, 0), 180)
    bb = lid_print.BoundBox
    lid_print.translate(V(0, 0, -bb.ZMin))

    base.exportStep(str(out / f"{n}_base.step"))
    lid_print.exportStep(str(out / f"{n}_lid.step"))
    _mesh(base, out / f"{n}_base.stl")
    _mesh(lid_print, out / f"{n}_lid.stl")
    files.update(base_stl=f"{n}_base.stl", lid_stl=f"{n}_lid.stl", base_step=f"{n}_base.step", lid_step=f"{n}_lid.step")

    asm = Part.makeCompound([base, lid, r["board"]])
    asm.exportStep(str(out / f"{n}_assembly.step"))
    _mesh(Part.makeCompound([base, lid]), out / f"{n}_assembled.stl")
    _mesh(r["board"], out / f"{n}_board.stl")
    _mesh(lid, out / f"{n}_asm_lid.stl")  # lid in its assembled position, for renders
    lid_up = lid.copy()
    lid_up.translate(V(0, 0, p["explode_gap"]))
    board_up = r["board"].copy()
    board_up.translate(V(0, 0, p["explode_gap"] * 0.45))
    _mesh(Part.makeCompound([base, lid_up, board_up]), out / f"{n}_exploded.stl")
    # separate exploded parts so the renderer can colour them
    _mesh(lid_up, out / f"{n}_exploded_lid.stl")
    _mesh(board_up, out / f"{n}_exploded_board.stl")
    files.update(assembly_step=f"{n}_assembly.step", assembled_stl=f"{n}_assembled.stl",
                 exploded_stl=f"{n}_exploded.stl", board_stl=f"{n}_board.stl",
                 asm_lid_stl=f"{n}_asm_lid.stl", exploded_lid_stl=f"{n}_exploded_lid.stl",
                 exploded_board_stl=f"{n}_exploded_board.stl")
    return files


def show_in_freecad(r: dict, doc_name: str | None = None):
    """Put the parts in a FreeCAD document (GUI: coloured and fitted to view)."""
    name = (doc_name or r["params"]["name"]).replace("-", "_").replace(" ", "_")
    doc = App.getDocument(name) if name in App.listDocuments() else App.newDocument(name)
    for o in list(doc.Objects):
        doc.removeObject(o.Name)
    parts = {"Base": (r["base"], (0.95, 0.95, 0.97), 0), "Lid": (r["lid"], (0.20, 0.45, 0.85), 40),
             "Board": (r["board"], (0.05, 0.45, 0.20), 0)}
    for label, (shape, colour, transp) in parts.items():
        obj = doc.addObject("Part::Feature", label)
        obj.Shape = shape
        if App.GuiUp:
            vo = obj.ViewObject
            vo.ShapeColor = colour
            vo.Transparency = transp
    doc.recompute()
    out = Path(r["params"]["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    doc.saveAs(str(out / f"{r['params']['name']}.FCStd"))
    if App.GuiUp:
        import FreeCADGui as Gui
        Gui.ActiveDocument = Gui.getDocument(doc.Name)
        v = Gui.ActiveDocument.ActiveView
        v.viewIsometric()
        v.fitAll()
    return doc


def run(params, show: bool = False) -> str:
    """Build, check, export. Returns the JSON report (also written to disk).

    show=True (or running inside the FreeCAD GUI) puts the parts in a coloured document.
    """
    r = build(params)
    fit = fit_check(r)
    files = export(r)
    if show or App.GuiUp:
        show_in_freecad(r)
    else:
        _save_doc(r)  # headless: still save an FCStd to open later
    p = r["params"]
    rep = {
        "name": p["name"],
        "out_dir": p["out_dir"],
        "outer_mm": [round(x, 2) for x in r["outer"]],
        "inner_mm": [round(x, 2) for x in r["inner"]],
        "pcb_mm": p["board"]["pcb"],
        "levels_mm": {k: round(v, 2) for k, v in r["levels"].items()},
        "volume_cm3": {"base": round(r["base"].Volume / 1000, 2), "lid": round(r["lid"].Volume / 1000, 2)},
        "cutouts": r["cutouts"],
        "fit_check": fit,
        "warnings": p.get("_warnings", []),
        "files": files,
    }
    Path(p["out_dir"], f"{p['name']}_report.json").write_text(json.dumps(rep, indent=2))
    return json.dumps(rep, indent=2)


def _save_doc(r):
    doc = App.newDocument("enc_tmp")
    for label, shape in (("Base", r["base"]), ("Lid", r["lid"]), ("Board", r["board"])):
        doc.addObject("Part::Feature", label).Shape = shape
    doc.recompute()
    doc.saveAs(str(Path(r["params"]["out_dir"]) / f"{r['params']['name']}.FCStd"))
    App.closeDocument(doc.Name)


def cli(params_path: str):
    print(run(params_path))
