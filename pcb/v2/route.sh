#!/bin/sh
# Place, autoroute (Freerouting 1.9.0, Java 17+), pour, DRC the v2 board: sh pcb/v2/route.sh
# Two stages (as pcb/route.sh): the long / critical nets first (screen pads, USB, QSPI, power), locked; then the rest.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
KPY=${KPY:-~/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3}   # KiCad's Python (pcbnew)
PY=${PY:-python3}
FR=${FR:-freerouting-1.9.0.jar}   # path to the Freerouting jar
D=${V2OUT:-$HERE/out}; mkdir -p "$D"; export V2OUT="$D"
$KPY "$HERE/build.py" place > "$D/place.log" 2>&1 || { tail -5 "$D/place.log"; exit 1; }
cd "$D"
rm -f s0.ses s1.ses s2.ses keypad.ses
fr() {   # Freerouting 1.9 sometimes hangs on a near-finished board: stop a stage after $3 seconds
  java -jar $FR -de "$1" -do "$2" -mp "$4" -l en > "$5" 2>&1 &
  pid=$!; t=0
  while kill -0 $pid 2>/dev/null; do
    sleep 5; t=$((t + 5))
    [ $t -gt "$3" ] && { kill $pid; echo "stopped $1 after $3 s"; }
  done
  wait $pid 2>/dev/null || true
}
$PY "$HERE/../stage.py" planes keypad.dsn
# stage 0: the lines by the chip that lost out when routed with the rest (QSPI to the flash, the crystal, the long
# BOOT line), alone first, locked. (12-01: before the GPIO map was redone for the chip behind the encoder, COL3 and the
# LCD lines had to come first too; with the map redone they route with the rest. The SWD pair since the crystal is
# drawn by hand: they leave the chip's crystal side and lost out otherwise)
# 12-03 (2.4" screen on wire pads): COL4 lost out with the rest: first. The status light (GP6 -> R13 by the wire pads,
# long) still lost out (first or in stage 1, other lines lost out instead): drawn after this script by
# tools/handroute_export.py + handroute.py (grid A*, F / In2 / B) + handroute_apply.py (out-1203e).
# 12-03 evening (C13 / C15 by hand, pins 16-19's vias moved for C15, out-1203j): everything routed. (A try in between,
# out-1203h, left COL3 SW4 -> SW9 and it was drawn with the same tools: handroute_export.py BOARD COL3 obs.json;
# handroute.py obs.json SW4.2 SW9.2 path.json 14,8,36,40; handroute_apply.py BOARD path.json COL3; refill, DRC.)
$PY "$HERE/../stage.py" filter keypad.dsn s0.dsn ${S0:-@U2,Y1,R4,R3,JP1 USB_DP USB_DM USB_DP_C USB_DM_C SWCLK SWDIO COL4} +1V1
fr s0.dsn s0.ses ${T0:-300} 30 fr-s0.log
$KPY "$HERE/../stage.py" lock keypad.kicad_pcb s0.ses s0x.dsn 2>&1 | grep locked
$PY "$HERE/../stage.py" filter s0x.dsn s1.dsn "@J2,Y1,R4,R5,R6,J1,U4" +3V3 +1V1 USB_DP USB_DM USB_DP_C USB_DM_C
fr s1.dsn s1.ses ${T1:-1200} 40 fr-s1.log
$KPY "$HERE/../stage.py" lock keypad.kicad_pcb s1.ses s2.dsn 2>&1 | grep locked
fr s2.dsn s2.ses ${T2:-2400} ${PASSES:-100} freerouting.log
$KPY "$HERE/../stage.py" lock keypad.kicad_pcb s2.ses s3.dsn nolock 2>&1 | grep locked
fr s3.dsn keypad.ses ${T3:-900} 100 fr-s3.log
$KPY "$HERE/build.py" finish 2>&1 | grep -E "stitching|island|slivers|tracks|ses|dangling" || true
$KPY "$HERE/build.py" join 2>&1 | grep -E "joined|dangling" || true
$PY "$HERE/../drc_summary.py" "$D/drc.json"
