#!/usr/bin/python3
"""Memory: the daemon must not grow while it serves the keypad and the app (no keypad hardware needed).

12-29: Abra.app reached 2.8 GB after 77 minutes. Its threads (the keypad's serial loop, a keep-alive HTTP
connection) live for minutes, and nothing drained their autorelease pools, so every JSON line Foundation built there
stayed in memory. This starts abrad with a fake keypad on a pseudo-terminal and 16 sessions with long text, then
  1. sends 3000 GET /state over one keep-alive connection (what the Abra app's window does once a second),
  2. lets the keypad loop run for 40 s (it builds the keypad's state line about 7 times a second),
and checks the daemon's memory footprint (footprint(1)) grows by less than LIMIT_MB in each.
ABRA_BIN=<dir with abrad and agentdeck-hook> skips the build.
"""
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import tty
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "app" / "Abra"
if os.environ.get("ABRA_BIN"):
    BIN = Path(os.environ["ABRA_BIN"])
else:
    for product in ("abrad", "agentdeck-hook"):
        subprocess.run(["swift", "build", "--package-path", str(PKG), "--product", product], check=True)
    BIN = Path(subprocess.run(["swift", "build", "--package-path", str(PKG), "--show-bin-path"], check=True,
                              capture_output=True, text=True).stdout.strip())
PORT = "47997"
LIMIT_MB = 15
TMP = tempfile.mkdtemp(prefix="agentdeck-mem-")
master, slave = os.openpty()
tty.setraw(slave)
ENV = dict(os.environ, AGENTDECK_PORT=PORT, AGENTDECK_DIR=TMP, AGENTDECK_SERIAL=os.ttyname(slave),
           AGENTDECK_DESKTOP_SESSIONS=tempfile.mkdtemp(prefix="agentdeck-desk-"), AGENTDECK_LOG="-")
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


def fake_keypad():
    """hello until the keymap comes, then a heartbeat every 0.5 s; reads and drops what the daemon sends"""
    attached = threading.Event()

    def rx():
        buf = b""
        while True:
            buf += os.read(master, 65536)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if b'"keymap"' in line:
                    attached.set()

    def tx():
        while True:
            m = {"t": "hb"} if attached.is_set() else {"t": "hello", "app": "agentkeypad", "fw": "test"}
            os.write(master, (json.dumps(m) + "\n").encode())
            time.sleep(0.5)

    threading.Thread(target=rx, daemon=True).start()
    threading.Thread(target=tx, daemon=True).start()
    return attached


def footprint_mb(pid):
    out = subprocess.run(["footprint", str(pid)], capture_output=True, text=True).stdout
    m = re.search(r"Footprint:\s*([\d.]+)\s*([KMG])B", out)
    return float(m.group(1)) * {"K": 1 / 1024, "M": 1, "G": 1024}[m.group(2)]


def hook(ev):
    subprocess.run([str(BIN / "agentdeck-hook")], input=json.dumps(ev).encode(), capture_output=True,
                   env=dict(ENV, CLAUDE_CODE_ENTRYPOINT="cli"), timeout=30)


daemon = subprocess.Popen([str(BIN / "abrad")], env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(100):
        if (Path(TMP) / "token").exists():
            break
        time.sleep(0.1)
    tok = (Path(TMP) / "token").read_text().strip()
    attached = fake_keypad()
    check("the fake keypad is attached", attached.wait(10))
    long = "这一段很长的回复，" * 60 + " and some English text to go with it. " * 10
    for i in range(16):
        sid = f"m{i}"
        hook({"session_id": sid, "cwd": f"/tmp/project-{i}", "hook_event_name": "UserPromptSubmit", "prompt": long})
        hook({"session_id": sid, "cwd": f"/tmp/project-{i}", "hook_event_name": "Stop",
              "last_assistant_message": long})
    conn = http.client.HTTPConnection("127.0.0.1", int(PORT), timeout=10)

    def get_state():
        conn.request("GET", "/state", headers={"X-Agentdeck-Token": tok})
        r = conn.getresponse()
        return r.read()

    size = len(get_state())
    check("16 sessions with long text", size > 20000, f"/state is {size} bytes")
    for _ in range(200):          # warm up: first-use allocations are not a leak
        get_state()
    time.sleep(2)
    before = footprint_mb(daemon.pid)
    for _ in range(3000):
        get_state()
    time.sleep(1)
    after = footprint_mb(daemon.pid)
    check(f"3000 GET /state on one keep-alive connection: grows under {LIMIT_MB} MB", after - before < LIMIT_MB,
          f"{before:.0f} -> {after:.0f} MB")
    conn.close()
    before = footprint_mb(daemon.pid)
    time.sleep(40)
    after = footprint_mb(daemon.pid)
    check(f"40 s of the keypad loop: grows under {LIMIT_MB / 3:.0f} MB", after - before < LIMIT_MB / 3,
          f"{before:.0f} -> {after:.0f} MB")
finally:
    daemon.terminate()
    daemon.wait(5)

print("ALL OK" if not fails else f"{len(fails)} FAILED: {', '.join(fails)}")
sys.exit(1 if fails else 0)
