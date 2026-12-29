# B Relay · Assembly and Test-Fit Guide

[中文](README.zh.md)

![Both Cadabra colour schemes share the same B case](compare.png)

[Dark hero](hero.png) · [Dark top view](top.png) · [Snowball light hero](hero-light.png) · [Snowball light top view](top-light.png) · [Right side](side.png)  
[Final parts](print/) · [Local fit-test pieces](print/fit-test/) · [Check data](check.json) · [Support map](support-map.png) · [Wiring map](wiring-map.png)

**Result**　The production board and this nominal assembly model pass 283 static checks and 29 continuous sweeps along the screw axes. Each of the 8 final STLs is one watertight solid, and there are 5 local fit-test pieces as well. Read back from the final STLs, all 201 dimensions are within the 0.002 mm check tolerance. **Not yet assembled for real.** Check these four first: MX 0.05 per side, the stabiliser wire limit of 0.058, USB minimum 0.22, and 0.30 from the light-sensor keeper to the screen board. Export error does not stand for print accuracy.

B keeps the short body, the chamfered sides and the blind grooves. The two versions mark functions with different colours. Esc keeps the star yellow, and the blue-violet talk key carries a white sound wave. The screen graphics only show the intended look. The slide switch is a firmware input and cannot cut power to the microphone.

| Section | What to look at |
| --- | --- |
| [Key row, X = −19.05](section-keys.png) | 1u, 2u, MX clips, SW7 support, mic gasket |
| [Screen, Y = 50.775](section-screen.png) | The two front-row M2.5, screen board clamping, light-sensor seat, grouped wire channels |
| [Knob, X = 32.5625](section-knob.png) | Blind-hole stop, side set screw, D shaft, bushing clearance |
| [USB, Y = 41](section-usb.png) | Filler tongue under the socket, LED wire fold-back |

Units below are mm. The datum is the panel lying flat: X to the right, Y toward the screen, Z up. KiCad converts as **x = X − 150, y = 100 − Y**. Panel top face Z = 3, board top face −2, bottom face −3.6. In the assembled unit the model is rotated +6° about the X axis, then raised 15.8953 along world Z. Colour changes, base plate and seam heights use world Z, with zero at the bottom face before the feet go on. The body's bounding rectangle is 112.05 × 144.45. The panel's extended plane is 14.00 high at the front and 29.10 at the rear. Envelopes or process values marked typ. need checking against real parts. All clearances below are nominal.

## Parts and hardware

Both colour schemes share the 8 parts in the root of [print/](print/), one of each, all placed at Z = 0 in print orientation. The old `stl/` only syncs the main shell and the collar; for assembly, go by `print/`. `flat/` and `section/` are for assembly renders and hold hardware envelopes, cross-sections and coloured split parts. The render list is in [info.json](info.json).

| File | Purpose and orientation |
| --- | --- |
| [top_shell.stl](print/top_shell.stl) | Top shell, face down. Includes the MX plate, sensor seats, switch holder and screw bosses |
| [bottom_shell.stl](print/bottom_shell.stl) | Bottom shell, base on the bed. Includes 4 mounting posts, 15 supports, wire channels, screen posts, USB tongue and debug holes |
| [collar.stl](print/collar.stl) | Scale side up, flat back against the top shell |
| [knob_D6.stl](print/knob_D6.stl) | Indicator face down, blind hole up. Tap the side hole M3 × 0.5 |
| [comb_lid.stl](print/comb_lid.stl) | 43.6 × 4.4 × 2 wire-clamp lid |
| [als_keeper.stl](print/als_keeper.stl) | Light-sensor keeper. Flat cut edge toward the screen board; the curved notch clears the front-left screen post |
| [led_keeper.stl](print/led_keeper.stl) | Round keeper for the status LED |
| [switch_keeper.stl](print/switch_keeper.stl) | Three-pin keeper for the slide switch |

### Fasteners, pads and consumables

All screw lengths are measured from under the head. Head diameter × head height in the table below is the check envelope. Use self-tapping screws with a thread made for plastic. First try a test hole in the same material to confirm the pilot hole and how the screw tightens.

