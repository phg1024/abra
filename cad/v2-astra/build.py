"""Case models using fixed v2 placements. Run with python3 -B build.py a|b|c.
Hardware, mounts and slot/tongue CSG adapted from ../v2/build.py (12-12).
Coordinates in mm. Assemblies use the flat frame. B's fitted hardware and bed-oriented
print/ set are built by relay.py. A and C keep their original concept stl/ outputs.
"""
import json
import math
import os
import sys
from pathlib import Path
import numpy as np
import trimesh
from manifold3d import CrossSection, FillRule, JoinType, Manifold, OpType, Mesh64

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / 'v2'))
import layout as L

variant = sys.argv[1]
A, B, C = (variant == v for v in 'abc')
OUT = HERE / (dict(a='a-mochi', b='b-relay', c='c-orbit')[variant] + ('' if L.SCREEN == '24' else '-' + L.SCREEN))   # SCREEN=35: v1's 3.5"
for d in ('flat', 'stl'):
    (OUT / d).mkdir(parents=True, exist_ok=True)
assert L.USB_Y == 41 and L.SCR_GAP == 10.1, 'Unset USB_Y and SCR_GAP'
def rrect(w, h, r, segs=48):
    return CrossSection.square((w - 2 * r, h - 2 * r), True).offset(r, JoinType.Round, 2.0, segs)


def box(sx, sy, sz, cx, cy, z0):
    return Manifold.cube((sx, sy, sz), True).translate((cx, cy, z0 + sz / 2))


def cyl(h, r, cx, cy, z0, segs=48):
    return Manifold.cylinder(h, r, circular_segments=segs).translate((cx, cy, z0))


def sphere(c, r):
    return Manifold.sphere(r, 32).translate(tuple(float(v) for v in c))


def to_world(m):
    return m.rotate((L.TILT_DEG, 0, 0)).translate((0, 0, L.DZ))


def to_flat(m):
    return m.translate((0, 0, -L.DZ)).rotate((-L.TILT_DEG, 0, 0))


def join(ms):
    return Manifold.batch_boolean(ms, OpType.Add) if len(ms) > 1 else ms[0]


# CCW outline with analytic outward normals. Straight at USB; C flares forward and aft.
xl = L.X1
yf = L.Y0 - (5 if A else 0 if B else 6)
yb = L.Y1 + (5 if A else 0 if B else 10)
SEAM = 8.0 if A else 8.8 if B else 9.6
band_z = (6.4,8.0) if A else (6.2,7.0) if B else (7.2,8.6)
foot_z = 1.6 if A else 2.0 if B else 3.2
floor_z = 3.4
profile = []

def arc(cx,cy,r,start,end,n=24):
    for a in np.linspace(math.radians(start), math.radians(end), n+1):
        u,v = math.cos(a),math.sin(a)
        profile.append((cx+r*u, cy+r*v, u,v))

def flank():
    for y0,y1,w0,w1 in [(5,32,5,0),(50,76,0,7)]:
        for t in np.linspace(0,1,36):
            w = w0+(w1-w0)*(1-math.cos(math.pi*t))/2
            slope = (w1-w0)*math.pi*math.sin(math.pi*t)/(2*(y1-y0))
            norm = math.hypot(1,slope)
            profile.append((xl+w,y0+t*(y1-y0),1/norm,-slope/norm))

CORNER_R = float(os.environ.get('CORNER_R','0'))   # 12-25 user: corners too hard; >0 = plain round corners
if B and CORNER_R>0:
    arc(xl-CORNER_R,yf+CORNER_R,CORNER_R,-90,0,28)
    arc(xl-CORNER_R,yb-CORNER_R,CORNER_R,0,90,28)
elif B:
    # 45 degree clipped corners with rolled terminations.
    r = 4.5
    for x,y,ang in [(xl-r,yf+r,-90),(xl-r,yb-r,0)]:
        arc(x-(3.25 if ang<0 else 0), y+(0 if ang<0 else -5), r,ang,ang+45,10)
        arc(x-(0 if ang<0 else 5), y+(3.25 if ang<0 else 0), r,ang+45,ang+90,10)
else:
    rf,rb = (16,24) if A else (22,29)
    arc(xl+(5 if C else 0)-rf,yf+rf,rf,-90,0)
    if C:
        flank()
    arc(xl+(7 if C else 0)-rb,yb-rb,rb,0,90)
profile += [(-x,y,-u,v) for x,y,u,v in reversed(profile)]

def loft(layers):
    # World-horizontal lower rings meet deck-parallel upper rings on the same generators.
    # End caps use a centre fan (all three profiles are star shaped about this point).
    verts, tris = [], []
    n = len(profile)
    for k,(frame,z,inset) in enumerate(layers):
        for i,(x,y,u,v) in enumerate(profile):
            x,y = x-u*inset, y-v*inset
            if frame == 'deck':
                verts.append(L.to_world_pt(x,y,z))
            else:
                verts.append((x,(y-(z-L.DZ)*math.sin(L.th))/math.cos(L.th),z))
            if k:
                a,b = (k-1)*n+i,(k-1)*n+(i+1)%n
                tris.extend([(a,b,b+n),(a,b+n,a+n)])
    for offset,down in [(0,True),(n*(len(layers)-1),False)]:
        ctr = len(verts)
        verts.append(np.mean(verts[offset:offset+n],axis=0))
        for i in range(n):
            t=(ctr,offset+i,offset+(i+1)%n)
            tris.append(t[::-1] if down else t)
    shape=Manifold(Mesh64(np.array(verts,dtype=float),np.array(tris,dtype=np.uint64)))
    assert shape.volume()>0, shape.status()
    return shape

