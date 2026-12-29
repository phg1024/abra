# The user guide's figures (docs/guide.md): a clean top view with labels, and the light colours.
# Positions come from the 3.5" case (cad/v2-astra/b-relay-35/info.json, cad/v2/layout.py).
# usage: python3 docs/guide_figures.py cad/v2-astra/b-relay-35/info.json docs/guide
import json, sys, os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle

info, out = json.load(open(sys.argv[1])), sys.argv[2]
os.makedirs(out, exist_ok=True)
FONT = '/System/Library/Fonts/Hiragino Sans GB.ttc'
fm.fontManager.addfont(FONT)
plt.rcParams['font.family'] = fm.FontProperties(fname=FONT).get_name()
INK, GREY, LINE, BODY, KEY = '#1D1D1F', '#86868B', '#C7C7CC', '#F5F5F7', '#FFFFFF'
# the light language (docs/visual-language.md)
AMBER, BLUE, VIOLET, RED, IDLE, NIGHT, CARD = '#FF9600', '#3D8BFF', '#A066FF', '#FF5A2A', '#5E5B68', '#121016', '#1C1A22'
LANG = sys.argv[3] if len(sys.argv) > 3 else 'zh'
T = {'zh': {'screen': '屏幕', 'slots': '会话键 1–8', 'esc': 'Esc', 'bs': '删除', 'yes': '批准', 'no': '拒绝',
            'space': '空格', 'talk': '说话', 'enter': '回车', 'knob': '旋钮', 'micsw': '麦克风开关',
            'led': '麦克风指示灯', 'als': '光线感应', 'mic': '麦克风', 'usb': 'USB-C',
            'perm_k': '等你回答\n快闪：\n在键盘上答', 'perm_a': '等你回答\n慢呼吸：\n去 Mac 上答', 'work': '进行中',
            'done': '完成\n看过后变暗', 'err': '出错', 'idle': '空闲'},
     'en': {'screen': 'Screen', 'slots': 'Session keys 1–8', 'esc': 'Esc', 'bs': 'Delete', 'yes': 'Approve',
            'no': 'Deny', 'space': 'Space', 'talk': 'Talk', 'enter': 'Return', 'knob': 'Knob', 'micsw': 'Mic switch',
            'led': 'Mic light', 'als': 'Light sensor', 'mic': 'Microphone', 'usb': 'USB-C',
            'perm_k': 'Waiting for you\nfast blink:\nanswer here', 'perm_a': 'Waiting for you\nslow pulse:\nanswer on the Mac',
            'work': 'Working', 'done': 'Done\ndims once seen', 'err': 'Error', 'idle': 'Idle'}}[LANG]
LAB = {'1': '1', '2': '2', '3': '3', '4': '4', '5': '5', '6': '6', '7': '7', '8': '8', 'Esc': 'esc', '打断': 'bs',
       '批准': 'yes', '拒绝': 'no', '下一个': 'space', '说话': 'talk', '回车': 'enter'}
LIGHT = {'yes': '#28C84B', 'no': '#DC2D28', 'talk': VIOLET, 'enter': '#00B6CB'}

