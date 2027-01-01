# 改按键的功能

[English](KEYMAP.md)

键位表规定键盘上每个键做什么。它存在 Mac 上，由 Abra 管，不在固件里：键盘每次连上，Abra 都把键位表发给它。所以改键
不用刷固件。

改法有三种：

| 改法 | 什么时候生效 | 保存前检查 |
|---|---|---|
| Abra app 的「键位」页 | 立刻 | 检查 |
| HTTP：向 `127.0.0.1:47823` 发 `POST /keymap` | 立刻 | 检查 |
| 直接改 `~/.config/agentdeck/keymap.json` | 键盘下次连上时：重启 Abra，或者把键盘拔掉再插上 | 不检查 |

前两种走的是同一条路（app 也是向自己的服务发请求）。本页讲的是 15 个键的 v2 板。v2.1 板（屏幕触摸改过线的 v2）键的
数量、顺序和默认功能都一样。早先 10 个键的键盘用同一个文件，只是列表里是 10 项。

## 15 个键

键位表是一个列表，每个键占一项。键在列表里的位置叫它的序号，从 0 开始。顺序就是板子的矩阵顺序：从上到下一行一行，
每行从左到右。「名称」是 Abra app 和 [GUIDE.zh.md](GUIDE.zh.md) 的图里对这个键的叫法。

| 序号 | 行 | 行内位置 | 名称 | 默认功能 |
|---|---|---|---|---|
| 0 | 1 | 第 1 个 | 1 | `slot1` |
| 1 | 1 | 第 2 个 | 2 | `slot2` |
| 2 | 1 | 第 3 个 | 3 | `slot3` |
| 3 | 1 | 第 4 个 | 4 | `slot4` |
| 4 | 1 | 第 5 个 | Esc | `esc` |
| 5 | 2 | 第 1 个 | 5 | `slot5` |
| 6 | 2 | 第 2 个 | 6 | `slot6` |
| 7 | 2 | 第 3 个 | 7 | `slot7` |
| 8 | 2 | 第 4 个 | 8 | `slot8` |
| 9 | 2 | 第 5 个 | 删除 | `backspace` |
| 10 | 3 | 第 1 个 | 批准 | `approve` |
| 11 | 3 | 第 2 个 | 拒绝 | `deny` |
| 12 | 3 | 第 3 个 | 空格 | `key:space` |
| 13 | 4 | 第 1、2 个（一个两倍宽的键） | 说话 | `talk` |
| 14 | 4 | 第 3 个 | 回车 | `enter` |

旋钮在第 3、4 行的右边，不在列表里；它有自己的两项 `press` 和 `hold`（见下）。

同一份默认值写在两处，两处必须一致：`app/Abra/Sources/AgentDeck/Deck.swift` 里的 `DEFAULT_KEYS`（Abra 发给键盘的），
和 `firmware/agentkeypad/agentkeypad.ino` 里的 `keymap` 数组（Abra 还没发来之前键盘自己用的）。

## 文件

`~/.config/agentdeck/keymap.json` 只存和默认值不同的部分。文件可以不存在，里面每一项都可以不写。

```json
{
  "keys": ["slot1", "slot2", "slot3", "slot4", "key:cmd+k",
           "slot5", "slot6", "slot7", "slot8", "backspace",
           "approve", "deny", "key:space", "talk", "enter"],
  "press": "nextperm",
  "hold": "nextpage"
}
```

- `keys`：每个键一个功能，按序号排。只有当它的长度等于所连键盘报告的键数（v2 是 15）时才会用；长度不对的列表会被
  忽略，没有任何提示，键盘用默认值。
- `hold`：旋钮按住 600 毫秒时执行一次的功能。默认 `nextpage`。
- `press`：旋钮短按的功能。默认 `nextperm`。在 v2 板上，Abra 连着的时候短按做什么由固件决定（打开或关闭选中的会话，
  或者确认高亮的选项），只有 Abra 没连上时固件才看 `press`，所以在 v2 上改它实际没有效果。

`hold` 和 `press` 跟按键走的是固件里同一个函数（`doAction`），但旋钮不能打字。给它们用移动选择或者向 Mac 报告的功能
（`nextpage`、`nextperm`、`next`、`prev`、`slotN`、`seen`、`none`）；打字类的功能和 `key:` 组合键放在旋钮上没有用。

两条路各自接受什么：

- `POST /keymap` 只读 `keys`（和 `reset`）。它检查长度和每一个功能，把 `keys` 写进文件，文件里别的项原样保留。它不读
  `press` 和 `hold`：这两项只能在文件里改。
- 文件不做检查，Abra 读到什么就发什么。某个键的功能固件不认识时，按下它，键盘会把这个名字发给 Mac，Mac 拒绝，屏幕上
  显示「没成功：…: not implemented yet」。文件内容不是一个 JSON 对象时，整个文件被忽略。

## 功能

下面说的「选项」，指智能体的权限请求或提问里键盘可以回答的那些选项，显示在屏幕上，属于当前选中的会话。

