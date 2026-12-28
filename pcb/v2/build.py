#!/usr/bin/env python3
"""Agent keypad v2 main board (docs/v2-requirements.md, docs/v2-plan.md step 3): RP2350A + 16 MB flash, 15 hot-swap MX
sockets in a 4 x 5 matrix with a diode each, 15 SK6812MINI-E, EC11 encoder (through-hole, top), PDM microphone
(bottom port, bottom side, sound through a hole in the board), USB-C on the left edge with ESD, screen / touch wire
pads on the back edge. All SMD parts on the BOTTOM (one-sided JLC assembly); the switches and the EC11 on top.

  KPY=~/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3
  $KPY pcb/v2/build.py place      -> pcb/v2/out/keypad.kicad_pcb (placed, unrouted) + keypad.dsn + board.json

Geometry: cad/v2/layout.py (the enclosure reads the same file). Flat frame, mm; KiCad X = x + OX, Y = OY - y.
The shared helpers (part placement, free-space search, fan-out vias, RP2350 regulator block copied from Raspberry
Pi's Minimal design, export) come from pcb/build_pcb.py (v1); its v1-only globals are replaced below.
"""
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "cad" / "v2"))
_argv = sys.argv
sys.argv = [_argv[0], "place", "rp2350"]       # build_pcb reads its variant at import time
import build_pcb as B                          # noqa: E402
import layout as L                             # noqa: E402
sys.argv = _argv
P = B.P

import os
OUT = Path(os.environ.get("V2OUT", HERE / "out"))
OUT.mkdir(exist_ok=True)
B.OUT = OUT

# ---- v2 board: replace build_pcb's v1 globals (its helpers read them at call time) -----------------------------
B.BX0, B.BX1 = L.PCB_X
B.BY0, B.BY1 = L.PCB_Y
B.HOLES = list(L.PCB_HOLES)
if os.environ.get("H2Y"):                      # search: the hole by the chip moved along its key gap
    B.HOLES[1] = (B.HOLES[1][0], float(os.environ["H2Y"]))
B.KY_CUT = (1e3, 1e3, 1e3)                     # no KY-040 opening on v2
B.SCREWS = list(L.SHELL_SCREWS)
B.NOTCH_R = 5.0                                # round the bottom shell's front screw tubes (r 4.5)
B.USB_Y = L.USB_Y
B.FANOUT = False
B.LED_DY = -5.08

# build_pcb.free() also tests the courtyards of top-side parts; on v2 the encoder sits on top and the small parts under
# it on the bottom, so only bottom courtyards count (top parts still block with their pads, which reach both sides)
_src = Path(B.__file__).read_text()
_a = _src.index("def free(")
_b = _src.index("\ndef spot(")
_free = _src[_a:_b].replace('if courtyards and fp.GetReference()[0] in "UYJSCRL":',
                            'if courtyards and fp.IsFlipped() and fp.GetReference()[0] in "UYJSCRL":')
assert "fp.IsFlipped() and" in _free
exec(compile(_free, "free_v2", "exec"), B.__dict__)

# Every via JLC's standard size: 0.3 mm drill, 0.45 mm across (4 layers). Anything smaller (the 0.35 / 0.2 escape
# vias, the reference block's 0.25 drills) makes the quote add a 4-wire Kelvin test and TG155 board, about $38 on an
# $8 board (quote 11-30). Every via() call goes through this, the copied RP2350 block's too.
VIA_MIN = (0.45, 0.3)
_via0 = B.via


def _via_std(x, y, netname, d=0.5, drill=0.3):
    drill = max(drill, VIA_MIN[1])
    _via0(x, y, netname, max(d, VIA_MIN[0], drill + 0.15), drill)


B.via = _via_std

# +5V (the Power class) 0.35 mm instead of v1's 0.45: it has to reach the USB-C's 0.3 mm VBUS pads and pass the
# chip's crowded corner (the 0.45 runs stayed unrouted, 11-30). 0.35 mm on 1 oz copper carries the LEDs' ~1 A peak.
POWER_W = 0.35
# +3V3 / +1V1 / the screen's +3V3_LCD (the "Rail" class) 0.3 mm instead of the default 0.15 (review 12-04: fine as it
# was, < 15 mV drop, wider is free). Only the router's runs: the drawn escape stubs at the chip's 0.4 mm-pitch pins
# stay 0.15 - 0.25, and the router necks down by itself where a pad is narrower. Standard vias. RAIL_W=0.25 to try.
RAIL_W = float(os.environ.get("RAIL_W", "0.3"))
RAIL_NETS = ("+3V3", "+1V1", "+3V3_LCD")
B.COPPER_FINISH = "ENIG"                       # the order is ENIG 1U" (12-01); the Gerber job file says so too
_rules, _write_project = B.rules, B.write_project


def _rules_v2(b):
    _rules(b)
    ds = b.GetDesignSettings()
    pw = P.NETCLASS("Power")
    pw.SetClearance(P.FromMM(0.13))
    pw.SetTrackWidth(P.FromMM(POWER_W))
    pw.SetViaDiameter(P.FromMM(0.6))
    pw.SetViaDrill(P.FromMM(0.3))
    ds.m_NetSettings.SetNetclass("Power", pw)
    if RAIL_W > 0.15:
        rl = P.NETCLASS("Rail")
        rl.SetClearance(P.FromMM(0.13))
        rl.SetTrackWidth(P.FromMM(RAIL_W))
        rl.SetViaDiameter(P.FromMM(0.5))
        rl.SetViaDrill(P.FromMM(0.3))
        ds.m_NetSettings.SetNetclass("Rail", rl)
        for n in RAIL_NETS:
            ds.m_NetSettings.SetNetclassPatternAssignment(n, "Rail")


def _write_project_v2(pcbpath):
    _write_project(pcbpath)
    pro = Path(pcbpath).with_suffix(".kicad_pro")
    d = json.loads(pro.read_text())
    for c in d["net_settings"]["classes"]:
        if c["name"] == "Power":
            c.update(track_width=POWER_W, via_diameter=0.6, via_drill=0.3)
    if RAIL_W > 0.15:
        d["net_settings"]["classes"].append(dict(d["net_settings"]["classes"][1], name="Rail", track_width=RAIL_W,
                                                 via_diameter=0.5, via_drill=0.3, priority=1))
        d["net_settings"]["netclass_patterns"] += [{"netclass": "Rail", "pattern": n} for n in RAIL_NETS]
    d["board"]["design_settings"]["rules"].update(min_via_diameter=VIA_MIN[0], min_through_hole_diameter=VIA_MIN[1])
    pro.write_text(json.dumps(d, indent=2))


B.rules, B.write_project = _rules_v2, _write_project_v2

# build_pcb.export moves every SW* centroid to the hot-swap socket's middle; on v2 SW16 is the encoder (no pads 1/2)
_src_e = Path(B.__file__).read_text()
_ea, _eb = _src_e.index("def export("), _src_e.index("\nHEIGHTS = ")
_exp = _src_e[_ea:_eb].replace('if ref.startswith("SW"):', 'if ref.startswith("SW") and fp.GetValue().startswith("CPG"):')
assert 'fp.GetValue().startswith("CPG")' in _exp
# ... and three parts whose footprint origin is not the body's centre (review 11-30), JLC's Mid X / Mid Y:
_exp = _exp.replace("        x, y = P.ToMM(c.x), -P.ToMM(c.y)", "        c = centroid_v2(ref, fp, c)\n        x, y = P.ToMM(c.x), -P.ToMM(c.y)")
assert "centroid_v2(ref, fp, c)" in _exp
exec(compile(_exp, "export_v2", "exec"), B.__dict__)


def centroid_v2(ref, fp, c):
    """Body centre (KiCad coordinates) for the parts whose footprint origin is elsewhere:
    SW16 (EC11): origin at pin A; the body / shaft centre is midway between the two bracket holes.
    J2 (AFC01 FPC): origin at the pad row; the body (6.1 deep, from the terminals' tails at local y 0.15 to 6.25) has
      its centre 2.55 mm from the pads' centre line toward the fitting nails, on the row's centre line (recheck 11-30).
    J1 (long-nose USB-C on the HRO footprint): origin as HRO's; the 11.7 long body's centre is 5.85 back from the
      mouth, which is USB_NOSE out from the origin."""
    if ref == "SW16":
        mp = [q.GetPosition() for q in fp.Pads() if q.GetNumber() == "MP"]
        return P.VECTOR2I((mp[0].x + mp[1].x) // 2, (mp[0].y + mp[1].y) // 2)
    if ref == "J2" and fp.GetValue() != "WIRES":
        sig = [q.GetPosition() for q in fp.Pads() if q.GetNumber() not in ("MP",)]
        mp = [q.GetPosition() for q in fp.Pads() if q.GetNumber() == "MP"]
        rx = sum(v.x for v in sig) / len(sig)
        ry = sum(v.y for v in sig) / len(sig)
        mx = (mp[0].x + mp[1].x) / 2
        my = (mp[0].y + mp[1].y) / 2
        L_ = math.hypot(mx - rx, my - ry)
        ux_, uy_ = (mx - rx) / L_, (my - ry) / L_
        d = P.FromMM(2.55)        # pads' centre line (local y 0.65) -> body centre (local y 3.2: tails 0.15, front 6.25)
        return P.VECTOR2I(int(rx + ux_ * d), int(ry + uy_ * d))
    if ref == "J1":
        off = P.FromMM(L.USB_NOSE - 5.85) * (1 if L.USB_SIDE > 0 else -1)
        return P.VECTOR2I(c.x + off, c.y)
    return c


B.centroid_v2 = centroid_v2

KEYS = L.keys()                                # (row, col, x, y, units), reading order
LED_CHAIN = []                                 # snake: row 0 left->right, row 1 right->left, ...
for r in range(L.NROWS):
    row = [k for k in KEYS if k[0] == r]
    LED_CHAIN += row if r % 2 == 0 else row[::-1]

# GPIO map (RP2350A, 30 GPIO). Matrix: COL2ROW, diode anode on the switch, cathode on the row line.
# GPIO map by the chip's sides as placed (12-01: rotation 90, behind the encoder): side 1 (GPIO0-11) faces the user /
# the encoder, side 2 (GPIO12-18, crystal, SWD) faces left toward the keys' rows, side 3 (GPIO19-29) faces back toward
# the screen connector J2 and the keys behind the chip, side 4 (QSPI, USB) right toward the flash. Everything that goes
# to J2 comes out of side 3 (12-01: with the 11-30 map those lines came out of the front and crossed the matrix and the
# crystal; one or two lines stayed unrouted run after run). Screen + SD on SPI0 (SCK 22, TX 23, RX 20); the touch
# (I2C0 SDA 4 / SCL 5) and its two lines from the front: the firmware does not use it. VBUS_SENSE on ADC3 (GPIO29).
GPIO = {0: "ENC_A", 1: "ENC_B", 2: "ENC_SW", 3: "MIC_SW", 6: "STAT_LED",
        7: "MIC_CLK", 8: "MIC_DATA", 11: "LED_3V3",
        12: "ROW0", 13: "ROW1", 14: "ROW2", 15: "ROW3", 16: "COL0", 17: "COL1", 18: "COL2",
        19: "LCD_CS", 21: "LCD_RST", 22: "LCD_SCK", 23: "LCD_MOSI", 24: "LCD_DC", 25: "LCD_BL",
        26: "ALS", 27: "COL3", 28: "COL4", 29: "VBUS_SENSE"}   # spare: 4 5 (I2C0) 9 10 20 (SPI0 RX)
# (12-03, the 2.4" module on wires: the old touch / SD lines became the mic switch GP3, spare I2C GP4 / 5, the status
# light GP6 and the light sensor GP26 / ADC0; was CTP_INT, CTP_SDA, CTP_SCL, CTP_RST, SD_CS)
J2_ROWS = [[]]                                 # the wire row's net names (None = gap), filled by build()
LCSC = dict(B.LCSC, fpc14="C262663", diode="C2128", esd="C2827654", mic="C47148414", ec11="C370970", shifter="C7484")


def place_rp2350(ux, uy1, rot):
    """The archived RP2350 block (build_pcb.rp2350_block) at (ux, uy1), chip rotation rot (270: side 4 = USB / QSPI /
    regulator facing -x), with v2's GPIO map. The copied copper follows the chip's pins 47 / 48, any rotation."""
    gp = {0: 2, 1: 3, 2: 4, 3: 5, 4: 7, 5: 8, 6: 9, 7: 10, 8: 12, 9: 13, 10: 14, 11: 15, 12: 16, 13: 17, 14: 18,
          15: 19, 16: 27, 17: 28, 18: 29, 19: 31, 20: 32, 21: 33, 22: 34, 23: 35, 24: 36, 25: 37, 26: 40, 27: 41,
          28: 42, 29: 43}
    src = Path(B.__file__).read_text()
    a = src.index("def rp2350_block():")
    b = src.index("\ndef build():")
    body = src[a:b]
    body = body.replace("ux, uy1 = 24.6, -5.0", f"ux, uy1 = {ux}, {uy1}")
    body = body.replace("ux, uy1, 270, {str(k)", f"ux, uy1, {rot}, {{str(k)")
    body = body.replace("    assert sum(padpos(\"U1\", k)[0] for k in range(46, 61)) / 15 < ux - 3\n", "")
    body = body.replace("    assert padpos(\"U1\", 47)[1] < padpos(\"U1\", 48)[1]\n", "")
    i0 = body.index("    use = {")
    i1 = body.index("    io = {gp[g]: n for g, n in use.items()}")
    body = body[:i0] + "    use = GPIO_V2\n" + body[i1:]
    # chip orientation: the v1 block put side 4 facing left with rotation 270; keep its asserts (they check that)
    # strip-specific parts (LDO, BOOT / RESET pads, SWD) are placed by the caller instead
    j0 = body.index("    # crystal right of the chip")
    j1 = body.index("    # 100 nF on every supply pin")
    body = body[:j0] + body[j1:]
    ns = dict(B.__dict__)
    ns["GPIO_V2"] = GPIO
    exec(compile(body, "rp2350_block", "exec"), ns)
    out = ns["rp2350_block"]()
    if FLASH_UNDER_KNOB:
        move_flash(L.KNOB_C[0] + FLASH_UNDER_KNOB[0], L.KNOB_C[1] + FLASH_UNDER_KNOB[1])
    elif FLASH:
        move_flash(ux + FLASH[0], uy1 + FLASH[1])
    return out


def move_flash(fx, fy):
    """Off the reference spot (it would sit on the encoder's pins): the flash stood up (long side along y) at
    (fx, fy), its copied QSPI copper dropped for the router, its decoupling cap re-placed at pin 8."""
    board = B.board
    for t in list(board.GetTracks()):
        if t.GetNetname().startswith("QSPI_"):
            board.Remove(t)
    B.FANOUT_VIAS[:] = [v for v in B.FANOUT_VIAS if v not in sum((B.VIA_NETS.pop(n, []) for n in
                                                                  [k for k in B.VIA_NETS if k.startswith("QSPI_")]), [])]
    u2 = B.PARTS["U2"]["fp"]
    u2.SetPosition(B.K(fx, fy))
    for r in (0, 90, 180, 270):
        u2.SetOrientationDegrees(r)
        bb = u2.GetCourtyard(P.B_CrtYd).BBox()
        upright = bb.GetHeight() > bb.GetWidth()
        top = B.padpos("U2", 1)[1] > fy
        if (upright and top == (FLASH_PIN1 == "top")) if not FLASH_FLAT else (not upright and B.padpos("U2", 1)[0] < fx):
            break
    # copied copper the flash now sits on (the reference's flash supply / ground wiring, the USB stubs out of the
    # series resistors toward the reference's connector) goes too: the router redoes it
    bb = u2.GetCourtyard(P.B_CrtYd).BBox()
    bx0, bx1 = P.ToMM(bb.GetLeft()) - 0.3, P.ToMM(bb.GetRight()) + 0.3
    by0, by1 = P.ToMM(bb.GetTop()) - 0.3, P.ToMM(bb.GetBottom()) + 0.3

    def hits(t):
        a, b = t.GetStart(), t.GetEnd()
        for k in range(11):
            x = P.ToMM(a.x + (b.x - a.x) * k / 10)
            y = P.ToMM(a.y + (b.y - a.y) * k / 10)
            if bx0 < x < bx1 and by0 < y < by1:
                return True
        return False
    for t in list(board.GetTracks()):
        if t.GetNetname() in ("USB_DP_C", "USB_DM_C") or hits(t):
            board.Remove(t)
    c30 = B.PARTS["C30"]["fp"]
    board.Remove(c30)
    del B.PARTS["C30"]
    px, py = B.padpos("U2", 8)
    # outside the body, on pin 8's side (py + 1.6 was under the body: spot() pushed it 4 mm off, power check 11-30)
    side_ = 1 if py > fy else -1
    best = None
    for tx, ty in ((px, py + side_ * 1.5), (px - 1.5, py), (px + 1.5, py + side_ * 1.2), (px - 1.4, py + side_ * 1.0)):
        for rot in (0, 90):
            try:
                cx, cy = B.spot(tx, ty, rot)
            except RuntimeError:
                continue
            d = math.hypot(cx - px, cy - py)
            if best is None or d < best[0]:
                best = (d, cx, cy, rot)
    B.C("C30", "100nF", LCSC["100n"], best[1], best[2], best[3], "+3V3", "GND")
    if math.dist(B.padpos("C30", 1), (px, py)) > math.dist(B.padpos("C30", 2), (px, py)):
        B.PARTS["C30"]["fp"].SetOrientationDegrees((best[3] + 180) % 360)


def outline(add_edges=True):
    """Rectangle with 1 mm back corners; the front corners notched round the shell screw tubes."""
    r = 1.0
    pts = []

    def arc(cx, cy, rad, a0, a1, n=8):
        for k in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * k / n)
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    BX0, BX1, BY0, BY1, NR = B.BX0, B.BX1, B.BY0, B.BY1, B.NOTCH_R
    (sx0, sy0), (sx1, sy1) = B.SCREWS
    arc(BX0 + r, BY1 - r, r, 180, 90)
    arc(BX1 - r, BY1 - r, r, 90, 0)
    if L.USB_SIDE > 0 and L.USB_TAB:     # the tab under the USB-C, out through a pocket in the case wall
        tx, th = L.USB_TAB
        uy = float(os.environ.get("USB_Y", L.USB_Y))
        pts.append((BX1, uy + th))
        arc(tx - r, uy + th - r, r, 90, 0)
        arc(tx - r, uy - th + r, r, 0, -90)
        pts.append((BX1, uy - th))
    # notches: a U slot round each front screw tube (circle r NR), open to the front edge; the tube centre sits
    # just inside the side edge, so the slot also opens to the side
    for sx, sy, side in ((sx1, sy1, 1), (sx0, sy0, -1)):
        ex = BX1 if side > 0 else BX0
        assert abs(ex - sx) < NR
        cy_ = sy + math.sqrt(NR ** 2 - (ex - sx) ** 2)          # where the circle meets the side edge
        a_side = math.degrees(math.atan2(cy_ - sy, ex - sx))
        if side > 0:
            pts.append((ex, cy_))
            arc(sx, sy, NR, a_side, 180, 12)
            pts.append((sx - NR, BY0))
        else:
            pts.append((sx + NR, BY0))
            arc(sx, sy, NR, 0, a_side, 12)
            pts.append((ex, cy_))
    B.OUTLINE_PTS[:] = pts
    if add_edges:
        B.edges(pts)


