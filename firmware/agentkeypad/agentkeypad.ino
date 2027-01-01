// agentkeypad: the firmware of the Abra keypad (the v2 board, an RP2350A; the same file still builds for the v1
// Pico and the first Nano ESP32 breadboard).
//
// The keypad only shows and reports; every decision is made by the agentdeck service in the Abra app on the Mac.
// Over USB serial, one JSON object per line; docs/PROTOCOL.md has every message and field. In short:
//   keypad -> Mac  hello   each second until the Mac answers, and again whenever the Mac has been quiet for 3 s
//                  hb      each second (uptime, heap, supply, mic level)
//                  key     every key edge          op   what the keypad did by itself (a knob turn, sleep, ...)
//                  act     a key or knob action for the Mac: {"t":"act","a":"answer","slot":2,"rid":..,"pick":..}
//   Mac -> keypad  keymap  what each of the NKEYS keys does, and the knob's press / hold (docs/KEYMAP.md)
//                  state   the sessions to show       cfg  colours, levels, language, idle time
//                  ack     how an act went            hb   each second when nothing else was sent
//                  demo, fill   for the Abra app's colour page and for fit checks
// To see the screen without a keypad: firmware/preview/ runs this file on a computer.
// Selection lives here; approve/deny carry the request id that is on screen, and only after it has been there
// SHOW_MS, so a request that just replaced another one is never answered by a press meant for the old one.
//
// Boards:
//   v2 main board (RP2350A, pcb/v2; build.sh v2 sets BOARD_V2): 15 keys in a 4 x 5 diode matrix (anode on the switch,
//     cathode on the row: a row driven low, the columns read with pull-ups), rows GP12-GP15, columns GP16 GP17 GP18
//     GP27 GP28; knob GP0 GP1 GP2; LED data GP11 (through a 74AHCT1G125 to 5 V); screen on the J2 wires (display.h;
//     the v2.1 build, V2_TOUCH, also reads its touch panel); mic switch GP3, status light GP6, light sensor GP26 (ADC0), VBUS sense GP29 (10k / 5.1k).
//   Raspberry Pi Pico (RP2040): every key on its own pin to GND (no diodes): 10 keys GP0-GP9, encoder GP12 GP13
//     GP14, LED data GP16, screen GP17-GP22, touch I2C GP26/GP27 + reset GP28.
//   Arduino Nano ESP32: 3x4 matrix, rows D2 D3 D4, columns D5 D6 A0 A1 (diodes column -> row, cathode at the row),
//     encoder A3 A4 A5, LED data D12.

#include <Arduino.h>
// a keymap "key:<combo>" entry, parsed (here at the top: the Arduino build puts function prototypes above the code)
struct CustKey {
  uint8_t mods[3], nmod, key;
};
#include <ArduinoJson.h>
#include <atomic>
#include <type_traits>
#include <vector>
#include "md.h"     // simple Markdown for agents' replies on the screen (tests/test_md.cpp)
#include <FastLED.h>
#if defined(ARDUINO_ARCH_RP2040)
#include <Keyboard.h>  // the Pico is also a USB keyboard: the talk key holds right Control (Cadabra's dictation key here; its default is right Option)
#include <Mouse.h>     // and a mouse wheel: the knob scrolls in standalone mode
#endif

#define HAS_DISPLAY 1  // 0 to build without the screen
#if HAS_DISPLAY
#include "display.h"
LGFX lcd;
LGFX_Sprite canvas(&lcd);
bool useCanvas = false;
#endif

static const char *FW = "0.73";
// which board this build is for: hello reports it, so the Mac's log says which firmware a keypad runs
#if defined(BOARD_V2) && defined(V2_TOUCH)
static const char *HW = "v2.1";          // a v2 board with the screen's touch rewired (build.sh v2.1)
#elif defined(BOARD_V2)
static const char *HW = "v2";
#elif defined(ARDUINO_ARCH_RP2040)
static const char *HW = "pico";
#else
static const char *HW = "nano";
#endif
#if !defined(BOARD_V2)
#define micOn() true      // v1 and the breadboard have no microphone of their own and no mic switch
#endif

// Watchdog (RP2040): if loop() stops for WDT_MS the chip reboots by itself. Before each step loop() writes a
// breadcrumb into a watchdog scratch register, which survives that reboot; hello then reports where it stopped.
#if defined(ARDUINO_ARCH_RP2040)
#include <hardware/watchdog.h>
#define CRUMB(n) (watchdog_hw->scratch[0] = (n))
// the last local operation (scratch[1] = kind << 16 | value, scratch[2] = millis() then) survives the reboot too
#define OPMARK(k, v) (watchdog_hw->scratch[1] = ((uint32_t)(k) << 16) | ((v) & 0xffff), watchdog_hw->scratch[2] = millis())
static const uint32_t WDT_MS = 4000;
bool wdtReboot = false;
uint32_t lastCrumb = 0, lastOp = 0, lastOpAt = 0;
#else
#define CRUMB(n)
#define OPMARK(k, v)
#endif
uint32_t loopMax = 0, opCount = 0;   // slowest loop() since the last hb (ms); local operations so far
volatile uint32_t core1Scans = 0;    // key scans so far (core 1 on the Pico): core 0 watches it move
volatile bool core0Ready = false;    // setup() done: core 1 starts scanning
#if defined(BOARD_V2)
// v2 keys in matrix order (SW1-SW15): 1 2 3 4 Esc / 5 6 7 8 打断 / 批准 拒绝 下一个 / 说话 (2u) 回车; the knob sits in
// the empty 2 x 2 at the bottom right
#define DIRECT_KEYS 0
#define KEYMAP_PAGE 1
static const int NKEYS = 15;
static const int NROWS = 4, NCOLS = 5;
static const uint8_t ROWS[NROWS] = {12, 13, 14, 15};
static const uint8_t COLS[NCOLS] = {16, 17, 18, 27, 28};
static const int8_t KEY_AT[NROWS][NCOLS] = {{0, 1, 2, 3, 4}, {5, 6, 7, 8, 9}, {10, 11, 12, -1, -1}, {13, -1, 14, -1, -1}};
static const uint8_t ENC_A = 0, ENC_B = 1, ENC_SW = 2;
static constexpr uint8_t LED_PIN = 11;
static const int NLEDS = 15;
// the LED chain runs along row 1, back along row 2, then row 3 and row 4 (enter before talk); mapped at bring-up 12-25
static const uint8_t LED_FOR_KEY[NKEYS] = {0, 1, 2, 3, 4, 9, 8, 7, 6, 5, 10, 11, 12, 14, 13};
static const uint8_t MIC_SW = 3, STAT_LED = 6, ALS_PIN = 26, VBUS_PIN = 29;
static const uint8_t MIC_CLK = 7, MIC_DATA = 8;   // PDM microphone (U5), L/R tied for the left slot
// The mic switch is not wired yet (12-26, user): until it is, the mic is always on. Set to true once it is soldered.
static const bool MIC_SW_WIRED = true;    // 12-27: SS12D00G soldered (J2.14 middle, J2.15 GND on the status-light side)
#define micOn() (!MIC_SW_WIRED || digitalRead(MIC_SW) == LOW)   // a macro: a function here would pull the sketch's generated prototypes above its types
// USB mic statistics for the heartbeat, under micCs (core 1 filters, core 0 sends and reports):
static uint64_t micLvSq = 0;                       // sum of squares of the filtered samples (before the switch mutes)
static uint32_t micLvSqN = 0;                      // and how many
static uint32_t micLvN = 0;                        // samples handed to the Mac
static uint32_t micUs = 0, micUsMax = 0, micDrops = 0;   // filter time on core 1 (sum, longest pass), resyncs
#include <pico/critical_section.h>
static critical_section_t micCs;
#define IRAM_ATTR
#elif defined(ARDUINO_ARCH_RP2040)
// Enclosure v2 layout (cad/enclosure), 10 keys in reading order, one GPIO each (key to GND, internal pull-up):
//   top row     sessions 1 2 3 on GP0 GP1 GP2        (knob to their right)
//   middle row  sessions 4 5 6 on GP3 GP4 GP5
//   bottom row  说话 (2u) GP6, 批准 GP7, 拒绝 GP8, 回车 GP9
#define DIRECT_KEYS 1
static const int NKEYS = 10;
static const uint8_t KEY_PINS[NKEYS] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9};
static const uint8_t ENC_A = 12, ENC_B = 13, ENC_SW = 14;
static constexpr uint8_t LED_PIN = 16;
static const int NLEDS = 10;
// LED chain position for key i. Hand-wired build (mapped on the keypad 2026-11-29, one LED lit at a time): the chain
// starts under the last key and runs back to the first. (The LED tray drawing snakes instead: {0,1,2,5,4,3,6,7,8,9}.)
static const uint8_t LED_FOR_KEY[NKEYS] = {9, 8, 7, 6, 5, 4, 3, 2, 1, 0};
#define KEYMAP_PAGE 1
#define IRAM_ATTR
#else
// Nano ESP32 breadboard build: 3 x 4 diode matrix
#define DIRECT_KEYS 0
#define KEYMAP_PAGE 0
static const int NKEYS = 12;
static const int NROWS = 3, NCOLS = 4;
static const uint8_t ROWS[NROWS] = {D2, D3, D4};
static const uint8_t COLS[NCOLS] = {D5, D6, A0, A1};
static const uint8_t ENC_A = A3, ENC_B = A4, ENC_SW = A5;
static constexpr uint8_t LED_PIN = D12;
static const int NLEDS = 12;
static const uint8_t LED_FOR_KEY[NKEYS] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11};
#endif
static const uint32_t SHOW_MS = 600;
static const uint32_t MAC_QUIET_MS = 3000;
// LED colours and brightness, and the screen's state colours: settings from the Mac (user, 2026-11-29: a settings
// app to change them without flashing). The daemon sends {"t":"cfg"} when the keypad connects and whenever they
// change; until then these defaults hold, the choices made on the keypad so far. Brightness is per key (FastLED's
// own stays at 255): the selected session's key, the other session keys, every other key (and the self test).
struct LedCfg {
  // 12-28: the light language's values (docs/visual-language.md), the daemon's DEFAULT_LOOK; were v1's
  CRGB perm = CRGB(255, 150, 0), work = CRGB(0, 110, 255), done = CRGB(140, 40, 255), read = CRGB(30, 8, 60),
       err = CRGB(255, 50, 0), idle = CRGB(18, 18, 18);
  CRGB approve = CRGB(40, 200, 75), deny = CRGB(220, 45, 40), talk = CRGB(40, 0, 60), talkOn = CRGB(170, 0, 255),
       enter = CRGB(3, 37, 48), enterOn = CRGB(0, 182, 203), other = CRGB(10, 10, 14), offline = CRGB(40, 0, 60),
       esc = CRGB(150, 150, 150), bksp = CRGB(255, 0, 110);   // v2's Esc (white) and 删除 (rose) keys (user, 12-27)
  uint8_t lvSel = 128, lvSlot = 25, lvKey = 160;
  uint16_t idleMin = 15;   // idle mode after this many minutes untouched, 0 = never
  CRGB trim[NKEYS];   // per key, r g b out of 255, for an LED off-tint next to its neighbours (key 5: bluer)
  CRGB own[NKEYS];    // per key, its own colour (led.keys; the Abra app), for any key but a session key or talk
  bool hasOwn[NKEYS] = {};
  LedCfg() {          // a constructor, not a function: the Arduino prototypes go above the structs below
    for (int i = 0; i < NKEYS; i++) trim[i] = CRGB(255, 255, 255);
#if !defined(BOARD_V2)
#if !defined(BOARD_V2)                   // v1's hand-wired key 5 LED ran blue; on v2 that index is Esc (12-27)
    if (NKEYS > 4) trim[4] = CRGB(255, 255, 179);
#endif
#endif
  }
} cfg;
#if defined(BOARD_V2)
// v2: Abra's "light language" (docs/visual-language.md, 12-27): the state colours are the brand, the same hues as
// the key lights, made a little lighter for the screen. Waiting = amber, working = blue, done = violet, error = red-orange.
uint32_t S_PERM = 0xFF9600, S_WORK = 0x3D8BFF, S_DONE = 0xA066FF, S_ERR = 0xFF5A2A, S_IDLE = 0x5E5B68;   // screen
#else
uint32_t S_PERM = 0xFF8C00, S_WORK = 0x3C82FF, S_DONE = 0x28C85A, S_ERR = 0xF03C3C, S_IDLE = 0x787878;   // screen
#endif
CRGB leds[NLEDS];
// Idle mode (user, 2026-11-29: for nights it stays on): after cfg.idleMin minutes with no key, knob or touch, the
// LEDs go off and the backlight down to BL_IDLE. The first key, knob or touch then only wakes it (nothing happens
// in the dark by mistake); a new request waiting for approval wakes it by itself.
static const uint8_t BL_ON = 160, BL_IDLE = 6;
// Room light (v2's light sensor, user 2026-12-26): the key LEDs and the backlight follow it, smoothed over ~2 s. Full
// at ALS_FULL and above (the desk by day read 435-448), down to the *_MIN levels at ALS_DARK and below (a finger over
// the sensor read ~190, a phone torch 1900-2600), on a log scale between (eyes see light that way).
static const int ALS_DARK = 120, ALS_FULL = 450;
static const uint8_t AMB_LED_MIN = 64, AMB_BL_MIN = 90;   // of 255: the dimmest the LEDs / backlight go
uint8_t ambient = 255;     // the room light, 0 (dark) .. 255 (ALS_FULL or more)
uint8_t blNow = BL_ON;     // the backlight while awake
uint32_t lastUse = 0;
volatile bool asleep = false;   // core 1 reads it: a press while asleep only wakes
String demoWhat;          // {"t":"demo"}: the settings app shows one of the colours on the keys until demoUntil
uint32_t demoUntil = 0;

// Two-font text (see mixDraw); defined up here so the Arduino-generated prototypes know them.
// Chinese: Noto Sans SC, 1-bit, every GB2312 character (firmware/tools/cjkfont.py -> cjk_fonts.h).
struct CJKGlyph {
  uint32_t off;           // into bits; rows MSB first, each padded to a byte
  uint8_t w, h, adv;
  int8_t xo, yo;          // from the pen on the baseline to the top-left corner
};
struct CJKFont {
  const uint16_t *codes;  // sorted
  const CJKGlyph *glyphs;
  const uint8_t *bits;
  uint16_t n;
  uint8_t px;             // pixel size (0 in cjk_fonts.h, which predates it)
  uint8_t bpp;            // 0 / 1: 1-bit; 4: 4-bit coverage, two pixels a byte, blended over what is under it
};
struct MixFont {
  const lgfx::IFont *lat;
  const CJKFont *cjk;
  int asc;          // top of the line to the baseline
  const CJKFont *latc;    // Latin from this table instead of lat (v2's monospaced font)
};
#if defined(BOARD_V2)
// v2 (user, 2026-12-25: nicer fonts, now that there is room): smooth 4-bit Noto Sans SC for Chinese and Latin alike,
// JetBrains Mono for commands (fonts-licences/, OFL-NotoSansSC.txt); firmware/tools/cjkfont.py lists the commands
// (12-26: one step up from 17 / 24 / 13, the user found them small)
// 12-28 (user): the tables (cjk_n20.h etc.) are not compiled in: firmware/tools/fontblob.py packs them into a blob
// of their own at FONT_BLOB_ADDR, flashed once with `build.sh v2 fonts`, so an update writes only the program
// (about 1 MB, seconds) and not 8 MB of fonts (two minutes at the bootrom's ~65 KB/s). fontsBegin() points these at it.
#include "fonts_blob.h"
static_assert(sizeof(CJKGlyph) == 12, "tools/fontblob.py packs a CJKGlyph in 12 bytes");
CJKFont N20, N20B, N28B, N15, N17B, JM18;   // N20 body, N20B bold, N28B titles, N15 tabs, N17B key labels, JM18 mono
int fontsState = 0;                          // 0 ok, 1 no fonts in flash, 2 fonts from another build (still used)
#else
#include "cjk_fonts.h"
#include "cjk_fp12.h"     // FP12: Fusion Pixel 12 px, Chinese and Latin, the tab strip (user, 2026-11-29)
#include "cjk_wq16.h"     // WQ16: WenQuanYi Bitmap Song 16 px, Chinese in the body and titles (user, 2026-11-29)
#endif

// The screen's words in Chinese or English (user, 12-29): the Mac sends cfg "lang" ("zh" / "en", following the Abra
// app or the Mac's language); kept in the EEPROM sector so the keypad starts in it without the Mac too. Session
// names and agents' text are shown as they come. TR("中文", "English").
bool uiEn = true;
uint32_t langDirtyAt = 0;    // the language changed and is not in the EEPROM yet: when (0 = saved); see saveLangWhenIdle
#define TR(zh, en) ((const char *)(uiEn ? (en) : (zh)))   // a macro: a function here would move the sketch's prototypes
#if defined(ARDUINO_ARCH_RP2040)
#include <EEPROM.h>
#endif

struct Slot {
  int n = 0;
  String st, name, rid, tool, sum, msg, prompt;
  String q;                   // its choices, as the daemon's JSON ("" = none)
  bool unread = false, waiting = false;
};
static const int MAXS = 16;   // sessions the Mac sends, in priority order: two pages of eight (user, 12-28)
Slot slots[MAXS];
int nslots = 0;

// Choices (user, 2026-12-26: agents offer two to four choices, not just yes / no). A session waiting for the keypad
// carries them in "q": {"k":"perm"|"ask","qs":[{"h":header,"q":question,"m":multi,"o":[[label,desc],...]}]}. While
// the selected session has them (v2), keys 1-4 are the choices, one box each on the screen right above them, their
// LEDs in the boxes' colours (a list instead, keys 1-n, when there are more than four or a label is too long for a
// box); Return or the knob's press confirms, Esc leaves the question to Claude Code (its own dialog then shows);
// approve / deny answer a permission request at once (allow once / deny).
static const int MAXQ = 4, MAXO = 8;
struct PQ {
  String head, text;
  bool multi = false;
  int nopt = 0;
  String lab[MAXO], desc[MAXO];
};
struct Prompt {
  bool perm = false;
  int nq = 0;
  PQ q[MAXQ];
};
Prompt pr;
String prFor;                     // "n/rid" pr was read from
int qi = 0, hi = 0;               // the question shown; the knob's choice in it
uint8_t picks[MAXQ];              // the choices made, a bit per option
bool zoomed = false;              // v2: one session full screen (else the overview of all)
int zoomKey = 0;                  // v2: the key that shows it; that key again goes back, even if the order moved
// v2 touch (12-28): what a tap at a spot means, written down while a page is drawn
enum { HIT_SLOT, HIT_Q, HIT_OPT };
struct Hit {
  int16_t x, y, w, h;
  uint8_t kind, idx;
};
Hit hits[16];
int nhits = 0;
void addHit(int x, int y, int w, int h, uint8_t kind, uint8_t idx) {
  if (nhits < 16) hits[nhits++] = {(int16_t)x, (int16_t)y, (int16_t)w, (int16_t)h, kind, idx};
}
int scrollY = 0, scrollMax = 0;   // the page body's scroll
static const int KNOB_SCROLL = 54;   // px per knob detent on a full-screen session (two lines)
#if defined(BOARD_V2)   // the choices' colours, screen and LEDs: blue, teal, amber, violet (docs/visual-language.md)
static const uint32_t OPTC[4] = {0x3D8BFF, 0x2EC4A0, 0xFF9600, 0xA066FF};
#else
static const uint32_t OPTC[4] = {0x5AA0FF, 0x3CC88C, 0xE6AA3C, 0xBE78E6};   // the choices' colours, screen and LEDs
#endif
static const uint32_t OPT_OTHER = 0x8C8C8C;                                 // "answer in Claude Code"

int u8len(uint8_t c);

