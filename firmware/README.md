# Abra firmware (RP2350A, v2 board)

[中文](README.zh.md)

`agentkeypad/agentkeypad.ino` scans the 15-key matrix and the EC11 knob, drives the 15 SK6812MINI-E key lights and
the status light, draws the screen (LovyanGFX, `display.h`), streams the PDM microphone as a 48 kHz USB microphone
("Abra Mic", `usbmic*.c`), reads the light sensor and the mic switch, and talks JSON lines over USB serial to the
agentdeck daemon on the Mac (protocol: top of the sketch and of `daemon/agentdeck.py`). What each key does and the
key colours come from the daemon (`~/.config/agentdeck/keymap.json`, `look.json`, or the Abra app), so changing a
key or a colour needs no reflash.

The same sketch still builds for the v1 keypad (a Raspberry Pi Pico hand-wired build): `build.sh pico`.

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

A new board has no firmware: short **JP1 (BOOT)** while plugging it in, an `RP2350` drive appears, then
`build.sh v2 flash` copies the UF2 to it.

## Fonts

The screen fonts are generated C headers (`cjk_*.h`) made with `tools/cjkfont.py` from Noto Sans SC (v2), and for v1
Fusion Pixel 12, WenQuanYi Bitmap Song 16 and JetBrains Mono. Their licences are in `fonts-licences/` and
`OFL-NotoSansSC.txt`.

## Bring-up test

`bringup-v2/` is a small sketch that only checks the hardware (supply, keys, knob, lights, microphone, sensor) and
prints what it sees. See `docs/BUILD.md`.
