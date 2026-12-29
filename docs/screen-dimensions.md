# 3.5" screen: mechanical dimensions

[中文](screen-dimensions.zh.md)

Hosyond "3.5inch 320x480 ... Capacitive Touch", silkscreen "3.5" TFT SPI 480X320 V1.0 / Capacitive Touch",
14-pin header, SD slot on the back.

**Use only the measured numbers below.** QDtech's MSP3526 drawing (lcdwiki) looks the same; its 98.0 mm PCB length
now agrees with the measurement, but every other number still has to be measured here before it is used.

## Measured on the real board (2026-11-23, tape measure, about ±1 mm)

| | mm |
|---|---|
| PCB length (long side) | 98 (checked against the 1:1 paper template; earlier tape readings of 106 / 108 were off) |
| PCB width (short side) | 55 |
| Mounting holes, centre to centre along the long side | 92 (checked on the paper template; earlier readings 91, 101). All four holes line up with the printed test frame (user, 2026-11-23) |
| Mounting holes, centre to centre along the short side | 49.5 |
| Mounting hole diameter | 4 (by tape; M3 screws) |
| Glass thickness | 1 |
| Glass length × width | 84 × 54.5 (user, 2026-11-23; first reading 85); it sits between the holes along the long side (holes 92 apart) |
| Glass to PCB edge, left / right | 6 / 6: centred left-right (user, 2026-11-23; 6 + 84 + 6 = 96 of 98, reading error) |
| Lit (active) area | 72 × 48 (user, 2026-11-23) |
| Lit area to glass edge, header on the right | left 3, right 8 (3 + 72 + 8 = 83 of 84: within reading error; lit centre about 2.5 left of the glass centre) |
| Glass front to PCB back | 6 |
| PCB back to the end of the header pins | 26, not counting the Dupont plugs on them |
| SD slot on the back (tallest part apart from the header) | about 1.75 |

## Not measured yet (needed before the enclosure)

- the lit area's distance from the glass's top and bottom edges
- pin header: on a short edge (photo of the back, 2026-11-23); how far the pins and plugs stick out, offset of pin 1

The first print is a thin test frame (cad/screen_test_frame.py: 84 x 47 window with 1/2 mm ticks, M3 holes 92 x 49.5 slotted +-1 mm) to check these before the full case.

Raspberry Pi Pico (official dimensions, not measured here): 51.0 × 21.0 mm board, 4 × Ø2.1 mm holes 47.0 × 11.4 mm
apart, micro-USB on a short edge.
