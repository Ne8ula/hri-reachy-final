"""Offline MuJoCo pose samples. Uses the project's Python environment."""
from pathlib import Path
import json, sys
import xml.etree.ElementTree as ET
import numpy as np, mujoco
from scipy.spatial.transform import Rotation
from reachy_mini.kinematics.analytical_kinematics import AnalyticalKinematics
from reachy_mini.reachy_mini import SLEEP_HEAD_JOINT_POSITIONS
from reachy_mini.utils import create_head_pose
out=Path(__file__).resolve().parents[1]
root=out.parents[1]
sys.path.insert(0,str(root))
from reachy_output import SENTENCE_GESTURES
path=root/'.venv/Lib/site-packages/reachy_mini/descriptions/reachy_mini/mjcf/reachy_mini.xml'
model=mujoco.MjModel.from_xml_path(str(path))
data=mujoco.MjData(model)
ik=AnalyticalKinematics()
xml=ET.parse(path).getroot()
items={}
for body in xml.iter('body'):
    for g in body.findall("geom[@class='visual']"):
        name=g.get('mesh')
        if name not in ('body_top_3dprint','head_front_3dprint','body_foot_3dprint','antenna','antenna_body_3dprint','big_lens_d40','small_lens_d30','lens_cap_d40_3dprint','lens_cap_d30_3dprint','glasses_dolder_3dprint','head_mic_3dprint','stewart_link_rod'): continue
        bid=model.body(body.get('name')).id
        mat=np.eye(4)
        q=np.fromstring(g.get('quat','1 0 0 0'),sep=' ')
        mat[:3,:3]=Rotation.from_quat(q[[1,2,3,0]]).as_matrix()
        mat[:3,3]=np.fromstring(g.get('pos','0 0 0'),sep=' ')*1000
        items[f'{name}/{bid}']=(bid,mat)
def sample():
    d={}
    for key,(bid,mat) in items.items():
        w=np.eye(4);w[:3,:3]=data.xmat[bid].reshape(3,3);w[:3,3]=data.xpos[bid]*1000
        d[key]=(w@mat).tolist()
    return d
neutral=np.r_[ik.ik(np.eye(4)),[.1745,-.1745]]
sleep=np.r_[SLEEP_HEAD_JOINT_POSITIONS,[3.05,-3.05]]
samples=[]
goals=[('neutral',neutral),('sleep',sleep),('wake',neutral)]
for emotion,(pitch,roll,yaw,spread) in SENTENCE_GESTURES.items():
    cmd=ik.ik(create_head_pose(pitch=pitch,roll=roll),body_yaw=np.radians(yaw))
    goals.append((emotion.name,np.r_[cmd,[.1745+spread,-.1745-spread]]))
goals.extend([('pulse',np.r_[ik.ik(create_head_pose(pitch=-8,roll=2,z=4,mm=True)),[.5,-.5]]),('return',neutral)])
for name,target in goals:
    start=data.ctrl.copy()
    for step in range(300):
        data.ctrl[:]=start+(target-start)*min(1,(step+1)/200)
        mujoco.mj_step(model,data)
        if step%30==29: samples.append([name,sample()])
assert np.isfinite(data.qpos).all()
(out/'cad/poses.json').write_text(json.dumps(samples,separators=(',',':')))
