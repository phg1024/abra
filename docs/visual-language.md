# Visual language: 灯语 (the light language)

[中文](visual-language.zh.md)

How Abra looks, so the keypad's screen, its key lights, the Mac app, the icon and the web page read as one
thing. The idea in one line: **Abra speaks in lights.** Its colour is not one brand colour but a small set,
the colours of the states it shows. Amber means a session is waiting for you, blue means it is working, violet
means it is done, red-orange means it failed. The logo's six lights, the key LEDs and the cards on the screen all
use those same colours. Everything else stays dark, so the lights are what you see.

Chosen 12-27 from five styles. Abra is Cadabra's sibling (Abra +
Cadabra), and the two share one thing: **the gold star**, which means "magic, for you".

![The palette, the logo and the screens](visual-language/sheet.png)

## Colours

### States (the brand)

| State | Screen / app | Key LED (r g b) | Meaning |
|---|---|---|---|
| 等你 Amber | `#FF9600` | 255 150 0 | a session waits for you: approve, answer, choose |
| 进行中 Blue | `#3D8BFF` | 0 110 255 | working |
| 完成 Violet | `#A066FF` | 140 40 255 | done, not looked at yet |
| 已读 Dim violet | violet, no dot | 30 8 60 | done and seen (the screen keeps violet; an unread one has a dot and a 2 px edge) |
| 出错 Red-orange | `#FF5A2A` | 255 50 0 | failed |
| 空闲 Idle | `#5E5B68` | 18 18 18 | idle, nothing to say |

The screen colours are the LED hues, a little lighter, because an LED under a clear cap looks lighter than the
same numbers on a screen. Keep the pairs together: change one, change the other.

The LED values on this page are the defaults in two places with the same numbers: the daemon's `DEFAULT_LOOK`
(`app/Abra/Sources/AgentDeck/Deck.swift`) and the firmware's `LedCfg` (0.68, used until the Mac sends its look). Change both.

### The page

