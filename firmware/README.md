# Abra firmware (RP2350A, v2 board)

[中文](README.zh.md)

`agentkeypad/agentkeypad.ino` scans the 15-key matrix and the EC11 knob, drives the 15 SK6812MINI-E key lights and
the status light, draws the screen (LovyanGFX, `display.h`), streams the PDM microphone as a 48 kHz USB microphone
("Abra Mic", `usbmic*.c`), reads the light sensor and the mic switch, and talks JSON lines over USB serial to the
agentdeck service in the Abra app on the Mac.

Much of what people want to change is not in the firmware at all:

| To change | Where | Reflash? |
|---|---|---|
| What a key does | the Mac: [docs/KEYMAP.md](../docs/KEYMAP.md) | no |
| Key light colours and brightness, the screen's language, the sleep time | the Abra app, or `POST /look` (`DEFAULT_LOOK` in `app/Abra/Sources/AgentDeck/Deck.swift`) | no |
| Which sessions are shown and in what order | the Mac: `app/Abra/Sources/AgentDeck/` ([docs/session-states.md](../docs/session-states.md)) | no (rebuild the app) |
| What the screen looks like, what the knob does, how a key behaves on the keypad itself | this firmware: "The screen" below | yes |
| A message between the keypad and the Mac | both sides: [docs/PROTOCOL.md](../docs/PROTOCOL.md) | yes, and rebuild the app |

The knob: turning it moves the selection (on a session shown full screen it scrolls; on choices it moves between
them; with no Mac it is a mouse wheel). A short press opens the selected session full screen, and closes it again;
on choices it answers with the highlighted one. A long press (600 ms) shows the next page of sessions.

The same sketch still builds for the v1 keypad (a Raspberry Pi Pico hand-wired build) and for the first breadboard
(Arduino Nano ESP32); see the targets below.

## Which board: v2 or v2.1

There are two builds for the v2 board, and the wrong one does not work:

- **v2**: the board as built from [docs/BUILD.md](../docs/BUILD.md). The screen's touch panel is not connected.
- **v2.1**: a v2 whose screen wires were changed to reach the touch panel
  ([docs/v2-touch-rewire.png](../docs/v2-touch-rewire.png)). The v2.1 firmware on a v2 leaves the screen dark; the
  v2 firmware on a v2.1 works, without touch.

A keypad that runs firmware 0.73 or later says which it is. With the keypad plugged in and Abra running, either of:

```
python3 install/doctor.py                                         # "keypad connected to Abra (board v2.1)"
grep "keypad connected" ~/Library/Logs/agentdeck.log | tail -1    # "... fw 0.73 hw v2.1 keys 15 ..."
```

A keypad with older firmware does not say; it is a v2 unless its owner rewired it. A new, empty board cannot say
either: it is a v2 unless it was wired from the rewiring picture.

## Setup (once)

```
brew install arduino-cli
arduino-cli config add board_manager.additional_urls \
  https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json
arduino-cli core update-index && arduino-cli core install rp2040:rp2040@6.4.0
arduino-cli lib install FastLED@3.10.5 LovyanGFX@1.2.25 ArduinoJson@7.4.3
```

These are the versions the firmware is built and tested with.

## Build and flash

Write `v2.1` for `v2` below if the board is a v2.1.

```
sh firmware/build.sh v2                        # compile only: nothing is written to the keypad
pkill -x Abra                                  # Abra holds the serial port; quit it while flashing
sh firmware/build.sh v2 flash                  # compile + flash the program (writing takes about 10 s)
open ~/Applications/Abra.app                   # start it again
```

Always name the board: `build.sh` with no board builds the v1 Pico firmware. It flashes the first
`/dev/cu.usbmodem*` it finds, so unplug other boards first. The first compile takes a minute or more, later ones
seconds.

The fonts (Noto Sans SC and JetBrains Mono, about 7.9 MB) are not compiled into the program: `tools/fontblob.py`
packs the tables in `agentkeypad/cjk_*.h` into a blob that lives at 8 MB into the flash, and
`agentkeypad/fonts_blob.h` records its CRC. `build.sh v2 fonts` writes them (about 2 minutes: the bootrom writes
about 65 KB a second), once, and again only when the fonts change; `build.sh v2 all` writes the program, then the
fonts. A keypad without them says "No fonts in flash" at start and draws Latin text in a built-in font; its hello
reports `"fonts"` (ok / missing / other), and `install/doctor.py` checks it. To flash, `build.sh` reboots a running
board into its `RP2350` drive with a 1200 baud touch on its serial port and copies the UF2 there.

A new board with empty flash shows up as an `RP2350` drive by itself; flash it with `build.sh v2 all` (the program
and the fonts). A board that has firmware but is not found over USB, or whose new firmware does not start: unplug
it, short **JP1 (BOOT)** while plugging it in, and the `RP2350` drive appears; then `build.sh v2 all` again. The
bootloader is in the chip's ROM, so a bad firmware cannot lock the board out.