# ---- 1. the keypad from above ----
fig, ax = plt.subplots(figsize=(13, 12))
X0, X1, Y0, Y1 = info['outline']
ax.add_patch(FancyBboxPatch((X0, Y0), X1 - X0, Y1 - Y0, boxstyle='round,pad=0,rounding_size=9', fc=BODY, ec=LINE, lw=1.6))
# the screen: the overview, eight cards in the light language
lw, lh = info['lit']; lx, ly = info['lit_c']
ax.add_patch(FancyBboxPatch((lx - lw / 2 - 2, ly - lh / 2 - 2), lw + 4, lh + 4, boxstyle='round,pad=0,rounding_size=2.5', fc='#000', ec='none'))
ax.add_patch(Rectangle((lx - lw / 2, ly - lh / 2), lw, lh, fc=NIGHT, ec='none'))
cols = [AMBER, BLUE, VIOLET, BLUE, RED, VIOLET, IDLE, BLUE]
cw, ch, g = (lw - 5 * 1.6) / 4, (lh - 3 * 1.6) / 2, 1.6
for i, c in enumerate(cols):
    cx = lx - lw / 2 + g + (i % 4) * (cw + g); cy = ly + lh / 2 - g - (i // 4 + 1) * ch - (i // 4) * g
    sel = i == 0
    ax.add_patch(FancyBboxPatch((cx, cy), cw, ch, boxstyle='round,pad=0,rounding_size=1.4', fc=c if sel else CARD, ec=c, lw=1.0))
    ax.text(cx + 1.6, cy + ch - 1.6, str(i + 1), color=NIGHT if sel else c, fontsize=11, weight='bold', va='top')
    for j, wdt in enumerate((.75, .55, .65)):
        ax.add_patch(Rectangle((cx + 1.6, cy + ch - 9.5 - j * 2.6), (cw - 3.2) * wdt, .9, fc=NIGHT if sel else '#3A3644', ec='none'))
# keys
CAP, P = 18.0, 19.05
for k in info['keys']:
    name = LAB[k['label']]; w = CAP + (k['u'] - 1) * P
    x, y = k['x'] - w / 2, k['y'] - CAP / 2
    ax.add_patch(FancyBboxPatch((x + .5, y - .6), w, CAP, boxstyle='round,pad=0,rounding_size=2.4', fc='#E3E3E8', ec='none'))
    ax.add_patch(FancyBboxPatch((x, y), w, CAP, boxstyle='round,pad=0,rounding_size=2.4', fc=KEY, ec=LINE, lw=1.1))
    txt = name if name.isdigit() else T[name]
    ax.text(k['x'], k['y'], txt, ha='center', va='center', fontsize=17 if name.isdigit() else 12.5, color=INK,
            weight='bold' if name.isdigit() else 'normal')
    if name in LIGHT:
        ax.add_patch(Rectangle((k['x'] - 3, y + 2.2), 6, .9, fc=LIGHT[name], ec='none'))
# knob
kx, ky = info['knob_c']
ax.add_patch(Circle((kx, ky), 15.5, fc='#E3E3E8', ec=LINE, lw=1.1))
ax.add_patch(Circle((kx, ky), 11.8, fc='#3A3A3C', ec='none'))
ax.add_patch(Circle((kx, ky + 8.5), .9, fc='#FFFFFF', ec='none'))
# the strip behind the screen
ax.add_patch(Circle((-40, 107.775), 1.0, fc='#3A3A3C', ec='none'))
ax.text(-24, 107.775, 'Abra', ha='center', va='center', fontsize=12, color='#6E6E73', weight='bold')
ax.add_patch(FancyBboxPatch((28 - 5, 107.775 - 2.2), 10, 4.4, boxstyle='round,pad=0,rounding_size=1', fc='#FFFFFF', ec=LINE, lw=1))
ax.add_patch(FancyBboxPatch((28 + .6, 107.775 - 1.6), 3.6, 3.2, boxstyle='round,pad=0,rounding_size=.6', fc='#3A3A3C', ec='none'))
ax.add_patch(Circle((40, 107.775), 1.6, fc=BLUE, ec='none'))
ax.add_patch(Circle((-19.05, 42.725), .6, fc='#3A3A3C', ec='none'))
ax.add_patch(Rectangle((X1 - .3, 41 - 4.7), 1.6, 9.4, fc='#3A3A3C', ec='none'))

def call(px, py, tx, ty, text, ha='left'):
    ax.plot([px, tx], [py, ty], color=GREY, lw=.8)
    ax.add_patch(Circle((px, py), .55, fc=GREY, ec='none'))
    ax.text(tx + (1.2 if ha == 'left' else -1.2), ty, text, ha=ha, va='center', fontsize=13.5, color=INK)

L, R = X0 - 14, X1 + 14
call(-40, 107.775, L, 124, T['als'], 'right')
call(28, 109.9, 28, 126, T['micsw'], 'left')
call(40, 107.775, R, 116, T['led'])
call(lx + lw / 2, ly + 6, R, 88, T['screen'])
call(-38.1 - 9, 28.575, L, 28.575, T['slots'], 'right')
call(-19.05, 42.725, L, 48, T['mic'], 'right')
call(X1 + 1.3, 41, R, 41, T['usb'])
call(kx + 11.8, ky, R, ky, T['knob'])
ax.set_xlim(X0 - 52, X1 + 52); ax.set_ylim(Y0 - 6, Y1 + 18); ax.set_aspect('equal'); ax.axis('off')
fig.savefig(f'{out}/keypad-{LANG}.png', dpi=140, bbox_inches='tight', facecolor='white')
plt.close(fig)

# ---- 2. what the lights mean ----
items = [(AMBER, T['perm_k'], 'blink'), (AMBER, T['perm_a'], 'pulse'), (BLUE, T['work'], ''),
         (VIOLET, T['done'], ''), (RED, T['err'], ''), (IDLE, T['idle'], '')]
fig, ax = plt.subplots(figsize=(14, 3.1))
for i, (c, t, mode) in enumerate(items):
    x = i * 28
    ax.add_patch(FancyBboxPatch((x - 7, 4), 14, 14, boxstyle='round,pad=0,rounding_size=2.4', fc=KEY, ec=LINE, lw=1.1))
    if mode == 'pulse':
        for r, a in ((6.5, .12), (5.2, .25)):
            ax.add_patch(Circle((x, 11), r, fc=c, ec='none', alpha=a))
    if mode == 'blink':
        for d in (-1, 1):
            ax.plot([x + d * 6.2, x + d * 7.8], [17.2, 18.8], color=c, lw=1.6)
            ax.plot([x + d * 6.2, x + d * 7.8], [4.8, 3.2], color=c, lw=1.6)
    ax.add_patch(Circle((x, 11), 3.6, fc=c, ec='none'))
    ax.text(x, 0, t, ha='center', va='top', fontsize=12.5, color=INK, linespacing=1.5)
ax.set_xlim(-14, 5 * 28 + 14); ax.set_ylim(-15, 20); ax.set_aspect('equal'); ax.axis('off')
fig.savefig(f'{out}/lights-{LANG}.png', dpi=140, bbox_inches='tight', facecolor='white')