| 功能 | Abra 连着时 | Abra 没连时 |
|---|---|---|
| `slot1` … `slot8` | 把当前页的第 N 个会话整屏打开；再按一次回总览。屏幕上有选项时，这个键改为选第 N 个选项（有几个选项就有几个键这样用）。 | 打出数字 N。 |
| `approve` | 权限请求的选项：允许这一次。提问的选项：确认，和 `enter` 一样。其余时候打出 Tab。 | 打出 Tab。 |
| `deny` | 权限请求的选项：拒绝。提问的选项：把问题交回智能体自己的对话框。其余时候打出 Escape。 | 打出 Escape。 |
| `next` | 选中下一个会话，到头后回到第一个。一次问了几个问题时，跳到下一个问题。 | 没有动作。 |
| `talk` | 按住期间一直按着右 Control（给听写软件用）。 | 一样。 |
| `enter` | 打出 Return。屏幕上有选项时改为确认选项，不打字。 | 打出 Return。 |
| `esc` | 打出 Escape。屏幕上有选项时改为把请求交回智能体自己的对话框，不打字。 | 打出 Escape。 |
| `backspace` | 打出 Backspace。 | 一样。 |
| `seen` | 把选中的会话标为已读。 | 没有动作（屏幕提示 Mac 没连上）。 |
| `none` | 什么也不做。 | 什么也不做。 |
| `key:<combo>` | 打出这个组合键。有没有选项都一样。 | 一样。 |

`POST /keymap` 和 Abra app 接受的正好是这张表里的功能（`Deck.swift` 里的 `KEY_ACTIONS` 和 `validAction`）。

另有三个功能固件认识，但 `POST /keymap` 会当作未知功能拒绝，只能手工写进文件才能用：

| 功能 | 作用 |
|---|---|
| `prev` | 选中上一个会话。 |
| `nextperm` | 选中下一个在等你的会话。旋钮 `press` 的默认值。 |
| `nextpage` | 翻到下一页会话。旋钮 `hold` 的默认值。 |

`interrupt` 在注释和 app 的名称表里出现过，但没有实现：Mac 会回答「not implemented yet」。

### `key:<combo>`

`key:` 功能让这个键以 USB 键盘的身份打出一个组合键，发给当时在最前面的应用。Abra 连没连都能用。键按住多久，组合键
就按住多久，所以 Mac 会像对待任何按住的键一样自动重复。

```
key:<键>
key:<修饰键>+<键>
key:<修饰键>+<修饰键>+<修饰键>+<键>
```

- **修饰键**，最多三个：`cmd`（也可以写 `command`、`gui`）、`ctrl`（`control`）、`alt`（`opt`、`option`）、`shift`，
  以及表示右 Control 的 `rctrl`。
- **键**，只能有一个：除空格以外的单个可打印 ASCII 字符（`a`、`4`、`/`），或者下面的名字之一：`backspace`、`tab`、
  `return`、`enter`（和 `return` 是同一个键）、`esc`、`escape`、`space`、`delete`（删除光标后面的字符）、`insert`、`up`、`down`、
  `left`、`right`、`home`、`end`、`pageup`、`pagedown`、`f1` … `f20`。
- 不分大小写。加号键本身写作 `key:+`，带修饰键时写作 `key:cmd++`。
- 整个功能连同 `key:` 在内最多 40 个字符（只有 `POST /keymap` 检查这一条）。

例子：`key:cmd+k`、`key:cmd+shift+4`、`key:f5`、`key:backspace`、`key:a`。

一个键只能发一个组合键。不能发一串按键，不能输入一段文字，没有媒体键和音量键，不能单独发一个修饰键，也不能在 Mac 上
执行命令。想用一个键在 Mac 上启动什么，就给它一个组合键，再在 Mac 上（比如「快捷指令」里）把这个组合键绑到要做的事上。

需要固件 0.59 或更新。

## 例子

把 Esc 键改成发 ⌘K。键盘要插着，Abra 要开着。

每个请求都要带 `~/.config/agentdeck/token` 里的令牌。

```sh
TOKEN=$(cat ~/.config/agentdeck/token)
curl -s -H "X-Agentdeck-Token: $TOKEN" http://127.0.0.1:47823/keymap
```

返回（各项的先后顺序可能不同）：

```json
{"keys": ["slot1", "slot2", "slot3", "slot4", "esc", "slot5", "slot6", "slot7", "slot8", "backspace",
          "approve", "deny", "key:space", "talk", "enter"],
 "press": "nextperm", "hold": "nextpage",
 "nkeys": 15, "connected": true,
 "actions": ["slot1", "slot2", "slot3", "slot4", "slot5", "slot6", "slot7", "slot8", "approve", "deny", "next",
             "talk", "enter", "esc", "backspace", "seen", "none"]}
```

先确认 `nkeys` 是 15、`connected` 是 true，找到要改的那一项（这里是 `esc`，序号 4），改掉之后把整个列表发回去：

```sh
curl -s -H "X-Agentdeck-Token: $TOKEN" -H "Content-Type: application/json" \
  -d '{"keys": ["slot1", "slot2", "slot3", "slot4", "key:cmd+k", "slot5", "slot6", "slot7", "slot8", "backspace", "approve", "deny", "key:space", "talk", "enter"]}' \
  http://127.0.0.1:47823/keymap
```

