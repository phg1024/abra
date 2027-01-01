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

> The first time on a Mac, install the Abra app and the agents' hooks: see [SETUP.md](SETUP.md). The app is what
> connects the agents to the keypad, so keep it running (it opens at login, in the menu bar).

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

For a Claude desktop or Codex session, selecting it (opening it, or resting on its card for a moment) also brings
its window forward on the Mac. A session you open for 1.5 seconds or more counts as seen once you leave it.

**More than eight sessions**: hold the knob down for a moment, or turn it past the last card, to show the next eight. The keys and lights follow
the page. After 15 seconds untouched, Abra goes back to the first page.

**More than 16 sessions**: the keypad holds 16. A session that is new, or that does something again, takes the
place of the session that has been quiet the longest among those you have read or that are idle. A session that is
waiting for you, unread or running keeps its place, and so does one you used on the keypad in the last 10 minutes.
The session that lost its place is still there: it comes back to the keypad as soon as it does something.

## Read a reply

An open session shows the agent's latest reply, with headings, bold, code and lists formatted.

- **Turn the knob**: scroll.
- **Press another number**: switch to that session.
- **Press the same number, or the knob**: back to the overview.

While you are in a session, every session keeps its number. The overview reorders when you go back.

## Answer

When a session needs your permission, Abra selects it and shows the request full screen, under an amber title bar
with a gold star. Approve and Deny light up fully.

- **Approve** (green): allow this once.
- **Deny** (red): refuse.
- **1–3**: pick one of the choices on the screen (allow once, always allow, deny), then press **Return** or the knob.

Return or the knob on its own does nothing until you have picked a choice, so a stray Return can't allow anything.
When nothing is waiting, Approve types Tab and Deny types Escape (which stops a running Claude Code turn).

A press in the first moment after a request appears is ignored, so you see it before you answer.

**When an agent offers 2 to 4 choices:**

- Press **1–4** to pick one, then **Return** to send it. The keys light in the same colours as the choices on the
  screen; the one you picked is the brightest.
- Or turn the knob to a choice and press it.
- For questions that allow several answers, press each number you want, then **Return**.
- Press **Esc** to answer on the Mac instead.

## Talk

Abra has a built-in microphone. Connected to a Mac, it shows up as a USB microphone named "Abra Mic", for calls
and dictation alike.

1. Slide the mic switch on; the status light next to it comes on. With the switch off, the mic is not even clocked, and the Mac hears only silence.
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
  knob to wake it; that first touch only wakes it. A permission request you can answer on the keypad wakes it by itself.

## Without the Abra app

Abra also works as a plain keypad: 1–8 type numbers, Approve is Tab, Deny and Esc are Escape, Delete is Backspace,
Space is Space, Return is Return, and the knob scrolls like a mouse wheel. The screen shows what each key types.

## The Abra app

Click the Abra icon in the menu bar to see every session's state. Its six dots are the first six sessions, in
the same colours as the keys. Choose "Open Abra…" for settings:

- **Keys**: set any key's action (a session, Approve, Deny, Next session, Talk, Return, Space, Esc, Delete, or a
  shortcut such as ⌘Z) and its colour. Changes apply right away, with no reflashing. Every action, and how to
  change keys from a script: [KEYMAP.md](KEYMAP.md).
- **Colours**: key light brightness and colours.
- **Status**: whether the keypad is connected, the language (English or Chinese), and opening at login. The keypad's
  screen uses the same language; session names and the agents' own text stay as they are.

Quitting Abra disconnects the keypad from the agents: they ask in their own dialogs again until you open it.

## Supported agents

- **Claude Code desktop app**: everything above.
- **Claude Code in a terminal**: cards, states and replies. Permission requests and questions are answered in the
  terminal, and there is no window to jump to.
- **Codex** (command line and desktop app): cards, states, opening a session, jumping to its window, and approve
  or deny from the keypad (jumping opens the thread in the Codex app). Choice questions from Codex can't be answered
  on the keypad yet. When Codex's own auto-review answers approvals, those never reach the keypad: the session just
  keeps working.