All the targets of `build.sh`:

| Command | Builds |
|---|---|
| `sh firmware/build.sh v2 [flash]` | the v2 board: the program |
| `sh firmware/build.sh v2 fonts` / `v2 all` | v2: the fonts alone / the program, then the fonts |
| `sh firmware/build.sh v2.1 [flash]`, `v2.1 fonts`, `v2.1 all` | the v2.1 board (touch rewired). The fonts are the same as v2's |
| `sh firmware/build.sh pico [flash]`, or no board at all | v1, the Raspberry Pi Pico. Flash: UF2 to the `RPI-RP2` drive (hold BOOTSEL while plugging it in), or over USB |
| `sh firmware/build.sh nano [port]` | the Arduino Nano ESP32; with a port it uploads over DFU (uses `firmware/.venv`'s esptool and Homebrew's dfu-util) |

## Changing the firmware

1. Look first: [preview/](preview/README.md) runs this firmware on your computer and saves the screen as pictures,
   so a change to the screen can be checked without a keypad.
2. Keep the version a dotted number and raise it: `static const char *FW = "0.73";` near the top of the sketch.
   For a change of your own add a third number (`0.73.1`), which stays below the project's next release. The Mac
   compares it number by number: `install/doctor.py` reports a keypad older than the checkout (so its `firmware`
   check fails from the moment you raise the number until the keypad is flashed; that is expected), and Abra lets
   the keypad answer requests only from 0.47 up. A version with anything but digits and dots (`0.73-mine`)
   switches that off without a message.
3. Compile for the board (`sh firmware/build.sh v2`, and `v2.1` too: both must build).
4. Flash only when the keypad's owner says so, with Abra quit.
5. After a flash: `python3 install/doctor.py`, and `python3 tests/test_usbmic.py` if you touched anything near USB,
   timing or the microphone.

Going back: a firmware that runs but is not wanted is undone by flashing the old one again. Put the sketch back
(`git checkout firmware/agentkeypad/agentkeypad.ino`, or undo your change) and repeat the flash. Every compile
overwrites `firmware/build-v2/agentkeypad.ino.uf2`, so nothing of the previous build is kept for you. A firmware
that does not start is recovered through JP1, as under "Build and flash".

If you change a message, change both sides and [docs/PROTOCOL.md](../docs/PROTOCOL.md). A field added to a message
does no harm to the other side; a field removed or renamed does.

## The screen

480 x 320, landscape, drawn into an off-screen 16-bit canvas and pushed to the panel in one go. `drawUI` picks the
page; everything below is in `agentkeypad/agentkeypad.ino` under `// ---------- screen ----------`.

| Function | Draws | When |
|---|---|---|
| `drawOverview` | the cards, one per session, and the page line at the bottom | Abra connected, no session open |
| `drawZoom` | one session full screen: its name and state (`gradTitle`), then the request or the last reply (`drawMarkdown`) | after its key, or the knob's press |
| `drawPrompt` | a permission request or a question with its choices, as four boxes or a list | the selected session waits for an answer from the keypad |
| `drawKeyMap` | "Keyboard mode": what each key types | no Mac for 3 s |
| `gradTitle` | the title bar of a full-screen page | |
| `drawMarkdown`, `mdLayout` (`md.h`) | headings, bold, code, lists and paragraphs of a reply | |
| `drawWrapped`, `mixDraw`, `fitText`, `mixWidth` | text: wrapped, one line, cut to a width, measured | |
| `showLeds` | the key lights (not the screen): each key's colour from its action and its session's state | every 30 ms |
| `checkTouchV2` | nothing: it turns a tap or a drag into the key or the scrolling it stands for | v2.1 only |

Numbers to know:

- **The grid.** `OV_COLS = 4, OV_ROWS = 2, PAGE = OV_COLS * OV_ROWS`: the overview's cards, and how many sessions
  a page holds. The card size follows (`OV_W`, `OV_H`). Session key N (`slot1` … `slot8` in the key map) opens the
  N-th card of the page, so with `PAGE` below 8 the last session keys open nothing on the overview (they still
  pick choices 7 and 8 of a long list), and with `PAGE` above 8 the extra cards are reached with the knob (or a
  tap) only. `OV_COLS = 3` gives six larger cards; the sample picture in [preview/README.md](preview/README.md)
  shows it. The keys stay four to a row, so with three columns card 4 is at the bottom left while its key is
  still the fourth of the top row. To put the keys under their cards again, change the key map (no reflash,
  [docs/KEYMAP.md](../docs/KEYMAP.md)): `slot1 slot2 slot3 none` for the first row and `slot4 slot5 slot6 none`
  for the second; choice 4 of a request then moves with `slot4`.
