"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --page pedal|hidden|all] (Blender 5.x),
after python tools/face_paint.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: plate_<page>.png (the colour plate,
1280 x 628: a warm wooden table with the pedal and its deck standing on it), anchors_<page>.json (where every live
control sits on the screen) and the toggle patches (tog_<key>_<k>.png: each mini toggle in each position). All
geometry, materials and lighting are original; the wood is procedural. Positions are in inches (face_geom.py).
Route of Junkz / Howlz 0.2.0 (handbook references/pedal-3d-process.md), with a table instead of a dark floor.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

DRAFT = "--draft" in sys.argv
PAGE_ARG = "all"
if "--page" in sys.argv:
    PAGE_ARG = sys.argv[sys.argv.index("--page") + 1]
PAGES = ["pedal", "hidden"] if PAGE_ARG == "all" else [PAGE_ARG]
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = G.PAGE_W, G.PAGE_H
U = G.UNIT


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24 if DRAFT else 260
    scene.cycles.use_denoising = True
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
        try:
            prefs.compute_device_type = backend
            prefs.refresh_devices()
            if any(dev.type == backend for dev in prefs.devices):
                for dev in prefs.devices:
                    dev.use = dev.type == backend
                scene.cycles.device = "GPU"
                break
        except (TypeError, RuntimeError):
            continue
    scene.render.resolution_x, scene.render.resolution_y = SW, SH
    scene.render.resolution_percentage = 100
    scene.render.image_settings.color_mode = "RGB"
    scene.world = bpy.data.worlds.new("Room")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.20, 0.17, 0.14, 1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.14
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    return scene


def ms(node, name):
    """The enabled input socket called `name` (a Mix node carries one per data type)."""
    for sk in node.inputs:
        if sk.name == name and sk.enabled:
            return sk
    raise KeyError(name)


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
    return m


