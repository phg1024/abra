#!/usr/bin/env python3
"""Agent keypad main board: RP2040 (the Raspberry Pi Pico circuit) + 10 hot-swap MX sockets + 10 SK6812MINI-E LEDs,
USB-C on the left wall. Everything is assembled on the BOTTOM; the top only meets the switches.

  KPY=~/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3
  $KPY pcb/build_pcb.py place      -> pcb/out/keypad.kicad_pcb (placed, unrouted) + keypad.dsn
  java -jar freerouting-1.9.0.jar -de pcb/out/keypad.dsn -do pcb/out/keypad.ses -mp 30
  $KPY pcb/build_pcb.py finish     -> imports the .ses, pours GND, runs DRC (pcb/out/drc.txt)

Geometry comes from cad/enclosure/build.py's numbers (flat frame: x right, y away from the user, mm), copied below
so this script runs in KiCad's own Python. KiCad coordinates: X = x + OX, Y = OY - y.
Pins are the firmware's (fw 0.15): keys GP0-GP9, knob GP12/13/14, LED data GP16, screen SPI0 GP17-22, touch I2C1
GP26/27, touch reset GP28; touch INT goes to GP29 (spare, unused by the firmware).
"""
import json
import math
import re
import sys
from pathlib import Path

import pcbnew as P

HERE = Path(__file__).resolve().parent
VARIANT = sys.argv[2] if len(sys.argv) > 2 else "rp2040"
# "rp2040" / "rp2350": the MCU on the board; "pico": wire pads to the user's Pico
assert VARIANT in ("rp2040", "rp2350", "pico")
CHIP = VARIANT != "pico"
LAYERS = 4 if CHIP else 2                      # the Pico board carries only keys and LEDs: two layers are plenty
OUT = HERE / {"rp2040": "out", "rp2350": "out-rp2350", "pico": "out-pico"}[VARIANT]
OUT.mkdir(exist_ok=True)
LIB = Path.home() / "Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"
OX, OY = 150.0, 100.0

# ---- enclosure numbers (cad/enclosure/build.py) ------------------------------------------------------------
PITCH = 19.05
NCOLS = 5
WIDE = {(2, 0): 2}
SKIP = {(2, 1), (0, 3), (0, 4), (1, 3), (1, 4)}
ENC_C = (1.5 * PITCH + 3.75, PITCH / 2 + 3.75)
KY_C = (ENC_C[0], ENC_C[1] + 3.0)                 # KY-040 board 19 x 26, header end toward the back
LED_DY = -5.08                                    # MX light window, toward the user
WALL_IN = (-56.6, 56.6, -33.6, 90.6)              # tray inner walls (X0+2.4 ...)
SCREWS = [(-54.0, -29.5), (54.0, -29.5)]          # the cover's front corner screw posts (the back ones are behind the board)

# ---- board outline (flat frame) ---------------------------------------------------------------------------
BX0, BX1, BY0, BY1 = -55.8, 55.8, -32.6, 33.5     # 0.8 mm inside the walls; back edge 1.5 mm in front of the screen
KY_CUT = (KY_C[0] - 10.5, KY_C[0] + 10.5, KY_C[1] - 14.0)   # KY-040 board + 1 mm, open to the back edge
NOTCH_R = 5.4                                     # round the front corner screw posts (collar r 4.8)
HOLES = [(-47.625, 9.525), (-9.525, 9.525), (-9.525, -29.3), (47.6, -9.525)]   # M2, onto tray posts
if CHIP:                    # under 100 mm wide (user, 2026-11-25): keys centred, 3 mm more on the left where the
    BX0, BX1 = -51.4, 48.5  # USB-C sits (left wall between the 2nd and 3rd rows, mouth 5.2 mm from the wall)
    HOLES = [(-45.5, 9.8), (-9.525, 9.525), (-9.525, -29.3), (44.5, -29.3)]
    # KY-040 opening 2 mm wider each side and open to the right edge (as the Pico board); its front edge stays,
    # the MCU sits under it
    KY_CUT = (KY_C[0] - 12.5, BX1, KY_C[1] - 14.0)
if VARIANT == "pico":       # under 100 mm wide (JLC's cheapest size): just past the outer key sockets, no wall reach
    BX0, BX1 = -48.5, 48.5
    HOLES = [(-45.5, 9.8), (-9.525, 9.525), (-9.525, -29.3), (40.0, -5.0)]
    # KY-040 opening 2 mm bigger on every side (user) and open to the right edge (no thin strip beside it)
    KY_CUT = (KY_C[0] - 12.5, BX1, KY_C[1] - 16.0)
# Pico version: the Pico hangs under the board on its own pin headers (2.5 mm plastic), pins up through the board,
# soldered on top and cut short (the cover is 2 mm above the board). Long side along x, micro-USB at the left wall.
# Its pin rows fall in the gaps between the key rows (y 9.5 and 27.3, 17.78 apart), clear of every switch body.
# Pico version: wire pads to the user's Pico (Pico pins: VBUS 40, GND, GP0-9 = KEY1-10, GP16 = LED)
J4_NETS = ["GND", "+5V"] + [f"KEY{i}" for i in range(1, 11)] + ["LED_3V3", "GND"]   # GND first: the corner pour
J4_NAMES = ["GND", "5V"] + [f"K{i}" for i in range(1, 11)] + ["LED", "GND"]           # ties to it, no island
J4_X0, J4_Y = -45.0, 30.6               # pad 1 at the left; the row runs right along the back edge
# RP2040 version: screen (1x14, module order) and KY-040 (1x5, its header order) pads in one row on the back edge
J2_X0 = -15.0                            # screen pads: the back edge, toward the chip (they crossed the board)
J3_AT = (37.2, -10.6)                    # KY-040 pads: right of the crystal, near the chip's encoder pins
USB_Y = -13.5                           # RP2040 version: USB-C centre (flat y), left wall
FANOUT = True                           # RP2040 escape vias drawn by us (True) or left to the router (False)


def K(x, y):
    return P.VECTOR2I_MM(x + OX, OY - y)


def key_centers():
    for r in range(3):
        for c in range(NCOLS):
            if (r, c) not in SKIP:
                u = WIDE.get((r, c), 1)
                yield r, c, u, (c - (NCOLS - 1) / 2 + (u - 1) / 2) * PITCH, (1 - r) * PITCH


KEYS = list(key_centers())                        # reading order: key i -> GPi
LED_CHAIN = [(0, 0), (0, 1), (0, 2), (1, 2), (1, 1), (1, 0), (2, 0), (2, 2), (2, 3), (2, 4)]   # firmware LED_FOR_KEY


# ---- parts -----------------------------------------------------------------------------------------------------
# ref: (library, footprint, value, LCSC, flat x, flat y, rotation (deg, as seen from the top), pad -> net)
PARTS = {}
board = None
nets = {}


def net(name):
    if name not in nets:
        n = P.NETINFO_ITEM(board, name)
        board.Add(n)
        nets[name] = n
    return nets[name]


