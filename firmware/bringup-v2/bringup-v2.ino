// v2 main board bring-up test (RP2350A). Not the keypad firmware: it only checks the hardware.
//
// Build / flash:  sh firmware/bringup-v2/build.sh [flash]
// Watch:          arduino-cli monitor -p /dev/cu.usbmodem* -c baudrate=115200   (or: cat /dev/cu.usbmodem*)
//
// What it does
//   boot   status light (GP6) blinks 3 times; the 15 key lights run red, green, blue one by one along the chain
//          (D1 first), then all dim white for a second; the screen (if wired) shows red / green / blue / white bars.
//   leds   after the boot walk, a rainbow drifts across the keys.
//   keys   a pressed key prints "key SWn (rRcC)" and turns its own LED white; the screen grid square turns green.
//   knob   turning prints the count and moves a blue light along the chain; pressing prints "knob press".
//   1 Hz   one status line: VBUS (mV), light sensor, mic level (RMS) and loudest 50 ms, mic switch, knob count, chip temp.
//
// Pins (pcb/v2/build.py GPIO): knob A/B/press 0/1/2, mic switch 3, status light 6, mic CLK/DATA 7/8,
// LED data 11 (through the 74AHCT1G125 to 5 V), rows 12-15, columns 16/17/18/27/28, screen CS 19, RST 21, SCK 22,
// MOSI 23, DC 24, backlight 25, light sensor 26 (ADC0), VBUS sense 29 (ADC3, 10k / 5.1k).
// Matrix: diode anode on the switch, cathode on the row: drive one row low, read the columns (pull-ups).

#include <SPI.h>
#include <FastLED.h>
#include <PDM.h>
#include "hardware/pwm.h"
#include "hardware/gpio.h"

const int ENC_A = 0, ENC_B = 1, ENC_SW = 2, MIC_SW = 3, STAT_LED = 6, MIC_CLK = 7, MIC_DATA = 8, LED_PIN = 11;
const int ROWS[4] = {12, 13, 14, 15};
const int COLS[5] = {16, 17, 18, 27, 28};
const int LCD_CS = 19, LCD_RST = 21, LCD_SCK = 22, LCD_MOSI = 23, LCD_DC = 24, LCD_BL = 25, ALS = 26, VBUS = 29;

// switch number for (row, col); 0 = no key there (ROW0 SW1-5, ROW1 SW6-10,
// ROW2 SW11-13 on COL0-2, ROW3 SW14 on COL0 and SW15 on COL2)
const int SWNUM[4][5] = {{1, 2, 3, 4, 5}, {6, 7, 8, 9, 10}, {11, 12, 13, 0, 0}, {14, 0, 15, 0, 0}};
// LED chain is a snake (row 0 left to right, row 1 right to left, ...): chain index of SWn
const int LEDOF[16] = {-1, 0, 1, 2, 3, 4, 9, 8, 7, 6, 5, 10, 11, 12, 14, 13};

const int NLED = 15;
CRGB leds[NLED];
const uint8_t DIM = 24;          // keep the 15 LEDs far below the USB 500 mA budget

