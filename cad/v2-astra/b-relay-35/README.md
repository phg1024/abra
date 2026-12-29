# B Relay, 3.5-inch version (the v1 screen)

[中文](README.zh.md)

The user, 12-25: take v1 apart first and use its 3.5-inch screen to build a v2. The 2.4-inch version (`../b-relay/`) does not change; its print files stay byte-for-byte the same.

```
cd cad/v2-astra
SCREEN=35 MPLCONFIGDIR=/tmp/astra-mpl TMPDIR=/tmp python3 -B build.py b
SCREEN=35 /Applications/Blender.app/Contents/MacOS/Blender -b -t 8 --factory-startup --python-exit-code 1 -P render.py -- b-p2s-sky hero top
```

Result (12-25): all assembly checks pass. The 201 dimension re-checks of the print files also pass, with a largest error of 6e-06 mm.

## How it differs from the 2.4-inch version

- Outline 112 × 162.5, 18 mm longer than before. The width is unchanged: the USB-C port is on the board that is already made, and its position fixes the width. The front edge of the screen stays where it was (the board was laid out for the 3.5-inch screen from the start), so the whole unit gets longer toward the back.
- Screen: Hosyond 3.5-inch ST7796S, 320×480. Board 98 × 55, hole spacing 92 × 49.5, glass 84 × 54.5, active area 72 × 48, glass face to board back 6 mm (measured with a tape measure on 11-23, about ±1 mm, see `docs/screen-dimensions.md`). Window 76 × 52, 2 mm on each side. The screen board's centre is 2.5 mm right of the active area's centre; the header is on the right.
- The screen screws are now M3 self-tapping: 14 mm for the front two, 20 mm for the back two. The positions and clearances of the standoffs in the bottom shell and the screw bosses in the top shell have been checked: glass to panel 0.40, compressed pad 1.85.
- The light sensor, status LED and slide switch move to the strip behind the screen (y = 107.8):
  - Left: the light sensor, with the Abra mark and lettering beside it.
  - Right: the microphone icon, then the slide switch (turned 90°, slides left and right, with a recess for a small cap), and the status LED on the far right.
  - The side parts' sleeves are 0.9 mm from the screen board.
- Jumper wires: J2 → wire-clamp lid → under the screen in two layers. The layer running along y is at the clamp-channel height; the layer running along x is 1.3 mm lower. Crossing wires are 0.4 mm apart vertically.
  - The screen wires go to the pins of the right-hand header after they are cut short (the header's plastic base stays; the pins are cut to 3 mm below the plastic base, as on v1).
  - The screen wires follow the module's own order: J2.4 GND→2, J2.5 3V3_LCD→1, J2.6 SCK→7, J2.7 MOSI→6, J2.8 RST→4, J2.9 DC→5, J2.10 CS→3, J2.11 BL→8. Pins 9–14 (MISO, touch, SD) are not connected.
  - Slide switch: J2.14 to the middle pin, J2.15 to the right pin (the side away from the icon).
  - The closest two wires are 0.31 mm apart. With the lid lifted 20 mm, each wire has at least 6.2 mm of spare length.
- The wire-clamp channel is 2.7 mm lower (the screen sits 2.3 mm lower than the 2.4-inch one, and 2.0 mm of height is kept clear for parts on its back).

## Where the dimensions come from

- The 11-23 measurements (`docs/screen-dimensions.md`): board, hole spacing, glass, active area, depth 6, SD card holder height 1.75.
- The v1 case was made with the active area centred top to bottom, and it assembled fine, so this one is centred too.
- The picture of the module's back the user sent on 11-30 (a seller's photo, scaled to 98 × 55):
  - Header: 1 VCC, 2 GND, 3 CS, 4 RST, 5 DC, 6 MOSI, 7 SCK, 8 LED, 9 MISO, 10–13 touch, 14 SD_CS. It is centred along the short edge, with pin 1 at the bottom of the picture (toward the keys).
  - The SD card holder is on the lower edge toward the left, the 14P ribbon connector at the top left, and the touch chip's flex at the top right (seen from the front, header on the right).
  - Each of these has a clearance volume at its real position, and the jumper wires and wire-clamp lid avoid them.
- Not recorded, drawn from typical values: screen board thickness 1.6 (the total depth of 6 is measured; board thickness only changes how it splits between above and below, and the compressed pad takes up the error); header 1.4 from the board edge (measured from the picture).

## Power and firmware

- The screen module has its own 662K regulator and LVC245 level shifter (U1 and U2 in the picture of its back). v1 fed it 5 V. The 11-30 review also settled on 5 V for it. Now J2 only supplies 3.3 V (+3V3_LCD). On 3.3 V, only about 3.0 V is left after the module's regulator, and the backlight will be dimmer.
- Two ways to wire it: try J2.5's 3.3 V first. If it is too dim, run a separate wire from 5 V on the board to the screen's VCC and leave J2.5 unconnected.
- The firmware has to change from ST7789 (240×320) to ST7796S (320×480). The v1 firmware already has a driver.
- The holes and keepers for the light sensor and status LED are still drawn for 3 mm parts. The user has a 5 mm GL5539 photoresistor, and the status LED is not chosen yet. These need changing once measured.