- **How many sessions.** `MAXS = 16` in the firmware, and the Mac gives out 16 slots. More needs both sides.
- **Choices.** Up to four are drawn as boxes over keys 1–4, more as a list.
- **Heights.** The footer starts at `FOOT_Y = 294`; body lines are `BODY_LH = 27` px apart.
- **Colours.** The `S_…` constants at the top of the screen section (page, text, state colours). The key lights'
  colours are not here: they come from the Mac (`cfg`).
- **The screen's own words** are written `TR("中文", "English")`; the Mac's `cfg` picks the language. Session names
  and agents' text are shown as they come.

### Fonts

Text is drawn from the firmware's own bitmap fonts, each one size and one weight, with Chinese (GB2312) and Latin
in the same table:

| Name | Font | Size | Used for | Bytes in flash |
|---|---|---|---|---|
| `N20` | Noto Sans SC 400 | 20 px | body text (`F_BODY`) | 1,449,628 |
| `N20B` | Noto Sans SC 700 | 20 px | bold in body text, headings, the name in a title bar (`F_BOLD`) | 1,490,040 |
| `N28B` | Noto Sans SC 700 | 28 px | titles (`F_TITLE`) | 2,787,356 |
| `N15` | Noto Sans SC 500 | 15 px | card text, footers, small labels (`F_TAB`) | 946,688 |
| `N17B` | Noto Sans SC 700 | 17 px | card names, the choices of a request, key labels (`F_KEY`) | 1,180,724 |
| `JM18` | JetBrains Mono | 18 px | commands and code, Latin only (`F_MONO`) | 6,726 |

There is no scaling: a size that is not in the table needs a new font. The fonts have 8,323,072 bytes of flash
(from 8 MB to 64 KB below the end) and use 7,861,322, so **461,750 bytes are free**. That is room for Latin-only
fonts (a few KB each, like `JM18`) but not for another Chinese one: the smallest, `N15`, takes 946,688. A new
Chinese size has to replace one of the five, and then every place that used the old one changes too (the "Used
for" column).

To estimate a Chinese font before making it: about 3,600 to 4,200 bytes times the pixel size squared (the five
above all fall in that range), so 22 px is about 1.8 to 2.0 MB and 24 px about 2.1 to 2.4 MB. What fits is the
free 461,750 plus the size of the font it replaces. `fontblob.py` gives the exact answer: it stops when the blob
is too big.

To add or replace a font:

1. Make its table: `python3 firmware/tools/cjkfont.py FONT.ttf --one NAME PX --bpp 4` with `--ascii` (Chinese and
   Latin) or `--ascii-only` (Latin), and `--weight W` for a variable font. It needs Pillow (`pip install pillow`)
   and the font file, which is not in the repository: Noto Sans SC is `NotoSansSC[wght].ttf` in
   `ofl/notosanssc` of github.com/google/fonts (17.8 MB, a download to ask the owner about); the header of
   `cjkfont.py` lists the commands for the six fonts above and the other sources. It writes
   `agentkeypad/cjk_<name>.h`.
2. Add the name to `FONTS` in `tools/fontblob.py`, and to the `CJKFont N20, …` line and the `want[]` list in
   `fontsBegin()` in the sketch. To replace a font, take the old name out of those three places, point its
   `MixFont` at the new one, and delete its `cjk_<name>.h`. `fontblob.py` stops if the blob no longer fits.
3. Use it: a `MixFont` (`static MixFont F_BIG = {nullptr, &NAME, baseline};` beside `F_TITLE`), then
   `mixDraw(g, text, x, y, F_BIG)`. `baseline` is how far the text's baseline sits below the `y` you draw at,
   in pixels: one or two less than the size (14 for 15 px, 16 for 17, 19 for 20, 26 for 28). Move what sits
   below the text: nothing reflows by itself.
4. Look at it in [preview/](preview/README.md). On the keypad, the fonts must be flashed again
   (`sh firmware/build.sh v2 all`, about 2 minutes): until then the keypad says its fonts are from another build.

The fonts' licences are in `agentkeypad/fonts-licences/` and `agentkeypad/OFL-NotoSansSC.txt`. The v1 keypad uses
1-bit fonts compiled into the program (Fusion Pixel 12, WenQuanYi Bitmap Song 16, Noto Sans SC).

`tools/screen_mock.py` is an older Python redrawing of the v1 keypad's tab-strip screen. It does not draw the v2
screen; use [preview/](preview/README.md).

## Bring-up test

`bringup-v2/` is a small sketch that only checks the hardware (supply, keys, knob, lights, microphone, sensor) and
prints what it sees. Build and flash it with `sh firmware/bringup-v2/build.sh [flash]`. See `docs/BUILD.md`.