def ec11(cx, cy):
    """ALPS EC11E with push switch, through-hole on TOP; its shaft (footprint (7.5, 2.5) from pin A) on (cx, cy).
    Encoder pins A C B on its left, switch pins on its right: the mounting tabs (front / back) leave the strip behind
    it and the right edge free for the chip block."""
    fp = B.add("SW16", "keypad", "RotaryEncoder_Alps_EC11E15244G1_Vertical", "EC11E15244G1",
               LCSC["ec11"], 0, 0, 0, {"A": "ENC_A", "B": "ENC_B", "C": "GND", "S1": "ENC_SW", "S2": "GND",
                                         "MP": "GND"}, bottom=False)
    fp.SetOrientationDegrees(EC11_ROT)   # 0: pins A C B left, switch pins right; 90 / 270: pins front / back
    # shaft = the middle of the four mounting / switch... take the midpoint of pin C and the tab pair
    tabs = B.padpos_all("SW16", "MP")
    mx = (tabs[0][0] + tabs[1][0]) / 2
    my = (tabs[0][1] + tabs[1][1]) / 2
    pos = fp.GetPosition()
    fp.SetPosition(P.VECTOR2I(pos.x + P.FromMM(cx - mx), pos.y - P.FromMM(cy - my)))
    return fp


