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
static const int LCD_SPI = 0, LCD_SCK = 22, LCD_MOSI = 23, LCD_DC = 24, LCD_CS = 19, LCD_RST = 21, LCD_BL = 25;
static const int TP_I2C = 0, TP_SDA = -1, TP_SCL = -1, TP_INT = -1, TP_RST = -1;
#elif defined(ARDUINO_ARCH_RP2040)
static const int LCD_SPI = 0, LCD_SCK = 18, LCD_MOSI = 19, LCD_DC = 20, LCD_CS = 17, LCD_RST = 21, LCD_BL = 22;
static const int TP_I2C = 1, TP_SDA = 26, TP_SCL = 27, TP_INT = -1, TP_RST = 28;
#else
static const spi_host_device_t LCD_SPI = SPI2_HOST;
static const int LCD_SCK = D13, LCD_MOSI = D11, LCD_DC = D9, LCD_CS = D10, LCD_RST = D8,
                 LCD_BL = D7;
static const int TP_I2C = 0, TP_SDA = A6, TP_SCL = A7, TP_INT = D1, TP_RST = A2;
#endif

class LGFX : public lgfx::LGFX_Device {
  lgfx::Panel_ST7796 panel;
  lgfx::Bus_SPI bus;
  lgfx::Light_PWM light;
  lgfx::Touch_FT5x06 touch;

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
#endif
    setPanel(&panel);
  }
};