# Height/inset sections. The first 45 degrees of A's roll are a tangent chamfer
# so the deck can be laid flat; bottom flares are built outward at <=1 mm/mm.
if A:
    lower=[(0,1.2),(1.6,.47),(2.2,.22),(2.8,.05),(3.4,0),(5.8,0),(6.4,.25),(7.7,.25),(8,0)]
    shoulder=[(L.DECK_TOP-5.4+5.4*math.sin(t),5.4*(1-math.cos(t))) for t in np.linspace(0,math.pi/4,14)]
    shoulder.append((L.DECK_TOP,5.4*(2-math.sqrt(2))))
elif B:
    # the waist ring (6.2 to the seam, a separate part) stands RING_OUT proud instead of the 0.55 groove (user 12-25:
    # all yellow, wider, sticking out a little); below 6.2 and above the seam nothing changes
    RING_OUT = float(os.environ.get('RING_OUT', '0.8'))
    # both outer edges of the ring rounded 0.6 (user 12-25): a near-flat underside from the groove line out to the
    # bottom arc, the top arc ending a hair under the seam
    RR = 0.6
    bot_arc=[(6.3+RR-RR*math.cos(t),-RING_OUT+RR-RR*math.sin(t)) for t in np.linspace(0,math.pi/2,7)]
    top_arc=[(8.8-RR+RR*math.sin(t),-RING_OUT+RR-RR*math.cos(t)) for t in np.linspace(0,math.asin(.55/RR),7)]   # ends at 8.75, as the version before
    lower=[(0,1.0),(1.8,.05),(2,0),(5.6,0),(6.2,.55)]+bot_arc+top_arc+[(8.8,0)]
    shoulder=[(L.DECK_TOP-2.1,0),(L.DECK_TOP,2.1)]
else:
    lower=[(0,3.4),(2,1.4),(3.2,1.4),(4.6,0),(6.6,0),(7.2,.55),(8.6,.55),(9.2,0),(9.6,0)]
    shoulder=[(L.DECK_TOP-3.4,0),(L.DECK_TOP-2.8,.1),(L.DECK_TOP-2.2,.4),(L.DECK_TOP,2.6)]

def shell_volume(delta=0):
    return loft([('base',z+delta,d+delta) for z,d in lower] +
                [('deck',z-delta,d+delta) for z,d in shoulder])
outer=shell_volume()
inside=loft([('base',.35,2.5),('base',3.5,1),('deck',.15,1.6)])
wall=3.35 if not B else 3.55
inner=loft([('base',floor_z,wall+.8),('base',floor_z+1,wall),
            ('deck',L.DECK_TOP-L.WALL-1.2,wall),('deck',L.DECK_TOP-L.WALL,wall+.9)])
def slice_w(lo,hi):
    return box(400,400,hi-lo,0,0,lo)
above,below=slice_w(SEAM,120),slice_w(-40,SEAM)
top_w=(outer-inner)^above
bottom_w=(outer-inner)^below
if B:
    # Blind side flutes, 0.70 deep on the two cheeks, outside the connector corridor.
    ribs=[]
    for i in range(8):
        for sign in (-1,1):
            flute=rrect(8.4,1.85,.9).extrude(3).rotate((0,90,0))
            ribs.append(flute.translate((xl-.7 if sign==1 else -xl-2.3,54+4.0*i,15.3)))
    top_w=top_w-join(ribs)
# ---------------- top shell details (flat frame) ----------------
top = to_flat(top_w)
DECK_UNDER = L.DECK_TOP - L.WALL            # = 0: the deck's underside


def stab_cut(sx, grow=0.0):
    """one Cherry-spec 2u stabilizer cut-out (switch at the origin, sx = -1 / +1), as v1 (swillkb's polygon, the ear
    on both sides)"""
    def rect(x0, x1, y0, y1):
        return CrossSection.square((x1 - x0 + 2 * grow, y1 - y0 + 2 * grow), True).translate((sx * (x0 + x1) / 2, (y0 + y1) / 2))
    return (rect(8.575, 15.225, -6.77, 5.53) + rect(10.3, 13.6, -7.97, -6.0) + rect(15.0, 16.1, -0.5, 2.3)
            + rect(7.7, 8.8, -0.5, 2.3))


plate_cuts = []
for r, c, kx_, ky_, u in L.keys():
    plate_cuts.append(box(14.0, 14.0, 20, kx_, ky_, -10))                                 # MX plate hole
    plate_cuts.append(box(15.6, 15.6, L.DECK_TOP - L.PLATE_T + 10, kx_, ky_, -10))        # relief: 1.5 mm ledge left
    if u > 1:
        # Keep a continuous 1.50 thick seating land even where the deeper
        # stabilizer ear and wire reliefs would otherwise undercut the MX clip.
        land=box(15.2,15.2,20,kx_,ky_,-10)
        for sx in (-1, 1):
            plate_cuts.append(stab_cut(sx).translate((kx_, ky_)).extrude(20).translate((0, 0, -10)))
            relief=stab_cut(sx, 0.8).translate((kx_, ky_)).extrude(L.DECK_TOP - 1.2 + 10).translate((0, 0, -10))
            plate_cuts.append(relief-land if B else relief)
        # the stabilizer wire swings under the plate in front of the switch: dig the strip between the housings
        trough=box(2 * L.STAB_DX + 2.0, 3.0, L.DECK_TOP - 1.2 + 10, kx_, ky_ - 8.0, -10)
        plate_cuts.append(trough-land if B else trough)
