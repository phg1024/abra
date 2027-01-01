#!/usr/bin/env python3
"""Builds the keypad's bitmap fonts for Chinese (and, for the tab strip, Latin too), 1-bit with FreeType's monochrome
rendering: every GB2312 character (6763 hanzi + full-width punctuation and symbols) plus a few extras, leaving out
what a font does not have. The keypad draws into an 8-bit canvas, so text is 1-bit anyway.

  python3 firmware/tools/cjkfont.py /path/to/NotoSansSC[wght].ttf
      -> firmware/agentkeypad/cjk_fonts.h: SC16, SC22B (Noto Sans SC 400 / 700; SC22B is the start-up title's)
  python3 firmware/tools/cjkfont.py FONT --one NAME PX [--ascii] [--asc N]
      -> firmware/agentkeypad/cjk_<name>.h: one font. --ascii adds ' '..'~', for a font that also draws the Latin
         text (the firmware's MixFont with no Latin font). In use (user, 2026-11-29):
           fusion-pixel-12px-proportional-zh_hans.otf --one FP12 12 --ascii   tab strip   (Fusion Pixel, OFL 1.1)
           wenquanyi_12pt.pcf --one WQ16 16                                       body, titles (WenQuanYi Bitmap Song)
  For the v2 board (16 MB flash, a 16-bit canvas): --bpp 4 writes 4-bit coverage (smooth edges, blended into
  whatever is under the text), --weight W picks a variable font's weight, --ascii-only ' '..'~' alone. In use (12-26):
           NotoSansSC[wght].ttf --one N20 20 --ascii --weight 400 --bpp 4     body
           NotoSansSC[wght].ttf --one N20B 20 --ascii --weight 700 --bpp 4    bold body text, headings, title bars
           NotoSansSC[wght].ttf --one N28B 28 --ascii --weight 700 --bpp 4    titles
           NotoSansSC[wght].ttf --one N15 15 --ascii --weight 500 --bpp 4     card text, footers
           NotoSansSC[wght].ttf --one N17B 17 --ascii --weight 700 --bpp 4    card names, choices, key labels
           JetBrainsMono-Regular.ttf --one JM18 18 --ascii-only --bpp 4        commands and code (Latin; Chinese in N20)
The font files are not in the repo: google/fonts ofl/notosanssc (17.8 MB); github.com/TakWolf/fusion-pixel-font
releases (v2026.11.10, 12px proportional, the .otf.woff2 converted to .otf with fontTools); sourceforge wqy
wqy-bitmapsong-pcf-1.0.0-RC1. Licences: firmware/agentkeypad/fonts-licences/.

Format (drawn by firmware: CJKFont / mixDraw): codes[] sorted, one CJKGlyph per code, bitmaps MSB first with each
row padded to a byte (what LovyanGFX's drawBitmap wants); with --bpp 4, two pixels a byte (high nibble first, 0 =
empty, 15 = full), each row padded to a byte.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = Path(sys.argv[1])
EXTRA = "→←↑↓…—–·‘’“”•™©®°×÷±≤≥≠≈∞✓✗"


def charset(ascii_too=False, ascii_only=False):
    if ascii_only:
        return [chr(c) for c in range(0x20, 0x7F)]
    cs = set()
    for hi in range(0xA1, 0xF8):
        for lo in range(0xA1, 0xFF):
            try:
                cs.add(bytes([hi, lo]).decode("gb2312"))
            except UnicodeDecodeError:
                pass
    cs |= set(EXTRA)
    cs = {c for c in cs if 0x80 <= ord(c) <= 0xFFFF}
    if ascii_too:
        cs |= {chr(c) for c in range(0x20, 0x7F)}
    return sorted(cs)


def render(font, px, ch, bpp=1):
    img = Image.new("1" if bpp == 1 else "L", (px * 3, px * 3), 0)
    d = ImageDraw.Draw(img)
    d.fontmode = "1" if bpp == 1 else "L"
    d.text((px, 2 * px), ch, font=font, fill=1 if bpp == 1 else 255, anchor="ls")
    return img


def has_glyph(font, px):
    """A test for 'the font has this character': its cmap when fontTools can read the file, else (bitmap fonts such
    as PCF) a rendering that differs from a private-use code point's, which every font lacks."""
    try:
        from fontTools.ttLib import TTFont
        cmap = TTFont(str(FONT)).getBestCmap()
        return lambda ch: ord(ch) in cmap
    except Exception:
        missing = render(font, px, "").tobytes(), round(font.getlength(""))
        return lambda ch: ch == " " or (render(font, px, ch).tobytes(), round(font.getlength(ch))) != missing


