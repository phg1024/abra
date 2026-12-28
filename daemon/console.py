#!/usr/bin/env python3
"""Text version of the keypad (phase 0): shows the sessions and answers permission requests from the terminal.

  python3 console.py
keys: 1-8 select a session   a approve   d deny   space mark as seen   q quit
While it runs it counts as an attached keypad, so desktop-app permission requests wait for it (up to ~110 s;
the dialog in the app works at the same time, whichever answers first wins).
"""
import json
import os
import select
import sys
import termios
import time
import tty
import urllib.request
from pathlib import Path

PORT = os.environ.get("AGENTDECK_PORT", "47823")
CONF = Path(os.environ.get("AGENTDECK_DIR", Path.home() / ".config" / "agentdeck"))
TOK = (CONF / "token").read_text().strip()
COL = {"perm": "\033[1;33m", "work": "\033[1;34m", "done": "\033[1;32m", "idle": "\033[2;37m", "err": "\033[1;31m"}
LABEL = {"perm": "等批准", "work": "在干活", "done": "完成", "idle": "空闲", "err": "出错"}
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
    kpline = f"\033[32mUSB 键盘已连接（{kp['port']}，固件 {kp['fw']}）{R}" if kp.get("port") else "\033[2mUSB 键盘未连接{R}"
    out = ["\033[H\033[2J\033[1mAgent 键盘（终端版）\033[0m   1-8 选会话 · a 批准 · d 拒绝 · 空格 已看 · q 退出", kpline, ""]
    for s in state["sessions"]:
        mark = ">" if s["id"] == sel else " "
        slot = str(s["slot"]) if s["slot"] else "-"
        age = int(state["now"] - s["since"])
        out.append(f"{mark} {COL[s['state']]}[{slot}] {LABEL[s['state']]:<4}{R} {s['name'][:28]:<28} "
                   f"\033[2m{os.path.basename(s['cwd'])[:16]:<16} {age // 60:>3}m{age % 60:02d}s{R}")
    if not state["sessions"]:
        out.append("  （还没有会话发来 hook 事件）")
    cur = next((s for s in state["sessions"] if s["id"] == sel), None)
    out.append("")
    if cur and cur["pending"]:
        p = cur["pending"]
        out.append(f"\033[1;33m{cur['name']} 请求运行 {p['tool']}：{R}")
        out.append("  " + p["summary"].replace("\n", "\n  "))
        out.append("  a = 批准，d = 拒绝" if p["waiting"] else "  （这个请求没在等键盘：终端里的会话，或请求时键盘没连上。去 Claude Code 里回答）")
    elif cur and cur["last_msg"]:
        out.append(f"\033[2m{cur['name']} 最后说：{R}" + cur["last_msg"][:200].replace("\n", " "))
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
                st, msg = {"now": time.time(), "sessions": []}, f"连不上守护进程：{e}"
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
                sel, msg = (hit["id"], "") if hit else (sel, f"{ch} 号没有会话")
            elif ch in "ad" and cur and cur["pending"]:
                res = call("POST", "/key", {"action": "approve" if ch == "a" else "deny", "session": cur["id"],
                                            "rid": cur["pending"]["rid"]})
                msg = ("已批准" if ch == "a" else "已拒绝") if res.get("ok") else res.get("error", "")
            elif ch == " " and cur:
                call("POST", "/key", {"action": "seen", "session": cur["id"]})
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        sys.stdout.write("\033[0m\r\n")


main()
