# Using Abra

[中文](GUIDE.zh.md)

Abra keeps an eye on the coding agents on your Mac (Claude Code and Codex). The lights show which are working,
which are done and which are waiting for you, and when an agent needs a yes or a choice, you answer on the
keypad without switching windows.

![Abra from above](guide/keypad-en.png)

## Get started

1. Connect Abra to your Mac with a USB-C cable.
2. Open the Abra app. Once the keypad is connected, the Abra icon appears in the menu bar.
3. Use Claude Code or Codex as usual. Each session gets its own card on the screen.

> The first time on a Mac, install the background service and the hooks: see "Quick start" in the
> [README](../README.md).

## The lights

Each card, and the key under it, shows its session's state in colour.

![What the lights mean](guide/lights-en.png)

- **Amber**: waiting for you. A fast blink means you can answer on the keypad. A slow pulse means you need to
  answer on the Mac.
- **Blue**: working.
- **Violet**: done. It dims once you've looked at it.
- **Red-orange**: something went wrong.

## Overview

The eight cards line up with keys 1–8: the top-left card is key 1, the bottom-right card is key 8. Sessions that
need you come first: waiting, then errors, then done, then working and idle.

- **Press a number**: open that session and read its latest reply. Press it again to go back.
- **Turn the knob**: move the selection (the selected card is filled with colour).
- **Press the knob**: open the selected session. Press again to go back.

Opening a session also brings its window forward on the Mac. Viewing it for 1.5 seconds marks it as seen.

**More than eight sessions**: turn the knob past the last card to show the next eight. The keys and lights follow
the page. After 15 seconds untouched, Abra goes back to the first page. It shows up to 16 sessions.

## Read a reply

An open session shows the agent's latest reply, with headings, bold, code and lists formatted.

- **Turn the knob**: scroll.
- **Press another number**: switch to that session.
- **Press the same number, or the knob**: back to the overview.

## Answer

When a session needs your permission, Abra selects it for you. Its card turns amber with a gold star, and
Approve and Deny light up.

- **Approve** (green): allow this once.
- **Deny** (red): refuse.

A press in the first moment after a request appears is ignored, so you see it before you answer.

**When an agent offers 2 to 4 choices:**

- Press **1–4** to pick one. The keys light in the same colours as the choices on the screen.
- Or turn the knob to a choice and press it.
- For questions that allow several answers, press **Return** when you're done.
- Press **Esc** to answer on the Mac instead.

## Talk

Abra has a built-in microphone. Connected to a Mac, it shows up as a USB microphone named "Abra Mic", for calls
and dictation alike.

1. Slide the mic switch on; the blue light comes on. With the switch off, the Mac hears nothing.
2. Holding **Talk** is the same as holding the right Control key. Set your dictation app to "hold right Control
   to talk", then hold Talk to speak and let go to stop.
3. Press **Return** to send what you dictated.

Talk pulses violet while idle, glows steady while held, and stays dim violet with the mic switch off. If you don't
dictate, give the key another job in the Abra app.

> Optional: [Cadabra](https://github.com/phg1024/Cadabra) is a dictation tool that records while right Control is
> held. With it installed there is nothing to set up: hold Talk and speak to your agent.

## Other keys

- **Space**: the space bar.
- **Esc**: the same as Esc on your Mac's keyboard.
- **Delete**: Backspace.
- **Return**: Return.

## Automatic adjustments

- **Brightness**: in a dark room, the screen and key lights dim.
- **Standby**: after 15 minutes untouched, the key lights turn off and the screen dims. Press any key or turn the
  knob to wake it; that first touch only wakes it. A new permission request wakes it by itself.

## Without the Mac service

Abra also works as a plain keypad: 1–8 type numbers, Approve is Tab, Deny and Esc are Escape, Delete is Backspace,
Space is Space, Return is Return, and the knob scrolls like a mouse wheel. The screen shows what each key types.

## The Abra app

Click the Abra icon in the menu bar to see every session's state. Its six dots are the first six sessions, in
the same colours as the keys. Choose "Open Abra…" for settings:

- **Keys**: set any key's action (a session, Approve, Deny, Next session, Talk, Return, Space, Esc, Delete, or a
  shortcut such as ⌘Z) and its colour. Changes apply right away, with no reflashing.
- **Colours**: key light brightness and colours.
- **Status**: whether the keypad is connected, the language (English or Chinese), and opening at login.

## Supported agents

- **Claude Code** (command line and desktop app): everything above.
- **Codex** (command line and desktop app): cards, states, opening a session, jumping to its window, and approve
  or deny from the keypad. Choice questions from Codex can't be answered on the keypad yet.
