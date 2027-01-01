// Host stand-in for FastLED: the colours the firmware gives the key lights are kept, so a scene can print them.
#pragma once
#include <cstdint>
static inline uint8_t scale8(uint8_t i, uint8_t s) { return (uint8_t)(((uint16_t)i * (1 + (uint16_t)s)) >> 8); }
struct CRGB {
  uint8_t r = 0, g = 0, b = 0;
  enum { Black = 0x000000 };
  CRGB() {}
  CRGB(uint8_t r_, uint8_t g_, uint8_t b_) : r(r_), g(g_), b(b_) {}
  CRGB(uint32_t c) : r((c >> 16) & 0xff), g((c >> 8) & 0xff), b(c & 0xff) {}
  CRGB &nscale8(const CRGB &s) { r = scale8(r, s.r); g = scale8(g, s.g); b = scale8(b, s.b); return *this; }
  CRGB &nscale8(uint8_t s) { r = scale8(r, s); g = scale8(g, s); b = scale8(b, s); return *this; }
  CRGB &nscale8_video(uint8_t s) {
    auto v = [s](uint8_t i) { return (uint8_t)((((int)i * (int)s) >> 8) + ((i && s) ? 1 : 0)); };
    r = v(r); g = v(g); b = v(b); return *this;
  }
  bool operator==(const CRGB &o) const { return r == o.r && g == o.g && b == o.b; }
  bool operator!=(const CRGB &o) const { return !(*this == o); }
};
static inline uint8_t quadwave8(uint8_t in) {      // FastLED's: a triangle wave eased in and out
  uint8_t t = in & 0x80 ? 255 - in : in;
  t <<= 1;
  uint8_t j = t & 0x80 ? 255 - t : t;
  uint8_t jj2 = (uint8_t)(scale8(j, j) << 1);
  return t & 0x80 ? 255 - jj2 : jj2;
}
static inline void fill_solid(CRGB *l, int n, const CRGB &c) { for (int i = 0; i < n; i++) l[i] = c; }
enum EOrder { RGB, RBG, GRB, GBR, BRG, BGR };
template <uint8_t PIN, EOrder ORDER> class WS2812B {};
struct HostFastLED {
  CRGB *leds = nullptr;
  int n = 0;
  uint8_t brightness = 255;
  template <template <uint8_t, EOrder> class CHIP, uint8_t PIN, EOrder ORDER> void addLeds(CRGB *l, int count) { leds = l; n = count; }
  void show() {}
  void clear(bool = false) { for (int i = 0; i < n; i++) leds[i] = CRGB(); }
  void setBrightness(uint8_t b) { brightness = b; }
};
extern HostFastLED FastLED;
