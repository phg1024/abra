#!/usr/bin/env python3
"""Add (or with --remove, take out) the agentdeck hooks in ~/.claude/settings.json, or with --codex in
~/.codex/hooks.json (Codex then lists them as new: trust them once with /hooks in the CLI, or Settings > Hooks in the
Codex app; again after any change to them).

The hook command is the one Abra ships: ~/Applications/Abra.app/Contents/MacOS/agentdeck-hook (sh app/build.sh, or
sh install/install.sh, puts it there). Backs the file up as settings.json.bak-YYYYMMDD first (kept if it already
exists). Only touches hook entries whose command is an agentdeck-hook (also the old ~/.local/bin/agentdeck-hook, which
it replaces); everything else in the file stays as it is. --dry-run prints the result instead.
"""
import json
import shutil
import sys
import time
from pathlib import Path

SETTINGS = Path.home() / ".claude" / "settings.json"
HOOK = str(Path.home() / "Applications" / "Abra.app" / "Contents" / "MacOS" / "agentdeck-hook")
ASYNC_EVENTS = ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
                "Notification", "Stop", "StopFailure", "SessionEnd"]
CODEX_HOOKS = Path.home() / ".codex" / "hooks.json"
CODEX_ASYNC = ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop", "Interrupt", "SessionEnd"]


def ours(entry):
    return any(h.get("command", "").split(" ")[0].endswith("agentdeck-hook") for h in entry.get("hooks", []))


def main():
    remove, dry, codex = "--remove" in sys.argv, "--dry-run" in sys.argv, "--codex" in sys.argv
    target = CODEX_HOOKS if codex else SETTINGS
    if remove and not target.exists():   # nothing installed there (e.g. no Codex on this Mac): nothing to do
        print("no", target, "- nothing to remove")
        return
    if not remove and not Path(HOOK).exists():
        print("note:", HOOK, "is not there yet: build the app (sh app/build.sh) before the agents run their hooks")
    cfg = json.loads(target.read_text()) if target.exists() else {}
    hooks = cfg.setdefault("hooks", {})
    for ev in list(hooks):
        hooks[ev] = [e for e in hooks[ev] if not ours(e)]
        if not hooks[ev]:
            del hooks[ev]
    if not remove and codex:
        cmd = HOOK + " --agent codex"
        for ev in CODEX_ASYNC:
            hooks.setdefault(ev, []).append({"hooks": [{"type": "command", "command": cmd, "async": True}]})
        # Abra waits CODEX_WAIT_S (20 s) for the keypad, then Codex shows its own approval prompt
        hooks.setdefault("PermissionRequest", []).append(
            {"hooks": [{"type": "command", "command": cmd, "timeout": 30}]})
    elif not remove:
        for ev in ASYNC_EVENTS:
            hooks.setdefault(ev, []).append({"hooks": [{"type": "command", "command": HOOK, "async": True}]})
        hooks.setdefault("PermissionRequest", []).append(
            {"hooks": [{"type": "command", "command": HOOK, "timeout": 120}]})
        # AskUserQuestion: waits for the keypad's answer (agentdeck-hook --ask; the async entry above skips it)
        hooks["PreToolUse"].append({"matcher": "AskUserQuestion",
                                    "hooks": [{"type": "command", "command": HOOK + " --ask", "timeout": 120}]})
    if not hooks:
        del cfg["hooks"]
    text = json.dumps(cfg, indent=2, ensure_ascii=False) + "\n"
    if dry:
        print(json.dumps(cfg.get("hooks", {}), indent=2))
        return
    bak = target.with_name(f"{target.name}.bak-{time.strftime('%Y%m%d')}")
    if target.exists() and not bak.exists():
        shutil.copy2(target, bak)
        print("backup:", bak)
    target.parent.mkdir(parents=True, exist_ok=True)   # a Mac where Claude Code / Codex has not run yet
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(text)
    tmp.replace(target)
    if remove:
        print("removed agentdeck hooks from", target)
    elif codex:
        print(f"added agentdeck hooks to {target} ({len(CODEX_ASYNC) + 1} events); trust them in Codex: /hooks")
    else:
        print(f"added agentdeck hooks ({len(ASYNC_EVENTS) + 1} events, AskUserQuestion answered by the keypad)")


main()