def build(name, px, weight, chars, label, bpp=1):
    font = ImageFont.truetype(str(FONT), px)
    if weight:
        try:
            font.set_variation_by_axes([weight])
        except OSError:
            pass                                 # a static font: its own weight
    has = has_glyph(font, px)
    codes, glyphs, bits = [], [], bytearray()
    for ch in chars:
        if not has(ch):
            continue                             # not in the font: the firmware leaves a gap
        img = render(font, px, ch, bpp)
        ox, oy = px, 2 * px
        box = img.getbbox()
        adv = round(font.getlength(ch))
        if box is None:                          # a space
            codes.append(ord(ch))
            glyphs.append((len(bits), 0, 0, adv, 0, 0))
            continue
        l, t, r, b = box
        w, h = r - l, b - t
        start = len(bits)
        p = img.load()
        for y in range(t, b):
            if bpp == 4:
                row = [round(p[x, y] * 15 / 255) for x in range(l, r)] + [0]
                bits += bytes((row[i] << 4) | row[i + 1] for i in range(0, w, 2))
                continue
            row = 0
            for x in range(l, r):
                row = (row << 1) | (1 if p[x, y] else 0)
            nb = (w + 7) // 8
            row <<= nb * 8 - w
            bits += row.to_bytes(nb, "big")
        codes.append(ord(ch))
        glyphs.append((start, w, h, adv, l - ox, t - oy))
    out = [f"// {name}: {label}, {px} px, {bpp}-bit, {len(codes)} glyphs, {len(bits)} bytes of bitmaps"]
    out.append(f"static const uint16_t {name}_codes[] = {{")
    for i in range(0, len(codes), 16):
        out.append("  " + ", ".join(f"0x{c:04X}" for c in codes[i:i + 16]) + ",")
    out.append("};")
    out.append(f"static const CJKGlyph {name}_glyphs[] = {{")
    for i in range(0, len(glyphs), 6):
        out.append("  " + " ".join("{%d,%d,%d,%d,%d,%d}," % g for g in glyphs[i:i + 6]))
    out.append("};")
    out.append(f"static const uint8_t {name}_bits[] = {{")
    for i in range(0, len(bits), 32):
        out.append("  " + ",".join(str(v) for v in bits[i:i + 32]) + ",")
    out.append("};")
    out.append(f"static const CJKFont {name} = {{{name}_codes, {name}_glyphs, {name}_bits, {len(codes)}, {px}"
               + (f", {bpp}}};" if bpp != 1 else "};"))
    print(name, len(codes), "glyphs", len(bits) + len(codes) * 10, "bytes")
    return "\n".join(out)


if "--one" in sys.argv:
    k = sys.argv.index("--one")
    name, px = sys.argv[k + 1], int(sys.argv[k + 2])
    opt = lambda flag, d: int(sys.argv[sys.argv.index(flag) + 1]) if flag in sys.argv else d
    weight, bpp = opt("--weight", None), opt("--bpp", 1)
    label = ImageFont.truetype(str(FONT), px).getname()
    label = " ".join(x for x in label if x) + (f" weight {weight}" if weight else "")
    dst = ROOT / "agentkeypad" / f"cjk_{name.lower()}.h"
    dst.write_text("\n\n".join([f"// Generated by firmware/tools/cjkfont.py from {FONT.name} (licence: fonts-licences/).",
                                "// Do not edit by hand.", "#pragma once",
                                build(name, px, weight, charset("--ascii" in sys.argv, "--ascii-only" in sys.argv),
                                      label, bpp)]) + "\n")
    print(dst, dst.stat().st_size, "bytes of source")
    sys.exit(0)

chars = charset()
parts = ["// Generated by firmware/tools/cjkfont.py from Noto Sans SC (SIL Open Font License 1.1: OFL-NotoSansSC.txt).",
         "// Do not edit by hand.", "#pragma once", ""]
parts.append(build("SC16", 16, 400, chars, "Noto Sans SC weight 400"))
parts.append(build("SC22B", 22, 700, chars, "Noto Sans SC weight 700"))
dst = ROOT / "agentkeypad" / "cjk_fonts.h"
dst.write_text("\n\n".join(parts) + "\n")
print(dst, dst.stat().st_size, "bytes of source")
