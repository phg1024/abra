#!/bin/sh
# Pictures of the keypad's screen without a keypad: compiles the firmware (agentkeypad.ino) to run on this computer
# and plays scenes through it. README.md in this folder has the scene format.
#
#   sh firmware/preview/preview.sh                      every scene in firmware/preview/scenes/
#   sh firmware/preview/preview.sh my-scene.json ...    these scenes
#
# Options (before the scenes):
#   --hw v2.1          the board with touch (default v2)
#   --keymap FILE      a key map in the format of ~/.config/agentdeck/keymap.json (default: the firmware's own)
#   --out DIR          where the pictures and logs go (default firmware/preview/out/)
#
# Needs what building the firmware needs (docs/SETUP.md: arduino-cli, the rp2040 core, LovyanGFX, ArduinoJson), a C++
# compiler (Xcode's command line tools, or g++ / clang++ on Linux) and zlib. Nothing is flashed or sent anywhere.
set -e
FW=$(cd "$(dirname "$0")/.." && pwd)      # firmware/
abs() { case "$1" in /*) echo "$1" ;; *) echo "$PWD/$1" ;; esac; }   # paths are the caller's, the work is done in firmware/
HW=v2
KEYMAP=
OUT=$FW/preview/out
while [ $# -gt 0 ]; do
  case "$1" in
    --hw) HW=$2; shift 2 ;;
    --keymap) KEYMAP=$(abs "$2"); shift 2 ;;
    --out) OUT=$(abs "$2"); shift 2 ;;
    -h|--help) sed -n 2,15p "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) break ;;
  esac
done
SCENES=$(mktemp)
for s in "$@"; do abs "$s" >> "$SCENES"; done
cd "$FW"
[ -s "$SCENES" ] || ls preview/scenes/*.json > "$SCENES"
case "$HW" in
  v2) DEFS="-DBOARD_V2" ;;
  v2.1) DEFS="-DBOARD_V2 -DV2_TOUCH" ;;
  *) echo "--hw is v2 or v2.1"; exit 2 ;;
esac
B=build-preview/$HW
mkdir -p "$B/obj" "$OUT"

DATA=$(arduino-cli config get directories.data 2>/dev/null || true)
USERDIR=$(arduino-cli config get directories.user 2>/dev/null || true)
CORE=$(ls -d "$DATA"/packages/rp2040/hardware/rp2040/*/ 2>/dev/null | tail -1)
LIBS=$USERDIR/libraries
for d in "$CORE/ArduinoCore-API/api" "$LIBS/LovyanGFX/src" "$LIBS/ArduinoJson/src"; do
  [ -d "$d" ] || { echo "not found: $d (docs/SETUP.md has the arduino-cli setup)"; exit 1; }
done
CXX=${CXX:-c++}
INC="-DARDUINO=10819 $DEFS -DHOST_PREVIEW -Ipreview/host -I${CORE}ArduinoCore-API -I$LIBS/LovyanGFX/src -I$LIBS/ArduinoJson/src -Iagentkeypad"

# the fonts: the same blob the keypad has in flash (also writes agentkeypad/fonts_blob.h, as build.sh does)
python3 -I tools/fontblob.py "$B" >/dev/null

# the sketch as arduino-cli compiles it (its generated prototypes included), with the board's own flags
FQBN="rp2040:rp2040:generic_rp2350:variantchip=RP2350A,flash=16777216_0,freq=150"
arduino-cli compile --fqbn "$FQBN" --build-property "compiler.cpp.extra_flags=$DEFS" --preprocess agentkeypad > "$B/sketch.pre" 2> "$B/preprocess.log" \
  || { cat "$B/preprocess.log"; exit 1; }
# on a computer: the RP2040 branches stay (they are the keypad's), the panel and the fonts come from preview/host/
sed -e 's/defined(ARDUINO_ARCH_RP2040)/1/g' \
    -e 's/#include "display.h"/#include "host_display.h"/' \
    -e 's/#include "fonts_blob.h"/#include "host_fonts.h"/' "$B/sketch.pre" > "$B/sketch.cpp"

# the libraries, once
for f in "$LIBS"/LovyanGFX/src/lgfx/v1/LGFXBase.cpp "$LIBS"/LovyanGFX/src/lgfx/v1/LGFX_Sprite.cpp \
         "$LIBS"/LovyanGFX/src/lgfx/v1/lgfx_fonts.cpp "$LIBS"/LovyanGFX/src/lgfx/v1/misc/*.cpp \
         "$LIBS"/LovyanGFX/src/lgfx/v1/panel/Panel_Device.cpp \
         "${CORE}"ArduinoCore-API/api/String.cpp "${CORE}"ArduinoCore-API/api/Print.cpp \
         "${CORE}"ArduinoCore-API/api/Stream.cpp; do
  o=$B/obj/$(basename "$f").o
  [ -f "$o" ] || $CXX -std=gnu++17 -O1 -w $INC -include Arduino.h -c "$f" -o "$o"
done
# (the library's built-in Asian fonts are large: this step takes a minute the first time)
for f in "$LIBS"/LovyanGFX/src/lgfx/utility/*.c "$LIBS"/LovyanGFX/src/lgfx/Fonts/*/*.c; do
  o=$B/obj/$(basename "$f").o
  [ -f "$o" ] || ${CC:-cc} -O1 -w -c "$f" -o "$o"
done
$CXX -std=gnu++17 -O1 -w $INC -include Arduino.h -DSKETCH="\"$PWD/$B/sketch.cpp\"" preview/host/main.cpp "$B"/obj/*.o -lz -o "$B/preview-bin"

rc=0
while IFS= read -r s; do
  if [ -n "$KEYMAP" ]; then "$B/preview-bin" --fonts "$B/fonts.bin" --keymap "$KEYMAP" --out "$OUT" "$s" || rc=1
  else "$B/preview-bin" --fonts "$B/fonts.bin" --out "$OUT" "$s" || rc=1; fi
done < "$SCENES"
rm -f "$SCENES"
echo "pictures and logs: $OUT/"
exit $rc
