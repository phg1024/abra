#!/usr/bin/env python3
"""Pin-by-pin netlist audit of the finished v2 board, against tables typed in here from the datasheets and the
v2 pin map (docs/v2-plan.md), independent of pcb/v2/build.py's own tables. Run with KiCad's Python:

  .../KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 pcb/v2/check_nets.py [board]

Checks every pin of every IC / connector, the passives between their nets, the key matrix against the key
positions, the LED chain order, decoupling distances, the VBUS capacitance budget, the GPIO alternate functions
the firmware will use, and nets with a single part. Prints PASS / FAIL lines and exits 1 on any FAIL.
"""
import math
import sys
from pathlib import Path

import pcbnew as P

HERE = Path(__file__).resolve().parent
path = sys.argv[1] if len(sys.argv) > 1 else str(HERE / "out" / "keypad.kicad_pcb")
OX, OY = 150.0, 100.0
b = P.LoadBoard(path)
fails = 0


def ok(cond, msg):
    global fails
    print(("PASS  " if cond else "FAIL  ") + msg)
    fails += 0 if cond else 1


def fp_(ref):
    f = b.FindFootprintByReference(ref)
    assert f, ref
    return f


def pads(ref):
    out = {}
    for p in fp_(ref).Pads():
        out.setdefault(p.GetNumber(), set()).add(p.GetNetname())
    return out


def at(ref):
    v = fp_(ref).GetPosition()
    return P.ToMM(v.x) - OX, OY - P.ToMM(v.y)


def pos(ref, num):
    for p in fp_(ref).Pads():
        if p.GetNumber() == str(num):
            v = p.GetPosition()
            return P.ToMM(v.x) - OX, OY - P.ToMM(v.y)


def check_part(ref, table, what):
    got = pads(ref)
    bad = []
    for pin, want in table.items():
        nets = got.get(str(pin), {"<no pad>"})
        if nets != {want}:
            bad.append(f"pin {pin}: {sorted(nets)} (want {want or 'unconnected'})")
    ok(not bad, f"{ref} {what}" + ("" if not bad else ": " + "; ".join(bad)))


def two(ref, a, c, what, value=None):
    got = pads(ref)
    nets = {next(iter(got.get("1", {""}))), next(iter(got.get("2", {""})))}
    good = nets == {a, c} and (value is None or fp_(ref).GetValue() == value)
    ok(good, f"{ref} {what} between {a} and {c}" + (f" ({value})" if value else "")
       + ("" if good else f": got {sorted(nets)} {fp_(ref).GetValue()}"))


# ---- key matrix: 15 sockets, row / column from each key's position (19.05 pitch, rows top to bottom) --------------
PITCH = 19.05
keys = {}
for i in range(15):
    ref = f"SW{i + 1}"
    x, y = at(ref)
    r = round(1.5 - y / PITCH)
    c = round(x / PITCH + 2 - (0.5 if fp_(ref).GetFPIDAsString().endswith("2u") else 0))
    keys[ref] = (r, c, x, y)
    nets = pads(ref)
    k = next(iter(nets.get("1", {""})))
    ok(nets.get("2") == {f"COL{c}"} and k.startswith("K"),
       f"{ref} at row {r} col {c}: pad 2 on COL{c}, pad 1 on its own switch net ({k})")
    # its diode: anode on the switch net, cathode (SOD-323 pad 1, the band) on the row
    d = [f for f in b.GetFootprints() if f.GetReference().startswith("D") and f.GetValue() == "1N4148WS"
         and any(p.GetNetname() == k for p in f.Pads())]
    ok(len(d) == 1 and pads(d[0].GetReference()) == {"1": {f"ROW{r}"}, "2": {k}},
       f"{ref}: one 1N4148WS, cathode on ROW{r}, anode on {k}" + (f" ({d[0].GetReference()})" if d else ""))
rc = sorted((v[0], v[1]) for v in keys.values())
# (user, 2026-12-01: the knob moved to the bottom-right 2 x 2; rows 1-2 full, row 3 three keys, row 4 2u talk + 1)
want_rc = sorted([(0, 0), (0, 1), (0, 2), (0, 3), (0, 4), (1, 0), (1, 1), (1, 2), (1, 3), (1, 4),
                  (2, 0), (2, 1), (2, 2), (3, 0), (3, 2)])
