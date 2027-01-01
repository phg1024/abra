// firmware/preview: the keypad's firmware (agentkeypad.ino, v2 or v2.1) compiled to run on a computer. The screen
// code is the firmware's own, drawing through LovyanGFX into a 480x320 sprite instead of the panel, so a picture
// from here is pixel for pixel what the keypad shows. The keys, the knob, the touch panel, the serial port to the
// Mac, the clock and the key lights are simulated below; the microphone is left out.
//
//   preview-bin --fonts fonts.bin --keymap keymap.json --out DIR scene.json [scene.json ...]
//
// A scene (scenes/*.json) is a list of steps; README.md has the format. Time is simulated: a scene that waits
// ten minutes for the screen to sleep runs in a moment, and the same scene always gives the same pictures.
#include SKETCH            // the sketch as arduino-cli preprocesses it (preview.sh writes it)

#include <fstream>
#include <sstream>
#include <zlib.h>

// ---------- the things the stand-in headers declare ----------
uint64_t hostNowUs = 0;
HostSerial Serial;
HostRP2040 rp2040;
HostFastLED FastLED;
HostKeyboard Keyboard;
HostMouse Mouse;
HostEEPROM EEPROM;
HostWatchdog hostWatchdog;
const unsigned char *hostFontBlob = nullptr;

static FILE *logFile = nullptr;
static void logLine(const char *who, const std::string &text) {
  if (logFile) fprintf(logFile, "%8.3f  %-8s %s\n", hostNowUs / 1e6, who, text.c_str());
}
static const char *hidName(int c) {   // the Arduino Keyboard library's codes, by name
  switch (c & 0xff) {
    case KEY_LEFT_CTRL: return "ctrl";   case KEY_LEFT_SHIFT: return "shift";  case KEY_LEFT_ALT: return "alt";
    case KEY_LEFT_GUI: return "cmd";     case KEY_RIGHT_CTRL: return "right ctrl";
    case KEY_RIGHT_SHIFT: return "right shift";  case KEY_RIGHT_ALT: return "right alt";
    case KEY_RIGHT_GUI: return "right cmd";
    case KEY_RETURN: return "return";    case KEY_ESC: return "esc";           case KEY_BACKSPACE: return "backspace";
    case KEY_TAB: return "tab";          case KEY_DELETE: return "delete";     case KEY_INSERT: return "insert";
    case KEY_UP_ARROW: return "up";      case KEY_DOWN_ARROW: return "down";   case KEY_LEFT_ARROW: return "left";
    case KEY_RIGHT_ARROW: return "right"; case KEY_HOME: return "home";        case KEY_END: return "end";
    case KEY_PAGE_UP: return "pageup";   case KEY_PAGE_DOWN: return "pagedown"; case ' ': return "space";
  }
  return nullptr;
}
void hostHid(const char *what, int code) {
  char b[64];
  int c = code & 0xff;
  if (!strcmp(what, "wheel")) snprintf(b, sizeof b, "wheel %d", code);
  else if (!strcmp(what, "releaseAll")) snprintf(b, sizeof b, "releaseAll");
  else if (hidName(c)) snprintf(b, sizeof b, "%s %s", what, hidName(c));
  else if (c >= KEY_F1 && c <= KEY_F12) snprintf(b, sizeof b, "%s f%d", what, c - KEY_F1 + 1);
  else if (c >= KEY_F13 && c <= KEY_F20) snprintf(b, sizeof b, "%s f%d", what, c - KEY_F13 + 13);
  else if (c > 0x20 && c < 0x7f) snprintf(b, sizeof b, "%s '%c'", what, c);
  else snprintf(b, sizeof b, "%s 0x%02X", what, c);
  logLine("usb-hid", b);
}

