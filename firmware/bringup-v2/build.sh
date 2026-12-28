#!/bin/sh
# v2 bring-up test: sh firmware/bringup-v2/build.sh          compile (SCREEN=35 sh ... for v1's 3.5" ST7796S)
#                   sh firmware/bringup-v2/build.sh flash    compile, then copy the .uf2 to the RP2350 drive
#                                                            (a new board with empty flash shows up as that drive by itself)
set -e
cd "$(dirname "$0")"
FQBN="rp2040:rp2040:generic_rp2350:variantchip=RP2350A,flash=16777216_0,freq=150"
arduino-cli compile --fqbn "$FQBN" ${SCREEN:+--build-property "compiler.cpp.extra_flags=-DSCREEN$SCREEN"} --output-dir build .
if [ "$1" = flash ]; then
  VOL=$(ls -d /Volumes/RP2350 /Volumes/RPI-RP2 2>/dev/null | head -1)
  if [ -n "$VOL" ]; then cp build/bringup-v2.ino.uf2 "$VOL/" && echo "copied to $VOL; the board restarts into the test"
  else
    PORT=$(ls /dev/cu.usbmodem* 2>/dev/null | head -1)
    [ -n "$PORT" ] || { echo "no board: short JP1 (BOOT) while plugging in USB, then run again"; exit 1; }
    arduino-cli upload --fqbn "$FQBN" --port "$PORT" --input-dir build .
  fi
fi
