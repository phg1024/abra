#!/usr/bin/env python3
"""End-to-end check of the daemon + hook with fake hook events (no Claude Code involved).

  python3 tests/test_flow.py
Builds the Swift package (app/Abra) and starts its own headless daemon (abrad, the same code Abra.app runs) on a
spare port with a temporary token dir and AGENTDECK_WAIT_S=4; the hook is the agentdeck-hook the app ships.
ABRA_BIN=<dir with abrad and agentdeck-hook> skips the build.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "app" / "Abra"
if os.environ.get("ABRA_BIN"):
    BIN = Path(os.environ["ABRA_BIN"])
else:
    subprocess.run(["swift", "build", "--package-path", str(PKG), "--product", "abrad"], check=True)
    subprocess.run(["swift", "build", "--package-path", str(PKG), "--product", "agentdeck-hook"], check=True)
    BIN = Path(subprocess.run(["swift", "build", "--package-path", str(PKG), "--show-bin-path"], check=True,
                              capture_output=True, text=True).stdout.strip())
PORT = "47999"
TMP = tempfile.mkdtemp(prefix="agentdeck-test-")
CODEX_HOME = tempfile.mkdtemp(prefix="agentdeck-codex-")
(Path(CODEX_HOME) / "session_index.jsonl").write_text(json.dumps({"id": "cx1", "thread_name": "修登录页"}) + "\n")
ENV = dict(os.environ, AGENTDECK_PORT=PORT, AGENTDECK_DIR=TMP, AGENTDECK_WAIT_S="4", AGENTDECK_CODEX_WAIT_S="2",
           AGENTDECK_SYSTEM_LANG="zh",
           CODEX_HOME=CODEX_HOME,
           AGENTDECK_SERIAL="/nonexistent/agentdeck-test", AGENTDECK_TEST_CHOICES="1",
           # this Mac's own desktop sessions are left out: they would take keys of their own
           AGENTDECK_DESKTOP_SESSIONS=tempfile.mkdtemp(prefix="agentdeck-desk-"))
DESK = {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop", "CLAUDE_CODE_HOST_SESSION_ID": "local_test"}
fails = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)


def hook(ev, env_extra=DESK, args=()):
    t = time.time()
    r = subprocess.run([str(BIN / "agentdeck-hook"), *args], input=json.dumps(ev).encode(),
                       capture_output=True, env=dict(ENV, **env_extra), timeout=30)
    return r.returncode, r.stdout.decode(), time.time() - t


def api(method, path, body=None, controller=False, tok=None):
    tok = tok or (Path(TMP) / "token").read_text().strip()
    h = {"X-Agentdeck-Token": tok, "Content-Type": "application/json"}
    if controller:
        h["X-Agentdeck-Controller"] = "1"
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method, headers=h,
                                 data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read() or b"null")


def ev(name, sid="s1", **kw):
    return dict({"session_id": sid, "cwd": "/tmp/project", "hook_event_name": name}, **kw)


def session(sid="s1"):
    return next(s for s in api("GET", "/state")["sessions"] if s["id"] == sid)


def perm_in_background(sid="s1", env_extra=DESK):
    box = {}
    try:
        before = (session(sid)["pending"] or {}).get("rid")
    except StopIteration:
        before = None
    th = threading.Thread(target=lambda: box.update(r=hook(ev("PermissionRequest", sid, tool_name="Bash",
                                                                tool_input={"command": "ls /tmp"}), env_extra)))
    th.start()
    for _ in range(50):
        time.sleep(0.1)
        try:
            p = session(sid)["pending"]
            if p and p["rid"] != before:
                break
        except StopIteration:
            pass
    return th, box


d = subprocess.Popen([str(BIN / "abrad")], env=ENV,
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
try:
    time.sleep(0.8)
    check("token file is 0600", oct(os.stat(Path(TMP) / "token").st_mode & 0o777) == "0o600")

    rc, out, dt = hook(ev("UserPromptSubmit", prompt="fix the garage light\nmore"))
    check("prompt -> work", session()["state"] == "work" and session()["prompt"] == "fix the garage light")
    check("non-permission hook prints nothing", rc == 0 and out == "")
    check("slot 1 assigned", session()["slot"] == 1)

    rc, out, dt = hook(ev("PermissionRequest", tool_name="Bash", tool_input={"command": "ls"}))
    check("no keypad attached -> no wait, no output", out == "" and dt < 2, f"dt={dt:.1f} out={out!r}")
    check("state shows perm anyway", session()["state"] == "perm")

    api("GET", "/state", controller=True)
    th, box = perm_in_background()
    p = session()["pending"]
    check("pending visible with summary", p and p["summary"] == "ls /tmp" and p["waiting"])
    bad = api("POST", "/key", {"action": "approve", "session": "s1", "rid": "nope"})
    check("wrong request id is refused", not bad["ok"])
    good = api("POST", "/key", {"action": "approve", "session": "s1", "rid": p["rid"]})
    th.join()
    out = box["r"][1]
    check("approve -> allow decision", good["ok"] and json.loads(out)["hookSpecificOutput"]["decision"]["behavior"] == "allow", out)
    check("after approve: work", session()["state"] == "work")

    api("GET", "/state", controller=True)
    th, box = perm_in_background()
    api("POST", "/key", {"action": "deny", "session": "s1", "rid": session()["pending"]["rid"]})
    th.join()
    dec = json.loads(box["r"][1])["hookSpecificOutput"]["decision"]
    check("deny -> deny decision with message", dec["behavior"] == "deny" and dec["message"])

    api("GET", "/state", controller=True)
    th, box = perm_in_background()
    hook(ev("PostToolUse", tool_name="Bash"))
    th.join()
    check("answered in the app (PostToolUse) -> hook returns empty", box["r"][1] == "" and box["r"][2] < 3, box["r"])

    api("GET", "/state", controller=True)
    th, box = perm_in_background()
    th.join()
    check("timeout -> empty output", box["r"][1] == "" and 3.5 < box["r"][2] < 8, box["r"])

    api("GET", "/state", controller=True)
    rc, out, dt = hook(ev("PermissionRequest", "cli1", tool_name="Bash", tool_input={"command": "ls"}),
                       {"CLAUDE_CODE_ENTRYPOINT": "cli"})
    check("CLI session never waits", out == "" and dt < 2, f"dt={dt:.1f}")
    r = api("POST", "/key", {"action": "approve", "session": "cli1", "rid": session("cli1")["pending"]["rid"]})
    check("approving a non-waiting request is refused", not r["ok"])

    # choices (user, 2026-12-26): a permission request with a rule to add, and AskUserQuestion
    sugg = {"type": "addRules", "rules": [{"toolName": "Bash", "ruleContent": "npm test"}], "behavior": "allow",
            "destination": "localSettings"}
    api("GET", "/state", controller=True)
    box = {}
    th = threading.Thread(target=lambda: box.update(r=hook(ev("PermissionRequest", tool_name="Bash",
                          tool_input={"command": "npm test"}, permission_suggestions=[sugg]))))
    th.start()
    for _ in range(50):
        time.sleep(0.1)
        if (session()["pending"] or {}).get("q"):
            break
    p = session()["pending"]
    labels = [o[0] for o in p["q"]["qs"][0]["o"]]
    check("perm choices: allow, always, deny", labels == ["允许", "总是允许", "拒绝"], labels)
    bad = api("POST", "/key", {"action": "answer", "session": "s1", "rid": p["rid"], "pick": [[5]]})
    check("answer out of range refused", not bad["ok"])
    api("POST", "/key", {"action": "answer", "session": "s1", "rid": p["rid"], "pick": [[1]]})
    th.join()
    dec = json.loads(box["r"][1])["hookSpecificOutput"]["decision"]
    check("always -> allow with the suggested rule", dec["behavior"] == "allow" and dec["updatedPermissions"] == [sugg], dec)

    qs = [{"question": "Which knob?", "header": "Knob", "multiSelect": False,
           "options": [{"label": "ALPS", "description": "LCSC"}, {"label": "v1", "description": "now"}]},
          {"question": "Colours?", "header": "Colour", "multiSelect": True,
           "options": [{"label": "white", "description": ""}, {"label": "blue", "description": ""},
                       {"label": "yellow", "description": ""}]}]
    ask = ev("PreToolUse", tool_name="AskUserQuestion", tool_input={"questions": qs})
    rc, out, dt = hook(ask)
    check("async PreToolUse entry skips AskUserQuestion", out == "" and session()["state"] == "work", session()["state"])
    api("GET", "/state", controller=True)
    box = {}
    th = threading.Thread(target=lambda: box.update(r=hook(ask, args=["--ask"])))
    th.start()
    for _ in range(50):
        time.sleep(0.1)
        if (session()["pending"] or {}).get("tool") == "AskUserQuestion":
            break
    p = session()["pending"]
    check("question shown as perm with its choices", session()["state"] == "perm" and p["waiting"]
          and [q["h"] for q in p["q"]["qs"]] == ["Knob", "Colour"], p)
    bad = api("POST", "/key", {"action": "answer", "session": "s1", "rid": p["rid"], "pick": [[0, 1], [0]]})
    check("two picks on a single-select question refused", not bad["ok"])
    api("POST", "/key", {"action": "answer", "session": "s1", "rid": p["rid"], "pick": [[1], [0, 2]]})
    th.join()
    o = json.loads(box["r"][1])["hookSpecificOutput"]
    check("answer -> PreToolUse allow with answers", o["permissionDecision"] == "allow"
          and o["updatedInput"]["answers"] == {"Which knob?": "v1", "Colours?": ["white", "yellow"]}
          and o["updatedInput"]["questions"] == qs, o)

    api("GET", "/state", controller=True)
    box = {}
    th = threading.Thread(target=lambda: box.update(r=hook(ask, args=["--ask"])))
    th.start()
    for _ in range(50):
        time.sleep(0.1)
        if (session()["pending"] or {}).get("tool") == "AskUserQuestion":
            break
    api("POST", "/key", {"action": "pass", "session": "s1", "rid": session()["pending"]["rid"]})
    th.join()
    check("pass -> no output (Claude Code asks itself), fast", box["r"][1] == "" and box["r"][2] < 3, box["r"])
    rc, out, dt = hook(ev("PermissionRequest", tool_name="AskUserQuestion", tool_input={"questions": qs}))
    check("PermissionRequest for AskUserQuestion: no wait, no choices", out == "" and dt < 2
          and session()["pending"]["q"] is None, session()["pending"])
    hook(ev("PostToolUse", tool_name="AskUserQuestion"))

    hook(ev("Stop", last_assistant_message="done, all green"))
    check("stop -> done + unread", session()["state"] == "done" and session()["unread"])
    api("POST", "/key", {"action": "seen", "session": "s1"})
    check("seen -> done, read", session()["state"] == "done" and not session()["unread"]
          and session()["phase"] == "done_read", session()["phase"])
    hook(ev("StopFailure", error="rate_limit", last_assistant_message="API Error: Rate limit reached"))
    check("stop failure -> err", session()["state"] == "err")
    hook(ev("SessionEnd"))
    check("session end removes it", all(s["id"] != "s1" for s in api("GET", "/state")["sessions"]))

    # Codex (12-27): same hook script with --agent codex, no Claude env; named from session_index.jsonl with "Cx "
    CX = ("--agent", "codex")
    hook(ev("SessionStart", "cx1", source="startup", model="gpt-5"), {}, CX)
    hook(ev("UserPromptSubmit", "cx1", prompt="fix the login page", turn_id="t1"), {}, CX)
    s = session("cx1")
    check("codex session: name from its index, Cx mark, working", s["name"] == "Cx 修登录页" and s["agent"] == "codex"
          and s["state"] == "work", s)
    def cx_perm():
        box = {}
        th = threading.Thread(target=lambda: box.update(r=hook(ev("PermissionRequest", "cx1", tool_name="Bash", turn_id="t1",
                                                                    tool_input={"command": "npm test"}), {}, CX)))
        th.start()
        for _ in range(50):
            time.sleep(0.1)
            if session("cx1")["pending"]:
                break
        return th, box
    api("GET", "/state", controller=True)
    th, box = cx_perm()
    p = session("cx1")["pending"]
    check("codex permission waits for the keypad, no 'always' choice", p and p["waiting"]
          and [o[0] for o in p["q"]["qs"][0]["o"]] == ["允许", "拒绝"], p)
    api("GET", "/state", controller=True)
    api("POST", "/key", {"action": "approve", "session": "cx1", "rid": p["rid"]})
    th.join()
    check("codex approve -> allow (Codex's format)", json.loads(box["r"][1] or "{}") ==
          {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "allow"}}}, box["r"])
    api("GET", "/state", controller=True)
    th, box = cx_perm()
    api("GET", "/state", controller=True)
    api("POST", "/key", {"action": "deny", "session": "cx1", "rid": session("cx1")["pending"]["rid"]})
    th.join()
    out = json.loads(box["r"][1] or "{}").get("hookSpecificOutput", {}).get("decision", {})
    check("codex deny -> deny with a message", out.get("behavior") == "deny" and out.get("message"), box["r"])
    api("GET", "/state", controller=True)
    th, box = cx_perm()
    th.join()
    check("codex: no key in its short wait -> no output (Codex asks itself)", box["r"][1] == "" and 1.5 < box["r"][2] < 4,
          box["r"])
    # 12-29: the keypad's language: its words (the choices here) in English, then back to the Mac's (zh in the tests)
    api("POST", "/look", {"lang": "en"})
    api("GET", "/state", controller=True)
    th, box = cx_perm()
    p = session("cx1")["pending"]
    check("lang en: choices in English", [o[0] for o in p["q"]["qs"][0]["o"]] == ["Allow", "Deny"], p)
    api("GET", "/state", controller=True)
    api("POST", "/key", {"action": "deny", "session": "cx1", "rid": p["rid"]})
    th.join()
    lk = api("POST", "/look", {"reset": True})
    check("colour reset keeps the language", lk.get("lang") == "en", lk)
    try:
        api("POST", "/look", {"lang": "fr"})
        bad = False
    except urllib.error.HTTPError:
        bad = True
    check("lang: only system, zh, en", bad)
    api("POST", "/look", {"lang": "system"})
    # 12-29: a thread whose approvals go to Codex's auto-review: its PermissionRequest is not held or shown
    roll = Path(CODEX_HOME) / "sessions" / "2026" / "12" / "29"
    roll.mkdir(parents=True, exist_ok=True)
    rf = roll / "rollout-2026-12-29T09-00-00-cx1.jsonl"
    rf.write_text(json.dumps({"type": "event_msg", "payload": {"type": "thread_settings_applied",
                  "thread_settings": {"approvals_reviewer": "auto_review"}}}) + "\n")
    api("GET", "/state", controller=True)
    t0 = time.time()
    r = hook(ev("PermissionRequest", "cx1", tool_name="Bash", turn_id="t1", tool_input={"command": "ssh gpu ls"}), {}, CX)
    s = session("cx1")
    try:                                 # straight to the daemon: the hook script hides a daemon error
        api("POST", "/event", dict(ev("PermissionRequest", "cx1", tool_name="Bash", tool_input={"command": "ls"}),
                                   _agent="codex"))
        ok = True
    except urllib.error.HTTPError as e:
        ok = e
    check("codex auto-review: the daemon answers it without an error", ok is True, ok)
    check("codex auto-review: no wait, no output, still working, nothing pending",
          r[1] == "" and time.time() - t0 < 1.5 and s["state"] == "work" and not s["pending"], (r, s))
    rf.write_text(rf.read_text() + json.dumps({"type": "event_msg", "payload": {"type": "thread_settings_applied",
                  "thread_settings": {"approvals_reviewer": "user"}}}) + "\n")
    th, box = cx_perm()
    check("codex back to user approvals: waits again", (session("cx1")["pending"] or {}).get("waiting"), session("cx1"))
    th.join()
    hook(ev("Interrupt", "cx1", turn_id="t1"), {}, CX)
    check("codex interrupt -> idle, nothing pending", session("cx1")["state"] == "idle" and not session("cx1")["pending"])
    hook(ev("Stop", "cx1", turn_id="t2", last_assistant_message="tests pass"), {}, CX)
    check("codex stop -> done + unread", session("cx1")["state"] == "done" and session("cx1")["unread"])
    hook(ev("SessionEnd", "cx1", reason="other"), {}, CX)
    check("codex session end removes it", all(s["id"] != "cx1" for s in api("GET", "/state")["sessions"]))

    # more sessions than keys (user, 12-30): a new one takes the key of the longest-quiet read or idle session
    def slotted():
        return [x for x in api("GET", "/state")["sessions"] if x["slot"]]

    def quiet(x):
        return x["phase"] in ("idle", "done_read", "error_seen") and not x["pending"]

    n0 = len(slotted())
    fill = [f"f{i}" for i in range(16 - n0)]
    for sid in fill:
        hook(ev("SessionStart", sid))
        time.sleep(0.02)
    hook(ev("Stop", fill[0], last_assistant_message="done"))            # unread
    hook(ev("UserPromptSubmit", fill[1], prompt="go"))                  # running
    before = {x["id"]: x for x in slotted()}
    check("16 sessions hold the 16 keys", sorted(x["slot"] for x in before.values()) == list(range(1, 17)), before)
    victim = min((x for x in before.values() if quiet(x)), key=lambda x: x["active"])
    hook(ev("SessionStart", "g1"))
    check("17th session takes the key of the longest-quiet idle one",
          session("g1")["slot"] == victim["slot"] and session(victim["id"])["slot"] is None,
          (session("g1")["slot"], victim["id"], victim["slot"]))
    check("unread and running sessions keep their keys",
          session(fill[0])["slot"] == before[fill[0]]["slot"] and session(fill[1])["slot"] == before[fill[1]]["slot"])
    check("still 16 keys, each used once", sorted(x["slot"] for x in slotted()) == list(range(1, 17)))
    hook(ev("UserPromptSubmit", victim["id"], prompt="again"))
    check("the one that lost its key gets one when it does something", session(victim["id"])["slot"] is not None)
    check("still 16 keys, each used once (2)", sorted(x["slot"] for x in slotted()) == list(range(1, 17)))
    for x in slotted():
        if quiet(x):
            hook(ev("UserPromptSubmit", x["id"], prompt="busy"))
    held = {x["id"]: x["slot"] for x in slotted()}
    hook(ev("SessionStart", "g2"))
    check("nothing to spare: the new session has no key, nobody lost one",
          session("g2")["slot"] is None and {x["id"]: x["slot"] for x in slotted()} == held)
    rc, out, dt = hook(ev("PermissionRequest", "g2", tool_name="Bash", tool_input={"command": "ls"}))
    check("a session with no key is not held for the keypad", out == "" and dt < 2, f"dt={dt:.1f} out={out!r}")
    hook(ev("SessionEnd", fill[1], reason="other"))
    check("a key comes free: the session without one takes it", session("g2")["slot"] == held[fill[1]], session("g2"))
    for x in api("GET", "/state")["sessions"]:
        if x["id"] in fill or x["id"] in ("g1", "g2"):
            hook(ev("SessionEnd", x["id"], reason="other"))

    # key map and per-key colours from the Abra app (12-27)
    km = api("GET", "/keymap")
    check("GET /keymap: keys, count, actions", len(km["keys"]) == km["nkeys"] and "backspace" in km["actions"], km)
    new = list(km["keys"])
    new[-1] = "key:cmd+shift+4"
    check("POST /keymap with a key combo", api("POST", "/keymap", {"keys": new})["keys"][-1] == "key:cmd+shift+4")
    check("keymap saved", json.loads((Path(TMP) / "keymap.json").read_text())["keys"][-1] == "key:cmd+shift+4")
    for bad in (["key:hyper+x"] + new[1:], ["key:cmd+"] + new[1:], ["rm -rf"] + new[1:], new[:-1]):
        try:
            api("POST", "/keymap", {"keys": bad})
            check(f"bad keymap refused {bad[0]!r} ({len(bad)} keys)", False)
        except urllib.error.HTTPError as e:
            check(f"bad keymap refused {bad[0]!r} ({len(bad)} keys)", e.code == 400)
    check("keymap reset", api("POST", "/keymap", {"keys": new, "reset": True})["keys"] == km["keys"])
    lk = api("POST", "/look", {"led": {"keys": [None, [255, 0, 0]]}})
    check("per-key colour saved", lk["led"]["keys"] == [None, [255, 0, 0]], lk["led"].get("keys"))

    try:
        api("GET", "/state", tok="wrong")
        check("bad token rejected", False)
    except urllib.error.HTTPError as e:
        check("bad token rejected", e.code == 403)
finally:
    d.terminate()
    d.wait()

rc, out, dt = hook(ev("PermissionRequest", tool_name="Bash", tool_input={"command": "ls"}))
check("daemon down -> exit 0, no output, fast", rc == 0 and out == "" and dt < 3, f"dt={dt:.1f}")
print("\nALL OK" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
