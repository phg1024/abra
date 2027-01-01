# Abra: notes for AI agents

- **Asked to set up Abra on a Mac?** Follow [docs/SETUP.md](docs/SETUP.md) (Chinese: [docs/SETUP.zh.md](docs/SETUP.zh.md)).
  Run `python3 install/doctor.py` before you start and after every step; it is read-only and says how to fix each
  failed check. Stop and ask the person for the steps marked USER.
- **Asked how to use it?** [docs/GUIDE.md](docs/GUIDE.md) / [docs/GUIDE.zh.md](docs/GUIDE.zh.md).
- **Building the hardware:** [docs/BUILD.md](docs/BUILD.md) / [docs/BUILD.zh.md](docs/BUILD.zh.md).
- **Asked to change something** (a key, the screen, a colour, the firmware)? See "Changing Abra" below before
  touching the firmware: most changes need no reflash.
- Docs come in pairs: `X.md` (English) and `X.zh.md` (Chinese). Change both together.
- Tests (no keypad needed): `/usr/bin/python3 tests/test_flow.py`, `/usr/bin/python3 tests/test_keypad.py`,
  `/usr/bin/python3 tests/test_memory.py` (about a minute),
  `swift test --package-path app/Abra`. The Mac side (the service and the hook) is Swift, in `app/Abra/`.

## Changing Abra

Three parts: the **keypad** (firmware, `firmware/agentkeypad/agentkeypad.ino`), the **Mac service** inside
Abra.app (`app/Abra/Sources/AgentDeck/`), and the agents' **hooks**. The keypad shows and reports; the Mac decides.

| The person wants | Change | Reflash the keypad? | Read |
|---|---|---|---|
| A key to do something else (another session key, a shortcut such as ⌘K) | the key map, on the Mac: the Abra app's Keys page, `POST /keymap`, or `~/.config/agentdeck/keymap.json` | no | [docs/KEYMAP.md](docs/KEYMAP.md) |
| Other key light colours or brightness, the screen in Chinese or English, another sleep time | the Abra app, or `POST /look` | no | `DEFAULT_LOOK` in `app/Abra/Sources/AgentDeck/Deck.swift` |
| Sessions shown in another order, or other rules for what counts as waiting | the Mac service (Swift), then `sh app/build.sh` | no | [docs/session-states.md](docs/session-states.md) |
| A different screen: layout, card size, fonts, wording | the firmware | yes | [firmware/README.md](firmware/README.md), "The screen" |
| A key or the knob to behave differently on the keypad itself (a sequence of keys, a new local action) | the firmware | yes | [firmware/README.md](firmware/README.md), [docs/KEYMAP.md](docs/KEYMAP.md) |
| A new message or field between the keypad and the Mac | both sides | yes, and rebuild the app | [docs/PROTOCOL.md](docs/PROTOCOL.md) |

Before and while changing the firmware:

1. **See it without a keypad.** `sh firmware/preview/preview.sh` runs the firmware on the computer and saves the
   screen as PNG files, with a log of what the keypad would send and type
   ([firmware/preview/README.md](firmware/preview/README.md)). Use it to try a layout before anyone flashes.
2. **Know the board.** `python3 install/doctor.py` prints `board v2` or `board v2.1` for the keypad that is plugged
   in (a keypad with firmware older than 0.73 does not say, and is shown as v2: ask the owner whether its screen
   was rewired for touch). Each has its own target (`sh firmware/build.sh v2 …` / `v2.1 …`); the wrong one leaves
   the screen dark or the touch dead. Always name the board: with none, `build.sh` builds the old v1 firmware.
3. **Compiling is safe, flashing is the owner's call.** `sh firmware/build.sh v2` only compiles. `… v2 flash`
   writes to the keypad: do it only when the person said so, after `pkill -x Abra` (the app holds the serial port),
   and open the app again afterwards. Fonts are flashed separately (`… v2 fonts`, 2 minutes) and only when they
   changed.
4. **Keep the version a dotted number and raise it** (`FW` at the top of the sketch; `0.73.1` for a change of
   your own). The Mac compares it numerically; a suffix such as `0.73-mine` silently stops the keypad from
   answering requests. `doctor.py`'s `firmware` check fails until the keypad runs the new number.
5. **It cannot be bricked, and every change can be undone.** To go back, restore the sketch (`git checkout`) and
   flash again. If new firmware does not start: unplug, short the two **JP1 (BOOT)** pads while plugging in, and
   the board appears as an `RP2350` drive; `sh firmware/build.sh v2 all` writes the program and the fonts again.
   Shorting the pads is a step for the person.
6. **Afterwards:** `python3 install/doctor.py`, the tests above if the Mac side changed, and
   `python3 tests/test_usbmic.py` (needs the keypad) if the change is near USB, timing or the microphone.