| Location | Qty and spec | Hole, effective engagement or use |
| --- | --- | --- |
| Board H1–H4 | 4 × M2 × 6 low-head self-tapping, head Ø3.8 × 1.2 | Pilot Ø1.6, 7 deep. Engagement 4.10, remaining depth 2.90 |
| Board insulation | 4 nylon or insulating-film washers, OD Ø4.6, ID Ø2.1, 0.30 thick | One under each head. H2 must have one. Head plus washer total 1.50 |
| Front-corner shell closure | 2 × M3 × 6 self-tapping, head Ø5.5 × 2.6 | Pilot Ø2.5, clearance hole Ø3.4, counterbore Ø6.2. Engagement 3.00 at the centre, 2.842 on the short side at the slanted seam |
| Screen, row nearest the keys | 2 × M2.5 × 16 self-tapping, head Ø4.7 × 1.8 | Pilot Ø2.1, clearance hole Ø3.1, counterbore Ø5.2. Engagement 3.50 |
| Screen, row nearest the rear wall | 2 × M2.5 × 20 self-tapping, head Ø4.7 × 1.8 | Same as above, engagement 3.50. All four head diameters must be smaller than the measured counterbore |
| Under the screen board | 4 soft rings, OD Ø5.6, ID Ø3.2, free thickness 0.40 | Compressed to 0.25, about 37.5%. They bear load only around the holes |
| Knob | 1 × M3 × 12 flat-point hex socket set screw | Tap the Ø2.50 side pilot; the screw bears on the D flat. Recessed at least 0.95 |
| Mic port | 1 airtight soft ring, OD Ø5.2, ID Ø1.8, free thickness 1.00 | Compressed to 0.80 in assembly, 20% compression |
| Side-part keepers | 2 round pads Ø3.7, 1 square pad 3.4 × 8.5, free thickness 0.50 | Punch pin holes to match the keepers. Trim the light-sensor pad to the keeper's cut edge. Compressed to 0.30 |
| Wire-clamp channels | 3 soft pads, lengths 5.9, 21.4, 7.1, width 4, free thickness 0.70 | Compressed to 0.45, about 36% |
| Adhesive layer | Thin 0.10 adhesive suited to the shell material | For the collar, the three side-part keepers and the four wall tops under the wire-clamp lid. Keep it off moving parts and light holes |
| Feet | 4 × Ø10 × 1.4 self-adhesive feet | Ø10.4 × 0.99 recess, 0.41 stands proud |
| Jumper wires and insulation | 14 soft thin wires, e.g. 30 AWG, OD with insulation ≤0.90; 6 thin insulated joints | Go by the real OD, bend radius and a solder sample. Joints use a Ø1.36 × 1.80 envelope |

You also need: one production board, one EC11E15244G1, one HS24S010B, 15 south-facing MX switches with light-transmitting housings, 14 1u keycaps, one 2u keycap, one set of 2u plate-mount clip-in stabilisers, one 3 mm phototransistor and one status LED, and one SS-12 type slide switch. The board needs no extra stabiliser mounting holes. Keycaps and electrical parts are modelled as assembly envelopes. Visible icons, paint fill and materials are only a visual reference.

## Assembly order