def add(ref, lib, fpname, value, lcsc, x, y, rot, pads, bottom=True):
    path = str(HERE / "keypad.pretty") if lib == "keypad" else str(LIB / f"{lib}.pretty")
    fp = P.FootprintLoad(path, fpname)
    assert fp is not None, (lib, fpname)
    fp.SetReference(ref)
    fp.SetValue(value)
    board.Add(fp)
    fp.SetPosition(K(x, y))
    if bottom:
        fp.Flip(K(x, y), P.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(rot)
    for pad in fp.Pads():
        n = pads.get(pad.GetNumber())
        if n:
            pad.SetNet(net(n))
    if lcsc:
        fp.SetField("LCSC", lcsc)
    PARTS[ref] = dict(fp=fp, value=value, lcsc=lcsc, footprint=fpname)
    return fp


def padpos(ref, num):
    for pad in PARTS[ref]["fp"].Pads():
        if pad.GetNumber() == str(num):
            v = pad.GetPosition()
            return P.ToMM(v.x) - OX, OY - P.ToMM(v.y)
    raise KeyError((ref, num))


def padpos_all(ref, num):
    out = []
    for pad in PARTS[ref]["fp"].Pads():
        if pad.GetNumber() == str(num):
            v = pad.GetPosition()
            out.append((P.ToMM(v.x) - OX, OY - P.ToMM(v.y)))
    return out


FANOUT_VIAS = []
VIA_NETS = {}                            # net -> our vias (x, y, r): pad_via can share one


def track(x0, y0, x1, y1, netname, w, layer=None):
    tr = P.PCB_TRACK(board)
    tr.SetStart(K(x0, y0))
    tr.SetEnd(K(x1, y1))
    tr.SetWidth(P.FromMM(w))
    tr.SetLayer(P.B_Cu if layer is None else layer)
    tr.SetNet(net(netname))
    tr.SetLocked(True)                    # exported as fixed wiring: the router keeps it
    board.Add(tr)


def via(x, y, netname, d=0.5, drill=0.3):
    v = P.PCB_VIA(board)
    v.SetPosition(K(x, y))
    v.SetWidth(P.FromMM(d))
    v.SetDrill(P.FromMM(drill))
    v.SetNet(net(netname))
    v.SetLocked(True)
    board.Add(v)
    FANOUT_VIAS.append((x, y, d / 2))
    VIA_NETS.setdefault(netname, []).append((x, y, d / 2))


def free(cx, cy, hx, hy, courtyards=True, own=None):
    """True when the box (centre, half sizes; flat frame) touches no pad or fan-out via and stays 0.4 inside the edge."""
    if any(abs(vx - cx) < hx + vr + 0.13 and abs(vy - cy) < hy + vr + 0.13 for vx, vy, vr in FANOUT_VIAS):
        return False
    if any(x0 < cx + hx and cx - hx < x1 and y0 < cy + hy and cy - hy < y1 for x0, x1, y0, y1 in KEEP_RECTS):
        return False
    if any(abs(px - cx) < hx + 3.3 and abs(py - cy) < hy + 3.3 for px, py in HOLES):   # tray posts (r 3) under the holes
        return False
    if not (BX0 + 0.4 < cx - hx and cx + hx < BX1 - 0.4 and BY0 + 0.4 < cy - hy and cy + hy < BY1 - 0.4):
        return False
    if KY_CUT[0] - 0.4 < cx + hx and cx - hx < KY_CUT[1] + 0.4 and cy + hy > KY_CUT[2] - 0.4:
        return False
    for fp in board.GetFootprints():
        if courtyards and fp.GetReference()[0] in "UYJSCRL":   # parts (not the LEDs: their keep-outs): courtyards too
            bb = fp.GetCourtyard(P.B_CrtYd if fp.IsFlipped() else P.F_CrtYd).BBox()
            x0, x1 = P.ToMM(bb.GetLeft()) - OX, P.ToMM(bb.GetRight()) - OX
            y0, y1 = OY - P.ToMM(bb.GetBottom()), OY - P.ToMM(bb.GetTop())
            if bb.GetWidth() > 0 and x0 < cx + hx and cx - hx < x1 and y0 < cy + hy and cy - hy < y1:
                return False
        for pad in fp.Pads():
            bb = pad.GetBoundingBox()
            if own is not None and (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()) == own:
                continue
            g = 0.3 if pad.GetAttribute() == P.PAD_ATTRIB_NPTH else 0.0     # hole clearance 0.2 + courtyard
            x0, x1 = P.ToMM(bb.GetLeft()) - OX - g, P.ToMM(bb.GetRight()) - OX + g
            y0, y1 = OY - P.ToMM(bb.GetBottom()) - g, OY - P.ToMM(bb.GetTop()) + g
            if x0 < cx + hx and cx - hx < x1 and y0 < cy + hy and cy - hy < y1:
                return False
    return True


def spot(tx, ty, rot=0, hx=1.0, hy=0.55):
    """Nearest free place to (tx, ty) for a small part (half sizes for rotation 0) on a 0.25 mm grid."""
    if rot in (90, 270):
        hx, hy = hy, hx
    for _, x, y in sorted((math.hypot(i * 0.25, j * 0.25), tx + i * 0.25, ty + j * 0.25)
                          for i in range(-40, 41) for j in range(-40, 41)):
        if free(x, y, hx, hy):
            return x, y
    raise RuntimeError(("no room near", tx, ty))


def C(ref, val, lcsc, x, y, rot, a, b, size="0402"):
    lib = {"0402": "C_0402_1005Metric", "0603": "C_0603_1608Metric", "0805": "C_0805_2012Metric"}[size]
    return add(ref, "Capacitor_SMD", lib, val, lcsc, x, y, rot, {"1": a, "2": b})


def R(ref, val, lcsc, x, y, rot, a, b):
    return add(ref, "Resistor_SMD", "R_0402_1005Metric", val, lcsc, x, y, rot, {"1": a, "2": b})


LCSC = {"4u7": "C23733", "33R": "C25105", "L3u3": "C42411119", "RP2350A": "C42411118", "ABM8": "C20625731",
        "100n": "C1525", "1u": "C52923", "10u": "C19702", "22u": "C45783", "15p": "C1548", "27R": "C25100",
        "1k": "C11702", "5k1": "C25905", "10k": "C25744", "33R": "C25105"}


COPPER = (P.F_Cu, P.In1_Cu, P.In2_Cu, P.B_Cu) if LAYERS == 4 else (P.F_Cu, P.B_Cu)


def rules(b):
    """JLCPCB 4-layer limits are 0.09 mm track/space and 0.15 mm drills; we stay well above them."""
    b.SetCopperLayerCount(LAYERS)
    if LAYERS == 4:
        b.SetLayerType(P.In1_Cu, P.LT_POWER)
        b.SetLayerType(P.In2_Cu, P.LT_SIGNAL)
    ds = b.GetDesignSettings()
    ds.SetBoardThickness(P.FromMM(1.6))
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(P.FromMM(0.13))
    nc.SetTrackWidth(P.FromMM(0.15))
    nc.SetViaDiameter(P.FromMM(0.5))
    nc.SetViaDrill(P.FromMM(0.3))
    pw = P.NETCLASS("Power")
    pw.SetClearance(P.FromMM(0.13))      # Freerouting applies the default clearance between classes anyway
    pw.SetTrackWidth(P.FromMM(0.45))
    pw.SetViaDiameter(P.FromMM(0.7))
    pw.SetViaDrill(P.FromMM(0.35))
    ds.m_NetSettings.SetNetclass("Power", pw)
    ds.m_NetSettings.SetNetclassPatternAssignment("+5V", "Power")      # +3V3 stays thin: it enters 0.2 mm QFN pads
    ds.m_CopperEdgeClearance = P.FromMM(0.2)
    ds.m_MinClearance = P.FromMM(0.13)
    ds.m_TrackMinWidth = P.FromMM(0.15)
    ds.m_ViasMinSize = P.FromMM(0.35)        # the RP2040 fan-out vias (JLC 4-layer: 0.2 drill is fine)
    ds.m_MinThroughDrill = P.FromMM(0.2)
    ds.m_HoleClearance = P.FromMM(0.2)


def rp2350_block():
    """RP2350A (QFN-60) with its side 4 (pins 46-60: core regulator, USB, QSPI) copied from Raspberry Pi's RP2350A
    Minimal design (pcb/rp2350_ref.json, see extract_rp2350_ref.py): regulator parts, their copper (tracks, vias, the
    small priority pours), the USB series resistors, the flash with its decoupling and BOOTSEL resistor, all at the
    reference's positions relative to the chip. Raspberry Pi: copy that regulator layout exactly, inductor polarity
    included. Our parts are on the bottom, so the block lands mirrored: the same copper seen from the other side.
    Returns what the shared escape / decoupling code needs."""
    import json
    ref = json.loads((HERE / "rp2350_ref.json").read_text())
    ux, uy1 = 24.6, -5.0
    gp = {0: 2, 1: 3, 2: 4, 3: 5, 4: 7, 5: 8, 6: 9, 7: 10, 8: 12, 9: 13, 10: 14, 11: 15, 12: 16, 13: 17, 14: 18,
          15: 19, 16: 27, 17: 28, 18: 29, 19: 31, 20: 32, 21: 33, 22: 34, 23: 35, 24: 36, 25: 37, 26: 40, 27: 41,
          28: 42, 29: 43}                         # GPIO -> QFN-60 pin (KiCad RP2350A symbol / datasheet pinout)
    use = {**{g: f"KEY{g + 1}" for g in range(10)}, 12: "ENC_A", 13: "ENC_B", 14: "ENC_SW", 15: "CTP_INT",
           16: "LED_3V3", 17: "LCD_CS", 18: "LCD_SCK", 19: "LCD_MOSI", 20: "LCD_DC", 21: "LCD_RST", 22: "LCD_BL",
           26: "CTP_SDA", 27: "CTP_SCL", 28: "CTP_RST"}
    io = {gp[g]: n for g, n in use.items()}
    io.update({1: "+3V3", 11: "+3V3", 20: "+3V3", 30: "+3V3", 38: "+3V3", 45: "+3V3",   # IOVDD
               6: "+1V1", 23: "+1V1", 39: "+1V1",                                       # DVDD
               44: "+3V3",                                                             # ADC_AVDD
               21: "XIN", 22: "XOUT", 24: "SWCLK", 25: "SWDIO", 26: "RUN", 61: "GND"})
    io.update({int(k): v for k, v in ref["chip_pins"].items() if 46 <= int(k) <= 60})  # side 4 as in the reference
    u1 = add("U1", "Package_DFN_QFN", "QFN-60-1EP_7x7mm_P0.4mm_EP3.4x3.4mm", "RP2350A", LCSC["RP2350A"],
             ux, uy1, 270, {str(k): v for k, v in io.items()})
    # side 4 faces left (toward the strip with the flash), and pin 47 lies below pin 48, so the reference's flash
    # (up and outward of pin 48 there) lands in the strip here
    assert sum(padpos("U1", k)[0] for k in range(46, 61)) / 15 < ux - 3
    assert padpos("U1", 47)[1] < padpos("U1", 48)[1]

    # the reference frame (t along the row from pin 48 to 47, n outward, origin at pin 48's outer pad end)
    (x48, y48), (x47, y47) = padpos("U1", 48), padpos("U1", 47)
    tx, ty = x47 - x48, y47 - y48
    l = math.hypot(tx, ty)
    tx, ty = tx / l, ty / l
    nx, ny = x48 - ux, y48 - uy1
    d = nx * tx + ny * ty
    nx, ny = nx - d * tx, ny - d * ty
    l = math.hypot(nx, ny)
    nx, ny = nx / l, ny / l
    p48 = next(p for p in PARTS["U1"]["fp"].Pads() if p.GetNumber() == "48")
    half = max(P.ToMM(p48.GetSize().x), P.ToMM(p48.GetSize().y)) / 2
    ox, oy = x48 + nx * half, y48 + ny * half
    M = lambda q: (ox + q[0] * tx + q[1] * nx, oy + q[0] * ty + q[1] * ny)

    def like(rf, ref_name, lib, fpname, value, lcsc):
        """Our part where the reference has its part: centre on the reference pads, the rotation that puts every pad
        number on its reference pad, nets from the reference."""
        rp = ref["parts"][ref_name]["pads"]
        pts = [M(v["at"]) for v in rp.values()]
        cx, cy = sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts)
        fp = add(rf, lib, fpname, value, lcsc, cx, cy, 0, {k: v["net"] for k, v in rp.items()})
        err = lambda: sum(math.dist(padpos(rf, k), M(v["at"])) for k, v in rp.items())
        best = min((0, 90, 180, 270), key=lambda r: (fp.SetOrientationDegrees(r), err())[1])
        fp.SetOrientationDegrees(best)
        assert err() / len(rp) < 0.25, (rf, err())
        return fp

    like("L1", "L1", "keypad", "L_AOTA-B201610S_RPi", "3.3uH AOTA-B201610S3R3-101-T", LCSC["L3u3"])
    like("C60", "C6", "keypad", "C_0402_RPi_Wide", "4.7uF", LCSC["4u7"])                # VREG_VIN
    like("C61", "C7", "keypad", "C_0402_RPi_Wide", "4.7uF", LCSC["4u7"])                # regulator output (DVDD)
    like("C62", "C9", "Capacitor_SMD", "C_0402_1005Metric", "4.7uF", LCSC["4u7"])       # VREG_AVDD filter
    like("R11", "R3", "Resistor_SMD", "R_0402_1005Metric", "33", LCSC["33R"])
    like("C63", "C12", "Capacitor_SMD", "C_0402_1005Metric", "100nF", LCSC["100n"])     # USB_OTP_VDD / QSPI_IOVDD
    like("R5", "R7", "Resistor_SMD", "R_0402_1005Metric", "27", LCSC["27R"])
    like("R6", "R8", "Resistor_SMD", "R_0402_1005Metric", "27", LCSC["27R"])
    like("U2", "U3", "Package_SO", "SOIC-8_5.3x5.3mm_P1.27mm", "W25Q128JVSIQ", "C97521")
    like("C30", "C2", "Capacitor_SMD", "C_0402_1005Metric", "100nF", LCSC["100n"])
    # Their BOOTSEL resistor (R6), the 0R link R10 (RP2354 option) and the DNF pull-up sit beyond the flash, where
    # our middle key's socket is: QSPI_SS here ends at the flash's pin 1 straight from the side, and the BOOTSEL
    # resistor + pads go in free space nearby (not layout critical).
    on_board = lambda q: (BX0 + 0.6 < q[0] < BX1 - 0.6 and BY0 + 0.6 < q[1] < BY1 - 0.6
                          and not (KY_CUT[0] - 0.6 < q[0] < KY_CUT[1] + 0.6 and q[1] > KY_CUT[2] - 0.6))
    lay = {"F.Cu": P.B_Cu, "B.Cu": P.F_Cu}        # their top is our bottom
    for t in ref["tracks"]:
        if t["net"] == "BOOT" or t["net"] == "QSPI_SS" and max(t["a"][1], t["b"][1]) > 11.0:
            continue
        if on_board(M(t["a"])) and on_board(M(t["b"])):
            track(*M(t["a"]), *M(t["b"]), t["net"], t["w"], lay[t["layer"]])
    f1 = ref["parts"]["U3"]["pads"]["1"]["at"]
    track(*M((-14.4, 6.2)), *M((-14.4, f1[1])), "QSPI_SS", 0.15)
    track(*M((-14.4, f1[1])), *M(f1), "QSPI_SS", 0.15)
    for v in ref["vias"]:
        if on_board(M(v["at"])):
            via(*M(v["at"]), v["net"], v["d"], v["drill"])
    for z in ref["zones"]:
        zz = P.ZONE(board)
        zz.SetLayer(lay[z["layers"][0]])
        zz.SetNet(net(z["net"]))
        zz.SetAssignedPriority(z["priority"])
        zz.SetLocalClearance(P.FromMM(z["clearance"]))
        zz.SetMinThickness(P.FromMM(z["min_width"]))
        zz.SetPadConnection(P.ZONE_CONNECTION_FULL)
        zz.SetIslandRemovalMode(P.ISLAND_REMOVAL_MODE_NEVER)
        o = zz.Outline()
        o.NewOutline()
        for q in z["pts"]:
            v = K(*M(q))
            o.Append(v.x, v.y)
        board.Add(zz)
    # keep the shared code's decoupling caps and our own small parts off the copied copper: a small box round every
    # copied track and pour (the parts' pads are checked anyway)
    for t in ref["tracks"]:
        (xa, ya), (xb, yb) = M(t["a"]), M(t["b"])
        g = t["w"] / 2 + 0.3
        KEEP_RECTS.append((min(xa, xb) - g, max(xa, xb) + g, min(ya, yb) - g, max(ya, yb) + g))
    for z in ref["zones"]:
        q = [M(v) for v in z["pts"]]
        KEEP_RECTS.append((min(v[0] for v in q) - 0.3, max(v[0] for v in q) + 0.3,
                           min(v[1] for v in q) - 0.3, max(v[1] for v in q) + 0.3))

    # crystal right of the chip (XIN / XOUT, pins 21 / 22, face right), Raspberry Pi's ABM8-272-T3 + 15 pF + 1 k
    xx, xy = ux + 10.2, uy1
    add("Y1", "Crystal", "Crystal_SMD_3225-4Pin_3.2x2.5mm", "12MHz ABM8-272-T3", LCSC["ABM8"], xx, xy, 0,
        {"1": "XIN", "2": "GND", "3": "XTAL_O", "4": "GND"})
    C("C31", "15pF", LCSC["15p"], *spot(xx, xy + 3.0), 0, "XIN", "GND")
    C("C32", "15pF", LCSC["15p"], *spot(xx, xy - 3.0), 0, "XTAL_O", "GND")
    R("R4", "1k", LCSC["1k"], *spot(xx + 3.4, xy, 90), 90, "XOUT", "XTAL_O")
    # strip left of the KY-040 opening: LDO, BOOT and RESET pads, RUN pull-up, SWD pads
    lx, ly = 13.6, 21.0
    add("U3", "Package_TO_SOT_SMD", "SOT-23-5", "ME6211C33M5G-N", "C82942", lx, ly, 0,
        {"1": "+5V", "2": "GND", "3": "+5V", "5": "+3V3"})
    C("C2", "10uF", LCSC["10u"], lx - 3.6, ly, 90, "+5V", "GND", "0603")
    C("C3", "10uF", LCSC["10u"], lx + 3.6, ly, 90, "+3V3", "GND", "0603")
    R("R3", "1k", LCSC["1k"], *spot(*M((-15.6, 8.0)), 90), 90, "QSPI_SS", "BOOT")    # BOOTSEL: short BOOT to GND
    add("JP1", "Jumper", "SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", "BOOT", "", *spot(*M((-17.6, 8.0)), 0, 1.6, 1.1),
        0, {"1": "BOOT", "2": "GND"})
    add("JP2", "Jumper", "SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", "RESET", "", 16.8, 26.0, 0,
        {"1": "RUN", "2": "GND"})
    R("R7", "10k", LCSC["10k"], 16.8, 28.6, 0, "RUN", "+3V3")
    add("TP1", "TestPoint", "TestPoint_Pad_D1.0mm", "SWCLK", "", 10.6, 26.0, 0, {"1": "SWCLK"})
    add("TP2", "TestPoint", "TestPoint_Pad_D1.0mm", "SWDIO", "", 10.6, 28.6, 0, {"1": "SWDIO"})
    # 100 nF on every supply pin the copied block doesn't already serve
    caps = [(p_, "100nF") for p_ in (6, 23, 39, 1, 11, 20, 30, 38, 45, 44)]   # DVDD first: the core needs them closest
    return io, ux, uy1, 60, set(range(46, 61)), caps


