#!/bin/sh
# Build (and optionally flash) the keypad firmware. Setup once: see firmware/README.md.
#   sh firmware/build.sh pico                       compile for the Raspberry Pi Pico
#   sh firmware/build.sh v2 [flash]                  the v2 main board (RP2350A): the program only (~0.5 MB, seconds)
#   sh firmware/build.sh v2 fonts                    v2: the fonts, into their own part of the flash (~8 MB, about
#                                                    2 minutes); once, and again only when the fonts change
#   sh firmware/build.sh v2 all                      v2: the program, then the fonts (a new board)
#   sh firmware/build.sh v2.1 [flash | fonts | all]  v2.1: a v2 board with the screen's touch rewired onto J2.8 / J2.10
#                                                    (docs/v2-touch-rewire.png). Its own firmware, in build-v2.1:
#                                                    never on a board without that rewiring (its screen stays
#                                                    dark); the v2 firmware on a rewired one has no touch.
#                                                    The fonts are the same: v2.1 fonts = v2 fonts
#   sh firmware/build.sh pico flash                 compile and flash: copies the .uf2 to the RPI-RP2 drive if the
#                                                   Pico is in BOOTSEL mode, else resets it over its USB port
#   sh firmware/build.sh nano [/dev/cu.usbmodemX]   Nano ESP32: compile, and with a port upload over DFU
# Quit Abra (the agentdeck daemon) before flashing over USB (it holds the port):
#   pkill -x Abra          and afterwards: open ~/Applications/Abra.app
set -e
cd "$(dirname "$0")"

# copy a .uf2 to a board in BOOTSEL: if no RP2350 drive is mounted yet, a 1200 baud touch on its serial port reboots
# a running board into it; then wait for the drive, copy, and wait for the board to come back
to_bootsel_copy() {   # $1 the .uf2, $2 the drive's name
  VOL="/Volumes/$2"
  if [ ! -d "$VOL" ]; then
    PORT=$(ls /dev/cu.usbmodem* 2>/dev/null | head -1)
    [ -n "$PORT" ] || { echo "no board found: short JP1 (BOOT) while plugging it in, then run again"; exit 1; }
    stty -f "$PORT" 1200 2>/dev/null || true
    i=0; while [ ! -d "$VOL" ] && [ $i -lt 40 ]; do sleep 0.5; i=$((i + 1)); done
    [ -d "$VOL" ] || { echo "the board did not show up as $2: quit Abra (it holds the port: pkill -x Abra), or short JP1 while plugging it in"; exit 1; }
    sleep 1
  fi
  SIZE=$(($(wc -c < "$1") / 2 / 1024))
  echo "writing $SIZE KB to $2 (the bootrom writes about 65 KB a second)..."
  cp "$1" "$VOL/" 2>/dev/null || true   # the drive goes away as the board reboots: cp may complain, that's fine
  i=0; while [ -d "$VOL" ] && [ $i -lt 600 ]; do sleep 0.5; i=$((i + 1)); done
  i=0; while ! ls /dev/cu.usbmodem* >/dev/null 2>&1 && [ $i -lt 30 ]; do sleep 0.5; i=$((i + 1)); done
  echo "done; the board runs again"
}
BOARD=${1:-pico}
case $BOARD in
  pico)
    FQBN=rp2040:rp2040:rpipico
    arduino-cli compile --fqbn "$FQBN" --output-dir build-pico agentkeypad
    [ "$2" = flash ] || exit 0
    if [ -d /Volumes/RPI-RP2 ]; then
      cp build-pico/agentkeypad.ino.uf2 /Volumes/RPI-RP2/
      echo "copied to RPI-RP2; the Pico reboots into the new firmware"
    else
      PORT=$(ls /dev/cu.usbmodem* 2>/dev/null | head -1)
      [ -n "$PORT" ] || { echo "no Pico found: hold BOOTSEL while plugging it in, then run again"; exit 1; }
      arduino-cli upload --fqbn "$FQBN" --port "$PORT" --input-dir build-pico agentkeypad
    fi ;;
  v2|v2.1)
    # v2 main board (RP2350A): same firmware, BOARD_V2 picks its pins, matrix and screen.
    # v2.1 is that board with the touch rewired: V2_TOUCH, and its own output folder so the two never mix
    FQBN="rp2040:rp2040:generic_rp2350:variantchip=RP2350A,flash=16777216_0,freq=150"
    DEFS="-DBOARD_V2"
    OUT=build-v2
    [ "${TOUCH:-0}" = 1 ] && { echo "TOUCH=1 is gone: the rewired board is its own target, sh firmware/build.sh v2.1"; exit 1; }
    if [ "$BOARD" = v2.1 ]; then DEFS="$DEFS -DV2_TOUCH"; OUT=build-v2.1; fi
    echo "building for $BOARD into firmware/$OUT"
    python3 -I tools/fontblob.py build-v2-fonts     # the fonts' blob, and agentkeypad/fonts_blob.h with its crc
    if [ "$2" = fonts ]; then to_bootsel_copy build-v2-fonts/fonts.uf2 RP2350; exit 0; fi
    arduino-cli compile --fqbn "$FQBN" --build-property "compiler.cpp.extra_flags=$DEFS" \
      --build-property "compiler.c.extra_flags=$DEFS" \
      --output-dir "$OUT" agentkeypad
    [ "$2" = flash ] || [ "$2" = all ] || exit 0
    to_bootsel_copy "$OUT/agentkeypad.ino.uf2" RP2350
    # program first: it runs without fonts (and says so), and answers the 1200 baud touch for the fonts' turn
    if [ "$2" = all ]; then sleep 3; to_bootsel_copy build-v2-fonts/fonts.uf2 RP2350; fi ;;
  nano)
    # The core's bundled esptool and dfu-util are x86-only: use firmware/.venv's esptool and Homebrew's dfu-util.
    FQBN="arduino:esp32:nano_nora:PinNumbers=byGPIONumber"
    arduino-cli compile --fqbn "$FQBN" --output-dir build \
      --build-property tools.esptool_py.path="$PWD/.venv/bin" --build-property tools.esptool_py.cmd=esptool.py \
      agentkeypad
    if [ -n "$2" ]; then
      arduino-cli upload --fqbn "$FQBN" --port "$2" --input-dir build \
        --upload-property tools.dfu-util.path="$(brew --prefix)/bin" agentkeypad
    fi ;;
  *)
    echo "usage: build.sh pico [flash] | v2 [flash | fonts | all] | v2.1 [flash | fonts | all] | nano [port]"; exit 1 ;;
esac
