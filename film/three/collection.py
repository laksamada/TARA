"""Model the Aruna lamp and Tirta pitcher from the Sela catalogue proportions."""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from studio import *
import numpy as np


def round_profile(name, root, mat, profile, sub=1, **kw):
    return lathe(name,root,mat,[(h,r,r) for h,r in profile],n=128,sub=sub,**kw)


def lamp(root):
    red=material("Vermilion enamel","c42e08",rough=.138,coat=.43,metallic=.23)
    lacquer=material("Baked edge","9a2005",rough=.29,coat=.25)
    diffuser=material("Warm diffuser","ffe39d",rough=.48,coat=0,emission=1.25)
    core=material("Stem","ffedc5",rough=.32,coat=.1,emission=.6)
    foot=material("Felt","431e18",rough=.91,coat=0)
    round_profile("Foot",root,foot,[(0,.62),(.012,.68),(.025,.69),(.044,.69),(.055,.63)])
    round_profile("Base",root,red,[(.021,.05),(.023,.62),(.038,.78),(.05,.815),(.071,.824),
                         (.093,.819),(.11,.798),(.237,.696),(.44,.566),(.72,.434),(.98,.377),
                         (1.157,.366),(1.199,.37),(1.211,.36),(1.214,.31),(1.216,.02)])
    round_profile("Collar",root,core,[(1.212,.309),(1.213,.351),(1.272,.348),(1.276,.294)])
    dome=[(1.245,1.229),(1.244,1.249),(1.255,1.258)]
    for i in range(23):
        theta = (pi/2-.028)*i/22
        dome.append((1.269+1.155*sin(theta),1.26*cos(theta)))
    dome.append((2.424,.007))
    round_profile("Shade",root,red,dome)
    round_profile("Reflector",root,diffuser,[(1.227,.29),(1.227,.72),(1.235,1.186),(1.241,1.224),
                        (1.248,1.234),(1.253,1.216)])
    round_profile("Rolled rim",root,lacquer,[(1.244,1.221),(1.234,1.245),(1.237,1.257),(1.252,1.257),(1.257,1.237)],loop=True)
    data=bpy.data.lights.new("Bulb","POINT")
    data.energy=15
    data.color=linear("ffbc63")[:3]
    data.shadow_soft_size=.15
    node("LED",root,(0,-.554,1.163),data)
    return 1.21