top = top - join(plate_cuts)

# Four seats bear on the module PCB. B clears the glass by 0.40.
wr=3.5 if A else 1.6 if B else 2.7
window=rrect(*L.WIN,wr).translate(L.WIN_C)
top = top - window.extrude(20).translate((0,0,-10))
# Bevel at the mouth of the display; the glass seat stays at full size.
top -= Manifold.batch_hull([window.offset(d,JoinType.Round,2,48).extrude(.01).translate((0,0,L.DECK_TOP-.75+d))
                            for d in (0,.8)])
scr_pcb_top = -L.SCR_DEPTH + L.SCR_PCB_T - (.4 if B else 0)  # no glass preload
scr_holes = [(L.SCR_C[0] + sx * L.SCR_HOLES[0] / 2, L.SCR_C[1] + sy * L.SCR_HOLES[1] / 2, sx) for sx in (-1, 1)
             for sy in (-1, 1)]
posts = [cyl(DECK_UNDER - scr_pcb_top + 0.01, 2.8, hx, hy, scr_pcb_top)
         - box(10, 10, 10, hx - sx * (2.0 + 5.0), hy, scr_pcb_top - 1) for hx, hy, sx in scr_holes]   # flat glass side
top = (top + join(posts)) - join([cyl(DECK_UNDER - scr_pcb_top + 0.5 + (1.8 if B else 2.2), L.SCR_SCREW[0] / 2, hx, hy,
                                      scr_pcb_top - 0.5) for hx, hy, _ in scr_holes])   # B pilot roof 1.2, A/C 0.8

# side columns (12-03): left the Abra mark and the name debossed, the light sensor's hole under them; right the mic
# glyph debossed, the mic switch's lever slot, the status light's hole
DEBOSS = 0.6


def deboss(cs):
    return cs.extrude(DEBOSS + 1).translate((0, 0, L.DECK_TOP - DEBOSS))


def ring(w, h, r, t):
    return rrect(w, h, r) - rrect(w - 2 * t, h - 2 * t, max(r - t, 0.01))


def abra_mark(x0, y_top, size, t=0.55):
    """the Abra glyph (a screen over six lights, docs/visual-language.md) as outlines, size mm"""
    k = size / 64.0
    out = ring(64 * k, 64 * k, 16 * k, t).translate((x0 + 32 * k, y_top - 32 * k))
    out = out + ring(44 * k, 18 * k, 4 * k, t).translate((x0 + 32 * k, y_top - 19 * k))
    for u, v in ((17, 39), (32, 39), (47, 39), (17, 52), (32, 52), (47, 52)):
        out = out + (CrossSection.circle(5 * k + t / 2, 32) - CrossSection.circle(5 * k - t / 2, 32)).translate(
            (x0 + u * k, y_top - v * k))
    return out


def text_cs(txt, x, y, h):
    """text outlines (matplotlib's DejaVu Sans Bold), centred on (x, y), cap height about h mm"""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    tp = TextPath((0, 0), txt, size=h / 0.73, prop=FontProperties(family="DejaVu Sans", weight="bold"))
    polys = [p for p in tp.to_polygons() if len(p) > 2]
    cs = CrossSection([[(float(a), float(b)) for a, b in p] for p in polys], FillRule.EvenOdd)
    b = cs.bounds()
    return cs.translate((x - (b[0] + b[2]) / 2, y - (b[1] + b[3]) / 2))


XL, XR = -L.SIDE_X, L.SIDE_X
if L.MARK_C:                                                    # 3.5": the mark and the name side by side in the strip
    mark_top = L.MARK_C[1] + L.MARK / 2
    marks = abra_mark(L.MARK_C[0] - L.MARK / 2, mark_top, L.MARK) + text_cs("Abra", L.MARK_C[0] + L.MARK / 2 + 6.0,
                                                                            L.MARK_C[1], 3.2)
else:
    mark_top = L.SIDE_Y_HI - 1
    marks = abra_mark(XL - L.MARK / 2, mark_top, L.MARK) + text_cs("Abra", XL, mark_top - L.MARK - 3.2, 3.2)
XR, gy = L.MICSW_GLYPH                                          # mic glyph: capsule, cradle, stem
marks = marks + ring(3.2, 4.6, 1.6, 0.5).translate((XR, gy + 1.3)) \
    + ((CrossSection.circle(3.0, 48) - CrossSection.circle(2.5, 48)) - CrossSection.square((8, 4)).translate((-4, 0))
       ).translate((XR, gy + 1.0)) + CrossSection.square((0.5, 1.3), True).translate((XR, gy - 2.65))
