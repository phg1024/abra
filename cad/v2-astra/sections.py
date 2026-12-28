"""Orthographic Cycles cuts of the fit-test assembly; all models are in deck coordinates."""
from pathlib import Path
import bpy, sys, math, json
from mathutils import Vector
out=Path(__file__).resolve().parent/'b-relay'
info=json.loads((out/'info.json').read_text())
# tag -> horizontal centre, height centre, width, height
frames={'keys':(3.5,1.5,106,44),'screen':(0,-8,126,35),
        'knob':(-22.5,6.5,62,42),'usb':(40.5,-7,40,25)}
(out/'section'/'frames.json').write_text(json.dumps(frames))
args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
sc.render.engine='CYCLES'
prefs=bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type='METAL'
prefs.get_devices()
for d in prefs.devices:
    d.use=d.type=='METAL'
sc.cycles.device='GPU' if any(d.use for d in prefs.devices) else 'CPU'
sc.cycles.samples=48
sc.cycles.adaptive_threshold=.017
sc.cycles.max_bounces=4
sc.cycles.use_denoising=True
sc.world=bpy.data.worlds.new('lab')
sc.world.use_nodes=True
bg=sc.world.node_tree.nodes['Background']
bg.inputs[0].default_value=(.86,.93,1,1)
bg.inputs[1].default_value=.52
sc.render.film_transparent=True
sc.render.image_settings.file_format='PNG'
sc.render.image_settings.color_mode='RGBA'
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium High Contrast'
def color(h):
    return tuple((int(h[i:i+2],16)/255)**2.2 for i in (0,2,4))+(1,)
matcache={}
def mat(h,is_cut):
    if (h,is_cut) not in matcache:
        m=bpy.data.materials.new(h)
        m.use_nodes=True
        p=m.node_tree.nodes['Principled BSDF']
        col=color(h)
        p.inputs['Base Color'].default_value=col
        p.inputs['Roughness'].default_value=.52
        if is_cut:
            p.inputs['Emission Color'].default_value=col
            p.inputs['Emission Strength'].default_value=.36
        matcache[h,is_cut]=m
    return matcache[h,is_cut]
groups=[
    ('top','343556','FB955D'),
    ('base rim band sole tongue','252941','528FF0'),
    ('pcb screen_pcb','14605D','0B9F8B'),
    ('usb shaft pins M2 grub encoder_pins joints leads case_screws','8096AF','FFC442'),
    ('switch_bottoms switch_tops stabs encoder','34354B','636482'),
    ('sockets smd lcd_back','252633','53556A'),
    ('stems','B17D47','FFC760'),
    ('foam washers gasket','D04F6C','E54576'),
    ('collar comb retainers','8D62D5','946AFF'),
    ('knob','41455D','AD9AFB'),
    ('glass screen','13273B','61CFE5'),
    ('mic','444250','87B1DB'),
    ('core','27213C','2A2753'),
    ('wires','D99026','FFB436'),
    ('feet','353541','414058'),
    ('pointer mic_switch','F6AD3C','F8BF43'),
    ('status_led','D9494F','FF5939')]
colors={n:(a,b) for names,a,b in groups for n in names.split()}
def light(loc,w,power):
    l=bpy.data.lights.new('box','AREA'); l.size=w
    l.energy=power*1e6
    o=bpy.data.objects.new('box',l)
    sc.collection.objects.link(o);o.location=loc
    o.rotation_euler=(-Vector(loc)).to_track_quat('-Z','Y').to_euler()
light((175,-235,205),200,1.85)
light((-85,-130,185),200,1.35)
light((265,110,5),270,1.3)
cam=bpy.data.cameras.new('section');cam.type='ORTHO'
cam.clip_end=1200
view=bpy.data.objects.new('camera',cam)
sc.collection.objects.link(view);sc.camera=view
for tag in args or frames:
    axis,level=info['sections'][tag]
    uc,zc,w,h=frames[tag]
    direction=Vector((1,0,0) if axis=='x' else (0,-1,0))
    centre=Vector((level,uc,zc) if axis=='x' else (uc,level,zc))
    view.location=centre+direction*350
    view.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
    cam.ortho_scale=w
    objs=[]
    for n in info['parts']:
        path=out/'section'/tag/f'{n}.stl'
        if not path.is_file():
            continue
        bpy.ops.wm.stl_import(filepath=str(path))
        o=bpy.context.selected_objects[0]
        objs.append(o)
        col=colors.get(n,('CCD1DD','ECEEFF') if n.startswith('key') else ('333748','838191'))
        for i,c in enumerate(col):
            o.data.materials.append(mat(c,i))
        idx=0 if axis=='x' else 1
        for p in o.data.polygons:
            if abs(p.center[idx]-level)<.0001 and p.normal.dot(direction)>.999:
                p.material_index=1
    sc.render.resolution_x=2200
    sc.render.resolution_y=round(2200*h/w)
    sc.render.resolution_percentage=100
    sc.render.filepath=str(out/'section'/tag/'cut.png')
    bpy.ops.render.render(write_still=True)
    print(tag,sc.render.filepath,flush=True)
    for o in objs:
        bpy.data.objects.remove(o,do_unlink=True)
