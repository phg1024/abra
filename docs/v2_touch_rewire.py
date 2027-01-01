import sys
from PIL import Image, ImageDraw, ImageFont
out = sys.argv[1]
W, H = 1500, 1290
im = Image.new('RGB', (W, H), '#FBFAF7'); d = ImageDraw.Draw(im)
FP = '/System/Library/Fonts/STHeiti Medium.ttc'
def F(n): return ImageFont.truetype(FP, n)
INK = '#1E1E22'; MUTED = '#8A8696'; GREY = '#B9B6C2'
NEW = '#E8590C'; VCC = '#D6336C'; GND = '#2B2B31'; TOUCH = '#1971C2'
d.text((40, 28), 'v2.1 = v2 加触摸改线：屏幕那头动 4 处，板子不动', font=F(40), fill=INK)
d.text((40, 84), '灰线 = 不变；彩色 = 要改的。改完就是 v2.1：先退出 Abra，再用  sh firmware/build.sh v2.1 flash  刷它自己的固件。', font=F(22), fill=MUTED)

# J2 column (left)
J2 = [(1, '+3V3', '光敏'), (2, 'ALS', '光敏'), (4, 'GND', ''), (5, '+3V3_LCD', ''), (6, 'LCD_SCK', 'GP22'),
      (7, 'LCD_MOSI', 'GP23'), (8, 'GP21', '原 LCD_RST'), (9, 'LCD_DC', 'GP24'), (10, 'GP19', '原 LCD_CS'),
      (11, 'LCD_BL', 'GP25'), (12, '+3V3_LCD', '原来留空'), (14, 'MIC_SW', '开关'), (15, 'GND', '开关'),
      (16, 'STAT_LED', '状态灯'), (17, 'GND', '状态灯')]
SCR = [(1, 'VCC'), (2, 'GND'), (3, 'CS'), (4, 'RST'), (5, 'DC'), (6, 'MOSI'), (7, 'SCK'), (8, 'LED'),
       (9, 'MISO'), (10, 'CTP_SCL'), (11, 'CTP_RST'), (12, 'CTP_SDA'), (13, 'CTP_INT'), (14, 'SD_CS')]
y0, P = 180, 56
jx, sx = 330, 1060
d.text((jx - 250, y0 - 50), '主板 J2（线排）', font=F(26), fill=INK)
d.text((sx - 10, y0 - 50), '屏幕排针（背面焊点）', font=F(26), fill=INK)
jy = {}
for i, (n, name, note) in enumerate(J2):
    y = y0 + i * P; jy[n] = y
    hot = n in (8, 10, 12)
    d.ellipse((jx - 11, y - 11, jx + 11, y + 11), fill='#C9A227' if not hot else NEW, outline=INK)
    d.text((jx - 30, y - 14), f'J2.{n}', font=F(22), fill=INK, anchor='ra')
    d.text((jx - 110, y - 14), name, font=F(20), fill=NEW if hot else INK, anchor='ra')
    if note: d.text((jx - 250 + 0, y + 2), '', font=F(16), fill=MUTED)
    if note: d.text((jx - 110, y + 12), note, font=F(15), fill=MUTED, anchor='ra')
sy = {}
for i, (n, name) in enumerate(SCR):
    y = y0 + 40 + i * P; sy[n] = y
    d.ellipse((sx - 11, y - 11, sx + 11, y + 11), fill='#C9A227', outline=INK)
    d.text((sx + 118, y - 14), f'{n}  {name}', font=F(22), fill=INK)
    if n == 4: d.text((sx + 300, y - 12), '← 改接 VCC', font=F(19), fill=VCC)
    if n == 3: d.text((sx + 300, y - 12), '← 改接 GND', font=F(19), fill=GND)

def wire(a, b, col, w=5, dash=False):
    (x1, y1), (x2, y2) = a, b
    mx = (x1 + x2) / 2
    pts = []
    for t in range(0, 41):
        u = t / 40
        # cubic bezier
        bx = (1-u)**3*x1 + 3*(1-u)**2*u*mx + 3*(1-u)*u**2*mx + u**3*x2
        by = (1-u)**3*y1 + 3*(1-u)**2*u*y1 + 3*(1-u)*u**2*y2 + u**3*y2
        pts.append((bx, by))
    if dash:
        for k in range(0, len(pts) - 1, 2): d.line(pts[k:k+2], fill=col, width=w)
    else: d.line(pts, fill=col, width=w, joint='curve')

# unchanged screen wires
for jn, sn in [(4, 2), (5, 1), (6, 7), (7, 6), (9, 5), (11, 8)]:
    wire((jx + 11, jy[jn]), (sx - 11, sy[sn]), GREY, 4)
# old wires, crossed out
for jn, sn in [(8, 4), (10, 3)]:
    wire((jx + 11, jy[jn]), (sx - 11, sy[sn]), '#E3DFE8', 3, dash=True)
# new touch wires
wire((jx + 11, jy[8]), (sx - 11, sy[12]), TOUCH, 6)
wire((jx + 11, jy[10]), (sx - 11, sy[10]), TOUCH, 6)
wire((jx + 11, jy[12]), (sx - 11, sy[11]), VCC, 6)
# jumpers on the screen side (right of the pins)
def jumper(a, b, col, x):
    d.line([(sx + 11, sy[a]), (sx + x, sy[a]), (sx + x, sy[b]), (sx + 11, sy[b])], fill=col, width=6)
jumper(2, 3, GND, 45)
jumper(1, 4, VCC, 90)

# legend / steps
L = [('1', '剪断 J2.8 → 屏 4 (RST) 那根线，改接到 屏 12 (CTP_SDA)。', TOUCH),
     ('2', '剪断 J2.10 → 屏 3 (CS) 那根线，改接到 屏 10 (CTP_SCL)。', TOUCH),
     ('3', '屏 4 (RST) 和 屏 1 (VCC) 用一小段带皮的线连起来；屏 3 (CS) 和 屏 2 (GND) 相邻，直接连起来。', VCC),
     ('4', '新加一根：J2.12 (+3V3_LCD，原来留空的那个) → 屏 11 (CTP_RST)，让触摸芯片一直处于工作状态。', VCC)]
yy = y0 + 15 * P + 30
d.text((40, yy - 10), '步骤', font=F(26), fill=INK)
for k, (n, t, c) in enumerate(L):
    y = yy + 34 + k * 40
    d.ellipse((40, y, 68, y + 28), fill=c); d.text((54, y + 14), n, font=F(18), fill='white', anchor='mm')
    d.text((84, y + 1), t, font=F(21), fill=INK)
d.text((40, yy + 34 + 4 * 40 + 6), '不接：屏 9 (MISO)、13 (CTP_INT)、14 (SD_CS)。新线要比原来长约 2 cm（排针 10、12 比 3、4 远）。'
       '改线前先拔 USB；改完先用万用表量 屏 1–4、屏 2–3 都是通的，屏 1–2 不通。', font=F(18), fill=MUTED)
im.save(out)