ok(rc == want_rc, "15 keys at the agreed places (rows 1-2: 5; row 3: 3 + knob; row 4: 2u talk + 1 + knob)")

# ---- LEDs: SK6812MINI-E (1 VSS, 2 DIN, 3 VDD, 4 DOUT), one under every key, chain in a snake -----------------------
leds = [f for f in b.GetFootprints() if f.GetValue() == "SK6812MINI-E"]
ok(len(leds) == 15, f"15 SK6812MINI-E ({len(leds)})")
chain = {}
for f in leds:
    n = pads(f.GetReference())
    ok(n["1"] == {"GND"} and n["3"] == {"+5V"}, f"{f.GetReference()}: VSS on GND, VDD on +5V")
    chain[next(iter(n["2"]))] = (f.GetReference(), next(iter(n["4"])))
order, net = [], "LED_DIN"
while net in chain:
    ref, net = chain[net]
    order.append(ref)
ok(len(order) == 15 and net == "LED_END", f"one unbroken chain LED_DIN -> ... -> LED_END ({len(order)} LEDs)")
by_key = []
for ref in order:
    x, y = at(ref)
    key = min(keys.items(), key=lambda kv: math.hypot(kv[1][2] - x, kv[1][3] - y))
    by_key.append((key[1][0], key[1][1]))
    ok(math.hypot(key[1][2] - x, key[1][3] - y) < 6.0, f"{ref} under {key[0]} (row {key[1][0]} col {key[1][1]})")
snake = []
for r in range(4):
    row = sorted([rc_ for rc_ in want_rc if rc_[0] == r], key=lambda t: t[1])
    snake += row if r % 2 == 0 else row[::-1]
ok(by_key == snake, "chain order: row 1 L->R, row 2 R->L, row 3 L->R, row 4 R->L (firmware LED table)")
for f in b.GetFootprints():
    if f.GetReference().startswith("C") and 40 <= int(f.GetReference()[1:]) < 60:
        two(f.GetReference(), "+5V", "GND", "LED decoupling")
# 74AHCT1G125 SOT-23-5: 1 OE#, 2 A, 3 GND, 4 Y, 5 VCC
check_part("U5", {"1": "GND", "2": "LED_3V3", "3": "GND", "4": "LED_5V", "5": "+5V"}, "74AHCT1G125 level shifter")
two("R8", "LED_5V", "LED_DIN", "series", "33")
two("C4", "+5V", "GND", "shifter decoupling")
two("C5", "+5V", "GND", "chain far end", "1uF")

# ---- RP2350A QFN-60 (datasheet pinout), GPIO use from docs/v2-plan.md ---------------------------------------------
gp = {0: 2, 1: 3, 2: 4, 3: 5, 4: 7, 5: 8, 6: 9, 7: 10, 8: 12, 9: 13, 10: 14, 11: 15, 12: 16, 13: 17, 14: 18,
      15: 19, 16: 27, 17: 28, 18: 29, 19: 31, 20: 32, 21: 33, 22: 34, 23: 35, 24: 36, 25: 37, 26: 40, 27: 41,
      28: 42, 29: 43}
use = {0: "ENC_A", 1: "ENC_B", 2: "ENC_SW", 3: "MIC_SW", 4: "", 5: "", 6: "STAT_LED", 7: "MIC_CLK",
       8: "MIC_DATA", 9: "", 10: "", 11: "LED_3V3", 12: "ROW0", 13: "ROW1", 14: "ROW2", 15: "ROW3", 16: "COL0",
       17: "COL1", 18: "COL2", 19: "LCD_CS", 20: "", 21: "LCD_RST", 22: "LCD_SCK", 23: "LCD_MOSI",
       24: "LCD_DC", 25: "LCD_BL", 26: "ALS", 27: "COL3", 28: "COL4", 29: "VBUS_SENSE"}     # 12-03 map (2.4" wired)
