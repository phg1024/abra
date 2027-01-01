# Screen preview: the keypad's screen without a keypad

[中文](README.zh.md)

`preview.sh` compiles the keypad's firmware to run on your computer and saves what the screen would show as PNG
files. The drawing code is the firmware's own (`agentkeypad.ino`, through the same LovyanGFX library and the same
fonts), so a picture from here is pixel for pixel what the keypad shows. Use it to look at a change to the screen
before flashing anything, or to see how the keypad reacts to a message or a key.

![The overview, a session's reply, a permission request, a question, keyboard mode, and the overview with the grid changed to three by two](sample.png)

Only the hardware is simulated: the keys, the knob, the touch panel, the serial line to the Mac, the clock and the
key lights. The microphone is left out. Nothing is flashed, and nothing is sent to Abra or to a keypad.

## Run it

```
sh firmware/preview/preview.sh                                  # the scenes in firmware/preview/scenes/ (not its subfolders)
sh firmware/preview/preview.sh firmware/preview/scenes/overview.json
sh firmware/preview/preview.sh --hw v2.1 firmware/preview/scenes/v2.1/touch.json
sh firmware/preview/preview.sh --keymap my-keymap.json firmware/preview/scenes/keys.json
```

The pictures and one log per scene go to `firmware/preview/out/` (`--out DIR` for another folder). The first run
compiles the display library and takes up to a minute; after that a run takes a few seconds.

**Trying a key map.** Write the map you have in mind to a file of your own, in the format of
`~/.config/agentdeck/keymap.json` ([docs/KEYMAP.md](../../docs/KEYMAP.md); that file exists only once a key has
been changed), and run `scenes/keys.json` with it. That scene presses every key once with the Mac connected and
once without, so its log says for each key what it sends to the Mac or types, and its "keyboard mode" picture
shows each key's label. The preview warns when the list is not 15 long; Abra ignores such a list.

It needs what building the firmware needs (`arduino-cli`, the `rp2040` core, LovyanGFX and ArduinoJson: see
[docs/SETUP.md](../../docs/SETUP.md)), a C++ compiler (`c++`: Xcode's command line tools on a Mac) and zlib.

| Option | Meaning |
|---|---|
| `--hw v2` / `--hw v2.1` | which board's firmware to build. `v2.1` is the board with touch; default `v2` |
| `--keymap FILE` | the key map the simulated Mac sends, in the format of `~/.config/agentdeck/keymap.json` ([docs/KEYMAP.md](../../docs/KEYMAP.md)). Default: the firmware's own |
| `--out DIR` | where the pictures and logs go |

## A scene

A scene is a JSON file: `about` (a sentence for the reader) and `steps`, run in order. Before the first step the
keypad starts, says hello twice, and the simulated Mac answers with the key map. From then on the Mac sends a
heartbeat each second, as Abra does.

```json
{
  "about": "One session that is done; key 1 opens it.",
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

| Step | What it does |
|---|---|
| `{"mac": {...}}` | The Mac sends this message. [docs/PROTOCOL.md](../../docs/PROTOCOL.md) lists the messages: `state` (the sessions), `cfg` (`{"t": "cfg", "lang": "zh"}` for Chinese), `ack`, `keymap` |
| `{"mac": false}` | The Mac goes quiet (Abra quit). After 3 s the keypad is in keyboard mode. `{"mac": true}` brings it back |
| `{"wait": 300}` | 300 ms pass |
| `{"key": 0}` | Press and release a key. The number is the key's index, 0 to 14, in the order of [docs/KEYMAP.md](../../docs/KEYMAP.md). `"ms": 1000` holds it that long (default 80) |
| `{"knob": 2}` | Turn the knob two steps clockwise (negative: the other way) |
| `{"press": 80}` | Press the knob for 80 ms. 600 ms and more is a hold |
| `{"tap": [240, 160]}` | Touch the screen at x, y (only with `--hw v2.1`) |
| `{"drag": [240, 260, 240, 110]}` | Drag a finger from x0, y0 to x1, y1 (only with `--hw v2.1`). `"ms": 300` is how long it takes |
| `{"mic": false}` | The mic switch off (`true`: on) |
| `{"light": 120}` | The light sensor's reading: 450 and more is a bright room (the default), 120 and less a dark one |
| `{"shot": "name"}` | Save the screen as `<scene>-<name>.png` |

Time is simulated. A scene that waits fifteen minutes for the screen to sleep runs in a moment, and the same
scene always gives the same pictures, so two runs can be compared file by file.

A picture shows the backlight too: asleep, the keypad dims it to almost nothing, and the picture is as dark.

## The log

`<scene>.log` has, with the simulated time in seconds, every line the Mac sent (`mac ->`), every line the keypad
sent back (`keypad->`, heartbeats left out), what it typed as a USB keyboard (`usb-hid`: `press cmd` then
`press 'k'` is ⌘K) and, at each picture, the backlight level and the colour of each of the 15 key lights in key
order:

```
   4.627  keypad-> {"t":"key","i":0,"down":true}
   5.001  keypad-> {"t":"act","a":"answer","slot":1,"rid":"r1","pick":[[0]]}
   5.370  shot     screen requests-permission-allow-picked.png  backlight 160/255  key lights 3D8BFF 0F3E33 ...
   7.851  usb-hid  press cmd
   7.851  usb-hid  press 'k'
```

So a scene also answers questions that have no picture: what does this key send to the Mac, what does it type
with no Mac, which keys light up for a request.

## Trying a change to the screen

1. Run the scenes once and keep the pictures: `sh firmware/preview/preview.sh --out /tmp/before`.
2. Change the drawing code in `firmware/agentkeypad/agentkeypad.ino` ([firmware/README.md](../README.md), "The
   screen", says which function draws what).
3. Run them again into another folder and compare. Pictures of screens you did not mean to change should be
   identical (`cmp`).
4. Write a scene for what you changed, if none shows it.
5. When it looks right, build for the real board (`sh firmware/build.sh v2` or `v2.1`, which only compiles), and
   flash when the keypad's owner says so.

For example, the last picture at the top is the overview after one change, `OV_COLS = 3` in place of `4`: six
larger cards a page. What else that change does is in [firmware/README.md](../README.md), "The screen": session
keys 7 and 8 open nothing on the overview, and cards 4 to 6 no longer sit above the keys that open them.

## What it does not show

- The panel itself: its colours, viewing angle and brightness differ from a monitor's.
- Speed. On the keypad a full redraw takes about 50 ms; here it is instant.
- The microphone, the USB connection and anything about timing between the two processor cores.
- A mistake in the wiring or in `display.h` (the panel's driver setup), which this build does not use.

## How it works

`preview.sh` asks `arduino-cli` for the sketch as it compiles it (with its generated prototypes), then builds it
with the computer's own compiler against the small stand-ins in `host/`: `Arduino.h` (the core's own `String`,
`Print` and `Stream`, a simulated clock and serial port), `host_display.h` (the panel as a LovyanGFX sprite in
memory), `FastLED.h`, `Keyboard.h`, `Mouse.h`, `EEPROM.h`. `host/main.cpp` runs the firmware's `setup()`, then
`loop()` and the key scan once per simulated millisecond, and plays the scene. The fonts are the same blob the
keypad has in flash (`tools/fontblob.py`), loaded from a file. If a change to the firmware uses a new Arduino call,
the build here stops with a compile error naming it: add a stand-in to `host/`.
