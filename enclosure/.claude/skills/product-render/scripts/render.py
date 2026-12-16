"""Studio product renders of an enclosure with Blender (headless).

Run through render.sh, which calls:
  Blender -b --factory-startup --python render.py -- <options>

Options (after the `--`):
  --design DIR          an enclosure out/<name> folder (finds base, lid, board STLs)
  --part FILE:COLOR     add a mesh instead of / as well as --design; repeatable.
                        COLOR is a hex (#RRGGBB) or one of: pcb, white, black, blue, grey
  --shots LIST          comma list of: hero, hero-top, transparent, exploded, turntable, glb
                        (default: hero,transparent)
  --base-color HEX      enclosure base colour (default #F4F4F2)
  --lid-color HEX       lid colour (default #2D6BE4)
  --backdrop HEX        backdrop colour (default #E9EDF3)
  --layer-lines         add a faint 3D-print layer-line texture
  --samples N           Cycles samples (default 96)
  --res WxH             resolution (default 1920x1080; transparent default 1600x1600)
  --frames N            turntable frames (default 96)
  --exposure EV         brighten (+) or darken (-) the image, e.g. 0.5
  --out DIR             output folder (default <design>/renders)

Units: STL millimetres are imported at 0.001, so the scene is in metres and
light power is physically sensible for a ~5-15 cm product.
"""
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import bpy
from mathutils import Vector

NAMED = {
    "pcb": "#14532D", "white": "#F4F4F2", "black": "#1B1B1F", "blue": "#2D6BE4",
    "grey": "#8A8F98", "gray": "#8A8F98", "orange": "#F26B1D",
}


# ---------------------------------------------------------------- args

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"design": None, "parts": [], "shots": "hero,transparent", "base_color": "#F4F4F2",
         "lid_color": "#2D6BE4", "backdrop": "#E9EDF3", "layer_lines": False, "samples": 96,
         "res": None, "frames": 96, "out": None, "board_color": "pcb", "exposure": 0.0}
    i = 0
    while i < len(argv):
        k = argv[i]
        nxt = argv[i + 1] if i + 1 < len(argv) else None
        if k == "--design":
            a["design"] = nxt; i += 2
        elif k == "--part":
            a["parts"].append(nxt); i += 2
        elif k == "--shots":
            a["shots"] = nxt; i += 2
        elif k in ("--base-color", "--lid-color", "--backdrop", "--board-color"):
            a[k[2:].replace("-", "_")] = nxt; i += 2
        elif k == "--layer-lines":
            a["layer_lines"] = True; i += 1
        elif k == "--samples":
            a["samples"] = int(nxt); i += 2
        elif k == "--res":
            a["res"] = tuple(int(x) for x in nxt.lower().split("x")); i += 2
        elif k == "--exposure":
            a["exposure"] = float(nxt); i += 2
        elif k == "--frames":
            a["frames"] = int(nxt); i += 2
        elif k == "--out":
            a["out"] = nxt; i += 2
        else:
            raise SystemExit(f"unknown option {k}")
    a["shots"] = [s.strip() for s in a["shots"].split(",") if s.strip()]
    return a


def hex_rgba(h):
    h = NAMED.get(h, h).lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, 1.0)


# ---------------------------------------------------------------- scene

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    return sc


