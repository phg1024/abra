#!/usr/bin/env python3
"""Power-tree audit of the v2 main board: every supply / ground / enable pin of every chip against its datasheet,
each rail's source, loads and capacitors, the VBUS capacitance and rough current budgets, decoupling distance, and
(on a routed board) no rail left unconnected or shorted. Independent of build.py: it reads only the board file.

  KPY=~/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3
  $KPY pcb/v2/check_power.py [board.kicad_pcb]      (default pcb/v2/out/keypad.kicad_pcb; reads drc.json beside it)

Pin tables (datasheets):
  RP2350A QFN-60   RP2350 datasheet, "Pinout" (QFN-60): IOVDD 1 11 20 30 38 45, DVDD 6 23 39, ADC_AVDD 44,
                   VREG_AVDD 46, VREG_PGND 47, VREG_LX 48, VREG_VIN 49, VREG_FB 50, USB_OTP_VDD 53, QSPI_IOVDD 54,
                   GND = exposed pad 61; the regulator parts as Raspberry Pi's Minimal design (3.3 uH, 4.7 uF in /
                   out, 33 R + 4.7 uF on VREG_AVDD).
  W25Q128JV SOIC-8 Winbond: 4 GND, 8 VCC (2.7-3.6 V).
  ME6211C33 SOT-23-5  Microne: 1 VIN, 2 VSS, 3 CE (high = on), 4 NC, 5 VOUT; VIN max 6 V, 500 mA.
  USBLC6-2SC6      ST: 2 GND, 5 VBUS; 1 / 6 and 3 / 4 the two lines (flow-through).
  74AHCT1G125 SOT-23-5  Nexperia / TI DBV: 1 OE (low = on), 2 A, 3 GND, 4 Y, 5 VCC (4.5-5.5 V).
  LMD3526B261-OA5  on KiCad's Knowles LGA-5 pads: 5 VDD (1.6-3.6 V), 3 GND (ring), 2 L/R (GND = left).
  SK6812MINI-E     the v1 board's footprint and pads (built, running): 1 GND, 2 DIN, 3 VDD, 4 DOUT.
  ABM8-272-T3      Abracon: 1 / 3 crystal, 2 / 4 case GND.
  USB-C (HRO 31-M-12 pads)  A4 B4 A9 B9 VBUS, A1 B1 A12 B12 GND, shell GND, CC1 A5 / CC2 B5 5.1 k to GND.
  Screen module FFC  1 VCC (the module's own 3.3 V regulator: fed 5 V), 2 GND.
"""
import json
import math
import sys
from pathlib import Path

import pcbnew as P

HERE = Path(__file__).resolve().parent
pcb = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out" / "keypad.kicad_pcb"
b = P.LoadBoard(str(pcb))
fails = 0


def ok(cond, msg):
    global fails
    print(("ok    " if cond else "FAIL  ") + msg)
    fails += 0 if cond else 1


fps = {f.GetReference(): f for f in b.GetFootprints()}


def net(ref, pin):
    nets = {q.GetNetname() for q in fps[ref].Pads() if q.GetNumber() == str(pin)}
    return nets.pop() if len(nets) == 1 else ("<several: %s>" % sorted(nets) if nets else "<no pad>")


def pins(ref, table, what):
    bad = [f"{p}={net(ref, p)} (want {n})" for p, n in table.items() if net(ref, p) != n]
    ok(not bad, f"{ref} {what}: " + (", ".join(f"{p} {n}" for p, n in table.items()) if not bad else "; ".join(bad)))


def xy(ref, pin):
    q = next(q for q in fps[ref].Pads() if q.GetNumber() == str(pin))
    return P.ToMM(q.GetPosition().x), P.ToMM(q.GetPosition().y)


def nearest_cap(ref, pin, rail):
    px, py = xy(ref, pin)
    best = min((math.hypot(P.ToMM(q.GetPosition().x) - px, P.ToMM(q.GetPosition().y) - py), f.GetReference(),
                f.GetValue()) for f in fps.values() if f.GetReference().startswith("C")
               for q in f.Pads() if q.GetNetname() == rail
               and {x.GetNetname() for x in f.Pads()} == {rail, "GND"})
    return best


print(f"== chips' supply, ground and enable pins ({pcb})")
pins("U1", {**{p: "+3V3" for p in (1, 11, 20, 30, 38, 45)}, 44: "+3V3", **{p: "+1V1" for p in (6, 23, 39)},
            46: "VREG_AVDD", 47: "GND", 48: "VREG_LX", 49: "+3V3", 50: "+1V1", 53: "+3V3", 54: "+3V3", 61: "GND"},
     "RP2350A IOVDD / ADC_AVDD 3.3 V, DVDD 1.1 V, regulator pins, exposed pad GND")