def build():
    B.board = P.BOARD()
    board = B.board
    B.rules(board)
    outline()
    add, C, R, spot, padpos = B.add, B.C, B.R, B.spot, B.padpos

    # ---- keys, diodes, LEDs ------------------------------------------------------------------------------------
    for i, (r, c, kx, ky, u) in enumerate(KEYS):
        add(f"SW{i + 1}", "keypad", "MX_Hotswap_2u" if u == 2 else "MX_Hotswap_1u", "CPG151101S11-16 hot-swap",
            "C41430893", kx, ky, 180, {"1": f"K{i + 1}", "2": f"COL{c}"})
    for j, (r, c, kx, ky, u) in enumerate(LED_CHAIN):
        din = "LED_DIN" if j == 0 else f"LED_D{j}"
        dout = f"LED_D{j + 1}" if j < len(LED_CHAIN) - 1 else "LED_END"
        add(f"D{j + 1}", "LED_SMD", "LED_SK6812MINI-E_3.2x2.8mm_P1.5mm_ReverseMount", "SK6812MINI-E", "C5149201",
            kx, ky + B.LED_DY, 0, {"1": "GND", "2": din, "3": "+5V", "4": dout})
        C(f"C{40 + j}", "100nF", LCSC["100n"], kx + 5.7, ky + B.LED_DY, 90, "+5V", "GND")
        B.keepout(kx, ky + B.LED_DY, 2.05, 1.85)
    # ---- encoder (top, through-hole) ---------------------------------------------------------------------------
    ec11(*L.KNOB_C)
    # every bottom part placed by spot() keeps 1.5 mm off the encoder's pins and tabs (JLC solders it by hand)
    for q in B.PARTS["SW16"]["fp"].Pads():
        if q.GetAttribute() == P.PAD_ATTRIB_PTH:
            bb = q.GetBoundingBox()
            B.KEEP_RECTS.append((P.ToMM(bb.GetLeft()) - B.OX - 1.5, P.ToMM(bb.GetRight()) - B.OX + 1.5,
                                 B.OY - P.ToMM(bb.GetBottom()) - 1.5, B.OY - P.ToMM(bb.GetTop()) + 1.5))

    # ---- USB-C, ESD, CC ----------------------------------------------------------------------------------------
    side = float(os.environ.get("USB_SIDE", L.USB_SIDE))
    uy = float(os.environ.get("USB_Y", L.USB_Y))
    usb_x = L.USB_X
    edge = B.BX0 if side < 0 else B.BX1
    # LCKELEC LCK-TCF809-L117YL-G1 (long nose, same footprint as the HRO TYPE-C-31-M-12): docs/v2-usbc-longnose.md
    j1 = add("J1", "Connector_USB", "USB_C_Receptacle_HRO_TYPE-C-31-M-12", "LCK-TCF809-L117YL-G1", "C50380973",
             usb_x, uy, 90, {"A1": "GND", "B1": "GND", "A12": "GND", "B12": "GND", "A4": "+5V", "B4": "+5V",
                             "A9": "+5V", "B9": "+5V", "A5": "CC1", "B5": "CC2", "A6": "USB_DP_C",
                             "B6": "USB_DP_C", "A7": "USB_DM_C", "B7": "USB_DM_C", "SH": "GND"})
    if (padpos("J1", "A1")[0] - usb_x) * side > 0:      # contacts toward the board, the mouth out of the edge
        j1.SetOrientationDegrees(270)
    assert (padpos("J1", "A1")[0] - usb_x) * side < 0
    # its shell legs come up through the board: clear of the switch housings (14 x 14) by 1 mm (the leg pad and its fillet)
    for lx_, ly_ in B.padpos_all("J1", "SH"):
        for (r_, c_, kx_, ky_, u_) in KEYS:
            hw = 7.0 + (u_ - 1) * L.PITCH / 2
            assert not (abs(lx_ - kx_) < hw + 1.0 and abs(ly_ - ky_) < 7.0 + 1.0), ("USB leg under a switch", lx_, ly_)
    # (U4_ROT: 180 crossed the USB pair with the chip behind the encoder, 12-01)
    add("U4", "Package_TO_SOT_SMD", "SOT-23-6", "USBLC6-2SC6 (TECH PUBLIC)", LCSC["esd"],
        *spot(edge - side * 13.0, uy, 0, 1.8, 2.1), U4_ROT,
        {"1": "USB_DP_C", "6": "USB_DP_C", "3": "USB_DM_C", "4": "USB_DM_C", "2": "GND", "5": "+5V"})
    for rr, cc, pin in (("R1", "CC1", "A5"), ("R2", "CC2", "B5")):
        py_ = padpos("J1", pin)[1]
        R(rr, "5.1k", LCSC["5k1"], *spot(edge - side * 9.0, uy + math.copysign(4.5, py_ - uy)), 0, cc, "GND")
    C("C1", "4.7uF", LCSC["4u7"], *spot(edge - side * 9.0, uy, 0, 1.0, 0.6), 0, "+5V", "GND", "0402")

    # matrix diodes (1N4148WS, SOD-323): beside each socket's switch pad, cathode (pad 1) on the row line
    for i, (r, c, kx, ky, u) in enumerate(KEYS):
        px, py = padpos(f"SW{i + 1}", 1)
        add(f"D{20 + i + 1}", "Diode_SMD", "D_SOD-323", "1N4148WS", LCSC["diode"],
            *spot(px, py - 3.0, 0, 1.6, 0.75), 0, {"1": f"ROW{r}", "2": f"K{i + 1}"})

    # LEDs and diodes are not in build_pcb.free()'s courtyard check (v1 kept them out by their hole keep-outs): their
    # courtyards go in as keep-out boxes, so the small parts placed below stay off them
    d_rects = []
    for fp in board.GetFootprints():
        if fp.GetReference()[0] == "D":
            bb = fp.GetCourtyard(P.B_CrtYd).BBox()
            d_rects.append((P.ToMM(bb.GetLeft()) - B.OX, P.ToMM(bb.GetRight()) - B.OX,
                            B.OY - P.ToMM(bb.GetBottom()), B.OY - P.ToMM(bb.GetTop())))
    B.KEEP_RECTS.extend(d_rects)
    # ---- RP2350A block -------------------------------------------------------------------------------------------
    io, ux, uy1, npins, skip, caps = place_rp2350(*CHIP)
    # escape vias: every signal / supply pin on sides 1-3 gets a stub straight out past its pad's toe, then fanned out
    # to a via on one row ESC_R from the centre, the vias ESC_F x the pin pitch apart (0.6: a 0.45 via + 0.15). With
    # JLC's standard 0.45 vias the old two staggered rows at the pins' own pitch left a stub 0.1 from the vias it
    # passed between. The router then only joins vias, on any layer. XIN / XOUT too. Not side 4 (the copied block).
    ESC = {}
    for k in range(1, npins + 1):
        if io.get(k) in (None, "GND") or k in skip or (XTAL_HAND and io.get(k) in ("XIN", "XOUT")):
            continue
        if DECAP_HAND and k == 20:              # its cap sits on its stub (decap_by_hand): no escape via
            continue
        px, py = padpos("U1", k)
        dx, dy = px - ux, py - uy1
        if abs(dx) > abs(dy):
            s_, t = math.copysign(1, dx), dy
            knee, v = (ux + s_ * ESC_KNEE, py), (ux + s_ * ESC_R, uy1 + ESC_F * t)
            if DECAP_HAND and k in (16, 17, 18, 19):   # room left of pin 20 for C15's GND via (12-03): these
                v = (v[0] + s_ * ROWV[0], v[1] - ROWV[1] - (19 - k) * ROWV[2])   # lower, spread a little more so
                # the steeper stubs keep clear of the next via; not further out (Codex 12-03: 0.25 out notched both
                # inner GND pours under XIN's run). The lowest (pin 16) would then run too steep past the next via:
                # its via goes below its own pin instead, in the free corner under the pin row, turning down just
                # past the pad's toe (not at the common knee, where pin 17's stub starts its slope)
                if k == 16 and ROW0V:
                    knee = (knee[0] - s_ * ROW0V[2], py)
                    v = (knee[0] + s_ * ROW0V[0], py - ROW0V[1])
        else:
            s_, t = math.copysign(1, dy), dx
            knee, v = (px, uy1 + s_ * ESC_KNEE), (ux + ESC_F * t, uy1 + s_ * ESC_R)
        B.track(px, py, *knee, io[k], 0.15)
        B.track(*knee, *v, io[k], 0.15)
        B.via(*v, io[k], 0.45, 0.3)
        ESC[k] = v
    ESC_XY.update(ESC)
    if XTAL_HAND:
        crystal_by_hand(ux, uy1)
    # decoupling: one per supply pin, radial just outside its own escape via, joined to the via by a short drawn
    # track (review 11-30: the router had joined some caps 5-8 mm round through In2). Tried outward and sideways
    # until the cap and the track clear everything; else the old way (nearest free spot, router joins it).
    for k, (pin, val) in enumerate(caps):
        px, py = padpos("U1", pin)
        dx, dy = px - ux, py - uy1
        horiz = abs(dx) > abs(dy)
        sgn = math.copysign(1, dx if horiz else dy)
        r = ESC_R
        vxy = ESC.get(pin) or ((ux + sgn * r, py) if horiz else (px, uy1 + sgn * r))
        px, py = vxy                                  # the cap lines up with its via, not the pin
        ref = f"C{10 + k}"
        if DECAP_HAND and pin in (1, 20):
            decap_by_hand(pin, ref, val, io[pin], vxy)
            continue
        placed = False
        for cr in (6.65, 7.1, 7.6, 8.1, 8.6):
            for shift in (0, 0.8, -0.8, 1.6, -1.6, 2.4, -2.4):
                if horiz:
                    cx, cy, rot, w, h = ux + sgn * cr, py + shift, 0, 1.52, 0.62
                else:
                    cx, cy, rot, w, h = px + shift, uy1 + sgn * cr, 90, 0.62, 1.52
                if not B.free(cx, cy, w / 2 + 0.15, h / 2 + 0.15):
                    if os.environ.get("DEBUG_CAPS"):
                        print("  pin", pin, "cap box blocked at", round(cx, 2), round(cy, 2))
                    continue
                inner = cr - 0.48                       # pad 1 (the supply) on the chip side
                if shift and inner - abs(shift) < r + 0.3:
                    continue
                if horiz:
                    p1 = (ux + sgn * inner, cy)
                    knee = (ux + sgn * (inner - abs(shift)), py)
                else:
                    p1 = (cx, uy1 + sgn * inner)
                    knee = (px, uy1 + sgn * (inner - abs(shift)))
                path = [vxy, knee, p1] if shift else [vxy, p1]
                if not track_clear(path, io[pin], skip_from=vxy, w=0.15):
                    if os.environ.get("DEBUG_CAPS"):
                        print("  pin", pin, "track blocked", [(round(a, 2), round(b, 2)) for a, b in path])
                    continue
                fpc = C(ref, val, LCSC["100n"], cx, cy, rot, io[pin], "GND")
                if math.dist(padpos(ref, 1), (ux, uy1)) > math.dist(padpos(ref, 2), (ux, uy1)):
                    fpc.SetOrientationDegrees((rot + 180) % 360)
                for a_, b_ in zip(path, path[1:]):
                    B.track(*a_, *b_, io[pin], 0.15)   # 0.15: passes the next pins' vias
                placed = True
                break
            if placed:
                break
        if not placed:
            # anywhere within 3.5 mm of the via, joined by an L-shaped track (either corner)
            # (0.1 steps: the gap between the side-2 via row and the sockets is one 0402 plus 0.1)
            cands = sorted(((math.hypot(i * 0.1, j * 0.1), vxy[0] + i * 0.1, vxy[1] + j * 0.1, rot_)
                            for i in range(-35, 36) for j in range(-35, 36) for rot_ in (0, 90)))
            for d_, cx, cy, rot in cands:
                if d_ < 0.9 or d_ > 3.5:
                    continue
                w, h = (1.52, 0.62) if rot == 0 else (0.62, 1.52)
                if not B.free(cx, cy, w / 2 + 0.15, h / 2 + 0.15):
                    continue
                pads_ = ([(cx - 0.48, cy), (cx + 0.48, cy)] if rot == 0 else [(cx, cy - 0.48), (cx, cy + 0.48)])
                p1 = min(pads_, key=lambda q: math.dist(q, vxy))
                p2 = max(pads_, key=lambda q: math.dist(q, vxy))
                own2 = [(p2[0] - 0.3, p2[0] + 0.3, p2[1] - 0.33, p2[1] + 0.33)]   # the cap's own GND pad
                ok_path = None
                # an L either way, or first straight out of the via row (the corner pins' caps sit past the vias)
                o_ = (vxy[0] + sgn * 0.6, vxy[1]) if horiz else (vxy[0], vxy[1] + sgn * 0.6)
                for path in ([vxy, (vxy[0], p1[1]), p1], [vxy, (p1[0], vxy[1]), p1],
                             [vxy, o_, (o_[0], p1[1]), p1], [vxy, o_, (p1[0], o_[1]), p1]):
                    if track_clear(path, io[pin], skip_from=vxy, w=0.15, extra=own2):
                        ok_path = path
                        break
                if not ok_path:
                    if os.environ.get("DEBUG_CAPS"):
                        print("  pin", pin, "free spot", round(cx, 2), round(cy, 2), rot, "but no clear track")
                    continue
                fpc = C(ref, val, LCSC["100n"], cx, cy, rot, io[pin], "GND")
                if math.dist(padpos(ref, 1), p1) > 0.1:
                    fpc.SetOrientationDegrees((rot + 180) % 360)
                for a_, b_ in zip(ok_path, ok_path[1:]):
                    if math.dist(a_, b_) > 0.01:
                        B.track(*a_, *b_, io[pin], 0.15)
                placed = True
                print("decoupling: pin", pin, "cap", ref, round(d_, 2), "mm from its via (L track)")
                break
        if not placed:
            print("decoupling: no short spot for pin", pin)
            C(ref, val, LCSC["100n"], *spot(px, py, 0), 0, io[pin], "GND")
    # crystal, LDO, BOOT / RESET pads, SWD pads, RUN pull-up: nearest free spots round the chip
    if XTAL_HAND:
        xx, xy = P.ToMM(B.PARTS["Y1"]["fp"].GetPosition().x) - B.OX, B.OY - P.ToMM(B.PARTS["Y1"]["fp"].GetPosition().y)
    else:
        xx, xy = spot(ux + XTAL[0], uy1 + XTAL[1], 0, 2.2, 1.9)
        add("Y1", "Crystal", "Crystal_SMD_3225-4Pin_3.2x2.5mm", "12MHz ABM8-272-T3", LCSC["ABM8"], xx, xy, 0,
            {"1": "XIN", "2": "GND", "3": "XTAL_O", "4": "GND"})
    if not XTAL_HAND:
        # load caps by their own crystal pads (review 12-01: C31 had landed 5.4 mm off, the +2.6 spot being taken)
        p1 = padpos("Y1", "1")
        p3 = padpos("Y1", "3")
        out1 = math.copysign(1.9, p1[0] - xx)
        C("C31", "15pF", LCSC["15p"], *spot(p1[0] + out1, p1[1], 90), 90, "XIN", "GND")
        if math.dist(padpos("C31", 1), p1) > math.dist(padpos("C31", 2), p1):
            B.PARTS["C31"]["fp"].SetOrientationDegrees(270)
        C("C32", "15pF", LCSC["15p"], *spot(xx, xy - 2.6), 0, "XTAL_O", "GND")
        # R4 (XOUT series) on the crystal's chip side (12-01: with the chip turned 90 the oscillator pins face -x and the
        # crystal sits left of the chip; review 12-01 found the old fixed "ux + 9" put it on the far side)
        sg = 1 if ux > xx else -1
        R("R4", "1k", LCSC["1k"], *spot(xx + sg * 3.2, xy, 90), 90, "XOUT", "XTAL_O")
    if XTAL_GUARD:
        # nothing else over the oscillator (review 12-01: LCD_MOSI / LCD_SCK crossed its B.Cu copper on In2, 0.21 mm
        # away with no plane between, and an LCD_MISO via sat under the crystal): no tracks on F.Cu / In2 over the
        # crystal, its caps and R4 (the crystal's own lines then stay on B.Cu, the GND pours fill), no vias under
        # the crystal's body
        bx = [B.PARTS[r]["fp"].GetCourtyard(P.B_CrtYd).BBox() for r in ("Y1", "C31", "C32", "R4")]
        gx0 = min(P.ToMM(q.GetLeft()) for q in bx) - B.OX - 0.4
        gx1 = max(P.ToMM(q.GetRight()) for q in bx) - B.OX + 0.4
        # (12-01 recheck2: an In2 LCD_MISO run just outside it still crossed XTAL_O, and In2 lines crossed the XIN /
        # XOUT escape stubs: the guard is In2 only (F.Cu has In1 GND between it and B.Cu), over R4 and the escape-via
        # ring too, and over the two oscillator pins' stubs; lines from those vias leave on F.Cu / B.Cu)
        x21, x22 = padpos("U1", 21), padpos("U1", 22)
        if XTAL_HAND:                           # over the hand-drawn XIN / XOUT runs from the pins
            sx0, sx1 = CRYSTAL_RUNS[0] - 0.4, max(x21[0], x22[0]) + 0.6
            sy0, sy1 = CRYSTAL_RUNS[2] - 0.4, CRYSTAL_RUNS[3] + 0.4
        else:
            sx0 = min(ESC_XY[21][0], ESC_XY[22][0]) - 0.5
            sx1 = max(x21[0], x22[0]) + 0.6
            sy0 = min(x21[1], x22[1], ESC_XY[21][1], ESC_XY[22][1]) - 0.45
            sy1 = max(x21[1], x22[1], ESC_XY[21][1], ESC_XY[22][1]) + 0.45
        rule_area([(sx0, sy0), (sx1, sy0), (sx1, sy1), (sx0, sy1)], (P.In2_Cu,), tracks=True, vias=False)
        gy0 = B.OY - max(P.ToMM(q.GetBottom()) for q in bx) - 0.4
        gy1 = B.OY - min(P.ToMM(q.GetTop()) for q in bx) + 0.4
        rule_area([(gx0, gy0), (gx1, gy0), (gx1, gy1), (gx0, gy1)], (P.In2_Cu,), tracks=True, vias=False)
        rule_area([(xx - 1.6, xy - 1.25), (xx + 1.6, xy - 1.25), (xx + 1.6, xy + 1.25), (xx - 1.6, xy + 1.25)],
                  (P.F_Cu, P.In1_Cu, P.In2_Cu, P.B_Cu), tracks=False, vias=True)
        # and no B.Cu track between the crystal's own pads (recheck3: LED_3V3 ran there, 0.14 mm from Y1.3): a cross
        # through the gaps between its pad columns and rows, out to the body's edge plus 0.6; its own lines leave the
        # pads outward and never need these gaps
        yp = [padpos("Y1", n) for n in "1234"]
        xs = sorted({round(q[0], 3) for q in yp})
        ys = sorted({round(q[1], 3) for q in yp})
        y1p = [q for q in B.PARTS["Y1"]["fp"].Pads() if q.GetNumber() == "1"][0]
        hw, hh = P.ToMM(y1p.GetSize().x) / 2 + 0.15, P.ToMM(y1p.GetSize().y) / 2 + 0.15
        cx0, cx1 = xs[0] + hw, xs[-1] - hw            # the gap between the pad columns
        cy0, cy1 = ys[0] + hh, ys[-1] - hh            # ... and the rows
        for (a0, a1, b0, b1) in ((cx0, cx1, xy - 1.85, xy + 1.85), (xx - 2.2, xx + 2.2, cy0, cy1)):
            if a1 > a0 and b1 > b0:
                rule_area([(a0, b0), (a1, b0), (a1, b1), (a0, b1)], (P.B_Cu,), tracks=True, vias=False)
        print("crystal guard x %.1f..%.1f y %.1f..%.1f; stubs x %.1f..%.1f y %.1f..%.1f" % (gx0, gx1, gy0, gy1, sx0, sx1,
                                                                                          sy0, sy1))
    # The rest spread out round the encoder (user, 2026-11-30: there is room, don't crowd the chip): nothing in them is
    # timing-critical. Every bottom part stays 1.5 mm off the encoder's pins and tabs (JLC solders it by hand).
    kx, ky = L.KNOB_C
    # 3.3 V regulator + its caps: left of the encoder (12-01: in front of the knob is now the board's front edge; was
    # in front of it, user 11-30)
    lx, ly = spot(kx - 14.0, ky - 1.0, 0, 2.1, 1.8)
    add("U3", "Package_TO_SOT_SMD", "SOT-23-5", "ME6211C33M5G-N", "C82942", lx, ly, 0,
        {"1": "+5V", "2": "GND", "3": "+5V", "5": "+3V3"})
    C("C2", "1uF", LCSC["1u"], *spot(lx - 3.0, ly, 90), 90, "+5V", "GND", "0402")
    C("C3", "10uF", LCSC["10u"], *spot(lx + 3.4, ly, 90, 1.5, 0.75), 90, "+3V3", "GND", "0603")
    # BOOTSEL resistor at the flash's chip select (Raspberry Pi: right at the flash); the BOOT and RESET pads, the
    # RUN pull-up and the SWD test points together in the strip right of the encoder, easy to reach
    R("R3", "1k", LCSC["1k"], *spot(*padpos("U2", 1)), 0, "QSPI_SS", "BOOT")
    # RESET pads, the RUN pull-up and the SWD test points left of the encoder, toward the front (12-01; in front of the
    # knob, user 11-30, until the knob moved to the front edge)
    if os.environ.get("BOOT_BY_FLASH", "1"):         # the BOOT pads beside the flash's BOOTSEL resistor: with them in
        # front of the knob the long BOOT line left a line or two unrouted every time (11-30); BOOT_BY_FLASH= to try
        add("JP1", "Jumper", "SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", "BOOT", "",
            *spot(*padpos("R3", 2), 0, 1.6, 1.1), 0, {"1": "BOOT", "2": "GND"})
    else:
        add("JP1", "Jumper", "SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", "BOOT", "",
            *spot(kx - 17.0, ky - 9.5, 0, 1.6, 1.1), 0, {"1": "BOOT", "2": "GND"})
    add("JP2", "Jumper", "SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm", "RESET", "",
        *spot(kx - 13.0, ky - 9.5, 0, 1.6, 1.1), 0, {"1": "RUN", "2": "GND"})
    R("R7", "10k", LCSC["10k"], *spot(kx - 13.0, ky - 12.0), 0, "RUN", "+3V3")
    add("TP1", "TestPoint", "TestPoint_Pad_D1.0mm", "SWCLK", "", *spot(kx - 17.0, ky - 14.0, 0, 0.8, 0.8), 0,
        {"1": "SWCLK"})
    add("TP2", "TestPoint", "TestPoint_Pad_D1.0mm", "SWDIO", "", *spot(kx - 14.4, ky - 14.0, 0, 0.8, 0.8), 0,
        {"1": "SWDIO"})
    # VBUS sense: 10 k / 5.1 k (VBUS / 2.96) into GP29 (ADC3), as the firmware's VSYS check
    # by the USB-C (on the +5V it measures; the sense line to GPIO29 is slow and high-impedance, length is fine)
    vx, vy = L.USB_X - 9.0, L.USB_Y - 6.0
    R("R9", "10k", LCSC["10k"], *spot(vx, vy, 90), 90, "+5V", "VBUS_SENSE")
    R("R10", "5.1k", LCSC["5k1"], *spot(vx - 1.3, vy, 90), 90, "VBUS_SENSE", "GND")

    # ---- LED level shifter (3.3 V -> 5 V) by the chip --------------------------------------------------------------
    dx_, dy_ = padpos("D1", 2)
    # in a row (cap, buffer, resistor) next to the chip: the 5 V data line runs on to the first LED (the USB-C and
    # its ESD took the room by that LED)
    sx, sy = spot(ux + U5_AT[0], uy1 + U5_AT[1], 0, 3.7, 1.9)
    add("U5", "Package_TO_SOT_SMD", "SOT-23-5", "74AHCT1G125", LCSC["shifter"], sx, sy, 0,
        {"1": "GND", "2": "LED_3V3", "3": "GND", "4": "LED_5V", "5": "+5V"})
    # the cap by VCC (pin 5) and the resistor by Y (pin 4), both on that side (power check 11-30: the cap was on
    # the far side, 4.4 mm from VCC)
    p5, p4 = padpos("U5", 5), padpos("U5", 4)
    out_ = math.copysign(1, p5[0] - sx)
    C("C4", "100nF", LCSC["100n"], p5[0] + out_ * 1.9, p5[1], 0, "+5V", "GND")
    if math.dist(padpos("C4", 1), p5) > math.dist(padpos("C4", 2), p5):
        B.PARTS["C4"]["fp"].SetOrientationDegrees(180)
    R("R8", "33", LCSC["33R"], p4[0] + out_ * 1.9, p4[1], 0, "LED_5V", "LED_DIN")
    if math.dist(padpos("R8", 1), p4) > math.dist(padpos("R8", 2), p4):
        B.PARTS["R8"]["fp"].SetOrientationDegrees(180)
    lx_, ly_ = LED_CHAIN[-1][2], LED_CHAIN[-1][3]
    # far end of the chain: 1 uF (USB allows 10 uF across VBUS at plug-in: C1 4.7 + C2 1 + this 1 + 17 x 100 nF)
    C("C5", "1uF", LCSC["1u"], *spot(lx_ + 6.0, ly_ - 9.0, 0, 1.0, 0.6), 0, "+5V", "GND", "0402")

    # ---- microphone: bottom port, on the bottom, its port hole through the board under the deck's 1 mm hole ----
    # LinkMems LMD3526B261-OA5: same land pattern and pad functions as Knowles SPH0641 (KiCad pads: 1 DATA,
    # 2 L/R, 3 GND ring round the port, 4 CLK, 5 VDD; LinkMems numbers 1, 2, 5, 3, 4). L/R to GND: left channel.
    mx, my = L.MIC_C
    add("U6", "Sensor_Audio", "Knowles_LGA-5_3.5x2.65mm", "LMD3526B261-OA5", LCSC["mic"], mx, my - 0.77, 0,
        {"1": "MIC_DATA", "2": "GND", "3": "GND", "4": "MIC_CLK", "5": "+3V3"})
    C("C6", "100nF", LCSC["100n"], *spot(mx + 2.8, my), 90, "+3V3", "GND")
    # its GND ring (round the sound hole) to the plane: a stub out of the ring to a via (gnd_fanout finds no room)
    rx, ry = padpos("U6", 3)
    for ang in (180, 150, 210, 90, 270, 120, 240):
        for d in (1.6, 1.9, 2.3):
            vx_ = rx + d * math.cos(math.radians(ang))
            vy_ = ry + d * math.sin(math.radians(ang))
            if B.free(vx_, vy_, 0.4, 0.4, courtyards=False):
                ex_ = rx + 0.8 * math.cos(math.radians(ang))
                ey_ = ry + 0.8 * math.sin(math.radians(ang))
                B.track(ex_, ey_, vx_, vy_, "GND", 0.3)
                B.via(vx_, vy_, "GND")
                break
        else:
            continue
        break

    # ---- screen and side parts: a 2 x 10 block of 2.54 mm through-hole pads where the FPC connector was, hand-wired
    # (user, 2026-12-03: 2.4" HS24S010B module on flying wires, no carrier board; cad/concepts/screen24_wired.py).
    # Back row (odd pads, toward the board edge) -> the module's pin header, in its CN1 order (datasheet table:
    # GND VCC SCL SDA RES DC CS BLK FSO FCS). The module runs on 3.3 V (no regulator of its own; its backlight is 4 LEDs
    # from VCC through 10 ohm and an S8050 switched by BLK, pulled up on the module): its own ME6211 here (U7), so the
    # chip's 3.3 V stays as it was. BLK straight from GP25 (PWM). FSO (the font chip's data out) to MISO; FCS held
    # high on 3V3_LCD: the font chip stays deselected.
    # Front row (even pads) -> the side parts: the light sensor (phototransistor: collector 3V3, emitter ALS, R12 10 k
    # down on the board, GP26 = ADC0), the mic switch (MIC_SW to GND, pull-up in the chip), the status light (GP6
    # through R13 1 k to its anode, cathode GND), and spare I2C (GP4 / GP5, R14 / R15 10 k up), 5 V, GND.
    # 12-03 (user: a 2 x 10 block is hard to solder, the inner row sits behind the outer row's wires): ONE row of
    # 2.54 mm pads along the back edge in three groups, an empty slot between them: left the light sensor (3V3, ALS),
    # middle the screen in its CN1 order less FSO (nothing reads the screen back; FCS on 3V3_LCD keeps the font chip
    # off), right the mic switch and the status light. The spare I2C and 5 V pads went with the second row.
    row = ["+3V3", "ALS", None, "GND", "+3V3_LCD", "LCD_SCK", "LCD_MOSI", "LCD_RST", "LCD_DC", "LCD_CS", "LCD_BL",
           "+3V3_LCD", None, "MIC_SW", "GND", "STAT_LED_A", "GND"]
    pads = {str(i + 1): n for i, n in enumerate(row) if n}
    j2 = add("J2", "Connector_PinHeader_2.54mm", f"PinHeader_1x{len(row):02d}_P2.54mm_Vertical", "WIRES", "",
             J2_AT[0], J2_AT[1], 90, pads, bottom=False)
    for q in list(j2.Pads()):                     # the two gaps: no pad at all
        if row[int(q.GetNumber()) - 1] is None:
            j2.Remove(q)
    j2.Models().clear()                            # bare pads: no header drawn in the 3D view
    c1, cn = padpos("J2", 1), padpos("J2", len(row))
    if c1[0] > cn[0]:
        j2.SetOrientationDegrees(270)
        c1, cn = padpos("J2", 1), padpos("J2", len(row))
    pos = j2.GetPosition()
    j2.SetPosition(P.VECTOR2I(pos.x + P.FromMM(J2_AT[0] - (c1[0] + cn[0]) / 2),
                              pos.y - P.FromMM(J2_AT[1] - (c1[1] + cn[1]) / 2)))
    J2_ROWS[:] = [row]
    # the screen's regulator and the two resistors on the bottom, in front of the row
    # 12-04 (review: U7 / C7's +5V pads were 1.5 mm from the VCC / SCL wire pads, R12 / R13 1.43 mm from theirs; a
    # solder bridge while wiring would put 5 V on the 3.5 V-max screen): every pad of the five at least 3 mm (pad
    # edge to pad edge) from every wire pad. A placing-only box round the row keeps spot() off; U7 still under SCL
    # with its caps beside its pins, R12 / R13 still under their own wire pads, all 1.5 - 2 mm nearer the sockets.
    px = lambda n: padpos("J2", n)[0]
    j2r = max(P.ToMM(q.GetSize(P.F_Cu).x) for q in j2.Pads()) / 2
    j2_box = (px(1) - j2r - J2_GAP, px(len(row)) + j2r + J2_GAP, J2_AT[1] - j2r - J2_GAP, B.BY1 + 1.0)
    B.KEEP_RECTS.append(j2_box)
    ux7, uy7 = spot(px(6), J2_AT[1] - j2r - J2_GAP - 1.85, 0, 2.1, 1.8)
    add("U7", "Package_TO_SOT_SMD", "SOT-23-5", "ME6211C33M5G-N", "C82942", ux7, uy7, 0,
        {"1": "+5V", "2": "GND", "3": "+5V", "5": "+3V3_LCD"})
    C("C7", "1uF", LCSC["1u"], *spot(ux7 - 3.0, uy7, 90), 90, "+5V", "GND", "0402")
    C("C8", "10uF", LCSC["10u"], *spot(ux7 + 3.4, uy7, 90, 1.5, 0.75), 90, "+3V3_LCD", "GND", "0603")
    R("R12", "10k", LCSC["10k"], *spot(px(2), J2_AT[1] - j2r - J2_GAP - 0.6), 0, "ALS", "GND")
    R("R13", "1k", LCSC["1k"], *spot(px(16), J2_AT[1] - j2r - J2_GAP - 0.6), 0, "STAT_LED", "STAT_LED_A")
    B.KEEP_RECTS.remove(j2_box)                    # for placing these five only: GND vias may sit nearer
    for ref_ in ("U7", "C7", "C8", "R12", "R13"):
        for q in B.PARTS[ref_]["fp"].Pads():
            for w_ in j2.Pads():
                gap = pad_gap(q, w_)
                assert gap >= 3.0, (ref_, q.GetNumber(), "J2", w_.GetNumber(), round(gap, 3))

    for i, (hx, hy) in enumerate(B.HOLES):
        add(f"H{i + 1}", "MountingHole", "MountingHole_2.2mm_M2", "M2", "", hx, hy, 0, {}, bottom=False)
    # the LED / diode courtyard boxes were for placing parts only: vias may sit in a courtyard (gnd_fanout)
    B.KEEP_RECTS[:] = [k for k in B.KEEP_RECTS if k not in d_rects]
    B.gnd_fanout()
    fix_gnd_pads(board)
    if os.environ.get("USB_PAIR", "1"):
        usb_pair_v2(board)
        usb_ends_1203(board)
    screw_keepouts(board)
    if USB_IN2_GUARD:
        usb_in2_guard()
    thermal_gnd_holes(board)
    return board


