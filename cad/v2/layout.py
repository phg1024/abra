"""Agent keypad v2: every position and size in one place (user's requirements: docs/v2-requirements.md). The enclosure
(cad/v2/build.py) and the PCB (pcb/v2/) both read these, so they cannot drift apart.

Frame ("flat"): the key deck untilted, x right, y away from the user, z up, the deck's top surface at z = DECK_TOP; the
enclosure tilts it by TILT_DEG about x and lifts it so the front of the deck sits FRONT_H above the desk. Units mm.
Numbers marked (typ.) are datasheet / typical until the part is in hand and measured.
"""
import math

PITCH = 19.05
NCOLS, NROWS = 5, 4
DECK_TOP = 3.0                 # the deck (cover top) surface; the switch plate is 1.5 mm under it round each switch
PLATE_T = 1.5                  # MX clips need a 1.5 mm plate
TILT_DEG = 6.0
FRONT_H = 14.0                 # deck front edge above the desk

# keys: rows top (r = 0, toward the screen) to bottom; columns left to right; the knob takes the bottom-right 2 x 2
# (user, 2026-12-01: in the top-right corner the keys in front of it were in the way of the hand turning it, as on v1)
WIDE = {(3, 0): 2}             # 说话 (talk) is 2u: bottom row, columns 0-1
SKIP = {(3, 1), (2, 3), (2, 4), (3, 3), (3, 4)}
LABELS = {(0, 0): "1", (0, 1): "2", (0, 2): "3", (0, 3): "4", (0, 4): "Esc",      # numbers 1-4 / 5-8 a row each,
          (1, 0): "5", (1, 1): "6", (1, 2): "7", (1, 3): "8", (1, 4): "打断",      # Esc / 打断 at the ends (user, 12-01)
          (2, 0): "批准", (2, 1): "拒绝", (2, 2): "下一个",
          (3, 0): "说话", (3, 2): "回车"}      # 说话 / 回车 swapped (user, 2026-12-01)


def col_x(c):
    return (c - (NCOLS - 1) / 2) * PITCH


def row_y(r):
    return ((NROWS - 1) / 2 - r) * PITCH


def keys():
    """(row, col, x, y, units) of every key, reading order"""
    out = []
    for r in range(NROWS):
        for c in range(NCOLS):
            if (r, c) in SKIP:
                continue
            u = WIDE.get((r, c), 1)
            out.append((r, c, col_x(c) + (u - 1) * PITCH / 2, row_y(r), u))
    return out


STAB_DX = 11.95                # 2u stabilizer centres either side of the switch (Cherry spec)

# knob: a bought 30 mm aluminium knob (user) on an EC11 encoder soldered to the main board
KNOB_D, KNOB_H = 30.0, 17.0    # (typ.) measure the bought knob
KNOB_GAP = 2.2                 # knob skirt above the deck: clears the EC11 body (6.5 on the board = 1.5 above the deck)
EC11_BODY = (12.4, 13.2, 6.5)  # (typ.) body on the board, its bushing through the deck

# keycaps (v1's relegendable clear caps): footprint 18.2, top 13.2, 7.6 tall, sitting 0.5 above the switch top
CAP_LO, CAP_TOP_Z = 18.2, DECK_TOP + 6.6 + 0.5 + 7.6
KEY_BLOCK = (NCOLS * PITCH, NROWS * PITCH)

