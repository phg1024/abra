# Abra firmware (RP2350A, v2 board)

[中文](README.zh.md)

`agentkeypad/agentkeypad.ino` scans the 15-key matrix and the EC11 knob, drives the 15 SK6812MINI-E key lights and
the status light, draws the screen (LovyanGFX, `display.h`), streams the PDM microphone as a 48 kHz USB microphone
("Abra Mic", `usbmic*.c`), reads the light sensor and the mic switch, and talks JSON lines over USB serial to the
agentdeck daemon on the Mac (protocol: top of the sketch and of `daemon/agentdeck.py`). What each key does and the
key colours come from the daemon (`~/.config/agentdeck/keymap.json`, `look.json`, or the Abra app), so changing a
key or a colour needs no reflash.

The knob: turning it moves the selection (on a session shown full screen it scrolls; on choices it moves between
them; with no Mac it is a mouse wheel). A short press opens the selected session full screen, and closes it again;
on choices it answers with the highlighted one. A long press (600 ms) shows the next page of sessions (firmware
0.68).

The same sketch still builds for the v1 keypad (a Raspberry Pi Pico hand-wired build) and for the first breadboard
(Arduino Nano ESP32); see the targets below.

## Setup (once)

```
brew install arduino-cli
arduino-cli config add board_manager.additional_urls \
  https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json
arduino-cli core update-index && arduino-cli core install rp2040:rp2040
arduino-cli lib install FastLED LovyanGFX ArduinoJson
```

Tested with rp2040:rp2040 6.4.0, FastLED 3.10.5, LovyanGFX 1.2.25, ArduinoJson 7.4.3.

## Build and flash

```
sh firmware/build.sh v2                        # compile
launchctl bootout gui/$(id -u)/dev.abra.agentdeck   # the daemon holds the serial port; stop it while flashing
sh firmware/build.sh v2 flash                  # compile + flash (UF2 to the RP2350 drive, or over USB)
sh install/install.sh                          # start the daemon again
```

A new board with empty flash shows up as an `RP2350` drive by itself. A board that has firmware but is not found
over USB: short **JP1 (BOOT)** while plugging it in, and the `RP2350` drive appears. Then `build.sh v2 flash`
copies the UF2 to it.

All the targets of `build.sh`:

| Command | Builds |
|---|---|
| `sh firmware/build.sh` or `sh firmware/build.sh pico [flash]` | v1, the Raspberry Pi Pico (the default). Flash: UF2 to the `RPI-RP2` drive (hold BOOTSEL while plugging it in), or over USB |
| `sh firmware/build.sh v2 [flash]` | the v2 board |
| `TOUCH=1 sh firmware/build.sh v2 [flash]` | the v2 board with the screen's touch: only for a board with the touch rewired onto J2.8 / J2.10 (`docs/v2-touch-rewire.png`) |
| `sh firmware/build.sh nano [port]` | the Arduino Nano ESP32; with a port it uploads over DFU (uses `firmware/.venv`'s esptool and Homebrew's dfu-util) |

## Fonts

The screen fonts are generated C headers (`cjk_*.h`) made with `tools/cjkfont.py` from Noto Sans SC (v2), and for v1
Fusion Pixel 12, WenQuanYi Bitmap Song 16 and JetBrains Mono. Their licences are in `agentkeypad/fonts-licences/`
and `agentkeypad/OFL-NotoSansSC.txt`.

## Bring-up test

`bringup-v2/` is a small sketch that only checks the hardware (supply, keys, knob, lights, microphone, sensor) and
prints what it sees. Build and flash it with `sh firmware/bringup-v2/build.sh [flash]`. See `docs/BUILD.md`.