if C:
    # A separate one-colour faceplate on the deck. All controls remain in their original apertures.
    panel=rrect(106,49,18,128).translate(L.WIN_C) - window.offset(1.0,JoinType.Round,2,48)
    for pos,r in [(L.ALS_C,2.3),(L.LED_C,2.6)]:
        panel -= CrossSection.circle(r,64).translate(pos)
    panel -= rrect(7,12,3.4).translate(L.MICSW_C)
    visor=panel.simplify(.004).extrude(1.0).translate((0,0,L.DECK_TOP))-deboss(marks).translate((0,0,1.25))
else:
    top = top - deboss(marks)
    if A:
        track=ring(L.WIN[0]+6,L.WIN[1]+6,wr+3,.8).translate(L.WIN_C)
        top -= deboss(track).translate((0,0,.2))
    else:
        # Parallel score lines end before the mic inlet.
        scores=CrossSection.square((46,.65),True).translate((16,L.MIC_C[1]))
        scores+=CrossSection.square((18,.65),True).translate((-32,L.MIC_C[1]))
        top -= deboss(scores).translate((0,0,.2))
# light sensor: a 2 mm window through the last 1.2 mm of the deck, a 5 mm pocket from below for the 5 mm LDR
# (user, 12-27: the top stays as it was; keeper in relay.py)
ax_, ay_ = L.ALS_C
top = top - cyl(20, 1.0, ax_, ay_, -10, 32) - cyl(DECK_UNDER + 1.8 + 1, 2.5, ax_, ay_, -1, 64)
# status light: a 3.1 mm hole, the LED's dome comes up to 0.2 under the deck's top
lx_, ly_ = L.LED_C
top = top - cyl(20, 1.65 if B else 1.55, lx_, ly_, -10, 32)
# mic switch: the lever slot through the deck, a pocket from below thins the deck to 1.2 over the switch body
sx_, sy_ = L.MICSW_C
# B (user 12-25): the switch sits MICSW_DROP lower and a pocket from the top takes the printed slider cap, so the cap
# sits sunk in the deck instead of standing on it. Deck left over the switch body stays 1.2.
MICSW_DROP = 1.5 if B else 0.0
MICSW_POCKET = (6.4, 13.8, 1.5) if B else None          # cap 5.6 x 10 + 3 mm stroke + 0.4 a side, depth
_rot = L.MICSW_ROT                                      # 3.5": turned 90, sliding along x
top = top - rrect(*L.MICSW_SLOT, 1.2).rotate(_rot).translate((sx_, sy_)).extrude(20).translate((0, 0, -10)) \
    - box(3.9 if B else 5.0, 9.0 if B else 10.4, DECK_UNDER + 1.8 - MICSW_DROP + 1, 0, 0, -1).rotate((0, 0, _rot)).translate((sx_, sy_, 0))
if MICSW_POCKET:
    pw, pl, pd = MICSW_POCKET
    top = top - rrect(pw, pl, 1.8).rotate(_rot).translate((sx_, sy_)).extrude(pd + 5).translate((0, 0, L.DECK_TOP - pd))

# Only the EC11 plan dimensions set this opening. B uses the 4.5 mm body and 24.5 mm tip.
kx, ky = L.KNOB_C
ec = L.EC11_BODY
top = top - box(ec[0] + 0.8, ec[1] + 0.8, 20, kx, ky, -10)
kr = L.KNOB_D/2
rad = kr+(2.1 if A else 3.7 if B else 3.0)
if B:
    # Avoid superfluous collinear vertices on the two tangent cylinders.
    collar=cyl(.70,rad,kx,ky,L.DECK_TOP,180) + Manifold.cylinder(
        .60,rad,rad-.6,180).translate((kx,ky,L.DECK_TOP+.70))
else:
    collar=Manifold.batch_hull([cyl(.05,rad,kx,ky,L.DECK_TOP,180),
                             cyl(.05,rad,kx,ky,L.DECK_TOP+.65,180),
                             cyl(.05,rad-.6,kx,ky,L.DECK_TOP+1.25,180)])
collar -= cyl(4,11,kx,ky,L.DECK_TOP-1,96)
if B:
    ticks=[]
    for i in range(-12,13):
        tick=box(.6,2 if i%4==0 else 1,.8,0,16.7,L.DECK_TOP+.78)
        ticks.append(tick.rotate((0,0,i*12)).translate((kx,ky,0)))
    collar -= join(ticks)
elif C:
    collar -= cyl(1,17,kx,ky,L.DECK_TOP+.85,180)-cyl(2,16.2,kx,ky,L.DECK_TOP+.8,180)
else:
    top -= join([cyl(1,.68 if i%3==0 else .45,0,19.4,L.DECK_TOP-.48).rotate((0,0,20*i)).translate((kx,ky,0))
                 for i in range(-6,7)])

# microphone (on the board's underside, sound up through a hole in the board): a 1 mm hole in the deck, a tube down to
# MIC_GASKET above the board's top, the gasket ring between the tube and the board seals the rest (review 11-30: the
# tube used to stop 1 mm higher, for a mic on top)
mx, my = L.MIC_C
mic_tube = cyl(DECK_UNDER - (L.PCB_TOP_Z + L.MIC_GASKET) + 0.01, 2.6, mx, my, L.PCB_TOP_Z + L.MIC_GASKET)
top = (top + mic_tube) - cyl(20, L.MIC_HOLE_D / 2, mx, my, -10, 24)

