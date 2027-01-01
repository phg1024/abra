# Abra 固件（RP2350A，v2 板）

[English](README.md)

`agentkeypad/agentkeypad.ino` 负责扫描 15 键矩阵和 EC11 旋钮，驱动 15 颗 SK6812MINI-E 按键灯和状态灯，画屏幕
（LovyanGFX，`display.h`），把 PDM 麦克风作为 48 kHz 的 USB 麦克风输出（"Abra Mic"，`usbmic*.c`），读取光敏电阻和
麦克风开关，并通过 USB 串口用一行一条的 JSON 和 Mac 上 Abra 应用里的 agentdeck 服务通信。

很多想改的东西其实不在固件里：

| 想改什么 | 在哪里改 | 要不要刷固件 |
|---|---|---|
| 某个键的功能 | Mac 端：[docs/KEYMAP.zh.md](../docs/KEYMAP.zh.md) | 不用 |
| 键灯的颜色和亮度、屏幕语言、休眠时间 | Abra 应用，或 `POST /look`（`app/Abra/Sources/AgentDeck/Deck.swift` 里的 `DEFAULT_LOOK`） | 不用 |
| 显示哪些会话、按什么顺序 | Mac 端：`app/Abra/Sources/AgentDeck/`（[docs/session-states.zh.md](../docs/session-states.zh.md)） | 不用（要重新编译应用） |
| 屏幕长什么样、旋钮做什么、某个键在键盘本身上的行为 | 这份固件：见下面「屏幕」一节 | 要 |
| 键盘和 Mac 之间的一条消息 | 两边都要改：[docs/PROTOCOL.zh.md](../docs/PROTOCOL.zh.md) | 要，还要重新编译应用 |

旋钮：转动时移动选中的会话（某个会话全屏时是滚动；有选项时在选项之间移动；没有 Mac 时是鼠标滚轮）。短按把选中的
会话全屏打开，再按一次关掉；有选项时用高亮的那个回答。长按（600 ms）翻到下一页会话。

同一份代码仍然可以编译给 v1 键盘（Raspberry Pi Pico 手工飞线版）和最早的面包板（Arduino Nano ESP32）；见下面的编译
目标。

## 哪块板子：v2 还是 v2.1

v2 板有两种固件，刷错了不能用：

- **v2**：按 [docs/BUILD.zh.md](../docs/BUILD.zh.md) 做出来的板子。屏幕的触摸面板没有接。
- **v2.1**：改过屏幕接线、接上了触摸面板的 v2（[docs/v2-touch-rewire.png](../docs/v2-touch-rewire.png)）。v2.1 固件刷到
  v2 上，屏幕不亮；v2 固件刷到 v2.1 上能用，但没有触摸。

固件 0.73 及以后的键盘会自己报告是哪一种。键盘插着、Abra 开着的时候，下面两条任选一条：

```
python3 install/doctor.py                                         # "keypad connected to Abra (board v2.1)"
grep "keypad connected" ~/Library/Logs/agentdeck.log | tail -1    # "... fw 0.73 hw v2.1 keys 15 ..."
```

固件更旧的键盘不会报告；除非主人改过线，它就是 v2。全新的空板子也没法报告：除非是照着改线图接的，它就是 v2。

## 安装（一次）

```
brew install arduino-cli
arduino-cli config add board_manager.additional_urls \
  https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json
arduino-cli core update-index && arduino-cli core install rp2040:rp2040@6.4.0
arduino-cli lib install FastLED@3.10.5 LovyanGFX@1.2.25 ArduinoJson@7.4.3
```

固件就是用这些版本编译和测试的。

## 编译和刷写

如果板子是 v2.1，下面的 `v2` 都换成 `v2.1`。

```
sh firmware/build.sh v2                        # 只编译，不往键盘里写任何东西
pkill -x Abra                                  # Abra 占着串口；刷写时先退出它
sh firmware/build.sh v2 flash                  # 编译 + 刷程序（写入大约 10 秒）
open ~/Applications/Abra.app                   # 再打开它
```

