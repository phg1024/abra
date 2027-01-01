#pragma once
#include <cstdint>
struct HostWatchdog { uint32_t scratch[8]; };
extern HostWatchdog hostWatchdog;
#define watchdog_hw (&hostWatchdog)
static inline bool watchdog_enable_caused_reboot() { return false; }
