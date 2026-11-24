from pathlib import Path
import json
import numpy as np
import mujoco
import cv2

ROOT = Path(__file__).resolve().parent
MODEL = ROOT.parents[1] / '.venv/Lib/site-packages/reachy_mini/descriptions/reachy_mini/mjcf/reachy_mini.xml'
measurements = {}
for path in (ROOT / 'references').glob('*.stl'):
    data = path.read_bytes()
    count = int.from_bytes(data[80:84], 'little')
    dtype = np.dtype([('normal','<f4',(3,)),('vertices','<f4',(3,3)),('attr','<u2')])
    vertices = np.frombuffer(data, dtype=dtype, count=count, offset=84)['vertices'].reshape(-1,3)
    measurements[path.name] = {'bounds': [vertices.min(0).tolist(), vertices.max(0).tolist()], 'extents': np.ptp(vertices,axis=0).tolist(), 'units': 'STL unit; interpreted as mm for printable skin'}
model = mujoco.MjModel.from_xml_path(str(MODEL))
model.vis.global_.offwidth = 1200
model.vis.global_.offheight = 1200
model.vis.headlight.ambient[:] = [.4,.4,.4]
data = mujoco.MjData(model)
mujoco.mj_forward(model,data)
points=[]
for i in range(model.ngeom):
    if model.geom_group[i] != 2 or model.geom_type[i] != mujoco.mjtGeom.mjGEOM_MESH:
        continue
    mesh = model.geom_dataid[i]
    v = model.mesh_vert[model.mesh_vertadr[mesh]:model.mesh_vertadr[mesh]+model.mesh_vertnum[mesh]]
    points.append(v @ data.geom_xmat[i].reshape(3,3).T + data.geom_xpos[i])
v = np.concatenate(points)
measurements['stock_robot_visual_mesh_mm'] = {'bounds':(np.array([v.min(0),v.max(0)])*1000).tolist(), 'extents':(np.ptp(v,axis=0)*1000).tolist(), 'pose':'SDK 1.10.0 model reference pose'}
(ROOT/'measurements.json').write_text(json.dumps(measurements,indent=2))
print(json.dumps(measurements,indent=2))
opt=mujoco.MjvOption()
opt.geomgroup[3]=0
with mujoco.Renderer(model, height=1200,width=1200) as renderer:
    for name,azimuth in [('front',180),('three-quarter',145),('side',90)]:
        camera=mujoco.MjvCamera()
        camera.lookat[:]=(v.max(0)+v.min(0))/2
        camera.distance=.6
        camera.azimuth=azimuth
        camera.elevation=-12
        renderer.update_scene(data,camera=camera,scene_option=opt)
        cv2.imwrite(str(ROOT/'references'/f'stock-{name}.png'), cv2.cvtColor(renderer.render(), cv2.COLOR_RGB2BGR))