# screen (12-03): the 2.4" HS24S010B module (LCSC C5329587, ST7789V2), wired to the main board's pad row by hand, no
# carrier. Numbers from its drawing (datasheet p. 6, 2019-07-20 #A0): board 72.26 x 43.00 x 1.2, glass 60.39 x 42.7
# (<= 2.5 on the board) starting 6.1 from the header end, lit area 48.96 x 36.72 starting 9.03 from the header end,
# holes 3.00 in from the edges (66.26 x 37.00 apart), CN1 pin row 2.0 from the header end. Turned so the header is on
# the RIGHT; the lit area centred across the case. Glass front against the deck's underside.
SCREEN = __import__("os").environ.get("SCREEN", "24")   # "35": v1's 3.5" module instead (user, 12-25)
S35 = SCREEN == "35"
S20 = SCREEN == "20"           # "20": the 2.0" ST7789V module from the air-quality box (user, 12-25)
S28 = SCREEN == "28"           # "28": HS HS28B02A 2.8" (LCSC C18198244), the HS24S010B's bigger sibling (user, 12-26)
STRIP = S35 or S28             # the module fills the width: side parts in a strip behind the window
if not (S35 or S20):
    SCR_PART = "HS24S010B"
    SCR_PCB = (72.26, 43.00)
    SCR_PCB_T = 1.2
    SCR_GLASS = (60.39, 42.7)
    SCR_LIT = (48.96, 36.72)
    SCR_DEPTH = SCR_PCB_T + 2.5    # glass front to the module board's back
    SCR_LIT_FROM_HDR, SCR_GLASS_FROM_HDR, SCR_HDR_IN = 9.03, 6.1, 2.0
else:
    # v1's module (user, 12-25: take v1 apart and build v2 with its screen): Hosyond 3.5" 320 x 480 ST7796S, capacitive
    # touch (not used), 14-pin header on a short edge, SD slot on the back. Measured 2026-11-23 (docs/screen-dimensions.md,
    # tape, about +-1): board 98 x 55, holes 92 x 49.5 (dia. 4, M3), glass 84 x 54.5 centred left-right, lit area 72 x 48 with
    # 3 / 8 to the glass's left / right edge (header on the right: its centre 2.5 left of the board's), glass front to
    # board back 6. The user's back photo (seller's, 11-30): header pins 1 VCC 2 GND 3 CS 4 RST 5 DC 6 MOSI 7 SCK 8 LED
    # 9 MISO 10-13 touch 14 SD_CS, centred along the short edge, pin 1 at the bottom of the picture (toward the keys);
    # micro-SD slot (1.75 tall, measured) near the bottom edge left of centre, a 14-pin FPC socket (same signals) at the
    # top left, the touch controller's flex at the top right (front view, header on the right). Not measured: board
    # thickness (1.6 typ.; only the 6 total sets the stack), pin row 1.4 in from the edge (photo), header plastic 2.5
    # under the board with the pins cut 3 mm below it (as v1). Lit area centred front-back, as v1's case had it.
    SCR_PART = "Hosyond 3.5in ST7796S (v1)"
    SCR_PCB = (98.0, 55.0)
    SCR_PCB_T = 1.6
    SCR_GLASS = (84.0, 54.5)
    SCR_LIT = (72.0, 48.0)
    SCR_DEPTH = 6.0
    SCR_LIT_FROM_HDR, SCR_GLASS_FROM_HDR, SCR_HDR_IN = 8.5 + 7.0, 7.0, 1.4   # the tape readings were 1-2 short
    # (6 + 84 + 6 = 96 of 98, 3 + 72 + 8 = 83 of 84): split evenly, so the board centre lands 2.5 right of the lit
    # centre, as measured and as v1's case had it
    SCR_HDR_PINS, SCR_HDR_PLASTIC, SCR_HDR_STUB = 14, 2.5, 3.0
    # back parts, from the photo scaled to the 98 x 55 board (typ.): (x0, x1, y0, y1) from the board centre in the front
    # view (y toward the back), height under the board
    SCR_BACK_PARTS = {'sd': ((-11.0, 6.5, -26.8, -9.3), 1.75), 'fpc': ((-44.0, -35.8, -6.8, 10.0), 2.0),
                      'touch': ((-1.5, 35.5, 9.2, 21.5), 2.0), 'parts': ((-27.0, 35.0, -22.0, 9.2), 1.6)}
