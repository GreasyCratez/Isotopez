"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --dry] (Blender 5.x),
after python tools/face_paint.py and python tools/desk_wood.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the plate, 1280 x 628, RGBA with
the pedal's own shadow), desk.png (--desk: the butcher-block desk alone under the same lights) and anchors.json (where every live part sits on the screen). All geometry, materials and lighting are original.
Positions are in inches (face_geom.py). Same route as Chirpz / Howlz / Junkz 0.2.0 (handbook pedal-3d-process.md).

The box: warning-yellow enamel under a clear coat, the print (face.png) on the top. Ten black knurled knobs with a
smooth cap (the white line is a live film strip in the skin), two glossy black display windows, small black square
push buttons, LED domes in dark bezels (unlit here: the skin lights them), three chrome footswitches, six jacks
standing out of the back wall.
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

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
DESK = "--desk" in ARGS          # the desk alone (desk.png)
DRY = "--dry" in ARGS            # print the framing, render nothing
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628


def arg(name, default):
    return float(next((a.split("=")[1] for a in ARGS if a.startswith("--%s=" % name)), default))


TILT = math.radians(arg("tilt", 20.0))
DIST = arg("dist", 26.95)         # the pedal at 95 %, wood round it (0.1.1)
LENS = arg("lens", 70.0)
SHX = arg("shx", 0.262)
SHY = arg("shy", 0.0)
KEY = arg("key", 1.0)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 220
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
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.render.film_transparent = not DESK
scene.world = bpy.data.worlds.new("Dim studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.17, 0.18, 0.20, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.30
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def material(name, color, metal=0.0, rough=0.4, coat=0.0, sss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.06
    if sss:
        p.inputs["Subsurface Weight"].default_value = sss
        p.inputs["Subsurface Radius"].default_value = (0.08, 0.06, 0.05)
    return m


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


CREAM = srgb((240, 224, 38))       # the enamel: the print's ground, exactly (the name stays from the template)
chrome = material("Chrome", (0.86, 0.85, 0.82), 1.0, 0.09)
nickel = material("Satin nickel", (0.62, 0.61, 0.58), 1.0, 0.30)
black = material("Black knob", (0.012, 0.012, 0.013), 0.0, 0.26, 0.5)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
cream_knob = material("Cream knob", srgb((236, 230, 212)), 0.0, 0.30, 0.35, 0.08)
white_cap = material("White cap", srgb((238, 238, 234)), 0.0, 0.28, 0.4, 0.05)
button_grey = material("Grey button", srgb((176, 180, 184)), 0.0, 0.28, 0.4, 0.15)
button_white = material("White button", srgb((232, 232, 228)), 0.0, 0.26, 0.5, 0.1)
glass = material("Display glass", (0.004, 0.006, 0.008), 0.0, 0.05, 1.0)
bezel_mat = material("Bezel", (0.02, 0.025, 0.035), 0.0, 0.45)
satin = material("Satin cap", (0.80, 0.79, 0.76), 1.0, 0.24)
LEDCOL = {"red": (120, 20, 16), "white": (176, 174, 160)}
led_mats = {k: material("LED " + k, srgb(v), 0.0, 0.10, 0.9, 0.2) for k, v in LEDCOL.items()}

# the enamel: the painted face on the top, plain navy on the walls, one clear coat over both
enamel = material("Yellow enamel", CREAM, 0.0, 0.34, 0.85)
nt = enamel.node_tree
bsdf = nt.nodes["Principled BSDF"]
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (0.5, 0.5, 0)
mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(OUT / "face.png"))
tex.extension = "EXTEND"
tex.interpolation = "Cubic"
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
rng_ = nt.nodes.new("ShaderNodeMapRange")
rng_.inputs["From Min"].default_value = 0.55
rng_.inputs["From Max"].default_value = 0.90
mixn = nt.nodes.new("ShaderNodeMix")
mixn.data_type = "RGBA"
mixn.inputs["A"].default_value = (*CREAM, 1)
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
nt.links.new(sep.outputs["Z"], rng_.inputs["Value"])
nt.links.new(rng_.outputs["Result"], mixn.inputs["Factor"])
nt.links.new(tex.outputs["Color"], mixn.inputs["B"])
nt.links.new(mixn.outputs["Result"], bsdf.inputs["Base Color"])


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


def lathe(name, x, y, z0, profile, mats, seg=160):
    """A turned part from a profile [(z, r, material index)], closed with a point on the axis at the top."""
    bm = bmesh.new()
    loops = []
    for z, r, _ in profile:
        loops.append([bm.verts.new((r * math.cos(i * math.tau / seg), r * math.sin(i * math.tau / seg), z)) for i in range(seg)])
    for k, (la, lb) in enumerate(zip(loops, loops[1:])):
        for i in range(seg):
            j = (i + 1) % seg
            f = bm.faces.new((la[i], la[j], lb[j], lb[i]))
            f.material_index = profile[k + 1][2]
    top = bm.verts.new((0, 0, profile[-1][0] + 0.002))
    for i in range(seg):
        f = bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], top))
        f.material_index = profile[-1][2]
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    for m in mats:
        me.materials.append(m)
    return o


