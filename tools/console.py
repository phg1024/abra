#!/usr/bin/env python3
"""Text version of the keypad (phase 0): shows the sessions and answers permission requests from the terminal.
A thin client of Abra's HTTP API (Abra.app is the agentdeck service); its words follow the Mac's language.

  python3 tools/console.py
keys: 1-8 select a session   a approve   d deny   space mark as seen   q quit
While it runs it counts as an attached keypad, so desktop-app permission requests wait for it (up to ~110 s;
the dialog in the app works at the same time, whichever answers first wins).
"""
import json
import os
import select
import subprocess
import sys
import termios
import time
import tty
import urllib.request
from pathlib import Path

PORT = os.environ.get("AGENTDECK_PORT", "47823")
CONF = Path(os.environ.get("AGENTDECK_DIR", Path.home() / ".config" / "agentdeck"))
TOK = (CONF / "token").read_text().strip()


def system_lang():
    """the Mac's first preferred language: zh or en (12-29: this screen follows the system's language)"""
    try:
        out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True,
                             timeout=3).stdout
        first = next((x.strip(' ",') for x in out.splitlines() if x.strip(' ",()')), "en")
    except (OSError, subprocess.SubprocessError):
        first = os.environ.get("LANG", "en")
    return "zh" if first.lower().startswith("zh") else "en"


ZH = system_lang() == "zh"


def T(zh, en):
    return zh if ZH else en


COL = {"perm": "\033[1;33m", "work": "\033[1;34m", "done": "\033[1;32m", "idle": "\033[2;37m", "err": "\033[1;31m"}
LABEL = ({"perm": "等批准", "work": "在干活", "done": "完成", "idle": "空闲", "err": "出错"} if ZH else
         {"perm": "wait", "work": "work", "done": "done", "idle": "idle", "err": "err"})
R = "\033[0m"


def call(method, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-Agentdeck-Token": TOK, "X-Agentdeck-Controller": "1",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.loads(r.read() or b"null")


def draw(state, sel, msg):
    kp = state.get("keypad") or {}
    kpline = (f"\033[32m" + T(f"USB 键盘已连接（{kp['port']}，固件 {kp['fw']}）", f"USB keypad connected ({kp['port']}, firmware {kp['fw']})") + R
              if kp.get("port") else "\033[2m" + T("USB 键盘未连接", "USB keypad not connected") + R)
    out = ["\033[H\033[2J\033[1m" + T("Agent 键盘（终端版）", "Agent keypad (terminal)") + "\033[0m   "
           + T("1-8 选会话 · a 批准 · d 拒绝 · 空格 已看 · q 退出", "1-8 pick a session · a approve · d deny · space seen · q quit"),
           kpline, ""]
    for s in state["sessions"]:
        mark = ">" if s["id"] == sel else " "
        slot = str(s["slot"]) if s["slot"] else "-"
        age = int(state["now"] - s["since"])
        out.append(f"{mark} {COL[s['state']]}[{slot}] {LABEL[s['state']]:<4}{R} {s['name'][:28]:<28} "
                   f"\033[2m{os.path.basename(s['cwd'])[:16]:<16} {age // 60:>3}m{age % 60:02d}s{R}")
    if not state["sessions"]:
        out.append(T("  （还没有会话发来 hook 事件）", "  (no session has sent a hook event yet)"))
    cur = next((s for s in state["sessions"] if s["id"] == sel), None)
    out.append("")
    if cur and cur["pending"]:
        p = cur["pending"]
        out.append("\033[1;33m" + T(f"{cur['name']} 请求运行 {p['tool']}：", f"{cur['name']} asks to run {p['tool']}:") + R)
        out.append("  " + p["summary"].replace("\n", "\n  "))
        out.append(T("  a = 批准，d = 拒绝", "  a = approve, d = deny") if p["waiting"] else
                   T("  （这个请求没在等键盘：终端里的会话，或请求时键盘没连上。去 Claude Code 里回答）",
                     "  (this request is not waiting for the keypad: a terminal session, or no keypad when it came. Answer it in Claude Code)"))
    elif cur and cur["last_msg"]:
        out.append("\033[2m" + T(f"{cur['name']} 最后说：", f"{cur['name']} last said: ") + R + cur["last_msg"][:200].replace("\n", " "))
    out += ["", msg]
    sys.stdout.write("\r\n".join(line.replace("\n", "\r\n") for line in out))
    sys.stdout.flush()


def main():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    tty.setcbreak(fd)
    sel, msg = None, ""
    try:
        while True:
            try:
                st = call("GET", "/state")
            except Exception as e:
                st, msg = {"now": time.time(), "sessions": []}, T(f"连不上 Abra（它在运行吗？）：{e}", f"can't reach Abra (is it running?): {e}")
            ids = [s["id"] for s in st["sessions"]]
            if sel not in ids:
                waiting = [s["id"] for s in st["sessions"] if s["pending"]]
                sel = (waiting or ids or [None])[0]
            draw(st, sel, msg)
            r, _, _ = select.select([sys.stdin], [], [], 0.5)
            if not r:
                continue
            ch = sys.stdin.read(1)
            cur = next((s for s in st["sessions"] if s["id"] == sel), None)
            if ch == "q":
                break
            if ch.isdigit():
                hit = next((s for s in st["sessions"] if s["slot"] == int(ch)), None)
                sel, msg = (hit["id"], "") if hit else (sel, T(f"{ch} 号没有会话", f"no session on {ch}"))
            elif ch in "ad" and cur and cur["pending"]:
                res = call("POST", "/key", {"action": "approve" if ch == "a" else "deny", "session": cur["id"],
                                            "rid": cur["pending"]["rid"]})
                msg = (T("已批准", "approved") if ch == "a" else T("已拒绝", "denied")) if res.get("ok") else res.get("error", "")
            elif ch == " " and cur:
                call("POST", "/key", {"action": "seen", "session": cur["id"]})
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        sys.stdout.write("\033[0m\r\n")


main()