if S20:
    # AITRIP 2.0" 240 x 320 ST7789V, module XYTFT-2.0'-SLCM VER1.0 (the air-quality box's v3 screen). Measured by the
    # user 2026-12-05 (air_quality/cad/build.py TFTS["200"]): board 62 x 37 x 1.0, glass 2.0 above the board face, tallest
    # back part 2.0, holes 2.75 at 58.4 x 28.4 (checked on a 1:1 template), glass to the board edge: header end 7.0-7.5,
    # FPC end 6.5-7.0, long edges 1.0-1.25 -> glass 48.0 x 34.75. From the photo (+-0.5): active area 40.8 x 30.6 (the
    # panel's typical), its centre 1.7 from the glass centre toward the header; 8 header holes (empty) 2.8 in from the
    # short edge, pin 1 GND ... 8 BL (the same order as the HS24S010B), header centre 0.3 off the board centre toward pin 1.
    # Turned header-right like the others, which puts pin 1 at the back and the panel's FPC fold on the left.
    SCR_PART = "AITRIP 2.0in ST7789V (XYTFT-2.0)"
    SCR_PCB = (62.0, 37.0)
    SCR_PCB_T = 1.0
    SCR_GLASS = (48.0, 34.75)
    SCR_LIT = (40.8, 30.6)
    SCR_DEPTH = 1.0 + 2.0
    SCR_LIT_FROM_HDR, SCR_GLASS_FROM_HDR, SCR_HDR_IN = 31.0 - (-0.25 + 1.7 + 40.8 / 2), 31.0 - (-0.25 + 48.0 / 2), 2.8
    SCR_HDR_DY = 0.3
if S28:
    # HS28B02A 240 x 320 ST7789V, from its drawing (HS28B02A LCM, 2019-10-15; not measured): board 81.20 x 51.05 x 1.20,
    # panel 69.20 x 50.00 (5.99 from the CN2 edge, 0.53 from the long edges), 2.4 above the board; active area
    # 57.60 x 43.20, 14.74 from the CN2 edge, centred across; holes dia. 3.0 at 75.20 x 45.00 ("HOLD"); CN2 (4-wire SPI,
    # 10 holes, GND VCC SCL SDA RST DC CS BL FSO FCS: the HS24S010B's order) 3.00 in from the short edge, pin 1 14.19
    # from a long edge; a 2 x 12 parallel header CN1 (unused) at the far end. One back part 1.5 tall drawn. Turned
    # CN2-right like the others, which puts its pin 1 toward the keys (the 2.4"'s is at the back).
    SCR_PART = "HS28B02A"
    SCR_PCB = (81.20, 51.05)
    SCR_PCB_T = 1.2
    SCR_GLASS = (69.20, 50.00)
    SCR_LIT = (57.60, 43.20)
    SCR_DEPTH = 1.2 + 2.4
    SCR_LIT_FROM_HDR, SCR_GLASS_FROM_HDR, SCR_HDR_IN = 14.74, 5.99, 3.00
    SCR_HDR_PIN1 = 14.19           # CN2 pin 1 from the board's front edge (turned)
SCR_STACK = SCR_DEPTH - SCR_PCB_T  # glass front above the module board's top
WIN_BEZEL = 2.0                # the deck's window: the lit area plus 2 mm all round (the glass's black border shows)
KEYS_BACK = row_y(0) + CAP_LO / 2          # back edge of the top row's caps
# knob at the visual centre of the empty patch it sits in (user, 2026-12-01): the middle of the box between the caps
# beside it (column 2 on the left, row 1 behind) and the case's outer edge (right, front); 8.5 mm to each
MARGIN_SIDE, MARGIN_FRONT, MARGIN_BACK = 8.4, 9.0, (13.0 if STRIP else 7.0)   # 3.5": a strip behind the screen for the
                               # light sensor, mic switch and status light (the module fills the width)
_X1 = KEY_BLOCK[0] / 2 + MARGIN_SIDE
_Y0 = row_y(NROWS - 1) - CAP_LO / 2 - MARGIN_FRONT
KNOB_C = ((col_x(2) + CAP_LO / 2 + _X1) / 2, (row_y(1) - CAP_LO / 2 + _Y0) / 2)
SCR_GAP = float(__import__("os").environ.get("SCR_GAP", "10.1"))  # caps to the screen PCB (v1: 6.4; 12-01 +2.2: with keys under the whole back row the
                               # screen connector J2 has to fit between their sockets and the board's back edge)