def build():
    global board
    board = P.BOARD()
    rules(board)
    outline()

    # ---- keys + LEDs --------------------------------------------------------------------------------------------
    for i, (r, c, u, kx, ky) in enumerate(KEYS):
        add(f"SW{i + 1}", "keypad", "MX_Hotswap_2u" if u == 2 else "MX_Hotswap_1u", "CPG151101S11-16 hot-swap",
            "C41430893", kx, ky, 180, {"1": f"KEY{i + 1}", "2": "GND"})
    for j, (r, c) in enumerate(LED_CHAIN):
        kx, ky = next((k[3], k[4]) for k in KEYS if (k[0], k[1]) == (r, c))
        din = "LED_DIN" if j == 0 else f"LED_D{j}"
        dout = f"LED_D{j + 1}" if j < len(LED_CHAIN) - 1 else "LED_END"
        # KiCad's SK6812MINI-E pads: 1 VSS, 2 DIN, 3 VDD, 4 DOUT (checked against the datasheet: see README)
        add(f"D{j + 1}", "LED_SMD", "LED_SK6812MINI-E_3.2x2.8mm_P1.5mm_ReverseMount", "SK6812MINI-E", "C5149201",
            kx, ky + LED_DY, 0, {"1": "GND", "2": din, "3": "+5V", "4": dout})
        C(f"C{40 + j}", "100nF", LCSC["100n"], kx + 5.7, ky + LED_DY, 90, "+5V", "GND")
        keepout(kx, ky + LED_DY, 2.05, 1.85)      # the LED's hole (3.4 x 3.0) + 0.35: the router cannot see footprint cut-outs

    if VARIANT == "pico":
        # the user's Pico stays where the hand-wired build has it (under the screen, own standoffs, micro-USB in the
        # back wall): one row of wire pads along the back edge; the screen and the KY-040 keep their own wires to it
        add("J4", "keypad", "Holes_1x14", "to Pico", "", J4_X0, J4_Y, 90,
            {str(i + 1): n for i, n in enumerate(J4_NETS)}, bottom=False)

    if CHIP:
        # The MCU sits in the band under the KY-040 opening (the empty second-row places), its QSPI / USB side
        # toward the flash in the strip left of the opening, the crystal on its right; LDO, BOOT / RESET pads and SWD
        # pads in that strip. USB-C on the left wall between the 2nd and 3rd rows (user).
        # ---- USB-C, ESD ----------------------------------------------------------------------------------------
        # left wall between the 2nd and 3rd rows (user): its plated shell legs come up through the board clear of
        # the 2nd-row switch housing above (1.1 mm) and the 2u stabilizer housing beside them (1 mm)
        uy = USB_Y
        j1 = add("J1", "Connector_USB", "USB_C_Receptacle_HRO_TYPE-C-31-M-12", "TYPE-C-31-M-12", "C165948",
                 BX0 + 3.0, uy, 90, {"A1": "GND", "B1": "GND", "A12": "GND", "B12": "GND", "A4": "+5V", "B4": "+5V",
                                     "A9": "+5V", "B9": "+5V", "A5": "CC1", "B5": "CC2", "A6": "USB_DP_C",
                                     "B6": "USB_DP_C", "A7": "USB_DM_C", "B7": "USB_DM_C", "SH": "GND"})
        if padpos("J1", "A1")[0] < BX0 + 3.0:        # contacts must face the board, the mouth the wall
            j1.SetOrientationDegrees(270)
        assert padpos("J1", "A1")[0] > BX0 + 3.0
        # ESD in the channel between the 2nd and 3rd rows, right of the stabilizer hole, where the USB pair starts:
        # D+ pins (1, 6) on the upper row, D- (3, 4) on the lower, so the pair leaves it in order
        u4 = add("U4", "Package_TO_SOT_SMD", "SOT-23-6", "USBLC6-2SC6", "C7519",
                 *spot(-37.5, -9.6, 0, 1.8, 2.1), 0,
                 {"1": "USB_DP_C", "6": "USB_DP_C", "3": "USB_DM_C", "4": "USB_DM_C", "2": "GND", "5": "+5V"})
        if padpos("U4", 1)[1] < padpos("U4", 3)[1]:
            u4.SetOrientationDegrees(180)
        # its VBUS pin sits between the two I/O pins the USB pairs come in on: a via under the body takes it
        # down (the router never found its way in)
        # ... and its GND pin, between the same pairs on the other side, likewise: two vias side by side under it
        (ex, ey), (gx_, gy_) = padpos("U4", 5), padpos("U4", 2)
        mx_, my_ = (ex + gx_) / 2, (ey + gy_) / 2
        ax_, ay_ = padpos("U4", 4)[0] - padpos("U4", 6)[0], padpos("U4", 4)[1] - padpos("U4", 6)[1]
        al_ = math.hypot(ax_, ay_)
        ax_, ay_ = 0.55 * ax_ / al_, 0.55 * ay_ / al_              # VBUS via toward pin 4, GND via toward pin 1
        track(ex, ey, mx_ + ax_, my_ + ay_, "+5V", 0.25)
        via(mx_ + ax_, my_ + ay_, "+5V")
        track(gx_, gy_, mx_ - ax_, my_ - ay_, "GND", 0.25)
        via(mx_ - ax_, my_ - ay_, "GND")
        # CC pull-downs at the end of the contact row nearer their own pin
        for rr, cc, pin in (("R1", "CC1", "A5"), ("R2", "CC2", "B5")):
            py_ = padpos("J1", pin)[1]
            R(rr, "5.1k", LCSC["5k1"], *spot(-47.0, uy + math.copysign(5.6, py_ - uy)), 0, cc, "GND")
        # the two VBUS contact pairs are not joined inside the receptacle and the signal contacts sit between them:
        # each pair gets a via, the router joins them on an inner layer
        j1fp = PARTS["J1"]["fp"]
        for pin in ("A4", "A9"):
            pad_via(j1fp, next(p for p in j1fp.Pads() if p.GetNumber() == pin), "+5V", 0.4)
        # VBUS straight to the LEDs and the LDO (no fuse: the host limits it). One net name for both.
        # VBUS capacitance under USB's 10 uF plug-in budget: C1 4.7 + C2 1 + C5 1 + 11 x 100 nF = 7.8 uF nominal
        C("C1", "4.7uF", LCSC["4u7"], *spot(-45.0, uy - 8.0, 0, 1.0, 0.6), 0, "+5V", "GND", "0402")

        if VARIANT == "rp2040":
            # ---- RP2040 ---------------------------------------------------------------------------------------------
            ux, uy1 = 27.0, -5.0          # 2.4 right of the band centre: room left of it for the key lines
            io = {1: "+3V3", 10: "+3V3", 22: "+3V3", 33: "+3V3", 42: "+3V3", 49: "+3V3", 48: "+3V3", 43: "+3V3", 44: "+3V3",
                  45: "VREG_OUT", 23: "VREG_OUT", 50: "VREG_OUT", 57: "GND", 19: "GND",
                  20: "XIN", 21: "XOUT", 24: "SWCLK", 25: "SWDIO", 26: "RUN",
                  46: "USB_DM", 47: "USB_DP",
                  51: "QSPI_SD3", 52: "QSPI_SCLK", 53: "QSPI_SD0", 54: "QSPI_SD2", 55: "QSPI_SD1", 56: "QSPI_SS",
                  15: "ENC_A", 16: "ENC_B", 17: "ENC_SW", 27: "LED_3V3",
                  28: "LCD_CS", 29: "LCD_SCK", 30: "LCD_MOSI", 31: "LCD_DC", 32: "LCD_RST", 34: "LCD_BL",
                  38: "CTP_SDA", 39: "CTP_SCL", 40: "CTP_RST", 41: "CTP_INT"}   # touch INT on GP29, by the
            # other touch pins (GP15 by the crystal had no way out; the firmware doesn't use INT)
            for g in range(10):
                io[2 + g if g < 8 else 3 + g] = f"KEY{g + 1}"
            u1 = add("U1", "Package_DFN_QFN", "QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm", "RP2040", "C2040",
                     ux, uy1, 0, {str(k): v for k, v in io.items()})
            # turn it so pins 43-56 (QSPI, USB) face left, toward the flash in the strip up there; XIN / XOUT face right
            side_x = lambda: sum(padpos("U1", k)[0] for k in range(43, 57)) / 14
            u1.SetOrientationDegrees(min((0, 90, 180, 270), key=lambda r: (u1.SetOrientationDegrees(r), side_x())[1]))
            # flash (W25Q, SOIC-8 208 mil) in the strip left of the KY-040 opening, just above the chip's QSPI side
            fx, fy = 13.6, 8.0
            add("U2", "Package_SO", "SOIC-8_5.3x5.3mm_P1.27mm", "W25Q128JVSIQ", "C97521", fx, fy, 90,
                {"1": "QSPI_SS", "2": "QSPI_SD1", "3": "QSPI_SD2", "4": "GND", "5": "QSPI_SD0", "6": "QSPI_SCLK",
                 "7": "QSPI_SD3", "8": "+3V3"})
            C("C30", "100nF", LCSC["100n"], *spot(fx, fy + 6.0), 0, "+3V3", "GND")
            # USB series resistors side by side just off the chip's USB pins (D+ above D-), pad 1 toward the chip:
            # the coupled pair from the ESD ends at their outer pads
            for rr, a_, b_, ty_ in (("R5", "USB_DP", "USB_DP_C", uy1 - 0.4), ("R6", "USB_DM", "USB_DM_C", uy1 - 1.6)):
                rfp = R(rr, "27", LCSC["27R"], *spot(ux - 7.4, ty_), 0, a_, b_)
                if padpos(rr, 1)[0] < padpos(rr, 2)[0]:
                    rfp.SetOrientationDegrees(180)
            # crystal just right of the chip's XIN / XOUT pins (20 / 21), XIN pad toward them; the 1 k level with
            # XOUT between the chip and the crystal (the escape vias of pins 22-28 wall off any way down), XTAL_O on
            # between the crystal's pad rows to its pad: the loop stays short, on B.Cu, no vias
            xx, xy = ux + 9.8, uy1
            # Raspberry Pi's crystal (ABM8-272-T3, 10 pF load) for the 15 pF + 1 k below; C9002 (20 pF load) ran fast
            add("Y1", "Crystal", "Crystal_SMD_3225-4Pin_3.2x2.5mm", "12MHz ABM8-272-T3", LCSC["ABM8"], xx, xy, 0,
                {"1": "XIN", "2": "GND", "3": "XTAL_O", "4": "GND"})
            r4 = R("R4", "1k", LCSC["1k"], *spot(xx - 3.2, padpos("U1", 21)[1] - 0.15), 0, "XOUT", "XTAL_O")   # clear of pin 22's via
            if padpos("R4", 1)[0] > padpos("R4", 2)[0]:
                r4.SetOrientationDegrees(180)
            C("C31", "15pF", LCSC["15p"], *spot(xx, xy + 2.4), 0, "XIN", "GND")
            C("C32", "15pF", LCSC["15p"], *spot(xx + 3.0, xy - 0.85, 90), 90, "XTAL_O", "GND")
            # strip left of the KY-040 opening: LDO, BOOT and RESET pads, RUN pull-up, SWD pads
            lx, ly = 13.6, 21.0
            add("U3", "Package_TO_SOT_SMD", "SOT-23-5", "ME6211C33M5G-N", "C82942", lx, ly, 0,
                {"1": "+5V", "2": "GND", "3": "+5V", "5": "+3V3"})
            C("C2", "1uF", LCSC["1u"], lx - 3.6, ly, 90, "+5V", "GND", "0402")      # LDO input (ME6211: 1 uF)
            C("C3", "10uF", LCSC["10u"], lx + 3.6, ly, 90, "+3V3", "GND", "0603")

            # BOOTSEL resistor right at the flash's chip select, the long BOOT line on its far side (RPi guide)
            R("R3", "1k", LCSC["1k"], *spot(*padpos("U2", 1)), 0, "QSPI_SS", "BOOT")
            bx_, by_ = padpos("R3", 2)
            add("JP1", "Jumper", "SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", "BOOT", "",
                *spot(bx_ + 1.6, by_ + 0.8, 90, 1.6, 1.1), 90, {"1": "BOOT", "2": "GND"})   # BOOT pads beside it
            # RESET pads, RUN pull-up and SWD pads right of the crystal, next to the chip's SWCLK / SWDIO / RUN side
            # (from the strip on the far side those three long lines did not route)
            add("JP2", "Jumper", "SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", "RESET", "",
                *spot(ux + 7.0, uy1 - 6.0, 0, 1.6, 1.1), 0, {"1": "RUN", "2": "GND"})   # below-right, clear of Y1
            r7 = R("R7", "10k", LCSC["10k"], *spot(ux + 7.0, uy1 - 4.0), 0, "RUN", "+3V3")
            if padpos("R7", 2)[0] > padpos("R7", 1)[0]:      # +3V3 end toward the chip (the router missed it)
                r7.SetOrientationDegrees(180)
            add("TP1", "TestPoint", "TestPoint_Pad_D1.0mm", "SWCLK", "", *spot(40.0, -1.0, 0, 0.8, 0.8), 0,
                {"1": "SWCLK"})
            add("TP2", "TestPoint", "TestPoint_Pad_D1.0mm", "SWDIO", "", *spot(42.6, -1.0, 0, 0.8, 0.8), 0,
                {"1": "SWDIO"})

            # TESTEN (19) to GND: a stub straight into the exposed pad (the router treats GND as a plane and skips it)
            x19, y19 = padpos("U1", 19)
            if abs(x19 - ux) > abs(y19 - uy1):
                track(x19, y19, x19 + math.copysign(2.4, ux - x19), y19, "GND", 0.2)
            else:
                track(x19, y19, x19, y19 + math.copysign(2.4, uy1 - y19), "GND", 0.2)
            # no escape via for XIN / XOUT (straight to the crystal on B.Cu), DVDD 23 and VREG_VOUT 45 (straight to
            # their caps, which sit where the via would have walled them off), USB 46 / 47 (straight to R5 / R6)
            # and VREG_VIN 44 (joined to pin 43 next to it, which keeps its via): that frees the room for C21
            npins, skip = 56, {20, 21, 23, 44, 45, 46, 47}
            caps = [(1, "100nF"), (10, "100nF"), (22, "100nF"), (33, "100nF"), (42, "100nF"), (49, "100nF"),
                    (48, "1uF"), (43, "100nF"), (23, "100nF"), (50, "100nF"), (44, "100nF"), (45, "1uF")]   # 48's cap (C16) lands
            # below-left by VREG_VIN 44 (the left side is full): the nearest to 44, so it is the 1 uF the regulator input wants
        else:
            io, ux, uy1, npins, skip, caps = rp2350_block()

        # fan-out (off since the chip moved to the roomy band under the KY-040 opening: the router escapes it alone)
        # every other signal / supply pin gets a short stub straight out to a via, the vias in two
        # staggered rows (4.6 and 5.4 mm from the centre) so the vias fit the 0.4 mm pitch; the router only
        # has to join vias then. Decoupling caps sit outside the via rings.
        for k in range(1, npins + 1) if FANOUT else ():
            if io.get(k) in (None, "GND") or k in skip:
                continue
            px, py = padpos("U1", k)
            dx, dy = px - ux, py - uy1
            r = 4.6 if k % 2 else 5.4
            if abs(dx) > abs(dy):
                vx, vy = ux + math.copysign(r, dx), py
            else:
                vx, vy = px, uy1 + math.copysign(r, dy)
            track(px, py, vx, vy, io[k], 0.15)
            via(vx, vy, io[k], 0.35, 0.2)       # 0.35 / 0.2: a stub passes its neighbour's via 0.4 off centre
        if VARIANT == "rp2040":
            (ax, ay), (bx, by) = padpos("U1", 47), padpos("R5", 1)          # D+: along its pin row, 45 deg up to R5
            track(ax, ay, bx + abs(by - ay), ay, "USB_DP", 0.15)
            track(bx + abs(by - ay), ay, bx, by, "USB_DP", 0.15)
            (ax, ay), (bx, by) = padpos("U1", 46), padpos("R6", 1)          # D-: straight into R6's pad
            track(ax, ay, bx, ay, "USB_DM", 0.15)
            track(*padpos("U1", 44), *padpos("U1", 43), "+3V3", 0.15)          # VREG_VIN to the IOVDD pin beside it
        # decoupling: one per supply pin, just outside it; tried at growing distance and sideways shifts until its
        # pads clear every pad already placed (by 0.25 mm) and the board edge
        # DVDD 23 / VREG_VOUT 45 (RPi guide: right at the pin): pad 1 level with the pin just past the via column, a
        # straight stub to it on B.Cu, no via between; placed first so the other caps keep clear of them
        force = {23: (ux + 6.68, -0.4, 0), 45: (ux - 5.4, -0.63, 270)} if VARIANT == "rp2040" else {}
        for k, (pin, val) in sorted(enumerate(caps), key=lambda e: e[1][0] not in force):
            px, py = padpos("U1", pin)
            dx, dy = px - ux, py - uy1
            horiz = abs(dx) > abs(dy)
            done = False
            if pin in force:
                fx_, fdy, frot = force[pin]
                cfp = C(f"C{10 + k}", val, LCSC["100n" if val == "100nF" else "1u"], fx_, py + fdy, frot, io[pin], "GND")
                (qx, qy), (rx, ry) = padpos(f"C{10 + k}", 1), padpos(f"C{10 + k}", 2)
                if abs(rx - px) < abs(qx - px) or (frot != 0 and ry > qy):      # pad 1 toward the chip / on top
                    cfp.SetOrientationDegrees(cfp.GetOrientationDegrees() + 180)
                    qx, qy = padpos(f"C{10 + k}", 1)
                kx_ = qx - math.copysign(abs(qy - py), qx - px)
                track(px, py, kx_, py, io[pin], 0.15)     # 0.15: passes the next pins' vias
                track(kx_, py, qx, qy, io[pin], 0.15)
                print("cap", pin, f"C{10 + k}", "pad 1 at", round(qx, 3), round(qy, 3))
                continue
            # IOVDD 22 / DVDD 23 sit just under XOUT (21): their caps go in the usual column, 22 above XIN, 23 below XOUT,
            # leaving XIN / XOUT a straight run to the crystal and XOUT a lane down past them to R4
            pref = {22: (ux + 6.2, py + 3.0), 23: (ux + 6.2, py - 1.0)}.get(pin) if VARIANT == "rp2040" else None
            if pref and free(*pref, 0.62 / 2 + 0.15, 1.52 / 2 + 0.15):
                (cx, cy), rot, done = pref, 90, True
            for row in (() if done else (6.2, 6.5, 7.9, 9.3, 10.7)):
                for shift in (0, 1.0, -1.0, 2.0, -2.0, 3.0, -3.0):
                    if horiz:
                        cx, cy, rot, w, h = ux + math.copysign(row, dx), py + shift, 90, 0.62, 1.52
                    else:
                        cx, cy, rot, w, h = px + shift, uy1 + math.copysign(row, dy), 0, 1.52, 0.62
                    if free(cx, cy, w / 2 + 0.15, h / 2 + 0.15):
                        done = True
                        break
                if done:
                    break
            if not done:                          # no room on that side (the cut-out): nearest free spot round the chip
                cands = []
                for gx in range(-22, 23):
                    for gy in range(-22, 23):
                        x, y = ux + gx * 0.5, uy1 + gy * 0.5
                        if max(abs(x - ux), abs(y - uy1)) < 6.3:
                            continue
                        for rot, w, h in ((0, 1.52, 0.62), (90, 0.62, 1.52)):
                            cands.append((math.hypot(x - px, y - py), x, y, rot, w, h))
                for _, cx, cy, rot, w, h in sorted(cands):
                    if free(cx, cy, w / 2 + 0.15, h / 2 + 0.15):
                        done = True
                        break
            assert done, pin
            C(f"C{10 + k}", val, LCSC["100n" if val == "100nF" else "1u"], cx, cy, rot, io[pin], "GND")
        if VARIANT == "rp2040":
            # the router joins +3V3 as one tree, not each cap to its pin (C12 ended up 18 mm from pin 22): draw those
            fv = lambda pin: (ux + math.copysign(4.6 if pin % 2 else 5.4, padpos("U1", pin)[0] - ux), padpos("U1", pin)[1])
            # IOVDD 22 -> C12 (above XIN): pin 22's via, In2 up to a via at the cap's pad, as the router once had it
            (vx, vy), (qx, qy) = fv(22), padpos(f"C{10 + [p for p, _ in caps].index(22)}", 1)
            wy = qy - 0.664
            track(vx, vy, qx, vy + abs(qx - vx), "+3V3", 0.15, P.In2_Cu)
            track(qx, vy + abs(qx - vx), qx, wy, "+3V3", 0.15, P.In2_Cu)
            via(qx, wy, "+3V3")
            track(qx, wy, qx, qy, "+3V3", 0.15)
            # IOVDD 43 / VREG_VIN 44 (tied at the pins) -> the 1 uF (C16) and C20 below-left of C21: down from pin 43's
            # via between C21's ground and the chip, then left under C21's ground via to the 1 uF's pad, on to C20
            (vx, vy) = fv(43)
            (ax, ay), (bx, by) = (padpos(f"C{10 + [p for p, _ in caps].index(q)}", 1) for q in (48, 44))
            sy = ay - 0.47
            for seg in (((vx, vy), (vx, sy)), ((vx, sy), (ax + 0.45, sy)), ((ax + 0.45, sy), (ax, ay)), ((ax, ay), (bx, by))):
                track(*seg[0], *seg[1], "+3V3", 0.15)
            # DVDD 50 -> C19: on from pin 50's via along its row on B.Cu, 45 degrees into the cap's pad
            (vx, vy), (qx, qy) = fv(50), padpos(f"C{10 + [p for p, _ in caps].index(50)}", 1)
            kx_ = qx + math.copysign(abs(qy - vy), vx - qx)
            track(vx, vy, kx_, vy, "VREG_OUT", 0.15)
            track(kx_, vy, qx, qy, "VREG_OUT", 0.15)
            # IOVDD 48 / 49 -> C15, above that line: the two pins tied, pin 48's via, In2 round to a via beside the pad
            track(*padpos("U1", 49), *padpos("U1", 48), "+3V3", 0.15)
            (vx, vy), (qx, qy) = fv(48), padpos(f"C{10 + [p for p, _ in caps].index(49)}", 1)
            wx = qx - 0.65
            assert wx < vx - 0.45 and qy > vy + 0.45, (vx, vy, qx, qy)
            for seg in (((vx, vy), (wx + 0.45, vy)), ((wx + 0.45, vy), (wx, vy + 0.45)), ((wx, vy + 0.45), (wx, qy))):
                track(*seg[0], *seg[1], "+3V3", 0.15, P.In2_Cu)
            via(wx, qy, "+3V3", 0.35, 0.2)
            track(wx, qy, qx, qy, "+3V3", 0.15)

    # ---- LED level shifter: 3.3 V GP16 -> 5 V for the chain, next to the first LED --------------------------------
    if True:                    # nearest free spot to the first LED for the group (C4 above, R8 below)
        dx, dy = padpos("D1", 2)
        spots = sorted((math.hypot(x * 0.5 - dx, y * 0.5 - dy), x * 0.5, y * 0.5)
                       for x in range(-96, 97) for y in range(-64, 66))
        sx, sy = next((x, y) for _, x, y in spots if free(x, y, 2.1, 4.3))
        print("U5 at", sx, sy)
    add("U5", "Package_TO_SOT_SMD", "SOT-23-5", "74AHCT1G125", "C7484", sx, sy, 0,
        {"1": "GND", "2": "LED_3V3", "3": "GND", "4": "LED_5V", "5": "+5V"})
    C("C4", "100nF", LCSC["100n"], sx, sy + 3.0, 0, "+5V", "GND")
    R("R8", "33", LCSC["33R"], sx, sy - 3.0, 0, "LED_5V", "LED_DIN")
    if VARIANT == "pico":       # the Pico's own VBUS: no USB budget on this board
        C("C5", "10uF", LCSC["10u"], 9.0, -27.5, 0, "+5V", "GND", "0603")      # bulk at the far end of the chain
    else:
        C("C5", "1uF", LCSC["1u"], 9.0, -27.5, 0, "+5V", "GND", "0402")        # far end of the chain

    # ---- off-board wires: screen (1x14, module order) and KY-040 (1x5, its header order) ----------------------
    if VARIANT == "pico":
        for i, (hx, hy) in enumerate(HOLES):
            add(f"H{i + 1}", "MountingHole", "MountingHole_2.2mm_M2", "M2", "", hx, hy, 0, {}, bottom=False)
        gnd_fanout()
        return board
    scr = ["+3V3", "GND", "LCD_CS", "LCD_RST", "LCD_DC", "LCD_MOSI", "LCD_SCK", "LCD_BL", None, "CTP_SCL",
           "CTP_RST", "CTP_SDA", "CTP_INT", None]
    add("J2", "keypad", "Holes_1x14", "SCREEN", "", J2_X0, J4_Y, 90,
        {str(i + 1): n for i, n in enumerate(scr) if n}, bottom=False)
    enc = ["ENC_A", "ENC_B", "ENC_SW", "+3V3", "GND"]           # KY-040: CLK DT SW + GND
    add("J3", "keypad", "Holes_1x05", "KY-040", "", *J3_AT, 90, {str(i + 1): n for i, n in enumerate(enc)},
        bottom=False)

    for i, (hx, hy) in enumerate(HOLES):
        add(f"H{i + 1}", "MountingHole", "MountingHole_2.2mm_M2", "M2", "", hx, hy, 0, {}, bottom=False)
    # a 0.4 mm keep-out along the KY-040 opening's inside edges: the router hugged them (edge clearance errors)
    cx0, cx1, cy = KY_CUT
    keepout_poly([(cx0 - 0.4, cy - 0.4), (min(cx1, BX1), cy - 0.4), (min(cx1, BX1), cy), (cx0, cy), (cx0, BY1),
                  (cx0 - 0.4, BY1)])

    gnd_fanout()
    if VARIANT == "rp2040":
        usb_pair()
    return board