Prompt *promptFor(const Slot *s) {
  if (!s || !s->waiting || !s->rid.length() || !s->q.length()) return nullptr;
  String key = String(s->n) + "/" + s->rid;
  if (key != prFor) {
    prFor = key;
    pr = Prompt();
    qi = hi = 0;
    memset(picks, 0, sizeof(picks));
    JsonDocument d;
    if (!deserializeJson(d, s->q)) {
      pr.perm = d["k"] == "perm";
      if (pr.perm) hi = -1;   // 12-28 (user): nothing highlighted, so Return or the knob alone can't allow it
      for (JsonObject o : d["qs"].as<JsonArray>()) {
        if (pr.nq >= MAXQ) break;
        PQ &q = pr.q[pr.nq];
        q.head = (const char *)(o["h"] | "");
        q.text = (const char *)(o["q"] | "");
        q.multi = (o["m"] | 0) != 0;
        for (JsonArray a : o["o"].as<JsonArray>()) {
          if (q.nopt >= MAXO) break;
          q.lab[q.nopt] = (const char *)(a[0] | "");
          q.desc[q.nopt++] = (const char *)(a[1] | "");
        }
        if (q.nopt) pr.nq++;
      }
    }
  }
  return pr.nq ? &pr : nullptr;
}

// rough width of s in px, for the box / list choice before anything is drawn
int estW(const String &s, int latin, int cjk) {
  int w = 0;
  for (int i = 0; i < (int)s.length(); i += u8len(s[i])) w += (uint8_t)s[i] < 0x80 ? latin : cjk;
  return w;
}
// the choices as a list (else four boxes): more than four, or a label longer than two lines of a box
bool optList(const PQ &q) {
  if (q.nopt > 4) return true;
  for (int i = 0; i < q.nopt; i++)
    if (estW(q.lab[i], 9, 17) > 2 * 77 - 8) return true;
  return false;
}
// how many choices keys 1.. and the knob reach: the options, then "answer in Claude Code" if it gets a box (in the
// boxes only while there are fewer than four options; with four it is Esc alone)
int optCount(const PQ &q) { return optList(q) ? q.nopt + 1 : (q.nopt < 4 ? q.nopt + 1 : 4); }
// until the Mac sends its keymap (the daemon's DEFAULT_KEYMAP has the same order)
#if defined(BOARD_V2)
String keymap[NKEYS] = {"slot1", "slot2", "slot3", "slot4", "esc", "slot5", "slot6", "slot7", "slot8", "backspace",
                        "approve", "deny", "key:space", "talk", "enter"};   // 12-28: Space, was next (user)
#elif DIRECT_KEYS
String keymap[NKEYS] = {"slot1", "slot2", "slot3", "slot4", "slot5", "slot6", "talk", "approve", "deny", "enter"};
#else
String keymap[NKEYS] = {"next", "approve", "deny", "talk", "slot1", "slot2",
                        "slot3", "slot4", "slot5", "slot6", "slot7", "slot8"};
#endif
// Standalone mode (user, 2026-11-30: a macro mode for when no Mac daemon is connected). With no Mac the keypad is a
// plain USB keyboard and mouse wheel: a key whose action is listed here sends that key (with its modifier), held for
// as long as the key is held; the knob scrolls (SCROLL_PER_STEP); the screen shows the map (drawKeyMap). With the
// Mac the session keys and the knob work as before, talk (right Control, for Cadabra) and enter (Return) are the
// same keys either way, and approve / deny stay Tab / Esc too (user, 2026-11-30): `always` keys never go to the
// daemon. Later the table could come from the Mac or the SD card.
struct LocalKey {
  const char *action;
  uint8_t mod;     // 0 or a KEY_LEFT_* modifier, held around the key
  uint8_t key;
  const char *label;
  bool always;     // also with the Mac connected
};
#if defined(ARDUINO_ARCH_RP2040)
static const LocalKey LOCAL_KEYS[] = {
    {"slot1", 0, '1', "1", false}, {"slot2", 0, '2', "2", false}, {"slot3", 0, '3', "3", false},
    {"slot4", 0, '4', "4", false}, {"slot5", 0, '5', "5", false}, {"slot6", 0, '6', "6", false},
    {"slot7", 0, '7', "7", false}, {"slot8", 0, '8', "8", false},
    {"talk", 0, KEY_RIGHT_CTRL, "Right Ctrl", false}, {"approve", 0, KEY_TAB, "Tab", true},
    {"deny", 0, KEY_ESC, "Esc", true}, {"enter", 0, KEY_RETURN, "Return", false},
    {"esc", 0, KEY_ESC, "Esc", true},    // v2's own Esc key: Escape, with the Mac too
    {"backspace", 0, KEY_BACKSPACE, "Backspace", true}};   // v2's 删除 key (was 打断; user, 12-27)
static const int NLOCAL = sizeof(LOCAL_KEYS) / sizeof(LOCAL_KEYS[0]);
#else
static const LocalKey LOCAL_KEYS[] = {{"", 0, 0, "", false}};   // the Nano build has no USB keyboard
static const int NLOCAL = 0;
#endif
static const int SCROLL_PER_STEP = 1;    // wheel units per knob detent; the sign set on the keypad (user, 2026-11-30: -1 ran the wrong way)
volatile uint8_t localHeld[NKEYS];   // 1 + the LOCAL_KEYS entry a standalone press sent (0 = none), released with
                                     // the key; written by core 1

// "key:<combo>" in the keymap (12-27, the Abra app): any USB key with up to 3 modifiers, e.g. key:backspace,
// key:cmd+z, key:cmd+shift+4, key:f5, key:a; no firmware change for a new key. Sent with or without the Mac.
CustKey custKey[NKEYS];
static const int CUSTOM_LK = 30;   // the "LOCAL_KEYS index" that means custKey[i] in hidKey / localHeld

uint8_t keyCode(String n) {
  n.toLowerCase();
  if (n.length() == 1) return (uint8_t)n[0];   // a printable key, as the HID library takes it
  static const struct { const char *name; uint8_t code; } K[] = {
      {"backspace", KEY_BACKSPACE}, {"tab", KEY_TAB}, {"return", KEY_RETURN}, {"enter", KEY_RETURN},
      {"esc", KEY_ESC}, {"escape", KEY_ESC}, {"space", ' '}, {"delete", KEY_DELETE}, {"insert", KEY_INSERT},
      {"up", KEY_UP_ARROW}, {"down", KEY_DOWN_ARROW}, {"left", KEY_LEFT_ARROW}, {"right", KEY_RIGHT_ARROW},
      {"home", KEY_HOME}, {"end", KEY_END}, {"pageup", KEY_PAGE_UP}, {"pagedown", KEY_PAGE_DOWN},
      {"f1", KEY_F1}, {"f2", KEY_F2}, {"f3", KEY_F3}, {"f4", KEY_F4}, {"f5", KEY_F5}, {"f6", KEY_F6},
      {"f7", KEY_F7}, {"f8", KEY_F8}, {"f9", KEY_F9}, {"f10", KEY_F10}, {"f11", KEY_F11}, {"f12", KEY_F12},
      {"f13", KEY_F13}, {"f14", KEY_F14}, {"f15", KEY_F15}, {"f16", KEY_F16}, {"f17", KEY_F17},
      {"f18", KEY_F18}, {"f19", KEY_F19}, {"f20", KEY_F20}};
  for (auto &k : K)
    if (n == k.name) return k.code;
  return 0;
}

uint8_t modCode(String n) {
  n.toLowerCase();
  if (n == "cmd" || n == "command" || n == "gui") return KEY_LEFT_GUI;
  if (n == "ctrl" || n == "control") return KEY_LEFT_CTRL;
  if (n == "alt" || n == "opt" || n == "option") return KEY_LEFT_ALT;
  if (n == "shift") return KEY_LEFT_SHIFT;
  if (n == "rctrl") return KEY_RIGHT_CTRL;
  return 0;
}

// a "key:..." keymap entry into k; false (k.key = 0) for anything else or a name it does not know
bool parseCustom(const String &a, CustKey &k) {
  k.nmod = 0;
  k.key = 0;
  if (!a.startsWith("key:")) return false;
  String rest = a.substring(4);
  while (true) {
    int plus = rest.indexOf('+', 1);   // from 1: "key:+" or "key:cmd++" is the plus key itself
    if (plus < 0) break;
    uint8_t m = modCode(rest.substring(0, plus));
    if (!m || k.nmod >= 3) return false;
    k.mods[k.nmod++] = m;
    rest = rest.substring(plus + 1);
  }
  k.key = keyCode(rest);
  return k.key != 0;
}

int localKeyFor(const String &a) {
  for (int k = 0; k < NLOCAL; k++)
    if (a == LOCAL_KEYS[k].action) return k;
  return -1;
}

String pressAction = "nextperm";   // knob short press: next session waiting for approval (user)
String holdAction = "nextpage";    // knob held for HOLD_MS: the next page of sessions (user 12-28; was 打断, never built)
static const uint32_t HOLD_MS = 600;

int sel = 0;                 // selected slot number, 0 = none
String shownRid;             // rid of the selected slot when it was last drawn
uint32_t shownAt = 0;        // when (sel, shownRid) last changed
uint32_t lastFromMac = 0;    // 0 = never
bool macReady = false;       // got a keymap since the last silence

bool macOnline() { return macReady && millis() - lastFromMac < MAC_QUIET_MS; }
String toast;
uint32_t toastAt = 0;
bool dirty = true;
uint32_t fillUntil = 0;   // {"t":"fill"} test: whole screen one colour until then (screen fit checks)
uint16_t fillColor = 0;

// ---------- serial ----------

void sendJson(JsonDocument &d) {
  if (!Serial) return;  // nobody has the port open
  serializeJson(d, Serial);
  Serial.print('\n');
}

void sendSimple(const char *t) {
  JsonDocument d;
  d["t"] = t;
  if (!strcmp(t, "hello")) {
    d["app"] = "agentkeypad";
    d["fw"] = FW;
    d["hw"] = HW;
    d["keys"] = NKEYS;
#if defined(BOARD_V2) && defined(V2_TOUCH)
    d["touch"] = lcd.softTouch.found ? "ok" : "none";   // did the touch chip answer on the rewired lines
#endif
#if defined(BOARD_V2)
    d["fonts"] = fontsState == 0 ? "ok" : fontsState == 1 ? "missing" : "other";   // the doctor's "fonts" check
#endif
#if defined(ARDUINO_ARCH_RP2040)
    if (wdtReboot) {                // the watchdog rebooted us: say where loop() was when it stopped
      d["boot"] = "watchdog";
      d["crumb"] = lastCrumb;
      d["op"] = lastOp >> 16;       // 1 key, 2 knob turn, 3 knob press, 4 knob hold, 5 tap, 6 swipe, 7 talk, 8 enter, 9 scroll, 10 standalone key
      d["opv"] = lastOp & 0xffff;
      d["opago"] = lastOpAt;        // millis() of that operation (uptime was lost with the reboot)
    }
#endif
  }
  if (!strcmp(t, "hb")) {           // health: uptime and free heap, to catch leaks (the keypad hung once after 77 min)
    d["up"] = millis() / 1000;
#if defined(ARDUINO_ARCH_RP2040)
    d["heap"] = rp2040.getFreeHeap();
    // VSYS (the USB 5 V less the Pico's diode) through the Pico's own divider on GP29 (ADC3 = VSYS / 3), in mV, the
    // mean of 16 readings: a wiring fault that draws current shows as a sag (user, 2026-11-29). For trends, not
    // accuracy (the ADC's reference is the 3.3 V rail).
    uint32_t sum = 0;
#if defined(BOARD_V2)
    // v2: VBUS itself (no diode) through 10k / 5.1k on GP29
    for (int k = 0; k < 16; k++) sum += analogRead(VBUS_PIN);
    d["vs"] = (int)(sum * 3300ULL * 151 / (16ULL * 4095 * 51));
    d["mic"] = micOn();                      // the mic is on (the switch, once it is wired)
    d["als"] = analogRead(ALS_PIN);          // light sensor, 0..4095 (more light, higher)
    d["amb"] = ambient;                      // the room light as the LEDs and backlight use it, 0..255
    {                                        // USB mic: samples the Mac took since the last beat, over how many ms, their RMS
      static uint32_t lvAt = 0;
      critical_section_enter_blocking(&micCs);
      uint64_t q = micLvSq; uint32_t qn = micLvSqN, m = micLvN, us = micUs, usx = micUsMax, dr = micDrops;
      micLvSq = 0; micLvSqN = micLvN = micUs = micUsMax = 0;
      critical_section_exit(&micCs);
      uint32_t t = millis();
      d["mus"] = us; d["musx"] = usx; d["mdr"] = dr;
      d["mn"] = m; d["mms"] = t - lvAt; d["mlv"] = qn ? (int)sqrtf((float)q / qn) : 0;   // samples over mms ms
      lvAt = t;
    }
#else
    for (int k = 0; k < 16; k++) sum += analogRead(29);
    d["vs"] = (int)(sum * 3300UL * 3 / (16UL * 4095));
#endif
#endif
    d["lmax"] = loopMax;            // slowest loop() since the last hb, ms
    d["ops"] = opCount;
#if defined(ARDUINO_ARCH_RP2040)
    static uint32_t scans0 = 0;     // core 1's key scans since the last hb (about 1000 a second)
    uint32_t sc = core1Scans;
    d["c1"] = sc - scans0;
    scans0 = sc;
#endif
    loopMax = 0;
  }
  sendJson(d);
}

void setToast(const String &s) {
  toast = s;
  toastAt = millis();
  dirty = true;
}

Slot *slotAt(int k) { return k >= 1 && k <= nslots ? &slots[k - 1] : nullptr; }   // k-th in priority order
// pages (user, 12-28): more than eight sessions are shown eight at a time; session key k is the k-th card of the page
// shown. The knob turned past the last card turns the page; 15 s untouched on a later page goes back to the first.
// The grid (v2's overview, drawOverview): OV_COLS x OV_ROWS cards a page. PAGE is also how many session keys count
// (slot1 .. slotPAGE in the key map): with a smaller page the later keys do nothing, and a page of more than eight
// has cards that only the knob (or a touch) reaches. firmware/README.md, "The screen", and firmware/preview/ to look.
static const int OV_COLS = 4, OV_ROWS = 2, PAGE = OV_COLS * OV_ROWS;
int page = 0;
int npages() { return nslots > PAGE ? (nslots + PAGE - 1) / PAGE : 1; }
Slot *keySlot(int k) { return k >= 1 && k <= PAGE ? slotAt(page * PAGE + k) : nullptr; }

int posOf(int n) {                     // 1-based position of slot n in the list, 0 if absent
  for (int i = 0; i < nslots; i++)
    if (slots[i].n == n) return i + 1;
  return 0;
}
int keyNum(int n) {                    // the session key (1-PAGE) that shows slot n on its page, 0 if absent
  int p = posOf(n);
#if defined(BOARD_V2)
  return p ? (p - 1) % PAGE + 1 : 0;
#else
  return p;
#endif
}

Slot *slotByN(int n) {
  for (int i = 0; i < nslots; i++)
    if (slots[i].n == n) return &slots[i];
  return nullptr;
}

bool optActive() {                     // the selected session shows choices that the keypad answers
#if defined(BOARD_V2)
  return macOnline() && promptFor(slotByN(sel)) != nullptr;
#else
  return false;
#endif
}

void fixSelection(const String &newWaitingRidSlotHint) {
  Slot *s = slotByN(sel);
  // a request that just started waiting takes over unless the selected session is itself waiting
  if (newWaitingRidSlotHint.length() && !(s && s->waiting)) {
    sel = newWaitingRidSlotHint.toInt();
    s = slotByN(sel);
#if defined(BOARD_V2)
    if (s) page = (posOf(sel) - 1) / PAGE;   // the page with the new request (the first, unless 9+ are waiting)
#endif
  }
  if (!s) {
    sel = 0;
    for (int i = 0; i < nslots && !sel; i++)
      if (slots[i].waiting) sel = slots[i].n;
    if (!sel && nslots) sel = slots[0].n;
  }
}

// The desktop app follows the keypad (user, 2026-11-29): a session picked here by hand (key, knob, tab, swipe) is
// opened in the app too, once the choice has rested FOCUS_MS (turning the knob through several does not flick the
// app through each). A selection the keypad makes by itself (a new request arriving) does not move the app.
static const uint32_t FOCUS_MS = 600;
uint32_t focusAt = 0;
void userPicked() { focusAt = millis() | 1; }

void noteShown() {
  Slot *s = slotByN(sel);
  String rid = s ? s->rid : "";
  static int lastSel = -1;
  if (sel != lastSel || rid != shownRid) {
    lastSel = sel;
    shownRid = rid;
    shownAt = millis();
  }
}

// The order the Mac sent last (session ids, its priority order) and whether the keypad is holding an older one
// (user, 12-28: while you are in a session, its number must not change; once you are back, the rest may move).
int wantOrder[MAXS];
int nWant = 0;
bool orderHeld = false;

// put slots[] in this order of session ids; sessions not in it keep their relative order after those that are
void applyOrder(const int *order, int n) {
  static Slot tmp[MAXS];
  bool used[MAXS] = {};
  int k = 0;
  for (int j = 0; j < n; j++)
    for (int i = 0; i < nslots; i++)
      if (!used[i] && slots[i].n == order[j]) {
        tmp[k++] = slots[i];
        used[i] = true;
        break;
      }
  for (int i = 0; i < nslots; i++)
    if (!used[i]) tmp[k++] = slots[i];
  for (int i = 0; i < nslots; i++) slots[i] = tmp[i];
}

void onState(JsonArray arr) {
  String oldRids[MAXS + 1];
  int oldOrder[MAXS];
  int nOld = nslots;
  for (int i = 0; i < nslots; i++) {
    oldOrder[i] = slots[i].n;
    if (slots[i].n >= 1 && slots[i].n <= MAXS) oldRids[slots[i].n] = slots[i].rid;
  }
  nslots = 0;
  String newWaiting;
  for (JsonObject o : arr) {
    if (nslots >= MAXS) break;
    Slot &s = slots[nslots++];
    s.n = o["n"] | 0;
    s.st = (const char *)(o["st"] | "");
    s.name = (const char *)(o["name"] | "");
    s.rid = (const char *)(o["rid"] | "");
    s.tool = (const char *)(o["tool"] | "");
    s.sum = (const char *)(o["sum"] | "");
    s.msg = (const char *)(o["msg"] | "");
    s.prompt = (const char *)(o["p"] | "");
    s.q = "";
    if (!o["q"].isNull()) serializeJson(o["q"], s.q);
    s.unread = (o["u"] | 0) != 0;
    s.waiting = (o["w"] | 0) != 0;
    if (s.waiting && s.rid.length() && s.n >= 1 && s.n <= MAXS && s.rid != oldRids[s.n] && !newWaiting.length())
      newWaiting = String(s.n);
  }
  nWant = nslots;
  for (int i = 0; i < nslots; i++) wantOrder[i] = slots[i].n;
#if defined(BOARD_V2)
  if (zoomed) {                    // in a session: every session keeps its key; new ones go at the end
    applyOrder(oldOrder, nOld);
    orderHeld = true;
  }
#endif
  if (page >= npages()) page = npages() - 1;
  fixSelection(newWaiting);
  if (newWaiting.length()) {      // a request to answer: wake up for it
    lastUse = millis();
    setAsleep(false);
  }
  noteShown();
  dirty = true;
}

