"""The two Sela parcels. Each angle, seam and mark remains attached to its box."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import *
from bpy_extras.object_utils import world_to_camera_view


def decal(key, parent, at, width, height, angles, label=False):
    m = material(key, "ffffff", rough=.69, coat=.04)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    im = nodes.new("ShaderNodeTexImage")
    im.image = bpy.data.images.load(str(HERE / "print" / (key + ".png")), check_existing=True)
    if not im.image.packed_file:
        im.image.pack()
    links.new(im.outputs["Color"], bsdf.inputs["Base Color"])
    if not label:
        links.new(im.outputs["Alpha"], bsdf.inputs["Alpha"])
    x,y=width/2,height/2
    o=solid(key,[(-x,-y,0),(x,-y,0),(x,y,0),(-x,y,0)],[(0,1,2,3)],parent,m,loc=at,smooth=False)
    o.rotation_euler=to_euler(*angles)
    uv=o.data.uv_layers.new().data
    for slot, pair in zip(uv,[(0,0),(1,0),(1,1),(0,1)]):
        slot.uv=pair
    return o


def carton(root, variant):
    blue = variant=="ultra"
    w,d,h=(1.21,1.08,.98) if blue else (1.43,1.08,.86)
    kraft=material("Fluted board","254af2" if blue else "e5b485",rough=.72,coat=.04,texture=(300,.009))
    nodes, links = kraft.node_tree.nodes, kraft.node_tree.links
    color = nodes.new("ShaderNodeValToRGB")
    color.color_ramp.elements[0].color=linear("1e37cf" if blue else "986441")
    color.color_ramp.elements[1].color=linear("3655fe" if blue else "ffdeaa")
    color.color_ramp.elements[0].position=.225
    color.color_ramp.elements[1].position=.665
    links.new(next(n for n in nodes if n.type=="TEX_NOISE").outputs["Fac"],color.inputs["Fac"])
    links.new(color.outputs["Color"],nodes.get("Principled BSDF").inputs["Base Color"])
    adhesive=material("Tape","ffffef" if blue else "2442e6",rough=.34,coat=.46,texture=(70,.002))
    paper=material("Thermal stock","ffffff",rough=.62,coat=.02)
    seam=material("Fold","15217c" if blue else "ad7343",rough=.83,coat=0)
    box("Carton",root,kraft,(0,0,0),(2*w,2*d,2*h),.038)
    for side in [-1,1]:
        for end in [-1,1]:
            box("Folded flap",root,kraft,(0,end*(d+.009)*.5,side*(h+.009)),(2*w-.024,d-.016,.028),.011)
        box("Flap seam",root,seam,(0,0,side*(h+.006)),(2*w-.02,.02,.006))
        box("Seal",root,adhesive,(0,0,side*(h+.026)),(2*w-.012,.372,.018),.008)
        box("Corner",root,adhesive,(side*(w-.006),0,0),(.027,.372,2*h+.056),.011)
        decal(variant,root,(0,side*(d+.002),.023),w*1.22,w*.465,(90,0,180 if side==1 else 0))
        decal(variant+"-handle",root,(side*(w+.002),-.61*side,-h+.204),.557,.163,(90,0,90*side))
    label=node("Consignment",root,(.315,.598,h+.028))
    label.rotation_euler.z=radians(4.5)
    box("Sticker",label,paper,(0,0,0),(1.02,.675,.008),.003)
    decal("label",label,(0,0,.005),1.008,.659,(0,0,0),True)
    return (w,d,h)


def geometry_report(sc, root, extents, name):
    # Project the full outer envelope and every evaluated decal in animated frames.
    bpy.context.view_layer.update()
    corners=[(a*(extents[0]+.015),b*(extents[1]+.003),c*(extents[2]+.04))
             for a in (-1,1) for b in (-1,1) for c in (-1,1)]
    local = {o.name:o.matrix_local.copy() for o in root.children_recursive}
    margins,depths,drift=[],[],[]
    for f in range(1,sc.frame_end+1):
        sc.frame_set(f)
        deps=bpy.context.evaluated_depsgraph_get()
        rig=root.evaluated_get(deps)
        coords=[rig.matrix_world@Vector(c) for c in corners]
        for item in root.children_recursive:
            o=item.evaluated_get(deps)
            drift.append((local[o.name].translation-o.matrix_local.translation).length)
            if o.type=="MESH" and len(o.data.vertices)==4:
                coords.extend(o.matrix_world@v.co for v in o.data.vertices)
        projected=[world_to_camera_view(sc,sc.camera,p) for p in coords]
        margins.append(min(min(v.x,1-v.x,v.y,1-v.y) for v in projected))
        depths.extend(v.z for v in projected)
    assert min(margins)>.008 and min(depths)>sc.camera.data.clip_start and max(depths)<sc.camera.data.clip_end
    assert max(drift)<.0001
    output=OUTPUT / name
    output.mkdir(exist_ok=True,parents=True)
    stats={"frames":sc.frame_end, "min_margin":round(min(margins),5),"max_local_drift":max(drift),
           "depth_range":[min(depths),max(depths)],"camera":[sc.camera.data.clip_start,sc.camera.data.clip_end]}
    (output/"tracking.json").write_text(json.dumps(stats,indent=2))
    print(stats)
    sc.frame_set(1)


def main():
    options=args()
    if options.name not in ("kraft","ultra"):
        raise ValueError("Choose --name kraft or --name ultra")
    blue=options.name=="ultra"
    sc=init(target=(0,0,0),location=(0,-14,3.3),frame_width=4.50 if not blue else 4.27)
    sc.frame_end=150
    sc.render.resolution_x = sc.render.resolution_y = options.size
    sc.view_settings.exposure=-.64
    pivot=node("Delivery")
    extents=carton(pivot,options.name)
    for f in range(1,sc.frame_end+1):
        s=(f-1)/60.
        if blue:
            pose(pivot, f, rot=to_euler(7+8*math.exp(-3*s)+5*sin(3*s),
                -7-13*math.exp(-2*s)+4*sin(2.2*s), -46+212*math.exp(-4.2*s)+14*s))
        else:
            pose(pivot, f, rot=to_euler(7+9*math.exp(-2*s)+6*cos(2*s+.6),
                4+22*math.exp(-2.3*s)-9*sin(2.5*s),53-213*math.exp(-4.37*s)-15*s))
    geometry_report(sc,pivot,extents,options.name)
    finish(sc,options)


if __name__=="__main__":
    main()
