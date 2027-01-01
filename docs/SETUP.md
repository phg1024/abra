# Set up Abra on a Mac

[中文](SETUP.zh.md)

This page is written so that an AI coding agent (Claude Code, Codex, or similar) can set up Abra by itself. To use
it, open an agent in any folder and say:

> Set up Abra on this Mac by following docs/SETUP.md in https://github.com/phg1024/abra

You can also follow it by hand. It covers the Mac side and flashing the keypad. Building the board and the case is
in [BUILD.md](BUILD.md).

## For the agent: how to work through this

- Do the steps in order. Before step 1 and after every step, run `python3 install/doctor.py` from the repo root.
  It changes nothing, prints one line per check (✓ pass, ✗ fail, – not applicable) and a `fix:` line for each
  failure. `--json` gives the same as JSON. Exit code 0 means every required check passed.
- Skip a step when its checks already pass. Run the commands as written; none of them need `sudo`.
- Steps marked **USER** need the person: something physical, or a decision only they can make. Stop, tell them
  exactly what to do, and wait for them to say it's done.
- The installers only touch their own entries and back up files before changing them. Don't edit the person's
  Claude Code or Codex configuration any other way.
- When everything passes, give the person the short guide: [GUIDE.md](GUIDE.md) ([中文](GUIDE.zh.md)).

## 0. Get the code

Needs macOS 14.5 or later. First make sure the Command Line Tools are there (`git`, `/usr/bin/python3` and
`swift` come with them): `xcode-select -p` prints a path when they are. If it doesn't, run `xcode-select --install`
(**USER**: a system dialog asks them to confirm) and wait for it to finish.

```sh
git clone https://github.com/phg1024/abra.git
cd abra
python3 install/doctor.py
```

## 1. The Abra app

```sh
sh install/install.sh
```

Builds the Abra menu bar app (needs Swift 6: Xcode 16 or its Command Line Tools), installs it in `~/Applications`
and opens it. The app is the service that connects the agents to the keypad: it answers their hooks on
127.0.0.1:47823, talks to the keypad over USB, and ships the hook command
(`~/Applications/Abra.app/Contents/MacOS/agentdeck-hook`). It opens at login from now on, in the menu bar. Log:
`~/Library/Logs/agentdeck.log`. On a Mac that had the older Python service (a launchd agent), the script stops and
removes it, and moves hooks that ran its script to the app's.

Checks: `app`, `app-current`, `old-service`, `app-running`, `service-answers`.

## 2. Agent hooks

Claude Code (only if the person uses it; command line and desktop app):

```sh
python3 install/install_hooks.py
```

Adds Abra's hooks to `~/.claude/settings.json` and keeps everything else in that file. Each run saves a
backup beside it (`settings.json.bak-YYYYMMDD`, at most one a day). New sessions pick the hooks up; restart sessions that were already
open. Check: `claude-hooks`.

Codex (only if the person uses Codex):

```sh
python3 install/install_hooks.py --codex
```

Then **USER**: Codex asks people to trust new hooks themselves. In the Codex CLI, type `/hooks` and trust the
agentdeck entries; in the Codex app, open Settings › Hooks. Check: `codex-hooks`.

## 3. Connect the keypad

**USER**: plug the keypad into the Mac with a USB-C data cable.

- The screen lights up and shows session cards: the keypad has firmware. Run the doctor; if `keypad` and
  `firmware` pass, skip step 4.
- The screen stays dark, or the doctor says the firmware is older than this checkout: do step 4.

## 4. Flash the firmware (only when needed)

### 4a. Tools (once)

```sh
brew install arduino-cli
arduino-cli config add board_manager.additional_urls \
  https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json
arduino-cli core update-index && arduino-cli core install rp2040:rp2040@6.4.0
arduino-cli lib install FastLED@3.10.5 LovyanGFX@1.2.25 ArduinoJson@7.4.3
```

These are the versions the firmware is built and tested with. Without Homebrew, get arduino-cli from
https://arduino.github.io/arduino-cli/ instead; installing Homebrew needs an admin password, so that is **USER**.
Check: `firmware-tools`.

### 4b. A board with no firmware yet