// {"t":"cfg","led":{"perm":[r,g,b],...,"lv":[sel,slot,key],"trim":[[r,g,b],...],"keys":[[r,g,b]|null,...]},
//  "scr":{"perm":[r,g,b],...},"idle":minutes,"lang":"zh"|"en"}: what it names changes, the rest stays
void applyCfg(JsonObject d) {
  auto rgb = [](JsonVariant v, CRGB &c) {
    if (v.is<JsonArray>()) c = CRGB(v[0] | 0, v[1] | 0, v[2] | 0);
  };
  auto hex = [](JsonVariant v, uint32_t &c) {
    if (v.is<JsonArray>()) c = ((uint32_t)(v[0] | 0) << 16) | ((uint32_t)(v[1] | 0) << 8) | (uint32_t)(v[2] | 0);
  };
  JsonObject l = d["led"];
  if (l) {
    rgb(l["perm"], cfg.perm); rgb(l["work"], cfg.work); rgb(l["done"], cfg.done); rgb(l["read"], cfg.read);
    rgb(l["err"], cfg.err); rgb(l["idle"], cfg.idle); rgb(l["approve"], cfg.approve); rgb(l["deny"], cfg.deny);
    rgb(l["talk"], cfg.talk); rgb(l["talkOn"], cfg.talkOn); rgb(l["enter"], cfg.enter);
    rgb(l["enterOn"], cfg.enterOn); rgb(l["other"], cfg.other); rgb(l["offline"], cfg.offline);
    rgb(l["esc"], cfg.esc); rgb(l["backspace"], cfg.bksp);
    JsonArray lv = l["lv"];
    if (lv && lv.size() == 3) {
      cfg.lvSel = lv[0] | cfg.lvSel;
      cfg.lvSlot = lv[1] | cfg.lvSlot;
      cfg.lvKey = lv[2] | cfg.lvKey;
    }
    JsonArray tr = l["trim"];
    for (int i = 0; tr && i < NKEYS && i < (int)tr.size(); i++) rgb(tr[i], cfg.trim[i]);
    if (l["keys"].is<JsonArray>()) {
      JsonArray ks = l["keys"];
      for (int i = 0; i < NKEYS; i++) {
        cfg.hasOwn[i] = i < (int)ks.size() && ks[i].is<JsonArray>();
        if (cfg.hasOwn[i]) rgb(ks[i], cfg.own[i]);
      }
    }
  }
  if (d["idle"].is<int>()) cfg.idleMin = d["idle"];
  if (d["lang"].is<const char *>()) {
    bool en = strcmp(d["lang"], "zh") != 0;
    if (en != uiEn) {
      uiEn = en;
      // saved later, by saveLangWhenIdle: writing the flash sector here, in the middle of reading the Mac's lines,
      // stopped both cores and USB ~50 ms and the keypad stopped hearing the Mac (12-29, after the 0.71 flash)
      if (!langDirtyAt) langDirtyAt = millis() | 1;
    }
  }
  JsonObject s = d["scr"];
#if !defined(BOARD_V2)                 // v2 keeps Cadabra's colours on its screen
  if (s) {
    hex(s["perm"], S_PERM); hex(s["work"], S_WORK); hex(s["done"], S_DONE); hex(s["err"], S_ERR);
    hex(s["idle"], S_IDLE);
  }
#endif
}

void onLine(const String &line) {
  JsonDocument d;
  if (deserializeJson(d, line)) return;
  const char *t = d["t"] | "";
  lastFromMac = millis();
  if (!strcmp(t, "keymap")) {
    JsonArray k = d["keys"];
    for (int i = 0; i < NKEYS && i < (int)k.size(); i++) {
      keymap[i] = (const char *)(k[i] | "none");
      parseCustom(keymap[i], custKey[i]);
    }
    pressAction = (const char *)(d["press"] | "nextperm");
    holdAction = (const char *)(d["hold"] | "nextpage");
    macReady = true;
    updateHidKeys();
    dirty = true;
  } else if (!strcmp(t, "state")) {
    onState(d["s"].as<JsonArray>());
  } else if (!strcmp(t, "fill")) {
    JsonArray c = d["rgb"];
    fillColor = lcd.color565(c[0] | 255, c[1] | 0, c[2] | 0);
    fillUntil = millis() + (uint32_t)(d["ms"] | 60000);
    dirty = true;
  } else if (!strcmp(t, "cfg")) {
    applyCfg(d.as<JsonObject>());
    lastUse = millis();           // someone is changing the look: show it
    setAsleep(false);
    dirty = true;
  } else if (!strcmp(t, "demo")) {
    lastUse = millis();
    setAsleep(false);
    demoWhat = (const char *)(d["what"] | "");
    demoUntil = millis() + (uint32_t)(d["ms"] | 5000);
  } else if (!strcmp(t, "ack")) {
    String a = d["a"] | "";
    if (a == "focus") {
      if (!(d["ok"] | false)) setToast(String(TR("打不开：", "App: ")) + (const char *)(d["error"] | "?"));
    } else if (d["ok"] | false) {
      setToast(a == "approve" ? TR("已批准", "Approved") : a == "deny" ? TR("已拒绝", "Denied") :
               a == "seen" ? TR("已标为看过", "Marked read") : a == "answer" ? TR("已回答", "Answered") :
               a == "pass" ? TR("请在 Claude Code 里回答", "Answer in Claude Code") : a.c_str());
    } else {
      setToast(String(TR("没成功：", "Failed: ")) + (const char *)(d["error"] | "?"));
    }
  }
}

bool rxPartial = false;      // half a line from the Mac is in readSerial's buffer
static volatile bool micLive = false;   // the Mac has the mic stream open (set by the USB audio callbacks below)

void readSerial() {
  static String buf;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      if (buf.length()) onLine(buf);
      buf = "";
    } else if (buf.length() < 24576) {    // the Mac keeps a state line under 20 KB (LINE_MAX in Deck.swift)
      buf += c;
    }
  }
  rxPartial = buf.length() > 0;
}

// Write a changed language to the EEPROM at a quiet moment. The commit erases and programs a flash sector with
// interrupts off and the other core parked (~50 ms), so: no byte from the Mac waiting or half read, 150 ms since the
// Mac's last line (it sends one at least each second, so there is a gap before the next), and the mic stream closed;
// if the stream stays open, it is written anyway after 30 s (one short gap in the sound, once).
void saveLangWhenIdle() {
#if defined(ARDUINO_ARCH_RP2040)
  if (!langDirtyAt) return;
  uint32_t now = millis();
  if (Serial.available() || rxPartial || now - lastFromMac < 150) return;
  if (micLive && now - langDirtyAt < 30000) return;
  EEPROM.write(0, uiEn ? 'e' : 'z');
  EEPROM.commit();
  langDirtyAt = 0;
#else
  langDirtyAt = 0;
#endif
}

// ---------- actions ----------

void moveSel(int dir) {
  if (!nslots) return;
  int idx = -1;
  for (int i = 0; i < nslots; i++)
    if (slots[i].n == sel) idx = i;
#if defined(BOARD_V2)
  // the overview: a selection that moved off the page shown (the order changed) starts again from this page's edge
  if (!zoomed && (idx < 0 || idx / PAGE != page))
    idx = dir > 0 ? page * PAGE - 1 : (page * PAGE + PAGE < nslots ? page * PAGE + PAGE : nslots);
#endif
  if (idx < 0) idx = 0;
  idx = ((idx + dir) % nslots + nslots) % nslots;
  sel = slots[idx].n;
#if defined(BOARD_V2)
  page = idx / PAGE;
  if (zoomed) zoomKey = keyNum(sel);   // full screen moved to another session: its key is the back key now
#endif
  noteShown();
  userPicked();
  dirty = true;
}

// select the next session (after the current one, wrapping) that is waiting for a permission answer
void nextWaiting() {
  if (!nslots) return setToast(TR("没有会话", "No sessions"));
  int idx = -1;
  for (int i = 0; i < nslots; i++)
    if (slots[i].n == sel) idx = i;
  for (int k = 1; k <= nslots; k++) {
    Slot &s = slots[(idx + k + nslots) % nslots];
    if (s.st == "perm") {
      if (s.n == sel) return setToast(TR("没有别的会话在等你", "No other session is waiting"));
      sel = s.n;
      noteShown();
      userPicked();
      dirty = true;
      return;
    }
  }
  setToast(TR("没有在等你的", "Nothing is waiting"));
}

// the answer (or, pass, "answer it in Claude Code") to the selected session's choices
void optSend(bool pass) {
  Slot *s = slotByN(sel);
  if (!s) return;
  if (!pass && millis() - shownAt < SHOW_MS) return setToast(TR("先看一眼再按", "Read it first, then press"));
  JsonDocument d;
  d["t"] = "act";
  d["a"] = pass ? "pass" : "answer";
  d["slot"] = s->n;
  d["rid"] = s->rid;
  if (!pass) {
    JsonArray pk = d["pick"].to<JsonArray>();
    for (int j = 0; j < pr.nq; j++) {
      JsonArray a = pk.add<JsonArray>();
      for (int i = 0; i < pr.q[j].nopt; i++)
        if (picks[j] >> i & 1) a.add(i);
    }
  }
  sendJson(d);
  zoomed = false;                      // answered: back to the overview
  dirty = true;
}

// confirm the question shown: on to the next one still unanswered, or send them all
void optConfirm() {
  PQ &q = pr.q[qi];
  if (!picks[qi] && hi < 0) return setToast(pr.perm ? TR("先选一项：按 1–3，或按批准 / 拒绝", "Pick one first: 1-3, or Approve / Deny")
                                                      : TR("先选一项", "Pick one first"));
  if (!picks[qi] && hi < q.nopt) picks[qi] = 1 << hi;    // nothing chosen yet: the knob's choice
  if (!picks[qi]) return optSend(true);                   // the knob on "answer in Claude Code"
  for (int k = 1; k < pr.nq; k++) {
    int j = (qi + k) % pr.nq;
    if (!picks[j]) {
      qi = j;
      hi = 0;
      dirty = true;
      return;
    }
  }
  optSend(false);
}

void optChoose(int i) {
  PQ &q = pr.q[qi];
  if (i >= q.nopt) return optSend(true);
  hi = i;
  if (q.multi) picks[qi] ^= 1 << i;
  else picks[qi] = 1 << i;
  dirty = true;
}

// a key ("knob": the knob's press) while the selected session shows choices; false: not one of them (another
// session's key: it goes there)
bool optAction(const String &a) {
  PQ &q = pr.q[qi];
  if (a.startsWith("slot")) {
    int k = a.substring(4).toInt();
    if (k < 1 || k > optCount(q)) return false;
    optChoose(k - 1);
    return true;
  }
  if (a == "approve") {
    if (pr.perm) {
      picks[0] = 1;                    // allow once
      optSend(false);
    } else {
      optConfirm();
    }
    return true;
  }
  if (a == "deny") {
    if (pr.perm) {
      picks[0] = 1 << (q.nopt - 1);    // deny: the daemon lists it last
      optSend(false);
    } else {
      optSend(true);
    }
    return true;
  }
  if (a == "enter") {
    optConfirm();
    return true;
  }
  if (a == "esc") {
    optSend(true);
    return true;
  }
  if (a == "knob") {
    if (hi < 0) setToast(TR("先转旋钮选一项", "Turn the knob to a choice first"));   // a permission request: nothing chosen yet
    else if (hi >= q.nopt) optSend(true);
    else if (q.multi) optChoose(hi);
    else {
      picks[qi] = 1 << hi;
      optConfirm();
    }
    return true;
  }
  if (a == "next" && pr.nq > 1) {      // the next question
    qi = (qi + 1) % pr.nq;
    hi = 0;
    dirty = true;
    return true;
  }
  return false;
}

void doAction(const String &a) {
  if (a == "none" || !a.length()) return;
  if (optActive() && optAction(a)) return;
#if defined(BOARD_V2)
  if (macOnline() && a.startsWith("slot")) {   // a session key: that session full screen; the same key again: all
    int kn = a.substring(4).toInt();
    Slot *k = keySlot(kn);
    if (k) {
      if (zoomed && (sel == k->n || kn == zoomKey)) {
        zoomed = false;
      } else {
        sel = k->n;
        zoomed = true;
        zoomKey = kn;
      }
      noteShown();
      userPicked();
      dirty = true;
    }
    return;
  }
#endif
  if (a == "nextperm") return nextWaiting();
#if defined(BOARD_V2)
  if (a == "nextpage") {               // the knob held (12-28): the next eight sessions, round to the first
    if (npages() < 2) return setToast(TR("只有一页", "Only one page"));
    page = (page + 1) % npages();
    zoomed = false;
    sel = slotAt(page * PAGE + 1) ? slotAt(page * PAGE + 1)->n : sel;
    noteShown();
    userPicked();
    dirty = true;
    return;
  }
#endif
  if (a == "next") return moveSel(1);
  if (a == "prev") return moveSel(-1);
  if (a.startsWith("slot")) {          // slotK: the K-th session in the Mac's priority order
    Slot *k = keySlot(a.substring(4).toInt());
    if (k) {
      sel = k->n;
      noteShown();
      userPicked();
      dirty = true;
    }
    return;
  }
  if (!macReady) return setToast(TR("Mac 没连上", "Mac not connected"));
  Slot *s = slotByN(sel);
  if (!s) return setToast(TR("没有选中会话", "No session selected"));
  if (a == "approve" || a == "deny") {
    if (!s->rid.length()) return setToast(TR("这里没有要批准的", "Nothing to approve here"));
    if (!s->waiting) return setToast(TR("这个请在 Claude Code 里回答", "Answer this one in Claude Code"));
    if (millis() - shownAt < SHOW_MS) return setToast(TR("先看一眼再按", "Read it first, then press"));
  }
  JsonDocument d;
  d["t"] = "act";
  d["a"] = a;
  d["slot"] = s->n;
  if (a == "approve" || a == "deny") d["rid"] = s->rid;
  sendJson(d);
}

// ---------- keys and encoder ----------

// The keys are scanned on core 1 (user, 2026-12-07: Return right after Tab sometimes needed a second press). A
// screen redraw on core 0 takes up to ~360 ms (the hb's lmax); the keys used to be scanned in the same loop, so a
// press waited for the redraw, and a tap shorter than the rest of it was never seen at all. Pressing Tab started
// two such redraws (the key map's held key), so Return just after it often fell into one. Now core 1 does nothing
// but scan: every key and the knob's switch each 1 ms, debounced over 5 scans, and a key that types (Tab, Esc,
// Return, right Control, and every local key with no Mac) goes to the USB keyboard from there, whatever core 0 is
// doing. The rest (the Mac's actions, the log, the screen) reaches core 0 through a queue: late during a redraw,
// never lost. The knob's turns were never lost (an interrupt counts them) and stay on core 0.
// (The Nano ESP32 build has no core 1: loop() calls scanInputs() as before.)

// what a key does on core 1, set by core 0 from the keymap and the Mac link (updateHidKeys): 0 = nothing there
// (its action goes to core 0), else kind << 5 | (1 + its LOCAL_KEYS entry, 0 = none: the Nano types nothing)
enum : uint8_t { K_LOCAL = 1, K_TALK = 2, K_ENTER = 3 };
volatile uint8_t hidKey[NKEYS];
volatile bool talking = false, entering = false;   // right Control / Return held (the LEDs show them)

// events core 1 -> core 0: type << 16 | flags << 8 | key
enum : uint8_t { EV_KEY_DOWN = 1, EV_KEY_UP, EV_SW_DOWN, EV_SW_PRESS, EV_SW_HOLD };
static const uint8_t F_SENT = 1, F_WOKE = 2;      // flags: core 1 typed it (its kind in bits 2-3); asleep: only wakes
static const uint32_t EVQ = 64;
uint32_t evq[EVQ];
std::atomic<uint32_t> evHead{0}, evTail{0};       // one writer each: head core 1, tail core 0

void postEvent(uint8_t type, uint8_t flags, uint8_t key) {   // core 1
  uint32_t h = evHead.load(std::memory_order_relaxed);
  if (h - evTail.load(std::memory_order_acquire) >= EVQ) return;   // full (core 0 stuck): drop
  evq[h % EVQ] = (uint32_t)type << 16 | (uint32_t)flags << 8 | key;
  evHead.store(h + 1, std::memory_order_release);
}

bool takeEvent(uint32_t &e) {   // core 0
  uint32_t t = evTail.load(std::memory_order_relaxed);
  if (t == evHead.load(std::memory_order_acquire)) return false;
  e = evq[t % EVQ];
  evTail.store(t + 1, std::memory_order_release);
  return true;
}

// core 1's own state
uint8_t keyCount[NKEYS];
bool keyDown[NKEYS];
uint8_t sentFor[NKEYS];     // the hidKey a press acted on, until its release (the map may change while it is held)
bool swallowed[NKEYS];      // pressed while asleep: it only woke the keypad, its release does nothing
uint8_t swCount = 0;
bool swDown = false;
bool swHeld = false;        // the hold action already fired for this press (or the press only woke it)
uint32_t swAt = 0;
volatile int encSteps = 0;
volatile uint8_t encPrev = 0;
volatile int8_t encAcc = 0;

void IRAM_ATTR encISR() {
  static const int8_t table[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};
  uint8_t cur = (digitalRead(ENC_A) << 1) | digitalRead(ENC_B);
  encAcc += table[(encPrev << 2) | cur];
  encPrev = cur;
  if (cur == 3) {  // detent: both high on KY-040
#if defined(BOARD_V2)
    const int dir = -1;   // 12-27: the v2 board's EC11 has A and B the other way round from the KY-040
#else
    const int dir = 1;
#endif
    if (encAcc >= 3) encSteps += dir;
    else if (encAcc <= -3) encSteps -= dir;
    encAcc = 0;
  }
}

// every 100 ms: the room light, and the LEDs' and backlight's levels from it
void ambientLight() {
#if defined(BOARD_V2)
  static uint32_t at = 0;
  static float avg = -1;
  uint32_t now = millis();
  if (now - at < 100) return;
  at = now;
  int raw = analogRead(ALS_PIN);
  avg = avg < 0 ? raw : avg + (raw - avg) / 16.0f;
  float f = logf((avg < 1 ? 1 : avg) / ALS_DARK) / logf((float)ALS_FULL / ALS_DARK);
  f = f < 0 ? 0 : f > 1 ? 1 : f;
  ambient = (uint8_t)(f * 255);
  FastLED.setBrightness((uint8_t)(AMB_LED_MIN + (255 - AMB_LED_MIN) * f));
  uint8_t bl = (uint8_t)(BL_ON * (AMB_BL_MIN + (255 - AMB_BL_MIN) * f) / 255);
  if (abs((int)bl - (int)blNow) >= 2) {
    blNow = bl;
#if HAS_DISPLAY
    if (!asleep) lcd.setBrightness(blNow);
#endif
  }
#endif
}

void setAsleep(bool a) {
  if (a == asleep) return;
  asleep = a;
#if HAS_DISPLAY
  lcd.setBrightness(a ? BL_IDLE : blNow);
#endif
  dirty = true;
  JsonDocument d;
  d["t"] = "op";
  d["k"] = a ? "sleep" : "wake";
  d["v"] = 0;
  sendJson(d);
}

// a key, the knob or a touch: true when it only woke the keypad (the caller then does nothing else)
bool wakeUp() {
  lastUse = millis();
  if (!asleep) return false;
  setAsleep(false);
  return true;
}

void reportKey(int i, bool down) {  // every edge goes to the Mac too: shows wiring faults (the Mac logs each press)
  JsonDocument d;
  d["t"] = "key";
  d["i"] = i;
  d["down"] = down;
  sendJson(d);
}

// every local operation goes to the Mac (the daemon logs it), so the last one before a hang shows
void reportOp(int kind, const char *k, int v) {
  OPMARK(kind, v);
  opCount++;
  JsonDocument d;
  d["t"] = "op";
  d["k"] = k;
  d["v"] = v;
  sendJson(d);
}

// core 0: which keys type, from the keymap and the Mac link; again whenever either changes
void updateHidKeys() {
  bool online = macOnline(), opt = optActive();
  for (int i = 0; i < NKEYS; i++) {
    int lk = localKeyFor(keymap[i]);
    uint8_t v = 0;
    const String &a = keymap[i];
    if (opt && (a == "approve" || a == "deny" || a == "esc" || a == "enter")) v = 0;   // they answer the choices
    else if (custKey[i].key) v = K_LOCAL << 5 | (CUSTOM_LK + 1);   // key:<combo>: always
    else if (lk >= 0 && (LOCAL_KEYS[lk].always || !online)) v = K_LOCAL << 5 | (lk + 1);   // no Mac, or always
    else if (keymap[i] == "talk") v = K_TALK << 5 | (lk + 1);   // held = right Control held: Cadabra records
    else if (keymap[i] == "enter") v = K_ENTER << 5 | (lk + 1); // a Return key: sends what was just dictated
    hidKey[i] = v;
  }
}

// core 1: key i's USB key down or up (v from hidKey)
void typeKey(int i, uint8_t v, bool down) {
  int kind = v >> 5, lk = (v & 31) - 1;
#if defined(ARDUINO_ARCH_RP2040)
  if (lk == CUSTOM_LK) {
    const CustKey &k = custKey[i];
    if (down) {
      for (int m = 0; m < k.nmod; m++) Keyboard.press(k.mods[m]);
      Keyboard.press(k.key);
    } else {
      Keyboard.release(k.key);
      for (int m = k.nmod - 1; m >= 0; m--) Keyboard.release(k.mods[m]);
    }
  } else if (lk >= 0) {
    const LocalKey &k = LOCAL_KEYS[lk];
    if (down) {
      if (k.mod) Keyboard.press(k.mod);
      Keyboard.press(k.key);
    } else {
      Keyboard.release(k.key);
      if (k.mod) Keyboard.release(k.mod);
    }
  }
#endif
  if (kind == K_LOCAL) localHeld[i] = down ? lk + 1 : 0;
  else if (kind == K_TALK) talking = down;
  else if (kind == K_ENTER) entering = down;
}