pins("L1", {1: "+1V1", 2: "VREG_LX"}, "core regulator inductor VREG_LX -> +1V1")
ok(fps["L1"].GetValue().startswith("3.3uH"), f"L1 value {fps['L1'].GetValue()} (Raspberry Pi: 3.3 uH)")
pins("R11", {1: "+3V3", 2: "VREG_AVDD"}, "VREG_AVDD filter resistor")
ok(fps["R11"].GetValue() == "33", f"R11 {fps['R11'].GetValue()} R (Raspberry Pi: 33 R)")
pins("U2", {4: "GND", 8: "+3V3"}, "W25Q128JV GND / VCC")
pins("U3", {1: "+5V", 2: "GND", 3: "+5V", 5: "+3V3"}, "ME6211 VIN 5 V, CE tied to VIN (always on), VOUT +3V3")
ok(net("U3", 4) == "", f"U3 pin 4 (NC) unconnected: '{net('U3', 4)}'")
pins("U4", {2: "GND", 5: "+5V"}, "USBLC6 GND / VBUS")
pins("U5", {1: "GND", 3: "GND", 5: "+5V"}, "74AHCT1G125 OE low (enabled), GND, VCC 5 V")
pins("U6", {5: "+3V3", 3: "GND", 2: "GND"}, "microphone VDD 3.3 V, GND ring, L/R to GND")
pins("Y1", {2: "GND", 4: "GND"}, "crystal case pins GND")
leds = sorted((r for r in fps if r.startswith("D") and fps[r].GetValue().startswith("SK6812")),
              key=lambda r: int(r[1:]))
bad = [r for r in leds if net(r, 1) != "GND" or net(r, 3) != "+5V"]
ok(len(leds) == 15 and not bad, f"{len(leds)} SK6812MINI-E: pad 1 GND, pad 3 +5V" + (f"; wrong: {bad}" if bad else ""))
pins("J1", {**{p: "+5V" for p in ("A4", "B4", "A9", "B9")}, **{p: "GND" for p in ("A1", "B1", "A12", "B12", "SH")},
            "A5": "CC1", "B5": "CC2"}, "USB-C VBUS / GND / shell / CC")
pins("R1", {1: "CC1", 2: "GND"}, "CC1 pull-down")
pins("R2", {1: "CC2", 2: "GND"}, "CC2 pull-down")
ok(fps["R1"].GetValue() == fps["R2"].GetValue() == "5.1k", "CC pull-downs 5.1 k (a sink: the host gives 5 V)")
pins("J2", {1: "+3V3", 4: "GND", 5: "+3V3_LCD", 12: "+3V3_LCD", 15: "GND", 17: "GND"}, "wire pads: light sensor 3V3, screen GND / VCC 3.3 V (U7) / FCS high, switch / light GND")
pins("U7", {1: "+5V", 2: "GND", 3: "+5V", 5: "+3V3_LCD"}, "screen ME6211 VIN 5 V, CE on VIN, VOUT +3V3_LCD")
pins("SW16", {"C": "GND", "S2": "GND", "MP": "GND"}, "encoder common and switch to GND")
pins("R7", {1: "RUN", 2: "+3V3"}, "RUN pull-up (chip runs unless RESET is shorted)")
pins("JP2", {1: "RUN", 2: "GND"}, "RESET pads RUN -> GND")
pins("JP1", {1: "BOOT", 2: "GND"}, "BOOT pads (via R3 1 k to QSPI_SS)")
pins("R3", {1: "QSPI_SS", 2: "BOOT"}, "BOOTSEL resistor")

print("\n== rails: one source each, what hangs on them")
rail_pads = {}
for f in fps.values():
    for q in f.Pads():
        rail_pads.setdefault(q.GetNetname(), []).append((f.GetReference(), q.GetNumber()))
src = {"+5V": [("J1", "A4")], "+3V3": [("U3", "5")], "+3V3_LCD": [("U7", "5")], "+1V1": [("L1", "1")], "VREG_AVDD": [("R11", "2")]}
for rail, s in src.items():
    refs = sorted({r for r, _ in rail_pads.get(rail, [])}, key=lambda r: (r[0], len(r), r))
    loads = [r for r in refs if not r.startswith("C")]
    caps = [r for r in refs if r.startswith("C")]
    print(f"      {rail}: source {s[0][0]}; on it {', '.join(loads)}; {len(caps)} caps")
    ok(all(p in rail_pads.get(rail, []) for p in s), f"{rail} source {s[0][0]} pin {s[0][1]} on the rail")
# regulators' outputs on nothing but their own rail; nothing joins two rails except the parts meant to
others = {"+5V", "+3V3", "+3V3_LCD", "+1V1", "VREG_AVDD", "VREG_LX", "GND"}
bridges = []
for f in fps.values():
    ns = {q.GetNetname() for q in f.Pads()} & others
    if len(ns - {"GND"}) > 1:
        bridges.append(f"{f.GetReference()} {sorted(ns - {'GND'})}")