// ---------- pins ----------
static bool heldKey[32], knobDown = false, micSwitchOn = true, rowLow[64];
static int lightRaw = 450;          // the light sensor's reading (ALS_FULL = a bright desk)
extern "C" {
unsigned long millis(void) { return (unsigned long)(hostNowUs / 1000); }
unsigned long micros(void) { return (unsigned long)hostNowUs; }
void delay(unsigned long ms) { hostNowUs += (uint64_t)ms * 1000; }
void delayMicroseconds(unsigned int us) { hostNowUs += us; }
void pinMode(pin_size_t pin, PinMode mode) { if (pin < 64 && mode != OUTPUT) rowLow[pin] = false; }
void digitalWrite(pin_size_t pin, PinStatus v) { if (pin < 64) rowLow[pin] = v == LOW; }
PinStatus digitalRead(pin_size_t pin) {
  if (pin == ENC_SW) return knobDown ? LOW : HIGH;
  if (pin == MIC_SW) return micSwitchOn ? LOW : HIGH;
  for (int c = 0; c < NCOLS; c++)
    if (COLS[c] == pin)
      for (int r = 0; r < NROWS; r++) {
        int k = KEY_AT[r][c];
        if (k >= 0 && heldKey[k] && rowLow[ROWS[r]]) return LOW;   // the held key joins its column to the driven row
      }
  return HIGH;
}
int analogRead(pin_size_t pin) { return pin == ALS_PIN ? lightRaw : 2055; }   // VBUS sense: about 4.9 V
void attachInterrupt(pin_size_t, voidFuncPtr, PinStatus) {}
// what the core's String needs from the C library of a microcontroller
char *ultoa(unsigned long v, char *s, int radix) {
  char t[66];
  int n = 0;
  do {
    int dgt = (int)(v % (unsigned long)radix);
    t[n++] = (char)(dgt < 10 ? '0' + dgt : 'a' + dgt - 10);
    v /= (unsigned long)radix;
  } while (v);
  char *o = s;
  while (n) *o++ = t[--n];
  *o = 0;
  return s;
}
char *ltoa(long v, char *s, int radix) {
  if (v < 0 && radix == 10) {
    *s = '-';
    ultoa(0UL - (unsigned long)v, s + 1, radix);
    return s;
  }
  return ultoa((unsigned long)v, s, radix);
}
char *itoa(int v, char *s, int radix) { return radix == 10 ? ltoa(v, s, radix) : ultoa((unsigned int)v, s, radix); }
char *utoa(unsigned int v, char *s, int radix) { return ultoa(v, s, radix); }
char *dtostrf(double v, signed char width, unsigned char prec, char *s) {
  sprintf(s, "%*.*f", (int)width, (int)prec, v);
  return s;
}
}
namespace lgfx { inline namespace v1 { void pinMode(int_fast16_t, pin_mode_t) {} } }

// the parts of the sketch that are left out of this build
void usbMicBegin() {}
void micPump() {}

// ---------- running the firmware ----------
static bool macTalks = false;       // the simulated Mac is there: it sends a heartbeat each second
static void sendMac(const std::string &line) {
  Serial.in.erase(0, Serial.inAt);
  Serial.inAt = 0;
  Serial.in += line;
  Serial.in += '\n';
  if (line.find("\"t\":\"hb\"") == std::string::npos) logLine("mac ->", line);
}
static void drainSerial() {          // what the keypad sent, line by line, into the log (heartbeats left out)
  size_t nl;
  while ((nl = Serial.out.find('\n')) != std::string::npos) {
    std::string l = Serial.out.substr(0, nl);
    Serial.out.erase(0, nl + 1);
    while (!l.empty() && l.back() == '\r') l.pop_back();
    if (!l.empty() && l.find("\"t\":\"hb\"") == std::string::npos) logLine("keypad->", l);
  }
}
static void run(uint32_t ms) {
  static uint64_t hbAt = 0;
  for (uint32_t i = 0; i < ms; i++) {
    hostNowUs += 1000;
    if (macTalks && hostNowUs - hbAt >= 1000000) {
      hbAt = hostNowUs;
      sendMac("{\"t\":\"hb\"}");
    }
    loop1();
    loop();
    drainSerial();
  }
}

// ---------- pictures ----------
static bool writePng(const std::string &path, const uint8_t *rgb, int w, int h) {
  std::vector<uint8_t> raw((size_t)(w * 3 + 1) * h);
  for (int y = 0; y < h; y++) {
    raw[(size_t)y * (w * 3 + 1)] = 0;
    memcpy(&raw[(size_t)y * (w * 3 + 1) + 1], rgb + (size_t)y * w * 3, (size_t)w * 3);
  }
  uLongf zn = compressBound(raw.size());
  std::vector<uint8_t> z(zn);
  if (compress2(z.data(), &zn, raw.data(), raw.size(), 9) != Z_OK) return false;
  FILE *f = fopen(path.c_str(), "wb");
  if (!f) return false;
  auto chunk = [f](const char *type, const uint8_t *d, uint32_t n) {
    uint8_t len[4] = {(uint8_t)(n >> 24), (uint8_t)(n >> 16), (uint8_t)(n >> 8), (uint8_t)n};
    fwrite(len, 1, 4, f);
    fwrite(type, 1, 4, f);
    if (n) fwrite(d, 1, n, f);
    uint32_t c = crc32(crc32(0, (const Bytef *)type, 4), d, n);
    uint8_t cb[4] = {(uint8_t)(c >> 24), (uint8_t)(c >> 16), (uint8_t)(c >> 8), (uint8_t)c};
    fwrite(cb, 1, 4, f);
  };
  fwrite("\x89PNG\r\n\x1a\n", 1, 8, f);
  uint8_t ihdr[13] = {(uint8_t)(w >> 24), (uint8_t)(w >> 16), (uint8_t)(w >> 8), (uint8_t)w,
                      (uint8_t)(h >> 24), (uint8_t)(h >> 16), (uint8_t)(h >> 8), (uint8_t)h, 8, 2, 0, 0, 0};
  chunk("IHDR", ihdr, 13);
  chunk("IDAT", z.data(), (uint32_t)zn);
  chunk("IEND", nullptr, 0);
  fclose(f);
  return true;
}

