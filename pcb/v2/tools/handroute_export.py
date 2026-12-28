# dump obstacle polygons (flat mm) per copper layer for a hand route of one net
import pcbnew as P, json, sys
b = P.LoadBoard(sys.argv[1]); NET = sys.argv[2]; out = sys.argv[3]
OX, OY = 150, 100.05
LAY = {"F.Cu": P.F_Cu, "In1.Cu": P.In1_Cu, "In2.Cu": P.In2_Cu, "B.Cu": P.B_Cu}
def polys(ps):
    res = []
    for i in range(ps.OutlineCount()):
        o = ps.Outline(i)
        res.append([(P.ToMM(o.CPoint(j).x) - OX, OY - P.ToMM(o.CPoint(j).y)) for j in range(o.PointCount())])
    return res
D = {k: [] for k in LAY}; tgt = {}; holes = []
for f in b.GetFootprints():
    for q in f.Pads():
        if q.HasHole():
            ps = P.SHAPE_POLY_SET(); q.TransformHoleToPolygon(ps, 0, P.FromMM(0.005), P.ERROR_OUTSIDE); holes += polys(ps)
        for k, L in LAY.items():
            if not q.IsOnLayer(L) and not q.HasHole():
                continue
            ps = P.SHAPE_POLY_SET()
            if q.IsOnLayer(L):
                q.TransformShapeToPolygon(ps, L, 0, P.FromMM(0.005), P.ERROR_OUTSIDE)
            elif q.HasHole():   # hole through an inner / other layer (NPTH or unflashed)
                q.TransformHoleToPolygon(ps, 0, P.FromMM(0.005), P.ERROR_OUTSIDE)
            if q.GetNetname() == NET:
                tgt.setdefault(f"{f.GetReference()}.{q.GetNumber()}", {})[k] = polys(ps)
            else:
                D[k] += polys(ps)
for t in b.GetTracks():
    if t.GetNetname() == NET:
        continue
    for k, L in LAY.items():
        if t.IsOnLayer(L):
            ps = P.SHAPE_POLY_SET(); t.TransformShapeToPolygon(ps, L, 0, P.FromMM(0.005), P.ERROR_OUTSIDE); D[k] += polys(ps)
for z in b.Zones():
    for k, L in LAY.items():
        if not z.IsOnLayer(L):
            continue
        if z.GetIsRuleArea():
            if z.GetDoNotAllowTracks() or z.GetDoNotAllowVias():
                D[k] += polys(z.Outline())
        elif z.GetNetname() not in ("GND", NET):
            D[k] += polys(z.Outline())
edge = []
for d in b.GetDrawings():
    if d.GetLayer() == P.Edge_Cuts:
        ps = P.SHAPE_POLY_SET(); d.TransformShapeToPolygon(ps, P.Edge_Cuts, 0, P.FromMM(0.005), P.ERROR_OUTSIDE); edge += polys(ps)
bo = b.GetBoardEdgesBoundingBox()
vias = sorted({(round(P.ToMM(v.GetWidth()), 3), round(P.ToMM(v.GetDrill()), 3)) for v in b.GetTracks() if v.GetClass() == "PCB_VIA" and v.GetNetname() != "GND"})
json.dump({"obs": D, "holes": holes, "tgt": tgt, "edge": edge, "vias": vias,
           "bbox": [P.ToMM(bo.GetLeft()) - OX, OY - P.ToMM(bo.GetBottom()), P.ToMM(bo.GetRight()) - OX, OY - P.ToMM(bo.GetTop())]}, open(out, "w"))
print("ok", {k: len(v) for k, v in D.items()}, list(tgt), vias)
