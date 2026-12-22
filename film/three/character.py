"""Model and bake a fully posed, solid 3D Tara. Run from the project root."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import *

options = args()
sc = init(target=(0,0,2.30), location=(0,-14,3.35), frame_width=5.38)

blue   = material("Cornflower vinyl", "#5275f4", .385, coat=.18, subsurface=.065,texture=(160,.0016))
ink    = material("Indigo lashes", "#191342", .5)
velvet = material("Iris", "#151335", .31, coat=.12)
set_input(velvet.node_tree.nodes.get("Principled BSDF"),"Specular IOR Level",.13)
white  = material("Pearl", "#fff8f6", .38)
dot    = material("Eye catchlight", "#fffaff", .3, emission=.5)
pink   = material("Inner ear", "#ff476f", .42, coat=.1, subsurface=.08)
cheek  = material("Blush", "#ff846c", .46, subsurface=.15)
plum   = material("Ear rim", "#7730dc", .39, coat=.12)
hair   = material("Tufts", "#36208c", .42)
dark   = material("Mouth", "#630938", .64, coat=0)
tongue = material("Tongue", "#f04d6e", .4)
navy   = material("Jacket", "#261660", .56, coat=.02, texture=(126,.003),sheen=.15)
edge   = material("Rib knit", "#382277", .52, coat=.04,texture=(115,.002))
lining = material("Undershirt", "#ffeabf", .6, coat=.03)
pocket = material("Welt trim", "#643acc", .49)
aqua   = material("Sleeves", "#1dd7ce", .48, coat=.02,texture=(120,.0025),sheen=.12)
nail   = material("Soft lilac", "#b5b9ff", .4)
gold   = material("Gold tool", "#ffa812", .255, metallic=.72, coat=.33)
gold2  = material("Gold inlay", "#ffc034", .22, metallic=.72,coat=.22)
sole   = material("Foot pads", "#5131a0", .54)
shade  = material("Trunk folds", "#344ac4", .47)
poses = {}
colors = {}
shell_axes = (1.155,1.00,1.073)
root = node("Tara")
torso = node("Chest",root,(0,0,1.39))
head = node("Head",torso,(0,-.038,1.35))
oval("Head.vinyl",head,blue,(0,0,0),shell_axes,n=96)


def front(x,z):
    w,d,h = shell_axes
    return -d*sqrt(max(.0001,1-(x/w)**2-(z/h)**2))


def band(name,xz,width,m,parent=head,offset=.015):
    points = [(x,front(x,z)-offset,z,width) for x,z in xz]
    return tube(name,parent,m,points,16,5)


def spot(name,parent,mat,loc,r):
    return oval(name,parent,mat,loc,(r,r,r),n=20)


def pill(name,parent,mat,x,y,r):
    tube(name,parent,mat,[tuple(x)+(r,), tuple(y)+(r,)],24,1)
    for suffix,v in [(".a",x),(".b",y)]:
        spot(name+suffix,parent,mat,v,r)


def ear_geometry(side):
    # A radial profile from the rear dome, around the purple rim and into the pink cup.
    n = 80
    ringspec = [(.015,.25),(.5,.23),(.82,.145),(.96,.065),(1.,-.05),
                (1.,-.178),(.967,-.274),(.89,-.323),(.81,-.311),(.77,-.28),
                (.74,-.242),(.68,-.178),(.58,-.148),(.42,-.127),(.2,-.126),(.02,-.13)]
    verts = []
    for r,y in ringspec:
        for i in range(n):
            t=tau*i/n
            x=.877*r*cos(t)*(1+.077*sin(t))
            z=1.117*r*sin(t)
            # A small scallop and full lower lobe.
            x += .075*z - .082*r*r*max(0,cos(t))**12 * math.exp(-((z+.16)/.29)**2)
            verts.append((side*(x+.633),y,z-.017))
    return verts, rings(n,len(ringspec),flip=(side>0))


def head_detail(s,b):
    ear = node("Ear"+b,head,(.677*s,.232,.024))
    verts,faces = ear_geometry(s)
    cup = solid("Ear.cup"+b,verts,faces,ear,plum,sub=1)
    cup.data.materials.append(pink)
    for f in cup.data.polygons:
        if 10*80<=f.index<len(faces)-2 or f.index==len(faces)-1:
            f.material_index = 1
    eye = node("Eye"+b,head,(s*.57,front(.57,.143)-.003,.143))
    eye.rotation_euler = to_euler(-6,0,s*21)
    lid = node("Blink"+b,eye)
    iris = oval("Eye.glass"+b,lid,velvet,(0,0,0),(.141,.072,.194),n=48)
    glint = oval("Glint"+b,lid,dot,(-.041,-.063,.071),(.034,.015,.034),n=32)
    small = oval("Reflection"+b,lid,dot,(.048,-.06,-.066),(.012,.006,.012),n=20)
    brow = node("Brow"+b,head,(s*.582,front(.582,.435)-.005,.435))
    brow.rotation_euler = to_euler(-21,0,s*24)
    tube("Brow.arc"+b,brow,hair,[(-.117,0,-.01,.004),(-.085,-.012,.015,.020),
                                   (0,-.021,.026,.023),(.078,-.013,.011,.019),
                                   (.118,.004,-.02,.003)],16,5)
    blush = oval("Cheek"+b,head,cheek,(s*.775,front(.775,-.137)+.006,-.137),(.175,.029,.107),
                 to_euler(8,0,37*s),n=48)
    return ear,lid,brow,glint,small


features = {s:head_detail(s,b) for s,b in [(-1,".R"),(1,".L")]}
fringe=node("Quiff",head,(0,.002,.98))
for i,pts in enumerate([
    [(0,0,0,.08),(-.025,0,.158,.16),(-.122,-.01,.308,.151),(-.262,-.018,.416,.115),(-.348,-.01,.407,.015)],
    [(0,.037,0,.073),(.078,.039,.109,.122),(.229,.07,.202,.1),(.336,.066,.203,.01)],
    [(-.038,.02,.005,.07),(-.179,-.005,.097,.11),(-.332,.003,.132,.075),(-.39,.018,.097,.01)]
]):
    tube("Quiff.%d"%i,fringe,hair,pts,24,6,sub=1)


def lip_vertices(smile, inner=False):
    # Curved painted inlays, conforming to the spherical face rather than floating in front of it.
    out = []
    n=36
    for j in range(10):
        for i in range(n+1):
            u = -1+2*i/n
            w=.28 - .084*(1-smile)
            h=(.052+.30*smile)
            if inner:
                u*=.766
            x=.168+w*u
            top=-.205+.063*u*u+.071*u
            bottom=top-h*max(.0001,1-u*u)**.61
            if inner:
                top=bottom + h*.40*max(.00001,1-u*u/.767**2)**.68
                bottom+=.004
            z=bottom+(top-bottom)*j/9
            out.append((x,front(x,z)-(.014 if inner else .008),z))
    return out


def lips(smile,inner):
    n=37
    faces=[(j*n+i,j*n+i+1,(j+1)*n+i+1,(j+1)*n+i) for i in range(n-1) for j in range(9)]
    return solid("Tongue" if inner else "Smile",lip_vertices(smile,inner),faces,head,tongue if inner else dark)


mouth=lips(.86,False)
pink_lip=lips(.86,True)


def snout(anchor,lift,twist):
    x,y,z=anchor
    return [
        (-.122,-.805,-.058,.185),(-.166,-.966,-.134,.241),(-.28,-1.111,-.235,.238),
        (-.56,-1.217,-.350+lift*.05,.210),(-.91,-1.242+twist,-.367+.39*(z-.165),.188),
        (x+.31,y+.025,-.31+.68*(z-.165),.169),(x+.025,y+.06,z-.30,.151),
        (x-.157,y+.035,z-.112,.135),(x-.197,y-.047,z+.087,.125),
        (x-.126,y-.121,z+.195,.118),(x+.013,y-.134,z+.201,.111),
        (x+.094,y-.121,z+.143,.094),(x+.113,y-.113,z+.115,.062),
        (x+.116,y-.111,z+.11,.018)]
    

BASE_GRIP=(-1.535,-1.046,.165)
trunk=tube("Trunk",head,blue,snout(BASE_GRIP,0,0),32,6,sub=1)
tool = node("Wrench",head,BASE_GRIP)
# Silhouette of one forged, open-jawed spanner with a rounded handle.
outline = [(-.076,-.145),(-.076,.31),(-.114,.36),(-.189,.416),(-.237,.514),(-.233,.613),
           (-.18,.697),(-.117,.74),(-.117,.545),(0,.48),(.117,.545),(.117,.74),
           (.18,.697),(.233,.613),(.237,.514),(.189,.416),(.114,.36),(.076,.31),(.076,-.145)]
outline += [(.076*cos(-i*pi/12),-.145+.076*sin(-i*pi/12)) for i in range(1,12)]
n=len(outline)
wrench_verts=[(x,y,z) for y in (-.052,.052) for x,z in outline]
wrench_faces=[tuple(reversed(range(n))),tuple(range(n,2*n))]+[
    (i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
wrench=bevel(solid("Wrench.body",wrench_verts,wrench_faces,tool,gold,smooth=False),.022,4)
pill("Wrench.flute",tool,gold2,(0,-.049,.105),(0,-.049,.315),.022)
oval("Wrench.end",tool,gold2,(0,-.049,-.11),(.036,.011,.036))
socket = node("Grip.socket",head,BASE_GRIP)

# Tailored body shell, cuffs and sewn appliqué.
profile=[(-.72,.49,.365),(-.694,.63,.455),(-.66,.733,.509),(-.59,.737,.516),
         (-.47,.722,.52),(-.22,.705,.53),(.06,.67,.488),(.34,.555,.392),
         (.45,.425,.292),(.49,.26,.222),(.51,.22,.19)]
coat=lathe("Varsity jacket",torso,navy,profile)
oval("Neck",torso,blue,(0,-.012,.445),(.38,.34,.32))
waist=lathe("Hem",torso,edge,[(-.705,.655,.472),(-.675,.738,.518),(-.592,.75,.526),
                                (-.543,.735,.523),(-.53,.722,.511)],sub=1)
lathe("Hem.stripe",torso,white,[(-.645,.743,.524),(-.643,.748,.525),(-.603,.751,.53),
                               (-.601,.749,.527)],sub=1)
collar=lathe("Collar",torso,edge,[(.295,.538,.398),(.35,.586,.428),(.424,.478,.37),(.48,.42,.35)])
lathe("Collar.stripe",torso,white,[(.36,.565,.414),(.379,.558,.41),(.404,.525,.391)],sub=1)


def fabric_y(x,z):
    for i in range(len(profile)-1):
        a,b=profile[i:i+2]
        if a[0]<=z<=b[0]:
            w=(z-a[0])/(b[0]-a[0])
            rx,ry=[a[k]+(b[k]-a[k])*w for k in (1,2)]
            return -sqrt(max(0,1-(x/rx)**2))*ry
    return -.49


def jacket_xy(x,z,detail=.024):
    return (x,fabric_y(x,z)-detail,z)


verts=[]
N=10
for j in range(17):
    z=-.663+j/16*1.03
    width=.094+.053*abs(z)
    for k in range(N+1):
        x=(k/N*2-1)*width
        verts.append(jacket_xy(x,z,.026))
faces=[(j*(N+1)+k,j*(N+1)+k+1,(j+1)*(N+1)+k+1,(j+1)*(N+1)+k) for j in range(16) for k in range(N)]
solid("Tee panel",verts,faces,torso,lining)
for sign in (-1,1):
    border=[]
    for j in range(15):
        z=-.693+j/14*1.013
        x=sign*(.116+.053*abs(z))
        border.append((*jacket_xy(x,z,.023),.026))
    tube("Piping",torso,edge,border,12,3)
    pill("Pocket",torso,pocket,jacket_xy(.347*sign,-.416),jacket_xy(.548*sign,-.324),.038)

for z in (-.263,.012,.242):
    oval("Snap",torso,white,jacket_xy(-.228,z),(.047,.024,.047),n=28)
tick = [jacket_xy(.254,-.046,.045),jacket_xy(.32,-.127,.045),jacket_xy(.469,.047,.047)]
pill("Check.left",torso,white,tick[0],tick[1],.036)
pill("Check.right",torso,white,tick[1],tick[2],.036)


def make_foot(s,b):
    foot=node("Ankle"+b,root,(s*.384,-.02,.36))
    leg=oval("Leg"+b,foot,blue,(-s*.025,.07,.234),(.315,.33,.412))
    lathe("Boot"+b,foot,blue,[(-.323,.23,.24,-.088),(-.307,.321,.38,-.08),(-.253,.383,.447,-.065),
                                (-.035,.377,.449,-.053),(.154,.325,.393,-.004),(.26,.286,.32,.043),
                                (.31,.172,.237,.067),(.326,.062,.124,.067)],sub=2)
    lathe("Sole"+b,foot,sole,[(-.35,.207,.254,-.077),(-.349,.3,.352,-.077),(-.32,.352,.409,-.077),
                              (-.268,.379,.437,-.075),(-.255,.378,.437,-.075)],sub=1)
    for j in (-1,0,1):
        oval("Toe"+b,foot,nail,(j*.179,-.48+.056*abs(j),-.174),
            (.082,.046,.10-.008*abs(j)),to_euler(6,0,j*27),n=28)
    return foot


def arm_shape(s,hand,elbow):
    a = Vector((s*.446,.012,.222))
    b,c = Vector(elbow),Vector(hand)
    direction=(c-b).normalized()
    return [
        (*a,.133),(*a.lerp(b,.37),.214),(*a.lerp(b,.77),.21),
        (*b,.201),(*b.lerp(c,.50),.192),(*b.lerp(c,.89),.173),(*c,.142)]


def make_arm(s,b):
    palm=node("Wrist"+b,torso)
    oval("Palm"+b,palm,blue,(0,.004,.144),(.202,.138,.201))
    fingers=[]
    for i in (-1,0,1):
        # The palm's positive Z points away from the cuff.
        finger=node(f"Knuckle.{i}"+b,palm,(i*.108,-.004,.215))
        oval(f"Finger.{i}"+b,finger,blue,(0,0,.076),(.072,.098,.139-.018*abs(i)),n=32)
        fingers.append(finger)
    oval("Thumb"+b,palm,blue,(-s*.177,-.02,.116),(.09,.096,.135),
         to_euler(16,-s*42,0),n=32)
    cuff=node("Cuff"+b,torso)
    lathe("Cuff.rib"+b,cuff,navy,[(-.215,.177,.176),(-.20,.202,.201),(-.18,.215,.215),
                                 (-.031,.204,.204),(.016,.197,.197),(.02,.163,.163)],n=48)
    lathe("Cuff.stripe"+b,cuff,white,[(-.137,.214,.214),(-.135,.215,.215),
                                       (-.089,.212,.212),(-.088,.211,.211)],n=48)
    sleeve=tube("Sleeve"+b,torso,aqua,arm_shape(s,(s*.994,-.28,-.18),(s*.872,-.128,.04)),20,5,sub=1)
    return palm,fingers,cuff,sleeve


sides=[(-1,".R"),(1,".L")]
feet={s:make_foot(s,b) for s,b in sides}
arms={s:make_arm(s,b) for s,b in sides}
deform={o:[] for o in [trunk,mouth,pink_lip,arms[1][3],arms[-1][3]]}
period=144
shots=["wave","thinking","success"]
sc.frame_start,sc.frame_end=1,period*len(shots)
for i,shot in enumerate(shots):
    sc.timeline_markers.new(shot,frame=1+i*period)


def step(x):
    x=max(0,min(1,x))
    return x*x*(3-2*x)


def curve(t,*points):
    value=points[0][1]
    for (a,v),(b,w) in zip(points,points[1:]):
        value += (w-v)*step((t-a)/(b-a))
    return value


def orient(o,axis):
    q=Vector(axis).normalized().to_track_quat("Z","Y")
    old=o.rotation_euler.copy()
    return q.to_euler("XYZ",old)


def animate(f):
    part=(f-1)//period
    t=((f-1)%period)/60
    # Frames 1..144 greeting, 145..288 observation, 289..432 spring and land.
    hello = part==0
    think = part==1
    cheer = part==2
    arrive=curve(t,(0,0),(.14,-.14),(.47,1.08),(.65,.94),(.77,1),(1.86,1),(2.34,0)) if hello else 0
    track=curve(t,(0,0),(.35,1.05),(.48,.95),(1.64,.95),(2.25,0)) if think else 0
    glance=curve(t,(0,0),(.23,-.9),(.62,-.9),(.9,.9),(1.46,1),(1.71,-.18),(2.12,0)) if think else 0
    reach=curve(t,(0,0),(.24,-.25),(.53,1),(.95,.82),(1.3,.9),(2.28,0)) if cheer else 0
    arc=max(0,1-((t-.61)/.29)**2) if cheer else 0
    squash=curve(t,(0,0),(.226,-.119),(.365,.045),(.56,0),(.85,0),(.984,-.116),(1.16,.027),(1.32,0)) if cheer else 0
    sway=sin(2*pi*t/2.4)
    wave=sin(2*pi*(t-.42)*1.93)*max(0,arrive)*step((t-.28)/.2)*step((1.99-t)/.32)
    kick=max(0,arrive)*.74+arc*.96
    bob=.012*(1-cos(t*tau/2.4))
    lean=arrive*.107-.072*glance+.113*arc
    pose(root,f,(0,0,.328*arc),to_euler(0,0,-3-6*arrive+9*glance+13*reach))
    pose(torso,f,(-lean*.65,-.075*track,1.39+bob+squash+.051*arrive),
         to_euler(5*track,-4*arrive+2.5*glance+4*reach,0),
         (1-squash*.39,1-squash*.39,1+squash*.26))
    head_rot=(.2+8.5*track-4*arrive-10*arc+2*reach, -4-5.4*arrive+8*glance+7*reach+.98*wave,
              2.9+6.5*glance+6.4*arrive-8*reach)
    pose(head,f,(0,-.052-.067*track,1.35+.04*reach+.016*sway+min(0,squash)*.42),to_euler(*head_rot))
    blink=1
    times=[.24,1.68] if hello else [.754,1.802] if think else [.195,.95]
    for bt in times:
        blink=min(blink,curve(t,(0,1),(bt-.071,1),(bt,.045),(bt+.022,.045),(bt+.099,1)))
    smile=.86+.12*arrive-.745*track+.14*reach
    deform[mouth].append((f,lip_vertices(smile)))
    deform[pink_lip].append((f,lip_vertices(smile,True)))
    hair_lag=sin(t*9-.56)*(abs(arrive)+track*.4+reach+arc)
    pose(fringe,f,rot=to_euler(5*hair_lag,4*hair_lag+8*reach,-6*track))
    for s,b in sides:
        ear,lid,brow,glint,small=features[s]
        flutter=sin((t-.085)*pi*3.1+s*.42)*(arrive+reach+arc)
        pose(ear,f,rot=to_euler(-4+3*flutter,-s*(4+4*flutter),s*(5.1-12*track-4.4*flutter-10*arc)))
        pose(lid,f,(.044*glance,-.008-.002*glance,.003-.032*track),scale=(1,.4+.6*blink,blink))
        pose(brow,f,loc=(s*.582,front(.582,.435)-.006,.435+.033*reach+track*(s*.032-.002)),
             rot=to_euler(-21,s*(6+track*27),s*24))
        hh=glance*.012
        pose(glint,f,loc=(-.041+hh,-.063,.071-.009*track))
        hand,knuckles,cuff,sleeve=arms[s]
        if s>0:
            wrist=Vector((.99+arrive*.418+.071*wave+.472*reach-.308*track,
                          -.272-.529*arrive-.179*reach-.547*track,
                          -.183+.863*arrive+.62*reach+.40*track))
            elbow=Vector((.85+.167*arrive+.203*reach+.197*track,-.126-.438*arrive-.268*reach-.36*track,
                          -.043+.106*arrive+.079*reach-.206*track))
            angle=(129-118*arrive+33*wave-71*reach-165*track)
        else:
            wrist=Vector((-.99-.202*arrive-.435*reach-.096*track,-.272+.061*arrive-.275*reach-.158*track,
                          -.183+.067*arrive+.631*reach-.066*track))
            elbow=Vector((-.85-.132*arrive-.226*reach,-.126-.143*arrive-.24*reach-.11*track,
                          -.043+.035*arrive+.157*reach-.032*track))
            angle= -129+3*arrive+77*reach
        axis=(wrist-elbow).normalized()
        pose(cuff,f,wrist,orient(cuff,axis))
        pose(hand,f,wrist-axis*.048,to_euler(3*arrive-9*track,angle,-s*12+s*track*20))
        for idx,k in enumerate(knuckles):
            pose(k,f,rot=to_euler(5+track*27+wave*4,(idx-1)*(11+6*reach+5*arrive),0))
        deform[sleeve].append((f,tube_points(arm_shape(s,wrist,elbow),20,5)))
        lift=kick if s>0 else 0
        pose(feet[s],f,(s*(.384+.096*arc+.056*lift),-.02-.213*lift+.06*arc,.35+.226*lift+.069*arc),
             to_euler(-26*lift+7*arc,s*(4.9*arc+6.3*lift),s*(10+7*lift)))
    up=.091*arrive+.055*wave-.28*track+.199*reach+.064*arc+.017*sway
    pivot=(BASE_GRIP[0]-.015*track+.027*wave-.095*reach,
           BASE_GRIP[1]-.102*arrive-.061*track,BASE_GRIP[2]+up)
    pose(tool,f,pivot,to_euler(-4,23+7*wave+12*track-12*reach,3+6*glance))
    pose(socket,f,pivot)
    deform[trunk].append((f,tube_points(snout(pivot,arrive+reach-track,.066*track),32,6)))


if options.still:
    animate(options.still)
else:
    for f in sorted(set(range(1,sc.frame_end+1,3)) | {144,288,432}):
        animate(f)
for obj,keys in deform.items():
    mesh_keys(obj,keys)
for action in bpy.data.actions:
    for curve in action.fcurves:
        for point in curve.keyframe_points:
            point.interpolation="LINEAR"
sc.frame_set(options.still or 60)
finish(sc,options)
