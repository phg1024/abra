#!/bin/sh
# Installs Abra on this Mac (no sudo): builds Abra.app into ~/Applications and opens it. The app is the agentdeck
# daemon (the agents' hooks and the keypad talk to it) and ships the hook command; it opens at login by itself.
# Removes the old Python service (launchd agent dev.abra.agentdeck, ~/.local/share/agentdeck,
# ~/.local/bin/agentdeck-hook) if this Mac still has it, and moves hooks that ran the old script to the app's.
# Adding the hooks is a separate step: python3 install/install_hooks.py (--codex for Codex, --remove to undo).
#   sh install/install.sh            install / update and (re)start
#   sh install/install.sh --remove   quit Abra and remove it (hooks, if installed, then exit quietly)
set -e
cd "$(dirname "$0")/.."
APP="$HOME/Applications/Abra.app"
OLD_HOOK="$HOME/.local/bin/agentdeck-hook"

if [ "$1" = "--remove" ]; then
  pkill -x Abra 2>/dev/null || true
  rm -rf "$APP"
  echo "Abra removed; hooks (if installed) now exit quietly. Remove them with install/install_hooks.py --remove"
  exit 0
fi

sh app/build.sh

# the old Python service (until 12-29): stop it so Abra gets the port and the keypad
for LABEL in dev.abra.agentdeck; do
  if launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1; then
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    echo "stopped the old service $LABEL"
  fi
  rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
done
rm -rf "$HOME/.local/share/agentdeck"
# hooks that still run the old script: to the app's hook (each file backed up first by install_hooks.py)
if grep -qs "$OLD_HOOK" "$HOME/.claude/settings.json"; then /usr/bin/python3 install/install_hooks.py; fi
if grep -qs "$OLD_HOOK" "$HOME/.codex/hooks.json"; then
  /usr/bin/python3 install/install_hooks.py --codex
  echo "Codex: trust the changed hooks once (/hooks in the CLI, or Settings > Hooks in the Codex app)"
fi
rm -f "$OLD_HOOK"

pgrep -x Abra >/dev/null || open "$APP"
echo "Abra runs from $APP (log: ~/Library/Logs/agentdeck.log). Check the setup: python3 install/doctor.py"