USB_W, USB_GAP = 0.3, 0.2    # about 90 ohm differential on F.Cu over the In1 plane (JLC04161H-7628, prepreg 0.21)


def usb_pair():
    """D+ / D- from the ESD to the series resistors as one coupled pair on F.Cu, the layer over the solid In1 GND
    plane (the router can't route pairs: it ran them apart, on different layers). A grid search (0.2 mm, 45-degree
    moves, turns cost extra) finds the pair's centre line clear of every hole, pad, via and rule area on F.Cu; the
    two tracks run 0.25 either side of it, and each end fans out to a via per line. The router joins those vias to
    the ESD and resistor pads on B.Cu (a few mm)."""
    import heapq
    G, H = 0.2, (USB_W + USB_GAP) / 2
    R_ = H + USB_W / 2 + 0.2 + 0.15                 # centre line to obstacle: half the pair, clearance, grid slack
    nx, ny = int((BX1 - BX0) / G) + 1, int((BY1 - BY0) / G) + 1
    blocked = bytearray(nx * ny)

    def mark(x0, x1, y0, y1, r=None):           # a box (inflated by R_), or a circle of radius r round its centre
        for i in range(max(0, int((x0 - R_ - BX0) / G)), min(nx, int((x1 + R_ - BX0) / G) + 2)):
            x = BX0 + i * G
            for j in range(max(0, int((y0 - R_ - BY0) / G)), min(ny, int((y1 + R_ - BY0) / G) + 2)):
                y = BY0 + j * G
                if r is None:
                    if x0 - R_ <= x <= x1 + R_ and y0 - R_ <= y <= y1 + R_:
                        blocked[i * ny + j] = 1
                elif math.hypot(x - (x0 + x1) / 2, y - (y0 + y1) / 2) <= r + R_:
                    blocked[i * ny + j] = 1
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            npth = pad.GetAttribute() == P.PAD_ATTRIB_NPTH
            if npth or pad.IsOnLayer(P.F_Cu):
                bb, g = pad.GetBoundingBox(), 0.1 if npth else 0.0
                mark(P.ToMM(bb.GetLeft()) - OX - g, P.ToMM(bb.GetRight()) - OX + g,
                     OY - P.ToMM(bb.GetBottom()) - g, OY - P.ToMM(bb.GetTop()) + g)
    for vx, vy, vr in FANOUT_VIAS:
        mark(vx, vx, vy, vy, vr)
    for k in KEEP_RECTS:
        mark(*k)
    for tr in board.GetTracks():
        if tr.GetClass() != "PCB_VIA" and tr.GetLayer() == P.F_Cu:
            (sx, sy), (ex, ey), w = P.ToMM(tr.GetStart()), P.ToMM(tr.GetEnd()), P.ToMM(tr.GetWidth()) / 2
            mark(min(sx, ex) - OX - w, max(sx, ex) - OX + w, OY - max(sy, ey) - w, OY - min(sy, ey) + w)
    for i in range(nx):
        for j in range(ny):
            if not blocked[i * ny + j] and not free_edge(BX0 + i * G, BY0 + j * G, R_ + 0.2):
                blocked[i * ny + j] = 1

    # ends: just past the ESD's far pins, and just short of the resistors' outer pads. The pair leaves the ESD and
    # reaches the resistors running +x, straight for 1 mm, then fans out to one via per line, 0.4 back (ahead) and
    # 0.4 out; the via spots must be clear on every layer (the scripted B.Cu stubs too)
    segs_ = [(P.ToMM(t.GetStart())[0] - OX, OY - P.ToMM(t.GetStart())[1], P.ToMM(t.GetEnd())[0] - OX,
              OY - P.ToMM(t.GetEnd())[1], P.ToMM(t.GetWidth()) / 2)
             for t in board.GetTracks() if t.GetClass() != "PCB_VIA"]

    def segd(px, py, x0, y0, x1, y1):
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy
        u = 0 if L2 == 0 else max(0, min(1, ((px - x0) * dx + (py - y0) * dy) / L2))
        return math.hypot(px - x0 - u * dx, py - y0 - u * dy)

    def via_ok(x, y):
        return (free(x, y, 0.4, 0.4, courtyards=False)
                and all(segd(x, y, *sg[:4]) > sg[4] + 0.25 + 0.15 for sg in segs_))

    def open_run(i, j, k):                      # k cells east of (i, j) all open
        return all(0 <= i + m < nx and not blocked[(i + m) * ny + j] for m in range(k + 1))
    u4c = [padpos("U4", k) for k in (1, 3, 4, 6)]
    rp = [padpos(r, 2) for r in ("R5", "R6")]
    ends = [(max(p[0] for p in u4c) + 2.4, sum(p[1] for p in u4c) / 4, -0.4, 0),
            (min(p[0] for p in rp) - 1.4, sum(p[1] for p in rp) / 2, 0.4, -5)]
    cells = []
    for x, y, back, run in ends:                # nearest open cell with room for the straight run and the vias
        cand = sorted(((i, j) for i in range(nx) for j in range(ny)),
                      key=lambda c: math.hypot(BX0 + c[0] * G - x, BY0 + c[1] * G - y))
        for i, j in cand[:4000]:
            X, Y = BX0 + i * G, BY0 + j * G
            if open_run(i + run, j, 5) and all(via_ok(X + back, Y + s_ * (H + 0.4)) for s_ in (1, -1)):
                cells.append((i, j))
                break
        else:
            raise RuntimeError(("no room for the USB pair end near", x, y))
    (s0i, sj), (e0i, ej) = cells
    si, ei = s0i + 5, e0i - 5                   # the search runs between the straight end runs
    D8 = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
    TURN = {0: 0.0, 1: 0.8, 2: 4.0}             # extra cost (mm) for a 45 / 90 degree turn; sharper never

    def hfun(i, j):
        dx, dy = abs(i - ei), abs(j - ej)
        return G * (max(dx, dy) + 0.4142 * min(dx, dy))
    heap = [(hfun(si, sj), 0.0, si, sj, 0)]
    best, parent = {(si, sj, 0): 0.0}, {(si, sj, 0): (s0i, sj, 0)}
    parent[(s0i, sj, 0)] = None
    goal = None
    while heap:
        _, g, i, j, d = heapq.heappop(heap)
        if (i, j, d) == (ei, ej, 0):
            goal = (e0i, ej, 0)
            parent[goal] = (i, j, d)
            break
        if g > best.get((i, j, d), 1e9):
            continue
        for t in (-2, -1, 0, 1, 2):
            nd = (d + t) % 8
            dx, dy = D8[nd]
            ni, nj = i + dx, j + dy
            if not (0 <= ni < nx and 0 <= nj < ny) or blocked[ni * ny + nj]:
                continue
            if dx and dy and (blocked[(i + dx) * ny + j] or blocked[i * ny + j + dy]):
                continue
            g2 = g + G * (1.4142 if dx and dy else 1.0) + TURN[abs(t)]
            if g2 < best.get((ni, nj, nd), 1e9):
                best[(ni, nj, nd)] = g2
                parent[(ni, nj, nd)] = (i, j, d)
                heapq.heappush(heap, (g2 + hfun(ni, nj), g2, ni, nj, nd))
    assert goal, "no room for the USB pair"
    path = [goal]
    while parent[path[-1]] is not None:
        path.append(parent[path[-1]])
    path.reverse()
    pts = [(BX0 + i * G, BY0 + j * G) for i, j, _ in path]
    verts = [pts[0]] + [pts[k] for k in range(1, len(pts) - 1) if path[k][2] != path[k + 1][2]] + [pts[-1]]
    dirs = []
    for a, b in zip(verts, verts[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        dirs.append(((b[0] - a[0]) / L, (b[1] - a[1]) / L))
    nrm = [(-dy, dx) for dx, dy in dirs]        # left of the direction of travel (ESD -> chip)
    # D+ on the left: the chip end runs toward +x with R5 (D+) above R6
    for side, netname in ((1, "USB_DP_C"), (-1, "USB_DM_C")):
        o = side * H
        line = [(verts[0][0] + nrm[0][0] * o, verts[0][1] + nrm[0][1] * o)]
        for k in range(1, len(verts) - 1):
            n0, n1 = nrm[k - 1], nrm[k]
            f = o / (1 + n0[0] * n1[0] + n0[1] * n1[1])
            line.append((verts[k][0] + (n0[0] + n1[0]) * f, verts[k][1] + (n0[1] + n1[1]) * f))
        line.append((verts[-1][0] + nrm[-1][0] * o, verts[-1][1] + nrm[-1][1] * o))
        # each end fans 0.4 out and 0.4 on, so the two vias sit 1.3 apart
        (d0x, d0y), (n0x, n0y) = dirs[0], nrm[0]
        (d1x, d1y), (n1x, n1y) = dirs[-1], nrm[-1]
        va = (line[0][0] + n0x * side * 0.4 - d0x * 0.4, line[0][1] + n0y * side * 0.4 - d0y * 0.4)
        vb = (line[-1][0] + n1x * side * 0.4 + d1x * 0.4, line[-1][1] + n1y * side * 0.4 + d1y * 0.4)
        for a, b in zip([va] + line, line + [vb]):
            track(*a, *b, netname, USB_W, P.F_Cu)
        via(*va, netname)
        via(*vb, netname)
    # no other via near the pair: a via's In1 antipad (0.3 + 0.25) stays 0.1 clear of both tracks' full width.
    # A via-only rule area per straight piece, and an octagon at each bend; the ends stay open for the pair's vias
    W = 0.8     # a via (r 0.3) just outside: centre 1.1 off the centre line, antipad edge 0.15 off the track edge
    for (a, b), (dx, dy), (nx_, ny_) in zip(zip(verts, verts[1:]), dirs, nrm):
        via_keepout([(a[0] + nx_ * W, a[1] + ny_ * W), (b[0] + nx_ * W, b[1] + ny_ * W),
                     (b[0] - nx_ * W, b[1] - ny_ * W), (a[0] - nx_ * W, a[1] - ny_ * W)])
    R8 = W / math.cos(math.pi / 8)
    for vx_, vy_ in verts[1:-1]:
        via_keepout([(vx_ + R8 * math.cos(math.pi / 8 + k * math.pi / 4), vy_ + R8 * math.sin(math.pi / 8 + k * math.pi / 4))
                     for k in range(8)])
    L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(verts, verts[1:]))
    print(f"USB pair: {L:.1f} mm, {len(verts) - 2} bends, start dir {dirs[0]}, end dir {dirs[-1]}")


def gnd_fanout():
    """Every bottom-side SMD GND pad gets its own via to the In1 plane a short stub away (the router treats GND as
    a plane and joins nothing; the outer pours alone broke into islands)."""
    n, later = 0, []
    for fp in list(board.GetFootprints()):
        if not fp.IsFlipped():
            continue
        for pad in fp.Pads():
            if pad.GetNetname() != "GND" or pad.GetAttribute() != P.PAD_ATTRIB_SMD:
                continue
            if fp.GetReference() == "U1" and pad.GetNumber() not in ("57", "61"):
                continue                    # TESTEN has its stub to the ground pad; no room for vias between pins
            if fp.GetReference() == "U1" and pad.GetNumber() == ("57" if VARIANT == "rp2040" else "61"):
                via(*padpos("U1", pad.GetNumber()), "GND")   # exposed pad: via in the middle (it is under the chip)
                n += 1
                continue
            if not pad_via(fp, pad, "GND", share=False):
                later.append((fp, pad))
            else:
                n += 1
    n += sum(pad_via(fp, pad, "GND") for fp, pad in later)      # the crowded ones: a neighbour's via if no room
    print("GND vias", n)


def pad_via(fp, pad, netname, w=0.25, share=True):
    """A via a short stub away from this pad (nearest free spot round it): GND pads down to the In1 plane, the
    USB-C VBUS pairs to each other through the inner layers. Returns 1 if placed."""
    bb = pad.GetBoundingBox()
    x0, x1 = P.ToMM(bb.GetLeft()) - OX, P.ToMM(bb.GetRight()) - OX
    y0, y1 = OY - P.ToMM(bb.GetBottom()), OY - P.ToMM(bb.GetTop())
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    for d in (0.75, 1.0, 1.3, 1.7, 2.2):
        for a in range(0, 360, 30):
            vx = cx + math.cos(math.radians(a)) * ((x1 - x0) / 2 + d)
            vy = cy + math.sin(math.radians(a)) * ((y1 - y0) / 2 + d)
            if not free(vx, vy, 0.4, 0.4, courtyards=False):   # a via may sit in a courtyard
                continue
            # the stub must not pass another pad (half width + 0.13 clearance): test along its length
            g = w / 2 + 0.145
            own = (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())
            if not all(free(cx + (vx - cx) * f, cy + (vy - cy) * f, g, g, courtyards=False, own=own)
                       for f in [k / 20 for k in range(1, 21)]):
                continue
            track(cx, cy, vx, vy, netname, w)
            via(vx, vy, netname)
            return 1
    if not share:
        return 0
    # no room for a via of its own: a stub to the nearest via of its net already placed (a neighbour's), if clear
    g = w / 2 + 0.145
    own = (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())
    for L, vx, vy, vr in sorted((math.hypot(vx - cx, vy - cy), vx, vy, vr) for vx, vy, vr in VIA_NETS.get(netname, [])):
        if L > 1.8:
            break
        if all(free(cx + (vx - cx) * f, cy + (vy - cy) * f, g, g, courtyards=False, own=own)
               for f in [k / 20 for k in range(1, 21)] if (1 - f) * max(abs(vx - cx), abs(vy - cy)) > vr + g + 0.13):
            track(cx, cy, vx, vy, netname, w)
            print("shared", netname, "via for", fp.GetReference(), pad.GetNumber())
            return 1
    print("no", netname, "via for", fp.GetReference(), pad.GetNumber())
    return 0


PARTS_POS = []


def outline(add_edges=True):
    """Board edge (flat frame): rectangle with round corners, notches round the front screw posts, and the KY-040
    cut-out open to the back edge."""
    r = 2.0
    pts = []

    def arc(cx, cy, rad, a0, a1, n=8):
        for k in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * k / n)
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    sx0, sy0 = SCREWS[0]
    sx1, sy1 = SCREWS[1]
    # start at the back-left corner and go clockwise (in the flat frame: back edge left to right)
    arc(BX0 + r, BY1 - r, r, 180, 90)
    cx0, cx1, cy = KY_CUT
    if cx1 >= BX1:                  # opening runs out through the right edge: an L-shaped board
        pts += [(cx0, BY1), (cx0, cy)]
        arc(BX1 - r, cy - r, r, 90, 0)
    else:
        pts += [(cx0, BY1), (cx0, cy), (cx1, cy), (cx1, BY1)]
        arc(BX1 - r, BY1 - r, r, 90, 0)
    # front-right corner: a notch round the screw post if the board reaches it, else a plain round corner
    if BX1 > sx1 - NOTCH_R:
        ny = sy1 + math.sqrt(NOTCH_R ** 2 - (BX1 - sx1) ** 2)
        pts.append((BX1, ny))
        a0 = math.degrees(math.atan2(ny - sy1, BX1 - sx1))
        a1 = math.degrees(math.atan2(BY0 - sy1, sx1 - math.sqrt(NOTCH_R ** 2 - (BY0 - sy1) ** 2) - sx1))
        arc(sx1, sy1, NOTCH_R, a0, a1 if a1 > a0 else a1 + 360, 12)
        pts.append((sx1 - math.sqrt(NOTCH_R ** 2 - (BY0 - sy1) ** 2), BY0))
    else:
        arc(BX1 - r, BY0 + r, r, 0, -90)
    # front-left corner, the same
    if BX0 < sx0 + NOTCH_R:
        nx = sx0 + math.sqrt(NOTCH_R ** 2 - (BY0 - sy0) ** 2)
        pts.append((nx, BY0))
        b0 = math.degrees(math.atan2(BY0 - sy0, nx - sx0))
        ny0 = sy0 + math.sqrt(NOTCH_R ** 2 - (BX0 - sx0) ** 2)
        b1 = math.degrees(math.atan2(ny0 - sy0, BX0 - sx0))
        arc(sx0, sy0, NOTCH_R, b0 if b0 < b1 else b0 - 360, b1, 12)
        pts.append((BX0, ny0))
    else:
        arc(BX0 + r, BY0 + r, r, -90, -180)
    OUTLINE_PTS[:] = pts
    if not add_edges:
        return
    edges(pts)


