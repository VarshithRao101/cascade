"""CASCADE poster hero: glass steps with gold light cascading down.

Run: blender -b --factory-startup -P scene.py -- OUT.exr WIDTH HEIGHT SAMPLES
Renders linear EXR; post.py adds bloom + tonemap.
"""
import bpy, bmesh, math, random, sys
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "hero.exr"
W = int(argv[1]) if len(argv) > 1 else 600
H = int(argv[2]) if len(argv) > 2 else 900
SPP = int(argv[3]) if len(argv) > 3 else 64

random.seed(7)
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

# ---------- render settings ----------
sc.render.engine = "CYCLES"
pr = bpy.context.preferences.addons["cycles"].preferences
pr.compute_device_type = "OPTIX"
pr.get_devices()
for d in pr.devices:
    d.use = d.type == "OPTIX"
sc.cycles.device = "GPU"
sc.cycles.samples = SPP
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.008
sc.cycles.use_denoising = True
sc.cycles.denoiser = "OPENIMAGEDENOISE"
sc.cycles.max_bounces = 16
sc.cycles.transmission_bounces = 16
sc.cycles.glossy_bounces = 8
sc.cycles.sample_clamp_indirect = 12
sc.cycles.blur_glossy = 0.5
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = "OPEN_EXR"
sc.render.image_settings.color_depth = "32"
sc.render.filepath = OUT
sc.view_settings.view_transform = "Standard"

world = bpy.data.worlds.new("W")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0
sc.world = world


def P(mat, name):
    return mat.node_tree.nodes["Principled BSDF"].inputs[name]


# ---------- materials ----------
glass = bpy.data.materials.new("Glass"); glass.use_nodes = True
P(glass, "Base Color").default_value = (0.55, 0.52, 0.48, 1)
P(glass, "Transmission Weight").default_value = 1.0
P(glass, "Roughness").default_value = 0.06
P(glass, "IOR").default_value = 1.5

floor_m = bpy.data.materials.new("Floor"); floor_m.use_nodes = True
nt = floor_m.node_tree
P(floor_m, "Base Color").default_value = (0.006, 0.006, 0.007, 1)
noise = nt.nodes.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 3.0
ramp = nt.nodes.new("ShaderNodeMapRange")
ramp.inputs["To Min"].default_value = 0.10; ramp.inputs["To Max"].default_value = 0.22
nt.links.new(noise.outputs["Fac"], ramp.inputs["Value"])
nt.links.new(ramp.outputs["Result"], P(floor_m, "Roughness"))

# gold emission, brightness varies per strand and fades in from the far left
gold = bpy.data.materials.new("Gold"); gold.use_nodes = True
g = gold.node_tree; g.nodes.clear()
out = g.nodes.new("ShaderNodeOutputMaterial")
em = g.nodes.new("ShaderNodeEmission")
em.inputs["Color"].default_value = (1.0, 0.56, 0.10, 1)
info = g.nodes.new("ShaderNodeObjectInfo")
mr = g.nodes.new("ShaderNodeMapRange")
mr.inputs["To Min"].default_value = 2.5; mr.inputs["To Max"].default_value = 14
g.links.new(info.outputs["Random"], mr.inputs["Value"])
geo = g.nodes.new("ShaderNodeNewGeometry")
sep = g.nodes.new("ShaderNodeSeparateXYZ")
g.links.new(geo.outputs["Position"], sep.inputs[0])
fade = g.nodes.new("ShaderNodeMapRange"); fade.interpolation_type = "SMOOTHSTEP"
fade.inputs["From Min"].default_value = -9; fade.inputs["From Max"].default_value = -3.5
g.links.new(sep.outputs["X"], fade.inputs["Value"])
mul = g.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
g.links.new(mr.outputs["Result"], mul.inputs[0]); g.links.new(fade.outputs["Result"], mul.inputs[1])
g.links.new(mul.outputs[0], em.inputs["Strength"])
g.links.new(em.outputs[0], out.inputs["Surface"])

spark = bpy.data.materials.new("Spark"); spark.use_nodes = True
s = spark.node_tree; s.nodes.clear()
so = s.nodes.new("ShaderNodeOutputMaterial"); se = s.nodes.new("ShaderNodeEmission")
se.inputs["Color"].default_value = (1.0, 0.66, 0.2, 1); se.inputs["Strength"].default_value = 12
s.links.new(se.outputs[0], so.inputs["Surface"])