1. **Check dimensions first.** Read the fit-test checklist at the end first. If the board has a process rail, support it fully along the V-cut before breaking it off. Do not twist it off from the J1 end. Check the USB solder joints, the 15 hot-swap sockets, the key-LED windows and that the board is flat. On the first switch trial, support each socket directly from the back, one at a time, and confirm the metal pins are straight.
2. **Prepare the bottom shell.** Clean every self-tapping pilot hole, the tongue and the wire channels. Check that the top faces of the four mounting posts H1–H4 are coplanar, and that the tops of the 15 switch supports sit 0.10 lower. Dry-fit the board first and confirm it sits firmly on the four mounting posts. Get the screws, washers and adhesive ready. Tap the side set-screw hole while the knob is off the shaft, and clear the chips.
3. **Make the harness first.** Cover the microphone hole for now, then solder SW16 and J2. The wires leave from the back of the board and are soldered on the front; trim the solder tails short. At the screen end, solder straight to CN1.1–8, after checking the silkscreen and voltage. For the side parts, pass the pins through the soft pad and keeper first, then solder the wire and insulate it. Remove the temporary cover from the mic hole and check it is clear. Do not apply suction to the mic hole or wash it.
4. **Fix the board.** Leave the screen board and the top-shell side parts free. Lower the board, with J1, into the bottom shell along the board normal. Route the leads in groups. Fit the thin insulating washers on H1–H4 and the 4 low-head M2 screws, and tighten evenly until seated. With a thin feeler gauge, or by eye from the side, confirm a small gap between each switch support and the board back, and that the board is not pre-bent. Press lightly on the board near a socket: the board back should come down onto the support below and the gap should return when you let go. If a post already touches the board, correct its height before tightening. Line up the mic soft ring with U6.
5. **Route, clamp, then lower the screen.** Hold the screen board up for now. Following the [wiring map](wiring-map.png), lay the 2, 8 and 4 wires flat in separate channels and tidy the left and right return bends. Glue down the lid with its three soft pads so it clamps the insulation jackets. Once the glue holds, set the screen board on the four soft rings, wire end to the right. Temporary locating pins from below can line up the holes; remove them before closing. The wire-clamp lid sits under the screen board and cannot be glued once the screen is in.
6. **Prepare the top shell.** Fit the side parts into the top shell from below: flange against the shoulder, switch body against the top. Check the cut edge and notch of the light-sensor keeper, then glue the three keepers firmly. Fit the 2u stabiliser and its wire, then clip the 15 switches into the plate from the front. Check the pins, both ends of the lever travel and the slack in the wires.
7. **Close the halves in parallel.** Control the gap between the two shells and tidy the side-part return wires. Keep the halves parallel to the panel and lower straight along the screw axis. Line up the encoder, the USB tongue and the 15 sockets, and press in evenly. If there is resistance, back off and check for bent pins, supports, the harness and the screen holes. Do not use the screws to force the switches in. Once the seam is flush, hold both halves and fit, from the bottom, the two M3 and the four M2.5 that also close the shell, alternating between them. Snug them all lightly first, then tighten evenly in a diagonal pattern so the glass is not stressed.
8. **Finish the outside parts.** Stick on the collar. Seat the knob's blind hole against the shaft end, then lightly tighten the set screw. Fit the keycaps and the four feet. Check that every key bottoms out and returns. Test turning, pressing, the slide switch, USB plug and unplug, audio pickup, all four edges of the screen, and covering the light sensor. When taking it apart, remove the knob first, and remember the top shell is still tied on by six jumper wires.

## Fit by fit, with measurement datums

### 01 Board and insulation

The production board's bounding box is 100 × 87.95 × 1.60. From the [KiCad file](../../../pcb/v2/out/keypad.kicad_pcb) the outline, 112 drill holes and 15 rounded-corner LED windows are rebuilt, and 118 footprints, 112 back-side B.CrtYd and 762 vias are read. Each outline is extruded downward as its full axis-aligned bounding rectangle. Depths are typ., e.g. hot-swap socket 2.30, key LED 1.60, diode 1.45, J1 solder area 3.36, U6 1.15. The rest are listed in `01_board.courtyard_bounds_xy_height_typ`. Back side to bottom shell is at least 0.40, U6 1.88, J1 outline 0.87. The protruding USB metal shell is checked separately.

H1 (−28.575, 19.05), H2 (28.575, 19.05), H3 (−28.575, −19.05), H4 (45.50, −21.00). Post OD 4.60. From the local board face to the top shell is 2.00; with head and washer fitted, 0.50 is left. At H2, the front-side D− and D+ copper edges are 1.825 and 2.325 from the hole centre. The metal head's radius of 1.90 reaches over D−, so the 0.30 insulating washer cannot be left out.

### 02 Switch supports

![15 support coordinates and board-back clearance](support-map.png)

Each socket has a post beside it. Top Ø2.2–2.6, root Ø4.2; the root widens only below back-side components. When the bottom shell is printed upright, layer lines on the 6° slope affect the post-top height. At rest the board is located only by the four M2 mounting posts H1–H4. The mounting face and the board back are both at Z = −3.60. The tops of the 15 switch supports are at Z = −3.70, a nominal 0.10 gap along the board normal, so the static contact area is 0. When a switch is pushed in, the board back deflects 0.10 locally at the support and meets the post top. The 15 supports give 70.076 mm² of projected bearing area in total. The real gap depends on print error and board warp. Post edges are at least 0.3749 from components, pads, LED windows, vias and the board edge. The farthest post centre is 7.733 from the midpoint of its two socket contacts. Coordinates, post heights, static gaps, projected areas and per-post margins are in `02_supports.locations`. This check covers where the supports land and the geometric path of pushing switches in at the same time. It does not simulate insertion force, board bending or pad peel strength.