_SCR_X1 = SCR_LIT[0] / 2 + SCR_LIT_FROM_HDR                 # the module board's header end (right)
SCR_C = (_SCR_X1 - SCR_PCB[0] / 2, KEYS_BACK + SCR_GAP + SCR_PCB[1] / 2)   # module board centre (front edge as before)
SCR_LIT_C = (0.0, SCR_C[1])
SCR_GLASS_C = (_SCR_X1 - SCR_GLASS_FROM_HDR - SCR_GLASS[0] / 2, SCR_C[1])
SCR_HDR_X = _SCR_X1 - SCR_HDR_IN                             # the module's pin row
WIN = (SCR_LIT[0] + 2 * WIN_BEZEL, SCR_LIT[1] + 2 * WIN_BEZEL)
WIN_C = SCR_LIT_C

# outline: the deck's plan (the body bulges a little past it at the waist)
# (sides 3 mm narrower than the first look: user asked for 4 mm, 2026-11-30; at 4 the screen module's back-right corner and its screw spacer run into the
# case's back-right corner even with smaller corners: checked with cad/v2/build.py, 11-30)
X0, X1 = -KEY_BLOCK[0] / 2 - MARGIN_SIDE, KEY_BLOCK[0] / 2 + MARGIN_SIDE
Y0 = row_y(NROWS - 1) - CAP_LO / 2 - MARGIN_FRONT
Y1 = SCR_C[1] + SCR_PCB[1] / 2 + MARGIN_BACK
CORNER = 12.0                  # plan corner radius (16 before the sides came in: the screen module's back-right
                               # corner needs the room)
EDGE_R = 6.0                   # the deck's rounded top edge (concept A)
WAIST_Z = 8.0                  # world height of the waist band (concept D), also the top / bottom shell split
BAND_H, BAND_OUT = 1.6, 0.45   # the orange band: height, and how far it stands proud
WAIST_OUT = 1.0                # the body's bulge at the waist beyond the deck outline
BASE_INSET = 2.5               # the body's underside, inset from the deck outline (sides sweep in, concept D): 2.5 since
                               # the sides came in 4 mm (was 5; 9 put the shell screws outside the underside)
PLINTH_H, PLINTH_INSET = 3.0, 13.0   # dark recessed plinth (concept A): the body floats this high

# microphone (top-port MEMS on the board's top side) under a 1 mm hole in the deck, between the keys and the screen,
# away from the knob
MIC_C = (col_x(1), (KEYS_BACK + SCR_C[1] - SCR_PCB[1] / 2) / 2)
MIC_HOLE_D = 1.0

SCR_HOLES = (92.0, 49.5) if S35 else (75.20, 45.00) if S28 else (58.4, 28.4) if S20 else (66.26, 37.00)   # the module's mounting holes, centre to centre (3.5": measured;
                               # 2.4": its drawing, measure when in hand)
SCR_SPACER_R = 2.8 if S20 else 3.8                    # bottom-shell spacers under the holes (2.0": the holes are 1.8 from
                               # the short edges, next to the pins; thinner so they keep off the pins and the comb)
SCR_HOLE_D = 4.0 if S35 else 2.75 if S20 else 3.0                      # (3.5": tape)
SCR_SCREW = (2.5, 3.4, 2.9) if S35 else (2.1, 2.8, 2.6)   # M3 / M2.5 (typ.): thread-forming pilot, clearance, head radius
SCR_SCREW_LEN = (14, 20) if S35 else (16, 20)       # front / back pair (3.5": M3 thread-forming)
SCR_SCREW_R, SCR_SCREW_HEAD = (1.5, (2.75, 2.0)) if S35 else (1.25, (2.35, 1.8))   # thread radius; head radius, height

