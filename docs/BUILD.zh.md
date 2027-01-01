# 组装一台 Abra

[English](BUILD.md)

从一堆文件到桌上的一台键盘：下单做板、打印外壳、接好侧边零件、烧录固件、装好 Mac 端。零件清单：[BOM.zh.md](BOM.zh.md)。

## 1. 电路板

文件：`pcb/v2/out/jlc/` —— `keypad-gerbers.zip`、`keypad-bom.csv`、`keypad-cpl.csv`（按 JLCPCB 的格式生成；BOM 里的
LCSC 料号就是他们的）。KiCad 板文件是 `pcb/v2/out/keypad.kicad_pcb`，由 `pcb/v2/build.py` 和 `pcb/v2/route.sh` 生成
（KiCad 9 Python，Freerouting 1.9）。没有单独的原理图：网络在 `build.py` 里定义，由 `check_nets.py` 和 `check_power.py`
检查。

下单做板：

- 4 层，1.6 mm，100 × 87.95 mm；叠层结构在 `.gbrjob` 里。
- 过孔用标准的 0.3 mm 孔 / 0.45 mm：选这个过孔选项（更小的会加开尔文测试、换板材，这里没有任何好处）。
- 表面处理选沉金 ENIG（U1 是 0.4 mm 间距）。
- 打开“确认生产文件”，先看一遍他们处理后的文件。

贴片（PCBA）：

- **只贴底面**：所有 SMD 元件都在底面。
- **SW16（EC11 编码器）是顶面的插件：自己焊。** 它在 BOM / CPL 里标为 Top，贴片时去掉它。
- 15 颗 SK6812MINI-E LED 需要标准贴片（不能选经济型）。
- U6 是麦克风：焊后不要水洗或超声清洗，吸嘴不要压在它的声孔上。把这条写进订单备注。
- L1 有极性点：在贴片预览里确认它在 +1V1 那一端（焊盘 1）。
- 在贴片预览里检查每个元件的方向（U1–U7、Y1、LED 和二极管的 1 脚）。CPL 已经带上了针对贴片厂自家封装的旋转修正
  （`pcb/build_pcb.py` 里的 `JLC_ROT_BOTTOM`）。

## 2. 上电测试（在焊其他东西之前）

按顺序做，每一步通过了才做下一步。测试点图：`docs/v2-bringup-testpoints.png`（从背面看，USB-C 在左上）。

1. **目检。** U1 的 0.4 mm 引脚和 USB-C 引脚没有连锡；芯片、LED 和二极管的 1 脚和丝印对得上；麦克风的孔没被堵住。
2. **不上电，量对地电阻**（黑表笔接 USB-C 外壳）。C1（+5V）、C3（+3V3）、C8（+3V3_LCD）的电源焊盘：几百欧或开路；
   C61（+1V1）：几十欧或更大。接近 0 Ω：短路了，不要上电。
3. **第一次上电**，有 USB 电流表就串上：空板电流 20–60 mA；超过 150 mA 就拔掉。C1 ≈ 5 V，C3 = 3.3 V，C61 ≈ 1.1 V，
   C8 = 3.3 V。
4. **能识别：** 新板子会出现一个叫 **RP2350** 的盘。没有的话，插上 USB 时短接 JP1（BOOT）。
5. **测试固件：** `sh firmware/bringup-v2/build.sh flash`，然后
   `arduino-cli monitor -p /dev/cu.usbmodem* -c baudrate=115200`。15 个按键灯从 D1 开始依次跑红、绿、蓝（第一个不亮的，
   或它前面那个，数据脚焊得不好）；每秒打印一行，有 `vbus`（4800–5200 mV）、麦克风的活动和音量（说话时会跳）、芯片温度。
6. **按键**（轴体直接插进热插拔座）：每按一下打印 `key SWn`，并把那个键点成白色。出现 `no switch should be there`
   说明矩阵里有短路。
7. **旋钮**（焊好 SW16 之后）：转动打印 `knob n`，一圈 20 格；按下打印 `knob press`。
8. **屏幕和侧边零件**（按下文接好 J2 之后）：先是彩条，然后是一个网格，按下的键会亮，还有旋钮、麦克风和光线传感器的
   条形显示。遮住光线传感器，`light` 的值会变小；拨麦克风开关会打印 `mic switch ON`。

## 3. 外壳

两种尺寸（FDM 打印机，0.2 mm 层高）：

