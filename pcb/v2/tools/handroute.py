# grid A* for one 2-pin net over F / In2 / B (In1 = GND plane), any-angle string-pulled after
import json, sys, heapq, math, numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
J = json.load(open(sys.argv[1])); A, Bn = sys.argv[2], sys.argv[3]; out = sys.argv[4]
X0, Y0, X1, Y1 = [float(v) for v in sys.argv[5].split(",")]
G = 0.05; CL = float(sys.argv[6]) if len(sys.argv) > 6 else 0.15; TW, VD = 0.15, 0.45
W, H = int((X1 - X0) / G) + 1, int((Y1 - Y0) / G) + 1
def rast(polys):
    im = Image.new("1", (W, H), 0); d = ImageDraw.Draw(im)
    for p in polys:
        if len(p) > 2:
            d.polygon([((x - X0) / G, (y - Y0) / G) for x, y in p], fill=1, outline=1)
    return np.array(im, bool)
def disk(r):
    n = int(math.ceil(r / G)); yy, xx = np.mgrid[-n:n + 1, -n:n + 1]; return (xx * xx + yy * yy) * G * G <= r * r + 1e-9
RL = ["F.Cu", "In2.Cu", "B.Cu"]
raw = {k: rast(J["obs"][k]) for k in ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]}
edge = np.zeros((H, W), bool)
# outside-board: the board outline polygons as filled area (first, largest); copper-edge 0.3
inside = rast(J["edge"]) if J["edge"] else np.ones((H, W), bool)
if inside.sum() < 0.3 * W * H:   # edge polys are thin strokes: fill by flood from a known inside point
    lab, _ = ndimage.label(~inside); c = lab[int((0 - Y0) / G), int((0 - X0) / G)]; inside = lab == c
blk_e = ndimage.binary_dilation(~inside, disk(0.3 + TW / 2))
hol = rast(J["holes"])
tr = {k: ndimage.binary_dilation(raw[k], disk(CL + TW / 2)) | blk_e | ndimage.binary_dilation(hol, disk(0.25 + TW / 2)) for k in RL}
vb = blk_e | ndimage.binary_dilation(hol, disk(0.25 + VD / 2))
for k in raw:
    vb |= ndimage.binary_dilation(raw[k], disk(CL + VD / 2))
vb |= ndimage.binary_dilation(~inside, disk(0.3 + VD / 2))
def cells(polys):
    m = rast(polys); return list(zip(*np.nonzero(m)))
S = [(2, r, c) for r, c in cells(J["tgt"][A]["B.Cu"])]; T = set((2, r, c) for r, c in cells(J["tgt"][Bn]["B.Cu"]))
for L, r, c in S: tr[RL[L]][r, c] = False
for L, r, c in T: tr[RL[L]][r, c] = False
ty = np.mean([t[1] for t in T]); tx = np.mean([t[2] for t in T])
VC = 2.0 / G   # a via costs 2 mm
h = lambda r, c: math.hypot(r - ty, c - tx)
D8 = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
g = {}; prev = {}; pq = []
for s in S:
    g[s] = 0; heapq.heappush(pq, (h(s[1], s[2]), 0, s))
end = None; n = 0
while pq:
    f, gc, u = heapq.heappop(pq)
    if gc > g.get(u, 1e18): continue
    n += 1
    if u in T: end = u; break
    L, r, c = u
    nb = []
    for dr, dc, w in D8:
        rr, cc = r + dr, c + dc
        if 0 <= rr < H and 0 <= cc < W and not tr[RL[L]][rr, cc]:
            if w > 1 and (tr[RL[L]][r + dr, c] or tr[RL[L]][r, c + dc]): continue
            nb.append(((L, rr, cc), w))
    if not vb[r, c]:
        for L2 in range(3):
            if L2 != L and not tr[RL[L2]][r, c]: nb.append(((L2, r, c), VC))
    for v, w in nb:
        ng = gc + w
        if ng < g.get(v, 1e18):
            g[v] = ng; prev[v] = u; heapq.heappush(pq, (ng + h(v[1], v[2]), ng, v))
print("expanded", n, "found", end is not None)
if end is None: sys.exit(1)
path = [end]
while path[-1] in prev: path.append(prev[path[-1]])
path.reverse()
# split into layer runs; string-pull each run (line of sight on the layer's track mask)
def los(L, a, b):
    (r0, c0), (r1, c1) = a, b; k = int(max(abs(r1 - r0), abs(c1 - c0)) * 2) + 1
    for i in range(k + 1):
        t = i / k; rr = r0 + (r1 - r0) * t; cc = c0 + (c1 - c0) * t
        for r_ in (math.floor(rr), math.ceil(rr)):
            for c_ in (math.floor(cc), math.ceil(cc)):
                if tr[RL[L]][r_, c_]: return False
    return True
runs = []; cur = [path[0]]
for p in path[1:]:
    if p[0] != cur[-1][0]: runs.append(cur); cur = [p]
    else: cur.append(p)
runs.append(cur)
segs, vias = [], []
for i, run in enumerate(runs):
    L = run[0][0]; pts = [(p[1], p[2]) for p in run]; keep = [pts[0]]; j = 0
    while j < len(pts) - 1:
        k = len(pts) - 1
        while k > j + 1 and not los(L, pts[j], pts[k]): k -= 1
        keep.append(pts[k]); j = k
    xy = [(X0 + c * G, Y0 + r * G) for r, c in keep]
    for a, b in zip(xy, xy[1:]): segs.append((RL[L], a, b))
    if i < len(runs) - 1: vias.append(xy[-1])
ln = sum(math.dist(a, b) for _, a, b in segs)
print(f"{len(segs)} segments, {len(vias)} vias, {ln:.1f} mm; layers", [RL[r[0][0]] for r in runs])
json.dump({"segs": segs, "vias": vias}, open(out, "w"))
