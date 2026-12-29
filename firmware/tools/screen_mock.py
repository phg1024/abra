#!/usr/bin/env python3
"""Pixel mock of the keypad's 480x320 screen, to look at a UI change before flashing it (user, 2026-11-29).

It draws what drawUI() in firmware/agentkeypad/agentkeypad.ino draws, with the firmware's own fonts: the bitmap
fonts in firmware/agentkeypad/cjk_*.h and LovyanGFX's GFX Latin fonts, colours through RGB332 like the 8-bit canvas.
The layout below is a port of the firmware's: change both together.

  python3 firmware/tools/screen_mock.py                    sample sessions -> docs/screen-mock/screen.png
  python3 firmware/tools/screen_mock.py --live --sel 3     the daemon's sessions now, 3rd selected
  python3 firmware/tools/screen_mock.py STATE.json -o out.png --sel 8 --first 2 --scale 3

STATE.json has the keypad's state message: {"s": [{"n", "st", "name", "u", "rid", "w", "tool", "sum", "msg", "p"}]}
(see keypadState() in app/Abra/Sources/AgentDeck/Deck.swift), optionally "sel" (a position, 1-based), "first" (the first tab shown, as
after a drag), "online" and "toast". --live builds it from the daemon's /state the way keypad_state() does.
"""
import argparse
import json
import re
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
KP = ROOT / "firmware/agentkeypad"
GFX = Path.home() / "Documents/Arduino/libraries/LovyanGFX/src/lgfx/Fonts"

# ---- firmware constants (agentkeypad.ino) ----
S_BG, S_TAB, S_TEXT, S_BODY, S_MUTED = 0x000000, 0x000000, 0xFFFFFF, 0xD2D2D2, 0x969696
S_LINE, S_TRACK, S_BAR, S_TOAST = 0x323232, 0x303030, 0x787878, 0x1E1E1E
S_PERM, S_WORK, S_DONE, S_ERR, S_IDLE = 0xFF8C00, 0x3C82FF, 0x28C85A, 0xF03C3C, 0x787878
S_TOOL, S_LINK, S_NOMAC = 0xE6C07B, 0x288C46, 0xC878FF
TAB_H, PAGE_Y, FOOT_Y = 44, 52, 294
TAB_VIS, TAB_ARROW = 6, 18
CODE_TOOLS = {"Bash", "Edit", "MultiEdit", "Write", "Read", "NotebookEdit", "Grep", "Glob"}


# ---- fonts ----
def _array(src, name):
    return re.search(re.escape(name) + r"\[\]\s*(?:PROGMEM\s*)?=\s*\{(.*?)\};", src, re.S).group(1)


def cjk_font(header, name):
    src = (KP / header).read_text()
    codes = [int(v, 16) for v in re.findall(r"0x[0-9A-F]+", _array(src, f"{name}_codes"))]
    glyphs = [tuple(map(int, g)) for g in re.findall(r"\{(-?\d+),(-?\d+),(-?\d+),(-?\d+),(-?\d+),(-?\d+)\}",
                                                       _array(src, f"{name}_glyphs"))]
    bits = bytes(int(v) for v in re.findall(r"\d+", _array(src, f"{name}_bits")))
    m = re.search(rf"CJKFont {name} = \{{[^}}]*?, (\d+)\}};", src)
    return {"map": dict(zip(codes, glyphs)), "bits": bits, "px": int(m.group(1)) if m else 16}


def gfx_font(path, name):
    src = re.sub(r"//[^\n]*", "", (GFX / path).read_text())
    bits = bytes(int(v, 16) for v in re.findall(r"0x[0-9A-Fa-f]+", _array(src, f"{name}Bitmaps")))
    glyphs = [tuple(map(int, g)) for g in re.findall(
        r"\{\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+)\s*\}", _array(src, f"{name}Glyphs"))]
    return {"glyphs": glyphs, "bits": bits}


class MixFont:
    def __init__(self, lat, cjk, asc):
        self.lat, self.cjk, self.asc = lat, cjk, asc