一定要写明板子：不带板子名的 `build.sh` 编译的是 v1 Pico 的固件。它会刷到找到的第一个 `/dev/cu.usbmodem*`，所以先把
别的板子拔掉。第一次编译要一分钟以上，之后只要几秒。

字库（Noto Sans SC 和 JetBrains Mono，大约 7.9 MB）不编进程序：`tools/fontblob.py` 把 `agentkeypad/cjk_*.h` 里的字形表
打包成一块数据，放在闪存 8 MB 处，`agentkeypad/fonts_blob.h` 记下它的 CRC。`build.sh v2 fonts` 写字库（大约 2 分钟：
bootrom 每秒只写约 65 KB），只要写一次，字库改了才再写；`build.sh v2 all` 先写程序再写字库。没有字库的键盘开机时显示
「No fonts in flash」，只能用内置字体显示英文；它的 hello 里带 `"fonts"`（ok / missing / other），`install/doctor.py`
会检查。刷写时 `build.sh` 先在串口上做一次 1200 波特率的触发，让正在运行的板子重启成 `RP2350` 盘，再把 UF2 拷进去。

新板子的闪存是空的，插上后自己就会出现一个 `RP2350` 盘；用 `build.sh v2 all` 刷（程序和字库）。已经有固件但 USB 上
找不到的板子，或者新固件起不来的板子：拔掉，插上 USB 时短接 **JP1 (BOOT)**，就会出现 `RP2350` 盘；然后再运行一次
`build.sh v2 all`。bootloader 在芯片的 ROM 里，所以固件再坏也不会把板子锁死。

`build.sh` 的全部目标：

| 命令 | 编译的是 |
|---|---|
| `sh firmware/build.sh v2 [flash]` | v2 板：程序 |
| `sh firmware/build.sh v2 fonts` / `v2 all` | v2：只写字库 / 先写程序再写字库 |
| `sh firmware/build.sh v2.1 [flash]`、`v2.1 fonts`、`v2.1 all` | v2.1 板（触摸改线）。字库和 v2 的相同 |
| `sh firmware/build.sh pico [flash]`，或者不写板子名 | v1，Raspberry Pi Pico。刷写：把 UF2 拷到 `RPI-RP2` 盘（插上时按住 BOOTSEL），或走 USB |
| `sh firmware/build.sh nano [port]` | Arduino Nano ESP32；给了端口就走 DFU 上传（用 `firmware/.venv` 里的 esptool 和 Homebrew 的 dfu-util） |

## 改固件

1. 先看效果：[preview/](preview/README.zh.md) 把这份固件放在电脑上运行，把屏幕存成图片，所以改屏幕不用键盘就能检查。
2. 版本号保持「数字加点」的形式，并且往上加：代码开头的 `static const char *FW = "0.73";`。自己的改动加第三段数字
   （`0.73.1`），这样不会超过项目的下一个版本。Mac 端是按数字逐段比较的：`install/doctor.py` 会报告键盘比仓库旧（所以
   从你改版本号到刷进键盘之前，它的 `firmware` 检查都是不通过的，这是正常的），Abra 只让 0.47 及以上的键盘回答请求。
   版本号里只要有数字和点以外的字符（比如 `0.73-mine`），这个功能就会被关掉，而且没有任何提示。
3. 为板子编译（`sh firmware/build.sh v2`，还有 `v2.1`：两个都要能编过）。
4. 键盘的主人同意后再刷，刷之前退出 Abra。
5. 刷完之后：`python3 install/doctor.py`；如果动了 USB、时序或麦克风附近的代码，再跑 `python3 tests/test_usbmic.py`。

想改回去：固件能跑但不想要了，就把原来的再刷一次。先把代码恢复（`git checkout firmware/agentkeypad/agentkeypad.ino`，
或者撤销你的改动），再刷一遍。每次编译都会覆盖 `firmware/build-v2/agentkeypad.ino.uf2`，所以上一次编译的结果不会自动
留着。固件起不来的情况用 JP1 恢复，见上面「编译和刷写」。