A board with an empty chip shows up as a drive named `RP2350` in Finder by itself. If it doesn't (or its firmware
never connects), **USER**: unplug the keypad, short the two **JP1 (BOOT)** pads on the board (tweezers or a
jumper), and plug it in again while they are shorted; the `RP2350` drive appears. If the keypad already runs Abra
firmware, skip this: the flash step resets it over USB.

### 4c. Flash

```sh
pkill -x Abra                                       # Abra holds the keypad's port; quit it first
sh firmware/build.sh v2 all                         # compile; the program (seconds), then the fonts (~2 min)
open ~/Applications/Abra.app                        # start Abra again: do it even if the flash failed
```

`build.sh` uploads to the first `/dev/cu.usbmodem*` it finds: unplug other boards first.

The fonts live in a part of the flash of their own: `all` writes both, and later updates need only
`sh firmware/build.sh v2 flash` (the program, about 10 seconds). `sh firmware/build.sh v2 fonts` writes the fonts
alone. The keypad restarts on its own. Run the doctor: `keypad`, `firmware` and `fonts` should pass, and `mic` should find
"Abra Mic". The firmware is for the 3.5-inch screen.

**Touch (optional, v2.1).** A v2 board whose screen wires were changed as in
[v2-touch-rewire.png](v2-touch-rewire.png) is a v2.1 and has its own firmware: write `v2.1` wherever this section says
`v2` (`sh firmware/build.sh v2.1 all`). Do not mix them: the v2.1 firmware on a board without the rewiring leaves the
screen dark, and the v2 firmware on a rewired board has no touch. The fonts are the same for both.

## 5. Done

`python3 install/doctor.py` reports "All required checks pass." Then **USER**: look at the keypad. With a Claude
Code or Codex session open, its card is on the screen and its key is lit. Point them to
[GUIDE.md](GUIDE.md) ([中文](GUIDE.zh.md)).

## Optional: dictation

The keypad is also a USB microphone ("Abra Mic"), and holding **Talk** is the same as holding the right Control
key. Any dictation app with a "hold right Control to talk" setting works with it. With
[Cadabra](https://github.com/phg1024/Cadabra) installed there is nothing to set up. Nothing here is required for
the rest of Abra.

## Update

```sh
git pull
sh install/install.sh
python3 install/install_hooks.py            # and --codex, if step 2 used it: picks up changed hooks
python3 install/doctor.py                   # it says if the app or the firmware needs rebuilding
```

`install.sh` rebuilds the app and restarts it. If `firmware` fails, do step 4c with `flash` instead of `all`; if
`fonts` fails, with `fonts`.

## Remove

```sh
python3 install/install_hooks.py --remove
python3 install/install_hooks.py --codex --remove
sh install/install.sh --remove              # quits Abra and deletes ~/Applications/Abra.app
```

**USER**: remove Abra from System Settings › General › Login Items if it is still listed. These stay behind;
delete them too for a clean slate: `~/.config/agentdeck/` (settings), `~/Library/Logs/agentdeck.log`, and the
`settings.json.bak-*` / `hooks.json.bak-*` backups beside the Claude Code and Codex settings.

## When a check fails

| Check | What to do |
|---|---|
| `service-answers` | `open ~/Applications/Abra.app`, then read the end of `~/Library/Logs/agentdeck.log` (another program on port 47823?) |
| `keypad` | Try another cable (some carry power only) or another port. Dark screen: step 4 |
| `firmware` | Step 4c, with `flash` (the program only) |
| `fonts` | Step 4c, with `fonts`. Until then the screen shows "No fonts in flash" at start and Latin text only |
| `mic` | Unplug and replug the keypad. Still missing: reflash (4c) |
| `claude-hooks` | `python3 install/install_hooks.py`, then restart the Claude Code sessions |
| `codex-hooks` | `--codex` as in step 2, and the person trusts the hooks again (Codex asks after any change) |
| `old-service` | `sh install/install.sh` (stops and removes the old Python service) |
| `app` | `sh install/install.sh`; if `swift` is missing, `xcode-select --install` |
| `app-current` | `sh app/build.sh` (it restarts a running Abra) |
| `app-running` | `open ~/Applications/Abra.app` |