// ---------- screen, minimal driver: ST7789V2 (HS24S010B, 320 x 240) or, with -DSCREEN35, v1's ST7796S (480 x 320) ----------
#ifdef SCREEN35
const int LCD_W = 480, LCD_H = 320;
#else
const int LCD_W = 320, LCD_H = 240;
#endif
SPISettings lcdSPI(40000000, MSBFIRST, SPI_MODE0);
void lcdCmd(uint8_t c) { digitalWrite(LCD_DC, LOW); digitalWrite(LCD_CS, LOW); SPI.transfer(c); digitalWrite(LCD_CS, HIGH); }
void lcdData(const uint8_t *d, int n) { digitalWrite(LCD_DC, HIGH); digitalWrite(LCD_CS, LOW); for (int i = 0; i < n; i++) SPI.transfer(d[i]); digitalWrite(LCD_CS, HIGH); }
void lcdCmdData(uint8_t c, std::initializer_list<uint8_t> d) { lcdCmd(c); lcdData(d.begin(), d.size()); }
void lcdInit() {
  pinMode(LCD_CS, OUTPUT); pinMode(LCD_DC, OUTPUT); pinMode(LCD_RST, OUTPUT); pinMode(LCD_BL, OUTPUT);
  digitalWrite(LCD_CS, HIGH); digitalWrite(LCD_BL, HIGH);
  SPI.setSCK(LCD_SCK); SPI.setTX(LCD_MOSI); SPI.begin(); SPI.beginTransaction(lcdSPI);
  digitalWrite(LCD_RST, LOW); delay(20); digitalWrite(LCD_RST, HIGH); delay(150);
  lcdCmd(0x01); delay(150);                 // software reset
  lcdCmd(0x11); delay(120);                 // sleep out
  lcdCmdData(0x3A, {0x55});                 // 16-bit colour
#ifdef SCREEN35
  lcdCmdData(0xF0, {0xC3}); lcdCmdData(0xF0, {0x96});   // ST7796S: command set 2 on
  lcdCmdData(0x36, {0x28});                 // landscape (MV | BGR); 12-25 on the v2 case: 0x68 came out upside down (mirrored)
  lcdCmdData(0xB4, {0x01});                 // 1-dot inversion
  lcdCmdData(0xF0, {0x3C}); lcdCmdData(0xF0, {0x69});   // command set 2 off
  lcdCmd(0x21);                             // inversion on (v1: this panel shows inverted colours otherwise)
#else
  lcdCmdData(0x36, {0x60});                 // landscape (MV | MX); change to 0xA0 if the picture is upside down
  lcdCmd(0x21);                             // inversion on (IPS panels); if colours look inverted, use 0x20
#endif
  lcdCmd(0x13); lcdCmd(0x29); delay(20);    // normal mode, display on
}
void lcdFill(int x, int y, int w, int h, uint16_t c) {
  lcdCmdData(0x2A, {uint8_t(x >> 8), uint8_t(x), uint8_t((x + w - 1) >> 8), uint8_t(x + w - 1)});
  lcdCmdData(0x2B, {uint8_t(y >> 8), uint8_t(y), uint8_t((y + h - 1) >> 8), uint8_t(y + h - 1)});
  lcdCmd(0x2C); digitalWrite(LCD_DC, HIGH); digitalWrite(LCD_CS, LOW);
  for (long i = 0; i < (long)w * h; i++) { SPI.transfer(c >> 8); SPI.transfer(c & 0xFF); }
  digitalWrite(LCD_CS, HIGH);
}
const uint16_t RED = 0xF800, GREEN = 0x07E0, BLUE = 0x001F, WHITE = 0xFFFF, BLACK = 0, GREY = 0x4208, YELLOW = 0xFFE0;
// key grid: 5 x 4 squares, 52 x 50 px, pitch 56 x 54, at (6, 12); bars at x 290 / 300 / 310
void lcdKey(int r, int c, bool down) {
  if (!SWNUM[r][c]) return;
  lcdFill(6 + c * 56, 12 + r * 54, 52, 50, down ? GREEN : GREY);
}
void lcdBar(int i, int value, int maxv, uint16_t col) {   // three vertical bars on the right: knob, mic, light
  int top = 12, hmax = LCD_H - 28, bx = LCD_W - 30 + i * 10, h = constrain(value * (long)hmax / maxv, 0, hmax);
  lcdFill(bx, top, 8, hmax - h, BLACK); lcdFill(bx, top + hmax - h, 8, h, col);
}

// ---------- knob ----------
volatile int encCount = 0;
uint8_t encState = 0;
void encPoll() {
  static const int8_t T[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};
  static int8_t acc = 0;
  encState = ((encState << 2) | (digitalRead(ENC_A) << 1) | digitalRead(ENC_B)) & 0x0F;
  acc += T[encState];
  if (acc >= 4) { encCount++; acc = 0; } else if (acc <= -4) { encCount--; acc = 0; }
}

