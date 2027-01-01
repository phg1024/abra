// 3.5" 320x480 ST7796S SPI panel with FT6336U capacitive touch (Hosyond-style module), driven by LovyanGFX.
// Pico: SPI0 on GP17-GP22, touch on I2C1 GP26/GP27, touch reset GP28 (INT not wired: polled).
// Nano ESP32: the D/A names, built with PinNumbers=byGPIONumber (see firmware/build.sh).
// If colours come out inverted or red/blue swapped on your module, flip `invert` / `rgb_order` below.
#pragma once
#define LGFX_USE_V1
#include <LovyanGFX.hpp>

#if defined(BOARD_V2)
// v2 main board: SPI0 on GP22 (SCK) / GP23 (MOSI), CS GP19, RST GP21, DC GP24, backlight GP25, through the J2 wires;
// no touch lines (12-03: they became the mic switch, status light and light sensor)
#if defined(V2_TOUCH)
// v2.1 = touch rewired (12-28, docs/v2-touch-rewire.png; build.sh v2.1): the screen's CS tied to GND and its RST to VCC at the screen, so
// J2.8 (GP21, was LCD_RST) carries the touch SDA and J2.10 (GP19, was LCD_CS) the touch SCL. GP19 / GP21 are not an
// I2C pair on the RP2350 (both SCL), so the touch is read by software I2C (SoftFT6336 below); INT and RST not wired
static const int LCD_SPI = 0, LCD_SCK = 22, LCD_MOSI = 23, LCD_DC = 24, LCD_CS = -1, LCD_RST = -1, LCD_BL = 25;
static const int TP_I2C = -1, TP_SDA = 21, TP_SCL = 19, TP_INT = -1, TP_RST = -1;
#else
static const int LCD_SPI = 0, LCD_SCK = 22, LCD_MOSI = 23, LCD_DC = 24, LCD_CS = 19, LCD_RST = 21, LCD_BL = 25;
static const int TP_I2C = 0, TP_SDA = -1, TP_SCL = -1, TP_INT = -1, TP_RST = -1;
#endif
#elif defined(ARDUINO_ARCH_RP2040)
static const int LCD_SPI = 0, LCD_SCK = 18, LCD_MOSI = 19, LCD_DC = 20, LCD_CS = 17, LCD_RST = 21, LCD_BL = 22;
static const int TP_I2C = 1, TP_SDA = 26, TP_SCL = 27, TP_INT = -1, TP_RST = 28;
#else
static const spi_host_device_t LCD_SPI = SPI2_HOST;
static const int LCD_SCK = D13, LCD_MOSI = D11, LCD_DC = D9, LCD_CS = D10, LCD_RST = D8,
                 LCD_BL = D7;
static const int TP_I2C = 0, TP_SDA = A6, TP_SCL = A7, TP_INT = D1, TP_RST = A2;
#endif

#if defined(BOARD_V2) && defined(V2_TOUCH)
// FT6336U (I2C 0x38) on two plain GPIOs: open drain by hand (low = output 0, high = input with the chip's pull-up),
// about 50 kHz. Reads TD_STATUS and the first point (registers 0x02-0x06), as LovyanGFX's Touch_FT5x06 does.
class SoftFT6336 : public lgfx::ITouch {
  static const uint8_t ADDR = 0x38;
  void lo(int p) { pinMode(p, OUTPUT); digitalWrite(p, LOW); }
  void hi(int p) { pinMode(p, INPUT_PULLUP); }
  void wait() { delayMicroseconds(10); }
  void start() { hi(_cfg.pin_sda); hi(_cfg.pin_scl); wait(); lo(_cfg.pin_sda); wait(); lo(_cfg.pin_scl); wait(); }
  void stop() { lo(_cfg.pin_sda); wait(); hi(_cfg.pin_scl); wait(); hi(_cfg.pin_sda); wait(); }
  bool put(uint8_t b) {                // true: acknowledged
    for (int i = 7; i >= 0; i--) {
      if (b >> i & 1) hi(_cfg.pin_sda); else lo(_cfg.pin_sda);
      wait(); hi(_cfg.pin_scl); wait(); lo(_cfg.pin_scl);
    }
    hi(_cfg.pin_sda); wait(); hi(_cfg.pin_scl); wait();
    bool ack = !digitalRead(_cfg.pin_sda);
    lo(_cfg.pin_scl);
    return ack;
  }
  uint8_t get(bool more) {
    uint8_t b = 0;
    hi(_cfg.pin_sda);
    for (int i = 0; i < 8; i++) {
      wait(); hi(_cfg.pin_scl); wait();
      b = b << 1 | (digitalRead(_cfg.pin_sda) ? 1 : 0);
      lo(_cfg.pin_scl);
    }
    if (more) lo(_cfg.pin_sda); else hi(_cfg.pin_sda);
    wait(); hi(_cfg.pin_scl); wait(); lo(_cfg.pin_scl);
    return b;
  }
  bool readRegs(uint8_t reg, uint8_t *buf, int n) {
    start();
    bool ok = put(ADDR << 1) && put(reg);
    if (ok) {
      start();                           // repeated start
      ok = put(ADDR << 1 | 1);
      for (int i = 0; ok && i < n; i++) buf[i] = get(i + 1 < n);
    }
    stop();
    return ok;
  }
  uint32_t _retryAt = 0;

