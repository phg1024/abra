# 在 Mac 上安装 Abra

[English](SETUP.md)

这一页是写给 AI 编程 agent（Claude Code、Codex 等）看的，它照着做就能自己把 Abra 装好。用法：在任意文件夹里打开一个 agent，对它说：

> 按照 https://github.com/phg1024/abra 里的 docs/SETUP.zh.md，在这台 Mac 上装好 Abra

你也可以自己照着做。这一页只管 Mac 这边和给键盘刷固件；做板子和打印外壳请看 [BUILD.zh.md](BUILD.zh.md)。

## 写给 agent：怎么做

- 按顺序做。开始前和每做完一步，都在仓库根目录跑一次 `python3 install/doctor.py`。它不改任何东西，每项检查一行（✓ 通过，✗ 没通过，– 不适用），没通过的项下面有一行 `fix:` 写着怎么修。加 `--json` 输出 JSON。退出码 0 表示必需的检查全部通过。
- 某一步的检查已经全部通过，就跳过这一步。命令照写的跑，都不需要 `sudo`。
- 标着 **USER** 的步骤要用户本人来做：要么是动手的事，要么是只有用户能做的决定。遇到时停下来，告诉用户具体要做什么，等用户说做完了再继续。
- 安装脚本只改它自己的条目，改文件前会先备份。不要用别的办法改用户的 Claude Code 或 Codex 配置。
- 全部通过后，把简短的使用说明给用户：[GUIDE.zh.md](GUIDE.zh.md)（[English](GUIDE.md)）。

## 0. 取代码

需要 macOS 14.5 或更新版本。先确认 Command Line Tools 已经装好（`git`、`/usr/bin/python3` 和 `swift` 都在里面）：`xcode-select -p` 能打出一个路径就是装好了。没装的话运行 `xcode-select --install`（**USER**：系统会弹窗让用户确认），等它装完。

```sh
git clone https://github.com/phg1024/abra.git
cd abra
python3 install/doctor.py
```

## 1. Abra app

```sh
sh install/install.sh
```

编译菜单栏 app Abra（需要 Swift 6：Xcode 16 或它的 Command Line Tools），装到 `~/Applications` 并打开它。这个 app 就是把 agent 和键盘连起来的服务：它在 127.0.0.1:47823 上接 agent 的 hook，通过 USB 和键盘通信，hook 命令也装在它里面（`~/Applications/Abra.app/Contents/MacOS/agentdeck-hook`）。之后它会开机自动打开，待在菜单栏里。日志在 `~/Library/Logs/agentdeck.log`。这台 Mac 上如果还有旧的 Python 服务（一个 launchd 代理），脚本会把它停掉删掉，并把还指向旧脚本的 hook 改成 app 里的。

对应检查：`app`、`app-current`、`old-service`、`app-running`、`service-answers`。

## 2. Agent 的 hook

Claude Code（用户用它才装；命令行和桌面版）：

```sh
python3 install/install_hooks.py
```

把 Abra 的 hook 加进 `~/.claude/settings.json`，文件里其他内容不动。运行时会在旁边存一份备份（`settings.json.bak-YYYYMMDD`，每天最多一份）。之后新开的会话会用上这些 hook，已经开着的会话要重开一次。对应检查：`claude-hooks`。

Codex（只有用户用 Codex 时才需要）：

```sh
python3 install/install_hooks.py --codex
```

然后 **USER**：Codex 要求用户自己确认信任新加的 hook。命令行里输入 `/hooks`，信任 agentdeck 那几条；Codex 桌面版在 Settings › Hooks 里。对应检查：`codex-hooks`。

## 3. 接上键盘

**USER**：用一根能传数据的 USB-C 线把键盘接到 Mac 上。

- 屏幕亮起并显示会话卡片：说明键盘里已经有固件。跑一下自检，`keypad` 和 `firmware` 都通过的话，跳过第 4 步。
- 屏幕一直不亮，或者自检说固件比这份代码旧：做第 4 步。

## 4. 刷固件（需要时才做）

### 4a. 工具（只装一次）

```sh
brew install arduino-cli
arduino-cli config add board_manager.additional_urls \
  https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json
arduino-cli core update-index && arduino-cli core install rp2040:rp2040@6.4.0
arduino-cli lib install FastLED@3.10.5 LovyanGFX@1.2.25 ArduinoJson@7.4.3
```

固件就是用这几个版本编译和测试的。没有 Homebrew 的话，从 https://arduino.github.io/arduino-cli/ 下载 arduino-cli；装 Homebrew 要管理员密码，所以那一步是 **USER**。对应检查：`firmware-tools`。

### 4b. 还没有固件的新板子