static void shot(const std::string &path) {
  const int W = 480, H = 320;
  std::vector<uint8_t> rgb((size_t)W * H * 3, 0);
  lcd.readRectRGB(0, 0, W, H, rgb.data());
  // the backlight: BL_ON is the picture as drawn; dimmer (a dark room, or asleep at BL_IDLE) darkens it as much
  int bl = lcd.brightness < BL_ON ? lcd.brightness : BL_ON;
  if (bl < BL_ON)
    for (auto &v : rgb) v = (uint8_t)(v * bl / BL_ON);
  if (!writePng(path, rgb.data(), W, H)) {
    fprintf(stderr, "cannot write %s\n", path.c_str());
    exit(1);
  }
  std::string l = "screen " + path.substr(path.find_last_of('/') + 1) + "  backlight " + std::to_string(lcd.brightness) +
                  "/255" + (asleep ? " (asleep)" : "");
  l += "  key lights";
  for (int k = 0; k < NKEYS; k++) {       // in key order (0-14), after FastLED's overall brightness
    CRGB c = leds[LED_FOR_KEY[k]];
    c.nscale8(FastLED.brightness);
    char b[16];
    snprintf(b, sizeof b, " %02X%02X%02X", c.r, c.g, c.b);
    l += b;
  }
  logLine("shot", l);
}

// ---------- scenes ----------
static std::string slurp(const std::string &path) {
  std::ifstream f(path, std::ios::binary);
  if (!f) {
    fprintf(stderr, "cannot read %s\n", path.c_str());
    exit(1);
  }
  std::stringstream s;
  s << f.rdbuf();
  return s.str();
}
static std::string compact(JsonVariantConst v) {
  std::string out;
  serializeJson(v, out);
  return out;
}
static void touch(int x, int y, bool down) {
  lcd.touchDown = down;
  lcd.touchX = x;
  lcd.touchY = y;
}