// core 1: a debounced edge of key i
void keyEdge(int i, bool down) {
  if (down) {
    if (asleep) {                       // asleep: this press only wakes it (its release then does nothing)
      swallowed[i] = true;
      postEvent(EV_KEY_DOWN, F_WOKE, i);
      return;
    }
    uint8_t v = hidKey[i];
    sentFor[i] = v;
    if (v) typeKey(i, v, true);
    postEvent(EV_KEY_DOWN, v ? (F_SENT | (v >> 5) << 2) : 0, i);
  } else {
    uint8_t v = swallowed[i] ? 0 : sentFor[i];
    swallowed[i] = false;
    sentFor[i] = 0;
    if (v) typeKey(i, v, false);
    postEvent(EV_KEY_UP, v ? (F_SENT | (v >> 5) << 2) : 0, i);
  }
}

void debounceKey(int i, bool raw) {
  if (raw != keyDown[i]) {
    if (++keyCount[i] >= 5) {  // 5 scans of 1 ms
      keyDown[i] = raw;
      keyCount[i] = 0;
      keyEdge(i, raw);
    }
  } else {
    keyCount[i] = 0;
  }
}

// core 1 (loop() on the Nano), each 1 ms: the keys and the knob's switch
void scanInputs() {
#if DIRECT_KEYS
  for (int i = 0; i < NKEYS; i++) debounceKey(i, digitalRead(KEY_PINS[i]) == LOW);
#else
  for (int r = 0; r < NROWS; r++) {
    pinMode(ROWS[r], OUTPUT);
    digitalWrite(ROWS[r], LOW);
    delayMicroseconds(10);
    for (int c = 0; c < NCOLS; c++) {
#if defined(BOARD_V2)
      int k = KEY_AT[r][c];
#else
      int k = r * NCOLS + c;
#endif
      if (k >= 0) debounceKey(k, digitalRead(COLS[c]) == LOW);
    }
    pinMode(ROWS[r], INPUT);       // undriven between scans
  }
#endif
  uint32_t now = millis();
  bool raw = digitalRead(ENC_SW) == LOW;
  if (raw != swDown) {
    if (++swCount >= 5) {
      swDown = raw;
      swCount = 0;
      if (raw) {
        swAt = now;
        swHeld = asleep;                 // asleep: this press only wakes it, as if already handled
        postEvent(EV_SW_DOWN, 0, 0);
      } else if (!swHeld) {
        postEvent(EV_SW_PRESS, 0, 0);    // short press: on release
      }
    }
  } else {
    swCount = 0;
  }
  if (swDown && !swHeld && now - swAt >= HOLD_MS) {
    swHeld = true;
    postEvent(EV_SW_HOLD, 0, 0);         // long press: once, while still held
  }
  core1Scans++;
}

#if defined(ARDUINO_ARCH_RP2040)
// Core 1. 1 ms USB frames for the keyboard too (the core's default polls the keyboard every 10 ms).
int usb_hid_poll_interval = 1;

void setup1() {
  while (!core0Ready) delay(1);          // the pins, the USB keyboard and the key map are set up in setup()
}

void loop1() {
  static uint32_t last = 0;
#if defined(BOARD_V2)
  micPump();
#endif
  uint32_t t = micros();
  if (t - last < 1000) return;
  last = t;
  scanInputs();
}
#endif

// core 0: what core 1 saw, in order
void handleEvents() {
  uint32_t e;
  while (takeEvent(e)) {
    int type = e >> 16, fl = (e >> 8) & 0xff, i = e & 0xff, kind = fl >> 2;
    if (type == EV_KEY_DOWN) {
      reportKey(i, true);                // every edge goes to the Mac: shows wiring faults
      bool woke = wakeUp();
      if (fl & F_WOKE) continue;
      if (fl & F_SENT) {                 // already typed on core 1
        if (kind == K_LOCAL) {
          reportOp(10, "local", i);
#if HAS_DISPLAY
          redrawKeyCell(i);              // the key map shows it held
#endif
        } else if (kind == K_TALK) {
          reportOp(7, "talk", 1);        // the LED turns red on its own (showLeds runs every 30 ms): no redraw
        } else {
          reportOp(8, "enter", 1);
        }
      } else if (!woke) {
        OPMARK(1, i);
        opCount++;
        doAction(keymap[i]);
      }
    } else if (type == EV_KEY_UP) {
      reportKey(i, false);
#if HAS_DISPLAY
      if ((fl & F_SENT) && kind == K_LOCAL) redrawKeyCell(i);
#endif
      if ((fl & F_SENT) && kind == K_TALK) reportOp(7, "talk", 0);
    } else if (type == EV_SW_DOWN) {
      wakeUp();
    } else if (type == EV_SW_PRESS) {
      reportOp(3, "press", 0);
#if defined(BOARD_V2)
      // v2 (user, 12-27): the knob's press opens the selected session full screen; pressed again, back to the
      // overview. Choices on screen: the press still answers with the highlighted one.
      if (macOnline() && !optActive()) {
        if (slotByN(sel)) {
          zoomed = !zoomed;
          zoomKey = keyNum(sel);
          scrollY = 0;
          noteShown();
          userPicked();
          dirty = true;
        }
        continue;
      }
#endif
      if (!(optActive() && optAction("knob"))) doAction(pressAction);
    } else if (type == EV_SW_HOLD) {
      reportOp(4, "hold", 0);
      doAction(holdAction);
    }
  }
}

// core 0: the knob's turns, counted by its interrupt
void knobTurns() {
  noInterrupts();
  int steps = encSteps;
  encSteps = 0;
  interrupts();
  if (steps && !wakeUp()) {
#if defined(ARDUINO_ARCH_RP2040)
    if (!macOnline()) {                // standalone: the knob is a mouse wheel
      reportOp(2, "scroll", steps);
      Mouse.move(0, 0, (signed char)constrain(steps * SCROLL_PER_STEP, -127, 127));
      return;
    }
#endif
    reportOp(2, "knob", steps);
#if defined(BOARD_V2)
    if (optActive()) {                 // choices: the knob moves between them
      int n = optCount(pr.q[qi]);
      hi = hi < 0 ? (steps > 0 ? 0 : n - 1) : ((hi + (steps > 0 ? 1 : -1)) % n + n) % n;
      dirty = true;
      return;
    }
    if (zoomed) {                      // one session full screen: the knob scrolls it
      scrollY += steps * KNOB_SCROLL;
      dirty = true;
      return;
    }
#endif
    moveSel(steps > 0 ? 1 : -1);
  }
}

// ---------- LEDs ----------

// LED colours: plain, saturated ones, the first palette (user, 2026-11-29: tried Cadabra's colours on the keys and
// screen, went back to these). The screen's tab strip uses the same hues (stateRGB).
CRGB stateColor(const Slot *s, uint32_t now) {
  if (!s) return CRGB::Black;
  if (s->st == "perm") {
    // waiting for you (user, 12-27: every waiting key moves): a fast blink when the keypad can answer it now; a slow
    // breath (2.4 s, 15%-100%) when it has to be answered in the app (asked in words, handed back after the wait, a
    // terminal session, a plan)
    if (s->waiting) return (now / 300) % 2 ? CRGB::Black : cfg.perm;
    CRGB c = cfg.perm;
    c.nscale8_video(38 + scale8(quadwave8((uint8_t)((now * 256UL / 2400UL) & 0xff)), 217));
    return c;
  }
  if (s->st == "work") return cfg.work;
  if (s->st == "done") return s->unread ? cfg.done : cfg.read;
  if (s->st == "err") return cfg.err;
  return cfg.idle;
}

// a colour the settings app is showing: the name of a cfg colour
bool demoColor(const String &w, CRGB &c) {
  static const struct { const char *name; CRGB LedCfg::*field; } F[] = {
      {"perm", &LedCfg::perm}, {"work", &LedCfg::work}, {"done", &LedCfg::done}, {"read", &LedCfg::read},
      {"err", &LedCfg::err}, {"idle", &LedCfg::idle}, {"approve", &LedCfg::approve}, {"deny", &LedCfg::deny},
      {"talk", &LedCfg::talk}, {"talkOn", &LedCfg::talkOn}, {"enter", &LedCfg::enter},
      {"enterOn", &LedCfg::enterOn}, {"other", &LedCfg::other}, {"offline", &LedCfg::offline},
      {"esc", &LedCfg::esc}, {"backspace", &LedCfg::bksp}};
  for (auto &f : F)
    if (w == f.name) {
      c = cfg.*(f.field);
      return true;
    }
  return false;
}

// a key's LED while the selected session shows choices (false: as usual): keys 1.. in their boxes' colours, bright
// once chosen; approve, deny, Return and Esc lit
bool optLed(const String &a, CRGB &c) {
  PQ &q = pr.q[qi];
  if (a.startsWith("slot")) {
    int k = a.substring(4).toInt() - 1;
    if (k < 0 || k >= optCount(q)) return false;
    bool on = k < q.nopt && (picks[qi] >> k & 1);
    c = CRGB(k < q.nopt ? OPTC[k % 4] : OPT_OTHER);
    if (!(on || k == hi)) c.nscale8_video(cfg.lvKey / 2);   // the chosen / knob's one full, the rest dimmer (12-28: was
                                                            // lvSel 128 for the chosen, under lvKey 160 for the rest)
    return true;
  }
  if (a == "approve") c = cfg.approve;
  else if (a == "deny") c = cfg.deny;
  else if (a == "enter") c = cfg.enterOn;
  else if (a == "esc") c = cfg.esc;
  else return false;
  c.nscale8_video(cfg.lvKey);
  return true;
}

// the talk key at rest (user, 12-27): breathes in its bright purple, a 4 s swell from almost off (8%) to 85%, so
// a press (100%, steady) still stands out; the final level, not scaled again by cfg.lvKey. Steady and dim (cfg.talk
// at the other keys' level) while the mic switch has the microphone off (v2).
CRGB talkRest(uint32_t now) {
  CRGB c = cfg.talk;
#if defined(BOARD_V2)
  if (!micOn()) {
    c.nscale8_video(cfg.lvKey);
    return c;
  }
#endif
  uint8_t b = quadwave8((uint8_t)((now * 256UL / 4000UL) & 0xff));
  c = cfg.talkOn;
  c.nscale8_video(20 + scale8(b, 197));
  return c;
}

void showLeds() {
  uint32_t now = millis();
  bool optOn = optActive();
#if defined(BOARD_V2)
  // the status light, beside the mic switch: on while the switch has the microphone on (v2-requirements #7, "收音时
  // 亮红"; 12-26 the user corrected 0.47, which lit it for a request waiting on the keypad). Also while asleep.
  digitalWrite(STAT_LED, micOn());
#endif
  if (asleep) {
    FastLED.clear(true);
    return;
  }
  bool online = macReady && now - lastFromMac < MAC_QUIET_MS;
  bool demo = (int32_t)(demoUntil - now) > 0;
  bool demoState = demo && (demoWhat == "perm" || demoWhat == "work" || demoWhat == "done" || demoWhat == "read" ||
                            demoWhat == "err" || demoWhat == "idle");
  Slot *cur = slotByN(sel);
  int nslot = 0;
  for (int i = 0; i < NKEYS; i++) {
    CRGB c = CRGB::Black;
    const String &a = keymap[i];
    bool slotKey = online && a.startsWith("slot");
    if (demo && slotKey && demoState) {
      // a state colour on every session key: the first as if selected, the others not
      demoColor(demoWhat, c);
      c.nscale8_video(nslot++ == 0 ? cfg.lvSel : cfg.lvSlot);
    } else if (demo && !demoState && !slotKey && demoColor(demoWhat, c) &&
               (demoWhat == a || demoWhat == a + "On" || demoWhat == "other" || demoWhat == "offline")) {
      c.nscale8_video(cfg.lvKey);   // a key colour on its key (other / offline: on every non-session key)
    } else if (optOn && optLed(a, c)) {
      // the choices' colours
    } else if (!online && (localKeyFor(a) >= 0 || custKey[i].key || localHeld[i])) {
      // standalone keys: the screen's key colours (sessions blue, talk purple, approve green, deny red, enter
      // white), dim, full while held
      bool on = localHeld[i];
      if (a.startsWith("slot")) c = cfg.work;
      else if (a == "talk") c = on && micOn() ? cfg.talkOn : talkRest(now);
      else if (a == "approve") c = cfg.approve;
      else if (a == "deny") c = cfg.deny;
      else if (a == "esc") c = cfg.esc;
      else if (a == "backspace") c = cfg.bksp;
      else if (custKey[i].key) c = on ? cfg.enterOn : cfg.other;
      else c = on ? cfg.enterOn : cfg.enter;   // Return
      if (cfg.hasOwn[i] && a != "talk" && !a.startsWith("slot")) c = cfg.own[i];
      if (!on) c.nscale8_video(cfg.lvKey);   // the other keys' level with the Mac
      if (a == "talk" && !(on && micOn())) c = talkRest(now);
    } else if (!online) {
      c = (i == 0 && (now / 1000) % 2) ? cfg.offline : CRGB::Black;  // slow blink: no Mac
      c.nscale8_video(cfg.lvKey);
    } else if (slotKey) {
      Slot *s = keySlot(a.substring(4).toInt());
      c = stateColor(s, now);
      c.nscale8_video(s && s->n == sel ? cfg.lvSel : cfg.lvSlot);
    } else if ((a == "approve" || a == "deny") && localKeyFor(a) >= 0 && LOCAL_KEYS[localKeyFor(a)].always) {
      // Tab / Esc with the Mac too (user, 2026-11-30): always lit, half bright; full while the selected session
      // waits for a decision or while held
      c = cfg.hasOwn[i] ? cfg.own[i] : a == "approve" ? cfg.approve : cfg.deny;
      if (!localHeld[i] && !(cur && cur->waiting)) c.nscale8_video(cfg.lvKey / 2);
    } else {
      if (a == "next" || a == "prev") c = stateColor(cur, now);
      else if (a == "approve") c = (cur && cur->waiting) ? cfg.approve : CRGB::Black;
      else if (a == "deny") c = (cur && cur->waiting) ? cfg.deny : CRGB::Black;
      else if (a == "talk") c = talking && micOn() ? cfg.talkOn : talkRest(now);  // talkOn while held; dim with the mic off
      else if (a == "enter") c = entering ? cfg.enterOn : cfg.enter;
      else if (a == "esc") c = cfg.esc;
      else if (a == "backspace") c = cfg.bksp;
      else if (a == "seen") c = cfg.other;
      else if (custKey[i].key) c = localHeld[i] ? cfg.enterOn : cfg.other;
      bool full = localHeld[i] || (a == "enter" && entering) || (a == "talk" && talking && micOn());   // held: 100%
      if (cfg.hasOwn[i] && a != "talk") {
        c = cfg.own[i];      // its own colour; approve / deny only while the selected session waits, as before
        if ((a == "approve" || a == "deny") && !(cur && cur->waiting)) c = CRGB::Black;
      }
      if (!full || !cfg.hasOwn[i]) c.nscale8_video(cfg.lvKey);
      if (a == "talk" && !(talking && micOn())) c = talkRest(now);    // its own level
    }
    c.nscale8(cfg.trim[i]);
    if (LED_FOR_KEY[i] < NLEDS) leds[LED_FOR_KEY[i]] = c;
  }
  FastLED.show();
}

// ---------- screen ----------

#if HAS_DISPLAY
uint16_t rgbHex(uint32_t hex) { return lcd.color565(hex >> 16, (hex >> 8) & 0xff, hex & 0xff); }
// Screen palette: black page, white / grey text, and the state colours of the first palette, the LEDs' hues
// (user, 2026-11-29). The RP2040 canvas is 8 bit (RGB332), so a darkened shade would land on another hue: the tab
// strip fills a tab with the state colour itself, never a dimmed one.
#if defined(BOARD_V2)
// v2: Abra's light language (docs/visual-language.md, user 12-27): a near-black page, dark cards edged in their
// state colour, the selected card filled with it; flat title bars with a line in the state colour. 16-bit canvas.
static const uint32_t S_BG = 0x121016, S_TAB = 0x121016, S_TEXT = 0xFFFFFF, S_BODY = 0xC9C6D4, S_MUTED = 0x8A8696,
                      S_LINE = 0x2E2B36, S_TRACK = 0x2A2731, S_BAR = 0x5E5B68, S_TOAST = 0x1C1A22,
                      S_TOOL = 0xF7C548, S_LINK = 0x28C85A, S_NOMAC = 0xA066FF, S_PANEL = 0x1C1A22,
                      S_EDGE = 0x2E2B36, S_RAISED = 0x26232E;
static const uint32_t C_GOLD = 0xF7C548;   // the star: the one thing Abra shares with Cadabra
#else
static const uint32_t S_BG = 0x000000, S_TAB = 0x000000, S_TEXT = 0xFFFFFF, S_BODY = 0xD2D2D2, S_MUTED = 0x969696,
                      S_LINE = 0x323232, S_TRACK = 0x303030, S_BAR = 0x787878, S_TOAST = 0x1E1E1E,
                      S_TOOL = 0xE6C07B, S_LINK = 0x288C46, S_NOMAC = 0xC878FF, S_PANEL = 0x16161A,
                      S_EDGE = 0x2D2D32, S_RAISED = 0x26262C;
#endif
uint16_t stateRGB(const String &st) {   // the LEDs' hues
  if (st == "perm") return rgbHex(S_PERM);
  if (st == "work") return rgbHex(S_WORK);
  if (st == "done") return rgbHex(S_DONE);
  if (st == "err") return rgbHex(S_ERR);
  return rgbHex(S_IDLE);
}

#if defined(BOARD_V2)
uint32_t stateHex(const String &st) {
  if (st == "perm") return S_PERM;
  if (st == "work") return S_WORK;
  if (st == "done") return S_DONE;
  if (st == "err") return S_ERR;
  return S_IDLE;
}
uint32_t mixHex(uint32_t a, uint32_t b, float t) {   // a to b by t
  uint32_t r = 0;
  for (int sh = 0; sh <= 16; sh += 8) {
    int ca = (a >> sh) & 0xff, cb = (b >> sh) & 0xff;
    r |= (uint32_t)(ca + (cb - ca) * t + .5f) << sh;
  }
  return r;
}
// a rounded box in the brand gradient: diagonal (top-left c0 to bottom-right c1) or across (left to right)
template <typename G>
void gradBox(G &g, int x, int y, int w, int h, int r, uint32_t c0, uint32_t c1, bool diag = true) {
  for (int i = 0; i < w; i++) {
    int in = 0;                         // the corners: rows left out at this column
    int dx = i < r ? r - i : i >= w - r ? i - (w - 1 - r) : 0;
    if (dx > 0) in = r - (int)sqrtf((float)(r * r - dx * dx));
    if (!diag) {
      g.drawFastVLine(x + i, y + in, h - 2 * in, rgbHex(mixHex(c0, c1, (float)i / (w - 1))));
      continue;
    }
    for (int j = in; j < h - in; j++)
      g.drawPixel(x + i, y + j, rgbHex(mixHex(c0, c1, ((float)i / (w - 1) + (float)j / (h - 1)) / 2)));
  }
}
uint32_t onFill(uint32_t c) {   // the text colour on a fill: near-black on a light colour (amber), else white
  int y = (((c >> 16) & 0xff) * 299 + ((c >> 8) & 0xff) * 587 + (c & 0xff) * 114) / 1000;
  return y > 150 ? S_BG : 0xFFFFFF;
}
template <typename G>
void starAt(G &g, int cx, int cy, int r, uint16_t col) {   // Cadabra's gold star: five points
  float px[10], py[10];
  for (int k = 0; k < 10; k++) {
    float a = -1.5708f + k * 0.6283f, rr = k % 2 ? r * .45f : r;
    px[k] = cx + rr * cosf(a);
    py[k] = cy + rr * sinf(a);
  }
  for (int k = 0; k < 10; k++)
    g.fillTriangle(cx, cy, (int)px[k], (int)py[k], (int)px[(k + 1) % 10], (int)py[(k + 1) % 10], col);
}
#endif