def dome(R, h, z0=0.0, mat=0, n=10, flat=0.0):
    """A domed top as profile points: from radius R at z0 up to the centre at z0 + h."""
    pts = []
    for i in range(1, n + 1):
        t = i / n
        a = t * math.pi / 2
        pts.append((z0 + h * math.sin(a) ** (1.0 - flat * 0.5), R * math.cos(a), mat))
    return pts



H = G.PED_H
# the desk: an oiled butcher-block top (tools/desk_wood.py draws the colour and the relief, 192 px per inch).
# Under the pedal it is the shadow catcher, so the plate carries the pedal's real shadow and the wood's warm bounce;
# with --desk it is rendered by itself, as the page background.
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, 3.5
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(OUT / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(OUT / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")       # pores and seams stay matt, the sanded wood takes the oil
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK
box("Die-cast box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), enamel, 0.13, 12)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.03, G.PED_L - 0.03, 0.05), rubber, 0.01)

# the displays: glossy black glass slabs in their windows, a little proud of the panel
GLASS_Z = H + 0.034
for nm, (u0, v0, u1, v1) in (("Wavetable", G.DISPLAY), ("Count", G.DISPLAY2)):
    dx0, dy0 = G.model_xy(u0, v0)
    dx1, dy1 = G.model_xy(u1, v1)
    box("Display glass " + nm, ((dx0 + dx1) / 2, (dy0 + dy1) / 2, H + 0.017), (dx1 - dx0, dy0 - dy1, 0.034), glass, 0.008, 3)


def fluted(name, x, y, z0, r, h, flutes, depth, mat, bevel=0.012):
    """A knurled knob: a prism whose rim waves in and out `flutes` times."""
    bm = bmesh.new()
    seg = flutes * 4
    ring0, ring1 = [], []
    for i in range(seg):
        a = i * math.tau / seg
        rr = r * (1.0 - depth * (0.5 + 0.5 * math.cos(flutes * a)))
        ring0.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), 0)))
        ring1.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), h)))
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
    bm.faces.new(list(reversed(ring0)))
    bm.faces.new(ring1)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = len(f.vertices) == 4
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    return finish(o, name, mat, bevel, 3)


anchors = {}


def anchor(name, x, y, top, cr):
    anchors[name] = dict(c=(x, y, top), ex=(x + cr, y, top), ey=(x, y + cr, top), ez=(x, y, top - cr))


# ---- ten black knurled knobs: a fluted skirt, a smooth slightly domed cap ----
for name, (u, v, rad) in G.KNOBS.items():
    x, y = G.model_xy(u, v)
    R = rad * G.UNIT
    cyl("Pot nut", (x, y, H + 0.012), R * 0.8, 0.024, nickel, bevel=0.004, n=6)
    fluted("Knob skirt " + name, x, y, H + 0.024, R, 0.22, 24, 0.06, black)
    prof = [(0.0, R * 0.86, 0), (0.02, R * 0.88, 0), (0.05, R * 0.86, 0)] + dome(R * 0.84, 0.035, 0.05, 0, 8, 0.6)
    lathe("Knob cap " + name, x, y, H + 0.024 + 0.22, prof, [black])
    anchor(name, x, y, H + 0.024 + 0.22 + 0.05 + 0.03, R * 0.84)

# ---- LEDs (coloured domes in a dark bezel); the skin lights them ----
LEDPOS = {}


def led(name, u, v, r, mat):
    x, y = G.model_xy(u, v)
    rr = r * G.UNIT
    cyl("Bezel " + name, (x, y, H + 0.006), rr * 1.32, 0.012, bezel_mat, bevel=0.003, n=48)
    lathe("LED " + name, x, y, H + 0.010, [(0.0, rr, 0), (0.025, rr, 0)] + dome(rr, rr * 0.75, 0.025, 0, 8), [mat], 64)
    LEDPOS[name] = (x, y, rr)


for name, (u, v, col) in G.LEDS.items():
    led(name, u, v, G.led_radius(name), led_mats[col])

# ---- small black square push buttons ----
BTNPOS = {}
for k, (u, v) in G.BUTTONS.items():
    x, y = G.model_xy(u, v)
    rr = G.BTN_R * G.UNIT
    box("Button collar " + k, (x, y, H + 0.008), (rr * 2.3, rr * 2.3, 0.016), bezel_mat, 0.004)
    box("Button " + k, (x, y, H + 0.05), (rr * 1.9, rr * 1.9, 0.09), rubber, 0.022, 4)
    BTNPOS[k] = (x, y, rr, H + 0.095)