 public:
  bool found = false;                    // the chip answered at boot (or a later retry)
  bool init(void) override {
    hi(_cfg.pin_sda);
    hi(_cfg.pin_scl);
    uint8_t id = 0;
    found = readRegs(0xA8, &id, 1);      // vendor id: any answer will do
    _inited = true;
    return found;
  }
  void wakeup(void) override {}
  void sleep(void) override {}
  uint_fast8_t getTouchRaw(lgfx::touch_point_t *tp, uint_fast8_t count) override {
    if (!count) return 0;
    if (!found) {                        // not there at boot (wires, power): look again every 2 s
      if (millis() < _retryAt) return 0;
      _retryAt = millis() + 2000;
      if (!init()) return 0;
    }
    uint8_t d[5];
    if (!readRegs(0x02, d, 5)) {
      found = false;
      return 0;
    }
    if ((d[0] & 0x0F) == 0 || (d[0] & 0x0F) > 2) return 0;
    tp[0].size = 1;
    tp[0].x = (d[1] & 0x0F) << 8 | d[2];
    tp[0].y = (d[3] & 0x0F) << 8 | d[4];
    tp[0].id = d[3] >> 4;
    return 1;
  }
};
#endif

class LGFX : public lgfx::LGFX_Device {
  lgfx::Panel_ST7796 panel;
  lgfx::Bus_SPI bus;
  lgfx::Light_PWM light;
  lgfx::Touch_FT5x06 touch;
#if defined(BOARD_V2) && defined(V2_TOUCH)
 public:
  SoftFT6336 softTouch;
 private:
#endif

 public:
  LGFX() {
    {
      auto c = bus.config();
      c.spi_host = LCD_SPI;
      c.spi_mode = 0;
      c.freq_write = 40000000;
      c.freq_read = 16000000;
#if defined(ESP32)
      c.spi_3wire = false;
      c.use_lock = true;
      c.dma_channel = SPI_DMA_CH_AUTO;
#endif
      c.pin_sclk = LCD_SCK;
      c.pin_mosi = LCD_MOSI;
      c.pin_miso = -1;  // SDO not wired (on the Nano, D12 drives the LEDs)
      c.pin_dc = LCD_DC;
      bus.config(c);
      panel.setBus(&bus);
    }
    {
      auto c = panel.config();
      c.pin_cs = LCD_CS;
      c.pin_rst = LCD_RST;
      c.pin_busy = -1;
      c.panel_width = 320;
      c.panel_height = 480;
      c.readable = false;
      c.invert = true;  // this panel (QDtech MSP3526 / Hosyond) shows inverted colours otherwise
      c.rgb_order = false;
      c.bus_shared = false;
      panel.config(c);
    }
    {
      auto c = light.config();
      c.pin_bl = LCD_BL;
      c.invert = false;
      c.freq = 44100;
#if defined(ARDUINO_ARCH_RP2040)
      c.pwm_channel = LCD_BL & 1;  // RP2040: the channel inside the pin's PWM slice (even pin = A = 0)
#else
      c.pwm_channel = 7;           // ESP32: an LEDC channel
#endif
      light.config(c);
      panel.setLight(&light);
    }
#if !defined(BOARD_V2)
    {
      auto c = touch.config();
      c.x_min = 0;
      c.x_max = 319;
      c.y_min = 0;
      c.y_max = 479;
      c.pin_int = TP_INT;
      c.pin_rst = TP_RST;
      c.bus_shared = false;
      c.offset_rotation = 0;
      c.i2c_port = TP_I2C;
      c.i2c_addr = 0x38;
      c.pin_sda = TP_SDA;
      c.pin_scl = TP_SCL;
      c.freq = 400000;
      touch.config(c);
      panel.setTouch(&touch);
    }
#elif defined(V2_TOUCH)
    {
      auto c = softTouch.config();       // the same panel and touch as v1: the same mapping
      c.x_min = 0;
      c.x_max = 319;
      c.y_min = 0;
      c.y_max = 479;
      c.pin_int = -1;
      c.pin_rst = -1;
      c.bus_shared = false;
      c.offset_rotation = 0;
      c.i2c_port = -1;
      c.i2c_addr = 0x38;
      c.pin_sda = TP_SDA;
      c.pin_scl = TP_SCL;
      softTouch.config(c);
      panel.setTouch(&softTouch);
    }
#endif
    setPanel(&panel);
  }
};