const char *stateLabel(const Slot &s) {   // v2's screen
  if (s.st == "perm") return s.tool == "AskUserQuestion" ? TR("要你选", "Pick one") : s.rid.length() ? TR("要你批准", "Approve?")
                                                                                     : TR("等你回答", "Needs you");
  if (s.st == "work") return TR("进行中", "Working");
  if (s.st == "done") return s.unread ? TR("完成 · 新", "Done · new") : TR("完成", "Done");
  if (s.st == "err") return TR("出错", "Error");
  return TR("空闲", "Idle");
}

const char *stateName(const Slot &s) {
  if (s.st == "perm") return s.waiting ? "Approve?" : "Ask (app)";
  if (s.st == "work") return "Working";
  if (s.st == "done") return s.unread ? "Done, new" : "Done";
  if (s.st == "err") return "Error";
  return "Idle";
}

// Text in two fonts (user, 2026-11-24): Latin in FreeSans (Helvetica/Arial style), commands in FreeMono, Chinese
// in Noto Sans SC (Source Han Sans, picked over efont); one baseline for both.
#if defined(BOARD_V2)
static MixFont F_TITLE = {nullptr, &N28B, 26};     // not const: with no fonts in flash, fontsBegin gives them a
static MixFont F_BODY = {nullptr, &N20, 19};       // built-in Latin font
static MixFont F_BOLD = {nullptr, &N20B, 19};
static MixFont F_MONO = {nullptr, &N20, 19, &JM18};           // commands and code: JetBrains Mono, Chinese in N20
static MixFont F_TAB = {nullptr, &N15, 14};
static MixFont F_KEY = {nullptr, &N17B, 16};

// the fonts in flash (tools/fontblob.py's layout): point N20 etc. at their tables there
void fontsBegin() {
  const uint8_t *b = (const uint8_t *)FONT_BLOB_ADDR;
  uint32_t ver, crc, nf;
  memcpy(&ver, b + 4, 4);
  memcpy(&crc, b + 8, 4);
  memcpy(&nf, b + 12, 4);
  if (memcmp(b, "ABFT", 4) || ver != 1 || nf > 16) {
    fontsState = 1;            // none: Latin in the built-in fonts, no Chinese, and the screen says how to fix it
    F_TITLE.lat = &fonts::FreeSansBold12pt7b;
    F_BODY.lat = F_MONO.lat = F_TAB.lat = &fonts::FreeSans9pt7b;
    F_BOLD.lat = F_KEY.lat = &fonts::FreeSansBold9pt7b;
    F_MONO.latc = nullptr;
    return;
  }
  fontsState = crc == FONT_BLOB_CRC ? 0 : 2;
  struct { const char *name; CJKFont *f; } want[] = {{"N20", &N20}, {"N20B", &N20B}, {"N28B", &N28B}, {"N15", &N15},
                                                     {"N17B", &N17B}, {"JM18", &JM18}};
  for (uint32_t i = 0; i < nf; i++) {
    const uint8_t *e = b + 16 + 24 * i;
    uint32_t c, g, bits;
    uint16_t n;
    memcpy(&c, e + 8, 4);
    memcpy(&g, e + 12, 4);
    memcpy(&bits, e + 16, 4);
    memcpy(&n, e + 20, 2);
    for (auto &w : want)
      if (!strncmp((const char *)e, w.name, 8))
        *w.f = {(const uint16_t *)(b + c), (const CJKGlyph *)(b + g), b + bits, n, e[22], e[23]};
  }
}
static const int BODY_LH = 27, TAB_LH = 17, FOOT_TY = 2, KM_SUB_Y = 47;   // line heights; footer text, key map subtitle
#else
static const MixFont F_TITLE = {&fonts::FreeSansBold12pt7b, &SC22B, 21};
static const MixFont F_BODY = {&fonts::FreeSans9pt7b, &WQ16, 15};
static const MixFont F_BOLD = {&fonts::FreeSansBold9pt7b, &WQ16, 15};
static const MixFont F_MONO = {&fonts::FreeMono9pt7b, &WQ16, 15};   // commands and code (user)
static const MixFont F_TAB = {nullptr, &FP12, 10};                  // tab labels: Fusion Pixel for Latin too
static const MixFont F_KEY = F_BOLD;
static const int BODY_LH = 20, TAB_LH = 13, FOOT_TY = 4, KM_SUB_Y = 44;
#endif

// a request whose summary is a command, a path or code: shown in the monospaced font
bool codeTool(const String &tool) {
  return tool == "Bash" || tool == "Edit" || tool == "MultiEdit" || tool == "Write" || tool == "Read" ||
         tool == "NotebookEdit" || tool == "Grep" || tool == "Glob";
}

int u8len(uint8_t c) { return c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : c >= 0xC0 ? 2 : 1; }

// the code point of the UTF-8 sequence at s[i]
uint32_t u8code(const String &s, int i) {
  uint8_t c = s[i];
  int n = u8len(c);
  uint32_t v = n == 1 ? c : n == 2 ? (c & 0x1F) : n == 3 ? (c & 0x0F) : (c & 0x07);
  for (int k = 1; k < n && i + k < (int)s.length(); k++) v = (v << 6) | ((uint8_t)s[i + k] & 0x3F);
  return v;
}

const CJKGlyph *cjkGlyph(const CJKFont *f, uint32_t code) {
  if (code > 0xFFFF) return nullptr;
  int lo = 0, hi = f->n - 1;
  while (lo <= hi) {
    int m = (lo + hi) / 2;
    if (f->codes[m] == code) return &f->glyphs[m];
    if (f->codes[m] < code) lo = m + 1;
    else hi = m - 1;
  }
  return nullptr;
}

int cjkAdvance(const CJKFont *f, uint32_t code) {
  const CJKGlyph *g = cjkGlyph(f, code);
  return g ? g->adv : (f->px ? f->px : 22) / 2;
}

// a 4-bit glyph at (x0, y0) in colour col: into a 16-bit canvas each pixel is mixed with what is already there
// (the clip rectangle holds); elsewhere (the 8-bit canvas, the panel itself) a pixel at least half covered is drawn
template <typename G>
void drawAlphaGlyph(G &g, const uint8_t *bits, int x0, int y0, int w, int h, uint32_t col) {
  int32_t cx, cy, cw, ch;
  g.getClipRect(&cx, &cy, &cw, &ch);
  int stride = (w + 1) / 2;
  if constexpr (std::is_same<G, LGFX_Sprite>::value) {
    if (g.getColorDepth() == 16) {
      uint16_t *buf = (uint16_t *)g.getBuffer();   // RGB565, bytes swapped
      int W = g.width();
      int fr = col >> 19 & 31, fg = col >> 10 & 63, fb = col >> 3 & 31;
      for (int yy = 0; yy < h; yy++) {
        int y = y0 + yy;
        if (y < cy || y >= cy + ch) continue;
        const uint8_t *row = bits + yy * stride;
        for (int xx = 0; xx < w; xx++) {
          int a = xx & 1 ? row[xx >> 1] & 15 : row[xx >> 1] >> 4, x = x0 + xx;
          if (!a || x < cx || x >= cx + cw) continue;
          uint16_t &p = buf[y * W + x];
          if (a == 15) {
            p = __builtin_bswap16((uint16_t)(fr << 11 | fg << 5 | fb));
            continue;
          }
          uint16_t v = __builtin_bswap16(p);
          int br = v >> 11, bg = v >> 5 & 63, bb = v & 31;
          br += (fr - br) * a / 15;
          bg += (fg - bg) * a / 15;
          bb += (fb - bb) * a / 15;
          p = __builtin_bswap16((uint16_t)(br << 11 | bg << 5 | bb));
        }
      }
      return;
    }
  }
  for (int yy = 0; yy < h; yy++)
    for (int xx = 0; xx < w; xx++) {
      int a = xx & 1 ? bits[yy * stride + (xx >> 1)] & 15 : bits[yy * stride + (xx >> 1)] >> 4;
      if (a >= 8) g.drawPixel(x0 + xx, y0 + yy, lgfx::rgb888_t(col));
    }
}

// calls fn(run, isLatin) for each run of Latin / non-Latin characters
template <typename F>
void eachRun(const String &s, F fn) {
  int i = 0, n = s.length();
  while (i < n) {
    bool a = (uint8_t)s[i] < 0x80;
    int j = i;
    while (j < n && (((uint8_t)s[j] < 0x80) == a)) j += a ? 1 : u8len(s[j]);
    fn(s.substring(i, j), a);
    i = j;
  }
}

template <typename G>
int mixWidth(G &g, const String &s, const MixFont &f) {
  int w = 0;
  eachRun(s, [&](const String &run, bool lat) {
    if (lat && f.lat && !f.latc) {   // no Latin font: the CJK table draws ASCII too
      g.setFont(f.lat);
      w += g.textWidth(run);
    } else {
      const CJKFont *t = lat && f.latc ? f.latc : f.cjk;
      for (int i = 0; i < (int)run.length(); i += u8len(run[i])) w += cjkAdvance(t, u8code(run, i));
    }
  });
  return w;
}

// draws s with its top at y in the current text colour; returns the x after it
template <typename G>
int mixDraw(G &g, const String &s, int x, int y, const MixFont &f) {
  uint32_t col = g.getTextStyle().fore_rgb888;
  int base = y + f.asc;
  g.setTextDatum(textdatum_t::baseline_left);
  eachRun(s, [&](const String &run, bool lat) {
    if (lat && f.lat && !f.latc) {   // no Latin font: the CJK table draws ASCII too
      g.setFont(f.lat);
      g.drawString(run, x, base);
      x += g.textWidth(run);
      return;
    }
    const CJKFont *t = lat && f.latc ? f.latc : f.cjk;
    for (int i = 0; i < (int)run.length(); i += u8len(run[i])) {
      uint32_t code = u8code(run, i);
      const CJKGlyph *gl = cjkGlyph(t, code);
      if (gl) {
        if (gl->w) {
          if (t->bpp == 4) drawAlphaGlyph(g, t->bits + gl->off, x + gl->xo, base + gl->yo, gl->w, gl->h, col);
          else g.drawBitmap(x + gl->xo, base + gl->yo, t->bits + gl->off, gl->w, gl->h, lgfx::rgb888_t(col));
        }
        x += gl->adv;
      } else {
        x += cjkAdvance(t, code);          // not in the font (emoji...): a gap
      }
    }
  });
  g.setTextDatum(textdatum_t::top_left);
  return x;
}

// Draws `text` wrapped to width w starting at (x, y); returns the y below the last line. Stops at maxY, unless
// `all`: then it lays out the whole text (for scrolling), drawing only the lines between clipTop and maxY.
// Latin words move to the next line whole (user, 2026-11-24); Chinese breaks anywhere.
template <typename G>
int drawWrapped(G &g, const String &text, int x, int y, int w, int lineH, int maxY, const MixFont &f,
                int clipTop = -100000, bool all = false) {
  String line;
  int i = 0, n = text.length();
  auto emit = [&](const String &l, int ly) {
    if (ly + lineH > clipTop && ly < maxY) mixDraw(g, l, x, ly, f);
  };
  while (i < n && (all || y + lineH <= maxY)) {
    int len = u8len(text[i]);
    String ch = text.substring(i, i + len);
    i += len;
    if (ch == "\n") {
      emit(line, y);
      y += lineH;
      line = "";
    } else if (mixWidth(g, line + ch, f) > w) {
      String rest = ch;
      if (len == 1 && ch != " ") {           // inside a Latin word: break at the last space, if the word fits a line
        int sp = line.lastIndexOf(' ');
        bool word = sp > 0;
        for (int k = sp + 1; word && k < (int)line.length(); k++) word = (uint8_t)line[k] < 0x80;
        if (word && mixWidth(g, line.substring(sp + 1) + ch, f) <= w) {
          rest = line.substring(sp + 1) + ch;
          line = line.substring(0, sp);
        }
      }
      emit(line, y);
      y += lineH;
      line = rest == " " ? "" : rest;
    } else {
      line += ch;
    }
  }
  if (line.length() && (all || y + lineH <= maxY)) {
    emit(line, y);
    y += lineH;
  }
  return y;
}

// 480x320 landscape, one session per page (user, 2026-11-24): a tab strip across the top (one tab per session,
// coloured by state, tap one to go there), the selected session filling the page below, the Mac link at the
// bottom right (no page dots: user). Swipe left / right, the knob or a session key moves between pages.
static const int TAB_H = 44, PAGE_Y = 52, FOOT_Y = 294;

// The tab strip shows at most TAB_VIS tabs (user, 2026-11-29: 6, one per session key); with more sessions an
// arrow at each end that has more says how many (+n, in the colour of one of them that needs you), the strip
// scrolls sideways under a finger or a tap on an arrow, and follows the selection when a key or the knob moves it.
static const int TAB_VIS = 6, TAB_ARROW = 18;
int tabFirst = 0, tabFollowed = -1;   // first tab shown; the selection the strip last scrolled to
bool tabsScroll() { return nslots > TAB_VIS; }
int tabMaxFirst() { return tabsScroll() ? nslots - TAB_VIS : 0; }

// the rectangle of slots[i]; false when it is scrolled out of sight
bool tabRect(int i, int &x, int &w) {
  if (!tabsScroll()) {
    int n = nslots < 1 ? 1 : nslots;
    w = 480 / n;
    x = i * w;
    return true;
  }
  w = (480 - 2 * TAB_ARROW) / TAB_VIS;
  x = TAB_ARROW + (480 - 2 * TAB_ARROW - TAB_VIS * w) / 2 + (i - tabFirst) * w;
  return i >= tabFirst && i < tabFirst + TAB_VIS;
}

void tabsFollowSel() {
  tabFirst = constrain(tabFirst, 0, tabMaxFirst());
  if (sel == tabFollowed) return;
  tabFollowed = sel;
  int i = posOf(sel) - 1;
  if (i < 0) return;
  if (i < tabFirst) tabFirst = i;
  else if (i >= tabFirst + TAB_VIS) tabFirst = i - TAB_VIS + 1;
}

// a session name for a tab: the part before the first colon ("AOS eval: memory probes" -> "AOS eval")
String shortName(const String &name) {
  int c = name.indexOf(':'), cc = name.indexOf("\xEF\xBC\x9A");   // ASCII colon, full-width colon
  if (cc >= 0 && (c < 0 || cc < c)) c = cc;
  String s = c > 0 ? name.substring(0, c) : name;
  s.trim();
  return s;
}

// s cut at a whole character so it is at most maxW wide in font f
template <typename G>
String fitText(G &g, String s, const MixFont &f, int maxW) {
  while (s.length() && mixWidth(g, s, f) > maxW) {
    int i = s.length() - 1;
    while (i > 0 && ((uint8_t)s[i] & 0xC0) == 0x80) i--;   // back to the first byte of the last UTF-8 character
    s.remove(i);
  }
  s.trim();
  return s;
}

// s on at most two lines: the first at most w1 wide, broken after the last whole word that fits (else between two
// characters), the rest cut to w2
template <typename G>
void twoLines(G &g, const String &s, const MixFont &f, int w1, int w2, String &a, String &b) {
  a = s;
  b = "";
  if (mixWidth(g, s, f) <= w1) return;
  int cut = 0, space = -1;
  for (int i = 0; i < (int)s.length(); i += u8len(s[i])) {
    int next = i + u8len(s[i]);
    if (mixWidth(g, s.substring(0, next), f) > w1) break;
    cut = next;
    if (s[i] == ' ' && i > 1) space = i;      // not the one after the key number
  }
  if (space > 0 && cut < (int)s.length() && s[cut] != ' ') cut = space;
  if (cut == 0) cut = u8len(s[0]);
  a = s.substring(0, cut);
  a.trim();
  b = fitText(g, s.substring(cut), f, w2);
}

// the arrow at one end of the strip and how many tabs lie beyond it, in the colour of one that needs you (a request
// first, then an unread reply), else grey
template <typename G>
void drawTabArrow(G &g, bool left, int from, int to) {
  uint32_t c = S_MUTED;
  for (int i = from; i < to; i++)
    if (slots[i].waiting) c = S_PERM;
  if (c == S_MUTED)
    for (int i = from; i < to; i++)
      if (slots[i].st == "done" && slots[i].unread) c = S_DONE;
  uint16_t col = rgbHex(c);
  int cx = left ? TAB_ARROW / 2 : 480 - TAB_ARROW / 2, cy = (TAB_H - 4) / 2;
  if (left) g.fillTriangle(cx + 4, cy - 8, cx + 4, cy + 8, cx - 4, cy, col);
  else g.fillTriangle(cx - 4, cy - 8, cx - 4, cy + 8, cx + 4, cy, col);
  String n = "+" + String(to - from);
  g.setTextColor(col);
  mixDraw(g, n, cx - mixWidth(g, n, F_TAB) / 2, cy + 10, F_TAB);
}

template <typename G>
void drawTabs(G &g) {
  // each tab in its session's state colour, the same as that key's LED (user, 2026-11-29): the selected tab filled
  // with it (black text), the others black with the name in it and a 4 px bar along the bottom
  tabsFollowSel();
  for (int i = 0; i < nslots; i++) {
    const Slot &s = slots[i];
    int x, w;
    if (!tabRect(i, x, w)) continue;
    bool on = s.n == sel;
    uint16_t sc = stateRGB(s.st);
    g.fillRect(x + 1, 0, w - 2, TAB_H, on ? sc : rgbHex(S_TAB));
    if (!on) g.fillRect(x + 1, TAB_H - 4, w - 2, 4, sc);
    g.setTextColor(on ? TFT_BLACK : sc);
    // the key number and the name's first part on one or two lines (user, 2026-11-29); the first line keeps clear
    // of the "needs you" dot in the top right corner
    String l1, l2;
    twoLines(g, String(i + 1) + " " + shortName(s.name), F_TAB, w - 16, w - 6, l1, l2);
    const int lh = TAB_LH;
    int ty = l2.length() ? (TAB_H - 4 - 2 * lh) / 2 + 1 : (TAB_H - 4 - lh) / 2;
    mixDraw(g, l1, x + (w - mixWidth(g, l1, F_TAB)) / 2, ty, F_TAB);
    if (l2.length()) mixDraw(g, l2, x + (w - mixWidth(g, l2, F_TAB)) / 2, ty + lh, F_TAB);
    if (s.waiting || (s.st == "done" && s.unread)) g.fillCircle(x + w - 8, 8, 4, on ? TFT_BLACK : sc);   // needs you
  }
  if (tabsScroll()) {
    if (tabFirst > 0) drawTabArrow(g, true, 0, tabFirst);
    if (tabFirst + TAB_VIS < nslots) drawTabArrow(g, false, tabFirst + TAB_VIS, nslots);
  }
}

// The page body (request or latest message) scrolls: drag it up or down (user, 2026-11-29). It starts at the top
// again when the page shows another session or another request.
String scrollFor;

// the scrolling body: text from bodyTop down to FOOT_Y, a thin bar on the right when it does not fit
template <typename G>
void drawBody(G &g, const String &text, int bodyTop, const MixFont &f) {
  int viewH = FOOT_Y - 2 - bodyTop;
  if (scrollY > scrollMax) scrollY = scrollMax;
  if (scrollY < 0) scrollY = 0;
  g.setClipRect(0, bodyTop, 480, viewH);
  int end = drawWrapped(g, text, 12, bodyTop - scrollY, 456, BODY_LH, FOOT_Y - 2, f, bodyTop, true);
  g.clearClipRect();
  int contentH = end + scrollY - bodyTop;
  scrollMax = contentH > viewH ? contentH - viewH : 0;
  if (scrollY > scrollMax) scrollY = scrollMax;
  if (scrollMax) {
    int barH = viewH * viewH / contentH;
    if (barH < 16) barH = 16;
    int barY = bodyTop + (viewH - barH) * scrollY / scrollMax;
    g.fillRect(474, bodyTop, 3, viewH, rgbHex(S_TRACK));
    g.fillRect(474, barY, 3, barH, rgbHex(S_BAR));
  }
}

// ---- Markdown on the zoom page (user, 12-27: "simple Markdown formatting") ----------------------------------
// md.h splits the reply into lines and styled spans; this lays them out once per text (wrapped to the page, cached
// while it scrolls) and draws the visible rows. Headings bold and white (# and ## at title size), **bold** white,
// `code` in the monospaced font on a raised chip, code blocks on a panel, bullets as dots with a hanging indent,
// numbers, quotes with a bar, rules, link text in blue, ~~strike~~ muted. docs/visual-language.md has the rules.
struct MdPiece {
  String text;
  uint8_t style;
  int16_t x, w;
};
struct MdRow {
  int16_t y, h;
  uint8_t kind, level;
  int16_t x0;          // where the marker / quote bar goes
  bool first;          // the block's first row: it carries the marker
  String marker;
  std::vector<MdPiece> pcs;
};
std::vector<MdRow> mdRows;
String mdFor;
int mdHeight = 0;

