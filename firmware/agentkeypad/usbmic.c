// v2: the PDM microphone as a USB microphone on the Mac ("Abra Mic"): UAC2, one channel, 48 kHz, 16-bit.
// The core's TinyUSB is built without the audio class, so its audio driver is compiled here with our own settings
// and handed to the stack through usbd_app_driver_get_cb. The sketch registers the descriptor (agentkeypad.ino,
// usbMicBegin) and supplies the samples (umic_fill: PDM capture + CIC filter, mic switch).
#if defined(BOARD_V2)

#include "usbmic_config.h"
#include "device/usbd_pvt.h"
#include "class/audio/audio_device.c"   // its weak default callbacks are overridden in usbmic_cb.c


static const usbd_class_driver_t umic_driver = {
  .name = "AUDIO", .init = audiod_init, .deinit = audiod_deinit, .reset = audiod_reset, .open = audiod_open,
  .control_xfer_cb = audiod_control_xfer_cb, .xfer_cb = audiod_xfer_cb, .sof = audiod_sof_isr,
};
usbd_class_driver_t const *usbd_app_driver_get_cb(uint8_t *count) { *count = 1; return &umic_driver; }

uint16_t umic_desc_len(void) { return TUD_AUDIO_MIC_ONE_CH_DESC_LEN; }
uint8_t umic_ep = 0;   // the streaming endpoint, for usbmic_cb.c
void umic_desc(int itf, uint8_t ep, uint8_t stridx, uint8_t *dst, int len) {
  umic_ep = ep;
  uint8_t d[] = { TUD_AUDIO_MIC_ONE_CH_DESCRIPTOR(itf, stridx, 2, 16, ep, UMIC_MAXS * 2) };
  memcpy(dst, d, (size_t)len < sizeof d ? (size_t)len : sizeof d);
}


#endif
