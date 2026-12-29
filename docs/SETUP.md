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

```sh
git clone https://github.com/phg1024/abra.git
cd abra
python3 install/doctor.py
```

Needs macOS 14 or later. If `git` or `/usr/bin/python3` is missing, install the Command Line Tools: run
`xcode-select --install` (**USER**: a system dialog asks them to confirm).

## 1. Background service

```sh
sh install/install.sh
```

Installs the small service that connects the agents to the keypad: a launchd user agent running
`~/.local/share/agentdeck/agentdeck.py` on 127.0.0.1:47823, plus the hook script `~/.local/bin/agentdeck-hook`.
It starts at login. Log: `~/Library/Logs/agentdeck.log`.

Checks: `service-files`, `service-current`, `service-loaded`, `service-answers`.

## 2. Agent hooks

Claude Code (command line and desktop app):

```sh
python3 install/install_hooks.py
```

Adds Abra's hooks to `~/.claude/settings.json` and keeps everything else in that file. The first run saves a
backup beside it (`settings.json.bak-YYYYMMDD`). New sessions pick the hooks up; restart sessions that were already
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
arduino-cli core update-index && arduino-cli core install rp2040:rp2040
arduino-cli lib install FastLED LovyanGFX ArduinoJson
```

Without Homebrew, ask the person before installing it, or get arduino-cli from
https://arduino.github.io/arduino-cli/. Check: `firmware-tools`.

### 4b. A board with no firmware yet

**USER**: unplug the keypad, short the two **JP1 (BOOT)** pads on the board (tweezers or a jumper), and plug it
in again while they are shorted. A drive named `RP2350` appears in Finder. If the keypad already runs Abra
firmware, skip this: the flash step resets it over USB.

### 4c. Flash

```sh
launchctl bootout gui/$(id -u)/dev.abra.agentdeck   # the service holds the keypad's port; stop it first
sh firmware/build.sh v2 flash                       # compile, then copy to RP2350 or upload over USB
sh install/install.sh                               # start the service again
```

The keypad restarts on its own. Run the doctor: `keypad` and `firmware` should pass, and `mic` should find
"Abra Mic". The firmware is for the 3.5-inch screen.

## 5. The Abra app

```sh
sh app/build.sh
open ~/Applications/Abra.app
```

Builds the menu bar app (needs the Command Line Tools or Xcode) and installs it in `~/Applications`. It opens at
login from now on. Checks: `app`, `app-running`.

## 6. Done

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
python3 install/doctor.py      # it says if the app or the firmware needs rebuilding
```

If the doctor says the firmware is behind, do step 4c. Rebuild the app with `sh app/build.sh` after updates to
`app/`.

## Remove

```sh
python3 install/install_hooks.py --remove
python3 install/install_hooks.py --codex --remove
sh install/install.sh --remove
rm -rf ~/Applications/Abra.app
```

The settings in `~/.config/agentdeck/` and the files in `~/.local/share/agentdeck/` stay; delete them too for a
clean slate.

## When a check fails

| Check | What to do |
|---|---|
| `service-answers` | `sh install/install.sh`, then read the end of `~/Library/Logs/agentdeck.log` |
| `keypad` | Try another cable (some carry power only) or another port. Dark screen: step 4 |
| `firmware` | Step 4c |
| `mic` | Unplug and replug the keypad. Still missing: reflash (4c) |
| `claude-hooks` | `python3 install/install_hooks.py`, then restart the Claude Code sessions |
| `codex-hooks` | `--codex` as in step 2, and the person trusts the hooks again (Codex asks after any change) |
| `app` | `sh app/build.sh`; if `swift` is missing, `xcode-select --install` |
