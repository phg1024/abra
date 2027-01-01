// The fonts: on the keypad they sit in flash at FONT_BLOB_ADDR; here main.cpp loads the same blob from a file
// (firmware/tools/fontblob.py writes it) and the firmware's fontsBegin() reads it from memory.
#pragma once
#include "fonts_blob.h"
#undef FONT_BLOB_ADDR
extern const unsigned char *hostFontBlob;
#define FONT_BLOB_ADDR hostFontBlob