### 03 Keys, LEDs and stabiliser

[Key section](section-keys.png). Pitch 19.05. MX hole 14.00 × 14.00, back relief 15.60, clip ledge 1.50 thick on all four sides. The switch body is taken as 13.90 typ., only 0.05 per side. SW14 also keeps a continuous 0.60-wide clip ledge. Stabiliser main hole 6.65 × 12.30, plus ear slots and a wire slot. Clip thickness 1.20, centres ±11.95, keycap stems ±11.938. Stabiliser housing to hole is at least 0.085. The Ø1.50 wire is enveloped with its axis at Y = −8.0 ± 0.1 relative to the key position and Z = −0.95 to +0.75 typ. It is at least 0.058 from the top shell, 0.30 from the board and 0.20 from the switch body. Measure the real wire swing.

From the [keycap notes](../../../docs/keycap-dimensions.md) and the [2u structure](../../keycap_2u.py): 1u base 18 × 18, top 11.5 × 14; 2u base 37.05 × 18, top 30.55 × 14. Edge height 10.00, centre about 9.50, top face moved back 1.50. Cross slot 1.35 × 4.20. 1u / 2u stem base height 2 / 1, wall 1.2 / 1.5. The original switch stack-up assumption is kept: at rest the lower edge is at Z = 10.10 and the edge top at 20.10. With 4.00 travel typ., a bottomed-out key is 3.10 from the panel. Cap interior to the fixed switch housing is at least 0.449. 1u to 1u and 1u to 2u are both at least 1.05. Keycaps to the knob's rotation envelope are at least 8.5625; for the 2u alone it is 27.6125. For every 0.1 the measured lower edge sits lower, the bottom-out margin drops by 0.1.

15 switch stems and 2 stabiliser sliders move through their full travel in simplified guide cavities, with a minimum margin of 0.30. The guide cavities are modelled typ.; the internal leaf and spring of any specific switch are not reproduced. The 15 LEDs are matched by board coordinates, each 5.08 in front of its switch. The 3.20 × 2.80 LED body is at least about 0.099 from its window. Choose south-facing switches with light-transmitting housings. LED numbering is reversed on the second row and the last row; SW14 goes with D15. When parts arrive, check whether the LED bodies stick up, the light windows, and how bright the 2u legend is.

### 04 Knob

[Knob section](section-knob.png). EC11E15244G1 / C370970: 24.50 from the board to the shaft end, the last 10 D-shaped, body height 4.50, press travel 0.50 ± 0.30. Shaft centre (32.5625, −23.125). The knob is a printable Ø30 × 18.10. Skirt to stop 15.70. The entry is Ø8.80, 6.40 deep, with a Ø6.28 D hole 9.30 deep above it; the flat is 1.64 from the centre. Checked against a Ø6 shaft, flat 1.50 from the shaft centre, bushing Ø7 × 7 and body 12.4 × 13.2 typ. The set-screw centre is 5.00 from the shaft end. 2.04 is left under the indicator groove.

The trim ring is 1.30 thick; with the 0.10 glue layer its top is at Z = 4.40. The skirt rests at Z = 6.80, a static gap of 2.40. Pressed by the maximum travel of 0.80, full rotation still leaves **1.60**, 0.50 more than required, and about 0.90 around the bushing. When parts arrive, measure the shaft end, shaft diameter, D flat, bushing and stop depth. The blind hole locates on the shaft end. If the static gap after assembly is under 1.90, 1.10 after maximum press is not guaranteed.

### 05 Screen

[Screen section](section-screen.png). Uses the 2.4-inch drawing dimensions of the HS24S010B in the [v2 layout](../../v2/layout.py). The older [screen-dimensions](../../../docs/screen-dimensions.md) records a different screen. Screen board 72.26 × 43 × 1.20, hole spacing 66.26 × 37, hole diameter Ø3.00 typ. Hole centres at X −35.75, 30.51 and Y 50.775, 87.775. Z = −4.10 to −2.90. The ledge spacing is 1.45, leaving 0.25 for the elastic ring. The clamping condition is: real board thickness plus compressed pad thickness equals 1.45. Adjust the pad thickness to the parts you receive so the screen board is not bent.

