"""How much of the crystal lines' footprint the inner GND pours cover (In1, In2), per board: Codex 12-03 found the
ROW0-3 vias moved 0.25 mm out notching both pours under XIN's run.
  KiCad python tools/xin_ground.py BOARD [BOARD ...]
For each crystal net the tracks are grown by 0.2 mm each side (the strip a ground reference should cover); printed is
that strip's area and the part of it with no GND copper on each inner layer."""
import sys

import pcbnew as P

NETS = ("XIN", "XOUT", "XTAL_O")
GROW = 0.2

for path in sys.argv[1:]:
    b = P.LoadBoard(path)
    P.ZONE_FILLER(b).Fill(b.Zones())
    out = []
    for net in NETS:
        strip = P.SHAPE_POLY_SET()
        for t in b.GetTracks():
            if t.GetNetname() == net and t.GetClass() == "PCB_TRACK":
                t.TransformShapeToPolygon(strip, t.GetLayer(), P.FromMM(GROW), P.FromMM(0.005), P.ERROR_OUTSIDE)
        strip.Simplify()
        area = strip.Area() / 1e12
        res = [f"{net} strip {area:.3f} mm2"]
        for L in (P.In1_Cu, P.In2_Cu):
            gnd = P.SHAPE_POLY_SET()
            for z in b.Zones():
                if not z.GetIsRuleArea() and z.GetNetname() == "GND" and z.IsOnLayer(L):
                    gnd.Append(z.GetFilledPolysList(L))
            gnd.Simplify()
            miss = strip.CloneDropTriangulation()
            miss.BooleanSubtract(gnd)
            res.append(f"{b.GetLayerName(L)} uncovered {miss.Area() / 1e12:.4f} mm2")
        out.append(", ".join(res))
    print(path)
    for line in out:
        print("  ", line)