String mdPlain(const String &s) { return String(md::plain(std::string(s.c_str())).c_str()); }

const MixFont &mdFont(uint8_t style, uint8_t kind, uint8_t level) {
  if (kind == md::CODE || style == md::CODE_SPAN) return F_MONO;
  if (kind == md::HEADING && level <= 2) return F_TITLE;
  if (kind == md::HEADING || style == md::BOLD) return F_BOLD;
  return F_BODY;
}

template <typename G>
void mdLayout(G &g, const String &text) {
  mdRows.clear();
  std::vector<md::Line> lines = md::parse(std::string(text.c_str()));
  const int X = 12, W = 456;
  int y = 0;
  bool prevCode = false;
  for (const md::Line &L : lines) {
    if (L.kind == md::BLANK) {
      y += 10;
      continue;
    }
    bool code = L.kind == md::CODE;
    if (code != prevCode && !mdRows.empty()) y += 4;   // room for the code panel's edge
    prevCode = code;
    MdRow row;
    row.kind = L.kind;
    row.level = L.level;
    row.first = true;
    if (L.kind == md::RULE) {
      row.y = y;
      row.h = 16;
      row.x0 = X;
      mdRows.push_back(row);
      y += 16;
      continue;
    }
    bool big = L.kind == md::HEADING && L.level <= 2;
    if (L.kind == md::HEADING && !mdRows.empty()) y += 6;
    int lh = big ? 36 : code ? 24 : BODY_LH;
    int indent = L.kind == md::BULLET || L.kind == md::NUMBER ? 16 * L.level
                 : L.kind == md::QUOTE                    ? 14 * (L.level + 1)
                                                          : 0;
    int textX = X + indent, maxX = X + W;
    row.x0 = X + indent;
    if (L.kind == md::BULLET) {
      row.marker = L.marker.c_str();
      textX += row.marker.length() ? mixWidth(g, row.marker, F_BODY) + 6 : 18;
    } else if (L.kind == md::NUMBER) {
      row.marker = L.marker.c_str();
      int mw = mixWidth(g, row.marker, F_BODY) + 6;
      textX += mw < 24 ? 24 : mw;
    } else if (code) {
      textX = X + 8;
      maxX = X + W - 8;
    }
    row.y = y;
    row.h = lh;
    int x = textX;
    auto newRow = [&]() {
      mdRows.push_back(row);
      y += lh;
      row.pcs.clear();
      row.y = y;
      row.first = false;
      x = textX;
    };
    auto add = [&](const String &u, uint8_t st, int uw) {
      if (!row.pcs.empty() && row.pcs.back().style == st && row.pcs.back().x + row.pcs.back().w == x) {
        row.pcs.back().text += u;
        row.pcs.back().w += uw;
      } else {
        row.pcs.push_back({u, st, (int16_t)x, (int16_t)uw});
      }
      x += uw;
    };
    for (const md::Span &sp : L.spans) {
      const MixFont &f = mdFont(sp.style, L.kind, L.level);
      String s = sp.text.c_str();
      int i = 0, n = s.length();
      while (i < n) {   // units: a Latin word, one space, or one Chinese character
        int j = i;
        if (s[i] == ' ') j = i + 1;
        else if ((uint8_t)s[i] < 0x80)
          while (j < n && (uint8_t)s[j] < 0x80 && s[j] != ' ') j++;
        else j = i + u8len(s[i]);
        String u = s.substring(i, j);
        i = j;
        int uw = mixWidth(g, u, f);
        if (x + uw > maxX && x > textX) {
          newRow();
          if (u == " " && !code) continue;   // no space at the start of a wrapped row
        }
        if (uw > maxX - textX) {             // longer than a whole row: break it anywhere
          for (int k = 0; k < (int)u.length();) {
            int l = u8len(u[k]);
            String ch = u.substring(k, k + l);
            k += l;
            int cw = mixWidth(g, ch, f);
            if (x + cw > maxX && x > textX) newRow();
            add(ch, sp.style, cw);
          }
          continue;
        }
        add(u, sp.style, uw);
      }
    }
    mdRows.push_back(row);
    y += lh;
  }
  mdHeight = y;
}

template <typename G>
void drawMarkdown(G &g, const String &text, int bodyTop) {
  if (text != mdFor) {
    mdFor = text;
    mdLayout(g, text);
  }
  int viewH = FOOT_Y - 2 - bodyTop;
  scrollMax = mdHeight > viewH ? mdHeight - viewH : 0;
  if (scrollY > scrollMax) scrollY = scrollMax;
  if (scrollY < 0) scrollY = 0;
  int oy = bodyTop - scrollY, bottom = FOOT_Y - 2;
  g.setClipRect(0, bodyTop, 480, viewH);
  for (size_t i = 0; i < mdRows.size();) {   // code blocks: one panel behind their rows
    if (mdRows[i].kind != md::CODE) {
      i++;
      continue;
    }
    size_t j = i;
    while (j < mdRows.size() && mdRows[j].kind == md::CODE) j++;
    int top = oy + mdRows[i].y - 3, bot = oy + mdRows[j - 1].y + mdRows[j - 1].h + 1;
    if (bot > bodyTop && top < bottom) g.fillRoundRect(12, top, 456, bot - top, 6, rgbHex(S_PANEL));
    i = j;
  }
  for (const MdRow &r : mdRows) {
    int ry = oy + r.y;
    if (ry + r.h <= bodyTop || ry >= bottom) continue;
    if (r.kind == md::RULE) {
      g.drawFastHLine(12, ry + r.h / 2, 456, rgbHex(S_EDGE));
      continue;
    }
    if (r.kind == md::QUOTE)
      for (int q = 0; q <= r.level; q++) g.fillRect(12 + 14 * q, ry, 3, r.h, rgbHex(S_EDGE));
    if (r.first && (r.kind == md::BULLET || r.kind == md::NUMBER)) {
      g.setTextColor(rgbHex(S_MUTED));
      if (r.marker.length()) mixDraw(g, r.marker, r.x0, ry, F_BODY);
      else g.fillCircle(r.x0 + 6, ry + 13, r.level ? 2 : 3, rgbHex(S_MUTED));
    }
    for (const MdPiece &p : r.pcs) {
      uint32_t col = S_BODY;
      if (r.kind == md::HEADING || p.style == md::BOLD) col = S_TEXT;
      if (p.style == md::LINK) col = S_WORK;
      if (p.style == md::MUTED || (r.kind == md::QUOTE && p.style == md::BODY)) col = S_MUTED;
      if (p.style == md::CODE_SPAN && r.kind != md::CODE) {
        g.fillRoundRect(p.x - 3, ry + 1, p.w + 6, r.h - 3, 4, rgbHex(S_RAISED));
        col = S_TEXT;
      }
      g.setTextColor(rgbHex(col));
      mixDraw(g, p.text, p.x, ry, mdFont(p.style, r.kind, r.level));
    }
  }
  g.clearClipRect();
  if (scrollMax) {
    int contentH = mdHeight;
    int barH = viewH * viewH / contentH;
    if (barH < 16) barH = 16;
    int barY = bodyTop + (viewH - barH) * scrollY / scrollMax;
    g.fillRect(474, bodyTop, 3, viewH, rgbHex(S_TRACK));
    g.fillRect(474, barY, 3, barH, rgbHex(S_BAR));
  }
}

// Standalone mode's screen: the keys as they sit on the keypad, each with what it types, and the knob (user,
// 2026-11-30). Units of 84 x 56 px with 8 px gaps: rows 1-2 are sessions 1-3 / 4-6 with the knob to their right,
// row 3 is talk (2u), approve, deny, enter. A held key is drawn filled. screen_mock.py draws the same.
#if defined(BOARD_V2)
static const int KM_X = 16, KM_Y = 76, KM_U = 84, KM_H = 52, KM_G = 8, KM_R = 10;   // 4 rows: down to y 308
#else
static const int KM_X = 16, KM_Y = 72, KM_U = 84, KM_H = 56, KM_G = 8, KM_R = 10;
#endif
// A white page (user, 2026-11-30: nicer colours, low saturation, then a white background). Keys by function, a pale
// fill with dark text, and the deeper shade of the same hue with white text while held: blue sessions, purple talk,
// green approve, red deny, grey enter; the knob ring lavender. All on RGB332 shades (the 8-bit canvas).
static const uint32_t KM_BG = 0xFFFFFF, KM_INK = 0x242455, KM_SUB = 0x6D6D55, KM_KNOB = 0x926DAA;
// a key's two shades as one 0xPPPPPPDDDDDD-style pair: pale in the high 32 bits, deep in the low (a struct in the
// signature would trip the Arduino prototype generator)
uint64_t keyTone(const String &a) {
  if (a.startsWith("slot")) return 0xB6DBFFULL << 32 | 0x496DAA;
  if (a == "talk") return 0xDBB6FFULL << 32 | 0x6D49AA;
  if (a == "approve") return 0xB6DBAAULL << 32 | 0x499255;
  if (a == "deny") return 0xFFB6AAULL << 32 | 0x924955;
  return 0xB6B6AAULL << 32 | 0x494955;
}
template <typename G>
void drawKeyBox(G &g, int x, int y, int w, const String &label, uint64_t tone, bool held) {
  uint32_t pale = tone >> 32, deep = tone & 0xFFFFFF;
  g.fillRoundRect(x, y, w, KM_H, KM_R, rgbHex(held ? deep : pale));
  g.setTextColor(rgbHex(held ? KM_BG : KM_INK));
  mixDraw(g, label, x + (w - mixWidth(g, label, F_KEY)) / 2, y + (KM_H - F_KEY.asc) / 2 - 2, F_KEY);
}

#if KEYMAP_PAGE
// key i on the key map: x, y and width in px (column and width in units)
void keyCellRect(int i, int &x, int &y, int &w) {
#if defined(BOARD_V2)   // rows of 5, 5, 3, 2 keys; talk is 2u
  static const uint8_t COL[NKEYS] = {0, 1, 2, 3, 4, 0, 1, 2, 3, 4, 0, 1, 2, 0, 2},
                       ROW[NKEYS] = {0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 3, 3},
                       WID[NKEYS] = {1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1};
#else                   // rows of 3, 3, 4 keys
  static const uint8_t COL[NKEYS] = {0, 1, 2, 0, 1, 2, 0, 2, 3, 4}, ROW[NKEYS] = {0, 0, 0, 1, 1, 1, 2, 2, 2, 2},
                       WID[NKEYS] = {1, 1, 1, 1, 1, 1, 2, 1, 1, 1};
#endif
  x = KM_X + COL[i] * (KM_U + KM_G);
  y = KM_Y + ROW[i] * (KM_H + KM_G);
  w = WID[i] * KM_U + (WID[i] - 1) * KM_G;
}

template <typename G>
void drawKeyCell(G &g, int i) {
  int x, y, w, k = localKeyFor(keymap[i]);
  keyCellRect(i, x, y, w);
  drawKeyBox(g, x, y, w, k >= 0 ? String(LOCAL_KEYS[k].label) : custKey[i].key ? keymap[i].substring(4) : String("-"),
             keyTone(keymap[i]), localHeld[i] != 0);
}
#endif

// A key held or let go in keyboard mode: only its own box is drawn again and sent to the screen (a few ms), not
// the whole page (~300 ms). With the Mac the page does not show held keys: nothing to draw (until 0.45 both cases
// redrew the whole page, on the press and again on the release).
void redrawKeyCell(int i) {
#if KEYMAP_PAGE
  if (macOnline() || !NLOCAL || filling() || dirty) return;   // the key map is not up, or the whole page is coming
  int x, y, w;
  keyCellRect(i, x, y, w);
  if (useCanvas) {
    drawKeyCell(canvas, i);
    lcd.setClipRect(x, y, w, KM_H);      // only this box goes over SPI
    canvas.pushSprite(0, 0);
    lcd.clearClipRect();
  } else {
    lcd.startWrite();
    drawKeyCell(lcd, i);
    lcd.endWrite();
  }
#endif
}

template <typename G>
void drawKeyMap(G &g) {
  g.fillScreen(rgbHex(KM_BG));
  g.setTextColor(rgbHex(KM_INK));
  mixDraw(g, TR("键盘模式", "Keyboard mode"), 16, 14, F_TITLE);
  g.setTextColor(rgbHex(KM_SUB));
  mixDraw(g, TR("没连 Mac：按键直接打字，旋钮滚动", "No Mac: the keys type, the knob scrolls"), 16, KM_SUB_Y, F_BODY);
#if KEYMAP_PAGE
  for (int i = 0; i < NKEYS; i++) drawKeyCell(g, i);
  // the knob: a ring over units 3-4 of rows 1-2 (v2: rows 3-4), "Scroll" between an up and a down arrow
#if defined(BOARD_V2)
  int cx = KM_X + 3 * (KM_U + KM_G) + KM_U + KM_G / 2, cy = KM_Y + 2 * (KM_H + KM_G) + KM_H + KM_G / 2, r = 52;
#else
  int cx = KM_X + 3 * (KM_U + KM_G) + KM_U + KM_G / 2, cy = KM_Y + KM_H + KM_G / 2, r = 54;
#endif
  g.fillCircle(cx, cy, r, rgbHex(KM_KNOB));
  g.fillCircle(cx, cy, r - 4, rgbHex(KM_BG));
  g.fillTriangle(cx, cy - 34, cx - 9, cy - 22, cx + 9, cy - 22, rgbHex(KM_KNOB));
  g.fillTriangle(cx, cy + 34, cx - 9, cy + 22, cx + 9, cy + 22, rgbHex(KM_KNOB));
  g.setTextColor(rgbHex(KM_INK));
  mixDraw(g, TR("滚动", "Scroll"), cx - mixWidth(g, TR("滚动", "Scroll"), F_BOLD) / 2, cy - 9, F_BOLD);
#endif
}

#if defined(BOARD_V2)
// v2's screen (user, 2026-12-26): the overview, two rows of four sessions over keys 1-4 / 5-8; a session key shows
// that session full screen (the knob scrolls it; the same key again: back); a session waiting for the keypad's
// answer shows its choices over keys 1-4 (drawPrompt). On v2.1 a tap does what the key under it would
// (checkTouchV2). firmware/preview/ draws all of it on a computer; firmware/README.md, "The screen", is the map.
// a card: the 480 px across and the 292 px above the footer, shared out with OV_GAP between (4 x 2: 117 x 143)
static const int OV_GAP = 2, OV_W = (480 - OV_GAP) / OV_COLS - OV_GAP, OV_H = (292 - OV_GAP) / OV_ROWS - OV_GAP;

// a flat title bar: a card-coloured strip with a 3 px line in the state colour under it; number + name on the left,
// the state in a pill filled with its colour on the right
template <typename G>
void gradTitle(G &g, const String &left, const String &right, uint32_t stateHex_, bool star) {
  g.fillRect(0, 0, 480, 33, rgbHex(S_PANEL));
  g.fillRect(0, 33, 480, 3, rgbHex(stateHex_));
  int x = 10;
  if (star) {
    starAt(g, 20, 17, 9, rgbHex(C_GOLD));
    x = 34;
  }
  int rw = mixWidth(g, right, F_TAB) + 18;
  g.fillRoundRect(470 - rw, 6, rw, 22, 11, rgbHex(stateHex_));
  g.setTextColor(rgbHex(onFill(stateHex_)));
  mixDraw(g, right, 470 - rw + 9, 8, F_TAB);
  g.setTextColor(rgbHex(0xFFFFFF));
  mixDraw(g, fitText(g, left, F_BOLD, 470 - rw - 10 - x), x, 6, F_BOLD);
}

template <typename G>
void drawOverview(G &g) {
  // light language (12-27): dark cards, r 10, edged in their state colour (2 px when it wants you: waiting, error,
  // unread); the selected one filled with its state colour; the state in a pill; a gold star on a session waiting
  // for an answer, a dot on an unread one
  for (int i = 0; i < PAGE; i++) {
    int x = OV_GAP + (i % OV_COLS) * (OV_W + OV_GAP), y = OV_GAP + (i / OV_COLS) * (OV_H + OV_GAP);
    int si = page * PAGE + i;          // this card's session: key i + 1 on the page shown
    if (si < nslots) addHit(x, y, OV_W, OV_H, HIT_SLOT, i + 1);
    if (si >= nslots) {                // no session on this key: its number, dim
      g.fillRoundRect(x, y, OV_W, OV_H, 10, rgbHex(S_BG));
      g.drawRoundRect(x, y, OV_W, OV_H, 10, rgbHex(S_EDGE));
      g.setTextColor(rgbHex(S_EDGE));
      mixDraw(g, String(i + 1), x + 11, y + 5, F_BOLD);
      continue;
    }
    const Slot &t = slots[si];
    uint32_t colHex = stateHex(t.st);
    uint16_t col = rgbHex(colHex);
    bool on = t.n == sel;
    bool live = t.st == "perm" || t.st == "err" || t.unread;
    uint16_t txt = rgbHex(S_TEXT), body = rgbHex(S_BODY);
    if (on) {
      g.fillRoundRect(x, y, OV_W, OV_H, 10, col);
      txt = body = rgbHex(onFill(colHex));
    } else {
      g.fillRoundRect(x, y, OV_W, OV_H, 10, rgbHex(S_PANEL));
      g.drawRoundRect(x, y, OV_W, OV_H, 10, live ? col : rgbHex(mixHex(colHex, S_PANEL, .45f)));
      if (live) g.drawRoundRect(x + 1, y + 1, OV_W - 2, OV_H - 2, 9, col);
    }
    g.setTextColor(on ? txt : col);
    mixDraw(g, String(i + 1), x + 10, y + 5, F_BOLD);
    g.setTextColor(txt);
    mixDraw(g, fitText(g, shortName(t.name), F_KEY, OV_W - 52), x + 30, y + 7, F_KEY);
    if (t.waiting || t.st == "perm") starAt(g, x + OV_W - 13, y + 16, 8, on ? txt : rgbHex(C_GOLD));
    else if (t.unread) g.fillCircle(x + OV_W - 13, y + 15, 4, on ? txt : col);
    String st = stateLabel(t);
    int pw = mixWidth(g, st, F_TAB) + 16;
    g.fillRoundRect(x + 9, y + 33, pw, 21, 10, on ? rgbHex(S_BG) : rgbHex(mixHex(colHex, S_PANEL, .78f)));
    g.setTextColor(col);
    mixDraw(g, st, x + 17, y + 34, F_TAB);
    String bodyText;
    if (t.rid.length()) bodyText = (t.tool.length() ? t.tool + ": " : String("")) + t.sum;
    else bodyText = mdPlain(t.msg.length() ? t.msg : t.prompt);   // the start of the reply, markup stripped
    g.setTextColor(body);
    g.setClipRect(x + 8, y + 60, OV_W - 14, OV_H - 64);
    drawWrapped(g, bodyText, x + 10, y + 60, OV_W - 18, 19, y + OV_H - 4, F_TAB);
    g.clearClipRect();
  }
  if (npages() > 1) {                  // pages: which one, and what wants you on the others
    int other = 0;
    for (int i = 0; i < nslots; i++)
      if (i / PAGE != page && (slots[i].st == "perm" || slots[i].st == "err")) other++;
    String f = uiEn ? String("Page ") + (page + 1) + "/" + npages() + " · turn past the last card for the next"
                    : String("第 ") + (page + 1) + "/" + npages() + " 页 · 旋钮转过最后一张翻页";
    if (other) f += uiEn ? String(" · ") + other + " waiting on another page" : String(" · 另一页有 ") + other + " 个要你看";
    g.setTextColor(rgbHex(other ? S_PERM : S_MUTED));
    mixDraw(g, f, 8, FOOT_Y + 4, F_TAB);
  }
}