# shell screws (square to the deck, in from underneath): front bosses from the deck down to the seam; the four
# screen screws go into the screen posts (their pilots above). M3 thread-forming pilots up to 1.2 under the deck top.
bosses = join([cyl(60, 4.0, x, y, DECK_UNDER - 60 + 0.01) for x, y in L.SHELL_SCREWS])
top = (top + to_flat(to_world(bosses) ^ above ^ inside)) \
    - join([cyl(60, 1.25, x, y, L.DECK_TOP - 1.2 - 60) for x, y in L.SHELL_SCREWS])


def seat_z(x, y, zw):
    """flat-frame z of the point above (x, y) that sits at world height zw"""
    th = math.radians(L.TILT_DEG)
    return (zw - L.DZ - y * math.sin(th)) / math.cos(th)


# ---------------- bottom shell details ----------------
bottom = to_flat(bottom_w)
# board posts from the floor up to the board's underside, M2 pilots
pcb_bot = L.PCB_TOP_Z - L.PCB_T
bposts_w = to_world(join([cyl(60, 2.3, x, y, pcb_bot - 60) for x, y in L.PCB_HOLES])) ^ inside
bottom = (bottom + to_flat(bposts_w)) - join([cyl(min(7., pcb_bot-seat_z(x,y,2.2)), .8, x, y, max(pcb_bot-7.,seat_z(x,y,2.2))) for x, y in L.PCB_HOLES])
# screws: tubes from the floor (to the seam at the front; to just under the screen module's PCB for the screen
# screws, the spacers it is clamped on), clearance holes, and head counterbores from underneath: the head seats
# 4.8 mm above the bottom at the screw axis, recessed for the nominal 3 mm head.
HEAD_SEAT = 4.8
tubes = to_world(join([cyl(80, 4.5, x, y, -70) for x, y in L.SHELL_SCREWS])) ^ below ^ inside
spacer_top = scr_pcb_top - L.SCR_PCB_T - (.25 if B else .05)
spacers = to_world(join([cyl(80, L.SCR_SPACER_R, x, y, spacer_top - 80) for x, y in L.SCREEN_SCREWS])) ^ inside
bottom = bottom + to_flat(tubes) + to_flat(spacers)
def head_z(x,y):
    if not B:
        return seat_z(x,y,HEAD_SEAT)
    if (x,y) in L.SHELL_SCREWS:
        return seat_z(x,y,SEAM)-3.0
    return scr_pcb_top + 3.5 - L.SCR_SCREW_LEN[0 if y < L.SCR_C[1] else 1]

bottom = bottom - join([cyl(120, 1.7, x, y, -100) for x, y in L.SHELL_SCREWS]) \
    - join([cyl(head_z(x,y) + 60, 3.1, x, y, -60) for x, y in L.SHELL_SCREWS]) \
    - join([cyl(120, L.SCR_SCREW[1] / 2 + 0.15, x, y, -100) for x, y in L.SCREEN_SCREWS]) \
    - join([cyl(head_z(x,y) + 60, L.SCR_SCREW[2], x, y, -60) for x, y in L.SCREEN_SCREWS])
# foot pockets recessed into the floor
feet_w = join([Manifold.cylinder(1.0, 5.2, circular_segments=48).translate(
    (L.to_world_pt(x, y, 0)[0], L.to_world_pt(x, y, 0)[1], -0.01)) for x, y in L.FEET])
bottom = bottom - to_flat(feet_w)

# USB-C: an opening in the right wall at the receptacle (underside of PCB)
usb_z = pcb_bot - L.USB_CH
# the USB-C sits in the wall: a pocket from the inside leaves USB_POCKET_WALL in front of it (room for the receptacle
# and the board's tab under it), and the opening is just the receptacle's slot
wall_x = L.X1 if L.USB_SIDE > 0 else -L.X1
usb_cut = rrect(L.USB_SLOT[1], L.USB_SLOT[0], min(L.USB_SLOT) / 2 - 0.01 if L.USB_MOUTH_GAP <= 1.0 else 2.0).extrude(30) \
    .rotate((0, 90, 0)).translate((wall_x - 15, L.USB_Y, usb_z))       # through the side wall the USB-C is on
if L.USB_POCKET_WALL:
    pk_in = abs(L.USB_X) - 4.5                      # from behind the receptacle's back ...
    pk_out = abs(wall_x) - L.USB_POCKET_WALL        # ... to the thin wall left in front of it
    half = (L.USB_TAB[1] if L.USB_TAB else 5.4) + 0.6
    usb_cut = usb_cut + box(pk_out - pk_in, 2 * half, (L.PCB_TOP_Z + 0.6) - (usb_z - 2.2),
                            L.USB_SIDE * (pk_in + pk_out) / 2, L.USB_Y, usb_z - 2.2)
# 12-12 (Astra review): the receptacle pokes into the opening, so a closed hole in the top shell can't come down over
# it. The top shell gets a slot from the opening down through the seam, swept straight down (the way the
# top shell goes on: square to the deck, along the shell screws); a tongue on the bottom shell fills the slot under the
# opening, USB_SLOT_CLEAR in from its sides, its top the opening's lower edge. Only the wall is slotted: from just
# inside the inner face outward.
_down = (0.0, 0.0, -1.0)
_sx0 = wall_x - 7.0 if L.USB_SIDE > 0 else wall_x - 8.0
_sec = rrect(L.USB_SLOT[1], L.USB_SLOT[0], min(L.USB_SLOT) / 2 - 0.01)