def pitcher(root):
    mat=material("Olive glaze","81794f",rough=.245,coat=.37,texture=(81,.018))
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    freckles = nodes.new("ShaderNodeValToRGB").color_ramp
    ramp=nodes[-1]
    freckles.elements[0].color=linear("352319")
    freckles.elements[0].position=.241
    freckles.elements[1].color=linear("86815c")
    freckles.elements[1].position=.735
    freckles.elements.new(.29).color=linear("63623e")
    noise=next(n for n in nodes if n.type=="TEX_NOISE")
    noise.inputs["Detail"].default_value=1
    # Keep glaze flecks at the same scale on the handle and the vessel.
    tex=nodes.new("ShaderNodeTexCoord"); tex.object=root
    noise.inputs["Scale"].default_value=54
    links.new(tex.outputs["Object"],noise.inputs["Vector"])
    links.new(noise.outputs["Fac"],ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"],nodes.get("Principled BSDF").inputs["Base Color"])
    raw=material("Unglazed base","bf996b",rough=.85,coat=0,texture=(70,.02))
    round_profile("Clay",root,raw,[(.0,.497),(.0,.546),(.028,.559),(.108,.586),(.153,.59),(.208,.535)])
    profile=[(.118,.535),(.133,.572),(.135,.592),(.158,.615),
        (.234,.715),(.335,.818),(.551,.942),(.865,1.028),(1.107,.981),
        (1.272,.864),(1.408,.687),(1.584,.539),(1.817,.466),(2.12,.478),
        (2.238,.528),(2.282,.555),(2.314,.552),(2.329,.518),(2.317,.48),
        (2.275,.466),(2.172,.408),(1.802,.375),(1.56,.452),(1.364,.632),
        (1.19,.81),(.94,.923),(.73,.9),(.47,.773),(.187,.563),(.175,.477)]
    n=128
    verts=[]
    for z,r in profile:
        for k in range(n):
            theta=tau*k/n
            delta=theta-pi
            spout=math.exp(-4.82*delta*delta)*min(1,max(0,(z-1.865)/.464))**2.4
            verts.append((r*cos(theta)-.312*spout,r*sin(theta)*(1-.22*spout),z-.058*spout))
    solid("Jug",verts,rings(n,len(profile)),root,mat,sub=2)
    tube("Handle",root,mat,[
        (.418,0,2.084,.117,.136),(.535,0,2.173,.102,.116),(.745,0,2.239,.109,.107),
        (.962,0,2.14,.116,.113),(1.146,0,1.9,.115,.119),(1.225,0,1.602,.119,.118),
        (1.178,0,1.294,.113,.106),(1.031,0,1.084,.115,.103),(.956,0,1.032,.147,.148)],
        sides=48,smooth=8,sub=1)
    return 1.17


def check(sc, root, name):
    dims, depths, gap = [], [], []
    vertices={}
    for frame in range(1,sc.frame_end+1):
        sc.frame_set(frame)
        dg=bpy.context.evaluated_depsgraph_get()
        projection=sc.camera.calc_matrix_camera(dg,x=900,y=900)@sc.camera.matrix_world.inverted()
        for part in root.children:
            if part.type!="MESH": continue
            o=part.evaluated_get(dg)
            if o.name not in vertices:
                count=len(o.data.vertices)
                co=np.empty(count*3,dtype=np.float32)
                o.data.vertices.foreach_get("co",co)
                vertices[o.name]=np.vstack([co.reshape(-1,3).T,np.ones(count)])
            p=np.asarray(projection@o.matrix_world)@vertices[o.name]
            dims.append(float(.5-.5*np.max(np.abs(p[:2]/p[3]))))
            depths.extend([float(p[3].min()),float(p[3].max())])
            gap.append(o.matrix_local.translation.length)
    stats={"frames":sc.frame_end,"min_margin":min(dims),"depth":[min(depths),max(depths)],"max_drift":max(gap)}
    print(stats,flush=True)
    assert min(dims)>.01 and min(depths)>sc.camera.data.clip_start and max(depths)<sc.camera.data.clip_end
    assert max(gap)<.00001
    import json
    (OUTPUT/name).mkdir(exist_ok=True,parents=True)
    (OUTPUT/name/"tracking.json").write_text(json.dumps(stats,indent=2))
    sc.frame_set(1)


def main():
    args_=args()
    jug=args_.name=="tirta"
    assert jug or args_.name=="aruna"
    sc=init(target=(0,0,0),location=(0,-13,2.3 if jug else .08),frame_width=3.3 if jug else 3.56)
    sc.render.resolution_x=sc.render.resolution_y=args_.size
    sc.frame_end=144
    sc.view_settings.exposure=-.37 if jug else -.38
    pivot=node("Turntable")
    root=node("Form",pivot)
    z=pitcher(root) if jug else lamp(root)
    root.location.z=-z
    softbox("Window",(-4,-1.4,2.35),114 if jug else 105,2.1,4.5,"ffecd4",(0,0,0))
    if not jug:
        for key in ("Vertical fill","Eye strip","Large key","Toplight"):
            light=bpy.data.objects[key]
            light.visible_glossy=False
        bpy.data.objects["Kicker"].data.energy=90
        bpy.data.objects["Window"].data.energy=257
        bpy.data.objects["Vertical fill"].data.energy=123
    for f in range(1,sc.frame_end+1):
        t=(f-1)/60
        if jug:
            rot=to_euler(6*cos(3*t),-13*math.exp(-t*3)*cos(t*4)-3*sin(t*3),-34+202*math.exp(-3.1*t)+19*t)
        else:
            rot=to_euler(-20*math.exp(-2.8*t)+6*sin(3.38*t)-4,23*math.exp(-3*t)-7*cos(3*t)+36*math.exp(-5.5*t),-16-110*math.exp(-2.86*t)+17*t)
        pose(pivot,f,rot=rot)
    check(sc,root,args_.name)
    finish(sc,args_)


if __name__=="__main__":
    main()
