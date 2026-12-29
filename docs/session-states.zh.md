# 会话状态

[English](session-states.md)

守护进程（`app/Abra/Sources/AgentDeck/`，由 Abra app 运行）让每个会话始终处于且只处于一个 **phase**。事件只能沿下面的转换（`TRANSITIONS`）移动会话。
某个 phase 没有对应转换的事件，什么也不改变。键盘上的排序（`RANK`）和颜色（`VIEW`）只由 phase 决定。
`swift test --package-path app/Abra`（`Tests/AgentDeckTests/StatesTests.swift`）用每个事件检查每个 phase，并检查排序。

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> working: prompt / tool
    working --> wait_keypad: 键盘能回答的请求
    working --> wait_app: 只有应用能回答的请求
    wait_keypad --> wait_app: 超时没按键 / “在应用里回答”
    wait_keypad --> working: 已回答
    wait_app --> working: 已回答 / tool
    working --> done_unread: 回复（Stop）
    working --> error: 失败（StopFailure）
    done_unread --> done_read: 已看
    error --> error_seen: 已看
    done_unread --> asked: 应用的总结说在等你
    done_read --> asked
    idle --> asked
    asked --> working: prompt / tool
    done_read --> working: prompt
    error_seen --> working: prompt
    working --> idle: 被中断（Codex）
```

图里没画的：`reply`、`failed`、`prompt`、`tool`、`started` 和两个请求事件可以从任何 phase 发出。
`interrupted`（Codex：这一回合被停掉）会把任何 phase 移到 `idle`，不只是 working。`went_quiet`（有 `idle_prompt`
但没见到 Stop）把 working 移到 `done_unread`。`dialog_shown`（hooks 没有拦住的权限对话框）会把 idle、working 或 done 移到 `wait_app`。

## 事件从哪里来

| 事件 | 来源 |
| --- | --- |
| `started`, `prompt`, `tool`, `reply`, `failed`, `interrupted` | agent 的 hooks（Claude Code、Codex） |
| `request_held` / `request_app` | PermissionRequest：接了键盘且是桌面（`claude-desktop`）或 Codex 会话时，留给键盘处理。AskUserQuestion：只给桌面会话留，而且键盘固件要 0.47 或更新（Codex 的问题不留）。会话在键盘上没有键（超过 16 个会话，12-28）时两者都不留。其余走应用的对话框 |
| `handed_back`, `answered` | hook 的等待结束：等待时间内没有按键（Claude 110 s，Codex 20 s）、“在应用里回答”，或键盘给出了回答 |
| `dialog_shown`, `went_quiet` | Claude Code 通知（`permission_prompt`、`idle_prompt`） |
| `asked` | 桌面应用的回合后总结说这一回合以等待你的决定结束 |
| `seen` | 键盘：某个会话全屏显示 1.5 s 或更久后离开（固件 0.65）；键盘的“已看”键；或者回合结束后桌面应用聚焦了这个会话（键盘自己触发的聚焦不算） |

还没发过 hooks 的桌面会话，直接从应用的文件里取 phase（`set_phase`）：asked、
done（已读或未读，看应用上次聚焦它们的时间）或 idle。这些文件里出现新回合时会重新设置；
同一回合则保留键盘对它的处理结果，所以在键盘上看过的结果仍是已看。

## 键盘上的排序

| Rank | Phases | 同一 rank 内 |
| --- | --- | --- |
| 0 | `wait_keypad` | 最早的在前 |
| 1 | `wait_app`, `asked` | 最早的在前 |
| 2 | `error` | 最近活动的在前 |
| 3 | `done_unread` | 最近活动的在前 |
| 4 | `done_read`, `error_seen` | 最近活动的在前 |
| 5 | `working` | 最近活动的在前 |
| 6 | `idle` | 最近活动的在前 |

前八个在按键 1–8 上（第 1 页）。超过八个，接下来的八个在第 2 页（长按旋钮）。
键盘最多放 16 个；再多的会话没有键。

## 键盘和应用看到的内容

| Phase | `state` | `unread` |
| --- | --- | --- |
| `wait_keypad`, `wait_app`, `asked` | `perm`（琥珀色） | 否 |
| `working` | `work` | 否 |
| `done_unread` / `done_read` | `done` | 是 / 否 |
| `error` / `error_seen` | `err` | 是 / 否 |
| `idle` | `idle` | 否 |

`/state` 还带有 `phase` 和 `active`（最后一个事件的时间）。
