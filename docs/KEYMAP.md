# Changing what the keys do

[中文](KEYMAP.zh.md)

The key map says what each key of the keypad does. It lives on the Mac, in Abra, and not in the firmware: Abra
sends it to the keypad every time the keypad connects. Changing a key never needs a reflash.

There are three ways to change it.

| Way | Takes effect | Checked before it is saved |
|---|---|---|
| The Abra app, **Keys** page | at once | yes |
| HTTP: `POST /keymap` on `127.0.0.1:47823` | at once | yes |
| Editing `~/.config/agentdeck/keymap.json` | the next time the keypad connects: restart Abra, or unplug the keypad and plug it in again | no |

The first two are the same route (the app posts to its own service). This page is about the v2 board, which has
15 keys. The v2.1 board (a v2 with the screen's touch rewired) has the same keys, the same order and the same
defaults. The older 10-key keypad uses the same file with 10 entries.

## The 15 keys

The key map is a list with one entry per key. A key's place in the list is its index, from 0. The order is the
board's matrix order: row by row from the top, left to right. The label is what the Abra app and the figures in
[GUIDE.md](GUIDE.md) call the key.

| Index | Row | Place in the row | Label | Default action |
|---|---|---|---|---|
| 0 | 1 | 1st | 1 | `slot1` |
| 1 | 1 | 2nd | 2 | `slot2` |
| 2 | 1 | 3rd | 3 | `slot3` |
| 3 | 1 | 4th | 4 | `slot4` |
| 4 | 1 | 5th | Esc | `esc` |
| 5 | 2 | 1st | 5 | `slot5` |
| 6 | 2 | 2nd | 6 | `slot6` |
| 7 | 2 | 3rd | 7 | `slot7` |
| 8 | 2 | 4th | 8 | `slot8` |
| 9 | 2 | 5th | Delete | `backspace` |
| 10 | 3 | 1st | Approve | `approve` |
| 11 | 3 | 2nd | Deny | `deny` |
| 12 | 3 | 3rd | Space | `key:space` |
| 13 | 4 | 1st and 2nd (a double-width key) | Talk | `talk` |
| 14 | 4 | 3rd | Return | `enter` |

The knob sits to the right of rows 3 and 4. It is not in the list; it has its own two entries, `press` and `hold`
(below).

The same defaults are in two places, which must agree: `DEFAULT_KEYS` in `app/Abra/Sources/AgentDeck/Deck.swift`
(what Abra sends) and the `keymap` array in `firmware/agentkeypad/agentkeypad.ino` (what the keypad uses until
Abra has sent one).

## The file

`~/.config/agentdeck/keymap.json` holds only what differs from the defaults. It may be missing. Every entry is
optional.

```json
{
  "keys": ["slot1", "slot2", "slot3", "slot4", "key:cmd+k",
           "slot5", "slot6", "slot7", "slot8", "backspace",
           "approve", "deny", "key:space", "talk", "enter"],
  "press": "nextperm",
  "hold": "nextpage"
}
```

- `keys`: one action per key, in index order. It is used only when its length equals the number of keys the
  connected keypad reports (15 for v2). A list of another length is ignored without a message and the defaults
  apply.
- `hold`: the action run once when the knob is held down for 600 ms. Default `nextpage`.
- `press`: the action for a short press of the knob. Default `nextperm`. On the v2 board the firmware decides
  what a short press does while Abra is connected (open or close the selected session, or confirm the highlighted
  choice) and reads `press` only while Abra is not connected, so changing it has no practical effect there.

`hold` and `press` are run by the same firmware function as a key press (`doAction`), but the knob cannot type.
Use the actions that move the selection or report to the Mac (`nextpage`, `nextperm`, `next`, `prev`, `slotN`,
`seen`, `none`). A typing action or a `key:` combination does nothing useful on the knob.

What the two routes accept:

- `POST /keymap` reads only `keys` (and `reset`). It checks the length and every action, writes `keys` into the
  file and keeps the file's other entries. It does not read `press` or `hold`: those can only be changed in the
  file.
- The file is not checked. Abra reads it and sends it on as it is. A key whose action the firmware does not
  know passes the action's name to the Mac when pressed; the Mac refuses it and the screen shows "Failed: …: not
  implemented yet". A file that is not a JSON object is ignored as a whole.

## Actions

"Choices" below means a permission request or a question from an agent that the keypad can answer, shown on the
screen for the selected session.

| Action | With Abra connected | With no Abra |
|---|---|---|
| `slot1` … `slot8` | Opens the N-th session of the page shown, full screen. The same key again goes back to the overview. While choices are shown, the key picks choice N instead (for as many choices as there are). | Types the digit N. |
| `approve` | Choices for a permission request: allow once. Choices for a question: confirm, as `enter` does. Otherwise it types Tab. | Types Tab. |
| `deny` | Choices for a permission request: deny. Choices for a question: hand the question back to the agent's own dialog. Otherwise it types Escape. | Types Escape. |
| `next` | Selects the next session, wrapping round. With a prompt of several questions, moves to the next question. | Nothing. |
| `talk` | Holds the right Control key for as long as the key is held (for dictation apps). | The same. |
| `enter` | Types Return. While choices are shown it confirms the choice instead and types nothing. | Types Return. |
| `esc` | Types Escape. While choices are shown it hands the request back to the agent's own dialog instead and types nothing. | Types Escape. |
| `backspace` | Types Backspace. | The same. |
| `seen` | Marks the selected session as seen. | Nothing (a "Mac not connected" note). |
| `none` | Nothing. | Nothing. |
| `key:<combo>` | Types the key combination. Choices do not change it. | The same. |

`POST /keymap` and the Abra app accept exactly the actions in this table (`KEY_ACTIONS` and `validAction` in
`Deck.swift`).

The firmware also understands three actions that `POST /keymap` rejects as unknown. They work only when written
into the file by hand:

| Action | What it does |
|---|---|
| `prev` | Selects the previous session. |
| `nextperm` | Selects the next session that is waiting for you. The default for the knob's `press`. |
| `nextpage` | Shows the next page of sessions. The default for the knob's `hold`. |

`interrupt` appears in comments and in the app's list of names but is not implemented: the Mac answers "not
implemented yet".

### `key:<combo>`

A `key:` action makes the key type one key combination, as a USB keyboard, into whichever app is in front. It
works with or without Abra. The combination stays down for as long as the key is held, so the Mac repeats it like
any held key.

```
key:<key>
key:<modifier>+<key>
key:<modifier>+<modifier>+<modifier>+<key>
```

- **Modifiers**, up to three: `cmd` (also `command`, `gui`), `ctrl` (`control`), `alt` (`opt`, `option`),
  `shift`, and `rctrl` for the right Control key.
- **Key**, exactly one: a single printable ASCII character other than space (`a`, `4`, `/`), or one of these
  names: `backspace`, `tab`, `return`, `enter` (the same key as `return`), `esc`, `escape`, `space`, `delete`
  (forward delete), `insert`, `up`, `down`, `left`, `right`, `home`, `end`, `pageup`, `pagedown`, `f1` … `f20`.
- Upper and lower case are the same. The plus key itself is `key:+`, or `key:cmd++` with a modifier.
- The whole action, `key:` included, is at most 40 characters (checked by `POST /keymap` only).

Examples: `key:cmd+k`, `key:cmd+shift+4`, `key:f5`, `key:backspace`, `key:a`.

It is one combination per key. There are no sequences of keys, no typed text, no media or volume keys, no
modifier on its own, and no command run on the Mac. To start something on the Mac from a key, give the key a
combination and bind that combination on the Mac (for example in the Shortcuts app).

Needs firmware 0.59 or later.

## Worked example

Make the Esc key send ⌘K. The keypad must be plugged in and Abra running.

Every request carries the token from `~/.config/agentdeck/token`.

```sh
TOKEN=$(cat ~/.config/agentdeck/token)
curl -s -H "X-Agentdeck-Token: $TOKEN" http://127.0.0.1:47823/keymap
```

The answer (the order of the entries may differ):

```json
{"keys": ["slot1", "slot2", "slot3", "slot4", "esc", "slot5", "slot6", "slot7", "slot8", "backspace",
          "approve", "deny", "key:space", "talk", "enter"],
 "press": "nextperm", "hold": "nextpage",
 "nkeys": 15, "connected": true,
 "actions": ["slot1", "slot2", "slot3", "slot4", "slot5", "slot6", "slot7", "slot8", "approve", "deny", "next",
             "talk", "enter", "esc", "backspace", "seen", "none"]}
```

Check `nkeys` (15) and `connected` (true), find the entry to change (here `esc`, index 4), and post the whole
list back with that entry changed:

```sh
curl -s -H "X-Agentdeck-Token: $TOKEN" -H "Content-Type: application/json" \
  -d '{"keys": ["slot1", "slot2", "slot3", "slot4", "key:cmd+k", "slot5", "slot6", "slot7", "slot8", "backspace", "approve", "deny", "key:space", "talk", "enter"]}' \
  http://127.0.0.1:47823/keymap
```

The answer is the new key map (with `nkeys` and `actions`). It is saved in `keymap.json` and sent to the keypad.

Errors come back as HTTP 400 with `{"error": "..."}` (403 for a wrong token):

| Error text | Cause |
|---|---|
| `keys: 15 actions (the attached keypad has 15 keys)` | The list does not have 15 entries. |
| `keys: 10 actions (the attached keypad has 10 keys)` | No keypad has connected since Abra started. Abra then assumes the 10-key keypad, so a 15-entry list is refused. `GET /keymap` shows `"nkeys": 10, "connected": false` in this state. Plug the keypad in and try again. |
| `unknown action 'key:hyper+k'` | An action that is not in the table above, or a `key:` action that breaks the grammar. |
| `bad token` | The `X-Agentdeck-Token` header is missing or wrong. |

## Side effects to know before rebinding

- **`esc` has a second job.** While choices are shown, the key with the `esc` action hands the request back to
  the agent's own dialog. If no key has `esc`, that route is gone. What remains: for a question, the `deny` key
  does the same; for a permission request, the extra choice "Deny and explain" on the screen does (pick it with
  its number key or the knob). `key:esc` types Escape and has no second job.
- **The number keys are also the choice keys.** Choices are picked with the keys whose actions are `slot1`,
  `slot2`, and so on, and the screen draws up to four choices as boxes right above the four keys of the top row.
  A longer list uses the higher numbers too. If you take a `slot` action off a key, that choice can only be
  reached with the knob. Rebind the higher numbers first.
- **A session card without its key.** The overview still draws a card for every session on the page, with its
  number. A card whose `slotN` is on no key can be opened only with the knob (turn to it, press), or by tapping
  it on a v2.1 board.
- **`approve`, `deny`, `enter` are also answer keys.** Without `enter`, a choice is confirmed with the knob.
  Without `approve` and `deny`, a permission request is answered by picking a choice with a number key and
  confirming.
- **Key lights.** A `key:` key is lit in the `other` colour at the level of the ordinary keys (very dim by
  default) and in the `enterOn` colour while held. A number key that becomes a `key:` key no longer shows a
  session's state colour. To give a key its own colour, use **Own colour** on the app's Keys page, or
  `POST /look` with `{"led": {"keys": [...]}}`: one `[r, g, b]` or `null` per key, in index order. Keys with a
  `slot` action or `talk` keep their state colours and ignore an own colour.
- **With no Abra**, the keypad is a plain keyboard and uses the last key map it was sent since it was powered
  (after power-up, its built-in defaults). A `key:` key types its combination there too; the screen's key map
  page shows the combination as the key's label.
- **After standby**, the first press only wakes the keypad and types nothing.

## Verifying a change

1. `GET /keymap` shows the new list. Note that it reads the file, so after a hand edit it shows the new list
   before the keypad has received it.
2. The Keys page of the Abra app shows the key with its new name (⌘K for `key:cmd+k`).
3. Press the key. The app in front receives the combination. `~/Library/Logs/agentdeck.log` gets a line ending
   in `keypad op key 4` for the press of the key with index 4, and `keypad op local 4` when the keypad typed
   something for it.

The service's own handling of `/keymap` (the checks above, saving, reset) is tested without a keypad by
`tests/test_flow.py`.

Without a keypad: write the key map you have in mind to a file of your own (the format of `keymap.json` above)
and run `sh firmware/preview/preview.sh --keymap my-keymap.json firmware/preview/scenes/keys.json`. It runs the
firmware on the computer with that map and presses every key once, with the Mac and without: the log shows what
each key sends to the Mac or types (`usb-hid  press cmd`, `press 'k'`), and the "keyboard mode" picture shows each
key's label ([firmware/preview/README.md](../firmware/preview/README.md)).

## Going back to the defaults

- In the Abra app: **Reset keys** on the Keys page.
- Over HTTP: post a valid list together with `"reset": true`. The list is checked like any other and then
  discarded, so the current list from `GET /keymap` will do:
  `{"keys": [...the 15 current entries...], "reset": true}`. A body of `{"reset": true}` alone is refused.
- By hand: delete the `keys` entry from `keymap.json` (or the file), then restart Abra or replug the keypad.

A reset removes `keys` only; `press` and `hold` stay as the file has them.
