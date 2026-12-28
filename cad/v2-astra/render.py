"""Headless Blender 5 Cycles studio. Argument: variant, then optional views.
All dimensions in mm. The scene uses the same meshes as the fit check, with
split layer colours, tampo legends and a sample listening state for the LCD.
"""
import bpy, sys, math, json, os
from pathlib import Path
from mathutils import Vector

HERE=Path(__file__).resolve().parent
variant,*views=sys.argv[sys.argv.index('--')+1:]
# b-light uses exactly the same meshes and cameras as b.
light_b = variant == 'b-light'
scheme = variant
# P2S schemes (12-25): only filament loaded on the printer; same meshes and cameras as b
# per scheme: lip ring under the seam (7.00-8.80) and the panel logo fill
P2S_RIM={'b-p2s-ink':('F0849A','F0849A'),'b-p2s-pink':('F0849A','183C96'),'b-p2s-forest':('161616','F7CC0A'),
         'b-p2s-orange':('161616','F1EFEA'),'b-p2s-bauhaus':('183C96','F1EFEA'),
         'b-p2s-braun':('161616','F1EFEA'),'b-p2s-candy':('183C96','183C96'),
         'b-p2s-melon':('0FA35E','0FA35E'),'b-p2s-bee':('161616','161616'),'b-p2s-navy':('183C96','183C96'),'b-p2s-racing':('161616','E0262E'),'b-p2s-brazil':('183C96','F7CC0A'),'b-p2s-sunset':('183C96','183C96'),'b-p2s-sakura':('161616','F0849A'),'b-p2s-ikea':('183C96','183C96'),'b-p2s-peach':('FB7D1A','FB7D1A'),
         # white top panel (12-25 user asked; needs a new white spool, tray 5 has ~40 g)
         'b-p2s-panda':('161616','161616'),'b-p2s-sky':('F7CC0A','183C96'),'b-p2s-blossom':('F0849A','F0849A'),
         'b-p2s-mint':('0FA35E','0FA35E'),'b-p2s-cream':('FB7D1A','FB7D1A'),
         # more (12-25, user: design freely with the 8 colours, ignore stock)
         'b-p2s-snow':('F1EFEA','183C96'),'b-p2s-redwhite':('E0262E','E0262E'),'b-p2s-vermilion':('161616','F7CC0A'),
         'b-p2s-sailor':('F1EFEA','F1EFEA'),'b-p2s-lime':('F1EFEA','F7CC0A'),'b-p2s-night':('161616','F1EFEA'),
         'b-p2s-strawberry':('F1EFEA','E0262E'),
         # SUNLU Grey and Lavender Purple (12-25 user photo of the boxes; colours approximate until the spools are open)
         'b-p2s-graphite':('161616','FB7D1A'),'b-p2s-lavender':('F1EFEA','F1EFEA'),'b-p2s-violetnight':('161616','F0849A'),
         'b-p2s-mist':('8A8D91','FB7D1A'),'b-p2s-industrial':('8A8D91','F7CC0A'),'b-p2s-dusk':('8A8D91','F1EFEA')}
p2s = variant in P2S_RIM
PAPER_DEPTH=1.6
LED_GLOW=float(os.environ.get('LED_GLOW','140'))
if light_b or p2s:
    variant='b'
    views=views or ['hero','top']
A,B,C=(variant==v for v in 'abc')
OUT=HERE/(dict(a='a-mochi',b='b-relay',c='c-orbit')[variant]+('' if os.environ.get('SCREEN','24')=='24' else '-'+os.environ['SCREEN']))
info=json.loads((OUT/'info.json').read_text())
preview='preview' in views
if preview:
    views.remove('preview')
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
sc.render.engine='CYCLES'
prefs=bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type='METAL'
prefs.get_devices()
for dev in prefs.devices:
    dev.use=(dev.type=='METAL')
sc.cycles.device='GPU' if any(d.use for d in prefs.devices) else 'CPU'
sc.cycles.samples=12 if preview else 96
sc.cycles.adaptive_threshold=.035 if preview else .009
sc.cycles.max_bounces=6
sc.cycles.use_denoising=True
sc.render.use_persistent_data=True
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium High Contrast'
sc.view_settings.exposure=-.57
sc.world=bpy.data.worlds.new('Studio')
sc.world.use_nodes=True
bg=sc.world.node_tree.nodes['Background']
bg.inputs[0].default_value=(.78,.83,.93,1)
bg.inputs[1].default_value=.17*float(os.environ.get('STUDIO','.75' if p2s else '1'))
sc.render.image_settings.file_format='PNG'
sc.render.image_settings.color_mode='RGB'
sc.render.resolution_percentage=46 if preview else 100

