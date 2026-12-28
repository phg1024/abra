#!/usr/bin/env python3
"""Writes the board's custom footprints into pcb/keypad.pretty (plain S-expressions, no KiCad needed).

MX_Hotswap_1u / MX_Hotswap_2u: Cherry MX switch holes + Kailh CPG151101S11 hot-swap socket. They are drawn as FRONT
footprints mirrored left-right, because the build script flips them onto the bottom (KiCad flips left-right): after
the flip the switch pins sit where Cherry puts them, seen from the top (KiCad y down, pins toward the back):
(-3.81, -2.54) and (2.54, -5.08), socket pads at x -7.085 / +5.842, 2.55 x 2.5. Centre hole 4.0, 5-pin pegs 1.75 at
(+-5.08, 0). The 2u adds the Cherry stabilizer holes (3.05 at y -6.985, 4.0 at y +8.255, x +-11.938).
Pad 1 = the key's GPIO, pad 2 = GND.
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent / "keypad.pretty"


def npth(x, y, d):
    return (f'  (pad "" np_thru_hole circle (at {x:.4f} {y:.4f}) (size {d} {d}) (drill {d}) '
            f'(layers "*.Cu" "*.Mask"))')


def smd(num, x, y, w, h):
    return (f'  (pad "{num}" smd roundrect (at {x:.4f} {y:.4f}) (size {w} {h}) (layers "F.Cu" "F.Paste" "F.Mask") '
            f'(roundrect_rratio 0.1))')


def line(x0, y0, x1, y1, layer, w=0.12):
    return f'  (fp_line (start {x0} {y0}) (end {x1} {y1}) (stroke (width {w}) (type solid)) (layer "{layer}"))'


def rect(x0, y0, x1, y1, layer, w=0.05):
    return "\n".join([line(x0, y0, x1, y0, layer, w), line(x1, y0, x1, y1, layer, w), line(x1, y1, x0, y1, layer, w),
                      line(x0, y1, x0, y0, layer, w)])


def hotswap(name, stab):
    m = -1   # mirrored in x: the flip onto the bottom puts everything back
    items = [npth(0, 0, 4.0), npth(m * -3.81, -2.54, 3.05), npth(m * 2.54, -5.08, 3.05), npth(-5.08, 0, 1.75),
             npth(5.08, 0, 1.75),
             smd("1", m * -7.085, -2.54, 2.55, 2.5), smd("2", m * 5.842, -5.08, 2.55, 2.5)]
    # socket body (Kailh: about 11 x 5.6 plus the two terminals) for the courtyard / fab drawing
    items.append(rect(m * -8.6, -6.6, m * 7.4, -1.0, "F.CrtYd"))
    items.append(rect(m * -5.4, -6.4, m * 5.0, -1.2, "F.Fab", 0.1))
    items.append(rect(-7.0, -7.0, 7.0, 7.0, "Dwgs.User", 0.1))          # switch body outline (top), for reference
    if stab:
        for sx in (-1, 1):
            items += [npth(sx * 11.938, -6.985, 3.05), npth(sx * 11.938, 8.255, 4.0)]
    body = "\n".join(items)
    txt = f"""(footprint "{name}"
  (version 20240108)
  (generator "keypad_gen")
  (layer "F.Cu")
  (descr "Cherry MX plate-mount switch with Kailh CPG151101S11 hot-swap socket{' and Cherry 2u stabilizer holes' if stab else ''}. Drawn mirrored: place flipped onto the bottom.")
  (attr smd)
  (fp_text reference "REF**" (at 0 -8.2) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (fp_text value "{name}" (at 0 9.5) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
{body}
)
"""
    (OUT / f"{name}.kicad_mod").write_text(txt)


def tht_row(name, n, labels=None):
    items = []
    for i in range(n):
        shape = "rect" if i == 0 else "circle"
        items.append(f'  (pad "{i + 1}" thru_hole {shape} (at 0 {i * 2.54:.2f}) (size 1.7 1.7) (drill 1.0) '
                     f'(layers "*.Cu" "*.Mask"))')
    body = "\n".join(items)
    txt = f"""(footprint "{name}"
  (version 20240108)
  (generator "keypad_gen")
  (layer "F.Cu")
  (descr "{n} plated holes, 2.54 mm pitch, for soldered wires or a 2.54 mm header")
  (attr through_hole)
  (fp_text reference "REF**" (at 0 -2.2) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (fp_text value "{name}" (at 0 {n * 2.54:.2f}) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
{rect(-1.3, -1.3, 1.3, (n - 1) * 2.54 + 1.3, "F.CrtYd")}
{body}
)
"""
    (OUT / f"{name}.kicad_mod").write_text(txt)


OUT.mkdir(exist_ok=True)
hotswap("MX_Hotswap_1u", False)
hotswap("MX_Hotswap_2u", True)
tht_row("Holes_1x14", 14)
tht_row("Holes_1x05", 5)
print("wrote", sorted(p.name for p in OUT.iterdir()))


def strip_blocks(txt, head):
    """Remove every top-level-in-footprint block starting with `(head` (paren matched)."""
    out, i = [], 0
    while True:
        j = txt.find("(" + head, i)
        if j < 0:
            out.append(txt[i:])
            return "".join(out)
        out.append(txt[i:j])
        depth, k = 0, j
        while True:
            if txt[k] == "(":
                depth += 1
            elif txt[k] == ")":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        i = k + 1


# KiCad's Pico THT footprint minus its keep-out zones and courtyard: on this board the Pico hangs under the sockets
# on its own headers, so neither applies (they blocked the router)
src = Path.home() / "Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/Module.pretty/RaspberryPi_Pico_Common_THT.kicad_mod"
if src.exists():
    txt = strip_blocks(src.read_text(), "zone")
    import re
    txt = re.sub(r'\(layer "F\.CrtYd"\)', '(layer "Dwgs.User")', txt)
    txt = txt.replace('(footprint "RaspberryPi_Pico_Common_THT"', '(footprint "Pico_Hanging_THT"', 1)
    (OUT / "Pico_Hanging_THT.kicad_mod").write_text(txt)
    print("wrote Pico_Hanging_THT", txt.count("(pad "), "pads")


# The RP2350 regulator parts with Raspberry Pi's pad geometry (their Minimal design R4): the copied VREG_LX pour
# runs between the pads of C6 / C7, under their bodies, which KiCad's 0402 (pads 0.21 mm apart inside) leaves no
# room for; their "wide" 0402 has 0.47 x 0.55 pads at +-0.515. L1 likewise: 0.7 x 1.7 pads at +-0.7, pad 1 marked
# (the AOTA-B201610S3R3-101-T's polarity dot side: the +1V1 end).
def two_pad(name, descr, dx, w, h, crt, body, dot=False):
    rr = '(roundrect_rratio 0.25)'
    pads = "\n".join(f'  (pad "{n}" smd roundrect (at {x:.3f} 0) (size {w} {h}) (layers "F.Cu" "F.Paste" "F.Mask") {rr})'
                     for n, x in (("1", -dx), ("2", dx)))
    mark = (f'  (fp_circle (center {-dx - w / 2 - 0.35:.3f} {-h / 2:.3f}) (end {-dx - w / 2 - 0.25:.3f} {-h / 2:.3f}) '
            f'(stroke (width 0.1) (type solid)) (fill solid) (layer "F.SilkS"))') if dot else ""
    txt = f"""(footprint "{name}"
  (version 20240108)
  (generator "keypad_gen")
  (layer "F.Cu")
  (descr "{descr}")
  (attr smd)
  (fp_text reference "REF**" (at 0 -1.4) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))
  (fp_text value "{name}" (at 0 1.4) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))
{rect(-body[0] / 2, -body[1] / 2, body[0] / 2, body[1] / 2, "F.Fab", 0.1)}
{rect(-crt[0] / 2, -crt[1] / 2, crt[0] / 2, crt[1] / 2, "F.CrtYd")}
{mark}
{pads}
)
"""
    (OUT / f"{name}.kicad_mod").write_text(txt)


two_pad("C_0402_RPi_Wide", "0402 capacitor, Raspberry Pi RP2350 Minimal 'capc1005x50_wide' pads (0.47 x 0.55 at +-0.515)",
        0.515, 0.47, 0.55, (1.7, 0.9), (1.0, 0.5))
two_pad("L_AOTA-B201610S_RPi", "Abracon AOTA-B201610S3R3-101-T 2016 inductor, Raspberry Pi RP2350 Minimal pads "
        "(0.7 x 1.7 at +-0.7); dot = pad 1 = the part's polarity dot", 0.7, 0.7, 1.7, (2.6, 2.1), (2.0, 1.6), dot=True)
print("wrote C_0402_RPi_Wide, L_AOTA-B201610S_RPi")