| 目录 | 屏幕 | 外形 | 状态 |
|---|---|---|---|
| `cad/v2-astra/b-relay-35/` | 3.5" ST7796S 320 × 480 模块（板子 98 × 55，孔距 92 × 49.5） | 112 × 162.5 mm | 已做出，在用 |
| `cad/v2-astra/b-relay/` | 2.4" HS24S010B ST7789 240 × 320 | 112 × 144.5 mm | 已设计，没做：键盘固件还没有 ST7789 驱动（上电测试程序里有） |

`print/` 里的全部打印：`top_shell`、`bottom_shell`、`waist_ring`（一圈单独颜色的腰带，套上去）、`top_shell_marks`
（Abra 标志和麦克风图标，用第二种颜色）、`collar`、`comb_lid`、`knob_D6`、三个小卡件，以及麦克风开关用的一个
`slider_cap_*`（有几种松紧：打两三个，留最合适的那个）。`print/fit-test/` 里有几个小件，可以在打整壳之前先试按键、屏幕
和 USB 开口。该目录的 README 写了每个零件的打印朝向、螺丝和装配方法。

外壳由 `cad/v2-astra/build.py` 生成（Python：numpy、trimesh、shapely、manifold3d）：
`SCREEN=35 python3 -B build.py b`（或 `SCREEN=24`），用的是 `cad/v2/layout.py` 里的元件位置。`render.py` 用 Blender
出渲染图。

## 4. 接 J2

屏幕、光线传感器、状态灯和麦克风开关都用细软线（30 AWG 左右）接到板上的 J2 焊盘排。J2 有 15 个焊盘（跳过 3 号和
13 号）。**J2.12 是带电的 +3V3_LCD：做好绝缘，空着不接。** 接屏幕之前先量 C8 = 3.3 V（这些模块只能接 3.3 V）。

| J2 | 信号 | 3.5" ST7796S 模块（模块自己的引脚号） | 2.4" HS24S010B |
|---|---|---|---|
| 1, 2 | +3V3, ALS | 光线传感器（5 mm LDR）接在两者之间 | 3 mm 光敏三极管（注意极性） |
| 4 | GND | 2 | CN1.1 |
| 5 | +3V3_LCD | 1 (VCC) | CN1.2 |
| 6 | LCD_SCK | 7 | CN1.3 |
| 7 | LCD_MOSI | 6 | CN1.4 |
| 8 | LCD_RST | 4 | CN1.5 |
| 9 | LCD_DC | 5 | CN1.6 |
| 10 | LCD_CS | 3 | CN1.7 |
| 11 | LCD_BL | 8 | CN1.8 |
| 12 | +3V3_LCD | **空着不接** | **空着不接** |
| 14, 15 | MIC_SW, GND | 拨动开关：中间脚和一侧的脚 | 同左 |
| 16, 17 | STAT_LED 正极, GND | 3 mm 状态 LED | 同左 |

3.5" 模块的 9–14 脚（MISO、触摸、SD 卡）不接；把它的排针在塑料座下面剪短，让板子能放平。
`cad/v2-astra/b-relay/wiring-map.png` 画了 2.4" 外壳里的走线和线长。

## 5. 固件

见 [firmware/README.zh.md](../firmware/README.zh.md)：装好 arduino-cli 和 RP2350 core，然后
`sh firmware/build.sh v2 all`，它先写程序再写字库（新板子两样都没有；只运行 `v2 flash` 的话只写程序，屏幕会提示
「No fonts in flash」）。做了触摸改线的板子是 v2.1：`sh firmware/build.sh v2.1 all`。键盘固件驱动的是 3.5" ST7796S
（`display.h`）；2.4" ST7789 需要先在那里改屏幕型号。

## 6. Mac 端

```
sh install/install.sh                  # 编译 Abra 应用，装到 ~/Applications 并打开
python3 install/install_hooks.py       # Claude Code 的 hooks，写入 ~/.claude/settings.json（--remove 可撤销）
python3 install/install_hooks.py --codex   # Codex 的 hooks，写入 ~/.codex/hooks.json（Codex 会让你确认信任）
```

完整的步骤在 [SETUP.zh.md](SETUP.zh.md) 里，每一步之后都有检查（`python3 install/doctor.py`）。

Abra 应用本身就是键盘和 agent 的 hooks 要连的那个服务，没有另外的后台程序。它只监听 127.0.0.1，令牌在
`~/.config/agentdeck/token`。插上键盘：它会出现为一个 USB 键盘、一个串口和一个麦克风（"Abra Mic"）。打开 Abra 可以改
每个键的功能和颜色。不需要硬件的测试：`python3 tests/test_flow.py`、`tests/test_keypad.py`（模拟的键盘）、
`tests/test_memory.py`、`swift test --package-path app/Abra`。需要接上键盘的：`tests/test_usbmic.py`。