import os                                                    # noqa: E402
CHIP = tuple(float(v) for v in os.environ.get("CHIP", "17.0,-6.5,90").split(","))   # x, y, rotation: behind the
# encoder, between keys 下一个 / 7 (12-01, knob in the front-right corner); side 4 (flash, USB) right toward the USB-C
# (11-30: 14, 4, 180, lower left of the encoder in the top-right corner)
EC11_ROT = float(os.environ.get("EC11_ROT", "0"))    # pins left / right (user, 2026-11-30: back to horizontal)
FLASH = tuple(float(v) for v in os.environ.get("FLASH", "13.8,0").split(",")) if os.environ.get("FLASH", "1") else None
# (the flash's centre from the chip's)
# or under the knob (user, 2026-11-30): between the encoder's pins on the bottom, lying flat (long side along x), its
# centre this far from the knob's
FLASH_UNDER_KNOB = (tuple(float(v) for v in os.environ["FLASH_KNOB"].split(","))
                    if os.environ.get("FLASH_KNOB") else None)   # (tried 11-30; user kept the flash by the chip)
FLASH_FLAT = bool(FLASH_UNDER_KNOB)
FLASH_PIN1 = os.environ.get("FLASH_PIN1", "top")        # upright flash: pin 1 at the top (back) or the bottom
U5_AT = tuple(float(v) for v in os.environ.get("U5_AT", "-10,-4").split(","))   # level shifter from the chip centre
ESC_XY = {}                                    # pin -> its escape via (flat), filled by build()
CRYSTAL_RUNS = [0.0, 0.0, 0.0, 0.0]            # x0, x1, y0, y1 of the hand-drawn XIN / XOUT runs from the pins
XTAL_HAND = bool(os.environ.get("XTAL_HAND", "1"))   # crystal placed and wired by crystal_by_hand() (12-01)
XTAL_GUARD = bool(os.environ.get("XTAL_GUARD", "1"))
U4_ROT = float(os.environ.get("U4_ROT", "0"))
XTAL = tuple(float(v) for v in os.environ.get("XTAL", "-10,-4").split(","))   # crystal's spot from the chip centre:
# by the oscillator pins (U1.21 / 22), which face -x with the chip at rotation 90 (review 12-01; 11-30: 9, 0)
ESC_R, ESC_F, ESC_KNEE = (float(v) for v in os.environ.get("ESC", "5.5,1.5,4.05").split(","))
J2_AT = (float(os.environ.get("J2_X", "7.3")), L.PCB_Y[1] - 2.6)   # wire row centre, 2.6 mm in from the back edge
# from the edge, room for its names behind it (12-03); was the FPC connector's pad row, 3 mm in       # the FPC connector: back edge above the flash (at x 28 with the 3 mm inset it
                                        # sat on the lines' way past the encoder: 8-10 unrouted, 11-30)


