# Abra

**English** · [中文](#中文)

![Abra, 3.5" case (render)](docs/images/abra-35.jpg)

Abra is a small keypad for working with coding agents (Claude Code and OpenAI Codex) on a Mac. Its screen shows up
to sixteen agent sessions, eight at a time, each key lights in the colour of its session's state, and when an agent asks for
permission or asks a question with a few options, you answer on the keypad without switching windows. A built-in
microphone with its own switch is there for dictation.

The language of the whole thing is light: **amber** = waiting for you, **blue** = working, **violet** = done,
**red-orange** = error. Screen, key lights and logo use the same colours ([visual language](docs/visual-language.md)).

## What it does

- **Overview:** eight session cards facing keys 1–8. Press a number to open that session (the knob scrolls), press
  again to go back. For a desktop or Codex session, its window comes forward on the Mac too. With more than eight,
  holding the knob down or turning it past the last card shows the next eight (keys and lights follow the page), and it returns to the first page
  after 15 s.
- **Answer:** approve / deny a permission request, or pick one of 2–4 options on the keys under the screen and
  confirm with Return. A stray Return never allows anything: a permission request needs a choice first.
- **Keys you can set:** every key's action (a session, approve, deny, next, talk, Enter, Space, Esc, Backspace, or any
  key combination such as ⌘Z) and its colour (session keys and Talk keep the state colours), from the Abra app; no
  reflash.
- **Microphone:** a 48 kHz USB microphone ("Abra Mic") with a slide switch and a status light. Switched off, the mic
  isn't even clocked and the Mac gets silence.
- **Room light:** a light sensor dims the screen and keys in a dark room.
- **Readable replies:** an agent's reply is shown with simple Markdown formatting (headings, bold, code, lists,
  quotes) when you open its session.
- **The Abra app** lives in the menu bar and opens at login (switch on its Status page).