def plastic(name, color, layer_lines=False, rough=0.42):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = hex_rgba(color)
    bsdf.inputs["Roughness"].default_value = rough
    for key in ("Specular IOR Level", "Specular"):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = 0.35
            break
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.05
    if layer_lines:
        # 0.2 mm layers on a model imported at 1 mm = 0.001 m -> 5000 bands per metre along Z
        coord = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 5000 * math.pi * 2
        sin = nt.nodes.new("ShaderNodeMath"); sin.operation = "SINE"
        bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08
        bump.inputs["Distance"].default_value = 0.00004
        nt.links.new(coord.outputs["Object"], sep.inputs[0])
        nt.links.new(sep.outputs["Z"], mul.inputs[0])
        nt.links.new(mul.outputs[0], sin.inputs[0])
        nt.links.new(sin.outputs[0], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def pcb_material(color):
    m = plastic("PCB", color, rough=0.32)
    return m


def import_stl(path, mat, name):
    before = set(bpy.data.objects)
    bpy.ops.wm.stl_import(filepath=str(path), global_scale=0.001)
    objs = [o for o in bpy.data.objects if o not in before]
    for o in objs:
        o.name = name
        o.data.materials.clear()
        o.data.materials.append(mat)
        # smooth curved surfaces, keep hard edges crisp
        if hasattr(o.data, "set_sharp_from_angle"):
            o.data.set_sharp_from_angle(angle=math.radians(35))
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        try:
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
        except Exception:
            pass
        o.select_set(False)
    return objs


def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def center_on_floor(objs):
    lo, hi = bounds(objs)
    off = Vector((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z))
    for o in objs:
        o.location += off
    bpy.context.view_layer.update()  # refresh matrix_world before anything reads bounds


def backdrop(color, size, shadow_catcher=False):
    """Seamless cyclorama: floor curving up into a back wall."""
    import bmesh
    me = bpy.data.meshes.new("Backdrop")
    bm = bmesh.new()
    S = size
    prof = []
    R, n = S * 0.6, 16
    prof.append((-S * 8, 0))
    for i in range(n + 1):  # quarter circle from floor to wall, wall at y = +S*1.2
        t = i / n * math.pi / 2
        prof.append((S * 1.2 - R + R * math.sin(t), R - R * math.cos(t)))
    prof.append((S * 1.2, S * 8))
    xs = (-S * 12, S * 12)
    rows = [[bm.verts.new((x, y, z)) for (y, z) in prof] for x in xs]
    for j in range(len(prof) - 1):
        bm.faces.new((rows[0][j], rows[1][j], rows[1][j + 1], rows[0][j + 1]))
    bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("Backdrop", me)
    bpy.context.collection.objects.link(ob)
    m = plastic("Backdrop", color, rough=0.9)
    ob.data.materials.append(m)
    if shadow_catcher:
        ob.is_shadow_catcher = True
    return ob


def area_light(name, loc, target, size, power, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "DISK"
    ld.size = size
    ld.energy = power
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    bpy.context.collection.objects.link(ob)
    ob.location = loc
    ob.visible_camera = False  # light the product, never appear in frame
    look_at(ob, target)
    return ob


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def lights(size):
    s = size
    c = Vector((0, 0, s * 0.35))
    # power scales with size^2 so exposure stays constant for any product size
    k = s * s
    area_light("Key", (-s * 2.2, -s * 2.4, s * 2.6), c, s * 2.4, 180 * k)
    area_light("Fill", (s * 2.6, -s * 1.4, s * 1.2), c, s * 2.0, 60 * k, (0.95, 0.97, 1.0))
    area_light("Rim", (s * 0.8, s * 2.6, s * 2.2), c, s * 1.6, 140 * k, (1.0, 0.98, 0.95))
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.8, 0.82, 0.86, 1)
    bg.inputs["Strength"].default_value = 0.05


def camera(objs, direction, res, fov_deg=30, margin=1.5):
    lo, hi = bounds(objs)
    centre = (lo + hi) / 2
    radius = (hi - lo).length / 2
    cd = bpy.data.cameras.new("Camera")
    cd.lens_unit = "FOV"
    cd.angle = math.radians(fov_deg)
    cd.dof.use_dof = False  # product shots stay sharp front to back
    cam = bpy.data.objects.new("Camera", cd)
    bpy.context.collection.objects.link(cam)
    # frame against the narrower image axis
    narrow = 2 * math.atan(math.tan(math.radians(fov_deg) / 2) * min(res) / max(res))
    dist = radius * margin / math.sin(narrow / 2)
    d = Vector(direction).normalized()
    cam.location = centre - d * dist
    look_at(cam, centre)
    cd.dof.focus_distance = dist
    cd.clip_start = dist / 100
    cd.clip_end = dist * 50
    bpy.context.scene.camera = cam
    return cam, centre, dist


def setup_render(sc, res, samples, transparent=False, engine="CYCLES", exposure=0.0):
    sc.render.engine = engine
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = transparent
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    sc.view_settings.exposure = exposure
    if engine == "CYCLES":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = "METAL"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == "METAL"
            sc.cycles.device = "GPU"
        except Exception:
            sc.cycles.device = "CPU"
        sc.cycles.samples = samples
        sc.cycles.use_adaptive_sampling = True
        sc.cycles.use_denoising = True
        try:
            sc.cycles.denoiser = "OPENIMAGEDENOISE"
        except Exception:
            pass
        sc.cycles.max_bounces = 6


def render_still(sc, path):
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print(f"RENDERED {path}")


# ---------------------------------------------------------------- build scene for a shot

def find_design(d):
    d = Path(d)
    rep = list(d.glob("*_report.json"))
    if not rep:
        raise SystemExit(f"no *_report.json in {d}; build the enclosure first")
    n = rep[0].name[: -len("_report.json")]
    return n, {
        "base": d / f"{n}_base.stl", "lid": d / f"{n}_asm_lid.stl", "board": d / f"{n}_board.stl",
        "x_lid": d / f"{n}_exploded_lid.stl", "x_board": d / f"{n}_exploded_board.stl",
    }


def scene_for(a, exploded=False):
    sc = reset()
    objs = []
    if a["design"]:
        _, f = find_design(a["design"])
        objs += import_stl(f["base"], plastic("Base", a["base_color"], a["layer_lines"]), "Base")
        if exploded:
            objs += import_stl(f["x_lid"], plastic("Lid", a["lid_color"], a["layer_lines"]), "Lid")
            objs += import_stl(f["x_board"], pcb_material(a["board_color"]), "Board")
        else:
            objs += import_stl(f["lid"], plastic("Lid", a["lid_color"], a["layer_lines"]), "Lid")
    for spec in a["parts"]:
        path, _, color = spec.partition(":")
        objs += import_stl(path, plastic(Path(path).stem, color or "white", a["layer_lines"]), Path(path).stem)
    if not objs:
        raise SystemExit("nothing to render: pass --design or --part")
    center_on_floor(objs)
    lo, hi = bounds(objs)
    size = max((hi - lo).x, (hi - lo).y, (hi - lo).z)
    return sc, objs, size


def out_dir(a):
    if a["out"]:
        p = Path(a["out"])
    elif a["design"]:
        p = Path(a["design"]) / "renders"
    else:
        p = Path(a["parts"][0].split(":")[0]).parent / "renders"
    p.mkdir(parents=True, exist_ok=True)
    return p


def main():
    a = parse_args()
    out = out_dir(a)
    stem = find_design(a["design"])[0] if a["design"] else Path(a["parts"][0].split(":")[0]).stem
    made = []

    for shot in a["shots"]:
        if shot in ("hero", "hero-top", "exploded"):
            sc, objs, size = scene_for(a, exploded=(shot == "exploded"))
            backdrop(a["backdrop"], size)
            lights(size)
            direction = {"hero": (0.62, 0.85, -0.42), "hero-top": (0.35, 0.55, -0.85),
                         "exploded": (0.62, 0.85, -0.30)}[shot]
            res = a["res"] or (1920, 1080)
            camera(objs, direction, res, margin=1.45 if shot != "exploded" else 1.3)
            setup_render(sc, res, a["samples"], exposure=a["exposure"])
            p = out / f"{stem}_{shot}.png"
            render_still(sc, p); made.append(p)

        elif shot == "transparent":
            sc, objs, size = scene_for(a)
            backdrop("#FFFFFF", size, shadow_catcher=True)
            lights(size)
            res = a["res"] or (1600, 1600)
            camera(objs, (0.62, 0.85, -0.42), res, margin=1.25)
            setup_render(sc, res, a["samples"], transparent=True, exposure=a["exposure"])
            p = out / f"{stem}_transparent.png"
            render_still(sc, p); made.append(p)

        elif shot == "turntable":
            sc, objs, size = scene_for(a)
            backdrop(a["backdrop"], size)
            lights(size)
            pivot = bpy.data.objects.new("Pivot", None)
            bpy.context.collection.objects.link(pivot)
            for o in objs:
                o.parent = pivot
            res = a["res"] or (1080, 1080)
            camera(objs, (0.0, 1.0, -0.38), res, margin=1.45)
            n = a["frames"]
            sc.frame_start, sc.frame_end = 1, n
            pivot.rotation_euler = (0, 0, 0)
            pivot.keyframe_insert("rotation_euler", frame=1)
            pivot.rotation_euler = (0, 0, math.radians(360 * (n) / n))
            pivot.keyframe_insert("rotation_euler", frame=n + 1)
            for fc in getattr(getattr(pivot.animation_data, "action", None), "fcurves", []) or []:
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
            try:
                setup_render(sc, res, a["samples"], engine="BLENDER_EEVEE", exposure=a["exposure"])
            except Exception:
                setup_render(sc, res, a["samples"], exposure=a["exposure"])
            frames = out / f"{stem}_turntable_frames"
            if frames.exists():
                shutil.rmtree(frames)
            frames.mkdir()
            sc.render.filepath = str(frames / "f_")
            bpy.ops.render.render(animation=True)
            mp4 = out / f"{stem}_turntable.mp4"
            if shutil.which("ffmpeg") or Path("/opt/homebrew/bin/ffmpeg").exists():
                ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
                subprocess.run([ff, "-y", "-loglevel", "error", "-framerate", "30", "-i", str(frames / "f_%04d.png"),
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(mp4)], check=True)
                shutil.rmtree(frames)
                made.append(mp4)
                print(f"RENDERED {mp4}")
            else:
                made.append(frames)

        elif shot == "glb":
            sc, objs, size = scene_for(a)
            p = out / f"{stem}.glb"
            bpy.ops.object.select_all(action="DESELECT")
            for o in objs:
                o.select_set(True)
            bpy.ops.export_scene.gltf(filepath=str(p), export_format="GLB", use_selection=True)
            made.append(p)
            print(f"RENDERED {p}")
        else:
            raise SystemExit(f"unknown shot {shot}")

    print("OUTPUTS " + " ".join(str(m) for m in made))


if __name__ == "__main__":
    main()
