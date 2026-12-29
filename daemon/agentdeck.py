#!/usr/bin/env python3
"""agentdeck: tracks Claude Code sessions from their hooks and lets a keypad (or the console) answer permission requests.

  agentdeck.py serve          run the daemon on 127.0.0.1:$AGENTDECK_PORT (default 47823)

HTTP (all requests need the header X-Agentdeck-Token: <~/.config/agentdeck/token>):
  POST /event     a hook's JSON (agentdeck-hook adds "_env"). For PermissionRequest the reply is held until a key
                  decides it, the session moves on, or WAIT_S passes; the reply body is what the hook prints.
  GET  /state     sessions, slots and pending requests. With X-Agentdeck-Controller: 1 the caller counts as an
                  attached keypad: PermissionRequest only waits while one polled in the last ATTACH_S seconds.
  POST /key       {"action": "approve"|"deny", "session": id, "rid": request id}  or  {"action": "seen", "session": id}
  GET  /keymap    what each key does (keys in matrix order, press / hold for the knob), the key count, the actions
  POST /keymap    {"keys": [...]} (an action from KEY_ACTIONS or "key:<combo>" per key) or {"reset": true}: saved in
                  keymap.json and sent to the keypad at once (the Abra app)
  GET  /look      the keypad's colours and brightness (~/.config/agentdeck/look.json over DEFAULT_LOOK)
  POST /look      change some of them ({"led": {...}, "scr": {...}, "lang": "zh"|"en"|"system"}, see DEFAULT_LOOK) or
                  {"reset": true}; saved and
                  sent to the keypad at once. The keypad settings app (app/) uses these two and /demo.
  POST /demo      {"what": a colour's name in DEFAULT_LOOK["led"], "ms": 5000}: the keypad shows it on its keys

USB keypad (firmware/agentkeypad): the daemon watches $AGENTDECK_SERIAL (default /dev/cu.usbmodem*), never writes
to a port until it has heard {"t":"hello","app":"agentkeypad"} there, then sends one JSON line per change
({"t":"state",...}, or {"t":"hb"} each second) and takes {"t":"act","a":...,"slot":n,"rid":...} back. While the keypad
talks (a line at least every KEYPAD_ALIVE_S) it counts as an attached controller. Key meanings come from
~/.config/agentdeck/keymap.json (default DEFAULT_KEYMAP below) and are sent to the keypad on connect.

Fail-safe: no keypad attached, a CLI session (its own dialog only shows after the hook returns), or a timeout ->
the hook prints nothing and Claude Code's normal permission dialog decides. Only an explicit key press with the
matching request id ever answers "allow".
Python 3.9 standard library only (runs on /usr/bin/python3).
"""
import glob
import json
import os
import re
import secrets
import select
import subprocess
import sys
import termios
import threading
import time
import tty
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("AGENTDECK_PORT", "47823"))
CONF = Path(os.environ.get("AGENTDECK_DIR", Path.home() / ".config" / "agentdeck"))
WAIT_S = float(os.environ.get("AGENTDECK_WAIT_S", "110"))      # the hook's own timeout is 120 s
# Codex (user, 12-27): wait for the keypad this long, then hand the request back to Codex's own approval prompt (it
# shows only after the hook returns, in the CLI and the desktop app alike)
CODEX_WAIT_S = float(os.environ.get("AGENTDECK_CODEX_WAIT_S", "20"))
CODEX_INDEX = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "session_index.jsonl"
ATTACH_S = 5.0
SLOTS = 16              # two pages of eight on the keypad (user, 12-28)
STALE_S = 6 * 3600
SEED_N = SLOTS          # desktop sessions listed before they send a hook: all the keypad holds (two pages)
DESKTOP_SESSIONS = Path.home() / "Library/Application Support/Claude/claude-code-sessions"
SERIAL_GLOB = os.environ.get("AGENTDECK_SERIAL", "/dev/cu.usbmodem*")
KEYPAD_ALIVE_S = 4.0
VSYS_LOW_MV = 4500      # the keypad reads about 5.0 V on VSYS from a Mac port (2026-11-29); below this, a wiring fault?
LINE_MAX = 20000        # bytes of one state line; the keypad drops lines over 24 KB
TEXT_BUDGET = 4800      # characters of message / request text in one state line, shared by the shown sessions
MIN_SHOWN_S = 0.5       # a keypad approve/deny needs the request to have been on screen this long
# Matrix key i = row * 4 + column. Phase 1 (breadboard) only has row 0. Local actions run on the keypad:
# next, prev, nextperm, slot1..slot8, and the USB-keyboard keys talk (holds right Control: Cadabra dictation) and
# enter (Return); the rest come back here: approve, deny, seen, interrupt; "none" does nothing.
# keys in the enclosure's reading order: sessions 1 2 3 / 4 5 6 / 说话 (2u), 批准, 拒绝, 回车 (was 自定义)
DEFAULT_KEYMAP = {"keys": ["slot1", "slot2", "slot3", "slot4", "slot5", "slot6", "talk", "approve", "deny", "enter"],
                  "press": "nextperm", "hold": "nextpage"}   # knob: short press (v2: open / back), long press = next page (user, 12-28)
# The v2 board (hello "keys": 15), in matrix order: 1 2 3 4 Esc / 5 6 7 8 删除(Backspace) / 批准 拒绝 空格 / 说话 (2u) 回车
# (the third key of row 3 was 下一个 until 12-28: Space is more use, user).
# esc is a USB Escape key on the keypad itself, like talk and enter.
DEFAULT_KEYS = {10: DEFAULT_KEYMAP["keys"],
                15: ["slot1", "slot2", "slot3", "slot4", "esc", "slot5", "slot6", "slot7", "slot8", "backspace",
                     "approve", "deny", "key:space", "talk", "enter"]}

