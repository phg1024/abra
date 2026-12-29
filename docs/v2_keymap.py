import sys, json, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import FancyBboxPatch, Circle, Rectangle
FONT = '/System/Library/Fonts/Hiragino Sans GB.ttc'
fm.fontManager.addfont(FONT); plt.rcParams['font.family'] = fm.FontProperties(fname=FONT).get_name()
info = json.load(open(sys.argv[1])); out = sys.argv[2]
P = 19.05; CAP = 18.0
# label, what it does, LED hint colour
F = {
 '1': ('1', '会话 1', '#47A3FB'), '2': ('2', '会话 2', '#47A3FB'), '3': ('3', '会话 3', '#47A3FB'), '4': ('4', '会话 4', '#47A3FB'),
 '5': ('5', '会话 5', '#47A3FB'), '6': ('6', '会话 6', '#47A3FB'), '7': ('7', '会话 7', '#47A3FB'), '8': ('8', '会话 8', '#47A3FB'),
 'Esc': ('Esc', 'Esc 键', '#B4B4B4'), '打断': ('删除', 'Backspace', '#FF006E'),
 '批准': ('批准', '允许（Tab）', '#28C84B'), '拒绝': ('拒绝', '拒绝（Esc）', '#DC2D28'),
 '下一个': ('空格', 'Space', '#5E5B68'),
 '说话': ('说话', '按住说话（右 Ctrl）', '#AA00FF'), '回车': ('回车', 'Return', '#00B6CB'),
}
fig, ax = plt.subplots(figsize=(15, 13))
X0, X1, Y0, Y1 = -56.025, 56.025, -46.675, 115.775
ax.add_patch(FancyBboxPatch((X0, Y0), X1 - X0, Y1 - Y0, boxstyle='round,pad=0,rounding_size=8', fc='#F4F2EE', ec='#888', lw=1.5))
# screen
ax.add_patch(Rectangle((-36, 75.275 - 24), 72, 48, fc='#2B2B31', ec='#555'))
for i in range(8):
    cx = -36 + 1 + (i % 4) * 17.75; cy = 75.275 + 24 - 1 - (i // 4 + 1) * 23
    ax.add_patch(FancyBboxPatch((cx + .6, cy + .6), 16.2, 21.2, boxstyle='round,pad=0,rounding_size=1.6',
                                fc='#5E5AF0' if i == 2 else '#3A3A42', ec='none'))
    ax.text(cx + 2.2, cy + 18.8, str(i + 1), color='white', fontsize=10, va='top', weight='bold')
ax.text(0, 75.275 - 28.5, '屏幕：总览两排 8 格，正好对着键 1–4 / 5–8', ha='center', fontsize=11, color='#444')
# side strip
ax.text(-40, 107.775, '光敏', ha='center', va='center', fontsize=10, bbox=dict(boxstyle='circle', fc='#F3D36B', ec='#8A6D00'))
ax.text(-24, 107.775, 'Abra', ha='center', va='center', fontsize=11, color='#2050C0', weight='bold')
ax.add_patch(Rectangle((28 - 5, 107.775 - 2.8), 10, 5.6, fc='#F3D36B', ec='#8A6D00')); ax.text(28, 111.8, '麦克风开关', ha='center', va='bottom', fontsize=10)
ax.add_patch(Circle((40, 107.775), 2, fc='#F08080', ec='#844')); ax.text(41, 111.8, '状态灯', ha='center', va='bottom', fontsize=10)
# keys
for k in info['keys']:
    lab, sub, col = F[k['label']]
    w = CAP + (k['u'] - 1) * P
    x, y = k['x'] - w / 2, k['y'] - CAP / 2
    ax.add_patch(FancyBboxPatch((x, y), w, CAP, boxstyle='round,pad=0,rounding_size=2', fc='white', ec=col, lw=3))
    ax.text(k['x'], k['y'] + 3.2, lab, ha='center', va='center', fontsize=17 if len(lab) <= 3 else 14, weight='bold', color='#17142B')
    ax.text(k['x'], k['y'] - 4.2, sub, ha='center', va='center', fontsize=8.5 if k['u'] == 1 else 10, color='#555', wrap=True)
# knob
kx, ky = info['knob_c']
ax.add_patch(Circle((kx, ky), 15, fc='#F7CC0A', ec='#8A6D00')); ax.add_patch(Circle((kx, ky), 11.5, fc='#1E46E6', ec='#102A90'))
ax.text(kx, ky + 2, '旋钮', ha='center', va='center', color='white', fontsize=14, weight='bold')
ax.text(kx, ky - 4, 'SW16', ha='center', va='center', color='#CCD', fontsize=9)
# legend panel
T = [
 ('会话键 1–8', '按一下：放大看这个会话；再按一下：回总览。灯色 = 会话状态（琥珀=等你，蓝=进行中，紫=完成，暗紫=看过，橙红=出错）。'),
 ('有选项时', '键 1–4 选对应选项（键灯换成选项颜色，选中的最亮），回车确认；批准 / 拒绝 = 允许 / 拒绝。权限请求必须先选一项，单按回车不算数。'),
 ('旋钮', '转：总览里换选中的会话；放大页里上下滚动；有选项时在选项间移动。\n短按：进入选中的会话 / 回总览（有选项时 = 确认选中的这一项）。长按：翻到下一页会话。'),
 ('说话（2u）', '按住 = 右 Control，Cadabra 录音。状态灯在麦克风开关打开时亮。说话键平时紫色呼吸，按住常亮；麦克风开关关时停在暗紫。'),
 ('没连 Mac 时', '1–8 打数字，批准 = Tab，拒绝 / Esc = Escape，删除 = Backspace，空格 = Space，回车 = Return，说话 = 右 Control；旋钮当鼠标滚轮。'),
]
y = 112
for h, t in T:
    ax.text(62, y, h, fontsize=13, weight='bold', color='#17142B', va='top')
    import textwrap
    lines = []
    for para in t.split('\n'): lines += textwrap.wrap(para, 30)
    ax.text(62, y - 5.5, '\n'.join(lines), fontsize=11, color='#333', va='top', linespacing=1.5)
    y -= 9 + 5.2 * len(lines)
ax.set_xlim(X0 - 4, 150); ax.set_ylim(Y0 - 4, Y1 + 8); ax.set_aspect('equal'); ax.axis('off')
ax.set_title('Abra v2 键位图（3.5 寸版，固件 0.68，俯视）', fontsize=18, pad=12)
fig.savefig(out, dpi=130, bbox_inches='tight', facecolor='white')