def load_fonts():
    wq16, fp12 = cjk_font("cjk_wq16.h", "WQ16"), cjk_font("cjk_fp12.h", "FP12")
    sc22 = cjk_font("cjk_fonts.h", "SC22B")
    return {
        "TITLE": MixFont(gfx_font("GFXFF/FreeSansBold12pt7b.h", "FreeSansBold12pt7b"), sc22, 21),
        "BODY": MixFont(gfx_font("GFXFF/FreeSans9pt7b.h", "FreeSans9pt7b"), wq16, 15),
        "BOLD": MixFont(gfx_font("GFXFF/FreeSansBold9pt7b.h", "FreeSansBold9pt7b"), wq16, 15),
        "MONO": MixFont(gfx_font("GFXFF/FreeMono9pt7b.h", "FreeMono9pt7b"), wq16, 15),
        "TAB": MixFont(None, fp12, 10),
    }


# ---- drawing (the firmware's 8-bit canvas) ----
def rgb332(c):
    r, g, b = c >> 16, (c >> 8) & 255, c & 255
    return ((r >> 5) * 255 // 7, (g >> 5) * 255 // 7, (b >> 6) * 255 // 3)


class Canvas:
    def __init__(self):
        self.im = Image.new("RGB", (480, 320), rgb332(S_BG))
        self.px = self.im.load()
        self.clip = (0, 0, 480, 320)

    def set(self, x, y, c):
        x0, y0, x1, y1 = self.clip
        if x0 <= x < x1 and y0 <= y < y1:
            self.px[x, y] = c

    def rect(self, x, y, w, h, c):
        c = rgb332(c)
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.set(xx, yy, c)

    def circle(self, cx, cy, r, c):
        c = rgb332(c)
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                if (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r:
                    self.set(xx, yy, c)

    def triangle(self, a, b, c3, c):
        c = rgb332(c)
        pts = (a, b, c3)
        def side(p, q, r):
            return (p[0] - r[0]) * (q[1] - r[1]) - (q[0] - r[0]) * (p[1] - r[1])
        for yy in range(min(p[1] for p in pts), max(p[1] for p in pts) + 1):
            for xx in range(min(p[0] for p in pts), max(p[0] for p in pts) + 1):
                d = (side((xx, yy), a, b), side((xx, yy), b, c3), side((xx, yy), c3, a))
                if not (min(d) < 0 < max(d)):
                    self.set(xx, yy, c)


def _latin(ch, f):
    return f.lat is not None and ord(ch) < 0x80


def width(s, f):
    w = 0
    for ch in s:
        if _latin(ch, f):
            if 0x20 <= ord(ch) <= 0x7E:
                w += f.lat["glyphs"][ord(ch) - 0x20][3]
        else:
            g = f.cjk["map"].get(ord(ch))
            w += g[3] if g else f.cjk["px"] // 2
    return w


def draw(cv, s, x, y, f, color):
    c, base = rgb332(color), y + f.asc
    for ch in s:
        if _latin(ch, f):
            if not 0x20 <= ord(ch) <= 0x7E:
                continue
            off, w, h, adv, xo, yo = f.lat["glyphs"][ord(ch) - 0x20]
            for k in range(w * h):
                if f.lat["bits"][off + k // 8] & (0x80 >> (k % 8)):
                    cv.set(x + xo + k % w, base + yo + k // w, c)
            x += adv
            continue
        g = f.cjk["map"].get(ord(ch))
        if not g:
            x += f.cjk["px"] // 2                   # not in the font: a gap
            continue
        off, w, h, adv, xo, yo = g
        nb = (w + 7) // 8
        for yy in range(h):
            for xx in range(w):
                if f.cjk["bits"][off + yy * nb + xx // 8] & (0x80 >> (xx % 8)):
                    cv.set(x + xo + xx, base + yo + yy, c)
        x += adv
    return x


# ---- text helpers (ports of the firmware's) ----
def short_name(name):
    cuts = [i for i in (name.find(":"), name.find("：")) if i >= 0]
    return (name[:min(cuts)] if cuts and min(cuts) > 0 else name).strip()


def fit_text(s, f, max_w):
    while s and width(s, f) > max_w:
        s = s[:-1]
    return s.strip()


def two_lines(s, f, w1, w2):
    if width(s, f) <= w1:
        return s, ""
    cut, space = 0, -1
    for i, ch in enumerate(s):
        if width(s[:i + 1], f) > w1:
            break
        cut = i + 1
        if ch == " " and i > 1:
            space = i
    if space > 0 and cut < len(s) and s[cut] != " ":
        cut = space
    cut = cut or 1
    return s[:cut].strip(), fit_text(s[cut:], f, w2)


def draw_wrapped(cv, text, x, y, w, line_h, max_y, f, color, all_lines=False):
    line, i = "", 0
    def emit(l, ly):
        if ly < max_y:
            draw(cv, l, x, ly, f, color)
    while i < len(text) and (all_lines or y + line_h <= max_y):
        ch = text[i]
        i += 1
        if ch == "\n":
            emit(line, y)
            y += line_h
            line = ""
        elif width(line + ch, f) > w:
            rest = ch
            if ord(ch) < 0x80 and ch != " ":       # inside a Latin word: break at the last space, if it fits a line
                sp = line.rfind(" ")
                if sp > 0 and all(ord(c) < 0x80 for c in line[sp + 1:]) and width(line[sp + 1:] + ch, f) <= w:
                    rest, line = line[sp + 1:] + ch, line[:sp]
            emit(line, y)
            y += line_h
            line = "" if rest == " " else rest
        else:
            line += ch
    if line and (all_lines or y + line_h <= max_y):
        emit(line, y)
        y += line_h
    return y


def state_rgb(st):
    return {"perm": S_PERM, "work": S_WORK, "done": S_DONE, "err": S_ERR}.get(st, S_IDLE)


def state_name(s):
    if s["st"] == "perm":
        return "Approve?" if s.get("w") else "Ask (app)"
    return {"work": "Working", "err": "Error"}.get(s["st"], ("Done, new" if s.get("u") else "Done")
                                                   if s["st"] == "done" else "Idle")


# ---- the screen (drawTabs / drawUI) ----
def tab_rect(i, n, first):
    if n <= TAB_VIS:
        w = 480 // max(1, n)
        return i * w, w, True
    w = (480 - 2 * TAB_ARROW) // TAB_VIS
    x = TAB_ARROW + (480 - 2 * TAB_ARROW - TAB_VIS * w) // 2 + (i - first) * w
    return x, w, first <= i < first + TAB_VIS


def dim(c, k=0.5):
    return (int((c >> 16) * k) << 16) | (int(((c >> 8) & 255) * k) << 8) | int((c & 255) * k)


# TAB_STYLE: how the selected tab stands out (for trying designs; the firmware has one of them)
#   "fill"  selected filled with its state colour, the others black with the name and a bar in theirs (0.30)
#   "grey"  as "fill", the others' names grey (their bars keep the state colour)
#   "dim"   as "fill", the others' names and bars in half their state colour
#   "frame" as "grey", and the page framed in the selected tab's colour, joined to the tab like a folder
TAB_STYLE = "fill"


def draw_tabs(cv, F, slots, sel, first):
    n = len(slots)
    for i, s in enumerate(slots):
        x, w, shown = tab_rect(i, n, first)
        if not shown:
            continue
        on, sc = i == sel, state_rgb(s["st"])
        bar = dim(sc) if TAB_STYLE == "dim" else sc
        frame = TAB_STYLE == "frame"
        cv.rect(x + 1, 0, w - 2, TAB_H + (2 if on and frame else 0), sc if on else S_TAB)
        if not on and not frame:
            cv.rect(x + 1, TAB_H - 4, w - 2, 4, bar)
        if not on and frame:
            cv.rect(x + 1, TAB_H - 8, w - 2, 3, sc)
        tc = 0 if on else {"grey": S_MUTED, "frame": S_MUTED, "dim": dim(sc)}.get(TAB_STYLE, sc)
        l1, l2 = two_lines(f"{i + 1} {short_name(s['name'])}", F["TAB"], w - 16, w - 6)
        lh = 13
        ty = (TAB_H - 4 - 2 * lh) // 2 + 1 if l2 else (TAB_H - 4 - lh) // 2
        draw(cv, l1, x + (w - width(l1, F["TAB"])) // 2, ty, F["TAB"], tc)
        if l2:
            draw(cv, l2, x + (w - width(l2, F["TAB"])) // 2, ty + lh, F["TAB"], tc)
        if s.get("w") or (s["st"] == "done" and s.get("u")):
            cv.circle(x + w - 8, 8, 4, 0 if on else sc)
    if n > TAB_VIS:
        for left, a, b in ((True, 0, first), (False, first + TAB_VIS, n)):
            if a >= b:
                continue
            hid = slots[a:b]
            c = S_PERM if any(s.get("w") for s in hid) else \
                S_DONE if any(s["st"] == "done" and s.get("u") for s in hid) else S_MUTED
            cx, cy = (TAB_ARROW // 2 if left else 480 - TAB_ARROW // 2), (TAB_H - 4) // 2
            if left:
                cv.triangle((cx + 4, cy - 8), (cx + 4, cy + 8), (cx - 4, cy), c)
            else:
                cv.triangle((cx - 4, cy - 8), (cx - 4, cy + 8), (cx + 4, cy), c)
            t = f"+{b - a}"
            draw(cv, t, cx - width(t, F["TAB"]) // 2, cy + 10, F["TAB"], c)


def follow(sel, n, first):
    """tabsFollowSel(): scroll just enough to show the selection"""
    first = max(0, min(first, max(0, n - TAB_VIS)))
    if sel < first:
        first = sel
    elif sel >= first + TAB_VIS:
        first = sel - TAB_VIS + 1
    return first


# standalone mode (firmware 0.44, drawKeyMap): the Pico build's 10 keys with what they type, and the knob
KM_X, KM_Y, KM_U, KM_H, KM_G, KM_R = 16, 72, 84, 56, 8, 10
KM_BG, KM_INK, KM_SUB, KM_KNOB = 0xFFFFFF, 0x242455, 0x6D6D55, 0x926DAA
KM_SESSION, KM_TALK, KM_APPROVE = (0xB6DBFF, 0x496DAA), (0xDBB6FF, 0x6D49AA), (0xB6DBAA, 0x499255)
KM_DENY, KM_ENTER = (0xFFB6AA, 0x924955), (0xB6B6AA, 0x494955)   # (pale, deep) as keyTone()
KM_KEYS = [("1", 0, 0, 1, KM_SESSION), ("2", 1, 0, 1, KM_SESSION), ("3", 2, 0, 1, KM_SESSION),
           ("4", 0, 1, 1, KM_SESSION), ("5", 1, 1, 1, KM_SESSION), ("6", 2, 1, 1, KM_SESSION),
           ("Right Ctrl", 0, 2, 2, KM_TALK), ("Tab", 2, 2, 1, KM_APPROVE), ("Esc", 3, 2, 1, KM_DENY),
           ("Return", 4, 2, 1, KM_ENTER)]   # label, column, row, width, tone


def round_rect(cv, x, y, w, h, r, c):
    cv.rect(x + r, y, w - 2 * r, h, c)
    cv.rect(x, y + r, w, h - 2 * r, c)
    for cx, cy in ((x + r, y + r), (x + w - r - 1, y + r), (x + r, y + h - r - 1), (x + w - r - 1, y + h - r - 1)):
        cv.circle(cx, cy, r, c)


def draw_keymap(cv, F, held=()):
    cv.rect(0, 0, 480, 320, KM_BG)
    draw(cv, "Keyboard mode", 16, 14, F["TITLE"], KM_INK)
    draw(cv, "No Mac: the keys type, the knob scrolls", 16, 44, F["BODY"], KM_SUB)
    f = F["BOLD"]
    for i, (label, col, row, wid, (pale, deep)) in enumerate(KM_KEYS):
        x, y, w = KM_X + col * (KM_U + KM_G), KM_Y + row * (KM_H + KM_G), wid * KM_U + (wid - 1) * KM_G
        on = i in held
        round_rect(cv, x, y, w, KM_H, KM_R, deep if on else pale)
        draw(cv, label, x + (w - width(label, f)) // 2, y + (KM_H - f.asc) // 2 - 2, f, KM_BG if on else KM_INK)
    cx, cy, r = KM_X + 3 * (KM_U + KM_G) + KM_U + KM_G // 2, KM_Y + KM_H + KM_G // 2, 54
    cv.circle(cx, cy, r, KM_KNOB)
    cv.circle(cx, cy, r - 4, KM_BG)
    cv.triangle((cx, cy - 34), (cx - 9, cy - 22), (cx + 9, cy - 22), KM_KNOB)
    cv.triangle((cx, cy + 34), (cx - 9, cy + 22), (cx + 9, cy + 22), KM_KNOB)
    draw(cv, "Scroll", cx - width("Scroll", f) // 2, cy - 9, f, KM_INK)


def draw_ui(F, state):
    cv = Canvas()
    slots, online = state.get("s", []), state.get("online", True)
    sel = max(0, min(len(slots) - 1, state.get("sel", 1) - 1))
    if not online:
        draw_keymap(cv, F, state.get("held", ()))
    elif not slots:
        draw(cv, "Agent Keypad", 16, 40, F["TITLE"], S_TEXT)
        draw(cv, "No sessions", 16, 80, F["BODY"], S_MUTED)
    else:
        first = follow(sel, len(slots), (state.get("first") or 1) - 1)   # as after a drag, then the selection
        draw_tabs(cv, F, slots, sel, first)
        s = slots[sel]
        if TAB_STYLE == "frame":                      # the page as the selected tab's card
            fc = state_rgb(s["st"])
            cv.rect(0, TAB_H, 480, 2, fc)
            cv.rect(0, TAB_H, 2, 320 - TAB_H, fc)
            cv.rect(478, TAB_H, 2, 320 - TAB_H, fc)
            cv.rect(0, 318, 480, 2, fc)
        y = draw_wrapped(cv, f"{sel + 1}  {s['name']}", 12, PAGE_Y, 456, 20, PAGE_Y + 40, F["BOLD"], S_TEXT)
        draw(cv, state_name(s), 12, y + 2, F["BOLD"], state_rgb(s["st"]))
        y += 26
        cv.rect(12, y, 456, 1, S_LINE)
        y += 8
        if s.get("rid"):
            draw(cv, (s.get("tool") or "Request") + ":", 12, y, F["BOLD"], S_TOOL)
            hint = "Approve / Deny" if s.get("w") else "Answer in Claude Code"
            draw(cv, hint, 468 - width(hint, F["BOLD"]), y, F["BOLD"], S_DONE if s.get("w") else S_MUTED)
            body, top, f = s.get("sum", ""), y + 24, F["MONO"] if s.get("tool") in CODE_TOOLS else F["BODY"]
        else:
            body, top, f = s.get("msg") or s.get("p", ""), y, F["BODY"]
        cv.clip = (0, top, 480, FOOT_Y - 2)
        draw_wrapped(cv, body, 12, top, 456, 20, FOOT_Y - 2, f, S_TEXT if s.get("rid") else S_BODY)
        cv.clip = (0, 0, 480, 320)
    link = "Mac" if online else "no Mac"
    draw(cv, link, 472 - width(link, F["BODY"]), FOOT_Y + 4, F["BODY"], S_LINK if online else S_NOMAC)
    if state.get("toast"):
        cv.rect(0, FOOT_Y, 480, 320 - FOOT_Y, S_TOAST)
        draw(cv, state["toast"], 8, FOOT_Y + 4, F["BODY"], S_TEXT)
    return cv.im


# ---- input ----
SAMPLE = {"s": [
    {"n": 1, "st": "perm", "name": "空气检测器：外壳和接线图", "u": 0, "rid": "a1", "w": 1, "tool": "Bash",
     "sum": "python3 cad/enclosure/build.py && open cad/enclosure/out/flat", "msg": "", "p": ""},
    {"n": 2, "st": "done", "name": "AOS eval: memory probes and live runs", "u": 1, "rid": "", "w": 0, "tool": "",
     "sum": "", "msg": "顶盖要重打一次：后面两颗螺丝柱离屏幕电路板太近，上次打出来那一圈只剩 0.3 mm，没打出来。"
                      "这版把柱子加粗到 4.8 mm，只在螺丝头那一段，别的地方不变。你说开始我就切片。", "p": ""},
    {"n": 3, "st": "work", "name": "Illustrator", "u": 0, "rid": "", "w": 0, "tool": "", "sum": "", "msg": "", "p": "画第 13 页"},
    {"n": 4, "st": "done", "name": "Agent 键盘", "u": 1, "rid": "", "w": 0, "tool": "", "sum": "", "msg": "固件 0.30 已经刷好。", "p": ""},
    {"n": 5, "st": "done", "name": "Website builder", "u": 0, "rid": "", "w": 0, "tool": "", "sum": "", "msg": "Published.", "p": ""},
    {"n": 6, "st": "work", "name": "Book Writer", "u": 0, "rid": "", "w": 0, "tool": "", "sum": "", "msg": "", "p": "第三章"},
    {"n": 7, "st": "err", "name": "3D 打印", "u": 0, "rid": "", "w": 0, "tool": "", "sum": "", "msg": "打印机没连上。", "p": ""},
    {"n": 8, "st": "done", "name": "Coder", "u": 0, "rid": "", "w": 0, "tool": "", "sum": "", "msg": "Done.", "p": ""},
], "sel": 2}


def live_state():
    """the daemon's sessions, ordered and shortened like keypad_state() (the token is read, never printed)"""
    import urllib.request
    token = (Path.home() / ".config/agentdeck/token").read_text().strip()
    req = urllib.request.Request("http://127.0.0.1:47823/state", headers={"X-Agentdeck-Token": token})
    sessions = json.load(urllib.request.urlopen(req, timeout=5))["sessions"]

    def priority(s):
        p = s.get("pending") or {}
        if s["state"] == "perm":
            return (0 if p.get("waiting") else 1, s["since"], s["slot"])
        if s.get("blocked") and s["state"] in ("done", "idle"):
            return (1, s["since"], s["slot"])
        return ({"err": 2, "work": 4, "idle": 6}.get(s["state"], 3 if s["unread"] else 5), 0, s["slot"])

    out = []
    for s in sorted((x for x in sessions if x.get("slot") is not None), key=priority):
        p = s.get("pending") or {}
        st = "perm" if s.get("blocked") and s["state"] in ("done", "idle") else s["state"]
        out.append({"n": s["slot"], "st": st, "name": s["name"][:28], "u": int(s["unread"]), "rid": p.get("rid", ""),
                    "w": int(bool(p.get("waiting"))), "tool": p.get("tool", ""), "sum": p.get("summary", "")[:900],
                    "msg": (s.get("blocked") or s.get("last_msg") or "")[:900], "p": (s.get("prompt") or "")[:160]})
    return {"s": out}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("state", nargs="?", help="a JSON state file (default: built-in sample)")
    ap.add_argument("--live", action="store_true", help="the daemon's sessions now")
    ap.add_argument("--sel", type=int, help="selected position, 1-based")
    ap.add_argument("--first", type=int, help="first tab shown, 1-based (as after a drag)")
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--tab-style", choices=["fill", "grey", "dim", "frame"], help="try another selected-tab style")
    ap.add_argument("-o", "--out", default=str(ROOT / "docs/screen-mock/screen.png"))
    a = ap.parse_args()
    state = live_state() if a.live else json.loads(Path(a.state).read_text()) if a.state else dict(SAMPLE)
    if a.sel:
        state["sel"] = a.sel
    if a.first:
        state["first"] = a.first
    global TAB_STYLE
    TAB_STYLE = a.tab_style or TAB_STYLE
    im = draw_ui(load_fonts(), state)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.resize((480 * a.scale, 320 * a.scale), Image.NEAREST).save(out)
    print(out)


if __name__ == "__main__":
    main()