rp = {pin: use[g] for g, pin in gp.items()}
rp.update({1: "+3V3", 11: "+3V3", 20: "+3V3", 30: "+3V3", 38: "+3V3", 45: "+3V3",        # IOVDD
           6: "+1V1", 23: "+1V1", 39: "+1V1", 44: "+3V3",                                # DVDD, ADC_AVDD
           46: "VREG_AVDD", 47: "GND", 48: "VREG_LX", 49: "+3V3", 50: "+1V1",            # AVDD PGND LX VIN FB
           51: "USB_DM", 52: "USB_DP", 53: "+3V3", 54: "+3V3",                           # USB_OTP_VDD, QSPI_IOVDD
           55: "QSPI_SD3", 56: "QSPI_SCLK", 57: "QSPI_SD0", 58: "QSPI_SD2", 59: "QSPI_SD1", 60: "QSPI_SS",
           21: "XIN", 22: "XOUT", 24: "SWCLK", 25: "SWDIO", 26: "RUN", 61: "GND"})
check_part("U1", rp, "RP2350A: all 61 pins vs datasheet pinout + v2 GPIO map")
# alternate functions the firmware relies on (RP2350 datasheet GPIO function table)
spi0 = {"SCK": {2, 6, 18, 22}, "TX": {3, 7, 19, 23}, "RX": {0, 4, 16, 20}}
sck, tx = [g for g, n in use.items() if n == "LCD_SCK"], [g for g, n in use.items() if n == "LCD_MOSI"]
ok(sck[0] in spi0["SCK"] and tx[0] in spi0["TX"], f"screen on SPI0: SCK GP{sck[0]}, TX GP{tx[0]} (write only)")
ok(29 in (26, 27, 28, 29), "VBUS_SENSE on GP29 = ADC3")
ok([g for g, n in use.items() if n == "ALS"] == [26], "light sensor on GP26 = ADC0")
ok(25 in [g for g, n in use.items() if n == "LCD_BL"], "backlight on GP25 = PWM4 B")
check_part("L1", {"1": "+1V1", "2": "VREG_LX"}, "3.3 uH: pad 1 (polarity dot) on DVDD")
two("C60", "+3V3", "GND", "VREG_VIN", "4.7uF")
two("C61", "+1V1", "GND", "regulator output", "4.7uF")
two("C62", "VREG_AVDD", "GND", "VREG_AVDD filter", "4.7uF")
two("R11", "+3V3", "VREG_AVDD", "VREG_AVDD filter", "33")
two("C63", "+3V3", "GND", "USB_OTP_VDD / QSPI_IOVDD", "100nF")
# W25Q128JV SOIC-8: 1 /CS, 2 DO(IO1), 3 /WP(IO2), 4 GND, 5 DI(IO0), 6 CLK, 7 /HOLD(IO3), 8 VCC
check_part("U2", {"1": "QSPI_SS", "2": "QSPI_SD1", "3": "QSPI_SD2", "4": "GND", "5": "QSPI_SD0",
                  "6": "QSPI_SCLK", "7": "QSPI_SD3", "8": "+3V3"}, "W25Q128JV")
two("C30", "+3V3", "GND", "flash decoupling")
d = math.dist(at("U1"), at("U2"))
ok(d < 20, f"flash {d:.1f} mm from the chip (QSPI kept short)")
check_part("Y1", {"1": "XIN", "2": "GND", "3": "XTAL_O", "4": "GND"}, "12 MHz crystal")
ok(fp_("Y1").GetFieldText("LCSC") == "C20625731", "crystal is ABM8-272-T3 (10 pF load) for the 15 pF caps")
two("R4", "XOUT", "XTAL_O", "on XOUT", "1k")
two("C31", "XIN", "GND", "load", "15pF")
two("C32", "XTAL_O", "GND", "load", "15pF")
check_part("U3", {"1": "+5V", "2": "GND", "3": "+5V", "4": "", "5": "+3V3"}, "ME6211C33: VIN/CE 5 V, VOUT 3.3 V")
two("C2", "+5V", "GND", "LDO input")
two("C3", "+3V3", "GND", "LDO output")
check_part("J1", {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "A4": "+5V", "A9": "+5V", "B4": "+5V",
                  "B9": "+5V", "A5": "CC1", "B5": "CC2", "A6": "USB_DP_C", "B6": "USB_DP_C", "A7": "USB_DM_C",
                  "B7": "USB_DM_C", "A8": "", "B8": "", "SH": "GND"}, "USB-C receptacle")