want = {"U3 ['+3V3', '+5V']", "U7 ['+3V3_LCD', '+5V']", "J2 ['+3V3', '+3V3_LCD']", "U1 ['+1V1', '+3V3', 'VREG_AVDD', 'VREG_LX']", "L1 ['+1V1', 'VREG_LX']",
        "R11 ['+3V3', 'VREG_AVDD']"}
ok(set(bridges) == want, "only U3, U7, U1, L1, R11 (and the J2 wire pads) touch two rails" + ("" if set(bridges) == want else f": {bridges}"))


def capval(v):
    v = v.replace("uF", "e-6").replace("nF", "e-9").replace("pF", "e-12")
    return float(v)


def rail_caps(rail):
    return [f for f in fps.values() if f.GetReference().startswith("C")
            and {q.GetNetname() for q in f.Pads()} == {rail, "GND"}]


print("\n== capacitance")
vb = sum(capval(f.GetValue()) for f in rail_caps("+5V")) * 1e6
ok(vb <= 10.0, f"+5V (VBUS) {vb:.1f} uF on the board (USB 2.0: at most 10 uF at plug-in); the screen module adds its own")
for rail, need in (("+3V3", 10e-6), ("+1V1", 4.7e-6), ("VREG_AVDD", 4.7e-6)):
    c = sum(capval(f.GetValue()) for f in rail_caps(rail))
    ok(c >= need * 0.99, f"{rail} bulk {c * 1e6:.1f} uF (want {need * 1e6:.1f})")
d, r, v = nearest_cap("U3", 1, "+5V")
ok(d < 4.0, f"ME6211 input cap {r} {v} {d:.1f} mm from VIN")
d, r, v = nearest_cap("U3", 5, "+3V3")
ok(d < 4.0, f"ME6211 output cap {r} {v} {d:.1f} mm from VOUT")
d, r, v = nearest_cap("U7", 1, "+5V")
ok(d < 4.0, f"screen ME6211 input cap {r} {v} {d:.1f} mm from VIN")
d, r, v = nearest_cap("U7", 5, "+3V3_LCD")
ok(d < 4.0, f"screen ME6211 output cap {r} {v} {d:.1f} mm from VOUT")
for ref, pin, rail, lim in (("U2", 8, "+3V3", 4.0), ("U5", 5, "+5V", 4.0), ("U6", 5, "+3V3", 4.0),
                            ("U1", 49, "+3V3", 4.0), ("U1", 50, "+1V1", 6.0), ("U1", 46, "VREG_AVDD", 4.0)):
    d, r, v = nearest_cap(ref, pin, rail)
    ok(d < lim, f"{ref} pin {pin} ({rail}) cap {r} {v} {d:.1f} mm away")
far = []
for led in leds:
    d, r, v = nearest_cap(led, 3, "+5V")
    if d > 5.0:
        far.append(f"{led} {d:.1f}")
ok(not far, "every LED has a 100 nF within 5 mm" + (f": {far}" if far else ""))

print("\n== current budget (rough, from datasheets)")
i33 = {"RP2350 (both cores 150 MHz, USB)": 40, "W25Q128JV read": 25, "microphone": 1, "RUN / BOOT pull-ups": 1}
tot33 = sum(i33.values())
ok(tot33 * 1.0 < 500 * 0.5, f"+3V3 ~{tot33} mA of the ME6211's 500 mA; its loss (5 - 3.3) x {tot33} mA = "
   f"{1.7 * tot33:.0f} mW in SOT-23-5 (fine under ~300 mW)")
i5 = 15 * 37 + tot33 + 100
print(f"      +5V worst case ~{i5} mA (15 LEDs full white ~37 mA each, the 3.3 V rail, screen module ~100 mA):"
      " over a 500 mA USB port -> the firmware brightness cap")

print("\n== on the copper")
drc = pcb.with_name("drc.json")
rails = ["+5V", "+3V3", "+1V1", "VREG_AVDD", "VREG_LX", "GND"]
if drc.exists() and drc.stat().st_mtime >= pcb.stat().st_mtime - 5:
    d = json.loads(drc.read_text())
    un = [u for u in d.get("unconnected_items", []) if any(f"[{r}]" in i["description"] for r in rails
                                                             for i in u["items"])]
    ok(not un, f"no rail left unconnected ({len(d.get('unconnected_items', []))} unconnected in all)")
    sh = [v for v in d.get("violations", []) if v["type"] == "shorting_items"]
    ok(not sh, "no two nets shorted")
else:
    print("      (no drc.json newer than the board: run the DRC on the routed board for this part)")
print(f"\npower: {fails} failed")
sys.exit(1 if fails else 0)
