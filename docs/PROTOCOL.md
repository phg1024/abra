# The serial protocol between the keypad and the Mac

[中文](PROTOCOL.zh.md)

This page is for someone changing one side: the firmware (`firmware/agentkeypad/agentkeypad.ino`) or the Mac
service (`app/Abra/Sources/AgentDeck/Deck.swift` and `Keypad.swift`). It describes what the code does today.

Terms used here:

- **The keypad**: the firmware.
- **The Mac**: the agentdeck service that runs inside Abra.app (and, for the tests, as the headless `abrad`).
- **Session**: one agent session (Claude Code or Codex) that the Mac tracks.
- **Slot**: the number, 1 to 16, that the Mac gives a session for as long as the keypad shows it. Both sides
  name a session by its slot.
- **Request**: a permission request or a question that an agent's hook has handed to the Mac. Its id is the
  **rid**, 8 hex characters.

The keypad only shows and reports. The Mac decides everything about sessions; the keypad decides which session is
selected and what is on the screen.

## 1. Transport

- USB CDC serial. The Mac opens the port raw at 115200 baud. It never opens it at 1200 baud: that rate reboots
  the board into its bootloader (`firmware/build.sh` uses it for flashing).
- One JSON object per line, UTF-8, ended by `\n`, in both directions. The field `t` is the message type. Both
  sides drop a line that does not parse, ignore a `t` they do not know, and read every field by name with a
  default, so an added field does no harm.
- The Mac looks for ports named `/dev/cu.usbmodem*` (the environment variable `AGENTDECK_SERIAL` replaces the
  pattern). It opens each one and listens for up to 3 s. It writes nothing to a port until it has read a `hello`
  with `"app": "agentkeypad"` there. A port that sends none is left alone for 60 s (2 s if it has been a keypad
  before).

**Who speaks first.** The keypad. While it has had no line from the Mac in the last 3 s (or never), it sends
`hello` once a second. The Mac answers a `hello` with `keymap`, then `cfg`, then `state`.

**Heartbeats.** Once the Mac is talking, the keypad sends `hb` once a second instead of `hello`. The Mac sends
`state` whenever it differs from the last one it sent, and a bare `hb` when it has sent nothing for 1 s.

**Silence.**

| Side | Limit | What it does then |
|---|---|---|
| Keypad | no parsed line from the Mac for 3 s (`MAC_QUIET_MS`) | Treats the Mac as gone: on a build with a USB keyboard the screen shows the keyboard-mode page and the keys type; `hello` starts again. Any line from the Mac restarts the timer, but the keypad counts the Mac as connected again only after a new `keymap`. |
| Mac | no line from the keypad for 4 s (`KEYPAD_ALIVE_S`) | Logs "keypad went quiet", closes the port and stops holding requests for the keypad. It then tries the port again every few seconds. |

If the keypad sends `hello` in the middle of a connection (it lost the Mac for 3 s), the Mac sends `keymap`,
`cfg` and the full `state` again.

**Line length.**

| Direction | Limit |
|---|---|
| Mac → keypad | The keypad's line buffer holds 24 576 bytes. Bytes past that are dropped, so the line no longer parses and is lost. The Mac keeps a `state` line within 20 000 bytes (`LINE_MAX`, see section 5). |
| Keypad → Mac | The Mac keeps at most 65 536 bytes waiting for a newline. The keypad's lines are far shorter. |

## 2. Keypad → Mac

### `hello`

Sent once a second while the Mac is silent.