static int runScene(const std::string &path, const std::string &outDir) {
  JsonDocument d;
  DeserializationError e = deserializeJson(d, slurp(path), DeserializationOption::NestingLimit(24));
  if (e) {
    fprintf(stderr, "%s: %s\n", path.c_str(), e.c_str());
    return 1;
  }
  std::string name = path.substr(path.find_last_of('/') + 1);
  name = name.substr(0, name.rfind('.'));
  int n = 0, shots = 0;
  for (JsonVariantConst st : d["steps"].as<JsonArrayConst>()) {
    n++;
    JsonObjectConst o = st.as<JsonObjectConst>();
    if (!o["mac"].isNull()) {
      if (o["mac"].is<bool>()) macTalks = o["mac"];         // false: the Mac goes quiet (standalone after 3 s)
      else sendMac(compact(o["mac"]));
      run(20);
    } else if (!o["wait"].isNull()) {
      run(o["wait"] | 0);
    } else if (!o["key"].isNull()) {
      int k = o["key"] | 0;
      if (k < 0 || k >= NKEYS) {
        fprintf(stderr, "%s step %d: key %d (keys are 0-%d)\n", path.c_str(), n, k, NKEYS - 1);
        return 1;
      }
      heldKey[k] = true;
      run(o["ms"] | 80);
      heldKey[k] = false;
      run(40);
    } else if (!o["knob"].isNull()) {
      int steps = o["knob"] | 0;             // detents, + clockwise
      for (int i = 0; i < abs(steps); i++) {
        encSteps += steps > 0 ? 1 : -1;
        run(30);
      }
    } else if (!o["press"].isNull()) {       // the knob's switch, for this many ms (600 and more is a hold)
      knobDown = true;
      run(o["press"].is<int>() ? (o["press"] | 80) : 80);
      knobDown = false;
      run(40);
    } else if (!o["tap"].isNull()) {
      touch(o["tap"][0] | 0, o["tap"][1] | 0, true);
      run(o["ms"] | 90);
      touch(0, 0, false);
      run(60);
    } else if (!o["drag"].isNull()) {
      int x0 = o["drag"][0] | 0, y0 = o["drag"][1] | 0, x1 = o["drag"][2] | 0, y1 = o["drag"][3] | 0;
      int ms = o["ms"] | 300, parts = ms / 30 > 0 ? ms / 30 : 1;
      for (int i = 0; i <= parts; i++) {
        touch(x0 + (x1 - x0) * i / parts, y0 + (y1 - y0) * i / parts, true);
        run(30);
      }
      touch(0, 0, false);
      run(60);
    } else if (!o["mic"].isNull()) {
      micSwitchOn = o["mic"] | true;
      run(20);
    } else if (!o["light"].isNull()) {
      lightRaw = o["light"] | 450;
      run(2000);                             // the firmware averages the sensor
    } else if (!o["shot"].isNull()) {
      run(40);
      shot(outDir + "/" + name + "-" + (const char *)(o["shot"] | "screen") + ".png");
      shots++;
    } else {
      fprintf(stderr, "%s step %d: not a step: %s\n", path.c_str(), n, compact(st).c_str());
      return 1;
    }
  }
  printf("%s: %d steps, %d pictures\n", name.c_str(), n, shots);
  return 0;
}

int main(int argc, char **argv) {
  std::string fontsPath, keymapPath, outDir = ".";
  std::vector<std::string> scenes;
  for (int i = 1; i < argc; i++) {
    std::string a = argv[i];
    if (a == "--fonts" && i + 1 < argc) fontsPath = argv[++i];
    else if (a == "--keymap" && i + 1 < argc) keymapPath = argv[++i];
    else if (a == "--out" && i + 1 < argc) outDir = argv[++i];
    else scenes.push_back(a);
  }
  if (scenes.empty()) {
    fprintf(stderr, "usage: preview-bin --fonts fonts.bin --keymap keymap.json --out DIR scene.json ...\n");
    return 2;
  }
  static std::string blob;
  if (!fontsPath.empty()) blob = slurp(fontsPath);
  blob.resize(blob.size() < 64 ? 64 : blob.size());       // no fonts: the firmware's own "No fonts in flash" path
  hostFontBlob = (const unsigned char *)blob.data();
  std::string keymapLine;
  if (!keymapPath.empty()) {                               // the same file as ~/.config/agentdeck/keymap.json
    JsonDocument k;
    if (deserializeJson(k, slurp(keymapPath)) || !k["keys"].is<JsonArray>()) {
      fprintf(stderr, "%s: not a key map\n", keymapPath.c_str());
      return 1;
    }
    if ((int)k["keys"].size() != NKEYS)
      fprintf(stderr, "warning: %s lists %d keys, this keypad has %d: Abra would ignore that list and use its default\n",
              keymapPath.c_str(), (int)k["keys"].size(), NKEYS);
    k["t"] = "keymap";
    keymapLine = compact(k);
  }

  int rc = 0;
  for (size_t i = 0; i < scenes.size() && !rc; i++) {
    if (i) {
      fprintf(stderr, "one scene a run (preview.sh starts the program once for each)\n");
      return 2;
    }
    std::string name = scenes[i].substr(scenes[i].find_last_of('/') + 1);
    logFile = fopen((outDir + "/" + name.substr(0, name.rfind('.')) + ".log").c_str(), "w");
    setup();
    setup1();
    run(1200);                       // alone first: the keypad says hello each second
    if (keymapLine.empty()) {        // no --keymap: the firmware's own default map
      JsonDocument k;
      k["t"] = "keymap";
      for (int j = 0; j < NKEYS; j++) k["keys"].add(keymap[j].c_str());
      k["press"] = pressAction.c_str();
      k["hold"] = holdAction.c_str();
      keymapLine = compact(k);
    }
    macTalks = true;                 // the Mac answers the hello with the key map, then a heartbeat each second
    sendMac(keymapLine);
    run(50);
    rc = runScene(scenes[i], outDir);
    if (logFile) fclose(logFile);
  }
  return rc;
}