def rgb(s):
    vs=[int(s[i:i+2],16)/255 for i in (0,2,4)]
    return tuple(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in vs)+(1,)

def material(name,h,rough=.47,metal=0,light=0,grain=False):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    nt=mat.node_tree
    p=nt.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value=rgb(h)
    p.inputs['Roughness'].default_value=rough
    p.inputs['Metallic'].default_value=metal
    if light:
        p.inputs['Emission Color'].default_value=rgb(h)
        p.inputs['Emission Strength'].default_value=light
    if grain:
        tex=nt.nodes.new('ShaderNodeTexNoise')
        tex.inputs['Scale'].default_value=6
        tex.inputs['Detail'].default_value=2
        tc=nt.nodes.new('ShaderNodeTexCoord')
        nt.links.new(tc.outputs['Object'],tex.inputs['Vector'])
        bump=nt.nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value=.23
        bump.inputs['Distance'].default_value=.042
        nt.links.new(tex.outputs['Fac'],bump.inputs['Height'])
        nt.links.new(bump.outputs['Normal'],p.inputs['Normal'])
    return mat

# shell, base, seam, foot, dial, ring, typing, aux, yes, no, talk, legend, LCD
palette={
    'a':'FBFAFF 546BFA 47A3FB 9E52F2 D4DAFE 9E52F2 FFFFFF D4DAFE 47A3FB E7D4FC 6A5CF5 17142B F7C548',
    'b':'18152B 18152B 47A3FB 0F0D1C 5E5A78 9E52F2 211D38 5E5A78 47A3FB 9E52F2 546BFA EFEDFA F7C548',
    # P2S trays: colours sampled from the user's 12-25 photo of the AMS (white-balanced on the desiccant label, then darkened so the AgX render matches the photo): blue 183C96 (cobalt), green 0FA35E, pink F0849A, orange FB7D1A; black 161616, red E0262E, yellow F7CC0A (golden, not lemon), white F1EFEA (second photo, white-balanced on the white spool)
    'b-p2s-ink':'161616 161616 183C96 161616 161616 F0849A 211D38 5E5A78 47A3FB 9E52F2 546BFA EFEDFA F7CC0A',
    'b-p2s-pink':'F0849A 161616 183C96 161616 161616 183C96 211D38 5E5A78 47A3FB 9E52F2 546BFA EFEDFA F7CC0A',
    # keycaps (bought, not printed) suggested to match each body
    'b-p2s-forest':'0FA35E 0FA35E F7CC0A 161616 161616 FB7D1A F2EEE3 C9D8CF 9BD3AE FB7D1A F7CC0A 161616 F7CC0A',
    'b-p2s-orange':'FB7D1A 161616 F1EFEA 161616 161616 F1EFEA 2A2A2A 5A5A5A 5A5A5A 5A5A5A FB7D1A F2F2F2 FB7D1A',
    'b-p2s-bauhaus':'183C96 183C96 F1EFEA 161616 E0262E F7CC0A F4F1EA D9D4C7 BFD4FF E0262E E0262E 161616 F7CC0A',
    # mixed (12-25): black + orange knob; pink / blue / yellow; watermelon; yellow + black
    'b-p2s-braun':'161616 161616 FB7D1A 161616 FB7D1A F1EFEA 3A3A3A 8A8A8A 8A8A8A 8A8A8A FB7D1A F1EFEA F1EFEA',
    'b-p2s-candy':'F0849A 183C96 F7CC0A 183C96 183C96 F7CC0A F7F3EE F0849A 9EC5FF F0849A 183C96 161616 F7CC0A',
    'b-p2s-melon':'F0849A 0FA35E F1EFEA 0FA35E 161616 F1EFEA F7F3EE F0849A 7FD49B F0849A 0FA35E 161616 F1EFEA',
    'b-p2s-bee':'F7CC0A 161616 FB7D1A 161616 161616 161616 2A2A2A 4A4A4A F7CC0A FB7D1A F7CC0A F1EFEA FB7D1A',
    'b-p2s-navy':'161616 183C96 F1EFEA 183C96 161616 183C96 2A2A2A 183C96 9EC5FF 5A5A5A 183C96 F1EFEA F1EFEA',
    'b-p2s-racing':'161616 161616 E0262E 161616 E0262E 161616 2A2A2A 5A5A5A 5A5A5A E0262E E0262E F1EFEA F1EFEA',
    'b-p2s-brazil':'0FA35E 0FA35E F7CC0A 0FA35E 183C96 F7CC0A F7F3EE F7CC0A 7FD49B F0849A 183C96 161616 F1EFEA',
    'b-p2s-sunset':'FB7D1A 183C96 F1EFEA 183C96 183C96 F1EFEA F7F3EE FB7D1A 9EC5FF FB7D1A 183C96 161616 F1EFEA',
    'b-p2s-sakura':'161616 161616 F0849A 161616 F0849A F1EFEA 2A2A2A F0849A 5A5A5A F0849A F0849A F1EFEA F1EFEA',
    'b-p2s-ikea':'F7CC0A 183C96 F1EFEA 183C96 183C96 F7CC0A F7F3EE 183C96 9EC5FF F7CC0A 183C96 161616 F1EFEA',
    'b-p2s-panda':'F1EFEA 161616 FB7D1A 161616 161616 FB7D1A F7F3EE 5A5A5A 9EC5FF FB7D1A FB7D1A 161616 FB7D1A',
    'b-p2s-sky':'F1EFEA 183C96 F7CC0A 183C96 183C96 F7CC0A F7F3EE 183C96 9EC5FF F7CC0A 183C96 161616 183C96',
    'b-p2s-blossom':'F1EFEA F0849A 183C96 F0849A F0849A 183C96 F7F3EE F0849A 9EC5FF F0849A 183C96 161616 F0849A',
    'b-p2s-mint':'F1EFEA 0FA35E F7CC0A 0FA35E 0FA35E F7CC0A F7F3EE 0FA35E 7FD49B F7CC0A 0FA35E 161616 0FA35E',
    'b-p2s-cream':'F1EFEA FB7D1A 161616 FB7D1A FB7D1A 161616 F7F3EE FB7D1A FFC9A3 FB7D1A FB7D1A 161616 FB7D1A',
    'b-p2s-snow':'F1EFEA F1EFEA 183C96 F1EFEA F1EFEA 183C96 F7F3EE 183C96 9EC5FF 183C96 183C96 161616 183C96',
    'b-p2s-redwhite':'F1EFEA E0262E 161616 E0262E E0262E 161616 F7F3EE E0262E FFC9A3 E0262E E0262E 161616 E0262E',
    'b-p2s-vermilion':'E0262E 161616 F7CC0A 161616 161616 F7CC0A 2A2A2A E0262E F7CC0A E0262E E0262E F1EFEA F7CC0A',
    'b-p2s-sailor':'183C96 F1EFEA E0262E F1EFEA F1EFEA E0262E F7F3EE 183C96 9EC5FF E0262E 183C96 161616 F1EFEA',
    'b-p2s-lime':'0FA35E F1EFEA F7CC0A F1EFEA F1EFEA 0FA35E F7F3EE 0FA35E 7FD49B F7CC0A 0FA35E 161616 F7CC0A',
    'b-p2s-night':'161616 161616 F1EFEA 161616 161616 F1EFEA 2A2A2A 5A5A5A 9EC5FF 5A5A5A 5A5A5A F1EFEA F1EFEA',
    'b-p2s-strawberry':'F0849A F1EFEA E0262E F1EFEA F1EFEA E0262E F7F3EE F0849A FFC9A3 E0262E F0849A 161616 E0262E',
    'b-p2s-graphite':'8A8D91 161616 FB7D1A 161616 161616 FB7D1A F7F3EE 5A5A5A 9EC5FF FB7D1A FB7D1A 161616 FB7D1A',
    'b-p2s-lavender':'9C86D4 F1EFEA F7CC0A F1EFEA F1EFEA F7CC0A F7F3EE 9C86D4 9EC5FF F0849A 9C86D4 161616 F7CC0A',
    'b-p2s-violetnight':'9C86D4 161616 F0849A 161616 161616 F0849A F7F3EE 9C86D4 9EC5FF F0849A 9C86D4 161616 F0849A',
    'b-p2s-mist':'F1EFEA 8A8D91 FB7D1A 8A8D91 8A8D91 FB7D1A F7F3EE 8A8D91 9EC5FF FB7D1A FB7D1A 161616 FB7D1A',
    'b-p2s-industrial':'8A8D91 8A8D91 F7CC0A 8A8D91 161616 F7CC0A F7F3EE 8A8D91 9EC5FF F7CC0A F7CC0A 161616 F7CC0A',
    'b-p2s-dusk':'9C86D4 8A8D91 F1EFEA 8A8D91 8A8D91 F1EFEA F7F3EE 9C86D4 9EC5FF F1EFEA 9C86D4 161616 F1EFEA',
    'b-p2s-peach':'F0849A FB7D1A F1EFEA FB7D1A FB7D1A F1EFEA F7F3EE F0849A FFC9A3 FB7D1A FB7D1A 161616 F1EFEA',
    'c':'B6AEF7 5B50A2 FFA4CC 322854 D8D4F8 6951EB F5F3FF D1BDF8 9FE5DC FFA7C4 7555EF 352652 B496FF'}