# glowing landing pad: concentric rounded rings, brightest at the centre
pad_m = bpy.data.materials.new("Pad"); pad_m.use_nodes = True
p = pad_m.node_tree; p.nodes.clear()
po = p.nodes.new("ShaderNodeOutputMaterial")
mix = p.nodes.new("ShaderNodeMixShader")
pe = p.nodes.new("ShaderNodeEmission"); pe.inputs["Color"].default_value = (1.0, 0.6, 0.12, 1)
pg = p.nodes.new("ShaderNodeBsdfPrincipled")
pg.inputs["Base Color"].default_value = (0.4, 0.3, 0.1, 1); pg.inputs["Roughness"].default_value = 0.15
tc = p.nodes.new("ShaderNodeTexCoord")
sepp = p.nodes.new("ShaderNodeSeparateXYZ")
p.links.new(tc.outputs["Generated"], sepp.inputs[0])
# chebyshev-ish distance from centre in generated coords
def node_math(op, a, b=None, val=None):
    n = p.nodes.new("ShaderNodeMath"); n.operation = op
    p.links.new(a, n.inputs[0])
    if b is not None: p.links.new(b, n.inputs[1])
    if val is not None: n.inputs[1].default_value = val
    return n.outputs[0]
dx = node_math("ABSOLUTE", node_math("SUBTRACT", sepp.outputs["X"], val=0.5))
dy = node_math("ABSOLUTE", node_math("SUBTRACT", sepp.outputs["Y"], val=0.5))
d = node_math("MAXIMUM", dx, dy)
rings = node_math("FRACT", node_math("MULTIPLY", d, val=14.0))
line = node_math("LESS_THAN", node_math("ABSOLUTE", node_math("SUBTRACT", rings, val=0.5)), val=0.07)
core = node_math("POWER", node_math("SUBTRACT", node_math("MULTIPLY", d, val=-2.0), val=-1.0), val=2.2)  # (1-2d)^2.2
strength = node_math("MULTIPLY", node_math("ADD", node_math("MULTIPLY", line, val=1.6), node_math("MULTIPLY", core, val=0.35)), core)
strength = node_math("MULTIPLY", strength, val=6.0)
p.links.new(strength, pe.inputs["Strength"])
mix.inputs[0].default_value = 0.85
p.links.new(pg.outputs[0], mix.inputs[1]); p.links.new(pe.outputs[0], mix.inputs[2])
p.links.new(mix.outputs[0], po.inputs["Surface"])


# ---------- geometry ----------
def box(name, x0, x1, y0, y1, z0, z1, mat, bevel=0.012):
    bpy.ops.mesh.primitive_cube_add()
    o = bpy.context.object; o.name = name
    o.scale = ((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2)
    o.location = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    bpy.ops.object.transform_apply(scale=True)
    m = o.modifiers.new("b", "BEVEL"); m.width = bevel; m.segments = 3
    o.data.materials.append(mat)
    return o

T = 0.11          # plate thickness
D = 2.8           # plate depth (y)
RUN, DROP, L = 2.35, 1.25, 4.1
levels = []       # (x_start, x_edge, z_top, y_centre)
z_top = 0.06 + 4 * DROP
for i in range(4):
    x0 = -12.0 if i == 0 else (i - 1) * RUN - 1.6
    x1 = (i - 1) * RUN - 1.6 + L if i else -1.6 + L - RUN
    yc = -0.25 * i
    levels.append((x0, x1, z_top, yc))
    box(f"Step{i}", x0, x1, yc - D / 2, yc + D / 2, z_top - T, z_top, glass)
    z_top -= DROP
# pad on the floor
pad_x0 = levels[-1][1] - 1.6
pad_yc = -0.4
pad = box("Pad", pad_x0, pad_x0 + 3.4, pad_yc - 1.7, pad_yc + 1.7, 0.0, 0.06, pad_m, bevel=0.01)
pad_x1, pad_top = pad_x0 + 3.4, 0.06
levels.append((pad_x0, pad_x1, pad_top, pad_yc))

bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, 0))
bpy.context.object.data.materials.append(floor_m)


# ---------- light strands ----------
def centre(x):
    return 0.22 * math.sin(0.55 * x + 0.6) - 0.08 * x * 0.25

def width(x, final_x):
    w = 0.95 + 0.12 * math.sin(0.9 * x)
    if x > final_x:                       # fan out on the pad
        w += 1.1 * (x - final_x)
    return w

