#!/bin/sh
# Build (and optionally flash) the keypad firmware. Setup once: see firmware/README.md.
#   sh firmware/build.sh pico                       compile for the Raspberry Pi Pico
#   sh firmware/build.sh v2 [flash]                  the v2 main board (RP2350A), same flash steps
#   TOUCH=1 sh firmware/build.sh v2 [flash]          v2 with the screen's touch rewired onto J2.8 / J2.10
#                                                   (docs/v2-touch-rewire.png): only after that rewiring
#   sh firmware/build.sh pico flash                 compile and flash: copies the .uf2 to the RPI-RP2 drive if the
#                                                   Pico is in BOOTSEL mode, else resets it over its USB port
#   sh firmware/build.sh nano [/dev/cu.usbmodemX]   Nano ESP32: compile, and with a port upload over DFU
# Stop the agentdeck daemon before flashing over USB (it holds the port):
#   launchctl bootout gui/$(id -u)/dev.abra.agentdeck
set -e
cd "$(dirname "$0")"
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
  v2)
    # v2 main board (RP2350A): same firmware, BOARD_V2 picks its pins, matrix and screen
    FQBN="rp2040:rp2040:generic_rp2350:variantchip=RP2350A,flash=16777216_0,freq=150"
    DEFS="-DBOARD_V2"
    [ "${TOUCH:-0}" = 1 ] && DEFS="$DEFS -DV2_TOUCH" && echo "building with the rewired touch (V2_TOUCH)"
    arduino-cli compile --fqbn "$FQBN" --build-property "compiler.cpp.extra_flags=$DEFS" \
      --build-property "compiler.c.extra_flags=$DEFS" \
      --output-dir build-v2 agentkeypad
    [ "$2" = flash ] || exit 0
    VOL=$(ls -d /Volumes/RP2350 2>/dev/null | head -1)
    if [ -n "$VOL" ]; then
      cp build-v2/agentkeypad.ino.uf2 "$VOL/"
      echo "copied to $VOL; the board reboots into the new firmware"
    else
      PORT=$(ls /dev/cu.usbmodem* 2>/dev/null | head -1)
      [ -n "$PORT" ] || { echo "no board found: short JP1 (BOOT) while plugging it in, then run again"; exit 1; }
      arduino-cli upload --fqbn "$FQBN" --port "$PORT" --input-dir build-v2 agentkeypad
    fi ;;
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
    echo "usage: build.sh pico [flash] | v2 [flash] | nano [port]"; exit 1 ;;
esac
