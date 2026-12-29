# Keycaps: measured dimensions

[中文](keycap-dimensions.zh.md)

**Shape final (user, 2026-11-23).** Stem socket: #3 of the fit test, 1.35 × 4.20 (user, 2026-11-23).

Measured on the user's existing 1u keycaps, to make the printed 2u keycap match. Only measured numbers here.

| | mm |
|---|---|
| 1u bottom edge | 18 × 18 |
| 1u top face | 11.5 left-right × 14 front-back |
| Wall (printed 2u) | 1.5 (user, 2026-11-23) |
| Height, bottom edge to top | 10 at the left and right edges (front view, set by the user), about 9.5 in the middle of the dish |
| Sloped faces (front / back) | about 9.5 / 9: the front slopes more, so the top sits toward the back: 1.5 (user) |
| Top | dished left-right: high at the left and right edges, low in the middle; depth not measured (0.5 assumed) |
| Cross boss bottom above the bottom edge | about 2 (printed 2u: 1.0, user 2026-11-23) |
| Cross boss position, seen from above | at the centre (user, 2026-11-23; was 1 toward the front) |

Not measured yet: dish depth.

Stem socket fit: printed test (cad/keycap_stem_test.py), socket #3 (1.35 × 4.20) fits best on the user's switches (user, 2026-11-23).

## Two-part 2u (user, 2026-11-23)

The upright one-piece print came out with rough sockets (printed opening-down onto supports) while the coupon's
sockets (opening-up on the bed) were clean. So the 2u is two parts (cad/keycap_2u.py):

- shell: prints upright like the first version (dished top, white + black icon), no bosses; two pairs of small bumps
  on the front and back walls;
- stem plate (keycap_2u_stems.stl): a 1.6 mm plate with the three cross sockets, printed plate-down / sockets-up like
  the coupon; flipped and pushed up into the shell until it touches the inside of the top, where the bumps click under
  it (about 0.2 mm hold; a drop of glue if it is loose). Socket mouths stay 1 mm above the bottom edge, depth 4.

