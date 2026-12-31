#!/usr/bin/env python3
"""The daemon's USB keypad bridge against a fake keypad on a pseudo-terminal (no hardware).

  /usr/bin/python3 tests/test_keypad.py
Builds the Swift package (app/Abra) and runs its headless daemon (abrad) and hook, like tests/test_flow.py
(ABRA_BIN=<dir> skips the build). The Claude desktop app's sessions are left out (an empty AGENTDECK_DESKTOP_SESSIONS),
so the fake keypad only shows the test's own session.
"""
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import tty
import urllib.request
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "app" / "Abra"
if os.environ.get("ABRA_BIN"):
    BIN = Path(os.environ["ABRA_BIN"])
else:
    for product in ("abrad", "agentdeck-hook"):
        subprocess.run(["swift", "build", "--package-path", str(PKG), "--product", product], check=True)
    BIN = Path(subprocess.run(["swift", "build", "--package-path", str(PKG), "--show-bin-path"], check=True,
                              capture_output=True, text=True).stdout.strip())
PORT = "47998"
TMP = tempfile.mkdtemp(prefix="agentdeck-kp-")
master, slave = os.openpty()
tty.setraw(slave)
PTY = os.ttyname(slave)
ENV = dict(os.environ, AGENTDECK_PORT=PORT, AGENTDECK_DIR=TMP, AGENTDECK_WAIT_S="6", AGENTDECK_SERIAL=PTY,
           AGENTDECK_DESKTOP_SESSIONS=tempfile.mkdtemp(prefix="agentdeck-desk-"))
