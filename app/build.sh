#!/bin/sh
# Builds "Abra.app" (what each key does, the colours and brightness, through the agentdeck daemon) and puts it in
# ~/Applications.   sh app/build.sh
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
PKG="$HERE/Abra"
OUT="$HERE/build/Abra.app"

swift build -c release --package-path "$PKG"
BIN="$(swift build -c release --package-path "$PKG" --show-bin-path)/Abra"

rm -rf "$OUT"
mkdir -p "$OUT/Contents/MacOS" "$OUT/Contents/Resources"
cp "$BIN" "$OUT/Contents/MacOS/Abra"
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
codesign --force --sign - "$OUT"
mkdir -p "$HOME/Applications"
rm -rf "$HOME/Applications/Keypad Settings.app"   # the old name of this app (until 12-27)
rm -rf "$HOME/Applications/Abra.app"
cp -R "$OUT" "$HOME/Applications/"
echo "$HOME/Applications/Abra.app"
