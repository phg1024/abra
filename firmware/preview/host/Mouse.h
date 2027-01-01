#pragma once
void hostHid(const char *what, int code);
struct HostMouse {
  void begin() {}
  void move(int, int, signed char wheel = 0) { hostHid("wheel", wheel); }
};
extern HostMouse Mouse;