def _sweep(sec, depth=20.0):
    s = sec.extrude(15.0).rotate((0, 90, 0)).translate((_sx0, L.USB_Y, usb_z))
    return Manifold.batch_hull([s, s.translate(tuple(depth * c for c in _down))])


usb_slot = _sweep(_sec)
_tsec = CrossSection.square((L.USB_SLOT[1] / 2, L.USB_SLOT[0] - 2 * L.USB_SLOT_CLEAR), True).translate(
    (L.USB_SLOT[1] / 4, 0))                       # the lower half (section x is -z): its top cut to the opening's arc
_wall_lo = Manifold.cube((600, 600, 300), True).translate((0, 0, SEAM - 1.0 + 150))   # 1 mm into the band
usb_tongue = (_sweep(_tsec) ^ to_flat((outer - inner) ^ _wall_lo)) - usb_cut
top, bottom = top - usb_cut - usb_slot, bottom - usb_cut + usb_tongue

if B:
    # Relay's measured stack supersedes the common concept hardware below.
    from relay import assemble
    assemble(sys.modules[__name__])
    raise SystemExit

# ---------------- visible parts (flat) ----------------
def keycap(u=1):
    dw = (u - 1) * L.PITCH
    # Rounded shoulders and a 13.2 mm flat legend field at the v2 stack height.
    h=L.CAP_TOP_Z-(L.DECK_TOP+6.6+.5)
    r=3.5 if A else 1.65 if B else 3.1
    rings=[(L.CAP_LO,0),(L.CAP_LO-.06,.35),(16.2,h-1.35),(15.8,h-.85),
           (15.3,h-.46),(14.7,h-.2),(14.1,h-.065),(13.2,h-.01)]
    return Manifold.batch_hull([rrect(w+dw,w,r+(w-13.2)*.1,64).extrude(.01).translate((0,0,z)) for w,z in rings])


SW_TOP = L.DECK_TOP
caps, sw_tops, stems, sw_bots, stabs, sockets = [], [], [], [], [], []
for r, c, x, y, u in L.keys():
    caps.append(keycap(u).translate((x, y, SW_TOP + 6.6 + 0.5)))
    sw_tops.append(Manifold.batch_hull([rrect(15.6, 15.6, 1.0).extrude(0.01).translate((x, y, SW_TOP)),
                                        rrect(11.6, 11.6, 1.0).extrude(0.01).translate((x, y, SW_TOP + 5.2))]))
    stems.append(box(4.1, 1.3, 3.6, x, y, SW_TOP + 5.2) + box(1.3, 4.1, 3.6, x, y, SW_TOP + 5.2))
    sw_bots.append(box(13.9, 13.9, 5.0 - L.PLATE_T, x, y, L.PCB_TOP_Z) + cyl(3.0, 2.0, x, y, L.PCB_TOP_Z - L.PCB_T - 0.2))
    sockets.append(box(10.9, 5.9, 1.85, x - 1.3, y + 4.0, L.PCB_TOP_Z - L.PCB_T - 1.85))   # Kailh MX hot-swap (typ.)
    if u > 1:
        for sx in (-1, 1):
            stabs.append(box(6.4, 11.8, 9.0, x + sx * L.STAB_DX, y - 0.62, SW_TOP - 4.0)
                         + box(3.0, 3.0, 2.1, x + sx * L.STAB_DX, y, SW_TOP + 5.0))
pcb = rrect(L.PCB_X[1] - L.PCB_X[0], L.PCB_Y[1] - L.PCB_Y[0], 2.0).translate(
    ((L.PCB_X[0] + L.PCB_X[1]) / 2, (L.PCB_Y[0] + L.PCB_Y[1]) / 2)).extrude(L.PCB_T).translate((0, 0, pcb_bot))
for x, y in L.SHELL_SCREWS[:2]:                                # front corners: a U slot round each shell screw
    sgn = 1 if x > 0 else -1                                   # tube, open to the front edge (as pcb/v2/build.py)
    pcb = pcb - cyl(10, 5.0, x, y, pcb_bot - 1) - box(20, y - L.PCB_Y[0] + 5, 10, x + sgn * 5, (y + L.PCB_Y[0] - 5) / 2, pcb_bot - 1)
pcb = pcb - join([cyl(10, 1.1, x, y, pcb_bot - 1) for x, y in L.PCB_HOLES]) - cyl(10, 0.25, mx, my, pcb_bot - 1)   # + the mic's sound hole
if L.USB_TAB:                                                   # the tab under the USB-C
    _tx = L.USB_TAB[0] - abs(L.PCB_X[1] if L.USB_SIDE > 0 else L.PCB_X[0])
    pcb = pcb + box(_tx + 1.0, 2 * L.USB_TAB[1], L.PCB_T,
                    L.USB_SIDE * (abs(L.PCB_X[1] if L.USB_SIDE > 0 else L.PCB_X[0]) + (_tx - 1.0) / 2), L.USB_Y, pcb_bot)