// ---------- mic (PDM, the core's PDM library: PIO clock + CIC filter to 16 kHz PCM) ----------
// level = RMS of the PCM after removing DC, over each 1 s; peak = loudest 50 ms window in that second
uint64_t micSq = 0; uint32_t micN = 0, micPeak = 0, micWinSq = 0, micWinN = 0; int32_t micDc = 0; bool micOk = false;
void micStart() {
  PDM.setCLK(MIC_CLK); PDM.setDIN(MIC_DATA);
  micOk = PDM.begin(1, 16000);
  if (!micOk) Serial.println("PDM.begin failed");
}
void micPoll() {
  static int16_t buf[256];
  while (micOk && PDM.available() > 0) {
    int n = PDM.read(buf, sizeof(buf)) / 2;
    for (int i = 0; i < n; i++) {
      micDc += (buf[i] - micDc) >> 6;                 // slow DC tracker
      int32_t v = buf[i] - micDc; uint32_t q = (uint32_t)(v * v);
      micSq += q; micN++; micWinSq += q >> 4; micWinN++;
      if (micWinN >= 800) {                           // 50 ms
        uint32_t r = sqrtf((float)micWinSq * 16 / micWinN); if (r > micPeak) micPeak = r;
        micWinSq = 0; micWinN = 0;
      }
    }
  }
}
void micMeasure(uint32_t &level, uint32_t &peak) {
  level = micN ? (uint32_t)sqrtf((float)micSq / micN) : 0; peak = micPeak;
  micSq = 0; micN = 0; micPeak = 0;
}

// ---------- keys ----------
bool keyDown[4][5];
void scanKeys(void (*onChange)(int, int, bool)) {
  for (int r = 0; r < 4; r++) {
    pinMode(ROWS[r], OUTPUT); digitalWrite(ROWS[r], LOW); delayMicroseconds(10);
    for (int c = 0; c < 5; c++) {
      bool d = !digitalRead(COLS[c]);
      if (d != keyDown[r][c]) { keyDown[r][c] = d; onChange(r, c, d); }
    }
    pinMode(ROWS[r], INPUT);       // undriven between scans
  }
}

bool lcdOn = true;
int encShown = 0, encLed = 0; uint32_t encUntil = 0;
// backlight: a rainbow drifting along the keys (by key position, not chain order); a held key turns white,
// the knob's position shows as a white dot for 1.5 s after it moves
const uint8_t RAINBOW_V = 90;    // brightness 0-255; 15 LEDs at this level stay well under 300 mA
void drawLeds() {
  static uint8_t hue = 0; hue++;
  for (int sw = 1; sw <= 15; sw++) {
    int r = sw <= 5 ? 0 : sw <= 10 ? 1 : sw <= 13 ? 2 : 3;
    int c = sw <= 5 ? sw - 1 : sw <= 10 ? sw - 6 : sw <= 13 ? sw - 11 : (sw == 14 ? 0 : 3);
    leds[LEDOF[sw]] = CHSV(hue + c * 28 + r * 14, 255, RAINBOW_V);
  }
  for (int r = 0; r < 4; r++) for (int c = 0; c < 5; c++)
    if (keyDown[r][c] && SWNUM[r][c]) leds[LEDOF[SWNUM[r][c]]] = CRGB(120, 120, 120);
  if (millis() < encUntil) leds[encLed] = CRGB(120, 120, 120);
  FastLED.show();
}
void onKey(int r, int c, bool down) {
  int n = SWNUM[r][c];
  if (n) Serial.printf("key SW%d (r%dc%d) %s\n", n, r, c, down ? "down" : "up");
  else Serial.printf("key at r%dc%d %s: no switch should be there (short or bridge?)\n", r, c, down ? "down" : "up");
  if (lcdOn) lcdKey(r, c, down);
}