N = 34
G = 9.8
strand_objs = []
for k in range(N):
    u = (k + random.uniform(-0.3, 0.3)) / (N - 1) - 0.5
    ph = random.uniform(0, 6.28)
    r = random.choice([0.0045, 0.006, 0.006, 0.008, 0.011])
    pts = []
    def add(x, z):
        y = centre(x) + width(x, levels[-1][0] + 1.0) * u + 0.025 * math.sin(2.3 * x + ph)
        # shift with level y-centre so the bundle stays on the plates
        pts.append(Vector((x, y, z)))
    x = -14.0
    end_x = pad_x0 + 2.2 + random.uniform(-0.3, 0.3)
    for i, (x0, x1, zt, yc) in enumerate(levels):
        zs = zt + r + 0.003
        last = i == len(levels) - 1
        stop = end_x if last else x1
        while x < stop:
            add(x, zs); x += 0.04
        if last:
            break
        # parabolic fall: leaves the edge horizontally
        v = random.uniform(0.55, 1.15)
        zn = levels[i + 1][2] + r + 0.003
        fill = 0.10
        t = 0.0
        while True:
            t += 0.012
            xx, zz = x1 + v * t, zs - 0.5 * G * t * t
            if zz <= zn + fill:
                break
            add(xx, zz)
        # quadratic fillet into the next plate
        vx, vz = v, -G * t
        P1 = Vector((xx, zz))
        cx = xx + (zn - zz) * vx / vz
        C = Vector((cx, zn)); dist = (C - P1).length
        P2 = Vector((cx + dist, zn))
        for j in range(1, 13):
            q = j / 12
            B = (1 - q) ** 2 * P1 + 2 * (1 - q) * q * C + q * q * P2
            add(B.x, B.y)
        x = P2.x + 0.04
    cu = bpy.data.curves.new(f"S{k}", "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = r; cu.bevel_resolution = 2
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for pnt, v3 in zip(sp.points, pts):
        pnt.co = (v3.x, v3.y, v3.z, 1)
    ob = bpy.data.objects.new(f"Strand{k}", cu); ob.data.materials.append(gold)
    sc.collection.objects.link(ob); strand_objs.append(ob)

# sparks: dense around falls and the pad, sparse dust elsewhere
bm = bmesh.new()
for _ in range(700):
    lv = random.randrange(len(levels) - 1)
    x0, x1, zt, yc = levels[lv]
    if random.random() < 0.65:
        x = x1 + random.gauss(0.25, 0.25)
        z = random.uniform(levels[lv + 1][2], zt + 0.15)
    else:
        x = random.uniform(max(x0, -6), x1)
        z = zt + abs(random.gauss(0, 0.12))
    y = centre(x) + random.gauss(0, 0.55)
    rad = random.choice([0.004, 0.006, 0.009])
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rad,
                               matrix=__import__("mathutils").Matrix.Translation((x, y, z)))
me = bpy.data.meshes.new("Sparks"); bm.to_mesh(me); bm.free()
spo = bpy.data.objects.new("Sparks", me); me.materials.append(spark); sc.collection.objects.link(spo)

# ---------- lights ----------
def area(name, loc, rot, size, energy, color):
    ld = bpy.data.lights.new(name, "AREA"); ld.shape = "RECTANGLE"
    ld.size, ld.size_y = size
    ld.energy = energy; ld.color = color
    o = bpy.data.objects.new(name, ld); o.location = loc; o.rotation_euler = rot
    sc.collection.objects.link(o)
# soft sheen on plate tops (behind, above)
area("Sheen", (2, 14, 9), (math.radians(-58), 0, 0), (26, 6), 160, (0.85, 0.86, 0.9))
# faint warm rim from the left
area("Rim", (-12, -2, 6), (0, math.radians(-60), 0), (4, 8), 25, (1.0, 0.8, 0.55))

# ---------- camera ----------
cam_d = bpy.data.cameras.new("Cam"); cam_d.lens = 40
cam_d.sensor_fit = "VERTICAL"
cam = bpy.data.objects.new("Cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
target = Vector((1.6, -0.4, 2.0))
cam.location = Vector((13.0, -17.0, 12.5))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam_d.shift_y = 0.10
cam_d.dof.use_dof = True
cam_d.dof.focus_distance = (target - cam.location).length
cam_d.dof.aperture_fstop = 9.0

bpy.ops.render.render(write_still=True)
print("WROTE", OUT)
