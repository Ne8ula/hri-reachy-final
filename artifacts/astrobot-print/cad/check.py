"""Validate printable additions against actual SDK pose transforms (mm)."""
from build import *
from scipy.spatial.transform import Rotation
import xml.etree.ElementTree as ET
parts,base=build()
h,r,star,upper,lower,panel=parts.values()
star_screw=front(C.circle(1,48),6).translate([0,-29.5,49.5])+front(C.circle(2.1,48),1.7).translate([0,-35.5,49.5])
head_new=(h-base[0])+star+star_screw
torso_new=(upper-base[2])+panel
def overlap(a,b): return max(0.,(a^b).volume())

def family(p,n):
    return [np.array(v) for k,v in p.items() if k.split('/')[0]==n]

def at(s,mat): return s.transform(mat[:3])

checks={}
checks['seated_star_and_panel_overlap_mm3']=[overlap(h,star),overlap(upper,panel)]
checks['sliding_insertion_max_overlap_mm3']=[
    max(overlap(s.translate([sign*x,0,0]),fixed) for x in np.arange(0,53,.5))
    for s,fixed,sign in [(star,h,1),(panel,upper,-1)]]
samples=json.loads((OUT/'cad/poses.json').read_text())
checks['pose_samples']=len(samples)
checks['pose_groups']=list(dict.fromkeys(t for t,p in samples))
stock_head=M.batch_boolean([*base[:2],solid(stock('head_mic_3dprint'))],md.OpType.Add)
stock_body=base[2]+base[3]
antennas={n:M.hull_points(stock(n).vertices) for n in ('antenna','antenna_body_3dprint')}
results={}
for tag,p in samples:
    H=family(p,'head_front_3dprint')[0];B=family(p,'body_top_3dprint')[0]
    rel=np.linalg.inv(B)@H
    values=[overlap(at(head_new,rel),stock_body+torso_new),overlap(at(stock_head,rel),torso_new)]
    for n,obstacle in antennas.items():
        for T in family(p,n):
            values.extend([overlap(at(obstacle,np.linalg.inv(H)@T),head_new),overlap(at(obstacle,np.linalg.inv(B)@T),torso_new)])
    results[tag]=max(results.get(tag,0),*values)
checks['max_new_interference_mm3_by_group']=results
# All angular positions of both antennas against the star and its mount.
bodytree=ET.parse(SDK/'reachy_mini.xml').getroot()
def frame(e):
    T=np.eye(4); q=np.fromstring(e.get('quat','1 0 0 0'),sep=' ')
    T[:3,:3]=Rotation.from_quat(q[[1,2,3,0]]).as_matrix()
    T[:3,3]=1000*np.fromstring(e.get('pos','0 0 0'),sep=' ');return T
head_inv=np.linalg.inv(frame(bodytree.find(".//geom[@mesh='head_front_3dprint']")))
swept=[]
for hinge in ('right_antenna','left_antenna'):
    node=next(b for b in bodytree.iter('body') if b.find(f"joint[@name='{hinge}']") is not None)
    mount=head_inv@frame(node)
    for n in antennas:
        g=node.find(f"geom[@mesh='{n}']")
        t=stock(n);t.apply_transform(frame(g))
        profile=np.c_[np.linalg.norm(t.vertices[:,:2],axis=1),t.vertices[:,2]]
        cs=C.hull_points(np.vstack([profile,[0,profile[:,1].min()],[0,profile[:,1].max()]])).offset(2.05,circular_segments=64)
        cs=cs^C.square([400,800]).translate([0,-400])
        swept.append(overlap(at(cs.revolve(256),mount),head_new))
checks['full_antenna_sweep_vs_crown_with_2mm_margin_mm3']=swept
checks['stock_head_seam_mesh_overlap_mm3']=overlap(*base[:2])
checks['stock_torso_seam_mesh_overlap_mm3']=overlap(*base[2:])
checks['new_seam_overlap_mm3']=[overlap(h,r),overlap(upper,lower)]
checks['net_added_head_plastic_cm3']=(h.volume()-base[0].volume()+star.volume())/1000
(OUT/'clearance-checks.json').write_text(json.dumps(checks,indent=2))
print(json.dumps(checks,indent=2),flush=True)
assert max(*swept,*results.values(),*checks['seated_star_and_panel_overlap_mm3'],*checks['sliding_insertion_max_overlap_mm3'])<.001
