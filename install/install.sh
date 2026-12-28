#!/bin/sh
# Installs the agentdeck daemon as a launchd user agent and the hook script (no sudo). Hooks in
# ~/.claude/settings.json are a separate step: python3 install/install_hooks.py (--remove to undo).
#   sh install/install.sh            install / update and (re)start
#   sh install/install.sh --remove   stop and remove the agent (files in ~/.local stay)
set -e
cd "$(dirname "$0")/.."
LABEL=dev.abra.agentdeck
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
SHARE="$HOME/.local/share/agentdeck"

if [ "$1" = "--remove" ]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "agent removed; hooks (if installed) now exit quietly. Remove them with install/install_hooks.py --remove"
  exit 0
fi

mkdir -p "$SHARE" "$HOME/.local/bin" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cp daemon/agentdeck.py daemon/console.py "$SHARE/"
cp daemon/agentdeck-hook "$HOME/.local/bin/agentdeck-hook"
chmod 755 "$HOME/.local/bin/agentdeck-hook"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/python3</string><string>-I</string><string>$SHARE/agentdeck.py</string><string>serve</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/agentdeck.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/agentdeck.log</string>
</dict></plist>
EOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
sleep 1
launchctl print "gui/$(id -u)/$LABEL" | grep -E "state =|pid =" || true
echo "console: python3 $SHARE/console.py"
