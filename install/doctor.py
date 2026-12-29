#!/usr/bin/env python3
"""Checks an Abra setup on this Mac, step by step, and says how to fix whatever is missing.

    python3 install/doctor.py           one line per check
    python3 install/doctor.py --json    the same as JSON (for an AI agent following docs/SETUP.md)

Read-only: it changes nothing. Exit code 0 when every required check passes, 1 otherwise. Checks that only matter
for an optional part (Codex, flashing firmware) are reported but never fail the run unless that part is in use.
Standard library only.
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
SHARE = HOME / ".local" / "share" / "agentdeck"
HOOK = HOME / ".local" / "bin" / "agentdeck-hook"
CONF = Path(os.environ.get("AGENTDECK_DIR", HOME / ".config" / "agentdeck"))
PORT = int(os.environ.get("AGENTDECK_PORT", "47823"))
APP = HOME / "Applications" / "Abra.app"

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


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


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


def launchd_label():
    m = re.search(r"^LABEL=(\S+)", (REPO / "install/install.sh").read_text(), re.M)
    return m.group(1) if m else "agentdeck"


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
    check("python", Path("/usr/bin/python3").exists(), "/usr/bin/python3 (runs the background service)",
          "Install the Command Line Tools: xcode-select --install")

    # 2. the background service (daemon) and the hook script
    installed = (SHARE / "agentdeck.py").exists() and os.access(HOOK, os.X_OK)
    check("service-files", installed, "background service and hook script installed",
          "sh install/install.sh")
    fresh = sha(SHARE / "agentdeck.py") == sha(REPO / "daemon/agentdeck.py") and sha(HOOK) == sha(REPO / "daemon/agentdeck-hook")
    check("service-current", fresh if installed else None, "installed service matches this checkout",
          "sh install/install.sh   (copies the current version and restarts it)")
    label = launchd_label()
    agents = re.findall(r"\S*agentdeck\S*", run("launchctl", "list"))
    check("service-loaded", label in agents, f"background service loaded in launchd ({label})", "sh install/install.sh",
          detail=f"other agentdeck services running: {', '.join(a for a in agents if a != label)} - stop them "
                 "(launchctl bootout gui/$(id -u)/<label>) so only one uses the port" if any(a != label for a in agents) else "")
    st = state()
    check("service-answers", st is not None, f"background service answers on 127.0.0.1:{PORT}",
          "sh install/install.sh, then look at ~/Library/Logs/agentdeck.log")

    # 3. agent hooks
    claude_dir = (HOME / ".claude").exists() or shutil.which("claude")
    ch = hook_cmds(HOME / ".claude" / "settings.json") or {}
    need = {"PermissionRequest", "PreToolUse", "Stop", "SessionStart", "UserPromptSubmit", "Notification"}
    ask = any("--ask" in c for c in ch.get("PreToolUse", []))
    check("claude-hooks", (need <= set(ch) and ask) if claude_dir else None,
          "Claude Code hooks in ~/.claude/settings.json" + ("" if claude_dir else " (Claude Code not found)"),
          "python3 install/install_hooks.py", required=bool(claude_dir),
          detail="missing: " + ", ".join(sorted(need - set(ch)) + ([] if ask else ["PreToolUse --ask"]))
          if claude_dir and not (need <= set(ch) and ask) else "")
    codex = shutil.which("codex") or (HOME / ".codex").exists() or Path("/Applications/Codex.app").exists()
    xh = hook_cmds(HOME / ".codex" / "hooks.json") or {}
    check("codex-hooks", ("PermissionRequest" in xh and "Stop" in xh) if codex else None,
          "Codex hooks in ~/.codex/hooks.json" + ("" if codex else " (Codex not found)"),
          "python3 install/install_hooks.py --codex, then the user trusts them once: /hooks in the Codex CLI, "
          "or Settings > Hooks in the Codex app", required=False)

    # 4. the keypad
    kp = (st or {}).get("keypad") or {}
    connected = bool(kp.get("port"))
    boot_drive = Path("/Volumes/RP2350").exists()
    fix = ("The keypad has no firmware yet (RP2350 drive is mounted): flash it, see SETUP step 4."
           if boot_drive else "Plug the keypad in with a USB-C data cable. If the screen stays dark, flash it (SETUP step 4).")
    check("keypad", connected if st else None, "keypad connected to the service", fix)
    want = firmware_version()
    have = kp.get("fw")
    check("firmware", (vtuple(have) >= vtuple(want)) if connected and want else None,
          f"keypad firmware up to date (keypad {have or '?'}, this checkout {want or '?'})",
          "Flash it: SETUP step 4 (sh firmware/build.sh v2 flash, with the service stopped)")
    fonts = kp.get("fonts")      # firmware 0.69+: the fonts live in their own part of the flash
    check("fonts", (fonts == "ok") if connected and fonts else None,
          f"keypad fonts match this checkout ({fonts or '?'})",
          "Flash the fonts: sh firmware/build.sh v2 fonts (about 2 minutes, with the service stopped)")
    mic = "Abra Mic" in run("system_profiler", "SPAudioDataType") if connected else None
    check("mic", mic, "\"Abra Mic\" shows up as a microphone", "Unplug and replug the keypad; check its firmware.",
          required=False)

    # 5. the app
    check("app", APP.exists(), "Abra.app in ~/Applications", "sh app/build.sh   (needs Swift 6: Xcode 16 or its Command Line Tools)")
    built = run("/usr/libexec/PlistBuddy", "-c", "Print :AbraSourceHash", str(APP / "Contents/Info.plist")).strip() if APP.exists() else ""
    check("app-current", (built == app_source_hash()) if APP.exists() else None,
          "installed app matches this checkout", "sh app/build.sh, then quit and reopen Abra")
    running = bool(run("pgrep", "-x", "Abra").strip())
    check("app-running", running if APP.exists() else None, "Abra app running (menu bar icon)",
          "open ~/Applications/Abra.app", required=False)

    # 6. tools to build the firmware (only needed to flash)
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