// one session full screen: a bar in its state colour, then its request or latest message
template <typename G>
void drawZoom(G &g, const Slot &s) {
  int k = keyNum(s.n);
  gradTitle(g, String(k) + "  " + s.name, stateLabel(s), stateHex(s.st), s.waiting);
  String key = String(s.n) + "/" + s.rid;
  if (key != scrollFor) {
    scrollFor = key;
    scrollY = 0;
  }
  int y = 46;
  if (s.rid.length()) {
    g.setTextColor(rgbHex(S_TOOL));
    mixDraw(g, (s.tool.length() ? s.tool : String("Request")) + ":", 12, y, F_BOLD);
    String hint = s.waiting ? TR("批准 / 拒绝", "Approve / Deny") : TR("在 Claude Code 里回答", "Answer in Claude Code");
    g.setTextColor(s.waiting ? rgbHex(S_DONE) : rgbHex(S_MUTED));
    mixDraw(g, hint, 468 - mixWidth(g, hint, F_BOLD), y, F_BOLD);
    g.setTextColor(rgbHex(S_TEXT));
    drawBody(g, s.sum, y + BODY_LH + 4, codeTool(s.tool) ? F_MONO : F_BODY);
  } else {
    g.setTextColor(rgbHex(S_BODY));
    drawMarkdown(g, s.msg.length() ? s.msg : s.prompt, y);
  }
  g.drawFastHLine(8, FOOT_Y - 1, 464, rgbHex(S_LINE));
  g.setTextColor(rgbHex(S_MUTED));
  mixDraw(g, uiEn ? String("Knob scrolls · press it or ") + k + " again for the overview"
                  : String("旋钮翻页 · 按旋钮或再按 ") + k + " 回总览", 8, FOOT_Y + 4, F_TAB);
}

// choices: a permission request (allow once / always / deny) or the agent's question; boxes over keys 1-4, or a list
template <typename G>
void drawPrompt(G &g, const Slot &s, Prompt &p) {
  PQ &q = p.q[qi];
  bool list = optList(q);
  int n = optCount(q);
  uint16_t black = rgbHex(0x000000);
  String right = p.perm ? TR("要你批准", "Approve?") : TR("要你选", "Pick one");
  if (p.nq > 1) right += String(" · ") + (qi + 1) + "/" + p.nq;
  gradTitle(g, String(keyNum(s.n)) + "  " + s.name, right, S_PERM, true);
  int y = 44;
  if (p.nq > 1) {                      // one box per question: what is chosen so far ("下一个" moves on)
    int w = (464 - (p.nq - 1) * 6) / p.nq;
    for (int j = 0; j < p.nq; j++) {
      int x = 8 + j * (w + 6);
      addHit(x, y, w, 40, HIT_Q, j);
      bool on = j == qi;
      g.drawRoundRect(x, y, w, 40, 6, on ? rgbHex(S_PERM) : rgbHex(S_EDGE));
      if (on) g.drawRoundRect(x + 1, y + 1, w - 2, 38, 5, rgbHex(S_PERM));
      g.setTextColor(on ? rgbHex(S_TEXT) : rgbHex(S_MUTED));
      String head = p.q[j].head.length() ? p.q[j].head : String(TR("问题 ", "Question ")) + (j + 1);
      mixDraw(g, fitText(g, head, F_TAB, w - 12), x + 7, y + 3, F_TAB);
      String a;
      for (int i = 0; i < p.q[j].nopt; i++)
        if (picks[j] >> i & 1) {
          if (a.length()) a += ", ";
          a += p.q[j].lab[i];
        }
      g.setTextColor(a.length() ? rgbHex(S_DONE) : on ? rgbHex(S_PERM) : rgbHex(S_MUTED));
      String line = on ? TR("正在选", "Choosing") : TR("还没选", "Not chosen");
      if (a.length()) line = String("✓ ") + a;
      mixDraw(g, fitText(g, line, F_TAB, w - 12), x + 7, y + 20, F_TAB);
    }
    y += 48;
  }
  int boxY = 172, hintY = boxY - 22;
  if (p.perm) {                        // the tool and its command
    g.setTextColor(rgbHex(S_TOOL));
    mixDraw(g, q.head, 12, y, F_BOLD);
    y += BODY_LH;
    g.setTextColor(rgbHex(S_TEXT));
    y = drawWrapped(g, s.sum, 12, y, 456, 25, list ? y + 2 * 25 : hintY - 2, codeTool(q.head) ? F_MONO : F_BODY);
  } else {
    if (q.head.length() && p.nq == 1) {
      g.setTextColor(rgbHex(S_TOOL));
      mixDraw(g, q.head, 12, y, F_TAB);
      y += 20;
    }
    g.setTextColor(rgbHex(S_TEXT));
    bool big = !list && p.nq == 1 && mixWidth(g, q.text, F_TITLE) <= 2 * 440;
    int lh = big ? 34 : BODY_LH;
    y = drawWrapped(g, q.text, 12, y, 456, lh, list ? y + 2 * lh : hintY - 2, big ? F_TITLE : F_BOLD);
  }
  if (!list) {
    String hint = uiEn ? (p.perm ? String("1–") + n + " to pick, Return to confirm · Approve = allow, Deny = deny"
                                 : String(q.multi ? "Pick any: 1–" : "1–") + n + (q.multi ? " to tick, Return to confirm"
                                                                                      : " to pick, Return to confirm"))
                       : (p.perm ? String("按 1–") + n + " 选、回车确认 · 批准键 = 允许，拒绝键 = 拒绝"
                                 : String(q.multi ? "可多选：按 1–" : "按 1–") + n + (q.multi ? " 勾选，回车确认" : " 选，回车确认"));
    if (q.nopt >= 4) hint += TR(" · Esc 在 Claude Code 里回答", " · Esc: answer in Claude Code");
    g.setTextColor(rgbHex(S_MUTED));
    mixDraw(g, fitText(g, hint, F_TAB, 464), 10, hintY, F_TAB);
    for (int i = 0; i < n; i++) {
      int x = 2 + i * 119, w = 117, h = 290 - boxY;
      addHit(x, boxY, w, h, HIT_OPT, i);
      bool other = i >= q.nopt;
      uint16_t col = rgbHex(other ? OPT_OTHER : OPTC[i]);
      bool on = !other && (picks[qi] >> i & 1);
      uint32_t colHex = other ? OPT_OTHER : OPTC[i];
      uint16_t onTxt = rgbHex(on ? onFill(colHex) : S_TEXT);
      if (on) g.fillRoundRect(x, boxY, w, h, 10, col);   // chosen: filled with the choice's colour (its key light's)
      else {
        g.fillRoundRect(x, boxY, w, h, 10, rgbHex(S_PANEL));
        g.drawRoundRect(x, boxY, w, h, 10, rgbHex(S_EDGE));
      }
      if (i == hi) {                     // the knob's: a white ring
        g.drawRoundRect(x + 2, boxY + 2, w - 4, h - 4, 8, rgbHex(S_TEXT));
        g.drawRoundRect(x + 3, boxY + 3, w - 6, h - 6, 7, rgbHex(S_TEXT));
      }
      g.fillRoundRect(x + 7, boxY + 7, 22, 22, 6, on ? rgbHex(S_BG) : col);   // the number in the key light's colour
      g.setTextColor(on ? col : black);
      String num(i + 1);
      mixDraw(g, num, x + 18 - mixWidth(g, num, F_KEY) / 2, boxY + 9, F_KEY);
      String lab = other ? String(p.perm ? TR("拒绝并说明", "Deny and explain") : TR("其他", "Other")) : q.lab[i];
      String desc = other ? String(p.perm ? TR("在 Claude Code 里写原因", "Write why in Claude Code")
                                          : TR("在 Claude Code 里回答", "Answer in Claude Code")) : q.desc[i];
      String l1, l2;
      twoLines(g, lab, F_KEY, w - 40, w - 40, l1, l2);
      g.setTextColor(onTxt);
      mixDraw(g, l1, x + 34, boxY + 8, F_KEY);
      int dy = boxY + 34;
      if (l2.length()) {
        mixDraw(g, l2, x + 34, boxY + 30, F_KEY);
        dy = boxY + 56;
      }
      g.setTextColor(on ? onTxt : rgbHex(S_MUTED));
      drawWrapped(g, desc, x + 8, dy, w - 16, 18, boxY + h - 4, F_TAB);
    }
    return;
  }
  // the list: one row a choice, the knob's row framed in its colour
  int top = y + 6, rowH = 48;
  int vis = (FOOT_Y - 2 - top) / rowH;
  if (vis < 1) vis = 1;
  int first = hi >= vis ? hi - vis + 1 : 0;
  for (int r = 0; r < vis && first + r < n; r++) {
    int i = first + r, yy = top + r * rowH;
    addHit(8, yy, 464, rowH - 4, HIT_OPT, i);
    bool other = i >= q.nopt;
    uint16_t col = rgbHex(other ? OPT_OTHER : OPTC[i % 4]);
    bool on = !other && (picks[qi] >> i & 1);
    g.fillRoundRect(8, yy, 464, rowH - 4, 7, rgbHex(S_PANEL));
    g.drawRoundRect(8, yy, 464, rowH - 4, 7, i == hi ? col : rgbHex(S_EDGE));
    if (i == hi) g.drawRoundRect(9, yy + 1, 462, rowH - 6, 6, col);
    g.fillRoundRect(16, yy + 10, 24, 24, 5, col);
    g.setTextColor(black);
    String num(i + 1);
    mixDraw(g, num, 28 - mixWidth(g, num, F_KEY) / 2, yy + 12, F_KEY);
    String lab = other ? String(p.perm ? TR("拒绝并说明", "Deny and explain") : TR("其他", "Other")) : q.lab[i];
    String desc = other ? String(p.perm ? TR("在 Claude Code 里写原因", "Write why in Claude Code")
                                        : TR("在 Claude Code 里回答", "Answer in Claude Code")) : q.desc[i];
    g.setTextColor(on ? col : rgbHex(S_TEXT));
    mixDraw(g, fitText(g, (on ? String("✓ ") : String("")) + lab, F_KEY, 410), 50, yy + 3, F_KEY);
    g.setTextColor(rgbHex(S_MUTED));
    mixDraw(g, fitText(g, desc, F_TAB, 410), 50, yy + 24, F_TAB);
  }
  g.setTextColor(rgbHex(S_MUTED));
  String hint = uiEn ? String("Knob to pick · press to confirm · or 1–") + n + (q.multi ? " · pick any, Return to confirm" : "")
                     : String("旋钮选 · 按下确认 · 也可以按 1–") + n + (q.multi ? " · 可多选，回车确认" : "");
  mixDraw(g, fitText(g, hint, F_TAB, 400), 8, FOOT_Y + 4, F_TAB);
}
#endif

template <typename G>
void drawUI(G &g) {
  uint32_t now = millis();
  bool online = macReady && now - lastFromMac < MAC_QUIET_MS;
  nhits = 0;
  g.fillScreen(rgbHex(S_BG));
  g.setTextDatum(textdatum_t::top_left);
  const Slot *s = slotByN(sel);
  if (!online && NLOCAL) {
    drawKeyMap(g);                    // standalone mode: what each key types
  } else if (!nslots || !s) {
    g.setTextColor(rgbHex(S_TEXT));
    mixDraw(g, "Agent Keypad", 16, 40, F_TITLE);
    g.setTextColor(rgbHex(S_MUTED));
    mixDraw(g, online ? TR("没有会话", "No sessions") : TR("在等 Mac 连上…", "Waiting for Mac..."), 16, 80, F_BODY);
  } else {
#if defined(BOARD_V2)
    Prompt *p = online ? promptFor(s) : nullptr;
    if (p) drawPrompt(g, *s, *p);
    else if (zoomed) drawZoom(g, *s);
    else drawOverview(g);
#else
    drawTabs(g);
    // page: number and name, state, then the request or the latest message
    g.setTextColor(rgbHex(S_TEXT));
    int y = drawWrapped(g, String(posOf(s->n)) + "  " + s->name, 12, PAGE_Y, 456, BODY_LH, PAGE_Y + 2 * BODY_LH, F_BOLD);   // 16 px (user, 2026-11-29: was 22)
    g.setTextColor(stateRGB(s->st));
    mixDraw(g, stateName(*s), 12, y + 2, F_BOLD);
    y += BODY_LH + 6;
    g.drawFastHLine(12, y, 456, rgbHex(S_LINE));
    y += 8;
    // details in a smaller font (user, 2026-11-24): about 16 px, 20 px lines
    String key = String(s->n) + "/" + s->rid;
    if (key != scrollFor) {
      scrollFor = key;
      scrollY = 0;
    }
    if (s->rid.length()) {
      g.setTextColor(rgbHex(S_TOOL));
      mixDraw(g, (s->tool.length() ? s->tool : String("Request")) + ":", 12, y, F_BOLD);
      g.setTextColor(s->waiting ? rgbHex(S_DONE) : rgbHex(S_MUTED));
      String hint = s->waiting ? "Approve / Deny" : "Answer in Claude Code";
      mixDraw(g, hint, 468 - mixWidth(g, hint, F_BOLD), y, F_BOLD);
      g.setTextColor(rgbHex(S_TEXT));
      drawBody(g, s->sum, y + BODY_LH + 4, codeTool(s->tool) ? F_MONO : F_BODY);
    } else {
      g.setTextColor(rgbHex(S_BODY));
      drawBody(g, s->msg.length() ? s->msg : s->prompt, y, F_BODY);
    }
#endif
  }
  g.setTextColor(online ? rgbHex(S_LINK) : rgbHex(S_NOMAC));
  String link = online ? "Mac" : "no Mac";
  mixDraw(g, link, 472 - mixWidth(g, link, F_BODY), FOOT_Y + FOOT_TY, F_BODY);

  // toast
  if (toast.length() && now - toastAt < 3000) {
    g.fillRect(0, FOOT_Y, 480, 320 - FOOT_Y, rgbHex(S_TOAST));
    g.setTextColor(rgbHex(S_TEXT));
    mixDraw(g, toast, 8, FOOT_Y + FOOT_TY, F_BODY);
  }
}

bool filling() { return (int32_t)(fillUntil - millis()) > 0; }

void drawScreen() {
  if (filling()) {
    lcd.fillScreen(fillColor);
    return;
  }
  if (useCanvas) {
    drawUI(canvas);
    canvas.pushSprite(0, 0);
  } else {
    lcd.startWrite();
    drawUI(lcd);
    lcd.endWrite();
  }
}

// Touch: a finger that moves sideways more than SWIPE_PX and more than it moves up or down is a swipe (left = next
// session, right = previous); one that moves up or down more than TAP_PX (and more than sideways) drags the page
// body, which follows the finger; a short touch that hardly moves is a tap (on the tab strip: go to that tab).
static const int SWIPE_PX = 60, TAP_PX = 20;
void checkTouch() {
  lgfx::touch_point_t tp;
  static bool down = false, dragging = false, tabDrag = false, waking = false;
  static int x0, y0, x1, y1, scroll0, first0;
  if (lcd.getTouch(&tp, 1)) {
    if (!down) {
      down = true;
      dragging = tabDrag = false;
      waking = wakeUp();                          // asleep: this touch only wakes it
      x0 = x1 = tp.x;
      y0 = y1 = tp.y;
      scroll0 = scrollY;
      first0 = tabFirst;
    } else {
      x1 = tp.x;
      y1 = tp.y;
      if (waking) return;
      int ddy = y1 - y0, ddx = x1 - x0;
      // sideways on the tab strip scrolls it, a tab per tab width the finger moves (user, 2026-11-29)
      if (!tabDrag && tabsScroll() && y0 < TAB_H + 8 && abs(ddx) > TAP_PX && abs(ddx) > abs(ddy)) tabDrag = true;
      if (tabDrag) {
        int x, w;
        tabRect(0, x, w);
        int nf = constrain(first0 - (ddx + (ddx > 0 ? w / 2 : -w / 2)) / w, 0, tabMaxFirst());
        if (nf != tabFirst) {
          tabFirst = nf;
          dirty = true;
        }
        return;
      }
      if (!dragging && scrollMax && y0 > TAB_H + 8 && abs(ddy) > TAP_PX && abs(ddy) > abs(x1 - x0)) dragging = true;
      if (dragging) {
        int ns = constrain(scroll0 - ddy, 0, scrollMax);   // finger up = text up
        if (ns != scrollY) {
          scrollY = ns;
          dirty = true;
        }
      }
    }
    return;
  }
  if (!down) return;
  down = false;                                   // finger lifted: decide what it was
  if (waking) return;
  int dx = x1 - x0, dy = y1 - y0;
  if (tabDrag) {
    reportOp(10, "tabs", tabFirst);
    return;
  }
  if (dragging) {
    reportOp(9, "scroll", scrollY);
    return;
  }
  if (abs(dx) > SWIPE_PX && abs(dx) > 2 * abs(dy)) {
    reportOp(6, "swipe", dx);
    moveSel(dx < 0 ? 1 : -1);
  } else if (abs(dx) < TAP_PX && abs(dy) < TAP_PX) {
    reportOp(5, "touch", y0 * 1000 + x0);
    if (y0 < TAB_H + 8 && tabsScroll() && (x0 < TAB_ARROW || x0 >= 480 - TAB_ARROW)) {   // an arrow: a page
      tabFirst = constrain(tabFirst + (x0 < TAB_ARROW ? -TAB_VIS : TAB_VIS), 0, tabMaxFirst());
      dirty = true;
    } else if (y0 < TAB_H + 8)
      for (int i = 0; i < nslots; i++) {
        int x, w;
        if (tabRect(i, x, w) && x0 >= x && x0 < x + w) {
          sel = slots[i].n;
          noteShown();
          userPicked();
          dirty = true;
        }
      }
  }
}

#if defined(BOARD_V2) && defined(V2_TOUCH)
// v2 touch (user, 12-28): taps do what the keys do. Overview: a card opens that session (its key). Full screen: drag
// up / down scrolls, sideways goes to the next / previous session, a tap goes back to the overview. Choices: a tap
// picks one (its number key), a tap on the picked one again confirms it (Enter); a question's box at the top goes to
// that question. Multi-choice: taps tick, Enter sends.
void touchTap(int x, int y) {
  for (int i = 0; i < nhits; i++) {
    const Hit &h = hits[i];
    if (x < h.x || x >= h.x + h.w || y < h.y || y >= h.y + h.h) continue;
    if (h.kind == HIT_SLOT) return doAction(String("slot") + h.idx);
    if (!optActive()) return;
    if (h.kind == HIT_Q) {
      if (qi != h.idx) {
        qi = h.idx;
        hi = 0;
        dirty = true;
      }
      return;
    }
    PQ &q = pr.q[qi];
    if (h.idx < q.nopt && !q.multi && (picks[qi] >> h.idx & 1)) return optConfirm();
    return optChoose(h.idx);
  }
  if (zoomed && !optActive()) {        // a tap on the page: back to the overview
    zoomed = false;
    noteShown();
    userPicked();
    dirty = true;
  }
}

void checkTouchV2() {
  lgfx::touch_point_t tp;
  static bool down = false, dragging = false, waking = false;
  static int x0, y0, x1, y1, scroll0;
  if (lcd.getTouch(&tp, 1)) {
    if (!down) {
      down = true;
      dragging = false;
      waking = wakeUp();                // asleep: this touch only wakes it
      x0 = x1 = tp.x;
      y0 = y1 = tp.y;
      scroll0 = scrollY;
    } else {
      x1 = tp.x;
      y1 = tp.y;
      if (waking) return;
      int ddy = y1 - y0;
      if (!dragging && zoomed && !optActive() && scrollMax && abs(ddy) > TAP_PX && abs(ddy) > abs(x1 - x0))
        dragging = true;
      if (dragging) {
        int ns = constrain(scroll0 - ddy, 0, scrollMax);   // finger up = text up
        if (ns != scrollY) {
          scrollY = ns;
          dirty = true;
        }
      }
    }
    return;
  }
  if (!down) return;
  down = false;                         // finger lifted: decide what it was
  if (waking || !macOnline()) return;
  int dx = x1 - x0, dy = y1 - y0;
  if (dragging) {
    reportOp(9, "scroll", scrollY);
    return;
  }
  if (abs(dx) > SWIPE_PX && abs(dx) > 2 * abs(dy)) {
    reportOp(6, "swipe", dx);
    if (zoomed && !optActive()) {
      moveSel(dx < 0 ? 1 : -1);
      scrollY = 0;
      dirty = true;
    }
    return;
  }
  if (abs(dx) >= TAP_PX || abs(dy) >= TAP_PX) return;
  reportOp(5, "touch", y0 * 1000 + x0);
  touchTap(x0, y0);
}
#endif
#endif