如果改了一条消息，两边都要改，[docs/PROTOCOL.zh.md](../docs/PROTOCOL.zh.md) 也要改。给消息加字段不会影响另一边；删字段
或改名会。

## 屏幕

480 x 320，横屏。先画到一块不显示的 16 位画布上，再一次推到面板。`drawUI` 决定画哪一页；下面这些都在
`agentkeypad/agentkeypad.ino` 的 `// ---------- screen ----------` 之后。

| 函数 | 画什么 | 什么时候 |
|---|---|---|
| `drawOverview` | 卡片（每个会话一张）和底部的页码行 | Abra 连着，没有打开任何会话 |
| `drawZoom` | 一个会话全屏：名字和状态（`gradTitle`），然后是请求或最后一条回复（`drawMarkdown`） | 按了它的键，或按了旋钮 |
| `drawPrompt` | 权限请求或提问，连同选项，画成四个方框或一个列表 | 选中的会话在等键盘回答 |
| `drawKeyMap` | 「键盘模式」：每个键会打什么 | 3 秒没有 Mac |
| `gradTitle` | 全屏页面的标题栏 | |
| `drawMarkdown`、`mdLayout`（`md.h`） | 回复里的标题、粗体、代码、列表和段落 | |
| `drawWrapped`、`mixDraw`、`fitText`、`mixWidth` | 文字：自动换行、单行、截到指定宽度、量宽度 | |
| `showLeds` | 键灯（不是屏幕）：每个键的颜色取决于它的功能和对应会话的状态 | 每 30 ms |
| `checkTouchV2` | 不画东西：把点按或拖动换成它对应的按键或滚动 | 只在 v2.1 |

要知道的数字：

- **网格。** `OV_COLS = 4, OV_ROWS = 2, PAGE = OV_COLS * OV_ROWS`：总览的卡片，也是一页放几个会话。卡片大小由它们算出
  （`OV_W`、`OV_H`）。N 号会话键（键位里的 `slot1` … `slot8`）打开这一页的第 N 张卡片，所以 `PAGE` 小于 8 时最后几个
  会话键在总览上打不开任何卡片（选项超过 6 个时它们仍然能选第 7、8 项），`PAGE` 大于 8 时多出来的卡片只能用旋钮
  （或触摸）选到。`OV_COLS = 3` 是 6 张更大的卡片；[preview/README.zh.md](preview/README.zh.md) 的样例图里有。键还是
  每排四个，所以改成三列后第 4 张卡片在左下角，而它的键仍是第一排的第四个。想让键重新对着卡片，改键位就行（不用刷
  固件，[docs/KEYMAP.zh.md](../docs/KEYMAP.zh.md)）：第一排 `slot1 slot2 slot3 none`，第二排 `slot4 slot5 slot6 none`；
  请求的第 4 个选项也会跟着 `slot4` 换位置。
- **最多几个会话。** 固件里 `MAXS = 16`，Mac 端也只分配 16 个位置。要更多，两边都得改。
- **选项。** 不超过四个时画成 1–4 号键上方的方框，更多时画成列表。
- **高度。** 页脚从 `FOOT_Y = 294` 开始；正文行距是 `BODY_LH = 27` 像素。
- **颜色。** 屏幕部分开头的 `S_…` 常量（背景、文字、状态色）。键灯的颜色不在这里：它们由 Mac 下发（`cfg`）。
- **屏幕自己的文字**写成 `TR("中文", "English")`；语言由 Mac 的 `cfg` 决定。会话名和 agent 的文字原样显示。

### 字体

文字用固件自己的点阵字库画，每套字库只有一个字号和一个字重，中文（GB2312）和拉丁字母在同一张表里：

