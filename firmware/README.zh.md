# Abra 固件（RP2350A，v2 板）

[English](README.md)

`agentkeypad/agentkeypad.ino` 负责扫描 15 键矩阵和 EC11 旋钮，驱动 15 颗 SK6812MINI-E 按键灯和状态灯，画屏幕
（LovyanGFX，`display.h`），把 PDM 麦克风作为 48 kHz 的 USB 麦克风输出（"Abra Mic"，`usbmic*.c`），读取光线传感器和
麦克风开关，并通过 USB 串口用 JSON 行和 Mac 上 Abra app 里的 agentdeck 守护进程通信（协议写在这个 sketch 和
`app/Abra/Sources/AgentDeck/Deck.swift` 的开头）。每个键的功能和按键颜色由守护进程下发（`~/.config/agentdeck/keymap.json`、`look.json`，或 Abra 应用），所以
改键或改颜色都不用重新烧录。

旋钮：转动时移动选中的会话（某个会话全屏时是滚动；有选项时在选项之间移动；没有 Mac 时是鼠标滚轮）。短按把选中的会话全屏打开，
再按一次关掉；有选项时用高亮的那个回答。长按（600 ms）翻到下一页会话（固件 0.68）。

同一个 sketch 仍然可以编译给 v1 键盘（Raspberry Pi Pico 手工飞线版）和最早的面包板（Arduino Nano ESP32）；见下面的编译目标。

## 安装（一次）

```
brew install arduino-cli
arduino-cli config add board_manager.additional_urls \
  https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json
arduino-cli core update-index && arduino-cli core install rp2040:rp2040
arduino-cli lib install FastLED LovyanGFX ArduinoJson
```

测试过的版本：rp2040:rp2040 6.4.0、FastLED 3.10.5、LovyanGFX 1.2.25、ArduinoJson 7.4.3。

## 编译和烧录

```
sh firmware/build.sh v2                        # 编译
pkill -x Abra                                  # Abra（守护进程）占着串口；烧录时先退出它
sh firmware/build.sh v2 flash                  # 编译 + 烧录程序（大约 10 秒）
open ~/Applications/Abra.app                   # 再打开它
```

字库（Noto Sans SC 和 JetBrains Mono，大约 7.7 MB）不编进程序：`tools/fontblob.py` 把 `agentkeypad/cjk_*.h` 里的字形表打包成一块数据，放在闪存 8 MB 处，`agentkeypad/fonts_blob.h` 记下它的 CRC。`build.sh v2 fonts` 写字库（大约 2 分钟：bootrom 每秒只写约 65 KB），只要写一次，字库改了才再写；`build.sh v2 all` 先写程序再写字库。没有字库的键盘开机时显示「No fonts in flash」，只能用内置字体显示英文；它的 hello 里带 `"fonts"`（ok / missing / other），`install/doctor.py` 会检查。烧录时 `build.sh` 先在串口上做一次 1200 波特率的触发，让正在运行的板子重启成 `RP2350` 盘，再把 UF2 拷进去。

新板子的 flash 是空的，插上后自己就会出现一个 `RP2350` 盘。已经有固件、但 USB 上找不到的板子：插上 USB 时短接 **JP1 (BOOT)**，
就会出现 `RP2350` 盘。然后 `build.sh v2 all` 会把程序和字库都拷进去。

`build.sh` 的全部目标：

| 命令 | 编译的是 |
|---|---|
| `sh firmware/build.sh` 或 `sh firmware/build.sh pico [flash]` | v1，Raspberry Pi Pico（默认）。烧录：把 UF2 拷到 `RPI-RP2` 盘（插上时按住 BOOTSEL），或走 USB |
| `sh firmware/build.sh v2 [flash]` | v2 板：程序 |
| `sh firmware/build.sh v2 fonts` / `v2 all` | v2：只写字库 / 先写程序再写字库 |
| `TOUCH=1 sh firmware/build.sh v2 [flash]` | 带屏幕触摸的 v2 板：只用于把触摸改线到 J2.8 / J2.10 的板子（`docs/v2-touch-rewire.png`） |
| `sh firmware/build.sh nano [port]` | Arduino Nano ESP32；给了端口就走 DFU 上传（用 `firmware/.venv` 里的 esptool 和 Homebrew 的 dfu-util） |

## 字体

屏幕字体是生成的 C 头文件（`cjk_*.h`），用 `tools/cjkfont.py` 生成，v2 用 Noto Sans SC，v1 用 Fusion Pixel 12、
文泉驿点阵宋 16 和 JetBrains Mono。它们的许可证在 `agentkeypad/fonts-licences/` 和 `agentkeypad/OFL-NotoSansSC.txt`。

## 上电测试

`bringup-v2/` 是一个小 sketch，只检查硬件（供电、按键、旋钮、灯、麦克风、传感器），并把看到的打印出来。用 `sh firmware/bringup-v2/build.sh [flash]` 编译和烧录。见
`docs/BUILD.zh.md`。
