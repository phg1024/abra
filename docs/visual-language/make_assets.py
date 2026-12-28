#!/usr/bin/env python3
"""Abra's logo in every size, from one geometry (docs/visual-language.md). Writes, next to this file:
logo.svg, logo-<n>.png (16..1024, the tile alone), app-icon-1024.png (the tile on Apple's icon grid),
menubar-template.png / @2x (black on clear, for the menu bar), and app/Abra/AppIcon.icns (iconutil).
Run: python3 docs/visual-language/make_assets.py   (needs Pillow)"""
import os, shutil, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

def hx(h): return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
NIGHT, SCREEN, EDGE = hx('121016'), hx('0B0E1C'), hx('2E2B36')
LIGHTS = [hx('FF9600'), hx('3D8BFF'), hx('A066FF'), hx('FF5A2A'), hx('5E5B68'), hx('FF9600')]   # amber blue violet / red-orange idle amber
SPOTS = [(17, 39), (32, 39), (47, 39), (17, 52), (32, 52), (47, 52)]

def tile(n, glow=None):
    """the logo on its 64-unit grid: tile r16, screen 10,10 44x18 r4, lights r5; drawn 4x and scaled down"""
    k = 4; S = n * k; s = S / 64
    glow = n >= 64 if glow is None else glow
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, S - 1, S - 1], 16 * s, fill=NIGHT)
    d.rounded_rectangle([10 * s, 10 * s, 54 * s, 28 * s], 4 * s, fill=SCREEN, outline=EDGE if n >= 64 else None, width=max(1, int(.6 * s)))
    if glow:
        gl = Image.new('RGBA', (S, S), (0, 0, 0, 0)); gd = ImageDraw.Draw(gl)
        for (x, y), c in zip(SPOTS, LIGHTS):
            if c == LIGHTS[4]: continue          # the idle light does not shine
            gd.ellipse([(x - 8) * s, (y - 8) * s, (x + 8) * s, (y + 8) * s], fill=c + (150,))
        gl = gl.filter(ImageFilter.GaussianBlur(3.2 * s))
        mask = Image.new('L', (S, S), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], 16 * s, fill=255)
        im.paste(Image.alpha_composite(im, gl), (0, 0), mask); d = ImageDraw.Draw(im)
    for (x, y), c in zip(SPOTS, LIGHTS):
        d.ellipse([(x - 5) * s, (y - 5) * s, (x + 5) * s, (y + 5) * s], fill=c)
        if n >= 128:                            # a small highlight: the light is a lit LED, not a dot
            d.ellipse([(x - 2.6) * s, (y - 3.4) * s, (x + .2) * s, (y - 1.2) * s], fill=(255, 255, 255, 45))
    return im.resize((n, n), Image.LANCZOS)

def app_icon():
    """the tile on Apple's macOS icon grid: 824 of 1024, centred, with a soft shadow"""
    canvas = Image.new('RGBA', (1024, 1024), (0, 0, 0, 0))
    t = tile(824)
    sh = Image.new('RGBA', (1024, 1024), (0, 0, 0, 0))
    m = Image.new('L', (824, 824), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, 823, 823], 206, fill=110)
    sh.paste((0, 0, 0, 255), (100, 112), m); sh = sh.filter(ImageFilter.GaussianBlur(14))
    canvas = Image.alpha_composite(canvas, sh); canvas.alpha_composite(t, (100, 100))
    return canvas

def menubar(n):
    """menu bar template: the outline of the screen and the six lights, black on clear (macOS tints it)"""
    k = 8; S = n * k; s = S / 64
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([6 * s, 8 * s, 58 * s, 30 * s], 5 * s, outline=(0, 0, 0, 255), width=int(5 * s))
    for x, y in SPOTS:
        d.ellipse([(x - 6) * s, (y - 6) * s + 2 * s, (x + 6) * s, (y + 6) * s + 2 * s], fill=(0, 0, 0, 255))
    return im.resize((n, n), Image.LANCZOS)

def svg():
    halos = ''.join(f'<radialGradient id="g{i}"><stop offset="0" stop-color="#{c[0]:02X}{c[1]:02X}{c[2]:02X}" stop-opacity=".6"/>'
                    f'<stop offset="1" stop-color="#{c[0]:02X}{c[1]:02X}{c[2]:02X}" stop-opacity="0"/></radialGradient>'
                    for i, c in enumerate(LIGHTS))
    glow = ''.join(f'<circle cx="{x}" cy="{y}" r="10" fill="url(#g{i})"/>' for i, (x, y) in enumerate(SPOTS) if i != 4)
    dots = ''.join(f'<circle cx="{x}" cy="{y}" r="5" fill="#{c[0]:02X}{c[1]:02X}{c[2]:02X}"/>' for (x, y), c in zip(SPOTS, LIGHTS))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs>{halos}<clipPath id="t"><rect width="64" height="64" rx="16"/></clipPath></defs>'
            f'<rect width="64" height="64" rx="16" fill="#121016"/><g clip-path="url(#t)">{glow}</g>'
            f'<rect x="10" y="10" width="44" height="18" rx="4" fill="#0B0E1C" stroke="#2E2B36" stroke-width=".6"/>{dots}</svg>\n')

if __name__ == '__main__':
    (HERE / 'logo.svg').write_text(svg())
    for n in (16, 32, 64, 128, 256, 512, 1024):
        tile(n).save(HERE / f'logo-{n}.png')
    app_icon().save(HERE / 'app-icon-1024.png')
    menubar(18).save(HERE / 'menubar-template.png'); menubar(36).save(HERE / 'menubar-template@2x.png')
    if shutil.which('iconutil'):
        iset = Path(os.environ.get('TMPDIR', '/tmp')) / 'Abra.iconset'
        shutil.rmtree(iset, ignore_errors=True); iset.mkdir()
        big = app_icon()
        for n in (16, 32, 128, 256, 512):
            big.resize((n, n), Image.LANCZOS).save(iset / f'icon_{n}x{n}.png')
            big.resize((2 * n, 2 * n), Image.LANCZOS).save(iset / f'icon_{n}x{n}@2x.png')
        subprocess.run(['iconutil', '-c', 'icns', str(iset), '-o', str(REPO / 'app/Abra/AppIcon.icns')], check=True)
    print('ok')