# The keypad's look (user, 2026-11-29: changed from a settings app, no flashing): LED colours as [r, g, b], their
# brightness [selected session key, other session keys, every other key] out of 255, a per-key trim (r, g, b out of
# 255, for an LED that is off-tint), and the screen's state colours (v1 only; v2 keeps its own). The LED defaults are
# also the firmware's own (0.68+).
NKEYS = 10
DEFAULT_LOOK = {
    # 12-28: the light language (docs/visual-language.md); until now a fresh install got v1's colours here
    "led": {"perm": [255, 150, 0], "work": [0, 110, 255], "done": [140, 40, 255], "read": [30, 8, 60],
            "err": [255, 50, 0], "idle": [18, 18, 18], "approve": [40, 200, 75], "deny": [220, 45, 40],
            "talk": [40, 0, 60], "talkOn": [170, 0, 255], "enter": [3, 37, 48], "enterOn": [0, 182, 203],
            "other": [10, 10, 14], "offline": [40, 0, 60], "esc": [150, 150, 150], "backspace": [255, 0, 110],
            "lv": [128, 25, 160],
            "trim": [[255, 255, 255]] * NKEYS,    # 12-27: no per-key trim (v1's key 5 blue cut fell on v2's Esc)
            "keys": []},   # per key (matrix order) its own colour [r, g, b] or null (the Abra app, 12-27)
    "scr": {"perm": [255, 140, 0], "work": [60, 130, 255], "done": [40, 200, 90], "err": [240, 60, 60],
            "idle": [120, 120, 120]},
    "idle": 15,         # minutes untouched before the keypad's idle mode (LEDs off, screen dim); 0 = never
    "lang": "system",   # the keypad's words (12-29): "zh", "en", or "system" (the Mac's first language); names stay
}                       # as the agents give them
LANGS = ("system", "zh", "en")
_mac_lang = {"at": 0.0, "v": "en"}


def mac_lang():
    """the Mac's first preferred language, "zh" or "en" (AGENTDECK_SYSTEM_LANG overrides it, for the tests)"""
    env = os.environ.get("AGENTDECK_SYSTEM_LANG")
    if env in ("zh", "en"):
        return env
    if time.time() - _mac_lang["at"] > 60:
        try:
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True,
                                 timeout=3).stdout
            first = next((x.strip(' ",') for x in out.splitlines() if x.strip(' ",()')), "en")
            _mac_lang["v"] = "zh" if first.lower().startswith("zh") else "en"
        except (OSError, subprocess.SubprocessError):
            pass
        _mac_lang["at"] = time.time()
    return _mac_lang["v"]


def ui_lang():
    """the keypad's language now, zh or en"""
    v = look().get("lang", "system")
    return v if v in ("zh", "en") else mac_lang()


def L(zh, en):
    return en if ui_lang() == "en" else zh
outbox = []             # lines for the keypad from other threads (look changes, demos)

lock = threading.Lock()
sessions = {}           # session_id -> dict
last_controller = 0.0
keypad = {"port": None, "fw": None, "since": None, "last_rx": 0.0}


def token():
    CONF.mkdir(parents=True, exist_ok=True)
    os.chmod(CONF, 0o700)
    f = CONF / "token"
    if not f.exists():
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(secrets.token_hex(16))
    return f.read_text().strip()


_titles = {}
_codex_names = {"mtime": 0, "names": {}}


_codex_rollouts = {}
CODEX_REVIEWER_RE = re.compile(r'^\s*approvals_reviewer\s*=\s*"([^"]+)"', re.M)


def codex_reviewer(sid):
    """who answers this Codex thread's approval requests: "user", or Codex's own auto-review (12-29: with
    approvals_reviewer = auto_review / guardian_subagent, Codex still runs the PermissionRequest hook, then its
    reviewer decides and the user is never asked; the keypad showed those as waiting for the user). Read from the
    thread's last thread_settings_applied in its rollout (~/.codex/sessions, read-only), else config.toml, else user."""
    home = CODEX_INDEX.parent
    try:
        path = _codex_rollouts.get(sid)
        if not path or not path.exists():
            path = next(iter(sorted((home / "sessions").glob(f"*/*/*/rollout-*-{sid}.jsonl"))), None)
            if path:
                _codex_rollouts[sid] = path
        if path:
            with path.open("rb") as f:
                f.seek(0, 2)
                size = f.tell()
                f.seek(max(0, size - (4 << 20)))
                tail = f.read().decode("utf-8", "replace")
            for line in reversed(tail.splitlines()):
                if '"thread_settings_applied"' not in line:
                    continue
                try:
                    r = json.loads(line)["payload"]["thread_settings"].get("approvals_reviewer")
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
                if r:
                    return r
        m = CODEX_REVIEWER_RE.search((home / "config.toml").read_text())
        if m:
            return m.group(1)
    except OSError:
        pass
    return "user"


def codex_title(sid):
    """the name Codex gives a thread (~/.codex/session_index.jsonl: one {"id", "thread_name"} per line, read-only;
    re-read when it changes)"""
    try:
        mt = CODEX_INDEX.stat().st_mtime
        if mt != _codex_names["mtime"]:
            names = {}
            with CODEX_INDEX.open() as f:
                for line in f:
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if d.get("id") and d.get("thread_name"):
                        names[d["id"]] = d["thread_name"]
            _codex_names.update(mtime=mt, names=names)
    except OSError:
        pass
    return _codex_names["names"].get(sid)


def session_name(s):
    """what the keypad calls a session; Codex's start with "Cx " (user, 12-27)"""
    if s.get("agent") == "codex":
        return "Cx " + (codex_title(s["id"]) or Path(s["cwd"]).name or s["prompt"] or s["id"][:8])
    return desktop_title(s["host_id"]) or Path(s["cwd"]).name or s["id"][:8]


def desktop_title(host_id):
    """Title the desktop app shows for this session (read-only, cached 30 s)."""
    if not host_id or not host_id.startswith("local_"):
        return None
    hit = _titles.get(host_id)
    if hit and time.time() - hit[1] < 30:
        return hit[0]
    title = None
    for p in glob.glob(str(DESKTOP_SESSIONS / "*" / "*" / f"{host_id}.json")):
        try:
            title = json.loads(Path(p).read_text()).get("title") or None
        except (OSError, ValueError):
            pass
    _titles[host_id] = (title, time.time())
    return title


def summarize(tool, inp):
    inp = inp or {}
    if tool == "Bash":
        s = inp.get("command", "")
    elif tool in ("Edit", "Write", "Read", "NotebookEdit"):
        s = inp.get("file_path", "")
    elif tool == "WebFetch":
        s = inp.get("url", "")
    else:
        s = json.dumps(inp, ensure_ascii=False)
    return s[:400]


_seeded_at = 0.0


def turn_summary(d):
    """What the desktop app's post-turn summary says of the latest turn: {"state": "ask" | "done", "msg"}, or None
    when there is none for that turn. blocked = it waits for the user's decision; completed / review_ready = done."""
    sm = d.get("postTurnSummary") or {}
    if not sm or d.get("postTurnSummaryFor") != d.get("lastAssistantUuid"):
        return None
    report = (d.get("lastTurnReport") or "").replace(" \u23ce ", "\n")
    head = "\n".join(x for x in (sm.get("needs_action"), sm.get("status_detail")) if x)
    msg = head + ("\n\n" + report if report else "")
    return {"state": "ask" if sm.get("status_category") == "blocked" else "done", "msg": msg}