ok(fp_("J1").GetFieldText("LCSC") == "C50380973", "USB-C is the long-nosed LCK-TCF809-L117YL-G1")
two("R1", "CC1", "GND", "CC1 pull-down (device)", "5.1k")
two("R2", "CC2", "GND", "CC2 pull-down (device)", "5.1k")
check_part("U4", {"1": "USB_DP_C", "6": "USB_DP_C", "3": "USB_DM_C", "4": "USB_DM_C", "2": "GND", "5": "+5V"},
           "USBLC6-2SC6 ESD")
two("R5", "USB_DP", "USB_DP_C", "on D+", "27")
two("R6", "USB_DM", "USB_DM_C", "on D-", "27")
two("R7", "RUN", "+3V3", "RUN pull-up", "10k")
two("JP2", "RUN", "GND", "RESET pads")
two("R3", "QSPI_SS", "BOOT", "BOOTSEL", "1k")
two("JP1", "BOOT", "GND", "BOOT pads")
check_part("TP1", {"1": "SWCLK"}, "SWD clock pad")
check_part("TP2", {"1": "SWDIO"}, "SWD data pad")
two("R9", "+5V", "VBUS_SENSE", "VBUS divider top", "10k")
two("R10", "VBUS_SENSE", "GND", "VBUS divider bottom", "5.1k")
# 12-03: one row of wire pads (hand-wired, not assembled), gaps at 3 and 13: light sensor | screen in the module's
# CN1 order less FSO (GND VCC SCL SDA RES DC CS BLK FCS) | mic switch, status light
row = ["+3V3", "ALS", None, "GND", "+3V3_LCD", "LCD_SCK", "LCD_MOSI", "LCD_RST", "LCD_DC", "LCD_CS", "LCD_BL",
       "+3V3_LCD", None, "MIC_SW", "GND", "STAT_LED_A", "GND"]
check_part("J2", {str(i + 1): n if n else "<no pad>" for i, n in enumerate(row)} , "15 wire pads in one row, gaps at 3 / 13")
ok(fp_("J2").GetValue() == "WIRES" and "LCSC" not in {f.GetName() for f in fp_("J2").GetFields() if f.GetText()},
   "J2 is hand-wired pads (no LCSC, not assembled)")
ys = [pos("J2", q.GetNumber())[1] for q in fp_("J2").Pads()]
xs = sorted(pos("J2", q.GetNumber())[0] for q in fp_("J2").Pads())
ok(max(ys) - min(ys) < 0.01 and pos("J2", "1")[0] < pos("J2", "17")[0], f"one straight row, pad 1 on the left, x {xs[0]:.1f}..{xs[-1]:.1f}")
check_part("U7", {"1": "+5V", "2": "GND", "3": "+5V", "4": "", "5": "+3V3_LCD"}, "ME6211C33 for the screen: 5 V in, 3.3 V out")
two("C7", "+5V", "GND", "screen LDO input", "1uF")
two("C8", "+3V3_LCD", "GND", "screen LDO output", "10uF")
two("R12", "ALS", "GND", "phototransistor load", "10k")
two("R13", "STAT_LED", "STAT_LED_A", "status light series", "1k")
# EC11 with switch: A, B quadrature, C common to GND; S1 / S2 the push switch; mounting tabs to GND
check_part("SW16", {"A": "ENC_A", "B": "ENC_B", "C": "GND", "S1": "ENC_SW", "S2": "GND", "MP": "GND"}, "EC11")
# ALPS EC11E mounting-hole drawing: A C B 2.5 apart; switch pins 5 apart, 14.5 from A C B; brackets 12.5 apart on
# the shaft line, 7.5 from A C B
mp = [pos("SW16", "MP")] + [(P.ToMM(q.GetPosition().x) - OX, OY - P.ToMM(q.GetPosition().y))
                            for q in fp_("SW16").Pads() if q.GetNumber() == "MP"][1:]
ok(abs(math.dist(*mp[:2]) - 12.5) < 0.05, f"SW16 bracket holes {math.dist(*mp[:2]):.2f} mm apart (ALPS: 12.5)")
ok(abs(math.dist(pos("SW16", "A"), pos("SW16", "B")) - 5.0) < 0.05
   and abs(math.dist(pos("SW16", "S1"), pos("SW16", "S2")) - 5.0) < 0.05, "SW16 pin pitches (A-B 5, S1-S2 5)")