返回的是新的键位表（带 `nkeys` 和 `actions`）。它已经存进 `keymap.json`，也已经发给键盘。

出错时返回 HTTP 400 和 `{"error": "..."}`（令牌不对是 403）：

| 错误信息 | 原因 |
|---|---|
| `keys: 15 actions (the attached keypad has 15 keys)` | 列表不是 15 项。 |
| `keys: 10 actions (the attached keypad has 10 keys)` | Abra 启动以来还没有键盘连上过。这时 Abra 按 10 键的键盘处理，所以 15 项的列表被拒绝；`GET /keymap` 在这种状态下返回 `"nkeys": 10, "connected": false`。插上键盘再试。 |
| `unknown action 'key:hyper+k'` | 功能不在上面的表里，或者 `key:` 的写法不合规则。 |
| `bad token` | 没带 `X-Agentdeck-Token`，或者令牌不对。 |

## 改键之前要知道的连带影响

- **`esc` 还有第二个用途。** 屏幕上有选项时，带 `esc` 功能的键负责把请求交回智能体自己的对话框。没有任何键是 `esc`，
  这条路就没了。还剩下的办法：提问可以用 `deny` 键交回；权限请求可以选屏幕上多出来的那一项「拒绝并说明」（按它的数字键，
  或者用旋钮）。`key:esc` 只打 Escape，没有第二个用途。
- **数字键同时是选项键。** 选项是用功能为 `slot1`、`slot2`…… 的键来选的；四个以内的选项在屏幕上画成方框，正对着第一行
  的四个键，更长的列表还会用到更大的数字。把某个键的 `slot` 功能拿掉，对应的选项就只能用旋钮选。要改就先改数字大的。
- **卡片还在，键没了。** 总览照样给当前页的每个会话画一张带数字的卡片。某张卡片对应的 `slotN` 不在任何键上时，只能用旋钮
  打开它（转过去，按下），v2.1 板上也可以直接点它。
- **`approve`、`deny`、`enter` 也是回答用的键。** 没有 `enter`，用旋钮确认选项。没有 `approve` 和 `deny`，权限请求就靠
  数字键选一项再确认来回答。
- **键灯。** `key:` 键平时亮的是 `other` 颜色，亮度和普通键一样（默认很暗），按住时是 `enterOn` 颜色。数字键改成 `key:` 键
  之后，不再显示会话的状态色。想给某个键单独的颜色，在 app「键位」页打开「用自己的颜色」，或者用 `POST /look` 发
  `{"led": {"keys": [...]}}`：按序号每个键一项，`[r, g, b]` 或 `null`。功能是 `slot` 或 `talk` 的键保持它们的状态色，
  不理会单独设的颜色。
- **Abra 没连时**，键盘就是一块普通键盘，用的是通电以来最后一次收到的键位表（刚通电时是固件内置的默认值）。`key:` 键
  这时照样打它的组合键；屏幕上的键位页把组合键的写法当作这个键的标签。
- **待机之后**，第一下按键只唤醒键盘，不打任何字。

## 验证改动

1. `GET /keymap` 返回新的列表。注意它读的是文件，所以手工改过文件之后，键盘还没收到，它就已经显示新列表了。
2. Abra app 的「键位」页上，这个键显示新的名字（`key:cmd+k` 显示为 ⌘K）。
3. 按这个键：最前面的应用收到组合键。`~/Library/Logs/agentdeck.log` 里会多一行，序号 4 的键按下时以
   `keypad op key 4` 结尾；键盘为这次按键打了字时，还有一行 `keypad op local 4`。

服务对 `/keymap` 的处理（上面那些检查、保存、恢复默认）由 `tests/test_flow.py` 测试，不需要键盘。

没有键盘时：把想要的键位写进你自己的一个文件（格式同上面的 `keymap.json`），再运行
`sh firmware/preview/preview.sh --keymap my-keymap.json firmware/preview/scenes/keys.json`。它在电脑上用这份键位运行
固件，在连着 Mac 和不连 Mac 两种情况下把每个键各按一次：日志里能看到每个键发给 Mac 的消息或打出的键
（`usb-hid  press cmd`、`press 'k'`），「键盘模式」那张图显示每个键的标签
（[firmware/preview/README.zh.md](../firmware/preview/README.zh.md)）。

## 恢复默认

- 在 Abra app 里：「键位」页的「键位恢复默认」。
- 用 HTTP：发一个合法的列表，同时带上 `"reset": true`。这个列表照常检查，然后被丢弃，所以直接用 `GET /keymap` 拿到的
  当前列表就行：`{"keys": [……当前的 15 项……], "reset": true}`。只发 `{"reset": true}` 会被拒绝。
- 手工：把 `keymap.json` 里的 `keys` 一项删掉（或者删掉整个文件），然后重启 Abra 或重新插拔键盘。

恢复默认只去掉 `keys`；`press` 和 `hold` 保持文件里原来的样子。
