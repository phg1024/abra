# Abra 固件（RP2350A，v2 板）

[English](README.md)

`agentkeypad/agentkeypad.ino` 负责扫描 15 键矩阵和 EC11 旋钮，驱动 15 颗 SK6812MINI-E 按键灯和状态灯，画屏幕
（LovyanGFX，`display.h`），把 PDM 麦克风作为 48 kHz 的 USB 麦克风输出（"Abra Mic"，`usbmic*.c`），读取光线传感器和
麦克风开关，并通过 USB 串口用 JSON 行和 Mac 上的 agentdeck 守护进程通信（协议写在这个 sketch 和 `daemon/agentdeck.py`
的开头）。每个键的功能和按键颜色由守护进程下发（`~/.config/agentdeck/keymap.json`、`look.json`，或 Abra 应用），所以
改键或改颜色都不用重新烧录。

同一个 sketch 仍然可以编译给 v1 键盘（Raspberry Pi Pico 手工飞线版）：`build.sh pico`。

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
launchctl bootout gui/$(id -u)/dev.abra.agentdeck   # 守护进程占着串口；烧录时先停掉它
sh firmware/build.sh v2 flash                  # 编译 + 烧录（把 UF2 拷到 RP2350 盘，或走 USB）
sh install/install.sh                          # 重新启动守护进程
```

新板子里没有固件：插上 USB 时短接 **JP1 (BOOT)**，会出现一个 `RP2350` 盘，然后 `build.sh v2 flash` 会把 UF2 拷进去。

## 字体

屏幕字体是生成的 C 头文件（`cjk_*.h`），用 `tools/cjkfont.py` 生成，v2 用 Noto Sans SC，v1 用 Fusion Pixel 12、
文泉驿点阵宋 16 和 JetBrains Mono。它们的许可证在 `fonts-licences/` 和 `OFL-NotoSansSC.txt`。

## 上电测试

`bringup-v2/` 是一个小 sketch，只检查硬件（供电、按键、旋钮、灯、麦克风、传感器），并把看到的打印出来。见
`docs/BUILD.zh.md`。