| Works today | Not yet |
|---|---|
| Claude Code desktop app: everything above. In a terminal: cards, states, replies (answer in the terminal) | Interrupt (stop an agent mid-turn) from the keypad |
| Codex (CLI and desktop): cards, states, zoom, jumping to its window, approve / deny from the keypad | Codex: answering option questions (Codex doesn't send them through hooks) |
| | The 2.4" screen in the keypad firmware (the case is ready) |

## What's here

| Folder | |
|---|---|
| `firmware/` | RP2350 firmware (Arduino, arduino-pico core; [firmware/README.md](firmware/README.md)), a [screen preview](firmware/preview/README.md) that runs it on a computer, the bring-up test sketch, font tools |
| `app/` | the Abra app (Swift, macOS 14.5+): the menu-bar app that connects the agents to the keypad (its service runs inside the app), the agent hook, and the settings: keys, colours, status, language; Chinese and English |
| `install/` | builds and opens Abra, adds the hooks for Claude Code and Codex, and `doctor.py` checks the setup |
| `tools/` | `console.py`: the keypad in a terminal, for testing |
| `pcb/` | the v2 board: generator scripts, KiCad files, Gerbers, BOM and placement files |
| `cad/` | the case: generator scripts and ready-to-print STL files for the 3.5" and 2.4" screens |
| `docs/` | [user guide](docs/GUIDE.md), [setup](docs/SETUP.md), [build guide](docs/BUILD.md), [parts list](docs/BOM.md), [visual language](docs/visual-language.md), [changing the keys](docs/KEYMAP.md), [the keypad's protocol](docs/PROTOCOL.md). Each in English and Chinese (`*.zh.md`) |
| `tests/` | service, hook and keypad-link tests (no hardware: the keypad is simulated; `swift test` for the state machine), the screen's Markdown parser (`test_md.cpp`), the microphone test (with the keypad) |

## Quick start

**Let an AI agent set it up.** Open Claude Code, Codex or another coding agent and say:

> Set up Abra on this Mac by following docs/SETUP.md in https://github.com/phg1024/abra

It installs the Abra app, the hooks and (if needed) the firmware, checks each step with
`python3 install/doctor.py`, and asks you only for the things it can't do (system dialogs and passwords, plugging in, the BOOT pads on a new
board, trusting Codex hooks).
The same steps by hand: [docs/SETUP.md](docs/SETUP.md). Then read the one-page [user guide](docs/GUIDE.md).

Building the hardware: get the board made and do the bring-up checks, print a case and wire the screen and side
parts, all in [docs/BUILD.md](docs/BUILD.md).

## Licence

Software MIT, hardware CERN-OHL-P-2.0, documentation and images CC BY 4.0; fonts and libraries keep their own.
Details in [LICENSE](LICENSE).

---

## 中文

Abra 是一块配合编程智能体（Claude Code 和 OpenAI Codex）用的小键盘，接在 Mac 上。屏幕上最多管 16 个会话，一页显示 8 个，每个键的灯是
它那个会话的状态色；智能体要你批准、或者给出几个选项让你选的时候，直接在键盘上回答，不用切窗口。另外有一个带开关的麦克风，
用来语音输入。

整套东西靠灯说话：**琥珀** = 等你，**蓝** = 进行中，**紫** = 完成，**橙红** = 出错。屏幕、键灯和 logo 用同一组颜色
（[视觉语言](docs/visual-language.zh.md)）。

## 能做什么

- **总览**：8 张会话卡片对着键 1–8。按数字键整屏看那个会话（旋钮翻页），再按一次回总览；桌面版和 Codex 的会话，Mac 上它的窗口也会切到前面。超过 8 个时，按住旋钮或者旋钮转过最后一张，翻到下一页（按键和键灯跟着这一页），15 秒没动回第 1 页。
- **回答**：批准 / 拒绝权限请求，或者在屏幕下方对着的键上选 2–4 个选项里的一个，按回车确认。权限请求要先选一项，顺手按的回车不会批准任何东西。
- **键位可改**：每个键做什么（某个会话、批准、拒绝、下一个、说话、回车、空格、Esc、删除，或者任意组合键，比如 ⌘Z）和它的颜色（会话键和说话键用状态色），
  都在 Abra app 里改，不用刷固件。
- **麦克风**：48 kHz 的 USB 麦克风（"Abra Mic"），有拨动开关和状态灯。关掉时麦克风连时钟都停了，Mac 只收到静音。
- **环境光**：光敏电阻在暗处把屏幕和键灯调暗。
- **回复好读**：打开一个会话时，智能体的回复按简单 Markdown 排版（标题、粗体、代码、列表、引用）。
- **Abra app** 常驻菜单栏，开机自动启动（"状态"页可以关掉）。

| 已经能用 | 还没有 |
|---|---|
| Claude Code 桌面版：上面全部。终端里：卡片、状态、回复（批准和选项在终端里答） | 在键盘上打断智能体 |
| Codex（命令行和桌面版）：卡片、状态、放大、跳到窗口、在键盘上批准 / 拒绝 | Codex 的选项提问（Codex 不经过挂钩发出来） |
| | 正式固件里的 2.4 寸屏（外壳已经有了） |

## 目录

| 目录 | |
|---|---|
| `firmware/` | RP2350 固件（Arduino，arduino-pico 核心；[firmware/README.zh.md](firmware/README.zh.md)）、在电脑上运行固件的[屏幕预览](firmware/preview/README.zh.md)、上电测试固件、字体工具 |
| `app/` | Abra app（Swift，macOS 14.5+）：把 agent 和键盘连起来的菜单栏 app（服务就跑在 app 里）、agent 挂钩和设置：键位、颜色、状态、语言，中英文 |
| `install/` | 编译并打开 Abra，给 Claude Code 和 Codex 装挂钩，`doctor.py` 检查安装 |
| `tools/` | `console.py`：终端里的键盘，测试用 |
| `pcb/` | v2 主板：生成脚本、KiCad 文件、Gerber、BOM 和贴片坐标 |
| `cad/` | 外壳：生成脚本，3.5 寸和 2.4 寸屏两种可以直接打印的 STL |
| `docs/` | [使用说明](docs/GUIDE.zh.md)、[安装](docs/SETUP.zh.md)、[组装指南](docs/BUILD.zh.md)、[零件清单](docs/BOM.zh.md)、[视觉语言](docs/visual-language.zh.md)、[改键位](docs/KEYMAP.zh.md)、[键盘和 Mac 的通信协议](docs/PROTOCOL.zh.md)，都有中英文两版（`*.zh.md` 是中文） |
| `tests/` | 服务、挂钩和键盘连接的测试（不用硬件，键盘是模拟的；状态机用 `swift test`）、屏幕 Markdown 解析器测试（`test_md.cpp`）、麦克风测试（要接键盘） |

## 开始

**让 AI agent 帮你装。** 打开 Claude Code、Codex 或别的编程 agent，对它说：

> 按照 https://github.com/phg1024/abra 里的 docs/SETUP.zh.md，在这台 Mac 上装好 Abra

它会装好 Abra app 和 hook，需要时再刷固件，每一步都用 `python3 install/doctor.py` 检查；只有它做不了的事（系统弹窗和密码、插线、新板子的 BOOT 焊盘、信任 Codex 的 hook）才会来问你。想自己装，照 [docs/SETUP.zh.md](docs/SETUP.zh.md) 一步步做。装好后看一页纸的[使用说明](docs/GUIDE.zh.md)。

做硬件：做板子和上电检查、打印外壳、接屏幕和侧边小件，都在 [docs/BUILD.zh.md](docs/BUILD.zh.md)。

## 许可证

软件 MIT，硬件 CERN-OHL-P-2.0，文档和图片 CC BY 4.0；字体和库照它们自己的许可证。详见 [LICENSE](LICENSE)。
