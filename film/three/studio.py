"""Reusable modeling and product-studio tools for Sela and Tara."""

import argparse
import math
import sys
from pathlib import Path
from math import cos, sin, sqrt, pi, tau, radians
import bpy
from mathutils import Vector, Euler, Matrix

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUTPUT = ROOT / ".local" / "shots"


def linear(color):
    rgb = bytes.fromhex(color.lstrip("#"))
    return tuple(x/3294.6 if x < 11 else ((x/255+.055)/1.055)**2.4 for x in rgb) + (1.,)


def set_input(node, name, value):
    target = node.inputs.get(name)
    if target is not None:
        target.default_value = value


def material(name, color, rough=.37, metallic=0, coat=.12, subsurface=0, emission=0,
             texture=None, sheen=0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = linear(color)
    node = m.node_tree.nodes.get("Principled BSDF")
    for param, value in [
        ("Base Color", linear(color)), ("Roughness", rough), ("Metallic", metallic),
        ("Coat Weight", coat), ("Coat Roughness", rough*.85), ("Subsurface Weight", subsurface),
        ("Subsurface Scale", .035), ("Emission Color", linear(color)), ("Emission Strength", emission),
        ("Sheen Weight", sheen), ("Specular IOR Level", .34)]:
        set_input(node, param, value)
    if texture:
        size, height = texture
        nodes = m.node_tree.nodes
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = size
        noise.inputs["Detail"].default_value = 2.4
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = height
        bump.inputs["Strength"].default_value = .34
        m.node_tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        m.node_tree.links.new(bump.outputs[0], node.inputs["Normal"])
    return m


def node(name, parent=None, loc=(0, 0, 0), data=None):
    o = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(o)
    o.parent = parent
    o.location = loc
    if not data:
        o.empty_display_type = "PLAIN_AXES"
        o.empty_display_size = .09
    return o


def skin(o, mat, smooth=True):
    if mat:
        o.data.materials.append(mat)
    if smooth:
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
    return o


def solid(name, verts, faces, parent, mat, *, smooth=True, loc=(0,0,0), sub=0):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    o = node(name, parent, loc, data)
    skin(o, mat, smooth)
    if sub:
        m = o.modifiers.new("Surface", "SUBSURF")
        m.levels = m.render_levels = sub
    return o


def bevel(o, width, steps=5, weighted=True):
    if width:
        b = o.modifiers.new("Fillet", "BEVEL")
        b.width, b.segments = width, steps
        b.harden_normals = True
        if weighted:
            n = o.modifiers.new("Highlights", "WEIGHTED_NORMAL")
            n.keep_sharp = True
    return o


def oval(name, parent, mat, loc, radii, rot=(0.,0.,0.), n=48):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=n, ring_count=n//2)
    o = bpy.context.object
    o.name, o.parent, o.location, o.scale, o.rotation_euler = name, parent, loc, radii, rot
    return skin(o, mat)


def box(name, parent, mat, loc, dims, fillet=0):
    x,y,z = (d*.5 for d in dims)
    verts = [(-x,-y,-z), (x,-y,-z), (x,y,-z), (-x,y,-z),
             (-x,-y,z), (x,-y,z), (x,y,z), (-x,y,z)]
    faces = [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    return bevel(solid(name,verts,faces,parent,mat,loc=loc,smooth=False),fillet)


def rings(n, count, *, caps=True, flip=False, loop=False):
    faces = []
    for row in range(count if loop else count-1):
        first = row*n
        second = (row+1)%count*n
        for i in range(n):
            j = (i+1)%n
            faces.append((first+i,first+j,second+j,second+i))
    if caps and not loop:
        faces += [tuple(reversed(range(n))), tuple(range(n*(count-1), n*count))]
    return [tuple(reversed(f)) for f in faces] if flip else faces


def lathe(name,parent,mat,profile,loc=(0,0,0),n=72,sub=1,loop=False):
    verts = []
    for section in profile:
        z, a, b = section[:3]
        y = section[3] if len(section)>3 else 0
        for i in range(n):
            angle = tau*i/n
            verts.append((a*cos(angle),y+b*sin(angle),z))
    return solid(name, verts, rings(n,len(profile),loop=loop), parent,mat,loc=loc,sub=sub)


def catmull(values, steps=5):
    result = []
    for i in range(len(values)-1):
        a,b,c,d = (values[min(len(values)-1,max(0,j))] for j in (i-1,i,i+1,i+2))
        for j in range(steps):
            u = j/steps
            result.append(tuple(.5 * (2*y+(-x+z)*u+(2*x-5*y+4*z-w)*u*u+
                                (-x+3*y-3*z+w)*u*u*u) for x,y,z,w in zip(a,b,c,d)))
    return result + [values[-1]]


def tube_points(points, sides=24, smooth=5, axis=(0,1,0)):
    path = catmull(points, smooth)
    verts = []
    previous = Vector(axis)
    for i, ring in enumerate(path):
        p = Vector(ring[:3])
        tang = (Vector(path[min(len(path)-1,i+1)][:3]) - Vector(path[max(0,i-1)][:3])).normalized()
        if abs(previous.dot(tang))>.992:
            previous = Vector((0,0,1)) if abs(tang.z)<.95 else Vector((1,0,0))
        a = (previous-previous.dot(tang)*tang).normalized()
        b = tang.cross(a).normalized()
        previous = a
        rx = ring[3]
        ry = ring[4] if len(ring)>4 else rx
        verts.extend(tuple(p+a*(rx*cos(tau*k/sides))+b*(ry*sin(tau*k/sides))) for k in range(sides))
    return verts


def tube(name, parent, mat, points, sides=24, smooth=5, axis=(0,1,0), sub=0):
    verts = tube_points(points,sides,smooth,axis)
    return solid(name, verts, rings(sides,len(verts)//sides), parent,mat,sub=sub)


def mesh_keys(obj, keys):
    """Bake a series of real three-dimensional poses as editable absolute shape keys."""
    for i,(f,verts) in enumerate(keys):
        if len(verts) != len(obj.data.vertices):
            raise ValueError("Inconsistent topology in " + obj.name)
        key = obj.shape_key_add(name=f"Frame {f:03}", from_mix=False)
        data = obj.data.shape_keys
        data.use_relative = False
        key.interpolation = "KEY_LINEAR"
        key.data.foreach_set("co", [v for xyz in verts for v in xyz])
        data.eval_time = key.frame
        data.keyframe_insert(data_path="eval_time", frame=f)


def pose(o, frame, loc=None, rot=None, scale=None):
    for prop,value in (("location",loc),("rotation_euler",rot),("scale",scale)):
        if value is not None:
            setattr(o,prop,value)
            o.keyframe_insert(data_path=prop, frame=frame)


def to_euler(x,y,z):
    return (radians(x),radians(y),radians(z))


def track(o, point):
    o.rotation_euler = (Vector(point)-o.location).to_track_quat("-Z","Y").to_euler()


def softbox(name, position, power, width, height, color, target):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.color, data.shape = power, linear(color)[:3], "RECTANGLE"
    data.size, data.size_y = width, height
    o = node(name,None,position,data)
    track(o,target)
    return o


def init(target=(0,0,2.22), location=(0,-14,3.28), focal=98, frame_width=5.5):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.render.fps = 60
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.compression = 18
    sc.render.film_transparent = True
    sc.render.use_persistent_data = True
    sc.cycles.max_bounces = 5
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 3
    sc.cycles.samples = 32
    sc.cycles.use_denoising = True
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = .022
    sc.view_settings.view_transform = "Khronos PBR Neutral"
    sc.view_settings.exposure = -.35
    sc.world = bpy.data.worlds.new("White cyclorama")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = linear("#f6f7ff")
    bg.inputs[1].default_value = .43
    cam = bpy.data.cameras.new("Portrait")
    cam.lens, cam.sensor_width = focal, frame_width*focal/(Vector(location)-Vector(target)).length
    cam.clip_start, cam.clip_end = .1, 200
    sc.camera = node("Camera",None,location,cam)
    track(sc.camera,target)
    softbox("Large key",(-4.5,-5.4,7.5),730,4,4.2,"#fff0e4",target)
    softbox("Vertical fill",(4.1,-4.2,3.8),265,3,5.5,"#dbe8ff",target)
    softbox("Toplight",(.8,2.2,7.0),660,3.8,2.8,"#fff5e3",target)
    softbox("Kicker",(-4.4,1.8,3.1),350,1,3,"#cedbff",target)
    softbox("Eye strip",(0,-5.5,1.75),66,5,.75,"#fff0dc",target)
    return sc


def gpu(sc):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for mode in ("OPTIX","CUDA","HIP","METAL"):
        try:
            prefs.compute_device_type = mode
            prefs.refresh_devices()
            for device in prefs.devices:
                device.use = device.type == mode
            if any(d.use for d in prefs.devices):
                sc.cycles.device = "GPU"
                if mode=="OPTIX":
                    sc.cycles.denoiser = "OPTIX"
                    sc.cycles.denoising_use_gpu = True
                print("RENDER DEVICE", mode, [d.name for d in prefs.devices if d.use], flush=True)
                return
        except (TypeError,RuntimeError):
            continue
    sc.cycles.device = "CPU"


def args():
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="Tara")
    p.add_argument("--size",type=int,default=800)
    p.add_argument("--samples",type=int,default=20)
    p.add_argument("--frames", default="")
    p.add_argument("--out", default="")
    p.add_argument("--step",type=int,default=1)
    p.add_argument("--save",action="store_true")
    p.add_argument("--still",type=int,default=0)
    p.add_argument("--resume",action="store_true")
    p.add_argument("--blur",type=float,default=0)
    return p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])


def finish(sc, options):
    gpu(sc)
    sc.render.resolution_x = sc.render.resolution_y = options.size
    sc.render.resolution_percentage = 100
    sc.cycles.samples = options.samples
    if options.blur>0:
        sc.render.use_motion_blur = True
        sc.render.motion_blur_shutter = options.blur
    destination = Path(options.out).resolve() if options.out else OUTPUT / options.name
    destination.mkdir(exist_ok=True, parents=True)
    filename = HERE / (options.name+".blend")
    if options.save:
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(filename), compress=True)
    for part in filter(None,options.frames.split(",")):
        ends = [int(f) for f in part.split("-")]
        for f in range(ends[0], ends[-1]+1, options.step):
            target = destination / f"{f:04}.png"
            if options.resume and target.exists() and target.stat().st_size > 2000:
                continue
            sc.frame_set(f)
            sc.render.filepath = str(target)
            bpy.ops.render.render(write_still=True)
            print("FRAME",f,"FINISHED",target,flush=True)
