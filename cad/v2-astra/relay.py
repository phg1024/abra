"""B production-board fit study, called by build.py b. All lengths in mm.
The actual board lives in pcb_fit, the continuous translation test in clearance.
Only parts in print/ are proposed prints. section/ and flat/ contain hardware too.
"""
import hashlib
import json
import math
import os
from pathlib import Path
from itertools import combinations
import numpy as np
import shapely as S
import trimesh
from manifold3d import Manifold, CrossSection, OpType, JoinType
import pcb_fit as P
from clearance import travel


def prism(poly, z0, z1):
    return CrossSection([np.asarray(S.orient_polygons(poly).exterior.coords[:-1])]).extrude(z1-z0).translate((0,0,z0))


def clean(s):
    # Preserve inner surfaces on through bores. Reject islands on printable pieces below.
    assert s.volume()>1e-7, (s.status(),s.bounding_box())
    return s


def save(s,path,check=False):
    s=clean(s)
    parts=s.decompose()
    if len(parts)>1 and any(p.volume()<1e-3 for p in parts):   # zero-volume patches from coplanar booleans
        s=Manifold.compose([p for p in parts if p.volume()>=1e-3])
    if os.environ.get('CORNER_R','0')!='0':
        s=s.simplify(1e-3)   # merge sliver triangles that the STL vertex weld would turn non-manifold
    mesh=s.to_mesh64()
    t=trimesh.Trimesh(mesh.vert_properties[:,:3],mesh.tri_verts)
    t.export(path)
    if check:
        m=trimesh.load_mesh(path)
        result=dict(watertight=bool(m.is_watertight),positive_volume=bool(m.is_volume),
                    bodies=int(m.body_count),bounds_mm=m.bounds.round(5).tolist(),
                    degenerate_faces=int((~m.nondegenerate_faces()).sum()),
                    duplicate_faces=int((~m.unique_faces()).sum()),
                    volume_cm3=round(m.volume/1000,3),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        print(path.name, result['bodies'],result['positive_volume'],result['volume_cm3'],flush=True)
        return result


def rounded_path(points):
    """Fillet the centreline at each kink; dense chords are conservative with the .90 OD allowance."""
    p=np.array(points,dtype=float)
    path=[p[0]]
    for i,(a,b,c) in enumerate(zip(p,p[1:],p[2:])):
        u=b-a; v=c-b
        lu,lv=np.linalg.norm(u),np.linalg.norm(v)
        u/=lu; v/=lv
        angle=math.acos(float(np.clip(u@v,-1,1)))
        if angle<.01:
            continue
        tangent=min(lu*(.70 if i==0 else .49),lv*.49,2.*math.tan(angle/2))
        r=tangent/math.tan(angle/2)
        y=(v-u*(u@v))/math.sin(angle)
        start=b-u*tangent
        for t in np.linspace(0,angle,7):
            path.append(start+r*(u*math.sin(t)+y*(1-math.cos(t))))
    return path+[p[-1]]

def wire_solid(path,r):
    # Constant section tube, parallel-transported frames with planar end faces.
    from manifold3d import Mesh64
    n=16
    d=np.diff(path,axis=0)
    d/=np.linalg.norm(d,axis=1)[:,None]
    verts=[]; faces=[]; basis=np.array([1.,0,0])
    for j,c in enumerate(path):
        tangent=d[0] if j==0 else d[-1] if j==len(path)-1 else d[j]+d[j-1]
        tangent=tangent/np.linalg.norm(tangent)
        basis=basis-(basis@tangent)*tangent
        basis/=np.linalg.norm(basis)
        v=np.cross(tangent,basis)
        for i in range(n):
            a=2*math.pi*i/n
            verts.append(c+r*(basis*math.cos(a)+v*math.sin(a)))
            if j:
                h=(j-1)*n+i; k=(j-1)*n+(i+1)%n
                faces.extend([(h,k,h+n),(k,k+n,h+n)])
    end=n*(len(path)-1)
    for i in range(1,n-1):
        faces.extend([(0,i+1,i),(end,end+i,end+i+1)])
    return Manifold(Mesh64(np.array(verts),np.array(faces,dtype=np.uint64)))

RING_T=1.0   # waist ring wall at the band, mm

def assemble(g):
    L=g.L
    box,cyl,rr,join=g.box,g.cyl,g.rrect,g.join
    world,flat=g.to_world,g.to_flat
    out=g.OUT
    for d in ('print','section'):
        (out/d).mkdir(exist_ok=True)
    top,bottom=g.top,g.bottom
    pt,pb=L.PCB_TOP_Z,g.pcb_bot
    ft=g.floor_z
    scz=g.scr_pcb_top
    sb=scz-L.SCR_PCB_T
    kx,ky=L.KNOB_C
    D=L.DECK_TOP
    report=dict(units='mm, mm3, degrees',source_PCB_sha256=P.digest,
                datum='unrotated deck x right y rear z up; KiCad (X-150,100-Y); shell seam, floor and colour heights are world z',
                type='nominal CAD verification, not physical test',intersections_mm3={},clearance_mm={},sweeps={},print={})
    fail=[]
    def require(label,ok):
        if not ok:
            fail.append(label)
            print('FAIL',label,flush=True)
    def fit(label,a,b,limit=10.):
        assert not a.is_empty() and not b.is_empty(),label
        ix=a^b
        vol=abs(ix.volume())
        report['intersections_mm3'][label]=round(vol,8)
        if vol>1e-5:
            print('CLASH',label,vol,np.round(ix.bounding_box(),4),flush=True)
            fail.append(label)
        d=a.min_gap(b,limit) if vol<1e-5 else -1
        while d>=limit-1e-7:
            limit*=2
            assert limit<=640,label
            d=a.min_gap(b,limit)
        d=round(d,5)
        report['clearance_mm'][label]=d
        return d
    def post(x,y,r,h):
        return flat(world(cyl(60,r,x,y,h-60))^g.inside)
    def tube(x,y,r,inner,z,h):
        return cyl(h,r,x,y,z)-cyl(h+2,inner,x,y,z-1)
    def rounded(w,h,r,x,y,z,d):
        return rr(w,h,r).extrude(d).translate((x,y,z))
    def pair(name,upper,lower):
        result=travel(upper,lower)
        report['sweeps'][name]=result
        print(name,result,flush=True)
        require(name,result['pass_continuous'])
    # Production edge cuts, LED windows (including their corner arcs) and all drills.
    pcb=prism(P.outline,pb,pt)-join([prism(p,pb-.1,pt+.1)
             for p in [q for n,q in P.drills]+P.led_windows])
    assert 12000<pcb.volume()<14000,pcb.volume()
    assert len(P.fp)==118 and len(P.crtyd)==112 and len(P.vias)==762
    assert all(math.dist(P.anchors['H'+str(i+1)],xy)<.002 for i,xy in enumerate(L.PCB_HOLES))
    assert all(math.dist(P.anchors[f'SW{i+1}'],(x,y))<.002 for i,(_,_,x,y,_) in enumerate(L.keys()))
    # South-facing reverse mount LEDs. Show the package inside the board slot;
    # keep the larger full courtyard underneath for the lower shell test.
    lamps=[]; light_map={}
    for i,(_,_,x,y,_) in enumerate(L.keys(),1):
        ref=min((f'D{k}' for k in range(1,16)),key=lambda r:math.dist(P.anchors[r],(x,y-5.08)))
        xy=P.anchors[ref]
        light_map[f'SW{i}']=ref
        assert math.dist(xy,(x,y-5.08))<.002
        lamps.append(box(3.2,2.8,pt-pb-.1,*xy,pb))
    lamp_group=join(lamps)
    led_gap=fit('LED_packages/PCB_windows',lamp_group,pcb)
    # Component keepouts. Use the complete courtyard envelope even for recessed LEDs.
    # J1 has a PCB land envelope AND a protruding barrel tested separately.
    def height(r):
        if r.startswith(('JP','TP')): return .15
        if r=='J1': return 3.36
        if r.startswith('SW'): return 2.3
        if r.startswith('D'): return 1.45 if int(r[1:])>15 else 1.6
        return {'U1':1.2,'U2':2.2,'U6':1.15,'L1':1.4,'Y1':1.1}.get(r,1.5 if r.startswith('U') else 1.1)
    env={r:prism(p,pb-height(r),pb) for r,p in P.crtyd.items()}
    report['01_board']=brd=dict(bounds_flat=P.outline.bounds,size=[100,87.95,L.PCB_T],z=[pb,pt],
        through_drills=len(P.drills),led_windows=len(P.led_windows),fp_count=len(P.fp),
        D1_D15=dict(package_xy=[3.2,2.8],model_depth_typ=1.5,offset=[0,-5.08],window_clearance=led_gap,
                    LED_by_socket=light_map),
        back_courtyards=len(env),vias_excluded=len(P.vias),H={},courtyard_bounds_xy_height_typ={})
    # Board hardware: low head 3.8 x 1.2 and a 4.6 x 0.3 insulating washer on all four.
    m2=[]; washers=[]
    for i,(x,y) in enumerate(L.PCB_HOLES,1):
        name=f'H{i}'
        head=cyl(1.2,1.9,x,y,pt+.3)
        washer=tube(x,y,2.3,1.05,pt,.3)
        screw=head+cyl(6,1,x,y,pt+.3-6)
        m2.append(screw); washers.append(washer)
        pilot=pb-max(pb-7,g.seat_z(x,y,2.2))
        brd['H'][name]=dict(xy=[x,y],post_od=4.6,pilot_d=1.6,pilot_depth=round(pilot,4),
            post_height=round(pb-g.seat_z(x,y,ft),4),screw='M2x6',thread_bite=4.1,tip_reserve=round(pilot-4.1,4),
            head_dh=[3.8,1.2],washer_od_id_t=[4.6,2.1,.3],head_and_washer=1.5,
            deck_gap=fit(name+'/head_to_top',head,top),washer_gap=fit(name+'/washer_to_top',washer,top))
        require(name+'_pilot',pilot>4.5)
        fit(name+'/pilot_core',cyl(6,.79,x,y,pt+.3-6),bottom)
        fit(name+'/head_clearance',head,pcb)
    traces={}
    for seg in P.getall(P.board,'segment'):
        net=P.get(seg,'net',[''])[0]
        if net.startswith('USB_D') and P.get(seg,'layer')==['F.Cu']:
            geom=S.LineString([P.to_xy(*P.num(seg,key)) for key in ('start','end')])
            d=geom.distance(S.Point(P.anchors['H2']))-P.num(seg,'width')[0]/2
            traces[net]=min(traces.get(net,100),round(d,4))
    brd['H']['H2']['trace_edge_to_centre']=traces
    brd['H']['H2']['dielectric_under_head_mm']=.3
    require('H2 trace check',len(traces)==2 and min(traces.values())>1.05)
    # Only H1-H4 locate the PCB. Insertion stops sit below the bare soldermask
    # to allow for layer stair-stepping across the inclined post tops.
    support_gap=.10
    support_z=round(pb-support_gap,5)
    supports=P.find_supports()
    support_data=[]
    for j,(x,y,r) in enumerate(supports,1):
        p=S.Point(x,y)
        ref=f'SW{j}'
        pinmid=np.array(P.anchors[ref])+[-.635,3.81]
        clearance=P.free.boundary.distance(p)-r
        require('bare_land_'+ref,P.free.contains(p) and clearance>=.34 and r>=1.05)
        stem=post(x,y,r,support_z)
        foot=post(x,y,2.1,pb-3.85)
        fillet=Manifold.cylinder(1.1,2.1,r,48).translate((x,y,pb-3.90))
        bottom+=stem+foot+fillet
        z_tip=stem.bounding_box()[5]
        gap=stem.min_gap(pcb,1.)
        # Project the top onto the board to check the available bearing land.
        # There is no contact at rest.
        projected_tip=cyl(.10,r,x,y,pb)
        area=(projected_tip^pcb).volume()/.10
        require('support_'+ref,abs(z_tip-support_z)<1e-5 and abs(gap-support_gap)<1e-5
                and abs(area-projected_tip.volume()/.10)<1e-5)
        support_data.append(dict(socket=ref,xy=[x,y],diameter=2*r,
            z_contact=round(z_tip,5),contact_gap=round(gap,5),
            height=round(z_tip-g.seat_z(x,y,ft),4),bare_land_margin=round(clearance,4),
            nearest_courtyard=round(min(p.distance(o) for o in P.crtyd.values())-r,4),
            pin_mid_distance=round(math.dist(pinmid,(x,y)),4),area_mm2=round(area,3)))
    report['02_supports']=dict(locations=support_data,minimum_land_margin=min(a['bare_land_margin'] for a in support_data),
                max_distance_to_pin_midpoint=max(a['pin_mid_distance'] for a in support_data),
                count=len(support_data),nominal_support_z=support_z,pcb_back_z=pb,
                nominal_gap_mm=support_gap,minimum_gap_mm=min(v['contact_gap'] for v in support_data),
                maximum_gap_mm=max(v['contact_gap'] for v in support_data),
                contact_mm2=0.,projected_land_mm2=round(sum(v['area_mm2'] for v in support_data),3),
                note='H1-H4 seat the PCB. z_contact is the insertion stop top. area_mm2 is projected land, contact_mm2 is at rest.')
    # Debug holes normal to the board, centred on actual pad pairs.
    probes=[]; windows=[]
    report['13_debug']={}
    for tag,refs,w,h in [('BOOT',['JP1'],4.4,3.2),('RESET',['JP2'],4.4,2.6),('SWD',['TP1','TP2'],5.4,2.2)]:
        xy=[p.centroid.coords[0] for r in refs for p in P.pads[r]]
        x,y=np.mean(xy,axis=0)
        hole=rounded(w,h,.85,x,y,-35,35)
        windows.append(hole)
        probeset=join([cyl(25,.35,u,v,pb-25) for u,v in xy])
        probes.append(probeset)
        bottom-=hole
        report['13_debug'][tag]=dict(refs=refs,centre=[x,y],opening=[w,h],targets=xy,
            hole_axis='flat Z',kicad_centres=[[150+P.anchors[r][0],100-P.anchors[r][1]] for r in refs],
            signals=[v[-1] for r in refs for (ref,pin),v in P.pin_names.items() if ref==r],
            kicad_xy=[(u+150,100-v) for u,v in xy],probe_d=.7,
            reach=round(pb-g.seat_z(x,y,0),3),probe_gap=fit(tag+'/probe',probeset,bottom))
    fit('RESET/SWD_web',windows[1],windows[2])
    # Real fastener seating planes instead of a single world-z counterbore.
    fast=[]; foam=[]; report['12_hardware']={'shell':[]}
    for x,y in L.SHELL_SCREWS+L.SCREEN_SCREWS:
        front=(x,y) in L.SHELL_SCREWS
        length=6 if front else L.SCR_SCREW_LEN[0 if y<L.SCR_C[1] else 1]
        seat=g.head_z(x,y)
        end=seat+length
        dz=g.seat_z(x,y,g.SEAM) if front else scz
        radius=1.5 if front else L.SCR_SCREW_R
        rh,hh=(2.75,2.6) if front else L.SCR_SCREW_HEAD
        head=cyl(hh,rh,x,y,seat-hh)
        screw=head+cyl(length,radius,x,y,seat)
        fast.append(screw)
        fit('screw/lower_'+str((x,y)),screw,bottom)
        fit('screw/pilot_core_'+str((x,y)),cyl(length,1.24 if front or L.S35 else 1.04,x,y,seat),top)
        require('screw_bite',end-dz>=2.8 and end<1.8)
        if not front:
            foam.append(tube(x,y,2.8,1.6,g.spacer_top,.25))
        report['12_hardware']['shell'].append(dict(xy=[x,y],thread_mm=2*radius,length=length,
             head_dh=[rh*2,hh],counterbore_d=6.2 if front else 2*L.SCR_SCREW[2],seat_z=seat,
             head_above_bottom=round(world(head).bounding_box()[2],4),engagement=round(end-dz,4),
             min_bite=round(end-dz-(radius*math.tan(L.th) if front else 0),4),
             pilot_d=2.5 if front else L.SCR_SCREW[0],tip_clearance=round(1.8-end,4),blind_skin=1.2))
    feet=join([cyl(1.4,5.0,*L.to_world_pt(x,y,0)[:2],-.41) for x,y in L.FEET])
    report['12_hardware']['feet']=dict(world_xy=[L.to_world_pt(x,y,0)[:2] for x,y in L.FEET],
        quantity=4,pad_dh=[10,1.4],socket_d_depth=[10.4,.99],stand_off=.41)
    fit('feet/bottom',flat(feet),bottom)
    # USB metal barrel; inner detail is for the sections only.
    width,depth,length=L.USB_SHELL
    mouth=L.USB_X+L.USB_NOSE
    def barrel(w,h,l):
        return rr(h,w,h/2-.01).extrude(l).rotate((0,90,0)).translate((mouth-l,L.USB_Y,g.usb_z))
    usb=barrel(width,depth,length)
    usb_open=usb-barrel(8.34,2.56,6.5)
    core=box(5.3,6,.66,mouth-3.35,L.USB_Y,g.usb_z)
    sweep=Manifold.batch_hull([usb,usb.translate((0,0,-45))])
    plug=rounded(16,12.5,1, L.X1+8.2,L.USB_Y,g.usb_z-3.5,7)
    tongue=g.usb_tongue^flat(g.slice_w(g.SEAM+.3,100))
    report['11_usb']=dict(xyz=[L.USB_X,L.USB_Y,g.usb_z],slot=L.USB_SLOT,
        tongue_above_seam_gap=fit('USB/tongue_slot',tongue,top),
        metal_w_h_l=L.USB_SHELL,tongue_side_clearance=L.USB_SLOT_CLEAR,mouth_recess=L.X1-mouth,
        top_sweep_45=fit('USB/closing',sweep,top),bottom_sweep_45=fit('USB/insertion',sweep.translate((0,0,45)),bottom),
        plug_overmould_12_5x7_at_face_plus_0_2=fit('plug/shell',plug,top+bottom))
    # 2.4" display. Four screw seats contact PCB, never the active glass.
    stack=L.SCR_STACK
    lit=box(*L.SCR_LIT,.30,*L.SCR_LIT_C,scz+stack-.3)
    glazing=box(*L.SCR_GLASS,stack,*L.SCR_GLASS_C,scz)
    glass=glazing-lit
    if L.S35:
        # 14-pin header on the right edge, centred front-back, pin 1 toward the keys (photo); its plastic stays under the
        # board and the pins are cut 3 mm below it (as on v1), the wires soldered to those stubs.
        npin=L.SCR_HDR_PINS
        cn=[(L.SCR_HDR_X,L.SCR_C[1]-(npin-1)/2*2.54+2.54*i) for i in range(npin)]   # pin 1 at the front
        hdr_lo=sb-L.SCR_HDR_PLASTIC
        stub_z=hdr_lo-L.SCR_HDR_STUB
    elif L.S20:
        # 8 empty holes on the right edge, pin 1 (GND) at the back; the wires solder straight into them from below
        cn=[(L.SCR_HDR_X,L.SCR_C[1]+L.SCR_HDR_DY+3.5*2.54-2.54*i) for i in range(8)]
    elif L.S28:
        # CN2's 10 holes on the right edge, pin 1 (GND) toward the keys
        cn=[(L.SCR_HDR_X,L.SCR_C[1]-L.SCR_PCB[1]/2+L.SCR_HDR_PIN1+2.54*i) for i in range(10)]
    else:
        cn=[(L.SCR_HDR_X,L.SCR_C[1]+L.SCR_PCB[1]/2-10-2.54*i) for i in range(10)]
    lcd_board=box(*L.SCR_PCB,L.SCR_PCB_T,*L.SCR_C,sb)-join(
         [cyl(4,L.SCR_HOLE_D/2,x,y,sb-1) for x,y in L.SCREEN_SCREWS]+[cyl(4,.5,x,y,sb-1) for x,y in cn])
    if L.S35:
        # back components (SD slot 1.75 measured, the tallest) inside the holes and clear of the header, typ.
        cx_,cy_=L.SCR_C
        lcd_back=join([box(x1-x0,y1-y0,h,cx_+(x0+x1)/2,cy_+(y0+y1)/2,sb-h)
                       for (x0,x1,y0,y1),h in L.SCR_BACK_PARTS.values()])
        lcd_back+=box(2.54,npin*2.54,L.SCR_HDR_PLASTIC,L.SCR_HDR_X,L.SCR_C[1],hdr_lo)-join(
            [cyl(L.SCR_HDR_PLASTIC+2,.5,x,y,hdr_lo-1) for x,y in cn])
    elif L.S20:
        # back parts (LDO, level shifters, backlight transistor; 2.0 tallest, measured) between the holes, clear of the pins
        lcd_back=rounded(51,33,2,*L.SCR_C,sb-2.0,2.0)
    elif L.S28:
        # back parts (typ., one 1.5 drawn): between the spacers, clear of the pins
        lcd_back=rounded(64,40,2,L.SCR_C[0]-1.5,L.SCR_C[1],sb-1.6,1.6)
    else:
        lcd_back=rounded(55,36,2,*L.SCR_C,sb-1.6,1.6)
    pads=join(foam)
    screen=join([lcd_board,glazing,lcd_back])
    report['05_display']=dict(part=L.SCR_PART,pcb=L.SCR_PCB,holes=L.SCREEN_SCREWS,pcb_t=L.SCR_PCB_T,
        board_z=[sb,scz],seat_spacing=round(scz-g.spacer_top,3),clamp_allowance=round(sb-g.spacer_top,3),
        compliant_shim_free=.4,compressed=.25,compression_pct=37.5,glass_max=stack,
        glass_gap=fit('glass/top',glazing,top),glass_size=L.SCR_GLASS,glass_xy=L.SCR_GLASS_C,lit_xy=L.SCR_LIT_C,
        window_xy=L.WIN_C,window=L.WIN,active=L.SCR_LIT,edge_margins=[(L.WIN[i]-L.SCR_LIT[i])/2 for i in (0,1)]*2,
        back_component_keepout_typ=L.SCR_BACK_PARTS if L.S35 else [51,33,2.0] if L.S20 else [64,40,1.6] if L.S28 else [55,36,1.6],cn1_holes_typ=cn,spacer_to_board_edge=round(min(y for x,y in L.SCREEN_SCREWS)-L.SCR_SPACER_R-L.PCB_Y[1],3))
    fit('LCD/lower',screen,bottom)
    fit('LCD/fasteners',screen,join(fast))
    fit('LCD/upper',screen,top)
    fit('LCD/pads',screen,pads)
    fit('LCD/screw_heads_and_pads',join(fast),pads)
    fit('LCD/active_window',box(*L.SCR_LIT,5,*L.SCR_LIT_C,scz+stack),top)
    require('screen alignment',math.dist(L.SCR_LIT_C,L.WIN_C)<.01 and
        report['05_display']['glass_gap']>=.39 and abs(sb-g.spacer_top-.25)<.001)
    # Board-mounted microphone and compressed ring.
    mx,my=L.MIC_C
    gasket=tube(mx,my,2.6,.9,pt,L.MIC_GASKET)
    mic=box(2.65,3.5,1,mx,my-.77,pb-1)
    port=next(p for ref,p in P.drills if ref=='U6')
    vent=cyl(7,.245,mx,my,pb)
    report['10_mic']=dict(pcb_xy=port.centroid.coords[0],deck_xy=L.MIC_C,
        offset=round(port.centroid.distance(S.Point(mx,my)),6),pcb_d=round(port.bounds[2]-port.bounds[0],3),
        deck_d=L.MIC_HOLE_D,foam_od_id=[5.2,1.8],free=1,compressed=L.MIC_GASKET,airpath_gauge_d=.49,
        compression_pct=round(100*(1-L.MIC_GASKET),3),airpath_gap=fit('mic/open_airway',vent,join([pcb,gasket,top])))
    require('mic coaxial',report['10_mic']['offset']<.001 and abs(L.MIC_GASKET-.8)<.001)
    fit('mic/bottom',mic,bottom)
    # Printed push dial. D at the blind end, relieved for the round shaft
    # and the stationary M7 bushing. The roof on the D is the axial stop.
    tip=pt+24.5
    skirt=D+3.8
    stroke=.8
    knob_h=tip+2.4-skirt
    collar=g.collar.translate((0,0,.1))  # 0.10 adhesive layer
    def d_shape(r,cut,lo,hi):
        return cyl(hi-lo,r,kx,ky,lo,120)-box(10,6,hi-lo+2,kx,ky+cut+3,lo-1)
    ec_body=box(12.4,13.2,4.5,kx,ky,pt)+cyl(7,3.5,kx,ky,pt+4.5)
    ec_body-=cyl(8,3.06,kx,ky,pt+4.45)
    ec_leads=[prism(p.buffer(-.14),pb-1.8,pt) for r,p in P.drills if r=='SW16']
    shaft=cyl(6,3,kx,ky,tip-16,120)+d_shape(3,1.5,tip-10,tip)
    shell=Manifold.batch_hull([cyl(.1,15,kx,ky,skirt,180),cyl(.1,15,kx,ky,tip+1,180),
                               cyl(.1,13.7,kx,ky,tip+2.3,180)])
    grooves=[cyl(knob_h-3.7,.6,kx+15.05*math.cos(i*math.pi/24),ky+15.05*math.sin(i*math.pi/24),
                 skirt+1,16) for i in range(48)]
    pointer=rounded(1.1,10,.52,kx,ky+6.8,tip+2.04,.7)
    knob=shell-join(grooves)-pointer-cyl(tip-9.3-skirt+1,4.4,kx,ky,skirt-1,96)-d_shape(3.14,1.64,tip-9.4,tip)
    # Radial M3 tap drill, set screw fitted after seating, facing the D flat.
    def radial(radius,start,length):
        return Manifold.cylinder(length,radius,circular_segments=48).rotate((-90,0,0)).translate((kx,ky+start,tip-5))
    knob-=radial(1.25,1.55,16)
    grubscrew=radial(1.5,1.5,12)-Manifold.cylinder(2, .87, circular_segments=6).rotate((-90,0,0)).translate((kx,ky+12,tip-5))
    pointer=pointer^shell
    knob_down=knob.translate((0,0,-stroke))
    rotation=cyl(knob_h+stroke,15,kx,ky,skirt-stroke,180)
    report['04_encoder']=dict(part='EC11E15244G1',axis=L.KNOB_C,board_to_tip=tip-pt,
        body_size_typ_xy=[12.4,13.2],body_height=4.5,bushing_typ_d_h=[7,7],max_push=stroke,nominal_push=.5,
        shaft_D_length=10,D_d_flat_y_typ=[6,1.5],D_bore_d_flat_y=[6.28,1.64],D_engagement=9.3,
        grub_M3_pilot=2.5,grub_length=12,grub_recess_min=round(15.05-.6-13.5,3),
        screw_flat_contact=fit("dial/grub_shaft",grubscrew,shaft),shaft_pressed_in_bushing=fit("dial/shaft_press",shaft.translate((0,0,-.8)),ec_body),
        base_relief_d_depth=[8.8,round(tip-9.3-skirt,3)],roof_at_pointer=2.04,
        stop_above_skirt=tip-skirt,knob_d_h=[30,knob_h],adhesive=.1,rest_gap=fit('dial/rest',knob,collar),
        pressed_gap=fit('dial/pressed',knob_down,collar),rotating_min=fit('dial/full_rotation',rotation,collar),
        bushing_gap=fit('dial/bushing_pressed',knob_down,ec_body),D_stop=fit('dial/shaft_seated',shaft,knob))
    require('dial clearance',report['04_encoder']['rotating_min']>=1.1)
    fit('EC11/plate',ec_body+shaft,top+collar)
    fit('EC11/leads_PCB',join(ec_leads),pcb)
    fit('EC11/hardware',ec_body,join(m2+washers))
    fit('knob/top',rotation,top)
    fit('knob/D_pressed',shaft.translate((0,0,-stroke)),knob_down)
    fit('knob/grub_tap_gauge',radial(1.24,1.65,15),knob)
    # 10 mm dished cap envelope with shifted top, skirt and stem bosses;
    # printed 2u follows cad/keycap_2u.py, including the 11.938 offset.
    cap_z=D+6.6+.5
    key_travel=4.
    caps=[]; masks=[]; upper_sw=[]; lower_sw=[]; stems=[]; stabs=[]; pins=[]
    def cap(u):
        dw=(u-1)*L.PITCH
        w=11.5+dw
        R=w*w/4+.25
        cutter=Manifold.cylinder(30,R,circular_segments=720).rotate((90,0,0)).translate((0,15,R+9.5))
        outer=Manifold.batch_hull([rounded(18+dw,18,1,0,0,0,.01),rounded(w,14,1.5,0,1.5,9.99,.01)])
        wall=1.2 if u==1 else 1.5
        ceiling=9.5-wall
        inner=Manifold.batch_hull([rounded(18+dw-2*wall,18-2*wall,.5,0,0,-.01,.01),
                                   rounded(w-2*wall,14-2*wall,1.,0,1.5,ceiling,.01)])
        shape=outer-cutter-inner
        if u==2:
            plate=Manifold.batch_hull([rounded(18+dw-3.4,14.6,.5,0,0,-.01,.01),
                       rounded(w-3.4,10.6,.8,0,1.5,ceiling,.01)])
            shape+=plate.trim_by_plane((0,0,1),ceiling-1.6)
        for xx in ([0] if u==1 else [-11.938,0,11.938]):
            b=2 if u==1 else 1
            boss=cyl(8.4-b,2.75,xx,0,b)
            shape+=boss-(box(1.35,4.2,4.1,xx,0,b-.1)+box(4.2,1.35,4.1,xx,0,b-.1))
        return shape
    std,wide=cap(1),cap(2)
    def cross(x,y,z,h):
        return box(4.08,1.26,h,x,y,z)+box(1.26,4.08,h,x,y,z)
    for j,(row,col,x,y,u) in enumerate(L.keys(),1):
        ck=(std if u==1 else wide).translate((x,y,cap_z))
        caps.append(ck)
        masks.append(Manifold.batch_hull([ck,ck.translate((0,0,-key_travel))]))
        lower_sw.append(box(13.9,13.9,5,x,y,pt)-box(4.4,3.6,5.2,x,y-5.08,pt-.1))
        shoulder=Manifold.batch_hull([rounded(15.6,15.6,1,x,y,D,.05),rounded(11.6,11.6,.8,x,y,D+5.15,.05)])
        # Simplified slider pockets accommodate the entire moving cross.
        upper_sw.append(shoulder-cyl(5.4,3.2,x,y,D+.30))
        stems.append(cross(x,y,D+4.6,7.2))
        pins.extend([cyl(3.3,1.9,x,y,pt-3.3),cyl(2.8,.77,x+5.08,y,pt-2.8),cyl(2.8,.77,x-5.08,y,pt-2.8)])
        for dx,dy in [(-3.81,2.54),(2.54,5.08)]:
            pins.append(box(.85,.36,3.5,x+dx,y+dy,pt-3.5))
        if u==2:
            for sign in (-1,1):
                sx=x+sign*L.STAB_DX
                stabs.append(box(6.38,11.8,6.66,sx,y-.62,-1.2)-cyl(5.6,2.95,sx,y,.40))
                stems.append(cross(sx,y,4.7,9.9))
            stabs.append(Manifold.cylinder(2*L.STAB_DX,.75,circular_segments=32).rotate((0,90,0)).translate((x-L.STAB_DX,y-8,-.1)))
            for sign in (-1,1):
                stabs.append(Manifold.cylinder(3.1,.75,circular_segments=32).rotate((-90,0,0)).translate((x+sign*L.STAB_DX,y-8,-.1)))
    stems=join(stems); stabs=join(stabs)
    caps_sweep=join(masks)
    switch=join(upper_sw+lower_sw)
    pressed=join([c.translate((0,0,-key_travel)) for c in caps])
    pin_solids=join(pins)
    fit('MX_insertion/pins_PCB',pin_solids,pcb)
    fit('MX_insertion/pins_LEDs',pin_solids,lamp_group)
    fit('MX_insertion/south_window',switch,lamp_group)
    fit('MX/plate',switch,top)
    fit('MX/shank_radial',join(lower_sw),top)
    fit('2u/stabilizer_plate',stabs,top)
    fit('2u/stabilizer_PCB',stabs,pcb)
    fit('2u/wire_screw_heads',stabs,join(m2+washers))
    fit('2u/stabilizer_switch',stabs,switch)
    fit('caps/pressed_to_housings',pressed,switch+stabs)
    fit('caps/stem_fit',join(caps),stems)
    # Each cross is a constant vertical extrusion longer than its 4 mm travel.
    # The union at the two endpoints therefore covers the entire stroke.
    moving_stems=stems+stems.translate((0,0,-key_travel))
    fit('stems/full_stroke_in_housings',moving_stems,switch+stabs)
    fit('stems/plate',moving_stems,top)
    fit('stems/board',moving_stems,pcb)
    fit('caps/pressed_stem_fit',pressed,stems.translate((0,0,-key_travel)))
    key_dist={(i+1,j+1):round(masks[i].min_gap(masks[j],5),4)
              for i,j in combinations(range(15),2)}
    report['03_keys']=dict(MX_hole=14,body_typ=13.9,ledge_t=L.PLATE_T,stab_ledge_t=1.2,stab_centres=[-L.STAB_DX,L.STAB_DX],
        stab_2u_cut=[6.65,12.30],wire_d_typ=1.5,travel_typ=key_travel,at_rest_skirt_z=cap_z,
        bottom_sizes=[[18,18],[37.05,18]],top_sizes=[[11.5,14],[30.55,14]],offset_y=1.5,
        measured_edge_height=10,centre_height_typ=9.5,top_z=cap_z+10,cap_boss_z_from_skirt=[2,1],
        wall_1u_2u=[1.2,1.5],cap_2u_stab_centres=[-11.938,11.938],stem_plate_t=1.6,
        slider_pockets_typ={'MX_d_zmin':[6.4,3.3],'stabilizer_d_zmin':[5.9,.40]},
        min_1u_1u=min(v for ij,v in key_dist.items() if 14 not in ij),
        min_1u_2u=min(v for ij,v in key_dist.items() if 14 in ij),
        two_u_to_knob=round(masks[13].min_gap(rotation,60),4),
        gap_to_knob=fit('caps/knob_all_travel',caps_sweep,rotation),
        full_travel_gap=fit('caps/plate_all_travel',caps_sweep,top),
        pressed_2u=fit('2u/plate',masks[13],top),
        pitch=L.PITCH,stem_cross_arm_w_length=[1.35,4.2])
    x2,y2=next((x,y) for _,_,x,y,u in L.keys() if u==2)
    # The stabilizer pivots about the long round wire. Bound its vertical float
    # plus ±0.10 transverse play, keeping the actual circular edge near the clip.
    wire_motion=Manifold.batch_hull([
        Manifold.cylinder(2*L.STAB_DX+1.5,.75,circular_segments=96).rotate((0,90,0))
            .translate((x2-L.STAB_DX-.75,y2-8+dy,z)) for dy in (-.1,.1) for z in (-.95,.75)])
    fit('stab_wire_swing/switch',wire_motion,switch)
    report['03_keys']['wire_axis_range_typ']={'dy':[-8.1,-7.9],'z':[-.95,.75]}
    report['03_keys']['SW14_lip_width_min']=.60
    fit('stab_wire_swing/board',wire_motion,pcb)
    fit('stab_wire_swing/top',wire_motion,top)
    fit('stab_wire_swing/M2',wire_motion,join(m2+washers))
    report['03_keys']['wire_swing_envelope']=wire_motion.bounding_box()
    print('keys checked',flush=True)
    # Flanged 3 mm parts: install from below before the screen. A stand-off
    # raises the ALS flange above the display PCB. Its keeper is clipped on
    # the PCB side and scalloped around the *lower* LCD post.
    retainers={}; leads=[]; sensors=[]; cushions=[]; lead_ends={}
    # Light sensor (user, 12-27): a 5 mm LDR (HiLetgo 5528, the one bought) in a 5 mm pocket from below, its face up
    # against the last LDR_SKIN of the deck under the same 2 mm window as before. Disc and lead pitch are typ. (measure
    # it): if the pocket prints tight, run a 5 mm drill up it. A keeper glued under the deck holds the disc up on a 0.3 pad.
    LDR_HOLE, LDR_D, LDR_T, LDR_PITCH, LDR_SKIN, LDR_WINDOW = 5.0, 4.9, 2.0, 3.4, 1.2, 2.0
    x,y=L.ALS_C
    face=D-LDR_SKIN; back=face-LDR_T
    sensor=cyl(LDR_T,LDR_D/2,x,y,back)
    top=top-cyl(face+.01,LDR_HOLE/2,x,y,-.01)
    keeper=cyl(1.5,3.5,x,y,-1.5)                     # 7 across: clear of the back wall's inner fillet
    if back-.3>0:
        keeper+=cyl(back-.3,LDR_HOLE/2-.1,x,y,0)     # a plug up the pocket to the pad
    else:
        keeper-=cyl(.31-back,LDR_HOLE/2,x,y,back-.3)   # the disc stands 0.2 proud of the deck: a recess for it and the pad
    if not (L.STRIP or L.S20):   # 2.4": scalloped round the front-left screen screw's boss
        keeper-=cyl(10,4.12,*L.SCREEN_SCREWS[0],-9)
    pad=cyl(.3,LDR_HOLE/2-.2,x,y,back-.3)
    for n,dy in enumerate((-LDR_PITCH/2,LDR_PITCH/2)):
        cut=cyl(back+3,.53,x,y+dy,-3)
        keeper-=cut
        pad-=cut
        leads.append(cyl(back+5.6,.22,x,y+dy,-5.6))
        lead_ends[('als',n)]=(x,y+dy,-5.6)
    sensors.append(sensor); retainers['als_keeper']=keeper; cushions.append(pad)
    report['07_als']=dict(part='LDR 5528 5 mm (HiLetgo, typ.)',centre=[x,y],pocket_d=LDR_HOLE,window_d=LDR_WINDOW,
        skin_over_face=LDR_SKIN,disc_d_t_typ=[LDR_D,LDR_T],lead_pitch_typ=LDR_PITCH,pad_free_t=.3,keeper=[7.0,1.5,'recessed for the disc' if back-.3<=0 else '+ plug'],
        module_gap=fit('als/module',sensor,screen),
        retainer_module=fit('als/keeper_module',keeper,screen),
        retainer_lower=fit('als/keeper_bottom',keeper,bottom),
        disc_in_hole=fit('als/seat',sensor,top))
    fit('als/keeper_upper',keeper,top)
    for label,(x,y),nose in [('led',L.LED_C,2.8)]:
        is_als=False
        flange_z=nose-4.25
        seat=flange_z-.2
        sensor=(cyl(3.75,1.5,x,y,flange_z+.5)-cyl(2,1.6,x,y,nose-1.5)
                  +g.sphere((x,y,nose-1.5),1.5))+cyl(.5,1.9,x,y,flange_z)
        # Overlap the dome and barrel at the equator.
        body=cyl(-seat+.15,4.1,x,y,seat)
        hole=cyl(flange_z+.5-seat+.2,2.08,x,y,seat-.2)+cyl(nose-seat+.15,1.65,x,y,seat-.15)
        top=(top+body)-hole
        keeper=cyl(2,4.1,x,y,seat-2.10)
        pad=cyl(.3,1.85,x,y,seat-.1)
        if is_als and not (L.STRIP or L.S20):
            limitbox=box(15,18,10,-39.05+7.5,y,-9)
            keeper=keeper-limitbox-cyl(10,4.12,*L.SCREEN_SCREWS[0],-9)
            pad-=limitbox
        for n,dy in enumerate((-.95,.95)):
            cut=cyl(5,.53,x,y+dy,seat-3)
            keeper-=cut
            pad-=cut
            leads.append(cyl(flange_z+5.6,.22,x,y+dy,-5.6))
            lead_ends[(label,n)]=(x,y+dy,-5.6)
        sensors.append(sensor); retainers[label+'_keeper']=keeper; cushions.append(pad)
        report['07_als' if is_als else '08_led']=dict(centre=[x,y],body_od=3,flange_od_t=[3.8,.5],
            envelope_h_typ=4.25,flange_z=[flange_z,flange_z+.5],deck_aperture=2 if is_als else 3.3,
            flange_bore=4.16,body_bore=3.3,shoulder_clearance_radial=.18,keeper_t=2,
            nose_recess=round(D-nose,3),preload_free_t=.5,compressed_t=.3,adhesive_gap=.1,
            lead_pitch_typ=1.9,opaque_sleeve_od=8.2,
            flange_above_display_pcb=round(flange_z-scz,4),
            module_gap=fit(label+'/module',sensor,screen),
            retainer_module=fit(label+'/keeper_module',keeper,screen),
            retainer_lower=fit(label+'/keeper_bottom',keeper,bottom),
            flange_seat=fit(label+'/seat',sensor,top),
            install_gap=fit(label+'/insertion',Manifold.batch_hull([cyl(.5,1.9,x,y,flange_z),cyl(.5,1.9,x,y,flange_z-12)]),top))
        fit(label+'/keeper_upper',keeper,top)
    # SS-12 style saddle with a bonded bottom keeper. The traveller is
    # checked over its full 3 mm stroke, not only at the middle.
    x,y=L.MICSW_C
    rot=L.MICSW_ROT                 # 3.5": turned 90, the lever slides along x
    ca,sa=math.cos(math.radians(rot)),math.sin(math.radians(rot))
    def at(m):                      # local switch frame (travel along +y) to flat
        return m.rotate((0,0,rot)).translate((x,y,0))
    def atp(u,v,w):
        return (x+u*ca-v*sa,y+u*sa+v*ca,w)
    sw_travel=(-3*sa,3*ca,0)
    dz=g.MICSW_DROP                 # switch lowered under a pocket in the deck (build.py)
    pocket_d=g.MICSW_POCKET[2] if g.MICSW_POCKET else 0
    saddle=at(box(8.3,13.4,2+dz,0,0,-1.9-dz)-box(3.9,9,6,0,0,-3-dz))
    top+=saddle
    sw_case=at(box(3.5,8.6,3.5,0,0,-1.7-dz))
    lever=at(rounded(1.6,1.8,.28,0,-1.5,1.8-dz,3.))
    sweep_lever=Manifold.batch_hull([lever,lever.translate(sw_travel)])
    # Slider cap (user 12-25): a printed cap pressed onto the lever, riding 0.3 above the deck. 10 mm long so it
    # covers the 7 mm slot at both ends of the 3 mm stroke. Printed top face down; the socket is open upward.
    # Socket depth reaches 0.2 past the lever tip. Three socket clearances to try (measured lever not known yet).
    cap_gap,cap_h,cap_w,cap_l=.3,2.6,5.6,10.
    cz=L.DECK_TOP-pocket_d+cap_gap
    ox,oy=(x,y) if rot==0 else (0,0)    # unturned: built in place, as before (same bytes on the 2.4")
    def slider_cap(clear):
        body=Manifold.batch_hull([rounded(cap_w,cap_l,1.4,ox,oy-1.5,cz,cap_h-.5),
                                  rounded(cap_w-1,cap_l-1,.9,ox,oy-1.5,cz+cap_h-.01,.01)])   # 0.5 chamfer on the top edge
        socket=rounded(1.6+clear,1.8+clear,.15,ox,oy-1.5,cz-.01,(1.8-dz+3.0+.2)-cz+.01)
        return body-socket if rot==0 else at(body-socket)
    # 12-27: fit010 (the tightest of the first three) was still loose on the user's SS12D00G, so its lever is
    # thinner than 1.6 x 1.8 typ.; a tighter set down to -0.30 (socket 1.3 x 1.5)
    caps_slider={c:slider_cap(c) for c in (.10,.20,.30,0.,-.10,-.20,-.30)}
    cap_sweep=Manifold.batch_hull([caps_slider[.2],caps_slider[.2].translate(sw_travel)])
    fingertip=Manifold.batch_hull([g.sphere(atp(0,dy,12.8),8) for dy in (-1.5,1.5)])
    sw_clip=box(8.3,13.4,2,0,0,-4.-dz)
    sw_pad=box(3.4,8.5,.3,0,0,-2.-dz)
    for idx,dy in enumerate((2.54,0,-2.54)):
        sw_clip-=box(1.55,1.15,5,0,dy,-5-dz)
        sw_pad-=box(1.55,1.15,5,0,dy,-5-dz)
        leads.append(at(box(.8,.4,3.9,0,dy,-5.6-dz)))
        lead_ends['switch',idx]=atp(0,dy,-5.6-dz)
    sw_clip,sw_pad=at(sw_clip),at(sw_pad)
    cushions.append(sw_pad)
    retainers['switch_keeper']=sw_clip
    report['09_slider']=dict(xy=L.MICSW_C,body_typ=[3.5,8.6,3.5],saddle=[3.9,9.0],side_play=.2,
        slot=L.MICSW_SLOT,lever_typ=[1.6,1.8,3.0],throw=3,lever_top=round(4.8-dz,3),proud_over_pocket_floor=1.8,drop=dz,pocket=g.MICSW_POCKET,
        ends_xy=[atp(0,-1.5,0)[:2],atp(0,1.5,0)[:2]],rotation=rot,keeper_t=2,adhesive=.1,preload_free_t=.5,compressed_t=.3,
        slide_min=fit('switch/slider_sweep',top,sweep_lever),finger_gauge_d_typ=16,
        fingertip_clearance=fit('switch/finger_sweep',fingertip,top+screen+caps_sweep+rotation),
        body_gap=fit('switch/saddle',sw_case,top),retainer_gap=fit('switch/keeper',sw_clip,top),
        cap=dict(size=[cap_w,cap_l,cap_h],gap_to_deck=cap_gap,socket_clearances=[.1,.2,.3,0,-.1,-.2,-.3],
                 sweep_gap=fit('switch/cap_sweep',top,cap_sweep),
                 lever_engagement=round(4.8-dz-cz,3),cap_top_above_deck=round(cz+cap_h-L.DECK_TOP,3),covers_slot_at_both_ends=cap_l>=L.MICSW_SLOT[1]+3))
    retain=join(list(retainers.values()))
    fittings=join(sensors+[sw_case,sweep_lever,retain,join(cushions),join(leads)])
    fit('component_leads/retainers',join(leads),retain)
    fit('component_leads/cushions',join(leads),join(cushions))
    fit('retainers/cushions',retain,join(cushions))
    fit('cushions/components',join(cushions),join(sensors+[sw_case]))
    fit('retainers/components',retain,join(sensors+[sw_case]))
    fit('fittings/upper',fittings,top)
    fit('fittings/module',fittings,screen)
    fit('fittings/bottom',fittings,bottom)
    fit('fittings/screws',fittings,join(fast))
    # Reserve a bendable 0.90 OD per wire. The one-piece comb has three
    # grooves, a separate flat bonded lid and compliant pads over the wires.
    race_y=52.
    deck_z=-9.75-(2.7 if L.S35 else 0)   # 3.5": the module sits 2.3 lower and its back parts are 2.0 tall
    wire_z=deck_z+.45
    channel_limits=[-16.4,-8.1,14.3,23.0] if L.S20 else [-16.4,-8.1,15.7,25.2]   # 2.0": the right spacer is closer
    comb_w,comb_x=(41.4,3.3) if L.S20 else (43.6,4.4)
    sill=box(comb_w,4.4,18+deck_z,comb_x,race_y,-18)
    sill=flat(world(sill).trim_by_plane((0,0,1),ft-.5))
    sidewalls=join([box(2,4.4,1.4,x,race_y,deck_z-.15) for x in channel_limits])
    before_clamp=bottom
    bottom+=sill+sidewalls
    lid=box(comb_w,4.4,2,comb_x,race_y,deck_z+1.35)
    strips=join([box(b-a-2.4,4,.45,(a+b)/2,race_y,deck_z+.9) for a,b in zip(channel_limits,channel_limits[1:])])
    fit('clamp/module_back',lid,screen)
    fit('clamp/ledge',lid,bottom)
    # The harness is soldered from the back; only pins 4..11 go to the LCD.
    # Remove header stubs and trim tails. 12 is a live, unconnected pad.
    endpoints={1:lead_ends['als',1],2:lead_ends['als',0],
          14:lead_ends['switch',1],15:lead_ends['switch',0],
          16:lead_ends['led',1],17:lead_ends['led',0]}
    # 3.5": J2 to the module's own pin order (VCC GND CS RST DC SDI SCK LED; typ., check the silkscreen); the light
    # sensor, status light and switch sit in the strip behind the module
    modpin={4:2,5:1,6:7,7:6,8:4,9:5,10:3,11:8} if L.S35 else {n:n-3 for n in range(4,12)}
    if L.STRIP:
        endpoints[15]=lead_ends['switch',2]
    for n in range(4,12):
        endpoints[n]=(*cn[modpin[n]-1],stub_z if L.S35 else sb)
    routes={}; individual={}; solder=[]; harness_meta=[]; cores=[]
    for n,(tx,ty,tz) in endpoints.items():
        xx,yy,net=P.pin_names['J2',str(n)]
        solder.append(cyl(1.25,.74,xx,yy,pb-1.25))
        solder.append(cyl(.7,.55,xx,yy,pt))
        cores.append(cyl(pt-pb,.18,xx,yy,pb))
        if 4<=n<=11 and L.S35:
            solder.append(cyl(1.2,.74,tx,ty,stub_z))          # wire soldered onto the cut pin
            solder.append(cyl(.6,.60,tx,ty,scz))
            cores.append(cyl(scz-stub_z,.32,tx,ty,stub_z))
        elif 4<=n<=11:
            solder.append(cyl(.95,.74,tx,ty,sb-.95))
            solder.append(cyl(.6,.60,tx,ty,scz))
            cores.append(cyl(scz-sb,.18,tx,ty,sb))
        track=({14:15.85,15:17.62,16:19.38,17:21.15} if L.S20 else {14:17.9,15:19.65,16:21.4,17:23.15}).get(n,xx)
        pts=[(xx,yy,pb-1.25),(xx,yy,-7.35),(track,48.65,wire_z),(track,54.4,wire_z)]
        if L.S20 and n==17:
            pts.insert(2,(24.8,45.6,-8.1))   # 2.0": swing left under the board, clear of the front-right spacer
        if L.STRIP:
            # Two layers under the module: runs along y at the comb's height, runs along x 1.3 lower, so crossing
            # wires pass 0.4 apart. The switch pair turns early and comes back along y to its pins.
            lay_b=wire_z-1.3
            if n in (14,15):
                ty_turn=L.STRIP_Y-(3.275 if n==14 else 4.475)   # 3.5": 104.5 / 103.3
                pts.extend([(track,ty_turn,wire_z),(track,ty_turn,lay_b),(tx,ty_turn,lay_b),(tx,ty_turn,wire_z),
                            (tx,ty,wire_z)])
            else:
                pts.extend([(track,ty,wire_z),(track,ty,lay_b),(tx,ty,lay_b)])
        elif L.S20 and n>=14:
            # 2.0": the module's pins 7 / 8 sit level with the 2.4" bends, so these four drop under the LCD runs right
            # after the comb and make their turns down there
            bend=63.0-(n-14)*1.40
            pts[-1]=(track,55.6,wire_z)
            pts.extend([(track,57.2,-11.6),(track,bend,-11.6)])
            if n in (14,15):
                start=35.7+(n-14)*1.8
                far=49.4-(n-14)*2.5
                rear=82-(n-14)*2.6
                pts.extend([(start,bend,-12),(start,rear,-12),(far,rear,-12),(far,ty,-12),(tx,ty,-12)])
            else:
                far=49.6-(n-16)*1.65
                front=40.2+(n-16)*2.7
                near=40.4+(n-16)*3.72
                pts.extend([(far,bend,-11.8),(far,front,-11.8),(near,front,-11.8)])
                if n==17:
                    pts.append((near,ty,-9.25))
                pts.append((tx,ty,-9.25 if n==17 else -11.8))
        elif n<=2:
            # U returns lie below the display, supplying slack for a lifted lid.
            far=-46.8 if n==1 else -49.4
            rear=73 if n==1 else 75.6
            pts.extend([(track,rear,-11.5),(far,rear,-11.5),(far,ty,-11.5),(tx,ty,-11.5)])
        elif n<=11:
            pts.extend([(track,ty,wire_z),(tx,ty,wire_z)])
        else:
            bend=61.2-(n-14)*1.40
            pts[-1]=(track,bend,wire_z)
            if n in (14,15):
                start=35.7+(n-14)*1.8
                far=49.4-(n-14)*2.5
                rear=82-(n-14)*2.6
                pts.extend([(start,bend,wire_z),(start,rear,-12),
                            (far,rear,-12),(far,ty,-12),(tx,ty,-12)])
            else:
                far=49.6-(n-16)*1.65
                front=40.2+(n-16)*2.7
                near=40.4+(n-16)*3.72
                pts.extend([(far,bend,-11.8),(far,front,-11.8),(near,front,-11.8)])
                if n==17:
                    pts.append((near,ty,-9.25))
                pts.append((tx,ty,-9.25 if n==17 else -11.8))
        pts.append((tx,ty,tz))
        routes[n]=rounded_path(pts)
        m=wire_solid(routes[n],.45)
        individual[n]=m
        # Length beyond the straight line to a lid lifted 20 mm (screen stays in lower).
        # Start the free-length tally at the clamp exit, even on the returning legs.
        path=routes[n]
        edges=np.diff(path,axis=0)
        a,b=edges[:-1],edges[1:]
        norm=lambda p:np.linalg.norm(p,axis=1)
        min_radius=min(norm(a)*norm(b)*norm(a+b)/(2*norm(np.cross(a,b))+1.e-12))
        start_idx=next(i for i,q in enumerate(path) if q[1]>54.2)
        ref=(track,54.2,wire_z)
        free_run=math.dist(ref,path[start_idx])+sum(math.dist(u,v) for u,v in zip(path[start_idx:],path[start_idx+1:]))
        rise=0 if 4<=n<=11 else 20
        slack=free_run-math.dist(ref,(tx,ty,tz+rise))
        harness_meta.append(dict(J2=n,net=net,free_run=round(free_run,3),lift=rise,min_radius_est=round(min_radius,3),
              excess_over_chord_at_lift=round(slack,3),target='CN1.'+str(modpin[n]) if 4<=n<=11 else
              'ALS' if n<=2 else 'MIC_SW' if n<16 else 'LED',track_x=track,
              length=round(sum(math.dist(u,v) for u,v in zip(routes[n],routes[n][1:])),3),
              centreline=np.round(routes[n],4).tolist()))
    print('constructed wires',flush=True)
    neighbours=[(round(a.min_gap(b,8),5),i,j) for (i,a),(j,b) in combinations(individual.items(),2)]
    crossing=[(i,j) for d,i,j in neighbours if d<.001]
    for i,j in crossing:
        fit('wire_%d/%d'%(i,j),individual[i],individual[j])
    wires=join(list(individual.values()))
    # Leave the spare switch leg open. Reserve a sleeved joint at each connected leg.
    sleeves={n:cyl(1.8,.68,*endpoints[n][:2],-6.8-(dz if n in (14,15) else 0)) for n in (1,2,14,15,16,17)}
    splices=join(list(sleeves.values()))
    for n,sleeve in sleeves.items():
        others=[m for j,m in individual.items() if j!=n]
        nearest=min(others,key=lambda m:sleeve.min_gap(m,160))
        fit('splice/other_wires_'+str(n),sleeve,nearest)
    fit('splices/module',splices,screen)
    fit('splices/keepers',splices,retain)
    fit('splices/upper',splices,top)
    fit('splices/lower',splices,bottom)
    fit('solder/cores_in_drills',join(cores),pcb+lcd_board)
    joints=join(solder+cores)
    fit('solder/upper',joints,top)
    fit('solder/lower',joints,bottom)
    fit('solder/adjacent',joints,join([fittings,glazing,lcd_back]))
    fit('wires/screen',wires,screen)
    fit('wires/lcd_component_keepout',wires,lcd_back)
    fit('wires/lower_excluding_clamp',wires,before_clamp)
    fit('wires/strain_relief_bottom',wires,sill)
    fit('wires/J2_own_joints',wires,join([cyl(1.25,.74,*P.pin_names['J2',str(n)][:2],pb-1.25) for n in endpoints]))
    fit('wires/hinge_seam',wires,flat((g.outer-g.inner)^g.slice_w(g.SEAM-.5,g.SEAM+.5)))
    fit('harness/lcd_corners',wires,flat(g.spacers))
    fit('wires/fittings',wires,fittings)
    fit('wires/upper',wires,top)
    fit('wires/bottom',wires,bottom)
    fit('wires/board',wires,pcb)
    fit('wires/screw_posts',wires,flat(g.spacers))
    fit('wires/pressure_pad',wires,strips)
    fit('wires/lid',wires,lid)
    fit('wires/comb_walls',wires,sidewalls)
    # Deliberately block the entire corridor between each front spacer and the board.
    rs=L.SCR_SPACER_R
    veto=join([box(2*rs,y-rs-P.outline.bounds[3],36,x,(y-rs+P.outline.bounds[3])/2,-26)
               for x,y in L.SCREEN_SCREWS if y<L.SCR_C[1]])
    no_route_gap=fit('wires/forbidden_0.70_corridors',wires,veto)
    report['06_wiring']=dict(J2_holes=len(P.pads['J2']),connected=sorted(endpoints),open=[12],
        unused_CN1=list(range(9,15)) if L.S35 else [] if L.S20 else [9,10],
        wire_od_typ=.90,core_d_typ=.36,contacts=harness_meta,closest_wires_gap_i_j=min(neighbours),
        min_bend_radius_est=min(v['min_radius_est'] for v in harness_meta),splice_d_h=[1.36,1.8],splice_z=[-6.8,-5.0],
        no_route_gap=no_route_gap,
        J2_12_not_connected=P.pin_names['J2','12'],cn1_pitch_typ=2.54,
        groove_wall_x=channel_limits,lid_size=[43.6,4.4,2],
        groove_widths=[round(b-a-2,3) for a,b in zip(channel_limits,channel_limits[1:])],
        clamp_centre=[4.4,52],clamp_width=4.4,groove_bottom_z=deck_z,wire_centre_z=wire_z,
        lid_under_z=-8.4,foam_free=.7,foam_in_use=.45,compressed_pct=round(100*(1-.45/.7),2),
        lid_bondline=.10)
    # Individual bottom courtyards are tested undiminished. HRO's B.CrtYd extends
    # past the board edge, so also report the seated land vs. the actual barrel.
    print('checking all component envelopes',flush=True)
    require('14 wires and no short',len(individual)==14 and min(neighbours)[0]>.15)
    require('free lengths',min(i['excess_over_chord_at_lift'] for i in harness_meta)>0)
    require('entire drill table',len(P.drills)==112)
    brd['solid_mm3']=round(pcb.volume(),4)
    for name,body in env.items():
        bounds=P.crtyd[name].bounds
        gap=fit('B.CrtYd/'+name,body,bottom,20)
        brd['courtyard_bounds_xy_height_typ'][name]=dict(bounds=bounds,depth=height(name),min_lower_gap=gap)
        if gap<=.0001:
            print('ZERO COURTYARD',name,bounds)
    parts_on_board=join(list(env.values()))
    other_back=join([env[r] for r in env if r!='J1'])
    without_sockets=join([env[r] for r in env if not r.startswith('SW')])
    fit('MX_pins/non_socket_courtyards',pin_solids,without_sockets)
    fit('back_envelopes/M2_screws',parts_on_board,join(m2))
    fit('back_envelopes/case_screws',parts_on_board,join(fast))
    cable=join([wires,joints,strips,lid,splices])
    fit('harness/back_parts',cable,parts_on_board)
    fit('harness/upper_plate',cable,top)
    fit('harness/lower',cable,bottom)
    fit('harness/fasteners',cable,join(fast+m2))
    fit('harness/EC11',cable,ec_body)
    fit('harness/EC11_leads',cable,join(ec_leads))
    fit('harness/USB',cable,usb)
    fit('harness/MX_pins',cable,pin_solids)
    fit('fittings/clamp',fittings,lid+strips)
    fit('debug/probes_back_parts',join(probes),join([p for r,p in env.items() if r not in ('JP1','JP2','TP1','TP2')]))
    fit('debug/probes_base',join(probes),bottom)
    fit('pcb/lower',pcb,bottom)
    fit('pcb/top',pcb,top)
    fit('upper/bottom',top,bottom)
    fit('pcb/module',pcb,screen)
    fit('pcb/mount_screws',pcb,join(m2))
    fit('pcb/shell_screws',pcb,join(fast))
    fit('lower/EC11_pins',bottom,join(ec_leads))
    fit('lower/MX_pins',bottom,pin_solids)
    fit('lower/seat_pads',bottom,pads)
    fit('switches/H_heads',switch,join(m2+washers))
    fit('pcb/upper_devices',pcb,fittings)
    fit('pcb/foam',pcb,gasket)
    fit('upper/foam',top,gasket)
    fit('harness/foam',cable,gasket)
    fit('plate/fastener_heads',top,join(m2+washers))
    fit('pcb/seated_switches',pcb,switch)
    fit('feet/fasteners',flat(feet),join(fast))
    fit('EC11/back_courtyards',join(ec_leads),parts_on_board)
    # The lower and upper subassemblies are separated along the screw axis.
    # Empty space inside a boss is not filled by the sweep algorithm.
    print('testing travel',flush=True)
    pair('pcb_into_lower',pcb,bottom)
    pair('back_components_into_lower',other_back,bottom)
    pair('J1_courtyard_into_lower',env['J1'],bottom)
    pair('USB_into_lower',usb,bottom)
    pair('EC11_into_lower',ec_body+shaft+join(ec_leads),bottom)
    pair('J2_tails_into_lower',joints,bottom)
    pair('routed_harness_into_lower',wires,bottom)
    pair('module_over_harness',screen,wires)
    pair('fittings_over_harness',fittings,wires)
    pair('comb_lid_into_lower',lid,bottom)
    pair('PCB_over_spacers',pcb,flat(g.spacers))
    pair('top_over_bottom',top,bottom)
    pair('top_over_usb',top,usb)
    pair('top_over_ec11',top,ec_body+shaft)
    pair('top_over_board',top,pcb+join(m2+washers))
    pair('top_over_back',top,other_back)
    pair('top_over_gasket',top,gasket)
    pair('top_over_module',top,screen)
    pair('top_over_wireway',top,cable)
    pair('MX_over_H_heads',switch+stabs,join(m2+washers))
    pair('MX_insert',pin_solids+stabs+switch,pcb)
    pair('MX_over_lower',pin_solids+stabs+switch,bottom)
    pair('MX_over_back_other_than_sockets',pin_solids+stabs+switch,without_sockets+lamp_group)
    pair('MX_over_harness',pin_solids+stabs+switch,cable)
    pair('MX_over_encoder',pin_solids+stabs+switch,ec_body+shaft)
    pair('module_into_lower',screen,bottom+pads+lid)
    pair('fittings_over_lower',fittings+splices,bottom+pcb)
    pair('fittings_over_module',fittings+splices,screen)
    pair('dial_install',knob,shaft+ec_body+collar+top)
    require('clearance targets',min(report['clearance_mm'][name] for name in (
        'USB/insertion','USB/closing','USB/tongue_slot','MX/shank_radial','MX_insertion/pins_PCB',
        'caps/pressed_to_housings','stab_wire_swing/top','LED_packages/PCB_windows',
        'wires/forbidden_0.70_corridors','wires/hinge_seam','switch/slider_sweep','debug/probes_base'))>0)
    require('all 15 loaded switches',len(support_data)==15 and len(caps)==15 and len(pins)==75)
    skin=g.slice_w(-20,60)-g.outer+join(g.ribs)
    edge=g.slice_w(0,40)-g.outer
    thick=round(g.inner.min_gap(skin,8),5)
    residual=[]
    for i,(x,y) in enumerate(L.SHELL_SCREWS+L.SCREEN_SCREWS):
        hole=world(cyl(60,3.1 if i<2 else 2.6,x,y,g.head_z(x,y)-60))^g.slice_w(0,7)
        residual.append(round(hole.min_gap(edge,30),4))
    report['14_printability']=dict(general_skin_min=thick,head_to_outside=residual,
        floor=ft,under_foot=ft-.99,nominal_vertical_wall=g.wall,side_flute_depth=.70,
        blind_slot_w_height=[1.85,8.4],behind_flute=g.wall-.7,deck_chamfer_deg=45,
        waist_run_rise_mm=[.55,.60],waist_from_vertical_deg=round(math.degrees(math.atan(.55/.6)),3),
        seam_world_z=g.SEAM,butt_joint_gap=0,tongue_side_clearance=L.USB_SLOT_CLEAR,flange_radial_play=.18,
        floor_to_counterbore_bridge_max=(6.2-3.4)/2,MX_lip=.8,
        shell_angle=L.TILT_DEG,split_heights=[g.foot_z,*g.band_z,g.SEAM],
        bottom_swaps_z_dark=[2,6.2,7,8.8],bottom_swaps_z_light=[2,6.2,8.8],
        bottom_layer_height_example=.2,top_face_down=True,bottom_upright=True,
        exceptions={'MX_ledge':1.5,'stabilizer_lip':1.2,'switch_and_ALS_roof':1.2,'pilot_roof':1.2,
                    'collar':1.3,'dial_pointer_floor':2.04})
    require('wall >=2',min([thick,*residual,ft-.99])>=2)
    report['method']=dict(axis='flat +Z starts separated, moves toward -Z to final pose',
        sweeps='Min signed opposing-face height on overlapping projected triangles. Null = disjoint projections.',
        fits='Euclidean mesh distance and boolean volume. Contact at bearing surfaces, seats, joints and foam is intentional.',
        limits=dict(volume_mm3=1.e-5,axial_mm=1.e-5),
        assumptions='Nominal hardware envelopes. Thread-forming pilots checked with core gauges. Flexible dressing, force, shrinkage and tolerance stacks need bench validation.',
        static_pairs=len(report['clearance_mm']),paths=len(report['sweeps']),
        probes='Real projected drill centres. Debug probes and the acoustic gauge are verification tools only.')
    report['failures']=fail
    (out/'check.json').write_text(json.dumps(report,indent=2))
    print('failed checks',fail,flush=True)
    # Validate the exported single bodies, with Z=0 at the build plate.
    # A rotation, never a mirror, inverts the face of the key deck and dial.
    def down(m):
        return m.rotate((180,0,0))
    # Waist ring (user 12-25): the band and the lip above it (world z 6.2 to the seam) are a separate ring,
    # printed flat in any colour and dropped over the lower shell before the top shell goes on. It rests on
    # the 6.2 ledge and the top shell clamps it at the seam. The bottom shell becomes one colour and loses the
    # 46 degree waist overhang. The ring keeps the band's outer profile; its inner face is vertical.
    zlo,zhi=g.band_z[0],g.SEAM
    ring_in,ring_gap=.55+RING_T,.15
    bw=world(bottom)
    ring=(bw^g.slice_w(zlo,zhi))-g.loft([('base',zlo-1,ring_in),('base',zhi+1,ring_in)])
    # the cut runs 0.4 above the seam so no face lies exactly on the seam plane (the tongue sits further in)
    ring_env=g.loft([('base',zlo,-3),('base',zhi+.4,-3)])-g.loft([('base',zlo-1,ring_in+ring_gap),('base',zhi+1,ring_in+ring_gap)])
    cut=(bw-ring_env)+(bw^g.slice_w(zhi,100))   # the tongue above the seam stays exactly as it was
    report_tongue_loss=round(((bw^g.slice_w(zhi,100)).volume()-(cut^g.slice_w(zhi,100)).volume()),4)
    bottom=flat(max(cut.decompose(),key=lambda p:p.volume()))   # drop zero-volume slivers left on the seam plane
    report['waist_ring']=dict(z=[zlo,zhi],wall_at_band=RING_T,radial_gap=ring_gap,
        shell_wall_behind=round(g.wall-ring_in-ring_gap,3),tongue_volume_removed_mm3=report_tongue_loss,bodies=len(ring.decompose()),
        ring_top_overlap_mm3=round((ring^world(top)).volume(),6),ring_bottom_overlap_mm3=round((ring^world(bottom)).volume(),6))
    print('waist ring',report['waist_ring'],flush=True)
    require('ring clear of shells',report['waist_ring']['ring_top_overlap_mm3']<1e-5
            and report['waist_ring']['ring_bottom_overlap_mm3']<1e-5)
    ring=ring.simplify(1e-4)   # rounded ring edges: drop the sliver facets the arcs leave at the cut planes
    prints={'top_shell':down(top),'bottom_shell':world(bottom),'waist_ring':down(ring),'collar':collar,
            'knob_D6':down(knob),'comb_lid':lid,**retainers,
            **{(f'slider_cap_fit{round(c*100):03d}' if c>=0 else f'slider_cap_fitm{round(-c*100):03d}'):down(m) for c,m in caps_slider.items()}}
    for label,m in prints.items():
        b=m.bounding_box()
        bed=m.translate((-(b[0]+b[3])/2,-(b[1]+b[4])/2,-b[2]))
        entry=save(bed,out/'print'/f'{label}.stl',True)
        entry['placement_translation']=[-(b[0]+b[3])/2,-(b[1]+b[4])/2,-b[2]]
        entry['rotate_x']=180 if label in ['top_shell','knob_D6','waist_ring'] or label.startswith('slider_cap') else L.TILT_DEG if label=='bottom_shell' else 0
        report['print'][label]=entry
        require('print_'+label,entry['positive_volume'] and entry['watertight'] and entry['bodies']==1
                and entry['degenerate_faces']==entry['duplicate_faces']==0)
        if label in ('top_shell','bottom_shell','collar'):
            (out/'stl'/f'{label}.stl').write_bytes((out/'print'/f'{label}.stl').read_bytes())
    # Coloured marks (user 12-25): the debossed Abra mark, its name and the mic glyph as a second body that fills the
    # 0.6 recesses exactly, in the top shell's own print coordinates. Load both files together in Bambu Studio as one
    # object with two parts and give this part the mark colour; the deck prints face down, so the colour sits in the
    # first three 0.2 layers.
    inlay=g.marks.extrude(g.DEBOSS).translate((0,0,L.DECK_TOP-g.DEBOSS))
    b=down(top).bounding_box()
    entry=save(down(inlay).translate((-(b[0]+b[3])/2,-(b[1]+b[4])/2,-b[2])),out/'print'/'top_shell_marks.stl',True)
    entry['overlap_with_top_mm3']=round((inlay^top).volume(),5)
    halo=(g.marks.offset(.3,JoinType.Round)-g.marks).extrude(.2).translate((0,0,L.DECK_TOP-.3))
    entry['deck_round_marks_filled']=round((halo^top).volume()/halo.volume(),4)   # 1.0: flat deck right round them
    entry['load_with']='top_shell.stl (same coordinates: one object, two parts)'
    report['print']['top_shell_marks']=entry
    print('marks',{k:entry.get(k) for k in ('watertight','positive_volume','overlap_with_top_mm3','deck_round_marks_filled','bodies')},flush=True)
    require('print_top_shell_marks',entry['positive_volume'] and entry['watertight'] and entry['overlap_with_top_mm3']<1e-3
            and entry['deck_round_marks_filled']>.999)
    report['01_board']['min_back_clearance']=min(v['min_lower_gap'] for v in brd['courtyard_bounds_xy_height_typ'].values())
    require('positive back clearances',brd['min_back_clearance']>0)
    from inspect_print import inspect
    report['stl_inspection']=inspect(out,report,L)
    require('STL dimensions',report['stl_inspection']['passed'])
    # Small local trials exactly cropped out of the same final shells. These are
    # optional gauges only, never part of the installed assembly.
    trials=out/'print'/'fit-test'
    trials.mkdir(exist_ok=True)
    report['optional_fit_tests']={}
    for tag,envelope in [('keys',(-47.5,10,-40.5,-18)),('screen',(-46,-28,46.5,59)),
                         ('usb',(51.4,58,32,50))]:
        l,r,f,b=envelope
        mask=box(r-l,b-f,60,(r+l)/2,(b+f)/2,-39)
        for side,part in [('top',top),('bottom',bottom)]:
            if tag=='keys' and side=='bottom': continue
            crop=part^mask
            oriented=down(crop) if side=='top' else world(crop)
            x0,y0,z0,x1,y1,_=oriented.bounding_box()
            name=tag+'_'+side
            entry=save(oriented.translate((-(x0+x1)/2,-(y0+y1)/2,-z0)),trials/(name+'.stl'),True)
            entry['flat_xy_crop']=list(envelope)
            report['optional_fit_tests'][name]=entry
            require('trial_'+name,entry['watertight'] and entry['positive_volume'] and entry['bodies']==1
                    and not entry['duplicate_faces'] and not entry['degenerate_faces'])
    report['failures']=fail
    report['passed']=not fail
    (out/'check.json').write_text(json.dumps(report,indent=2))
    if fail:
        raise ValueError(fail)
    # Presentation components: solids used during fitting. Split the underside
    # at actual layer changes; the tongue belongs to the same print.
    print('writing assembly',flush=True)
    ink=g.marks.extrude(.48).translate((0,0,D-.6))
    parts={'top':top,'knob':knob,'pointer':pointer,'grub':grubscrew,'collar':collar,'ink':ink,
      'usb':usb_open,'core':core,'screen':lit,'screen_pcb':lcd_board,'lcd_back':lcd_back,'glass':glass,
      'switch_tops':join(upper_sw),'switch_bottoms':join(lower_sw),'stems':stems,'stabs':stabs,
      'encoder':ec_body,'shaft':shaft,'encoder_pins':join(ec_leads),'pins':pin_solids,
      'pcb':pcb,'sockets':join([env[f'SW{i}'] for i in range(1,16)]),
      'smd':join([m for n,m in env.items() if not n.startswith('SW') and n not in ('U6','J1')]+[lamp_group]),
      'mic':mic,'gasket':gasket,'als':sensors[0],'status_led':sensors[1],'mic_switch':lever,'slider_cap':caps_slider[.2],
      'switch_case':sw_case,'leads':join(leads),'retainers':retain,
      'foam':join(cushions+foam+[strips]),'comb':lid,'joints':joints+splices,'wires':wires,
      'feet':flat(feet),'case_screws':join(fast),'M2':join(m2),'washers':join(washers)}
    for name,lo,hi in [('sole',-1,g.foot_z),('base',g.foot_z,g.SEAM),('tongue',g.SEAM,100)]:
        parts[name]=flat(world(bottom)^g.slice_w(lo,hi))
    parts['band']=flat(ring^g.slice_w(*g.band_z))          # the ring, in its two layer colours
    parts['rim']=flat(ring^g.slice_w(g.band_z[1],g.SEAM))
    for i,m in enumerate(caps):
        parts[f'key{i:02}']=m
    for n,m in parts.items():
        save(m,out/f'flat/{n}.stl')
    # Section definitions: view along -X (rear to the right) or +Y (right is right).
    sections={'keys':('x',L.col_x(1)),'screen':('y',min(y for x,y in L.SCREEN_SCREWS)),
              'knob':('x',kx),'usb':('y',L.USB_Y)}
    for tag,(axis,level) in sections.items():
        folder=out/'section'/tag
        folder.mkdir(exist_ok=True)
        for n,m in parts.items():
            vec,offset=((-1,0,0),-level) if axis=='x' else ((0,1,0),level)
            part=m.trim_by_plane(vec,offset)
            if part.volume()>1.e-6:
                save(part,folder/f'{n}.stl')
    info={'tilt_deg':L.TILT_DEG,'dz':L.DZ,'deck_top':D,'cap_top_z':cap_z+10,
        'keys':[dict(r=r,c=c,x=x,y=y,u=u,label=L.LABELS[(r,c)]) for r,c,x,y,u in L.keys()],
        'lit':L.SCR_LIT,'lit_c':L.SCR_LIT_C,'knob_c':L.KNOB_C,'knob_z':tip+2.4,
        'outline':[-g.xl,g.xl,g.yf,g.yb],'deck_heights':[L.to_world_pt(0,y,D)[2] for y in (g.yf,g.yb)],
        'seam_z':g.SEAM,'band_z':g.band_z,'sole_z':g.foot_z,'parts':list(parts),'sections':sections}
    (out/'info.json').write_text(json.dumps(info,indent=1,ensure_ascii=False))
