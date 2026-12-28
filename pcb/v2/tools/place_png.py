#!/usr/bin/env python3
"""Placement drawing for review: pcb/v2/out/board.json -> pcb/v2/out/placement.png. Seen from the TOP (bottom-side
parts drawn as if the board were clear), keys / knob / screen module dashed for context, parts coloured by group."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Circle, Polygon, Rectangle

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE.parent.parent / "cad" / "v2"))
import layout as L  # noqa: E402

FONT = sys.argv[1] if len(sys.argv) > 1 else None
if FONT:
    font_manager.fontManager.addfont(FONT)
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=FONT).get_name()
import os  # noqa: E402
OUTD = Path(os.environ.get("V2OUT", HERE / "out"))
plt.rcParams["axes.unicode_minus"] = False
d = json.loads((OUTD / "board.json").read_text())

GROUPS = [   # (label, colour, test)
    ("主控 RP2350A + 闪存 + 晶振 + 稳压", "#d1495b", lambda r: r[:1] in "UYLJT" and r in
     ("U1", "U2", "U3", "Y1", "L1", "JP1", "JP2", "TP1", "TP2") or r in
     ("R3", "R4", "R5", "R6", "R7", "R9", "R10", "R11", "C2", "C3", "C31", "C32") or
     (r[0] == "C" and r[1:].isdigit() and (10 <= int(r[1:]) < 30 or 60 <= int(r[1:]) < 70 or r == "C30"))),
    ("USB-C + 静电保护", "#00798c", lambda r: r in ("J1", "U4", "R1", "R2", "C1")),
    ("热插拔座", "#8e7dbe", lambda r: r.startswith("SW") and r != "SW16"),
    ("矩阵二极管", "#edae49", lambda r: r[0] == "D" and r[1:].isdigit() and 21 <= int(r[1:]) <= 35),
    ("灯 SK6812MINI-E + 电容", "#66a182", lambda r: (r[0] == "D" and r[1:].isdigit() and int(r[1:]) <= 15) or
     (r[0] == "C" and r[1:].isdigit() and 40 <= int(r[1:]) < 60) or r in ("U5", "C4", "R8", "C5")),
    ("麦克风（背面，孔朝上）", "#2e4057", lambda r: r in ("U6", "C6")),
    ("编码器 EC11（正面）", "#f58a07", lambda r: r == "SW16"),
    ("接线焊盘一排 15 个（光敏管 | 屏 | 开关、状态灯）", "#5c5c5c", lambda r: r == "J2"),
    ("屏幕稳压 + 光敏管、状态灯电阻", "#c05c9c", lambda r: r in ("U7", "C7", "C8", "R12", "R13")),
    ("安装孔 M2", "#999999", lambda r: r.startswith("H")),
]

fig, ax = plt.subplots(figsize=(13, 13.5), dpi=150)
ax.set_aspect("equal")
ax.add_patch(Polygon(d["outline"], closed=True, fc="#f3efe2", ec="#333", lw=1.5, zorder=0))
# context: switch housings, knob, screen module behind the board
for r, c, x, y, u in L.keys():
    w = 14 + (u - 1) * L.PITCH
    ax.add_patch(Rectangle((x - w / 2, y - 7), w, 14, fill=False, ls="--", ec="#bbb", lw=0.8, zorder=1))
    ax.text(x, y + 4.6, L.LABELS[(r, c)], ha="center", va="center", fontsize=9, color="#999", zorder=1)
ax.add_patch(Circle(L.KNOB_C, L.KNOB_D / 2, fill=False, ls="--", ec="#f58a07", lw=1.0, zorder=1))
ax.text(L.KNOB_C[0] + 18.5, L.KNOB_C[1] - 12.0, "旋钮\n30 mm", ha="left", fontsize=9, color="#f58a07")
# the 2.4" module (HS24S010B) behind the board, header end on the right (12-03): board 72.26 x 43.00, active area
# centred on the case, 9.03 from the header end
MX1 = 48.96 / 2 + 9.03
MY0 = L.KEYS_BACK + L.SCR_GAP
ax.add_patch(Rectangle((MX1 - 72.26, MY0), 72.26, 43.0, fill=False, ls=":", ec="#888", lw=1.0, zorder=1))
ax.add_patch(Rectangle((-48.96 / 2, MY0 + 43.0 / 2 - 36.72 / 2), 48.96, 36.72, fc="#eee", ec="#aaa", lw=0.6, zorder=1))
ax.text(0, MY0 + 21.5, "2.4 寸屏模块（在主板后面，不在板上）", ha="center", va="center", fontsize=11, color="#888")
ax.add_patch(Rectangle((MX1 - 2.0 - 1.0, MY0 + 43.0 - 10.0 - 9 * 2.54 - 1.0), 2.0, 9 * 2.54 + 2.0, fc="#ddd",
                       ec="#888", lw=0.6))
ax.text(MX1 - 5.0, MY0 + 21.5, "屏幕排针", rotation=90, ha="center", va="center", fontsize=8, color="#777")
for side_x, txt in ((-40.4, "光敏管"), (40.4, "开关 / 状态灯")):
    ax.text(side_x, MY0 + 2.5, txt, ha="center", va="bottom", fontsize=8, color="#777")

used = set()
for p in d["parts"]:
    for label, col, test in GROUPS:
        if test(p["ref"]):
            x0, x1, y0, y1 = p["box"]
            if p["ref"].startswith("SW") and p["ref"] != "SW16":   # the socket only (its box includes the holes)
                pass
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=col, ec="none" if p["bottom"] else "k",
                                   alpha=0.55 if p["bottom"] else 0.35, lw=0.8, zorder=3))
            used.add(label)
            break
for ref, txt in (("U1", "RP2350A"), ("U2", "闪存"), ("Y1", "晶振"), ("U3", "稳压"), ("J1", "USB-C"), ("U6", "麦克风"),
                 ("U5", "电平\n转换"), ("J2", "接线焊盘（一排）"), ("U7", "屏稳压"), ("U4", "ESD")):
    p = next(q for q in d["parts"] if q["ref"] == ref)
    x0, x1, y0, y1 = p["box"]
    ax.text((x0 + x1) / 2, (y0 + y1) / 2 if ref != "J2" else y0 - 2.2, txt, ha="center", va="center",
            fontsize=9 if ref not in ("U1",) else 10, weight="bold", zorder=5)
handles = [Rectangle((0, 0), 1, 1, fc=c, alpha=0.6) for l, c, _ in GROUPS if l in used]
ax.legend(handles, [l for l, c, _ in GROUPS if l in used], loc="upper left", bbox_to_anchor=(0.0, -0.02), ncol=3,
          fontsize=10, frameon=False)
ax.set_xlim(-60, 58)
ax.set_ylim(-47, 103)
ax.set_title("Agent keypad v2 主板：元件摆放（从上往下看，背面零件透视画出；虚线是键、旋钮、屏幕的位置）\n"
             f"板子 {L.PCB_X[1] - L.PCB_X[0]:.0f} × {L.PCB_Y[1] - L.PCB_Y[0]:.1f} mm，4 层，零件全在背面一次贴完；"
             "还没布线", fontsize=12)
ax.set_xlabel("mm")
fig.tight_layout()
fig.savefig(OUTD / "placement.png")
print("saved", OUTD / "placement.png")