DECAP_HAND = os.environ.get("DECAP_HAND", "1") == "1"
J2_GAP = 3.05                                  # wire pads to any pad of U7 / C7 / C8 / R12 / R13, edge to edge (12-04)
SCREW_R = 2.6                                  # no tracks / vias this near an M2 hole's centre, F.Cu and B.Cu (12-04)
USB_IN2_GUARD = os.environ.get("USB_IN2_GUARD", "0") == "1"   # off: with it +5V stayed unrouted at the USB-C's
# VBUS pads (12-04, out-1204a / b: 3 - 4 breaks); without it (out-1204c) everything routes, +5V on In2 under the
# pair's connector end as on the 12-03 board
THERMAL_SPOKE = 0.4


# The USB lines' two ends as the router left them on the ordered board (12-03, out-1203j): connector pads <-> ESD,
# and the last bit at the series resistors. KiCad nm, B.Cu, 0.15 wide. Drawn here (locked) so they stay as reviewed
# whatever else changes: with +1V1 widened (12-04) stage 0 took D- another way round C1.
USB_ENDS_AT = {"J1": (197455000, 59000000), "U4": (187000000, 59000000), "R5": (174450000, 107600000),
               "R6": (174450000, 106600000), "U1": (167000000, 106500000)}
USB_ENDS = [
    ("USB_DM", 170462500, 105712500, 170450000, 105700000),
    ("USB_DM", 170499500, 105712500, 170462500, 105712500),
    ("USB_DM", 170499500, 105712500, 170499500, 105712000),
    ("USB_DM", 170499500, 105712500, 170499500, 105712000),
    ("USB_DM_C", 184731000, 58337500, 185575000, 58337500),
    ("USB_DM_C", 185575000, 58337500, 185862500, 58050000),
    ("USB_DM_C", 188137500, 58050000, 185862500, 58050000),
    ("USB_DM_C", 188581100, 57606400, 188137500, 58050000),
    ("USB_DM_C", 192172300, 57606400, 188581100, 57606400),
    ("USB_DM_C", 192469400, 58549900, 192469400, 58987500),
    ("USB_DM_C", 192469400, 58987500, 192731900, 59250000),
    ("USB_DM_C", 192478000, 57912100, 192172300, 57606400),
    ("USB_DM_C", 192478000, 58007800, 192478000, 57912100),
    ("USB_DM_C", 192720200, 58250000, 192478000, 58007800),
    ("USB_DM_C", 192731900, 59250000, 193410000, 59250000),
    ("USB_DM_C", 192769300, 58250000, 192469400, 58549900),
    ("USB_DM_C", 192878000, 58250000, 192720200, 58250000),
    ("USB_DM_C", 192878000, 58250000, 192769300, 58250000),
    ("USB_DM_C", 193410000, 58250000, 192878000, 58250000),
    ("USB_DP", 170487000, 106100000, 170450000, 106100000),
    ("USB_DP_C", 185832322, 59937500, 185850000, 59937500),
    ("USB_DP_C", 185850000, 59937500, 185862500, 59950000),
    ("USB_DP_C", 188137500, 59950000, 185862500, 59950000),
    ("USB_DP_C", 188337500, 59750000, 188137500, 59950000),
    ("USB_DP_C", 193410000, 58750000, 194033800, 58750000),
    ("USB_DP_C", 193410000, 59750000, 188337500, 59750000),
    ("USB_DP_C", 194033800, 58750000, 194408000, 59124200),
    ("USB_DP_C", 194095000, 59750000, 193410000, 59750000),
    ("USB_DP_C", 194408000, 59124200, 194408000, 59437000),
    ("USB_DP_C", 194408000, 59437000, 194095000, 59750000),
]


def usb_ends_1203(b):
    for ref, xy in USB_ENDS_AT.items():
        pos = B.PARTS[ref]["fp"].GetPosition()
        if abs(pos.x - xy[0]) > 1000 or abs(pos.y - xy[1]) > 1000:        # 1 um: rounding
            print("USB ends:", ref, "moved", pos.x - xy[0], pos.y - xy[1], "nm; left to the router")
            return
    for netname, x0, y0, x1, y1 in USB_ENDS:
        tr = P.PCB_TRACK(b)
        tr.SetStart(P.VECTOR2I(x0, y0))
        tr.SetEnd(P.VECTOR2I(x1, y1))
        tr.SetWidth(P.FromMM(0.15))
        tr.SetLayer(P.B_Cu)
        tr.SetNet(B.net(netname))
        tr.SetLocked(True)
        b.Add(tr)
    print("USB ends: drawn as on the 12-03 board,", len(USB_ENDS), "segments")


def pad_gap(a, b_):
    """Copper to copper between two pads (mm), from their real shapes."""
    pa_, pb_ = P.SHAPE_POLY_SET(), P.SHAPE_POLY_SET()
    a.TransformShapeToPolygon(pa_, P.B_Cu, 0, P.FromMM(0.002), P.ERROR_OUTSIDE)
    b_.TransformShapeToPolygon(pb_, P.B_Cu, 0, P.FromMM(0.002), P.ERROR_OUTSIDE)
    best = 1e9
    for i in range(pa_.Outline(0).PointCount()):
        v = pa_.Outline(0).CPoint(i)
        best = min(best, pb_.Outline(0).Distance(v, False))
    for i in range(pb_.Outline(0).PointCount()):
        v = pb_.Outline(0).CPoint(i)
        best = min(best, pa_.Outline(0).Distance(v, False))
    return P.ToMM(int(best))


def screw_keepouts(b):
    """Review 12-04: signal and 5 V tracks ran 1.7 - 2.1 mm from the M2 holes' centres, under the screw heads (3.8 mm
    across, on top) and on the posts (r 2.3, underneath) with only solder mask between. A rule area round each hole,
    F.Cu and B.Cu, radius SCREW_R: no tracks, no vias; the GND pours fill it. The inner layers stay open.
    The USB pair (drawn before, kept as it is: F.Cu, 1.83 mm from H2's centre at its nearest) is cut out of H2's
    area with 0.2 mm round its tracks, so nothing else joins it there: a nylon washer under that screw's head."""
    n = 24
    for i, (hx, hy) in enumerate(B.HOLES):
        c = B.K(hx, hy)
        for layer in (P.F_Cu, P.B_Cu):
            circ = P.SHAPE_POLY_SET()
            circ.NewOutline()
            rr = SCREW_R / math.cos(math.pi / n)
            for k in range(n):
                a = 2 * math.pi * k / n
                circ.Append(int(c.x + P.FromMM(rr * math.cos(a))), int(c.y + P.FromMM(rr * math.sin(a))))
            cut = P.SHAPE_POLY_SET()
            for t in b.GetTracks():
                if t.GetClass() == "PCB_VIA":
                    hit = P.ToMM((t.GetPosition() - c).EuclideanNorm()) < SCREW_R + 0.6
                    lay_ok = True
                else:
                    sg = P.SEG(t.GetStart(), t.GetEnd())
                    hit = P.ToMM(sg.Distance(c)) < SCREW_R + 0.6
                    lay_ok = t.GetLayer() == layer
                if hit and lay_ok:
                    assert t.GetNetname().startswith("USB_"), ("drawn copper by a screw hole", i + 1, t.GetNetname())
                    t.TransformShapeToPolygon(cut, layer, P.FromMM(0.2), P.FromMM(0.005), P.ERROR_OUTSIDE)
            if cut.OutlineCount():
                cut.Simplify()
                circ.BooleanSubtract(cut)
                print("screw keep-out: H%d %s cut round the USB pair, %d pieces" % (i + 1, b.GetLayerName(layer),
                                                                                    circ.OutlineCount()))
            for k in range(circ.OutlineCount()):
                ol = circ.Outline(k)
                z = P.ZONE(b)
                z.SetIsRuleArea(True)
                z.SetDoNotAllowTracks(True)
                z.SetDoNotAllowVias(True)
                z.SetDoNotAllowZoneFills(False)
                z.SetDoNotAllowPads(False)
                z.SetDoNotAllowFootprints(False)
                z.SetLayer(layer)
                o = z.Outline()
                o.NewOutline()
                for j in range(ol.PointCount()):
                    o.Append(ol.CPoint(j).x, ol.CPoint(j).y)
                b.Add(z)