| Field | Type | Meaning |
|---|---|---|
| `t` | string | `"hello"` |
| `app` | string | `"agentkeypad"`. The Mac accepts a port only when it reads this. |
| `fw` | string | Firmware version, for example `"0.73"`. See section 5 for its format. |
| `hw` | string | The board this build is for: `"v2"`, `"v2.1"`, `"pico"`, `"nano"`. Since firmware 0.73. |
| `keys` | int | Number of keys: 15 (v2, v2.1), 10 (pico), 12 (nano). The Mac assumes 10 when it is missing. |
| `fonts` | string | v2 and v2.1 only, since firmware 0.69: `"ok"`, `"missing"` (no font data in flash) or `"other"` (font data from another build, still used). |
| `touch` | string | v2.1 only: `"ok"` when the touch chip answered, else `"none"`. |
| `boot` | string | `"watchdog"`, present only when the watchdog rebooted the keypad. The next four fields come with it. |
| `crumb` | int | Where `loop()` was when it stopped: 0 setup, 1 reading serial, 2 hello / heartbeat, 3 keys and knob, 4 key lights, 5 touch, 6 screen, 9 the key-scanning core had stopped. |
| `op` | int | Kind of the last local operation before the reboot: 1 key, 2 knob turn, 3 knob press, 4 knob hold, 5 tap, 6 swipe, 7 talk, 8 enter, 9 scroll, 10 a key the keypad typed itself. |
| `opv` | int | That operation's value (a key index, a number of steps, …), low 16 bits. |
| `opago` | int | The keypad's uptime in ms when that operation happened. |

The Mac stores `fw`, `hw`, `keys`, `fonts` and `touch`, shows them under `keypad` in `GET /state`, and writes a
"keypad connected" line (and, with `boot`, a reboot line) to its log.

### `hb`

Sent once a second while the Mac is talking. All fields but `t` are health readings; the Mac logs or republishes
them and never acts on them.

| Field | Type | Builds | Meaning |
|---|---|---|---|
| `t` | string | all | `"hb"` |
| `up` | int | all | Uptime in seconds. |
| `lmax` | int | all | Slowest pass of `loop()` since the last `hb`, in ms. The Mac logs it at 200 or more. |
| `ops` | int | all | Local operations so far. |
| `heap` | int | RP2040 / RP2350 | Free heap in bytes. The Mac logs it once per 10 minutes of uptime. |
| `vs` | int | RP2040 / RP2350 | Supply voltage in mV (v2: VBUS; pico: VSYS). Under 4500 mV, after the first 30 s, the Mac logs a warning. |
| `c1` | int | RP2040 / RP2350 | Key scans on core 1 since the last `hb` (about 1000 a second). |
| `mic` | bool | v2, v2.1 | The mic switch is on. |
| `als` | int | v2, v2.1 | Light sensor reading, 0 to 4095. |
| `amb` | int | v2, v2.1 | Room light as the key lights and backlight use it, 0 to 255. |
| `mn`, `mms` | int | v2, v2.1 | Microphone samples handed to the Mac since the last `hb`, and over how many ms. |
| `mlv` | int | v2, v2.1 | RMS level of those samples, measured before the mic switch mutes. |
| `mus`, `musx` | int | v2, v2.1 | Time spent in the microphone filter since the last `hb`, total and longest pass, in µs. |
| `mdr` | int | v2, v2.1 | Microphone stream resyncs so far. |

### `key`

Every debounced key edge, for diagnosis. The Mac logs the presses (`keypad op key <i>`) and does nothing else
with it.

| Field | Type | Meaning |
|---|---|---|
| `t` | string | `"key"` |
| `i` | int | Key index (matrix order, from 0). |
| `down` | bool | Pressed or released. |

### `op`

