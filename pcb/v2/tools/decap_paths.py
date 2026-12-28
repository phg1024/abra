"""Copper path from each U1 +3V3 / +1V1 pin to its nearest capacitor, along tracks and vias (not straight-line):
the measure Codex used for the C13 / C15 findings (12-01, 12-03).
  KiCad python tools/decap_paths.py out/keypad.kicad_pcb
Tracks are split where another track's end lands on them; a via joins its point on every layer; a pad joins every
track end inside it on its layer. Via barrels count 0, pads count 0 (pad to pad centre to track end)."""
import heapq
import math
import sys
from collections import defaultdict

import pcbnew as P

b = P.LoadBoard(sys.argv[1])
m = P.ToMM
NETS = ("+3V3", "+1V1")
OX, OY = 150, 100.05


def key(x, y, layer):
    return (round(x, 3), round(y, 3), layer)


for netname in NETS:
    g = defaultdict(list)

    def edge(a, c, w):
        g[a].append((c, w))
        g[c].append((a, w))

    segs = []
    vias = []
    for t in b.GetTracks():
        if t.GetNetname() != netname:
            continue
        if isinstance(t, P.PCB_VIA):
            vias.append((m(t.GetPosition().x), m(t.GetPosition().y)))
        else:
            segs.append((m(t.GetStart().x), m(t.GetStart().y), m(t.GetEnd().x), m(t.GetEnd().y), t.GetLayer()))
    pts = defaultdict(set)          # layer -> points that must split segments
    for x0, y0, x1, y1, L in segs:
        pts[L].update({(x0, y0), (x1, y1)})
    for vx, vy in vias:
        for L in (P.F_Cu, P.In1_Cu, P.In2_Cu, P.B_Cu):
            pts[L].add((vx, vy))
    for x0, y0, x1, y1, L in segs:
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        on = [(0.0, x0, y0), (ln, x1, y1)]
        for px, py in pts[L]:
            if ln < 1e-6:
                break
            s = ((px - x0) * dx + (py - y0) * dy) / ln
            if 1e-4 < s < ln - 1e-4 and abs((px - x0) * dy - (py - y0) * dx) / ln < 0.005:
                on.append((s, px, py))
        on.sort()
        for (s0, ax, ay), (s1, cx, cy) in zip(on, on[1:]):
            edge(key(ax, ay, L), key(cx, cy, L), s1 - s0)
    for vx, vy in vias:
        ks = [key(vx, vy, L) for L in (P.F_Cu, P.In1_Cu, P.In2_Cu, P.B_Cu)]
        for k_ in ks[1:]:
            edge(ks[0], k_, 0.0)
    pads = {}
    for fp in b.GetFootprints():
        for q in fp.Pads():
            if q.GetNetname() != netname:
                continue
            name = f"{fp.GetReference()}.{q.GetNumber()}"
            node = ("pad", name)
            pads[name] = q
            cx, cy = m(q.GetPosition().x), m(q.GetPosition().y)
            for n in list(g):
                if n[0] == "pad":
                    continue
                if q.IsOnLayer(n[2]) and q.HitTest(P.VECTOR2I(P.FromMM(n[0]), P.FromMM(n[1]))):
                    edge(node, n, math.hypot(n[0] - cx, n[1] - cy))

    def dist_from(src):
        d = {src: 0.0}
        h = [(0.0, 0, src)]
        i = 0
        while h:
            dd, _, n = heapq.heappop(h)
            if dd > d.get(n, 1e9):
                continue
            for c, w in g[n]:
                nd = dd + w
                if nd < d.get(c, 1e9):
                    d[c] = nd
                    i += 1
                    heapq.heappush(h, (nd, i, c))
        return d

    caps = sorted(p for p in pads if p.startswith("C"))
    for pin in sorted((p for p in pads if p.startswith("U1.")), key=lambda s: int(s.split(".")[1])):
        d = dist_from(("pad", pin))
        best = sorted((d.get(("pad", c), 1e9), c) for c in caps)[:2]
        print(f"{netname:5s} {pin:6s} nearest cap by copper: " +
              ", ".join(f"{c} {v:.2f} mm" for v, c in best if v < 1e8))