def enamel_material(name, image, w_in, l_in, ground):
    """Gloss enamel: the print projected straight down on the top (Object coordinates), plain ground on bevel and walls."""
    m = material(name, srgb(ground), 0.0, 0.26, 0.75)
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / w_in, 1.0 / l_in, 1)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(OUT / image))
    tex.extension = "EXTEND"
    tex.interpolation = "Cubic"
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    top = nt.nodes.new("ShaderNodeMapRange")
    top.inputs["From Min"].default_value = 0.55
    top.inputs["From Max"].default_value = 0.90
    mixc = nt.nodes.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    ms(mixc, "A").default_value = (*srgb(ground), 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    nt.links.new(top.outputs["Result"], ms(mixc, "Factor"))
    nt.links.new(tex.outputs["Color"], ms(mixc, "B"))
    nt.links.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
    # a faint orange-peel in the paint
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.035
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 260
    noise.inputs["Detail"].default_value = 1
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def wood_material():
    """The planked oak tabletop from make_wood.py (colour + a bump from its brightness), satin finish."""
    m = bpy.data.materials.new("Oak table")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / 18.0, 1.0 / 10.0, 1)
    col = nt.nodes.new("ShaderNodeTexImage")
    col.image = bpy.data.images.load(str(OUT / "wood.png"))
    col.interpolation = "Cubic"
    col.extension = "EXTEND"
    hgt = nt.nodes.new("ShaderNodeTexImage")
    hgt.image = bpy.data.images.load(str(OUT / "wood_bump.png"))
    hgt.image.colorspace_settings.name = "Non-Color"
    hgt.interpolation = "Cubic"
    hgt.extension = "EXTEND"
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.30
    bump.inputs["Distance"].default_value = 0.01
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], col.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], hgt.inputs["Vector"])
    nt.links.new(col.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(hgt.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.50
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    return m


def build(scene, page):
    chrome = material("Chrome", (0.86, 0.86, 0.86), 1.0, 0.08)
    nickel = material("Satin nickel", (0.62, 0.62, 0.61), 1.0, 0.30)
    satin = material("Brushed button", (0.70, 0.69, 0.66), 1.0, 0.24)
    nylon = material("White nylon", srgb((214, 218, 210)), 0.0, 0.45, 0.15)
    rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
    amber_lens = material("Amber lens", srgb((88, 44, 8)), 0.0, 0.10, 0.9)
    red_lens = material("Red lens", srgb((84, 12, 10)), 0.0, 0.10, 0.9)
    knobmat = {n: material("Knob " + n, srgb(c), 0.0, 0.30, 0.55) for n, c in G.KNOB_RGB.items()}
    anchors = {"panels": {}, "knobs": {}, "toggles": {}}

    def finish(obj, name, mat, bevel=0.0, segments=4):
        obj.name = name
        obj.data.materials.append(mat)
        if bevel:
            mod = obj.modifiers.new("Rolled edge", "BEVEL")
            mod.width = bevel
            mod.segments = segments
            normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
            normal.keep_sharp = True
        return obj

    def box(name, loc, dims, mat, bevel=0.035, segments=4):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
        o = bpy.context.object
        o.dimensions = dims
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        return finish(o, name, mat, bevel, segments)

    def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
        bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
        o = bpy.context.object
        for f in o.data.polygons:
            f.use_smooth = len(f.vertices) == 4
        return finish(o, name, mat, bevel)

    def lathe(name, x, y, z0, profile, mat, knurl=0, depth=0.0, seg=240):
        bm = bmesh.new()
        loops = []
        for zf, rf, kw in profile:
            loop = []
            for i in range(seg):
                a = i * math.tau / seg
                rib = 1.0 - depth * kw * (0.5 - 0.5 * math.cos(knurl * a)) if knurl else 1.0
                r = rf * rib
                loop.append(bm.verts.new((r * math.cos(a), r * math.sin(a), zf)))
            loops.append(loop)
        for la, lb in zip(loops, loops[1:]):
            for i in range(seg):
                j = (i + 1) % seg
                bm.faces.new((la[i], la[j], lb[j], lb[i]))
        cap = bm.verts.new((0, 0, profile[-1][0]))
        for i in range(seg):
            bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], cap))
        bm.faces.new(list(reversed(loops[0])))
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for f in me.polygons:
            f.use_smooth = True
        o = bpy.data.objects.new(name, me)
        o.location = (x, y, z0)
        scene.collection.objects.link(o)
        me.materials.append(mat)
        return o

    # ---- the table
    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
    table = bpy.context.object
    table.name = "Table"
    table.data.materials.append(wood_material())

    # ---- panels
    objs = {}
    for pname in G.PAGES[page]:
        p = G.PANELS[pname]
        cx, cy = G.panel_model(pname, p["w"] / 2.0, p["h"] / 2.0)
        w_in, l_in = p["w"] * U, p["h"] * U
        ground = G.MINT_SIDE if pname == "deck" else G.MINT
        mat = enamel_material("Enamel " + pname, "face_%s.png" % pname, w_in, l_in, ground)
        bev = 0.11 if pname != "deck" else 0.085
        o = box("Panel " + pname, (cx, cy, p["hgt"] / 2.0), (w_in, l_in, p["hgt"]), mat, bev, 10)
        objs[pname] = o
        # the lid's under-lip on the table: a slim dark base plate so the box does not seem to float
        box("Base " + pname, (cx, cy, 0.012), (w_in - 0.04, l_in - 0.04, 0.03), rubber, 0.01)
        anchors["panels"][pname] = {"hgt": p["hgt"]}

    def mxy(pname, u, v):
        return G.panel_model(pname, u, v)

    # ---- knobs: Davies-style fluted caps, one colour each
    def fluted(name, pname, u, v, colour):
        x, y = mxy(pname, u, v)
        z0 = G.PANELS[pname]["hgt"]
        R = G.KNOB_R * U
        h = G.KNOB_H
        cyl("Knob washer", (x, y, z0 + 0.008), R * 1.07, 0.016, rubber, bevel=0.004)
        prof = [(0.0, 0.98 * R, 1.0), (0.03 * h, R, 1.0), (0.70 * h, 0.99 * R, 1.0), (0.80 * h, 0.97 * R, 0.85),
                (0.90 * h, 0.93 * R, 0.35), (0.96 * h, 0.88 * R, 0.10), (h, 0.81 * R, 0.0), (h, 0.0001, 0.0)]
        lathe("Knob " + name, x, y, z0 + 0.016, prof, knobmat[colour], knurl=10, depth=0.075)
        zt = z0 + 0.016 + h
        rr = 0.80 * R
        anchors["knobs"][name] = dict(c=(x, y, zt), ex=(x + rr, y, zt), ey=(x, y + rr, zt), ez=(x, y, zt - h))

    for name, (pname, u, v, colour) in G.KNOBS.items():
        if pname in G.PAGES[page]:
            fluted(name, pname, u, v, colour)
    if page == "hidden":
        for c, names in enumerate(G.HID_KNOBS):
            for r, name in enumerate(names):
                fluted(name, "hidden", G.HID_COLU[c], G.HID_ROWV[r], G.KNOB_ORDER[r])

    # ---- toggles' nuts and bushings (bats are rendered per position below)
    togs = {}
    if page == "pedal":
        for key, (pname, u, v, n) in G.TOGGLES.items():
            tx, ty = mxy(pname, u, v)
            z0 = G.PANELS[pname]["hgt"]
            togs[key] = (tx, ty, z0, n)
            cyl("Toggle washer", (tx, ty, z0 + 0.008), 0.15, 0.016, rubber, bevel=0.004)
            cyl("Toggle nut", (tx, ty, z0 + 0.034), 0.118, 0.040, chrome, bevel=0.008, n=6)
            cyl("Toggle bushing", (tx, ty, z0 + 0.082), 0.074, 0.060, chrome, bevel=0.010)
            cyl("Toggle well", (tx, ty, z0 + 0.113), 0.046, 0.006, rubber, bevel=0)

    # ---- lamps: a nickel bezel round a dark glossy lens
    lamps = {}

    def lamp(name, pname, u, v, lens, r_bezel, r_lens):
        x, y = mxy(pname, u, v)
        z0 = G.PANELS[pname]["hgt"]
        prof = [(0.0, r_bezel, 0), (0.02, r_bezel, 0), (0.05, r_bezel * 0.94, 0), (0.06, r_lens * 1.04, 0), (0.04, r_lens * 1.0, 0)]
        lathe(name + " bezel", x, y, z0, prof, nickel)
        # the lens: a low dome
        dome = [(0.0, r_lens, 0), (0.025, r_lens * 0.98, 0), (0.055, r_lens * 0.86, 0), (0.075, r_lens * 0.64, 0),
                (0.088, r_lens * 0.34, 0), (0.092, 0.0001, 0)]
        lathe(name + " lens", x, y, z0 + 0.03, dome, lens)
        lamps[name] = dict(c=(x, y, z0 + 0.10), ex=(x + r_lens, y, z0 + 0.10))

    if page == "pedal":
        lamp("engage", G.LAMP[0], G.LAMP[1], G.LAMP[2], amber_lens, 0.19, 0.133)
        lamp("rec", G.REC[0], G.REC[1], G.REC[2], red_lens, 0.215, 0.152)

    # ---- footswitches
    feet = {}
    if page == "pedal":
        for name, (pname, u, v) in G.FEET.items():
            fx, fy = mxy(pname, u, v)
            z0 = G.PANELS[pname]["hgt"]
            cyl("Foot washer", (fx, fy, z0 + 0.010), 0.38, 0.020, nylon, bevel=0.004)
            o = cyl("Foot nut", (fx, fy, z0 + 0.062), 0.355, 0.084, chrome, bevel=0.015, n=6)
            o.rotation_euler = (0, 0, math.radians(21 if name == "Engage" else 0))
            cyl("Foot bushing", (fx, fy, z0 + 0.15), 0.265, 0.12, chrome, bevel=0.013)
            cyl("Foot plunger", (fx, fy, z0 + 0.29), 0.215, 0.22, satin, bevel=0.044)
            feet[name] = (fx, fy, z0)

    # ---- jacks on the right wall
    for pname in G.PAGES[page]:
        if pname == "deck":
            continue
        p = G.PANELS[pname]
        for jv in G.JACK_V:
            jx, jy = mxy(pname, p["w"], jv)
            rot = (0, math.pi / 2, 0)
            cyl("Jack washer", (jx + 0.008, jy, G.JACK_Z), 0.255, 0.016, rubber, rot, bevel=0.004)
            cyl("Jack nut", (jx + 0.045, jy, G.JACK_Z), 0.225, 0.055, nickel, rot, bevel=0.012, n=6)
            cyl("Jack sleeve", (jx + 0.105, jy, G.JACK_Z), 0.160, 0.075, nickel, rot, bevel=0.012)
            cyl("Jack bore", (jx + 0.144, jy, G.JACK_Z), 0.105, 0.004, rubber, rot, bevel=0)

    # ---- lights
    def area(name, loc, power, color, size, height, aim=(0, 0, 0.5)):
        bpy.ops.object.light_add(type="AREA", location=loc)
        ob = bpy.context.object
        ob.name = name
        ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
        ob.data.energy = power
        ob.data.color = color
        ob.data.shape = "RECTANGLE"
        ob.data.size = size
        ob.data.size_y = height

    area("Window key", (-12.0, 4.5, 9.0), 4400, (1.0, 0.91, 0.78), 6.0, 5.0)
    area("Front fill", (1.5, -11, 8), 520, (1.0, 0.96, 0.92), 12, 4)
    area("Right bounce", (11, 0.5, 6), 380, (1.0, 0.86, 0.72), 5, 7)
    area("Overhead reflector", (0, 4.5, 20.0), 420, (1.0, 0.98, 0.95), 16, 10, aim=(0, 0, 0))
    area("Back rim", (1, 11, 7), 500, (1.0, 0.9, 0.78), 12, 1.6)

    # ---- camera: in front of and above the table, looking at the page's centre, perspective so the walls show
    TILT = math.radians(14)
    DIST = 20.9
    target = Vector((0, 0.0, 0.9))
    bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
    cam = bpy.context.object
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "PERSP"
    cam.data.lens = 70
    scene.camera = cam
    bpy.context.view_layer.update()

    def pixel(pos):
        v = world_to_camera_view(scene, cam, Vector(pos))
        return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]

    for n, d in anchors["knobs"].items():
        anchors["knobs"][n] = {k: pixel(p) for k, p in d.items()}
    for pname in G.PAGES[page]:
        p = G.PANELS[pname]
        z = p["hgt"]
        corners = [mxy(pname, 0, 0), mxy(pname, p["w"], 0), mxy(pname, p["w"], p["h"]), mxy(pname, 0, p["h"])]
        anchors["panels"][pname]["top"] = [pixel((x, y, z)) for x, y in corners]
        anchors["panels"][pname]["foot"] = [pixel((x, y, 0.0)) for x, y in corners]
    anchors["lamps"] = {}
    for name, d in lamps.items():
        c, ex = pixel(d["c"]), pixel(d["ex"])
        anchors["lamps"][name] = dict(c=c, r=round(abs(ex[0] - c[0]), 2))
    anchors["feet"] = {}
    for name, (fx, fy, z0) in feet.items():
        anchors["feet"][name] = dict(c=pixel((fx, fy, z0 + 0.25)), r=round(abs(pixel((fx + 0.355, fy, z0 + 0.1))[0] - pixel((fx, fy, z0 + 0.1))[0]), 2))
    PATCH = (44, 84)
    for key, (tx, ty, z0, n) in togs.items():
        c = pixel((tx, ty, z0 + 0.16))
        gx, gy = round(c[0]), round(c[1])
        anchors["toggles"][key] = dict(c=c, n=n, patch=[gx - PATCH[0] // 2, gy - PATCH[1] // 2 - 6, PATCH[0], PATCH[1]])
    (OUT / ("anchors_%s.json" % page)).write_text(json.dumps(anchors, indent=1) + "\n")
    return cam, anchors, togs, (box, cyl)


def bat(cyl, chrome, tx, ty, z0, ang):
    """The toggle's bat, leaning toward the back of the pedal (ang > 0) or toward the player (ang < 0)."""
    pivot = Vector((tx, ty, z0 + 0.094))
    d = Vector((0, math.sin(ang), math.cos(ang)))
    rot = (-ang, 0, 0)
    a = cyl("Toggle bat", pivot + 0.14 * d, 0.032, 0.28, chrome, rot, 0.028, 48)
    b = cyl("Toggle bat root", pivot + 0.01 * d, 0.046, 0.05, chrome, rot, 0.018, 48)
    return a, b


def render_page(page):
    scene = setup_scene()
    cam, anchors, togs, (box, cyl) = build(scene, page)
    out = OUT / (("plate_%s_draft.png" if DRAFT else "plate_%s.png") % page)
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    if DRAFT or not togs:
        return
    chrome = bpy.data.materials["Chrome"]
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    for key, (tx, ty, z0, n) in togs.items():
        x0, y0, pw, ph = anchors["toggles"][key]["patch"]
        scene.render.border_min_x = (x0 + 0.01) / SW
        scene.render.border_max_x = (x0 + pw + 0.01) / SW
        scene.render.border_min_y = (SH - y0 - ph + 0.01) / SH
        scene.render.border_max_y = (SH - y0 + 0.01) / SH
        for k in range(n):
            ang = -0.45 + 0.90 * k / (n - 1)
            objs = bat(cyl, chrome, tx, ty, z0, ang)
            scene.render.filepath = str(OUT / ("tog_%s_%d.png" % (key.lower(), k)))
            bpy.ops.render.render(write_still=True)
            for o in objs:
                bpy.data.objects.remove(o, do_unlink=True)


# one page per Blender process is the safest (the scene is rebuilt from scratch each time); with "all" run twice
if len(PAGES) == 1:
    render_page(PAGES[0])
else:
    import subprocess
    for pg in PAGES:
        subprocess.check_call([bpy.app.binary_path, "-b", "-P", str(Path(__file__)), "--", "--page", pg] + (["--draft"] if DRAFT else []))