// ---------- main ----------

#if defined(BOARD_V2) && !defined(HOST_PREVIEW)   // firmware/preview runs this file on a computer, without the mic
// ---------- the microphone, as a USB microphone on the Mac (usbmic.c has the USB audio side) ----------
// The PDM bits go by PIO + one endless DMA channel into a 4 KB ring (10.7 ms at 3.072 MHz); the USB task pulls what
// is new each 1 ms frame and runs the CIC/IIR filter (OpenPDMFilter, from the core's PDM library) to 48 kHz PCM. The PDM
// library's own capture is not used: its DMA interrupt handler does not check its channel, and FastLED shares
// DMA_IRQ_0, so every LED refresh would cut its buffers short. This way there is no interrupt at all.
// The mic switch is the mute: off sends silence (the stream keeps running, so apps don't lose the device).
// 12-28 (user: "safer"): off also stops the microphone's clock, so it sleeps and makes no data at all, and no level
// is measured or reported. The clock also stops while no app has the stream open. The pin goes back to the PIO
// (which never stops, so the stream keeps its timing) when both are on; the first MIC_WAKE_MS after that are
// silence while the microphone wakes. The next board is to cut the mic's power with the switch itself.
#include <USB.h>
#include <PDM.h>
#include "rp2040/pdm.pio.h"
extern "C" {
#include "rp2040/OpenPDMFilter.h"
uint16_t umic_desc_len(void);
void umic_desc(int itf, uint8_t ep, uint8_t stridx, uint8_t *dst, int len);
int umic_fill(int16_t *out, int maxn);
void umic_reset(void);
}
#include <hardware/dma.h>
#include <hardware/clocks.h>
// 48 kHz x 64 = a 3.072 MHz PDM clock; the LMD3526B261 runs 1.3-4.8 MHz in its standard mode (datasheet)
static const int MIC_RATE = 48000, MIC_DEC = 64, MIC_BLK = 2;   // 2 samples (16 raw bytes) a filter call
static const uint32_t MIC_BB = MIC_BLK * MIC_DEC / 8;            // raw bytes a filter call
static uint8_t micRaw[4096] __attribute__((aligned(4096)));
static int micDma = -1;
static volatile uint32_t micRd = 0;
static TPDMFilter_InitStruct micF;
static PIOProgram micPgm(&pdm_pio_program);
static PIO micPio = nullptr;
static const uint32_t MIC_WAKE_MS = 50;           // LMD3526B261: data valid within this after the clock starts
static uint8_t umicEp = 0, umicStr = 0;

static uint32_t micWr() { return ((uint32_t)dma_hw->ch[micDma].write_addr - (uint32_t)micRaw) & 4095; }
// Filtered PCM, core 1 -> core 0: a single-producer single-consumer ring (core 1 owns pcmW, core 0 owns pcmR)
static const uint32_t PCM_N = 2048;                // 42 ms at 48 kHz
static int16_t micPcm[PCM_N];
static volatile uint32_t pcmW = 0, pcmR = 0;

// core 0, USB task: the stream opened (start from now) / closed
extern "C" void umic_reset(void) { pcmR = pcmW; micLive = true; }
extern "C" void umic_stop(void) { micLive = false; }
// core 0, USB task, each 1 ms frame: hand over what core 1 has filtered (about 48 samples)
extern "C" int umic_fill(int16_t *out, int maxn) {
  uint32_t w = pcmW, r = pcmR, have = w - r;
  if (have > 480) { r = w - 96; have = 96; critical_section_enter_blocking(&micCs); micDrops++; critical_section_exit(&micCs); }
  int n = have < (uint32_t)maxn ? (int)have : maxn;  // over 10 ms behind: keep 2 ms
  for (int i = 0; i < n; i++) out[i] = micPcm[(r + i) % PCM_N];
  __dmb();
  pcmR = r + n;
  critical_section_enter_blocking(&micCs); micLvN += n; critical_section_exit(&micCs);
  return n;
}
// core 1, every loop1 pass: filter the new PDM bytes (about 0.27 ms of work a millisecond at 48 kHz)
void micPump() {
  static bool was = false;
  if (micDma < 0) return;
  bool live = micLive;
  bool on = micOn();
  static bool clocked = false;                       // usbMicBegin leaves the pin low
  static uint32_t wokeAt = 0;
  if ((on && live) != clocked) {                     // clocked only while the switch is on and an app listens
    if (on && live) {                                        // back on: the PIO drives the clock again
      pio_gpio_init(micPio, MIC_CLK);
      wokeAt = millis() | 1;
    } else {                                         // off: the clock pin low, the microphone sleeps
      gpio_init(MIC_CLK);
      gpio_set_dir(MIC_CLK, GPIO_OUT);
      gpio_put(MIC_CLK, 0);
    }
    clocked = on && live;
  }
  if (!live || !was) { micRd = micWr() / MIC_BB * MIC_BB; was = live; return; }   // idle, or just opened
  uint32_t t0 = time_us_32();
  uint32_t rd = micRd, avail = (micWr() - rd) & 4095, drops = 0;
  if (avail > 2048) { rd = ((micWr() - 768) & 4095) / MIC_BB * MIC_BB; avail = (micWr() - rd) & 4095; drops = 1; }
  bool waking = on && wokeAt && millis() - wokeAt < MIC_WAKE_MS;   // still waking: filtered (to settle), sent as silence
  if (!waking) wokeAt = 0;
  uint64_t sq = 0; uint32_t sqn = 0;
  while (avail >= MIC_BB && pcmW - pcmR <= PCM_N - MIC_BLK) {
    int16_t *o = micPcm + pcmW % PCM_N;              // MIC_BLK divides PCM_N: a block never wraps
    if (on) {
      Open_PDM_Filter_64(micRaw + rd, o, 1, &micF);
      if (waking) o[0] = o[1] = 0;                   // the filter settles on the new data, no click goes out
      else { sq += (int32_t)o[0] * o[0] + (int32_t)o[1] * o[1]; sqn += 2; }   // the level: only while the mic is on
    } else {
      o[0] = o[1] = 0;                               // off: nothing is filtered or measured
    }
    __dmb();
    pcmW += MIC_BLK;
    rd = (rd + MIC_BB) & 4095; avail -= MIC_BB;
  }
  micRd = rd;
  uint32_t dt = time_us_32() - t0;
  critical_section_enter_blocking(&micCs);
  micLvSq += sq; micLvSqN += sqn; micUs += dt; if (dt > micUsMax) micUsMax = dt; micDrops += drops;
  critical_section_exit(&micCs);
}
static void umicDescCb(int itf, uint8_t *dst, int len, void *) { umic_desc(itf, umicEp, umicStr, dst, len); }
// The USB task four times a millisecond (12-31). Each microphone packet is loaded by the USB task after the one before
// it went out, and must be in place before the next 1 ms frame. The core runs that task from a 1 ms timer and from
// Serial calls; loop() makes those every pass, so the packets were in time only while loop() was quick. Whenever it
// was busy for over a millisecond (a full screen draw takes ~50 ms, a v2.1 touch read 2 ms every 30 ms) packets came
// late, and the Mac closed and reopened the stream: 50 ms of sound gone and a click each time, once or twice a second
// with the touch (41-45 thousand samples a second, not 48). With this timer the task no longer waits for loop().
static repeating_timer_t usbTickTimer;
static bool usbFastTick(repeating_timer_t *) { irq_set_pending(USB.usbTaskIRQ); return true; }

void usbMicBegin() {
  critical_section_init(&micCs);
  PIO pio; int sm, off;
  if (!micPgm.prepare(&pio, &sm, &off)) return;
  micPio = pio;
  pdm_pio_program_init(pio, sm, off, MIC_CLK, MIC_DATA, (float)clock_get_hz(clk_sys) / MIC_RATE / MIC_DEC / 2);
  gpio_init(MIC_CLK);                                     // no clock until micPump sees the switch on and an app
  gpio_set_dir(MIC_CLK, GPIO_OUT);                        // listening (the PIO runs on, keeping the DMA's pace)
  gpio_put(MIC_CLK, 0);
  micF.Fs = MIC_RATE; micF.MaxVolume = 1; micF.nSamples = MIC_BLK;
  micF.LP_HZ = MIC_RATE / 2; micF.HP_HZ = 10;
  micF.In_MicChannels = 1; micF.Out_MicChannels = 1; micF.Decimation = MIC_DEC; micF.filterGain = 16;
  Open_PDM_Filter_Init(&micF);
  micDma = dma_claim_unused_channel(false);
  if (micDma < 0) return;
  dma_channel_config c = dma_channel_get_default_config(micDma);
  channel_config_set_read_increment(&c, false);
  channel_config_set_write_increment(&c, true);
  channel_config_set_ring(&c, true, 12);                  // wrap the write address every 4096 bytes
  channel_config_set_dreq(&c, pio_get_dreq(pio, sm, false));
  channel_config_set_transfer_data_size(&c, DMA_SIZE_8);
  dma_channel_configure(micDma, &c, micRaw, &pio->rxf[sm], dma_encode_endless_transfer_count(), true);
  USB.disconnect();
  umicEp = USB.registerEndpointIn();
  umicStr = USB.registerString("Abra Mic");
  USB.registerInterface(2, umicDescCb, nullptr, umic_desc_len(), 5, 1 << 9);   // PID bit: Macs re-read the descriptors
  USB.connect();
  add_repeating_timer_us(-250, usbFastTick, nullptr, &usbTickTimer);
}
#endif

void setup() {
#if defined(ARDUINO_ARCH_RP2040)
  wdtReboot = watchdog_enable_caused_reboot();   // only our own watchdog, not the bootrom reboot after a UF2 copy
  EEPROM.begin(256);
  uiEn = EEPROM.read(0) != 'z';                  // the language last sent from the Mac; English until one is
  lastCrumb = watchdog_hw->scratch[0];
  lastOp = watchdog_hw->scratch[1];
  lastOpAt = watchdog_hw->scratch[2];
  watchdog_hw->scratch[1] = watchdog_hw->scratch[2] = 0;
  CRUMB(0);
#endif
#if defined(ESP32)
  Serial.setRxBufferSize(16384);
#endif
  Serial.begin(115200);
#if defined(ARDUINO_ARCH_RP2040)
  Keyboard.begin();
  Mouse.begin();
#endif
  for (int i = 0; i < NKEYS; i++) parseCustom(keymap[i], custKey[i]);   // the defaults' key:... entries, before a Mac
#if DIRECT_KEYS
  for (int i = 0; i < NKEYS; i++) pinMode(KEY_PINS[i], INPUT_PULLUP);
#else
  for (int c = 0; c < NCOLS; c++) pinMode(COLS[c], INPUT_PULLUP);
  for (int r = 0; r < NROWS; r++) pinMode(ROWS[r], INPUT);
#endif
#if defined(BOARD_V2)
  pinMode(MIC_SW, INPUT_PULLUP);
  pinMode(STAT_LED, OUTPUT);
  digitalWrite(STAT_LED, LOW);
  usbMicBegin();
#endif
  pinMode(ENC_A, INPUT_PULLUP);
  pinMode(ENC_B, INPUT_PULLUP);
  pinMode(ENC_SW, INPUT_PULLUP);  // most KY-040 boards have no pull-up on SW
  encPrev = (digitalRead(ENC_A) << 1) | digitalRead(ENC_B);
  attachInterrupt(digitalPinToInterrupt(ENC_A), encISR, CHANGE);
  attachInterrupt(digitalPinToInterrupt(ENC_B), encISR, CHANGE);
  FastLED.addLeds<WS2812B, LED_PIN, GRB>(leds, NLEDS);
#if defined(ARDUINO_ARCH_RP2040)
  analogReadResolution(12);       // VSYS in the heartbeat
  for (int k = 0; k < 8; k++) analogRead(29);   // (v2: VBUS on the same pin)   // the ADC's first conversions read low (2.8 V on a 5 V VSYS)
#endif
  FastLED.setBrightness(255);     // the keys scale themselves (cfg.lv*)
  FastLED.clear(true);
  // power-on self test: every LED red, green, blue in turn (shows a broken chain and a wrong colour order)
  for (CRGB c : {CRGB(255, 0, 0), CRGB(0, 255, 0), CRGB(0, 0, 255)}) {
    fill_solid(leds, NLEDS, c.nscale8_video(cfg.lvKey));   // as bright as the other non-session keys
    FastLED.show();
    delay(400);
  }
  FastLED.clear(true);
#if HAS_DISPLAY
  lcd.init();
#if defined(BOARD_V2) && defined(V2_TOUCH)
  // the screen's RST is tied to VCC: a software reset (SWRESET, then 120 ms) and the init again, so a reboot without
  // a power cycle starts it clean too
  lcd.startWrite();
  lcd.writeCommand(0x01);
  lcd.endWrite();
  delay(150);
  lcd.init();
#endif
#if defined(BOARD_V2)
  fontsBegin();
#endif
  lcd.setRotation(1);  // landscape 480x320 (v2 too: the bring-up test's 0x28 only held without LovyanGFX's own init,
                       // whose display function control sets the gate scan the other way; rotation 5 came out upside down)
  lcd.setBrightness(BL_ON);
#if defined(BOARD_V2)
  if (fontsState) {            // say it on the panel itself, in its built-in font, before anything else is drawn
    lcd.fillScreen(TFT_BLACK);
    lcd.setFont(&fonts::FreeSans12pt7b);
    lcd.setTextColor(0xFD20);
    lcd.drawString(fontsState == 1 ? "No fonts in flash" : "Fonts from another build", 20, 110);
    lcd.setFont(&fonts::FreeSans9pt7b);
    lcd.setTextColor(TFT_WHITE);
    lcd.drawString("On the Mac: sh firmware/build.sh v2 fonts", 20, 160);
    delay(fontsState == 1 ? 6000 : 3000);
  }
#endif
#if defined(BOARD_V2)
  canvas.setColorDepth(16);  // the RP2350's 520 KB holds a 16-bit page (300 KB); 8 bit if it does not
  useCanvas = canvas.createSprite(480, 320) != nullptr;
  if (!useCanvas) {
    canvas.setColorDepth(8);
    useCanvas = canvas.createSprite(480, 320) != nullptr;
  }
#else
#if defined(ARDUINO_ARCH_RP2040)
  canvas.setColorDepth(8);  // 480x320 at 16 bit (300 KB) does not fit in the RP2040's 264 KB; 8 bit is 150 KB
#else
  canvas.setPsram(true);
  canvas.setColorDepth(16);
#endif
  useCanvas = canvas.createSprite(480, 320) != nullptr;
#endif
#endif
  updateHidKeys();
  core0Ready = true;              // core 1 starts scanning
#if defined(ARDUINO_ARCH_RP2040)
  rp2040.wdt_begin(WDT_MS);
#endif
}

void loop() {
#if defined(BOARD_V2)
  if (orderHeld && !zoomed) {      // back in the overview: the Mac's order now
    orderHeld = false;
    applyOrder(wantOrder, nWant);
    Slot *cur = slotByN(sel);
    if (cur) page = (posOf(sel) - 1) / PAGE;   // stay on the page of the session you just left
    if (page >= npages()) page = npages() - 1;
    noteShown();
    dirty = true;
  }
#endif
#if defined(ARDUINO_ARCH_RP2040)
  // core 1 has stopped scanning for 1.5 s: stop here and let the watchdog reboot (hello then says crumb 9)
  static uint32_t scansSeen = 0, scansAt = 0;
  uint32_t sc = core1Scans;
  if (sc != scansSeen || !scansAt) {
    scansSeen = sc;
    scansAt = millis();
  }
  if (millis() - scansAt > 1500) {
    CRUMB(9);
    for (;;) {}
  }
  rp2040.wdt_reset();
#endif
  static uint32_t loopStart = 0;
  uint32_t t0 = millis();
  if (loopStart && t0 - loopStart > loopMax) loopMax = t0 - loopStart;
  loopStart = t0;
  CRUMB(1);
  readSerial();             // first: it moves lastFromMac, which must never be later than `now`
  uint32_t now = millis();  // (unsigned now - lastFromMac would wrap and look like a silent Mac)

#if defined(BOARD_V2)
  // a session looked at full screen for 1.5 s or more, then left (back to the overview, another session, an
  // answer): the Mac marks it seen and it moves back in the order (user, 12-28)
  {
    static int shownN = 0;
    static uint32_t shownSince = 0;
    int cur = zoomed && !optActive() && macReady ? sel : 0;
    if (cur != shownN) {
      if (shownN && millis() - shownSince >= 1500 && slotByN(shownN)) {
        JsonDocument d;
        d["t"] = "act";
        d["a"] = "seen";
        d["slot"] = shownN;
        sendJson(d);
      }
      shownN = cur;
      shownSince = millis();
    }
    if (zoomed && cur) zoomKey = zoomKey ? zoomKey : keyNum(sel);
  }
#endif
  if (focusAt && millis() - focusAt >= FOCUS_MS) {   // the hand-picked session, open in the app too
    focusAt = 0;
    if (macReady && slotByN(sel)) {
      JsonDocument d;
      d["t"] = "act";
      d["a"] = "focus";
      d["slot"] = sel;
      sendJson(d);
    }
  }

  CRUMB(2);
  static uint32_t lastHello = 0, lastHb = 0;
  if (now - lastFromMac > MAC_QUIET_MS || !lastFromMac) {
    if (macReady) {
      macReady = false;
      dirty = true;
    }
    if (now - lastHello >= 1000) {
      lastHello = now;
      sendSimple("hello");
    }
  } else if (now - lastHb >= 1000) {
    lastHb = now;
    sendSimple("hb");
  }

  static bool hidOnline = false;      // the Mac came or went: Tab / Esc stay, the other local keys type or not
  if (macOnline() != hidOnline) {
    hidOnline = !hidOnline;
    updateHidKeys();
  }
  static bool hidOpt = false;         // choices came or went: approve / deny / Esc / Return answer them, or type
  if (optActive() != hidOpt) {
    hidOpt = !hidOpt;
    updateHidKeys();
    dirty = true;
  }
#if !defined(ARDUINO_ARCH_RP2040)
  static uint32_t lastScan = 0;      // no core 1: scan here, as before 0.45
  if (now - lastScan >= 1) {
    lastScan = now;
    scanInputs();
  }
#endif
  CRUMB(3);
  handleEvents();
  knobTurns();

  // signed and with a fresh millis(): a press handled above sets lastUse after `now`, and unsigned now - lastUse
  // then wrapped to a huge idle time and put it straight back to sleep (0.45's first build: every key only woke it)
  if (!asleep && cfg.idleMin && (int32_t)(millis() - lastUse) > (int32_t)(cfg.idleMin * 60000UL)) setAsleep(true);
#if defined(BOARD_V2)
  // a later page, 15 s untouched on the overview: back to the first (the most urgent sessions)
  if (page > 0 && !zoomed && !optActive() && (int32_t)(millis() - lastUse) > 15000) {
    page = 0;
    if (posOf(sel) > PAGE || !slotByN(sel)) sel = nslots ? slots[0].n : 0;
    dirty = true;
  }
#endif

  static uint32_t lastLed = 0;
  if (now - lastLed >= 30) {
    lastLed = now;
    CRUMB(4);
    ambientLight();
    showLeds();
  }

#if HAS_DISPLAY
  static uint32_t lastTouch = 0, lastDraw = 0;
#if !defined(BOARD_V2) || defined(V2_TOUCH)   // v2: only with the touch rewired (the v2.1 build)
  if (now - lastTouch >= 30) {
    lastTouch = now;
    CRUMB(5);
#if defined(BOARD_V2)
    checkTouchV2();
#else
    checkTouch();
#endif
  }
#endif
  static bool toastShown = false;
  bool toastNow = toast.length() && now - toastAt < 3000;
  if (toastNow != toastShown) {
    toastShown = toastNow;
    dirty = true;
  }
  static bool onlineShown = false;   // the Mac came or went: the page switches to or from the key map
  if (macOnline() != onlineShown) {
    onlineShown = !onlineShown;
    dirty = true;
  }
  static bool fillShown = false;
  if (filling() != fillShown) {
    fillShown = !fillShown;
    dirty = true;
  }
  if (dirty && now - lastDraw >= 50) {
    lastDraw = now;
    dirty = false;
    CRUMB(6);
    drawScreen();
  }
#endif
  saveLangWhenIdle();      // after this pass's reading and drawing, so no screen write is cut in half
}