shell,base,seam,sole,dial,ring,cap,aux,yes,no,talk,fg,accent=palette['a' if light_b else scheme].split()
dark=material('Black polymer','12141A')
deck=material('Deck',shell,grain=True)
M={'top':deck,'base':material('Base',base,grain=True),'sole':material('Foot',sole),
   'band':material('Seam',seam),'rim':material('Return',base),'tongue':deck,
   'knob':material('Satin aluminium',dial,.315,.86,grain=True),
   'collar':material('Dial scale',ring,.36),'pointer':material('Index',accent if B else fg),
   'visor':material('Fascia','302B58',.32),'ink':material('Mark','546BFA' if A else 'AAA5C7' if B else 'DED9FF'),
   'switch_tops':material('Housing','211D38' if B else 'D4DAFE' if A else '8984A3',.34),
   'glass':material('Black mask','060912',.23,.15),'screen':material('LCD','050B11',.34,.15),
   'status_led':material('Status','FF382A',.2,light=1.8),
   'usb':material('Receptacle','B9C2CE',.31,.85),'mic_switch':material('Slider',seam)}
if B and not light_b:
    # The existing two horizontal layer groups form a blue pinstripe and an indigo lip.
    M['rim']=material('Indigo rim','546BFA')
    if p2s:
        M['knob']=material('PLA knob',dial,.45,0,grain=True)   # printed, not aluminium
    if p2s:
        # the waist ring is one printed piece: band and rim in one colour (the seam colour); RIM=hex tries another
        M['rim']=material('P2S rim',os.environ['RIM']) if os.environ.get('RIM') else M['band']
        if os.environ.get('RIM'): M['band']=M['rim']
        M['ink']=material('P2S mark',P2S_RIM[scheme][1])
    M['mic_switch']=material('Gold slider',accent)
    M['screen']=material('Night LCD','0F0D1C',.34,.15)
    for paint in (deck,M['base'],M['sole']):
        paint.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.22
