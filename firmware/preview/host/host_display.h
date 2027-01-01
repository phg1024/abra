// Host stand-in for display.h: the panel is a 480x320 LovyanGFX sprite in memory (the library's own drawing code,
// so every pixel is what the keypad would draw); main.cpp saves it as a PNG. A scene's touches are read from here.
#pragma once
#define LGFX_USE_V1
#include <lgfx/v1/LGFXBase.hpp>
#include <lgfx/v1/LGFX_Sprite.hpp>
#include <lgfx/v1/lgfx_fonts.hpp>
namespace lgfx { using namespace v1; }
using LGFX_Sprite = lgfx::v1::LGFX_Sprite;
#ifndef TFT_BLACK
#define TFT_BLACK 0x0000
#define TFT_WHITE 0xFFFF
#endif

class LGFX : public lgfx::v1::LGFX_Sprite {
 public:
  bool touchDown = false;       // a scene's finger
  int touchX = 0, touchY = 0;
  int brightness = 0;           // the backlight the firmware last set, 0..255
  struct { bool found = true; } softTouch;
  bool init() {
    if (getBuffer()) return true;
    setColorDepth(16);
    return createSprite(480, 320) != nullptr;
  }
  void setRotation(uint_fast8_t) {}          // the sprite is already landscape
  void setBrightness(uint8_t b) { brightness = b; }
  void writeCommand(uint8_t) {}
  uint_fast8_t getTouch(lgfx::v1::touch_point_t *tp, uint_fast8_t count = 1) {
    if (!touchDown || !count) return 0;
    tp->x = touchX; tp->y = touchY; tp->id = 0; tp->size = 1;
    return 1;
  }
};