void setup() {
  pinMode(STAT_LED, OUTPUT);
  for (int i = 0; i < 3; i++) { digitalWrite(STAT_LED, HIGH); delay(150); digitalWrite(STAT_LED, LOW); delay(150); }
  pinMode(ENC_A, INPUT_PULLUP); pinMode(ENC_B, INPUT_PULLUP); pinMode(ENC_SW, INPUT_PULLUP); pinMode(MIC_SW, INPUT_PULLUP);
  for (int r = 0; r < 4; r++) pinMode(ROWS[r], INPUT);
  for (int c = 0; c < 5; c++) pinMode(COLS[c], INPUT_PULLUP);
  analogReadResolution(12);
  Serial.begin(115200);

  FastLED.addLeds<WS2812, LED_PIN, GRB>(leds, NLED);
  FastLED.clear(true);

  lcdInit();
  { int q = LCD_W / 4; lcdFill(0, 0, q, LCD_H, RED); lcdFill(q, 0, q, LCD_H, GREEN); lcdFill(2 * q, 0, q, LCD_H, BLUE);
    lcdFill(3 * q, 0, q, LCD_H, WHITE); lcdFill(0, 0, 24, 24, YELLOW); }   // yellow square = top-left corner

  // LED chain walk: D1 .. D15, red then green then blue
  const CRGB cols[3] = {CRGB(DIM, 0, 0), CRGB(0, DIM, 0), CRGB(0, 0, DIM)};
  for (int k = 0; k < 3; k++)
    for (int i = 0; i < NLED; i++) { FastLED.clear(); leds[i] = cols[k]; FastLED.show(); delay(60); }
  fill_solid(leds, NLED, CRGB(DIM / 2, DIM / 2, DIM / 2)); FastLED.show(); delay(1000);
  FastLED.clear(true);

  lcdFill(0, 0, LCD_W, LCD_H, BLACK);
  for (int r = 0; r < 4; r++) for (int c = 0; c < 5; c++) lcdKey(r, c, false);
  micStart();
  Serial.printf("bring-up v2 ready, screen %d x %d\n", LCD_W, LCD_H);
}

void loop() {
  static uint32_t lastPoll = 0, lastStat = 0, lastScan = 0;
  static bool swLast = false;
  uint32_t now = micros();
  if (now - lastPoll >= 500) { lastPoll = now; encPoll(); }
  if (now - lastScan >= 2000) { lastScan = now; scanKeys(onKey); }
  micPoll();
  static uint32_t lastLed = 0;
  if (millis() - lastLed >= 25) { lastLed = millis(); drawLeds(); }

  if (encCount != encShown) {
    encShown = encCount;
    Serial.printf("knob %d\n", encShown);
    encLed = ((encShown % NLED) + NLED) % NLED; encUntil = millis() + 1500;
    lcdBar(0, ((encShown % 20) + 20) % 20, 20, BLUE);
  }
  bool sw = !digitalRead(ENC_SW);
  if (sw != swLast) { swLast = sw; Serial.printf("knob %s\n", sw ? "press" : "release"); digitalWrite(STAT_LED, sw); }

  if (millis() - lastStat >= 1000) {
    lastStat = millis();
    uint32_t lvl, pk; micMeasure(lvl, pk);
    int vbus = analogRead(VBUS) * 3300L / 4095 * 151 / 51;   // 10k / 5.1k divider
    int als = analogRead(ALS);
    float t = analogReadTemp();
    Serial.printf("vbus %d mV | light %d | mic level %lu peak %lu | mic switch %s | knob %d | temp %.1f C\n",
                  vbus, als, (unsigned long)lvl, (unsigned long)pk, digitalRead(MIC_SW) ? "off" : "ON", encShown, t);
    lcdBar(1, pk > 4000 ? 4000 : (int)pk, 4000, YELLOW);
    lcdBar(2, als, 4095, WHITE);
  }
}