if light_b:
    M['rim']=M['band']
    M['ink']=material('Blue print','546BFA')
    M['switch_tops']=material('Housing','D4DAFE',.34)
M['screen'].node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.075
if A or light_b:
    # The physical parts are solid colours. Only the LCD uses the continuous
    # Cadabra 135° mark gradient, projected across its actual active area.
    M['pointer']=material('Gold index','E09A1F')
    M['mic_switch']=material('Gold slider',accent)
    nt=M['screen'].node_tree
    p=nt.nodes['Principled BSDF']
    tc=nt.nodes.new('ShaderNodeTexCoord')
    dot=nt.nodes.new('ShaderNodeVectorMath')
    dot.operation='DOT_PRODUCT'
    w,h=info['lit']
    dot.inputs[1].default_value=(w/(w+h),-h/(w+h),0)
    nt.links.new(tc.outputs['Generated'],dot.inputs[0])
    offset=nt.nodes.new('ShaderNodeMath')
    offset.operation='ADD'
    offset.inputs[1].default_value=h/(w+h)
    nt.links.new(dot.outputs['Value'],offset.inputs[0])
    ramp=nt.nodes.new('ShaderNodeValToRGB')
    stops=ramp.color_ramp.elements
    stops[0].color=rgb('47A3FB')
    stops[1].color=rgb('9E52F2')
    stops.new(.5).color=rgb('546BFA')
    nt.links.new(offset.outputs[0],ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'],p.inputs['Emission Color'])
    p.inputs['Emission Strength'].default_value=.85
M['slider_cap']=material('PLA slider cap',ring if p2s else accent,.45)   # printed cap on the mic switch lever
if p2s:
    sw=material('Clear housing','E8ECF2',.25)
    sw.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value=.9
    M['switch_tops']=sw
M['stabs']=M['switch_tops']
M['stems']=M['switch_tops']
root=bpy.data.objects.new('Deck frame',None)
sc.collection.objects.link(root)
root.rotation_euler.x=math.radians(info['tilt_deg'])
root.location.z=info['dz']
keycol=[cap]*15
for index,h in [(4,aux),(9,aux),(10,yes),(11,no),(12,aux),(13,talk),(14,aux)]:
    keycol[index]=h
if A or light_b:
    keycol[4]=accent  # Esc
    keycol[9]='D1E8FE'
    keycol[14]='E7D4FC'
if B and not light_b:
    keycol[4]=accent
    keycol[14]=talk if p2s and scheme not in ('b-p2s-ink','b-p2s-pink') else '6A5CF5'
def jelly(name,h,clear):
    # translucent keycap (frosted PC): the LED under the switch shows through
    mat=material(name,h,.06)   # relegendable caps: glossy clear cover over the paper
    p=mat.node_tree.nodes['Principled BSDF']
    p.inputs['Transmission Weight'].default_value=.96 if clear else .88
    p.inputs['IOR'].default_value=1.49
    p.inputs['Base Color'].default_value=rgb('F4F6FA' if clear else h)
    return mat
for i,h in enumerate(keycol):
    M[f'key{i:02}']=material(f'Key {i+1}',h,.42,grain=True)
    if p2s:
        M[f'key{i:02}']=jelly(f'Key {i+1}',h,True)   # all caps are colourless clear; colour comes from the LEDs
        continue
    if B and not light_b:
        M[f'key{i:02}'].node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.32

key_mesh={}
legends=[]
key_index=None
def place(o,m):
    o.data.materials.append(m)
    o.parent=root
    if key_index is not None:
        legends.append((key_index,o))
    return o

for n in info['parts']:
    bpy.ops.wm.stl_import(filepath=str(OUT/f'flat/{n}.stl'))
    o=place(bpy.context.selected_objects[0],M.get(n,dark))
    if n.startswith('key'):
        key_mesh[int(n[-2:])]=o
    if n.startswith('key') or n in ('top','base','band','rim','sole','knob','collar','visor','tongue','status_led'):
        for poly in o.data.polygons:
            poly.use_smooth=True
        o.data.set_sharp_from_angle(angle=math.radians(33 if not n.startswith('key') else 58))
        if not n.startswith('key'):
            mod=o.modifiers.new('Normals','WEIGHTED_NORMAL')
            mod.keep_sharp=True
            mod.weight=35

# LED backlight (user 12-25: render the light under the clear caps). Function keys keep the firmware's meaning in
# every scheme: approve green, deny red, talk purple, interrupt amber, Esc / next / enter warm white. The eight
# digit keys take one light colour per scheme, picked to sit with the shell (never green or red, so they don't
# read as approve / deny).
LED_FN={'批准':'28C85A','拒绝':'F03C3C','说话':'A040FF','打断':'FF8C00','Esc':'FFE9CF','下一个':'FFE9CF','回车':'FFE9CF'}
LED_DIGIT={'b-p2s-ink':'3C82FF','b-p2s-pink':'FF6FB0','b-p2s-forest':'FFD84A','b-p2s-orange':'FF9A40',
    'b-p2s-bauhaus':'FFD84A','b-p2s-braun':'FF9A40','b-p2s-candy':'FF6FB0','b-p2s-melon':'FF6FB0',
    'b-p2s-bee':'FFC23C','b-p2s-navy':'3C82FF','b-p2s-racing':'FFB03C','b-p2s-brazil':'FFD84A',
    'b-p2s-sunset':'FF9A40','b-p2s-sakura':'FF6FB0','b-p2s-ikea':'3C82FF','b-p2s-peach':'FFA080',
    'b-p2s-panda':'FF9A40','b-p2s-sky':'3C82FF','b-p2s-blossom':'FF6FB0','b-p2s-mint':'FFD84A','b-p2s-cream':'FF9A40',
    'b-p2s-snow':'3C82FF','b-p2s-redwhite':'FFB03C','b-p2s-vermilion':'FFB03C','b-p2s-sailor':'FFE9CF',
    'b-p2s-lime':'FFD84A','b-p2s-night':'FFE9CF','b-p2s-strawberry':'FF6FB0',
    'b-p2s-graphite':'FF9A40','b-p2s-lavender':'FF6FB0','b-p2s-violetnight':'FF6FB0','b-p2s-mist':'FF9A40',
    'b-p2s-industrial':'FFD84A','b-p2s-dusk':'3C82FF'}
def led_colour(k):
    return LED_DIGIT.get(scheme,'3C82FF') if k['label'].isdigit() else LED_FN.get(k['label'],'FFE9CF')
LED_POWER=float(os.environ.get('LED_POWER','3000'))
if p2s:
    for i,k in enumerate(info['keys']):
        g=led_colour(k)
        bpy.ops.mesh.primitive_cylinder_add(radius=2.2 if k['u']==1 else 3.2,depth=.3,
            location=(k['x'],k['y'],info['deck_top']+1.2))
        led=bpy.context.object
        led.data.materials.append(material(f'LED {i+1}',g,light=LED_GLOW))
        led.parent=root
        # the light that fills the cap: one soft point source inside the clear housing / cap cavity
        for dx in ((-9.5,9.5) if k['u']==2 else (0,)):
            pt=bpy.data.lights.new(f'LED light {i+1}','POINT')
            pt.energy=LED_POWER
            pt.color=rgb(g)[:3]
            pt.shadow_soft_size=2.5
            o=bpy.data.objects.new(f'LED light {i+1}',pt)
            sc.collection.objects.link(o)
            o.location=(k['x']+dx,k['y']+1.5,info['cap_top_z']-PAPER_DEPTH-3.5)
            o.parent=root

# Vector legends and LCD artwork. Text baselines centred via actual font bounds.
font=bpy.data.fonts.load('/System/Library/Fonts/Supplemental/'+('Arial Rounded Bold.ttf' if not B else 'DIN Alternate Bold.ttf'))
def text(s,x,y,z,h,m):
    cu=bpy.data.curves.new(s,'FONT')
    cu.body=s
    cu.font=font
    cu.size=10
    cu.align_x='CENTER'
    cu.align_y='CENTER'
    cu.resolution_u=8
    ob=bpy.data.objects.new(s,cu)
    sc.collection.objects.link(ob)
    bpy.context.view_layer.update()
    bb=[Vector(v) for v in ob.bound_box]
    mid=(bb[0]+bb[6])/2
    scale=h/(max(v.y for v in bb)-min(v.y for v in bb))
    ob.scale=(scale,scale,scale)
    ob.location=(x-scale*mid.x,y-scale*mid.y,z)
    place(ob,m)

def bar(x,y,z,w,h,m,r=None):
    r=min(w,h)*.5 if r is None else r
    vs=[]
    for i,(sx,sy) in enumerate([(1,1),(-1,1),(-1,-1),(1,-1)]):
        for j in range(9):
            a=(i+j/8)*math.pi/2
            vs.append((x+(w/2-r)*sx+r*math.cos(a),y+(h/2-r)*sy+r*math.sin(a),z))
    mesh=bpy.data.meshes.new('Tampo')
    mesh.from_pydata(vs,[],[list(range(len(vs)))])
    obj=bpy.data.objects.new('Tampo',mesh)
    sc.collection.objects.link(obj)
    place(obj,m)

def line(pts,width,x,y,z,m):
    cu=bpy.data.curves.new('Stroke','CURVE')
    cu.dimensions='3D'
    cu.bevel_depth=width/2
    cu.bevel_resolution=3
    cu.use_fill_caps=True
    spline=cu.splines.new('POLY')
    spline.points.add(len(pts)-1)
    for p,(u,v) in zip(spline.points,pts):
        p.co=(u,v,0,1)
    ob=bpy.data.objects.new('Stroke',cu)
    sc.collection.objects.link(ob)
    ob.scale.z=.045
    ob.location=(x,y,z)
    place(ob,m)
    for u,v in (pts[0],pts[-1]):
        bar(x+u,y+v,z+.003,width,width,m)

ink=material('Key print',fg)
deep=material('Deep ink','0F0D1C')
ivory=material('Pale ink','FFFFFF' if A or B else 'FFFEF5')
for i,k in enumerate(info['keys']):
    key_index=i if B else None
    x,y,z=k['x'],k['y']+(1.5 if B else 0),info['cap_top_z']+.017
    m=ivory if i==13 else ink
    if p2s:
        lum=sum(w*int(keycol[i][j:j+2],16) for w,j in ((.299,0),(.587,2),(.114,4)))
        m=deep                                # dark print on the clear caps
    elif B and not light_b:
        if keycol[i] in ('F7C548','47A3FB'):
            m=deep
        elif not k['label'].isdigit():
            m=ivory
    def stroke(pts,w=.94):
        line(pts,w,x,y,z,m)
    if k['label'].isdigit():
        text(k['label'],x,y,z,5.25,m)
    elif i==4:
        text('esc',x,y,z,2.8,m)
    elif i==9:
        bar(x,y,z,4.7,4.7,m,.85)
    elif i==10:
        stroke([(-2.9,.05),(-.8,-2.0),(3.0,2.2)],1.1)
    elif i==11:
        stroke([(-2.15,2.15),(2.15,-2.15)],1.05)
        stroke([(-2.15,-2.15),(2.15,2.15)],1.05)
    elif i==12:
        for u in (-1.9,1.5):
            stroke([(u-1,2.2),(u+1.3,0),(u-1,-2.2)])
    elif i==13:
        for j,h in enumerate([1.9,4.4,6.4,3.5,2.0]):
            bar(x-3.6+1.8*j,y,z,1.05,h,m)
    else:
        stroke([(2.9,2.3),(2.9,-.45),(-3,-.45)])
        stroke([(-1,1.6),(-3.1,-.45),(-1,-2.5)])
key_index=None
# Project B's legends down the deck normal onto the actual concave keys.
for idx,o in legends:
    if p2s:
        o.location.z-=PAPER_DEPTH-.03     # printed on the paper insert under the clear cover, not on the cap
        continue
    o.location.z+=.25
    if o.type!='MESH':
        bpy.context.view_layer.objects.active=o
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        bpy.ops.object.convert(target='MESH')
    # Subdivide flat text surfaces before projection; tiny strokes use their
    # original mesh and the cylindrical dish changes only across their width.
    if len(o.data.vertices)<500:
        import bmesh
        bm=bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        long_edges=[e for e in bm.edges if e.calc_length()*o.scale.x>1.]
        if long_edges:
            bmesh.ops.subdivide_edges(bm,edges=long_edges,cuts=4,use_grid_fill=True)
        bm.to_mesh(o.data)
        bm.free()
    sw=o.modifiers.new('Dish','SHRINKWRAP')
    sw.wrap_method='PROJECT'
    sw.use_project_z=True
    sw.use_negative_direction=True
    sw.use_positive_direction=False
    sw.target=key_mesh[idx]
    sw.offset=.027/o.scale.z
# relegendable caps: a paper insert under each clear cover carries the legend and diffuses the LED
if p2s:
    paper=material('Paper insert','FBFBF8',.9)
    pp=paper.node_tree.nodes['Principled BSDF']
    pp.inputs['Transmission Weight'].default_value=.55
    for i,k in enumerate(info['keys']):
        bpy.ops.mesh.primitive_plane_add(size=1,location=(k['x'],k['y']+1.5,info['cap_top_z']+.017-PAPER_DEPTH))
        pl=bpy.context.object
        pl.scale=(11.2+19.05*(k['u']-1),11.2,1)
        lit_paper=paper.copy()   # lit from below by its LED: a faint glow in that colour
        q=lit_paper.node_tree.nodes['Principled BSDF']
        q.inputs['Emission Color'].default_value=rgb(led_colour(k))
        tint=float(os.environ.get('PAPER_TINT','.35'))   # backlit paper takes on the LED colour
        q.inputs['Base Color'].default_value=tuple(a*(1-tint)+b*tint for a,b in zip(rgb('FBFBF8'),rgb(led_colour(k))))
        q.inputs['Emission Strength'].default_value=float(os.environ.get('PAPER_GLOW','3'))
        pl.data.materials.append(lit_paper)
        pl.parent=root
# Voice input mockup within the actual 48.96 x 36.72 active glass.
cx,cy=info['lit_c']
white=material('LCD white','FFFFFF' if A or light_b else 'F4FAFF',light=2.3 if A or light_b else 1.4)
muted=material('LCD mid','88989F',light=.65)
lit=material('LCD accent',accent,light=1.3 if A or light_b else 1.65)
lit2=material('LCD secondary','FC9FC8',light=1.45) if C else white
if B and not light_b:
    # Discrete waveform bars sample the app gradient on the night-mode display.
    stops=[rgb(h)[:3] for h in ('47A3FB','546BFA','9E52F2')]
    wave=[]
    for j in range(25):
        i=int(j>=12)
        t=(j-i*12)/12
        color=tuple((1-t)*x+t*y for x,y in zip(stops[i],stops[i+1]))+(1,)
        m=material(f'Wave {j}','000000',light=2.5)
        m.node_tree.nodes['Principled BSDF'].inputs['Emission Color'].default_value=color
        wave.append(m)
k=info['lit'][0]/48.96          # the mock is drawn for the 2.4" lit area; scaled up on the 3.5"
text('01',cx-18*k,cy+13*k,.018,2.55*k,lit)
text('Abra',cx-8.8*k,cy+13*k,.018,2.7*k,white)
for i in range(4):
    bar(cx+(14+i*1.65)*k,cy+(12.3+i*.27)*k,.018,1*k,(1.2+i*.54)*k,lit)
for j,h in enumerate([1,1.6,2.5,1.5,3.5,6.2,4.6,2.2,5.7,10,13,8,5.5,8,4.5,2.6,4.8,8,6.2,2.5,1.2,3,2.2,1.4,1]):
    bar(cx+(j-12)*1.61*k,cy+.65*k,.018,1.02*k,h*k,wave[j] if B and not light_b else white if A or light_b else lit if j<13 else lit2)
text('Listening',cx,cy-10.6*k,.018,4.15*k,white)

# Softbox set, a broad key, negative space on the metal and a cool rim.
bpy.ops.mesh.primitive_plane_add(size=4000,location=(0,0,-.425 if B else -.035))
floor=bpy.context.object
floor.data.materials.append(material('Sweep','B3B3B5' if A else 'B6BFC1' if B else 'B6B6C4',.82))
def area(name,pos,power,w,h,col=(1,1,1)):
    light=bpy.data.lights.new(name,'AREA')
    light.energy=power*1e6*float(os.environ.get('STUDIO','.75' if p2s else '1'))
    light.shape='RECTANGLE'
    light.size=w
    light.size_y=h
    light.color=col
    o=bpy.data.objects.new(name,light)
    sc.collection.objects.link(o)
    o.location=pos
    o.rotation_euler=(Vector((0,25,14))-Vector(pos)).to_track_quat('-Z','Y').to_euler()
area('Window',(-245,-110,350),5.2,185,255,(1,.954,.9))
area('Edge',(65,320,230),2.4,300,90,(.92,.96,1))
area('Fill',(330,-50,200),1.45,210,340,(.84,.92,1))
area('Strip',(-275,60,85),1.1,50,220)
area('Kicker',(-121,218,320),.85,57,260)

for view in views or ['hero','side','top']:
    cam=bpy.data.cameras.new(view)
    cam.clip_end=5000
    obj=bpy.data.objects.new(view,cam)
    sc.collection.objects.link(obj)
    sc.camera=obj
    target=Vector((0,24.8,5.0))
    if view=='hero':
        size=(1800,1620)
        cam.lens=83
        ray=Vector((.58,-.91,1.04)).normalized()*485
    elif view=='side':
        size=(1800,780)
        cam.type='ORTHO'
        cam.ortho_scale=190
        target=Vector((0,26,21))
        ray=Vector((500,0,21))
    elif view=='top':
        size=(1440,1740)
        cam.type='ORTHO'
        cam.ortho_scale=191
        ray=Vector((0,0,500))
    else:
        raise ValueError(view)
    obj.location=target+ray
    obj.rotation_euler=(0,0,0) if view=='top' else (-ray).to_track_quat('-Z','Y').to_euler()
    sweep=floor.data.materials[0].node_tree.nodes['Principled BSDF']
    sweep.inputs['Emission Color'].default_value=(.84,.84,.86,1)
    sweep.inputs['Emission Strength'].default_value=.48 if view=='side' else 0
    sc.render.resolution_x,sc.render.resolution_y=size
    filename=f'{view}-light.png' if light_b else f'{view}-{scheme[2:]}.png' if p2s else f'{view}.png'
    if os.environ.get('RIM'): filename=filename[:-4]+'-rim'+os.environ['RIM']+'.png'
    sc.render.filepath=str(Path('/tmp')/f'astra-{scheme}-{view}.png' if preview else OUT/filename)
    bpy.ops.render.render(write_still=True)
    print('Rendered',sc.render.filepath,flush=True)