Glass 60.39 × 42.70, centre (−2.785, 69.275). At its maximum thickness of 2.50 it is still 0.40 from the top shell. The active area 48.96 × 36.72 and the window 52.96 × 40.72 are concentric at (0, 69.275), with 2.00 on each side. A further 55 × 36 × 1.60 typ. component envelope is kept clear on the back. The wire-clamp lid is 0.70 from this envelope. The two posts nearest the keys are only 0.70 from the board's rear edge; this was checked as a keep-out zone.

### 06 Harness and wire clamping

![Wiring from J2 to each part, with each wire's length](wiring-map.png)

J2 really has 15 holes, skipping numbers 3 and 13. 14 wires in total. **J2.12 is the live +3V3_LCD. Insulate it on its own and leave it unconnected. Do not run it on to CN1.9.** As the review found, check the real screen board's pins: the drawing differs between 9 holes and 10 pins. Only 1–8 are used here; FSO and FCS, if present, are left floating. CN1.1 is taken for now as (31.51, 80.775), pitch 2.54 along −Y, hole Ø1 typ. Remove the header, or choose a board without one. Never tie the two 3.3 V rails together.

| J2 | Signal, in pin order | Goes to |
| --- | --- | --- |
| 1, 2 | +3V3, ALS | Phototransistor; check polarity against the real part |
| 4, 5, 6, 7 | GND, +3V3_LCD, LCD_SCK, LCD_MOSI | CN1.1–4 |
| 8, 9, 10, 11 | LCD_RST, LCD_DC, LCD_CS, LCD_BL | CN1.5–8 |
| 12 | +3V3_LCD | **Leave unconnected** |
| 14, 15 | MIC_SW, GND | Slide switch common pin and one side pin; the other pin is left open |
| 16, 17 | STAT_LED_A, GND | Status LED anode, cathode |

- J2 solder joints: 1.25 kept clear below the board bottom, 0.70 above the board top. Screen end: 0.95 on the back, 0.60 on the front. The model assumes direct soldering. A module with a socket or an upright header needs the height check redone.
- The wire-clamp channel is at Y = 52. Its ends and dividers are centred at X = −16.4, −8.1, 15.7, 25.2. The three channels are 6.3, 21.8 and 7.5 wide inside. Channel floor Z = −9.75, wire centre −9.30, lid underside −8.40. Foam clamps the wires, and the lid is bonded to the wall tops with the 0.10 glue layer. Wires must not stack, and glue must not go on the wires.
- Each wire has its own Ø0.90 envelope. Minimum gaps: wire to wire 0.504, to dividers 0.608, to screen posts 0.552, to the two keep-out zones 0.614, to USB 3.947, to the shell wall near the seam 2.427. Wire ends touch their own solder joints, clamp pads and channel floor on purpose. Side-part insulated joints are at least 0.25 from the keepers and 0.322 from the bottom shell. Adjust the clamp pads to the real OD; thin wire must still be held firmly.
- The [wiring map](wiring-map.png) gives each wire's path length. The conductor envelope is Ø0.36, and the minimum bend radius at the path centre is estimated at 1.788 typ. Choose soft wire that meets the measured bend radius. Lay it out dry before cutting, and add strip and solder-tail length. The screen stays in the bottom shell; the six side-part wires fold back left and right. With the top shell lifted 20 along the normal, the length after the clamp is at least 28.116 more than the straight distance between the ends; for the screen wires when closed, at least 9.703 more. The extra length only checks the length condition. Real bending, springback and pull still need checking by hand. When taking it apart, do not pull the top shell straight off.

### 07 Light sensor

Left side (−40.4, 52.915). Ø3 body; flange taken as Ø3.8 × 0.5, total height 4.25, pin pitch 1.90 typ. The Ø8.2 light-shield tube is part of the top shell: bore Ø3.30, flange step Ø4.16, radial gap 0.18. Only a Ø2 viewing hole is left at the top, and the sensor tip sits 1.20 below it. The flange locates on the shoulder and is preloaded from below by a soft pad with holes and a 2-thick shaped keeper. The flange bottom is 0.45 above the screen board top. Keeper to screen board 0.30, to bottom shell 0.319. On the light version, confirm the tube wall does not let light through. If needed, add a thin black light block on the outside of the tube and the underside of the keeper, keeping the gaps above. Cover the outer hole to switch the screen and key-LED brightness, and check for light leaks.

### 08 Status LED

Right side (40.4, 52.915). The seat is built for the same Ø3 body and Ø3.8 flange upper limit as the light sensor. LED hole Ø3.30, LED tip 0.20 below the panel. A 2-thick round keeper and a soft pad hold the flange; pin holes Ø1.06. LED body to screen board 5.196, keeper to bottom shell 2.314. If the LED you get has no flange, add a matching stop ring or change the seat. Do not let it hang by its pins alone.

### 09 Slide switch

Right side (40.4, 68.275). SS-12 type, typ. body 3.5 × 8.6 × 3.5. Holder 3.9 × 9.0, 0.20 play per side. The bottom is held by the three-pin keeper and a soft pad. Lever 1.6 × 1.8 × 3, slot 3.2 × 7, travel 3, end centres at Y = 66.775 / 69.775. Lever top Z = 4.8, standing 1.8 above the panel. Over its full travel the lever is at least 0.80 from the slot. A Ø16 spherical fingertip touching the lever top from above and sweeping to both ends stays at least 1.948 from fixed structure. Lever height, position, actuation force and direction still need measuring. MIC_SW is a software signal on GP3; the microphone is always powered.

### 10 Microphone

U6 is on the back. The KiCad mic-hole centre (130.95, 57.275) converts to (−19.05, 42.725), with 0 offset from the panel hole. Board hole Ø0.50, top-shell hole Ø1.00. The ring pad sits on the board front, compressed from 1.00 to 0.80. A Ø0.49 test rod passes through the board, ring and top shell; the reported ~0.005 is the radial margin from the rod to the board hole. After assembly, check the pad has not squeezed into the mic hole, and test pickup.

### 11 USB-C

[Port section](section-usb.png). Right side, Y = 41. Metal shell centre Z = −5.28, enveloped as a full 8.94 × 3.26 × 11.70 block, mouth recessed 0.55. The top-shell opening is 9.40 × 3.70 and runs down through to the seam; the bottom-shell tongue fills the lower edge, with 0.20 side gap. Both paths, the socket lowered into the bottom shell and the top shell lowered along the screw axis, have a minimum gap of 0.22. Also checked: a continuous 45 convex-hull travel, and a 12.5 × 7 plug overmould stopping 0.20 outside the side wall. Measure the real socket's protrusion and the overmould with the cable fully inserted. Do not rely on prying the top shell open for clearance.

### 12 Shell closure and feet

The case has 6 screws. The two M3 at the front corners only close the shell; the other four M2.5 also hold the screen board. Lengths are in the [parts list](../../../docs/BOM.md). Front-corner screw centres (±49.025, −38.675), seating face under the head Z = −6.0695; screen front row −15.4, rear row −19.4. Remaining depth past the screw tip: 1.8695 at the front corners, 1.20 for the screen screws; blind-hole top skin 1.20 thick. The lowest screw head is 2.943 above the case bottom. Foot centres are in world coordinates of the bottom face without feet: X = ±38, Y = −24.540, 75.360. The full fastener specs are in the table above.

### 13 Debug holes

Push a thin probe in from the bottom shell along the board normal, in the same direction as the screws, tilted 6° from the desk's vertical. Depth in Z in the table is from the outer surface of the bottom shell to the target. Opening corner radius R0.85. All coordinates below are seen from above; when you turn the unit over to look at the bottom, mind the mirror image.

| Function | KiCad centre | Flat-coordinate centre | Opening | Depth | Min gap, Ø0.70 probe to hole edge |
| --- | --- | --- | --- | ---: | ---: |
| JP1 BOOT / GND | 179.405, 99.4125 | 29.405, 0.5875 | 4.4 × 3.2 | 12.445 | 1.20 |
| JP2 RUN / GND | 169.5625, 132.625 | 19.5625, −32.625 | 4.4 × 2.6 | 8.954 | 0.95 |
| TP1 SWCLK, TP2 SWDIO | 165.5625, 168.1625, shared Y = 137.125 | 16.8625, −37.125 | 5.4 × 2.2 | 8.481 | 0.75 |

The two pads of JP1 / JP2 sit 0.65 left and right of the centre. SWD targets at X = 15.5625, 18.1625. 2.10 is kept between the RESET and SWD windows. Probes are at least 0.93 from the outlines of other back-side components. The SWD window carries only the two signals; connect ground separately. Hole positions keep the board file's original decimal precision.

### 14 Printing and seams

- Top shell face down, bottom shell base on the bed; use the models as placed. Side wall nominal 3.55, blind-groove depth 0.70, thinnest main side wall 2.85. Base plate 3.40 thick, still 2.41 under the foot recesses. Front counterbore to outer edge at least 2.3445. The main body meets the 2 requirement. Functional thin areas are listed separately in `14_printability.exceptions`: MX ledge 1.50, stabiliser ledge 1.20, light-hole and switch top skin 1.20, self-tapping hole top skin 1.20, separate collar 1.30. The scale grooves are only on the small part.
- Front edge chamfered 45°. Eight blind grooves on each side, 1.85 wide and 8.40 high; check the short-span tops and chamfers in the slicer preview. The waistline steps 0.55 radially over 0.60 in height, a section about 42.51° from vertical. The tilt of the bottom shell makes the local overhangs differ front to back. Watch the outward side of the waistline, the USB tongue, the slanted posts and the counterbore ring shoulders.
- First check bridging over the shallow Ø10.4 foot recesses, the counterbore ring shoulder's maximum radial overhang of 1.40, the face-down lettering on the top shell, and the knob's Ø2.50 cross hole. If needed, add local supports or a brim only on outside areas that can be cleaned up. Keep them away from MX clips, blind holes, the sound hole and the sensor light paths. First-layer elephant's foot affects the Ø1 sound hole, the 14 mm square holes and the scale marks; calibrate for your own machine.
- The two shells meet at the world Z = 8.80 plane with a nominal face gap of 0; locally 0.20 per side at the USB tongue. There is no lip around the edge that has to be forced in. The trim-ring glue thickness is counted in the knob clearance. No slicing, real printing, shrink compensation or strength testing has been done.

## Colour changes for the two colour schemes

The bottom shell changes colour by world Z. The layer-number examples below use 0.20 for the first layer and every other layer, counting from layer 1. The change happens after the current height is finished and before the next layer starts. With variable layer height or a different first layer, place the changes at the real boundaries. The top shell and the separate parts each get their own colour. The colour codes follow Cadabra; filament, gloss, lettering fill and screen brightness need comparing against real samples.

| Bottom-shell range | Layer example | Dark | Snowball light |
| --- | --- | --- | --- |
| 0–2.00, foot edge | 1–10 | `#0F0D1C` | `#9E52F2` |
| 2.00–6.20, main body | 11–31 | `#18152B` | `#546BFA` |
| 6.20–7.00, waistline | 32–35 | `#47A3FB` | `#47A3FB` |
| 7.00–8.80, below the seam | 36–44 | `#546BFA` | `#47A3FB` continued |
| Above 8.80, USB tongue and inner posts | 45 to end | `#18152B` | `#FBFAFF` |

Dark changes at **2.00, 6.20, 7.00, 8.80**. Light changes at **2.00, 6.20, 8.80**; seen from the side, going down, it runs sky blue, indigo, purple. Neither scheme changes any geometry.

| Separate part or surface | Dark | Snowball light |
| --- | --- | --- |
| Top shell, full height | `#18152B` | `#FBFAFF` |
| Knob, full height | `#5E5A78` | `#D4DAFE` |
| Collar, full height | `#9E52F2` | `#9E52F2` |
| Knob indicator groove fill | `#F7C548` | `#E09A1F` |
| Panel engraved-lettering fill | `#AAA5C7` | `#546BFA` |
| Lever finish | `#F7C548` | `#F7C548` |
| Keepers and wire-clamp lid | Opaque dark | Opaque dark |

### Keycap colours

Each cell gives the cap colour, then the legend colour. The talk key has a white sound wave. When adding labels or fill, keep the light-transmitting area open.

| Key | Legend | Dark | Snowball light |
| --- | --- | --- | --- |
| SW1–4 | 1, 2, 3, 4 | `#211D38` / `#EFEDFA` | `#FFFFFF` / `#17142B` |
| SW5 | esc | `#F7C548` / `#0F0D1C` | `#F7C548` / `#17142B` |
| SW6–9 | 5, 6, 7, 8 | `#211D38` / `#EFEDFA` | `#FFFFFF` / `#17142B` |
| SW10 | Interrupt | `#5E5A78` / `#FFFFFF` | `#D1E8FE` / `#17142B` |
| SW11 | Approve | `#47A3FB` / `#0F0D1C` | `#47A3FB` / `#17142B` |
| SW12 | Deny | `#9E52F2` / `#FFFFFF` | `#E7D4FC` / `#17142B` |
| SW13 | Next | `#5E5A78` / `#FFFFFF` | `#D4DAFE` / `#17142B` |
| SW14 | Talk 2u | `#546BFA` / `#FFFFFF` | `#6A5CF5` / `#FFFFFF` |
| SW15 | Enter | `#6A5CF5` / `#FFFFFF` | `#E7D4FC` / `#17142B` |

## First-article test fit and incoming checks

The five test pieces in [fit-test/](print/fit-test/) are cut straight from the final models. They are optional jigs; the finished unit does not need them. Print them with the same orientation, material, layer height and hole compensation as the final parts.

| Test piece | What to check |
| --- | --- |
| [Adjacent 2u and 1u](print/fit-test/keys_top.stl) | Measure the 14 mm square hole and the 1.50 clip ledge. Try insertion, removal and return, the full stabiliser wire swing, the real lower edge of a fitted keycap, total switch travel and the LED position. If anything interferes, first compensate the holes from your measurements, and keep the clip thickness |
| [Front-left screen corner, top piece](print/fit-test/screen_top.stl) + [bottom piece](print/fit-test/screen_bottom.stl) | Use the final light-sensor keeper and an M2.5 × 16. First try clamping with a 1.20 shim of even thickness, and check the hole sizes, flange, pins, joints and soft-ring compression. Then measure the screen board thickness, the highest point of the glass, hole spacing, active area, back-side components and the CN1 layout |
| [USB top piece](print/fit-test/usb_top.stl) + [bottom piece](print/fit-test/usb_bottom.stl) | Line up the cut faces the same way and move along the screw normal. Measure the real socket's outer width and height, its centre height above the board bottom, protrusion, the printed opening and the tongue side gap. Then measure the plug overmould |
| Final small parts, bought parts and the board | Measure the EC11 shaft end and D flat, the bushing, press travel and the knob's blind hole. Measure each part: head diameter, head height, screw length, washer thickness, wire OD and bend radius, and the outlines of the SS-12 and the two 3 mm parts. Check that the 4 M2 mounting posts are coplanar, the 15 support gaps, solder-joint protrusion, pin trimming, the feet and debug-probe length |

## How to read the check data

[check.json](check.json) uses `01_board` to `14_printability`, matching the task list. The production board's SHA-256, each back-side component's extent and depth, each support, each jumper wire's XYZ, the fastener positions and every STL's hash can all be traced. You can regenerate it with the [local reproduction steps](../README.md).

- `intersections_mm3` and `clearance_mm` record solid overlap volume and shortest Euclidean distance. The largest unintended overlap is 0, with a volume threshold of 0.00001 mm³. At mating faces (seats, M2 mounting-post tops, the plate, soft pads, wire terminals, clamped wires and the seam) the target is 0. Threads are checked as self-tapping pilot holes and clearance gauges. Where the thread bites into the material it counts as designed engagement; thread deformation is not simulated.
- `sweeps` puts two parts in the screw frame, moves them apart along +Z and then closes them along −Z. At the vertices of the projected overlap polygons of facing triangles it finds the minimum signed axial distance, over the whole translation. A negative value beyond 0.00001 is an error. When the projections do not intersect, the value is null and a separate field `disjoint_projections` is true. Axial distance and the real lateral minimum gap are reported separately. For example: when the board goes into the bottom shell, the final axial gap to the M2 mounting posts is 0 and still 0.10 to the switch supports; back-side components have 1.05 axial margin going into the shell, USB 0.22; the top shell to the screwed-down board is 0.50. When the full set of MX switches goes into the board, the switch bottoms sit flush and the locating pins are at least about 0.100 from the hole edges.
- `print` and `optional_fit_tests` store, after read-back, watertightness, solid count, degenerate and duplicate faces, volume and bounding box. `stl_inspection` inverse-transforms the real output and re-measures 201 items with rays; the largest difference is 0.000003 mm. In the CAD, switch housings, solder, LEDs, bushings, component heights and compressed pads use nominal envelopes. The assembly check does not replace tolerance stack-up, insertion force, long-term bonding, heat distortion, illuminance or acoustic tests.
