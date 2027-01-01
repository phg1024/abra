#pragma once
#include <cstdint>
struct HostEEPROM {
  uint8_t d[4096] = {};
  void begin(int) {}
  uint8_t read(int i) { return d[i]; }
  void write(int i, uint8_t v) { d[i] = v; }
  bool commit() { return true; }
};
extern HostEEPROM EEPROM;
