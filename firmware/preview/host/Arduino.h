// Host stand-in for the Arduino core, for firmware/preview (the keypad's firmware compiled to run on a computer).
// The types and String / Print / Stream are the core's own (ArduinoCore-API); the pins, the clock and the serial
// port are simulated in main.cpp.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#define main arduinoCoreMain      // Common.h declares the core's own main()
#include "api/Common.h"
#undef main
#include "api/String.h"
#include "api/Print.h"
#include "api/Stream.h"
#include "api/WCharacter.h"
using namespace arduino;

#define PROGMEM
#define IRAM_ATTR
#ifndef PI
#define PI 3.1415926535897932384626433832795
#endif

// the clock: simulated microseconds since power-on, moved only by main.cpp and by delay()
extern uint64_t hostNowUs;
static inline uint32_t time_us_32() { return (uint32_t)hostNowUs; }

// the serial port to the Mac: what the firmware prints is collected line by line, what the scene sends is read back
class HostSerial : public Stream {
 public:
  std::string in, out;
  size_t inAt = 0;
  void begin(unsigned long) {}
  void setRxBufferSize(size_t) {}
  int available() override { return (int)(in.size() - inAt); }
  int read() override { return inAt < in.size() ? (uint8_t)in[inAt++] : -1; }
  int peek() override { return inAt < in.size() ? (uint8_t)in[inAt] : -1; }
  size_t write(uint8_t c) override { out.push_back((char)c); return 1; }
  size_t write(const uint8_t *b, size_t n) override { out.append((const char *)b, n); return n; }
  using Print::write;
  operator bool() { return true; }
};
extern HostSerial Serial;

// the chip
struct HostRP2040 {
  int getFreeHeap() { return 100000; }
  void wdt_begin(uint32_t) {}
  void wdt_reset() {}
};
extern HostRP2040 rp2040;
static inline void analogReadResolution(int) {}
#define digitalPinToInterrupt(p) (p)
struct repeating_timer_t {};      // named by a prototype arduino-cli generates for the mic code, which is left out here
static inline void noInterrupts() {}
static inline void interrupts() {}
static inline void digitalWrite(pin_size_t pin, bool v) { digitalWrite(pin, v ? HIGH : LOW); }
static inline void __dmb() {}