def usb_in2_guard():
    """No In2 track under the USB-C's D+ / D- on their way from the connector's pads through the ESD (B.Cu, no plane
    between it and In2; 12-03's route ran +5V there, along and under them): In2 tracks kept out of the box round
    that breakout. Vias may sit there; the 5 V pads then join over F.Cu (In1 GND between) or round the box."""
    padpos = B.padpos
    pts = [padpos("J1", k) for k in ("A6", "A7", "B6", "B7")] + [padpos("U4", k) for k in (1, 3, 4, 6)]
    side = 1 if padpos("J1", "A6")[0] > padpos("U4", 1)[0] else -1
    xs = [q[0] for q in pts]
    x0, x1 = (min(xs) - 2.6, max(xs) + 1.1) if side > 0 else (min(xs) - 1.1, max(xs) + 2.6)
    y0, y1 = min(q[1] for q in pts) - 0.75, max(q[1] for q in pts) + 0.75
    rule_area([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (P.In2_Cu,), tracks=True, vias=False)


def thermal_gnd_holes(b):
    """Review 12-04: the hand-soldered through-hole GND pads (the wire row's GND pads, the encoder's C / S2 pins and
    its two mounting tabs) sat solid in four GND layers: slow to heat. They join the pours through spokes instead
    (THERMAL_SPOKE wide, the zones' 0.3 gap). SMD GND pads and vias stay solid; so do the USB-C's shell legs: JLC
    solders them in the reflow oven with the rest, where the whole board is hot and a solid joint is the stronger."""
    n = 0
    for ref in ("J2", "SW16"):
        for q in b.FindFootprintByReference(ref).Pads():
            if q.GetNetname() == "GND" and q.GetAttribute() == P.PAD_ATTRIB_PTH:
                q.SetLocalZoneConnection(P.ZONE_CONNECTION_THERMAL)
                q.SetLocalThermalSpokeWidthOverride(P.FromMM(THERMAL_SPOKE))
                n += 1
    for fp in b.GetFootprints():                   # nothing else through-hole on GND but the USB-C's legs
        for q in fp.Pads():
            if q.GetNetname() == "GND" and q.GetAttribute() == P.PAD_ATTRIB_PTH:
                assert fp.GetReference() in ("J2", "SW16", "J1"), ("through-hole GND pad", fp.GetReference())
    print("thermal relief on", n, "through-hole GND pads")
ROWV = tuple(float(v) for v in os.environ.get("ROWV", "0,0.3,0.04").split(","))
# pins 17-19's vias: out, down, extra down per pin (mm); pin 16's: out from its knee, down, knee moved in (mm)
ROW0V = tuple(float(v) for v in os.environ.get("ROW0V", "0.25,1.45,0.15").split(",")) if os.environ.get("ROW0V", "1") != "0" else ()


def decap_by_hand(pin, ref, val, net, vxy):
    """Caps for the two supply pins the search left long (Codex 12-01 / 12-03: U1.20 -> C15 29.75 mm of copper, the
    nearest cap 6.75 mm; U1.1 -> C13 5.14 mm). Pin 20 faces -x between XIN (above) and ROW3's stub (below), with the
    crystal's lines round it and no escape via of its own: C15 lies flat just past its toe, pad 1 on the pin's own
    stub, pad 2 down to a GND via where ROW3's via was (pins 16-19's vias moved 0.6 lower for it). Pin 1 (side 1,
    its escape via below the pad row): C13 straight under that via, pad 1 0.77 from it (the search's box test also
    counted the cap's own via as in the way)."""
    padpos = B.padpos
    px, py = padpos("U1", pin)
    if pin == 20:
        cx, cy = px - 1.75, py - 0.15        # pad 1 0.155 under XIN, clear of ROW3's stub; pad 2 0.17 off XIN's run
        fp = B.C(ref, val, LCSC["100n"], cx, cy, 0, net, "GND")
        if padpos(ref, 1)[0] < padpos(ref, 2)[0]:
            fp.SetOrientationDegrees(180)
        p1, p2 = padpos(ref, 1), padpos(ref, 2)
        gv = (p2[0], py - 0.90)
        segs = [(px, py, p1[0], py, net, 0.25), (p1[0], py, p1[0], p1[1], net, 0.25),
                (p2[0], p2[1], gv[0], gv[1], "GND", 0.25)]
        B.via(*gv, "GND", 0.45, 0.3)
    else:
        cx, cy = vxy[0], vxy[1] - 1.25
        fp = B.C(ref, val, LCSC["100n"], cx, cy, 90, net, "GND")
        if padpos(ref, 1)[1] < padpos(ref, 2)[1]:
            fp.SetOrientationDegrees(270)
        p1 = padpos(ref, 1)
        segs = [(vxy[0], vxy[1], p1[0], p1[1], net, 0.25)]
    for x0, y0, x1, y1, n, w in segs:
        if math.dist((x0, y0), (x1, y1)) > 0.01:
            B.track(x0, y0, x1, y1, n, w)
            B.KEEP_RECTS.append((min(x0, x1) - 0.25, max(x0, x1) + 0.25, min(y0, y1) - 0.25, max(y0, y1) + 0.25))
    print("decoupling: pin", pin, "cap", ref, "by hand at", round(cx, 2), round(cy, 2))


def crystal_by_hand(ux, uy1):
    """The 12 MHz crystal, its load caps and R4 placed and wired by hand on B.Cu, no vias (review 12-01: the router took
    XIN through F.Cu with two or three vias past row and SWD lines; with the crystal at rotation 0 XIN (to its top-left
    pad) and XOUT (via R4 to its bottom-right pad) had to cross). The chip is at rotation 90, its oscillator pins U1.21
    XIN / U1.22 XOUT on the side facing -x, XIN the lower. The crystal at rotation 180 puts XIN's pad (1) bottom right
    and XTAL_O's (3) top left, so: XIN leaves its pin, steps down between the neighbours' escape stubs, runs left and
    down the crystal's right side into pad 1; XOUT runs left above it to R4 over the crystal's top left; R4 to pad 3.
    C31 under pad 1, C32 left of pad 3. Every segment also goes into KEEP_RECTS so the caps placed next keep off."""
    padpos, add, C, R = B.padpos, B.add, B.C, B.R
    p21, p22 = padpos("U1", 21), padpos("U1", 22)
    assert p21[0] < ux and abs(p21[0] - p22[0]) < 0.01 and p21[1] < p22[1], ("oscillator pins not as expected", p21, p22)
    toe = p21[0] - 0.6                          # past the pads' toes, where the neighbours' stubs still run straight
    # XIN straight out at its pin's height (a step down ran into pin 20's escape stub); XOUT 0.06 lower than its pin,
    # to clear pin 23's escape via at the ring
    yin, yout = p21[1], p22[1] - 0.06
    xdown = p21[0] - 2.75                       # XIN's run down, left of the escape-via ring
    cx, cy = xdown - 2.3, p21[1] - 3.45         # crystal centre: pad 1 (bottom right) 1.2 left of XIN's run
    add("Y1", "Crystal", "Crystal_SMD_3225-4Pin_3.2x2.5mm", "12MHz ABM8-272-T3", LCSC["ABM8"], cx, cy, 180,
        {"1": "XIN", "2": "GND", "3": "XTAL_O", "4": "GND"})
    q1, q3 = padpos("Y1", "1"), padpos("Y1", "3")
    assert q1[0] > cx and q1[1] < cy and q3[0] < cx and q3[1] > cy, ("crystal pads", q1, q3)
    # R4 above the crystal's top left, pad 1 (XOUT) toward +x, on XOUT's way down
    R("R4", "1k", LCSC["1k"], q3[0] + 1.19, yout - 1.2, 0, "XOUT", "XTAL_O")
    if padpos("R4", 1)[0] < padpos("R4", 2)[0]:
        B.PARTS["R4"]["fp"].SetOrientationDegrees(180)
    r1, r2 = padpos("R4", 1), padpos("R4", 2)
    C("C31", "15pF", LCSC["15p"], q1[0], q1[1] - 2.05, 90, "XIN", "GND")
    if padpos("C31", 1)[1] < padpos("C31", 2)[1]:
        B.PARTS["C31"]["fp"].SetOrientationDegrees(270)
    # C32 left of the crystal, low enough to clear the 下一个 socket's peg hole above-left of pad 3
    C("C32", "15pF", LCSC["15p"], q3[0] - 1.6, q3[1] - 1.6, 90, "XTAL_O", "GND")
    if padpos("C32", 1)[1] < padpos("C32", 2)[1]:
        B.PARTS["C32"]["fp"].SetOrientationDegrees(270)
    paths = {"XIN": [p21, (toe, p21[1]), (toe, yin), (xdown, yin), (xdown, q1[1]), q1],
             "XOUT": [p22, (toe, p22[1]), (toe - 0.1, yout), (r1[0], yout), r1],
             "XTAL_O": [r2, (q3[0], r2[1] - (r2[0] - q3[0])), q3]}
    paths["XIN "] = [padpos("C31", 1), q1]
    c32 = padpos("C32", 1)
    paths["XTAL_O "] = [c32, (c32[0] + 0.5, q3[1] - 0.6), q3]
    for net, pts in paths.items():
        for a_, b_ in zip(pts, pts[1:]):
            if math.dist(a_, b_) > 0.01:
                B.track(*a_, *b_, net.strip(), 0.15)
                B.KEEP_RECTS.append((min(a_[0], b_[0]) - 0.25, max(a_[0], b_[0]) + 0.25,
                                     min(a_[1], b_[1]) - 0.25, max(a_[1], b_[1]) + 0.25))
    runs = paths["XIN"][:4] + paths["XOUT"][:4]     # the two runs out of the pins, before they turn down
    CRYSTAL_RUNS[:] = [min(q[0] for q in runs), max(q[0] for q in runs), min(q[1] for q in runs),
                       max(q[1] for q in runs)]
    print("crystal by hand: Y1 (%.2f, %.2f) R4 (%.2f, %.2f)" % (cx, cy, (r1[0] + r2[0]) / 2, r1[1]))


def rule_area(pts, layers, tracks, vias):
    """A rule area on these layers keeping tracks and / or vias out (pours may fill it, pads and parts allowed)."""
    z = P.ZONE(B.board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(tracks)
    z.SetDoNotAllowVias(vias)
    z.SetDoNotAllowZoneFills(False)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    ls = P.LSET()
    for l in layers:
        ls.AddLayer(l)
    z.SetLayerSet(ls)
    o = z.Outline()
    o.NewOutline()
    for x, y in pts:
        v = B.K(x, y)
        o.Append(v.x, v.y)
    B.board.Add(z)


def fix_gnd_pads(b):
    """Bottom SMD GND pads gnd_fanout left without a via (the LEDs' pad 1 between their hole keep-out, the diode and
    the socket): a small via (0.45 / 0.2) on a finer search out to 3 mm, a 0.25 stub to it."""
    def has_stub(pad):
        bb = pad.GetBoundingBox()
        for t in b.GetTracks():
            if t.GetNetname() == "GND" and t.GetClass() == "PCB_TRACK" and (bb.Contains(t.GetStart())
                                                                            or bb.Contains(t.GetEnd())):
                return True
        return False
    n = 0
    for fp in b.GetFootprints():
        if not fp.IsFlipped():
            continue
        for pad in fp.Pads():
            if pad.GetNetname() != "GND" or pad.GetAttribute() != P.PAD_ATTRIB_SMD or has_stub(pad):
                continue
            if fp.GetReference() in ("U1", "J2", "J1"):
                continue
            bb = pad.GetBoundingBox()
            own = (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())
            cx = P.ToMM(bb.GetCenter().x) - B.OX
            cy = B.OY - P.ToMM(bb.GetCenter().y)
            hw = max(P.ToMM(bb.GetWidth()), P.ToMM(bb.GetHeight())) / 2
            done = False
            for d in [hw + 0.45 + 0.1 * i for i in range(25)]:
                for a in range(0, 360, 15):
                    vx = cx + d * math.cos(math.radians(a))
                    vy = cy + d * math.sin(math.radians(a))
                    if not B.free(vx, vy, 0.225 + 0.13, 0.225 + 0.13, courtyards=False):
                        continue
                    g = 0.125 + 0.13
                    if not all(B.free(cx + (vx - cx) * f, cy + (vy - cy) * f, g, g, courtyards=False, own=own)
                               for f in [k / 20 for k in range(1, 21)]):
                        continue
                    B.track(cx, cy, vx, vy, "GND", 0.25)
                    B.via(vx, vy, "GND", 0.45, 0.2)
                    done = True
                    break
                if done:
                    break
            n += done
            if not done:
                print("still no GND via for", fp.GetReference(), pad.GetNumber())
    print("extra GND vias", n)


def usb_pair_v2(b):
    """USB D+ / D- from the ESD (U4) to the 27 R series resistors (R5 / R6) as one coupled pair on F.Cu, over the
    solid In1 GND plane (review 11-30: the router had run them apart, 2 mm different, over In2 with two gaps under
    them). As build_pcb.usb_pair (v1), for v2's ends: a grid search (0.2 mm, 45-degree moves, turns cost extra) for
    the pair's centre line, clear of every F.Cu pad, hole, via and keep-out; the two 0.3 tracks 0.25 either side of
    it; at each end a via per line 0.4 back and 0.4 out, and a drawn B.Cu stub from it to the pad. The lines are
    then evened up with a small wiggle on the short one (USB_SKEW_MAX)."""
    import heapq
    import time
    t0 = time.time()
    G, W, GAP = 0.2, B.USB_W, B.USB_GAP
    H = (W + GAP) / 2
    R_ = H + W / 2 + 0.2 + 0.15
    BX0, BY0 = B.BX0, B.BY0
    nx, ny = int((B.BX1 - BX0) / G) + 1, int((B.BY1 - BY0) / G) + 1
    blocked = bytearray(nx * ny)

    def mark(x0, x1, y0, y1, r=None):
        m_ = R_ + (r or 0.0)                    # (v1's loop bounds left out r: cells up to r short of a via missed)
        for i in range(max(0, int((x0 - m_ - BX0) / G)), min(nx, int((x1 + m_ - BX0) / G) + 2)):
            x = BX0 + i * G
            for j in range(max(0, int((y0 - m_ - BY0) / G)), min(ny, int((y1 + m_ - BY0) / G) + 2)):
                y = BY0 + j * G
                if r is None:
                    if x0 - R_ <= x <= x1 + R_ and y0 - R_ <= y <= y1 + R_:
                        blocked[i * ny + j] = 1
                elif math.hypot(x - (x0 + x1) / 2, y - (y0 + y1) / 2) <= r + R_:
                    blocked[i * ny + j] = 1
    OX, OY = B.OX, B.OY
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            npth = pad.GetAttribute() == P.PAD_ATTRIB_NPTH
            if npth or pad.IsOnLayer(P.F_Cu):
                bb, g = pad.GetBoundingBox(), 0.1 if npth else 0.0
                mark(P.ToMM(bb.GetLeft()) - OX - g, P.ToMM(bb.GetRight()) - OX + g,
                     OY - P.ToMM(bb.GetBottom()) - g, OY - P.ToMM(bb.GetTop()) + g)
    for vx, vy, vr in B.FANOUT_VIAS:            # + 0.1: the via stays out of the pair's via keep-out too
        mark(vx, vx, vy, vy, vr + 0.1)
    for z in b.Zones():        # the LED windows' and other rule areas (KEEP_RECTS are bottom-side placement boxes)
        if z.GetIsRuleArea() and z.GetDoNotAllowTracks() and z.IsOnLayer(P.F_Cu):
            bb = z.GetBoundingBox()
            mark(P.ToMM(bb.GetLeft()) - OX, P.ToMM(bb.GetRight()) - OX, OY - P.ToMM(bb.GetBottom()), OY - P.ToMM(bb.GetTop()))
    for tr in b.GetTracks():
        if tr.GetClass() != "PCB_VIA" and tr.GetLayer() == P.F_Cu:
            (sx, sy), (ex, ey), w = P.ToMM(tr.GetStart()), P.ToMM(tr.GetEnd()), P.ToMM(tr.GetWidth()) / 2
            mark(min(sx, ex) - OX - w, max(sx, ex) - OX + w, OY - max(sy, ey) - w, OY - min(sy, ey) + w)
    for i in range(nx):
        for j in range(ny):
            if not blocked[i * ny + j] and not B.free_edge(BX0 + i * G, BY0 + j * G, R_ + 0.2):
                blocked[i * ny + j] = 1
    segs_ = [(P.ToMM(t.GetStart())[0] - OX, OY - P.ToMM(t.GetStart())[1], P.ToMM(t.GetEnd())[0] - OX,
              OY - P.ToMM(t.GetEnd())[1], P.ToMM(t.GetWidth()) / 2, t.GetNetname(), t.GetLayer())
             for t in b.GetTracks() if t.GetClass() != "PCB_VIA"]
    pads_ = []
    for fp in b.GetFootprints():
        for q in fp.Pads():
            bb = q.GetBoundingBox()
            pads_.append((P.ToMM(bb.GetLeft()) - OX, P.ToMM(bb.GetRight()) - OX, OY - P.ToMM(bb.GetBottom()),
                          OY - P.ToMM(bb.GetTop()), q.GetNetname(), q.IsOnLayer(P.F_Cu), q.IsOnLayer(P.B_Cu)))
    zones_ = []
    for z in b.Zones():
        if not z.GetIsRuleArea():
            bb = z.GetBoundingBox()
            zones_.append((P.ToMM(bb.GetLeft()) - OX, P.ToMM(bb.GetRight()) - OX, OY - P.ToMM(bb.GetBottom()),
                           OY - P.ToMM(bb.GetTop()), z.GetNetname(), z.GetLayer()))
    vnets = [(x, y, r, n) for n, vs in B.VIA_NETS.items() for x, y, r in vs]

    def segd(px, py, x0, y0, x1, y1):
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy
        u = 0 if L2 == 0 else max(0, min(1, ((px - x0) * dx + (py - y0) * dy) / L2))
        return math.hypot(px - x0 - u * dx, py - y0 - u * dy)

    def boxd(px, py, x0, x1, y0, y1):
        return math.hypot(max(x0 - px, 0, px - x1), max(y0 - py, 0, py - y1))

    def clear(x, y, r, netname, layers):   # a disc of radius r on these layers clear of other nets' copper (0.13)
        c = r + 0.13
        if any(n != netname and math.hypot(x - vx, y - vy) < vr + c for vx, vy, vr, n in vnets):
            return False
        if any(n != netname and l in layers and segd(x, y, x0, y0, x1, y1) < w + c
               for x0, y0, x1, y1, w, n, l in segs_):
            return False
        if any(n != netname and ((f and P.F_Cu in layers) or (bk and P.B_Cu in layers)) and boxd(x, y, x0, x1, y0, y1) < c
               for x0, x1, y0, y1, n, f, bk in pads_):
            return False
        if any(n != netname and l in layers and boxd(x, y, x0, x1, y0, y1) < c
               for x0, x1, y0, y1, n, l in zones_):
            return False
        return B.free_edge(x, y, r + 0.3)

    ALL = (P.F_Cu, P.In1_Cu, P.In2_Cu, P.B_Cu)

    def via_ok(x, y, netname):
        return clear(x, y, 0.225, netname, ALL)

    def stub_ok(v, pad, netname):
        n = max(2, int(math.dist(v, pad) / 0.05))
        return all(clear(v[0] + (pad[0] - v[0]) * k / n, v[1] + (pad[1] - v[1]) * k / n, 0.1, netname, (P.B_Cu,))
                   for k in range(n + 1))

    # the ends: pad pairs (D+, D-) and the direction the pair leaves each end along
    pa = {n: B.padpos("U4", k) for n, k in (("USB_DP_C", 1), ("USB_DM_C", 3))}     # the ESD's inner pins
    pb = {n: B.padpos(r, 1) for n, r in (("USB_DP_C", "R5"), ("USB_DM_C", "R6"))}
    da = (-1, 0) if pa["USB_DP_C"][0] > pb["USB_DP_C"][0] else (1, 0)    # out of the ESD toward the resistors
    if abs(pb["USB_DP_C"][1] - pb["USB_DM_C"][1]) > abs(pb["USB_DP_C"][0] - pb["USB_DM_C"][0]):
        # the resistors' pads stacked in y (12-01, chip behind the encoder): the pair comes in along x
        db = (-1, 0) if pb["USB_DP_C"][0] < pa["USB_DP_C"][0] else (1, 0)
    else:
        db = (0, -1) if pb["USB_DP_C"][1] < pa["USB_DP_C"][1] else (0, 1)    # into the resistors
    ca = ((pa["USB_DP_C"][0] + pa["USB_DM_C"][0]) / 2 + da[0] * 2.0, (pa["USB_DP_C"][1] + pa["USB_DM_C"][1]) / 2)
    cb = ((pb["USB_DP_C"][0] + pb["USB_DM_C"][0]) / 2 - db[0] * 2.0, (pb["USB_DP_C"][1] + pb["USB_DM_C"][1]) / 2 - db[1] * 2.0)
    D8 = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

    def cell(x, y):
        return int(round((x - BX0) / G)), int(round((y - BY0) / G))

    def open_line(i, j, d, k):
        return all(0 <= i + d[0] * m < nx and 0 <= j + d[1] * m < ny and not blocked[(i + d[0] * m) * ny + j + d[1] * m]
                   for m in range(k + 1))

    def end_cell(c, d, ahead, pads, run):
        """nearest cell to c for the pair's end: the straight run (direction run, into the search) open, a via per
        line (ahead along the path direction d, 0.4 out) clear, and a clear B.Cu stub from each via to its pad"""
        n_ = (-d[1], d[0])
        sdp = 1 if ((pads["USB_DP_C"][0] - pads["USB_DM_C"][0]) * n_[0]
                    + (pads["USB_DP_C"][1] - pads["USB_DM_C"][1]) * n_[1]) > 0 else -1
        ci, cj = cell(*c)
        for rad in range(0, 25):
            for i in range(ci - rad, ci + rad + 1):
                for j in range(cj - rad, cj + rad + 1):
                    if max(abs(i - ci), abs(j - cj)) != rad or not (0 <= i < nx and 0 <= j < ny):
                        continue
                    if not open_line(i, j, run, 5):
                        continue
                    X, Y = BX0 + i * G, BY0 + j * G
                    ok_ = True
                    for netname, s_ in (("USB_DP_C", sdp), ("USB_DM_C", -sdp)):
                        v = (X + d[0] * ahead + n_[0] * s_ * (H + 0.4), Y + d[1] * ahead + n_[1] * s_ * (H + 0.4))
                        if not (via_ok(*v, netname) and stub_ok(v, pads[netname], netname)):
                            ok_ = False
                            break
                    if ok_:
                        return i, j
        raise RuntimeError(("no room for the USB pair end near", c))
    si0, sj0 = end_cell(ca, da, -0.4, pa, da)
    ei0, ej0 = end_cell(cb, db, 0.4, pb, (-db[0], -db[1]))
    si, sj = si0 + da[0] * 5, sj0 + da[1] * 5
    ei, ej = ei0 - db[0] * 5, ej0 - db[1] * 5
    d0, d1 = D8.index(da), D8.index(db)
    print(f"USB pair: ends {time.time() - t0:.0f} s", (si0, sj0), (ei0, ej0), flush=True)
    TURN = {0: 0.0, 1: 0.8, 2: 4.0}

    def hfun(i, j):
        dx, dy = abs(i - ei), abs(j - ej)
        return G * (max(dx, dy) + 0.4142 * min(dx, dy))
    # the two straight end runs are not part of the search (stepping back onto one looped the parent chain)
    runs = {(si0 + da[0] * m, sj0 + da[1] * m) for m in range(5)} | {(ei0 - db[0] * m, ej0 - db[1] * m)
                                                                      for m in range(5)}
    heap = [(hfun(si, sj), 0.0, si, sj, d0)]
    best, parent = {(si, sj, d0): 0.0}, {(si, sj, d0): (si0, sj0, d0)}
    parent[(si0, sj0, d0)] = None
    goal = None
    while heap:
        _, g, i, j, d = heapq.heappop(heap)
        if (i, j, d) == (ei, ej, d1):
            goal = (ei0, ej0, d1)
            parent[goal] = (i, j, d)
            break
        if g > best.get((i, j, d), 1e9):
            continue
        for t in (-2, -1, 0, 1, 2):
            nd = (d + t) % 8
            dx, dy = D8[nd]
            ni, nj = i + dx, j + dy
            if not (0 <= ni < nx and 0 <= nj < ny) or blocked[ni * ny + nj] or (ni, nj) in runs:
                continue
            if dx and dy and (blocked[(i + dx) * ny + j] or blocked[i * ny + j + dy]):
                continue
            g2 = g + G * (1.4142 if dx and dy else 1.0) + TURN[abs(t)]
            if g2 < best.get((ni, nj, nd), 1e9) and (ni, nj, nd) != (si, sj, d0):
                best[(ni, nj, nd)] = g2
                parent[(ni, nj, nd)] = (i, j, d)
                heapq.heappush(heap, (g2 + hfun(ni, nj), g2, ni, nj, nd))
    assert goal, "no room for the USB pair"
    print(f"USB pair: path found {time.time() - t0:.0f} s", flush=True)
    path = [goal]
    while parent[path[-1]] is not None:
        path.append(parent[path[-1]])
    path.reverse()
    pts = [(BX0 + i * G, BY0 + j * G) for i, j, _ in path]
    verts = [pts[0]] + [pts[k] for k in range(1, len(pts) - 1) if path[k][2] != path[k + 1][2]] + [pts[-1]]
    dirs = []
    for a, c in zip(verts, verts[1:]):
        L_ = math.hypot(c[0] - a[0], c[1] - a[1])
        dirs.append(((c[0] - a[0]) / L_, (c[1] - a[1]) / L_))
    nrm = [(-dy, dx) for dx, dy in dirs]        # left of the direction of travel (ESD -> resistors)
    # which line goes on the left: D+ if its pads are on the left at both ends (checked: no crossing needed)
    side_dp = 1 if ((pa["USB_DP_C"][0] - pa["USB_DM_C"][0]) * nrm[0][0]
                    + (pa["USB_DP_C"][1] - pa["USB_DM_C"][1]) * nrm[0][1]) > 0 else -1
    side_dp_b = 1 if ((pb["USB_DP_C"][0] - pb["USB_DM_C"][0]) * nrm[-1][0]
                      + (pb["USB_DP_C"][1] - pb["USB_DM_C"][1]) * nrm[-1][1]) > 0 else -1
    assert side_dp == side_dp_b, "the USB pair would have to cross"
    lines = {}
    for netname, side in (("USB_DP_C", side_dp), ("USB_DM_C", -side_dp)):
        o = side * H
        line = [(verts[0][0] + nrm[0][0] * o, verts[0][1] + nrm[0][1] * o)]
        for k in range(1, len(verts) - 1):
            n0, n1 = nrm[k - 1], nrm[k]
            f = o / (1 + n0[0] * n1[0] + n0[1] * n1[1])
            line.append((verts[k][0] + (n0[0] + n1[0]) * f, verts[k][1] + (n0[1] + n1[1]) * f))
        line.append((verts[-1][0] + nrm[-1][0] * o, verts[-1][1] + nrm[-1][1] * o))
        (dax, day), (nax, nay) = dirs[0], nrm[0]
        (dbx, dby), (nbx, nby) = dirs[-1], nrm[-1]
        va = (line[0][0] + nax * side * 0.4 - dax * 0.4, line[0][1] + nay * side * 0.4 - day * 0.4)
        vb = (line[-1][0] + nbx * side * 0.4 + dbx * 0.4, line[-1][1] + nby * side * 0.4 + dby * 0.4)
        lines[netname] = (va, line, vb, side)

    def plen(ps):
        return sum(math.dist(a, c) for a, c in zip(ps, ps[1:]))
    total = {n: plen([pa[n], va] + line + [vb, pb[n]]) for n, (va, line, vb, _) in lines.items()}
    # even up: a wiggle on the short line's first straight piece long enough (bumps of 0.3 out over 0.6 along)
    short = min(total, key=total.get)
    skew = abs(total["USB_DP_C"] - total["USB_DM_C"])
    va, line, vb, side = lines[short]
    if skew > float(os.environ.get("USB_SKEW_MAX", "0.15")):
        # a bump: out by h and back over 0.6 (two 45-degree legs and a flat top) adds 2 h (sqrt 2 - 1) ... use a
        # trapezoid out of the pair (away from the other line): legs 45 degrees, height h, adds 2 h (sqrt2 - 1)
        h = min(0.45, skew / (2 * (math.sqrt(2) - 1)))
        need = skew
        k = max(range(len(line) - 1), key=lambda q: math.dist(line[q], line[q + 1]))
        a, c = line[k], line[k + 1]
        Lk = math.dist(a, c)
        ux_, uy_ = (c[0] - a[0]) / Lk, (c[1] - a[1]) / Lk
        nx_, ny_ = -uy_ * side, ux_ * side          # outward, away from the partner line
        bumps, m = [], 0.0
        start = Lk / 2 - 2.0
        while need > 1e-3:
            hh = min(h, need / (2 * (math.sqrt(2) - 1)))
            p0 = start + m
            bumps += [(a[0] + ux_ * p0, a[1] + uy_ * p0),
                      (a[0] + ux_ * (p0 + hh) + nx_ * hh, a[1] + uy_ * (p0 + hh) + ny_ * hh),
                      (a[0] + ux_ * (p0 + hh + 0.3) + nx_ * hh, a[1] + uy_ * (p0 + hh + 0.3) + ny_ * hh),
                      (a[0] + ux_ * (p0 + 2 * hh + 0.3), a[1] + uy_ * (p0 + 2 * hh + 0.3))]
            need -= 2 * hh * (math.sqrt(2) - 1)
            m += 2 * hh + 0.3 + 0.4
        assert start > 0.5 and start + m < Lk - 0.5, ("no straight piece long enough to even up the USB pair", Lk)
        line = line[:k + 1] + bumps + line[k + 1:]
        lines[short] = (va, line, vb, side)
        total[short] = plen([pa[short], va] + line + [vb, pb[short]])
    for netname, (va, line, vb, side) in lines.items():
        for a, c in zip([va] + line, line + [vb]):
            B.track(*a, *c, netname, W, P.F_Cu)
        B.via(*va, netname)
        B.via(*vb, netname)
        B.track(*va, *pa[netname], netname, 0.2)
        B.track(*vb, *pb[netname], netname, 0.2)
    # no other via near the pair: its In1 antipad would cut the plane under it (as v1)
    Wk = 0.8         # as v1: a via just outside keeps its In1 antipad off the tracks
    for (a, c), (dx, dy), (nx_, ny_) in zip(zip(verts, verts[1:]), dirs, nrm):
        B.via_keepout([(a[0] + nx_ * Wk, a[1] + ny_ * Wk), (c[0] + nx_ * Wk, c[1] + ny_ * Wk),
                       (c[0] - nx_ * Wk, c[1] - ny_ * Wk), (a[0] - nx_ * Wk, a[1] - ny_ * Wk)])
    R8 = Wk / math.cos(math.pi / 8)
    for vx_, vy_ in verts[1:-1]:
        B.via_keepout([(vx_ + R8 * math.cos(math.pi / 8 + k * math.pi / 4),
                        vy_ + R8 * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8)])
    print(f"USB pair: centre {plen(verts):.1f} mm, {len(verts) - 2} bends; D+ {total['USB_DP_C']:.2f} mm, "
          f"D- {total['USB_DM_C']:.2f} mm (ESD pad to resistor pad)")


def track_clear(path, netname, skip_from=None, w=0.2, extra=()):
    """True when a track along path (flat-frame points) keeps 0.13 mm from every pad on B.Cu (other nets), every
    escape via (other than one at skip_from) and the keep-out boxes."""
    half = w / 2 + 0.13
    pts = []
    for (x0, y0), (x1, y1) in zip(path, path[1:]):
        n = max(2, int(math.hypot(x1 - x0, y1 - y0) / 0.05))
        pts += [(x0 + (x1 - x0) * t / n, y0 + (y1 - y0) * t / n) for t in range(n + 1)]
    for vx, vy, vr in B.FANOUT_VIAS:
        if skip_from and math.hypot(vx - skip_from[0], vy - skip_from[1]) < 0.01:
            continue
        if any(math.hypot(x - vx, y - vy) < vr + half for x, y in pts):
            return False
    for x0, x1, y0, y1 in list(B.KEEP_RECTS) + list(extra):
        if skip_from and x0 < skip_from[0] < x1 and y0 < skip_from[1] < y1:
            continue        # a parts-only box (an LED's courtyard) the via already sits in: copper may pass
        if any(x0 - half < x < x1 + half and y0 - half < y < y1 + half for x, y in pts):
            return False
    for f in B.board.GetFootprints():
        for q in f.Pads():
            if q.GetNetname() == netname or not (q.IsOnLayer(P.B_Cu)):
                continue
            bb = q.GetBoundingBox()
            x0, x1 = P.ToMM(bb.GetLeft()) - B.OX, P.ToMM(bb.GetRight()) - B.OX
            y0, y1 = B.OY - P.ToMM(bb.GetBottom()), B.OY - P.ToMM(bb.GetTop())
            if any(x0 - half < x < x1 + half and y0 - half < y < y1 + half for x, y in pts):
                return False
    return True


def drop_slivers(b, max_area=2.0):
    """Outer / In2 GND pour pieces under max_area mm2 holding no GND via or plated GND hole (island_vias found no
    room in them): a no-fill rule area over each, on its own layer, so the pour leaves them out."""
    gnd = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    gnd_pads = [p for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetname() == "GND"]
    n = 0
    for z in list(b.Zones()):
        if z.GetIsRuleArea() or z.GetNetname() != "GND":
            continue
        for layer in (P.F_Cu, P.B_Cu, P.In2_Cu):
            if not z.IsOnLayer(layer):
                continue
            polys = z.GetFilledPolysList(layer)
            for i in range(polys.OutlineCount()):
                one = P.SHAPE_POLY_SET()
                one.AddOutline(polys.Outline(i))
                if one.Area() / 1e12 > max_area or any(one.Contains(q) for q in gnd):
                    continue
                # a piece touching any GND pad (an LED's, a cap's: joined to the plane through it) stays
                bbp = polys.Outline(i).BBox()
                if any(q.IsOnLayer(layer) and q.GetBoundingBox().Intersects(bbp) for q in gnd_pads):
                    continue
                bb = polys.Outline(i).BBox()
                ra = P.ZONE(b)
                ra.SetIsRuleArea(True)
                ra.SetDoNotAllowZoneFills(True)
                ra.SetDoNotAllowTracks(False)
                ra.SetDoNotAllowVias(False)
                ra.SetDoNotAllowPads(False)
                ra.SetDoNotAllowFootprints(False)
                ra.SetLayer(layer)
                o = ra.Outline()
                o.NewOutline()
                m = P.FromMM(0.05)
                for x, y in ((bb.GetLeft() - m, bb.GetTop() - m), (bb.GetRight() + m, bb.GetTop() - m),
                             (bb.GetRight() + m, bb.GetBottom() + m), (bb.GetLeft() - m, bb.GetBottom() + m)):
                    o.Append(x, y)
                b.Add(ra)
                n += 1
    print("slivers dropped", n)
    return n


def silk(b):
    """Values and LCSC fields hidden, small references (none on passives), moved clear of copper / each other."""
    for fp in b.GetFootprints():
        fp.Value().SetVisible(False)
        for f in fp.GetFields():
            if f.GetName() == "LCSC":
                f.SetVisible(False)
        r = fp.GetReference()
        fp.Reference().SetVisible(r[0] not in "CRH")
        fp.Reference().SetTextSize(P.VECTOR2I_MM(0.8, 0.8))
        fp.Reference().SetTextThickness(P.FromMM(0.12))
    j2 = b.FindFootprintByReference("J2")
    if j2 and j2.GetValue() == "WIRES":            # the wire block: a short name by every pad, both sides
        j2.Reference().SetVisible(False)
        short = {"+3V3_LCD": "VCC", "+3V3": "3V3", "+5V": "5V", "LCD_SCK": "SCL", "LCD_MOSI": "SDA", "LCD_RST": "RES",
                 "LCD_DC": "DC", "LCD_CS": "CS", "LCD_BL": "BLK", "LCD_MISO": "FSO", "MIC_SW": "MIC",
                 "STAT_LED_A": "LED", "I2C_SDA": "SDA", "I2C_SCL": "SCL"}
        ys = [B.OY - P.ToMM(q.GetPosition().y) for q in j2.Pads()]
        for q in j2.Pads():
            n = int(q.GetNumber())
            x, y = P.ToMM(q.GetPosition().x) - B.OX, B.OY - P.ToMM(q.GetPosition().y)
            name = str(q.GetNetname())
            name = short.get(name, name)
            if n == 12:
                name = "FCS"
            for layer in (P.F_SilkS, P.B_SilkS):
                # front: in front of the row; back: behind it, by the edge (U7, R12, R13 sit in front on the back)
                ty = y - 1.95 if layer == P.F_SilkS else y + 1.65
                tx = P.PCB_TEXT(b)
                tx.SetText(name)
                tx.SetPosition(P.VECTOR2I(P.FromMM(x + B.OX), P.FromMM(B.OY - ty)))
                tx.SetLayer(layer)
                tx.SetTextSize(P.VECTOR2I_MM(0.8, 0.7))
                tx.SetTextThickness(P.FromMM(0.15))
                tx.SetMirrored(layer == P.B_SilkS)
                b.Add(tx)
    B.place_refs(b)


def write_board_json():
    comps = []
    for ref, d in B.PARTS.items():
        fp = d["fp"]
        bb = fp.GetBoundingBox(False)
        x0, x1 = P.ToMM(bb.GetLeft()) - B.OX, P.ToMM(bb.GetRight()) - B.OX
        y0, y1 = B.OY - P.ToMM(bb.GetBottom()), B.OY - P.ToMM(bb.GetTop())
        comps.append({"ref": ref, "value": d["value"], "box": [x0, x1, y0, y1], "bottom": fp.IsFlipped()})
    info = {"outline": B.OUTLINE_PTS, "holes": B.HOLES, "thickness": 1.6, "parts": comps}
    (OUT / "board.json").write_text(json.dumps(info, indent=1))


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "place"
    pcbpath = OUT / "keypad.kicad_pcb"
    if step == "place":
        board = build()
        B.zone(P.In1_Cu, "GND")
        P.SaveBoard(str(pcbpath), board)
        # the router keeps only its 0.13 mm track clearance from the edge: hand it an outline shrunk by 0.35 mm, then
        # put the real one back (as build_pcb)
        sp = P.SHAPE_POLY_SET()
        sp.NewOutline()
        for x, y in B.OUTLINE_PTS:
            sp.Append(P.FromMM(x), P.FromMM(y))
        sp.Deflate(P.FromMM(0.35), P.CORNER_STRATEGY_ROUND_ALL_CORNERS, P.FromMM(0.01))
        ch = sp.Outline(0)
        real = list(B.OUTLINE_PTS)
        B.edges([(P.ToMM(ch.CPoint(i).x), P.ToMM(ch.CPoint(i).y)) for i in range(ch.PointCount())])
        ok = P.ExportSpecctraDSN(board, str(OUT / "keypad.dsn"))
        B.edges(real)
        P.SaveBoard(str(pcbpath), board)
        write_board_json()
        B.write_project(pcbpath)
        B.drc(pcbpath)
        print("saved", pcbpath, "dsn", ok, "parts", len(B.PARTS))
    elif step == "finish":
        board = P.LoadBoard(str(pcbpath))
        B.board = board
        B.rules(board)
        for n in board.GetNetInfo().NetsByName().values():
            B.nets[str(n.GetNetname())] = n
        ses = OUT / "keypad.ses"            # missing when the last stage was stopped: the locked stages are the result
        print("ses import", P.ImportSpecctraSES(board, str(ses)) if ses.exists() else "skipped")
        outline(add_edges=False)             # OUTLINE_PTS for the pours (the edges are on the board already)
        B.stitch(board)
        silk(board)
        for layer in (P.F_Cu, P.B_Cu, P.In2_Cu):
            B.zone(layer, "GND")
        P.ZONE_FILLER(board).Fill(board.Zones())
        for _ in range(3):
            if not B.island_vias(board):
                break
            P.ZONE_FILLER(board).Fill(board.Zones())
        if drop_slivers(board):          # GND slivers too small for a via of their own: no pour there
            P.ZONE_FILLER(board).Fill(board.Zones())
        P.SaveBoard(str(pcbpath), board)
        B.write_project(pcbpath)
        B.drc(pcbpath)
        board = B.clean_dangling(board, pcbpath)
        print("tracks", len(board.GetTracks()))
    elif step == "join":                     # after finish: a chip pin the router left apart from its same-net
        # neighbour (12-01: U1 44 / 45, both +3V3; the router took 44's escape via, 45's via was then cleaned away as
        # dangling): join the two escape stubs just past the pads' toes, drop the dangling rest, DRC again
        board = P.LoadBoard(str(pcbpath))
        B.board = board
        u1 = board.FindFootprintByReference("U1")
        pads = {q.GetNumber(): q for q in u1.Pads()}
        joined = 0
        for k in range(1, 60):
            a_, b_ = pads.get(str(k)), pads.get(str(k + 1))
            if not (a_ and b_) or a_.GetNetname() != b_.GetNetname() or a_.GetNetname() in ("GND", ""):
                continue
            fars = []                         # every B.Cu track leaving each pad: its far end (a pad can have two,
            for q in (a_, b_):                # the escape stub out and a track in toward the chip's middle)
                pc = q.GetPosition()
                fars.append([t.GetEnd() if t.GetStart() == pc else t.GetStart() for t in board.GetTracks()
                             if t.GetClass() == "PCB_TRACK" and t.GetLayer() == P.B_Cu
                             and t.GetNetname() == q.GetNetname() and (t.GetStart() == pc or t.GetEnd() == pc)
                             and not q.GetBoundingBox().Contains(t.GetEnd() if t.GetStart() == pc else t.GetStart())])
            pairs = sorted(((math.dist((e0.x, e0.y), (e1.x, e1.y)), e0, e1) for e0 in fars[0] for e1 in fars[1]),
                           key=lambda t_: t_[0])
            ends = [pairs[0][1], pairs[0][2]] if pairs else []
            if len(ends) == 2 and pairs[0][0] < P.FromMM(0.5):
                if os.environ.get("JOIN_ALL") or (k, k + 1) == (44, 45):
                    tr = P.PCB_TRACK(board)
                    tr.SetStart(ends[0])
                    tr.SetEnd(ends[1])
                    tr.SetWidth(P.FromMM(0.15))
                    tr.SetLayer(P.B_Cu)
                    tr.SetNet(a_.GetNet())
                    board.Add(tr)
                    joined += 1
                    print("joined U1", k, k + 1, a_.GetNetname())
        P.ZONE_FILLER(board).Fill(board.Zones())
        P.SaveBoard(str(pcbpath), board)
        B.drc(pcbpath)
        board = B.clean_dangling(board, pcbpath)
        print("joined", joined, "tracks", len(board.GetTracks()))
    elif step == "export":                   # JLC files: pcb/v2/out/jlc/ (gerbers zip, BOM, CPL), as build_pcb
        B.export(pcbpath)