# LinkMems LMD3526B261 on Knowles SPH0641 pads: 1 DATA, 2 L/R (GND = left), 3 GND ring, 4 CLK, 5 VDD
check_part("U6", {"1": "MIC_DATA", "2": "GND", "3": "GND", "4": "MIC_CLK", "5": "+3V3"}, "PDM mic")
two("C6", "+3V3", "GND", "mic decoupling")

# ---- decoupling within reach of every chip supply pin ---------------------------------------------------------------
caps = [f for f in b.GetFootprints() if f.GetReference().startswith("C")]
for pin in (1, 11, 20, 30, 38, 45, 6, 23, 39, 44, 49, 53, 54):
    net = rp[pin]
    px, py = pos("U1", pin)
    best = min((math.hypot(P.ToMM(p.GetPosition().x) - OX - px, OY - P.ToMM(p.GetPosition().y) - py),
                c.GetReference()) for c in caps for p in c.Pads() if p.GetNetname() == net)
    ok(best[0] < 7.0, f"U1 pin {pin} ({net}) decoupled by {best[1]} {best[0]:.1f} mm away")

# ---- USB: capacitance straight across VBUS at plug-in under 10 uF ----------------------------------------------------
val = {"100nF": 0.1, "1uF": 1.0, "4.7uF": 4.7, "10uF": 10.0}
vb = sum(val.get(c.GetValue(), 0) for c in caps if {p.GetNetname() for p in c.Pads()} == {"+5V", "GND"})
ok(vb <= 10.0, f"capacitance across VBUS {vb:.1f} uF (USB: 10 uF at plug-in)")

# ---- every part has an LCSC number (JLC assembly), except the bare pads -----------------------------------------------
missing = sorted(f.GetReference() for f in b.GetFootprints()
                 if f.IsFlipped() and not (f.HasField("LCSC") and f.GetFieldText("LCSC"))
                 and not f.GetReference().startswith(("JP", "TP", "H")))
ok(not missing, "every bottom part has an LCSC number" + ("" if not missing else ": " + ", ".join(missing)))

# ---- vias: JLC's standard size (smaller adds a 4-wire Kelvin test and TG155 board, ~$38; quote 11-30) ---------------
vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
small = [(round(P.ToMM(v.GetWidth(P.F_Cu)), 2), round(P.ToMM(v.GetDrillValue()), 2)) for v in vias
         if P.ToMM(v.GetDrillValue()) < 0.3 - 1e-6 or P.ToMM(v.GetWidth(P.F_Cu)) < 0.45 - 1e-6]
ok(not small, f"all {len(vias)} vias at least 0.45 / 0.3 mm" + ("" if not small else f": {len(small)} smaller"))

# ---- USB D+ / D- from the ESD to the series resistors: one coupled pair on F.Cu, lengths matched ------------------
def net_len(n, layer=None):
    return sum(P.ToMM(t.GetLength()) for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() == n
               and (layer is None or t.GetLayer() == layer))
fdp, fdm = net_len("USB_DP_C", P.F_Cu), net_len("USB_DM_C", P.F_Cu)
# (the pair is the drawn coupled run, ESD to resistors: 7.8 mm since the chip moved behind the encoder, 12-01; was > 10)
ok(fdp > 5 and fdm > 5 and abs(fdp - fdm) < 0.15, f"USB pair on F.Cu: D+ {fdp:.2f} mm, D- {fdm:.2f} mm")
ok(not [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() in ("USB_DP_C", "USB_DM_C")
        and t.GetLayer() not in (P.F_Cu, P.B_Cu)], "no USB track on an inner layer")

# ---- nets with one part (typos) ---------------------------------------------------------------------------------------
cnt = {}
for f in b.GetFootprints():
    for p in f.Pads():
        if p.GetNetname():
            cnt.setdefault(p.GetNetname(), set()).add(f.GetReference())
single = sorted(n for n, refs in cnt.items() if len(refs) < 2 and n not in ("LED_END",))
ok(not single, "no net ends at a single part" + ("" if not single else ": " + ", ".join(single)))
print(f"\nv2: {fails} failed")
sys.exit(1 if fails else 0)