Every operation the keypad handles by itself, so the last one before a hang is in the Mac's log (`keypad op <k>
<v>`). The Mac does nothing else with it.

| `k` | `v` |
|---|---|
| `local` | Index of a key the keypad typed as a USB keyboard. |
| `talk` | 1 when the talk key goes down, 0 when it comes up. |
| `enter` | 1 when the Return key goes down. |
| `press`, `hold` | 0. The knob was pressed, or held. |
| `knob` | Steps the knob turned (signed). |
| `scroll` | With no Mac: steps the knob turned as a mouse wheel. After a touch drag: the page's scroll offset. |
| `touch`, `swipe` | Touch builds: a tap at `y * 1000 + x`; a sideways swipe of `v` pixels. |
| `tabs` | The old tab-strip screen (pico, nano): the first tab shown. |
| `sleep`, `wake` | 0. The keypad entered or left standby. |

### `act`

Something the Mac has to do. Section 4 lists the kinds.

| Field | Type | Meaning |
|---|---|---|
| `t` | string | `"act"` |
| `a` | string | The kind. |
| `slot` | int | The session's slot (`n` in `state`). |
| `rid` | string | The request being answered. With `answer`, `pass`, `approve`, `deny`. |
| `pick` | array | With `answer`: one array of option indexes per question, in the questions' order. |

The Mac answers every `act` with an `ack`.

## 3. Mac → keypad

### `keymap`

Sent in answer to every `hello`, and whenever the key map changes. Receiving it is what makes the keypad count
the Mac as connected. [KEYMAP.md](KEYMAP.md) describes the actions.

| Field | Type | Meaning |
|---|---|---|
| `t` | string | `"keymap"` |
| `keys` | array of strings | One action per key, in index order. The keypad takes as many as it has keys; a `null` entry becomes `none`; keys past the end of the list keep what they had. |
| `press` | string | Action for a short press of the knob. `nextperm` when missing. |
| `hold` | string | Action for holding the knob 600 ms. `nextpage` when missing. |

### `state`

Everything the keypad shows. Sent whenever it changes. The keypad replaces its whole list each time.

| Field | Type | Meaning |
|---|---|---|
| `t` | string | `"state"` |
| `s` | array | Up to 16 session entries, in priority order (the session that needs the user most comes first; `docs/session-states.md` has the order). The keypad reads at most 16. |

The position in `s` decides which session key shows the session: the k-th entry is on key k of its page. The
keypad keeps its own order while one session is shown full screen, so keys do not change under the user, and
takes the Mac's order when the user is back on the overview.

One session entry:

| Field | Type | Meaning |
|---|---|---|
| `n` | int | The session's slot, 1 to 16. The keypad sends it back as `slot`. |
| `st` | string | `perm` (waiting for the user, in any way), `work`, `done`, `err` or `idle`. |
| `name` | string | The session's name, at most 28 characters. |
| `u` | 0 / 1 | Unread: a result (`done`) or an error (`err`) the user has not looked at. |
| `rid` | string | The pending request's id, `""` when there is none. |
| `w` | 0 / 1 | 1: the hook is being held and the keypad may answer this request. 0 with a non-empty `rid`: there is a request, but it has to be answered in the agent's own app. |
| `tool` | string | The tool the request is for (`Bash`, `Edit`, `AskUserQuestion`, …), `""` with no request. |
| `sum` | string | The request in short: the command, the file path, the URL, the question text, or the tool's input as JSON. |
| `msg` | string | The agent's latest reply (for a session the desktop app reports as blocked, that report). |
| `p` | string | The first line of the session's first prompt, at most 40 characters. |
| `q` | object | The choices, present only when `w` is 1 and the request has choices. |

`q`, the choices:

| Field | Type | Meaning |
|---|---|---|
| `k` | string | `"perm"` for a permission request, `"ask"` for a question (AskUserQuestion). |
| `qs` | array | The questions: exactly one for `perm`; for `ask`, as many as the agent asked (its tool allows one to four; the Mac does not cap the number). The keypad reads at most 4. |
| `qs[].h` | string | Header: the tool's name for `perm`; the question's short header for `ask` (at most 24 characters). |
| `qs[].q` | string | The question's text (at most 300 characters); `""` for `perm`. |
| `qs[].m` | 0 / 1 | 1: several options may be chosen. |
| `qs[].o` | array | The options, each `[label, description]`. The keypad reads at most 8. For `ask`: labels at most 60 characters, descriptions 160. For `perm`: "Allow", then "Always allow" when the agent suggested a rule to add, then "Deny", in the keypad's language. "Deny" is always last. |

The keypad adds one more choice of its own after the options, "answer in the agent's app"; it is not in `o` and
is sent as the `pass` act, not as an index.

A `state` entry whose `w` is 1 and whose `rid` differs from the one that slot had in the previous `state` is a
new request: the keypad selects that session and wakes from standby.

Example:

```json
{"t": "state", "s": [
  {"n": 3, "st": "perm", "name": "build fix", "u": 0, "rid": "9f2c41aa", "w": 1, "tool": "Bash",
   "sum": "rm -rf build", "msg": "", "p": "clean up and rebuild",
   "q": {"k": "perm", "qs": [{"h": "Bash", "q": "", "m": 0,
         "o": [["Allow", "Just this once"], ["Deny", ""]]}]}},
  {"n": 1, "st": "done", "name": "docs", "u": 1, "rid": "", "w": 0, "tool": "", "sum": "",
   "msg": "Both files are updated.", "p": "update the docs"}
]}
```

### `cfg`

The keypad's look. Sent in answer to every `hello` and whenever a setting changes. What a message names changes;
everything else stays as it was. It also wakes the keypad.

| Field | Type | Meaning |
|---|---|---|
| `t` | string | `"cfg"` |
| `led` | object | Key light settings, below. |
| `scr` | object | Screen state colours `perm`, `work`, `done`, `err`, `idle`, each `[r, g, b]`. Used by the pico and nano builds only; v2 and v2.1 keep their own screen colours. |
| `idle` | int | Minutes untouched before standby; 0 means never. |
| `lang` | string | `"zh"` for Chinese; anything else is English. The Mac always sends `zh` or `en`. The keypad stores it and starts in that language next time. |

`led`:

| Field | Type | Meaning |
|---|---|---|
| `perm`, `work`, `done`, `read`, `err`, `idle` | `[r, g, b]` | Session state colours (`read` is a result already seen). |
| `approve`, `deny`, `talk`, `talkOn`, `enter`, `enterOn`, `esc`, `backspace`, `other`, `offline` | `[r, g, b]` | Colours of the other keys, by action; `talkOn` and `enterOn` while held. `offline` is a slow blink on the first key while there is no Mac, shown only when that key has no typing action. |
| `lv` | `[a, b, c]` | Brightness out of 255: the selected session's key, the other session keys, every other key. |
| `keys` | array | Per key, in index order: its own colour `[r, g, b]`, or `null` for the colour its action gives it. |
| `trim` | array | Per key `[r, g, b]` out of 255, to correct an off-tint light. The Mac sends it only to a 10-key keypad. |

### `ack`

The answer to an `act`.

| Field | Type | Meaning |
|---|---|---|
| `t` | string | `"ack"` |
| `a` | string | The act's kind, repeated. |
| `slot` | int | The act's slot, repeated. |
| `ok` | bool | Whether it was done. |
| `error` | string | Why not, when `ok` is false. |

The keypad shows a short note for it: "Approved", "Denied", "Answered", "Marked read" and so on when `ok` is
true, "Failed: <error>" when it is false. For `focus` it shows a note only on failure.

### `hb`

`{"t": "hb"}`. Sent when the Mac has had nothing else to send for 1 s. It only keeps the keypad's silence timer
from running out.

### `demo` and `fill`

Sent on request of the Abra app or of the HTTP routes `POST /demo` and `POST /fill`.

| Message | Fields | Meaning |
|---|---|---|
| `demo` | `what` (string), `ms` (int) | Show the colour named `what` (a colour name from `led`) on the keys it belongs to for `ms` milliseconds. The Mac sends 500 to 30 000; the keypad uses 5000 when `ms` is missing. |
| `fill` | `rgb` (`[r, g, b]`), `ms` (int) | Fill the whole screen with one colour for `ms` milliseconds, to check how the screen sits in the case. The Mac sends 500 to 600 000; the keypad uses 60 000 when `ms` is missing. |

## 4. The act kinds

For every `act` the Mac first finds the session that has the slot. If none has it, the answer is
`{"ok": false, "error": "empty slot"}`. Otherwise the session counts as used on the keypad, which lets it keep
its slot for the next 10 minutes even when more than 16 sessions compete.

| `a` | When the keypad sends it | What the Mac does |
|---|---|---|
| `answer` | The user chose among the choices and confirmed. The Approve and Deny keys on a permission request also send it, with `pick` `[[0]]` (allow once) and `[[last index]]` (deny). | Checks the request (below) and the `pick`: one array per question, none empty, one index unless the question allows several, every index in range. For `perm` the index selects allow, always allow or deny by position. For `ask` the labels become the question's answers. The held hook then returns that result. |
| `pass` | The user picked "answer in the agent's app": the keypad's extra choice, the Esc key, or Deny on a question. | Checks the request, then lets the held hook return nothing, so the agent shows its own dialog, and opens the session in its desktop app. |
| `seen` | v2, v2.1: a session was shown full screen for 1.5 s or more and the user then left it. Also a key with the `seen` action. No `rid`. | Marks an unread result or error as seen. Always `ok`. |
| `focus` | 600 ms after the user selected a session by hand (key, knob or touch). No `rid`. | Opens the session in its desktop app (a Claude desktop session or a Codex thread). For any other session the answer is an error, "not a desktop session". |
| `approve`, `deny` | Only builds that do not show choices send them: the nano build for its Approve and Deny keys, and the pico build if the knob's `press` or `hold` is set to one of them. On v2 and v2.1 the Approve and Deny keys send `answer` while choices are shown and type Tab / Escape otherwise; those builds would send `approve` or `deny` only from the knob, for a held request that came without usable choices, which the current Mac does not send. | Checks the request, then allows once or denies. |
| anything else | A key whose action the firmware does not know passes its name on. | `{"ok": false, "error": "<a>: not implemented yet"}` |

The checks on a request, for `answer`, `pass`, `approve` and `deny`, with the error text when one fails:

| Check | Error |
|---|---|
| The request is at least 0.5 s old (`MIN_SHOWN_S`). `pass` skips this check. | `too soon: look at the request first` |
| The session still has a pending request and its id equals `rid`. | `that request is no longer pending` |
| The request is one the keypad may answer (`w` was 1). | `this request is not waiting for the keypad; answer it in Claude Code` |
| For `answer`: the `pick` fits the choices. | `not a valid answer` |

The keypad has a guard of its own before it sends an answer: the request must have been on the screen, selected,
for 600 ms (`SHOW_MS`). A press meant for a request that was just replaced by another is therefore never sent
with the new request's `rid`. Only an `act` with the matching `rid` can ever make a hook answer "allow".

## 5. Limits and rules

- **16 sessions.** `SLOTS` in `Deck.swift` and `MAXS` in the firmware are both 16 and must stay equal: the Mac
  never sends more entries or a larger `n`, and the keypad's tables are that size. With more than 16 sessions the
  Mac moves a slot from the session that has been quiet longest to the one that needs it, so a slot number can
  come to mean another session.
- **Text budget.** Before sending `state`, the Mac cuts `name` to 28 characters and gives each session the same
  allowance for `sum` and for `msg`: 4800 (`TEXT_BUDGET`) divided by the number of sessions, but at least 160 and
  at most 900 characters. `p` is cut to 160 (it is stored at 40 or less, so this changes nothing). If the line is
  still over 20 000 bytes it multiplies the allowance by ¾ and tries again, until the line fits or the allowance
  is 60 or less. `q` is not shortened in this step; its parts are cut when the request arrives (see `qs`
  above).
- **Key count.** `hello.keys` selects the default key map (15 or 10 keys; any other count gets the 10-key list)
  and is the length `POST /keymap` requires. A `keys` list in `keymap.json` of another length is ignored.
- **The firmware version is dotted integers.** `fw` must look like `0.73` or `0.73.1`. The Mac holds an agent's
  question (AskUserQuestion) for the keypad only when `fw` parses that way and is 0.47 or later; with any other
  text (`0.73-test`, `dev`) questions are never held and go to the agent's own dialog. Permission requests are
  held for any attached keypad, whatever its `fw`. `install/doctor.py` also compares `fw` with the version in the
  source.
- **There is no protocol version number.** Compatibility rests on `fw`, on `keys`, and on both sides ignoring
  what they do not know. A new field or message type is safe to add. Renaming or removing a field, or changing a
  type, needs both sides changed and the other side's older versions considered.
- **What the Mac gates on a live keypad.** A permission request or question is held only while a keypad is
  attached (a line within the last 4 s), the session has a slot, and the session is one whose app can be driven
  this way (a Claude desktop session; for permission requests also Codex). An HTTP client that polls
  `GET /state` with the header `X-Agentdeck-Controller: 1` counts as an attached keypad for permission requests.
  Otherwise the hook returns at once and the agent asks in its own dialog.

## 6. Testing one side without the other

**The Mac side, with a fake keypad.** `tests/test_keypad.py` needs no hardware. It starts `abrad` with
`AGENTDECK_SERIAL` set to a pseudo-terminal and plays the keypad on the other end. Its `FakeKeypad` sends
`{"t": "hello", "app": "agentkeypad", "fw": "test"}` every half second until a `keymap` arrives, then `hb` every
half second; it records every `state` and can send any line. The test drives real hook events through
`agentdeck-hook` and checks: `keymap` after `hello`; a `state` line for a new session; a held request with `w`
1 and its `sum`; the "too soon" and wrong-`rid` refusals; `approve` making the hook allow; an unknown act; an
empty slot; `seen`; the 17th session; the Mac detaching after the keypad goes silent, and attaching again. It is
the shortest working example of the keypad's side of the protocol. Because its `fw` is `"test"` and it sends no
`keys`, it is treated as a 10-key keypad that cannot answer questions.

**The Mac side, with no keypad.** `tests/test_flow.py` runs `abrad` with a serial pattern that matches nothing
and talks to the HTTP API instead (`POST /key` stands in for `act`; `AGENTDECK_TEST_CHOICES=1` stands in for a
keypad that shows choices). It covers the hooks, the `q` payload for permissions and questions, `answer` and
`pass`, Codex, the 16 slots, `/keymap` and `/look`.

Both build the Swift package first; `ABRA_BIN=<folder with abrad and agentdeck-hook>` skips the build.
`swift test --package-path app/Abra` checks the session state machine behind `st` and `u`.

**The keypad side, with a scripted Mac.** `sh firmware/preview/preview.sh` compiles the firmware for the computer
and runs it against scenes: JSON files that send it lines as the Mac would (`state`, `keymap`, `cfg`), press keys,
turn the knob, and save the screen. Each scene's log holds every line the keypad sent (`hello`, `hb`, `key`, `op`,
`act`) with its time, and every key it typed over USB, so a change to what the keypad sends or shows can be checked
without a keypad ([firmware/preview/README.md](../firmware/preview/README.md)). It is not an automated test:
nothing compares the results. `tests/test_md.cpp` covers the screen's Markdown parser.

**On a keypad.** Compile (`sh firmware/build.sh v2`), flash, and read the Mac's log
(`~/Library/Logs/agentdeck.log`), where each connection (with `fw`, `hw`, `keys`), every `act` with its answer,
every `op` and every key press appears.

## Known inconsistencies

Places where a name in the source says something other than what the code does. This page follows the code.

1. `KEY_ACTIONS` in `Deck.swift` leaves out `prev`, `nextperm` and `nextpage`, which the firmware runs and which
   are the defaults for the knob. `POST /keymap` therefore refuses them for a key, while `keymap.json` passes
   them through unchecked.
2. The reboot log line in `Keypad.swift` knows `op` codes 1 to 9 and loop steps 1 to 6; the firmware also
   reports `op` 10 (a key the keypad typed itself) and `crumb` 0 and 9.
3. `actionName` in `KeysView.swift` has names for `interrupt`, `prev` and `nextperm`, which the app never offers;
   `interrupt` is not implemented on either side.
