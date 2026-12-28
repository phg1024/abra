"""Measure fitted surfaces on the binary build-plate STLs, independently of the solids.
Can be run on its own for a read-only inspection, also called from relay.assemble().
"""
import hashlib,json,math
from pathlib import Path
import numpy as np
import trimesh
from manifold3d import Manifold, Mesh64

def inspect(out,report,L):
    measured={}
    tol=.002
    solids={}
    for label,ent in report['print'].items():
        path=out/'print'/(label+'.stl')
        assert hashlib.sha256(path.read_bytes()).hexdigest()==ent['sha256'],path
        mesh=trimesh.load_mesh(path)
        if label=='top_shell_marks':        # many separate strokes, a part of the top shell's print
            assert mesh.is_volume and abs(mesh.bounds[0,2])<tol
            continue
        assert mesh.is_volume and mesh.body_count==1 and abs(mesh.bounds[0,2])<tol
        m=Manifold(Mesh64(np.asarray(mesh.vertices,dtype=float),np.asarray(mesh.faces,dtype=np.uint64)))
        assert m.volume()>0
        # Undo bed centering, then the world offset and tilt or the deck flip.
        m=m.translate(-np.array(ent['placement_translation']))
        if label=='bottom_shell':
            floor=m
            m=m.translate((0,0,-L.DZ))
        solids[label]=m.rotate((-ent['rotate_x'],0,0))
    top=solids['top_shell']; bot=solids['bottom_shell']; knob=solids['knob_D6']
    def ray(s,p,axis,sense=1):
        q=list(p);q[axis]+=sense*80
        hits=s.ray_cast(tuple(p),tuple(q))
        assert hits,(p,axis,sense)
        return hits[0].position[axis]
    def span(s,p,axis):
        return ray(s,p,axis)-ray(s,p,axis,-1)
    def record(tag,v,nominal):
        err=abs(float(v)-nominal)
        measured[tag]=dict(read=round(float(v),5),nominal=round(nominal,5),delta=round(err,6))
        if err>tol:
            print('STL mismatch',tag,v,nominal)
    for j,(_,_,x,y,u) in enumerate(L.keys(),1):
        for a,letter in enumerate('XY'):
            record(f'MX_{j}_{letter}',span(top,(x,y,2.32),a),14)
        for dx,dy in [(7.25,1.15),(-7.25,1.15),(1.15,7.25),(1.15,-7.25)]:
            record(f'MX_{j}_lip_{dx}_{dy}',3-ray(top,(x+dx,y+dy,-1),2),1.5)
        if u==2:
            for s in (-1,1):
                cx=x+s*L.STAB_DX
                record('2u_width_'+str(s),span(top,(cx,y-3,2.51),0),6.65)
                record('2u_lip_'+str(s),3-ray(top,(cx+s*3.6,y-3,-1),2),1.2)
    for tag,h in report['01_board']['H'].items():
        x,y=h['xy']
        record(tag+'_top',ray(bot,(x+1.3,y,0),2,-1),-3.60)
        record(tag+'_pilot',span(bot,(x,y,-4.25),0),1.60)
        record(tag+'_depth',-3.60-ray(bot,(x,y,-3.5),2,-1),7.)
        record(tag+'_stack_room',ray(top,(x+1.1,y,-2.),2)+2,2.)
    for item in report['02_supports']['locations']:
        x,y=item['xy']
        record(item['socket']+'_post_z',ray(bot,(x,y,0),2,-1),-3.70)
        # Measure width just below the insertion stop, clear of the new gap.
        record(item['socket']+'_post_od',span(bot,(x,y,-3.8),0),item['diameter'])
    x,y=L.KNOB_C
    record('dial_D_X',span(knob,(x,y,16),0),6.28)
    record('dial_D_flat',ray(knob,(x,y,16),1)-y,1.64)
    record('dial_axial_stop',ray(knob,(x,y,7),2)+2,24.50)
    record('dial_D_depth',22.5-ray(knob,(x+3.7,y,7),2),9.30)
    record('dial_relief',span(knob,(x,y,8),0),8.8)
    record('dial_M3_tap',span(knob,(x,y+6,17.5),0),2.50)
    record('dial_push_gap',ray(knob,(x+12,y,5),2)-.8-ray(solids['collar'],(x+12,y,6),2,-1),1.6)
    for j,(x,y) in enumerate(L.SCREEN_SCREWS):
        zp=report['05_display']['board_z'][1]-.6        # between the spacer and the post (-3.5 on the 2.4")
        dx=(2.3 if x>L.SCR_C[0] else -2.3) if L.S35 else 1.78   # 3.5": outboard, past the M3 clearance and off the post's flat
        record('screen_stack_'+str(j),ray(top,(x+dx,y,zp),2)-ray(bot,(x+dx,y,zp),2,-1),report['05_display']['seat_spacing'])
    for i,v in enumerate(L.WIN):record('screen_window_'+'XY'[i],span(top,(*L.WIN_C,.2),i),v)
    for j,hw in enumerate(report['12_hardware']['shell']):
        x,y=hw['xy'];seat=hw['seat_z']
        record('case_pilot_'+str(j),span(top,(x,y,1.2),0),hw['pilot_d'])
        record('case_recess_'+str(j),span(bot,(x,y,seat-.75),0),hw['counterbore_d'])
        record('case_seat_'+str(j),ray(bot,(x+2.05,y,seat-1),2),seat)
    for i,(x,y) in enumerate(report['12_hardware']['feet']['world_xy']):
        record('pad_pocket_'+str(i),ray(floor,(x,y,-1),2),.99)
    x,y=report['07_als']['centre']                     # 5 mm LDR: its pocket, the 2 mm window over it, a lead hole
    record('07_als_pocket',span(top,(x,y,1.0),0),report['07_als']['pocket_d'])
    record('07_als_window',span(top,(x,y,2.53),0),report['07_als']['window_d'])
    record('07_als_lead',span(solids['als_keeper'],(x,y+report['07_als']['lead_pitch_typ']/2,-1.2),0),1.06)
    for k in ('08_led',):
        x,y=report[k]['centre']
        record(k+'_nose',span(top,(x,y,2.53),0),report[k]['deck_aperture'])
        z=sum(report[k]['flange_z'])/2
        record(k+'_flange',span(top,(x,y,z),0),4.16)
        keeper=solids[k.split('_')[1]+'_keeper']
        record(k+'_lead',span(keeper,(x,y+.95,z-1.5),0),1.06)
    x,y=L.MICSW_C
    dz=report['09_slider'].get('drop',0)      # switch lowered under a cap pocket: probe the slot below the pocket floor
    turned=int(round(L.MICSW_ROT/90))%2                 # 3.5": slot turned 90 (sliding along x)
    for a,dim in enumerate(L.MICSW_SLOT):record('lever_slot_'+'XY'[a],span(top,(x,y,2.3-dz),a^turned),dim)
    record('lever_keeper',span(solids['switch_keeper'],(x,y,-3-dz),turned),1.55)
    x,y=L.MIC_C
    record('acoustic_path',span(top,(x,y,.5),0),1.)
    record('gasket_height',ray(top,(x+1.2,y,-2),2)+2,.80)
    x,y,z=54.2,41.,-5.28
    record('USB_W',span(top,(x,y,z),1),9.4)
    record('USB_H',ray(top,(x,y,z),2)-ray(bot,(x,y,z),2,-1),3.7)
    record('USB_side_play',ray(top,(x,y,z-2.3),1)-ray(bot,(x,y,z-2.3),1),.20)
    cz=report['06_wiring']['groove_bottom_z']+.55        # -9.2 on the 2.4"
    for x,v in zip((-12,4,20),(6.3,20.4,6.7) if L.S20 else (6.3,21.8,7.5)):   # 2.0": narrower right channel
        record('comb_width_'+str(x),span(bot,(x,52,cz),0),v)
        record('comb_height_'+str(x),ray(solids['comb_lid'],(x,52,cz),2)-ray(bot,(x,52,cz),2,-1),1.35)
    for tag,w in report['13_debug'].items():
        for i,nom in enumerate(w['opening']):
            p=(*w['centre'],-3.6-w['reach']+1.4)
            record(tag+'_window_'+'XY'[i],span(bot,p,i),nom)
    result=dict(tolerance_mm=tol,count=len(measured),max_abs_error_mm=max(e['delta'] for e in measured.values()),
                passed=all(e['delta']<=tol for e in measured.values()),measurements=measured)
    print('STL dimensions:',len(measured),'maximum absolute error',result['max_abs_error_mm'])
    return result

if __name__=='__main__':
    import sys
    wd=Path(__file__).resolve().parent
    sys.path.insert(0,str(wd.parent/'v2'))
    import layout
    out=wd/('b-relay' if layout.SCREEN=='24' else 'b-relay-'+layout.SCREEN)
    snapshot=json.loads((out/'check.json').read_text())
    result=inspect(out,snapshot,layout)
    assert result['passed']
    if 'stl_inspection' in snapshot: assert result==snapshot['stl_inspection']
