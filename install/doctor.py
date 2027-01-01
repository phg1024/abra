#!/usr/bin/env python3
"""Checks an Abra setup on this Mac, step by step, and says how to fix whatever is missing.

    python3 install/doctor.py           one line per check
    python3 install/doctor.py --json    the same as JSON (for an AI agent following docs/SETUP.md)

Read-only: it changes nothing. Exit code 0 when every required check passes, 1 otherwise. Checks that only matter
for an optional part (Codex, flashing firmware) are reported but never fail the run unless that part is in use.
Standard library only. Abra.app is the service (12-29: it was a Python launchd agent until then): it answers the
hooks on 127.0.0.1:47823 and ships the hook command, Abra.app/Contents/MacOS/agentdeck-hook.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOME = Path.home()
CONF = Path(os.environ.get("AGENTDECK_DIR", HOME / ".config" / "agentdeck"))
PORT = int(os.environ.get("AGENTDECK_PORT", "47823"))
APP = HOME / "Applications" / "Abra.app"
HOOK = APP / "Contents" / "MacOS" / "agentdeck-hook"
OLD = [HOME / ".local" / "share" / "agentdeck", HOME / ".local" / "bin" / "agentdeck-hook"]   # the Python service's files

results = []


def check(cid, ok, what, fix="", required=True, detail=""):
    """ok: True pass, False fail, None skipped (not applicable)"""
    results.append({"id": cid, "ok": ok, "required": required, "what": what, "detail": detail, "fix": fix})
    return ok


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def state():
    try:
        tok = (CONF / "token").read_text().strip()
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/state", headers={"X-Agentdeck-Token": tok})
        with urllib.request.urlopen(req, timeout=3) as r:
            return json.load(r)
    except Exception:
        return None


def hook_cmds(path):
    try:
        cfg = json.loads(path.read_text())
    except Exception:
        return None
    out = {}
    for ev, entries in cfg.get("hooks", {}).items():
        for e in entries:
            for h in e.get("hooks", []):
                if "agentdeck-hook" in h.get("command", ""):
                    out.setdefault(ev, []).append(h["command"])
    return out


def app_source_hash():
    """the same hash app/build.sh writes into the app's Info.plist"""
    pkg = REPO / "app" / "Abra"
    files = sorted([pkg / "Package.swift"] + [p for p in (pkg / "Sources").rglob("*") if p.is_file()],
                   key=lambda p: str(p.relative_to(pkg)).encode())
    return hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()[:16]


def firmware_version():
    m = re.search(r'static const char \*FW = "([0-9.]+)"', (REPO / "firmware/agentkeypad/agentkeypad.ino").read_text())
    return m.group(1) if m else None


def vtuple(v):
    return tuple(int(x) for x in str(v).split(".") if x.isdigit())