| Name | Hex | Used for |
|---|---|---|
| Night | `#121016` | The page: screen background, app window, the logo's tile |
| Card | `#1C1A22` | Cards, title bars, the app's header |
| Raised | `#26232E` | A card on a card (a key on the app's board) |
| Edge | `#2E2B36` | Lines, the edge of an idle card |
| Screen | `#0B0E1C` | The logo's screen |
| Text | `#FFFFFF` | Names, titles |
| Body | `#C9C6D4` | Messages, descriptions |
| Muted | `#8A8696` | Hints, labels |
| Gold | `#F7C548` | The star (a session waiting for an answer); on the keypad's screen also the tool name or question header over a request (`S_TOOL`) |

### Keys and answers

| Key | LED |
|---|---|
| 批准 approve | green 40 200 75: always lit at half the key level while the Mac is connected; full while the selected session waits or while held; at the key level while choices are shown |
| 拒绝 deny | red 220 45 40 (same) |
| 说话 talk | violet 170 0 255, breathing 8–85%; 100% while held (firmware 0.68, with or without the Mac). With the mic switch off it stays dim (`talk`, 40 0 60), even while held |
| 回车 enter | dim teal 3 37 48; cyan 0 182 203 when pressed |
| Esc | white 150 150 150; still white while choices are shown |
| 删除 backspace | rose 255 0 110 |
| custom keys | "other" (10 10 14, nearly off), or the key's own colour (Abra app) |

Answer choices (2 to 4 when an agent asks you to pick) use **blue `#3D8BFF`, teal `#2EC4A0`, amber `#FF9600`,
violet `#A066FF`** for 1 to 4, on the screen and on keys 1 to 4. Teal appears only here.

Unless choices are on the screen, approve and deny type Tab and Escape into the Mac (Escape stops a running Claude
Code turn). While the selected session shows its choices, the keys answer them instead:

- keys 1 to 4: the chosen one (or the one the knob highlights) at full brightness, the other choice keys at half
  the key level (0.68);
- for a permission request nothing is highlighted at first: Return or the knob's press alone only says "pick one
  first", until a choice is picked with a number key or the knob is turned. Approve = allow once, Deny = deny;
- Esc means "answer on the Mac": the question goes back to the app's own dialog.

### Text on a colour

On a filled colour, the text is **Night on amber** (and any light fill), **white on everything else**. The rule
in code: luma = (299 r + 587 g + 114 b) / 1000; above 150, Night. (`onFill` in the firmware, `isLight` in the app.)

## The logo

A screen over six lights, on a Night tile. Its 64-unit grid:

- tile 64 × 64, corner radius 16, Night;
- the screen: x 10, y 10, 44 × 18, radius 4, `#0B0E1C`, a 0.6 Edge outline (from 64 px up);
- six lights, radius 5, at x 17 / 32 / 47 and y 39 / 52: **amber, blue, violet / red-orange, idle, amber**.

At 64 px and up the five lit lights glow (a soft halo in their own colour, clipped to the tile; the idle light
does not shine), and from 128 px each has a small highlight. At 32 px and below: flat dots, no glow, no outline.

The same logo everywhere: the app icon (on Apple's icon grid: 824 of 1024, centred, soft shadow), the Dock, the
app's header, the web page, the favicon. The menu bar draws it in colour, with the sessions' states (see the Abra
app below). Debossed on the case it is outlines only (`abra_mark` in `cad/v2-astra/build.py`), no colour.

The source of truth is code: `docs/visual-language/make_assets.py` writes `logo.svg`, `logo-<n>.png`,
`app-icon-1024.png`, the old menu bar templates (`menubar-template*.png`, no longer used by the app) and
`app/Abra/AppIcon.icns`; `AbraMark` in `app/Abra/Sources/Abra/Theme.swift` draws the same geometry in the app, and
`menuBarImage` in `AbraApp.swift` the menu bar icon.

Before 12-27 the lights were v1's LED colours (orange, blue, green, red, grey, orange). Green and red are now
no longer states (they are approve and deny, and the screen's "Mac" sign), so the logo changed with the LEDs.

## Shapes and type

- Corner radius **10** for cards and keys (on a 480 × 320 screen and in the app alike), 18 for the app's board,
  16/64 of the tile for the logo, full round for pills.
- Edges: **1 px** in the state colour mixed 45% toward the card for a quiet card; **2 px** in the full colour for
  one that wants you (waiting, error, unread).
- Type: Noto Sans SC on the keypad (bold for numbers and names, regular for text); the system font (SF Pro /
  PingFang) in the app. Numbers are big and bold: the key number is how you find a session.
- Glow, not gradients: a lit thing has a soft halo in its own colour. No brand gradient (that is Cadabra's).

## The keypad's screen (480 × 320)

- **Overview**: eight cards, 4 × 2, in key order. A card is Card-coloured with its state's edge; the number in
  its state colour, the short name in white, the state in a pill tinted with its colour, the latest message in
  Body. **The selected card is filled with its state colour** (text per "Text on a colour"; its pill turns Night
  with the state colour's text). A session waiting for an answer has the gold star (Night on a filled card); an
  unread one a dot.
- **Title bars** (one session full screen, a question): flat Card strip, 33 px, then a **3 px line in the state
  colour**; number and name on the left in bold white, the state in a pill filled with its colour on the right.
  A question's bar is amber, with the star.
- **Answers**: one card per choice, the number in a small square in its key light's colour; the chosen one
  filled with that colour; the knob's choice ringed in white.
- Besides these, only a few things are coloured: the tool name or question header over a request in Gold
  (`S_TOOL`); the "Approve / Deny" hint on a waiting session in violet; links in blue (below); in the corner,
  "Mac" in green or "no Mac" in violet. A message is Body on Night.

### Markdown in replies (firmware 0.61)

An agent's reply on the zoom page is drawn as simple Markdown (`firmware/agentkeypad/md.h`, tested by
`tests/test_md.cpp`); the overview cards show the same text with the markup stripped.

| Markdown | On the screen |
|---|---|
| `#`, `##` | title size (28 px bold), white, 6 px above |
| `###` and smaller, `**bold**` | bold body, white (body text is Body #C9C6D4) |
| `` `code` `` | monospaced, white, on a Raised #26232E chip |
| ```` ``` ```` blocks | monospaced on a Card-coloured panel, indent kept, 24 px lines |
| `-` `*` `+` items | a Muted dot, text hanging 18 px in; each level of nesting 16 px further |
| `1.` items | the number in Muted, text hanging after it |
| `>` quotes | a 3 px Edge bar per level, text Muted |
| `---` | a 1 px Edge rule |
| `[text](url)` | the text in Working blue (no URL: nothing to click) |
| `~~strike~~` | Muted |
| `*italic*` | plain (there is no italic font) |
| tables | each row on a line, cells joined by a Muted " · " |

One source line is one paragraph; a blank line adds 10 px.

## Key lights

The keys show the same states as the screen, in the LED values above. The selected session key is brightest,
the other session keys dimmer (Abra app → 颜色 → 亮度), and the room light scales them all. A session waiting for
you always moves: amber blinking fast (0.3 s) when the keypad can answer it now, amber breathing slowly (2.4 s,
15–100 %) when it has to be answered in the app (asked in words, handed back after the wait, a terminal session).
The talk key breathes violet. A key can have its own colour (Abra app → 键位), which wins over its function's
colour; it is ignored on session keys (they always show their session's state) and on Talk.

## The Abra app (macOS)

- Dark always (`preferredColorScheme(.dark)`), the page Night, forms in the system's grouped style on it, the
  accent amber.
- **Header**: the logo at 30 px, "Abra" in bold, the keypad's connection as a state pill (blue = connected, idle
  grey = not), and a 3 px state line under it, like the screen's title bar.
- **键位**: the board as the keypad sits: keys Raised, edged in their light's colour with a soft glow; the
  selected key filled with its colour. The knob is a plain dark circle.
- Errors in red-orange under the tabs.
- **Menu bar** (in colour, 12-27; drawn in code, not a template that macOS tints): the logo's screen outline over
  six dots. Each dot is one of the first six sessions in keypad order (the daemon's `order` field, 12-28), in its
  state colour: amber waiting, blue working, violet done (45 % once read),
  red-orange error, grey idle; a slot with no session is faint. The outline is black or white with the menu bar
  and fills amber while a session waits; with the keypad not connected the dots are hollow grey
  (`visual-language/menubar-states.png`). Its menu: the keypad's state (and firmware), the number of sessions, the
  names of the sessions waiting for you, Open Abra… (⌘,), Quit Abra (⌘Q).
- **Open at login**: on from the first run (switch on the Status page); started at login it stays in the menu bar.
- **Languages**: Chinese and English, following the system, or picked on the 状态 / Status page.

`Theme` in `app/Abra/Sources/Abra/Theme.swift` holds the app's colours, and the views use it. The exceptions: the
keys on the board show the keypad's own LED colours (from the daemon), the text on a dark filled key is white, and
the menu bar icon's outline and its idle and empty dots use the system's label colours, so they follow the menu bar.

## The case

The printed case is not part of the light language: its colours are filament (see
`cad/v2-astra/b-relay/README.md`). What carries over: clear keycaps so the lights show, and a case colour that
does not fight them. White, black and grey cases suit it best; a case in one of the state colours reads as a
state.

## Where it is used

| Place | File |
|---|---|
| Keypad screen | `firmware/agentkeypad/agentkeypad.ino` (BOARD_V2 palette, `gradTitle`, `drawOverview`, `drawPrompt`) |
| Key LEDs | `~/.config/agentdeck/look.json` through the Abra app's daemon (`DEFAULT_LOOK` in `app/Abra/Sources/AgentDeck/Deck.swift`); the same defaults in the firmware (`LedCfg`) |
| Mac app | `app/Abra/Sources/Abra/Theme.swift`, `AppIcon.icns` |
| Logo files | `docs/visual-language/` |
| Web page | `docs/index.html` (phg1024.github.io/abra) |