EDGE_ITEMS = []


def edges(pts):
    for s in EDGE_ITEMS:
        board.Remove(s)
    EDGE_ITEMS.clear()
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        if abs(x0 - x1) < 1e-6 and abs(y0 - y1) < 1e-6:
            continue
        s = P.PCB_SHAPE(board)
        EDGE_ITEMS.append(s)
        s.SetShape(P.SHAPE_T_SEGMENT)
        s.SetStart(K(x0, y0))
        s.SetEnd(K(x1, y1))
        s.SetLayer(P.Edge_Cuts)
        s.SetWidth(P.FromMM(0.1))
        board.Add(s)
    OUTLINE_PTS[:] = pts


OUTLINE_PTS = []


KEEP_RECTS = []


def keepout(cx, cy, hx, hy):
    KEEP_RECTS.append((cx - hx, cx + hx, cy - hy, cy + hy))
    keepout_poly([(cx - hx, cy - hy), (cx + hx, cy - hy), (cx + hx, cy + hy), (cx - hx, cy + hy)])


def keepout_poly(pts):
    z = P.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    ls = P.LSET()
    for l in COPPER:
        ls.AddLayer(l)
    z.SetLayerSet(ls)
    o = z.Outline()
    o.NewOutline()
    for x, y in pts:
        v = K(x, y)
        o.Append(v.x, v.y)
    board.Add(z)


