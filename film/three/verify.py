"""Read-only render-gate and rig tests. Invoke on the saved Blender file."""

import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np


def points(obj):
    mesh = obj.data
    v = np.empty(3*len(mesh.vertices), dtype=np.float32)
    if len(v)<9:
        raise AssertionError(obj.name)
    mesh.vertices.foreach_get("co",v)
    return v.reshape(-1,3)


def transform(v,matrix):
    m=np.asarray(matrix, dtype=np.float32)
    return v@m[:3,:3].T+m[:3,3]


def clearance(v,P):
    m=np.asarray(P,dtype=np.float32)
    clip=v@m[:,:3].T+m[:,3]
    if not (np.all(clip[:,3]>0) and np.isfinite(clip).all()):
        raise AssertionError("unreadable camera geometry")
    return float(.5-.5*np.max(np.abs(clip[:,:2]/clip[:,3,None])))


def size(a):
    return float(np.linalg.norm(np.ptp(np.asarray(a),axis=0)))


def gap(v,b):
    return np.linalg.norm(v-b,axis=1).min().item()


def selftest():
    # A known clip margin on each side of the gate and a displaced socket.
    for margin in (-.10,.009,.011,.25):
        pts = np.array([[1-2*margin,0.,0.],[0.,.01,0.]],dtype=np.float32)
        actual=clearance(pts,np.eye(4))
        assert abs(actual-margin)<1e-6 and (actual>=.01)==(margin>=.01)
    for dx in (.019,.021,.18):
        read = gap(np.array([[0.,0.,0.],[0.,0.,.3]]),np.array([dx,0.,0.]))
        assert abs(read-dx)<1e-6 and (read<.02)==(dx<.02)
    assert size([(0.,0.,1.)]*3)==0
    for end in (.499,.501):
        assert (size([(0.,0.,1.),(end,0,1.)])>.50)==(end>.50)
    try:
        clearance(np.array([[np.nan,0,0]]),np.eye(4))
    except AssertionError:
        return
    raise AssertionError("invalid coordinates passed")


selftest()
sc=bpy.context.scene
camera=sc.camera
dg=bpy.context.evaluated_depsgraph_get()
objects={o.name:o for o in sc.objects if o.type=="MESH" and not o.hide_render}
expected={"Trunk","Ear.cup.L","Ear.cup.R","Wrench.body","Smile","Eye.glass.L","Eye.glass.R",
          "Cuff.rib.L","Cuff.rib.R","Palm.L","Sole.R","Boot.L","Sleeve.L","Head.vinyl","Quiff.0"}
assert expected<=objects.keys() and len(objects)>60 and (sc.frame_start,sc.frame_end)==(1,432)
assert not [o for o in objects.values() if not len(o.data.vertices)]
keyed={name for name,o in objects.items() if o.data.shape_keys}
static={}
minimum=(1,None,None)
max_socket=0.
jaw=[]
eyeh=[]
ground=[]
matrix={}
break_found=False
for frame in range(sc.frame_start,sc.frame_end+1):
    sc.frame_set(frame)
    dg.update()
    cam=camera.evaluated_get(dg)
    P=cam.calc_matrix_camera(dg,x=sc.render.resolution_x,y=sc.render.resolution_y) @ cam.matrix_world.inverted()
    # Every vertex of the silhouette meshes, every frame. Interior fittings share the same gate.
    for name,o in objects.items():
        ob=o.evaluated_get(dg)
        if name not in static or name in keyed:
            static[name]=points(ob)
        v=transform(static[name],ob.matrix_world)
        if name in expected or name.startswith(("Finger.","Toe","Thumb","Knuckle","Sole.","Boot.","Quiff.")):
            margin=clearance(v,P)
            if margin<minimum[0]:
                minimum=margin,frame,name
        if name in ("Wrench.body","Trunk","Eye.glass.L","Palm.L","Finger.1.L","Sole.L","Sole.R","Head.vinyl","Ear.cup.L"):
            matrix.setdefault(name,[]).append(list(v.mean(axis=0).astype(float)))
        if name=="Wrench.body":
            mat=sc.objects["Grip.socket"].evaluated_get(dg).matrix_world
            handle=ob.matrix_world.translation.copy()
            dist=(handle-mat.translation).length
            if frame==60:
                handle.x+=.145
                assert abs((handle-mat.translation).length-.145)<.0001
                # A displaced wrench must visibly fail the real gate.
                assert clearance(v+np.array([-1.2,0,0]),P)<0
                break_found=True
            max_socket=max(max_socket,dist)
        if name=="Eye.glass.L":
            eyeh.append(float(np.ptp(v[:,2])))
        if name=="Sole.R":
            ground.append(float(v[:,2].min()))
        if name=="Trunk":
            jaw.append(v[-32:].mean(axis=0))
metrics={"frames":sc.frame_end,"meshes":len(objects),"deformed":sorted(keyed),
         "min_margin":minimum,"socket_error":max_socket,"eyelid_height":[min(eyeh),max(eyeh)],
         "support_min_max":[min(ground),max(ground)], "trunk_tip_motion":size(jaw),
         "articulation":{k:size(v) for k,v in matrix.items()},"controls":break_found}
print("RIG CHECK",json.dumps(metrics),flush=True)
assert minimum[0]>.01 and max_socket<.02 and break_found
assert min(eyeh)<.11 and max(eyeh)>.28 and size(jaw)>.50
assert max(ground)>.25 and min(ground)>-.02
assert size(matrix["Finger.1.L"])>.9 and size(matrix["Sole.L"])>.29
out=Path(__file__).resolve().parents[2]/"reports"/"tara-rig.json"
out.write_text(json.dumps(metrics,indent=2),encoding="utf8")