DESK = {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop", "CLAUDE_CODE_HOST_SESSION_ID": "local_test"}
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


class FakeKeypad:
    def __init__(self):
        self.q = queue.Queue()
        self.beating = True
        self.attached = False   # like the firmware: hello until a keymap arrives, then heartbeats
        self.state = None
        threading.Thread(target=self._rx, daemon=True).start()
        threading.Thread(target=self._tx, daemon=True).start()

    def send(self, obj):
        os.write(master, (json.dumps(obj) + "\n").encode())

    def _rx(self):
        buf = b""
        while True:
            buf += os.read(master, 4096)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                m = json.loads(line)
                if m.get("t") == "state":
                    self.state = m
                if m.get("t") == "keymap":
                    self.attached = True
                self.q.put(m)

    def _tx(self):
        while True:
            if not self.beating:
                self.attached = False
            elif self.attached:
                self.send({"t": "hb"})
            else:
                self.send({"t": "hello", "app": "agentkeypad", "fw": "test"})
            time.sleep(0.5)

    def wait_for(self, pred, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            try:
                m = self.q.get(timeout=0.1)
            except queue.Empty:
                continue
            if pred(m):
                return m
        return None

    def slot(self, n):
        return next((s for s in (self.state or {}).get("s", []) if s["n"] == n), None)


def hook(ev, env_extra=DESK):
    r = subprocess.run([str(BIN / "agentdeck-hook")], input=json.dumps(ev).encode(),
                       capture_output=True, env=dict(ENV, **env_extra), timeout=30)
    return r.stdout.decode()


def state():
    tok = (Path(TMP) / "token").read_text().strip()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/state", headers={"X-Agentdeck-Token": tok})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


def ev(name, **kw):
    return dict({"session_id": "s1", "cwd": "/tmp/garage", "hook_event_name": name}, **kw)


def until(pred, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.1)
    return False


d = subprocess.Popen([str(BIN / "abrad")], env=ENV,
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
try:
    kp = FakeKeypad()
    km = kp.wait_for(lambda m: m.get("t") == "keymap", 8)
    check("hello -> keymap", km and km["keys"] == ["slot1", "slot2", "slot3", "slot4", "slot5", "slot6", "talk", "approve", "deny", "enter"], km)
    check("/state shows the keypad", state()["keypad"]["port"] == PTY)

    hook(ev("UserPromptSubmit", prompt="open the garage"))
    check("state line reaches the keypad", kp.wait_for(lambda m: m.get("t") == "state" and m["s"]
                                                       and m["s"][0]["st"] == "work") is not None)

    box = {}
    th = threading.Thread(target=lambda: box.update(out=hook(ev("PermissionRequest", tool_name="Bash",
                                                                 tool_input={"command": "ls /tmp"}))))
    th.start()
    m = kp.wait_for(lambda m: m.get("t") == "state" and m["s"] and m["s"][0]["w"] == 1)
    check("waiting request shown with summary", m and m["s"][0]["sum"] == "ls /tmp" and m["s"][0]["rid"], m)
    rid = m["s"][0]["rid"]
    kp.send({"t": "act", "a": "approve", "slot": 1, "rid": rid})
    a = kp.wait_for(lambda m: m.get("t") == "ack")
    check("approve right away is refused (too soon)", a and not a["ok"] and "too soon" in a["error"], a)
    time.sleep(0.6)
    kp.send({"t": "act", "a": "approve", "slot": 1, "rid": "nope"})
    a = kp.wait_for(lambda m: m.get("t") == "ack")
    check("wrong rid refused", a and not a["ok"], a)
    kp.send({"t": "act", "a": "approve", "slot": 1, "rid": rid})
    a = kp.wait_for(lambda m: m.get("t") == "ack")
    th.join()
    check("approve -> ack ok", a and a["ok"], a)
    check("approve -> hook allows", json.loads(box["out"])["hookSpecificOutput"]["decision"]["behavior"] == "allow",
          box)

    kp.send({"t": "act", "a": "talk", "slot": 1})
    a = kp.wait_for(lambda m: m.get("t") == "ack")
    check("talk -> not implemented yet", a and not a["ok"] and "not implemented" in a["error"], a)
    kp.send({"t": "act", "a": "approve", "slot": 5, "rid": "x"})
    a = kp.wait_for(lambda m: m.get("t") == "ack")
    check("empty slot refused", a and not a["ok"] and a["error"] == "empty slot", a)

    hook(ev("Stop", last_assistant_message="garage closed"))
    check("stop -> done + unread on the keypad", kp.wait_for(lambda m: m.get("t") == "state" and m["s"][0]["st"]
                                                             == "done" and m["s"][0]["u"] == 1) is not None)
    kp.send({"t": "act", "a": "seen", "slot": 1})
    check("seen -> done, read", kp.wait_for(lambda m: m.get("t") == "state" and m["s"][0]["st"] == "done"
                                            and m["s"][0]["u"] == 0) is not None)

    # more sessions than keys (12-30): the session just used on the keypad keeps its key, though it is read and
    # has been quiet for longer than the others; the next longest-quiet one gives up its key instead
    for i in range(15):
        hook(ev("SessionStart", session_id=f"f{i}"))
        time.sleep(0.02)
    hook(ev("SessionStart", session_id="g1"))
    by = {x["id"]: x["slot"] for x in state()["sessions"]}
    check("17th session: the one in use on the keypad keeps its key", by["s1"] == 1 and by["g1"] is not None
          and by["f0"] is None and sorted(v for v in by.values() if v) == list(range(1, 17)), by)
    for sid in [f"f{i}" for i in range(15)] + ["g1"]:
        hook(ev("SessionEnd", session_id=sid, reason="other"))

    kp.beating = False
    check("keypad quiet -> detached", until(lambda: state()["keypad"]["port"] is None, 7))
    t0 = time.time()
    out = hook(ev("PermissionRequest", tool_name="Bash", tool_input={"command": "ls"}))
    check("no keypad -> hook does not wait", out == "" and time.time() - t0 < 2, f"{time.time() - t0:.1f}s")
    kp.beating = True
    check("keypad back -> reattached", until(lambda: state()["keypad"]["port"] == PTY, 8))
finally:
    d.terminate()
    log = d.communicate()[0].decode()
    if fails:
        print(log)

print("\nALL OK" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
