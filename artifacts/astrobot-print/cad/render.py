"""Blender background script. Render the actual delivered STLs."""
import bpy,json
from pathlib import Path
from mathutils import Vector,Matrix
out=Path(__file__).resolve().parents[1]
sdk=out.parents[1]/'.venv/Lib/site-packages/reachy_mini/descriptions/reachy_mini/mjcf/assets'
pose=json.loads((out/'cad/poses.json').read_text())[9][1]
undo=json.loads((out/'cad/print-to-part.json').read_text())
bpy.ops.wm.read_factory_settings(use_empty=True)
def load(path,T,col):
    bpy.ops.wm.stl_import(filepath=str(path));obj=bpy.context.object
    obj.matrix_world=T;obj.color=(*col,1)
    for poly in obj.data.polygons: poly.use_smooth=True
    obj.data.set_sharp_from_angle(angle=.55)
    for color in [col,(1,.30,.035),(.11,.13,.15)]:
        material=bpy.data.materials.new('finish')
        material.diffuse_color=(*color,1)
        obj.data.materials.append(material)
    if path.stem in undo:
        to_part=Matrix(undo[path.stem])
        for poly in obj.data.polygons:
            x,y,z=to_part@poly.center
            idx=0
            if path.stem.startswith('01') and y<-32:
                if abs(x)<57.3 and abs(z-29+9*(abs(x)/56)**4)<1.35:idx=1
            if path.stem.startswith('05') and -172.02<=z<=-170.48:idx=1
            if path.stem.startswith('06') and y<-82.88:idx=1
            poly.material_index=idx
def find(n): return Matrix(next(v for k,v in pose.items() if k.split('/')[0]==n))
for f in sorted((out/'STL').glob('*.stl')):
    i=int(f.name[:2])
    T=find('head_front_3dprint' if i<4 else 'body_top_3dprint')@Matrix(undo[f.stem])
    col=(.96,.71,.045) if i==3 else (.29,.32,.36) if i==6 else (.9,.87,.79)
    load(f,T,col)
for k,v in pose.items():
    n=k.split('/')[0]
    if n in ['head_front_3dprint','body_top_3dprint']:continue
    col=(.87,.85,.79) if n=='head_mic_3dprint' else (.46,.49,.51) if 'rod' in n else (.10,.11,.13)
    load(sdk/(n+'.stl'),Matrix(v)@Matrix.Scale(1000,4),col)
s=bpy.context.scene;s.render.engine='BLENDER_WORKBENCH'
s.display.shading.light='STUDIO';s.display.shading.color_type='MATERIAL'
s.display.shading.show_shadows=True;s.display.shading.show_cavity=True
s.display.shading.cavity_type='WORLD';s.display.shading.background_type='WORLD'
s.world=bpy.data.worlds.new('Backdrop');s.world.color=(.20,.23,.26)
bpy.ops.object.camera_add(location=(560,-340,330))
cam=bpy.context.object;cam.rotation_euler=(Vector((0,0,202))-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.type='ORTHO';cam.data.ortho_scale=465;cam.data.clip_end=3000;s.camera=cam
s.render.resolution_x=900;s.render.resolution_y=1000;s.render.resolution_percentage=100
s.render.filepath=str(out/'Assembled.png');bpy.ops.render.render(write_still=True)