# side columns either side of the screen, 2.3 mm outside key 1 / Esc (user, 12-03: plan A; the light sensor then clears
# the module board's edge): left the Abra mark (debossed) with the light sensor under it, right the mic switch with the
# status light under it. 3.5": the module fills the width, so they move to a strip behind the window: left the light
# sensor and the mark, right the mic glyph, the switch (sliding left-right) and the status light.
SIDE_X = 40.0 if STRIP else 40.4
SIDE_Y_LO, SIDE_Y_HI = SCR_LIT_C[1] - SCR_LIT[1] / 2 - WIN_BEZEL, SCR_LIT_C[1] + SCR_LIT[1] / 2 + WIN_BEZEL
if STRIP:
    STRIP_Y = SCR_C[1] + SCR_PCB[1] / 2 + 5.0           # 5 behind the module board: the 4.1 sleeves clear it by 0.9
    MARK = 8.0
    MARK_C = (-29.0, STRIP_Y)
    ALS_C = (-SIDE_X, STRIP_Y)
    LED_C = (SIDE_X, STRIP_Y)
    MICSW_C = (28.0, STRIP_Y)
    MICSW_ROT = 90.0                    # the lever slides along x
    MICSW_GLYPH = (17.5, STRIP_Y)        # 0.6 clear of the slider-cap pocket (21.1)
else:
    MARK = 13.0                    # the Abra mark's size, its top 1 under the window's back edge
    MARK_C = None
    ALS_C = (-SIDE_X, SIDE_Y_LO + 4)        # 3 mm phototransistor (typ.) under a 2 mm hole
    LED_C = (SIDE_X, SIDE_Y_LO + 4)         # 3 mm red LED (typ.) up into a 3.1 mm hole, its dome flush
    MICSW_C = (SIDE_X, SCR_LIT_C[1] - 1)    # slide switch (typ. SS-12 style), its lever in a slot in the deck
    MICSW_ROT = 0.0
    MICSW_GLYPH = (SIDE_X, SIDE_Y_HI - 6)
MICSW_SLOT = (3.2, 7.0)                 # lever slot: across, along the travel (local y; turned by MICSW_ROT)
MICSW_GLYPH_Y = MICSW_GLYPH[1]

# main board: under the keys (switch plate 5 mm above its top), in front of the screen module. All parts on its
# underside (hot-swap sockets, LEDs shining up through it, the chip), the switches and the encoder on top.
PCB_T = 1.6
PCB_TOP_Z = DECK_TOP - 5.0
PCB_X = (-50.0, 50.0)          # 100 mm wide (JLC's cheapest size class), centred: about 3.5 mm past the keys' sockets on
                               # either side (user, 2026-11-30: margins on both sides, the USB-C may sit a little deeper)
PCB_Y = (row_y(NROWS - 1) - CAP_LO / 2 - 4.0, SCR_C[1] - SCR_PCB[1] / 2 - 1.5)   # 1.5 mm in front of the screen module
PCB_HOLES = [(col_x(0) + PITCH / 2, row_y(0) - PITCH / 2), (col_x(3) + PITCH / 2, row_y(0) - PITCH / 2),
             (col_x(0) + PITCH / 2, row_y(2) - PITCH / 2), (45.5, -21.0)]  # M2: three at key corners
# (12-01, knob moved to the front right: one at the 打断 / Esc / 7 / 8 corner; the fourth right of the encoder, under
# the knob's push, between its switch pins and the board's right edge)
USB_SIDE = 1                   # USB-C on the right edge (user, 2026-11-30; was the left: -1)
# USB-C: a long-nosed receptacle (LCKELEC LCK-TCF809-L117YL-G1, C50380973, body 11.7 long; same footprint as the HRO
# TYPE-C-31-M-12) so its mouth reaches the case's outer face with the board within 100 mm (user, 2026-11-30: no
# plug-sized hole, no board tab). docs/v2-usbc-longnose.md
USB_NOSE = 1.05 + 6.97         # the mouth, out from the footprint origin: front shell legs 1.05 out, mouth 6.97 past them
USB_X = USB_SIDE * (X1 - 0.55 - USB_NOSE)   # receptacle centre (footprint origin): mouth 0.55 mm behind the outer face
USB_TAB = None                 # (x reach, half width) of a board tab under the receptacle; none: the board stays 100 wide
USB_MOUTH_GAP = X1 - (abs(USB_X) + USB_NOSE)   # mouth behind the case's outer face
USB_SHELL = (8.94, 3.26, 11.7)  # the receptacle's metal shell (width, height, length): the same section all the way to the
                               # mouth (12-12, LCK drawing 102022121: 8.34 x 2.56 is the mouth's inside, the shell is 3.26
                               # high; 8.94 the standard Type-C width, not on the drawing). Measure when the boards come.
