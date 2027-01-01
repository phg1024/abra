# 屏幕预览：不接键盘也能看屏幕

[English](README.md)

`preview.sh` 把键盘的固件编译到电脑上运行，把屏幕上会显示的内容存成 PNG。画图的代码就是固件自己的
（`agentkeypad.ino`，用同一个 LovyanGFX 库和同一套字体），所以这里出的图和键盘上显示的逐像素一致。改屏幕之前先在
这里看效果，不用刷固件；也可以用它看键盘收到某条消息、按下某个键之后会怎样。

![总览、会话的回复、权限请求、提问、键盘模式，以及把网格改成 3×2 之后的总览](sample.png)

模拟的只有硬件：按键、旋钮、触摸屏、到 Mac 的串口、时钟和键灯。麦克风不包含在内。它不会刷写任何东西，也不会给
Abra 或键盘发任何数据。

## 运行

```
sh firmware/preview/preview.sh                                  # firmware/preview/scenes/ 里的场景（不含子文件夹）
sh firmware/preview/preview.sh firmware/preview/scenes/overview.json
sh firmware/preview/preview.sh --hw v2.1 firmware/preview/scenes/v2.1/touch.json
sh firmware/preview/preview.sh --keymap my-keymap.json firmware/preview/scenes/keys.json
```

图片和每个场景的日志写到 `firmware/preview/out/`（用 `--out 目录` 换地方）。第一次运行要编译显示库，最多一分钟；
之后每次几秒。

**试键位。** 把想要的键位写进你自己的一个文件，格式和 `~/.config/agentdeck/keymap.json` 一样
（[docs/KEYMAP.zh.md](../../docs/KEYMAP.zh.md)；那个文件要改过键之后才存在），再用它运行 `scenes/keys.json`。这个场景
在连着 Mac 和不连 Mac 两种情况下把每个键各按一次，所以日志里能看到每个键发给 Mac 什么、打出什么，「键盘模式」那张图
显示每个键的标签。列表不是 15 项时预览会给出警告；Abra 会忽略这样的列表。

需要的东西和编译固件一样（`arduino-cli`、`rp2040` 内核、LovyanGFX 和 ArduinoJson，见
[docs/SETUP.zh.md](../../docs/SETUP.zh.md)），另外要有 C++ 编译器（`c++`，Mac 上是 Xcode 命令行工具）和 zlib。

| 选项 | 含义 |
|---|---|
| `--hw v2` / `--hw v2.1` | 编译哪块板子的固件。`v2.1` 是带触摸的板子；默认 `v2` |
| `--keymap 文件` | 模拟的 Mac 发给键盘的键位，格式和 `~/.config/agentdeck/keymap.json` 相同（[docs/KEYMAP.zh.md](../../docs/KEYMAP.zh.md)）。默认用固件自带的键位 |
| `--out 目录` | 图片和日志放在哪里 |

## 场景

场景是一个 JSON 文件：`about`（给人看的一句说明）和 `steps`（按顺序执行的步骤）。第一步之前，键盘启动、发两次
hello，模拟的 Mac 回复键位。之后 Mac 每秒发一次心跳，和 Abra 一样。

```json
{
  "about": "一个已完成的会话；按 1 号键打开它。",
  "steps": [
    {"mac": {"t": "state", "s": [
      {"n": 1, "st": "done", "name": "website", "u": 1, "rid": "", "w": 0, "tool": "", "sum": "", "msg": "Published.", "p": ""}
    ]}},
    {"wait": 300},
    {"shot": "overview"},
    {"key": 0},
    {"shot": "opened"}
  ]
}
```