def main():
    # 1. the Mac
    mac = run("sw_vers", "-productVersion").strip()
    check("macos", bool(mac) and vtuple(mac) >= (14,), f"macOS 14 or later (found {mac or 'not macOS'})",
          "Abra needs macOS 14 (Sonoma) or later.")
    check("swift", bool(shutil.which("swift")), "Swift toolchain (builds Abra)",
          "Install Xcode 16 or later, or its Command Line Tools: xcode-select --install", required=not APP.exists())

    # 2. the app: it is the background service, and it ships the hook command
    check("app", APP.exists() and os.access(HOOK, os.X_OK), "Abra.app in ~/Applications, with its hook command",
          "sh install/install.sh   (builds the app and opens it; needs Swift 6: Xcode 16 or its Command Line Tools)")
    built = run("/usr/libexec/PlistBuddy", "-c", "Print :AbraSourceHash", str(APP / "Contents/Info.plist")).strip() if APP.exists() else ""
    check("app-current", (built == app_source_hash()) if APP.exists() else None,
          "installed app matches this checkout", "sh app/build.sh   (restarts a running Abra on the new build)")
    agents = re.findall(r"\S*agentdeck\S*", run("launchctl", "list"))
    leftovers = [str(p) for p in OLD if p.exists()]
    check("old-service", not agents and not leftovers, "no old agentdeck launchd service (Abra.app is the service now)",
          "sh install/install.sh   (stops and removes it)",
          detail=", ".join(agents + leftovers) if agents or leftovers else "")
    running = bool(run("pgrep", "-x", "Abra").strip())
    check("app-running", running if APP.exists() else None, "Abra running (menu bar icon)", "open ~/Applications/Abra.app")
    st = state()
    check("service-answers", st is not None, f"Abra answers the hooks on 127.0.0.1:{PORT}",
          "open ~/Applications/Abra.app, then look at ~/Library/Logs/agentdeck.log (another program on the port?)")

    # 3. agent hooks
    claude_dir = (HOME / ".claude").exists() or shutil.which("claude")
    ch = hook_cmds(HOME / ".claude" / "settings.json") or {}
    need = {"PermissionRequest", "PreToolUse", "Stop", "SessionStart", "UserPromptSubmit", "Notification"}
    ask = any("--ask" in c for c in ch.get("PreToolUse", []))
    stale = sorted({c.split(" ")[0] for cs in ch.values() for c in cs if c.split(" ")[0] != str(HOOK)})
    ok = need <= set(ch) and ask and not stale
    check("claude-hooks", ok if claude_dir else None,
          "Claude Code hooks in ~/.claude/settings.json run Abra's hook" + ("" if claude_dir else " (Claude Code not found)"),
          "python3 install/install_hooks.py", required=bool(claude_dir),
          detail="; ".join(x for x in ("missing: " + ", ".join(sorted(need - set(ch)) + ([] if ask else ["PreToolUse --ask"]))
                                       if not (need <= set(ch) and ask) else "",
                                       "not Abra's hook: " + ", ".join(stale) if stale else "") if x)
          if claude_dir and not ok else "")
    codex = shutil.which("codex") or (HOME / ".codex").exists() or Path("/Applications/Codex.app").exists()
    xh = hook_cmds(HOME / ".codex" / "hooks.json") or {}
    xstale = sorted({c.split(" ")[0] for cs in xh.values() for c in cs if c.split(" ")[0] != str(HOOK)})
    check("codex-hooks", ("PermissionRequest" in xh and "Stop" in xh and not xstale) if codex else None,
          "Codex hooks in ~/.codex/hooks.json" + ("" if codex else " (Codex not found)"),
          "python3 install/install_hooks.py --codex, then the user trusts them once: /hooks in the Codex CLI, "
          "or Settings > Hooks in the Codex app", required=False,
          detail="not Abra's hook: " + ", ".join(xstale) if codex and xstale else "")

    # 4. the keypad
    kp = (st or {}).get("keypad") or {}
    connected = bool(kp.get("port"))
    boot_drive = Path("/Volumes/RP2350").exists()
    fix = ("The keypad has no firmware yet (RP2350 drive is mounted): flash it, see SETUP step 4."
           if boot_drive else "Plug the keypad in with a USB-C data cable. If the screen stays dark, flash it (SETUP step 4).")
    # which board it is, from its hello (firmware 0.73+): v2, or v2.1 = v2 with the screen's touch rewired. Each has
    # its own firmware target, and the wrong one leaves the screen dark (v2.1 on a v2) or the touch dead (v2 on a v2.1).
    # An older firmware does not say: then it is a v2 build.
    hw = kp.get("hw") or ("v2" if connected else "")
    target = hw if hw in ("v2", "v2.1") else "v2"
    check("keypad", connected if st else None, "keypad connected to Abra" + (f" (board {hw})" if hw else ""), fix)
    want = firmware_version()
    have = kp.get("fw")
    check("firmware", (vtuple(have) >= vtuple(want)) if connected and want else None,
          f"keypad firmware up to date (keypad {have or '?'}, this checkout {want or '?'})",
          f"Flash it: SETUP step 4 (sh firmware/build.sh {target} flash, with Abra quit)")
    fonts = kp.get("fonts")      # firmware 0.69+: the fonts live in their own part of the flash
    check("fonts", (fonts == "ok") if connected and fonts else None,
          f"keypad fonts match this checkout ({fonts or '?'})",
          f"Flash the fonts: sh firmware/build.sh {target} fonts (about 2 minutes, with Abra quit)")
    mic = "Abra Mic" in run("system_profiler", "SPAudioDataType") if connected else None
    check("mic", mic, "\"Abra Mic\" shows up as a microphone", "Unplug and replug the keypad; check its firmware.",
          required=False)

    # 5. tools to build the firmware (only needed to flash)
    cli = shutil.which("arduino-cli")
    core = cli and "rp2040:rp2040" in run(cli, "core", "list")
    libs = run(cli, "lib", "list") if cli else ""
    missing = [l for l in ("FastLED", "LovyanGFX", "ArduinoJson") if l not in libs]
    flash_needed = not connected or (want and have and vtuple(have) < vtuple(want))
    check("firmware-tools", bool(cli and core and not missing), "arduino-cli with the rp2040 core and libraries"
          + ("" if flash_needed else " (only needed to flash)"),
          "SETUP step 4a" + (f"; missing: {', '.join(missing)}" if cli and missing else ""),
          required=bool(flash_needed and not connected and boot_drive))

    if "--json" in sys.argv:
        print(json.dumps(results, indent=2))
    else:
        mark = {True: "✓", False: "✗", None: "–"}
        for r in results:
            line = f"{mark[r['ok']]} {r['what']}"
            if r["ok"] is False:
                line += ("" if r["required"] else "  (optional)") + f"\n    fix: {r['fix']}"
                if r["detail"]:
                    line += f"\n    {r['detail']}"
            print(line)
    failed = [r for r in results if r["ok"] is False and r["required"]]
    if "--json" not in sys.argv:
        print("\nAll required checks pass." if not failed else f"\n{len(failed)} required check(s) failed.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
