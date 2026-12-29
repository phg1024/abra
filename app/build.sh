#!/bin/sh
# Builds "Abra.app" and puts it in ~/Applications. The app is the agentdeck daemon too (the hooks and the keypad
# talk to it) and ships the hook command, Abra.app/Contents/MacOS/agentdeck-hook.   sh app/build.sh
# A running Abra is restarted on the new build (in the menu bar, no window).
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
PKG="$HERE/Abra"
OUT="$HERE/build/Abra.app"
DEST="$HOME/Applications/Abra.app"

swift build -c release --package-path "$PKG" --product Abra
swift build -c release --package-path "$PKG" --product agentdeck-hook
BIN="$(swift build -c release --package-path "$PKG" --show-bin-path)"

rm -rf "$OUT"
mkdir -p "$OUT/Contents/MacOS" "$OUT/Contents/Resources"
cp "$BIN/Abra" "$OUT/Contents/MacOS/Abra"
cp "$BIN/agentdeck-hook" "$OUT/Contents/MacOS/agentdeck-hook"
cp "$PKG/AppIcon.icns" "$OUT/Contents/Resources/AppIcon.icns"   # docs/visual-language/make_assets.py makes it
cat > "$OUT/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key><string>Abra</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundleIdentifier</key><string>dev.abra.app</string>
  <key>CFBundleName</key><string>Abra</string>
  <key>CFBundleDisplayName</key><string>Abra</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict>
</plist>
PLIST
# the sources this build came from, so install/doctor.py can tell when the installed app is behind the checkout
SRC_HASH=$(cd "$PKG" && find Package.swift Sources -type f | LC_ALL=C sort | xargs cat | shasum -a 256 | cut -c1-16)
/usr/libexec/PlistBuddy -c "Add :AbraSourceHash string $SRC_HASH" "$OUT/Contents/Info.plist"
codesign --force --sign - "$OUT/Contents/MacOS/agentdeck-hook"
codesign --force --sign - "$OUT"
mkdir -p "$HOME/Applications"
rm -rf "$HOME/Applications/Keypad Settings.app"   # the old name of this app (until 12-27)
# updated in place, file by file: the hooks in ~/.claude/settings.json run agentdeck-hook from here, so it never
# goes missing while the agents work
rsync -a --delete "$OUT/" "$DEST/"
if pgrep -x Abra >/dev/null; then
  pkill -x Abra || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -x Abra >/dev/null || break; sleep 0.3; done
  # LaunchServices can still count the old one as running for a moment (error -600): try again
  for _ in 1 2 3 4 5; do open -g -a "$DEST" --args --menu-bar 2>/dev/null && break; sleep 1; done
  echo "restarted Abra"
fi
echo "$DEST"
