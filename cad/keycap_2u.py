"""Printed 2u keycap (说话 / talk) matching the user's measured 1u caps (docs/keycap-dimensions.md), two colours:
white body, black microphone icon inlaid flush with the top.

  python3 cad/keycap_2u.py [slot_w slot_l]
  -> cad/out/keycap_2u_body.stl + cad/out/keycap_2u_icon.stl (same coordinates: load both as one multi-part object,
     body white, icon black); KEYCAP_U=1 -> cad/out/keycap_1u.stl

Frame: bottom edge on z = 0, X left-right, Y front (-) to back (+). Measured: 1u bottom 18 x 18, top 11.5 (left-right)
x 14 (front-back), height 10 at the edges / 9.5 in the middle, sloped faces about 9.5 front / 9 back, dished top, cross boss starts about 2 above the bottom edge. A 2u cap
adds one key pitch (19.05) left-right. Assumed: 1u dish 0.5, walls 1.2. The cross socket size comes from the
printed fit test (cad/keycap_stem_test.py); pass the chosen slot width and length, default socket 3 (1.35 x 4.20), chosen by the user from the fit test.
Stabilizer sockets at +-11.938 (Cherry 2u). Print upright on the bottom edge; the three bosses need support.
"""
import math
import os
import sys

import numpy as np
import trimesh
from manifold3d import CrossSection, FillRule, JoinType, Manifold, OpType
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath

PITCH = 19.05
U = int(os.environ.get("KEYCAP_U", "2"))   # KEYCAP_U=1 builds the plain 1u reference cap (no stabilizers, no icon)
BOT = (18.0 + (U - 1) * PITCH, 18.0)
TOP = (11.5 + (U - 1) * PITCH, 14.0)
# 10 at the left/right edges, dish 0.5 -> 9.5 in the middle (measured on 1u; the 2u keeps it: the 11 / 10 try was
# reverted by the user, 2026-11-23)
H_FRONT = H_BACK = 10.0
TOP_DY = 1.5                      # top face 1.5 mm toward the back (user; the bottom and the sockets stay put)
DISH = 0.5
WALL = 1.2 if U == 1 else 1.5      # 2u: 1.5 (user, 2026-11-23)
BOSS_D, SOCKET_DEPTH = 5.5, 4.0
BOSS_Z = 2.0 if U == 1 else 1.0  # boss bottom above the bottom edge: 1u measured about 2; 2u 1.0 (user, 2026-11-23)
SOCKET_DY = 0.0                   # seen from above the sockets sit at the centre (user, 2026-11-23: two moves of 0.5 back from -1.0)
STAB_DX = 11.938
SLOT_W, SLOT_L = (float(sys.argv[1]), float(sys.argv[2])) if len(sys.argv) > 2 else (1.35, 4.20)
ICON_H, ICON_DEPTH = 6.0, 0.6          # microphone icon height on the top (75 % of 8, user), inlay depth

TILT = -math.degrees(math.atan2(H_FRONT - H_BACK, TOP[1]))   # front is higher: rotate about X by a negative angle
H_MID = (H_FRONT + H_BACK) / 2


def rrect(w, h, r):
    return CrossSection.square((w - 2 * r, h - 2 * r), True).offset(r, JoinType.Round, 2.0, 48)


def top_slab(w, h, z, r=1.5):
    return rrect(w, h, r).extrude(0.01).rotate((TILT, 0, 0)).translate((0, TOP_DY, z))


def dish(z_center):
    """Cylinder along Y (front-back): the top is high at the left and right edges, low in the middle (measured),
    DISH deep across the top's width (the same depth on 1u and 2u)."""
    R = TOP[0] ** 2 / (8 * DISH)
    c = Manifold.cylinder(BOT[1] + 10, R, circular_segments=256).rotate((90, 0, 0)).translate((0, (BOT[1] + 10) / 2, 0))
    return c.translate((0, 0, R - DISH)).rotate((TILT, 0, 0)).translate((0, TOP_DY, z_center))


outer = Manifold.batch_hull([rrect(*BOT, 1.0).extrude(0.01), top_slab(*TOP, H_MID)]) - dish(H_MID)
inner = Manifold.batch_hull([rrect(BOT[0] - 2 * WALL, BOT[1] - 2 * WALL, 0.5).extrude(0.01).translate((0, 0, -0.01)),
                             top_slab(TOP[0] - 2 * WALL, TOP[1] - 2 * WALL, H_MID - WALL - DISH, 1.0)])
cap = outer - inner
XS = (-STAB_DX, 0.0, STAB_DX) if U > 1 else (0.0,)


def crosses():
    return Manifold.batch_boolean([(Manifold.cube((SLOT_W, SLOT_L, SOCKET_DEPTH + 0.01), True)
                                    + Manifold.cube((SLOT_L, SLOT_W, SOCKET_DEPTH + 0.01), True))
                                   .translate((x, SOCKET_DY, BOSS_Z + SOCKET_DEPTH / 2 - 0.005)) for x in XS], OpType.Add)