| 名字 | 字体 | 字号 | 用在哪里 | 占闪存（字节） |
|---|---|---|---|---|
| `N20` | Noto Sans SC 400 | 20 px | 正文（`F_BODY`） | 1,449,628 |
| `N20B` | Noto Sans SC 700 | 20 px | 正文里的粗体、小标题、标题栏里的名字（`F_BOLD`） | 1,490,040 |
| `N28B` | Noto Sans SC 700 | 28 px | 标题（`F_TITLE`） | 2,787,356 |
| `N15` | Noto Sans SC 500 | 15 px | 卡片文字、页脚、小标签（`F_TAB`） | 946,688 |
| `N17B` | Noto Sans SC 700 | 17 px | 卡片上的名字、请求的选项、键的标签（`F_KEY`） | 1,180,724 |
| `JM18` | JetBrains Mono | 18 px | 命令和代码，只有拉丁字母（`F_MONO`） | 6,726 |

字体不能缩放：表里没有的字号就得加新字库。字库区有 8,323,072 字节（从 8 MB 处到闪存末尾前 64 KB），已用
7,861,322，**还剩 461,750 字节**。这些空间够放只含拉丁字母的字库（每套几 KB，像 `JM18`），但放不下再一套中文：最小的
`N15` 就要 946,688。想要新的中文字号，只能换掉现有五套中的一套，而原来用那套字库的地方也都会跟着变（见「用在哪里」
一栏）。

生成之前可以先估算一套中文字库的大小：字号的平方乘以大约 3,600 到 4,200 字节（上面五套都在这个范围里），所以 22 px
大约 1.8 到 2.0 MB，24 px 大约 2.1 到 2.4 MB。放得下的上限是剩余的 461,750 加上被换掉那套的大小。准确的答案由
`fontblob.py` 给出：放不下时它会报错停下。

加字库或换字库：

1. 生成字形表：`python3 firmware/tools/cjkfont.py 字体.ttf --one 名字 字号 --bpp 4`，加 `--ascii`（中文和拉丁字母）或
   `--ascii-only`（只有拉丁字母），可变字体再加 `--weight 字重`。它需要 Pillow（`pip install pillow`）和字体文件，
   字体文件不在仓库里：Noto Sans SC 是 github.com/google/fonts 的 `ofl/notosanssc` 里的 `NotoSansSC[wght].ttf`
   （17.8 MB，下载前先问主人）；`cjkfont.py` 开头列出了上面六套字库的命令和其他字体的来源。它生成
   `agentkeypad/cjk_<名字>.h`。
2. 把名字加到 `tools/fontblob.py` 的 `FONTS` 里，再加到固件里 `CJKFont N20, …` 那一行和 `fontsBegin()` 的 `want[]` 表里。
   如果是换掉一套：把旧名字从这三处去掉，把它的 `MixFont` 指到新字库，并删掉它的 `cjk_<名字>.h`。字库区放不下时
   `fontblob.py` 会报错停下。
3. 用起来：先定义一个 `MixFont`（在 `F_TITLE` 旁边写 `static MixFont F_BIG = {nullptr, &名字, 基线};`），再
   `mixDraw(g, text, x, y, F_BIG)`。「基线」是文字的基线在你给的 `y` 下方多少像素：比字号小一到两个像素（15 px 用
   14，17 用 16，20 用 19，28 用 26）。文字下面的东西要自己往下挪，版面不会自动重排。
4. 在 [preview/](preview/README.zh.md) 里看效果。真键盘上要重新刷字库（`sh firmware/build.sh v2 all`，大约 2 分钟）；
   没刷之前键盘会提示字库来自另一次编译。

字体的许可证在 `agentkeypad/fonts-licences/` 和 `agentkeypad/OFL-NotoSansSC.txt`。v1 键盘用的是编进程序里的 1 位点阵
字库（Fusion Pixel 12、文泉驿点阵宋 16、Noto Sans SC）。

`tools/screen_mock.py` 是以前用 Python 重画的 v1 键盘标签页界面，不画 v2 的屏幕；v2 请用
[preview/](preview/README.zh.md)。

## 上电测试

`bringup-v2/` 是一个小程序，只检查硬件（供电、按键、旋钮、灯、麦克风、传感器），并把看到的打印出来。用
`sh firmware/bringup-v2/build.sh [flash]` 编译和刷写。见 `docs/BUILD.zh.md`。