mic = box(2.65, 3.5, 1.0, mx, my - 0.77, L.PCB_TOP_Z - L.PCB_T - 1.0)  # LMD3526B261 under the board, 2.65 x 3.5 x 1.0,
# long side along y, its port (the board's hole) 0.77 behind its centre
gasket = cyl(L.MIC_GASKET, 2.6, mx, my, L.PCB_TOP_Z) - cyl(2, 0.9, mx, my, L.PCB_TOP_Z - 0.5)
encoder = box(*ec[:2], ec[2], kx, ky, L.PCB_TOP_Z) + cyl(7.0, 3.5, kx, ky, L.PCB_TOP_Z + ec[2])
_nw, _nh, _nl = L.USB_SHELL                      # the receptacle: one shell section from the back to the mouth
_mouth = L.USB_X + L.USB_SIDE * L.USB_NOSE
usb = rrect(_nh, _nw, _nh / 2 - 0.01).extrude(_nl).rotate((0, 90, 0)).translate(
    (_mouth - (_nl if L.USB_SIDE > 0 else 0), L.USB_Y, usb_z))

kz = L.DECK_TOP + L.KNOB_GAP
kr = L.KNOB_D / 2
knob = Manifold.batch_hull([cyl(0.01, kr, kx, ky, kz, 144), cyl(0.01, kr, kx, ky, kz + L.KNOB_H - 1.2, 144),
                            cyl(0.01, kr - 1.2, kx, ky, kz + L.KNOB_H, 144)])
for i in range(60):
    a = 2 * math.pi * i / 60
    knob = knob - cyl(L.KNOB_H - 4.0, 0.45, kx + (kr + 0.1) * math.cos(a), ky + (kr + 0.1) * math.sin(a), kz + 1.0, 12)
knob = knob - box(1.0, kr * 0.75, 1.0, kx, ky + kr * 0.45, kz + L.KNOB_H - 0.5)

glass = box(*L.SCR_GLASS, L.SCR_DEPTH - L.SCR_PCB_T, *L.SCR_GLASS_C, scr_pcb_top)
screen = box(*L.SCR_LIT, 0.3, *L.SCR_LIT_C, DECK_UNDER - 0.3)
glass -= screen
scr_pcb = box(*L.SCR_PCB, L.SCR_PCB_T, *L.SCR_C, -L.SCR_DEPTH) \
    + box(2.54, 10 * 2.54, 2.5, L.SCR_HDR_X, L.SCR_C[1] + L.SCR_PCB[1] / 2 - 10.0 - 4.5 * 2.54, -L.SCR_DEPTH - 2.5) \
    - join([cyl(10, 1.5, x, y, -10) for x, y in L.SCREEN_SCREWS])   # its header (plastic) under the board
als = cyl(2.0, 2.45, ax_, ay_, DECK_UNDER + 1.8 - 2.0, 64) + cyl(4.0, 0.25, ax_, ay_ - 1.7, L.DECK_TOP - 6.3) \
    + cyl(4.0, 0.25, ax_, ay_ + 1.7, L.DECK_TOP - 6.3)          # 5 mm LDR (typ.), its face under the 1.2 skin
status_led = Manifold.batch_hull([cyl(0.01, 1.5, lx_, ly_, DECK_UNDER - 2.0, 32), cyl(0.01, 1.5, lx_, ly_,
                                  L.DECK_TOP - 1.7, 32), sphere((lx_, ly_, L.DECK_TOP - 1.7), 1.5)]) \
    ^ box(4, 4, 10, lx_, ly_, L.DECK_TOP - 0.2 - 10)               # 3 mm LED (typ.), dome 0.2 under the deck top
mic_switch = box(3.5, 8.6, 3.5, sx_, sy_, DECK_UNDER + 1.8 - 3.5) \
    + box(2.0, 2.0, 0.9, sx_, sy_ - 1.5, DECK_UNDER + 1.8)   # SS-12 style body under the pocket, lever up the slot
mic_dot = cyl(0.3, L.MIC_HOLE_D / 2 + 0.05, mx, my, L.DECK_TOP - 1.2, 24)


# Volume tests in the screw-aligned frame. Contact faces on the glass, seats and posts are intentional.
def clean(s):
    pieces=[x for x in s.decompose() if x.volume()>1e-5]
    assert pieces, s.status()
    return Manifold.compose(pieces) if len(pieces)>1 else pieces[0]

top,bottom=clean(top),clean(bottom)
housing={'top':top,'bottom':bottom,'collar':collar}
if C:
    housing['visor']=visor
sweep=Manifold.batch_hull([usb,usb.translate((0,0,-45))])
travels=join([Manifold.batch_hull([cap,cap.translate((0,0,-4))]) for cap in caps])
items={'usb':usb,'pcb':pcb,'screen+glass':glass+screen,'screen_pcb+header':scr_pcb,
       'caps_0_to_4mm':travels,'knob':knob,'encoder':encoder,'sockets':join(sockets),
       'switch_bodies':join(sw_tops+sw_bots),'stabilizers':join(stabs),'mic':mic,'gasket':gasket,
       'als':als,'led':status_led,'slider':mic_switch}
results={}
def check(label,obj,tool):
    vol=(obj^tool).volume()
    results[label]=round(abs(vol),8)
    if abs(vol)>1e-5:
        print('INTERFERENCE',label,vol,(obj^tool).bounding_box(),flush=True)
for i,(n,obj) in enumerate(housing.items()):
    for part,other in [*items.items(),*list(housing.items())[:i]]:
        check(n+'/'+part,obj,other)