| 步骤 | 作用 |
|---|---|
| `{"mac": {...}}` | Mac 发这条消息。消息的种类见 [docs/PROTOCOL.zh.md](../../docs/PROTOCOL.zh.md)：`state`（会话列表）、`cfg`（`{"t": "cfg", "lang": "zh"}` 切到中文）、`ack`、`keymap` |
| `{"mac": false}` | Mac 不再说话（Abra 退出了）。3 秒后键盘进入键盘模式。`{"mac": true}` 恢复 |
| `{"wait": 300}` | 过 300 毫秒 |
| `{"key": 0}` | 按一下某个键。数字是键的序号，0 到 14，顺序见 [docs/KEYMAP.zh.md](../../docs/KEYMAP.zh.md)。`"ms": 1000` 表示按住多久（默认 80） |
| `{"knob": 2}` | 旋钮顺时针转两格（负数是逆时针） |
| `{"press": 80}` | 按下旋钮 80 毫秒。600 毫秒以上算长按 |
| `{"tap": [240, 160]}` | 点屏幕上的 x, y（只在 `--hw v2.1` 下有效） |
| `{"drag": [240, 260, 240, 110]}` | 手指从 x0, y0 拖到 x1, y1（只在 `--hw v2.1` 下有效）。`"ms": 300` 是拖动用时 |
| `{"mic": false}` | 麦克风开关拨到关（`true` 是开） |
| `{"light": 120}` | 光敏电阻的读数：450 以上是明亮的房间（默认值），120 以下是暗的 |
| `{"shot": "名字"}` | 把屏幕存成 `<场景>-<名字>.png` |

时间是模拟的。等 15 分钟让屏幕休眠的场景一瞬间就跑完；同一个场景每次出的图完全相同，所以两次运行的结果可以逐个
文件比较。

图片里也包含背光：休眠时键盘把背光调到几乎全暗，图片也就一样暗。

## 日志

`<场景>.log` 按模拟时间（秒）记录：Mac 发的每一行（`mac ->`）、键盘发回的每一行（`keypad->`，不含心跳）、键盘作为
USB 键盘打出的键（`usb-hid`：先 `press cmd` 再 `press 'k'` 就是 ⌘K），以及每次截图时的背光亮度和 15 个键灯的颜色
（按键的序号排列）：

```
   4.627  keypad-> {"t":"key","i":0,"down":true}
   5.001  keypad-> {"t":"act","a":"answer","slot":1,"rid":"r1","pick":[[0]]}
   5.370  shot     screen requests-permission-allow-picked.png  backlight 160/255  key lights 3D8BFF 0F3E33 ...
   7.851  usb-hid  press cmd
   7.851  usb-hid  press 'k'
```

所以场景也能回答图片上看不出来的问题：这个键会给 Mac 发什么，没有 Mac 时它打什么键，有请求时哪些键会亮。

## 试改屏幕

1. 先把全部场景跑一遍，留着图：`sh firmware/preview/preview.sh --out /tmp/before`。
2. 改 `firmware/agentkeypad/agentkeypad.ino` 里画图的代码（哪个函数画什么，见
   [firmware/README.zh.md](../README.zh.md) 的「屏幕」一节）。
3. 再跑一遍，输出到另一个目录，然后比较。你没打算改的画面应该完全相同（用 `cmp`）。
4. 如果现有场景里没有你改的那个画面，就为它写一个场景。
5. 看着对了，再为真板子编译（`sh firmware/build.sh v2` 或 `v2.1`，这一步只编译）；键盘的主人同意后再刷。

举个例子，上面最后一张图是总览只改一处之后的样子：`OV_COLS = 4` 改成 `3`，每页 6 张更大的卡片。这个改动的其他后果
写在 [firmware/README.zh.md](../README.zh.md) 的「屏幕」一节：7、8 号会话键在总览上打不开任何卡片，第 4 到 6 张卡片
也不再正对着打开它们的键。

## 它看不出什么

- 屏幕面板本身：颜色、可视角度、亮度都和显示器不同。
- 速度。键盘上整屏重画约 50 毫秒，这里是瞬间完成。
- 麦克风、USB 连接，以及两个处理器核心之间的时序。
- 接线错误，或 `display.h`（面板驱动的设置）里的错误；这个版本不使用 `display.h`。

## 原理

`preview.sh` 先让 `arduino-cli` 输出它实际编译的草图（包含自动生成的函数声明），再用电脑自己的编译器编译，硬件
部分换成 `host/` 里的小型替身：`Arduino.h`（内核自己的 `String`、`Print`、`Stream`，加上模拟的时钟和串口）、
`host_display.h`（面板是内存里的一个 LovyanGFX sprite）、`FastLED.h`、`Keyboard.h`、`Mouse.h`、`EEPROM.h`。
`host/main.cpp` 先运行固件的 `setup()`，然后每模拟 1 毫秒运行一次 `loop()` 和按键扫描，并按场景执行。字体就是键盘
闪存里的那个字库文件（`tools/fontblob.py` 生成），从文件读入。如果固件的改动用到了新的 Arduino 函数，这里会在编译
时报错并指出函数名：到 `host/` 里补一个替身即可。