def seed_from_desktop():
    """List the desktop app's open sessions before they send a hook (user, 2026-11-29: after a daemon restart, or
    with hooks just installed, only sessions that had done something showed). Reads the app's per-session files
    (read-only): the SEED_N most recently active ones that are not archived, however long ago (the sidebar keeps
    idle sessions open for days). One found this way shows its title, folder and last reply, as idle (done if it
    has a reply); its first hook event takes over. One that drops out of the SEED_N leaves again unless it has sent
    hooks. Throttled to every 30 s."""
    global _seeded_at
    if time.time() - _seeded_at < 30:
        return
    _seeded_at = time.time()
    found, by_cli = [], {}
    for p in glob.glob(str(DESKTOP_SESSIONS / "*" / "*" / "local_*.json")):
        try:
            d = json.loads(Path(p).read_text())
        except (OSError, ValueError):
            continue
        cli, active = d.get("cliSessionId"), (d.get("lastActivityAt") or 0) / 1000
        if cli and not d.get("isArchived"):
            found.append((active, cli, d))
            by_cli[cli] = d
    found = sorted(found, key=lambda f: f[0], reverse=True)[:SEED_N]   # most recent first get the free slots
    keep = {cli for _, cli, _ in found}
    with lock:
        for sid, x in sessions.items():
            d = by_cli.get(sid)
            if not d:
                continue
            # read in the app: it focused this session after the turn ended, and not just because the keypad opened
            # it there (open_in_app) a moment before
            seen_at = (d.get("lastFocusedAt") or 0) / 1000
            if seen_at > x["since"] + 1 and seen_at > x.get("opened_by_keypad", 0) + 10:
                step(x, "seen")
            # the app's summary of a finished turn says whether it waits for the user (user, 2026-11-29: Book Writer
            # asked for a decision but showed idle). A hook-driven session takes it once the app has written it for
            # that turn; its next hook moves it on.
            if not x.get("seeded") and not x["pending"] and x["phase"] in (IDLE, DONE_UNREAD, DONE_READ):
                v = turn_summary(d)
                if v and v["state"] == "ask" and (d.get("lastTurnEdgeAt") or 0) / 1000 >= x["since"] - 5:
                    x["blocked"] = v["msg"]
                    step(x, "asked")
        for sid in [k for k, x in sessions.items() if x.get("seeded") and k not in keep and not x["pending"]]:
            sessions.pop(sid)
        for active, cli, d in found:
            s = sessions.get(cli)
            if s is not None and not s.get("seeded"):
                continue                                         # it has sent hooks: those are the truth
            if s is None:
                s = sessions[cli] = {"id": cli, "slot": free_slot(), "phase": IDLE, "since": active,
                                     "pending": None, "prompt": "", "last_msg": "", "blocked": None,
                                     "host_id": d.get("sessionId", ""), "entrypoint": "claude-desktop",
                                     "cwd": d.get("cwd", ""), "seeded": True}
            s["last_seen"] = time.time()      # listed now: not stale
            s["active"] = active
            turn = d.get("lastTurnEdgeAt") or 0
            if s.get("turn") == turn and s.get("summary_for") == d.get("postTurnSummaryFor"):
                continue                       # the same turn as last time: its phase stands (seen stays seen)
            s["turn"], s["summary_for"] = turn, d.get("postTurnSummaryFor")
            v = turn_summary(d) or {"state": "done" if d.get("lastTurnReport") else "idle",
                                    "msg": (d.get("lastTurnReport") or "").replace(" \u23ce ", "\n")}
            s["last_msg"] = v["msg"][:2000]
            s["blocked"] = v["msg"] if v["state"] == "ask" else None
            # done and not looked at since: the app focused it last before the turn ended
            read = (d.get("lastFocusedAt") or 0) >= turn
            ph = ASKED if v["state"] == "ask" else IDLE if v["state"] == "idle" else DONE_READ if read else DONE_UNREAD
            set_phase(s, ph, turn / 1000 or active)


def free_slot():
    used = {s["slot"] for s in sessions.values()}
    return next((i for i in range(1, SLOTS + 1) if i not in used), None)


def touch(ev):
    """Find or create the session for a hook event (call with lock held)."""
    sid = ev.get("session_id") or "?"
    env = ev.get("_env") or {}
    s = sessions.get(sid)
    if s is None:
        s = sessions[sid] = {"id": sid, "slot": None, "phase": IDLE, "since": time.time(), "pending": None,
                             "prompt": "", "last_msg": "",
                             "host_id": env.get("CLAUDE_CODE_HOST_SESSION_ID", ""),
                             "entrypoint": env.get("CLAUDE_CODE_ENTRYPOINT", ""), "cwd": ev.get("cwd", ""),
                             "agent": ev.get("_agent") or "claude"}
    s["last_seen"] = s["active"] = time.time()
    s["seeded"] = False
    if s["slot"] is None:
        s["slot"] = free_slot()      # None when all SLOTS are taken: shown on the console only
    if ev.get("cwd"):
        s["cwd"] = ev["cwd"]
    return s


# ---------- session state machine (user, 12-28) ----------
# Every session is in exactly one phase. Events (hooks, the keypad, the desktop app's files, timeouts) move it only
# through TRANSITIONS; an event a phase has no entry for changes nothing. The keypad's order and colours come from
# the phase alone (RANK, VIEW). docs/session-states.md has the diagram.
IDLE, WORKING = "idle", "working"                       # nothing yet / interrupted; a turn running
WAIT_KEYPAD, WAIT_APP, ASKED = "wait_keypad", "wait_app", "asked"   # a request the keypad holds; one in the app's
#                                                        dialog (not held, handed back, a terminal); asked in words
ERROR, ERROR_SEEN = "error", "error_seen"
DONE_UNREAD, DONE_READ = "done_unread", "done_read"
ANY = "*"
TRANSITIONS = {
    "started":      {ANY: IDLE},                         # SessionStart
    "prompt":       {ANY: WORKING},                      # UserPromptSubmit
    "tool":         {ANY: WORKING},                      # Pre/PostToolUse, SubagentStart: it is running (a dialog
    #                                                      answered elsewhere ends here too)
    "request_held": {ANY: WAIT_KEYPAD},                  # a permission or question the keypad can answer
    "request_app":  {ANY: WAIT_APP},                     # one only the app can answer
    "dialog_shown": {IDLE: WAIT_APP, WORKING: WAIT_APP, DONE_UNREAD: WAIT_APP, DONE_READ: WAIT_APP},
    "handed_back":  {WAIT_KEYPAD: WAIT_APP},             # no key within the wait, or "answer it in the app"
    "answered":     {WAIT_KEYPAD: WORKING, WAIT_APP: WORKING},
    "reply":        {ANY: DONE_UNREAD},                  # Stop
    "went_quiet":   {WORKING: DONE_UNREAD},              # idle_prompt with no Stop seen
    "asked":        {IDLE: ASKED, DONE_UNREAD: ASKED, DONE_READ: ASKED},   # the app's summary: waits for you
    "failed":       {ANY: ERROR},                        # StopFailure
    "interrupted":  {ANY: IDLE},                         # Codex: the turn was stopped
    "seen":         {DONE_UNREAD: DONE_READ, ERROR: ERROR_SEEN},   # looked at on the keypad or in the app
}
# keypad order (user, 12-28): what waits for you first (oldest first), then errors, new results, read results,
# running, idle; inside those, the most recently active first
RANK = {WAIT_KEYPAD: 0, WAIT_APP: 1, ASKED: 1, ERROR: 2, DONE_UNREAD: 3, DONE_READ: 4, ERROR_SEEN: 4,
        WORKING: 5, IDLE: 6}
