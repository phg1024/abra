import pcbnew as P, json, sys
b = P.LoadBoard(sys.argv[1]); J = json.load(open(sys.argv[2])); NET = sys.argv[3]
OX, OY = 150, 100.05
K = lambda x, y: P.VECTOR2I(P.FromMM(x + OX), P.FromMM(OY - y))
net = b.FindNet(NET); LY = {"F.Cu": P.F_Cu, "In2.Cu": P.In2_Cu, "B.Cu": P.B_Cu}
for L, a, c in J["segs"]:
    t = P.PCB_TRACK(b); t.SetStart(K(*a)); t.SetEnd(K(*c)); t.SetWidth(P.FromMM(0.15)); t.SetLayer(LY[L]); t.SetNet(net); t.SetLocked(True); b.Add(t)
for x, y in J["vias"]:
    v = P.PCB_VIA(b); v.SetPosition(K(x, y)); v.SetWidth(P.FromMM(0.45)); v.SetDrill(P.FromMM(0.3)); v.SetNet(net); v.SetLocked(True); b.Add(v)
P.ZONE_FILLER(b).Fill(b.Zones())
b.Save(sys.argv[1]); print("added", len(J["segs"]), "tracks", len(J["vias"]), "vias")
