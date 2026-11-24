"""Build ASTROBOT in the native SDK head and torso CAD frames (millimetres)."""
from pathlib import Path
import json
import numpy as np
import trimesh
import manifold3d as md
from matplotlib.textpath import TextPath
from matplotlib.font_manager import FontProperties

OUT = Path(__file__).resolve().parents[1]
SDK = OUT.parents[1] / '.venv/Lib/site-packages/reachy_mini/descriptions/reachy_mini/mjcf'
M = md.Manifold
C = md.CrossSection

def stock(name):
    t = trimesh.load_mesh(SDK/'assets'/f'{name}.stl')
    t.apply_scale(1000)
    t.process(validate=True)
    return max(t.split(only_watertight=True), key=lambda p: p.volume)

def solid(t):
    s = M(md.Mesh64(t.vertices, t.faces.astype('uint64')))
    assert s.status() == md.Error.NoError
    return s

def mesh(s):
    a = s.simplify(.00002).to_mesh64()
    return trimesh.Trimesh(a.vert_properties[:,:3],a.tri_verts)

def box(lo,hi):
    return M.cube(np.subtract(hi,lo)).translate(lo)

def rounded(w,h,r):
    return C.square([w-2*r,h-2*r],center=True).offset(r,circular_segments=48)

def front(cs,depth):
    return cs.extrude(depth).rotate([90,0,0])

def slider(length, slack=0):
    # A sideways insertion. Wide root is captured underneath two lips.
    yz = [[-3.8-slack,-slack],[3.8+slack,-slack],
          [2.2+slack,3+slack],[2.2+slack,7],[-2.2-slack,7],[-2.2-slack,3+slack]]
    return C([yz]).extrude(length).transform([[0,0,1,-length/2],[1,0,0,0],[0,1,0,0]])

def text_shape():
    contours=TextPath((0,0),'ASTROBOT',size=4.7,prop=FontProperties(family='DejaVu Sans',weight='bold')).to_polygons()
    return C(contours,md.FillRule.EvenOdd)

def paint_line(points,radius):
    disks=[C.circle(radius,24).translate(p) for p in points]
    return C.batch_boolean([(a+b).hull() for a,b in zip(disks,disks[1:])],md.OpType.Add)

def applique(shape,part):
    hull=part.hull()
    return front(shape,100) ^ (hull.translate([0,-.6,0])-hull.translate([0,.55,0]))

def build():
    front_head,back_head,upper,lower=[solid(stock(n+'_3dprint')) for n in ('head_front','head_back','body_top','body_down')]
    crown=[0,-29,48]
    # Intersect the exterior saddle with an inward-shifted outer envelope.
    # This limits intrusion to 0.55 mm into the existing wall.
    crown_pad=rounded(25,13,2).extrude(12).translate([0,-29,40])-front_head.hull().translate([0,0,-.55])
    cavity=slider(31,.22).translate([5,-29,48])
    helmet=(front_head+crown_pad)-cavity
    xs=np.linspace(-56,56,27)
    brow=paint_line([[x,29-9*(abs(x)/56)**4] for x in xs],1.1)
    helmet+=applique(brow,front_head)
    angle=np.pi/2+np.arange(10)*np.pi/5
    radii=np.tile([18.4,8.6],5)
    star_face=C([np.column_stack((np.cos(angle)*radii,np.sin(angle)*radii))]).offset(1.5,circular_segments=48)
    star=front(star_face,5.8).translate([0,-26.1,69])+slider(17.8).translate(crown)
    star+=box([-2,-31.1,53],[2,-26.9,62])
    # M2 x 6 plastic screw through the front wall into the dovetail key.
    helmet-=front(C.circle(1.1,48),8).translate([0,-29,49.5])
    star-=front(C.circle(.8,40),5.5).translate([0,-28,49.5])
    # Low chest module uses a keyed exposed male rail and a closed-ended
    # female groove on the back of the decorative plate.
    origin=[0,-75.6,-117]
    def chest(s): return s.rotate([90,0,0]).translate(origin)
    mount=front(rounded(25,10,2),10).translate([0,-65.6,-117])-upper.hull().translate([0,.65,0])
    # Neck first, flare outward toward plate for pull-off retention.
    rail=slider(16).rotate([180,0,0]).translate([0,0,4.2])
    with_mount=upper+mount+chest(rail ^ box([-9,-5,-2],[9,5,5]))
    planet=C.circle(5,64)-C.circle(4.1,64)
    orbit=(C.circle(1,64).scale([9,2.4])-C.circle(1,64).scale([8,1.6])).rotate(30)
    with_mount+=applique((planet+orbit).translate([35,-119]),upper)
    # A shallow paint recess around the lower cover.
    cut=box([-85,-85,-172],[85,85,-170.5])-lower.hull().scale([.996,.996,1])
    lower_trim=lower-cut
    plate=rounded(44,18,4).extrude(6.8).translate([0,0,.25])
    groove=slider(33,.23).rotate([180,0,0]).translate([7.7,0,4.2])
    plate-=groove
    text=text_shape()
    xmin,ymin,xmax,ymax=text.bounds()
    plate+=text.extrude(.65).translate([-(xmin+xmax)/2,1.0,6.95])
    for x in (-5,0,5):
        plate+=rounded(1.8,3,.8).extrude(.85).translate([x,-3.5,6.95])
    return {'01_helmet_front':helmet,'02_helmet_rear':back_head,'03_star':star,
            '04_body_upper':with_mount,'05_body_lower':lower_trim,'06_chest_panel':chest(plate)},(front_head,back_head,upper,lower)

def export():
    parts,base=build()
    report={}
    undo={}
    for name,s in parts.items():
        t=mesh(s)
        # Mating plane on bed for the head shells. Torso stays upright.
        angle={'01':-90,'02':90,'03':90,'06':-90}.get(name[:2],0)
        rotation=trimesh.transformations.rotation_matrix(np.deg2rad(angle),[1,0,0])
        t.apply_transform(rotation)
        shift=-t.bounds[0]
        t.apply_translation(shift)
        undo[name]=np.linalg.inv(trimesh.transformations.translation_matrix(shift)@rotation).tolist()
        path=OUT/'STL'/(name+'.stl')
        t.export(path)
        q=trimesh.load_mesh(path)
        report[name]=dict(watertight=q.is_watertight,oriented=q.is_winding_consistent,components=len(q.split(only_watertight=False)),size_mm=q.extents.round(2).tolist(),volume_mm3=round(q.volume,2))
        print(name,report[name],flush=True)
        assert q.is_volume and report[name]['components']==1
    (OUT/'mesh-checks.json').write_text(json.dumps(report,indent=2))
    (OUT/'cad/print-to-part.json').write_text(json.dumps(undo))
if __name__=='__main__': export()