def via_keepout(pts):
    """A rule area that keeps vias out (tracks and the planes may pass), on every copper layer."""
    z = P.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(False)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowZoneFills(False)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    ls = P.LSET()
    for l in COPPER:
        ls.AddLayer(l)
    z.SetLayerSet(ls)
    o = z.Outline()
    o.NewOutline()
    for x, y in pts:
        v = K(x, y)
        o.Append(v.x, v.y)
    board.Add(z)


def zone(layer, netname, inset=0.0, priority=0):
    z = P.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net(netname))
    o = z.Outline()
    o.NewOutline()
    for x, y in OUTLINE_PTS:
        v = K(x, y)
        o.Append(v.x, v.y)
    z.SetMinThickness(P.FromMM(0.2))
    z.SetLocalClearance(P.FromMM(0.25))
    z.SetThermalReliefGap(P.FromMM(0.3))
    z.SetThermalReliefSpokeWidth(P.FromMM(0.35))
    z.SetAssignedPriority(priority)
    z.SetPadConnection(P.ZONE_CONNECTION_FULL)
    z.SetIslandRemovalMode(P.ISLAND_REMOVAL_MODE_ALWAYS)
    board.Add(z)
    return z


# A bottom-side part's CPL rotation for JLC is KiCad's mirrored (360 - KiCad's: the part seen from the bottom), plus
# an offset where JLC's own footprint is not drawn in KiCad's orientation (by LCSC number). Offsets measured in JLC's
# placement preview, 2026-11-30: pin 1 / the cathode band / the GND pin of JLC's model against our pads and
# silkscreen. Parts not listed matched as exported. (11-30 used KiCad's angle unmirrored; that agrees only for parts
# at 0 / 180 degrees, so on 12-01 U1 and L1, turned to 90 degrees, came out 180 degrees off.)
JLC_ROT_BOTTOM = {
    "C42411118": 180,    # RP2350A, QFN-60
    "C97521": 90,        # W25Q128JVSIQ, SOIC-8 208 mil (JLC's model sat 90 degrees off the pads)
    "C82942": 90,        # ME6211C33M5G-N, SOT-23-5
    "C2827654": 90,      # USBLC6-2SC6 (TECH PUBLIC), SOT-23-6
    "C20625731": 180,    # ABM8-272-T3 crystal
    "C5149201": 180,     # SK6812MINI-E
    "C2128": 180,        # 1N4148WS, SOD-323
    "C50380973": 180,    # LCK-TCF809 USB-C
}