# ---- footswitches: washer, hex nut, threaded bushing, a satin plunger ----
FSX = {}
for name, (u, v) in G.FS.items():
    fx, fy = G.model_xy(u, v)
    FSX[name] = (fx, fy)
    cyl("Switch washer", (fx, fy, H + 0.010), 0.31, 0.020, nickel, bevel=0.004)
    o = cyl("Switch nut", (fx, fy, H + 0.058), 0.285, 0.076, chrome, bevel=0.013, n=6)
    o.rotation_euler = (0, 0, math.radians(21 + G.FS_ROT[name]))
    cyl("Switch bushing", (fx, fy, H + 0.14), 0.215, 0.11, chrome, bevel=0.012)
    cyl("Switch plunger", (fx, fy, H + 0.27), 0.172, 0.20, satin, bevel=0.040)

# ---- six jacks stand out of the back wall: four 1/4" (black nuts), the DC socket and MIDI (smaller) ----
by_ = G.PED_L / 2
for frac, big in G.JACKS:
    jx = (frac - 0.5) * G.PED_W
    rot = (-math.pi / 2, 0, 0)
    s_ = 1.0 if big else 0.8
    cyl("Jack washer", (jx, by_ + 0.008, 0.95), 0.255 * s_, 0.016, rubber, rot, bevel=0.004)
    cyl("Jack nut", (jx, by_ + 0.045, 0.95), 0.235 * s_, 0.060, rubber if big else nickel, rot, bevel=0.012, n=6)
    cyl("Jack sleeve", (jx, by_ + 0.115, 0.95), 0.150 * s_, 0.085, nickel, rot, bevel=0.012)
    cyl("Jack bore", (jx, by_ + 0.160, 0.95), 0.100 * s_, 0.004, rubber, rot, bevel=0)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-7.5, 3.0, 11), 1900 * KEY, (1.0, 0.95, 0.88), 8, 6)
area("Front fill", (1.5, -10, 6.5), 520 * KEY, (1.0, 0.96, 0.92), 9, 3)
area("Right edge", (9, 1, 5.5), 600 * KEY, (0.80, 0.88, 1.0), 4, 6)
area("Back strip", (0, 10, 6.5), 600 * KEY, (1.0, 0.86, 0.70), 10, 1.2)

# camera: in front of and above the pedal, the pedal framed on the left of the screen
target = Vector((0, -0.02, H * 0.55))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = LENS
cam.data.shift_x = SHX
cam.data.shift_y = SHY
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]




layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors.items()}}
layout["leds"] = {}
for name, (lx, ly, rr) in LEDPOS.items():
    z = H + 0.03
    layout["leds"][name] = dict(c=pixel((lx, ly, z)), ex=pixel((lx + rr, ly, z)), ey=pixel((lx, ly + rr, z)))
layout["buttons"] = {}
for name, (bx, by_, rr, z) in BTNPOS.items():
    zc = z - rr * 0.25
    layout["buttons"][name] = dict(c=pixel((bx, by_, zc)), ex=pixel((bx + rr, by_, zc)), ey=pixel((bx, by_ + rr, zc)))
layout["footswitch"] = {}
for name, (fx, fy) in FSX.items():
    layout["footswitch"][name] = dict(c=pixel((fx, fy, H + 0.23)), top=pixel((fx, fy + 0.31, H + 0.37)), bottom=pixel((fx, fy - 0.32, H)),
                                      left=pixel((fx - 0.35, fy, H + 0.1)), right=pixel((fx + 0.35, fy, H + 0.1)))


def quad(u0, v0, w, h, z):
    return [pixel((*G.model_xy(u, v), z)) for u, v in ((u0, v0), (u0 + w, v0), (u0 + w, v0 + h), (u0, v0 + h))]


layout["digits"] = [quad(u0, v0, w, h, GLASS_Z + 0.002) for u0, v0, w, h in G.DIGITS + [G.DIGIT2]]      # tl tr br bl
ru, rv, rr_ = G.RAD_C[0], G.RAD_C[1], G.RAD_R
layout["rad"] = quad(ru - rr_ - 6, rv - rr_ - 6, 2 * rr_ + 12, 2 * rr_ + 12, H + 0.002)
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
print("BOX", layout["box"])
if DRY:
    sys.exit(0)
if DESK:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
    scene.render.filepath = str(OUT / ("desk_draft.png" if DRAFT else "desk.png"))
    bpy.ops.render.render(write_still=True)
    sys.exit(0)
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
scene.render.filepath = str(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
bpy.ops.render.render(write_still=True)
