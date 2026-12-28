"""Read only the production board's mechanics, not an inferred placement list.
KiCad saves pad angles absolute; the positions and fp drawing data are local
with the bottom flip already applied. Transform y down to y up before rotation.
"""
from pathlib import Path
from collections import Counter
import math, re, hashlib
from shapely import affinity
import shapely as S

source=Path(__file__).resolve().parents[2]/'pcb/v2/out/keypad.kicad_pcb'
digest=hashlib.sha256(source.read_bytes()).hexdigest()
def parse(s):
    stack=[[]]
    for m in re.finditer(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+',s):
        v=m.group()
        if v=='(':
            stack[-1].append([])
            stack.append(stack[-1][-1])
        elif v==')':
            stack.pop()
        else:
            stack[-1].append(v.strip('"'))
    return stack[0][0]
def getall(o,key):
    return [i for i in o if isinstance(i,list) and i[0]==key]
def get(o,key,alt=()):
    return next((i[1:] for i in getall(o,key)),alt)
def num(o,key):
    return list(map(float,get(o,key)))
def to_xy(u,v):
    return u-150,100-v
def transform(x,y,a,p):
    u,v=p[:2]
    return round(x+u*math.cos(a)+v*math.sin(a),6),round(y+u*math.sin(a)-v*math.cos(a),6)
def rect(x,y,w,h,a=0):
    return affinity.rotate(S.box(x-w/2,y-h/2,x+w/2,y+h/2),a,origin=(x,y))
board=parse(source.read_text())
edges=[]
for e in getall(board,'gr_line'):
    if get(e,'layer')==['Edge.Cuts']:
        edges.append(S.LineString([to_xy(*num(e,t)) for t in ('start','end')]))
areas=list(S.polygonize(edges).geoms)
outline=max(areas,key=lambda a:a.area)
fp={}; pads={}; crtyd={}; anchors={}; drills=[]; heights={}; pin_names={}
for f in getall(board,'footprint'):
    r=get(f,'property')[1]
    x,y,*ang=num(f,'at')
    x,y=to_xy(x,y)
    a=math.radians(ang[0] if ang else 0)
    anchors[r]=x,y
    fp[r]=f[1]
    def xy(o,k):
        return transform(x,y,a,num(o,k))
    pads[r]=[]
    for p in getall(f,'pad'):
        u,v=xy(p,'at')
        w,h=num(p,'size')
        rot=(num(p,'at')+[0])[2]
        shape=S.Point(u,v).buffer(w/2) if p[3]=='circle' else rect(u,v,w,h,rot)
        pads[r].append(shape)
        if p[1]:
            pin_names[r,p[1]]=(u,v,get(p,'net',['',''])[-1])
        d=get(p,'drill')
        if d:
            if d[0]=='oval':
                w,h=map(float,d[1:3])
                hole=affinity.rotate(S.LineString([(-(w-h)/2,0),((w-h)/2,0)]).buffer(h/2) if w>h else
                     S.LineString([(0,-(h-w)/2),(0,(h-w)/2)]).buffer(w/2),rot,origin=(0,0))
                hole=affinity.translate(hole,u,v)
            else:
                hole=S.Point(u,v).buffer(float(d[0])/2,quad_segs=12)
            drills.append((r,hole))
    if get(f,'layer')!=['B.Cu']:
        continue
    points=[]
    for e in f:
        if not isinstance(e,list) or get(e,'layer')!=['B.CrtYd']:
            continue
        if e[0]=='fp_rect':
            u,v=num(e,'start'); u1,v1=num(e,'end')
            points.extend(transform(x,y,a,q) for q in [(u,v),(u1,v),(u,v1),(u1,v1)])
        elif e[0] in ('fp_line','fp_arc'):
            points.extend(xy(e,k) for k in ('start','end'))
            if e[0]=='fp_arc':
                points.append(xy(e,'mid'))
        elif e[0]=='fp_circle':
            c,d=xy(e,'center'),xy(e,'end')
            points.extend(S.Point(c).buffer(math.dist(c,d)).exterior.coords)
        else:
            raise ValueError((r,e[0]))
    # Maximal axis-aligned envelope, deliberately includes concave corners.
    crtyd[r]=S.MultiPoint(points).envelope if points else S.union_all(pads[r]).envelope
vias=[S.Point(to_xy(*num(v,'at'))).buffer(num(v,'size')[0]/2,quad_segs=6) for v in getall(board,'via')]
if __name__=='__main__':
    print(len(fp),len(crtyd),len(vias),len(drills),len(areas),outline.bounds,outline.area)
    print(Counter(fp[r] for r in crtyd))
    for r in ('H1','H2','H3','H4','U6','J1','SW1','D1','SW14','SW16','JP1','JP2','TP1','TP2','J2'):
        print(r,anchors[r],crtyd[r].bounds if r in crtyd else '',[tuple(round(i,3) for i in p.centroid.coords[0]) for p in pads[r]])
    print([k for k in pin_names.items() if k[0][0]=='J2'])
    print(Counter(e[0] for e in board if isinstance(e,list) and get(e,'layer')==['Edge.Cuts']))
    print([p.bounds for p in areas[:3]])

# LED windows have dogbone corners. Reconstruct each three-point arc in XY.
def arc3(a,b,c):
    import numpy as np
    pts=np.array([a,b,c])
    mat=pts[1:]-pts[0]
    o=pts[0]+np.linalg.solve(mat*2,(mat**2).sum(1))
    t0,t1,t2=np.unwrap(np.arctan2(*(pts-o).T[::-1]))
    radius=math.dist(a,o)
    return [(a if j==0 else c if j==12 else tuple(o+radius*np.array([math.cos(t),math.sin(t)])))
            for j,t in enumerate(np.linspace(t0,t2,13))]
led_windows=[]
for f in getall(board,'footprint'):
    if not f[1].startswith('LED_'):
        continue
    x,y,*ang=num(f,'at')
    x,y=to_xy(x,y)
    a=math.radians(ang[0] if ang else 0)
    lines=[]
    for e in getall(f,'fp_line')+getall(f,'fp_arc'):
        if get(e,'layer')==['Edge.Cuts']:
            start,end=xy(e,'start'),xy(e,'end')
            lines.append(S.LineString([start,end] if e[0]=='fp_line' else arc3(start,xy(e,'mid'),end)))
    led_windows.append(next(iter(S.polygonize(lines).geoms)))
assert len(led_windows)==15
keepouts=list(crtyd.values())+[p for ps in pads.values() for p in ps]+vias+led_windows
free=outline.difference(S.union_all(keepouts))
def find_supports():
    """Maximise supported diameter first; prefer the closest free position to the socket pins."""
    import numpy as np
    taken=[]
    for j in range(1,16):
        name=f'SW{j}'
        x,y=anchors[name]
        domain=free.difference(S.union_all([S.Point(anchors['H'+str(i)]).buffer(2.4) for i in range(1,5)])).intersection(S.box(x-10,y-6,x+10,y+12))
        for xx,yy,rr in taken:
            domain=domain.difference(S.Point(xx,yy).buffer(rr+1))
        gx,gy=np.meshgrid(np.arange(-9,9.01,.1),np.arange(-5,11.01,.1))
        gx,gy=gx.flatten()+x,gy.flatten()+y
        g=S.points(gx,gy)
        good=domain.contains(g)
        ds=S.distance(domain.boundary,g[good])
        score=ds.clip(max=1.62)*15-np.hypot(gx[good]-x+.6,gy[good]-y-3.81)
        idx=score.argmax()
        X,Y=round(gx[good][idx],3),round(gy[good][idx],3)
        r=min(1.9,math.floor((ds[idx]-.35)*10)/10)
        taken.append((X,Y,r))
    return taken