def export(pcbpath):
    """JLCPCB files in pcb/out/jlc/: gerbers + drill zipped, BOM (Comment, Designator, Footprint, LCSC Part #) and
    CPL (Designator, Mid X, Mid Y, Layer, Rotation) for the bottom-side assembly."""
    import csv
    import subprocess
    import zipfile
    cli = str(Path.home() / "Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
    jlc = OUT / "jlc"
    gdir = jlc / "gerber"
    gdir.mkdir(parents=True, exist_ok=True)
    for f in gdir.iterdir():
        f.unlink()
    layers = ("F.Cu,In1.Cu,In2.Cu,B.Cu" if LAYERS == 4 else "F.Cu,B.Cu") + ",F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"
    subprocess.run([cli, "pcb", "export", "gerbers", "--layers", layers, "--subtract-soldermask", "-o", str(gdir),
                    str(pcbpath)], check=True)
    subprocess.run([cli, "pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th",
                    "--excellon-units", "mm", "--generate-map", "--map-format", "gerberx2", "-o", str(gdir) + "/",
                    str(pcbpath)], check=True)
    with zipfile.ZipFile(jlc / "keypad-gerbers.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(gdir.iterdir()):
            z.write(f, f.name)
    b = P.LoadBoard(str(pcbpath))
    rows, groups = [], {}
    for fp in b.GetFootprints():
        ref = fp.GetReference()
        lc = fp.GetFieldText("LCSC") if fp.HasField("LCSC") else ""
        if not lc:
            continue
        # same origin as the Gerbers (KiCad's absolute coordinates, Y up as Gerber has it); the hot-swap
        # sockets' centroid is the socket (midway between its two terminals), not the switch centre (their origin)
        c = fp.GetPosition()
        if ref.startswith("SW"):
            pp = {pd.GetNumber(): pd.GetPosition() for pd in fp.Pads() if pd.GetNumber() in ("1", "2")}
            c = P.VECTOR2I((pp["1"].x + pp["2"].x) // 2, (pp["1"].y + pp["2"].y) // 2)
        x, y = P.ToMM(c.x), -P.ToMM(c.y)
        rot = fp.GetOrientationDegrees()
        if fp.IsFlipped():
            rot = -rot + JLC_ROT_BOTTOM.get(lc, 0)
        rows.append([ref, f"{x:.3f}mm", f"{y:.3f}mm", "Bottom" if fp.IsFlipped() else "Top", f"{rot % 360:.1f}"])
        key = (fp.GetValue(), fp.GetFPID().GetLibItemName().wx_str(), lc)
        groups.setdefault(key, []).append(ref)
    with open(jlc / "keypad-cpl.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows(sorted(rows, key=lambda r: (r[0].rstrip("0123456789"), int("0" + "".join(c for c in r[0] if c.isdigit())))))
    with open(jlc / "keypad-bom.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (val, fpn, lc), refs in sorted(groups.items()):
            w.writerow([val, ",".join(sorted(refs, key=lambda r: (r.rstrip("0123456789"), int("0" + "".join(c for c in r if c.isdigit()))))), fpn, lc])
    print("jlc files in", jlc, len(rows), "placements,", len(groups), "BOM lines")


HEIGHTS = {"J1": 3.3, "U2": 1.8, "U1": 1.0, "Y1": 0.9, "U3": 1.3, "U4": 1.3, "U5": 1.3, "C1": 1.3, "C5": 1.3}


SCR_NAMES = ["VCC", "GND", "LCD_CS", "LCD_RST", "LCD_RS", "SDI", "SCK", "LED", "SDO", "CTP_SCL", "CTP_RST",
             "CTP_SDA", "CTP_INT", "SD_CS"]          # the module's own silkscreen, pin 1 first
ENC_NAMES = ["CLK", "DT", "SW", "+", "GND"]
PIN_TXT = 0.6                                 # pin-name text height, mm (the board minimum)


def silk(b):
    """Values hidden, small references (none on passives), pin names at the wire holes on both sides."""
    for fp in b.GetFootprints():
        fp.Value().SetVisible(False)
        for f in fp.GetFields():
            if f.GetName() == "LCSC":
                f.SetVisible(False)
        ref = fp.Reference()
        r = fp.GetReference()
        ref.SetVisible(r[0] not in "CRH")
        ref.SetTextSize(P.VECTOR2I_MM(0.8, 0.8))
        ref.SetTextThickness(P.FromMM(0.12))

    def text(s, x, y, layer, size=0.8, rot=0, just=0):
        tx = P.PCB_TEXT(b)
        tx.SetText(s)
        tx.SetPosition(K(x, y))
        tx.SetLayer(layer)
        tx.SetTextSize(P.VECTOR2I_MM(size, size))
        tx.SetTextThickness(P.FromMM(0.13))
        tx.SetTextAngleDegrees(rot)
        tx.SetHorizJustify(just)
        if layer == P.B_SilkS:              # mirrored: left/right swap, so a name still runs away from its pin
            tx.SetMirrored(True)
            just = {P.GR_TEXT_H_ALIGN_RIGHT: P.GR_TEXT_H_ALIGN_LEFT,
                    P.GR_TEXT_H_ALIGN_LEFT: P.GR_TEXT_H_ALIGN_RIGHT}.get(just, just)
            tx.SetHorizJustify(just)
        b.Add(tx)
    title = "agent keypad " + {"rp2040": "RP2040", "rp2350": "RP2350", "pico": "Pico"}[VARIANT] + " v1  2026-11"
    text(title, 30.0, -30.2, P.B_SilkS, 1.0, 0, P.GR_TEXT_H_ALIGN_CENTER)
    if VARIANT == "pico":
        j4 = b.FindFootprintByReference("J4")
        j4.Reference().SetVisible(False)
        for pad in j4.Pads():
            n = int(pad.GetNumber())
            x, y = P.ToMM(pad.GetPosition().x) - OX, OY - P.ToMM(pad.GetPosition().y)
            text(J4_NAMES[n - 1], x, y - 1.3, P.F_SilkS, PIN_TXT, 90, P.GR_TEXT_H_ALIGN_RIGHT)
            text(J4_NAMES[n - 1], x, y - 1.3, P.B_SilkS, PIN_TXT, 90, P.GR_TEXT_H_ALIGN_RIGHT)
        text("TO PICO (wires)", J4_X0 + 13 * 2.54 + 2.0, J4_Y, P.F_SilkS, 0.8, 0, P.GR_TEXT_H_ALIGN_LEFT)
        place_refs(b)
        return
    # screen + KY-040 pads: one row on the back edge, names under each pin on both sides
    for ref, names, title in (("J2", SCR_NAMES, "SCREEN"), ("J3", ENC_NAMES, "KY-040")):
        fp = b.FindFootprintByReference(ref)
        fp.Reference().SetVisible(False)
        xs = []
        for pad in fp.Pads():
            n = int(pad.GetNumber())
            x, y = P.ToMM(pad.GetPosition().x) - OX, OY - P.ToMM(pad.GetPosition().y)
            xs.append(x)
            name = names[n - 1].replace("LCD_", "").replace("CTP_", "T")
            for L in (P.F_SilkS, P.B_SilkS):
                if ref == "J3":     # short names, level under each pin: clear of SW10's peg hole below
                    text(name, x, y - 1.55, L, PIN_TXT, 0, P.GR_TEXT_H_ALIGN_CENTER)
                else:
                    text(name, x, y - 1.3, L, PIN_TXT, 90, P.GR_TEXT_H_ALIGN_RIGHT)
        text(title, (min(xs) + max(xs)) / 2, y + 1.8, P.F_SilkS, 0.8, 0, P.GR_TEXT_H_ALIGN_CENTER)
    place_refs(b)


def place_refs(b, CL=0.15, EDGE=0.3):
    """Silkscreen kept off copper, holes, other silk and the board edge: a footprint's own silk lines that reach the
    edge are dropped; a reference that lands on something moves to the first clear spot around its part, else hides."""
    def box(it, m):
        bb = it.GetBoundingBox()
        return (P.ToMM(bb.GetLeft()) - m, P.ToMM(bb.GetTop()) - m, P.ToMM(bb.GetRight()) + m, P.ToMM(bb.GetBottom()) + m)

    def hit(a, c):
        return a[0] < c[2] and c[0] < a[2] and a[1] < c[3] and c[1] < a[3]
    edges = [box(d, EDGE) for d in b.GetDrawings() if d.GetLayer() == P.Edge_Cuts]
    shape = P.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(shape, True)

    def inside(a):
        return all(shape.Contains(P.VECTOR2I_MM(x, y)) for x in (a[0], a[2]) for y in (a[1], a[3]))
    for fp in b.GetFootprints():
        for g in list(fp.GraphicalItems()):
            if g.GetLayer() in (P.F_SilkS, P.B_SilkS) and g.GetClass() != "PCB_TEXT" and \
                    any(hit(box(g, 0), e) for e in edges):
                fp.Remove(g)
    obst = {P.F_SilkS: [], P.B_SilkS: []}        # (owner reference, box) per silk layer
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            for L, cu in ((P.F_SilkS, P.F_Cu), (P.B_SilkS, P.B_Cu)):
                if pad.IsOnLayer(cu) or pad.GetAttribute() == P.PAD_ATTRIB_NPTH:
                    obst[L].append((fp.GetReference(), box(pad, CL)))
        for g in fp.GraphicalItems():
            if g.GetLayer() in obst:
                obst[g.GetLayer()].append((fp.GetReference(), box(g, 0.05)))
    for d in b.GetDrawings():
        if d.GetLayer() in obst:
            obst[d.GetLayer()].append((None, box(d, 0.05)))
    refs = [fp for fp in b.GetFootprints() if fp.Reference().IsVisible()]
    placed = {fp.GetReference(): box(fp.Reference(), 0.05) for fp in refs}

    def clear(fp, rb):
        L = fp.Reference().GetLayer()
        return inside(rb) and not any(hit(rb, e) for e in edges) and \
            not any(o != fp.GetReference() and hit(rb, ob) for o, ob in obst[L]) and \
            not any(r != fp.GetReference() and b.FindFootprintByReference(r).Reference().GetLayer() == L
                    and hit(rb, pb) for r, pb in placed.items())
    moved = []
    for fp in sorted(refs, key=lambda f: f.GetReference()):
        ref = fp.Reference()
        if clear(fp, box(ref, 0.05)):
            continue
        body = [box(pad, 0) for pad in fp.Pads()] + [box(g, 0) for g in fp.GraphicalItems()
                                                       if g.GetLayer() == ref.GetLayer()]
        x0, y0 = min(c[0] for c in body), min(c[1] for c in body)
        x1, y1 = max(c[2] for c in body), max(c[3] for c in body)
        ref.SetTextAngleDegrees(0)
        rb = box(ref, 0)
        hw, hh = (rb[2] - rb[0]) / 2 + 0.2, (rb[3] - rb[1]) / 2 + 0.2
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        spots = [(cx, y1 + hh), (cx, y0 - hh), (x1 + hw, cy), (x0 - hw, cy),
                 (x1 + hw, y1 + hh), (x0 - hw, y1 + hh), (x1 + hw, y0 - hh), (x0 - hw, y0 - hh)]
        spots += [(sx + dx, sy + dy) for sx, sy in spots for dx, dy in ((0, 0.8), (0, -0.8), (0.8, 0), (-0.8, 0))]
        for sx, sy in spots:
            ref.SetPosition(P.VECTOR2I_MM(sx, sy))
            if clear(fp, box(ref, 0.05)):
                placed[fp.GetReference()] = box(ref, 0.05)
                moved.append(fp.GetReference())
                break
        else:
            ref.SetVisible(False)
            placed.pop(fp.GetReference())
            moved.append(fp.GetReference() + " hidden")
    print("silk refs moved:", " ".join(moved) or "none")


def via_env(b, D=0.6, CL=0.3, DRILL=0.3):
    """(can, put): can(X, Y) is True when a GND via (D mm) fits at board coordinates (mm) clear of every pad,
    track, via, rule area and the edge by CL; put(X, Y) adds it."""
    gnd = nets.get("GND") or b.FindNet("GND")
    pads = []
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            bb = pad.GetBoundingBox()
            pads.append((P.ToMM(bb.GetLeft()), P.ToMM(bb.GetRight()), P.ToMM(bb.GetTop()), P.ToMM(bb.GetBottom())))
    segs, vias = [], []
    for tr in b.GetTracks():
        if tr.GetClass() == "PCB_VIA":
            c = tr.GetPosition()
            vias.append((P.ToMM(c.x), P.ToMM(c.y), P.ToMM(tr.GetWidth(P.F_Cu)) / 2))
        else:
            st, en = tr.GetStart(), tr.GetEnd()
            segs.append((P.ToMM(st.x), P.ToMM(st.y), P.ToMM(en.x), P.ToMM(en.y), P.ToMM(tr.GetWidth()) / 2))
    rules_ = [z for z in b.Zones() if z.GetIsRuleArea()]
    rules_ += [z for z in b.Zones() if not z.GetIsRuleArea() and z.GetNetname() != "GND"]   # other nets' pours

    def segd(px, py, x0, y0, x1, y1):
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy
        u = 0 if L2 == 0 else max(0, min(1, ((px - x0) * dx + (py - y0) * dy) / L2))
        return math.hypot(px - x0 - u * dx, py - y0 - u * dy)

    def can(X, Y):
        x, y = X - OX, OY - Y
        return (free_edge(x, y, 1.0)
                and all(not (l - D / 2 - CL < X < r + D / 2 + CL and t_ - D / 2 - CL < Y < bt + D / 2 + CL)
                        for l, r, t_, bt in pads)
                and all(segd(X, Y, *sg[:4]) > sg[4] + D / 2 + CL for sg in segs)
                and all(math.hypot(X - vx, Y - vy) > vr + D / 2 + CL for vx, vy, vr in vias)
                and not any(z.Outline().Contains(P.VECTOR2I_MM(X + ox, Y + oy)) for z in rules_
                            for ox, oy in ((0, 0), (0.6, 0), (-0.6, 0), (0, 0.6), (0, -0.6), (0.45, 0.45),
                                           (0.45, -0.45), (-0.45, 0.45), (-0.45, -0.45))))

    def put(X, Y):
        v = P.PCB_VIA(b)
        v.SetPosition(P.VECTOR2I_MM(X, Y))
        v.SetWidth(P.FromMM(D))
        v.SetDrill(P.FromMM(DRILL))
        v.SetNet(gnd)
        b.Add(v)
        vias.append((X, Y, D / 2))
    return can, put


def stitch(b):
    """GND vias on a 2.54 mm grid wherever nothing else is near: they tie the F/B pours to the In1 plane (the
    pours otherwise break into islands round the sockets)."""
    can, put = via_env(b)
    n = 0
    y = BY0 + 1.5
    while y < BY1 - 1.0:
        x = BX0 + 1.5
        while x < BX1 - 1.0:
            if can(x + OX, OY - y):
                put(x + OX, OY - y)
                n += 1
            x += 2.54
        y += 2.54
    print("stitching vias", n)


def island_vias(b):
    """After a fill: every piece of the outer GND pours that holds no GND via or plated GND hole (an island the
    stitching grid missed, joined to the rest only through some pad) gets a via of its own inside it."""
    gnd_pts = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    gnd_pts += [p.GetPosition() for fp in b.GetFootprints() for p in fp.Pads()
                if p.GetNetname() == "GND" and p.GetAttribute() == P.PAD_ATTRIB_PTH]
    envs = [(via_env(b), 0.35), (via_env(b, 0.45, 0.15, 0.2), 0.25)]   # standard via, else a small one
    n = 0
    for z in b.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != "GND":
            continue
        for layer in COPPER:
            if layer == P.In1_Cu or not z.IsOnLayer(layer):
                continue
            polys = z.GetFilledPolysList(layer)
            for i in range(polys.OutlineCount()):
                one = P.SHAPE_POLY_SET()
                one.AddOutline(polys.Outline(i))
                if any(one.Contains(q) for q in gnd_pts):
                    continue
                bb = polys.Outline(i).BBox()
                x0, x1, y0, y1 = (P.ToMM(bb.GetLeft()), P.ToMM(bb.GetRight()), P.ToMM(bb.GetTop()),
                                  P.ToMM(bb.GetBottom()))
                done = False
                for (can, put), r in envs:
                    X = x0
                    while X <= x1 and not done:
                        Y = y0
                        while Y <= y1 and not done:
                            inside = all(one.Contains(P.VECTOR2I_MM(X + ox, Y + oy)) for ox, oy in
                                         ((0, 0), (r, 0), (-r, 0), (0, r), (0, -r)))
                            if inside and can(X, Y):
                                put(X, Y)
                                gnd_pts.append(P.VECTOR2I_MM(X, Y))
                                n += 1
                                done = True
                            Y += 0.1
                        X += 0.1
    print("island vias", n)
    return n


def free_edge(cx, cy, m):
    if not (BX0 + m < cx < BX1 - m and BY0 + m < cy < BY1 - m):
        return False
    if KY_CUT[0] - m < cx < KY_CUT[1] + m and cy > KY_CUT[2] - m:
        return False
    for sx, sy in SCREWS:
        if math.hypot(cx - sx, cy - sy) < NOTCH_R + m:
            return False
    return True


def write_project(pcbpath):
    """The design rules live in the .kicad_pro (kicad-cli's DRC reads them from there)."""
    import json
    cls = lambda name, clr, tw, vd, vdr, prio: {
        "name": name, "clearance": clr, "track_width": tw, "via_diameter": vd, "via_drill": vdr,
        "diff_pair_width": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25, "microvia_diameter": 0.3,
        "microvia_drill": 0.1, "wire_width": 6, "bus_width": 12, "line_style": 0, "priority": prio,
        "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}
    pro = {
        "board": {"design_settings": {"rules": {
            "min_clearance": 0.13, "min_copper_edge_clearance": 0.2, "min_hole_clearance": 0.2,
            "min_hole_to_hole": 0.25, "min_through_hole_diameter": 0.2, "min_track_width": 0.15,
            "min_via_diameter": 0.35, "min_via_annular_width": 0.075, "min_microvia_diameter": 0.2,
            "min_microvia_drill": 0.1, "min_silk_clearance": 0.0, "min_text_height": 0.6,
            "min_text_thickness": 0.08, "solder_mask_to_copper_clearance": 0.0}}},
        "net_settings": {"meta": {"version": 4},
                         "classes": [cls("Default", 0.13, 0.15, 0.5, 0.3, 2147483647), cls("Power", 0.13, 0.45, 0.7, 0.35, 0)],
                         "netclass_patterns": [{"netclass": "Power", "pattern": "+5V"}]},
        "meta": {"filename": "keypad.kicad_pro", "version": 3}}
    Path(pcbpath).with_suffix(".kicad_pro").write_text(json.dumps(pro, indent=1))


def write_board_json():
    """Outline, holes and every bottom part's box (flat frame) for cad/enclosure/build.py (tray posts, USB opening,
    clearance checks). Heights below the board: datasheet heights (socket 1.85, SK6812MINI-E about 0.8 under the
    board), 0.6 for passives."""
    import json
    comps = []
    for ref, d in PARTS.items():
        fp = d["fp"]
        if not fp.IsFlipped():
            continue
        bb = fp.GetBoundingBox(False)
        x0, x1 = P.ToMM(bb.GetLeft()) - OX, P.ToMM(bb.GetRight()) - OX
        y0, y1 = OY - P.ToMM(bb.GetBottom()), OY - P.ToMM(bb.GetTop())
        h = HEIGHTS.get(ref, 1.85 if ref.startswith("SW") else 0.8 if ref.startswith("D") else 0.6)
        if ref.startswith("SW"):                       # only the socket, not the switch outline drawn for reference
            kx, ky = P.ToMM(fp.GetPosition().x) - OX, OY - P.ToMM(fp.GetPosition().y)
            x0, x1, y0, y1 = kx - 8.6, kx + 7.4, ky + 1.0, ky + 6.6
        comps.append({"ref": ref, "box": [x0, x1, y0, y1], "h": h})
    if CHIP:                    # USB-C under the board, mouth to the left wall: opening for the plug's overmould
        usb = {"y": USB_Y, "zc": -1.6 - 3.3 / 2, "w": 12.5, "h": 7.0, "r": 3.0, "side": -1}   # left wall
    else:                       # the Pico stays on its standoffs, micro-USB through the back wall as before
        usb = None
    info = {"variant": VARIANT, "outline": OUTLINE_PTS, "holes": HOLES, "thickness": 1.6, "usb": usb, "parts": comps}
    (OUT / "board.json").write_text(json.dumps(info, indent=1))


def clean_dangling(b, pcbpath):
    """Router leftovers DRC calls dangling: a via joined to nothing goes; a track with a free end is cut back to the
    last point where something of its net joins it (the router often ends a wire on the middle of an escape stub),
    or goes when nothing does. Round after round; a round that adds an unconnected item is undone and ends it."""
    def report():
        d = json.load(open(OUT / "drc.json"))
        return d, len(d["unconnected_items"]), sum(v["severity"] == "error" for v in d["violations"])
    import shutil
    d, unc0, err0 = report()
    pre = Path(str(pcbpath) + ".pre-clean")
    for _ in range(6):
        bad = {it["uuid"] for v in d["violations"] if v["type"] in ("via_dangling", "track_dangling")
               for it in v["items"]}
        if not bad:
            break
        shutil.copy(pcbpath, pre)
        items = list(b.GetTracks())
        mm = lambda v: (P.ToMM(v.x), P.ToMM(v.y))

        def joined(pt, net, me, r):     # anything else of the net within r of pt: a track end or body, a via, a pad
            for o in items:
                if o.m_Uuid.AsString() == me or o.GetNetname() != net:
                    continue
                if o.GetClass() == "PCB_VIA":
                    if math.dist(pt, mm(o.GetPosition())) <= r + P.ToMM(o.GetWidth(P.F_Cu)) / 2:
                        return True
                elif segd_(pt, mm(o.GetStart()), mm(o.GetEnd())) <= r + P.ToMM(o.GetWidth()) / 2:
                    return True
            for fp in b.GetFootprints():
                for pad in fp.Pads():
                    if pad.GetNetname() == net and pad.HitTest(P.VECTOR2I_MM(*pt), P.FromMM(r)):
                        return True
            return False
        for t in items:
            u = t.m_Uuid.AsString()
            if u not in bad:
                continue
            if t.GetClass() == "PCB_VIA":
                b.Remove(t)
                continue
            a_, e_, w, net = mm(t.GetStart()), mm(t.GetEnd()), P.ToMM(t.GetWidth()) / 2, t.GetNetname()
            free_a, free_e = not joined(a_, net, u, w), not joined(e_, net, u, w)
            if free_a and free_e:
                b.Remove(t)
                continue
            keep, loose = (a_, e_) if free_e else (e_, a_)
            L = math.dist(keep, loose)      # other wires ending on this one: cut back to the one nearest the free end
            cuts = [math.dist(keep, q) for o in items if o.GetClass() != "PCB_VIA" and o.GetNetname() == net
                    and o.m_Uuid.AsString() != u for q in (mm(o.GetStart()), mm(o.GetEnd()))
                    if segd_(q, keep, loose) <= w and math.dist(keep, q) < L - 1e-3]
            cut = max(cuts, default=0.0)
            if cut <= 1e-3:
                b.Remove(t)
                continue
            q = (keep[0] + (loose[0] - keep[0]) * cut / L, keep[1] + (loose[1] - keep[1]) * cut / L)
            if free_e:
                t.SetEnd(P.VECTOR2I_MM(*q))
            else:
                t.SetStart(P.VECTOR2I_MM(*q))
        P.ZONE_FILLER(b).Fill(b.Zones())
        P.SaveBoard(str(pcbpath), b)
        drc(pcbpath)
        d, unc, err = report()
        print("dangling cleaned", len(bad), "unconnected", unc, "errors", err)
        if unc > unc0 or err > err0:        # undo the round
            print("dangling clean-up broke something: round undone")
            shutil.copy(pre, pcbpath)
            drc(pcbpath)
            b = P.LoadBoard(str(pcbpath))
            break
    pre.unlink(missing_ok=True)
    return b


def segd_(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    u = 0 if L2 == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - u * dx, p[1] - a[1] - u * dy)


COPPER_FINISH = "HAL lead-free"                   # v2 orders ENIG and sets it (pcb/v2/build.py)


def stackup(pcbpath):
    """JLC04161H-7628 (the 4-layer default the impedance was worked out for) written into the board file, so the
    Gerber job file and KiCad's impedance numbers agree with it: 35 um outer, 7628 prepreg 0.2104 mm (er 4.4),
    15.2 um inner, 1.065 mm core."""
    if LAYERS != 4:
        return
    txt = Path(pcbpath).read_text()
    if "(stackup" in txt:
        txt = re.sub(r"\n\t\t\(stackup.*?\n\t\t\)", "", txt, count=1, flags=re.S)
    lay = lambda name, typ, extra="": f'\t\t\t(layer "{name}"\n\t\t\t\t(type "{typ}"){extra}\n\t\t\t)\n'
    th = lambda t: f"\n\t\t\t\t(thickness {t})"
    diel = lambda n, kind, t, mat, er: lay(f"dielectric {n}", kind, th(t) + f'\n\t\t\t\t(material "{mat}")'
                                          f"\n\t\t\t\t(epsilon_r {er})\n\t\t\t\t(loss_tangent 0.02)")
    st = ("\t\t(stackup\n" + lay("F.SilkS", "Top Silk Screen") + lay("F.Paste", "Top Solder Paste")
          + lay("F.Mask", "Top Solder Mask", th(0.01)) + lay("F.Cu", "copper", th(0.035))
          + diel(1, "prepreg", 0.2104, "7628", 4.4) + lay("In1.Cu", "copper", th(0.0152))
          + diel(2, "core", 1.065, "FR4", 4.6) + lay("In2.Cu", "copper", th(0.0152))
          + diel(3, "prepreg", 0.2104, "7628", 4.4) + lay("B.Cu", "copper", th(0.035))
          + lay("B.Mask", "Bottom Solder Mask", th(0.01)) + lay("B.Paste", "Bottom Solder Paste")
          + lay("B.SilkS", "Bottom Silk Screen")
          + f'\t\t\t(copper_finish "{COPPER_FINISH}")\n\t\t\t(dielectric_constraints no)\n\t\t)\n')
    Path(pcbpath).write_text(txt.replace("\t(setup\n", "\t(setup\n" + st, 1))


def drc(pcbpath):
    import subprocess
    stackup(pcbpath)
    cli = str(Path.home() / "Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
    subprocess.run([cli, "pcb", "drc", "--format", "json", "--severity-all", "--all-track-errors", "-o",
                    str(OUT / "drc.json"), str(pcbpath)], check=False, capture_output=True)
    subprocess.run([cli, "pcb", "drc", "--severity-all", "-o", str(OUT / "drc.txt"), str(pcbpath)],
                   check=False, capture_output=True)


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "place"
    pcbpath = OUT / "keypad.kicad_pcb"
    if step == "place":
        build()
        # VBUS feeds the LEDs and the LDO directly: name it +5V everywhere it matters is unnecessary
        if LAYERS == 4:
            zone(P.In1_Cu, "GND")
        P.SaveBoard(str(pcbpath), board)
        # the router keeps only its 0.13 mm track clearance from the board edge: hand it an outline shrunk by
        # 0.35 mm (edge strips of keep-out confused it; 0.25 let it hug the KY-040 opening), then put the real outline back
        sp = P.SHAPE_POLY_SET()
        sp.NewOutline()
        for x, y in OUTLINE_PTS:
            sp.Append(P.FromMM(x), P.FromMM(y))
        sp.Deflate(P.FromMM(0.35), P.CORNER_STRATEGY_ROUND_ALL_CORNERS, P.FromMM(0.01))
        ch = sp.Outline(0)
        shrunk = [(P.ToMM(ch.CPoint(i).x), P.ToMM(ch.CPoint(i).y)) for i in range(ch.PointCount())]
        real = list(OUTLINE_PTS)
        edges(shrunk)
        ok = P.ExportSpecctraDSN(board, str(OUT / "keypad.dsn"))
        edges(real)
        write_board_json()
        print("saved", pcbpath, "dsn", ok, "parts", len(PARTS))
    elif step == "finish":
        board = P.LoadBoard(str(pcbpath))
        rules(board)
        for n in board.GetNetInfo().NetsByName().values():
            nets[str(n.GetNetname())] = n
        ses = OUT / "keypad.ses"            # missing when the last stage was stopped: the locked stages are the result
        ok = P.ImportSpecctraSES(board, str(ses)) if ses.exists() else "skipped"
        print("ses import", ok)
        outline(add_edges=False)
        stitch(board)
        silk(board)
        for layer, prio in ((P.F_Cu, 0), (P.B_Cu, 0)) + (((P.In2_Cu, 0),) if LAYERS == 4 else ()):
            zone(layer, "GND", priority=prio)
        P.ZONE_FILLER(board).Fill(board.Zones())
        for _ in range(3):                  # GND islands left by the fill get a via each, then fill again
            if not island_vias(board):
                break
            P.ZONE_FILLER(board).Fill(board.Zones())
        P.SaveBoard(str(pcbpath), board)
        write_project(pcbpath)
        drc(pcbpath)
        board = clean_dangling(board, pcbpath)
        print("tracks", len(board.GetTracks()))
    elif step == "resilk":                  # silkscreen only, on the routed board: copper untouched
        board = P.LoadBoard(str(pcbpath))
        for d in [d for d in board.GetDrawings() if d.GetClass() == "PCB_TEXT" and d.GetLayer() in (P.F_SilkS, P.B_SilkS)]:
            board.Delete(d)
        silk(board)
        P.SaveBoard(str(pcbpath), board)
        drc(pcbpath)
    elif step == "export":
        export(pcbpath)
