// shared by usbmic.c and usbmic_cb.c: the audio class settings (the core's TinyUSB is built without it)
#pragma once
#include <string.h>
#include <math.h>

#define CFG_TUD_AUDIO                              1
#define CFG_TUD_AUDIO_FUNC_1_DESC_LEN              TUD_AUDIO_MIC_ONE_CH_DESC_LEN
#define CFG_TUD_AUDIO_FUNC_1_N_AS_INT              1
#define CFG_TUD_AUDIO_FUNC_1_CTRL_BUF_SZ           64
#define CFG_TUD_AUDIO_ENABLE_EP_IN                 1
#define CFG_TUD_AUDIO_FUNC_1_N_BYTES_PER_SAMPLE_TX 2
#define CFG_TUD_AUDIO_FUNC_1_N_CHANNELS_TX         1
// 48 samples a 1 ms frame on average; room for 96 so a late USB task (it runs off a 1 ms alarm) catches up
#define UMIC_MAXS                                  96
#define CFG_TUD_AUDIO_FUNC_1_EP_IN_SZ_MAX          (UMIC_MAXS * 2)
#define CFG_TUD_AUDIO_FUNC_1_EP_IN_SW_BUF_SZ       (UMIC_MAXS * 2)
#define CFG_TUD_AUDIO_EP_IN_FLOW_CONTROL           0     // the clock is read-only, the host never sets a rate

#include "tusb.h"