# what the keypad and the app are told: (state, unread); every waiting phase is "perm" (amber)
VIEW = {IDLE: ("idle", False), WORKING: ("work", False), WAIT_KEYPAD: ("perm", False), WAIT_APP: ("perm", False),
        ASKED: ("perm", False), ERROR: ("err", True), ERROR_SEEN: ("err", False), DONE_UNREAD: ("done", True),
        DONE_READ: ("done", False)}


def step(s, event):
    """Apply one event to a session (lock held). True when its phase changed."""
    t = TRANSITIONS[event]
    to = t.get(s["phase"], t.get(ANY))
    if to is None or to == s["phase"] and event not in ("reply", "failed", "request_held", "request_app"):
        return False
    if s["phase"] == ASKED and to != ASKED:
        s["blocked"] = None
    s["phase"], s["since"] = to, time.time()
    return True


def set_phase(s, ph, since=None):
    """A session's phase as read from the desktop app's files (one that has sent no hooks yet)."""
    if s["phase"] != ph:
        s["phase"], s["since"] = ph, since or time.time()


def priority(s):
    r = RANK[s["phase"]]
    return (r, s["since"] if r <= 1 else -s.get("active", 0), s["slot"])


def release(s, decision=None):
    p = s.get("pending")
    if p:
        p["decision"] = decision
        p["event"].set()
        s["pending"] = None


def controller_attached():
    now = time.time()
    return now - last_controller < ATTACH_S or bool(keypad["port"] and now - keypad["last_rx"] < KEYPAD_ALIVE_S)


def rule_text(sugg):
    """the "always allow" choice in words: the rules a permission suggestion adds"""
    rules = [r.get("toolName", "") + (f"({r['ruleContent']})" if r.get("ruleContent") else "")
             for r in sugg.get("rules") or []]
    rules = ", ".join(rules)
    return (L(f"以后 {rules} 不再问", f"Don't ask again for {rules}"))[:100]


def perm_prompt(ev):
    """A permission request's choices for the keypad (user, 2026-12-26: agents offer choices, not just yes / no):
    allow once, allow always (only when Claude Code suggests a rule to add: some requests, file edits among them,
    have none), deny. The keypad adds its own last choice, answering in Claude Code (deny and explain)."""
    sugg = next((x for x in ev.get("permission_suggestions") or []
                 if isinstance(x, dict) and x.get("type") == "addRules" and x.get("behavior") == "allow"), None)
    opts, acts = [[L("允许", "Allow"), L("只这一次", "Just this once")]], ["allow"]
    if sugg:
        opts.append([L("总是允许", "Always allow"), rule_text(sugg)])
        acts.append("always")
    opts.append([L("拒绝", "Deny"), ""])
    acts.append("deny")
    return {"k": "perm", "qs": [{"h": ev.get("tool_name", ""), "q": "", "m": 0, "o": opts}]}, acts, sugg


def ask_prompt(inp):
    """AskUserQuestion's questions (1-4, each with 2-4 options, some multi-select) for the keypad"""
    qs = []
    for q in (inp or {}).get("questions") or []:
        if isinstance(q, dict) and q.get("question") and q.get("options"):
            qs.append({"h": str(q.get("header", ""))[:24], "q": str(q["question"])[:300], "m": int(bool(q.get("multiSelect"))),
                       "o": [[str(o.get("label", ""))[:60], str(o.get("description", ""))[:160]]
                             for o in q["options"] if isinstance(o, dict)][:8]})
    return {"k": "ask", "qs": qs} if qs else None


def valid_pick(pick, prompt):
    """the keypad's answer: one list of option indexes per question, at least one each (one unless multi-select)"""
    qs = prompt["qs"]
    if not isinstance(pick, list) or len(pick) != len(qs):
        return False
    for got, q in zip(pick, qs):
        if not isinstance(got, list) or not got or (len(got) > 1 and not q["m"]):
            return False
        if any(not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(q["o"]) for i in got):
            return False
    return True


def answer_output(p):
    """the hook's reply for a request the keypad answered (None: Claude Code asks in its own dialog)"""
    d = p["decision"]
    if p.get("kind") == "ask":
        if not isinstance(d, dict):
            return None
        answers = {}
        for got, q in zip(d["pick"], p["q"]["qs"]):
            labels = [q["o"][i][0] for i in got]
            answers[q["q"]] = labels if q["m"] else labels[0]
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                       "updatedInput": dict(p["input"], answers=answers)}}
    if isinstance(d, dict):
        d = p["acts"][d["pick"][0][0]]
    if d in ("approve", "allow"):
        return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "allow"}}}
    if d == "always":
        return {"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                       "decision": {"behavior": "allow", "updatedPermissions": [p["sugg"]]}}}
    if d == "deny":
        return {"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                       "decision": {"behavior": "deny",
                                                    "message": "The user denied this on the agent keypad."}}}
    return None


def keypad_answers_choices():
    """a keypad that can answer an agent's question is attached: firmware 0.47 or later (it shows the choices).
    AGENTDECK_TEST_CHOICES=1 (tests/test_flow.py only) stands in for one."""
    if os.environ.get("AGENTDECK_TEST_CHOICES") == "1":
        return True
    try:
        fw = tuple(int(x) for x in str(keypad.get("fw") or "0").split("."))
    except ValueError:
        return False
    return bool(keypad["port"]) and time.time() - keypad["last_rx"] < KEYPAD_ALIVE_S and fw >= (0, 47)