芯片里什么都没有的板子，插上后 Finder 里会自己出现一个叫 `RP2350` 的盘。没出现（或者它的固件一直连不上）的话，**USER**：拔下键盘，用镊子或跳线帽把板子上 **JP1（BOOT）** 的两个焊盘短接，保持短接的同时插上 USB，`RP2350` 盘就会出现。键盘里已经有 Abra 固件的话跳过这一步，刷写时会通过 USB 自动重启进刷写模式。

### 4c. 刷写

```sh
pkill -x Abra                                       # Abra 占着键盘的串口，先退出它
sh firmware/build.sh v2 all                         # 编译；先写程序（几秒），再写字库（约 2 分钟）
open ~/Applications/Abra.app                        # 重新打开 Abra：刷写失败了也要打开
```

`build.sh` 会往它找到的第一个 `/dev/cu.usbmodem*` 上传，先把别的开发板拔掉。

字库放在闪存里单独的一块：`all` 两样都写，以后更新只要 `sh firmware/build.sh v2 flash`（只写程序，大约 10 秒）。`sh firmware/build.sh v2 fonts` 只写字库。键盘会自己重启。跑一下自检：`keypad`、`firmware` 和 `fonts` 应该通过，`mic` 应该能找到「Abra Mic」。这份固件是给 3.5 寸屏的。

**触摸（可选，v2.1）。** 按 [v2-touch-rewire.png](v2-touch-rewire.png) 改过屏幕接线的 v2 板子叫 v2.1，用它自己的固件：这一节里写 `v2` 的地方都换成 `v2.1`（`sh firmware/build.sh v2.1 all`）。两种不要混用：v2.1 固件刷到没改线的板子上，屏幕不亮；v2 固件刷到改过线的板子上，没有触摸。字库两种通用。

## 5. 完成

`python3 install/doctor.py` 输出「All required checks pass.」之后 **USER**：看一眼键盘。开着 Claude Code 或 Codex 会话时，屏幕上有它的卡片，对应的键是亮的。然后把 [GUIDE.zh.md](GUIDE.zh.md)（[English](GUIDE.md)）给用户。

## 可选：语音输入

键盘同时是一个 USB 麦克风（「Abra Mic」），按住 **说话** 键相当于按住右 Control 键。支持「按住右 Control 说话」的听写软件都能配合使用。装了 [Cadabra](https://github.com/phg1024/Cadabra) 的话不用另外设置。不装这些，Abra 的其他功能照样能用。

## 更新

```sh
git pull
sh install/install.sh
python3 install/install_hooks.py            # 第 2 步用过 --codex 的话也再跑一遍：hook 有变化时更新
python3 install/doctor.py                   # 它会告诉你 app 或固件要不要重新编译
```

`install.sh` 会重新编译 app 并重启它。`firmware` 没通过就做第 4c 步，把 `all` 换成 `flash`；`fonts` 没通过就换成 `fonts`。

## 卸载

```sh
python3 install/install_hooks.py --remove
python3 install/install_hooks.py --codex --remove
sh install/install.sh --remove              # 退出 Abra 并删掉 ~/Applications/Abra.app
```

**USER**：如果「系统设置 › 通用 › 登录项」里还有 Abra，把它删掉。下面这些会留着，想清干净就一起删掉：`~/.config/agentdeck/`（设置）、`~/Library/Logs/agentdeck.log`，以及 Claude Code 和 Codex 设置文件旁边的 `settings.json.bak-*` / `hooks.json.bak-*` 备份。

## 检查没通过时

| 检查 | 怎么办 |
|---|---|
| `service-answers` | `open ~/Applications/Abra.app`，然后看 `~/Library/Logs/agentdeck.log` 的最后几行（47823 端口被别的程序占了？） |
| `keypad` | 换一根线（有的线只能充电）或换一个口。屏幕不亮：做第 4 步 |
| `firmware` | 第 4c 步，用 `flash`（只写程序） |
| `fonts` | 第 4c 步，用 `fonts`。写好之前，屏幕开机时会显示「No fonts in flash」，只能显示英文 |
| `mic` | 拔下键盘再插上。还是没有：重新刷固件（4c） |
| `claude-hooks` | `python3 install/install_hooks.py`，然后重开 Claude Code 会话 |
| `codex-hooks` | 照第 2 步加 `--codex`，并让用户重新信任 hook（hook 有改动时 Codex 会再问一次） |
| `old-service` | `sh install/install.sh`（停掉并删掉旧的 Python 服务） |
| `app` | `sh install/install.sh`；没有 `swift` 的话运行 `xcode-select --install` |
| `app-current` | `sh app/build.sh`（它会重启正在运行的 Abra） |
| `app-running` | `open ~/Applications/Abra.app` |
