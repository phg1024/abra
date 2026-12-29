# Parts list

[中文](BOM.zh.md)

## On the board (assembled by the board house)

`pcb/v2/out/jlc/keypad-bom.csv` with LCSC part numbers; placements in `keypad-cpl.csv`. Main parts:

| Ref | Part | What it does |
|---|---|---|
| U1 | RP2350A | the controller |
| U2 | W25Q128JVSIQ, 16 MB | flash |
| Y1 | 12 MHz crystal (ABM8-272-T3) | clock |
| L1 | 3.3 µH AOTA-B201610S | the RP2350's core regulator |
| U3, U7 | ME6211C33 | 3.3 V for the board, separate 3.3 V for the screen |
| U4 | USBLC6-2SC6 | USB ESD protection |
| U5 | 74AHCT1G125 | 3.3 → 5 V level shift for the LED data line |
| U6 | LMD3526B261-OA5 | PDM microphone |
| D1–D15 | SK6812MINI-E (reverse mount) | key lights, shining up through each switch |
| D21–D35 | 1N4148WS | key matrix diodes |
| J1 | USB-C (LCK-TCF809, long body) | power and data |
| SW1–SW15 | Kailh-style MX hot-swap sockets (CPG151101S11-16) | the keys |
| SW16 | ALPS EC11E15244G1 | the knob: **through-hole, solder it yourself** |

Plus the passives (0402 / 0603) in the BOM file.

## To buy separately

| Qty | Part | Notes |
|---|---|---|
| 1 | Screen: 3.5" ST7796S SPI module, 320 × 480 | the common red-board module, 98 × 55 mm, holes 92 × 49.5; its touch and SD card are not used. (Or the 2.4" HS24S010B for the smaller case, see BUILD.md) |
| 15 | MX-style switches, 3- or 5-pin | a clear or translucent housing lets the key light through |
| 14 + 1 | Keycaps, 1u and 2u | clear caps with a window for a paper label show the light best |
| 1 | 2u plate-mount stabiliser | for the talk key |
| 1 | 5 mm LDR (GL5528) | the light sensor (2.4" case: a 3 mm phototransistor) |
| 1 | 3 mm LED | the status light (mic on) |
| 1 | Slide switch, SS-12 type, 3 mm lever | the microphone switch |
| 1 | M3 × 12 flat-point set screw | holds the printed knob on the D shaft |
| 2 | M3 × 6 self-tapping screws | the two front corners of the case |
| 2 + 2 | M3 self-tapping, 14 mm and 20 mm (3.5" case) | the screen (2.4" case: M2.5 × 16 and × 20) |
| 4 | M2 × 6 low-head self-tapping screws + thin insulating washers | the board |
| 4 | Self-adhesive feet, Ø10 × 1.4 mm | |
| — | 30 AWG flexible wire, about 1 m | J2 to the screen and the side parts |
| — | Filament | two or three colours; see each case folder's README for the parts and colour changes |

The case parts themselves are in `cad/v2-astra/<case>/print/` (BUILD.md, step 3).
