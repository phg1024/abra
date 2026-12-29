# Session states

[中文](session-states.zh.md)

The daemon (`app/Abra/Sources/AgentDeck/`, run by the Abra app) keeps every session in exactly one **phase**. Events move a session only
along the transitions below (`TRANSITIONS`). An event that a phase has no transition for changes nothing. The
keypad's order (`RANK`) and colours (`VIEW`) come only from the phase. `swift test --package-path app/Abra` (`Tests/AgentDeckTests/StatesTests.swift`) checks every
phase against every event, plus the order.

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> working: prompt / tool
    working --> wait_keypad: request the keypad can answer
    working --> wait_app: request only the app can answer
    wait_keypad --> wait_app: no key in time / "answer in the app"
    wait_keypad --> working: answered
    wait_app --> working: answered / tool
    working --> done_unread: reply (Stop)
    working --> error: failed (StopFailure)
    done_unread --> done_read: seen
    error --> error_seen: seen
    done_unread --> asked: the app's summary says it waits for you
    done_read --> asked
    idle --> asked
    asked --> working: prompt / tool
    done_read --> working: prompt
    error_seen --> working: prompt
    working --> idle: interrupted (Codex)
```

Not drawn: `reply`, `failed`, `prompt`, `tool`, `started` and the two request events can come from any phase.
`interrupted` (Codex: the turn was stopped) moves any phase to `idle`, not only working. `went_quiet` (an
`idle_prompt` with no Stop seen) moves working to `done_unread`. `dialog_shown` (a permission dialog the hooks did
not hold) moves idle, working or done to `wait_app`.

## Where the events come from

| Event | Source |
| --- | --- |
| `started`, `prompt`, `tool`, `reply`, `failed`, `interrupted` | the agent's hooks (Claude Code, Codex) |
| `request_held` / `request_app` | a PermissionRequest: held for the keypad when one is attached and the session is a desktop (`claude-desktop`) or Codex one. An AskUserQuestion: held only for a desktop session, and only with keypad firmware 0.47 or later (Codex questions are not held). Neither is held for a session that has no key on the keypad (more than 16 sessions, 12-28). Otherwise the app's dialog |
| `handed_back`, `answered` | the hook's wait ending: no key within the wait (110 s Claude, 20 s Codex), "answer in the app", or an answer from the keypad |
| `dialog_shown`, `went_quiet` | Claude Code notifications (`permission_prompt`, `idle_prompt`) |
| `asked` | the desktop app's post-turn summary says the turn ended waiting for your decision |
| `seen` | the keypad: a session shown full screen for 1.5 s or more and then left (firmware 0.65); the keypad's "seen" key; or the desktop app focused the session after its turn ended (not counting the focus that the keypad itself triggers) |

Desktop sessions that have sent no hooks yet get their phase straight from the app's files (`set_phase`): asked,
done (read or unread, from when the app last focused them) or idle. A new turn in those files sets it again;
the same turn keeps whatever the keypad made of it, so a result seen on the keypad stays seen.

## Order on the keypad

| Rank | Phases | Inside the rank |
| --- | --- | --- |
| 0 | `wait_keypad` | oldest first |
| 1 | `wait_app`, `asked` | oldest first |
| 2 | `error` | most recently active first |
| 3 | `done_unread` | most recently active first |
| 4 | `done_read`, `error_seen` | most recently active first |
| 5 | `working` | most recently active first |
| 6 | `idle` | most recently active first |

The first eight are on keys 1–8 (page 1). With more, the next eight are on page 2 (a long press of the knob).
The keypad holds 16; a session past that has no key.

## What the keypad and the app are shown

| Phase | `state` | `unread` |
| --- | --- | --- |
| `wait_keypad`, `wait_app`, `asked` | `perm` (amber) | no |
| `working` | `work` | no |
| `done_unread` / `done_read` | `done` | yes / no |
| `error` / `error_seen` | `err` | yes / no |
| `idle` | `idle` | no |

`/state` also carries `phase` and `active` (the time of the last event).
