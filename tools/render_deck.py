"""Optional art bake: blender -b -P tools/render_deck.py [-- --draft] (Blender 5.x).

The control deck's part, seen from above (orthographic, tilted 12 degrees, the Bugz deck camera): the pedal's cream
black knurled knob once (it is round: make_skin.py turns its white line in 2D). Written to tools/chassis/deck_knob.png (RGBA,
300 x 300, the part centred, its soft shadow included). The build never calls Blender. Same materials as render_pedal.py; all original.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
DRAFT = "--draft" in ARGS
OUT = TOOLS / "chassis"
RES = 300

# reuse render_pedal's helpers without building its scene: exec only the definitions we need
src = (TOOLS / "render_pedal.py").read_text(encoding="utf-8")
defs = src[src.index("def material("):src.index("CREAM = srgb")]
defs2 = src[src.index("def finish("):src.index("H = G.PED_H")]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
exec(defs)          # material, srgb
exec(defs2)         # finish, box, cyl, lathe, dome

scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 160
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
scene.render.resolution_x = scene.render.resolution_y = RES
scene.render.film_transparent = True
scene.render.image_settings.color_mode = "RGBA"
scene.world = bpy.data.worlds.new("Dim studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.17, 0.18, 0.20, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.30
scene.view_settings.view_transform = "Standard"

cream_knob = material("Cream knob", srgb((236, 230, 212)), 0.0, 0.30, 0.35, 0.08)

bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
catcher = bpy.context.object
catcher.is_shadow_catcher = True


def area(name, loc, power, color, size, height, aim=(0, 0, 0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.size = 4


area("Key", (-4.0, 3.0, 6), 420, (1.0, 0.95, 0.88), 4, 4)
area("Fill", (1.5, -5, 4), 110, (1.0, 0.96, 0.92), 4, 2)
area("Rim", (4, 2, 3), 90, (0.80, 0.88, 1.0), 3, 3)

TILT = math.radians(12)
bpy.ops.object.camera_add(location=(0, -math.sin(TILT) * 20, math.cos(TILT) * 20))
cam = bpy.context.object
cam.rotation_euler = (Vector((0, 0, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "ORTHO"
scene.camera = cam


def shot(name, objs, scale):
    cam.data.ortho_scale = scale
    scene.render.filepath = str(OUT / name)
    bpy.ops.render.render(write_still=True)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)


black = material("Black knob", (0.012, 0.012, 0.013), 0.0, 0.26, 0.5)


def fluted(name, x, y, z0, r, h, flutes, depth, mat, bevel=0.012):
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


def knob():
    """The pedal's knob: a fluted black skirt, a smooth black cap (render_pedal.py's numbers)."""
    R = 28 * G.UNIT
    a = fluted("Knob skirt", 0, 0, 0.0, R, 0.22, 24, 0.06, black)
    prof = [(0.0, R * 0.86, 0), (0.02, R * 0.88, 0), (0.05, R * 0.86, 0)] + dome(R * 0.84, 0.035, 0.05, 0, 8, 0.6)
    b = lathe("Knob cap", 0, 0, 0.22, prof, [black])
    return [a, b], R * 2 * 1.42


objs, sc = knob()
shot("deck_knob.png", objs, sc)
print("deck parts rendered")