def handle_event(ev):
    name = ev.get("hook_event_name", "")
    if ev.get("_agent") == "codex":      # Codex is new (12-27): log its events
        log("codex", name, (ev.get("session_id") or "?")[:8], ev.get("tool_name") or "")
    with lock:
        if name == "SessionEnd":
            s = sessions.pop(ev.get("session_id"), None)
            if s:
                release(s)
            return None
        s = touch(ev)
        if name == "PreToolUse" and ev.get("_ask"):
            # AskUserQuestion, from the hook's synchronous PreToolUse entry (agentdeck-hook --ask): the keypad can
            # answer it. Claude Code shows its own question only after this returns, so the keypad's "answer in
            # Claude Code" choice (and Esc) lets it go at once.
            release(s)
            inp = ev.get("tool_input") or {}
            q = ask_prompt(inp)
            ok_to_wait = bool(q) and keypad_answers_choices() and s["entrypoint"] == "claude-desktop" and s["slot"] is not None
            s["pending"] = {"rid": secrets.token_hex(4), "tool": "AskUserQuestion", "kind": "ask", "q": q, "input": inp,
                            "summary": "\n".join(x["q"] for x in (q or {}).get("qs", []))[:400],
                            "at": time.time(), "event": threading.Event(), "decision": None, "waiting": ok_to_wait}
            step(s, "request_held" if ok_to_wait else "request_app")
            p = s["pending"]
        elif name in ("UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "SubagentStart"):
            if name == "UserPromptSubmit" and not s["prompt"]:
                s["prompt"] = (ev.get("prompt") or "").strip().splitlines()[0][:40] if ev.get("prompt") else ""
            if name == "PreToolUse" and s["pending"]:
                pass                     # another tool while a request waits: still waiting
            else:
                release(s)               # the dialog was answered elsewhere: stop waiting
                step(s, "prompt" if name == "UserPromptSubmit" else "tool")
        elif name == "PermissionRequest" and s.get("agent") == "codex" and codex_reviewer(s["id"]) != "user":
            # Codex's auto-review answers this one, not the user: the session just keeps working (12-29)
            log("codex", "auto-review", s["id"][:8], ev.get("tool_name") or "")
            release(s)
            step(s, "tool")
            return None                  # nothing to hold: the hook prints nothing and Codex goes on
        elif name == "PermissionRequest":
            release(s)
            # a question or a plan has its own dialog (AskUserQuestion is answered through PreToolUse): not here
            own = ev.get("tool_name") in ("AskUserQuestion", "ExitPlanMode")
            codex = s.get("agent") == "codex"
            # a session with no slot (all SLOTS taken) is not on the keypad: never held for it (12-28 audit: it waited
            # the full wait for nothing)
            ok_to_wait = (controller_attached() and (s["entrypoint"] == "claude-desktop" or codex) and not own
                          and s["slot"] is not None)
            q, acts, sugg = perm_prompt(ev)
            s["pending"] = {"rid": secrets.token_hex(4), "tool": ev.get("tool_name", ""), "kind": "perm",
                            "q": None if own else q, "acts": acts, "sugg": sugg,
                            "summary": summarize(ev.get("tool_name"), ev.get("tool_input")),
                            "at": time.time(), "event": threading.Event(), "decision": None, "waiting": ok_to_wait,
                            "wait": CODEX_WAIT_S if codex else WAIT_S}
            step(s, "request_held" if ok_to_wait else "request_app")
            p = s["pending"]
        elif name == "Interrupt":        # Codex: the user stopped the turn
            release(s)
            step(s, "interrupted")
        elif name == "Notification":
            nt = ev.get("notification_type", "")
            if nt == "permission_prompt":
                step(s, "dialog_shown")
            elif nt == "idle_prompt":
                step(s, "went_quiet")
        elif name == "Stop":
            release(s)
            s["last_msg"] = (ev.get("last_assistant_message") or "")[:2000]
            step(s, "reply")
        elif name == "StopFailure":
            release(s)
            s["last_msg"] = (ev.get("last_assistant_message") or ev.get("error") or "")[:2000]
            step(s, "failed")
        elif name == "SessionStart":
            step(s, "started")
        if name != "PermissionRequest" and not (name == "PreToolUse" and ev.get("_ask")):
            return None
    if not p["waiting"]:
        return None
    p["event"].wait(p.get("wait", WAIT_S))
    with lock:
        mine = s.get("pending") is p
        if mine:
            s["pending"] = None
        out = answer_output(p)
        if mine:                         # still this request: answered on the keypad, or back to the app's dialog
            step(s, "answered" if out else "handed_back")
        return out


def handle_key(k):
    with lock:
        s = sessions.get(k.get("session"))
        if not s:
            return {"ok": False, "error": "no such session"}
        act = k.get("action")
        if act == "seen":
            step(s, "seen")
            return {"ok": True}
        p = s.get("pending")
        if act in ("approve", "deny"):
            if not p or p["rid"] != k.get("rid"):
                return {"ok": False, "error": "that request is no longer pending"}
            if not p["waiting"]:
                return {"ok": False, "error": "this request is not waiting for the keypad; answer it in Claude Code"}
            p["decision"] = act
            p["event"].set()
            return {"ok": True}
        if act in ("answer", "pass"):
            if not p or p["rid"] != k.get("rid"):
                return {"ok": False, "error": "that request is no longer pending"}
            if not p["waiting"]:
                return {"ok": False, "error": "this request is not waiting for the keypad; answer it in Claude Code"}
            if act == "answer":
                if not p.get("q") or not valid_pick(k.get("pick"), p["q"]):
                    return {"ok": False, "error": "not a valid answer"}
                p["decision"] = {"pick": k["pick"]}
            else:
                p["decision"] = "pass"
            p["event"].set()
            return {"ok": True}
    return {"ok": False, "error": "unknown action"}


def snapshot():
    seed_from_desktop()
    now = time.time()
    with lock:
        for sid in [k for k, s in sessions.items() if now - s["last_seen"] > STALE_S]:
            release(sessions.pop(sid))
        out = []
        for s in sessions.values():
            p = s["pending"]
            state, unread = VIEW[s["phase"]]
            out.append({"id": s["id"], "slot": s["slot"], "state": state, "phase": s["phase"], "since": s["since"],
                        "active": s.get("active", 0), "name": session_name(s), "agent": s.get("agent", "claude"),
                        "cwd": s["cwd"], "prompt": s["prompt"], "last_msg": s["last_msg"], "unread": unread,
                        "entrypoint": s["entrypoint"], "blocked": s.get("blocked"),
                        "pending": {k: p.get(k) for k in ("rid", "tool", "summary", "at", "waiting", "q")} if p else None})
    out.sort(key=lambda x: (x["slot"] is None, x["slot"] or 0))
    # "order": the session's place on the keypad (0 = key 1 of page 1), None off the keypad; the app's dots follow it
    for i, x in enumerate(sorted((x for x in out if x["slot"] is not None), key=priority)):
        x["order"] = i
    return {"now": now, "sessions": out, "keypad": {k: keypad.get(k) for k in ("port", "fw", "fonts", "since", "up", "heap", "vsys", "als", "mic", "amb", "mn", "mms", "mlv", "mus", "musx", "mdr")}}


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def keymap(nkeys=NKEYS):
    """the keymap for a keypad with nkeys keys (its hello says how many); keymap.json's keys only if they fit it"""
    base = dict(DEFAULT_KEYMAP, keys=DEFAULT_KEYS.get(nkeys, DEFAULT_KEYMAP["keys"]))
    try:
        user = json.loads((CONF / "keymap.json").read_text())
    except (OSError, ValueError):
        return base
    if len(user.get("keys") or []) != nkeys:
        user.pop("keys", None)
    return dict(base, **user)


# what a key can do (GET /keymap lists them for the Abra app): the keypad's own actions, or "key:<combo>", any USB key
# with up to 3 modifiers (firmware 0.59+): key:backspace, key:cmd+z, key:cmd+shift+4, key:f5, key:a
KEY_ACTIONS = ["slot1", "slot2", "slot3", "slot4", "slot5", "slot6", "slot7", "slot8", "approve", "deny", "next",
               "talk", "enter", "esc", "backspace", "seen", "none"]
KEY_NAMES = {"backspace", "tab", "return", "enter", "esc", "escape", "space", "delete", "insert", "up", "down", "left",
             "right", "home", "end", "pageup", "pagedown"} | {f"f{n}" for n in range(1, 21)}
KEY_MODS = {"cmd", "command", "gui", "ctrl", "control", "alt", "opt", "option", "shift", "rctrl"}


def valid_action(a):
    """an action the keypad knows, or a "key:<combo>" it can send (the firmware's parseCustom, in Python)"""
    if a in KEY_ACTIONS:
        return True
    if not isinstance(a, str) or not a.startswith("key:") or len(a) > 40:
        return False
    rest, mods = a[4:], []
    while "+" in rest[1:]:
        i = rest.index("+", 1)
        mods.append(rest[:i].lower())
        rest = rest[i + 1:]
    key = rest.lower()
    return (len(mods) <= 3 and all(m in KEY_MODS for m in mods)
            and ((len(key) == 1 and 32 < ord(key) < 127) or key in KEY_NAMES))


def set_keymap(change):
    """POST /keymap {"keys": [one action per key, matrix order]}: saved in keymap.json, sent to the keypad at once"""
    nkeys = keypad.get("nkeys") or NKEYS
    keys = change.get("keys")
    if not isinstance(keys, list) or len(keys) != nkeys:
        raise ValueError(f"keys: {nkeys} actions (the attached keypad has {nkeys} keys)")
    bad = [a for a in keys if not valid_action(a)]
    if bad:
        raise ValueError(f"unknown action {bad[0]!r}")
    try:
        user = json.loads((CONF / "keymap.json").read_text())
    except (OSError, ValueError):
        user = {}
    if change.get("reset"):
        user.pop("keys", None)
    else:
        user["keys"] = keys
    tmp = CONF / "keymap.json.tmp"
    tmp.write_text(json.dumps(user, indent=1, ensure_ascii=False))
    tmp.replace(CONF / "keymap.json")
    km = keymap(nkeys)
    with lock:
        outbox.append(dict(km, t="keymap"))
    return dict(km, nkeys=nkeys, actions=KEY_ACTIONS)


def keypad_look(nkeys):
    """look() for a keypad with nkeys keys: the per-key trim only fits the keypad it was set on"""
    lk = look()
    lk["lang"] = ui_lang()               # the keypad gets "zh" or "en", never "system"
    if nkeys != NKEYS:
        lk["led"].pop("trim", None)
    return lk


def _byte(v):
    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 255:
        raise ValueError(f"not 0..255: {v!r}")
    return v


def _rgb(v):
    if not isinstance(v, list) or len(v) != 3:
        raise ValueError(f"not [r, g, b]: {v!r}")
    return [_byte(x) for x in v]


def merge_look(base, change):
    """base with what change names replaced; ValueError for a name or value that does not fit DEFAULT_LOOK"""
    out = json.loads(json.dumps(base))
    if "lang" in change:
        if change["lang"] not in LANGS:
            raise ValueError("lang: system, zh or en")
        out["lang"] = change["lang"]
    if "idle" in change:
        v = change["idle"]
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 240:
            raise ValueError("idle: minutes, 0..240")
        out["idle"] = v
    for part in ("led", "scr"):
        for k, v in (change.get(part) or {}).items():
            if k not in DEFAULT_LOOK[part]:
                raise ValueError(f"unknown {part}.{k}")
            if k == "lv":
                if not isinstance(v, list) or len(v) != 3:
                    raise ValueError("lv: [selected, others, keys]")
                out[part][k] = [_byte(x) for x in v]
            elif k == "keys":
                if not isinstance(v, list) or len(v) > 32:
                    raise ValueError("keys: up to 32 entries, [r, g, b] or null")
                out[part][k] = [None if x is None else _rgb(x) for x in v]
            elif k == "trim":
                if not isinstance(v, list) or len(v) != NKEYS:
                    raise ValueError(f"trim: {NKEYS} [r, g, b]")
                out[part][k] = [_rgb(x) for x in v]
            else:
                out[part][k] = _rgb(v)
    return out


def look():
    try:
        return merge_look(DEFAULT_LOOK, json.loads((CONF / "look.json").read_text()))
    except (OSError, ValueError) as e:
        if not isinstance(e, FileNotFoundError):
            log("look.json ignored:", e)
        return json.loads(json.dumps(DEFAULT_LOOK))


def set_look(change):
    if change.get("reset"):              # colours back to the defaults; the language is not a colour: kept
        new = json.loads(json.dumps(DEFAULT_LOOK))
        new["lang"] = look().get("lang", "system")
    else:
        new = merge_look(look(), change)
    tmp = CONF / "look.json.tmp"
    tmp.write_text(json.dumps(new, indent=1))
    tmp.replace(CONF / "look.json")
    with lock:
        outbox.append(dict(new, lang=ui_lang() if new.get("lang") not in ("zh", "en") else new["lang"], t="cfg"))
    return new


def keypad_state():
    """What the keypad shows: up to SLOTS sessions in priority order (key k = the k-th), short fields (the keypad
    parses this on a small heap). "n" is the session's slot, its id on the keypad."""
    out = []
    shown = sorted((x for x in snapshot()["sessions"] if x["slot"] is not None), key=priority)   # by phase
    # the keypad scrolls long text, but its serial line buffer is 24 KB and its heap small: the sessions share
    # TEXT_BUDGET characters (a Chinese one is 3 bytes), each getting between 160 and 900
    each = max(160, min(900, TEXT_BUDGET // max(1, len(shown))))
    plen = 160
    while True:
        out = []
        for s in shown:
            p = s["pending"] or {}
            out.append({"n": s["slot"], "st": s["state"], "name": s["name"][:28], "u": int(s["unread"]),
                        "rid": p.get("rid", ""), "w": int(bool(p.get("waiting"))), "tool": p.get("tool", ""),
                        "sum": p.get("summary", "")[:each], "msg": (s.get("blocked") or s["last_msg"])[:each],
                        "p": s["prompt"][:plen]})
            if p.get("waiting") and p.get("q"):
                out[-1]["q"] = p["q"]           # the choices: the keypad shows them on keys 1-4
        st = {"t": "state", "s": out}
        # 16 sessions of Chinese text can pass the keypad's 24 KB line buffer: shorten until the line fits in 20 KB
        if each <= 60 or len(json.dumps(st, ensure_ascii=False, separators=(",", ":")).encode()) <= LINE_MAX:
            return st
        each, plen = each * 3 // 4, max(40, plen * 3 // 4)


class Serial:
    def __init__(self, path):
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        self.buf = b""
        try:
            tty.setraw(self.fd)
            a = termios.tcgetattr(self.fd)
            a[2] |= termios.CLOCAL | termios.CREAD
            a[4] = a[5] = termios.B115200          # never 1200: that baud rate puts the Nano into its bootloader
            termios.tcsetattr(self.fd, termios.TCSANOW, a)
        except termios.error:
            os.close(self.fd)
            raise OSError("not a serial port")

    def read(self, wait):
        """JSON objects from the lines that arrive within `wait` seconds (bad lines are dropped)."""
        if select.select([self.fd], [], [], wait)[0]:
            data = os.read(self.fd, 4096)
            if not data:
                raise OSError("port closed")
            self.buf = (self.buf + data)[-65536:]
        out = []
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            try:
                m = json.loads(line)
                if isinstance(m, dict):
                    out.append(m)
            except ValueError:
                pass
        return out

    def send(self, obj):
        data = (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        while data:
            if not select.select([], [self.fd], [], 1.0)[1]:
                raise OSError("write timeout")
            data = data[os.write(self.fd, data):]

    def close(self):
        os.close(self.fd)


def open_in_app(s):
    """show this session in its desktop app: Claude's by its claude:// link, Codex's thread by codex://threads/<id>
    (the Codex app's own link, 12-27). False when there is none to show."""
    if s.get("agent") == "codex":
        url = f"codex://threads/{s['id']}"
    elif (s.get("host_id") or "").startswith("local_"):
        url = f"claude://claude.ai/epitaxy/{s['host_id']}"
    else:
        return False
    s["opened_by_keypad"] = time.time()      # the app's focus that follows is ours, not the user reading it there
    subprocess.Popen(["/usr/bin/open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def keypad_act(m):
    a, slot, rid = m.get("a"), m.get("slot"), m.get("rid", "")
    with lock:
        s = next((x for x in sessions.values() if x["slot"] == slot), None)
        p = s and s.get("pending")
        too_soon = bool(p and time.time() - p["at"] < MIN_SHOWN_S)
    if not s:
        return {"ok": False, "error": "empty slot"}
    if a in ("approve", "deny", "answer"):
        if too_soon:
            return {"ok": False, "error": "too soon: look at the request first"}
        return handle_key({"action": a, "session": s["id"], "rid": rid, "pick": m.get("pick")})
    if a == "pass":                  # answer it in Claude Code: let its dialog show, and open the session there
        res = handle_key({"action": "pass", "session": s["id"], "rid": rid})
        if res.get("ok"):
            open_in_app(s)
        return res
    if a == "seen":
        return handle_key({"action": "seen", "session": s["id"]})
    if a == "focus":                 # the keypad picked this session by hand: show it in the desktop app too
        return {"ok": True} if open_in_app(s) else {"ok": False, "error": "not a desktop session"}
    return {"ok": False, "error": f"{a}: not implemented yet"}


def serve_keypad(path):
    """Talk to one keypad until it goes quiet or the port goes away. False if `path` is not a keypad."""
    port = Serial(path)
    try:
        deadline, hello = time.time() + 3, None
        while time.time() < deadline and not hello:
            hello = next((m for m in port.read(0.2) if m.get("t") == "hello" and m.get("app") == "agentkeypad"), None)
        if not hello:
            return False
        keypad.update(port=path, fw=hello.get("fw"), fonts=hello.get("fonts"), since=time.time(), last_rx=time.time())
        nkeys = hello.get("keys") if isinstance(hello.get("keys"), int) else NKEYS
        keypad["nkeys"] = nkeys
        if hello.get("boot"):
            log("keypad rebooted by its", hello.get("boot"), "- loop step when it stopped:", hello.get("crumb"),
                "(1 serial in, 2 hello/hb, 3 keys, 4 LEDs, 5 touch, 6 screen); last local op:",
                {1: "key", 2: "knob", 3: "press", 4: "hold", 5: "tap", 6: "swipe", 7: "talk", 8: "enter", 9: "scroll"}.get(hello.get("op"), hello.get("op")),
                hello.get("opv"), "at", hello.get("opago"), "ms after boot")
        log("keypad connected", path, "fw", hello.get("fw"), "keys", nkeys, *(["fonts", hello["fonts"]] if hello.get("fonts") else []))
        port.send(dict(keymap(nkeys), t="keymap"))
        port.send(dict(keypad_look(nkeys), t="cfg"))
        with lock:
            outbox.clear()
        last_rx, last_tx, last_line = time.time(), 0.0, None
        while True:
            msgs = port.read(0.15)
            now = time.time()
            if msgs:
                last_rx = keypad["last_rx"] = now
            if now - last_rx > KEYPAD_ALIVE_S:
                log("keypad went quiet")
                return True
            for m in msgs:
                if m.get("t") == "hb" and "vs" in m and m.get("up", 99) >= 30:   # not while it starts up
                    # VSYS (USB 5 V less a diode): a sag means something draws more current than it should
                    vs = m["vs"]
                    keypad["vsys"] = vs
                    keypad["vsys_min"] = min(keypad.get("vsys_min") or vs, vs)
                    if vs < VSYS_LOW_MV and now - keypad.get("vsys_warned", 0) > 60:
                        keypad["vsys_warned"] = now
                        log(f"keypad VSYS low: {vs / 1000:.2f} V (under {VSYS_LOW_MV / 1000:.1f} V: check the wiring "
                            "for a short, feel for anything warm)")
                if m.get("t") == "hb" and "als" in m:       # v2: the light sensor (0..4095) and the mic switch
                    keypad["als"], keypad["mic"], keypad["amb"] = m.get("als"), m.get("mic"), m.get("amb")
                    keypad["mn"], keypad["mms"], keypad["mlv"] = m.get("mn"), m.get("mms"), m.get("mlv")   # USB mic: samples over ms, RMS
                    keypad["mus"], keypad["musx"], keypad["mdr"] = m.get("mus"), m.get("musx"), m.get("mdr")   # its cost (us), drops
                if m.get("t") == "hb" and "heap" in m:
                    keypad["heap"], keypad["up"] = m.get("heap"), m.get("up")
                    if m.get("up", 0) // 600 != keypad.get("heap_logged", -1):
                        keypad["heap_logged"] = m.get("up", 0) // 600
                        vs = keypad.get("vsys")
                        log("keypad up", m.get("up"), "s, free heap", m.get("heap"),
                            *(["VSYS", f"{vs / 1000:.2f} V, lowest", f"{keypad['vsys_min'] / 1000:.2f} V"] if vs else []))
                        keypad["vsys_min"] = None
                if m.get("t") == "hb" and m.get("lmax", 0) >= 200:
                    log("keypad slow loop", m.get("lmax"), "ms")
                if m.get("t") == "op" or (m.get("t") == "key" and m.get("down")):
                    log("keypad op", m.get("k", "key"), m.get("v", m.get("i")))
                if m.get("t") == "act":
                    res = keypad_act(m)
                    log("keypad", m.get("a"), "slot", m.get("slot"), "->", res)
                    port.send(dict(res, t="ack", a=m.get("a"), slot=m.get("slot")))
                elif m.get("t") == "hello":
                    port.send(dict(keymap(nkeys), t="keymap"))
                    port.send(dict(keypad_look(nkeys), t="cfg"))
                    last_line = None
            with lock:
                pending, outbox[:] = list(outbox), []
            for m in pending:
                port.send(m)
            st = keypad_state()
            line = json.dumps(st, sort_keys=True)
            if line != last_line:
                port.send(st)
                last_line, last_tx = line, now
            elif now - last_tx >= 1.0:
                port.send({"t": "hb"})
                last_tx = now
    finally:
        port.close()
        if keypad["port"] == path:
            keypad.update(port=None, fw=None, since=None, vsys=None, vsys_min=None)


def keypad_loop():
    skip = {}                       # port -> time before which it is not tried again
    known = set()                   # ports that have been a keypad: a silent one (rebooting) is retried soon
    while True:
        for path in sorted(glob.glob(SERIAL_GLOB)):
            if skip.get(path, 0) > time.time():
                continue
            try:
                if serve_keypad(path):
                    known.add(path)
                else:
                    skip[path] = time.time() + (2 if path in known else 60)
            except OSError as e:
                if keypad["port"] is None:
                    skip[path] = time.time() + 5
                log("keypad port", path, e)
        time.sleep(1)


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, code, obj):
        body = b"" if obj is None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authed(self):
        if secrets.compare_digest(self.headers.get("X-Agentdeck-Token", ""), TOKEN):
            return True
        self.reply(403, {"error": "bad token"})
        return False

    def body(self):
        n = int(self.headers.get("Content-Length", "0") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        global last_controller
        if not self.authed():
            return
        if self.path.startswith("/state"):
            if self.headers.get("X-Agentdeck-Controller") == "1":
                last_controller = time.time()
            self.reply(200, snapshot())
        elif self.path.startswith("/look"):
            self.reply(200, look())
        elif self.path.startswith("/keymap"):
            nk = keypad.get("nkeys") or NKEYS
            self.reply(200, dict(keymap(nk), nkeys=nk, actions=KEY_ACTIONS, connected=bool(keypad["port"])))
        else:
            self.reply(404, {"error": "not found"})

    def do_POST(self):
        if not self.authed():
            return
        try:
            data = self.body()
        except ValueError:
            return self.reply(400, {"error": "bad json"})
        if self.path.startswith("/event"):
            self.reply(200, handle_event(data))
        elif self.path.startswith("/key") and not self.path.startswith("/keymap"):
            self.reply(200, handle_key(data))
        elif self.path.startswith("/keymap"):
            try:
                self.reply(200, set_keymap(data))
            except ValueError as e:
                self.reply(400, {"error": str(e)})
        elif self.path.startswith("/look"):
            try:
                self.reply(200, set_look(data))
            except ValueError as e:
                self.reply(400, {"error": str(e)})
        elif self.path.startswith("/fill"):
            # screen fit check: the whole screen one colour for ms (the lit area's edges against the deck's window)
            rgb = [int(min(max(v, 0), 255)) for v in (data.get("rgb") or [255, 255, 255])[:3]]
            with lock:
                outbox.append({"t": "fill", "rgb": rgb, "ms": int(min(max(data.get("ms", 60000), 500), 600000))})
            self.reply(200, {"ok": True, "keypad": bool(keypad["port"])})
        elif self.path.startswith("/demo"):
            what = data.get("what", "")
            if what not in DEFAULT_LOOK["led"] or what in ("lv", "trim"):
                return self.reply(400, {"error": f"unknown colour {what!r}"})
            with lock:
                outbox.append({"t": "demo", "what": what, "ms": int(min(max(data.get("ms", 5000), 500), 30000))})
            self.reply(200, {"ok": True, "keypad": bool(keypad["port"])})
        else:
            self.reply(404, {"error": "not found"})


if __name__ == "__main__":
    if sys.argv[1:] != ["serve"]:
        sys.exit(__doc__)
    TOKEN = token()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    threading.Thread(target=keypad_loop, daemon=True).start()
    print(f"agentdeck on 127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()
