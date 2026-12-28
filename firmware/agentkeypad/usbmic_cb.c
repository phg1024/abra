// v2 USB microphone: the audio class callbacks (controls the Mac asks about, and the samples each frame)
#if defined(BOARD_V2)
#include "usbmic_config.h"
#include "hardware/structs/usb.h"

int  umic_fill(int16_t *out, int maxn);   // agentkeypad.ino: new samples since the last call (at most maxn)
void umic_reset(void);                    // agentkeypad.ino: the Mac opened the stream; start from now
void umic_stop(void);                     // agentkeypad.ino: the Mac closed it

// entity ids in TUD_AUDIO_MIC_ONE_CH_DESCRIPTOR: 1 input terminal, 2 feature unit, 3 output terminal, 4 clock
static const uint32_t RATE = 48000;
static uint8_t mute[2];
static int16_t volume[2] = {0, 6 * 256};       // 1/256 dB; master unused, channel 1 starts at +6 dB
static volatile int32_t gainQ8 = 511;         // 10^(6/20) * 256
static void setGain(void) { gainQ8 = (int32_t)lrintf(256.0f * powf(10.0f, volume[1] / 256.0f / 20.0f)); }

bool tud_audio_set_itf_cb(uint8_t rhport, tusb_control_request_t const *req) {
  (void)rhport;
  if (TU_U16_LOW(req->wValue) != 0) umic_reset();     // alt 1 = streaming
  return true;
}
// The Mac closed the stream (or switched alternate setting). With ISO endpoints TinyUSB 0.18 leaves the endpoint as it
// is on close, so the packet armed for the next frame stays marked available in the USB controller; the next open arms
// one again and the rp2040 port panics ("ep 8x was already available"): the keypad hung and the watchdog rebooted it
// on every second open (12-26). Clear the endpoint's buffer control here so the next open starts clean.
extern uint8_t umic_ep;
bool tud_audio_set_itf_close_EP_cb(uint8_t rhport, tusb_control_request_t const *req) {
  (void)rhport; (void)req;
  if (umic_ep) usb_dpram->ep_buf_ctrl[umic_ep & 0x0f].in = 0;
  umic_stop();
  return true;
}

bool tud_audio_tx_done_pre_load_cb(uint8_t rhport, uint8_t func, uint8_t ep, uint8_t alt) {
  (void)rhport; (void)func; (void)ep; (void)alt;
  int16_t buf[UMIC_MAXS];
  int n = umic_fill(buf, UMIC_MAXS);
  int32_t g = (mute[0] || mute[1]) ? 0 : gainQ8;
  for (int i = 0; i < n; i++) {
    int32_t v = (buf[i] * g) >> 8;
    buf[i] = (int16_t)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
  }
  tud_audio_write(buf, (uint16_t)(n * 2));
  return true;
}
bool tud_audio_tx_done_post_load_cb(uint8_t rhport, uint16_t n, uint8_t func, uint8_t ep, uint8_t alt) {
  (void)rhport; (void)n; (void)func; (void)ep; (void)alt; return true;
}

bool tud_audio_set_req_entity_cb(uint8_t rhport, tusb_control_request_t const *req, uint8_t *buf) {
  (void)rhport;
  uint8_t ch = TU_U16_LOW(req->wValue), sel = TU_U16_HIGH(req->wValue), ent = TU_U16_HIGH(req->wIndex);
  TU_VERIFY(req->bRequest == AUDIO_CS_REQ_CUR && ent == 2 && ch < 2);
  if (sel == AUDIO_FU_CTRL_MUTE) { mute[ch] = ((audio_control_cur_1_t *)buf)->bCur; return true; }
  if (sel == AUDIO_FU_CTRL_VOLUME) {
    int16_t v = (int16_t)((audio_control_cur_2_t *)buf)->bCur;
    volume[ch] = v < 0 ? 0 : v > 24 * 256 ? 24 * 256 : v;
    if (ch == 1) setGain();
    return true;
  }
  return false;
}

bool tud_audio_get_req_entity_cb(uint8_t rhport, tusb_control_request_t const *req) {
  uint8_t ch = TU_U16_LOW(req->wValue), sel = TU_U16_HIGH(req->wValue), ent = TU_U16_HIGH(req->wIndex);
  if (ent == 1 && sel == AUDIO_TE_CTRL_CONNECTOR) {
    audio_desc_channel_cluster_t r = { .bNrChannels = 1, .bmChannelConfig = (audio_channel_config_t)0, .iChannelNames = 0 };
    return tud_audio_buffer_and_schedule_control_xfer(rhport, req, &r, sizeof r);
  }
  if (ent == 2 && ch < 2) {
    if (sel == AUDIO_FU_CTRL_MUTE) return tud_control_xfer(rhport, req, &mute[ch], 1);
    if (sel == AUDIO_FU_CTRL_VOLUME) {
      if (req->bRequest == AUDIO_CS_REQ_CUR) return tud_control_xfer(rhport, req, &volume[ch], sizeof volume[ch]);
      if (req->bRequest == AUDIO_CS_REQ_RANGE) {
        audio_control_range_2_n_t(1) r = { .wNumSubRanges = 1, .subrange[0] = { .bMin = 0, .bMax = 24 * 256, .bRes = 256 } };
        return tud_audio_buffer_and_schedule_control_xfer(rhport, req, &r, sizeof r);
      }
    }
    return false;
  }
  if (ent == 4) {
    if (sel == AUDIO_CS_CTRL_SAM_FREQ) {
      if (req->bRequest == AUDIO_CS_REQ_CUR) return tud_control_xfer(rhport, req, (void *)&RATE, sizeof RATE);
      if (req->bRequest == AUDIO_CS_REQ_RANGE) {
        audio_control_range_4_n_t(1) r = { .wNumSubRanges = 1, .subrange[0] = { .bMin = RATE, .bMax = RATE, .bRes = 0 } };
        return tud_audio_buffer_and_schedule_control_xfer(rhport, req, &r, sizeof r);
      }
    }
    if (sel == AUDIO_CS_CTRL_CLK_VALID) { static uint8_t ok = 1; return tud_control_xfer(rhport, req, &ok, 1); }
  }
  return false;
}

#endif