# 2u: two parts (user, 2026-11-23). The shell prints upright (dished top) with no bosses; the three cross sockets sit
# on a separate stem plate printed sockets-up on the bed, like the fit-test coupon, then flipped and pushed up into
# the shell until it touches the ceiling, where two pairs of small bumps on the front and back walls click under it.
SPLIT = U > 1
CEIL = H_MID - WALL - DISH          # inside of the top (flat)
PLATE_T, CLR, BUMP = 1.6, 0.2, 0.75  # stem plate thickness, gap to the walls, bump reach from the wall (0.55 overlap; user)
BUMP_DROP = 1.0                      # bumps 1 mm further from the top than the plate's bottom: room for a sagging ceiling (user)
RAMP_H = BUMP                        # 45-degree ramp under each bump
stems = None
if SPLIT:
    room = Manifold.batch_hull([rrect(BOT[0] - 2 * (WALL + CLR), BOT[1] - 2 * (WALL + CLR), 0.5).extrude(0.01).translate((0, 0, -0.01)),
                                top_slab(TOP[0] - 2 * (WALL + CLR), TOP[1] - 2 * (WALL + CLR), CEIL, 0.8)])
    plate = Manifold.cube((BOT[0], BOT[1], PLATE_T), True).translate((0, 0, CEIL - PLATE_T / 2))
    bosses = Manifold.batch_boolean([Manifold.cylinder(CEIL - BOSS_Z, BOSS_D / 2, circular_segments=64).translate((x, SOCKET_DY, BOSS_Z))
                                     for x in XS], OpType.Add)
    stems = ((plate + bosses) ^ room) - crosses()
    # snap bumps on the front and back walls: a ramp from nothing at zb - 0.6 to BUMP from the wall at zb (flat top
    # just under the plate), so the plate slides past on the way up and rests on them
    zb = CEIL - PLATE_T - 0.05 - BUMP_DROP
    def inside(z, inset):     # cavity cross-section at height z, `inset` from the walls
        f = z / CEIL
        w = (BOT[0] - 2 * WALL) + ((TOP[0] - 2 * WALL) - (BOT[0] - 2 * WALL)) * f
        d = (BOT[1] - 2 * WALL) + ((TOP[1] - 2 * WALL) - (BOT[1] - 2 * WALL)) * f
        return rrect(w - 2 * inset, d - 2 * inset, 0.8).translate((0, TOP_DY * f)).extrude(0.01).translate((0, 0, z))
    ramp = Manifold.batch_hull([inside(zb - RAMP_H, 0.0), inside(zb - 0.01, BUMP)])
    ring = (inner ^ Manifold.cube((BOT[0], BOT[1] * 2, RAMP_H), True).translate((0, 0, zb - RAMP_H / 2))) - ramp
    for bx in (-6.0, 6.0):
        cap = cap + (ring ^ Manifold.cube((5.0, BOT[1] * 2, RAMP_H), True).translate((bx, 0, zb - RAMP_H / 2)))
else:
    for x in XS:
        boss = Manifold.cylinder(H_FRONT, BOSS_D / 2, circular_segments=64).translate((x, SOCKET_DY, BOSS_Z)) ^ outer
        cap = cap + boss
    cap = cap - crosses()

# microphone icon (capsule, U-shaped holder, stem, base), inlaid ICON_DEPTH into the dished top, flush
def mic(h):
    k = h / 8.0
    capsule = rrect(3.0 * k, 4.8 * k, 1.5 * k - 0.01).translate((0, 1.6 * k))
    ring = CrossSection.circle(2.6 * k, 64) - CrossSection.circle(2.0 * k, 64)
    holder = (ring ^ CrossSection.square((6 * k, 3 * k)).translate((-3 * k, -3 * k))).translate((0, 1.0 * k))
    stem = CrossSection.square((0.6 * k, 1.6 * k), True).translate((0, -2.25 * k))   # overlaps the holder: no touching edge
    base = rrect(3.0 * k, 0.6 * k, 0.29 * k).translate((0, -3.1 * k))
    return capsule + holder + stem + base


icon = mic(ICON_H).translate((0, TOP_DY))
cut = (outer.translate((0, 0, 2.0)) - outer.translate((0, 0, -ICON_DEPTH))) ^ icon.extrude(40).translate((0, 0, -5))
body = max((cap - cut).decompose(), key=lambda m: m.volume()) if U > 1 else cap
icon_part = cap ^ cut                   # exactly what the body loses, so body + icon == cap

os.makedirs(os.path.join(os.path.dirname(__file__), "out"), exist_ok=True)
parts = [(f"keycap_{U}u_body", body), ("keycap_2u_icon", icon_part)] if U > 1 else [("keycap_1u", body)]
if stems is not None:
    parts += [("keycap_2u_stems_in", stems),                                              # installed (renders, views)
              ("keycap_2u_stems", stems.rotate((180, 0, 0)).translate((0, 0, CEIL)))]   # print: plate on the bed (turned over, never mirrored)
for name, m in parts:
    mesh = m.simplify(0.001).to_mesh()   # drop sub-micron edges (from the big dish cylinder) that STL floats can't hold
    tm = trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3], faces=np.asarray(mesh.tri_verts))
    path = os.path.join(os.path.dirname(__file__), "out", f"{name}.stl")
    tm.export(path)
    print(path, "watertight", tm.is_watertight, "bbox", np.round(tm.bounds, 2).tolist())
print("socket", SLOT_W, "x", SLOT_L)