USB_CH = 1.68                  # shell centre off the board face it sits on (drawing "CH=1.68"); J1 is on the underside
USB_SLOT = (9.4, 3.7)          # the opening: the shell + about 0.22 a side (12-12 review: start here, trim to the measured
                               # shell; the wall still takes the plug's side loads)
USB_SLOT_CLEAR = 0.2           # side gap between the top shell's slot and the bottom shell's tongue that fills it
USB_POCKET_WALL = None         # no pocket: only the nose passes through the wall
USB_Y = float(__import__("os").environ.get("USB_Y", "41.0"))   # USB-C centre on the right edge, behind the Esc key
                               # (user, 12-01: toward the back; it had come forward to -5.5 when the knob moved to the
                               # front right). Its inner shell legs keep 0.6 mm off Esc's switch housing, its outer ones
                               # 0.45 mm inside the board's back edge: SCR_GAP 8.6 -> 10.1 for that (the board's back
                               # edge follows the screen)

# shells: 3 mm walls and deck; four M3 screws from underneath through the bottom shell into bosses in the top shell
WALL = 3.0
FLOOR = 2.0
# Shell screws, all square to the deck, in from underneath: two at the front corners (inside the underside, clear of
# the switches; the board's front corners are notched round them), and four through the screen module's own holes into
# the deck's screen posts, clamping the module on bottom-shell spacers (user, 2026-11-30: no screw heads on the sides)
SHELL_SCREWS = [(sx * (X1 - BASE_INSET - 4.5), Y0 + BASE_INSET + 5.5) for sx in (-1, 1)]   # the same place relative
# to the underside's front corners as before the sides came in (head recess 0.6 mm inside its corner radius)
SCREEN_SCREWS = [(SCR_C[0] + sx * SCR_HOLES[0] / 2, SCR_C[1] + sy * SCR_HOLES[1] / 2) for sx in (-1, 1) for sy in (-1, 1)]
FEET = [(-38.0, Y0 + 22.0), (38.0, Y0 + 22.0), (-38.0, Y1 - 22.0), (38.0, Y1 - 22.0)]   # 10.4 x 1 mm pads (as v1)
MIC_GASKET = 0.8               # foam / silicone ring between the board and the deck round the mic hole

th = math.radians(TILT_DEG)
DZ = FRONT_H - (Y0 * math.sin(th) + DECK_TOP * math.cos(th))   # lift so the deck's front edge is FRONT_H up


def to_world_pt(x, y, z):
    return (x, y * math.cos(th) - z * math.sin(th), y * math.sin(th) + z * math.cos(th) + DZ)


if __name__ == "__main__":
    print("outline", round(X0, 2), round(X1, 2), round(Y0, 2), round(Y1, 2), "->", round(X1 - X0, 1), "x",
          round(Y1 - Y0, 1))
    print("back height", round(to_world_pt(0, Y1, DECK_TOP)[2], 1), "front", round(to_world_pt(0, Y0, DECK_TOP)[2], 1))
    print("screen", SCR_C, "lit", SCR_LIT_C, "knob", KNOB_C, "mic", MIC_C, "board", PCB_Y)
    for k in keys():
        print(LABELS[(k[0], k[1])], [round(v, 2) for v in k[2:]])