check('top/usb_45mm_continuous_sweep',top,sweep)
# A mating-path test of the tongue as well as the connector.
tongue_sweep=Manifold.batch_hull([usb_tongue,usb_tongue.translate((0,0,-45))])
check('top/usb_tongue_hull_sweep',top,tongue_sweep)
gaps={name:round(obj.min_gap(tool,10),4) for name,obj,tool in [
    ('usb_top_sweep',top,sweep),('usb_bottom',bottom,usb),('caps_pressed_top',top,travels),
    ('knob_collar',knob,collar),('caps_knob',travels,knob),('pcb_top',top,pcb)]}
print(variant,gaps)
# Thickness of the continuous shell before local apertures, plus the residual
# wall at the screw recesses on the underside. Include the cosmetic side flutes.
outside=slice_w(-20,60)-outer
if B:
    outside+=join(ribs)
gaps['general_wall']=round(inner.min_gap(outside,8),4)
perimeter=slice_w(0,40)-outer
for tag,points,radius in [('front',L.SHELL_SCREWS,3.1),('lcd',L.SCREEN_SCREWS,L.SCR_SCREW[2])]:
    heads=to_world(join([cyl(seat_z(x,y,HEAD_SEAT)+60,radius,x,y,-60) for x,y in points]))^slice_w(0,6)
    gaps[tag+'_head_to_edge']=round(heads.min_gap(perimeter,10),4)
print('Wall checks',variant,gaps)
report={'intersection_mm3':results,'clearance_mm':gaps,'stl':{}}
def save(m,path,verify=False):
    m=clean(m)
    mesh=m.to_mesh64()
    tri=trimesh.Trimesh(np.array(mesh.vert_properties)[:,:3],np.array(mesh.tri_verts))
    tri.export(path)
    if verify:
        reloaded=trimesh.load(path)
        report['stl'][path.name]={'volume_cm3':round(m.volume()/1000,2),
            'manifold_parts':len(m.decompose()),'watertight':bool(reloaded.is_watertight),
            'volume_valid':bool(reloaded.is_volume),'dimensions_mm':np.round(reloaded.extents,3).tolist()}
        print(path.name,report['stl'][path.name])
save(top.rotate((180,0,0)).translate((0,0,L.DECK_TOP)),OUT/'stl/top_shell.stl',True)
save(to_world(bottom),OUT/'stl/bottom_shell.stl',True)
for n in ('visor','collar'):
    if n in housing:
        save(housing[n].translate((0,0,-L.DECK_TOP)),OUT/f'stl/{n}.stl',True)
(OUT/'check.json').write_text(json.dumps(report,indent=2))
parts={'top':top,'collar':collar,'switch_tops':join(sw_tops),'stems':join(stems),'switch_bottoms':join(sw_bots),
       'stabs':join(stabs),'sockets':join(sockets),'pcb':pcb,'encoder':encoder,'mic':mic,'gasket':gasket,
       'usb':usb,'knob':knob,'glass':glass,'screen':screen,'screen_pcb':scr_pcb,'mic_dot':mic_dot,
       'als':als,'status_led':status_led,'mic_switch':mic_switch}
if C:
    parts['visor']=visor
for n,z0,z1 in [('sole',-1,foot_z),('base',foot_z,band_z[0]),('band',*band_z),
                ('rim',band_z[1],SEAM),('tongue',SEAM,100)]:
    if z1-z0>1e-4:
        parts[n]=to_flat(to_world(bottom)^slice_w(z0,z1))
# Presentation components: a paint fill in the mark, pointer, and socket detail.
parts["ink"]=marks.extrude(.28 if C else .48).translate((0,0,L.DECK_TOP+(.65 if C else -.6)))
parts["pointer"]=box(.97,kr*.75-.04,.42,kx,ky+kr*.45,kz+L.KNOB_H-.5)
mouth_void=rrect(2.56,8.34,1.27).extrude(7).rotate((0,90,0)).translate((_mouth-6,L.USB_Y,usb_z))
parts["usb"]=usb-mouth_void
parts["core"]=box(5.3,6,.66,_mouth-3.35,L.USB_Y,usb_z)
for i,cap in enumerate(caps):
    parts[f'key{i:02}']=cap
for n,m in parts.items():
    save(m,OUT/f'flat/{n}.stl')

info={'tilt_deg':L.TILT_DEG,'dz':L.DZ,'deck_top':L.DECK_TOP,'cap_top_z':L.CAP_TOP_Z,
      'keys':[dict(r=r,c=c,x=x,y=y,u=u,label=L.LABELS[(r,c)]) for r,c,x,y,u in L.keys()],
      'lit':L.SCR_LIT,'lit_c':L.SCR_LIT_C,'knob_c':L.KNOB_C,'knob_z':kz+L.KNOB_H,
      'outline':[min(p[0] for p in profile),max(p[0] for p in profile),yf,yb],
      'deck_heights':[L.to_world_pt(0,y,L.DECK_TOP)[2] for y in (yf,yb)],
      'seam_z':SEAM,'band_z':band_z,'sole_z':foot_z,'parts':list(parts)}
(OUT/'info.json').write_text(json.dumps(info,indent=1,ensure_ascii=False))
assert max(results.values())<1e-5
assert all(v['volume_valid'] and v['manifold_parts']==1 for v in report['stl'].values())

assert min(gaps[k] for k in ['general_wall','front_head_to_edge','lcd_head_to_edge']) >= 2
